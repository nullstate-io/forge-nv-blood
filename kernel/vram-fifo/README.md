# Forge NV VRAM, GMMU v3, and FIFO Engine (`forge_nv_vram_fifo`)

Clean-room Blood Ring-0 subsystem for NVIDIA Blackwell (`GB202`, RTX 5090 32 GiB) memory management, 5-level virtual address translation, and channel/FIFO scheduling telemetry. All entry points are zero-heap, non-failing, signal-safe `@c_fn` exports compiled through `tools/blood-kbuild` into `build/forge_vram_fifo.o_shipped`.

Every hardware bitfield and register offset is cross-checked against `open-gpu-kernel-modules` `620.70.10` (`kern_gmmu_fmt_gh10x.c`, `kern_gmmu_fmt_gb10x.c`, `gb202/dev_mmu.h`, `gh100/dev_mmu.h`, `clca6f.h`, `clc361.h`, `gb202/dev_vm.h`, `gb202/dev_runlist.h`, and `gb202/dev_esched_pbdma.h`). See `hwref_gb202.md` for line-level citations.

## 1. GB202 57-Bit 5-Level GMMU v3 (`mmu_v5.blood`)

Blackwell uses GMMU format version 3 with a 57-bit virtual address space (`1-9-9-9-8-9-12` for 4 KiB pages, `1-9-9-9-8-5-16` for 64 KiB pages):

| Level | VA Bits | Width | Entry Size / Notes |
|---|---|---|---|
| `PD4` | `VA[56]` | 1 bit | 8-byte `NV_MMU_VER3_PDE` root (2 entries) |
| `PD3` | `VA[55:47]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` (512 entries) |
| `PD2` | `VA[46:38]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` or 256 GiB leaf PTE |
| `PD1` | `VA[37:29]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` or 512 MiB leaf PTE |
| `PD0` | `VA[28:21]` | 8 bits | 16-byte `NV_MMU_VER3_DUAL_PDE` or 2 MiB leaf PTE |
| `PT_BIG` | `VA[20:16]` | 5 bits | 8-byte `NV_MMU_VER3_PTE` (64 KiB page) |
| `PT_SMALL` | `VA[20:12]` | 9 bits | 8-byte `NV_MMU_VER3_PTE` (4 KiB page) |

`VA_MODE_47` bounds addresses below `2^47` within the same table walk (`PD4 = 0`, `PD3 = 0`, `PD2 = VA[46:38]`).

### Entry Formats

- **`NV_MMU_VER3_PTE` (8 bytes)**: `[0]` `VALID`, `[2:1]` `APERTURE` (`0` = video memory, `1` = peer memory, `2` = coherent sysmem, `3` = non-coherent sysmem), `[7:3]` 5-bit `PCF` (cache, privilege, read-only, atomic, ACD/ACE policy; invalid/sparse encodings when `VALID = 0`), `[11:8]` 4-bit GB202 `KIND` (`0x0`..`0xF`, including `0x0` pitch, `0x6` generic memory, `0x7` invalid, `0x8` compressible), `[51:12]` 40-bit PFN (52-bit physical address), `[63:61]` `PEER_ID` (`0..7`).
- **`NV_MMU_VER3_PDE` (8 bytes)**: `[0]` `IS_PTE`/`VALID`, `[2:1]` `APERTURE` (`0` = invalid, `1` = video memory, `2` = coherent sysmem, `3` = non-coherent sysmem), `[5:3]` `PCF` (`0..3`), `[51:12]` 40-bit PFN (4 KiB aligned). Note that `PTE` and `PDE` aperture encodings differ for video memory (`0` vs `1`).
- **`NV_MMU_VER3_DUAL_PDE` (16 bytes)**: Low qword holds big page table fields (`APERTURE_BIG [2:1]`, `PCF_BIG [5:3]`, `ADDRESS_BIG [51:8]`, 256-byte aligned). High qword holds small page table fields (`APERTURE_SMALL [66:65]`, `PCF_SMALL [69:67]`, `ADDRESS_SMALL [115:76]`, 4 KiB aligned).

## 2. GB202 `NVCA6F` GPFIFO, Runlist, and Doorbell (`fifo_engine.blood`)

- **RM classes**: `KEPLER_CHANNEL_GROUP_A` (`0xA06C`), `BLACKWELL_CHANNEL_GPFIFO_A` (`0xC96F`), `BLACKWELL_CHANNEL_GPFIFO_B` (`0xCA6F`).
- **8-byte `NVCA6F` GPFIFO entry**:
  - Pushbuffer fetch (`LENGTH != 0`): `lo[0]` `FETCH` (`0` = unconditional, `1` = conditional), `lo[1]` reserved (must be zero), `lo[31:2]` `GET` (4-byte aligned VA `[31:2]`), `hi[7:0]` `GET_HI` (VA `[39:32]`), `hi[8]` reserved (legacy `PRIV` removed in `C96F`/`CA6F`; auth level lives in `NV_PBDMA_MISC_EXECUTE_STATE` bit 12), `hi[9]` `LEVEL` (`0` = main, `1` = subroutine), `hi[30:10]` 21-bit `LENGTH` (DWORD count), `hi[31]` `SYNC` (`0` = proceed, `1` = wait).
  - Control entry (`LENGTH == 0`): `lo[31:0]` `OPERAND` (bits `24:8` mask for `SET_PB_SEGMENT_EXTENDED_BASE`), `hi[7:0]` `OPCODE` (`0` = `NOP`, `1` = `ILLEGAL`, `2` = `GP_CRC`, `3` = `PB_CRC`, `4` = `SET_PB_SEGMENT_EXTENDED_BASE`).
