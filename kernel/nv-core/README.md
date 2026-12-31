# `kernel/nv-core`

Pure-Blood Ring-0 OS core policy and telemetry module for `forge-nv-blood` (single-GPU RTX 5090 / `GB202`), compiled to `build/forge_nv_os_core.o_shipped` via `tools/blood-kbuild` (Blood `0.0.28`, `--trap-mode return`, `0` `ud2`).

## Modules

- `nv_core.blood`: `Gb202DevState` lifecycle state machine, ioctl classification (`NV_ESC_RM_CONTROL`, `NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`, `NV_ESC_RM_ALLOC`, `NV_ESC_RM_FREE`), telemetry counters (`NvOsStats`, `@overflow(wrap)` so ISR and ioctl paths emit no trap call), and the `BOOT42` GB202 decoder with `0xFFFF_FFFF` sentinel guard. `kernel/nv/nv-pci.c` uses the decoder to refuse non-GB202 GPUs at probe.
- `bar1_policy.blood`: overflow-safe, 4 KiB-aligned BAR1 mmap validator. Window base and size are read from the device's PCI resource (`pci_resource_start`/`len`) at runtime.
- `entry.blood`: `@c_fn(..., signal_safe: true)` C ABI exports declared in `forge_nv_os_core.h`:
  - `forge_nv_os_state_step`
  - `forge_nv_os_ioctl_classify`
  - `forge_nv_os_validate_bar1_mmap`
  - `forge_nv_os_note_dmabuf_export`
  - `forge_nv_os_note_irq`
  - `forge_nv_os_boot42_decode`
- `nv_core_tests.blood`: zero-heap-allocation unit and regression tests.

## Policy This Package Does Not Apply (Audit Fixes, 2027-01-01)

- **No registry overrides (C-1):** `kernel/nv/os-registry.c` has zero diff against stock `620.70.10`. User `NVreg_*` module parameters win, and upstream defaults apply when unset (including `InitializeSystemMemoryAllocations=1`). Opt-in workstation tuning lives in `tune/forge-tuned.modprobe.conf.example`.
- **No hard-coded CPU topology (M-1):** kthread and MSI-X affinity is opt-in through the `nvidia.ko` parameter `forge_affinity_cpus=<cpulist>` (default unset = upstream scheduler placement). MSI-X affinity hints are cleared on `nv_start_device` failure (L-8).
- **Non-fatal trap bridge (L-1):** `forge_nv_kernel_trap` in `nvidia.ko` uses `WARN_ONCE` + `pr_err_ratelimited` with `--trap-mode return` (`0` `ud2`).

## Concurrency & `/proc/driver/forge-nv/stats`

`nvidia.ko` keeps one `NvOsStats` per CPU, updates counters with `local_irq_save`, tracks `msix_vectors_pinned` and `kthreads_pinned` with atomic gauges, and sums all CPUs on read. `/proc/driver/forge-nv/stats` publishes:

- `ioctl_total`, `rm_control_calls`, `trigger_fifo_0x20800308_calls`, `rm_alloc_calls`, `rm_free_calls`
- `bar1_mmaps`, `bar1_rejected`, `dmabuf_exports`, `irq_total`
- `msix_vectors_pinned`, `kthreads_pinned` (`0` unless `forge_affinity_cpus` is set)

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
../../tools/blood-kbuild/build/blood-kbuild \
  --target x86_64-unknown-linux-kernel \
  --trap-mode return . \
  -o build/forge_nv_os_core.o_shipped
```
