#!/usr/bin/env bash
# Persisted Forge display mode (invoked by /usr/local/bin/forge-x11-init).
# Sets YCbCr422 (ColorSpace=1) BEFORE switching to 3840x2160_240 to avoid
# the single-head RGB/YCbCr444 half-screen corruption on PA32UCDM (620.70.10).
set -euo pipefail
export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
nvidia-settings -a "[dpy:HDMI-0]/ColorSpace=1" >/dev/null
nvidia-settings --assign CurrentMetaMode="HDMI-0: 3840x2160_240 +0+0 {AllowGSYNC=Off}" >/dev/null
