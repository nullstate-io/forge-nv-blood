#!/usr/bin/env bash
set -euo pipefail
[[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
for m in $(lsmod | awk "\$1 ~ /^forge_/ {print \$1}"); do
  echo "unloading $m"
  rmmod "$m" || true
done
for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm; do
  modprobe "$m"
done
nvidia-smi >/dev/null
systemctl restart forged forge-blood-serve forge-media-api 2>/dev/null || true
if [[ -f /opt/forge/bench/forge-smoke.py ]]; then
  python3 /opt/forge/bench/forge-smoke.py || true
fi
echo "rollback: complete"
