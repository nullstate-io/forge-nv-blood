#!/usr/bin/env python3
"""Read-only invariant verifier for forge-nv-blood procfs telemetry.

Checks:
  - /proc/driver/forge-nv/stats
  - /proc/driver/forge-nv/gsp_rpc       (Stage 2B)
  - /proc/driver/forge-nv/vram_fifo     (Stage 2B)
  - /proc/driver/forge-nv-modeset       (file or directory)

In Stage 2A mode (default), missing Stage 2B files are reported as ABSENT.
Pass --require-stage2b to fail closed if any Stage 2B file is missing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_PROC_ROOT = Path("/proc/driver")
DEFAULT_AFFINITY_PARAM = Path("/sys/module/nvidia/parameters/forge_affinity_cpus")

# Removed uncomputable/synthetic telemetry fields (audit M-2): never required.
REMOVED_UNCOMPUTABLE_FIELDS = (
    "vram_free_calls",
    "vram_bytes_tracked",
    "init_done_seen",
    "gsp_state_tag",
    "wpr2_verified",
    "bad_csum",
)

KV_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.]*)\s*[:=]?\s+(-?\d+)\s*$")


def affinity_param_state(param_path: Path) -> tuple[bool, bool]:
    """Return (param_exists, opted_in) for nvidia's forge_affinity_cpus parameter."""
    if not param_path.exists():
        return False, False
    try:
        val = param_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return True, False
    return True, val not in ("", "(null)")


def parse_kv(text: str) -> dict[str, int]:
    metrics: dict[str, int] = {}
    for line in text.splitlines():
        m = KV_RE.match(line)
        if m:
            metrics[m.group(1)] = int(m.group(2))
            continue
        # Fallback for inline key=value tokens on multi-column lines
        for tok in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_.]*)=(-?\d+)\b", line):
            metrics[tok.group(1)] = int(tok.group(2))
    return metrics


def read_proc_target(path: Path) -> tuple[bool, str, dict[str, int]]:
    if not path.exists():
        return False, "", {}
    if path.is_dir():
        chunks: list[str] = []
        merged: dict[str, int] = {}
        for child in sorted(path.iterdir()):
            if child.is_file():
                try:
                    txt = child.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                chunks.append(f"[{child.name}]\n{txt}")
                merged.update(parse_kv(txt))
        return True, "\n".join(chunks), merged
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return False, f"ERROR: {exc}", {}
    return True, txt, parse_kv(txt)


def check_eq(name: str, metrics: dict[str, int], key: str, expected: int, required: bool) -> dict[str, Any]:
    if key not in metrics:
        return {
            "invariant": name,
            "status": "FAIL" if required else "ABSENT",
            "actual": None,
            "expected": f"== {expected}",
        }
    val = metrics[key]
    return {
        "invariant": name,
        "status": "PASS" if val == expected else "FAIL",
        "actual": val,
        "expected": f"== {expected}",
    }


def check_ge(name: str, metrics: dict[str, int], key: str, minimum: int, required: bool) -> dict[str, Any]:
    if key not in metrics:
        return {
            "invariant": name,
            "status": "FAIL" if required else "ABSENT",
            "actual": None,
            "expected": f">= {minimum}",
        }
    val = metrics[key]
    return {
        "invariant": name,
        "status": "PASS" if val >= minimum else "FAIL",
        "actual": val,
        "expected": f">= {minimum}",
    }


