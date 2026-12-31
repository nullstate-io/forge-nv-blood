# GB202 & GSP-RPC Hardware / Wire Reference (`620.70.10`)

Verified against NVIDIA `open-gpu-kernel-modules` tag/version `620.70.10` (`version.mk:1`: `NVIDIA_VERSION = 620.70.10`). Blood observer/reference specification: constants, bitfields, offsets, and struct layouts only (no vendored headers or C code).

---

## 1. Chip Identification (`NV_PMC_BOOT_0` / `NV_PMC_BOOT_42`)

| Register / Field | Value / Bitfield | Source (`620.70.10`) |
|---|---|---|
| `NV_PMC_BOOT_0` | `0x00000000` | `src/common/inc/swref/published/nv_ref.h:108`, `ampere/ga100/dev_pmc.h:27` |
| `NV_PMC_BOOT_0_MINOR_REVISION` | `3:0` | `nv_ref.h:109` |
| `NV_PMC_BOOT_0_MAJOR_REVISION` | `7:4` | `nv_ref.h:110` |
| `NV_PMC_BOOT_0_ARCHITECTURE_1` | `8:8` | `nv_ref.h:111` |
| `NV_PMC_BOOT_0_IMPLEMENTATION` | `23:20` | `nv_ref.h:112` |
| `NV_PMC_BOOT_0_ARCHITECTURE_0` | `28:24` (`0x1B` = GB200) | `nv_ref.h:129,136` |
| `NV_PMC_BOOT_42` | `0x00000A00` | `nv_ref.h:152` |
| `NV_PMC_BOOT_42_MINOR_EXTENDED_REVISION` | `11:8` | `nv_ref.h:153` |
| `NV_PMC_BOOT_42_MINOR_REVISION` | `15:12` | `nv_ref.h:154` |
| `NV_PMC_BOOT_42_MAJOR_REVISION` | `19:16` | `nv_ref.h:155` |
| `NV_PMC_BOOT_42_IMPLEMENTATION` | `23:20` (`0x2` = GB202) | `nv_ref.h:156` |
| `NV_PMC_BOOT_42_ARCHITECTURE` | `29:24` (`0x1B` = GB200) | `nv_ref.h:173,189` |
| `NV_PMC_BOOT_42_CHIP_ID` | `29:20` (10-bit; `0x1B2` = GB202) | `nv_ref.h:174` |

`NV_PMC_BOOT_0` architecture helper reconstructs `(ARCH_1 << 5) | ARCH_0` (`nv_ref.h:219`).

**Discrepancy vs `kernel/gsp-rpc/gsp_boot.blood`:**
- Line 5 comment states `arch_impl [28:20] = 0x1B2`; actual `NV_PMC_BOOT_42_CHIP_ID` is **`29:20`** (10 bits, not 9). Register offsets `0x000000` and `0x000A00` match.

---

## 2. FSP Secure Boot on GB202

| Constant / Register | Value / Field | Source (`620.70.10`) |
|---|---|---|
| `NV_THERM_I2CS_SCRATCH` | `0x00AD00BC` | `src/common/inc/swref/published/blackwell/gb202/dev_therm.h:27` |
| `NV_THERM_I2CS_SCRATCH_FSP_BOOT_COMPLETE` | alias of `NV_THERM_I2CS_SCRATCH` (`0x00AD00BC`) | `blackwell/gb202/dev_therm_addendum.h:27` |
| `..._FSP_BOOT_COMPLETE_STATUS` | `31:0` (full 32-bit mask `0xFFFFFFFF`) | `blackwell/gb202/dev_therm_addendum.h:28` |
| `..._FSP_BOOT_COMPLETE_STATUS_SUCCESS` | `0x000000FF` | `blackwell/gb202/dev_therm_addendum.h:29` |
| `..._FSP_BOOT_COMPLETE_STATUS_FAILED` | `0x00000000` | `blackwell/gb202/dev_therm_addendum.h:30` |
| FSP boot wait timeout | `5,000,000 us` (5 s, `gpuScaleTimeout`) | `src/nvidia/src/kernel/gpu/fsp/arch/blackwell/kern_fsp_gb202.c:86` |
| `NV_PFSP_FALCON_COMMON_SCRATCH_GROUP_2(i)` | `0x008F0320 + i*4` (`i = 0..3`: `0x8F0320..0x8F032C`) | `blackwell/gb202/dev_fsp_pri.h:27-28`, `kern_fsp_gb202.c:98-101` |
| `NV_PFSP_FALCON_COMMON_SCRATCH_GROUP_3(i)` | `0x008F0330 + i*4` (`i = 0..3`) | `blackwell/gb202/dev_fsp_pri.h:32-33` |
| `NV_GFW_FSP_UCODE_VERSION` | `SCRATCH_GROUP_3(1)` (`0x8F0334`), `[11:8]` major, `[7:0]` minor | `blackwell/gb202/dev_fsp_addendum.h:27-30` |

