// SPDX-License-Identifier: Dual MIT/GPL
/*
 * Lean Linux 7.0 modeset shim for a single RTX 5090 (GB202) workstation.
 * Replaces stock nvidia-modeset-linux.c + nv-kthread-q.c with Blood core
 * policy, ioctl validation, power FSM, and RefPtrSlab routing.
 */
#include <linux/atomic.h>
#include <linux/cdev.h>
#include <linux/completion.h>
#include <linux/cpumask.h>
#include <linux/delay.h>
#include <linux/file.h>
#include <linux/freezer.h>
#include <linux/fs.h>
#include <linux/kref.h>
#include <linux/kthread.h>
#include <linux/ktime.h>
#include <linux/list.h>
#include <linux/module.h>
#include <linux/poll.h>
#include <linux/proc_fs.h>
#include <linux/rwsem.h>
#include <linux/sched.h>
#include <linux/semaphore.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <linux/timer.h>
#include <linux/uaccess.h>
#include <linux/vmalloc.h>
#include <linux/wait.h>
#include <asm/div64.h>
#include <asm/barrier.h>

#include "nvtypes.h"
#include "nvstatus.h"
#include "nv-chardev-numbers.h"
#include "nv-gpu-info.h"
#include "nv-modeset-interface.h"
#include "forge_nv_modeset_core.h"

/* NVKMS ioctl command IDs (from OGKM nvkms-api.h enum NvKmsIoctlCommand). */
#define FORGE_NVKMS_CMD_VALIDATE_MODE      8U
#define FORGE_NVKMS_CMD_SET_MODE           9U
#define FORGE_NVKMS_CMD_FLIP              14U
#define FORGE_NVKMS_CMD_SET_DPY_ATTRIBUTE 21U

/* Blood modeset-core state (single-head HDMI-0 ASUS PA32UCDM). */
static DEFINE_SPINLOCK(g_ms_core_lock);
static struct forge_ms_state g_ms_core = {
	.colorspace  = FORGE_MS_COLORSPACE_YCBCR422,
	.color_range = FORGE_MS_COLOR_RANGE_LIMITED,
	.bpc         = 10U,
	.vrr_min_mhz = 48000U,
	.vrr_max_mhz = FORGE_MS_PA32UCDM_NATIVE_MHZ,
};

static const struct forge_ms_mode_timing g_pa32ucdm_timing = {
	.hactive       = FORGE_MS_PA32UCDM_WIDTH,
	.vactive       = FORGE_MS_PA32UCDM_HEIGHT,
	.htotal        = 4000U,
	.vtotal        = 2222U,
	.pixel_clk_khz = 2133156U,
	.refresh_mhz   = FORGE_MS_PA32UCDM_NATIVE_MHZ,
	.colorspace    = FORGE_MS_COLORSPACE_YCBCR422,
	.color_range   = FORGE_MS_COLOR_RANGE_LIMITED,
	.bpc           = 10U,
	.frl_lanes     = 4U,
	.frl_rate_gbps = 12U,
	.dsc_enable    = 1U,
};

static const struct forge_ms_dsc_pps g_pa32ucdm_dsc = {
	.dsc_enable   = 1U,
	.bpc          = 10U,
	.bpp_x16      = 128U,
	.slice_width  = 960U,
	.slice_height = 108U,
	.slice_count  = 4U,
	.chunk_size   = 960U,
	._pad         = 0U,
};

static const struct forge_ms_hdr_vrr_cfg g_default_hdr_vrr = {
	.vrr_enable      = 0U,
	.vrr_min_mhz     = 48000U,
	.vrr_max_mhz     = FORGE_MS_PA32UCDM_NATIVE_MHZ,
	.hdr_enable      = 0U,
	.eotf            = 0U,
	.max_cll         = 0U,
	.max_fall        = 0U,
	.min_luma_x10000 = 0U,
};
#include <linux/stdarg.h>
#define _NV_STDARG_H_
#include "nvidia-modeset-os-interface.h"
#include "nvkms.h"
#include "nvkms-ioctl.h"
#include "nvkms-kapi.h"

#define NVKMS_LOG_PREFIX "nvidia-modeset: "
#define NVKMS_RDEV MKDEV(NV_MAJOR_DEVICE_NUMBER, NV_MINOR_DEVICE_NUMBER_MODESET_DEVICE)
#define FORGE_NV_MS_EV_SUSPEND 1U
#define FORGE_NV_MS_EV_RESUME 2U
#define FORGE_NV_MS_EV_UNLOAD 3U
#define FORGE_NV_MS_REF_SLAB_CAP 256U
#define FORGE_NV_MS_REF_INVALID 0xFFFFFFFFU

struct forge_nv_ref_slot {
	u64 ptr_val;
	u32 refcount;
	u32 in_use;
};

struct forge_nv_ref_slab {
	struct forge_nv_ref_slot slots[FORGE_NV_MS_REF_SLAB_CAP];
	u32 used;
	u32 peak;
};

/* Blood Ring-0 core symbols (forge_nv_core.o_shipped). */
extern u64 forge_nv_core_ccd1_cpu_mask(void);
extern u32 forge_nv_ms_max_bpc(void);
extern u32 forge_nv_ms_hdmi_deepcolor(void);
extern u32 forge_nv_ms_disable_vrr_memclk_switch(void);
extern u32 forge_nv_ms_opportunistic_flip_sync(void);
extern u32 forge_nv_ms_opportunistic_display_sync(void);
extern u32 forge_nv_ms_enable_overlay_layers(void);
extern s32 forge_nv_ms_validate_ioctl_cmd(u32 cmd, u32 size, u32 power_tag);
extern u32 forge_nv_ms_power_transition(u32 cur_tag, u32 event);
extern u32 forge_nv_ms_ref_slab_alloc(struct forge_nv_ref_slab *slab, u64 ptr_val);
extern s32 forge_nv_ms_ref_slab_inc(struct forge_nv_ref_slab *slab, u32 slot_idx);
extern s32 forge_nv_ms_ref_slab_dec(struct forge_nv_ref_slab *slab, u32 slot_idx, u64 *out_ptr);
extern s32 forge_nv_ms_ref_slab_free(struct forge_nv_ref_slab *slab, u32 slot_idx);

/* Minimal standalone bridges required by shared forge_nv_core.o_shipped. */
u32 forge_nv_mmio_r32(u32 offset);
void forge_nv_mmio_w32(u32 offset, u32 val);
void forge_nv_fence_mb(void);
u32 forge_nv_dma_r32(u32 word_idx);
void forge_nv_dma_w32(u32 word_idx, u32 val);
void forge_nv_kernel_trap(s32 code);

