#!/usr/bin/env python3
"""Automated RTX 5090 benchmark harness (stdlib only).

Subcommands:
  preflight
  plan [--suite FILE] --label LABEL [--only id1,id2]
  run [--suite FILE] --label LABEL [--only id1,id2] [--kernel-profile] [--nsys]
  capture-template [--suite FILE]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

BENCH_DIR = Path(__file__).resolve().parent
REPO_DIR = BENCH_DIR.parent
DEFAULT_SUITE = BENCH_DIR / "suite.json"
RUNS_DIR = REPO_DIR / "baseline" / "runs"

if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))
import frametimes  # noqa: E402


def load_suite(path: Path = DEFAULT_SUITE) -> dict[str, Any]:
    return json.loads(path.read_text())


def parse_nvidia_smi_samples(text: str) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            util = float(parts[0])
            mem_mib = float(parts[1])
            rows.append({"util_pct": util, "mem_mib": mem_mib})
        except ValueError:
            continue
    return rows


def default_sample_gpu(duration_s: int = 10) -> list[dict[str, float]]:
    cmd = [
        "nvidia-smi",
        "--query-gpu=utilization.gpu,memory.used",
        "--format=csv,noheader,nounits",
        "-lms",
        "1000",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        time.sleep(duration_s)
    finally:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
    return parse_nvidia_smi_samples(out)


def default_steam_running() -> list[str]:
    found: list[str] = []
    for name in ("steam", "steamwebhelper"):
        r = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            found.append(name)
    return found


def default_x_socket_exists() -> bool:
    return Path("/tmp/.X11-unix/X0").exists()


def default_sunshine_active() -> bool:
    r = subprocess.run(["systemctl", "is-active", "--quiet", "forge-sunshine"], capture_output=True)
    return r.returncode == 0


def parse_hz(text: str) -> float | None:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", text.strip())
    return float(m.group(1)) if m else None


def default_query_display() -> dict[str, Any]:
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":0")
    env.setdefault("XAUTHORITY", str(Path.home() / ".Xauthority"))

    def q(attr: str) -> str:
        r = subprocess.run(["nvidia-settings", "-t", "-q", attr], capture_output=True, text=True, env=env)
        return r.stdout.strip() if r.returncode == 0 else ""

    hz_raw = q("RefreshRate3")
    cs = q("CurrentColorSpace")
    cr = q("CurrentColorRange")
    return {
        "refresh_rate_raw": hz_raw,
        "refresh_rate_hz": parse_hz(hz_raw),
        "color_space": cs,
        "color_range": cr,
    }


def run_preflight(
    *,
    need_stream: bool = False,
    bench_dir: Path = BENCH_DIR,
    sample_gpu_fn: Callable[[], list[dict[str, float]]] = default_sample_gpu,
    steam_running_fn: Callable[[], list[str]] = default_steam_running,
    x_socket_fn: Callable[[], bool] = default_x_socket_exists,
    sunshine_active_fn: Callable[[], bool] = default_sunshine_active,
    display_fn: Callable[[], dict[str, Any]] = default_query_display,
) -> dict[str, Any]:
    checks: dict[str, dict[str, Any]] = {}

    samples = sample_gpu_fn()
    if not samples:
        checks["gpu_exclusive"] = {"ok": False, "detail": "no nvidia-smi samples collected"}
    else:
        avg_util = round(statistics.mean(s["util_pct"] for s in samples), 2)
        max_mem = round(max(s["mem_mib"] for s in samples), 1)
        ok_gpu = avg_util < 5.0 and max_mem < 2048.0
        checks["gpu_exclusive"] = {
            "ok": ok_gpu,
            "avg_util_pct": avg_util,
            "max_mem_mib": max_mem,
            "samples": len(samples),
            "threshold": "avg_util < 5% and max_mem < 2048 MiB",
        }

    steam_procs = steam_running_fn()
    checks["steam_stopped"] = {
        "ok": len(steam_procs) == 0,
        "running": steam_procs,
    }

    x_ok = x_socket_fn()
    checks["x11_socket"] = {"ok": x_ok, "path": "/tmp/.X11-unix/X0"}

    if need_stream:
        checks["sunshine_state"] = {"ok": True, "detail": "streaming profile selected"}
    else:
        active = sunshine_active_fn()
        checks["sunshine_state"] = {
            "ok": not active,
            "active": active,
            "detail": "forge-sunshine must be inactive for non-stream profiles",
        }

    approved_path = bench_dir / ".approved"
    checks["window_approved"] = {
        "ok": approved_path.exists(),
        "path": str(approved_path),
    }

    disp = display_fn()
    hz = disp.get("refresh_rate_hz")
    disp_ok = hz is not None and hz >= 239.0
    checks["display_240hz"] = {
        "ok": disp_ok,
        **disp,
        "hint": None if disp_ok else "run ~/.config/forge/display-mode.sh",
    }

    overall = all(c["ok"] for c in checks.values())
    return {
        "ok": overall,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "display": disp,
        "checks": checks,
    }


def is_placeholder_preset(preset_path: Path) -> bool:
    if not preset_path.exists():
        return True
    try:
        data = json.loads(preset_path.read_text())
    except (OSError, json.JSONDecodeError):
        return True
    return bool(data.get("_placeholder", False))


def profile_status(profile: dict[str, Any], bench_dir: Path = BENCH_DIR) -> tuple[str, list[str]]:
    if not profile.get("enabled", True):
        return "disabled", [profile.get("notes", "disabled")]
    missing: list[str] = []
    for req in profile.get("requires", []):
        if not (bench_dir / f".{req}").exists():
            missing.append(req)
    if missing:
        return f"blocked: {','.join(missing)}", missing
    preset_rel = profile.get("preset_file")
    if preset_rel:
        preset_path = bench_dir / preset_rel
        if is_placeholder_preset(preset_path):
            return "blocked: placeholder_preset", [str(preset_path)]
    return "ready", []


def build_mangohud_env(
    run_dir: Path,
    duration_s: int,
    log_interval_ms: int = 0,
    autostart_delay_s: int = 1,
    assisted: bool = False,
    bench_dir: Path = BENCH_DIR,
) -> dict[str, str]:
    if assisted:
        mh_cfg = (
            f"no_display=0,fps_limit=0,output_folder={run_dir},"
            f"log_duration={duration_s},log_interval={log_interval_ms},"
            f"autostart_log=0,toggle_logging=Shift_L+F2"
        )
    else:
        mh_cfg = (
            f"no_display=0,fps_limit=0,output_folder={run_dir},"
            f"log_duration={duration_s},log_interval={log_interval_ms},"
            f"autostart_log={autostart_delay_s}"
        )
    return {
        "MANGOHUD": "1",
        "MANGOHUD_DLSYM": "1",
        "MANGOHUD_CONFIGFILE": str(bench_dir / "mangohud-bench.conf"),
        "MANGOHUD_CONFIG": mh_cfg,
        "PROTON_ENABLE_NVAPI": "1",
        "VKD3D_CONFIG": "dxr,dxr11",
        "__GL_SYNC_TO_VBLANK": "0",
        "DISPLAY": os.environ.get("DISPLAY", ":0"),
        "XAUTHORITY": os.environ.get("XAUTHORITY", str(Path.home() / ".Xauthority")),
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
    }


def make_plan(
    suite: dict[str, Any],
    label: str,
    only: set[str] | None = None,
    bench_dir: Path = BENCH_DIR,
    runs_dir: Path = RUNS_DIR,
) -> dict[str, Any]:
    defaults = suite.get("defaults", {})
    planned: list[dict[str, Any]] = []
    for prof in suite["profiles"]:
        pid = prof["id"]
        if only and pid not in only:
            continue
        status, reasons = profile_status(prof, bench_dir=bench_dir)
        warmup = int(prof.get("warmup_runs", defaults.get("warmup_runs", 1)))
        measured = int(prof.get("measured_runs", defaults.get("measured_runs", 3)))
        dur = int(prof.get("duration_s", 60))
        runs: list[dict[str, Any]] = []
        if prof.get("enabled", True):
            for idx in range(warmup + measured):
                tag = f"warmup-{idx}" if idx < warmup else f"run-{idx - warmup + 1}"
                rdir = runs_dir / label / pid / tag
                env = build_mangohud_env(
                    rdir,
                    dur,
                    int(defaults.get("mangohud_log_interval_ms", 0)),
                    autostart_delay_s=int(prof.get("mangohud_autostart_delay_s", defaults.get("mangohud_autostart_delay_s", 1))),
                    assisted=(prof.get("mode") == "assisted"),
                    bench_dir=bench_dir,
                )
                if prof["kind"] in ("steam", "stream"):
                    cmd = ["steam", "-applaunch", str(prof["appid"]), *prof.get("launch_args", [])]
                else:
                    cmd = list(prof.get("command", []))
                runs.append({"tag": tag, "measured": idx >= warmup, "dir": str(rdir), "cmd": cmd, "env": env})
        planned.append({
            "id": pid,
            "kind": prof["kind"],
            "status": status,
            "reasons": reasons,
            "preset_file": prof.get("preset_file"),
            "warmup_runs": warmup,
            "measured_runs": measured,
            "duration_s": dur,
            "assertions": prof.get("assertions", {}),
            "notes": prof.get("notes", ""),
            "runs": runs,
        })
    return {"label": label, "profiles": planned}


def summarize_gpu_csv(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    cols: dict[str, list[float]] = {"clock_gr_mhz": [], "power_w": [], "pcie_gen": [], "util_gpu": [], "enc_util": []}
    throttles: set[str] = set()
    with path.open(newline="") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        for row in reader:
            def add(dst: str, key_sub: str) -> None:
                for k, v in row.items():
                    if k and key_sub in k:
                        try:
                            cols[dst].append(float(v.strip()))
                        except ValueError:
                            pass
                        return
            add("clock_gr_mhz", "clocks.current.graphics")
            add("power_w", "power.draw")
            add("pcie_gen", "pcie.link.gen.current")
            add("util_gpu", "utilization.gpu")
            add("enc_util", "utilization.encoder")
            for k, v in row.items():
                if k and "clocks_event_reasons" in k:
                    val = (v or "").strip()
                    if val and val not in ("0x0000000000000000", "Not Active"):
                        throttles.add(val)
    out: dict[str, Any] = {"throttle_reasons": sorted(throttles)}
    for k, vals in cols.items():
        if vals:
            out[k] = {"min": round(min(vals), 2), "median": round(statistics.median(vals), 2), "max": round(max(vals), 2)}
    return out


def aggregate_measured(run_metrics: list[dict[str, Any]], gpu_summaries: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    valid_metrics = [
        m for m in run_metrics
        if isinstance(m, dict)
        and "error" not in m
        and "avg_fps" in m
        and isinstance(m.get("frametime_ms"), dict)
    ]
    if not valid_metrics:
        return {"error": "no measured runs"}

    def stats_of(vals: list[float]) -> dict[str, float]:
        if not vals:
            return {}
        return {
            "min": round(min(vals), 3),
            "median": round(statistics.median(vals), 3),
            "max": round(max(vals), 3),
        }

    max_fps_vals = [
        round(1000.0 / float(m["frametime_ms"]["min"]), 2)
        for m in valid_metrics
        if float(m["frametime_ms"].get("min", 0.0)) > 0
    ]
    out: dict[str, Any] = {
        "n_measured": len(valid_metrics),
        "avg_fps": stats_of([float(m["avg_fps"]) for m in valid_metrics]),
        "low_1pct_fps": stats_of([float(m["low_1pct_fps"]) for m in valid_metrics]),
        "low_01pct_fps": stats_of([float(m["low_01pct_fps"]) for m in valid_metrics]),
        "frametime_median_ms": stats_of([float(m["frametime_ms"]["median"]) for m in valid_metrics]),
        "frametime_p99_ms": stats_of([float(m["frametime_ms"]["p99"]) for m in valid_metrics]),
        "frametime_p999_ms": stats_of([float(m["frametime_ms"]["p999"]) for m in valid_metrics]),
        "max_fps_est": stats_of(max_fps_vals),
    }
    if gpu_summaries:
        for gk in ("clock_gr_mhz", "power_w", "pcie_gen", "util_gpu", "enc_util"):
            vals = [float(g[gk]["median"]) for g in gpu_summaries if gk in g]
            if vals:
                out[gk] = stats_of(vals)
        reasons: set[str] = set()
        for g in gpu_summaries:
            reasons.update(g.get("throttle_reasons", []))
        out["throttle_reasons"] = sorted(reasons)
    return out


def evaluate_assertions(assertions: dict[str, Any], agg: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    if "max_fps_gt" in assertions:
        need = float(assertions["max_fps_gt"])
        actual = float(agg.get("max_fps_est", {}).get("max", 0.0))
        results["max_fps_gt"] = {"ok": actual > need, "expected_gt": need, "actual": actual}
    if "median_frametime_ms_range" in assertions:
        lo, hi = [float(x) for x in assertions["median_frametime_ms_range"]]
        actual = float(agg.get("frametime_median_ms", {}).get("median", 0.0))
        results["median_frametime_ms_range"] = {"ok": lo <= actual <= hi, "expected": [lo, hi], "actual": actual}
    return results


def find_steam_roots() -> list[Path]:
    cands = [
        Path.home() / ".steam" / "steam" / "steamapps",
        Path.home() / ".local" / "share" / "Steam" / "steamapps",
        Path("/games/steamapps"),
    ]
    return [c for c in cands if c.is_dir()]


def find_first_glob(rel_glob: str) -> Path | None:
    for root in find_steam_roots():
        matches = sorted(glob.glob(str(root / rel_glob)))
        if matches:
            return Path(matches[0])
    return None


def find_game_pids(appid: int) -> list[int]:
    pids: list[int] = []
    pat = re.compile(rf"(?:^|\x00)(?:SteamAppId|SteamGameId|AppId)={appid}(?:\x00|$)")
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid():
            continue
        try:
            if pat.search((entry / "environ").read_bytes().decode("utf-8", "ignore")):
                pids.append(pid)
        except OSError:
            continue
    return pids


def kill_game_and_steam(appid: int | None) -> None:
    if appid is not None:
        pids = find_game_pids(appid)
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        time.sleep(1.0)
        for pid in find_game_pids(appid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    subprocess.run(["steam", "-shutdown"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        if not default_steam_running():
            break
        time.sleep(0.5)
    for name in ("steam", "steamwebhelper"):
        if default_steam_running():
            subprocess.run(["pkill", "-TERM", "-x", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    for name in ("steam", "steamwebhelper"):
        if default_steam_running():
            subprocess.run(["pkill", "-KILL", "-x", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(10):
        if not default_steam_running():
            break
        time.sleep(0.5)


def start_gpu_logger(out_csv: Path, sample_ms: int = 100) -> subprocess.Popen[str]:
    cmd = [
        "nvidia-smi",
        "--query-gpu=timestamp,memory.used,power.draw,temperature.gpu,clocks.current.graphics,clocks.current.memory,pstate,pcie.link.gen.current,utilization.gpu,utilization.encoder,clocks_event_reasons.active",
        "--format=csv,nounits",
        "-lms",
        str(sample_ms),
    ]
    f = out_csv.open("w")
    return subprocess.Popen(cmd, stdout=f, stderr=subprocess.DEVNULL, text=True)


def pick_mangohud_csv(run_dir: Path) -> Path | None:
    cands = [
        f for f in run_dir.glob("*.csv")
        if f.name != "gpu.csv" and not f.name.endswith("_summary.csv")
    ]
    if not cands:
        return None
    return max(cands, key=lambda p: p.stat().st_size)


def find_exe_pid(appid: int, exe_match: str | None = None) -> int | None:
    pids = find_game_pids(appid)
    if not pids:
        return None
    if exe_match:
        for pid in pids:
            try:
                cmd = (Path("/proc") / str(pid) / "cmdline").read_bytes().decode("utf-8", "ignore")
                if exe_match.lower() in cmd.lower():
                    return pid
            except OSError:
                continue
    return pids[0]


def probe_exists(sym: str) -> bool:
    r = subprocess.run(["sudo", "bpftrace", "-l", f"kprobe:{sym}"], capture_output=True, text=True)
    return r.returncode == 0 and sym in r.stdout


def parse_bpftrace_census(text: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {"nv_cnt": {}, "rm_ctrl": {}, "rm_alloc": {}, "nvkms_cnt": {}, "drm_cnt": {}}
    pat = re.compile(r"^@(nv_cnt|rm_ctrl|rm_alloc|nvkms_cnt|drm_cnt)\[([^\]]+)\]:\s*([0-9]+)\s*$")
    for line in text.splitlines():
        m = pat.match(line.strip())
        if m:
            out[m.group(1)][m.group(2).strip()] = int(m.group(3))
    return out


def run_kernel_profile(rdir: Path, appid: int | None, exe_match: str | None, duration_s: int = 30) -> None:
    perf_data = rdir / "perf.data"
    bt_script = rdir / "nv_census.bt"
    bt_out = rdir / "ioctl-census.raw"
    bt_json = rdir / "ioctl-census.json"

    game_pid: int | None = None
    if appid is not None:
        for _ in range(40):
            game_pid = find_exe_pid(appid, exe_match)
            if game_pid is not None:
                break
            time.sleep(0.5)
    rx = subprocess.run(["pgrep", "-x", "Xorg"], capture_output=True, text=True)
    xorg_pid = int(rx.stdout.strip().splitlines()[0]) if rx.returncode == 0 and rx.stdout.strip() else None

    cond_parts = []
    if game_pid is not None:
        cond_parts.append(f"pid == {game_pid}")
    if xorg_pid is not None:
        cond_parts.append(f"pid == {xorg_pid}")
    pid_filter = " || ".join(cond_parts) if cond_parts else "pid > 0"

    lines = []
    if probe_exists("nvidia_unlocked_ioctl"):
        lines.append(
            f"""kprobe:nvidia_unlocked_ioctl
