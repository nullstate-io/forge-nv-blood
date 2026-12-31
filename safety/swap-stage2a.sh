#!/usr/bin/env bash
# Forge RTX 5090 — Stage 2A rollback-safe live NVIDIA module swapper.
# Never modifies /lib/modules, initramfs (/boot), or /etc/modprobe.d.
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

GUARD_SCRIPT="$SCRIPT_DIR/guard.sh"
GUARD_MARKER="/var/lib/forge-nv/test-in-progress"
KREL="$(uname -r)"
DISPLAY_TARGET=":0"
CONSOLE_USER="${FORGE_CONSOLE_USER:-ian}"
POWER_LIMIT_W=600
STOP_TIMEOUT_S=15
FUSER_TIMEOUT_S=15
RMMOD_RETRIES=5
READY_TIMEOUT_S=20
EXPECTED_MODE="3840x2160"
EXPECTED_REFRESH="240"
EXPECTED_COLORSPACE="1"
REQUIRE_SRC2B="${FORGE_REQUIRE_SRC2B:-0}"
STAGE2B_PROC_NODES=(
  "/proc/driver/forge-nv/gsp_rpc"
  "/proc/driver/forge-nv/vram_fifo"
  "/proc/driver/forge-nv-modeset"
)
DMESG_ERR_RE='NVRM:.*(Xid|error|ERROR|failed|FAILED|GPU has fallen off)|Xid \(PCI:|Oops:|BUG:|Call Trace:|WARNING:.*nvidia'
DMESG_ERR_BEFORE=""

KO_NV="$REPO_ROOT/kernel/nv/nvidia.ko"
KO_MODESET="$REPO_ROOT/kernel/modeset/nvidia-modeset.ko"
KO_DRM="$REPO_ROOT/kernel/drm/nvidia-drm.ko"
KO_UVM="$REPO_ROOT/kernel/uvm/nvidia-uvm.ko"

# Explicit module options mirroring /etc/modprobe.d/nvidia-forge.conf
# because insmod does not consult modprobe.d.
NV_OPTS=(
  "NVreg_PreserveVideoMemoryAllocations=1"
  "NVreg_TemporaryFilePath=/var/tmp"
  "NVreg_EnablePCIERelaxedOrderingMode=1"
  "NVreg_InitializeSystemMemoryAllocations=0"
  "NVreg_EnableGpuFirmwareLogs=0"
  "NVreg_DynamicPowerManagement=3"
)
DRM_OPTS=(
  "modeset=1"
  "fbdev=1"
  "vblank=1"
)

STOP_SERVICES=(
  "forge-sunshine"
  "greetd"
  "forge-media-api"
  "forge-blood-serve"
  "forged"
  "nvidia-persistenced"
)
START_SERVICES=(
  "nvidia-persistenced"
  "forged"
  "forge-blood-serve"
  "forge-media-api"
  "greetd"
)

DRY_RUN=0
ARM_GUARD=0
CMD=""
IN_ROLLBACK=0
PREFLIGHT_ISSUES=0
ROLLBACK_ERRORS=0

log()  { printf '[swap-stage2a] %s\n' "$*"; }
warn() { printf '[swap-stage2a] WARN: %s\n' "$*" >&2; }
die()  { printf '[swap-stage2a] ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'USAGE'
Usage: safety/swap-stage2a.sh [--dry-run] [--arm] <subcommand>
       safety/swap-stage2a.sh <subcommand> [--dry-run] [--arm]

Subcommands:
  load-modeset   Replace nvidia_modeset with kernel/modeset/nvidia-modeset.ko; reload stock nvidia_drm
  load-drm       Replace nvidia_modeset and nvidia_drm with custom .ko; keep stock nvidia + nvidia_uvm
  load-all       Replace nvidia, nvidia_modeset, nvidia_drm (and nvidia_uvm if kernel/uvm/nvidia-uvm.ko exists)
  restore-stock  Unload custom/forge modules, modprobe stock nvidia*, restart services, set PL 600W
  status         Read-only view of modules, procfs, nvidia-smi, DISPLAY=:0, services, IRQ/kthread affinity

Flags:
  --dry-run      Print exact command plan and run .ko/vermagic checks without touching live state
  --arm          Run safety/guard.sh arm if /var/lib/forge-nv/test-in-progress is absent
  -h, --help     Show this help

Environment:
  FORGE_REQUIRE_SRC2B=1  Refuse swap if any *.o symlink under kernel/ targets *.o_binary
USAGE
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --dry-run) DRY_RUN=1 ;;
      --arm) ARM_GUARD=1 ;;
      -h|--help) usage; exit 0 ;;
      load-modeset|load-drm|load-all|restore-stock|status)
        [[ -z "$CMD" ]] || die "multiple subcommands given: '$CMD' and '$1'"
        CMD="$1"
        ;;
      *)
        die "unknown argument: '$1' (run with --help)"
        ;;
    esac
    shift
  done
  [[ -n "$CMD" ]] || { usage >&2; exit 2; }
}