- **Doorbell token (`NV_VIRTUAL_FUNCTION_DOORBELL = 0x30090`)**: `bits[11:0]` `VECTOR` (`channel_id`, `0..4095`), `bits[22:16]` `RUNLIST_ID` (`0..126`; `0x7F` invalid), `bit[30]` `RUNLIST_DOORBELL_ENABLE` (`1` = enable, `0` = disable; moved from bit 22 and inverted vs `GB100`). Usermode work-submit offset: `NVC361_NOTIFY_CHANNEL_PENDING = 0x90` (BAR0 `0x810090`).
- **Runlist and PBDMA registers**: `NV_RUNLIST_PREEMPT = 0x014` (`ID_HW [10:0]`, `TYPE [25:24]` where `0` = runlist and `1` = TSG), `NV_CHRAM_CHANNEL` update codes, and `NV_PBDMA_MISC_EXECUTE_STATE = 0x050`.
- **State tables**: Fixed zero-heap tables for 64 TSGs (with reference counting) and 256 channels (`Free -> Allocated -> Bound -> Active -> Draining -> Free`, with `Faulted -> Free` recovery). Default engine runlist slots `0..5` act as software fallbacks; live GB202 runlist IDs come from GSP `ENGINE_INFO_TYPE_RUNLIST`.

## 3. 32,607 MiB GDDR7 Buddy Allocator (`vram_buddy.blood`)

- Base granule: 64 KiB (`order 0`), supporting `order 0..16` (64 KiB up to 4 GiB blocks).
- Default `GB202` pool: `32,607 MiB` = `521,712` granules, initialized into 17 naturally aligned power-of-two blocks (`512` metadata slots max).
- Handles splitting, binary-buddy coalescing (`base ^ span`), natural alignment checks, exhaustion rejection (`-ENOMEM` / `-ENOSPC`), and double-free rejection (`-EBUSY`).
- `vram_buddy_check_integrity` verifies granule/byte accounting, acyclic free-list chains, state and order tags, natural alignment, upper bounds, and zero pairwise overlap across all active blocks.

## 4. Exported Ring-0 C ABI & `/proc/driver/forge-nv/vram_fifo`

`build/forge_vram_fifo.o_shipped` exports 17 `signal_safe: true` symbols:

- Buddy allocator: `forge_nv_vram_init`, `forge_nv_vram_alloc`, `forge_nv_vram_free`, `forge_nv_vram_check_integrity`
- GMMU v3: `forge_nv_mmu_split_va`, `forge_nv_mmu_pack_pte`
- FIFO / doorbell: `forge_nv_fifo_alloc_channel`, `forge_nv_fifo_transition`, `forge_nv_fifo_gp_entry`, `forge_nv_fifo_doorbell_token`
- Telemetry (`VramFifoStats`, `@repr(C)`, 56 bytes, align 8): `forge_vram_fifo_record_alloc`, `forge_vram_fifo_record_free`, `forge_vram_fifo_record_channel`, `forge_vram_fifo_record_tsg`, `forge_vram_fifo_record_trigger`, `forge_vram_fifo_validate_gp_entry`, `forge_vram_fifo_snapshot_stats`

The companion shim in `kernel/nv/forge_vram_fifo_bridge.c` publishes `/proc/driver/forge-nv/vram_fifo` with 9 fields:

- `vram_alloc_calls`
- `vram_free_calls`
- `vram_bytes_tracked`
- `tsg_active`
- `ch_active`
- `ch_peak`
- `trigger_fifo_calls`
- `gp_invalid_rejected`
- `buddy_integrity_ok`

## 5. Verification

Run from `kernel/vram-fifo` with a package-local Blood database:

```sh
blood --db /tmp/blood-vram-fifo.db check --offline .
blood --db /tmp/blood-vram-fifo.db lint .
blood --db /tmp/blood-vram-fifo.db test --offline .
```

Build and verify the Ring-0 object from the repository root:

```sh
tools/blood-kbuild/build/blood-kbuild \
    --target x86_64-unknown-linux-kernel \
    kernel/vram-fifo \
    -o kernel/vram-fifo/build/forge_vram_fifo.o_shipped
```

Validate C11 ABI struct sizes and offsets:

```sh
gcc -std=c11 -Wall -Wextra -Werror -x c -fsyntax-only - <<< '#include "kernel/vram-fifo/forge_vram_fifo_abi_check.h"'
clang-18 -std=c11 -Wall -Wextra -Werror -x c -fsyntax-only - <<< '#include "kernel/nv/forge_vram_fifo_bridge.h"'
```