Note: `gsp_boot.blood` currently has no FSP boot-complete polling step or `0x00AD00BC` / `0x008F0320` constants.

---

## 3. GSP Message Queue Wire Format (MSGQ v2.0 + MCTP/NVDM)

### 3.1 Queue Parameters & Hardware Pointers

| Parameter / Register | Value | Source (`620.70.10`) |
|---|---|---|
| `MSGQ_VERSION_MAJOR` / `MINOR` | `2` / `0` | `src/nvidia/inc/libraries/msgq/msgq_priv.h:32,34` |
| `MSGQ_MSG_SIZE_MIN` | `16` bytes | `src/nvidia/inc/libraries/msgq/msgq.h:34` |
| `defaultCommandQueueSize` | `0x40000` (256 KiB; 6x on pre-silicon) | `src/nvidia/src/kernel/gpu/gsp/message_queue_cpu.c:71,101` |
| `defaultStatusQueueSize` | `0x80000` (512 KiB) | `message_queue_cpu.c:72` |
| `queueElementSizeMin` | `RM_PAGE_SIZE` (`4096` bytes) | `message_queue_cpu.c:85` |
| `queueElementSizeMax` | `RM_PAGE_SIZE * 16` (`65536` bytes) | `message_queue_cpu.c:86` |
| `queueHeaderAlign` | `4` (log2 -> 16 B) | `message_queue_cpu.c:87` |
| `queueElementAlign` | `RM_PAGE_SHIFT` (`12` -> 4 KiB) | `message_queue_cpu.c:88` |
| `NV_PGSP_QUEUE_HEAD(i)` / `TAIL(i)` | `0x110C00 + i*8` / `0x110C04 + i*8` (`i = 0..7`) | `turing/tu102/dev_gsp.h:38-43`, `blackwell/gb20b/dev_gsp.h:40-43` |
| `NV_PGSP_MSGQ_HEAD(i)` / `TAIL(i)` | `0x110C80 + i*8` / `0x110C84 + i*8` (`i = 0..7`) | `turing/tu102/dev_gsp.h:44-49` |

### 3.2 `msgqTxHeader` (32 bytes; no separate `msgqRxHeader`)

`msgq_priv.h:82-91`: both TX and RX sides share the `msgqTxHeader` format (RX holds `volatile const msgqTxHeader *pTheirTxHdr`, `msgq_priv.h:97`):

| Offset | Size | Field |
|---|---|---|
| `0x00` | 2 | `versionMajor` (`2`) |
| `0x02` | 2 | `versionMinor` (`0`) |
| `0x04` | 4 | `size` (total backing store bytes) |
| `0x08` | 4 | `msgSize` (entry size bytes, `>= MSGQ_MSG_SIZE_MIN`) |
| `0x0C` | 4 | `msgCount` |
| `0x10` | 4 | `entryOff` (byte offset of entry 0) |
| `0x14` | 12 | `reserved[3]` (zero) |

Total: `32` bytes (`0x20`).

### 3.3 `GSP_MSG_QUEUE_ELEMENT` (MCTP + NVDM + optional CC AEAD tag)

Source: `src/nvidia/inc/kernel/gpu/gsp/message_queue_priv.h:90-131`.

