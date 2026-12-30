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


def build_mangohud_env(run_dir: Path, duration_s: int, log_interval_ms: int = 0) -> dict[str, str]:
    mh_cfg = (
        f"no_display=0,fps_limit=0,output_folder={run_dir},"
        f"log_duration={duration_s},log_interval={log_interval_ms},autostart_log=1"
    )
    return {
        "MANGOHUD": "1",
        "MANGOHUD_DLSYM": "1",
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
                env = build_mangohud_env(rdir, dur, int(defaults.get("mangohud_log_interval_ms", 0)))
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
    if not run_metrics:
        return {"error": "no measured runs"}

    def stats_of(vals: list[float]) -> dict[str, float]:
        return {
            "min": round(min(vals), 3),
            "median": round(statistics.median(vals), 3),
            "max": round(max(vals), 3),
        }

    out: dict[str, Any] = {
        "n_measured": len(run_metrics),
        "avg_fps": stats_of([float(m["avg_fps"]) for m in run_metrics]),
        "low_1pct_fps": stats_of([float(m["low_1pct_fps"]) for m in run_metrics]),
        "low_01pct_fps": stats_of([float(m["low_01pct_fps"]) for m in run_metrics]),
        "frametime_median_ms": stats_of([float(m["frametime_ms"]["median"]) for m in run_metrics]),
        "frametime_p99_ms": stats_of([float(m["frametime_ms"]["p99"]) for m in run_metrics]),
        "frametime_p999_ms": stats_of([float(m["frametime_ms"]["p999"]) for m in run_metrics]),
        "max_fps_est": stats_of([round(1000.0 / float(m["frametime_ms"]["min"]), 2) for m in run_metrics if float(m["frametime_ms"]["min"]) > 0]),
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
    time.sleep(1.0)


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


def run_kernel_profile(rdir: Path, comm_filter: str) -> None:
    perf_data = rdir / "perf.data"
    bt_script = rdir / "nv_census.bt"
    bt_out = rdir / "ioctl-census.raw"
    bt_script.write_text(
        f"""
kprobe:nvidia_unlocked_ioctl
/comm == "{comm_filter}"/
{{
    @nv_cnt[arg1 & 0xff] = count();
    if ((arg1 & 0xff) == 0x2a && arg2 != 0) {{ @rm_ctrl[*(uint32 *)uptr(arg2 + 8)] = count(); }}
    if ((arg1 & 0xff) == 0x2b && arg2 != 0) {{ @rm_alloc[*(uint32 *)uptr(arg2 + 12)] = count(); }}
}}
kprobe:nvkms_unlocked_ioctl /comm == "{comm_filter}"/ {{ @nvkms_cnt[arg1 & 0xff] = count(); }}
kprobe:drm_ioctl /comm == "{comm_filter}"/ {{ @drm_cnt[arg1 & 0xff] = count(); }}
interval:s:30 {{ exit(); }}
""".lstrip()
    )
    perf_p = subprocess.Popen(["sudo", "perf", "record", "-a", "-g", "-F", "999", "-o", str(perf_data), "--", "sleep", "30"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bt_f = bt_out.open("w")
    bt_p = subprocess.Popen(["sudo", "timeout", "35", "bpftrace", str(bt_script)], stdout=bt_f, stderr=subprocess.STDOUT)
    perf_p.wait(timeout=45)
    bt_p.wait(timeout=45)
    bt_f.close()
    if perf_data.exists():
        rep = rdir / "perf-dso.txt"
        with rep.open("w") as rf:
            subprocess.run(["sudo", "perf", "report", "-i", str(perf_data), "--stdio", "--no-children", "--sort", "dso", "--no-call-graph"], stdout=rf, stderr=subprocess.DEVNULL)
        perf_data.unlink(missing_ok=True)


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

                env = os.environ.copy()
                env.update(build_mangohud_env(rdir, dur, int(defaults.get("mangohud_log_interval_ms", 0))))
                gpu_csv = rdir / "gpu.csv"
                gpu_proc = start_gpu_logger(gpu_csv, sample_ms=sample_ms)
                try:
                    if prof_spec.get("mode") == "assisted":
                        ready = BENCH_DIR / ".ready"
                        ready.unlink(missing_ok=True)
                        active_appid = appid
                        subprocess.Popen(["steam", "-applaunch", str(appid), *prof_spec.get("launch_args", [])], env=env)
                        print(f"[{pid}/{tag}] Waiting for {ready} ...", flush=True)
                        while not ready.exists():
                            time.sleep(1.0)
                        ready.unlink(missing_ok=True)
                        time.sleep(dur)
                        kill_game_and_steam(appid)
                        active_appid = None
                    elif prof_spec["kind"] == "vulkan_synthetic":
                        cmd = list(prof_spec["command"])
                        subprocess.run(cmd, env=env, timeout=dur + int(defaults.get("exit_grace_s", 30)), check=False)
                    else:
                        active_appid = appid
                        cmd = ["steam", "-applaunch", str(appid), *prof_spec.get("launch_args", [])]
                        if args.nsys and is_measured and idx == warmup:
                            cmd = ["nsys", "profile", "--trace=vulkan,osrt,nvtx", "-o", str(rdir / "trace"), *cmd]
                        subprocess.Popen(cmd, env=env)
                        if args.kernel_profile and is_measured and idx == warmup and prof_spec.get("comm_filter"):
                            time.sleep(5)
                            run_kernel_profile(rdir, prof_spec["comm_filter"])
                            time.sleep(max(0, dur - 35))
                        else:
                            time.sleep(dur + int(defaults.get("exit_grace_s", 30)))
                        kill_game_and_steam(appid)
                        active_appid = None
                finally:
                    gpu_proc.terminate()
                    try:
                        gpu_proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        gpu_proc.kill()

                # Collect MangoHud CSV & CP2077 summary.json
                mh_files = sorted(rdir.glob("*.csv"))
                mh_csv = next((f for f in mh_files if f.name != "gpu.csv"), None)
                if mh_csv is not None:
                    fts = frametimes.parse_mangohud_csv(mh_csv)
                    metrics = {"source": str(mh_csv), **frametimes.compute_metrics(fts)}
                    (rdir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
                    if is_measured:
                        measured_metrics.append(metrics)
                if prof_spec.get("benchmark_results_glob"):
                    res = find_first_glob(prof_spec["benchmark_results_glob"])
                    if res and res.exists():
                        shutil.copy2(res, rdir / "summary.json")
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
    agg_path.write_text(json.dumps(agg_out, indent=2) + "\n")
    print(f"Wrote {agg_path}")
    return 0


def cmd_capture_template(args: argparse.Namespace) -> int:
    pf = run_preflight(need_stream=False)
    if not pf["ok"]:
        print(json.dumps({"error": "preflight_failed", "preflight": pf}, indent=2))
        return 1
    suite = load_suite(Path(args.suite))
    cp = next(p for p in suite["profiles"] if p["id"] == "cp2077_4k_rt")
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