u32 forge_nv_mmio_r32(u32 offset) { (void)offset; return 0xFFFFFFFFU; }
void forge_nv_mmio_w32(u32 offset, u32 val) { (void)offset; (void)val; }
void forge_nv_fence_mb(void) { mb(); }
u32 forge_nv_dma_r32(u32 word_idx) { (void)word_idx; return 0U; }
void forge_nv_dma_w32(u32 word_idx, u32 val) { (void)word_idx; (void)val; }
void forge_nv_kernel_trap(s32 code)
{
	pr_err(NVKMS_LOG_PREFIX "Blood kernel trap code=%d\n", code);
}

/* Telemetry counters exported via /proc/driver/forge-nv/modeset. */
static atomic64_t g_open_count = ATOMIC64_INIT(0);
static atomic_t g_active_opens = ATOMIC_INIT(0);
static atomic64_t g_ioctl_count = ATOMIC64_INIT(0);
static atomic64_t g_kapi_ioctl_count = ATOMIC64_INIT(0);
static atomic_t g_ccd1_kthreads_pinned = ATOMIC_INIT(0);
static atomic_t g_power_state_tag = ATOMIC_INIT(0);

static struct semaphore nvkms_lock;
static struct rw_semaphore nvkms_pm_lock;
static struct cdev nvkms_device_cdev;
static struct proc_dir_entry *g_proc_modeset;

/* CCD1-pinned Linux 7.0 kthread work queue. */
typedef void (*forge_q_fn_t)(void *arg);

struct forge_q_item {
	struct list_head node;
	forge_q_fn_t fn;
	void *arg;
};

struct forge_kthread_q {
	struct task_struct *task;
	spinlock_t lock;
	wait_queue_head_t wq;
	struct list_head items;
	bool stopping;
};

static struct forge_kthread_q nvkms_kthread_q;
static struct forge_kthread_q nvkms_deferred_close_kthread_q;

static int forge_pin_ccd1(struct task_struct *task)
{
	cpumask_var_t mask;
	u64 bits = forge_nv_core_ccd1_cpu_mask();
	unsigned int cpu;
	int ret;

	if (!alloc_cpumask_var(&mask, GFP_KERNEL))
		return -ENOMEM;
	cpumask_clear(mask);
	for (cpu = 0; cpu < 64 && cpu < nr_cpu_ids; cpu++) {
		if ((bits & (1ULL << cpu)) && cpu_online(cpu))
			cpumask_set_cpu(cpu, mask);
	}
	ret = cpumask_empty(mask) ? -EINVAL : set_cpus_allowed_ptr(task, mask);
	free_cpumask_var(mask);
	return ret;
}

static void forge_q_item_init(struct forge_q_item *item, forge_q_fn_t fn, void *arg)
{
	INIT_LIST_HEAD(&item->node);
	item->fn = fn;
	item->arg = arg;
}

static int forge_q_schedule(struct forge_kthread_q *q, struct forge_q_item *item)
{
	unsigned long flags;
	int queued = 0;

	spin_lock_irqsave(&q->lock, flags);
	if (!q->stopping && list_empty(&item->node)) {
		list_add_tail(&item->node, &q->items);
		queued = 1;
	}
	spin_unlock_irqrestore(&q->lock, flags);
	if (queued)
		wake_up(&q->wq);
	return queued;
}

static void forge_q_flush_cb(void *arg)
{
	complete((struct completion *)arg);
}

static void forge_q_flush(struct forge_kthread_q *q)
{
	DECLARE_COMPLETION_ONSTACK(done);
	struct forge_q_item sentinel;

	forge_q_item_init(&sentinel, forge_q_flush_cb, &done);
	if (forge_q_schedule(q, &sentinel))
		wait_for_completion(&done);
}

static int forge_q_thread(void *data)
{
	struct forge_kthread_q *q = data;

	bool pinned = (forge_pin_ccd1(current) == 0);

	if (pinned)
		atomic_inc(&g_ccd1_kthreads_pinned);

	for (;;) {
		struct forge_q_item *item = NULL;
		unsigned long flags;

		wait_event_interruptible(q->wq, ({
			bool ready;
			spin_lock_irqsave(&q->lock, flags);
			ready = q->stopping || !list_empty(&q->items);
			spin_unlock_irqrestore(&q->lock, flags);
			ready;
		}));

		spin_lock_irqsave(&q->lock, flags);
		if (!list_empty(&q->items)) {
			item = list_first_entry(&q->items, struct forge_q_item, node);
			list_del_init(&item->node);
		} else if (q->stopping) {
			spin_unlock_irqrestore(&q->lock, flags);
			break;
		}
		spin_unlock_irqrestore(&q->lock, flags);

		if (item && item->fn)
			item->fn(item->arg);
	}
	if (pinned)
		atomic_dec(&g_ccd1_kthreads_pinned);
	return 0;
}

static int forge_q_init(struct forge_kthread_q *q, const char *name)
{
	spin_lock_init(&q->lock);
	init_waitqueue_head(&q->wq);
	INIT_LIST_HEAD(&q->items);
	q->stopping = false;

	q->task = kthread_run(forge_q_thread, q, "%s", name);
	if (IS_ERR(q->task)) {
		int err = PTR_ERR(q->task);
		q->task = NULL;
		return err;
	}
	return 0;
}

static void forge_q_stop(struct forge_kthread_q *q)
{
	unsigned long flags;

	if (!q->task)
		return;
	spin_lock_irqsave(&q->lock, flags);
	q->stopping = true;
	spin_unlock_irqrestore(&q->lock, flags);
	wake_up(&q->wq);
	kthread_stop(q->task);
	q->task = NULL;
}

/* Per-open state. */
struct nvkms_per_open {
	void *data;
	enum NvKmsClientType type;
	union {
		struct {
			atomic_t available;
			wait_queue_head_t wait_queue;
		} user;
		struct {
			struct forge_q_item q_item;
		} kernel;
	} u;
	struct forge_q_item deferred_close_item;
};

static inline int pm_read_trylock(void) { return !down_read_trylock(&nvkms_pm_lock); }
static inline void pm_read_lock(void)
{
	if (current->flags & PF_NOFREEZE) {
		down_read(&nvkms_pm_lock);
		return;
	}
	while (!down_read_trylock(&nvkms_pm_lock)) {
		try_to_freeze();
		cond_resched();
	}
}
static inline void pm_read_unlock(void) { up_read(&nvkms_pm_lock); }
static inline void pm_write_lock(void) { down_write(&nvkms_pm_lock); }
static inline void pm_write_unlock(void) { up_write(&nvkms_pm_lock); }

