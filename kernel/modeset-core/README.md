# `kernel/modeset-core`

> **Not linked into `nvidia-modeset.ko` (code audit, 2027-01-01, M-1/M-2).** The shim fed this
> module one monitor's constants instead of the real NVKMS request, so the `ms_mode`, `ms_bpc`,
> `ms_dsc_active`, and `ms_colorspace` telemetry was synthetic. The package and its tests stay in
> the tree as a reference; `/proc/driver/forge-nv-modeset` now reports only counters the shim can
> compute (`set_mode_ok`, `flip_ok`, opens, ioctls, ref slab).

Pure-Blood Ring-0 modeset state machine and display policy validator reference package (originally targeted at single-head `HDMI-0` on RTX 5090 / `GB202`, now unlinked from `nvidia-modeset.ko`).

## Contents

- `package.blood`: Blood package manifest exporting the five Ring-0 C entrypoints.
- `state.blood`: `HeadState` enum (`Uninit`, `Probe`, `Mode240`, `VrrActive`, `Hdr10Active`, `TearingFlip`, `Suspend`, `Fault`), transition rules, `ModesetState` (152 B), and `ModesetSnapshot` (144 B).
- `validators.blood`: HDMI 2.1 timing validator, DSC 1.2 PPS bounds checker, VRR refresh clamp (`[24000, 240004]` mHz), HDR10 static metadata validator (`ST.2084` EOTF=2, `MaxCLL`, `MaxFALL`), and tearing/sync flip counters. Inner pure functions carry `@budget(max_heap_allocs: 0)`.
- `entry.blood`: Signal-safe `@c_fn(..., signal_safe: true)` Ring-0 entrypoints (`forge_ms_core_validate_mode`, `forge_ms_core_set_hdr_vrr`, `forge_ms_core_record_commit`, `forge_ms_core_record_flip`, `forge_ms_core_snapshot`).
- `forge_nv_modeset_core.h`: C ABI header with `_Static_assert` layout checks matching Blood `@repr(C)` structs.
- `modeset_tests.blood`: Five unit tests covering lifecycle transitions, HDMI 2.1 timing, DSC 1.2 PPS, VRR/HDR10 bounds, and flip/snapshot counters.

## Build and Verify (Reference Package)

Use an isolated `BLOOD_DB` per package (Blood `0.0.28`):

```sh
cd kernel/modeset-core
export BLOOD_DB=/tmp/blood-modeset-core.db
blood check --offline .
blood lint .
blood test --offline .
```

## Stage 2B Source Build and `objtool` Note

`scripts/build-modeset-src2b.sh` builds a pruned `GB202` `nv-modeset-kernel.o` from OGKM `620.70.10` (`OGKM_DIR`, default `/tmp/ogkm-620.70.10`), reducing file size from `2,148,168 B` (stock `.o_binary`) and `2,132,536 B` (unstripped source) to `1,971,904 B` (`-176,264 B` vs stock). It keeps `_binary_gb20x_shaders_xz` because `GB202` uses `BLACKWELL_B` (`0xce97`), which maps to `GB20X` in `nvidia-3d-init.c`, and removes `turing`, `ampere`, `hopper`, and `blackwell` archives. `kernel/modeset/nvidia-modeset.ko` restores all 17 upstream `nvidia-modeset` module parameters (`disable_vrr_memclk_switch=false`) plus opt-in `forge_ccd1_affinity` (default `false`), and passes `8/8` exact `nvKmsKapi*` CRCs.

Upstream OGKM `src/nvidia-modeset/Makefile` (line 128) sets `CFLAGS += -fomit-frame-pointer`, producing ~1,804 `objtool` frame-pointer warnings inside `nv-modeset-kernel.o` during module linking. All Forge objects (`forge_nv_modeset_shim.o`, `forge_nv_core.o`) produce `0` CC, `0` `modpost`, and `0` `objtool` warnings.
