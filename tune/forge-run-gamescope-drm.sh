#!/usr/bin/env bash
# Opt-in launcher to run a game or command inside Valve gamescope DRM-direct on Forge.
# Stops greetd (Xorg :0 on VT 7), acquires /dev/dri/card0 DRM master via gamescope on VT 7,
# and always restores greetd on exit or signal.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

WIDTH=3840
HEIGHT=2160
REFRESH=240
HDR=1
VRR=1
TEARING=1
CCD0=1
CAPTURE=0
DRY_RUN=0

OUTPUT="${FORGE_DRM_OUTPUT:-HDMI-A-1}"
CCD0_CPUS="${FORGE_GAME_CPUS:-0-7,16-23}"
GAMESCOPE_BIN="${GAMESCOPE_BIN:-/usr/local/bin/gamescope}"
UNIT_NAME="forge-gamescope-drm"
GREETD_STOPPED=0
CLEANUP_DONE=0

usage() {
  cat <<'USAGE'
Usage:
  tune/forge-run-gamescope-drm.sh [--width 3840] [--height 2160] [--refresh 240] \
    [--hdr|--no-hdr] [--no-vrr] [--no-tearing] [--no-ccd0] [--capture] [--dry-run] \
    [--help] [--] <command...>

Launches <command...> inside Valve gamescope using the DRM atomic backend on VT 7
with HDR10, VRR, immediate flips (tearing), and CCD0 pinning enabled by default.
Temporarily stops greetd to release /dev/dri/card0 DRM master and restores greetd on exit.

Options:
  --width <px>       Output and nested width in pixels (default: 3840)
  --height <px>      Output and nested height in pixels (default: 2160)
  --refresh <hz>     Refresh rate in Hz (default: 240)
  --hdr              Enable HDR10 output and HDR WSI environment (default)
  --no-hdr           Disable HDR10 output
  --no-vrr           Disable adaptive sync (VRR)
  --no-tearing       Disable immediate flips (tearing)
  --no-ccd0          Do not pin process tree to CCD0 CPUs
  --capture          Enable VK_LAYER_FORGE_present zero-copy capture environment
  --dry-run          Print planned actions and command without touching greetd or DRM
  -h, --help         Show this help text

Environment overrides:
  FORGE_DRM_OUTPUT   Preferred DRM connector (default: HDMI-A-1)
  FORGE_GAME_CPUS    CPU list for CCD0 pinning (default: 0-7,16-23)
  GAMESCOPE_BIN      Path to gamescope binary (default: /usr/local/bin/gamescope)
USAGE
}

is_pos_int() {
  [[ "$1" =~ ^[1-9][0-9]*$ ]]
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --width)
      [[ $# -ge 2 ]] || { echo "forge-run-gamescope-drm: --width requires a value" >&2; exit 2; }
      is_pos_int "$2" || { echo "forge-run-gamescope-drm: invalid --width '$2'" >&2; exit 2; }
      WIDTH="$2"
      shift 2
      ;;
    --height)
      [[ $# -ge 2 ]] || { echo "forge-run-gamescope-drm: --height requires a value" >&2; exit 2; }
      is_pos_int "$2" || { echo "forge-run-gamescope-drm: invalid --height '$2'" >&2; exit 2; }
      HEIGHT="$2"
      shift 2
      ;;
    --refresh)
      [[ $# -ge 2 ]] || { echo "forge-run-gamescope-drm: --refresh requires a value" >&2; exit 2; }
      is_pos_int "$2" || { echo "forge-run-gamescope-drm: invalid --refresh '$2'" >&2; exit 2; }
      REFRESH="$2"
      shift 2
      ;;
    --hdr)
      HDR=1
      shift
      ;;
    --no-hdr)
      HDR=0
      shift
      ;;
    --no-vrr)
      VRR=0
      shift
      ;;
    --no-tearing)
      TEARING=0
      shift
      ;;
    --no-ccd0)
      CCD0=0
      shift
      ;;
    --capture)
      CAPTURE=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      break
      ;;
    -*)
      echo "forge-run-gamescope-drm: unknown option '$1' (use --help)" >&2
      exit 2
      ;;
    *)
      break
      ;;
  esac
done