# Format and execute (or dry-run print) a command.
run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] %s\n' "$(printf '%q ' "$@" | sed 's/ $//')"
    return 0
  fi
  log "EXEC: $*"
  "$@"
}

# Run a command best-effort during rollback so one error does not abort recovery.
run_rollback_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] %s\n' "$(printf '%q ' "$@" | sed 's/ $//')"
    return 0
  fi
  log "ROLLBACK: $*"
  if ! "$@"; then
    warn "rollback command failed: $*"
    ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
  fi
  return 0
}

svc_load_state() {
  local st
  st="$(systemctl show -p LoadState --value "$1" 2>/dev/null)" || true
  printf '%s' "${st:-unknown}"
}

svc_active_state() {
  local st
  st="$(systemctl is-active "$1" 2>/dev/null)" || true
  printf '%s' "${st:-unknown}"
}

mod_loaded() {
  local m="$1"
  awk -v mod="$m" '$1 == mod { found = 1 } END { exit(found ? 0 : 1) }' /proc/modules 2>/dev/null
}

run_x11() {
  if DISPLAY="$DISPLAY_TARGET" "$@" 2>/dev/null; then
    return 0
  fi
  if [[ "${EUID}" -eq 0 ]] && command -v runuser >/dev/null 2>&1 && id "$CONSOLE_USER" >/dev/null 2>&1; then
    runuser -u "$CONSOLE_USER" -- env DISPLAY="$DISPLAY_TARGET" "$@"
    return $?
  fi
  DISPLAY="$DISPLAY_TARGET" "$@"
}

assert_safe_ko_path() {
  local path="$1"
  local resolved
  resolved="$(realpath -m "$path")"
  case "$resolved" in
    /lib/modules/*|/boot/*|/etc/modprobe.d/*)
      die "refusing forbidden module path: $resolved"
      ;;
  esac
  [[ "$resolved" == *.ko ]] || die "refusing non-.ko module path: $resolved"
}

check_ko() {
  local path="$1"
  local required="${2:-required}"
  local vermagic vm_krel

  assert_safe_ko_path "$path"

  if [[ ! -f "$path" ]]; then
    if [[ "$required" == "optional" ]]; then
      log "[CHECK] $path: ABSENT (optional; will use stock modprobe nvidia_uvm)"
      return 0
    fi
    if [[ "$DRY_RUN" -eq 1 ]]; then
      log "[CHECK] $path: MISSING"
      PREFLIGHT_ISSUES=$((PREFLIGHT_ISSUES + 1))
      return 0
    fi
    die "required module missing: $path"
  fi

  if ! command -v modinfo >/dev/null 2>&1; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      log "[CHECK] $path: PRESENT (modinfo unavailable)"
      PREFLIGHT_ISSUES=$((PREFLIGHT_ISSUES + 1))
      return 0
    fi
    die "modinfo not found; cannot verify vermagic for $path"
  fi

  vermagic="$(modinfo -F vermagic "$path" 2>/dev/null | head -n 1 || true)"
  vermagic="${vermagic% }"
  vm_krel="${vermagic%% *}"

  if [[ -z "$vermagic" || "$vm_krel" != "$KREL" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      log "[CHECK] $path: MISMATCH vermagic='${vermagic:-<empty>}' expected_krel='$KREL'"
      PREFLIGHT_ISSUES=$((PREFLIGHT_ISSUES + 1))
      return 0
    fi
    die "vermagic mismatch for $path: got '${vermagic:-<empty>}', expected kernel '$KREL'"
  fi

  log "[CHECK] $path: OK vermagic='$vermagic'"
}

find_o_binary_symlinks() {
  local link target
  while IFS= read -r -d '' link; do
    target="$(readlink "$link" 2>/dev/null || true)"
    case "$target" in
      *.o_binary|*/nv-kernel.o_binary|*/nv-modeset-kernel.o_binary)
        printf '%s -> %s\n' "$link" "$target"
        ;;
    esac
  done < <(find "$REPO_ROOT/kernel" -maxdepth 3 -type l -name '*.o' -print0 2>/dev/null | sort -z)
}

