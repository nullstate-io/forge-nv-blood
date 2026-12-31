# GB202 MMU, FIFO, Runlist & Doorbell Reference (`620.70.10`)

Verified against NVIDIA `open-gpu-kernel-modules` `620.70.10` (`version.mk:1`). Blood observer/reference specification only (no vendored headers or C code).

---

## 1. Blackwell 5-Level GMMU (`NUM_VA_BITS = 57`)

Source: `src/nvidia/src/kernel/gpu/mmu/arch/blackwell/kern_gmmu_fmt_gb10x.c:29-61`.

| Level | VA Bits | Width | Notes |
|---|---|---|---|
| `PD4` | `VA[56]` | 1 bit | Root (2 entries) |
| `PD3` | `VA[55:47]` | 9 bits | 512 entries |
| `PD2` | `VA[46:38]` | 9 bits | Also `PT_256GB` leaf (`kern_gmmu_fmt_gb10x.c:38,60`) |
| `PD1` | `VA[37:29]` | 9 bits | Also `PT_512M` leaf |
| `PD0` | `VA[28:21]` | 8 bits | Also `PT_LARGE` (2 MiB) leaf |
| `PT_SMALL` | `VA[20:12]` | 9 bits | 4 KiB page table |
| `PT_BIG` | `VA[20:16]` | 5 bits | 64 KiB page table |

**Discrepancy vs `kernel/vram-fifo/mmu_v5.blood:202-210`:**
- `mmu_v5.blood` assumes **56-bit** `8-9-9-9-9-12` (`PDB=[55:48]`, `PD3=[47:39]`, `PD2=[38:30]`, `PD1=[29:21]`, `PD0=[20:12]`).
- Actual Blackwell (`GB10X`/`GB202`) is **57-bit** `1-9-9-9-8-9-12` (4K) / `1-9-9-9-8-5-16` (64K), and `PD2` supports 256 GiB leaves.

---

## 2. GMMU VER3 PDE / Dual-PDE / PTE Bitfields

Source: `kernel-open/nvidia-uvm/hwref/hopper/gh100/dev_mmu.h:413-547` (inherited by Blackwell; GB202 kind overrides in `src/common/inc/swref/published/blackwell/gb202/dev_mmu.h:26-50`).

### 2.1 `NV_MMU_VER3_PDE` (8 bytes)

| Bits | Field | Values |
|---|---|---|
| `0:0` | `IS_PTE` / `VALID` | `0` = FALSE/PDE, `1` = TRUE/PTE (`gh100/dev_mmu.h:414-419`) |
| `2:1` | `APERTURE` | `0` = INVALID, `1` = VIDEO_MEMORY, `2` = SYSMEM_COHERENT, `3` = SYSMEM_NON_COHERENT (`:420-424`) |
| `5:3` | `PCF` | `0` = valid cached ATS allowed, `1` = valid uncached/sparse ATS allowed, `2` = valid cached ATS not allowed, `3` = valid uncached/sparse ATS not allowed (`:425-437`) |
| `51:12` | `ADDRESS` | 40-bit PFN (`SHIFT = 12`, `:438-439`) |

`NV_MMU_VER3_DUAL_PDE` (16 bytes): low qword holds BIG (`APERTURE_BIG 2:1`, `PCF_BIG 5:3`, `ADDRESS_BIG 51:8`, shift 8); high qword holds SMALL (`APERTURE_SMALL 66:65`, `PCF_SMALL 69:67`, `ADDRESS_SMALL 115:76`, shift 12) (`gh100/dev_mmu.h:441-487`).

### 2.2 `NV_MMU_VER3_PTE` (8 bytes)

