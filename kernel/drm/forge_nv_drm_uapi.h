/* SPDX-License-Identifier: MIT */
#ifndef FORGE_NV_DRM_UAPI_H
#define FORGE_NV_DRM_UAPI_H

#include <linux/types.h>
#include <drm/drm.h>

/* 0x30 (SCANOUT_EXPORT) was removed from the public build (audit H-1); do not reuse. */
#define DRM_NVIDIA_FORGE_FLIP_STATS     0x31

#define FORGE_NV_DRM_COMMIT_FLAG_ASYNC  (1U << 0)
#define FORGE_NV_DRM_COMMIT_FLAG_VRR    (1U << 1)
#define FORGE_NV_DRM_COMMIT_FLAG_HDR10  (1U << 2)
#define FORGE_NV_DRM_COMMIT_FLAG_4K240  (1U << 3)

#define FORGE_NV_DRM_HDR_EOTF_PQ        2U

struct forge_nv_scanout_snapshot {
	__u32 fb_id;
	__u32 gem_handle;
	__u32 width;
	__u32 height;
	__u32 pitch;
	__u32 fourcc;
	__u64 modifier;
	__u32 hdr_eotf;
	__u32 colorspace;
	__u64 flip_seq;
	__u64 flip_ktime_ns;
	__u64 timeline_point;
};
_Static_assert(sizeof(struct forge_nv_scanout_snapshot) == 64,
	       "forge_nv_scanout_snapshot must be 64 bytes");

struct forge_nv_flip_stats {
	__u64 atomic_commits;
	__u64 async_flips;
	__u64 vblank_suppressed;   /* always 0: vblank enable is never denied (H-2) */
	__u64 scanout_exports;     /* always 0: export ioctl removed (H-1) */
	__u64 syncobj_fast_signals;
	__u64 fence_slab_hits;
};
_Static_assert(sizeof(struct forge_nv_flip_stats) == 48,
	       "forge_nv_flip_stats must be 48 bytes");

struct forge_nv_flip_stats_resp {
	struct forge_nv_flip_stats stats;
	struct forge_nv_scanout_snapshot scanout;
};
_Static_assert(sizeof(struct forge_nv_flip_stats_resp) == 112,
	       "forge_nv_flip_stats_resp must be 112 bytes");

struct forge_nv_commit_plan {
	__u32 min_present_interval;
	__u32 tearing;
	__u32 suppress_vblank_wake;
	__u32 vrr_enabled;
	__u32 hdr_eotf;
	__u32 refresh_mhz;
	__u32 flags;
	__u32 _pad;
};
_Static_assert(sizeof(struct forge_nv_commit_plan) == 32,
	       "forge_nv_commit_plan must be 32 bytes");

#define DRM_IOCTL_NVIDIA_FORGE_FLIP_STATS \
	DRM_IOR(DRM_COMMAND_BASE + DRM_NVIDIA_FORGE_FLIP_STATS, \
		struct forge_nv_flip_stats_resp)

#endif /* FORGE_NV_DRM_UAPI_H */
