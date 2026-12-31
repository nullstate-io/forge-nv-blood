/* SPDX-License-Identifier: GPL-2.0 */
#ifndef FORGE_NV_OS_CORE_H
#define FORGE_NV_OS_CORE_H

#ifdef __KERNEL__
#include <linux/types.h>
#else
#include <stdint.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
#endif

/* Gb202DevState tags */
#define FORGE_NV_OS_STATE_INIT      0U
#define FORGE_NV_OS_STATE_PROBED    1U
#define FORGE_NV_OS_STATE_GSP_READY 2U
#define FORGE_NV_OS_STATE_ACTIVE    3U
#define FORGE_NV_OS_STATE_SUSPENDED 4U
#define FORGE_NV_OS_STATE_RESETTING 5U
#define FORGE_NV_OS_STATE_FAULT     6U

/* Gb202DevState events */
#define FORGE_NV_OS_EV_PROBE      1U
#define FORGE_NV_OS_EV_GSP_READY  2U
#define FORGE_NV_OS_EV_ACTIVATE   3U
#define FORGE_NV_OS_EV_SUSPEND    4U
#define FORGE_NV_OS_EV_RESUME     5U
#define FORGE_NV_OS_EV_RESET_REQ  6U
#define FORGE_NV_OS_EV_RESET_DONE 7U
#define FORGE_NV_OS_EV_FAULT      8U

/* IOCTL numbers and classification */
#define FORGE_NV_ESC_RM_FREE    0x29U
#define FORGE_NV_ESC_RM_CONTROL 0x2AU
#define FORGE_NV_ESC_RM_ALLOC   0x2BU
#define FORGE_NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO 0x20800308U

/* RM_ALLOC parameter layouts (src/common/sdk/nvidia/inc/nvos.h, 620.70.10):
 * NVOS21_PARAMETERS is 32 bytes with status at 28; NVOS64_PARAMETERS is 48
 * bytes with status at 40. escape.c accepts exactly these two sizes. */
#define FORGE_NVOS21_PARAMETERS_SIZE  32U
#define FORGE_NVOS21_STATUS_OFFSET    28U
#define FORGE_NVOS64_PARAMETERS_SIZE  48U
#define FORGE_NVOS64_STATUS_OFFSET    40U

#define FORGE_NV_OS_IOCTL_OTHER                   0U
#define FORGE_NV_OS_IOCTL_RM_FREE                 1U
#define FORGE_NV_OS_IOCTL_RM_CONTROL              2U
#define FORGE_NV_OS_IOCTL_RM_CONTROL_TRIGGER_FIFO 3U
#define FORGE_NV_OS_IOCTL_RM_ALLOC                4U

/* GB202 identification: NV_PMC_BOOT_42 CHIP_ID (bits 28:20). The pruned RM
 * build only carries GB202 firmware and HALs, so nv-pci.c refuses other GPUs. */
#define FORGE_NV_PMC_BOOT_0      0x00000000U
#define FORGE_NV_PMC_BOOT_42     0x00000A00U
#define FORGE_NV_GB202_CHIP_ID   0x1B2U

/* BAR1 validation return codes */
#define FORGE_NV_BAR1_OK           0
#define FORGE_NV_BAR1_ERR_INVAL   (-22)
#define FORGE_NV_BAR1_ERR_RANGE   (-34)
#define FORGE_NV_BAR1_ERR_OVERFLOW (-75)

/*
 * No registry overrides: user NVreg_* module parameters win and upstream
 * defaults apply when unset. Tuned values are opt-in only, documented in
 * tune/forge-tuned.modprobe.conf.example.
 *
 * No hard-coded CPU topology: IRQ and kthread affinity is opt-in through the
 * nvidia.ko module parameter forge_affinity_cpus (default unset = upstream).
 */

/* Matches Blood @repr(C) struct NvOsStats (80 bytes, align 8). */
struct forge_nv_os_stats {
	u64 ioctl_total;
	u64 rm_control_calls;
	u64 trigger_fifo_0x20800308_calls;
	u64 rm_alloc_calls;
	u64 rm_free_calls;
	u64 bar1_mmaps;
	u64 bar1_rejected;
	u64 dmabuf_exports;
	u64 irq_total;
	u32 msix_vectors_pinned;
	u32 ccd1_kthreads_pinned;
};

_Static_assert(sizeof(struct forge_nv_os_stats) == 80,
	       "forge_nv_os_stats size must match Blood NvOsStats (80 bytes)");
_Static_assert(_Alignof(struct forge_nv_os_stats) == 8,
	       "forge_nv_os_stats align must match Blood NvOsStats (8 bytes)");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, trigger_fifo_0x20800308_calls) == 16,
	       "trigger_fifo_0x20800308_calls offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, bar1_mmaps) == 40,
	       "bar1_mmaps offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, bar1_rejected) == 48,
	       "bar1_rejected offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, dmabuf_exports) == 56,
	       "dmabuf_exports offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, irq_total) == 64,
	       "irq_total offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, msix_vectors_pinned) == 72,
	       "msix_vectors_pinned offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_nv_os_stats, ccd1_kthreads_pinned) == 76,
	       "ccd1_kthreads_pinned offset mismatch");

/* Blood Ring-0 core exports (forge_nv_os_core.o_shipped).
 * Counter updates are plain (wrapping) read-modify-write on *stats; callers
 * must pass a CPU-local struct with interrupts off (see
 * forge_nv_os_core_iface.h), never a shared global. */
u32 forge_nv_os_state_step(u32 cur, u32 ev);
u32 forge_nv_os_ioctl_classify(u32 cmd_nr, u32 rm_ctrl_cmd,
			       struct forge_nv_os_stats *stats);
s32 forge_nv_os_validate_bar1_mmap(u64 offset, u64 len, u64 bar_size,
				   u32 is_wc, struct forge_nv_os_stats *stats);
void forge_nv_os_note_dmabuf_export(struct forge_nv_os_stats *stats);
void forge_nv_os_note_irq(struct forge_nv_os_stats *stats);
u32 forge_nv_os_boot42_decode(u32 boot0, u32 boot42,
			      u32 *rev_major, u32 *rev_minor);

#endif /* FORGE_NV_OS_CORE_H */