| Bits | Field | Values |
|---|---|---|
| `0:0` | `VALID` | `0` = FALSE, `1` = TRUE (`gh100/dev_mmu.h:490-492`) |
| `2:1` | `APERTURE` | **`0` = VIDEO_MEMORY**, `1` = PEER_MEMORY, `2` = SYSMEM_COHERENT, `3` = SYSMEM_NON_COHERENT (`:493-497`, `gb202/dev_mmu.h:50`) |
| `7:3` | `PCF` | 5-bit page cache/privilege/RO/atomic policy (`0x00..0x1F`; when `VALID=0`: `0`=INVALID, `1`=SPARSE, `2`=MAPPING_NOWHERE, `3`=NO_VALID_4KB_PAGE) (`:498-534`) |
| `11:8` | `KIND` | 4-bit compression/surface kind (`gb202/dev_mmu.h:26-41`: `0x0`=PITCH, `0x6`=GENERIC_MEMORY, `0x7`=INVALID, `0x8`=GENERIC_MEMORY_COMPRESSIBLE, `0x9..0xF`=specialized/compressed) |
| `51:12` | `ADDRESS` | 40-bit PFN (`SHIFT = 12`, `:536,546`) |
| `63:61` | `PEER_ID` | `0..7` (`:537-545`) |

**Discrepancies vs `kernel/vram-fifo/mmu_v5.blood`:**
- **PTE aperture `0` is `VIDEO_MEMORY`**, not `INVALID` (`mmu_v5.blood:23-24` has `INVALID=0, VRAM=1`, which actually selects `PEER_MEMORY` on VER3!). Note that **PDE** aperture uses `INVALID=0, VRAM=1`, which differs from **PTE** aperture (`VRAM=0, PEER=1`).
- **PTE lacks separate `VOL`, `RO`, `PRIV`, `CACHE` bits at `[3..7]`**: VER3 packs all of them into the 5-bit `PCF` field `[7:3]` (`gh100/dev_mmu.h:498-534`).
- **PTE `KIND` is 4 bits at `[11:8]`** (surface/compression kind, not page size).
- **PDE uses `PCF` at `[5:3]`** (not `volatile`/`huge_leaf`/`level`/`privilege` at `[3..8]`).

---

## 3. GPFIFO 8-Byte Entry (`NVC36F` / `NVC96F` / `NVCA6F`)

Source: `src/common/sdk/nvidia/inc/class/clc36f.h:262-283`, `clc96f.h:27,91-112`, `clca6f.h:33,52-72`.
Blackwell classes: `BLACKWELL_CHANNEL_GPFIFO_A = 0xC96F`, `BLACKWELL_CHANNEL_GPFIFO_B = 0xCA6F`.

| Word / Bits | Field | Values / Notes |
|---|---|---|
| `entry0[0:0]` | `FETCH` | `0` = UNCONDITIONAL, `1` = CONDITIONAL |
| `entry0[31:2]` | `GET` | 4-byte aligned pushbuffer VA `[31:2]` (`entry0[24:8]` used for `PB_EXTENDED_BASE_OPERAND` on C96F/CA6F) |
| `entry1[7:0]` | `GET_HI` / `OPCODE` | When `LENGTH != 0`: VA `[39:32]`; when `LENGTH == 0`: `0`=NOP, `1`=ILLEGAL, `2`=GP_CRC, `3`=PB_CRC, `4`=SET_PB_SEGMENT_EXTENDED_BASE (C96F/CA6F) |
| `entry1[8:8]` | `PRIV` | **Present on `C36F` (`0`=USER, `1`=KERNEL); removed on `C96F`/`CA6F`.** |
| `entry1[9:9]` | `LEVEL` | `0` = MAIN, `1` = SUBROUTINE |
| `entry1[30:10]` | `LENGTH` | 21-bit DWORD count (max `0x1FFFFF`) |
| `entry1[31:31]` | `SYNC` | `0` = PROCEED, `1` = WAIT |