| Constant | Value | Line |
|---|---|---|
| `MCTP_MAGIC` | `0x4D435450` (`"MCTP"`) | `message_queue_priv.h:92`, `rpc_headers.h:63` |
| `MCTP_MAGIC_SEEN` | `0x5345454E` (`"SEEN"`) | `message_queue_priv.h:93` |
| `GSP_MSG_QUEUE_ELEMENT_SIZE_NO_ENCRYPTION` | `24` bytes (`0x18`) | `message_queue_priv.h:127-128` |
| `GSP_MSG_QUEUE_ELEMENT_SIZE_WITH_ENCRYPTION` | `40` bytes (`0x28`) | `message_queue_priv.h:126,130-131` |
| `GSP_MSG_QUEUE_ELEMENT_ENCRYPTION_OFFSET` | `32` bytes (`0x20`) | `message_queue_priv.h:123-124` |
| `MCTP_MSG_HEADER_TYPE_VENDOR_PCI` | `0x7E` | `src/nvidia/arch/nvalloc/common/inc/mctp_format.h:57` |
| `MCTP_MSG_HEADER_VENDOR_ID_NV` | `0x10DE` | `mctp_format.h:60` |
| `NVDM_TYPE_RM_RPC` | `0x25` | `src/nvidia/arch/nvalloc/common/inc/nvdm_format.h:62` |
| `NVDM_TYPE_GMCAPI` | `0x26` | `nvdm_format.h:63` |

Field offsets (non-HWASAN ABI):
- `0x00`: `mctpMagic` (`u32`)
- `0x04`: `mctpPayloadSize` (`u32`)
- `0x08`: `mctpHeader` (`u32`: version `[3:0]=0x1`, DEID `[15:8]`, SEID `[23:16]`, SEQ `[29:28]`, EOM `[30]`, SOM `[31]`; `mctp_format.h:40-48,91-96`)
- `0x0C`: `nvdmHeader` (`u32`: type `[6:0]=0x7E`, IC `[7]`, vendorId `[23:8]=0x10DE`, nvdmType `[31:24]`; `mctp_format.h:51-54`)
- `noEncryption`: `0x10` `nvdmPayloadSize` (`u32`), `0x14` `reserved` (`u32`), `0x18` `payload[]`
- `withEncryption`: `0x10` `encryptionTag.authTagBuffer[16]`, `0x20` `nvdmPayloadSize` (`u32`), `0x24` `reserved` (`u32`), `0x28` `payload[]`

**Checksum algorithm in `msgq.c`:**
There is **no checksum field and no XOR-fold checksum** anywhere in `msgq.c`, `msgq.h`, `msgq_priv.h`, `message_queue_cpu.c`, or `rpc_headers.h` in `620.70.10`. Framing integrity uses `MCTP_MAGIC` (`0x4D435450`) / `MCTP_MAGIC_SEEN` (`0x5345454E`) + `mctpHeader` version (`0x1`) + `nvdmHeader` vendor ID (`0x10DE`) (`message_queue_cpu.c:707-750`), plus optional 16-byte AEAD tag when CC/Baremetal Secure AI is enabled (`message_queue_cpu.c:80,514-538`).

### 3.4 `rpc_message_header_v` (`v03_00`, 32 bytes)

Source: `src/nvidia/generated/g_rpc-message-header.h:33-54`, `src/nvidia/inc/kernel/vgpu/rpc_headers.h:56-61`.
- `NV_VGPU_MSG_HEADER_VERSION`: major `31:24` = `0x03`, minor `23:16` = `0x00` (`0x03000000`)
- `NV_VGPU_MSG_SIGNATURE_VALID`: `0x43505256` (`"VRPC"`)
- Fields: `0x00 header_version`, `0x04 signature`, `0x08 length`, `0x0C function`, `0x10 rpc_result`, `0x14 rpc_result_private`, `0x18 sequence`, `0x1C u.{spare|cpuRmGfid}` -> `32` bytes total before `rpc_message_data[]`.

### 3.5 `NV_VGPU_MSG_FUNCTION_*` & `NV_VGPU_MSG_EVENT_*` Opcodes

Source: `src/nvidia/inc/kernel/vgpu/rpc_global_enums.h`.

