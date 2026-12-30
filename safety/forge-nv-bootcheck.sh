#!/usr/bin/env bash
set -euo pipefail
MARKER="/var/lib/forge-nv/test-in-progress"
REPO="/home/ian/work/blood/forge-nv-blood"
if [[ ! -f "$MARKER" ]]; then
  exit 0
fi
TS="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="$REPO/safety/crashes/$TS"
mkdir -p "$DEST"
cp "$MARKER" "$DEST/marker.txt" || true
if [[ -d /sys/fs/pstore ]]; then
  ls -la /sys/fs/pstore > "$DEST/pstore-ls.txt" 2>&1 || true
  cp -a /sys/fs/pstore/. "$DEST/pstore/" 2>/dev/null || true
fi
journalctl -b -1 -k --no-pager > "$DEST/prev-boot-kernel.log" 2>&1 || true
nvidia-smi > "$DEST/nvidia-smi-recovery.txt" 2>&1 || true
chown -R ian:ian "$REPO/safety/crashes" || true
rm -f "$MARKER"
logger -t forge-nv-bootcheck "Captured crash artifacts to $DEST and cleared test-in-progress marker"
