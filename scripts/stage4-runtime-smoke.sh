#!/usr/bin/env bash
# Stage 4 post-load runtime smoke harness for forge-nv-blood.
# Run ONLY after Stage 2B + Stage 3 modules are loaded.
# Use --dry-run to print planned commands without executing any live checks.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_JSON="/tmp/stage4-runtime-smoke.json"
DRY_RUN=0

usage() {
    cat <<'USAGE'
usage: stage4-runtime-smoke.sh [options]
  --repo DIR    Repository root (default: parent of scripts/)
  --out PATH    Output JSON summary path (default: /tmp/stage4-runtime-smoke.json)
  --dry-run     Print planned steps and exit 0 without running live checks
  -h, --help    Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --repo) REPO_DIR="$2"; shift 2 ;;
        --out) OUT_JSON="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

FORGE_SMOKE="/opt/forge/bench/forge-smoke.py"
VERIFY_FORGE="/opt/forge-os/provision/99-verify-forge.sh"
PROCFS_VERIFY="$REPO_DIR/scripts/verify-procfs-telemetry.py"
SYMVERS_VERIFY="$REPO_DIR/scripts/verify-symvers-crc.py"
HELIOS_BIN="/home/ian/work/blood/blood-compute/bin/helios-ultra"
BLOOD_SERVE_BIN="/home/ian/work/blood/blood-compute/bin/blood-serve"

if [[ "$DRY_RUN" -eq 1 ]]; then
    cat <<EOF
DRY-RUN: Stage 4 runtime smoke plan (no commands executed)
  repo: $REPO_DIR
  out:  $OUT_JSON
  driver checks (determine driver_overall / overall verdict):
    1. python3 $PROCFS_VERIFY --require-stage2b --json /tmp/stage4-smoke-procfs.json
    2. python3 $SYMVERS_VERIFY (if present)
    3. nvidia-smi query + lsmod (nvidia*/forge_*)
    4. Kernel log Xid/oops/BUG scan via sudo -n dmesg or journalctl -k (rc != 0 is FAIL)
  host service checks (reported separately under host_checks / host_overall):
    5. python3 $FORGE_SMOKE --no-vram --format json
    6. bash $VERIFY_FORGE (if present; capture PASS/WARN/FAIL counts)
    7. blood-compute non-destructive CLI check ($HELIOS_BIN profiles; $BLOOD_SERVE_BIN --help; no live GPU disruption)
  output:
    8. Write structured summary JSON to $OUT_JSON
EOF
    exit 0
fi

WORKDIR="$(mktemp -d /tmp/stage4-smoke-work.XXXXXX)"
trap 'rm -rf "$WORKDIR"' EXIT

python3 - "$REPO_DIR" "$OUT_JSON" "$WORKDIR" "$FORGE_SMOKE" "$VERIFY_FORGE" "$PROCFS_VERIFY" "$SYMVERS_VERIFY" "$HELIOS_BIN" "$BLOOD_SERVE_BIN" <<'PYEOF'
import datetime as dt
import json
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

(
    repo_s,
    out_json_s,
    workdir_s,
    forge_smoke_s,
    verify_forge_s,
    procfs_verify_s,
    symvers_verify_s,
    helios_bin_s,
    blood_serve_s,
) = sys.argv[1:10]

repo = Path(repo_s)
out_json = Path(out_json_s)


