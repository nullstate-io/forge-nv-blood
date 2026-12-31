# blood-kbuild

`blood-kbuild` compiles freestanding Ring-0 Blood packages into Linux kernel object files (`.o` / `.o_shipped`) without modifying the Blood compiler toolchain. Defaults to **Blood `0.0.28`** (`$HOME/.blood/toolchains/v0.0.28/blood`, no hard-coded home path).

## Why It Exists

Blood `0.0.28` targets userspace Linux (`x86_64-unknown-linux-gnu`) and rejects freestanding kernel triples directly. Static libraries emitted with `--emit staticlib` include the Blood runtime, TLS relocations, `setjmp` recovery buffers, and SIMD instructions that are illegal in Ring-0 kernel context.

Instead, `blood-kbuild` invokes `blood build --emit ir`, selects only user code shards and referenced constants, lowers them to kernel-safe LLVM IR, compiles with `clang-18`, and runs a fail-closed `objtool` and ELF verification gate.

## Usage

```sh
blood-kbuild --target x86_64-unknown-linux-kernel <pkg_dir> -o <out.o> \
  [--keep-ir <dir>] [--trap-mode ud2|return] [--allow-undef <sym>]...
```

Flags:

- `--target <triple>`: must be `x86_64-unknown-linux-kernel`.
- `-o <out.o>`: destination object path (commonly `*.o_shipped` for kbuild).
- `--keep-ir <dir>`: keep raw and lowered LLVM IR for inspection.
- `--trap-mode <mode>`: `ud2` (default: calls `forge_nv_kernel_trap()` then `llvm.trap`/`ud2`) or `return` (calls `forge_nv_kernel_trap()` then returns zero from the trapping function; used for `nvidia.ko` with `WARN_ONCE` + `pr_err_ratelimited` so traps do not emit `ud2`).
- `--allow-undef <sym>`: explicitly allow one extra undefined `forge_nv_*` symbol (repeatable).
- `-h`, `--help`: print usage and exit.

Environment overrides:

- `BLOOD_BIN`: path to the `blood` compiler binary (default: `$HOME/.blood/toolchains/v0.0.28/blood`).
- `CLANG_BIN`: path to `clang-18`.
- `OBJTOOL_BIN`: path to Linux kernel `objtool` (auto-detected from `/usr/src/linux-headers-$(uname -r)/tools/objtool/objtool` when unset).
- `OBJDUMP_BIN`, `READELF_BIN`, `NM_BIN`: binutils overrides.
- `FORGE_NV_REPO`: override repo root discovery for C-bridge symbol verification.

## Pipeline

1. **Manifest filtering (`lower.blood`):** Reads `MANIFEST.txt` from `blood build --emit ir` and selects only user shards (`*-shard_*.ll`, excluding `shard_std_`) and constant shards (`*const_shard_*.ll`). Handles Blood `0.0.28` cross-shard `available_externally` inlining copies and forward declarations without relaxing TLS checks.
2. **Dead runtime stripping:** Drops unused `declare` and external global entries for libc, Blood runtime/arena/export hooks, thread-local intrinsics, and blame metadata (`@.fn_*`, `@.site_*`). Drops the package `.main$` entry function.
3. **`nonlazybind` removal:** Strips `nonlazybind` from all `declare` and `define` lines and rejects any surviving occurrence so LLVM does not emit `R_X86_64_REX_GOTPCRELX` (Linux relocation `42`) or `__x86_indirect_thunk_*` retpoline calls for external helpers.
4. **Helper localization and multi-shard deduplication:** Rewrites `@blood$std.*` helper definitions to `define internal` so multiple `.o_shipped` objects link into one `.ko` without duplicate symbols. Deduplicates identical internal helpers across shards and fails closed on conflicting `!N` metadata definitions.
5. **Trap lowering:** Rewrites Blood runtime trap calls (`@__blood_trap_*`) into direct calls to `@forge_nv_kernel_trap(i32 <code>)` followed by `call void @llvm.trap() #2` (`--trap-mode ud2`) or a zero return (`--trap-mode return`). Only transitively referenced `@qconst_val_*` constants are kept.
6. **Kernel codegen attributes:** Checks that only attribute groups `#0..#2` are referenced (failing closed otherwise), rewrites function-level attributes after the parameter list (preserving parameter attributes such as `ptr align 64 %p`), and applies `fn_ret_thunk_extern`, `noimplicitfloat`, `noredzone`, `frame-pointer=all`, `no-jump-tables=true`, `patchable-function-prefix=16`, retpoline and SLS hardening, and `-mmx,-sse,-sse2,-sse3,-sse4.1,-sse4.2,-avx,-avx2,+soft-float`.
7. **Object compilation:** Compiles `lowered.ll` with:
   `clang-18 -x ir lowered.ll -c -O2 --target=x86_64-unknown-linux-gnu -mcmodel=kernel -mllvm -enable-shrink-wrap=false -Wno-override-module -o <out.o>`
8. **Fail-closed verification gate (`verify.blood`, hardened post-audit L-4):**
   - `objtool --hacks=jump_label --hacks=noinstr --hacks=skylake --prefix=16 --retpoline --rethunk --sls --stackval --static-call --uaccess --link --module` must exit `0` with zero warnings.
   - `objdump -d` per-function walk: zero FP/x87/MMX/SSE/AVX/AVX-512/AMX mnemonics or registers, zero red-zone accesses below `%rsp` or below the allocated `%rbp` frame, zero dynamic stack adjustments, and frame sizes within Linux `CONFIG_FRAME_WARN`.
   - Section check (`readelf -S`): rejects `.init_array` / global constructor sections.
   - `readelf -r`: zero TLS relocations, zero `GOTPCREL`/`REX_GOTP` relocations, zero `__tls_get_addr`, and zero relocation type `42`.
   - `nm -u`: undefined symbols restricted to `__x86_return_thunk`, `memcpy`, `memset`, `memmove`, and `forge_nv_*` symbols explicitly listed in `bridge_files_for()` and verified to have non-static C definitions in their C bridge files (`c_defines_symbol`). Any `__x86_indirect_thunk_*` reference fails closed.

## Tests

```sh
cd tools/blood-kbuild
blood check --offline
blood lint
blood test --offline
```