/* Workstation policies routed to Blood forge_nv_core.o_shipped. */
NvBool nvkms_test_fail_alloc_core_channel(enum NvKmsFailAllocCoreChannelMethod m)
{
	(void)m;
	return NV_FALSE;
}
enum NvKmsFrlRateForce nvkms_force_frl_rate(void) { return NVKMS_FRL_RATE_FORCE_NONE; }
NvBool nvkms_conceal_vrr_caps(void) { return NV_FALSE; }
NvBool nvkms_enhanced_pcon_support(void) { return NV_FALSE; }
NvBool nvkms_output_rounding_fix(void) { return NV_TRUE; }
NvBool nvkms_disable_hdmi_frl(void) { return NV_FALSE; }
NvBool nvkms_disable_vrr_memclk_switch(void) { return forge_nv_ms_disable_vrr_memclk_switch() ? NV_TRUE : NV_FALSE; }
NvBool nvkms_hdmi_deepcolor(void) { return forge_nv_ms_hdmi_deepcolor() ? NV_TRUE : NV_FALSE; }
NvU32 nvkms_max_output_color_bpc(void) { return forge_nv_ms_max_bpc(); }
NvBool nvkms_opportunistic_display_sync(void) { return forge_nv_ms_opportunistic_display_sync() ? NV_TRUE : NV_FALSE; }
enum NvKmsDebugForceColorSpace nvkms_debug_force_color_space(void) { return NVKMS_DEBUG_FORCE_COLOR_SPACE_NONE; }
NvBool nvkms_enable_overlay_layers(void) { return forge_nv_ms_enable_overlay_layers() ? NV_TRUE : NV_FALSE; }
NvBool nvkms_opportunistic_flip_sync(void) { return forge_nv_ms_opportunistic_flip_sync() ? NV_TRUE : NV_FALSE; }
NvBool nvkms_debug_logging(void) { return NV_FALSE; }
void nvkms_extcon_report_hdmi(NvBool state) { (void)state; }
void nvkms_extcon_report_hdmi_audio(NvBool state) { (void)state; }
NvBool nvkms_kernel_supports_syncpts(void) { return NV_FALSE; }
NvBool nvkms_syncpt_op(enum NvKmsSyncPtOp op, NvKmsSyncPtOpParams *p)
{
	(void)op; (void)p;
	return NV_FALSE;
}
struct nvkms_backlight_device *nvkms_register_backlight(NvU32 g, NvU32 d, void *p, NvU32 b)
{
	(void)g; (void)d; (void)p; (void)b;
	return NULL;
}
void nvkms_unregister_backlight(struct nvkms_backlight_device *bd) { (void)bd; }

/* Memory, string, time, copyin/out, logging callbacks. */
void *nvkms_alloc(size_t size, NvBool zero)
{
	void *p = (size <= PAGE_SIZE) ? kmalloc(size, GFP_KERNEL) : vmalloc(size);
	if (zero && p)
		memset(p, 0, size);
	return p;
}
void nvkms_free(void *ptr, size_t size)
{
	if (size <= PAGE_SIZE)
		kfree(ptr);
	else
		vfree(ptr);
}
void *nvkms_memset(void *ptr, NvU8 c, size_t size) { return memset(ptr, c, size); }
void *nvkms_memcpy(void *dst, const void *src, size_t n) { return memcpy(dst, src, n); }
void *nvkms_memmove(void *dst, const void *src, size_t n) { return memmove(dst, src, n); }
int nvkms_memcmp(const void *s1, const void *s2, size_t n) { return memcmp(s1, s2, n); }
size_t nvkms_strlen(const char *s) { return strlen(s); }
int nvkms_strcmp(const char *s1, const char *s2) { return strcmp(s1, s2); }
void nvkms_usleep(NvU64 usec)
{
	if (usec < 1000) {
		udelay(usec);
	} else {
		NvU64 tmp = usec + 500;
		do_div(tmp, 1000);
		msleep((unsigned int)(tmp & 0xFFFU));
	}
}
NvU64 nvkms_get_usec(void) { return ktime_get_raw_ns() / NSEC_PER_USEC; }
int nvkms_copyin(void *kptr, NvU64 uaddr, size_t n)
{
	if (!nvKmsNvU64AddressIsSafe(uaddr))
		return -EINVAL;
	return copy_from_user(kptr, nvKmsNvU64ToPointer(uaddr), n) ? -EFAULT : 0;
}
int nvkms_copyout(NvU64 uaddr, const void *kptr, size_t n)
{
	if (!nvKmsNvU64AddressIsSafe(uaddr))
		return -EINVAL;
	return copy_to_user(nvKmsNvU64ToPointer(uaddr), kptr, n) ? -EFAULT : 0;
}
void nvkms_yield(void) { schedule(); }
int nvkms_snprintf(char *str, size_t size, const char *fmt, ...)
{
	va_list ap;
	int ret;

	va_start(ap, fmt);
	ret = vsnprintf(str, size, fmt, ap);
	va_end(ap);
	return ret;
}
int nvkms_vsnprintf(char *str, size_t size, const char *fmt, va_list ap)
{
	return vsnprintf(str, size, fmt, ap);
}
void nvkms_log(const int level, const char *gpuPrefix, const char *msg)
{
	const char *lstr = KERN_INFO, *lpfx = "";

	if (level == NVKMS_LOG_LEVEL_WARN) {
		lstr = KERN_WARNING;
		lpfx = "WARNING: ";
	} else if (level == NVKMS_LOG_LEVEL_ERROR) {
		lstr = KERN_ERR;
		lpfx = "ERROR: ";
	}
	printk("%s%s%s%s%s\n", lstr, NVKMS_LOG_PREFIX, lpfx, gpuPrefix, msg);
}

/* Semaphores. */
struct nvkms_sema_t {
	struct semaphore os_sema;
};
nvkms_sema_handle_t *nvkms_sema_alloc(void)
{
	nvkms_sema_handle_t *s = nvkms_alloc(sizeof(*s), NV_TRUE);
	if (s)
		sema_init(&s->os_sema, 1);
	return s;
}
void nvkms_sema_free(nvkms_sema_handle_t *s) { nvkms_free(s, sizeof(*s)); }
void nvkms_sema_down(nvkms_sema_handle_t *s) { down(&s->os_sema); }
void nvkms_sema_up(nvkms_sema_handle_t *s) { up(&s->os_sema); }

