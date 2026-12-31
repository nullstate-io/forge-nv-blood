# NVKMS / Display / HDMI 2.1 / DSC 1.2 / HDR10 / VRR Reference (`620.70.10`)

Verified against NVIDIA `open-gpu-kernel-modules` `620.70.10` (`version.mk:1`). Blood reference specification only (no vendored headers or C code).

---

## 1. GB202 Shader Archive Selection (`.xz` Embedded Objects)

Sources:
- `src/nvidia-modeset/Makefile:208-222`
- `src/common/unix/nvidia-3d/interface/nvidia-3d-types.h:353-360`
- `src/common/unix/nvidia-3d/src/nvidia-3d-init.c:37-38,50-89,331-337`
- `src/common/sdk/nvidia/inc/class/clcd97.h:27`, `clce97.h:27`

All five compressed archives are embedded into `nv-modeset-kernel.o` (`Makefile:218-222`):
`turing_shaders.xz`, `ampere_shaders.xz`, `hopper_shaders.xz`, `blackwell_shaders.xz`, `gb20x_shaders.xz` (each compressed with `xz -ce -C none`, referenced via `_binary_<arch>_shaders_xz_start/end`).

Runtime dispatch table (`nvidia-3d-init.c:331-332`):

| 3D Class | Class ID | `Nv3dShaderArch` | Embedded Archive | Source File & Size |
|---|---|---|---|---|
| `BLACKWELL_B` | `0xCE97` | `NV3D_SHADER_ARCH_GB20X` | **`gb20x_shaders.xz`** | `src/shaders/g_gb20x_shaders` (252,288 B) |
| `BLACKWELL_A` | `0xCD97` | `NV3D_SHADER_ARCH_BLACKWELL` | `blackwell_shaders.xz` | `src/shaders/g_blackwell_shaders` (253,184 B) |

Note: Both `BLACKWELL_A` (`0xCD97`, GB100/datacenter) and `BLACKWELL_B` (`0xCE97`, GB20x) use the `Hopper` HAL in `nvidia-3d-init.c:331-332`; `GB20X` maps to SM `10.4` (`nvidia-3d-init.c:189`).

---

## 2. Exported NVKMS-KAPI Boundary (`nvidia-modeset`)

Sources:
- `kernel-open/nvidia-modeset/nvidia-modeset-linux.c:1928-1970`
- `src/nvidia-modeset/kapi/interface/nvkms-kapi.h:673-1725`
- `src/nvidia-modeset/kapi/src/nvkms-kapi.c:4161-4251`

Only **8 symbols** are exported via `EXPORT_SYMBOL` from `nvidia-modeset.ko`:
1. `nvKmsKapiGetFunctionsTable` (`nvkms-kapi.h:1709`)
2. `nvKmsKapiF16ToF32`
3. `nvKmsKapiF32ToF16`
4. `nvKmsKapiF32Mul`
5. `nvKmsKapiF32Div`
6. `nvKmsKapiF32Add`
7. `nvKmsKapiF32ToUI32RMinMag`
8. `nvKmsKapiUI32ToF32`

`nvKmsKapiGetFunctionsTableInternal` (`nvkms-kapi.c:4170-4173`) checks `funcsTable->versionString` against `NV_VERSION_STRING` (`"620.70.10"`); on mismatch it overwrites `funcsTable->versionString` and returns `NV_FALSE`. On success it sets `systemInfo.bAllowWriteCombining` and fills **50 function pointers** in `struct NvKmsKapiFunctionsTable` (`nvkms-kapi.c:4178-4248`):