| Name | Value | Line | Status in `620.70.10` |
|---|---|---|---|
| `NOP` | `0` | 10 | active |
| `SET_GUEST_SYSTEM_INFO` | `1` | 11 | active |
| `ALLOC_ROOT` | `2` | 12 | active |
| `ALLOC_MEMORY` | `4` | 14 | active |
| `ALLOC_OBJECT` | `9` | 19 | active |
| `FREE` | `10` | 20 | active |
| `LOG` | `11` | 21 | active |
| `UNLOADING_GUEST_DRIVER` | `47` | 57 | active |
| `GET_STATIC_INFO` | `51` | 61 | active |
| `SET_GUEST_SYSTEM_INFO_EXT` | `64` | 74 | active |
| `GET_GSP_STATIC_INFO` | `65` | 75 | active |
| `GSP_SET_SYSTEM_INFO` | `72` | 82 | **deprecated** (replaced by GMCAPI NVKV, `NVDM_TYPE_GMCAPI=0x26`, `kernel_gsp.c:6010-6308`) |
| `SET_REGISTRY` | `73` | 83 | **deprecated** (packed into GMCAPI NVKV system info, `kernel_gsp.c:6019`) |
| `GSP_RM_CONTROL` | `76` | 86 | active |
| `GET_STATIC_INFO2` | `77` | 87 | active |
| `DUMP_PROTOBUF_COMPONENT` | `78` | 88 | active |
| `GSP_RM_ALLOC` | `103` | 113 | active |
| `NUM_FUNCTIONS` | `233` | 243 | sentinel |
| `EVENT_GSP_INIT_DONE` | `0x1001` | 257 | active |
| `EVENT_GSP_RUN_CPU_SEQUENCER` | `0x1002` | 258 | active |
| `EVENT_POST_EVENT` | `0x1003` | 259 | active |
| `EVENT_RC_TRIGGERED` | `0x1004` | 260 | active |
| `EVENT_OS_ERROR_LOG` | `0x1006` | 262 | active |
| `EVENT_NUM_EVENTS` | `0x102E` | 302 | sentinel |

**Discrepancies vs `kernel/gsp-rpc/rpc_wire.blood`:**
- `GSP_RPC_AUTH_MAGIC` (`0x4753505243503031`), `GSP_RPC_CHECKSUM_SALT` (`0x9E3779B1`), and `GSP_MSG_HDR_BYTES = 40` are Blood observer/reference placeholders; wire `620.70.10` uses `MCTP_MAGIC = 0x4D435450`, `NV_VGPU_MSG_SIGNATURE_VALID = 0x43505256`, no checksum, and `24`/`40`-byte `GSP_MSG_QUEUE_ELEMENT` + `32`-byte `rpc_message_header_v03_00`.
- Logical opcodes `1..9` in `rpc_wire.blood:15-23` do **not** match `NV_VGPU_MSG_FUNCTION_*` / `NV_VGPU_MSG_EVENT_*` above.

---

## 4. WPR2, LibOS3 / FMC Booter & GSP Heap Sizing

### 4.1 WPR2 Registers (Blackwell vs Legacy)

| Register | Address | Field / Shift | Source (`620.70.10`) |
|---|---|---|---|
| `NV_HUBMMU0_PRI_BASE` | `0x00880000` | Blackwell HUBMMU base | `blackwell/gb100/hwproject.h:36` |
| `NV_HUBMMU_PRI_MMU_WPR2_ADDR_LO` | `0x88A824` (`0x880000 + 0xA824`) | `VAL` = `31:4`, `ALIGNMENT` = `0xC` (12) | `blackwell/gb100/dev_hubmmu_base.h:91-93`, `kernel_gsp_gb100.c:437` |
| `NV_HUBMMU_PRI_MMU_WPR2_ADDR_HI` | `0x88A828` (`0x880000 + 0xA828`) | `VAL` = `31:4`, `ALIGNMENT` = `0xC` (12) | `blackwell/gb100/dev_hubmmu_base.h:94-96`, `kern_bus_gb100.c:263-269` |
| `NV_WPR_BLOCK_GRANULARITY` | `0x20000` (128 KiB) | `end = (hi_val << 12) + 0x20000` | `kern_bus_gb100.c:37,269` |
| Legacy `NV_PFB_PRI_MMU_WPR2_ADDR_LO/HI` | `0x1FA824` / `0x1FA828` | Turing to Hopper only | `hopper/gh100/dev_fb.h:43-52`, `turing/tu102/dev_fb.h:39-42` |

