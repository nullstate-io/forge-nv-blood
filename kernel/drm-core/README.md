# `kernel/drm-core`

Pure-Blood Ring-0 DRM scanout, fence timeline, and vblank policy module for `forge-nv-blood` (single-GPU RTX 5090 / GB202), compiled to `build/forge_nv_drm_core.o_shipped` via `tools/blood-kbuild` and linked into `nvidia-drm.ko`.

## Modules

- `scanout_ring.blood`: fixed 8-slot (`SCANOUT_RING_CAP = 8`) zero-alloc `ScanoutRing`, `ScanoutSnapshot`, and `FlipStats` tracking.
- `fence_engine.blood`: fixed 256-slot (`FENCE_SLAB_CAP = 256`) monotonic `FenceTimelineSlab` allocator, signaler, query, and free logic.
- `vblank_policy.blood`: atomic commit evaluation and vblank suppression gate during async flips.
- `entry.blood`: `@c_fn(..., signal_safe: true)` C ABI exports declared in `forge_nv_drm_core.h`:
  - `forge_nv_drm_eval_commit`
  - `forge_nv_drm_vblank_gate`
  - `forge_nv_drm_fence_alloc`, `forge_nv_drm_fence_signal`, `forge_nv_drm_fence_query`, `forge_nv_drm_fence_free`
  - `forge_nv_drm_scanout_record`, `forge_nv_drm_scanout_latest`, `forge_nv_drm_stats_snapshot`
  - `forge_nv_drm_note_vblank_suppressed`, `forge_nv_drm_note_export`, `forge_nv_drm_note_syncobj_fast`
  - `forge_nv_drm_ccd1_cpu_mask`
- `drm_tests.blood`: unit tests covering commits, vblank gating, scanout ring wrap, and fence slab lifecycle.

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
../../tools/blood-kbuild/build/blood-kbuild \
  --target x86_64-unknown-linux-kernel . \
  -o build/forge_nv_drm_core.o_shipped
```