- Lifecycle/ownership: `enumerateGpus`, `allocateDevice`, `freeDevice`, `grabOwnership`, `releaseOwnership`, `grantPermissions`, `revokePermissions`, `grantSubOwnership`, `revokeSubOwnership`, `declareEventInterest`, `setCallbacks`, `framebufferConsoleDisabled`
- Discovery/display info: `getDeviceResourcesInfo`, `getDisplays`, `getConnectorInfo`, `getStaticDisplayInfo`, `getDynamicDisplayInfo`
- Memory/surfaces: `allocateMemory`, `importMemory`, `dupMemory`, `exportMemory`, `freeMemory`, `getSystemMemoryHandleFromSgt`, `getSystemMemoryHandleFromDmaBuf`, `mapMemory`, `unmapMemory`, `isVidmem`, `isContiguous`, `gc6BlockerRefCntInc`, `gc6BlockerRefCntDec`, `getMemoryPages`, `freeMemoryPages`, `createSurface`, `destroySurface`
- Modeset/events: `getDisplayMode`, `validateDisplayMode`, `applyModeSetConfig`, `allocateChannelEvent`, `freeChannelEvent`, `getCRC32`
- Semaphores/vblank: `importSemaphoreSurface`, `freeSemaphoreSurface`, `registerSemaphoreSurfaceCallback`, `unregisterSemaphoreSurfaceCallback`, `setSemaphoreSurfaceValue`, `tryInitDisplaySemaphore`, `signalDisplaySemaphore`, `cancelDisplaySemaphore`, `registerVblankIntrCallback`, `unregisterVblankIntrCallback`

Verified total: 50 assigned function pointers in `nvkms-kapi.c:4178-4248`.

---

## 3. DSC 1.2 PPS Generation & EVO5 Method Submission

Sources:
- `src/common/modeset/timing/nvt_dsc_pps.h:36,75-137,271,307-345`
- `src/common/modeset/timing/nvt_dsc_pps.c:51,82-125,998-1147`
- `src/nvidia-modeset/src/nvkms-evo4.c:46-50,1419-1531`

### 3.1 Parameters & Limits
- `DSC_MAX_PPS_SIZE_DWORD` = **`32`** (128 bytes; bytes `0..95` populated, DWORDs `24..31` zeroed in `nvt_dsc_pps.c:1137-1146`).
- `BPP_UNIT` = **`16`** (`1/16` bpp fixed-point, `nvt_dsc_pps.c:51`).
- Documented `bits_per_pixel` range in `nvt_dsc_pps.c:87`: **`8.0 * 16` (`128`) .. `32.0 * 16` (`512`)**. PPS wire field `pps[4:5]` masks `& 0x3FF` (10 bits, max `1023` = `63.9375 bpp`).
- `DSC_DECODER_LINE_BUFFER_BIT_DEPTH_MIN/MAX`: **`8` .. `13`** (`nvt_dsc_pps.h:114-115`).
- `dsc_version_major` = `1`; `dsc_version_minor` ∈ `{1, 2}` (`nvt_dsc_pps.c:998-1000`).
- Decoder color format flags (`nvt_dsc_pps.h:75-79`): `RGB=0x01`, `YCbCr444=0x02`, `SIMPLE_422=0x04`, `NATIVE_422=0x08`, `NATIVE_420=0x10`.

### 3.2 PPS Byte Layout (`DSC_GeneratePPS`, `nvt_dsc_pps.c:1069-1135`)
- `pps[0]`: `(major << 4) | minor`
- `pps[1]`: `pps_identifier`
- `pps[3]`: `(bits_per_component << 4) | linebuf_depth`
- `pps[4]`: `(block_pred_enable << 5) | (convert_rgb << 4) | (simple_422 << 3) | (vbr_enable << 2) | MSB(bpp & 0x3FF)`
- `pps[5]`: `LSB(bpp)`
- `pps[6:7]` `pic_height`, `pps[8:9]` `pic_width`, `pps[10:11]` `slice_height`, `pps[12:13]` `slice_width`, `pps[14:15]` `chunk_size`
- `pps[16:17]` `initial_xmit_delay & 0x3FF`, `pps[18:19]` `initial_dec_delay`, `pps[21]` `initial_scale_value & 0x3F`
- `pps[22:23]` `scale_increment_interval`, `pps[24:25]` `scale_decrement_interval & 0xFFF`, `pps[27]` `first_line_bpg_offset & 0x1F`
- `pps[28:29]` `nfl_bpg_offset`, `pps[30:31]` `slice_bpg_offset`, `pps[32:33]` `initial_offset`, `pps[34:35]` `final_offset`
- `pps[36:37]` `flatness_min_qp`/`max_qp` (5-bit), `pps[38:39]` `rc_model_size`, `pps[40]` `rc_edge_factor` (4-bit), `pps[41:42]` `rc_quant_incr_limit0/1` (5-bit), `pps[43]` `(rc_tgt_offset_hi << 4) | rc_tgt_offset_lo`
- `pps[44..57]`: `rc_buf_thresh[0..13] >> 6`
- `pps[58..87]`: 15× 16-bit `(min_qp<<11)|(max_qp<<6)|bpg_offset`
- `pps[88]` (DSC 1.2): `(native_420 << 1) | native_422`
- `pps[89]` `second_line_bpg_offset & 0x1F`, `pps[90:91]` `nsl_bpg_offset`, `pps[92:93]` `second_line_offset_adj`, `pps[94:95]` `0`