**Discrepancy vs `kernel/gsp-rpc/gsp_boot.blood` & `wpr2.blood`:**
- `gsp_boot.blood:14-15` uses legacy `0x1FA824` / `0x1FA828` instead of Blackwell `0x88A824` / `0x88A828`.
- `wpr2.blood:194-203` shift (`>> 12`, placed in `[31:4]`) and `wpr_end - 0x20000` inclusive end encoding **match** `kern_bus_gb100.c:263-269`.
- `gsp_boot.blood:16-17` `NV_PGSP_FALCON_MAILBOX0/1` (`0x110040`/`0x110044`) **match** `blackwell/gb100/dev_gsp.h:27,30`. Note `NV_PGSP_MAILBOX(i)` is `0x110804 + i*4` (`gb100/dev_gsp.h:40`), and `NV_PRISCV_RISCV_CPUCTL` is offset `0x388` (`blackwell/gb202/dev_riscv_pri.h:27`) whereas Falcon `CPUCTL` is offset `0x100` (`ampere/ga102/dev_falcon_v4.h:109`). `GSP_MAILBOX_READY_MAGIC` (`0x47535032`) is a simulation placeholder; Hopper/Blackwell boot uses `GSP_FMC_BOOT_PARAMS` (`magic =  CMF = 0x20434D46`, 256 bytes, `gspifpub.h:140-163`, `kernel_gsp_gh100.c:493`).

### 4.2 `GspFwWprMeta` (256 bytes) & Section Order

Source: `src/nvidia/arch/nvalloc/common/inc/gsp/gsp_fw_wpr_meta.h:38-219`.
- `GSP_FW_WPR_META_MAGIC` = `0xdc3aae21371a60b3ULL`, `REVISION` = `1`, `VERIFIED` = `0xa0a0a0a0a0a0a0a0ULL` (lines 212-214).
- Exact bottom-to-top FB order (lines 38-58): `nonWprHeap` -> `gspFwWprStart` (`GspFwWprMeta`, 128 KiB aligned) -> `gspFwHeap` -> `gspFwOffset` (ELF) -> `bootBin` -> `frts` -> `gspFwWprEnd` (128 KiB aligned) -> `pmuReserved` -> `vbios/VGA workspace` -> `fbSize` (1 MiB aligned).
- **Discrepancy vs `wpr2.blood:98`**: `wpr2.blood` omits `GspFwWprMeta` at `wpr_start`, `nonWprHeap`, `frts`, `pmuReserved`, and `vbios/VGA` workspace.

### 4.3 `LibosMemoryRegionInitArgument` (32 bytes)

Source: `src/common/uproc/os/common/include/libos_init_args.h:31-56`.
- `LIBOS_MEMORY_REGION_INIT_ARGUMENTS_MAX` = `4096` bytes
- `kind`: `NONE=0`, `CONTIGUOUS=1`, `RADIX3=2`; `loc`: `NONE=0`, `SYSMEM=1`, `FB=2`
- `0x00 id8 (u64)`, `0x08 pa (u64)`, `0x10 size (u64)`, `0x18 kind (u8)`, `0x19 loc (u8)`, `0x1A..0x1F` trailing padding -> **`32` bytes**.
- **Discrepancy vs `libos.blood:123-129`**: `libos.blood` uses `{kind: u32, loc: u32, pa: u64, size: u64, va: u64}` (`32` bytes, different field order/types/semantics) and `LIBOS_MEM_*` tags `1..8` instead of `CONTIGUOUS=1, RADIX3=2`.

### 4.4 `GSP_FW_HEAP_SIZE_*`

Source: `src/nvidia/inc/kernel/gpu/gsp/gsp_fw_heap.h:33-137`, `kernel_gsp.c:8611-8662`, `kernel_gsp_gb202.c:47-68`.
- Baremetal formula (`kernel_gsp.c:8644-8658`): `OS_SIZE_LIBOS3_BAREMETAL (7 MiB)` + `BASE_RM_SIZE_GH100 (18 MiB)` + `ALIGN_UP(96 KiB * memSizeGB, 1 MiB)` + `ALIGN_UP(48 KiB * 2048, 1 MiB) (96 MiB)` + `ucodeReclaim (55 MiB on GA10X+)`, clamped to `[minMB, maxMB]`. On 32 GiB GB202 (RTX 5090), raw formula ≈ `7 + 18 + 3 + 96 + 55 = 179 MiB` (vs `wpr2.blood:17` guess `128 MiB`).
- LibOS3 override bounds (`gsp_fw_heap.h:130-137`): baremetal `37..265 MiB`; vGPU `348..1088 MiB`; vGPU 1VM `64..1088 MiB`.
- vGPU presets (`gsp_fw_heap.h:97-100`): `DEFAULT = 581 MiB`, `7VMS = 353 MiB`, `48VMS = 1370 MiB`, `1VM = 174 MiB`.