/* RefPtrSlab with kmalloc fallback beyond 256 concurrent refs. */
struct nvkms_ref_ptr {
	u32 slot_idx;
	struct kref fallback_ref;
	void *ptr;
};

static DEFINE_SPINLOCK(g_ref_slab_lock);
static struct forge_nv_ref_slab g_ref_slab;
static struct nvkms_ref_ptr g_ref_ptrs[FORGE_NV_MS_REF_SLAB_CAP];

static void ref_ptr_fallback_free(struct kref *ref)
{
	kfree(container_of(ref, struct nvkms_ref_ptr, fallback_ref));
}

struct nvkms_ref_ptr *nvkms_alloc_ref_ptr(void *ptr)
{
	unsigned long flags;
	u32 slot;
	struct nvkms_ref_ptr *rp;

	spin_lock_irqsave(&g_ref_slab_lock, flags);
	slot = forge_nv_ms_ref_slab_alloc(&g_ref_slab, (u64)(uintptr_t)ptr);
	if (slot < FORGE_NV_MS_REF_SLAB_CAP) {
		rp = &g_ref_ptrs[slot];
		rp->slot_idx = slot;
		rp->ptr = ptr;
		spin_unlock_irqrestore(&g_ref_slab_lock, flags);
		return rp;
	}
	spin_unlock_irqrestore(&g_ref_slab_lock, flags);

	rp = kmalloc(sizeof(*rp), GFP_ATOMIC);
	if (!rp)
		return NULL;
	rp->slot_idx = FORGE_NV_MS_REF_INVALID;
	kref_init(&rp->fallback_ref);
	rp->ptr = ptr;
	return rp;
}

void nvkms_inc_ref(struct nvkms_ref_ptr *rp)
{
	unsigned long flags;

	if (!rp)
		return;
	if (rp->slot_idx < FORGE_NV_MS_REF_SLAB_CAP) {
		spin_lock_irqsave(&g_ref_slab_lock, flags);
		forge_nv_ms_ref_slab_inc(&g_ref_slab, rp->slot_idx);
		spin_unlock_irqrestore(&g_ref_slab_lock, flags);
	} else {
		kref_get(&rp->fallback_ref);
	}
}

void *nvkms_dec_ref(struct nvkms_ref_ptr *rp)
{
	unsigned long flags;
	void *ptr;

	if (!rp)
		return NULL;
	if (rp->slot_idx < FORGE_NV_MS_REF_SLAB_CAP) {
		u64 out_ptr = 0;
		s32 last;

		spin_lock_irqsave(&g_ref_slab_lock, flags);
		ptr = rp->ptr;
		last = forge_nv_ms_ref_slab_dec(&g_ref_slab, rp->slot_idx, &out_ptr);
		if (last) {
			rp->ptr = NULL;
			forge_nv_ms_ref_slab_free(&g_ref_slab, rp->slot_idx);
		}
		spin_unlock_irqrestore(&g_ref_slab_lock, flags);
		return ptr;
	}
	spin_lock_irqsave(&g_ref_slab_lock, flags);
	ptr = rp->ptr;
	spin_unlock_irqrestore(&g_ref_slab_lock, flags);
	kref_put(&rp->fallback_ref, ref_ptr_fallback_free);
	return ptr;
}

void nvkms_free_ref_ptr(struct nvkms_ref_ptr *rp)
{
	unsigned long flags;

	if (!rp)
		return;
	spin_lock_irqsave(&g_ref_slab_lock, flags);
	rp->ptr = NULL;
	spin_unlock_irqrestore(&g_ref_slab_lock, flags);
	nvkms_dec_ref(rp);
}

/* Timers executed in process context on CCD1-pinned nvkms_kthread_q. */
struct nvkms_timer_t {
	struct forge_q_item q_item;
	struct timer_list kernel_timer;
	NvBool cancel;
	NvBool complete;
	NvBool is_ref_ptr;
	NvBool timer_created;
	NvBool reaping;
	nvkms_timer_proc_t *proc;
	void *data_ptr;
	NvU32 data_u32;
	struct list_head timers_list;
};

static DEFINE_SPINLOCK(g_timers_lock);
static LIST_HEAD(g_timers_list);

static void nvkms_timer_work(void *arg)
{
	struct nvkms_timer_t *t = arg;
	unsigned long flags;
	void *data_ptr;
	NvBool do_run;
	NvBool do_free;
	NvBool created;

	spin_lock_irqsave(&g_timers_lock, flags);
	if (t->reaping) {
		spin_unlock_irqrestore(&g_timers_lock, flags);
		return;
	}
	list_del_init(&t->timers_list);
	created = t->timer_created;
	spin_unlock_irqrestore(&g_timers_lock, flags);

	if (created)
		timer_delete_sync(&t->kernel_timer);

	pm_read_lock();
	down(&nvkms_lock);

	if (t->is_ref_ptr) {
		data_ptr = nvkms_dec_ref(t->data_ptr);
		if (!data_ptr) {
			spin_lock_irqsave(&g_timers_lock, flags);
			t->cancel = NV_TRUE;
			spin_unlock_irqrestore(&g_timers_lock, flags);
		}
	} else {
		data_ptr = t->data_ptr;
	}

	spin_lock_irqsave(&g_timers_lock, flags);
	do_run = !t->cancel;
	spin_unlock_irqrestore(&g_timers_lock, flags);

	if (do_run)
		t->proc(data_ptr, t->data_u32);

	spin_lock_irqsave(&g_timers_lock, flags);
	if (do_run)
		t->complete = NV_TRUE;
	do_free = t->is_ref_ptr || t->cancel;
	spin_unlock_irqrestore(&g_timers_lock, flags);

	if (do_free) {
		if (t->is_ref_ptr)
			kfree(t);
		else
			nvkms_free(t, sizeof(*t));
	}

	up(&nvkms_lock);
	pm_read_unlock();
}

static void nvkms_timer_irq(struct timer_list *tl)
{
	struct nvkms_timer_t *t = container_of(tl, struct nvkms_timer_t, kernel_timer);
	WARN_ON(!forge_q_schedule(&nvkms_kthread_q, &t->q_item));
}