### 3.3 EVO5 Submission (`nvkms-evo4.c:1419-1506`)
- Core channel classes in `nvkms-hal.c:48-54`: `NVC97D` (`0xC97D`), `NVCA7D` (`0xCA7D`), `NVCB7D` (`0xCB7D`), `NVCC7D`.
- `NVC97D_HEAD_SET_DSC_PPS_CONTROL(head)`: HDMI sets `LOCATION=VBLANK`, `FREQUENCY=EVERY_FRAME`, `SIZE=0x21` (`:1421-1425`); DP sets `LOCATION=VSYNC`, `FREQUENCY=EVERY_FRAME`, `SIZE=0x1F` (32 DWORDs - 1, `:1478-1481`).
- DP SDP header (`NVC97D_HEAD_SET_DSC_PPS_HEAD`, `:1503-1506`): `BYTE0=0x00` (SDP ID), `BYTE1=0x10` (SDP type PPS), `BYTE2=0x7F` (128 B payload - 1), `BYTE3=0x00`.

---

## 4. HDMI 2.1, YCbCr422, HDR10 EOTF & VRR Constants

Sources: `src/nvidia-modeset/interface/nvkms-api.h:1585-1589,1984-1992,2858-2870`, `nvkms-api-types.h:625-734`, `include/nvkms-types.h:1461-1463`.

| Category | Enum Values |
|---|---|
| Digital Signal | `LVDS=0`, `TMDS=1`, `DISPLAYPORT=2`, `HDMI_FRL=3` (`nvkms-api.h:2867-2870`) |
| Current Color Format | `RGB=0`, `YCbCr422=1`, `YCbCr444=2`, `YCbCr420=3` (`nvkms-api.h:2859-2862`) |
| Color Range | `FULL=0`, `LIMITED=1` (`nvkms-api.h:1985-1986`); input range: `DEFAULT=0, LIMITED=1, FULL=2` (`nvkms-api-types.h:630-634`) |
| Output Colorimetry | `DEFAULT=0`, `BT601=1`, `BT709=2`, `BT2100=3` (`nvkms-api-types.h:655-659`) |
| Output TF | `NONE=0`, `TRADITIONAL_GAMMA_SDR=1`, `PQ=2` (`nvkms-api-types.h:667-669`) |
| InfoFrame EOTF (CTA-861-G) | `SDR_GAMMA=0`, `HDR_GAMMA=1`, `ST2084=2`, `HLG=3` (`nvkms-api-types.h:677-680`) |
| HDR Static Metadata Type 1 | Primaries & white point: `u16` in `0.00002` units (`0xC350 = 1.0`); `maxDisplayMasteringLuminance`, `maxCLL`, `maxFALL`: `u16` in `1 cd/m2`; `minDisplayMasteringLuminance`: `u16` in `0.0001 cd/m2` (`nvkms-api-types.h:687-734`) |
| Display VRR Type | `NONE`, `GSYNC`, `ADAPTIVE_SYNC_DEFAULTLISTED`, `ADAPTIVE_SYNC_NON_DEFAULTLISTED`, `GSYNC_V2` (`nvkms-api.h:1585-1589`) |
| Requested VRR Type | `GAMING=0`, `MEDIA=1` (`nvkms-api.h:1990-1991`, `nvkms-types.h:1461-1463`) |

**Discrepancies vs `kernel/modeset-core/`:**
- `state.blood:15-23` color format (`RGB=0, YCBCR422=1, YCBCR444=2`), color range (`FULL=0, LIMITED=1`), and HDR EOTF (`SDR=0, ST2084=2`) **all match** `nvkms-api.h` / `nvkms-api-types.h`.
- `validators.blood:11` sets `DSC_MAX_BPP_X16 = 1024` (64.0 bpp); `nvt_dsc_pps.c:87` specifies `8.0..32.0 bpp` (`128..512`), and the PPS 10-bit wire field (`pps[4:5] & 0x3FF`) caps at `1023` (`63.9375 bpp`).
