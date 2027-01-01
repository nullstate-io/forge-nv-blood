#!/usr/bin/env bash
# Opt-in helper to pin host/display/background services onto Ryzen 9 9950X3D CCD1 (non-V-Cache).
set -euo pipefail
CCD1_CPUS="${FORGE_HOST_CPUS:-8-15,24-31}"
for pattern in '[X]org' '[f]orged' '[f]orge-sunshine' '[b]lood-serve'; do
  for pid in $(pgrep -f "$pattern" 2>/dev/null || true); do
    if [ -d "/proc/$pid/task" ]; then
      for tid in /proc/"$pid"/task/*; do
        t="${tid##*/}"
        taskset -pc "$CCD1_CPUS" "$t" >/dev/null 2>&1 || true
      done
    fi
  done
done
echo "Pinned host services (Xorg, forged, forge-sunshine, blood-serve) to CPUs ${CCD1_CPUS}"
