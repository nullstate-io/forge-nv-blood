# Forge NV GSP-RPC Observer & Wire Helpers (`forge_nv_gsp_rpc`)

Original Blood Ring-0 observer and wire-helper module for NVIDIA Blackwell (`GB202`, RTX 5090 32 GiB), compiled via `tools/blood-kbuild` (Blood `0.0.28`) into `build/forge_gsp_rpc.o_shipped` and linked into `nvidia.ko`.

**Runtime role:** NVIDIA's source-built RM (`nv-kernel.o_shipped`) performs all actual GSP boot, WPR2 setup, and RPC transport. At runtime, `kernel/gsp-rpc` acts as a weak observer hooked into NVIDIA's `message_queue_cpu.c` and FSP boot path (`ogkm-620-hooks.patch`) via `kernel/nv/forge_gsp_rpc_bridge.c` to count TX/RX traffic, byte totals, NVDM message types, and FSP boot status. The standalone WPR2/boot/cmdq helpers are unit-tested Blood code and are not invoked on the live RM path.

Hardware offsets, signatures, and wire constants are cross-checked against `open-gpu-kernel-modules` `620.70.10`. See `hwref_620.md` for source citations and `forge_gsp_abi_check.h` for C11 compile-time ABI assertions.

## 1. Wire Protocol & Queue Geometry (`rpc_wire.blood`, `libos.blood`)

- **MCTP/NVDM framing:** `MCTP_MAGIC = 0x4D435450` (`"MCTP"`), seen marker `MCTP_MAGIC_SEEN = 0x5345454E` (`"SEEN"`), `MCTP_HEADER_VERSION_1 = 0x1`, message types `0x7E` (vendor PCI) and `0x7F` (vendor IANA), vendor IDs `0x10DE` (PCI) and `0x1647` (IANA). NVDM types cover `0x15` (`FSP_RESPONSE`), `0x16` (`CAPS_QUERY`), `0x20` (`CLOCK_BOOST`), `0x21` (`FSP_GSP_COMM`), `0x23` (`FSP_GSP_RM_METHOD_OF_COMMS`), `0x25` (`RM_RPC`), and `0x26` (`GMCAPI`).
- **RPC signature:** `NV_VGPU_MSG_SIGNATURE_VALID = 0x43505256` (`"VRPC"`).
- **No XOR checksum on wire:** `620.70.10` MSGQ v2.0 has no wire XOR checksum on `GSP_MSG_QUEUE_ELEMENT` frames; `gsp_rpc_checksum_hdr` is an internal unit-test helper only.
- **Default queue sizes:** `GSP_DEFAULT_CMDQ_SIZE = 0x40000` (256 KiB command queue), `GSP_DEFAULT_STATQ_SIZE = 0x80000` (512 KiB status queue), `GSP_QUEUE_ELEM_MIN_BYTES = 4096`.
- **LibOS3 descriptor:** `LibosMemoryRegionInitArg` is 32 bytes (`LIBOS_MEM_REGION_INIT_ARG_BYTES = 32`), `GSP_ARGUMENTS_MAGIC_VALUE = 0x20505347`, `LIBOS_MEMORY_REGION_INIT_ARGUMENTS_MAX = 4096`, `LIBOS_MEMORY_REGION_RADIX_PAGE_SIZE = 4096`.

## 2. FSP Boot & WPR2 Layout (`gsp_boot.blood`, `wpr2.blood`)

- **Device identification:** `PMC_BOOT_0 = 0x00000000`, `PMC_BOOT_42 = 0x00000A00`, `GSP_GB202_ARCH_IMPL = 0x1B2`.
- **FSP boot completion:** `GSP_REG_THERM_I2CS_SCRATCH = 0x00AD00BC` equals `0x000000FF` on success. Diagnostic scratch registers: `PFSP_SCRATCH_G2_{0..3}` (`0x008F0320`, `0x008F0324`, `0x008F0328`, `0x008F032C`) and `PFSP_SCRATCH_G3_1` (`0x008F0334`).
- **WPR2 bounds:** `GSP_REG_WPR2_ADDR_LO = 0x0088A824`, `GSP_REG_WPR2_ADDR_HI = 0x0088A828`.

## 3. Exported Ring-0 C ABI & `/proc/driver/forge-nv/gsp_rpc`

`build/forge_gsp_rpc.o_shipped` exports 10 `signal_safe: true` symbols:

- Telemetry hooks called by `forge_gsp_rpc_bridge.c`: `forge_gsp_rpc_record_tx`, `forge_gsp_rpc_record_rx`, `forge_gsp_rpc_check_fsp_status`, `forge_gsp_rpc_snapshot_stats`
- Standalone / unit-tested helpers (not invoked on the live RM path): `forge_nv_gsp_wpr2_compute`, `forge_nv_gsp_checksum`, `forge_nv_gsp_boot_step`, `forge_nv_gsp_cmdq_push_hdr`, `forge_gsp_rpc_validate_mctp`, `forge_gsp_rpc_verify_wpr2_meta`

Following the 2027-01-01 code audit (M-2), `kernel/nv/forge_gsp_rpc_bridge.c` publishes only fields the hooks can actually observe in `/proc/driver/forge-nv/gsp_rpc` (`12` fields):

- `fsp_boot_ok`
- `tx_cmds`, `rx_msgs`, `bad_mctp`
- `last_tx_nvdm_type`, `last_rx_nvdm_type`
- `bytes_tx`, `bytes_rx`
- `fsp_scratch0`, `fsp_scratch1`, `fsp_scratch2`, `fsp_scratch3`

Previously published fields `wpr2_verified`, `bad_csum`, `init_done_seen`, and `gsp_state_tag` were removed because the hooks cannot compute them (the WPR meta hook runs before the booter sets `verified`, MSGQ v2.0 has no wire checksum, and the TX/RX hooks observe the NVDM type rather than the RPC function ID).

## 4. Verification

```sh
blood --db /tmp/blood-gsp-rpc.db check --offline .
blood --db /tmp/blood-gsp-rpc.db lint .
blood --db /tmp/blood-gsp-rpc.db test --offline .
```

Build and verify the Ring-0 object from the repository root:

```sh
tools/blood-kbuild/build/blood-kbuild \
    --target x86_64-unknown-linux-kernel \
    --trap-mode return \
    kernel/gsp-rpc \
    -o kernel/gsp-rpc/build/forge_gsp_rpc.o_shipped
```
