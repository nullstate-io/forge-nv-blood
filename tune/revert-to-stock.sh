#!/usr/bin/env bash
# Revert Tuned Stock 620.70.10 back to exact stock Forge config.
# Writes /etc/modprobe.d/nvidia-forge.conf and runs update-initramfs ONLY when
# --apply or --confirm-system-write is explicitly passed.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"
KREL="${KREL:-$(uname -r)}"
CONFIRM=0
DRY_RUN=0

usage() {
  cat <<'USAGE'
Usage: tune/revert-to-stock.sh (--apply | --confirm-system-write | --dry-run)

Writes /etc/modprobe.d/nvidia-forge.conf from safety/nvidia-forge.conf.stock,
rebuilds the initramfs for the running kernel, and resets GPU power limit / IRQ affinity.

Flags:
  --apply                  Explicitly allow writing /etc/modprobe.d and running update-initramfs
  --confirm-system-write   Alias for --apply
  --dry-run                Print planned actions and exit 0 without modifying system files
  -h, --help               Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply|--confirm-system-write) CONFIRM=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "revert-to-stock: unknown argument '$1' (use --help)" >&2; exit 2 ;;
  esac
  shift
done

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] cp $REPO/safety/nvidia-forge.conf.stock /etc/modprobe.d/nvidia-forge.conf"
  echo "[DRY-RUN] update-initramfs -u -k $KREL"
  echo "[DRY-RUN] nvidia-smi -pl 500"
  echo "[DRY-RUN] reset GPUPowerMizerMode=0 and NVIDIA IRQ smp_affinity_list=0-31"
  exit 0
fi

if [[ "$CONFIRM" -ne 1 ]]; then
  echo "revert-to-stock: REFUSED — this script writes /etc/modprobe.d/nvidia-forge.conf and runs update-initramfs." >&2
  echo "Pass --apply or --confirm-system-write to proceed (or --dry-run to inspect)." >&2
  exit 2
fi

[[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
[[ -f "$REPO/safety/nvidia-forge.conf.stock" ]] || { echo "missing $REPO/safety/nvidia-forge.conf.stock" >&2; exit 1; }

cp "$REPO/safety/nvidia-forge.conf.stock" /etc/modprobe.d/nvidia-forge.conf
update-initramfs -u -k "$KREL"
nvidia-smi -pl 500 || true
CONSOLE_USER="${FORGE_CONSOLE_USER:-${SUDO_USER:-ian}}"
sudo -u "$CONSOLE_USER" env DISPLAY=:0 XAUTHORITY="/home/${CONSOLE_USER}/.Xauthority" \
  nvidia-settings -a "[gpu:0]/GPUPowerMizerMode=0" >/dev/null || true
for irq in $(awk '/IR-PCI-MSIX.*nvidia$/{gsub(":","",$1); print $1}' /proc/interrupts | sort -n); do
  echo "0-31" > "/proc/irq/${irq}/smp_affinity_list" || true
done
echo "reverted to stock config; reboot to reload stock modprobe options"
