# Forge NV VRAM, GMMU v3, and FIFO Observer & Helpers (`forge_nv_vram_fifo`)

Original Blood Ring-0 FIFO observer and memory/channel helper library for NVIDIA Blackwell (`GB202`, RTX 5090 32 GiB), compiled via `tools/blood-kbuild` (Blood `0.0.28`) into `build/forge_vram_fifo.o_shipped` and linked into `nvidia.ko`.

**Runtime role:** NVIDIA's source-built RM (`nv-kernel.o_shipped`) owns all live VRAM allocations, GMMU page tables, channels, and GPFIFO scheduling. At runtime, `kernel/vram-fifo` is called through `kernel/nv/forge_vram_fifo_bridge.c` only to count successful TSG and channel `RM_ALLOC` calls (`tsg_allocs`, `ch_allocs`) and `NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO` (`0x20800308`) controls (`trigger_fifo_calls`). The buddy allocator, 5-level GMMU v3 packer, and GPFIFO/doorbell functions are unit-tested Blood library code and do not manage live VRAM or hardware channels.

Hardware bitfields and register offsets are cross-checked against `open-gpu-kernel-modules` `620.70.10` (`kern_gmmu_fmt_gh10x.c`, `kern_gmmu_fmt_gb10x.c`, `gb202/dev_mmu.h`, `gh100/dev_mmu.h`, `clca6f.h`, `clc361.h`, `gb202/dev_vm.h`, `gb202/dev_runlist.h`, `gb202/dev_esched_pbdma.h`). See `hwref_gb202.md` for line-level citations.

## 1. GB202 57-Bit 5-Level GMMU v3 (`mmu_v5.blood`, Library)

Blackwell uses GMMU format version 3 with a 57-bit virtual address space (`1-9-9-9-8-9-12` for 4 KiB pages, `1-9-9-9-8-5-16` for 64 KiB pages):

| Level | VA Bits | Width | Entry Size / Notes |
| --- | --- | --- | --- |
| `PD4` | `VA[56]` | 1 bit | 8-byte `NV_MMU_VER3_PDE` root (2 entries) |
| `PD3` | `VA[55:47]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` (512 entries) |
| `PD2` | `VA[46:38]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` or 256 GiB leaf PTE |
| `PD1` | `VA[37:29]` | 9 bits | 8-byte `NV_MMU_VER3_PDE` or 512 MiB leaf PTE |
| `PD0` | `VA[28:21]` | 8 bits | 16-byte `NV_MMU_VER3_DUAL_PDE` or 2 MiB leaf PTE |
| `PT_BIG` | `VA[20:16]` | 5 bits | 8-byte `NV_MMU_VER3_PTE` (64 KiB page) |
| `PT_SMALL` | `VA[20:12]` | 9 bits | 8-byte `NV_MMU_VER3_PTE` (4 KiB page) |

`VA_MODE_47` bounds addresses below `2^47` within the same table walk (`PD4 = 0`, `PD3 = 0`, `PD2 = VA[46:38]`).

## 2. GB202 `NVCA6F` GPFIFO, Runlist, and Doorbell (`fifo_engine.blood`)

- **RM classes observed on `RM_ALLOC`:** `KEPLER_CHANNEL_GROUP_A` (`0xA06C`), `BLACKWELL_CHANNEL_GPFIFO_A` (`0xC96F`), `BLACKWELL_CHANNEL_GPFIFO_B` (`0xCA6F`).
- **8-byte `NVCA6F` GPFIFO entry and doorbell (`0x30090`) helpers:** encode/validate pushbuffer fetch entries, control opcodes, and GB202 doorbell tokens (`VECTOR [11:0]`, `RUNLIST_ID [22:16]`, `RUNLIST_DOORBELL_ENABLE [30]`).

## 3. 32,607 MiB GDDR7 Buddy Allocator (`vram_buddy.blood`, Library)

- Base granule: 64 KiB (`order 0..16`, 64 KiB up to 4 GiB), `521,712` granules (`512` metadata slots max), splitting/coalescing and integrity checks verified by unit tests (not wired to live VRAM allocation).

## 4. Exported Ring-0 C ABI & `/proc/driver/forge-nv/vram_fifo`

`build/forge_vram_fifo.o_shipped` exports 17 `signal_safe: true` symbols:

- Telemetry hooks used live via `forge_vram_fifo_bridge.c`: `forge_vram_fifo_record_tsg`, `forge_vram_fifo_record_channel`, `forge_vram_fifo_snapshot_stats` (plus C `atomic64_inc` on `0x20800308` trigger-FIFO).
- Standalone / unit-tested library exports (not invoked on the live RM path): `forge_nv_vram_init`, `forge_nv_vram_alloc`, `forge_nv_vram_free`, `forge_nv_vram_check_integrity`, `forge_nv_mmu_split_va`, `forge_nv_mmu_pack_pte`, `forge_nv_fifo_alloc_channel`, `forge_nv_fifo_transition`, `forge_nv_fifo_gp_entry`, `forge_nv_fifo_doorbell_token`, `forge_vram_fifo_record_alloc`, `forge_vram_fifo_record_free`, `forge_vram_fifo_record_trigger`, `forge_vram_fifo_validate_gp_entry`.

Following the 2027-01-01 code audit (M-2), `kernel/nv/forge_vram_fifo_bridge.c` publishes only values the driver can actually observe in `/proc/driver/forge-nv/vram_fifo` (`3` fields):

- `tsg_allocs`: cumulative successful `RM_ALLOC` calls for `KEPLER_CHANNEL_GROUP_A` since load (`RM_FREE` carries no class, so no live active count is reported)
- `ch_allocs`: cumulative successful `RM_ALLOC` calls for `BLACKWELL_CHANNEL_GPFIFO_{A,B}` since load
- `trigger_fifo_calls`: lock-free count of `NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO` (`0x20800308`) controls

Previously published fields (`vram_alloc_calls`, `vram_free_calls`, `vram_bytes_tracked`, `tsg_active`, `ch_active`, `ch_peak`, `gp_invalid_rejected`, `buddy_integrity_ok`) were removed because they reflected BAR1 mmap counts, uncalled free hooks, or an unattached buddy state.

## 5. Verification

```sh
blood --db /tmp/blood-vram-fifo.db check --offline .
blood --db /tmp/blood-vram-fifo.db lint .
blood --db /tmp/blood-vram-fifo.db test --offline .
```

Build and verify the Ring-0 object from the repository root:

```sh
tools/blood-kbuild/build/blood-kbuild \
    --target x86_64-unknown-linux-kernel \
    --trap-mode return \
    kernel/vram-fifo \
    -o kernel/vram-fifo/build/forge_vram_fifo.o_shipped
```
