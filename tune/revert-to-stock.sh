#!/usr/bin/env bash
# Revert Tuned Stock 620.70.10 back to exact stock Forge config.
set -euo pipefail
[[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
REPO="/home/ian/work/blood/forge-nv-blood"
cp "$REPO/safety/nvidia-forge.conf.stock" /etc/modprobe.d/nvidia-forge.conf
update-initramfs -u -k 7.0.0-44-generic
nvidia-smi -pl 500 || true
sudo -u ian env DISPLAY=:0 XAUTHORITY=/home/ian/.Xauthority \
  nvidia-settings -a "[gpu:0]/GPUPowerMizerMode=0" >/dev/null || true
for irq in $(awk '/IR-PCI-MSIX.*nvidia$/{gsub(":","",$1); print $1}' /proc/interrupts | sort -n); do
  echo "0-31" > "/proc/irq/${irq}/smp_affinity_list" || true
done
echo "reverted to stock config; reboot to reload stock modprobe options"
