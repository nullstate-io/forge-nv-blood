# `kernel/nv-core`

Pure-Blood Ring-0 OS core policy and telemetry module for `forge-nv-blood` (single-GPU RTX 5090 / GB202), compiled to `build/forge_nv_os_core.o_shipped` via `tools/blood-kbuild`.

## Modules

- `nv_core.blood`: `Gb202DevState` lifecycle state machine, ioctl classification (`NV_ESC_RM_CONTROL`, `NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`, `NV_ESC_RM_ALLOC`, `NV_ESC_RM_FREE`), telemetry counters (`NvOsStats`), and `BOOT42` GB202 decoder with `0xFFFF_FFFF` sentinel guard.
- `bar1_policy.blood`: overflow-safe, 4 KiB-aligned 32 GiB BAR1 mmap validator and single-workstation registry defaults.
- `ccd_msix.blood`: Ryzen 9 9950X3D CCD1 CPU mask (`0xFF00_FF00`) and MSI-X vector pinning (CPUs 8..15).
- `entry.blood`: `@c_fn(..., signal_safe: true)` C ABI exports declared in `forge_nv_os_core.h`:
  - `forge_nv_os_state_step`
  - `forge_nv_os_ioctl_classify`
  - `forge_nv_os_validate_bar1_mmap`
  - `forge_nv_os_note_dmabuf_export`
  - `forge_nv_os_note_irq`
  - `forge_nv_os_regkey_default`
  - `forge_nv_os_ccd1_cpu_mask`
  - `forge_nv_os_msix_target_cpu`
  - `forge_nv_os_boot42_decode`
- `nv_core_tests.blood`: zero-heap-allocation unit and regression tests.

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
../../tools/blood-kbuild/build/blood-kbuild \
  --target x86_64-unknown-linux-kernel . \
  -o build/forge_nv_os_core.o_shipped
```