def check_le_keys(name: str, metrics: dict[str, int], lhs_key: str, rhs_key: str, required: bool) -> dict[str, Any]:
    if lhs_key not in metrics or rhs_key not in metrics:
        missing = [k for k in (lhs_key, rhs_key) if k not in metrics]
        return {
            "invariant": name,
            "status": "FAIL" if required else "ABSENT",
            "actual": f"missing {','.join(missing)}",
            "expected": f"{lhs_key} <= {rhs_key}",
        }
    lhs, rhs = metrics[lhs_key], metrics[rhs_key]
    return {
        "invariant": name,
        "status": "PASS" if lhs <= rhs else "FAIL",
        "actual": f"{lhs} <= {rhs}",
        "expected": f"{lhs_key} <= {rhs_key}",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify forge-nv-blood procfs telemetry invariants.")
    ap.add_argument("--require-stage2b", action="store_true", help="Fail if Stage 2B procfs files or keys are missing.")
    ap.add_argument("--json", dest="json_out", default="", help="Optional JSON output path.")
    ap.add_argument("--proc-root", default=str(DEFAULT_PROC_ROOT), help="Override /proc/driver root (for testing).")
    ap.add_argument(
        "--affinity-param",
        default=str(DEFAULT_AFFINITY_PARAM),
        help="Override /sys/module/nvidia/parameters/forge_affinity_cpus path (for testing).",
    )
    args = ap.parse_args()

    proc_root = Path(args.proc_root)
    stage2a_files = [proc_root / "forge-nv/stats"]
    stage2b_files = [
        proc_root / "forge-nv/gsp_rpc",
        proc_root / "forge-nv/vram_fifo",
    ]
    modeset_path = proc_root / "forge-nv-modeset"

    sources: dict[str, dict[str, Any]] = {}
    all_metrics: dict[str, int] = {}
    missing_stage2a: list[str] = []
    missing_stage2b: list[str] = []

    for p in stage2a_files:
        ok, raw, kv = read_proc_target(p)
        sources[str(p)] = {"present": ok, "keys": sorted(kv.keys()), "metrics": kv}
        if ok:
            all_metrics.update(kv)
        else:
            missing_stage2a.append(str(p))

    for p in stage2b_files:
        ok, raw, kv = read_proc_target(p)
        sources[str(p)] = {"present": ok, "keys": sorted(kv.keys()), "metrics": kv}
        if ok:
            all_metrics.update(kv)
        else:
            missing_stage2b.append(str(p))

    ms_ok, ms_raw, ms_kv = read_proc_target(modeset_path)
    sources[str(modeset_path)] = {"present": ms_ok, "keys": sorted(ms_kv.keys()), "metrics": ms_kv}
    if ms_ok:
        all_metrics.update(ms_kv)

    stats_kv = sources.get(str(proc_root / "forge-nv/stats"), {}).get("metrics", {})
    modeset_kv = sources.get(str(modeset_path), {}).get("metrics", {})
    gsp_kv = sources.get(str(proc_root / "forge-nv/gsp_rpc"), {}).get("metrics", {})
    vram_kv = sources.get(str(proc_root / "forge-nv/vram_fifo"), {}).get("metrics", {})

    req2b = args.require_stage2b
    kthreads_key = "kthreads_pinned" if "kthreads_pinned" in stats_kv else "ccd1_kthreads_pinned"
    has_aff_param, opted_in = affinity_param_state(Path(args.affinity_param))

    # IRQ/kthread pinning is opt-in (forge_affinity_cpus); accept 0 when not opted in.
    if has_aff_param and opted_in:
        pin_checks = [
            check_ge("stats.msix_vectors_pinned >= 1", stats_kv, "msix_vectors_pinned", 1, required=True),
            check_ge(f"stats.{kthreads_key} >= 1", stats_kv, kthreads_key, 1, required=True),
        ]
    elif has_aff_param:
        pin_checks = [
            check_eq("stats.msix_vectors_pinned == 0", stats_kv, "msix_vectors_pinned", 0, required=True),
            check_eq(f"stats.{kthreads_key} == 0", stats_kv, kthreads_key, 0, required=True),
        ]
    else:
        pin_checks = [
            check_ge("stats.msix_vectors_pinned >= 0", stats_kv, "msix_vectors_pinned", 0, required=True),
            check_ge(f"stats.{kthreads_key} >= 0", stats_kv, kthreads_key, 0, required=True),
        ]

    # Real modeset counters replace synthetic ms_* fields (audit M-2); required once synthetic fields are gone.
    require_real_ms = "set_mode_ok" in modeset_kv or "flip_ok" in modeset_kv or "ms_atomic_commits" not in modeset_kv

    checks = [
        check_eq("stats.bar1_rejected == 0", stats_kv, "bar1_rejected", 0, required=True),
        *pin_checks,
        check_le_keys("modeset.ref_slab_used <= ref_slab_peak", modeset_kv, "ref_slab_used", "ref_slab_peak", required=True),
        check_ge("modeset.ccd1_kthreads_pinned >= 0", modeset_kv, "ccd1_kthreads_pinned", 0, required=True),
        check_ge("modeset.set_mode_ok >= 0", modeset_kv, "set_mode_ok", 0, required=require_real_ms),
        check_ge("modeset.flip_ok >= 0", modeset_kv, "flip_ok", 0, required=require_real_ms),
        check_eq("gsp_rpc.bad_mctp == 0", gsp_kv, "bad_mctp", 0, required=req2b),
        check_eq("gsp_rpc.fsp_boot_ok == 1", gsp_kv, "fsp_boot_ok", 1, required=req2b),
        check_ge("vram_fifo.trigger_fifo_calls >= 0", vram_kv, "trigger_fifo_calls", 0, required=req2b),
    ]

    legacy_uncomputable_present = [k for k in REMOVED_UNCOMPUTABLE_FIELDS if k in all_metrics]

    fails = [c for c in checks if c["status"] == "FAIL"]
    missing_req_files = list(missing_stage2a) + (list(missing_stage2b) if req2b else [])
    overall = "PASS" if (not fails and not missing_req_files) else "FAIL"

    report = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "host": platform.node(),
        "mode": "stage2b_strict" if req2b else "stage2a_tolerant",
        "affinity_opt_in_param": has_aff_param,
        "affinity_opted_in": opted_in,
        "overall": overall,
        "missing_stage2a_files": missing_stage2a,
        "missing_stage2b_files": missing_stage2b,
        "legacy_uncomputable_fields_present": legacy_uncomputable_present,
        "sources": sources,
        "checks": checks,
    }

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2) + "\n")

    print(f"PROCFS TELEMETRY {overall} (mode={report['mode']})")
    for path_s, info in sources.items():
        state = "PRESENT" if info["present"] else "ABSENT"
        print(f"  [{state:7}] {path_s} ({len(info['keys'])} numeric keys)")
    for c in checks:
        print(f"  [{c['status']:7}] {c['invariant']:36} actual={c['actual']} (expected {c['expected']})")
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