check_src2b_symlinks() {
  local hits count
  hits="$(find_o_binary_symlinks)"
  if [[ -z "$hits" ]]; then
    log "[CHECK] Stage 2B .o_binary symlinks: 0 found (OK)"
    return 0
  fi
  count="$(printf '%s\n' "$hits" | wc -l | tr -d '[:space:]')"
  if [[ "$REQUIRE_SRC2B" == "1" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      log "[CHECK] Stage 2B .o_binary symlinks: FAIL ($count found, FORGE_REQUIRE_SRC2B=1)"
      printf '%s\n' "$hits" | sed 's/^/  [CHECK] /'
      PREFLIGHT_ISSUES=$((PREFLIGHT_ISSUES + 1))
      return 0
    fi
    printf '%s\n' "$hits" >&2
    die "FORGE_REQUIRE_SRC2B=1: found $count .o_binary symlink(s) under kernel/"
  fi
  log "[CHECK] Stage 2B .o_binary symlinks: $count present (allowed; set FORGE_REQUIRE_SRC2B=1 to enforce zero)"
  printf '%s\n' "$hits" | sed 's/^/  [CHECK] /'
}

dmesg_error_count() {
  local out
  if ! out="$(dmesg 2>/dev/null)"; then
    printf 'N/A'
    return 0
  fi
  printf '%s\n' "$out" | grep -E -c "$DMESG_ERR_RE" || true
}

snapshot_dmesg_errors() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] snapshot dmesg error count baseline (regex: NVRM Xid/error, Oops, BUG, Call Trace)\n'
    DMESG_ERR_BEFORE="DRY_RUN"
    return 0
  fi
  DMESG_ERR_BEFORE="$(dmesg_error_count)"
  log "dmesg error baseline: ${DMESG_ERR_BEFORE}"
}

verify_stage2b() {
  local mode="${1:-strict}"
  local node after delta ok=1
  log "step: Stage 2B post-load validation (procfs nodes + dmesg delta)"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    for node in "${STAGE2B_PROC_NODES[@]}"; do
      printf '  [DRY-RUN] if present, read %s\n' "$node"
    done
    printf '  [DRY-RUN] verify dmesg error count delta == 0\n'
    if [[ "$REQUIRE_SRC2B" == "1" ]]; then
      printf '  [DRY-RUN] verify zero .o_binary symlinks under kernel/ (FORGE_REQUIRE_SRC2B=1)\n'
    fi
    return 0
  fi

  for node in "${STAGE2B_PROC_NODES[@]}"; do
    if [[ -e "$node" ]]; then
      log "Stage 2B procfs present: $node"
      head -n 10 "$node" 2>/dev/null | sed 's/^/  /' || warn "unreadable procfs node: $node"
    else
      log "Stage 2B procfs absent (optional): $node"
    fi
  done

  if [[ "$DMESG_ERR_BEFORE" == "N/A" || -z "$DMESG_ERR_BEFORE" ]]; then
    warn "dmesg unreadable for baseline; skipping error delta check"
  else
    after="$(dmesg_error_count)"
    if [[ "$after" == "N/A" ]]; then
      warn "dmesg unreadable post-load; skipping error delta check"
    else
      delta=$((after - DMESG_ERR_BEFORE))
      if [[ "$delta" -gt 0 ]]; then
        warn "dmesg error count INCREASED by $delta (before=$DMESG_ERR_BEFORE after=$after)"
        ok=0
      else
        log "dmesg error count delta OK (before=$DMESG_ERR_BEFORE after=$after delta=$delta)"
      fi
    fi
  fi

  if [[ "$ok" -eq 0 ]]; then
    if [[ "$mode" == "rollback" ]]; then
      ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
      return 0
    fi
    return 1
  fi
  return 0
}

