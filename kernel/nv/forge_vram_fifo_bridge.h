/* SPDX-License-Identifier: GPL-2.0 */
#ifndef FORGE_VRAM_FIFO_BRIDGE_H
#define FORGE_VRAM_FIFO_BRIDGE_H

#ifdef __KERNEL__
#include <linux/types.h>
struct proc_dir_entry;
#else
#include <stdint.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
struct proc_dir_entry;
#endif

/* Verified GB202 620.70.10 RM class IDs and constants */
#define FORGE_NV_CLASS_KEPLER_CHANNEL_GROUP_A    0x0000A06CU
#define FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_A 0x0000C96FU
#define FORGE_NV_CLASS_BLACKWELL_CHANNEL_GPFIFO_B 0x0000CA6FU
#define FORGE_NV_VRAM_GB202_TOTAL_BYTES          (32607ULL * 1024ULL * 1024ULL)
#define FORGE_NV_VRAM_GB202_BASE_PHYS            0x1800000000ULL /* BAR1 base */
#define FORGE_NV_DOORBELL_REG_OFFSET             0x00030090U
#define FORGE_NV_NVC361_NOTIFY_CHANNEL_PENDING   0x00000090U

/* Matches Blood @repr(C) struct VramFifoStats (56 bytes, align 8). */
struct forge_vram_fifo_stats {
	u64 vram_alloc_calls;
	u64 vram_free_calls;
	u64 vram_bytes_tracked;
	u32 tsg_active;
	u32 ch_active;
	u32 ch_peak;
	u32 buddy_integrity_ok;
	u64 trigger_fifo_calls;
	u64 gp_invalid_rejected;
};

_Static_assert(sizeof(struct forge_vram_fifo_stats) == 56,
	       "forge_vram_fifo_stats size must match Blood VramFifoStats (56 bytes)");
_Static_assert(_Alignof(struct forge_vram_fifo_stats) == 8,
	       "forge_vram_fifo_stats align must match Blood VramFifoStats (8 bytes)");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, vram_bytes_tracked) == 16,
	       "vram_bytes_tracked offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, tsg_active) == 24,
	       "tsg_active offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, ch_active) == 28,
	       "ch_active offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, ch_peak) == 32,
	       "ch_peak offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, buddy_integrity_ok) == 36,
	       "buddy_integrity_ok offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, trigger_fifo_calls) == 40,
	       "trigger_fifo_calls offset mismatch");
_Static_assert(__builtin_offsetof(struct forge_vram_fifo_stats, gp_invalid_rejected) == 48,
	       "gp_invalid_rejected offset mismatch");

/* Matches Blood @repr(C) struct VramBuddy (4296 bytes, align 8). */
struct forge_nv_vram_buddy {
	u64 base_phys_addr;
	u64 total_bytes;
	u32 total_granules;
	u32 free_granules;
	u32 alloc_count;
	u32 peak_alloc_count;
	u32 free_block_count;
	u32 split_count;
	u32 coalesce_count;
	u32 double_free_rejected;
	u32 exhaust_rejected;
	u32 bad_arg_rejected;
	u32 unused_head;
	u32 _pad;
	u32 free_heads[17];
	u32 free_counts[17];
	u32 block_base[512];
	u32 block_meta[512];
};

_Static_assert(sizeof(struct forge_nv_vram_buddy) == 4296,
	       "forge_nv_vram_buddy size must match Blood VramBuddy (4296 bytes)");

/* Matches Blood @repr(C) struct VaSplit (40 bytes, align 8). */
struct forge_nv_va_split {
	u32 pd4;
	u32 pd3;
	u32 pd2;
	u32 pd1;
	u32 pd0;
	u32 pt;
	u32 page_kind;
	u32 va_mode;
	u64 page_offset;
};

struct forge_nv_gmmu_pte {
	u64 raw;
};

struct forge_nv_gp_entry {
	u32 lo;
	u32 hi;
};

/* Blood Ring-0 exports (forge_vram_fifo.o_shipped). */
s32 forge_nv_vram_init(struct forge_nv_vram_buddy *alloc, u64 base_addr, u64 total_bytes);
s32 forge_nv_vram_alloc(struct forge_nv_vram_buddy *alloc, u32 order, u64 *out_addr);
s32 forge_nv_vram_free(struct forge_nv_vram_buddy *alloc, u64 addr);
u32 forge_nv_vram_check_integrity(const struct forge_nv_vram_buddy *alloc);
s32 forge_nv_mmu_split_va(u64 va, u32 mode_tag, u32 page_kind_tag,
			  struct forge_nv_va_split *out);
s32 forge_nv_mmu_pack_pte(u64 phys_addr, u32 hw_kind, u32 flags,
			  struct forge_nv_gmmu_pte *out);
s32 forge_nv_fifo_alloc_channel(void *table, u32 engine_tag, u32 tsg_id, u32 runlist_id);
s32 forge_nv_fifo_transition(void *table, u32 channel_id, u32 event);
s32 forge_nv_fifo_gp_entry(u64 get_put, u32 length, u32 flags, u32 opcode,
			   struct forge_nv_gp_entry *out);
u32 forge_nv_fifo_doorbell_token(u32 runlist_id, u32 channel_id);

s32 forge_vram_fifo_record_alloc(struct forge_vram_fifo_stats *stats, u64 bytes);
s32 forge_vram_fifo_record_free(struct forge_vram_fifo_stats *stats, u64 bytes);
s32 forge_vram_fifo_record_channel(struct forge_vram_fifo_stats *stats, u32 is_open);
s32 forge_vram_fifo_record_tsg(struct forge_vram_fifo_stats *stats, u32 is_open);
s32 forge_vram_fifo_record_trigger(struct forge_vram_fifo_stats *stats);
s32 forge_vram_fifo_validate_gp_entry(u32 lo, u32 hi,
				      struct forge_vram_fifo_stats *stats);
s32 forge_vram_fifo_snapshot_stats(const struct forge_vram_fifo_stats *src,
				   struct forge_vram_fifo_stats *dst);

/* Kernel C shim API (forge_vram_fifo_bridge.c). */
#ifdef __KERNEL__
int forge_vram_fifo_proc_init(struct proc_dir_entry *parent);
void forge_vram_fifo_proc_exit(void);
void forge_vram_fifo_hook_alloc(u64 bytes);
void forge_vram_fifo_hook_free(u64 bytes);
void forge_vram_fifo_hook_rm_alloc(u32 hclass);
void forge_vram_fifo_hook_rm_free(u32 hclass);
void forge_vram_fifo_hook_trigger_fifo(void);
int forge_vram_fifo_hook_validate_gp(u32 lo, u32 hi);
#endif /* __KERNEL__ */

#endif /* FORGE_VRAM_FIFO_BRIDGE_H */
