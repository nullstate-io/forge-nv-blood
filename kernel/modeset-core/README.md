# `kernel/modeset-core`

Pure Blood 0.0.26 Ring-0 modeset state machine and display policy validator for single-head `HDMI-0` (`ASUS PA32UCDM`, `3840x2160 @ 240.004 Hz`, `ColorSpace=1` YCbCr422 Limited) on RTX 5090 (`GB202`).

## Contents

- `package.blood`: Blood package manifest exporting the five Ring-0 C entrypoints.
- `state.blood`: `HeadState` enum (`Uninit`, `Probe`, `Mode240`, `VrrActive`, `Hdr10Active`, `TearingFlip`, `Suspend`, `Fault`), transition rules, `ModesetState` (152 B), and `ModesetSnapshot` (144 B).
- `validators.blood`: HDMI 2.1 timing validator, DSC 1.2 PPS bounds checker, VRR refresh clamp (`[24000, 240004]` mHz), HDR10 static metadata validator (`ST.2084` EOTF=2, `MaxCLL`, `MaxFALL`), and tearing/sync flip counters. Inner pure functions carry `@budget(max_heap_allocs: 0)`.
- `entry.blood`: Signal-safe `@c_fn(..., signal_safe: true)` Ring-0 entrypoints (`forge_ms_core_validate_mode`, `forge_ms_core_set_hdr_vrr`, `forge_ms_core_record_commit`, `forge_ms_core_record_flip`, `forge_ms_core_snapshot`). Blood 0.0.26 rejects `@budget` directly on signal-safe callbacks because budget counters use thread-local storage.
- `forge_nv_modeset_core.h`: C ABI header with `_Static_assert` layout checks matching Blood `@repr(C)` structs.
- `modeset_tests.blood`: Five unit tests covering lifecycle transitions, HDMI 2.1 timing, DSC 1.2 PPS, VRR/HDR10 bounds, and flip/snapshot counters.

## Build and Verify

Use an isolated `BLOOD_DB` per package:

```sh
cd kernel/modeset-core
export BLOOD_DB=/tmp/blood-modeset-core.db
blood check --offline .
blood lint .
blood test --offline .
../../tools/blood-kbuild/build/blood-kbuild --target x86_64-unknown-linux-kernel . -o forge_nv_modeset_core.o_shipped --keep-ir build/ir
```

Resulting `forge_nv_modeset_core.o_shipped` is 5,496 B with only `__x86_return_thunk` undefined and zero TLS, FP/SIMD, red-zone, reloc-42, or `objtool` warnings.

## Stage 2B Source Build and `objtool` Note

`scripts/build-modeset-src2b.sh` builds a pruned `GB202` `nv-modeset-kernel.o` from OGKM `620.70.10` (`OGKM_DIR`, default `/tmp/ogkm-620.70.10`), reducing file size from 2,148,168 B (stock `.o_binary`) and 2,132,536 B (unstripped source) to 1,971,904 B (`-176,264 B` vs stock). It keeps `_binary_gb20x_shaders_xz` because `GB202` uses `BLACKWELL_B` (`0xce97`), which maps to `GB20X` in `nvidia-3d-init.c` (not `BLACKWELL_A`/`blackwell_shaders_xz`), and removes `turing`, `ampere`, `hopper`, and `blackwell` archives.

`kernel/modeset/nvidia-modeset.ko` (3,060,808 B, zero `.o_binary` references) passes 8/8 exact `nvKmsKapi*` CRCs against both `kernel/drm/stock_modeset.symvers` and `nvidia-drm.ko.zst`.

Upstream OGKM `src/nvidia-modeset/Makefile` (line 128) sets `CFLAGS += -fomit-frame-pointer`. That flag produces 1,803 `objtool` frame-pointer warnings inside `nv-modeset-kernel.o` during module linking. All `forge_*` objects (including `forge_nv_modeset_shim.o` and `forge_nv_modeset_core.o`) produce 0 CC, 0 `modpost`, and 0 `objtool` warnings. Changing upstream `nv-modeset-kernel.o` to `-fno-omit-frame-pointer` was not tested in this pass; the warnings do not affect symbol CRCs or linking and mirror stock `.o_binary` behavior.
