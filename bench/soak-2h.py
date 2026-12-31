#!/usr/bin/env python3
"""Continuous GPU, kernel driver, and zero-copy NVENC soak harness for Forge.

Samples GPU telemetry, kernel module sizes, slabinfo kmalloc totals,
/proc/driver/forge-nv* stats, dmesg error deltas, and optional forge-nvenc
live JSON stats at a fixed interval into JSONL plus a summary JSON with a
strict PASS/FAIL verdict.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = REPO_DIR / "baseline" / "runs" / "stage4-soak"
TARGET_MODULES = ("nvidia", "nvidia_modeset", "nvidia_drm", "nvidia_uvm")

DMESG_WARN_RE = re.compile(
    r"(\bXid\b|NVRM:\s*Xid|GPU has fallen off the bus|\bOops\b|BUG:|WARNING:|Call Trace:|"
    r"kernel panic|general protection fault|\bsegfault\b|\bKASAN\b|hung task|soft lockup|"
    r"hard lockup|rcu_sched self-detected|slab corruption|list_del corruption)",
    re.IGNORECASE,
)
DMESG_CRITICAL_RE = re.compile(
    r"(\bXid\b|NVRM:\s*Xid|GPU has fallen off the bus|\bOops\b|BUG:|kernel panic|"
    r"general protection fault|\bKASAN\b|hung task|soft lockup|hard lockup|"
    r"slab corruption|list_del corruption)",
    re.IGNORECASE,
)

_STOP_REQUESTED = False


def _handle_stop(_signum: int, _frame: Any) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _to_number(raw: str) -> int | float | str:
    s = raw.strip()
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    try:
        return float(s)
    except ValueError:
        return s


def parse_nvidia_smi(text: str) -> dict[str, Any]:
    """Parse one CSV line from nvidia-smi --format=csv,noheader,nounits."""
    line = text.strip().splitlines()[0] if text.strip() else ""
    if not line:
        return {}
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 10:
        return {"raw": line}

    def num(s: str) -> float | int | None:
        if not s or s.upper() in ("[N/A]", "N/A", "[NOT SUPPORTED]", "UNKNOWN"):
            return None
        val = _to_number(s)
        return val if isinstance(val, (int, float)) else None

    return {
        "temp_c": num(parts[0]),
        "power_w": num(parts[1]),
        "clock_gr_mhz": num(parts[2]),
        "clock_mem_mhz": num(parts[3]),
        "vram_used_mib": num(parts[4]),
        "util_gpu_pct": num(parts[5]),
        "util_enc_pct": num(parts[6]),
        "pstate": parts[7] if parts[7] else None,
        "pcie_gen": num(parts[8]),
        "pcie_width": num(parts[9]),
    }


def parse_proc_modules(text: str, targets: tuple[str, ...] = TARGET_MODULES) -> dict[str, Any]:
    """Extract resident byte sizes for NVIDIA kernel modules from /proc/modules."""
    sizes: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in targets:
            try:
                sizes[parts[0]] = int(parts[1])
            except ValueError:
                continue
    return {
        "modules": sizes,
        "total_bytes": sum(sizes.values()),
    }


def parse_slabinfo(text: str) -> dict[str, Any]:
    """Aggregate kmalloc-* slab usage from /proc/slabinfo."""
    caches: dict[str, dict[str, int]] = {}
    total_active_bytes = 0
    total_num_bytes = 0
    total_active_objs = 0
    for line in text.splitlines():
        if not line.startswith("kmalloc-"):
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        name = parts[0]
        try:
            active_objs = int(parts[1])
            num_objs = int(parts[2])
            objsize = int(parts[3])
        except ValueError:
            continue
        caches[name] = {
            "active_objs": active_objs,
            "num_objs": num_objs,
            "objsize": objsize,
            "active_bytes": active_objs * objsize,
        }
        total_active_objs += active_objs
        total_active_bytes += active_objs * objsize
        total_num_bytes += num_objs * objsize
    return {
        "kmalloc_active_objs": total_active_objs,
        "kmalloc_active_bytes": total_active_bytes,
        "kmalloc_num_bytes": total_num_bytes,
        "kmalloc_caches": caches,
    }


def parse_kv_proc(text: str) -> dict[str, int | float | str]:
    """Parse procfs files formatted as `key value` or `key: value`."""
    out: dict[str, int | float | str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            k, v = line.split(":", 1)
        else:
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            k, v = parts
        out[k.strip()] = _to_number(v.strip())
    return out


def parse_dmesg_counts(text: str) -> dict[str, Any]:
    """Count warning/error and critical Xid/oops lines in kernel log text."""
    warn_hits = 0
    crit_hits = 0
    tail_crit: list[str] = []
    for line in text.splitlines():
        if DMESG_WARN_RE.search(line):
            warn_hits += 1
        if DMESG_CRITICAL_RE.search(line):
            crit_hits += 1
            tail_crit.append(line.strip()[:240])
    return {
        "warn_count": warn_hits,
        "critical_count": crit_hits,
        "last_critical": tail_crit[-5:],
    }


def parse_nvenc_stats(raw: str | dict[str, Any]) -> dict[str, Any]:
    """Extract key forge-nvenc telemetry fields from JSON text or dict."""
    if isinstance(raw, str):
        line = ""
        for cand in reversed(raw.strip().splitlines()):
            if cand.strip().startswith("{"):
                line = cand.strip()
                break
        if not line:
            return {}
        data = json.loads(line)
    else:
        data = raw
    keys = (
        "ok",
        "codec",
        "out_bit_depth",
        "width",
        "height",
        "fps",
        "bitrate_mbps",
        "frames",
        "encode_avg_ms",
        "encode_p50_ms",
        "encode_p99_ms",
        "encode_max_ms",
        "p2b_avg_ms",
        "p2b_p50_ms",
        "p2b_p99_ms",
        "p2b_max_ms",
        "frames_overwritten",
        "frames_skipped_pace",
    )
    return {k: data[k] for k in keys if k in data}


def linear_slope_per_hour(points: list[tuple[float, float]]) -> float | None:
    """Compute OLS linear regression slope converted from units/sec to units/hour."""
    if len(points) < 2:
        return None
    n = len(points)
    mean_t = sum(p[0] for p in points) / n
    mean_y = sum(p[1] for p in points) / n
    denom = sum((p[0] - mean_t) ** 2 for p in points)
    if denom <= 0.0:
        return None
    num = sum((p[0] - mean_t) * (p[1] - mean_y) for p in points)
    return (num / denom) * 3600.0


def percentile(values: list[float], pct: float) -> float | None:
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
    frac = rank - lo
    return xs[lo] + (xs[hi] - xs[lo]) * frac


def _run_cmd(cmd: list[str], timeout_s: int = 8) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _read_text(path: Path) -> str | None:
    try:
        if path.is_file():
            return path.read_text(errors="replace")
    except OSError:
        return None
    return None


def _read_slabinfo() -> str:
    txt = _read_text(Path("/proc/slabinfo"))
    if txt:
        return txt
    rc, out = _run_cmd(["sudo", "-n", "cat", "/proc/slabinfo"], timeout_s=5)
    return out if rc == 0 else ""


def _read_kernel_log() -> tuple[str, str]:
    rc, out = _run_cmd(["sudo", "-n", "dmesg"], timeout_s=8)
    if rc == 0 and out:
        return "sudo-dmesg", out
    rc, out = _run_cmd(["journalctl", "-k", "--no-pager", "-q"], timeout_s=8)
    if rc == 0 and out:
        return "journalctl-k", out
    return "unavailable", ""


def read_fps_log(path: Path) -> list[tuple[float, float, float]]:
    """Read optional FPS/frametime log entries as (elapsed_s, fps, frametime_ms)."""
    rows: list[tuple[float, float, float]] = []
    if not path.is_file():
        return rows
    t0: float | None = None
    idx = 0
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            ft = obj.get("frametime_ms")
            fps = obj.get("fps")
            if ft is None and isinstance(fps, (int, float)) and fps > 0:
                ft = 1000.0 / float(fps)
            if fps is None and isinstance(ft, (int, float)) and ft > 0:
                fps = 1000.0 / float(ft)
            el = obj.get("elapsed_s")
            if el is None:
                el = float(idx)
            if isinstance(fps, (int, float)) and isinstance(ft, (int, float)):
                rows.append((float(el), float(fps), float(ft)))
                idx += 1
            continue
        if line.lower().startswith("fps,") or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            try:
                fps = float(parts[0])
                ft = float(parts[1])
            except ValueError:
                continue
            el = float(idx)
            if len(parts) >= 12:
                try:
                    ts = float(parts[11])
                    if t0 is None:
                        t0 = ts
                    el = (ts - t0) / 1e6 if ts > 1e6 else ts - t0
                except ValueError:
                    pass
            if fps > 0 and ft > 0:
                rows.append((el, fps, ft))
                idx += 1
    return rows


def collect_sample(
    elapsed_s: float,
    phase: str,
    target_mode: str,
    dmesg_baseline: dict[str, int],
    nvenc_stats_path: Path | None,
    nvenc_cmd: list[str] | None,
    moonlight_skipped: bool,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Collect a single telemetry snapshot."""
    sample: dict[str, Any] = {
        "ts": _utc_now(),
        "elapsed_s": round(elapsed_s, 3),
        "phase": phase,
        "target_mode": target_mode,
        "moonlight_skipped": moonlight_skipped,
    }

    if dry_run:
        sample["gpu"] = {
            "temp_c": 52.0,
            "power_w": 180.0 if "120" in target_mode else 240.0,
            "clock_gr_mhz": 2880,
            "clock_mem_mhz": 14001,
            "vram_used_mib": 4096.0,
            "util_gpu_pct": 85.0,
            "util_enc_pct": 16.0 if "120" in target_mode else 32.0,
            "pstate": "P0",
            "pcie_gen": 5,
            "pcie_width": 16,
        }
        sample["kernel_modules"] = {
            "modules": {
                "nvidia": 16769024,
                "nvidia_modeset": 1642496,
                "nvidia_drm": 180224,
                "nvidia_uvm": 2068480,
            },
            "total_bytes": 20660224,
        }
        sample["slabinfo"] = {
            "kmalloc_active_objs": 12000,
            "kmalloc_active_bytes": 6291456,
            "kmalloc_num_bytes": 8388608,
        }
        sample["forge_nv"] = {
            "stats": {"ioctl_total": 1000, "bar1_rejected": 0},
            "gsp_rpc": None,
            "vram_fifo": None,
        }
        sample["forge_nv_modeset"] = {"ref_slab_used": 34, "ref_slab_peak": 34}
        sample["dmesg"] = {
            "source": "dry-run",
            "warn_count": 0,
            "critical_count": 0,
            "warn_delta": 0,
            "critical_delta": 0,
            "last_critical": [],
        }
        sample["nvenc"] = {
            "ok": True,
            "encode_avg_ms": 1.62,
            "p2b_p50_ms": 4.20,
            "p2b_p99_ms": 5.10,
            "frames_overwritten": 0,
            "frames_skipped_pace": 0,
        }
        return sample

    rc, smi_out = _run_cmd(
        [
            "nvidia-smi",
            "--query-gpu=temperature.gpu,power.draw,clocks.current.graphics,"
            "clocks.current.memory,memory.used,utilization.gpu,utilization.encoder,"
            "pstate,pcie.link.gen.current,pcie.link.width.current",
            "--format=csv,noheader,nounits",
        ]
    )
    sample["gpu"] = parse_nvidia_smi(smi_out) if rc == 0 else {}

    mod_txt = _read_text(Path("/proc/modules")) or ""
    sample["kernel_modules"] = parse_proc_modules(mod_txt)

    slab_data = parse_slabinfo(_read_slabinfo())
    slab_data.pop("kmalloc_caches", None)
    sample["slabinfo"] = slab_data

    forge_stats_txt = _read_text(Path("/proc/driver/forge-nv/stats"))
    gsp_rpc_txt = _read_text(Path("/proc/driver/forge-nv/gsp_rpc"))
    vram_fifo_txt = _read_text(Path("/proc/driver/forge-nv/vram_fifo"))
    sample["forge_nv"] = {
        "stats": parse_kv_proc(forge_stats_txt) if forge_stats_txt else None,
        "gsp_rpc": parse_kv_proc(gsp_rpc_txt) if gsp_rpc_txt else None,
        "vram_fifo": parse_kv_proc(vram_fifo_txt) if vram_fifo_txt else None,
    }

    modeset_txt = _read_text(Path("/proc/driver/forge-nv-modeset"))
    sample["forge_nv_modeset"] = parse_kv_proc(modeset_txt) if modeset_txt else None

    log_src, log_txt = _read_kernel_log()
    dcounts = parse_dmesg_counts(log_txt)
    sample["dmesg"] = {
        "source": log_src,
        "warn_count": dcounts["warn_count"],
        "critical_count": dcounts["critical_count"],
        "warn_delta": dcounts["warn_count"] - dmesg_baseline.get("warn_count", dcounts["warn_count"]),
        "critical_delta": dcounts["critical_count"] - dmesg_baseline.get("critical_count", dcounts["critical_count"]),
        "last_critical": dcounts["last_critical"],
    }

    nvenc_data: dict[str, Any] = {}
    if nvenc_stats_path is not None:
        raw_nv = _read_text(nvenc_stats_path)
        if raw_nv:
            try:
                nvenc_data = parse_nvenc_stats(raw_nv)
            except json.JSONDecodeError:
                nvenc_data = {"parse_error": True}
    elif nvenc_cmd:
        rc_nv, out_nv = _run_cmd(nvenc_cmd, timeout_s=5)
        if rc_nv == 0 and out_nv:
            try:
                nvenc_data = parse_nvenc_stats(out_nv)
            except json.JSONDecodeError:
                nvenc_data = {"parse_error": True}
    sample["nvenc"] = nvenc_data or None
    return sample


