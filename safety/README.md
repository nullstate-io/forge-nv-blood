# Safety Net and Rollback

## Policy

- Custom kernel modules (`nvidia.ko`, `nvidia-modeset.ko`, `nvidia-drm.ko`, `forge_nv_probe.ko`, and future Stage 2B modules) are **never** installed into `/lib/modules`, the initramfs (`/boot`), or `/etc/modprobe.d`.
- Custom modules are loaded only via `insmod` from this repository after unloading the stock `nvidia*` stack. Any reboot returns automatically to the stock `620.70.10` DKMS modules.
- The stock initramfs is backed up alongside the running kernel as `initrd.img-<krel>.stock-620.70.10`.
- A dedicated GRUB entry (`"Forge stock 620.70.10 (known-good)"`) boots the backup initramfs with `module_blacklist=forge_nv_blood,forge_nv_probe`. `GRUB_DEFAULT` is unchanged.

## Scripts

### `safety/guard.sh`

Manages the kernel panic and watchdog safety net around guarded module tests:

- `sudo safety/guard.sh arm`: saves current sysctls to `/var/lib/forge-nv/saved-sysctl.env`, sets `kernel.panic=10`, `kernel.panic_on_oops=1`, `kernel.watchdog=1`, `kernel.nmi_watchdog=1`, `kernel.hardlockup_panic=1`, `kernel.softlockup_panic=1`, `kernel.hung_task_timeout_secs=120`, and `kernel.hung_task_panic=1`, loads `sp5100_tco` and `efi_pstore`, starts a `/dev/watchdog` pinger when `/dev/watchdog` is present, and creates `/var/lib/forge-nv/test-in-progress`.
- `sudo safety/guard.sh disarm`: stops the watchdog pinger cleanly, restores saved sysctls, and removes `/var/lib/forge-nv/test-in-progress`.
- `safety/guard.sh status`: read-only report of the marker, watchdog device, `sp5100_tco`, `efi_pstore`, and panic/lockup sysctls.

### `safety/swap-stage2a.sh`

Rollback-safe live module swapper with automatic failure recovery and Stage 2B validation:

```sh
safety/swap-stage2a.sh status
safety/swap-stage2a.sh --dry-run load-all
sudo safety/swap-stage2a.sh --arm load-all
sudo safety/swap-stage2a.sh restore-stock
```

Subcommands:

- `load-modeset`: swaps `nvidia_modeset` to `kernel/modeset/nvidia-modeset.ko` and reloads stock `nvidia_drm`.
- `load-drm`: swaps `nvidia_modeset` and `nvidia_drm` to custom `.ko` files while keeping stock `nvidia` and `nvidia_uvm`.
- `load-all`: swaps `nvidia`, `nvidia_modeset`, and `nvidia_drm` (plus `nvidia_uvm` if `kernel/uvm/nvidia-uvm.ko` exists).
- `restore-stock`: unloads any custom `forge_*` and `nvidia*` modules, reloads stock `nvidia*` via `modprobe`, restarts services, and restores the 600W power limit.
- `status`: read-only view of loaded modules, `/proc/driver/forge-nv/*`, Stage 2B procfs nodes (`/proc/driver/forge-nv/gsp_rpc`, `/proc/driver/forge-nv/vram_fifo`, `/proc/driver/forge-nv-modeset`), `dmesg` error count, `.o_binary` symlink count, `nvidia-smi`, active display mode/ColorSpace, services, IRQ affinities, and kernel threads.

Flags and environment:

- `--dry-run`: prints the full command plan and runs `.ko`/vermagic/symlink preflight checks without changing live state.
- `--arm`: calls `safety/guard.sh arm` automatically when `/var/lib/forge-nv/test-in-progress` is absent.
- `FORGE_REQUIRE_SRC2B=1`: enforces zero `*.o` symlinks pointing to `*.o_binary` under `kernel/` (refuses swaps if any remain).

Post-load validation snapshots `dmesg` errors before unloading, verifies display mode/ColorSpace after loading, reads any present Stage 2B procfs nodes, and fails closed (triggering automatic rollback) if the `dmesg` error count increases.

### `safety/rollback.sh`

Manual emergency recovery script (root required): unloads any `forge_*` modules, runs `modprobe` for `nvidia`, `nvidia_modeset`, `nvidia_drm`, and `nvidia_uvm`, verifies `nvidia-smi`, and restarts display/media services.

### `safety/forge-nv-bootcheck.service`

Enabled oneshot systemd unit that runs `safety/forge-nv-bootcheck.sh` after boot. When `/var/lib/forge-nv/test-in-progress` is still present after a panic or hard reset, it archives `/sys/fs/pstore/*`, `journalctl -b -1 -k`, and `nvidia-smi` output into `safety/crashes/<timestamp>/` and clears the marker. Stock `620.70.10` boot recovery does not depend on this service or on repository files.

### `safety/snapshot.sh`

Captures baseline module checksums, parameters, IRQ affinities, and service states into `safety/stock-manifest.json`.

### `safety/test-swap-dryrun.sh`

Non-destructive dry-run regression suite validating `swap-stage2a.sh` syntax, `status` output, forbidden-path guards, mode invariants, non-root refusal, and unchanged live state.

## Rollback Procedure

1. If the session is responsive, run `sudo safety/swap-stage2a.sh restore-stock` (or `sudo safety/rollback.sh`), then `sudo safety/guard.sh disarm` once `status` looks clean.
2. If a module panics or hangs, the kernel panic timer or hardware watchdog reboots straight into stock `620.70.10`.
3. After reboot, check `safety/crashes/<timestamp>/` for captured pstore and kernel logs, and confirm `safety/guard.sh status` reports `marker: absent`.
4. If recovery ever fails to boot normally, choose `"Forge stock 620.70.10 (known-good)"` in GRUB.