check_guard() {
  if [[ -f "$GUARD_MARKER" ]]; then
    log "[GUARD] armed (marker present: $GUARD_MARKER = $(cat "$GUARD_MARKER" 2>/dev/null || echo unreadable))"
    return 0
  fi

  if [[ "$ARM_GUARD" -eq 1 ]]; then
    [[ -x "$GUARD_SCRIPT" ]] || die "guard script missing or not executable: $GUARD_SCRIPT"
    log "[GUARD] marker absent; arming via $GUARD_SCRIPT arm"
    run_cmd "$GUARD_SCRIPT" arm
    return 0
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "[GUARD] marker absent ($GUARD_MARKER); REAL RUN WOULD REFUSE unless --arm or 'sudo $GUARD_SCRIPT arm'"
    PREFLIGHT_ISSUES=$((PREFLIGHT_ISSUES + 1))
    return 0
  fi

  die "guard not armed ($GUARD_MARKER missing). Run 'sudo $GUARD_SCRIPT arm' or pass --arm"
}

check_root_if_needed() {
  if [[ "$CMD" == "status" || "$DRY_RUN" -eq 1 ]]; then
    return 0
  fi
  [[ "${EUID}" -eq 0 ]] || die "subcommand '$CMD' requires root (use sudo, or pass --dry-run)"
}

preflight_for_cmd() {
  log "preflight: subcommand=$CMD kernel=$KREL dry_run=$DRY_RUN arm=$ARM_GUARD"
  log "policy: never writes to /lib/modules, /boot (initramfs), or /etc/modprobe.d"
  case "$CMD" in
    load-modeset)
      check_ko "$KO_MODESET" required
      check_src2b_symlinks
      check_guard
      ;;
    load-drm)
      check_ko "$KO_MODESET" required
      check_ko "$KO_DRM" required
      check_src2b_symlinks
      check_guard
      ;;
    load-all)
      check_ko "$KO_NV" required
      check_ko "$KO_MODESET" required
      check_ko "$KO_DRM" required
      check_ko "$KO_UVM" optional
      check_src2b_symlinks
      check_guard
      ;;
    restore-stock)
      log "[CHECK] stock modules restored via modprobe (no custom .ko required)"
      ;;
  esac

  if [[ "$DRY_RUN" -eq 1 && "$PREFLIGHT_ISSUES" -gt 0 ]]; then
    log "[PREFLIGHT] REAL RUN WOULD REFUSE ($PREFLIGHT_ISSUES issue(s) above); printing full dry-run plan"
  fi
}

stop_services() {
  local mode="${1:-strict}"
  local svc
  log "step: stop services (${STOP_SERVICES[*]})"
  for svc in "${STOP_SERVICES[@]}"; do
    if [[ "$DRY_RUN" -eq 1 ]]; then
      if [[ "$svc" == "forge-sunshine" ]]; then
        printf '  [DRY-RUN] if systemctl is-active --quiet %s; then timeout %d systemctl stop %s; fi\n' "$svc" "$STOP_TIMEOUT_S" "$svc"
      else
        printf '  [DRY-RUN] timeout %d systemctl stop %s\n' "$STOP_TIMEOUT_S" "$svc"
      fi
      continue
    fi
    if [[ "$(svc_load_state "$svc")" == "not-found" ]]; then
      warn "service unit not found, skipping stop: $svc"
      continue
    fi
    if ! systemctl is-active --quiet "$svc"; then
      log "service already inactive: $svc"
      continue
    fi
    if [[ "$mode" == "rollback" ]]; then
      run_rollback_cmd timeout "$STOP_TIMEOUT_S" systemctl stop "$svc"
    else
      run_cmd timeout "$STOP_TIMEOUT_S" systemctl stop "$svc"
    fi
  done
}

