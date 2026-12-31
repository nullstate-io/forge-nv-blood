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

#define FORGE_NV_OS_IOCTL_OTHER                   0U
#define FORGE_NV_OS_IOCTL_RM_FREE                 1U
#define FORGE_NV_OS_IOCTL_RM_CONTROL              2U
#define FORGE_NV_OS_IOCTL_RM_CONTROL_TRIGGER_FIFO 3U
#define FORGE_NV_OS_IOCTL_RM_ALLOC                4U

/* Single-GPU RTX 5090 (GB202) BAR map */
#define FORGE_NV_GB202_BAR0_PHYS 0xD8000000ULL
#define FORGE_NV_GB202_BAR1_PHYS 0x1800000000ULL
#define FORGE_NV_GB202_BAR1_SIZE 0x800000000ULL /* 32 GiB ReBAR */

/* BAR1 validation return codes */
#define FORGE_NV_BAR1_OK           0
#define FORGE_NV_BAR1_ERR_INVAL   (-22)
#define FORGE_NV_BAR1_ERR_RANGE   (-34)
#define FORGE_NV_BAR1_ERR_OVERFLOW (-75)

/* Registry key IDs and workstation defaults */
#define FORGE_NV_REGKEY_ENABLE_RESIZABLE_BAR         1U
#define FORGE_NV_REGKEY_ENABLE_PCIE_RELAXED_ORDERING 2U
#define FORGE_NV_REGKEY_INIT_SYSMEM_ALLOCATIONS      3U
#define FORGE_NV_REGKEY_ENABLE_GPU_FW_LOGS           4U
#define FORGE_NV_REGKEY_DYNAMIC_POWER_MANAGEMENT     5U
#define FORGE_NV_REGKEY_USE_PAGE_ATTRIBUTE_TABLE     6U
#define FORGE_NV_REGKEY_UNKNOWN                      0xFFFFFFFFU

/* Ryzen 9 9950X3D CCD masks */
#define FORGE_NV_CCD0_VCACHE_MASK 0x00FF00FFULL
#define FORGE_NV_CCD1_DRIVER_MASK 0xFF00FF00ULL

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

/* Blood Ring-0 core exports (forge_nv_os_core.o_shipped). */
u32 forge_nv_os_state_step(u32 cur, u32 ev);
u32 forge_nv_os_ioctl_classify(u32 cmd_nr, u32 rm_ctrl_cmd,
			       struct forge_nv_os_stats *stats);
s32 forge_nv_os_validate_bar1_mmap(u64 offset, u64 len, u32 is_wc,
				   struct forge_nv_os_stats *stats);
void forge_nv_os_note_dmabuf_export(struct forge_nv_os_stats *stats);
void forge_nv_os_note_irq(struct forge_nv_os_stats *stats);
u32 forge_nv_os_regkey_default(u32 key_id);
u64 forge_nv_os_ccd1_cpu_mask(void);
u32 forge_nv_os_msix_target_cpu(u32 vec);
u32 forge_nv_os_boot42_decode(u32 boot0, u32 boot42,
			      u32 *rev_major, u32 *rev_minor);

#endif /* FORGE_NV_OS_CORE_H */
