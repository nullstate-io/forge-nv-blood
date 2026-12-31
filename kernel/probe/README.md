# `kernel/probe`

Stage 1 proof kernel module (`forge_nv_probe.ko`) combining the pure-Blood `kernel/core` object (`forge_nv_core.o_shipped`) with a 169-line C Linux misc-device shim (`forge_nv_probe_shim.c`).

## Layout

- `forge_nv_probe_shim.c` (169 lines): exposes `/dev/forge_nv_probe`, maps BAR0 read-only (`4096` B), allocates a coherent DMA buffer, and dispatches UAPI ioctls into Blood `core`.
- `forge_nv_probe_uapi.h`: shared ioctl definitions and `@repr(C)` result structs.
- `forge_nv_core.o_shipped`: Blood Ring-0 object built from `kernel/core` via `tools/blood-kbuild` (Blood `0.0.28`).
- `STAGE1-PROOF.json`: live RTX 5090 (`GB202`) proof snapshot.

## Live Stage 1 Proof (`STAGE1-PROOF.json`)

All checks passed (`all_passed: true`):
- `info`: `BOOT0=0x1b2000a1`, `BOOT42=0x1b2a1000`, `arch=0x1b`, `impl_id=0x2`, `is_gb202=1`, `bar1_size_mib=32768`.
- `state_step`: 7 transitions walked cleanly to final `fault_code=258`.
- `dma_ring`: 256 B ring, 19 sent / 19 received, 2 wrap events, matching TX/RX checksum `0x8034088a`.
- `slab64`: 64/64 alloc, exhaustion rejected, 2 freed, reuse OK, 0 leaks.
- `timeline`: initial 10 -> 25, regression rejected, signaled check OK.

## Static Verification

Run `./scripts/stage4-siege-audit.sh` to verify 0 FP/SIMD, 0 red-zone, 0 TLS, 0 GOTPCREL, 0 `__x86_indirect_thunk_*`, and `objtool` PASS on both `forge_nv_core.o_shipped` and `forge_nv_probe.ko`.