if [[ $# -eq 0 ]]; then
  echo "forge-run-gamescope-drm: missing <command...> (use --help)" >&2
  exit 2
fi

USER_CMD=("$@")

# Build environment list explicitly so systemd-run and direct-VT modes behave identically.
RUN_USER="$(id -un)"
RUN_GROUP="$(id -gn)"
RUN_UID="$(id -u)"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/${RUN_UID}}"

ENV_VARS=(
  "HOME=${HOME}"
  "PATH=${PATH}"
  "XDG_RUNTIME_DIR=${RUNTIME_DIR}"
)

if [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then
  ENV_VARS+=("DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS}")
elif [[ -S "${RUNTIME_DIR}/bus" ]]; then
  ENV_VARS+=("DBUS_SESSION_BUS_ADDRESS=unix:path=${RUNTIME_DIR}/bus")
fi

if [[ "$HDR" -eq 1 ]]; then
  ENV_VARS+=(
    "ENABLE_HDR_WSI=1"
    "DXVK_HDR=1"
  )
fi

CHILD_ENV_VARS=()
if [[ "$CAPTURE" -eq 1 ]]; then
  if [[ -f "${REPO_ROOT}/userspace/vk-forge-present/build/VkLayer_forge_present.json" ]]; then
    DEFAULT_LAYER_DIR="${REPO_ROOT}/userspace/vk-forge-present/build"
  else
    DEFAULT_LAYER_DIR="/usr/local/share/vulkan/implicit_layer.d"
  fi
  LAYER_PATH="${VK_ADD_LAYER_PATH:-${DEFAULT_LAYER_DIR}}"
  if [[ ":${LAYER_PATH}:" != *":${DEFAULT_LAYER_DIR}:"* && -n "${VK_ADD_LAYER_PATH:-}" ]]; then
    LAYER_PATH="${DEFAULT_LAYER_DIR}:${VK_ADD_LAYER_PATH}"
  fi

  INSTANCE_LAYERS="VK_LAYER_FORGE_present"
  if [[ -n "${VK_INSTANCE_LAYERS:-}" && ":${VK_INSTANCE_LAYERS}:" != *":VK_LAYER_FORGE_present:"* ]]; then
    INSTANCE_LAYERS="${VK_INSTANCE_LAYERS}:VK_LAYER_FORGE_present"
  elif [[ -n "${VK_INSTANCE_LAYERS:-}" ]]; then
    INSTANCE_LAYERS="${VK_INSTANCE_LAYERS}"
  fi

  CHILD_ENV_VARS+=(
    "VK_ADD_LAYER_PATH=${LAYER_PATH}"
    "VK_INSTANCE_LAYERS=${INSTANCE_LAYERS}"
    "PRESSURE_VESSEL_FILESYSTEMS_RO=${DEFAULT_LAYER_DIR}"
    "FORGE_PRESENT_CAPTURE=1"
    "FORGE_PRESENT_ASYNC_TRANSFER=${FORGE_PRESENT_ASYNC_TRANSFER:-0}"
    "FORGE_PRESENT_MIN_W=${FORGE_PRESENT_MIN_W:-1280}"
    "FORGE_PRESENT_SOCK=${FORGE_PRESENT_SOCK:-/tmp/forge-present.sock}"
    "FORGE_PRESENT_MAX_FPS=${FORGE_PRESENT_MAX_FPS:-120}"
  )
  if [[ -n "${FORGE_PRESENT_DEBUG:-}" ]]; then
    CHILD_ENV_VARS+=("FORGE_PRESENT_DEBUG=${FORGE_PRESENT_DEBUG}")
  fi
fi

# Build gamescope command line using only verified flags from gamescope --help.
GS_ARGS=(
  "$GAMESCOPE_BIN"
  --backend drm
  -W "$WIDTH"
  -H "$HEIGHT"
  -w "$WIDTH"
  -h "$HEIGHT"
  -r "$REFRESH"
  --prefer-output "$OUTPUT"
)

if [[ "$HDR" -eq 1 ]]; then
  GS_ARGS+=(--hdr-enabled)
fi
if [[ "$VRR" -eq 1 ]]; then
  GS_ARGS+=(--adaptive-sync)
fi
if [[ "$TEARING" -eq 1 ]]; then
  GS_ARGS+=(--immediate-flips)
fi

if [[ "${#CHILD_ENV_VARS[@]}" -gt 0 ]]; then
  GS_ARGS+=(-- env "${CHILD_ENV_VARS[@]}" "${USER_CMD[@]}")
else
  GS_ARGS+=(-- "${USER_CMD[@]}")
fi

LAUNCH_CMD=()
if [[ "$CCD0" -eq 1 ]]; then
  LAUNCH_CMD=(taskset -c "$CCD0_CPUS" "${GS_ARGS[@]}")
else
  LAUNCH_CMD=("${GS_ARGS[@]}")
fi

ON_LINUX_VT=0
CURRENT_TTY="$(tty 2>/dev/null || true)"
if [[ -t 0 && "$CURRENT_TTY" =~ ^/dev/tty[0-9]+$ ]]; then
  ON_LINUX_VT=1
fi

SYSTEMD_RUN_CMD=(
  sudo systemd-run
  --wait
  --collect
  "--unit=${UNIT_NAME}"
  -p "User=${RUN_USER}"
  -p "Group=${RUN_GROUP}"
  -p PAMName=login
  -p TTYPath=/dev/tty7
  -p StandardInput=tty
  -p StandardOutput=journal
  -p StandardError=journal
  -p TTYReset=yes
  -p TTYVHangup=yes
  -p "WorkingDirectory=${PWD}"
)
for kv in "${ENV_VARS[@]}"; do
  SYSTEMD_RUN_CMD+=("--setenv=${kv}")
done
SYSTEMD_RUN_CMD+=(-- "${LAUNCH_CMD[@]}")

format_cmd() {
  local out=""
  local arg
  for arg in "$@"; do
    out+="$(printf '%q ' "$arg")"
  done
  printf '%s\n' "${out% }"
}

MODESET_FILE="/sys/module/nvidia_drm/parameters/modeset"
MODESET_VAL="missing"
if [[ -r "$MODESET_FILE" ]]; then
  MODESET_VAL="$(cat "$MODESET_FILE")"
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] nvidia_drm.modeset=${MODESET_VAL} (required: Y)"
  echo "[DRY-RUN] gamescope=${GAMESCOPE_BIN} (executable: $([[ -x "$GAMESCOPE_BIN" ]] && echo yes || echo no))"
  echo "[DRY-RUN] mode=${WIDTH}x${HEIGHT}@${REFRESH}Hz output=${OUTPUT} hdr=${HDR} vrr=${VRR} tearing=${TEARING} ccd0=${CCD0} capture=${CAPTURE}"
  echo "[DRY-RUN] tty=${CURRENT_TTY:-none} on_linux_vt=${ON_LINUX_VT}"
  echo "[DRY-RUN] env:"
  for kv in "${ENV_VARS[@]}"; do
    echo "  ${kv}"
  done
  echo "[DRY-RUN] step 1: sudo systemctl stop greetd"
  echo "[DRY-RUN] step 2: wait up to 5s for /dev/dri/card0 DRM master release"
  if [[ "$ON_LINUX_VT" -eq 1 ]]; then
    echo "[DRY-RUN] step 3 (direct VT): $(format_cmd env "${ENV_VARS[@]}" "${LAUNCH_CMD[@]}")"
  else
    echo "[DRY-RUN] step 3 (VT 7 via systemd-run): $(format_cmd "${SYSTEMD_RUN_CMD[@]}")"
  fi
  echo "[DRY-RUN] trap cleanup: stop ${UNIT_NAME} if active, sudo systemctl start greetd, wait for Xorg :0"
  exit 0
fi

if [[ "$MODESET_VAL" != "Y" ]]; then
  echo "forge-run-gamescope-drm: ${MODESET_FILE} is '${MODESET_VAL}', expected 'Y'" >&2
  exit 1
fi

if [[ ! -x "$GAMESCOPE_BIN" ]]; then
  echo "forge-run-gamescope-drm: gamescope binary not executable at '${GAMESCOPE_BIN}'" >&2
  exit 1
fi

drm_master_held() {
  if sudo test -r /sys/kernel/debug/dri/0/clients 2>/dev/null; then
    sudo awk 'NR > 1 && $4 == "y" { found = 1 } END { exit !found }' /sys/kernel/debug/dri/0/clients
    return $?
  fi
  pgrep -x Xorg >/dev/null 2>&1
}

wait_for_drm_release() {
  local waited=0
  local max_tenths=50
  while drm_master_held; do
    if [[ "$waited" -ge "$max_tenths" ]]; then
      echo "forge-run-gamescope-drm: timed out waiting 5s for /dev/dri/card0 DRM master release" >&2
      return 1
    fi
    sleep 0.1
    waited=$((waited + 1))
  done
  return 0
}

wait_for_xorg() {
  local waited=0
  local max_tenths=80
  while [[ ! -S /tmp/.X11-unix/X0 ]]; do
    if [[ "$waited" -ge "$max_tenths" ]]; then
      echo "forge-run-gamescope-drm: warn: Xorg :0 socket did not appear within 8s after greetd restart" >&2
      return 0
    fi
    sleep 0.1
    waited=$((waited + 1))
  done
  return 0
}

cleanup() {
  local rc=$?
  if [[ "$CLEANUP_DONE" -eq 1 ]]; then
    return "$rc"
  fi
  CLEANUP_DONE=1
  trap - EXIT INT TERM HUP

  if systemctl is-active --quiet "${UNIT_NAME}.service" 2>/dev/null || \
     systemctl is-failed --quiet "${UNIT_NAME}.service" 2>/dev/null; then
    sudo systemctl stop "${UNIT_NAME}.service" 2>/dev/null || true
    sudo systemctl reset-failed "${UNIT_NAME}.service" 2>/dev/null || true
  fi

  if [[ "$GREETD_STOPPED" -eq 1 ]]; then
    sudo systemctl start greetd || true
    wait_for_xorg
  fi
  return "$rc"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

GREETD_STOPPED=1
sudo systemctl stop greetd
wait_for_drm_release

if [[ "$ON_LINUX_VT" -eq 1 ]]; then
  env "${ENV_VARS[@]}" "${LAUNCH_CMD[@]}"
else
  sudo chvt 7 2>/dev/null || true
  "${SYSTEMD_RUN_CMD[@]}"
fi
