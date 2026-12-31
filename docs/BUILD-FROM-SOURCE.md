# Building the Core Objects From Source (Stage 2B, Zero `.o_binary`)

This repository does not vendor NVIDIA source files, generated firmware bindata C files, shader binaries, or prebuilt `.o_binary` objects. Instead, Stage 2B reproduces `nv-kernel.o` and `nv-modeset-kernel.o` directly from the pinned upstream `NVIDIA/open-gpu-kernel-modules` release tag (`620.70.10`).

## Prerequisites

- Linux x86_64 host with:
  - `git`, `make`, `gcc`, `g++`, `ld` (GNU binutils, supporting `--force-group-allocation`), `objcopy`, `nm`, `readelf`
  - `xz` (for compressing display shaders in `src/nvidia-modeset`)
  - `python3` (stdlib only, for `scripts/stage2b-symbol-diff.py`)
- Network access on first run to shallow-clone `NVIDIA/open-gpu-kernel-modules` at tag `620.70.10`.

Reference toolchain tested: GCC 13.3.0 and GNU ld 2.42.

## 1. Fetch Upstream OGKM 620.70.10

Run the idempotent fetch script from the repository root:

```bash
./scripts/fetch-ogkm-620.sh
```

Defaults and overrides:

- `OGKM_DIR` (default: `/tmp/ogkm-620.70.10`): destination checkout directory.
- `OGKM_REPO` (default: `https://github.com/NVIDIA/open-gpu-kernel-modules.git`): upstream mirror override.
- Pinned tag: `620.70.10`
  - Tag object SHA: `26397b6fa3b497d201c18d67a30975f751bb7f68`
  - Peeled commit SHA (`HEAD`): `794d19b17afe4a1fedd59e5ef358ffb2dec826bf`

If `OGKM_DIR` already exists, the script verifies `HEAD` and the tag ref before returning success, and refuses to overwrite a mismatched checkout.

## 2. Build `nv-kernel.o` and `nv-modeset-kernel.o`

Build both OS-agnostic relocatable objects directly without invoking `kernel-open/`:

```bash
OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"

make -C "$OGKM_DIR/src/nvidia" -j"$(nproc)"
make -C "$OGKM_DIR/src/nvidia-modeset" -j"$(nproc)"
```

Add `NV_VERBOSE=1` to inspect exact compiler, `xz`, `ld`, and `objcopy` invocations.

Outputs:

- `$OGKM_DIR/src/nvidia/_out/Linux_x86_64/nv-kernel.o`
- `$OGKM_DIR/src/nvidia-modeset/_out/Linux_x86_64/nv-modeset-kernel.o`

On a 32-core x86_64 host, the cold baseline build completes in roughly 7 seconds for `nv-kernel.o` (1,121 C translation units, including 62 `libspdm` files) and roughly 2 seconds for `nv-modeset-kernel.o` (185 C + 40 C++ translation units + 5 `.xz` shader blobs).

### Notable Build Mechanics

- `src/nvidia/Makefile`:
  - Compiles freestanding kernel-model x86_64 code with `-ffunction-sections -fdata-sections -mcmodel=kernel -mno-red-zone -fno-stack-protector -fno-jump-tables -mindirect-branch=thunk-extern -mindirect-branch-register -fcf-protection=full`.
  - Links relocatably with `ld --gc-sections -T nv-kernel.ld -r @exports_link_command.txt`.
  - Runs `objcopy --localize-symbol=memset --localize-symbol=memcpy --remove-section=.note.gnu.property` so local memory helpers do not collide with kernel symbols.
- `src/nvidia-modeset/Makefile`:
  - Uses the same kernel-model flags plus `-mfunction-return=thunk-extern` (producing a `__x86_return_thunk` reference satisfied by the Linux kernel).
  - Compresses each `src/shaders/g_<arch>_shaders` blob with `xz -ce -C none`, wraps it into a relocatable ELF object, and renames `.data` to read-only `.rodata` via `objcopy`.
  - Links relocatably with `ld -T nvkms.ld --gc-sections --force-group-allocation @exports_link_command.txt -r`.

## 3. Source Layout Overview

### GSP and Firmware Bindata (`src/nvidia/`)

- `src/nvidia/src/kernel/gpu/gsp/`: core GSP boot, firmware loading, message queue, hang dump, and trace code (`kernel_gsp.c`, `kernel_gsp_booter.c`, `kernel_gsp_fwsec.c`, `message_queue_cpu.c`, `kernel_gsp_hang_debug_dump.c`, `kernel_gsp_trace_rats.c`).
- `src/nvidia/src/kernel/gpu/gsp/arch/`: per-generation subdirectories (`turing`, `ampere`, `hopper`, `ada`, `blackwell`, `rubin`). GB202 HAL code lives in `arch/blackwell/kernel_gsp_gb202.c` and `arch/blackwell/g_kernel_gsp_hang_debug_dump_gb202.c`.
- `src/nvidia/generated/g_bindata_*.c`: 64 generated firmware/certificate source files totaling 26,741,272 bytes of C source (compiled mostly into `.rodata`). Only 7 files (6,051,828 bytes of source) carry the `GB202` suffix.

### Display Core and Shaders (`src/nvidia-modeset/`)

