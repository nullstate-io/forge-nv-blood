# Forge `sysrq c` Watchdog & Crash-Recovery Proof

- **Date:** 2026-12-31 (Ian approved reboot window: `"2. Yes, I approve."`)
- **Host / Kernel:** `ian@forge`, Ubuntu 24.04.5, kernel `7.0.0-44-generic`
- **Hardware watchdog:** `sp5100_tco` at `0xfeb00000` (`/dev/watchdog`, 60 s timeout, `KEEPALIVEPING`, pinger PID `3689233`)
- **Sysctl guard:** `kernel.panic=10`, `panic_on_oops=1`, `watchdog=1`, `nmi_watchdog=1`, `hardlockup_panic=1`, `softlockup_panic=1`, `hung_task_timeout_secs=120`, `hung_task_panic=1`

## Timeline
- `2026-12-31T00:57:21Z` — `sudo safety/guard.sh arm` created `/var/lib/forge-nv/test-in-progress`
- `2026-12-31T00:58:09Z` — Controlled panic triggered: `sudo sh -c "sync && sync && echo c > /proc/sysrq-trigger"` (SSH dropped rc=255)
- `2026-12-31T00:58:35Z` — Fresh boot completed (`uptime -s` = `2026-12-31 04:58:35 +04`; **26 s** total panic -> reboot -> kernel up)
- `2026-12-31T00:58:42Z` — `forge-nv-bootcheck.service` ran (**33 s** post-panic), saved `safety/crashes/20261231T005842Z/`, and cleared `/var/lib/forge-nv/test-in-progress`

## Crash Capture Proof (`efi_pstore`)
`systemd-pstore.service` archived the full crash dump into `/var/lib/systemd/pstore/1798678690/001/` (14 `dmesg-efi_pstore-*` files, ~200 KB total) at `t=5.08 s` and emptied `/sys/fs/pstore` before `forge-nv-bootcheck.service` ran.

```
<6>[293702.269136] sysrq: Trigger a crash
<0>[293702.269142] Kernel panic - not syncing: sysrq triggered crash
<4>[293702.269149] Call Trace:
<4>[293702.269161]  sysrq_handle_crash+0x1a/0x20
<4>[293702.269163]  __handle_sysrq+0xe5/0x260
<4>[293702.269164]  write_sysrq_trigger+0x62/0x90
```

## Post-Recovery Verification
- Stock `620.70.10` loaded cleanly (`nvidia-smi-recovery.txt`: RTX 5090, 32607 MiB, 46 C)
- Display recovered at **`240.004 Hz`**, `ColorSpace=1` (`YCbCr422`)
- Services: `forged=active`, `forge-sunshine=inactive`, `forge-blood-serve=inactive`; `forge-media-api` is `disabled` so it remained `inactive` post-reboot (and podman `blood-ci` stayed in `Created` while `blood-forge` auto-started)
- Note on power cap: `nvidia-smi-recovery.txt` showed `600W` at `04:58:42`, then `forged` (`server.py:1249`, one-shot at startup only) applied persisted `FORGE-500W` (`500.00 W`).
- Follow-up note: `prev-boot-kernel.log` showed repeated `x86/split lock detection: #DB` bus-lock traps from Sunshine `video::capture` and `Xorg` during 4K120 AV1 streaming.
