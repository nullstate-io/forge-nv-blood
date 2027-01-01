#!/usr/bin/env bash
# Opt-in wrapper to pin a game/Proton launch strictly to Ryzen 9 9950X3D CCD0 (96 MiB 3D V-Cache).
set -euo pipefail
CCD0_CPUS="${FORGE_GAME_CPUS:-0-7,16-23}"
exec taskset -c "$CCD0_CPUS" "$@"