**Discrepancies vs `kernel/vram-fifo/fifo_engine.blood:44-49,97-105`:**
- `fifo_engine.blood` puts a 2-bit `opcode` in `lo[1:0]`; hardware uses `lo[0:0]` = `FETCH` (and `lo[1]` reserved/part of alignment), with opcodes encoded in **`hi[7:0]`** when `LENGTH == 0`.
- `hi[9]` is `LEVEL` (MAIN/SUBROUTINE), not reserved; `hi[31]` is `SYNC` (PROCEED/WAIT), not reserved.
- `hi[8]` (`PRIV`) exists on `NVC36F` but **not** in `NVC96F`/`NVCA6F` headers.
- `LENGTH` (`hi[30:10]`, 21 bits) and 40-bit VA (`lo[31:2]`, `hi[7:0]`) match.

---

## 4. Runlist, CHRAM, PBDMA & Doorbell (`GB202`)

| Register / Macro | Address / Offset | Fields | Source (`620.70.10`) |
|---|---|---|---|
| `NV_CHRAM_CHANNEL(i)` | `0x000 + i*4` (`i = 0..2047`) | `[0]` WRITE_CTRL, `[1]` ENABLE, `[2]` NEXT, `[3]` BUSY, `[4]` PBDMA_FAULTED, `[5]` ENG_FAULTED, `[6]` ON_PBDMA, `[7]` ON_ENG, `[8]` PENDING, `[9]` CTX_RELOAD, `[10]` PBDMA_BUSY, `[11]` ENG_BUSY, `[12]` ACQUIRE_FAIL | `blackwell/gb202/dev_runlist.h:26-73` |
| `NV_RUNLIST_PREEMPT` | `0x014` (`0x098` on GB100!) | `[10:0]` ID_HW, `[20]` TSG_PREEMPT_PENDING, `[21]` RUNLIST_PREEMPT_PENDING, `[25:24]` TYPE (`0`=RUNLIST, `1`=TSG) | `blackwell/gb202/dev_runlist.h:74-86`, `gb100/dev_runlist.h:74` |
| `NV_RUNLIST_SUBMIT` | *not published* | Not present in `620.70.10` open headers (doorbell/CHRAM only) | grep across `src/` and `kernel-open/` |
| `NV_PBDMA_MISC_EXECUTE_STATE` | `0x050` | `[0]` TARGET_ENGINE, `[1]` TARGET_ENG_CTX_VALID, `[2]` TARGET_CE_CTX_VALID, `[12]` CONFIG_AUTH_LEVEL | `blackwell/gb202/dev_esched_pbdma.h:27-42` |
| `NVC361_NOTIFY_CHANNEL_PENDING` | `0x00000090` (BAR0 `0x810090`) | Channel work submit doorbell offset inside `VOLTA_USERMODE_A` (`0x810000..0x81FFFF`) | `src/common/sdk/nvidia/inc/class/clc361.h:27-33`, `kernel_fifo.c:4187` |
| `NV_VIRTUAL_FUNCTION_DOORBELL` | `0x00030090` | `[11:0]` VECTOR, `[22:16]` RUNLIST_ID, **`[30:30]` RUNLIST_DOORBELL (`0`=DISABLE, `1`=ENABLE)** | `blackwell/gb202/dev_vm.h:27-32` |
| `NV_CTRL_VF_DOORBELL_*` | legacy (`ga100`) | `[11:0]` VECTOR, `[22:16]` RUNLIST_ID (`NV_CTRL_DOORBELL` symbol absent in `620.70.10`) | `ampere/ga100/dev_ctrl.h:26-27` |

**GB202 vs GB100 doorbell delta:** On `gb100/dev_vm.h:624-628`, `RUNLIST_DOORBELL` is bit `22:22` (`DISABLE=1, ENABLE=0`). On **`gb202/dev_vm.h:30-32`**, it moved to bit **`30:30`** with inverted polarity (`DISABLE=0, ENABLE=1`). Also `fifo_engine.blood:426` encodes `(runlist_id << 16) | channel_id`, which matches `RUNLIST_ID [22:16]` + `VECTOR [11:0]` only for `runlist_id < 128` and `channel_id < 4096` (without bit 30 `RUNLIST_DOORBELL_ENABLE`).
