#!/usr/bin/env bash
# Benchmark launcher wrapper that does NOT edit /usr/local/bin/forge-gamescope-run.
# Overrides MangoHud fps_limit=0 (uncapped) and optionally pins to CCD0.
set -euo pipefail
APPID="${1:?usage: run-game.sh <appid> <log_dir> [duration_s] [pin_ccd0=0|1] [extra_args...]}"
LOG_DIR="${2:?missing log_dir}"
DUR="${3:-60}"
PIN="${4:-0}"
shift 4 || true
mkdir -p "$LOG_DIR"
export MANGOHUD=1
export MANGOHUD_DLSYM=1
export MANGOHUD_CONFIG="no_display=0,fps_limit=0,output_folder=${LOG_DIR},log_duration=${DUR},autostart_log=1"
export PROTON_ENABLE_NVAPI=1
export VKD3D_CONFIG=dxr,dxr11
export __GL_SYNC_TO_VBLANK=0
export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
CMD=(steam -applaunch "$APPID" "$@")
if [[ "$PIN" == "1" ]]; then
  CMD=(taskset -c 0-7,16-23 "${CMD[@]}")
fi
exec "${CMD[@]}"
