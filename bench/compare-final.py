#!/usr/bin/env python3
"""Render exact side-by-side Markdown benchmark tables for forge-nv-blood.

Loads baseline/runs/{stock,tuned-stock,stage2a,final}/aggregate.json, optional
DOOM The Dark Ages raw benchmark JSON files, Moonlight stream-telemetry.json,
kernel module resident byte sizes, and Blood versus C line counts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RUNS_DIR = REPO_DIR / "baseline" / "runs"
DEFAULT_LABELS = ("stock", "tuned-stock", "stage2a", "final")
DEFAULT_DOOM_DIR = (
    Path.home()
    / ".local/share/Steam/steamapps/compatdata/3017860/pfx/drive_c/users/"
    / "steamuser/Saved Games/id Software/DOOMTheDarkAges/base/benchmark"
)
TARGET_MODULES = ("nvidia", "nvidia_modeset", "nvidia_drm", "nvidia_uvm")


def _fmt(val: Any, digits: int = 2) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{float(val):.{digits}f}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_int(val: Any) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{int(val):,}"
    except (TypeError, ValueError):
        return str(val)


def _delta_pct(base: Any, cur: Any) -> str:
    try:
        b = float(base)
        c = float(cur)
        if b == 0.0:
            return "N/A"
        return f"{((c - b) / b) * 100.0:+.1f}%"
    except (TypeError, ValueError):
        return "N/A"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    rank = (pct / 100.0) * (len(xs) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (rank - lo)


def parse_doom_json(path: Path) -> dict[str, Any] | None:
    """Compute summary metrics from a DOOM The Dark Ages built-in JSON file."""
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    frames = data.get("frames")
    if not isinstance(frames, list) or not frames:
        return None
    frame_ms = [float(f["frame"]) for f in frames if isinstance(f, dict) and isinstance(f.get("frame"), (int, float)) and f["frame"] > 0]
    gpu_ms = [float(f["gpu"]) for f in frames if isinstance(f, dict) and isinstance(f.get("gpu"), (int, float)) and f["gpu"] > 0]
    cpu_ms = [float(f["cpu"]) for f in frames if isinstance(f, dict) and isinstance(f.get("cpu"), (int, float)) and f["cpu"] > 0]
    if not frame_ms:
        return None

    total_s = sum(frame_ms) / 1000.0
    avg_fps = len(frame_ms) / total_s if total_s > 0 else None
    p99_ms = _percentile(frame_ms, 99.0)
    p999_ms = _percentile(frame_ms, 99.9)

    sorted_desc = sorted(frame_ms, reverse=True)
    n1 = max(1, int(math.ceil(len(sorted_desc) * 0.01)))
    n01 = max(1, int(math.ceil(len(sorted_desc) * 0.001)))
    low_1_fps = 1000.0 / (sum(sorted_desc[:n1]) / n1)
    low_01_fps = 1000.0 / (sum(sorted_desc[:n01]) / n01)

    gpu_avg_fps = (1000.0 / (sum(gpu_ms) / len(gpu_ms))) if gpu_ms else None
    cpu_avg_fps = (1000.0 / (sum(cpu_ms) / len(cpu_ms))) if cpu_ms else None

    date_obj = data.get("date") or {}
    stamp = ""
    if all(k in date_obj for k in ("year", "month", "day", "hour", "minute", "seconds")):
        try:
            stamp = dt.datetime(
                int(date_obj["year"]),
                int(date_obj["month"]),
                int(date_obj["day"]),
                int(date_obj["hour"]),
                int(date_obj["minute"]),
                int(date_obj["seconds"]),
                tzinfo=dt.timezone.utc,
            ).isoformat()
        except ValueError:
            stamp = ""

    return {
        "file": path.name,
        "date_utc": stamp,
        "frames": len(frame_ms),
        "avg_fps": round(avg_fps, 2) if avg_fps is not None else None,
        "low_1pct_fps": round(low_1_fps, 2),
        "low_01pct_fps": round(low_01_fps, 2),
        "p99_ms": round(p99_ms, 3) if p99_ms is not None else None,
        "p999_ms": round(p999_ms, 3) if p999_ms is not None else None,
        "gpu_avg_fps": round(gpu_avg_fps, 2) if gpu_avg_fps is not None else None,
        "cpu_avg_fps": round(cpu_avg_fps, 2) if cpu_avg_fps is not None else None,
    }


def _aggregate_doom_runs(entries: list[dict[str, Any]]) -> dict[str, Any]:
    if not entries:
        return {}

    def med(key: str) -> float | None:
        vals = [float(e[key]) for e in entries if isinstance(e.get(key), (int, float))]
        return _percentile(vals, 50.0)

    return {
        "n": len(entries),
        "avg_fps": med("avg_fps"),
        "low_1pct_fps": med("low_1pct_fps"),
        "low_01pct_fps": med("low_01pct_fps"),
        "p99_ms": med("p99_ms"),
        "p999_ms": med("p999_ms"),
        "gpu_avg_fps": med("gpu_avg_fps"),
        "cpu_avg_fps": med("cpu_avg_fps"),
    }


def load_doom_metrics(runs_dir: Path, labels: list[str], doom_dir: Path | None) -> dict[str, dict[str, Any]]:
    """Load per-label DOOM built-in JSON metrics from run dirs or Proton folder."""
    out: dict[str, dict[str, Any]] = {}
    for lbl in labels:
        lbl_doom_dir = runs_dir / lbl / "doom_tda_bench"
        if not lbl_doom_dir.is_dir():
            continue
        entries: list[dict[str, Any]] = []
        for jf in sorted(lbl_doom_dir.rglob("benchmark-*.json")):
            if any(part.startswith("warmup-") for part in jf.relative_to(lbl_doom_dir).parts):
                continue
            parsed = parse_doom_json(jf)
            if parsed:
                entries.append(parsed)
        if entries:
            out[lbl] = _aggregate_doom_runs(entries)

    # Also match Proton saved benchmark JSONs by run-meta timestamp window when absent inside run dir.
    if doom_dir and doom_dir.is_dir():
        raw_entries: list[tuple[dt.datetime, dict[str, Any]]] = []
        for jf in sorted(doom_dir.glob("benchmark-*.json")):
            parsed = parse_doom_json(jf)
            if not parsed or not parsed["date_utc"]:
                continue
            try:
                ts = dt.datetime.fromisoformat(parsed["date_utc"])
            except ValueError:
                continue
            raw_entries.append((ts, parsed))

        for lbl in labels:
            if lbl in out:
                continue
            lbl_doom_dir = runs_dir / lbl / "doom_tda_bench"
            if not lbl_doom_dir.is_dir():
                continue
            matched: list[dict[str, Any]] = []
            for run_sub in sorted(lbl_doom_dir.glob("run-*")):
                csv_files = list(run_sub.glob("DOOMTheDarkAges_*.csv"))
                run_ts: dt.datetime | None = None
                for cf in csv_files:
                    m = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})", cf.name)
                    if m:
                        run_ts = dt.datetime.strptime(
                            f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H-%M-%S"
                        ).replace(tzinfo=dt.timezone.utc)
                        break
                if run_ts is None:
                    continue
                best: tuple[float, dict[str, Any]] | None = None
                for jts, parsed in raw_entries:
                    diff = abs((jts - run_ts).total_seconds())
                    if diff <= 180.0 and (best is None or diff < best[0]):
                        best = (diff, parsed)
                if best:
                    matched.append(best[1])
            if matched:
                out[lbl] = _aggregate_doom_runs(matched)
    return out


def parse_moonlight_telemetry(path: Path) -> dict[str, Any]:
    """Extract Moonlight drop, decode, queue, render, and overflow stats."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    lines = data.get("moonlight_stats") or []
    if not isinstance(lines, list):
        lines = []
    res: dict[str, Any] = {
        "mode": data.get("mode", "N/A"),
        "net_drop_pct": None,
        "jitter_drop_pct": None,
        "net_latency_ms": None,
        "decode_ms": None,
        "queue_ms": None,
        "render_ms": None,
        "queue_overflows": 0,
    }
    patterns = {
        "net_drop_pct": r"Frames dropped by your network connection:\s*([0-9.]+)%",
        "jitter_drop_pct": r"Frames dropped due to network jitter:\s*([0-9.]+)%",
        "net_latency_ms": r"Average network latency:\s*([0-9.]+)\s*ms",
        "decode_ms": r"Average decoding time:\s*([0-9.]+)\s*ms",
        "queue_ms": r"Average frame queue delay:\s*([0-9.]+)\s*ms",
        "render_ms": r"Average rendering time.*?:\s*([0-9.]+)\s*ms",
    }
    for line in lines:
        s = str(line)
        if "Video decode unit queue overflow" in s:
            res["queue_overflows"] += 1
        for key, pat in patterns.items():
            m = re.search(pat, s)
            if m:
                res[key] = float(m.group(1))
    return res