wait_devices_free() {
  local mode="${1:-strict}"
  local i holders
  log "step: wait up to ${FUSER_TIMEOUT_S}s for /dev/nvidia* and /dev/dri/* to be free (fuser)"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] poll fuser /dev/nvidia* /dev/dri/card* /dev/dri/renderD* (timeout %ds)\n' "$FUSER_TIMEOUT_S"
    return 0
  fi

  for ((i = 1; i <= FUSER_TIMEOUT_S; i++)); do
    shopt -s nullglob
    local devs=(/dev/nvidia* /dev/dri/card* /dev/dri/renderD*)
    shopt -u nullglob
    if [[ ${#devs[@]} -eq 0 ]]; then
      log "no GPU device nodes present"
      return 0
    fi
    holders="$(fuser "${devs[@]}" 2>/dev/null || true)"
    if [[ -z "${holders// /}" ]]; then
      log "device nodes free after ${i}s"
      return 0
    fi
    sleep 1
  done

  warn "device nodes still held after ${FUSER_TIMEOUT_S}s:"
  fuser -v /dev/nvidia* /dev/dri/card* /dev/dri/renderD* >&2 || true
  if [[ "$mode" == "rollback" ]]; then
    ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
    return 0
  fi
  return 1
}

unload_one_mod() {
  local mod="$1"
  local mode="${2:-strict}"
  local attempt

  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] rmmod %s  # (if loaded, up to %d retries)\n' "$mod" "$RMMOD_RETRIES"
    return 0
  fi
  if ! mod_loaded "$mod"; then
    log "module not loaded, skipping rmmod: $mod"
    return 0
  fi

  for ((attempt = 1; attempt <= RMMOD_RETRIES; attempt++)); do
    if rmmod "$mod" 2>/dev/null; then
      if ! mod_loaded "$mod"; then
        log "unloaded $mod (attempt $attempt)"
        return 0
      fi
    fi
    sleep 1
  done

  warn "failed to unload $mod after $RMMOD_RETRIES attempts"
  if [[ "$mode" == "rollback" ]]; then
    ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
    return 0
  fi
  return 1
}

unload_modules() {
  local depth="$1" # modeset | all | restore
  local mode="${2:-strict}"
  local m

  log "step: unload modules (depth=$depth)"
  if [[ "$depth" == "restore" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '  [DRY-RUN] for m in $(lsmod | awk '\''$1 ~ /^forge_/ {print $1}'\''); do rmmod "$m"; done\n'
    else
      for m in $(awk '$1 ~ /^forge_/ {print $1}' /proc/modules 2>/dev/null || true); do
        unload_one_mod "$m" "$mode"
      done
    fi
  fi

  unload_one_mod "nvidia_drm" "$mode"
  unload_one_mod "nvidia_modeset" "$mode"

  if [[ "$depth" == "all" || "$depth" == "restore" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '  [DRY-RUN] if loaded: rmmod nvidia_peermem\n'
    elif mod_loaded "nvidia_peermem"; then
      unload_one_mod "nvidia_peermem" "$mode"
    fi
    unload_one_mod "nvidia_uvm" "$mode"
    unload_one_mod "nvidia" "$mode"
  fi
}

start_services() {
  local mode="${1:-strict}"
  local svc
  log "step: start services (${START_SERVICES[*]})"
  for svc in "${START_SERVICES[@]}"; do
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '  [DRY-RUN] timeout %d systemctl restart %s\n' "$STOP_TIMEOUT_S" "$svc"
      continue
    fi
    if [[ "$(svc_load_state "$svc")" == "not-found" ]]; then
      warn "service unit not found, skipping start: $svc"
      continue
    fi
    if [[ "$mode" == "rollback" ]]; then
      run_rollback_cmd timeout "$STOP_TIMEOUT_S" systemctl restart "$svc"
    else
      run_cmd timeout "$STOP_TIMEOUT_S" systemctl restart "$svc"
    fi
  done
}

wait_ready() {
  local mode="${1:-strict}"
  local i smi_ok=0 x_ok=0
  log "step: wait up to ${READY_TIMEOUT_S}s for nvidia-smi + DISPLAY=${DISPLAY_TARGET} xrandr"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] poll nvidia-smi and DISPLAY=%s xrandr --query (timeout %ds)\n' "$DISPLAY_TARGET" "$READY_TIMEOUT_S"
    return 0
  fi

  for ((i = 1; i <= READY_TIMEOUT_S; i++)); do
    smi_ok=0
    x_ok=0
    if timeout 2 nvidia-smi >/dev/null 2>&1; then
      smi_ok=1
    fi
    if run_x11 xrandr --query >/dev/null 2>&1; then
      x_ok=1
    fi
    if [[ "$smi_ok" -eq 1 && "$x_ok" -eq 1 ]]; then
      log "nvidia-smi and DISPLAY=${DISPLAY_TARGET} ready after ${i}s"
      return 0
    fi
    sleep 1
  done

  warn "readiness timeout after ${READY_TIMEOUT_S}s (nvidia-smi=${smi_ok}, xrandr=${x_ok})"
  if [[ "$mode" == "rollback" ]]; then
    ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
    return 0
  fi
  return 1
}

apply_power_limit() {
  local mode="${1:-strict}"
  log "step: apply power limit (${POWER_LIMIT_W}W)"
  if [[ "$mode" == "rollback" ]]; then
    run_rollback_cmd nvidia-smi -pl "$POWER_LIMIT_W"
  else
    run_cmd nvidia-smi -pl "$POWER_LIMIT_W"
  fi
}

verify_display() {
  local mode="${1:-strict}"
  local xout cs ok=1
  log "step: verify DISPLAY=${DISPLAY_TARGET} ${EXPECTED_MODE} @ ${EXPECTED_REFRESH}Hz and ColorSpace=${EXPECTED_COLORSPACE}"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '  [DRY-RUN] verify xrandr active mode == %s @ %sHz\n' "$EXPECTED_MODE" "$EXPECTED_REFRESH"
    printf '  [DRY-RUN] verify nvidia-settings -q "[gpu:0]/ColorSpace" -t == %s\n' "$EXPECTED_COLORSPACE"
    return 0
  fi

  local mode_ok=0 mtry
  for mtry in $(seq 1 10); do
    xout="$(run_x11 xrandr --query 2>&1 || true)"
    if printf '%s\n' "$xout" | awk -v mode="$EXPECTED_MODE" -v hz="$EXPECTED_REFRESH" '
        $1 == mode {
          for (i = 2; i <= NF; i++) {
            if ($i ~ ("^" hz "(\\.[0-9]+)?\\*")) found = 1
          }
        }
        END { exit(found ? 0 : 1) }'; then
      mode_ok=1
      break
    fi
    sleep 1
  done
  if [[ "$mode_ok" -eq 1 ]]; then
    log "display mode OK: ${EXPECTED_MODE} @ ${EXPECTED_REFRESH}Hz active"
  else
    warn "display mode check FAILED (expected ${EXPECTED_MODE} @ ${EXPECTED_REFRESH}Hz active)"
    ok=0
  fi

  cs="$(run_x11 nvidia-settings -q "[gpu:0]/ColorSpace" -t 2>/dev/null | head -n 1 | tr -d '[:space:]' || true)"
  if [[ "$cs" == "$EXPECTED_COLORSPACE" ]]; then
    log "ColorSpace OK: $cs"
  else
    warn "ColorSpace check FAILED (got '${cs:-<empty>}', expected '$EXPECTED_COLORSPACE')"
    ok=0
  fi

  if [[ "$ok" -eq 0 ]]; then
    if [[ "$mode" == "rollback" ]]; then
      ROLLBACK_ERRORS=$((ROLLBACK_ERRORS + 1))
      return 0
    fi
    return 1
  fi
  return 0
}

do_restore_stock() {
  local mode="${1:-restore}" # restore | rollback
  trap - ERR
  if [[ "$DRY_RUN" -eq 0 ]]; then
    trap '' HUP INT TERM
  fi
  set +e
  ROLLBACK_ERRORS=0

  log "=== RESTORE STOCK (mode=$mode) ==="
  stop_services rollback
  wait_devices_free rollback
  unload_modules restore rollback

  log "step: load stock nvidia modules via modprobe"
  run_rollback_cmd modprobe nvidia
  run_rollback_cmd modprobe nvidia_modeset
  run_rollback_cmd modprobe nvidia_drm
  run_rollback_cmd modprobe nvidia_uvm

  start_services rollback
  wait_ready rollback
  apply_power_limit rollback
  verify_display rollback

  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "=== DRY-RUN RESTORE COMPLETE (0 live changes) ==="
    return 0
  fi
  if [[ "$ROLLBACK_ERRORS" -gt 0 ]]; then
    warn "restore-stock finished with $ROLLBACK_ERRORS error(s)"
    return 1
  fi
  log "=== RESTORE STOCK COMPLETE ==="
  return 0
}

on_err() {
  local line="$1"
  local failed_cmd="$2"
  local rc=$?
  trap - ERR
  trap '' HUP INT TERM
  if [[ "$IN_ROLLBACK" -eq 1 || "$DRY_RUN" -eq 1 ]]; then
    exit "$rc"
  fi
  IN_ROLLBACK=1
  warn "swap failed at line ${line} (exit ${rc}): ${failed_cmd}"
  warn "AUTOMATIC ROLLBACK: invoking restore-stock"
  do_restore_stock rollback || warn "automatic rollback encountered errors; inspect journal and run restore-stock manually"
  exit "$rc"
}

on_signal() {
  local sig="$1"
  trap '' HUP INT TERM
  trap - ERR
  if [[ "$IN_ROLLBACK" -eq 1 || "$DRY_RUN" -eq 1 ]]; then
    exit 130
  fi
  IN_ROLLBACK=1
  warn "received SIG${sig} during swap; invoking AUTOMATIC ROLLBACK (restore-stock)"
  do_restore_stock rollback || warn "automatic rollback encountered errors; inspect journal and run restore-stock manually"
  exit 130
}

detach_if_needed() {
  if [[ "$DRY_RUN" -eq 1 || "$CMD" == "status" || "${FORGE_SWAP_DETACHED:-0}" == "1" ]]; then
    return 0
  fi
  if command -v systemd-run >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
    log "detaching into transient systemd scope (survives greetd/SSH disconnect)"
    exec systemd-run --scope --quiet \
      --description="forge-nv swap-stage2a ${CMD}" \
      --setenv=FORGE_SWAP_DETACHED=1 \
      -- "$0" "${ORIG_ARGS[@]}"
  elif command -v setsid >/dev/null 2>&1; then
    log "detaching into new session via setsid (survives greetd/SSH disconnect)"
    exec env FORGE_SWAP_DETACHED=1 setsid --wait -- "$0" "${ORIG_ARGS[@]}"
  fi
  warn "neither systemd-run nor setsid available; continuing in current session"
}

do_swap() {
  if [[ "$DRY_RUN" -eq 0 ]]; then
    trap 'on_err $LINENO "$BASH_COMMAND"' ERR
    trap 'on_signal HUP' HUP
    trap 'on_signal INT' INT
    trap 'on_signal TERM' TERM
  fi

  log "=== SWAP: $CMD (dry_run=$DRY_RUN) ==="
  snapshot_dmesg_errors
  stop_services strict
  wait_devices_free strict

  case "$CMD" in
    load-modeset)
      unload_modules modeset strict
      log "step: load custom nvidia-modeset.ko and stock nvidia_drm"
      run_cmd insmod "$KO_MODESET"
      run_cmd modprobe nvidia_drm
      ;;
    load-drm)
      unload_modules modeset strict
      log "step: load custom nvidia-modeset.ko and custom nvidia-drm.ko"
      run_cmd insmod "$KO_MODESET"
      run_cmd insmod "$KO_DRM" "${DRM_OPTS[@]}"
      ;;
    load-all)
      unload_modules all strict
      log "step: load custom nvidia.ko, nvidia-modeset.ko, nvidia-drm.ko (+ uvm)"
      run_cmd insmod "$KO_NV" "${NV_OPTS[@]}"
      run_cmd insmod "$KO_MODESET"
      run_cmd insmod "$KO_DRM" "${DRM_OPTS[@]}"
      if [[ -f "$KO_UVM" ]]; then
        run_cmd insmod "$KO_UVM"
      else
        run_cmd modprobe nvidia_uvm
      fi
      ;;
    *)
      die "internal error: unexpected swap command '$CMD'"
      ;;
  esac

  start_services strict
  wait_ready strict
  apply_power_limit strict
  verify_display strict
  verify_stage2b strict

  trap - ERR HUP INT TERM
  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "=== DRY-RUN $CMD COMPLETE (0 live changes) ==="
  else
    log "=== SWAP $CMD COMPLETE ==="
  fi
}

