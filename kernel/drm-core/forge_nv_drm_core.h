#ifndef FORGE_NV_DRM_CORE_H
#define FORGE_NV_DRM_CORE_H

#ifdef __KERNEL__
#include <linux/types.h>
#define FORGE_DRM_STATIC_ASSERT _Static_assert
#else
#include <stdint.h>
#define FORGE_DRM_STATIC_ASSERT _Static_assert
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t  s32;
#endif

#define FORGE_NV_DRM_CCD1_CPU_MASK    0xFF00FF00ULL
#define FORGE_NV_DRM_FENCE_SLAB_CAP   256U
#define FORGE_NV_DRM_FENCE_INVALID    0xFFFFFFFFU
#define FORGE_NV_DRM_SCANOUT_RING_CAP 8U

#define FORGE_NV_DRM_COMMIT_FLAG_ASYNC  (1U << 0)
#define FORGE_NV_DRM_COMMIT_FLAG_VRR    (1U << 1)
#define FORGE_NV_DRM_COMMIT_FLAG_HDR10  (1U << 2)
#define FORGE_NV_DRM_COMMIT_FLAG_4K240  (1U << 3)

struct forge_nv_scanout_snapshot {
	u32 fb_id;
	u32 gem_handle;
	u32 width;
	u32 height;
	u32 pitch;
	u32 fourcc;
	u64 modifier;
	u32 hdr_eotf;
	u32 colorspace;
	u64 flip_seq;
	u64 flip_ktime_ns;
	u64 timeline_point;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_scanout_snapshot) == 64, "ScanoutSnapshot size");

struct forge_nv_flip_stats {
	u64 atomic_commits;
	u64 async_flips;
	u64 vblank_suppressed;
	u64 scanout_exports;
	u64 syncobj_fast_signals;
	u64 fence_slab_hits;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_flip_stats) == 48, "FlipStats size");

struct forge_nv_commit_plan {
	u32 min_present_interval;
	u32 tearing;
	u32 suppress_vblank_wake;
	u32 vrr_enabled;
	u32 hdr_eotf;
	u32 refresh_mhz;
	u32 flags;
	u32 _pad;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_commit_plan) == 32, "CommitPlan size");

struct forge_nv_fence_timeline_slot {
	u64 point;
	u32 generation;
	u32 in_use;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_fence_timeline_slot) == 16, "FenceTimelineSlot size");

struct forge_nv_fence_timeline_slab {
	struct forge_nv_fence_timeline_slot slots[FORGE_NV_DRM_FENCE_SLAB_CAP];
	u32 used;
	u32 peak;
	u32 next_gen;
	u32 alloc_hits;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_fence_timeline_slab) == 4112, "FenceTimelineSlab size");

struct forge_nv_scanout_ring {
	struct forge_nv_scanout_snapshot slots[FORGE_NV_DRM_SCANOUT_RING_CAP];
	u64 head;
	u64 count;
	struct forge_nv_flip_stats stats;
};
FORGE_DRM_STATIC_ASSERT(sizeof(struct forge_nv_scanout_ring) == 576, "ScanoutRing size");

/* Blood Ring-0 core entry points (forge_nv_drm_core.o_shipped). */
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

#endif
