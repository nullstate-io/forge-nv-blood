/* SPDX-License-Identifier: GPL-2.0 */
#ifndef FORGE_NV_OS_CORE_IFACE_H
#define FORGE_NV_OS_CORE_IFACE_H

/* Reuse the canonical forge-nv-blood OS core @repr(C) ABI header directly to prevent drift. */
#include "../nv-core/forge_nv_os_core.h"

#ifdef __KERNEL__
#include <linux/atomic.h>
#include <linux/cpumask.h>
#include <linux/irqflags.h>
#include <linux/percpu.h>

/*
 * Blood telemetry counters, one struct per CPU (defined in nv.c).
 *
 * The Blood exports do plain read-modify-write on the struct they are given.
 * Each update runs on this CPU's copy with local interrupts off, so neither
 * another CPU nor the ISR on this CPU can interleave with it: no lost updates
 * and no shared cache line on the ioctl path. Readers sum all CPUs
 * (forge_nv_stats_sum in nv.c). The two gauge fields of the struct
 * (msix_vectors_pinned, ccd1_kthreads_pinned) are unused per CPU; the gauges
 * live in the atomics below.
 */
DECLARE_PER_CPU(struct forge_nv_os_stats, forge_nv_pcpu_stats);

extern atomic_t forge_nv_msix_vectors_pinned;
extern atomic_t forge_nv_kthreads_pinned;

void forge_nv_stats_sum(struct forge_nv_os_stats *out);

static inline u32 forge_nv_stats_ioctl_classify(u32 cmd_nr, u32 rm_ctrl_cmd)
{
	unsigned long flags;
	u32 cls;

	local_irq_save(flags);
	cls = forge_nv_os_ioctl_classify(cmd_nr, rm_ctrl_cmd,
					 this_cpu_ptr(&forge_nv_pcpu_stats));
	local_irq_restore(flags);
	return cls;
}

static inline s32 forge_nv_stats_validate_bar1_mmap(u64 offset, u64 len,
						    u64 bar_size, u32 is_wc)
{
	unsigned long flags;
	s32 rc;

	local_irq_save(flags);
	rc = forge_nv_os_validate_bar1_mmap(offset, len, bar_size, is_wc,
					    this_cpu_ptr(&forge_nv_pcpu_stats));
	local_irq_restore(flags);
	return rc;
}

static inline void forge_nv_stats_note_dmabuf_export(void)
{
	unsigned long flags;

	local_irq_save(flags);
	forge_nv_os_note_dmabuf_export(this_cpu_ptr(&forge_nv_pcpu_stats));
	local_irq_restore(flags);
}

static inline void forge_nv_stats_note_irq(void)
{
	unsigned long flags;

	local_irq_save(flags);
	forge_nv_os_note_irq(this_cpu_ptr(&forge_nv_pcpu_stats));
	local_irq_restore(flags);
}

/*
 * Opt-in CPU affinity (module parameter forge_affinity_cpus, a cpulist such
 * as "8-15,24-31"). Returns NULL when unset, which keeps upstream behavior:
 * no kthread pinning and no MSI-X affinity hints.
 */
const struct cpumask *forge_nv_affinity_cpus(void);

/* Helper in nv-msi.c to clear MSI-X affinity hints on teardown. */
void forge_nv_clear_msix_affinity(void *nvl_ptr);
#endif /* __KERNEL__ */

#endif /* FORGE_NV_OS_CORE_IFACE_H */
