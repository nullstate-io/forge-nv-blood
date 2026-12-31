// SPDX-License-Identifier: GPL-2.0
/*
 * Minimal C shim bridging Blood Stage 2B VRAM/GMMU/FIFO telemetry into
 * /proc/driver/forge-nv/vram_fifo. All state transitions and validation live
 * in zero-alloc Blood Ring-0 functions (forge_vram_fifo.o_shipped).
 */

#include <linux/atomic.h>
#include <linux/kernel.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/spinlock.h>

#include "forge_vram_fifo_bridge.h"

static DEFINE_SPINLOCK(g_forge_vram_fifo_lock);
static struct forge_vram_fifo_stats g_forge_vram_fifo_stats;
static struct forge_nv_vram_buddy g_forge_vram_buddy;
static struct proc_dir_entry *g_proc_vram_fifo;
static atomic64_t g_forge_trigger_fifo_calls = ATOMIC64_INIT(0);

static int forge_vram_fifo_show(struct seq_file *s, void *v)
{
	struct forge_vram_fifo_stats snap;
	unsigned long flags;

	(void)v;
	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	(void)forge_vram_fifo_snapshot_stats(&g_forge_vram_fifo_stats, &snap);
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);

	seq_printf(s, "vram_alloc_calls %llu\n", (unsigned long long)snap.vram_alloc_calls);
	seq_printf(s, "vram_free_calls %llu\n", (unsigned long long)snap.vram_free_calls);
	seq_printf(s, "vram_bytes_tracked %llu\n", (unsigned long long)snap.vram_bytes_tracked);
	seq_printf(s, "tsg_active %u\n", snap.tsg_active);
	seq_printf(s, "ch_active %u\n", snap.ch_active);
	seq_printf(s, "ch_peak %u\n", snap.ch_peak);
	{
		u64 trig_atomic = (u64)atomic64_read(&g_forge_trigger_fifo_calls);
		u64 trig_total = (trig_atomic > U64_MAX - snap.trigger_fifo_calls) ?
				 U64_MAX : (snap.trigger_fifo_calls + trig_atomic);
		seq_printf(s, "trigger_fifo_calls %llu\n", (unsigned long long)trig_total);
	}
	seq_printf(s, "gp_invalid_rejected %llu\n", (unsigned long long)snap.gp_invalid_rejected);
	seq_printf(s, "buddy_integrity_ok %u\n", snap.buddy_integrity_ok);
	return 0;
}

int forge_vram_fifo_proc_init(struct proc_dir_entry *parent)
{
	unsigned long flags;
	u32 integrity_ok;
	s32 rc;

	if (!parent)
		return -EINVAL;
	if (g_proc_vram_fifo)
		return 0;

	/* Initialize 4.3 KiB buddy state outside the IRQ-off spinlock. */
	rc = forge_nv_vram_init(&g_forge_vram_buddy,
				FORGE_NV_VRAM_GB202_BASE_PHYS,
				FORGE_NV_VRAM_GB202_TOTAL_BYTES);
	integrity_ok = (rc == 0) ? forge_nv_vram_check_integrity(&g_forge_vram_buddy) : 0U;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	g_forge_vram_fifo_stats.buddy_integrity_ok = integrity_ok;
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);

	g_proc_vram_fifo = proc_create_single("vram_fifo", 0444, parent,
					      forge_vram_fifo_show);
	if (!g_proc_vram_fifo)
		return -ENOMEM;

	return 0;
}

void forge_vram_fifo_proc_exit(void)
{
	if (g_proc_vram_fifo) {
		proc_remove(g_proc_vram_fifo);
		g_proc_vram_fifo = NULL;
	}
}

void forge_vram_fifo_hook_alloc(u64 bytes)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	(void)forge_vram_fifo_record_alloc(&g_forge_vram_fifo_stats, bytes);
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);
}

void forge_vram_fifo_hook_free(u64 bytes)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	(void)forge_vram_fifo_record_free(&g_forge_vram_fifo_stats, bytes);
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);
}

void forge_vram_fifo_hook_rm_alloc(u32 hclass)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	if (hclass == FORGE_NV_CLASS_KEPLER_CHANNEL_GROUP_A) {
		(void)forge_vram_fifo_record_tsg(&g_forge_vram_fifo_stats, 1U);
	} else if (hclass == FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_A ||
		   hclass == FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_B) {
		(void)forge_vram_fifo_record_channel(&g_forge_vram_fifo_stats, 1U);
	}
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);
}

void forge_vram_fifo_hook_rm_free(u32 hclass)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	if (hclass == FORGE_NV_CLASS_KEPLER_CHANNEL_GROUP_A) {
		(void)forge_vram_fifo_record_tsg(&g_forge_vram_fifo_stats, 0U);
	} else if (hclass == FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_A ||
		   hclass == FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_B) {
		(void)forge_vram_fifo_record_channel(&g_forge_vram_fifo_stats, 0U);
	}
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);
}

void forge_vram_fifo_hook_trigger_fifo(void)
{
	/* Lock-free hot path for 0x20800308: avoid cross-CCD spinlock bounce. */
	atomic64_inc(&g_forge_trigger_fifo_calls);
}

int forge_vram_fifo_hook_validate_gp(u32 lo, u32 hi)
{
	unsigned long flags;
	s32 rc;

	spin_lock_irqsave(&g_forge_vram_fifo_lock, flags);
	rc = forge_vram_fifo_validate_gp_entry(lo, hi, &g_forge_vram_fifo_stats);
	spin_unlock_irqrestore(&g_forge_vram_fifo_lock, flags);
	return rc;
}