static void nvkms_init_timer(struct nvkms_timer_t *t, nvkms_timer_proc_t *proc,
			     void *data_ptr, NvU32 data_u32, NvBool is_ref_ptr, NvU64 usec)
{
	unsigned long flags;

	memset(t, 0, sizeof(*t));
	t->is_ref_ptr = is_ref_ptr;
	t->proc = proc;
	t->data_ptr = data_ptr;
	t->data_u32 = data_u32;
	forge_q_item_init(&t->q_item, nvkms_timer_work, t);

	spin_lock_irqsave(&g_timers_lock, flags);
	list_add(&t->timers_list, &g_timers_list);
	if (usec == 0) {
		WARN_ON(!forge_q_schedule(&nvkms_kthread_q, &t->q_item));
	} else {
		timer_setup(&t->kernel_timer, nvkms_timer_irq, 0);
		t->timer_created = NV_TRUE;
		mod_timer(&t->kernel_timer, jiffies + usecs_to_jiffies(usec));
	}
	spin_unlock_irqrestore(&g_timers_lock, flags);
}

nvkms_timer_handle_t *nvkms_alloc_timer(nvkms_timer_proc_t *proc, void *data_ptr,
					NvU32 data_u32, NvU64 usec)
{
	struct nvkms_timer_t *t = nvkms_alloc(sizeof(*t), NV_FALSE);
	if (t)
		nvkms_init_timer(t, proc, data_ptr, data_u32, NV_FALSE, usec);
	return t;
}

NvBool nvkms_alloc_timer_with_ref_ptr(nvkms_timer_proc_t *proc,
				      struct nvkms_ref_ptr *ref_ptr,
				      NvU32 data_u32, NvU64 usec)
{
	struct nvkms_timer_t *t;

	if (!ref_ptr)
		return NV_FALSE;
	t = kmalloc(sizeof(*t), GFP_ATOMIC);
	if (t) {
		nvkms_inc_ref(ref_ptr);
		nvkms_init_timer(t, proc, ref_ptr, data_u32, NV_TRUE, usec);
	}
	return t != NULL;
}

void nvkms_free_timer(nvkms_timer_handle_t *handle)
{
	struct nvkms_timer_t *t = handle;
	unsigned long flags;
	NvBool done;

	if (!t)
		return;
	spin_lock_irqsave(&g_timers_lock, flags);
	done = t->complete;
	if (!done)
		t->cancel = NV_TRUE;
	spin_unlock_irqrestore(&g_timers_lock, flags);
	if (done)
		nvkms_free(t, sizeof(*t));
}

/* RM interface. */
static nvidia_modeset_rm_ops_t g_rm_ops;

static void nvkms_power_step(u32 event)
{
	u32 cur = atomic_read(&g_power_state_tag);
	atomic_set(&g_power_state_tag, forge_nv_ms_power_transition(cur, event));
}

static void nvkms_suspend(NvU32 gpu_id)
{
	nvkms_power_step(FORGE_NV_MS_EV_SUSPEND);
	nvKmsKapiSuspendResume(NV_TRUE);
	if (gpu_id == 0)
		pm_write_lock();
	down(&nvkms_lock);
	nvKmsSuspend(gpu_id);
	up(&nvkms_lock);
}

static void nvkms_resume(NvU32 gpu_id)
{
	down(&nvkms_lock);
	nvKmsResume(gpu_id);
	up(&nvkms_lock);
	if (gpu_id == 0)
		pm_write_unlock();
	nvKmsKapiSuspendResume(NV_FALSE);
	nvkms_power_step(FORGE_NV_MS_EV_RESUME);
}

static void nvkms_remove(NvU32 gpu_id) { nvKmsKapiRemove(gpu_id); }
static void nvkms_probe(const nv_gpu_info_t *info) { nvKmsKapiProbe(info); }

static const nvidia_modeset_callbacks_t g_rm_callbacks = {
	.suspend = nvkms_suspend,
	.resume  = nvkms_resume,
	.remove  = nvkms_remove,
	.probe   = nvkms_probe,
};

static int nvkms_alloc_rm(void)
{
	g_rm_ops.version_string = NV_VERSION_STRING;
	if (nvidia_get_rm_ops(&g_rm_ops) != NV_OK) {
		pr_err(NVKMS_LOG_PREFIX "RM version mismatch: nvidia(%s) modeset(%s)\n",
		       g_rm_ops.version_string, NV_VERSION_STRING);
		return -EINVAL;
	}
	return g_rm_ops.set_callbacks(&g_rm_callbacks);
}

void nvkms_call_rm(void *ops)
{
	nvidia_modeset_stack_ptr sp = NULL;

	if (g_rm_ops.alloc_stack(&sp) != 0)
		return;
	g_rm_ops.op(sp, ops);
	g_rm_ops.free_stack(sp);
}

NvBool nvkms_open_gpu(NvU32 gpu_id, NvBool reset_aware)
{
	nvidia_modeset_stack_ptr sp = NULL;
	NvBool ok;

	if (g_rm_ops.alloc_stack(&sp) != 0)
		return NV_FALSE;
	ok = g_rm_ops.open_gpu(gpu_id, sp, reset_aware) == 0;
	g_rm_ops.free_stack(sp);
	return ok;
}

void nvkms_close_gpu(NvU32 gpu_id, NvBool reset_aware)
{
	nvidia_modeset_stack_ptr sp = NULL;

	if (g_rm_ops.alloc_stack(&sp) != 0)
		return;
	g_rm_ops.close_gpu(gpu_id, sp, reset_aware);
	g_rm_ops.free_stack(sp);
}

NvU32 nvkms_enumerate_gpus(nv_gpu_info_t *info) { return g_rm_ops.enumerate_gpus(info); }
NvBool nvkms_allow_write_combining(void) { return g_rm_ops.system_info.allow_write_combining; }

NvBool nvkms_fd_is_nvidia_chardev(int fd)
{
	struct file *filp = fget(fd);
	NvBool ok = NV_FALSE;

	if (!filp)
		return NV_FALSE;
	if (filp->f_inode && MAJOR(filp->f_inode->i_rdev) == NV_MAJOR_DEVICE_NUMBER)
		ok = NV_TRUE;
	fput(filp);
	return ok;
}

void nvkms_event_queue_changed(nvkms_per_open_handle_t *h, NvBool avail)
{
	struct nvkms_per_open *p = h;

	if (p->type == NVKMS_CLIENT_USER_SPACE) {
		atomic_set(&p->u.user.available, avail);
		wake_up_interruptible(&p->u.user.wait_queue);
	} else if (avail) {
		forge_q_schedule(&nvkms_kthread_q, &p->u.kernel.q_item);
	}
}

/* Open/close/ioctl paths. */
static void nvkms_kapi_event_cb(void *arg) { nvKmsKapiHandleEventQueueChange(arg); }

