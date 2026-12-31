/* SPDX-License-Identifier: MIT */
/*
 * Blood Ring-0 DRM bridge.
 *
 * Owns the per-device zero-alloc ScanoutRing + FenceTimelineSlab telemetry
 * (embedded in struct nv_drm_device, so every bound GPU has its own state)
 * and wires DRM_IOCTL_NVIDIA_FORGE_FLIP_STATS (0x31, read-only counters).
 *
 * Removed for the public build (code audit 2027-01-01):
 *  - DRM_IOCTL_NVIDIA_FORGE_SCANOUT_EXPORT (0x30): handed the live scanout
 *    buffer to any render-node client (H-1).
 *  - the Blood vblank gate: enable_vblank is upstream again and never denied
 *    while vblank is enabled (H-2). The global async-flip flag went with it.
 */
#include "nvidia-drm-conftest.h"

#if defined(NV_DRM_AVAILABLE)

#include <linux/module.h>
#include <linux/ktime.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <drm/drm_device.h>
#include <drm/drm_framebuffer.h>

#include "forge_nv_drm_core_iface.h"
#include "nvidia-drm-priv.h"

/*
 * Called by Blood code on a failed internal check. NOTE: tools/blood-kbuild
 * lowers every trap site as "call forge_nv_kernel_trap; llvm.trap", so the
 * ud2 after this call still oopses. Fixing that belongs to tools/blood-kbuild.
 */
void forge_nv_kernel_trap(s32 code)
{
	pr_err("nvidia-drm: Blood DRM core trap code=%d\n", code);
}

void forge_nv_drm_bridge_init(struct forge_nv_drm_dev_state *st)
{
	memset(st, 0, sizeof(*st));
	spin_lock_init(&st->lock);
	st->active_fence_slot = FORGE_NV_DRM_FENCE_INVALID;
	/* Mirrors fence_slab_new() in kernel/drm-core/fence_engine.blood. */
	st->fence_slab.next_gen = 1U;
}

void forge_nv_drm_bridge_note_syncobj_fast(struct forge_nv_drm_dev_state *st,
					   u64 timeline_point)
{
	unsigned long flags;

	spin_lock_irqsave(&st->lock, flags);
	if (st->active_fence_slot == FORGE_NV_DRM_FENCE_INVALID) {
		st->active_fence_slot =
			forge_nv_drm_fence_alloc(&st->fence_slab, 0ULL);
	}
	if (st->active_fence_slot != FORGE_NV_DRM_FENCE_INVALID &&
	    timeline_point > 0ULL) {
		u64 cur = 0ULL;

		if (forge_nv_drm_fence_query(&st->fence_slab,
					     st->active_fence_slot, &cur) == 0 &&
		    timeline_point > cur) {
			forge_nv_drm_fence_signal(&st->fence_slab,
						  st->active_fence_slot,
						  timeline_point);
		}
	}
	st->ring.stats.fence_slab_hits = st->fence_slab.alloc_hits;
	forge_nv_drm_note_syncobj_fast(&st->ring);
	spin_unlock_irqrestore(&st->lock, flags);
}

u64 forge_nv_drm_bridge_record_flip(struct forge_nv_drm_dev_state *st,
				    const struct drm_framebuffer *fb,
				    u32 hdr_eotf,
				    u32 colorspace,
				    u64 timeline_point,
				    u32 is_async)
{
	struct forge_nv_scanout_snapshot snap = { 0 };
	unsigned long flags;
	u64 seq;

	if (!fb)
		return 0ULL;

	snap.fb_id = fb->base.id;
	snap.gem_handle = 0U;
	snap.width = fb->width;
	snap.height = fb->height;
	snap.pitch = fb->pitches[0];
	snap.fourcc = fb->format ? fb->format->format : 0U;
	snap.modifier = fb->modifier;
	snap.hdr_eotf = hdr_eotf;
	snap.colorspace = colorspace;
	snap.flip_ktime_ns = ktime_get_ns();
	snap.timeline_point = timeline_point;

	spin_lock_irqsave(&st->lock, flags);
	seq = forge_nv_drm_scanout_record(&st->ring, &snap, is_async);
	st->ring.stats.fence_slab_hits = st->fence_slab.alloc_hits;
	spin_unlock_irqrestore(&st->lock, flags);

	return seq;
}

int forge_nv_drm_flip_stats_ioctl(struct drm_device *dev,
				  void *data, struct drm_file *filep)
{
	struct nv_drm_device *nv_dev = to_nv_device(dev);
	struct forge_nv_drm_dev_state *st = &nv_dev->forge;
	struct forge_nv_flip_stats_resp *resp = data;
	unsigned long flags;
	s32 rc;

	memset(resp, 0, sizeof(*resp));

	spin_lock_irqsave(&st->lock, flags);
	st->ring.stats.fence_slab_hits = st->fence_slab.alloc_hits;
	forge_nv_drm_stats_snapshot(&st->ring, &resp->stats);
	rc = forge_nv_drm_scanout_latest(&st->ring, &resp->scanout);
	spin_unlock_irqrestore(&st->lock, flags);

	(void)rc;
	return 0;
}

#endif /* NV_DRM_AVAILABLE */
