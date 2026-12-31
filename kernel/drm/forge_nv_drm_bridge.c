/* SPDX-License-Identifier: MIT */
/*
 * Blood Ring-0 DRM bridge for single-GPU RTX 5090 (GB202).
 * Owns the zero-alloc ScanoutRing + FenceTimelineSlab instances and wires
 * DRM_IOCTL_NVIDIA_FORGE_SCANOUT_EXPORT (0x30) and
 * DRM_IOCTL_NVIDIA_FORGE_FLIP_STATS (0x31).
 */
#include "nvidia-drm-conftest.h"

#if defined(NV_DRM_AVAILABLE)

#include <linux/dma-buf.h>
#include <linux/module.h>
#include <linux/file.h>
#include <linux/ktime.h>
#include <linux/mutex.h>
#include <linux/spinlock.h>
#include <drm/drm_crtc.h>
#include <drm/drm_device.h>
#include <drm/drm_drv.h>
#include <drm/drm_framebuffer.h>
#include <drm/drm_gem.h>
#include <drm/drm_modeset_lock.h>
#include <drm/drm_plane.h>
#include <drm/drm_prime.h>

#include "forge_nv_drm_core_iface.h"
#include "nvidia-drm-priv.h"

static DEFINE_SPINLOCK(g_forge_drm_lock);
static struct forge_nv_scanout_ring g_scanout_ring;
static struct forge_nv_fence_timeline_slab g_fence_slab;
static u32 g_active_fence_slot = FORGE_NV_DRM_FENCE_INVALID;
static atomic_t g_async_flip_active = ATOMIC_INIT(0);

void forge_nv_kernel_trap(s32 code)
{
	pr_err("nvidia-drm: Blood DRM core trap code=%d\n", code);
}

void forge_nv_drm_bridge_set_async_state(u32 async_active)
{
	atomic_set(&g_async_flip_active, async_active ? 1 : 0);
}

u32 forge_nv_drm_bridge_allow_vblank(u32 event, u32 cur_waiters)
{
	u32 async_active = (u32)atomic_read(&g_async_flip_active);
	u32 allow = forge_nv_drm_vblank_gate(event, cur_waiters, async_active);

	if (!allow)
		forge_nv_drm_bridge_note_vblank_suppressed();
	return allow;
}

void forge_nv_drm_bridge_note_vblank_suppressed(void)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	forge_nv_drm_note_vblank_suppressed(&g_scanout_ring);
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);
}

void forge_nv_drm_bridge_note_syncobj_fast(u64 timeline_point)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	if (g_active_fence_slot == FORGE_NV_DRM_FENCE_INVALID) {
		g_active_fence_slot =
			forge_nv_drm_fence_alloc(&g_fence_slab, 0ULL);
	}
	if (g_active_fence_slot != FORGE_NV_DRM_FENCE_INVALID &&
	    timeline_point > 0ULL) {
		u64 cur = 0ULL;

		if (forge_nv_drm_fence_query(&g_fence_slab,
					     g_active_fence_slot, &cur) == 0 &&
		    timeline_point > cur) {
			forge_nv_drm_fence_signal(&g_fence_slab,
						  g_active_fence_slot,
						  timeline_point);
		}
	}
	g_scanout_ring.stats.fence_slab_hits = g_fence_slab.alloc_hits;
	forge_nv_drm_note_syncobj_fast(&g_scanout_ring);
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);
}

u64 forge_nv_drm_bridge_record_flip(const struct drm_framebuffer *fb,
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

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	seq = forge_nv_drm_scanout_record(&g_scanout_ring, &snap, is_async);
	g_scanout_ring.stats.fence_slab_hits = g_fence_slab.alloc_hits;
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);

	return seq;
}

int forge_nv_drm_scanout_export_ioctl(struct drm_device *dev,
				      void *data, struct drm_file *filep)
{
	struct forge_nv_scanout_export_req *req = data;
	struct drm_framebuffer *active_fb = NULL;
	struct drm_gem_object *gem = NULL;
	struct drm_crtc *crtc;
	struct dma_buf *dmabuf = NULL;
	unsigned long flags;
	int fd_flags = O_CLOEXEC;
	int fd;
	s32 rc;

	if (!drm_core_check_feature(dev, DRIVER_MODESET))
		return -EOPNOTSUPP;

	if (req->flags & ~DRM_RDWR)
		return -EINVAL;

	drm_modeset_lock_all(dev);
	drm_for_each_crtc(crtc, dev) {
		if (crtc->state && crtc->state->active &&
		    crtc->primary && crtc->primary->state &&
		    crtc->primary->state->fb) {
			active_fb = crtc->primary->state->fb;
			drm_framebuffer_get(active_fb);
			break;
		}
	}
	drm_modeset_unlock_all(dev);

	if (!active_fb)
		return -ENOENT;

	gem = active_fb->obj[0];
	if (!gem) {
		drm_framebuffer_put(active_fb);
		return -ENODEV;
	}
	drm_gem_object_get(gem);

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	rc = forge_nv_drm_scanout_latest(&g_scanout_ring, &req->snapshot);
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);

	if (rc != 0 || req->snapshot.fb_id != active_fb->base.id) {
		memset(&req->snapshot, 0, sizeof(req->snapshot));
		req->snapshot.fb_id = active_fb->base.id;
		req->snapshot.width = active_fb->width;
		req->snapshot.height = active_fb->height;
		req->snapshot.pitch = active_fb->pitches[0];
		req->snapshot.fourcc = active_fb->format ?
			active_fb->format->format : 0U;
		req->snapshot.modifier = active_fb->modifier;
		req->snapshot.flip_ktime_ns = ktime_get_ns();
	}

	if (req->flags & DRM_RDWR)
		fd_flags |= O_RDWR;

	mutex_lock(&dev->object_name_lock);
	if (gem->dma_buf && get_file_active(&gem->dma_buf->file))
		dmabuf = gem->dma_buf;
	mutex_unlock(&dev->object_name_lock);

	if (!dmabuf) {
		dmabuf = drm_gem_prime_export(gem, fd_flags);
		if (IS_ERR(dmabuf)) {
			int err = PTR_ERR(dmabuf);

			drm_gem_object_put(gem);
			drm_framebuffer_put(active_fb);
			return err;
		}
	}

	fd = dma_buf_fd(dmabuf, fd_flags);
	drm_gem_object_put(gem);
	drm_framebuffer_put(active_fb);
	if (fd < 0) {
		dma_buf_put(dmabuf);
		return fd;
	}

	req->dmabuf_fd = fd;
	req->timeline_point = req->snapshot.timeline_point;

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	forge_nv_drm_note_export(&g_scanout_ring);
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);

	return 0;
}

int forge_nv_drm_flip_stats_ioctl(struct drm_device *dev,
				  void *data, struct drm_file *filep)
{
	struct forge_nv_flip_stats_resp *resp = data;
	unsigned long flags;
	s32 rc;

	memset(resp, 0, sizeof(*resp));

	spin_lock_irqsave(&g_forge_drm_lock, flags);
	g_scanout_ring.stats.fence_slab_hits = g_fence_slab.alloc_hits;
	forge_nv_drm_stats_snapshot(&g_scanout_ring, &resp->stats);
	rc = forge_nv_drm_scanout_latest(&g_scanout_ring, &resp->scanout);
	spin_unlock_irqrestore(&g_forge_drm_lock, flags);

	(void)rc;
	return 0;
}

MODULE_IMPORT_NS("DMA_BUF");

#endif /* NV_DRM_AVAILABLE */
