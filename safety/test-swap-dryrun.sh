#!/usr/bin/env bash
# Dry-run test harness for safety/swap-stage2a.sh.
# Strictly read-only: NEVER executes a real swap, insmod, rmmod, modprobe, or systemctl mutation.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SWAPPER="$SCRIPT_DIR/swap-stage2a.sh"
PASS=0
FAIL=0

ok()   { printf 'PASS: %s\n' "$*"; PASS=$((PASS + 1)); }
fail() { printf 'FAIL: %s\n' "$*" >&2; FAIL=$((FAIL + 1)); }

snapshot_live_state() {
  {
    echo "=== modules ==="
    awk '$1 ~ /^(nvidia|forge_)/ {print $1, $2, $3}' /proc/modules | sort
    echo "=== guard ==="
    if [[ -f /var/lib/forge-nv/test-in-progress ]]; then
      echo "present:$(cat /var/lib/forge-nv/test-in-progress)"
    else
      echo "absent"
    fi
    echo "=== services ==="
    for s in forged forge-media-api forge-blood-serve greetd forge-sunshine nvidia-persistenced; do
      st="$(systemctl is-active "$s" 2>/dev/null)" || true
      printf '%s=%s\n' "$s" "${st:-unknown}"
    done
  }
}

BEFORE="$(snapshot_live_state)"

# 1. Syntax checks
if bash -n "$SWAPPER" "$SCRIPT_DIR/test-swap-dryrun.sh"; then
  ok "bash -n syntax check"
else
  fail "bash -n syntax check"
fi

# 2. status (read-only)
STATUS_OUT=""
if STATUS_OUT="$("$SWAPPER" status 2>&1)"; then
  for hdr in "Modules (nvidia" "/proc/driver/forge-nv" "nvidia-smi" "Display (:0)" "Services" "IRQ Affinities" "Kernel Threads"; do
    if printf '%s\n' "$STATUS_OUT" | grep -qF "$hdr"; then
      ok "status contains '$hdr'"
    else
      fail "status missing '$hdr'"
    fi
  done
else
  fail "status exited non-zero"
fi

# 3. --dry-run across all mutating subcommands (both flag positions tested)
assert_dry_run() {
  local label="$1"
  shift
  local out
  if ! out="$("$SWAPPER" "$@" 2>&1)"; then
    fail "$label exited non-zero"
    printf '%s\n' "$out" >&2
    return
  fi

  if printf '%s\n' "$out" | grep -qF "[DRY-RUN]"; then
    ok "$label emitted [DRY-RUN] plan"
  else
    fail "$label did not emit [DRY-RUN] plan"
  fi

  if printf '%s\n' "$out" | grep -qF "COMPLETE (0 live changes)"; then
    ok "$label reported 0 live changes"
  else
    fail "$label missing completion marker"
  fi

  # Ensure no dry-run command line targets /lib/modules, /boot, or /etc/modprobe.d
  if printf '%s\n' "$out" | grep -E '^  \[DRY-RUN\].*(/lib/modules|/boot/|/etc/modprobe\.d)'; then
    fail "$label touched forbidden path in dry-run plan"
  else
    ok "$label avoids /lib/modules, /boot, /etc/modprobe.d"
  fi

  # When pre-integration .ko files are absent, verify clean [CHECK] reporting
  case "$label" in
    load-modeset*|load-drm*|load-all*)
      if printf '%s\n' "$out" | grep -qE '\[CHECK\] .*\.ko: (OK|MISSING|MISMATCH|ABSENT)'; then
        ok "$label performed .ko/vermagic preflight check"
      else
        fail "$label missing [CHECK] line for .ko"
      fi
      ;;
  esac
}

assert_dry_run "load-modeset (--dry-run before)" --dry-run load-modeset
assert_dry_run "load-modeset (--dry-run after)" load-modeset --dry-run
assert_dry_run "load-drm" --dry-run load-drm
assert_dry_run "load-all" --dry-run load-all
assert_dry_run "restore-stock" --dry-run restore-stock

# 4. Mode-specific unload/load invariants
lm_out="$("$SWAPPER" --dry-run load-modeset)"
if printf '%s\n' "$lm_out" | grep -q 'rmmod nvidia_modeset' && \
   ! printf '%s\n' "$lm_out" | grep -q 'rmmod nvidia$' && \
   ! printf '%s\n' "$lm_out" | grep -q 'rmmod nvidia_uvm' && \
   printf '%s\n' "$lm_out" | grep -q 'insmod .*kernel/modeset/nvidia-modeset\.ko' && \
   printf '%s\n' "$lm_out" | grep -q 'modprobe nvidia_drm'; then
  ok "load-modeset keeps stock nvidia + nvidia_uvm and reloads stock nvidia_drm"
else
  fail "load-modeset plan invariant failed"
fi

ld_out="$("$SWAPPER" --dry-run load-drm)"
if printf '%s\n' "$ld_out" | grep -q 'insmod .*kernel/modeset/nvidia-modeset\.ko' && \
   printf '%s\n' "$ld_out" | grep -q 'insmod .*kernel/drm/nvidia-drm\.ko' && \
   ! printf '%s\n' "$ld_out" | grep -q 'rmmod nvidia_uvm'; then
  ok "load-drm loads custom modeset + drm while keeping stock nvidia + nvidia_uvm"
else
  fail "load-drm plan invariant failed"
fi

la_out="$("$SWAPPER" --dry-run load-all)"
if printf '%s\n' "$la_out" | grep -q 'rmmod nvidia_uvm' && \
   printf '%s\n' "$la_out" | grep -q 'rmmod nvidia ' && \
   printf '%s\n' "$la_out" | grep -q 'insmod .*kernel/nv/nvidia\.ko' && \
   printf '%s\n' "$la_out" | grep -q 'insmod .*kernel/modeset/nvidia-modeset\.ko' && \
   printf '%s\n' "$la_out" | grep -q 'insmod .*kernel/drm/nvidia-drm\.ko'; then
  ok "load-all unloads full stack and loads custom nv + modeset + drm (+ uvm)"
else
  fail "load-all plan invariant failed"
fi

rs_out="$("$SWAPPER" --dry-run restore-stock)"
if printf '%s\n' "$rs_out" | grep -q 'modprobe nvidia$' && \
   printf '%s\n' "$rs_out" | grep -q 'modprobe nvidia_modeset$' && \
   printf '%s\n' "$rs_out" | grep -q 'modprobe nvidia_drm$' && \
   printf '%s\n' "$rs_out" | grep -q 'modprobe nvidia_uvm$' && \
   printf '%s\n' "$rs_out" | grep -q 'nvidia-smi -pl 600'; then
  ok "restore-stock modprobes all stock modules and restores PL 600W"
else
  fail "restore-stock plan invariant failed"
fi

# 5. Non-root refusal check
if [[ "${EUID}" -ne 0 ]]; then
  if "$SWAPPER" load-modeset >/dev/null 2>&1; then
    fail "non-root load-modeset unexpectedly succeeded"
  else
    ok "non-root load-modeset refused"
  fi
fi

# 6. Confirm zero live state changes
AFTER="$(snapshot_live_state)"
if [[ "$BEFORE" == "$AFTER" ]]; then
  ok "live state unchanged (modules, guard marker, services identical)"
else
  fail "live state CHANGED during dry-run tests"
  diff -u <(printf '%s\n' "$BEFORE") <(printf '%s\n' "$AFTER") >&2 || true
fi

printf '\nSummary: %d passed, %d failed\n' "$PASS" "$FAIL"
[[ "$FAIL" -eq 0 ]]
