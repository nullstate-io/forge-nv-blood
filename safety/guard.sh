#!/usr/bin/env bash
set -euo pipefail
STATE_DIR="/var/lib/forge-nv"
MARKER="$STATE_DIR/test-in-progress"
SAVED_SYSCTL="$STATE_DIR/saved-sysctl.env"
PING_PID_FILE="$STATE_DIR/wd-ping.pid"
CMD="${1:-status}"

write_sysctl() {
  local k="$1" v="$2"
  sysctl -w "${k}=${v}" >/dev/null 2>&1 || echo "warn: sysctl $k=$v failed" >&2
}

save_sysctls() {
  mkdir -p "$STATE_DIR"
  : > "$SAVED_SYSCTL"
  for k in kernel.panic kernel.panic_on_oops kernel.watchdog kernel.nmi_watchdog kernel.hardlockup_panic kernel.softlockup_panic kernel.hung_task_timeout_secs kernel.hung_task_panic; do
    val="$(sysctl -n "$k" 2>/dev/null || true)"
    [[ -n "$val" ]] && printf "%s=%s\n" "$k" "$val" >> "$SAVED_SYSCTL"
  done
}

arm() {
  [[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
  mkdir -p "$STATE_DIR"
  [[ -f "$SAVED_SYSCTL" ]] || save_sysctls

  write_sysctl kernel.panic 10
  write_sysctl kernel.panic_on_oops 1
  write_sysctl kernel.watchdog 1
  write_sysctl kernel.nmi_watchdog 1
  write_sysctl kernel.hardlockup_panic 1
  write_sysctl kernel.softlockup_panic 1
  write_sysctl kernel.hung_task_timeout_secs 120
  write_sysctl kernel.hung_task_panic 1

  modprobe efi_pstore 2>&1 || echo "warn: efi_pstore failed to load" >&2
  modprobe sp5100_tco 2>&1 || echo "warn: sp5100_tco failed to load" >&2

  if [[ -e /dev/watchdog ]]; then
    echo "watchdog: /dev/watchdog present"
    wdctl /dev/watchdog 2>&1 || true
    if [[ ! -f "$PING_PID_FILE" ]] || ! kill -0 "$(cat "$PING_PID_FILE" 2>/dev/null)" 2>/dev/null; then
      nohup bash -c "exec 3>/dev/watchdog; trap \"printf V >&3; exit 0\" TERM INT; while true; do printf \"\\0\" >&3 || exit 1; sleep 5; done" >/dev/null 2>&1 &
      echo $! > "$PING_PID_FILE"
      echo "watchdog: pinger started pid=$(cat "$PING_PID_FILE")"
    fi
  else
    echo "watchdog: /dev/watchdog NOT present (hard-hang net = NMI hardlockup detector only)"
  fi

  date -u +"%Y-%m-%dT%H:%M:%SZ" > "$MARKER"
  echo "guard: armed (marker=$MARKER)"
}

disarm() {
  [[ "${EUID}" -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
  if [[ -f "$PING_PID_FILE" ]]; then
    pid="$(cat "$PING_PID_FILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
      sleep 0.5
    fi
    rm -f "$PING_PID_FILE"
  fi
  if [[ -f "$SAVED_SYSCTL" ]]; then
    while IFS="=" read -r k v; do
      [[ -n "$k" && -n "$v" ]] && write_sysctl "$k" "$v"
    done < "$SAVED_SYSCTL"
    rm -f "$SAVED_SYSCTL"
  fi
  rm -f "$MARKER"
  echo "guard: disarmed"
}

status() {
  echo "marker: $([[ -f "$MARKER" ]] && cat "$MARKER" || echo absent)"
  echo "watchdog: $(ls -l /dev/watchdog* 2>/dev/null || echo none)"
  echo "sp5100_tco: $(lsmod | awk "\$1==\"sp5100_tco\"{print \"loaded\"}" || true)"
  echo "efi_pstore: $(lsmod | awk "\$1==\"efi_pstore\"{print \"loaded\"}" || true)"
  for k in kernel.panic kernel.panic_on_oops kernel.watchdog kernel.nmi_watchdog kernel.hardlockup_panic kernel.softlockup_panic kernel.hung_task_timeout_secs kernel.hung_task_panic; do
    echo "  $k = $(sysctl -n "$k" 2>/dev/null || echo N/A)"
  done
}

case "$CMD" in
  arm) arm ;;
  disarm) disarm ;;
  status) status ;;
  *) echo "usage: $0 arm|disarm|status" >&2; exit 2 ;;
esac