- `src/nvidia-modeset/src/`: OS-agnostic NVKMS implementation covering EVO display pipelines (`nvkms-evo*.c`), mode validation (`nvkms-modepool.c`, `nvkms-modeset.c`), HDMI/VRR/flip/cursor (`nvkms-hdmi.c`, `nvkms-vrr.c`, `nvkms-flip.c`, `nvkms-hw-flip.c`, `nvkms-cursor*.c`), RM glue (`nvkms-rm.c`, `nvkms-rmapi-dgpu.c`), and headsurface 3D (`nvkms-headsurface*.c`).
- `src/nvidia-modeset/src/dp/`: C++ DisplayPort library wrappers (`nvdp-*.cpp`).
- `src/nvidia-modeset/src/shaders/`: raw shader binaries (`g_<arch>_shaders`), per-arch metadata headers (`g_<arch>_shader_info.h`), `g_nvidia-headsurface-shader-info.h`, and `g_shader_names.h` for `turing`, `ampere`, `hopper`, `blackwell`, and `gb20x`. Compressed `.xz` totals 86,796 bytes across all five architectures, of which `gb20x_shaders.xz` is 19,100 bytes.

## 4. Verify ABI Parity Against Stock or Baseline Builds

Use `scripts/stage2b-symbol-diff.py` (stdlib Python 3) to compare any two `nv-kernel.o` or `nv-modeset-kernel.o` builds (stock `.o_binary` vs baseline source-built vs pruned source-built). The script reports file size, ELF section sizes (`.text`, `.rodata`, `.data`, `.bss`), defined/undefined symbol counts, and exact boundary deltas against `kernel/nv/` and `kernel/modeset/` object files.

```bash
OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"
STOCK_DIR="${STOCK_DIR:-/usr/src/nvidia-620.70.10}"

./scripts/stage2b-symbol-diff.py \
  --pair "nv:${STOCK_DIR}/nvidia/nv-kernel.o_binary:${OGKM_DIR}/src/nvidia/_out/Linux_x86_64/nv-kernel.o" \
  --pair "modeset:${STOCK_DIR}/nvidia-modeset/nv-modeset-kernel.o_binary:${OGKM_DIR}/src/nvidia-modeset/_out/Linux_x86_64/nv-modeset-kernel.o" \
  --strict \
  --json /tmp/stage2b-baseline-symdiff.json
```

Pass `--strict` to return exit code `2` if any boundary symbol imported by `kernel/nv/` or `kernel/modeset/` disappears or if any new unresolved external symbol appears.

### Baseline Reference Results (Stock GCC 10.3.0 vs Source GCC 13.3.0)

- `nv-kernel.o`:
  - File bytes: 19,571,872 -> 19,646,504 (`+74,632`, `+0.38%`)
  - `.text`: 4,260,293 -> 4,235,861 (`-24,432`, `-0.57%`)
  - `.rodata`: 10,041,417 -> 10,042,525 (`+1,108`, `+0.01%`)
  - `.data`: 68,350 -> 68,350 (`+0`)
  - `.bss`: 37,328 -> 37,328 (`+0`)
  - Defined globals: 11,691 -> 11,712 (`+23` / `-2`, compiler inlining differences only)
  - Undefined symbols: 438 -> 438 (`0` diff; 425 satisfied by `kernel/nv/`, 13 kernel `__x86_indirect_thunk_*`)
  - Boundary imports (`kernel/nv/` <- core): 168 -> 168 (`0` missing, `0` added)
- `nv-modeset-kernel.o`:
  - File bytes: 2,148,168 -> 2,132,536 (`-15,632`, `-0.73%`)
  - `.text`: 983,046 -> 972,054 (`-10,992`, `-1.12%`)
  - `.rodata`: 288,662 -> 288,106 (`-556`, `-0.19%`)
  - `.data`: 11,136 -> 11,136 (`+0`)
  - `.bss`: 4,965 -> 4,965 (`+0`)
  - Defined globals: 2,560 -> 2,568 (`+10` / `-2`)
  - Undefined symbols: 74 -> 74 (`0` diff; 59 satisfied by `kernel/modeset/`, 14 kernel thunks + `memcpy`)
  - Boundary imports (`kernel/modeset/` <- core): 19 -> 19 (`0` missing, `0` added)

## 5. Pruning Opportunities for Single-GPU GB202 Builds

- Narrow `exports_link_command.txt` to only the live symbols imported by `kernel/nv/` (168) and `kernel/modeset/` (19) so `--gc-sections` drops unreachable code paths.
- Exclude non-GB202 `src/nvidia/generated/g_bindata_*.c` archives (57 of 64 files, ~20.7 MB of source).
- Exclude non-`gb20x` display shader `.xz` blobs in `src/nvidia-modeset/Makefile` (67,696 bytes compressed across `turing`, `ampere`, `hopper`, and `blackwell`).
- Re-run `scripts/stage2b-symbol-diff.py --strict` after every pruning change to prove boundary parity before linking kernel modules.

## Blood Toolchain (`0.0.28`)

The repository builds, verifies (`verify-clean-build.sh` 39/39, `verify-symvers-crc.py` 102/102, `stage4-siege-audit.sh` 16/16 ELF and 9/9 live/tracked gates), and runs live on Blood `0.0.28` (`tools/blood-kbuild` handles cross-shard `available_externally` inlining copies and forward declarations without relaxing Ring-0 TLS checks). The `0.0.26` toolchain stays installed side-by-side for rollback, and all Stage 0 to Stage 4 benchmark tables retain their original `0.0.26` provenance.
