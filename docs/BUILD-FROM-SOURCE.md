# Building the Core Objects From Source (Stage 2B, Zero `.o_binary` Refs)

Created by **Ian Miles** and **Antigravity**.

This repository fetches NVIDIA's open-source RM core (`src/nvidia`) and NVKMS core (`src/nvidia-modeset`) at build time from the pinned upstream `NVIDIA/open-gpu-kernel-modules` release tag (`620.70.10`), rather than using the precompiled `nv-kernel.o_binary` and `nv-modeset-kernel.o_binary` objects shipped in `nvidia-dkms-open`. Generated firmware bindata files, display shader binaries, and prebuilt `.o_binary` files are not checked into this repo.

The Linux kernel interface layer in `kernel/nv/` (27 files) and `kernel/drm/` (20 files) is NVIDIA's MIT / Dual MIT/GPL-2.0 `kernel-open` code, copied and modified alongside 3 original Forge bridge files and `kernel/modeset/forge_nv_modeset_shim.c` (see [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)).

## Prerequisites

- Linux x86_64 host with:
  - `git`, `make`, `gcc`, `g++`, `ld` (GNU binutils supporting `--force-group-allocation`), `objcopy`, `nm`, `readelf`
  - `clang-18` and kernel headers (`objtool`) for `tools/blood-kbuild`
  - `xz` (for compressing display shaders in `src/nvidia-modeset`)
  - `python3` (stdlib only, for `scripts/stage2b-symbol-diff.py` and `scripts/verify-symvers-crc.py`)
  - Blood `0.0.28` toolchain (`$HOME/.blood/toolchains/v0.0.28/blood` or `BLOOD_BIN`)
- Network access on first run to shallow-clone `NVIDIA/open-gpu-kernel-modules` at tag `620.70.10`.

Reference C toolchain tested: GCC 13.3.0 and GNU ld 2.42.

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

## 2. Build Unpruned Baseline or Pruned Single-GPU GB202 Objects

### Unpruned Upstream Baseline Build

Build both OS-agnostic relocatable objects directly from `OGKM_DIR` without invoking `kernel-open/`:

```bash
OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"

make -C "$OGKM_DIR/src/nvidia" -j"$(nproc)"
make -C "$OGKM_DIR/src/nvidia-modeset" -j"$(nproc)"
```

Outputs:

- `$OGKM_DIR/src/nvidia/_out/Linux_x86_64/nv-kernel.o`
- `$OGKM_DIR/src/nvidia-modeset/_out/Linux_x86_64/nv-modeset-kernel.o`

On a 32-core x86_64 host, the cold unpruned build takes roughly 7 seconds for `nv-kernel.o` (`1,121` C translation units, including `62` `libspdm` files) and roughly 2 seconds for `nv-modeset-kernel.o` (`185` C + `40` C++ translation units + `5` `.xz` shader blobs).

### Pruned Single-GPU GB202 Build (`scripts/build-nv-src2b.sh`, `scripts/build-modeset-src2b.sh`)

The Stage 2B build scripts compile `nv-kernel.o_shipped` and `nv-modeset-kernel.o_shipped` from `OGKM_DIR` while pruning non-GB202 sources and applying the weak observer hook patch (`ogkm-620-hooks.patch`):

- `scripts/build-nv-src2b.sh`: drops `207` files (`545,775` lines) from the RM build: `59` generated `g_bindata_*.c` firmware data files (`432,365` lines), `71` `nvswitch` files (`83,586` lines), `49` `libspdm` files (`23,667` lines), `26` zero-byte GC files (`5,751` lines), `1` `sli` file (`306` lines), and `1` `tegra` file (`100` lines). Keeps the 5 GB202 `g_bindata` files and shrinks `nv-kernel` `.text` from `14,301,710 B` to `6,582,290 B` (`-54%`).
- `scripts/build-modeset-src2b.sh`: prunes non-`gb20x` display shader archives (`turing`, `ampere`, `hopper`, `blackwell`, keeping `gb20x_shaders.xz` for `BLACKWELL_B` `0xCE97`) and unused multi-GPU/stereo paths. Note: `kernel/modeset-core` is no longer linked into `nvidia-modeset.ko` (unlinked post-audit).

### Notable Build Mechanics

- `src/nvidia/Makefile`:
  - Compiles freestanding kernel-model x86_64 code with `-ffunction-sections -fdata-sections -mcmodel=kernel -mno-red-zone -fno-stack-protector -fno-jump-tables -mindirect-branch=thunk-extern -mindirect-branch-register -fcf-protection=full`.
  - Links relocatably with `ld --gc-sections -T nv-kernel.ld -r @exports_link_command.txt`.
  - Runs `objcopy --localize-symbol=memset --localize-symbol=memcpy --remove-section=.note.gnu.property`.