static struct nvkms_per_open *nvkms_open_common(enum NvKmsClientType type,
						struct NvKmsKapiDevice *dev,
						NvBool interruptible, int *status)
{
	struct nvkms_per_open *p = nvkms_alloc(sizeof(*p), NV_TRUE);

	if (!p) {
		*status = -ENOMEM;
		return NULL;
	}
	p->type = type;
	if (interruptible) {
		*status = down_interruptible(&nvkms_lock);
		if (*status)
			goto err;
	} else {
		down(&nvkms_lock);
	}
	p->data = nvKmsOpen(current->tgid, type, p);
	up(&nvkms_lock);
	if (!p->data) {
		*status = -EPERM;
		goto err;
	}
	if (type == NVKMS_CLIENT_USER_SPACE)
		init_waitqueue_head(&p->u.user.wait_queue);
	else
		forge_q_item_init(&p->u.kernel.q_item, nvkms_kapi_event_cb, dev);
	atomic64_inc(&g_open_count);
	atomic_inc(&g_active_opens);
	*status = 0;
	return p;
err:
	nvkms_free(p, sizeof(*p));
	return NULL;
}

static void nvkms_close_locked(struct nvkms_per_open *p)
{
	down(&nvkms_lock);
	nvKmsClose(p->data);
	p->data = NULL;
	up(&nvkms_lock);
	if (p->type == NVKMS_CLIENT_KERNEL_SPACE)
		forge_q_flush(&nvkms_kthread_q);
	atomic_dec(&g_active_opens);
	nvkms_free(p, sizeof(*p));
}

static void nvkms_close_unlocked(void *arg)
{
	pm_read_lock();
	nvkms_close_locked(arg);
	pm_read_unlock();
}

static int nvkms_ioctl_common(struct nvkms_per_open *p, NvU32 cmd, NvU64 addr,
			      size_t size, NvBool interruptible, bool is_kapi)
{
	u32 sz = (size > 0xFFFFFFFFULL) ? 0xFFFFFFFFU : (u32)size;
	s32 vrc = forge_nv_ms_validate_ioctl_cmd(cmd, sz, atomic_read(&g_power_state_tag));
	NvBool ok;

	if (vrc != 0)
		return vrc;
	if (is_kapi)
		atomic64_inc(&g_kapi_ioctl_count);
	else
		atomic64_inc(&g_ioctl_count);

	if (interruptible) {
		int st = down_interruptible(&nvkms_lock);
		if (st)
			return st;
	} else {
		down(&nvkms_lock);
	}
	ok = p->data ? nvKmsIoctl(p->data, cmd, addr, size) : NV_FALSE;
	up(&nvkms_lock);
	if (ok) {
		unsigned long ms_flags;
		u32 clamped_mhz = 0U;

		spin_lock_irqsave(&g_ms_core_lock, ms_flags);
		switch (cmd) {
		case FORGE_NVKMS_CMD_VALIDATE_MODE:
			forge_ms_core_validate_mode(&g_ms_core, &g_pa32ucdm_timing, &g_pa32ucdm_dsc);
			break;
		case FORGE_NVKMS_CMD_SET_MODE:
			forge_ms_core_record_commit(&g_ms_core,
						    g_ms_core.hactive ? g_ms_core.hactive : FORGE_MS_PA32UCDM_WIDTH,
						    g_ms_core.vactive ? g_ms_core.vactive : FORGE_MS_PA32UCDM_HEIGHT,
						    g_ms_core.refresh_mhz ? g_ms_core.refresh_mhz : FORGE_MS_PA32UCDM_NATIVE_MHZ,
						    g_ms_core.colorspace,
						    g_ms_core.color_range,
						    0U);
			break;
		case FORGE_NVKMS_CMD_FLIP:
			forge_ms_core_record_flip(&g_ms_core, 0U,
						  g_ms_core.vrr_enabled,
						  g_ms_core.hdr_enabled);
			break;
		case FORGE_NVKMS_CMD_SET_DPY_ATTRIBUTE: {
			struct forge_ms_hdr_vrr_cfg cur_cfg = {
				.vrr_enable      = g_ms_core.vrr_enabled,
				.vrr_min_mhz     = g_ms_core.vrr_min_mhz ? g_ms_core.vrr_min_mhz : 48000U,
				.vrr_max_mhz     = g_ms_core.vrr_max_mhz ? g_ms_core.vrr_max_mhz : FORGE_MS_PA32UCDM_NATIVE_MHZ,
				.hdr_enable      = g_ms_core.hdr_enabled,
				.eotf            = g_ms_core.hdr_eotf,
				.max_cll         = g_ms_core.max_cll,
				.max_fall        = g_ms_core.max_fall,
				.min_luma_x10000 = 0U,
			};
			forge_ms_core_set_hdr_vrr(&g_ms_core, &cur_cfg,
						  g_ms_core.refresh_mhz ? g_ms_core.refresh_mhz : FORGE_MS_PA32UCDM_NATIVE_MHZ,
						  &clamped_mhz);
			break;
		}
		default:
			break;
		}
		spin_unlock_irqrestore(&g_ms_core_lock, ms_flags);
	}
	return ok ? 0 : -EPERM;
}

struct nvkms_per_open *nvkms_open_from_kapi(struct NvKmsKapiDevice *dev)
{
	struct nvkms_per_open *p;
	int st = 0;

	pm_read_lock();
	p = nvkms_open_common(NVKMS_CLIENT_KERNEL_SPACE, dev, NV_FALSE, &st);
	pm_read_unlock();
	return p;
}

void nvkms_close_from_kapi(struct nvkms_per_open *p) { nvkms_close_unlocked(p); }

NvBool nvkms_ioctl_from_kapi_try_pmlock(struct nvkms_per_open *p, NvU32 cmd,
					void *addr, const size_t size)
{
	NvBool ok;

	if (pm_read_trylock())
		return NV_FALSE;
	ok = nvkms_ioctl_common(p, cmd, (NvU64)(uintptr_t)addr, size, NV_FALSE, true) == 0;
	pm_read_unlock();
	return ok;
}

NvBool nvkms_ioctl_from_kapi(struct nvkms_per_open *p, NvU32 cmd,
			     void *addr, const size_t size)
{
	NvBool ok;

	pm_read_lock();
	ok = nvkms_ioctl_common(p, cmd, (NvU64)(uintptr_t)addr, size, NV_FALSE, true) == 0;
	pm_read_unlock();
	return ok;
}

/* File operations for /dev/nvidia-modeset (195:254). */
static int nvkms_open(struct inode *inode, struct file *filp)
{
	int st = down_read_killable(&nvkms_pm_lock);
	(void)inode;
	if (st)
		return st;
	filp->private_data = nvkms_open_common(NVKMS_CLIENT_USER_SPACE, NULL, NV_TRUE, &st);
	pm_read_unlock();
	return st;
}

