#!/usr/bin/env bash
# Apply runtime Tuned Stock 620.70.10 settings on Forge (RTX 5090 + Ryzen 9 9950X3D).
# Idempotent. Does NOT touch initramfs or stock backup.
set -euo pipefail
[[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }

# 1. Persistence mode + full 600 W power cap + Prefer Maximum Performance (P0 / PCIe Gen 5)
nvidia-smi -pm 1
nvidia-smi -pl 600
sudo -u ian env DISPLAY=:0 XAUTHORITY=/home/ian/.Xauthority \
  nvidia-settings -a "[gpu:0]/GPUPowerMizerMode=1" >/dev/null || \
  echo "warn: GPUPowerMizerMode=1 failed (is Xorg :0 running?)" >&2

# 2. Pin NVIDIA MSI-X vectors 0..7 to CCD1 physical cores 8..15 (off CCD0 V-Cache 0-7,16-23)
mapfile -t nv_irqs < <(awk '/IR-PCI-MSIX.*nvidia$/{gsub(":","",$1); print $1}' /proc/interrupts | sort -n)
idx=0
for irq in "${nv_irqs[@]}"; do
  core=$((8 + (idx % 8)))
  echo "$core" > "/proc/irq/${irq}/smp_affinity_list"
  idx=$((idx + 1))
done

# 3. Pin NVIDIA kernel threads to CCD1 (8-15,24-31)
while read -r pid comm; do
  taskset -pc 8-15,24-31 "$pid" >/dev/null 2>&1 || true
done < <(ps -eo pid=,comm= | awk '$2 ~ /^(irq\/[0-9]+-nvidia|nv_queue|nvidia|nvidia-modeset|nvidia-drm)/{print $1, $2}')

# 4. If Sunshine is running, pin all its threads to CCD1 (8-15,24-31)
if spid=$(pgrep -x sunshine 2>/dev/null | head -n 1); then
  taskset -apc 8-15,24-31 "$spid" >/dev/null 2>&1 || true
  echo "pinned sunshine pid=$spid to CCD1 (8-15,24-31)"
fi

echo "=== VERIFY TUNED STOCK ==="
nvidia-smi --query-gpu=power.limit,enforced.power.limit,power.max_limit,pstate,pcie.link.gen.current,pcie.link.gen.max --format=csv
for irq in "${nv_irqs[@]}"; do
  echo "IRQ $irq: smp=$(cat /proc/irq/$irq/smp_affinity_list) eff=$(cat /proc/irq/$irq/effective_affinity_list)"
done
ps -eo pid,psr,comm | awk '$3 ~ /^(irq\/[0-9]+-nvidia|nv_queue|nvidia|nvidia-modeset|nvidia-drm)/{print}'