do_status() {
  local m src sz refs svc xline cs found_proc=0

  echo "=== FORGE STAGE 2A STATUS (read-only, kernel=$KREL) ==="
  echo "guard_marker: $([[ -f "$GUARD_MARKER" ]] && cat "$GUARD_MARKER" 2>/dev/null || echo absent)"

  echo ""
  echo "--- Modules (nvidia* / forge_*) ---"
  while read -r m sz refs _; do
    [[ -n "${m:-}" ]] || continue
    src="$(cat "/sys/module/${m}/srcversion" 2>/dev/null || echo N/A)"
    printf "  %-20s size=%-10s refs=%-3s srcversion=%s\n" "$m" "$sz" "$refs" "$src"
  done < <(awk '$1 ~ /^(nvidia|forge_)/ {print $1, $2, $3}' /proc/modules 2>/dev/null | sort)

  echo ""
  echo "--- /proc/driver/forge-nv/* ---"
  if [[ -d /proc/driver/forge-nv ]]; then
    for f in /proc/driver/forge-nv/*; do
      [[ -e "$f" ]] || continue
      found_proc=1
      printf "  [%s]\n" "$f"
      head -n 20 "$f" 2>/dev/null | sed 's/^/    /' || echo "    (unreadable)"
    done
    [[ "$found_proc" -eq 1 ]] || echo "  (directory present, empty)"
  else
    echo "  absent"
  fi

  echo ""
  echo "--- Stage 2B Checks (procfs / dmesg / .o_binary symlinks) ---"
  local s2b_node s2b_links s2b_dmesg
  for s2b_node in "${STAGE2B_PROC_NODES[@]}"; do
    if [[ -e "$s2b_node" ]]; then
      printf "  [%s] present\n" "$s2b_node"
      head -n 20 "$s2b_node" 2>/dev/null | sed 's/^/    /' || echo "    (unreadable)"
    else
      printf "  [%s] absent\n" "$s2b_node"
    fi
  done
  s2b_dmesg="$(dmesg_error_count)"
  printf "  dmesg_errors: %s\n" "$s2b_dmesg"
  s2b_links="$(find_o_binary_symlinks)"
  if [[ -z "$s2b_links" ]]; then
    echo "  o_binary_symlinks: 0"
  else
    printf "  o_binary_symlinks: %s (FORGE_REQUIRE_SRC2B=%s)\n" "$(printf '%s\n' "$s2b_links" | wc -l | tr -d '[:space:]')" "$REQUIRE_SRC2B"
    printf '%s\n' "$s2b_links" | sed 's/^/    /'
  fi

  echo ""
  echo "--- nvidia-smi (power / clocks / pstate) ---"
  if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=name,driver_version,power.draw,power.limit,clocks.current.graphics,clocks.current.memory,pstate --format=csv 2>&1 | sed 's/^/  /' || true
  else
    echo "  nvidia-smi unavailable"
  fi

  echo ""
  echo "--- Display (${DISPLAY_TARGET}) ---"
  if command -v xrandr >/dev/null 2>&1; then
    xline="$(run_x11 xrandr --query 2>/dev/null | awk '
      / connected/ { out=$0 }
      /\*/ { if (out) { print "  " out; out="" } print "  " $0 }
    ' || true)"
    [[ -n "$xline" ]] && printf '%s\n' "$xline" || echo "  xrandr unavailable or no active mode"
  else
    echo "  xrandr unavailable"
  fi
  if command -v nvidia-settings >/dev/null 2>&1; then
    cs="$(run_x11 nvidia-settings -q "[gpu:0]/ColorSpace" -t 2>/dev/null | head -n 1 | tr -d '[:space:]' || true)"
    echo "  ColorSpace=${cs:-N/A} (expected ${EXPECTED_COLORSPACE})"
  else
    echo "  nvidia-settings unavailable"
  fi

  echo ""
  echo "--- Services ---"
  for svc in forged forge-media-api forge-blood-serve greetd forge-sunshine nvidia-persistenced; do
    printf "  %-22s %s (load=%s)\n" "$svc" "$(svc_active_state "$svc")" "$(svc_load_state "$svc")"
  done

  echo ""
  echo "--- IRQ Affinities (nvidia) ---"
  awk '/nvidia/ {
    id=$1; sub(/:$/, "", id);
    cmd="cat /proc/irq/" id "/smp_affinity_list 2>/dev/null";
    aff="N/A";
    if ((cmd | getline line) > 0) aff=line;
    close(cmd);
    printf "  IRQ %-4s %-20s cpus=%s\n", id, $NF, aff
  }' /proc/interrupts 2>/dev/null || true

  echo ""
  echo "--- Kernel Threads (nvidia / nv_queue / irq/*-nvidia) ---"
  ps -eo pid,psr,comm 2>/dev/null | awk '$3 ~ /^(nvidia|nv_queue|irq\/.*nvidia)/ {
    printf "  pid=%-7s cpu=%-4s %s\n", $1, $2, $3
  }' || true
}

ORIG_ARGS=()

main() {
  ORIG_ARGS=("$@")
  parse_args "$@"
  check_root_if_needed
  detach_if_needed

  case "$CMD" in
    status)
      do_status
      ;;
    restore-stock)
      preflight_for_cmd
      do_restore_stock restore
      ;;
    load-modeset|load-drm|load-all)
      preflight_for_cmd
      do_swap
      ;;
  esac
}

main "$@"