static int nvkms_release(struct inode *inode, struct file *filp)
{
	struct nvkms_per_open *p = filp->private_data;
	(void)inode;
	if (!p)
		return -EINVAL;
	if (pm_read_trylock() == 0) {
		nvkms_close_locked(p);
		pm_read_unlock();
	} else {
		forge_q_item_init(&p->deferred_close_item, nvkms_close_unlocked, p);
		if (!forge_q_schedule(&nvkms_deferred_close_kthread_q, &p->deferred_close_item))
			nvkms_close_unlocked(p);
	}
	return 0;
}

static int nvkms_mmap(struct file *filp, struct vm_area_struct *vma)
{
	(void)filp; (void)vma;
	return -EPERM;
}

static long nvkms_unlocked_ioctl(struct file *filp, unsigned int cmd, unsigned long arg)
{
	struct nvkms_per_open *p = filp->private_data;
	struct NvKmsIoctlParams params;
	int st;

	if (!p || !p->data)
		return -EINVAL;
	if (_IOC_NR(cmd) != NVKMS_IOCTL_CMD || _IOC_SIZE(cmd) != sizeof(params))
		return -ENOTTY;
	if (copy_from_user(&params, (void __user *)arg, sizeof(params)))
		return -EFAULT;
	st = down_read_killable(&nvkms_pm_lock);
	if (st)
		return st;
	st = nvkms_ioctl_common(p, params.cmd, params.address, params.size, NV_TRUE, false);
	pm_read_unlock();
	return st;
}

static __poll_t nvkms_poll(struct file *filp, poll_table *wait)
{
	struct nvkms_per_open *p = filp->private_data;
	if (!p || !p->data)
		return 0;
	if (!(filp->f_flags & O_NONBLOCK))
		poll_wait(filp, &p->u.user.wait_queue, wait);
	return atomic_read(&p->u.user.available) ? (EPOLLPRI | EPOLLIN) : 0;
}

static const struct file_operations nvkms_fops = {
	.owner          = THIS_MODULE,
	.open           = nvkms_open,
	.release        = nvkms_release,
	.unlocked_ioctl = nvkms_unlocked_ioctl,
	.compat_ioctl   = nvkms_unlocked_ioctl,
	.mmap           = nvkms_mmap,
	.poll           = nvkms_poll,
};

void *nvkms_get_per_open_data(int fd)
{
	struct file *filp = fget(fd);
	void *data = NULL;

	if (filp) {
		if (filp->f_op == &nvkms_fops && filp->private_data)
			data = ((struct nvkms_per_open *)filp->private_data)->data;
		fput(filp);
	}
	return data;
}

/* Read-only /proc/driver/forge-nv/modeset telemetry. */
static int forge_modeset_proc_show(struct seq_file *m, void *v)
{
	unsigned long flags;
	u32 slab_used, slab_peak;
	(void)v;

	spin_lock_irqsave(&g_ref_slab_lock, flags);
	slab_used = g_ref_slab.used;
	slab_peak = g_ref_slab.peak;
	spin_unlock_irqrestore(&g_ref_slab_lock, flags);

	seq_printf(m, "open_count: %lld\n", atomic64_read(&g_open_count));
	seq_printf(m, "active_opens: %d\n", atomic_read(&g_active_opens));
	seq_printf(m, "ioctl_count: %lld\n", atomic64_read(&g_ioctl_count));
	seq_printf(m, "kapi_ioctl_count: %lld\n", atomic64_read(&g_kapi_ioctl_count));
	seq_printf(m, "ccd1_kthreads_pinned: %d\n", atomic_read(&g_ccd1_kthreads_pinned));
	seq_printf(m, "ref_slab_used: %u\n", slab_used);
	seq_printf(m, "ref_slab_peak: %u\n", slab_peak);
	seq_printf(m, "power_state_tag: %d\n", atomic_read(&g_power_state_tag));
	{
		struct forge_ms_snapshot snap;
		unsigned long ms_flags;

		spin_lock_irqsave(&g_ms_core_lock, ms_flags);
		forge_ms_core_snapshot(&g_ms_core, &snap);
		spin_unlock_irqrestore(&g_ms_core_lock, ms_flags);

		seq_printf(m, "ms_state: %u\n", snap.state);
		seq_printf(m, "ms_prev_state: %u\n", snap.prev_state);
		seq_printf(m, "ms_mode: %ux%u@%u\n", snap.hactive, snap.vactive, snap.refresh_mhz);
		seq_printf(m, "ms_colorspace: %u\n", snap.colorspace);
		seq_printf(m, "ms_color_range: %u\n", snap.color_range);
		seq_printf(m, "ms_bpc: %u\n", snap.bpc);
		seq_printf(m, "ms_dsc_active: %u\n", snap.dsc_active);
		seq_printf(m, "ms_vrr_enabled: %u\n", snap.vrr_enabled);
		seq_printf(m, "ms_vrr_clamped_mhz: %u\n", snap.clamped_refresh_mhz);
		seq_printf(m, "ms_vrr_clamps: %llu\n", snap.vrr_clamps);
		seq_printf(m, "ms_hdr_enabled: %u\n", snap.hdr_enabled);
		seq_printf(m, "ms_hdr_eotf: %u\n", snap.hdr_eotf);
		seq_printf(m, "ms_hdr_max_cll: %u\n", snap.max_cll);
		seq_printf(m, "ms_hdr_max_fall: %u\n", snap.max_fall);
		seq_printf(m, "ms_hdr_rejects: %llu\n", snap.hdr_rejects);
		seq_printf(m, "ms_atomic_commits: %llu\n", snap.atomic_commits);
		seq_printf(m, "ms_tearing_flips: %llu\n", snap.tearing_flips);
		seq_printf(m, "ms_sync_flips: %llu\n", snap.sync_flips);
		seq_printf(m, "ms_mode_rejects: %llu\n", snap.mode_rejects);
		seq_printf(m, "ms_dsc_rejects: %llu\n", snap.dsc_rejects);
		seq_printf(m, "ms_state_transitions: %llu\n", snap.state_transitions);
		seq_printf(m, "ms_fault_count: %llu\n", snap.fault_count);
		seq_printf(m, "ms_suspend_count: %llu\n", snap.suspend_count);
		seq_printf(m, "ms_last_error: %u\n", snap.last_error);
	}
	return 0;
}

