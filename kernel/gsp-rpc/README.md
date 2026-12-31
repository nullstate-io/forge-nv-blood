# Forge NV GSP-RPC Subsystem (`forge_nv_gsp_rpc`)

Clean-room Blood Ring-0 subsystem for NVIDIA Blackwell (`GB202`, RTX 5090 32 GiB) GSP firmware boot verification, WPR2 layout calculation, LibOS3 memory descriptors, and MCTP/NVDM/VRPC message framing telemetry. All entry points are zero-heap, non-failing, signal-safe `@c_fn` exports compiled via `tools/blood-kbuild` into `build/forge_gsp_rpc.o_shipped` (6,320 bytes).

Hardware offsets, signatures, and wire constants are cross-checked against `open-gpu-kernel-modules` `620.70.10`. See `hwref_620.md` for detailed source citations and `forge_gsp_abi_check.h` for C11 compile-time ABI assertions.

## 1. Wire Protocol & Queue Geometry (`rpc_wire.blood`, `libos.blood`)

- **MCTP/NVDM framing**: `MCTP_MAGIC = 0x4D435450` (`"MCTP"`), seen marker `MCTP_MAGIC_SEEN = 0x5345454E` (`"SEEN"`), `MCTP_HEADER_VERSION_1 = 0x1`, message types `0x7E` (vendor PCI) and `0x7F` (vendor IANA), vendor IDs `0x10DE` (PCI) and `0x1647` (IANA). NVDM types cover `0x15` (`FSP_RESPONSE`), `0x16` (`CAPS_QUERY`), `0x20` (`CLOCK_BOOST`), `0x21` (`FSP_GSP_COMM`), `0x23` (`FSP_GSP_RM_METHOD_OF_COMMS`), `0x25` (`RM_RPC`), and `0x26` (`GMCAPI`).
- **RPC signature**: `NV_VGPU_MSG_SIGNATURE_VALID = 0x43505256` (`"VRPC"`).
- **No XOR checksum on wire**: `620.70.10` does not use an XOR checksum on plaintext `GSP_MSG_QUEUE_ELEMENT` frames; wire integrity relies on MCTP/NVDM framing (plus optional AEAD tag). `gsp_rpc_checksum_hdr` is retained only as an internal deterministic ring test helper (`forge_nv_gsp_checksum`).
- **Default queue sizes**: `GSP_DEFAULT_CMDQ_SIZE = 0x40000` (256 KiB command queue), `GSP_DEFAULT_STATQ_SIZE = 0x80000` (512 KiB status/message queue), `GSP_QUEUE_ELEM_MIN_BYTES = 4096`.
- **LibOS3 descriptor**: `LibosMemoryRegionInitArg` is 32 bytes (`LIBOS_MEM_REGION_INIT_ARG_BYTES = 32`), `GSP_ARGUMENTS_MAGIC_VALUE = 0x20505347`, `LIBOS_MEMORY_REGION_INIT_ARGUMENTS_MAX = 4096`, `LIBOS_MEMORY_REGION_RADIX_PAGE_SIZE = 4096`.

## 2. FSP Boot & WPR2 Layout (`gsp_boot.blood`, `wpr2.blood`)

- **Device identification**: `PMC_BOOT_0 = 0x00000000`, `PMC_BOOT_42 = 0x00000A00`, `GSP_GB202_ARCH_IMPL = 0x1B2`.
- **FSP boot completion**: `GSP_REG_THERM_I2CS_SCRATCH = 0x00AD00BC` equals `0x000000FF` on success (`0x00000000` on failure, timeout `5,000,000 us`). Diagnostic scratch registers: `PFSP_SCRATCH_G2_{0..3}` (`0x008F0320`, `0x008F0324`, `0x008F0328`, `0x008F032C`) and `PFSP_SCRATCH_G3_1` (`0x008F0334`).
- **WPR2 bounds**: `GSP_REG_WPR2_ADDR_LO = 0x0088A824`, `GSP_REG_WPR2_ADDR_HI = 0x0088A828`. `wpr2.blood` validates non-zero region sizes, minimum framebuffer size, overflow checks, alignment, and non-overlap for the `32,607 MiB` `GB202` pool.
- **Falcon/RISC-V control**: `FALCON_MAILBOX0 = 0x00110040`, `FALCON_MAILBOX1 = 0x00110044`, `FALCON_ENGINE = 0x001103C0`, `FALCON_CPUCTL = 0x00110100`, `RISCV_CPUCTL_OFF = 0x00000388`, `CPUCTL_STARTCPU = 0x2`.

## 3. Exported Ring-0 C ABI & `/proc/driver/forge-nv/gsp_rpc`

`build/forge_gsp_rpc.o_shipped` exports 10 `signal_safe: true` symbols:

- Boot / WPR2 / wire helpers: `forge_nv_gsp_wpr2_compute`, `forge_nv_gsp_checksum`, `forge_nv_gsp_boot_step`, `forge_nv_gsp_cmdq_push_hdr`
- Telemetry and validation: `forge_gsp_rpc_record_tx`, `forge_gsp_rpc_record_rx`, `forge_gsp_rpc_validate_mctp`, `forge_gsp_rpc_check_fsp_status`, `forge_gsp_rpc_verify_wpr2_meta`, `forge_gsp_rpc_snapshot_stats`

The companion shim in `kernel/nv/forge_gsp_rpc_bridge.c` exposes `/proc/driver/forge-nv/gsp_rpc` with 16 fields:

- `fsp_boot_ok`, `wpr2_verified`, `init_done_seen`, `gsp_state_tag`
- `tx_cmds`, `rx_msgs`, `bad_mctp`, `bad_csum`
- `last_tx_fn`, `last_rx_fn`, `bytes_tx`, `bytes_rx`
- `fsp_scratch0`, `fsp_scratch1`, `fsp_scratch2`, `fsp_scratch3`

## 4. Verification

Run from `kernel/gsp-rpc` with a package-local Blood database:

```sh
blood --db /tmp/blood-gsp-rpc.db check --offline .
blood --db /tmp/blood-gsp-rpc.db lint .
blood --db /tmp/blood-gsp-rpc.db test --offline .
```

Build and verify the Ring-0 object from the repository root:

```sh
tools/blood-kbuild/build/blood-kbuild \
    --target x86_64-unknown-linux-kernel \
    kernel/gsp-rpc \
    -o kernel/gsp-rpc/build/forge_gsp_rpc.o_shipped
```

Validate C11 ABI struct sizes and offsets:

```sh
gcc -std=c11 -Wall -Wextra -Werror -x c -fsyntax-only - <<< '#include "kernel/gsp-rpc/forge_gsp_abi_check.h"'
clang-18 -std=c11 -Wall -Wextra -Werror -x c -fsyntax-only - <<< '#include "kernel/nv/forge_gsp_rpc_bridge.h"'
```