def run_step(cmd: list[str], timeout: int = 120) -> dict[str, Any]:
    t0 = dt.datetime.now(dt.timezone.utc)
    try:
        cp = subprocess.run(
            cmd,
            cwd=str(repo),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        ms = int((dt.datetime.now(dt.timezone.utc) - t0).total_seconds() * 1000)
        return {"cmd": cmd, "rc": cp.returncode, "elapsed_ms": ms, "stdout": cp.stdout, "stderr": cp.stderr}
    except subprocess.TimeoutExpired:
        ms = int((dt.datetime.now(dt.timezone.utc) - t0).total_seconds() * 1000)
        return {"cmd": cmd, "rc": -1, "elapsed_ms": ms, "stdout": "", "stderr": "TIMEOUT"}
    except FileNotFoundError as exc:
        return {"cmd": cmd, "rc": 127, "elapsed_ms": 0, "stdout": "", "stderr": str(exc)}


def count_tags(text: str) -> dict[str, int]:
    return {
        "pass": len(re.findall(r"\bPASS\b", text)),
        "warn": len(re.findall(r"\bWARN\b", text)),
        "fail": len(re.findall(r"\bFAIL\b", text)),
    }


def read_kernel_error_log() -> tuple[str, dict[str, Any]]:
    candidates = [
        ("sudo -n dmesg", ["sudo", "-n", "dmesg", "--level=err,crit,alert,emerg"]),
        ("journalctl -k", ["journalctl", "-k", "-b", "-p", "err..emerg", "--no-pager"]),
        ("dmesg", ["dmesg", "--level=err,crit,alert,emerg"]),
    ]
    last_label = "none"
    last_res: dict[str, Any] = {"cmd": [], "rc": 1, "elapsed_ms": 0, "stdout": "", "stderr": "no kernel log reader"}
    for label, cmd in candidates:
        res = run_step(cmd, timeout=15)
        last_label, last_res = label, res
        if res["rc"] == 0:
            return label, res
    return last_label, last_res


driver_checks: dict[str, Any] = {}
host_checks: dict[str, Any] = {}

# ── Driver checks (feed driver_overall / overall) ─────────────────────────────

# 1. Procfs telemetry (strict Stage 2B)
pv = Path(procfs_verify_s)
if pv.is_file():
    pj = Path(workdir_s) / "procfs.json"
    r = run_step(["python3", str(pv), "--require-stage2b", "--json", str(pj)], timeout=30)
    driver_checks["procfs_telemetry"] = {
        "status": "PASS" if r["rc"] == 0 else "FAIL",
        "rc": r["rc"],
        "data": json.loads(pj.read_text()) if pj.is_file() else None,
        "output_tail": r["stdout"].splitlines()[-12:],
    }
else:
    driver_checks["procfs_telemetry"] = {"status": "FAIL", "reason": "script missing"}

# 2. Symvers CRC check (optional)
sv = Path(symvers_verify_s)
if sv.is_file():
    r = run_step(["python3", str(sv)], timeout=60)
    driver_checks["symvers_crc"] = {
        "status": "PASS" if r["rc"] == 0 else "FAIL",
        "rc": r["rc"],
        "output_tail": (r["stdout"] + "\n" + r["stderr"]).splitlines()[-20:],
    }
else:
    driver_checks["symvers_crc"] = {"status": "SKIP", "reason": "script missing"}

# 3. nvidia-smi + lsmod + kernel log Xid/oops/BUG check (fail-closed if unreadable)
smi = run_step(
    ["nvidia-smi", "--query-gpu=name,driver_version,power.draw,clocks.sm,clocks.mem,pstate,memory.used,memory.total", "--format=csv"],
    timeout=15,
)
lsm = run_step(["lsmod"], timeout=10)
nv_mods = [ln for ln in lsm["stdout"].splitlines() if re.match(r"^(nvidia|forge_)", ln)]
klog_src, dm = read_kernel_error_log()
klog_readable = dm["rc"] == 0
xid_hits = (
    [ln for ln in dm["stdout"].splitlines() if re.search(r"Xid|NVRM.*err|BUG:|Oops:|Call Trace:", ln, re.I)]
    if klog_readable
    else []
)

driver_checks["nvidia_smi"] = {
    "status": "PASS" if smi["rc"] == 0 else "FAIL",
    "rc": smi["rc"],
    "lines": smi["stdout"].strip().splitlines(),
}

if not klog_readable:
    klog_status = "FAIL"
    klog_reason = f"kernel log unreadable via sudo -n dmesg / journalctl -k / dmesg (last={klog_src}, rc={dm['rc']})"
elif xid_hits:
    klog_status = "FAIL"
    klog_reason = f"{len(xid_hits)} Xid/NVRM-err/BUG/Oops/Call Trace line(s) found via {klog_src}"
else:
    klog_status = "PASS"
    klog_reason = f"clean via {klog_src}"

driver_checks["kernel_log"] = {
    "status": klog_status,
    "source": klog_src,
    "rc": dm["rc"],
    "reason": klog_reason,
    "err_line_count": len(dm["stdout"].splitlines()) if klog_readable else None,
    "xid_or_fatal_hits": xid_hits[-25:],
}

hardware_snapshot = {
    "nvidia_smi_rc": smi["rc"],
    "nvidia_smi": smi["stdout"].strip().splitlines(),
    "loaded_modules": nv_mods,
    "kernel_log_source": klog_src,
    "dmesg_err_rc": dm["rc"],
    "dmesg_err_count": len(dm["stdout"].splitlines()) if klog_readable else None,
    "dmesg_xid_or_fatal_hits": xid_hits[-25:],
}

# ── Host service checks (reported separately; never hide driver verdict) ──────

# 4. forge-smoke.py (--no-vram --format json)
fs = Path(forge_smoke_s)
if fs.is_file():
    r = run_step(["python3", str(fs), "--no-vram", "--format", "json", "--timeout", "5"], timeout=60)
    parsed = None
    try:
        parsed = json.loads(r["stdout"])
    except json.JSONDecodeError:
        parsed = None
    host_checks["forge_smoke"] = {
        "status": "PASS" if r["rc"] == 0 else "WARN_OR_FAIL",
        "rc": r["rc"],
        "report": parsed,
        "raw_tail": r["stdout"].splitlines()[-20:] if parsed is None else None,
    }
else:
    host_checks["forge_smoke"] = {"status": "SKIP", "reason": f"{fs} missing"}

# 5. 99-verify-forge.sh
vf = Path(verify_forge_s)
if vf.is_file():
    r = run_step(["bash", str(vf)], timeout=180)
    counts = count_tags(r["stdout"])
    host_checks["verify_forge"] = {
        "status": "PASS" if r["rc"] == 0 else "WARN_OR_FAIL",
        "rc": r["rc"],
        "counts": counts,
        "tail": r["stdout"].splitlines()[-25:],
    }
else:
    host_checks["verify_forge"] = {"status": "SKIP", "reason": f"{vf} missing"}

# 6. blood-compute non-destructive CLI check
hb = Path(helios_bin_s)
bs = Path(blood_serve_s)
bc_info: dict[str, Any] = {}
if hb.is_file():
    rh = run_step([str(hb), "profiles"], timeout=15)
    bc_info["helios_profiles"] = {"rc": rh["rc"], "lines": rh["stdout"].splitlines()[:12]}
if bs.is_file():
    rb = run_step([str(bs), "--help"], timeout=15)
    bc_info["blood_serve_help"] = {"rc": rb["rc"], "lines": rb["stdout"].splitlines()[:10]}
host_checks["blood_compute_cli"] = {
    "status": "PASS" if (bc_info and all(v["rc"] == 0 for v in bc_info.values())) else "WARN_OR_FAIL",
    "checks": bc_info,
    "note": "non-destructive CLI probe; live forge-blood-serve untouched",
}

driver_fail = any(v.get("status") == "FAIL" for v in driver_checks.values())
driver_overall = "FAIL" if driver_fail else "PASS"
host_warn_or_fail = any(v.get("status") not in ("PASS", "SKIP") for v in host_checks.values())
host_overall = "WARN_OR_FAIL" if host_warn_or_fail else "PASS"

# Preserve legacy `steps` map for downstream tools while separating verdicts cleanly.
steps: dict[str, Any] = {
    **driver_checks,
    **host_checks,
    "hardware_snapshot": hardware_snapshot,
}

report = {
    "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    "host": platform.node(),
    "kernel_release": platform.release(),
    "overall": driver_overall,
    "driver_overall": driver_overall,
    "host_overall": host_overall,
    "driver_checks": driver_checks,
    "host_checks": host_checks,
    "hardware_snapshot": hardware_snapshot,
    "steps": steps,
}

out_json.parent.mkdir(parents=True, exist_ok=True)
out_json.write_text(json.dumps(report, indent=2) + "\n")
print(f"STAGE4 RUNTIME SMOKE: driver={driver_overall} host={host_overall} -> {out_json}")
print("  [DRIVER CHECKS]")
for k, v in driver_checks.items():
    st = v.get("status", "INFO")
    print(f"    [{st:12}] {k}")
print("  [HOST SERVICE CHECKS]")
for k, v in host_checks.items():
    st = v.get("status", "INFO")
    print(f"    [{st:12}] {k}")
sys.exit(0 if driver_overall == "PASS" else 1)
PYEOF
