# `kernel/nv-stubs`

Pure-Blood dead-ballast stub library (`forge_nv_dead_stubs.o_shipped`) replacing 34 unused NVIDIA `kernel-open` C files (`14,732` LOC) for a single-GPU RTX 5090 (`GB202`) x86_64 desktop workstation.

## Summary

- **Eliminated `kernel-open` C files:** 34 (14 SPDM, 2 NVLink, 3 NVSwitch, 15 Tegra/SoC/misc).
- **Blood stubs emitted:** 169 (`142` kernel undefs + `27` called by kept C files). Of those 169 stubs, 151 return an error, `false`, `NULL`, or `void` (no-op), and 18 return `0` for absent-hardware init hooks (`nvlink`, `nvswitch`, `platform`, `rsync`, `imex`) or `"not admin"`. (Stage 2B separately adds 94 stubs in the pruned RM build for non-GB202 firmware archives, CC/`libspdm`, and single-GPU `RmInitScalability`.)
- **Core files kept:** 27 desktop RTX 5090 NVIDIA C files under `kernel/nv/` (e.g., `nv.c`, `nv-pci.c`, `os-interface.c`).
- Full symbol table and provenance notes live in `STUBS-MANIFEST.md`.

## Files

- `dead_stubs.blood`: `@c_fn` stub definitions compiled via `tools/blood-kbuild` (Blood `0.0.28`) to `build/forge_nv_dead_stubs.o_shipped`.
- `stubs_tests.blood`: unit tests verifying stub return values.
- `gen_stubs.py`, `extract_signatures.py`, `classify_all_undefs.py`, `audit_ballast.py`, `verify_stubs.py`: offline manifest generation and verification helpers.
- `symbols.json` / `STUBS-MANIFEST.md`: machine- and human-readable symbol inventory.

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
../../tools/blood-kbuild/build/blood-kbuild \
  --target x86_64-unknown-linux-kernel \
  --trap-mode return . \
  -o build/forge_nv_dead_stubs.o_shipped
```
