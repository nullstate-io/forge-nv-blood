#!/usr/bin/env bash
# Safe metamode tester with automatic revert timer + trap.
# Usage: display/try-mode.sh "<metamode>" [seconds=20]
# Example: display/try-mode.sh "HDMI-0: 3840x2160_240 +0+0 {AllowGSYNC=Off}" 20
# To keep the tested mode, run `touch display/.keep` before the timer expires.
set -euo pipefail

MODE="${1:?usage: try-mode.sh \"<metamode>\" [seconds]}"
SECS="${2:-20}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
KEEP="$REPO/display/.keep"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$REPO/display/tests/$TS"
mkdir -p "$OUT"

export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"

SAVED_RAW="$(nvidia-settings -t -q CurrentMetaMode)"
# Strip leading "id=.., switchable=.., source=.. :: " prefix if present
SAVED_MODE="${SAVED_RAW#*:: }"
SAVED_MODE="$(echo "$SAVED_MODE" | sed "s/^[[:space:]]*//;s/[[:space:]]*$//")"
echo "Saved mode: $SAVED_MODE" | tee "$OUT/summary.txt"
echo "Test mode:  $MODE" | tee -a "$OUT/summary.txt"
echo "Timeout:    ${SECS}s" | tee -a "$OUT/summary.txt"

DMESG_LINES="$(sudo dmesg | wc -l)"
XLOG_FILE="/var/log/Xorg.0.log"
XLOG_LINES="$(wc -l < "$XLOG_FILE" 2>/dev/null || echo 0)"
rm -f "$KEEP"

RESTORED=0
restore() {
  if [[ "$RESTORED" -eq 0 ]]; then
    RESTORED=1
    echo "Reverting to: $SAVED_MODE" | tee -a "$OUT/summary.txt"
    nvidia-settings --assign "CurrentMetaMode=$SAVED_MODE" >> "$OUT/summary.txt" 2>&1 || true
    sleep 1
    sudo dmesg | tail -n +"$((DMESG_LINES + 1))" > "$OUT/dmesg-delta.txt" 2>&1 || true
    tail -n +"$((XLOG_LINES + 1))" "$XLOG_FILE" > "$OUT/xorg-delta.txt" 2>&1 || true
    echo "Logs saved to $OUT"
  fi
}

trap restore EXIT INT TERM HUP

nvidia-settings --assign "CurrentMetaMode=$MODE" >> "$OUT/summary.txt" 2>&1
for i in $(seq 1 "$SECS"); do
  if [[ -f "$KEEP" ]]; then
    echo "KEEP marker detected at ${i}s; retaining $MODE" | tee -a "$OUT/summary.txt"
    RESTORED=1
    rm -f "$KEEP"
    sudo dmesg | tail -n +"$((DMESG_LINES + 1))" > "$OUT/dmesg-delta.txt" 2>&1 || true
    tail -n +"$((XLOG_LINES + 1))" "$XLOG_FILE" > "$OUT/xorg-delta.txt" 2>&1 || true
    exit 0
  fi
  sleep 1
done
echo "Timer expired without $KEEP; auto-reverting." | tee -a "$OUT/summary.txt"