static int forge_modeset_proc_open(struct inode *inode, struct file *file)
{
	(void)inode;
	return single_open(file, forge_modeset_proc_show, NULL);
}

static const struct proc_ops forge_modeset_proc_ops = {
	.proc_open    = forge_modeset_proc_open,
	.proc_read    = seq_read,
	.proc_lseek   = seq_lseek,
	.proc_release = single_release,
};

/* Exported NVKMS KAPI symbols (exact stock CRCs). */
NvBool nvKmsKapiGetFunctionsTable(struct NvKmsKapiFunctionsTable *funcsTable)
{
	return nvKmsKapiGetFunctionsTableInternal(funcsTable);
}
EXPORT_SYMBOL(nvKmsKapiGetFunctionsTable);

NvU32 nvKmsKapiF16ToF32(NvU16 a) { return nvKmsKapiF16ToF32Internal(a); }
EXPORT_SYMBOL(nvKmsKapiF16ToF32);

NvU16 nvKmsKapiF32ToF16(NvU32 a) { return nvKmsKapiF32ToF16Internal(a); }
EXPORT_SYMBOL(nvKmsKapiF32ToF16);

NvU32 nvKmsKapiF32Mul(NvU32 a, NvU32 b) { return nvKmsKapiF32MulInternal(a, b); }
EXPORT_SYMBOL(nvKmsKapiF32Mul);

NvU32 nvKmsKapiF32Div(NvU32 a, NvU32 b) { return nvKmsKapiF32DivInternal(a, b); }
EXPORT_SYMBOL(nvKmsKapiF32Div);

NvU32 nvKmsKapiF32Add(NvU32 a, NvU32 b) { return nvKmsKapiF32AddInternal(a, b); }
EXPORT_SYMBOL(nvKmsKapiF32Add);

NvU32 nvKmsKapiF32ToUI32RMinMag(NvU32 a, NvBool exact)
{
	return nvKmsKapiF32ToUI32RMinMagInternal(a, exact);
}
EXPORT_SYMBOL(nvKmsKapiF32ToUI32RMinMag);

NvU32 nvKmsKapiUI32ToF32(NvU32 a) { return nvKmsKapiUI32ToF32Internal(a); }
EXPORT_SYMBOL(nvKmsKapiUI32ToF32);

static int __init forge_nvkms_init(void)
{
	int ret;

	BUILD_BUG_ON(sizeof(struct forge_nv_ref_slab) != 0x1008);
	BUILD_BUG_ON(offsetof(struct forge_nv_ref_slab, used) != 0x1000);

	ret = nvkms_alloc_rm();
	if (ret)
		return ret;

	sema_init(&nvkms_lock, 1);
	init_rwsem(&nvkms_pm_lock);

	ret = forge_q_init(&nvkms_kthread_q, "nvkms-ccd1/q");
	if (ret)
		goto err_q0;
	ret = forge_q_init(&nvkms_deferred_close_kthread_q, "nvkms-ccd1/close");
	if (ret)
		goto err_q1;

	ret = register_chrdev_region(NVKMS_RDEV, 1, "nvidia-modeset");
	if (ret)
		goto err_chrdev_reg;
	cdev_init(&nvkms_device_cdev, &nvkms_fops);
	ret = cdev_add(&nvkms_device_cdev, NVKMS_RDEV, 1);
	if (ret)
		goto err_cdev;

	down(&nvkms_lock);
	if (!nvKmsModuleLoad())
		ret = -ENOMEM;
	up(&nvkms_lock);
	if (ret)
		goto err_load;

	{
		unsigned long ms_flags;
		u32 clamped_mhz = 0U;

		spin_lock_irqsave(&g_ms_core_lock, ms_flags);
		forge_ms_core_validate_mode(&g_ms_core, &g_pa32ucdm_timing, &g_pa32ucdm_dsc);
		forge_ms_core_set_hdr_vrr(&g_ms_core, &g_default_hdr_vrr,
					  FORGE_MS_PA32UCDM_NATIVE_MHZ, &clamped_mhz);
		spin_unlock_irqrestore(&g_ms_core_lock, ms_flags);
	}
	g_proc_modeset = proc_create("driver/forge-nv-modeset", 0444, NULL, &forge_modeset_proc_ops);
	return 0;

err_load:
	cdev_del(&nvkms_device_cdev);
err_cdev:
	unregister_chrdev_region(NVKMS_RDEV, 1);
err_chrdev_reg:
	forge_q_stop(&nvkms_deferred_close_kthread_q);
err_q1:
	forge_q_stop(&nvkms_kthread_q);
err_q0:
	g_rm_ops.set_callbacks(NULL);
	return ret;
}

static void __exit forge_nvkms_exit(void)
{
	struct nvkms_timer_t *t, *tmp;
	LIST_HEAD(reap_list);
	unsigned long flags;

	if (g_proc_modeset)
		proc_remove(g_proc_modeset);

	nvkms_power_step(FORGE_NV_MS_EV_UNLOAD);

	down(&nvkms_lock);
	nvKmsModuleUnload();
	up(&nvkms_lock);

	forge_q_stop(&nvkms_deferred_close_kthread_q);

	/* Claim remaining timers under lock, then cancel sync outside lock. */
	spin_lock_irqsave(&g_timers_lock, flags);
	list_for_each_entry_safe(t, tmp, &g_timers_list, timers_list) {
		t->cancel = NV_TRUE;
		t->reaping = NV_TRUE;
		list_move_tail(&t->timers_list, &reap_list);
	}
	spin_unlock_irqrestore(&g_timers_lock, flags);

	list_for_each_entry(t, &reap_list, timers_list) {
		if (t->timer_created)
			timer_delete_sync(&t->kernel_timer);
	}

	/* Wait for any already-queued timer work to exit before freeing. */
	forge_q_stop(&nvkms_kthread_q);

	list_for_each_entry_safe(t, tmp, &reap_list, timers_list) {
		list_del_init(&t->timers_list);
		if (t->is_ref_ptr) {
			nvkms_dec_ref(t->data_ptr);
			kfree(t);
		} else {
			nvkms_free(t, sizeof(*t));
		}
	}
	cdev_del(&nvkms_device_cdev);
	unregister_chrdev_region(NVKMS_RDEV, 1);
	g_rm_ops.set_callbacks(NULL);
}

module_init(forge_nvkms_init);
module_exit(forge_nvkms_exit);

MODULE_LICENSE("Dual MIT/GPL");
MODULE_VERSION(NV_VERSION_STRING);
MODULE_DESCRIPTION("Forge-NV Blood modeset kernel module");
