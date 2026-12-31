/* Clean-room C11 compile-time ABI assertions for GB202 GMMU/GPFIFO/TSG (620.70.10).
 * No NVIDIA headers included or vendored. Matches hwref_gb202.md & vram-fifo Blood structs.
 */
#ifndef FORGE_VRAM_FIFO_ABI_CHECK_H
#define FORGE_VRAM_FIFO_ABI_CHECK_H

#include <stddef.h>
#include <stdint.h>

/* ---- GB202 GMMU VER3 / 57-bit VA Constants ---- */
#define FORGE_GMMU_NUM_VA_BITS                  57u
#define FORGE_GMMU_PDE_SIZE                     8u
#define FORGE_GMMU_DUAL_PDE_SIZE                16u
#define FORGE_GMMU_PTE_SIZE                     8u
#define FORGE_GMMU_ADDR_SHIFT                   12u
#define FORGE_GMMU_DUAL_PDE_BIG_ADDR_SHIFT      8u

/* Note: PTE aperture 0 = VRAM; PDE aperture 0 = INVALID, 1 = VRAM. */
#define FORGE_GMMU_PTE_APERTURE_VIDMEM          0u
#define FORGE_GMMU_PTE_APERTURE_PEER            1u
#define FORGE_GMMU_PTE_APERTURE_SYS_COH         2u
#define FORGE_GMMU_PTE_APERTURE_SYS_NCOH        3u

#define FORGE_GMMU_PDE_APERTURE_INVALID         0u
#define FORGE_GMMU_PDE_APERTURE_VIDMEM          1u
#define FORGE_GMMU_PDE_APERTURE_SYS_COH         2u
#define FORGE_GMMU_PDE_APERTURE_SYS_NCOH        3u

#define FORGE_GMMU_PTE_KIND_PITCH               0x0u
#define FORGE_GMMU_PTE_KIND_GENERIC_MEMORY      0x6u
#define FORGE_GMMU_PTE_KIND_INVALID             0x7u
#define FORGE_GMMU_PTE_KIND_GEN_MEM_COMPR       0x8u

/* ---- Blackwell GPFIFO / Doorbell / Runlist Constants ---- */
#define FORGE_CLASS_GPFIFO_BLACKWELL_A          0xC96Fu
#define FORGE_CLASS_GPFIFO_BLACKWELL_B          0xCA6Fu
#define FORGE_GP_ENTRY_SIZE                     8u
#define FORGE_GP_OPCODE_NOP                     0u
#define FORGE_GP_OPCODE_ILLEGAL                 1u
#define FORGE_GP_OPCODE_GP_CRC                  2u
#define FORGE_GP_OPCODE_PB_CRC                  3u
#define FORGE_GP_OPCODE_SET_PB_EXT_BASE         4u

#define FORGE_RUNLIST_PREEMPT_GB202             0x014u
#define FORGE_PBDMA_MISC_EXEC_STATE_GB202       0x050u
#define FORGE_USERMODE_NOTIFY_CHAN_PENDING      0x00000090u
#define FORGE_VF_DOORBELL_GB202                 0x00030090u
#define FORGE_VF_DOORBELL_RUNLIST_EN_BIT        (1u << 30)

#define FORGE_TSG_CAP                           64u
#define FORGE_CHANNEL_CAP                       256u

/* ---- Blood @repr(C) Mirror Structs ---- */
typedef struct {
    uint32_t pd4;
    uint32_t pd3;
    uint32_t pd2;
    uint32_t pd1;
    uint32_t pd0;
    uint32_t pt;
    uint32_t page_kind;
    uint32_t va_mode;
    uint64_t page_offset;
} forge_va_split_t;

typedef struct {
    uint64_t raw;
} forge_gmmu_pte_t;

typedef struct {
    uint64_t phys_addr;
    uint32_t valid;
    uint32_t aperture;
    uint32_t pcf;
    uint32_t kind;
    uint32_t peer_id;
    uint32_t page_size_tag;
} forge_gmmu_pte_fields_t;

typedef struct {
    uint64_t raw;
} forge_gmmu_pde_t;

typedef struct {
    uint64_t next_phys_addr;
    uint32_t is_pte;
    uint32_t aperture;
    uint32_t pcf;
    uint32_t _pad;
} forge_gmmu_pde_fields_t;

typedef struct {
    uint64_t lo;
    uint64_t hi;
} forge_gmmu_dual_pde_t;

