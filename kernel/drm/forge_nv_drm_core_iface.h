/* SPDX-License-Identifier: MIT */
#ifndef FORGE_NV_DRM_CORE_IFACE_H
#define FORGE_NV_DRM_CORE_IFACE_H

#include <linux/types.h>
#include "forge_nv_drm_uapi.h"

struct drm_device;
struct drm_file;
struct drm_framebuffer;

#define FORGE_NV_DRM_CCD1_CPU_MASK    0xFF00FF00ULL
#define FORGE_NV_DRM_FENCE_SLAB_CAP   256U
#define FORGE_NV_DRM_FENCE_INVALID    0xFFFFFFFFU
#define FORGE_NV_DRM_SCANOUT_RING_CAP 8U

struct forge_nv_fence_timeline_slot {
	u64 point;
	u32 generation;
	u32 in_use;
};
_Static_assert(sizeof(struct forge_nv_fence_timeline_slot) == 16,
	       "forge_nv_fence_timeline_slot must be 16 bytes");

struct forge_nv_fence_timeline_slab {
	struct forge_nv_fence_timeline_slot slots[FORGE_NV_DRM_FENCE_SLAB_CAP];
	u32 used;
	u32 peak;
	u32 next_gen;
	u32 alloc_hits;
};
_Static_assert(sizeof(struct forge_nv_fence_timeline_slab) == 4112,
	       "forge_nv_fence_timeline_slab must be 4112 bytes");

struct forge_nv_scanout_ring {
	struct forge_nv_scanout_snapshot slots[FORGE_NV_DRM_SCANOUT_RING_CAP];
	u64 head;
	u64 count;
	struct forge_nv_flip_stats stats;
};
_Static_assert(sizeof(struct forge_nv_scanout_ring) == 576,
	       "forge_nv_scanout_ring must be 576 bytes");

/* Blood Ring-0 core entry points (../drm-core/build/forge_nv_drm_core.o_shipped). */
/* Return codes: 0 = OK, -2 = ENOENT (unused/empty), -22 = EINVAL (range/regression). */
extern s32 forge_nv_drm_eval_commit(u32 async_flip, u32 vrr, u32 width, u32 height,
				    u32 refresh_mhz, u32 hdr_eotf,
				    struct forge_nv_commit_plan *out);
extern u32 forge_nv_drm_vblank_gate(u32 event, u32 cur_waiters, u32 async_active);
extern u32 forge_nv_drm_fence_alloc(struct forge_nv_fence_timeline_slab *slab,
				    u64 initial_point);
extern s32 forge_nv_drm_fence_signal(struct forge_nv_fence_timeline_slab *slab,
				     u32 slot, u64 point);
extern s32 forge_nv_drm_fence_query(const struct forge_nv_fence_timeline_slab *slab,
				    u32 slot, u64 *out_point);
extern s32 forge_nv_drm_fence_free(struct forge_nv_fence_timeline_slab *slab,
				   u32 slot);
extern u64 forge_nv_drm_scanout_record(struct forge_nv_scanout_ring *ring,
				       const struct forge_nv_scanout_snapshot *snap,
				       u32 is_async);
extern s32 forge_nv_drm_scanout_latest(const struct forge_nv_scanout_ring *ring,
				       struct forge_nv_scanout_snapshot *out);
extern s32 forge_nv_drm_stats_snapshot(const struct forge_nv_scanout_ring *ring,
				       struct forge_nv_flip_stats *out);
extern void forge_nv_drm_note_vblank_suppressed(struct forge_nv_scanout_ring *ring);
extern void forge_nv_drm_note_export(struct forge_nv_scanout_ring *ring);
extern void forge_nv_drm_note_syncobj_fast(struct forge_nv_scanout_ring *ring);
extern u64 forge_nv_drm_ccd1_cpu_mask(void);

/* Required Blood trap hook. */
void forge_nv_kernel_trap(s32 code);

/* Kernel bridge helpers (forge_nv_drm_bridge.c). */
void forge_nv_drm_bridge_note_vblank_suppressed(void);
void forge_nv_drm_bridge_note_syncobj_fast(u64 timeline_point);
u64 forge_nv_drm_bridge_record_flip(const struct drm_framebuffer *fb,
				    u32 hdr_eotf,
				    u32 colorspace,
				    u64 timeline_point,
				    u32 is_async);
void forge_nv_drm_bridge_set_async_state(u32 async_active);
u32 forge_nv_drm_bridge_allow_vblank(u32 event, u32 cur_waiters);
int forge_nv_drm_scanout_export_ioctl(struct drm_device *dev,
				      void *data, struct drm_file *filep);
int forge_nv_drm_flip_stats_ioctl(struct drm_device *dev,
				  void *data, struct drm_file *filep);

#endif /* FORGE_NV_DRM_CORE_IFACE_H */
