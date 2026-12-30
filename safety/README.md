# Forge NVIDIA Blood Safety Net

## Doctrine
- Custom kernel modules (`forge_nv_blood`, `forge_nv_probe`, etc.) are **never** installed into `/lib/modules`, the initramfs, or `/etc/modprobe.d`.
- Custom modules are only `insmod`-ed from this repo after cleanly unloading the stock `nvidia*` stack. Any reboot therefore comes back on stock `620.70.10` automatically.
- Stock `initrd.img-7.0.0-44-generic` is backed up to `/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`.
- GRUB entry `"Forge stock 620.70.10 (known-good)"` boots the backup initrd with `module_blacklist=forge_nv_blood,forge_nv_probe`. `GRUB_DEFAULT` is unchanged.

## Scripts
- `snapshot.sh` — Records sha256 checksums, params, IRQ affinities, and service states into `safety/stock-manifest.json`.
- `guard.sh arm|disarm|status` — Arms kernel panic/lockup/hung-task sysctls, loads `sp5100_tco` and `efi_pstore`, starts a watchdog pinger if `/dev/watchdog` appears, and writes `/var/lib/forge-nv/test-in-progress`.
- `rollback.sh` — Unloads any `forge_*` module, reloads stock `nvidia*`, restarts display/services to snapshot states, runs smoke checks.
- `forge-nv-bootcheck.service` — Enabled oneshot service. If `/var/lib/forge-nv/test-in-progress` exists at boot, archives `/sys/fs/pstore/*` and `journalctl -b -1 -k` to `safety/crashes/<ts>/` and clears the marker.
