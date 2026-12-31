# blood-kbuild

`blood-kbuild` compiles freestanding Ring-0 Blood packages into Linux kernel object files (`.o` / `.o_shipped`) without modifying the Blood compiler toolchain.

## Why It Exists

Blood `0.0.26` targets userspace Linux (`x86_64-unknown-linux-gnu`) and rejects freestanding kernel triples directly. Static libraries emitted with `--emit staticlib` include the Blood runtime, TLS relocations, `setjmp` recovery buffers, and SIMD instructions that are illegal in Ring-0 kernel context.

Instead, `blood-kbuild` invokes `blood build --emit ir`, selects only user code shards and referenced constants, lowers them to kernel-safe LLVM IR, compiles with `clang-18`, and runs a fail-closed `objtool` and ELF verification gate.

## Usage

```sh
blood-kbuild --target x86_64-unknown-linux-kernel <pkg_dir> -o <out.o> [--keep-ir <dir>]
```

Flags:

- `--target <triple>`: must be `x86_64-unknown-linux-kernel`.
- `-o <out.o>`: destination object path (commonly `*.o_shipped` for kbuild).
- `--keep-ir <dir>`: keep raw and lowered LLVM IR for inspection.
- `-h`, `--help`: print usage and exit.

Environment overrides:

- `BLOOD_BIN`: path to the `blood` `0.0.26` compiler binary.
- `CLANG_BIN`: path to `clang-18`.
- `OBJTOOL_BIN`: path to Linux kernel `objtool` (auto-detected from `/usr/src/linux-headers-$(uname -r)/tools/objtool/objtool` when unset).
- `OBJDUMP_BIN`, `READELF_BIN`, `NM_BIN`: binutils overrides.

## Pipeline

1. **Manifest filtering (`lower.blood`):** Reads `MANIFEST.txt` from `blood build --emit ir` and selects only user shards (`*-shard_*.ll`, excluding `shard_std_`) and constant shards (`*const_shard_*.ll`). Runtime, entry, and glue shards are skipped.
2. **Dead runtime stripping:** Drops unused `declare` and external global entries for libc, Blood runtime/arena/export hooks, thread-local intrinsics, and blame metadata (`@.fn_*`, `@.site_*`). Drops the package `.main$` entry function.
3. **`nonlazybind` removal:** Strips `nonlazybind` from all `declare` and `define` lines and rejects any surviving occurrence. Without this step, LLVM emits `R_X86_64_REX_GOTPCRELX` (Linux relocation type `42`) and `__x86_indirect_thunk_*` retpoline calls for external kernel helpers.
4. **Helper localization and multi-shard deduplication:** Rewrites `@blood$std.*` helper definitions from `hidden`, `dso_local`, `linkonce_odr`, or `weak` linkage to `define internal` so multiple `.o_shipped` objects can link into the same `.ko` without duplicate symbol errors. Deduplicates identical internal helpers across shards and fails closed on conflicting `!N` metadata definitions.
5. **Trap lowering:** Rewrites Blood runtime trap calls (`@__blood_trap_*`) into direct calls to `@forge_nv_kernel_trap(i32 <code>)` followed by `call void @llvm.trap() #2` (`ud2`), stripping any `tail` or `musttail` prefix. Only referenced `@qconst_val_*` constants are kept (transitively resolved).
6. **Kernel codegen attributes:** Replaces module flags and attribute groups with kernel-safe settings: `fn_ret_thunk_extern`, `noimplicitfloat`, `noredzone`, `frame-pointer=all`, `no-jump-tables=true`, `patchable-function-prefix=16`, retpoline and SLS hardening, and `-mmx,-sse,-sse2,-sse3,-sse4.1,-sse4.2,-avx,-avx2,+soft-float`. Alignment on function definitions is normalized to 16 bytes.
7. **Object compilation:** Compiles `lowered.ll` with:
   `clang-18 -x ir lowered.ll -c -O2 --target=x86_64-unknown-linux-gnu -mcmodel=kernel -mllvm -enable-shrink-wrap=false -Wno-override-module -o <out.o>`
   Disabling shrink-wrapping (`-enable-shrink-wrap=false`) keeps frame-pointer prologues and epilogues compliant with Linux `objtool --stackval` validation.
8. **Fail-closed verification gate (`verify.blood`):**
   - `objtool --hacks=jump_label --hacks=noinstr --hacks=skylake --prefix=16 --retpoline --rethunk --sls --stackval --static-call --uaccess --link --module` must exit `0` with zero stdout/stderr warnings (run on a temporary copy so the output object stays untouched).
   - `objdump -d`: zero FP/SIMD registers or instructions (`%xmm`, `%ymm`, `%zmm`, `%mm0..7`, `%st(`, `movss`/`movsd`/`movaps`/`pxor`/`fxsave`/`xsave`/`emms`/`fadd`/etc.) and zero negative-offset `%rsp` red-zone accesses (including indexed `(%rsp,...)` forms).
   - `readelf -r`: zero TLS relocations, zero `GOTPCREL`/`REX_GOTP` relocations, zero `__tls_get_addr`, and zero numeric relocation type `42`.
   - `nm -u`: undefined symbols restricted to `__x86_return_thunk`, `forge_nv_*`, `memcpy`, `memset`, and `memmove`. Any `__x86_indirect_thunk_*` reference fails closed.

## Tests

```sh
cd tools/blood-kbuild
blood check --offline
blood lint
blood test --offline
```
