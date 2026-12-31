#!/usr/bin/env bash
# Emergency rollback to stock DKMS NVIDIA modules.
# Delegates unload/reload/service-restart to safety/swap-stage2a.sh restore-stock,
# then verifies live /sys/module/*/srcversion matches the installed DKMS modules.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SWAPPER="$SCRIPT_DIR/swap-stage2a.sh"
KREL="$(uname -r)"
DRY_RUN=0

usage() {
  cat <<'USAGE'
Usage: safety/rollback.sh [--dry-run] [-h|--help]

Restores stock DKMS NVIDIA modules via safety/swap-stage2a.sh restore-stock
and verifies each loaded module's srcversion against the installed DKMS module.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "rollback: unknown argument '$1' (use --help)" >&2; exit 2 ;;
  esac
  shift
done

[[ -x "$SWAPPER" ]] || { echo "rollback: ERROR: missing executable $SWAPPER" >&2; exit 1; }

if [[ "$DRY_RUN" -eq 1 ]]; then
  "$SWAPPER" --dry-run restore-stock
  echo "[rollback] [DRY-RUN] verify no forge_* modules remain in /proc/modules"
  for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm; do
    echo "[rollback] [DRY-RUN] verify /sys/module/${m}/srcversion == modinfo -k ${KREL} -F srcversion ${m}"
  done
  echo "[rollback] [DRY-RUN] verify nvidia-smi succeeds"
  echo "rollback: dry-run complete (0 live changes)"
  exit 0
fi

[[ "${EUID}" -eq 0 ]] || { echo "rollback: run as root (sudo)" >&2; exit 1; }

if ! "$SWAPPER" restore-stock; then
  echo "rollback: ERROR: swap-stage2a.sh restore-stock failed" >&2
  exit 1
fi

# Verify no forge_* helper modules remain loaded.
remaining_forge="$(awk '$1 ~ /^forge_/ {print $1}' /proc/modules 2>/dev/null || true)"
if [[ -n "$remaining_forge" ]]; then
  echo "rollback: ERROR: custom forge_* module(s) still loaded: ${remaining_forge}" >&2
  exit 1
fi

# Verify every loaded NVIDIA module matches the installed DKMS module's srcversion.
verify_errors=0
for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm; do
  dkms_path="$(modinfo -k "$KREL" -n "$m" 2>/dev/null | head -n 1 || true)"
  dkms_src="$(modinfo -k "$KREL" -F srcversion "$m" 2>/dev/null | head -n 1 || true)"
  live_src="$(cat "/sys/module/${m}/srcversion" 2>/dev/null || true)"

  if [[ -z "$dkms_path" || "$dkms_path" != /lib/modules/* ]]; then
    echo "rollback: ERROR: installed DKMS module path invalid for ${m}: '${dkms_path:-<missing>}'" >&2
    verify_errors=$((verify_errors + 1))
    continue
  fi
  if [[ -z "$dkms_src" ]]; then
    echo "rollback: ERROR: could not read installed srcversion for ${m} (${dkms_path})" >&2
    verify_errors=$((verify_errors + 1))
    continue
  fi
  if [[ -z "$live_src" ]]; then
    echo "rollback: ERROR: module ${m} is not loaded (/sys/module/${m}/srcversion missing)" >&2
    verify_errors=$((verify_errors + 1))
    continue
  fi
  if [[ "$live_src" != "$dkms_src" ]]; then
    echo "rollback: ERROR: ${m} srcversion mismatch! live=${live_src} != stock_dkms=${dkms_src} (${dkms_path})" >&2
    verify_errors=$((verify_errors + 1))
    continue
  fi
  echo "rollback: verified ${m} srcversion=${live_src} (matches stock ${dkms_path})"
done

if [[ "$verify_errors" -gt 0 ]]; then
  echo "rollback: FAILED (${verify_errors} stock verification error(s); custom driver may still be active)" >&2
  exit 1
fi

if ! nvidia-smi >/dev/null 2>&1; then
  echo "rollback: ERROR: nvidia-smi failed after stock restore" >&2
  exit 1
fi

echo "rollback: complete (verified stock DKMS srcversion)"
