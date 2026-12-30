#!/usr/bin/env bash
# Deterministic ~56 s UE5 traversal + camera sweep in Expedition 33 opening terrace.
# Starts from EXPEDITION_0.sav spawn facing the railing/monolith.
# Stays clear of Maelle/cutscene triggers while cycling vista, pergola foliage,
# shadows, DOF, and Lumiere city skyline.
set -euo pipefail
export DISPLAY="${DISPLAY:-:0}"

sweep_yaw() {
  local dx="$1" steps="$2" interval="$3"
  for ((i=0; i<steps; i++)); do
    xdotool mousemove_relative -- "$dx" 0
    sleep "$interval"
  done
}

# Brief settle after Shift_L+F2 starts MangoHud logging
sleep 1.0

# 3 identical ~18.2 s cycles (total ~55.6 s inside 60 s MangoHud log window)
for cycle in 1 2 3; do
  # Step back from railing under pergola (foliage/shadows/DOF)
  xdotool keydown s; sleep 1.0; xdotool keyup s
  sleep 0.3
  # Pan right across pergola & Lumiere skyline (~180 deg)
  sweep_yaw 18 90 0.05
  sleep 0.3
  # Pan left across monolith & bay (~270 deg)
  sweep_yaw -18 135 0.05
  sleep 0.3
  # Return right to railing view (~90 deg)
  sweep_yaw 18 45 0.05
  sleep 0.3
  # Walk back toward railing vista
  xdotool keydown w; sleep 1.0; xdotool keyup w
  sleep 0.3
done