def parse_proc_modules_bytes(path: Path) -> dict[str, int]:
    if not path.is_file():
        return {}
    out: dict[str, int] = {}
    for line in path.read_text(errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in TARGET_MODULES:
            try:
                out[parts[0]] = int(parts[1])
            except ValueError:
                continue
    return out


def load_module_bytes(runs_dir: Path, labels: list[str]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for lbl in labels:
        jpath = runs_dir / lbl / "modules.json"
        tpath = runs_dir / lbl / "proc-modules.txt"
        if jpath.is_file():
            try:
                d = json.loads(jpath.read_text())
                out[lbl] = {k: int(v) for k, v in d.items() if k in TARGET_MODULES}
                continue
            except (OSError, json.JSONDecodeError, ValueError, TypeError):
                pass
        if tpath.is_file():
            parsed = parse_proc_modules_bytes(tpath)
            if parsed:
                out[lbl] = parsed
    return out


def count_loc(repo_dir: Path) -> list[dict[str, Any]]:
    """Count Blood versus hand-written C/header LOC inside kernel/ and userspace/."""
    rows: list[dict[str, Any]] = []
    skip_dirs = {"build", "open-gpu-kernel-modules", "__pycache__", ".git", "conftest"}

    def count_file(p: Path) -> int:
        try:
            with p.open("r", errors="replace") as fh:
                return sum(1 for _ in fh)
        except OSError:
            return 0

    for root_name in ("kernel", "userspace"):
        root = repo_dir / root_name
        if not root.is_dir():
            continue
        for sub in sorted(root.iterdir()):
            if not sub.is_dir() or sub.name in skip_dirs:
                continue
            blood_loc = 0
            blood_files = 0
            c_loc = 0
            c_files = 0
            for p in sub.rglob("*"):
                if not p.is_file():
                    continue
                if any(part in skip_dirs for part in p.parts):
                    continue
                if p.name.endswith(".mod.c"):
                    continue
                if p.suffix == ".blood":
                    blood_loc += count_file(p)
                    blood_files += 1
                elif p.suffix in (".c", ".h"):
                    c_loc += count_file(p)
                    c_files += 1
            if blood_files or c_files:
                rows.append({
                    "component": f"{root_name}/{sub.name}",
                    "blood_files": blood_files,
                    "blood_loc": blood_loc,
                    "c_files": c_files,
                    "c_loc": c_loc,
                })
    return rows


def render_markdown(
    aggs: dict[str, dict[str, Any]],
    doom: dict[str, dict[str, Any]],
    moonlight: dict[str, dict[str, Any]],
    mod_bytes: dict[str, dict[str, int]],
    loc_rows: list[dict[str, Any]],
    missing_labels: list[str],
) -> str:
    labels = list(aggs.keys())
    lines: list[str] = ["# Forge RTX 5090 Final Benchmark Comparison", ""]
    if missing_labels:
        lines.append(f"Note: missing `aggregate.json` for label(s): {', '.join(f'`{m}`' for m in missing_labels)}.")
        lines.append("")

    # 1. Core aggregate.json side-by-side table.
    lines.append("## 1. Core Workload Matrix (`aggregate.json` medians)")
    lines.append("")
    if not labels:
        lines.append("No `aggregate.json` files found.")
    else:
        base_lbl = "stock" if "stock" in aggs else labels[0]
        profiles: list[str] = []
        for agg in aggs.values():
            for pid in agg.get("profiles", {}):
                if pid not in profiles:
                    profiles.append(pid)

        header = [
            "Profile",
            "Label",
            "Avg FPS",
            "1% Low",
            "0.1% Low",
            "p99 ms",
            "p99.9 ms",
            "Delta Avg vs " + base_lbl,
            "GPU W",
        ]
        lines.append("| " + " | ".join(header) + " |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for pid in profiles:
            base_fps = aggs.get(base_lbl, {}).get("profiles", {}).get(pid, {}).get("avg_fps", {}).get("median")
            for lbl in labels:
                p = aggs[lbl].get("profiles", {}).get(pid)
                if not p:
                    continue
                avg_fps = (p.get("avg_fps") if isinstance(p.get("avg_fps"), dict) else {}).get("median")
                d_avg = "baseline" if lbl == base_lbl else _delta_pct(base_fps, avg_fps)
                lines.append(
                    "| " + " | ".join([
                        f"`{pid}`",
                        f"`{lbl}`",
                        _fmt(avg_fps),
                        _fmt((p.get("low_1pct_fps") if isinstance(p.get("low_1pct_fps"), dict) else {}).get("median")),
                        _fmt((p.get("low_01pct_fps") if isinstance(p.get("low_01pct_fps"), dict) else {}).get("median")),
                        _fmt((p.get("frametime_p99_ms") if isinstance(p.get("frametime_p99_ms"), dict) else {}).get("median"), 3),
                        _fmt((p.get("frametime_p999_ms") if isinstance(p.get("frametime_p999_ms"), dict) else {}).get("median"), 3),
                        d_avg,
                        _fmt((p.get("power_w") if isinstance(p.get("power_w"), dict) else {}).get("median"), 1),
                    ]) + " |"
                )
    lines.append("")

    # 2. DOOM raw JSON table.
    lines.append("## 2. DOOM: The Dark Ages Raw Built-In JSON (`m2_hebeth`)")
    lines.append("")
    if not doom:
        lines.append("No DOOM raw benchmark JSON files matched.")
    else:
        lines.append("| Label | Runs | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | GPU Avg FPS | CPU Avg FPS |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for lbl, d in doom.items():
            lines.append(
                "| " + " | ".join([
                    f"`{lbl}`",
                    str(d.get("n", 0)),
                    _fmt(d.get("avg_fps")),
                    _fmt(d.get("low_1pct_fps")),
                    _fmt(d.get("low_01pct_fps")),
                    _fmt(d.get("p99_ms"), 3),
                    _fmt(d.get("p999_ms"), 3),
                    _fmt(d.get("gpu_avg_fps")),
                    _fmt(d.get("cpu_avg_fps")),
                ]) + " |"
            )
    lines.append("")

    # 3. Moonlight telemetry table.
    lines.append("## 3. Moonlight Live Stream Telemetry (`cp2077_ian_stream`)")
    lines.append("")
    if not moonlight:
        lines.append("No `stream-telemetry.json` files found.")
    else:
        lines.append("| Label | Mode | Net Drop % | Jitter Drop % | Net Latency ms | Decode ms | Queue Delay ms | Render ms | Queue Overflows |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for lbl, m in moonlight.items():
            lines.append(
                "| " + " | ".join([
                    f"`{lbl}`",
                    f"`{m.get('mode', 'N/A')}`",
                    _fmt(m.get("net_drop_pct")),
                    _fmt(m.get("jitter_drop_pct")),
                    _fmt(m.get("net_latency_ms"), 0),
                    _fmt(m.get("decode_ms")),
                    _fmt(m.get("queue_ms")),
                    _fmt(m.get("render_ms")),
                    _fmt_int(m.get("queue_overflows")),
                ]) + " |"
            )
    lines.append("")

    # 4. Resident module bytes table.
    lines.append("## 4. Kernel Module Resident Bytes (`/proc/modules`)")
    lines.append("")
    if not mod_bytes:
        lines.append("No per-label `modules.json` or `proc-modules.txt` snapshots found.")
    else:
        lines.append("| Label | `nvidia` (B) | `nvidia_modeset` (B) | `nvidia_drm` (B) | `nvidia_uvm` (B) | Total (B) |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for lbl, mb in mod_bytes.items():
            total = sum(mb.get(k, 0) for k in TARGET_MODULES)
            lines.append(
                "| " + " | ".join([
                    f"`{lbl}`",
                    _fmt_int(mb.get("nvidia")),
                    _fmt_int(mb.get("nvidia_modeset")),
                    _fmt_int(mb.get("nvidia_drm")),
                    _fmt_int(mb.get("nvidia_uvm")),
                    _fmt_int(total),
                ]) + " |"
            )
    lines.append("")

    # 5. Blood vs C LOC table.
    lines.append("## 5. Blood vs C Line Counts (excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`)")
    lines.append("")
    if not loc_rows:
        lines.append("No source files scanned.")
    else:
        lines.append("| Component | Blood Files | Blood LOC | C/H Files | C/H LOC |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        tot_bf = tot_bl = tot_cf = tot_cl = 0
        for r in loc_rows:
            tot_bf += r["blood_files"]
            tot_bl += r["blood_loc"]
            tot_cf += r["c_files"]
            tot_cl += r["c_loc"]
            lines.append(
                f"| `{r['component']}` | {r['blood_files']} | {_fmt_int(r['blood_loc'])} | "
                f"{r['c_files']} | {_fmt_int(r['c_loc'])} |"
            )
        lines.append(f"| **Total** | **{tot_bf}** | **{_fmt_int(tot_bl)}** | **{tot_cf}** | **{_fmt_int(tot_cl)}** |")
    lines.append("")
    return "\n".join(lines)


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        runs = root / "baseline" / "runs"
        for lbl, fps, p99, p999, power in (
            ("stock", 150.0, 9.0, 11.0, 410.0),
            ("final", 180.0, 7.5, 9.0, 445.0),
        ):
            d = runs / lbl
            (d / "cp2077_ian_stream").mkdir(parents=True)
            (d / "doom_tda_bench").mkdir(parents=True)
            agg = {
                "label": lbl,
                "profiles": {
                    "cp2077_ian_stream": {
                        "avg_fps": {"median": fps},
                        "low_1pct_fps": {"median": fps * 0.65},
                        "low_01pct_fps": {"median": fps * 0.45},
                        "frametime_p99_ms": {"median": p99},
                        "frametime_p999_ms": {"median": p999},
                        "power_w": {"median": power},
                    }
                },
            }
            (d / "aggregate.json").write_text(json.dumps(agg))
            st = {
                "mode": "4K120_AV1",
                "moonlight_stats": [
                    "00:01:00 - SDL Info (0): Video decode unit queue overflow",
                    "Frames dropped by your network connection: 0.00%",
                    "Frames dropped due to network jitter: 0.50%",
                    "Average network latency: 1 ms (variance: 0 ms)",
                    "Average decoding time: 3.10 ms",
                    "Average frame queue delay: 5.20 ms",
                    "Average rendering time (including monitor V-sync latency): 0.20 ms",
                ],
            }
            (d / "cp2077_ian_stream" / "stream-telemetry.json").write_text(json.dumps(st))
            doom_j = {
                "date": {"year": 2026, "month": 12, "day": 31, "hour": 18, "minute": 0, "seconds": 0},
                "frames": [{"frame": 10.0, "gpu": 9.5, "cpu": 4.0}] * 100,
            }
            (d / "doom_tda_bench" / "benchmark-2026-12-31-18-00-00.m2_hebeth.json").write_text(json.dumps(doom_j))
            (d / "modules.json").write_text(json.dumps({"nvidia": 16769024, "nvidia_modeset": 1642496, "nvidia_drm": 180224, "nvidia_uvm": 2068480}))

        comp_blood = root / "kernel" / "core"
        comp_blood.mkdir(parents=True)
        (comp_blood / "a.blood").write_text("fn a() {}\nfn b() {}\n")
        (comp_blood / "shim.c").write_text("int x;\n")

        aggs = {lbl: json.loads((runs / lbl / "aggregate.json").read_text()) for lbl in ("stock", "final")}
        doom = load_doom_metrics(runs, ["stock", "final"], None)
        ml = {lbl: parse_moonlight_telemetry(runs / lbl / "cp2077_ian_stream" / "stream-telemetry.json") for lbl in ("stock", "final")}
        mb = load_module_bytes(runs, ["stock", "final"])
        loc = count_loc(root)
        md = render_markdown(aggs, doom, ml, mb, loc, [])
        assert "+20.0%" in md
        assert "100.00" in md  # 10.0 ms DOOM frame = 100 FPS
        assert "16,769,024" in md
        assert "kernel/core" in md
        assert "—" not in md
        assert " - " not in md

    print("compare-final.py self-test: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render side-by-side Markdown comparison tables for forge-nv-blood")
    ap.add_argument("--runs-dir", default=str(DEFAULT_RUNS_DIR))
    ap.add_argument("--repo-dir", default=str(REPO_DIR))
    ap.add_argument("--labels", default=",".join(DEFAULT_LABELS))
    ap.add_argument("--doom-json-dir", default=str(DEFAULT_DOOM_DIR))
    ap.add_argument("--out", default="", help="Optional output Markdown file path (default stdout)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return run_self_test()

    runs_dir = Path(args.runs_dir)
    repo_dir = Path(args.repo_dir)
    labels = [x.strip() for x in args.labels.split(",") if x.strip()]
    doom_dir = Path(args.doom_json_dir) if args.doom_json_dir else None

    aggs: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    for lbl in labels:
        agg_path = runs_dir / lbl / "aggregate.json"
        if agg_path.is_file():
            aggs[lbl] = json.loads(agg_path.read_text())
        else:
            missing.append(lbl)

    doom = load_doom_metrics(runs_dir, labels, doom_dir)
    moonlight: dict[str, dict[str, Any]] = {}
    for lbl in labels:
        st_path = runs_dir / lbl / "cp2077_ian_stream" / "stream-telemetry.json"
        parsed = parse_moonlight_telemetry(st_path)
        if parsed:
            moonlight[lbl] = parsed

    mod_bytes = load_module_bytes(runs_dir, labels)
    loc_rows = count_loc(repo_dir)
    md = render_markdown(aggs, doom, moonlight, mod_bytes, loc_rows, missing)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md)
        print(f"Wrote {out_path}")
    else:
        print(md, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