def _stats_block(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "min": None, "median": None, "mean": None, "max": None, "p99": None}
    return {
        "n": len(values),
        "min": round(min(values), 3),
        "median": round(percentile(values, 50.0) or 0.0, 3),
        "mean": round(sum(values) / len(values), 3),
        "max": round(max(values), 3),
        "p99": round(percentile(values, 99.0) or 0.0, 3),
    }


def evaluate_soak(
    samples: list[dict[str, Any]],
    fps_rows: list[tuple[float, float, float]],
    split_s: float,
    thresholds: dict[str, float | int],
) -> dict[str, Any]:
    """Compute leak slopes, phase comparison, and strict PASS/FAIL verdict."""
    reasons: list[str] = []
    if not samples:
        return {
            "verdict": "FAIL",
            "reasons": ["no_samples_collected"],
            "sample_count": 0,
        }

    vram_pts: list[tuple[float, float]] = []
    kmalloc_pts: list[tuple[float, float]] = []
    slab_used_vals: list[int] = []
    slab_peak_vals: list[int] = []
    rss_vals: list[int] = []
    temps: list[float] = []
    powers: list[float] = []
    clocks: list[float] = []
    nvenc_enc_avg: list[float] = []
    nvenc_p2b_p99: list[float] = []
    nvenc_overwritten_vals: list[int] = []
    nvenc_skipped_vals: list[int] = []

    for s in samples:
        el = float(s.get("elapsed_s", 0.0))
        gpu = s.get("gpu") or {}
        if isinstance(gpu.get("vram_used_mib"), (int, float)):
            vram_pts.append((el, float(gpu["vram_used_mib"])))
        if isinstance(gpu.get("temp_c"), (int, float)):
            temps.append(float(gpu["temp_c"]))
        if isinstance(gpu.get("power_w"), (int, float)):
            powers.append(float(gpu["power_w"]))
        if isinstance(gpu.get("clock_gr_mhz"), (int, float)):
            clocks.append(float(gpu["clock_gr_mhz"]))

        slab = s.get("slabinfo") or {}
        if isinstance(slab.get("kmalloc_active_bytes"), (int, float)) and slab["kmalloc_active_bytes"] > 0:
            kmalloc_pts.append((el, float(slab["kmalloc_active_bytes"]) / (1024.0 * 1024.0)))

        ms = s.get("forge_nv_modeset") or {}
        if isinstance(ms.get("ref_slab_used"), int):
            slab_used_vals.append(ms["ref_slab_used"])
        if isinstance(ms.get("ref_slab_peak"), int):
            slab_peak_vals.append(ms["ref_slab_peak"])

        km = s.get("kernel_modules") or {}
        if isinstance(km.get("total_bytes"), int) and km["total_bytes"] > 0:
            rss_vals.append(km["total_bytes"])

        nv = s.get("nvenc") or {}
        if isinstance(nv.get("encode_avg_ms"), (int, float)):
            nvenc_enc_avg.append(float(nv["encode_avg_ms"]))
        if isinstance(nv.get("p2b_p99_ms"), (int, float)):
            nvenc_p2b_p99.append(float(nv["p2b_p99_ms"]))
        if isinstance(nv.get("frames_overwritten"), int):
            nvenc_overwritten_vals.append(nv["frames_overwritten"])
        if isinstance(nv.get("frames_skipped_pace"), int):
            nvenc_skipped_vals.append(nv["frames_skipped_pace"])

    # Steady-state slice trims initial 2 warmup samples when enough points exist.
    steady_vram_pts = vram_pts[2:] if len(vram_pts) >= 6 else vram_pts
    vram_slope = linear_slope_per_hour(steady_vram_pts)
    kmalloc_slope = linear_slope_per_hour(kmalloc_pts[2:] if len(kmalloc_pts) >= 6 else kmalloc_pts)

    ref_slab_delta = (slab_used_vals[-1] - slab_used_vals[0]) if len(slab_used_vals) >= 2 else 0
    ref_slab_peak = max(slab_peak_vals) if slab_peak_vals else None
    kernel_rss_delta = (rss_vals[-1] - rss_vals[0]) if len(rss_vals) >= 2 else 0

    max_warn_delta = max(int((s.get("dmesg") or {}).get("warn_delta", 0)) for s in samples)
    max_crit_delta = max(int((s.get("dmesg") or {}).get("critical_delta", 0)) for s in samples)
    dmesg_source = (samples[-1].get("dmesg") or {}).get("source", "unknown")

    hour1_fps = [r[1] for r in fps_rows if r[0] < split_s]
    hour2_fps = [r[1] for r in fps_rows if r[0] >= split_s]
    hour1_ft = [r[2] for r in fps_rows if r[0] < split_s]
    hour2_ft = [r[2] for r in fps_rows if r[0] >= split_s]

    phase_cmp: dict[str, Any] = {
        "source_rows": len(fps_rows),
        "hour1_avg_fps": round(sum(hour1_fps) / len(hour1_fps), 2) if hour1_fps else None,
        "hour2_avg_fps": round(sum(hour2_fps) / len(hour2_fps), 2) if hour2_fps else None,
        "hour1_p99_ms": round(percentile(hour1_ft, 99.0) or 0.0, 3) if hour1_ft else None,
        "hour2_p99_ms": round(percentile(hour2_ft, 99.0) or 0.0, 3) if hour2_ft else None,
        "fps_change_pct": None,
        "p99_change_pct": None,
    }
    if phase_cmp["hour1_avg_fps"] and phase_cmp["hour2_avg_fps"]:
        phase_cmp["fps_change_pct"] = round(
            ((phase_cmp["hour2_avg_fps"] - phase_cmp["hour1_avg_fps"]) / phase_cmp["hour1_avg_fps"]) * 100.0,
            2,
        )
    if phase_cmp["hour1_p99_ms"] and phase_cmp["hour2_p99_ms"]:
        phase_cmp["p99_change_pct"] = round(
            ((phase_cmp["hour2_p99_ms"] - phase_cmp["hour1_p99_ms"]) / phase_cmp["hour1_p99_ms"]) * 100.0,
            2,
        )

    if vram_slope is not None and vram_slope > float(thresholds["max_vram_slope_mib_hr"]):
        reasons.append(
            f"vram_leak_slope {vram_slope:.2f} MiB/hr > {thresholds['max_vram_slope_mib_hr']}"
        )
    if ref_slab_delta > int(thresholds["max_slab_delta"]):
        reasons.append(f"ref_slab_used delta {ref_slab_delta} > {thresholds['max_slab_delta']}")
    if kernel_rss_delta > int(thresholds["max_kernel_rss_delta_bytes"]):
        reasons.append(
            f"kernel_rss_delta {kernel_rss_delta} B > {thresholds['max_kernel_rss_delta_bytes']} B"
        )
    if max_crit_delta > 0:
        reasons.append(f"dmesg_critical_delta {max_crit_delta} > 0")
    if max_warn_delta > int(thresholds["allow_dmesg_delta"]):
        reasons.append(f"dmesg_warn_delta {max_warn_delta} > {thresholds['allow_dmesg_delta']}")
    if (
        phase_cmp["fps_change_pct"] is not None
        and phase_cmp["fps_change_pct"] < -abs(float(thresholds["max_fps_drop_pct"]))
    ):
        reasons.append(
            f"hour2_fps_drop {phase_cmp['fps_change_pct']}% < -{abs(float(thresholds['max_fps_drop_pct']))}%"
        )
    if (
        phase_cmp["p99_change_pct"] is not None
        and phase_cmp["p99_change_pct"] > abs(float(thresholds["max_p99_regression_pct"]))
    ):
        reasons.append(
            f"hour2_p99_regression +{phase_cmp['p99_change_pct']}% > +{abs(float(thresholds['max_p99_regression_pct']))}%"
        )

    return {
        "verdict": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
        "sample_count": len(samples),
        "duration_s": round(float(samples[-1]["elapsed_s"]) - float(samples[0]["elapsed_s"]), 2),
        "thresholds": thresholds,
        "leaks": {
            "vram_slope_mib_hr": round(vram_slope, 3) if vram_slope is not None else None,
            "vram_start_mib": vram_pts[0][1] if vram_pts else None,
            "vram_end_mib": vram_pts[-1][1] if vram_pts else None,
            "kmalloc_slope_mib_hr": round(kmalloc_slope, 3) if kmalloc_slope is not None else None,
            "ref_slab_used_start": slab_used_vals[0] if slab_used_vals else None,
            "ref_slab_used_end": slab_used_vals[-1] if slab_used_vals else None,
            "ref_slab_used_delta": ref_slab_delta,
            "ref_slab_peak": ref_slab_peak,
            "kernel_rss_start_bytes": rss_vals[0] if rss_vals else None,
            "kernel_rss_end_bytes": rss_vals[-1] if rss_vals else None,
            "kernel_rss_delta_bytes": kernel_rss_delta,
        },
        "dmesg": {
            "source": dmesg_source,
            "warn_delta": max_warn_delta,
            "critical_delta": max_crit_delta,
            "last_critical": (samples[-1].get("dmesg") or {}).get("last_critical", []),
        },
        "gpu": {
            "temp_c": _stats_block(temps),
            "power_w": _stats_block(powers),
            "clock_gr_mhz": _stats_block(clocks),
        },
        "nvenc": {
            "encode_avg_ms": _stats_block(nvenc_enc_avg),
            "p2b_p99_ms": _stats_block(nvenc_p2b_p99),
            "frames_overwritten_last": nvenc_overwritten_vals[-1] if nvenc_overwritten_vals else None,
            "frames_skipped_pace_last": nvenc_skipped_vals[-1] if nvenc_skipped_vals else None,
        },
        "phase_comparison": phase_cmp,
    }