typedef struct {
    uint64_t big_phys_addr;
    uint64_t small_phys_addr;
    uint32_t is_pte;
    uint32_t aperture_big;
    uint32_t pcf_big;
    uint32_t aperture_small;
    uint32_t pcf_small;
    uint32_t _pad;
} forge_gmmu_dual_pde_fields_t;

typedef struct {
    uint32_t used_count;
    uint32_t _pad;
    uint32_t meta[FORGE_TSG_CAP];
    uint32_t timeslice_us[FORGE_TSG_CAP];
    uint64_t pdb_phys[FORGE_TSG_CAP];
} forge_tsg_table_t;

typedef struct {
    uint32_t used_count;
    uint32_t active_count;
    uint32_t fault_count;
    uint32_t transition_count;
    uint32_t meta[FORGE_CHANNEL_CAP];
    uint32_t gp_put[FORGE_CHANNEL_CAP];
    uint32_t gp_get[FORGE_CHANNEL_CAP];
    uint32_t last_fault_code[FORGE_CHANNEL_CAP];
} forge_channel_table_t;

typedef struct {
    uint32_t lo;
    uint32_t hi;
} forge_gp_entry_t;

typedef struct {
    uint64_t get_put;
    uint32_t length;
    uint32_t fetch_cond;
    uint32_t level;
    uint32_t sync;
    uint32_t opcode;
    uint32_t _pad;
} forge_gp_entry_fields_t;

/* ---- Compile-Time ABI Assertions ---- */
_Static_assert(sizeof(forge_va_split_t) == 40, "VaSplit size");
_Static_assert(offsetof(forge_va_split_t, page_offset) == 32, "VaSplit page_offset");

_Static_assert(sizeof(forge_gmmu_pte_t) == FORGE_GMMU_PTE_SIZE, "NV_MMU_VER3_PTE size");
_Static_assert(sizeof(forge_gmmu_pde_t) == FORGE_GMMU_PDE_SIZE, "NV_MMU_VER3_PDE size");
_Static_assert(sizeof(forge_gmmu_dual_pde_t) == FORGE_GMMU_DUAL_PDE_SIZE, "NV_MMU_VER3_DUAL_PDE size");
_Static_assert(offsetof(forge_gmmu_dual_pde_t, hi) == 8, "DualPDE hi offset");

_Static_assert(sizeof(forge_gmmu_pte_fields_t) == 32, "GmmuPteFields size");
_Static_assert(offsetof(forge_gmmu_pte_fields_t, pcf) == 16, "PteFields pcf");
_Static_assert(offsetof(forge_gmmu_pte_fields_t, kind) == 20, "PteFields kind");
_Static_assert(offsetof(forge_gmmu_pte_fields_t, peer_id) == 24, "PteFields peer_id");

_Static_assert(sizeof(forge_gmmu_pde_fields_t) == 24, "GmmuPdeFields size");
_Static_assert(sizeof(forge_gmmu_dual_pde_fields_t) == 40, "GmmuDualPdeFields size");
_Static_assert(offsetof(forge_gmmu_dual_pde_fields_t, aperture_small) == 28, "DualPdeFields aperture_small");

_Static_assert(sizeof(forge_gp_entry_t) == FORGE_GP_ENTRY_SIZE, "GP_ENTRY size");
_Static_assert(offsetof(forge_gp_entry_t, hi) == 4, "GP_ENTRY hi");
_Static_assert(sizeof(forge_gp_entry_fields_t) == 32, "GpEntryFields size");
_Static_assert(offsetof(forge_gp_entry_fields_t, fetch_cond) == 12, "GpEntryFields fetch_cond");
_Static_assert(offsetof(forge_gp_entry_fields_t, level) == 16, "GpEntryFields level");
_Static_assert(offsetof(forge_gp_entry_fields_t, sync) == 20, "GpEntryFields sync");
_Static_assert(offsetof(forge_gp_entry_fields_t, opcode) == 24, "GpEntryFields opcode");

_Static_assert(sizeof(forge_tsg_table_t) == 8 + 64 * 4 + 64 * 4 + 64 * 8, "TsgTable size");
_Static_assert(offsetof(forge_tsg_table_t, pdb_phys) == 520, "TsgTable pdb_phys");
_Static_assert(sizeof(forge_channel_table_t) == 16 + 256 * 16, "ChannelTable size");

#endif /* FORGE_VRAM_FIFO_ABI_CHECK_H */
