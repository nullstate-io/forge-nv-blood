// SPDX-License-Identifier: GPL-2.0
/*
 * Minimal C shim bridging Blood FIFO telemetry into
 * /proc/driver/forge-nv/vram_fifo (forge_vram_fifo.o_shipped).
 *
 * Only values the driver can actually observe are published:
 *   tsg_allocs / ch_allocs: successful RM_ALLOCs of TSG / channel classes
 *     since load (cumulative; RM_FREE carries no class, so no "active" count).
 *   trigger_fifo_calls: NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO controls.
 * The Blood VRAM buddy allocator, GMMU and GPFIFO helpers manage nothing in
 * this driver (RM owns VRAM and channels), so none of their state is shown.
 */

#include <linux/atomic.h>
#include <linux/kernel.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/spinlock.h>

#include "forge_vram_fifo_bridge.h"

static DEFINE_SPINLOCK(g_forge_vram_fifo_lock);
static struct forge_vram_fifo_stats g_forge_vram_fifo_stats;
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

	/* record_tsg/record_channel are only ever called with is_open=1, so the
	 * Blood "active" fields are cumulative successful-allocation counts. */
	seq_printf(s, "tsg_allocs %u\n", snap.tsg_active);
	seq_printf(s, "ch_allocs %u\n", snap.ch_active);
	seq_printf(s, "trigger_fifo_calls %llu\n",
		   (unsigned long long)atomic64_read(&g_forge_trigger_fifo_calls));
	return 0;
}

int forge_vram_fifo_proc_init(struct proc_dir_entry *parent)
{
	if (!parent)
		return -EINVAL;
	if (g_proc_vram_fifo)
		return 0;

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

/* Called from nv.c only after RM_ALLOC returned NV_OK for this class. */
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

void forge_vram_fifo_hook_trigger_fifo(void)
{
	/* Lock-free hot path for 0x20800308: avoid cross-CPU spinlock bounce. */
	atomic64_inc(&g_forge_trigger_fifo_calls);
}