def _run_phase_hook(cmd_tmpl: str, phase: str, fps: int, bitrate: int, out_dir: Path) -> None:
    cmd = cmd_tmpl.format(phase=phase, fps=fps, bitrate=bitrate, out_dir=str(out_dir))
    subprocess.run(cmd, shell=True, check=False)


def run_self_test() -> int:
    smi = parse_nvidia_smi("61.50, 442.10, 2895, 14001, 11234, 96, 16, P0, 5, 16\n")
    assert smi["temp_c"] == 61.5 and smi["vram_used_mib"] == 11234 and smi["pcie_gen"] == 5

    mods = parse_proc_modules(
        "nvidia 16769024 94 nvidia_modeset, - Live 0x0\n"
        "nvidia_modeset 1642496 7 nvidia_drm, - Live 0x0\n"
        "unrelated 4096 0 - Live 0x0\n"
    )
    assert mods["total_bytes"] == 16769024 + 1642496

    slab = parse_slabinfo(
        "slabinfo - version: 2.1\n"
        "kmalloc-64 100 128 64 64 1 : tunables 0 0 0 : slabdata 2 2 0\n"
        "kmalloc-1k 10 16 1024 16 4 : tunables 0 0 0 : slabdata 1 1 0\n"
    )
    assert slab["kmalloc_active_bytes"] == 100 * 64 + 10 * 1024

    ms = parse_kv_proc("ref_slab_used: 34\nref_slab_peak: 36\n")
    assert ms["ref_slab_used"] == 34 and ms["ref_slab_peak"] == 36

    fnv = parse_kv_proc("ioctl_total 2039864\nbar1_rejected 0\n")
    assert fnv["ioctl_total"] == 2039864 and fnv["bar1_rejected"] == 0

    dc = parse_dmesg_counts("ok line\nNVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.\nWARNING: test\n")
    assert dc["warn_count"] == 2 and dc["critical_count"] == 1

    nv = parse_nvenc_stats(
        '{"ok":true,"encode_avg_ms":1.58,"p2b_p50_ms":4.1,"p2b_p99_ms":4.9,'
        '"frames_overwritten":3,"frames_skipped_pace":1}'
    )
    assert nv["frames_overwritten"] == 3 and nv["frames_skipped_pace"] == 1

    thresholds = {
        "max_vram_slope_mib_hr": 10.0,
        "max_slab_delta": 4,
        "max_kernel_rss_delta_bytes": 65536,
        "max_fps_drop_pct": 5.0,
        "max_p99_regression_pct": 5.0,
        "allow_dmesg_delta": 0,
    }

    ok_samples = [
        collect_sample(
            i * 300.0,
            "phase1" if i < 2 else "phase2",
            "4K120" if i < 2 else "4K240",
            {"warn_count": 0, "critical_count": 0},
            None,
            None,
            True,
            dry_run=True,
        )
        for i in range(6)
    ]
    ok_fps = [(i * 300.0, 160.0, 6.25) for i in range(6)]
    res_ok = evaluate_soak(ok_samples, ok_fps, split_s=600.0, thresholds=thresholds)
    assert res_ok["verdict"] == "PASS", res_ok

    bad_samples = json.loads(json.dumps(ok_samples))
    for i, s in enumerate(bad_samples):
        s["gpu"]["vram_used_mib"] = 4096.0 + i * 25.0
        s["forge_nv_modeset"]["ref_slab_used"] = 34 + i * 3
        s["kernel_modules"]["total_bytes"] += i * 100000
    bad_samples[-1]["dmesg"]["critical_delta"] = 1
    bad_samples[-1]["dmesg"]["warn_delta"] = 1
    bad_fps = [(0.0, 160.0, 6.0), (100.0, 160.0, 6.0), (700.0, 140.0, 7.5), (900.0, 140.0, 7.5)]
    res_bad = evaluate_soak(bad_samples, bad_fps, split_s=600.0, thresholds=thresholds)
    assert res_bad["verdict"] == "FAIL"
    assert len(res_bad["reasons"]) >= 5, res_bad["reasons"]

    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as tf:
        tf.write('{"elapsed_s": 0.0, "fps": 120.0, "frametime_ms": 8.33}\n')
        tf.write('{"elapsed_s": 10.0, "fps": 125.0, "frametime_ms": 8.00}\n')
        tmp_path = Path(tf.name)
    try:
        rows = read_fps_log(tmp_path)
        assert len(rows) == 2 and rows[1][1] == 125.0
    finally:
        tmp_path.unlink(missing_ok=True)

    print("soak-2h.py self-test: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Forge 2-hour continuous GPU/kernel soak harness")
    ap.add_argument("--duration-min", type=float, default=120.0)
    ap.add_argument("--split-min", type=float, default=60.0, help="Switch 4K120 to 4K240 at this minute")
    ap.add_argument("--interval-s", type=float, default=5.0)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--dry-run", action="store_true", help="Run synthetic sampling pass without live GPU load")
    ap.add_argument("--skip-moonlight", action="store_true", help="Run local soak without Moonlight client")
    ap.add_argument("--phase1-mode", default="4K120_10bit_HDR_AV1")
    ap.add_argument("--phase2-mode", default="4K240_10bit_HDR_AV1")
    ap.add_argument("--phase-hook-cmd", default="", help="Optional shell hook with {phase} {fps} {bitrate} {out_dir}")
    ap.add_argument("--nvenc-stats", default="", help="Optional live forge-nvenc JSON stats file path")
    ap.add_argument("--nvenc-cmd", default="", help="Optional command returning forge-nvenc JSON line")
    ap.add_argument("--fps-log", default="", help="Optional FPS/frametime CSV or JSONL for phase comparison")
    ap.add_argument("--max-vram-slope-mib-hr", type=float, default=10.0)
    ap.add_argument("--max-slab-delta", type=int, default=4)
    ap.add_argument("--max-kernel-rss-delta-bytes", type=int, default=65536)
    ap.add_argument("--max-fps-drop-pct", type=float, default=5.0)
    ap.add_argument("--max-p99-regression-pct", type=float, default=5.0)
    ap.add_argument("--allow-dmesg-delta", type=int, default=0)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return run_self_test()

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "samples.jsonl"
    summary_path = out_dir / "summary.json"

    thresholds = {
        "max_vram_slope_mib_hr": args.max_vram_slope_mib_hr,
        "max_slab_delta": args.max_slab_delta,
        "max_kernel_rss_delta_bytes": args.max_kernel_rss_delta_bytes,
        "max_fps_drop_pct": args.max_fps_drop_pct,
        "max_p99_regression_pct": args.max_p99_regression_pct,
        "allow_dmesg_delta": args.allow_dmesg_delta,
    }

    nvenc_stats_path = Path(args.nvenc_stats) if args.nvenc_stats else None
    nvenc_cmd = args.nvenc_cmd.split() if args.nvenc_cmd else None
    fps_log_path = Path(args.fps_log) if args.fps_log else None

    duration_s = max(0.0, args.duration_min * 60.0)
    split_s = args.split_min * 60.0 if args.split_min > 0 else duration_s + 1.0

    if args.dry_run:
        dmesg_baseline = {"warn_count": 0, "critical_count": 0}
        samples = [
            collect_sample(0.0, "phase1", args.phase1_mode, dmesg_baseline, nvenc_stats_path, nvenc_cmd, args.skip_moonlight, True),
            collect_sample(max(split_s, 10.0), "phase2", args.phase2_mode, dmesg_baseline, nvenc_stats_path, nvenc_cmd, args.skip_moonlight, True),
        ]
        with jsonl_path.open("w") as fh:
            for s in samples:
                fh.write(json.dumps(s) + "\n")
        summary = evaluate_soak(samples, [], split_s, thresholds)
        summary.update({
            "dry_run": True,
            "skip_moonlight": args.skip_moonlight,
            "out_dir": str(out_dir),
            "samples_jsonl": str(jsonl_path),
        })
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2))
        return 0

    _, base_log_txt = _read_kernel_log()
    dmesg_baseline = parse_dmesg_counts(base_log_txt)

    samples: list[dict[str, Any]] = []
    start_mono = time.monotonic()
    current_phase = ""

    with jsonl_path.open("w") as fh:
        while not _STOP_REQUESTED:
            elapsed_s = time.monotonic() - start_mono
            if elapsed_s >= duration_s and samples:
                break
            phase = "phase1" if elapsed_s < split_s else "phase2"
            target_mode = args.phase1_mode if phase == "phase1" else args.phase2_mode
            if phase != current_phase:
                current_phase = phase
                if args.phase_hook_cmd:
                    fps = 120 if phase == "phase1" else 240
                    br = 80 if phase == "phase1" else 100
                    _run_phase_hook(args.phase_hook_cmd, phase, fps, br, out_dir)

            sample = collect_sample(
                elapsed_s=elapsed_s,
                phase=phase,
                target_mode=target_mode,
                dmesg_baseline=dmesg_baseline,
                nvenc_stats_path=nvenc_stats_path,
                nvenc_cmd=nvenc_cmd,
                moonlight_skipped=args.skip_moonlight,
                dry_run=False,
            )
            samples.append(sample)
            fh.write(json.dumps(sample) + "\n")
            fh.flush()

            if elapsed_s >= duration_s:
                break
            sleep_s = max(0.2, min(args.interval_s, duration_s - (time.monotonic() - start_mono)))
            time.sleep(sleep_s)

    fps_rows = read_fps_log(fps_log_path) if fps_log_path else []
    summary = evaluate_soak(samples, fps_rows, split_s, thresholds)
    summary.update({
        "dry_run": False,
        "interrupted": _STOP_REQUESTED,
        "skip_moonlight": args.skip_moonlight,
        "phase1_mode": args.phase1_mode,
        "phase2_mode": args.phase2_mode,
        "split_min": args.split_min,
        "interval_s": args.interval_s,
        "started_at": samples[0]["ts"] if samples else _utc_now(),
        "finished_at": _utc_now(),
        "samples_jsonl": str(jsonl_path),
    })
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Soak verdict: {summary['verdict']} ({summary['sample_count']} samples) -> {summary_path}")
    if summary["reasons"]:
        for r in summary["reasons"]:
            print(f"  FAIL: {r}", file=sys.stderr)
    return 0 if summary["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