/{pid_filter}/
{{
    @nv_cnt[comm, arg1 & 0xff] = count();
    if ((arg1 & 0xff) == 0x2a && arg2 != 0) {{ @rm_ctrl[pid, *(uint32 *)uptr(arg2 + 8)] = count(); }}
    if ((arg1 & 0xff) == 0x2b && arg2 != 0) {{ @rm_alloc[pid, *(uint32 *)uptr(arg2 + 12)] = count(); }}
}}"""
        )
    if probe_exists("nvkms_unlocked_ioctl"):
        lines.append(f"kprobe:nvkms_unlocked_ioctl /{pid_filter}/ {{ @nvkms_cnt[comm, arg1 & 0xff] = count(); }}")
    if probe_exists("drm_ioctl"):
        lines.append(f"kprobe:drm_ioctl /{pid_filter}/ {{ @drm_cnt[comm, arg1 & 0xff] = count(); }}")
    lines.append(f"interval:s:{duration_s} {{ exit(); }}")
    bt_script.write_text("\n".join(lines) + "\n")

    perf_p = subprocess.Popen(
        ["sudo", "perf", "record", "-a", "-g", "-F", "999", "-o", str(perf_data), "--", "sleep", str(duration_s)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    bt_f = bt_out.open("w")
    bt_p = subprocess.Popen(["sudo", "timeout", str(duration_s + 10), "bpftrace", str(bt_script)], stdout=bt_f, stderr=subprocess.STDOUT)
    perf_p.wait(timeout=duration_s + 20)
    bt_p.wait(timeout=duration_s + 20)
    bt_f.close()

    census = {
        "duration_s": duration_s,
        "game_pid": game_pid,
        "xorg_pid": xorg_pid,
        "counts": parse_bpftrace_census(bt_out.read_text(errors="ignore")),
    }
    bt_json.write_text(json.dumps(census, indent=2) + "\n")

    if perf_data.exists():
        rep = rdir / "perf-dso.txt"
        with rep.open("w") as rf:
            subprocess.run(
                ["sudo", "perf", "report", "-i", str(perf_data), "--stdio", "--no-children", "--sort", "dso", "--no-call-graph"],
                stdout=rf, stderr=subprocess.DEVNULL,
            )
        subprocess.run(["sudo", "rm", "-f", str(perf_data)], stderr=subprocess.DEVNULL)


def execute_suite(args: argparse.Namespace) -> int:
    suite = load_suite(Path(args.suite))
    only = set(args.only.split(",")) if args.only else None
    need_stream = any(p["kind"] == "stream" and (not only or p["id"] in only) for p in suite["profiles"])

    pf = run_preflight(need_stream=need_stream)
    if not pf["ok"]:
        print(json.dumps({"error": "preflight_failed", "preflight": pf}, indent=2))
        return 1

    # Refuse disabled, blocked, or placeholder profiles before starting anything
    plan = make_plan(suite, args.label, only=only)
    for prof in plan["profiles"]:
        if not prof["status"] == "ready":
            print(json.dumps({"error": "profile_not_ready", "profile": prof["id"], "status": prof["status"], "reasons": prof["reasons"]}, indent=2))
            return 2

    agg_out: dict[str, Any] = {
        "label": args.label,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "display": pf["display"],
        "profiles": {},
    }
    defaults = suite.get("defaults", {})
    sample_ms = int(defaults.get("gpu_sample_ms", 100))

    active_appid: int | None = None
    settings_backup: tuple[Path, Path] | None = None

    def restore_all() -> None:
        nonlocal active_appid, settings_backup
        if active_appid is not None:
            kill_game_and_steam(active_appid)
            active_appid = None
        if settings_backup is not None:
            src, dst = settings_backup
            if src.exists():
                shutil.copy2(src, dst)
            settings_backup = None

    def _sig_handler(signum: int, _frame: Any) -> None:
        restore_all()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    try:
        for prof_spec in suite["profiles"]:
            pid = prof_spec["id"]
            if only and pid not in only:
                continue
            dur = int(prof_spec.get("duration_s", 60))
            warmup = int(prof_spec.get("warmup_runs", defaults.get("warmup_runs", 1)))
            measured = int(prof_spec.get("measured_runs", defaults.get("measured_runs", 3)))
            appid = prof_spec.get("appid")

            # Backup + apply preset
            if prof_spec.get("settings_rel_glob") and prof_spec.get("preset_file"):
                dst = find_first_glob(prof_spec["settings_rel_glob"])
                if dst is None:
                    raise RuntimeError(f"UserSettings.json not found for {pid}; run `bench.py capture-template` first.")
                bak = dst.with_suffix(".json.forge-bak")
                shutil.copy2(dst, bak)
                settings_backup = (bak, dst)
                shutil.copy2(BENCH_DIR / prof_spec["preset_file"], dst)

            measured_metrics: list[dict[str, Any]] = []
            measured_gpu: list[dict[str, Any]] = []

            for idx in range(warmup + measured):
                is_measured = idx >= warmup
                tag = f"warmup-{idx}" if not is_measured else f"run-{idx - warmup + 1}"
                rdir = RUNS_DIR / args.label / pid / tag
                rdir.mkdir(parents=True, exist_ok=True)
                meta = {"label": args.label, "profile": pid, "tag": tag, "display": pf["display"], "timestamp": dt.datetime.now(dt.timezone.utc).isoformat()}
                (rdir / "run-meta.json").write_text(json.dumps(meta, indent=2) + "\n")

                delay_s = int(prof_spec.get("mangohud_autostart_delay_s", defaults.get("mangohud_autostart_delay_s", 1)))
                assisted = prof_spec.get("mode") == "assisted"
                env = os.environ.copy()
                env.update(build_mangohud_env(
                    rdir,
                    dur,
                    int(defaults.get("mangohud_log_interval_ms", 0)),
                    autostart_delay_s=delay_s,
                    assisted=assisted,
                ))
                gpu_csv = rdir / "gpu.csv"
                gpu_proc: subprocess.Popen[str] | None = None
                run_start_ts = time.time()
                try:
                    if assisted:
                        ready = BENCH_DIR / ".ready"
                        ready.unlink(missing_ok=True)
                        active_appid = appid
                        acmd = ["steam", "-applaunch", str(appid), *prof_spec.get("launch_args", [])]
                        if getattr(args, "cpu_pin", ""):
                            acmd = ["taskset", "-c", args.cpu_pin, *acmd]
                        subprocess.Popen(acmd, env=env)
                        print(f"[{pid}/{tag}] Waiting for {ready} ...", flush=True)
                        while not ready.exists():
                            time.sleep(0.5)
                        ready.unlink(missing_ok=True)
                        win_query = str(prof_spec.get("window_name") or prof_spec.get("exe_match") or "Expedition")
                        # Focus game window and hold Shift_L+F2 across multiple frames so MangoHud XQueryKeymap sees it.
                        r_win = subprocess.run(
                            ["xdotool", "search", "--onlyvisible", "--name", win_query],
                            env=env, capture_output=True, text=True, check=False,
                        )
                        wids = [w.strip() for w in r_win.stdout.splitlines() if w.strip()]
                        if wids:
                            subprocess.run(["xdotool", "windowactivate", "--sync", wids[0]], env=env, check=False)
                        else:
                            subprocess.run(["xdotool", "getmouselocation"], env=env, capture_output=True, check=False)
                        subprocess.run(["xdotool", "keydown", "Shift_L"], env=env, check=False)
                        time.sleep(0.1)
                        subprocess.run(["xdotool", "keydown", "F2"], env=env, check=False)
                        time.sleep(0.25)
                        subprocess.run(["xdotool", "keyup", "F2"], env=env, check=False)
                        time.sleep(0.1)
                        subprocess.run(["xdotool", "keyup", "Shift_L"], env=env, check=False)
                        gpu_proc = start_gpu_logger(gpu_csv, sample_ms=sample_ms)
                        time.sleep(dur + 2)
                        kill_game_and_steam(appid)
                        active_appid = None
                    elif prof_spec["kind"] == "vulkan_synthetic":
                        gpu_proc = start_gpu_logger(gpu_csv, sample_ms=sample_ms)
                        cmd = list(prof_spec["command"])
                        if getattr(args, "cpu_pin", ""):
                            cmd = ["taskset", "-c", args.cpu_pin, *cmd]
                        subprocess.run(cmd, env=env, timeout=dur + int(defaults.get("exit_grace_s", 30)), check=False)
                    else:
                        active_appid = appid
                        gpu_proc = start_gpu_logger(gpu_csv, sample_ms=sample_ms)
                        cmd = ["steam", "-applaunch", str(appid), *prof_spec.get("launch_args", [])]
                        if getattr(args, "cpu_pin", ""):
                            cmd = ["taskset", "-c", args.cpu_pin, *cmd]
                        subprocess.Popen(cmd, env=env)
                        total_wait = delay_s + dur + int(prof_spec.get("exit_grace_s", defaults.get("exit_grace_s", 30)))
                        t_start = time.monotonic()
                        # Wait until the game exe actually spawns (up to 60s)
                        exe_pid = None
                        for _ in range(120):
                            exe_pid = find_exe_pid(appid, prof_spec.get("exe_match"))
                            if exe_pid is not None:
                                if getattr(args, "cpu_pin", ""):
                                    subprocess.run(["taskset", "-apc", args.cpu_pin, str(exe_pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                                    # Re-check threads briefly after engine startup
                                break
                            time.sleep(0.5)
                        if args.kernel_profile and is_measured and idx == warmup and exe_pid is not None:
                            time.sleep(max(5, delay_s))
                            run_kernel_profile(rdir, appid, prof_spec.get("exe_match"), duration_s=min(30, dur))
                        # Wait for game to finish (or total_wait) so summary.json + MangoHud CSV flush cleanly
                        seen_game = exe_pid is not None
                        miss = 0
                        while (time.monotonic() - t_start) < total_wait:
                            alive = find_game_pids(appid)
                            if alive:
                                seen_game = True
                                miss = 0
                                if getattr(args, "cpu_pin", "") and exe_pid is not None:
                                    subprocess.run(["taskset", "-apc", args.cpu_pin, str(exe_pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                            elif seen_game:
                                miss += 1
                                if miss >= 4:
                                    break
                            time.sleep(1.0)
                        kill_game_and_steam(appid)
                        active_appid = None
                finally:
                    if gpu_proc is not None:
                        gpu_proc.terminate()
                        try:
                            gpu_proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            gpu_proc.kill()

                # Collect largest non-summary MangoHud CSV & CP2077 summary.json
                mh_csv = pick_mangohud_csv(rdir)
                if mh_csv is not None:
                    fts = frametimes.parse_mangohud_csv(mh_csv)
                    metrics = {"source": str(mh_csv), **frametimes.compute_metrics(fts)}
                    (rdir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
                    if is_measured and "error" not in metrics and "avg_fps" in metrics:
                        measured_metrics.append(metrics)
                if prof_spec.get("benchmark_results_glob"):
                    matches = []
                    for root in find_steam_roots():
                        matches.extend(Path(m) for m in glob.glob(str(root / prof_spec["benchmark_results_glob"])))
                    fresh = [p for p in matches if p.stat().st_mtime >= run_start_ts]
                    if fresh:
                        newest = max(fresh, key=lambda p: p.stat().st_mtime)
                        shutil.copy2(newest, rdir / "summary.json")
                gs = summarize_gpu_csv(gpu_csv)
                if is_measured and gs:
                    measured_gpu.append(gs)

            agg = aggregate_measured(measured_metrics, measured_gpu)
            agg["assertions"] = evaluate_assertions(prof_spec.get("assertions", {}), agg)
            agg_out["profiles"][pid] = agg
            restore_all()
    finally:
        restore_all()

    out_dir = RUNS_DIR / args.label
    out_dir.mkdir(parents=True, exist_ok=True)
    agg_path = out_dir / "aggregate.json"
    if agg_path.exists():
        try:
            prev = json.loads(agg_path.read_text())
            merged_profs = dict(prev.get("profiles", {}))
            merged_profs.update(agg_out["profiles"])
            agg_out["profiles"] = merged_profs
        except (OSError, json.JSONDecodeError):
            pass
    agg_path.write_text(json.dumps(agg_out, indent=2) + "\n")
    print(f"Wrote {agg_path}")
    failed_profiles: list[str] = []
    for pid, pdata in agg_out["profiles"].items():
        if pdata.get("error"):
            failed_profiles.append(f"{pid}:{pdata['error']}")
            continue
        for ak, av in pdata.get("assertions", {}).items():
            if not av.get("ok"):
                failed_profiles.append(f"{pid}:{ak}")
    if failed_profiles:
        print(f"Benchmark failures: {', '.join(failed_profiles)}", file=sys.stderr)
        return 1
    return 0


def cmd_capture_template(args: argparse.Namespace) -> int:
    pf = run_preflight(need_stream=False)
    if not pf["ok"]:
        print(json.dumps({"error": "preflight_failed", "preflight": pf}, indent=2))
        return 1
    suite = load_suite(Path(args.suite))
    by_id = {p["id"]: p for p in suite.get("profiles", [])}
    cp = by_id.get("cp2077_4k_rt") or by_id.get("cp2077_ian")
    if cp is None:
        print("No cp2077_4k_rt or cp2077_ian profile found in suite", file=sys.stderr)
        return 1
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":0")
    env.setdefault("XAUTHORITY", str(Path.home() / ".Xauthority"))
    subprocess.Popen(["steam", "-applaunch", str(cp["appid"]), "--launcher-skip"], env=env)
    print("Waiting for Cyberpunk 2077 UserSettings.json (up to 180s)...", flush=True)
    dst: Path | None = None
    for _ in range(180):
        dst = find_first_glob(cp["settings_rel_glob"])
        if dst and dst.exists():
            break
        time.sleep(1)
    kill_game_and_steam(cp["appid"])
    if not dst or not dst.exists():
        print("UserSettings.json did not appear within 180s", file=sys.stderr)
        return 1
    out = BENCH_DIR / "presets" / "cp2077-template.json"
    shutil.copy2(dst, out)
    print(f"Captured template -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Forge RTX 5090 automated benchmark harness")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_pf = sub.add_parser("preflight")
    p_pf.add_argument("--need-stream", action="store_true")

    p_pl = sub.add_parser("plan")
    p_pl.add_argument("--suite", default=str(DEFAULT_SUITE))
    p_pl.add_argument("--label", required=True)
    p_pl.add_argument("--only", default="")

    p_rn = sub.add_parser("run")
    p_rn.add_argument("--suite", default=str(DEFAULT_SUITE))
    p_rn.add_argument("--label", required=True)
    p_rn.add_argument("--only", default="")
    p_rn.add_argument("--kernel-profile", action="store_true")
    p_rn.add_argument("--nsys", action="store_true")
    p_rn.add_argument("--cpu-pin", default="", help="Optional cpulist (e.g. 0-7,16-23) to pin game launch and all game threads")

    p_ct = sub.add_parser("capture-template")
    p_ct.add_argument("--suite", default=str(DEFAULT_SUITE))

    args = ap.parse_args(argv)
    if args.cmd == "preflight":
        pf = run_preflight(need_stream=args.need_stream)
        print(json.dumps(pf, indent=2))
        return 0 if pf["ok"] else 1
    if args.cmd == "plan":
        suite = load_suite(Path(args.suite))
        only = set(args.only.split(",")) if args.only else None
        print(json.dumps(make_plan(suite, args.label, only=only), indent=2))
        return 0
    if args.cmd == "run":
        return execute_suite(args)
    if args.cmd == "capture-template":
        return cmd_capture_template(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