- `src/nvidia-modeset/Makefile`:
  - Uses the same kernel-model flags plus `-mfunction-return=thunk-extern` (note: upstream line 128 sets `-fomit-frame-pointer`, producing ~1,804 `objtool` frame-pointer warnings inside `nv-modeset-kernel.o` during module linking; all Forge objects produce `0` `objtool` warnings).
  - Compresses each `src/shaders/g_<arch>_shaders` blob with `xz -ce -C none`, wraps it into a relocatable ELF object, and renames `.data` to `.rodata` via `objcopy`.

## 3. Source Layout Overview

### GSP and Firmware Bindata (`src/nvidia/`)

- `src/nvidia/src/kernel/gpu/gsp/`: core GSP boot, firmware loading, message queue, hang dump, and trace code (`kernel_gsp.c`, `kernel_gsp_booter.c`, `kernel_gsp_fwsec.c`, `message_queue_cpu.c`).
- `src/nvidia/src/kernel/gpu/gsp/arch/blackwell/`: GB202 HAL code (`kernel_gsp_gb202.c`).
- `src/nvidia/generated/g_bindata_*.c`: 64 generated firmware/certificate data files totaling `26,741,272` bytes of C source (`59` pruned in Stage 2B, `5` GB202 files kept).

### Display Core and Shaders (`src/nvidia-modeset/`)

- `src/nvidia-modeset/src/`: OS-agnostic NVKMS implementation (`nvkms-evo*.c`, `nvkms-modepool.c`, `nvkms-modeset.c`, `nvkms-hdmi.c`, `nvkms-vrr.c`, `nvkms-flip.c`, `nvkms-hw-flip.c`, `nvkms-rm.c`, `nvkms-headsurface*.c`).
- `src/nvidia-modeset/src/dp/`: C++ DisplayPort wrappers (`nvdp-*.cpp`).
- `src/nvidia-modeset/src/shaders/`: raw shader binaries (`86,796` bytes compressed across 5 architectures; `gb20x_shaders.xz` is `19,100` bytes).

## 4. Verify ABI Parity Against Stock or Baseline Builds

Use `scripts/stage2b-symbol-diff.py` to compare any two `nv-kernel.o` or `nv-modeset-kernel.o` builds and `scripts/verify-symvers-crc.py` to verify all 102 cross-module symbol CRCs against stock `620.70.10`.

```bash
OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"
STOCK_DIR="${STOCK_DIR:-/usr/src/nvidia-620.70.10}"

./scripts/stage2b-symbol-diff.py \
  --pair "nv:${STOCK_DIR}/nvidia/nv-kernel.o_binary:${OGKM_DIR}/src/nvidia/_out/Linux_x86_64/nv-kernel.o" \
  --pair "modeset:${STOCK_DIR}/nvidia-modeset/nv-modeset-kernel.o_binary:${OGKM_DIR}/src/nvidia-modeset/_out/Linux_x86_64/nv-modeset-kernel.o" \
  --strict \
  --json /tmp/stage2b-baseline-symdiff.json
```

Pass `--strict` to return exit code `2` if any boundary symbol imported by `kernel/nv/` or `kernel/modeset/` disappears or if any new unresolved external symbol appears. Note: `verify-clean-build.sh` checks that the pinned source tag builds and passes verification gates; it is not a bit-for-bit reproducible hash check.

### Unpruned Reference Results (Stock GCC 10.3.0 vs Source GCC 13.3.0)

- `nv-kernel.o`:
  - File bytes: `19,571,872` -> `19,646,504` (`+0.38%`), `.text`: `4,260,293` -> `4,235,861` (`-0.57%`), `.rodata`: `10,041,417` -> `10,042,525` (`+0.01%`)
  - Undefined symbols: `438` -> `438` (`0` diff); boundary imports (`kernel/nv/` <- core): `168` -> `168` (`0` missing, `0` added)
- `nv-modeset-kernel.o`:
  - File bytes: `2,148,168` -> `2,132,536` (`-0.73%`), `.text`: `983,046` -> `972,054` (`-1.12%`), `.rodata`: `288,662` -> `288,106` (`-0.19%`)
  - Undefined symbols: `74` -> `74` (`0` diff); boundary imports (`kernel/modeset/` <- core): `19` -> `19` (`0` missing, `0` added)

## 5. Blood Toolchain (`0.0.28`)

The repository builds and verifies on **Blood `0.0.28`** (`tools/blood-kbuild/` defaults to `$HOME/.blood/toolchains/v0.0.28/blood`, handles cross-shard `available_externally` inlining copies and forward declarations without relaxing Ring-0 TLS checks, validates C-bridge definitions for undefined `forge_nv_*` symbols, and enforces frame-size and FP/SIMD/red-zone gates).

Live `0.0.28` module image size across the 4 modules is `12,775,424 B` (`+57,344 B` vs the `0.0.26` benchmark build at `12,718,080 B`, `-38.4%` vs stock). All Stage 0 to Stage 4 benchmark tables retain their original `0.0.26` build provenance, and `0.0.26` remains installed side-by-side on Forge for rollback.
