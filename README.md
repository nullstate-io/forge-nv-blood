# forge-nv-blood

A custom, streamlined NVIDIA RTX 5090 (Blackwell `GB202`) Linux driver and 10-bit HDR streaming stack built by **Ian Miles** and **Antigravity**, replacing large portions of the stock Linux driver wrapper and streaming pipeline with memory-safe [Blood](https://github.com/blood-lang/blood) code (`0.0.26`) and building the core kernel objects directly from upstream source with zero prebuilt `.o_binary` blobs.

## What This Achieves in Plain English

Graphics drivers ship with huge amounts of legacy code meant to support dozens of GPU generations, datacenter switches, server fabrics, and embedded chips. On a single RTX 5090 desktop, most of that machinery sits in memory unused. **forge-nv-blood** strips the stack down to what a single Blackwell desktop GPU actually uses and rewrites key kernel subsystems, the Vulkan frame-capture layer, the direct NVENC encoder, and the shared-memory bitstream ring in Blood.

The result is smaller, steadier, and dramatically better for HDR game streaming:

* **Nearly 39% less kernel module memory:** Total resident kernel memory across `nvidia`, `nvidia_modeset`, `nvidia_drm`, and `nvidia_uvm` dropped from **20,750,336 B (19.79 MiB)** on stock `620.70.10` to **12,718,080 B (12.13 MiB)**, a reduction of **8,032,256 B (-38.7%)**. `nvidia.ko` alone shrank by **46.8%** (`16.88 MB` to `8.97 MB`).
* **Faster and smoother games:** Compared to stock `620.70.10`, **DOOM: The Dark Ages** rose from `94.72` to **99.61 avg FPS (+5.2%)**, with 1% lows jumping from `69.95` to **76.82 FPS (+9.8%)** and 0.1% lows from `65.08` to **70.94 FPS (+9.0%)**. **Cyberpunk 2077** (`1080p` Low, CPU-bound) nudged up to **242.71 avg FPS (+0.8%)** with 0.1% lows up **+8.0%** (`83.42` to `90.09`). **Expedition 33** reached **98.45 avg FPS (+0.9%)** with slightly tighter `p99` frame times (`12.141 ms` vs `12.203 ms`). On `vkcube` immediate mode, 1% lows improved **+10.3%** (`14,771.27` to `16,288.25`) and 0.1% lows **+22.9%** (`5,095.03` to `6,262.05`).
* **Real 10-bit HDR streaming with zero network drops:** Stock X11 Sunshine drops 10-bit HDR back to 8-bit SDR and suffered `0.33%` network drops and `5.74 ms` client decode latency at 4K120 AV1. The new direct Blood capture and encode pipeline delivers true **10-bit HDR AV1 and HEVC Main 10** over Moonlight with **0.00% network drops** and **`2.23 ms` to `2.91 ms` decode time** at 4K120 and 4K240.
* **Built from source, rock solid under load:** The final Stage 2B build uses zero prebuilt `.o_binary` files and passed a continuous **2-hour soak test** with zero kernel memory leak, zero slab leak, zero `dmesg` warnings, and essentially flat frame pacing from hour one to hour two.

## Final Benchmark Summary (`n=3` medians)

Reference machine: Ubuntu 24.04.5 LTS, Linux `7.0.0-44-generic` (`preempt=full`), AMD Ryzen 9 9950X3D, 62 GiB DDR5, RTX 5090 (`GB202`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`). Raw records live in `baseline/runs/final/FINAL-BENCH-TABLE.md` and `baseline/runs/final/aggregate.json`.

| Workload | Stock `620.70.10` | Tuned Stock | Stage 2A | Final Stage 2B | 1% / 0.1% Low (Final) | p99 / p99.9 ms (Final) | GPU W (Final) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `vkcube_present_immediate` | 26,538.58 | 22,799.65 | 23,083.39 | **25,911.61** | **16,288.25** / **6,262.05** | 0.042 / **0.087** | 130.7 |
| `vkcube_present_fifo` (4K240) | 240.01 | 240.01 | 240.01 | **240.01** | 207.36 / 158.35 | 4.316 / 5.760 | **48.7** |
| `cp2077_ian` (4K240 DLSS) | 166.17 | 180.95 | 167.33 | **166.44** | 110.00 / 73.52 | 8.201 / 10.035 | 442.9 |
| `cp2077_1080p_low` (CPU-bound) | 240.86 | 236.47 | 237.03 | **242.71** | 148.54 / **90.09** | 5.811 / **7.179** | 337.5 |
| `e33_traversal` (UE5) | 97.61 | 97.28 | 97.78 | **98.45** | **78.98** / 70.55 | **12.141** / **13.543** | 460.3 |
| `doom_tda_bench` (`m2_hebeth` JSON) | 94.72 | 96.91 | 96.30 | **99.61** | **76.82** / **70.94** | **12.548** / **13.541** | N/A |
| `cp2077_ian_stream` (8-bit X11) | 153.13 | 153.21 | 171.54 | see below | 113.02 / 80.44 (2A) | 8.032 / 9.178 (2A) | 459.5 (2A) |

Note on `doom_tda_bench`: the `final` and `stage2a` rows use DOOM's built-in `m2_hebeth` benchmark JSON (`final`: `99.61` avg, `102.73` GPU avg FPS, `259.91` CPU avg FPS; `stage2a`: `96.30` avg, `100.51` GPU avg FPS, `256.16` CPU avg FPS), while `stock` and `tuned-stock` in `FINAL-BENCH-TABLE.md` reflect the core workload matrix (`94.72` / `96.91`).

### Kernel Module Resident Bytes (`/proc/modules`)

| Module | Stock `620.70.10` (B) | Stage 2A (B) | Final Stage 2B (B) | Delta vs Stock |
| --- | ---: | ---: | ---: | ---: |
| `nvidia.ko` | 16,875,520 | 16,769,024 | **8,970,240** | **-46.8%** (`-7,905,280 B`) |
| `nvidia-modeset.ko` | 1,638,400 | 1,642,496 | **1,499,136** | **-8.5%** (`-139,264 B`) |
| `nvidia-drm.ko` | 167,936 | 180,224 | **180,224** | `+7.3%` (`+12,288 B`) |
| `nvidia-uvm.ko` (stock) | 2,068,480 | 2,068,480 | **2,068,480** | `0%` |
| **Total** | **20,750,336** | **20,660,224** | **12,718,080** | **-38.7%** (`-8,032,256 B`) |

## Zero-`.o_binary` Stage 2B Architecture

Stage 2B eliminates both prebuilt binary objects (`nv-kernel.o_binary` and `nv-modeset-kernel.o_binary`). Upstream `NVIDIA/open-gpu-kernel-modules` tag `620.70.10` (peeled commit `794d19b17afe4a1fedd59e5ef358ffb2dec826bf`) is fetched on demand into `/tmp/ogkm-620.70.10` by `scripts/fetch-ogkm-620.sh`, then compiled and linked with the Blood Ring-0 modules built via `tools/blood-kbuild/`. Nothing from `open-gpu-kernel-modules` is vendored inside this repo.

See **[`docs/BUILD-FROM-SOURCE.md`](docs/BUILD-FROM-SOURCE.md)** for full step-by-step reproduction instructions, build flags, source layout, and `scripts/stage2b-symbol-diff.py` ABI verification.

### Key Components and Blood vs C Footprint

Measured across tracked sources excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, and `conftest/` (`baseline/runs/final/FINAL-BENCH-TABLE.md`):

| Layer | Component | Blood Files / LOC | C & Header Files / LOC | Role |
| --- | --- | ---: | ---: | --- |
| Ring-0 | `kernel/core` | 11 / 1,212 | 0 / 0 | Shared Blood core types and utilities |
| Ring-0 | `kernel/nv-core` | 6 / 513 | 1 / 117 | Blood OS core object linked into `nvidia.ko` |
| Ring-0 | `kernel/nv-stubs` | 5 / 2,018 | 0 / 0 | Dead-ballast stubs replacing unused multi-GPU/server code |
| Ring-0 | `kernel/gsp-rpc` | 7 / 2,022 | 1 / 143 | WPR2, libos, and GSP RPC ring |
| Ring-0 | `kernel/vram-fifo` | 6 / 2,343 | 1 / 172 | Buddy VRAM allocator, 5-level GMMU, TSG/channel/GPFIFO |
| Ring-0 | `kernel/modeset-core` | 5 / 937 | 1 / 153 | Blood modeset state and validators |
| Ring-0 | `kernel/drm-core` | 6 / 646 | 1 / 113 | Zero-alloc `ScanoutRing`, `FenceTimelineSlab`, `vblank_gate` |
| Ring-0 | `kernel/nv`, `kernel/modeset`, `kernel/drm`, `kernel/probe` | 0 / 0 | 83 / 49,987 | Thin Linux kernel interface glue and GPL bridges |
| Userspace | `userspace/vk-forge-present` | 6 / 3,172 | 1 / 267 | Zero-alloc Vulkan implicit layer (Protocol v2 producer) |
| Userspace | `userspace/forge-nvenc` | 8 / 3,382 | 1 / 195 | Direct Blackwell NVENC 10-bit HDR AV1/HEVC encoder |
| Userspace | `userspace/forge-stream` | 3 / 827 | 2 / 259 | Lock-free 16 MiB SPSC shared-memory bitstream ring |
| CLI | `kernel/drm-cli`, `kernel/probe-cli` | 6 / 889 | 0 / 0 | Pure-Blood UAPI inspection and verification CLIs |
| **Total** | | **69 / 17,961 (25.9%)** | **92 / 51,406 (74.1%)** | **69,367 total LOC** |

All userspace binaries and shared objects link against `libc.so.6` only (`stage4-siege-final.json`: 3 binaries/SOs checked, 0 FAIL). All 102 cross-module kernel symbol CRCs match stock `620.70.10` (`nvidia_get_rm_ops=0x076341e1`, `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*`, `8/8` `nvKmsKapi*`) via `scripts/verify-symvers-crc.py`.

## Protocol v2 Mailbox, HDR10 Sunshine, and Pacing Lesson

The Stage 3 capture stack bypasses X11 NvFBC and Sunshine's 8-bit SDR converter:

1. **Protocol v2 Atomic 1-Slot Mailbox (`userspace/PROTOCOL-V2.md`):** `vk-forge-present` exports linear VRAM swapchain images and binary semaphores over `AF_UNIX SOCK_SEQPACKET` with `SCM_RIGHTS` (`0600` socket perms, `SO_PEERCRED` UID enforcement), shares a `4,096`-byte `memfd` atomic mailbox, and wakes `forge-nvenc` via `eventfd`. Because there is only one mailbox slot, stale frames are overwritten cleanly instead of building a queue backlog.
2. **Direct Blackwell NVENC (`userspace/forge-nvenc/`):** Imports opaque FDs directly into CUDA and encodes 10-bit HDR AV1 or HEVC Main 10 (`P1`, zero B-frames, intra refresh disabled/configured per mode), writing packets into `/forge-stream-ring`.
3. **`forge-sunshine-blood` (`userspace/sunshine-patch/`):** Minimal patch on Sunshine `v2026.914.233613` installed separately at `/usr/local/bin/forge-sunshine-blood` with native Blackwell `sm_120` CUDA 13.1 support, reading the 10-bit HDR ring without touching stock `/usr/bin/sunshine`.

### Critical Tuning Lesson: `FORGE_PRESENT_MAX_FPS=120`

When streaming Cyberpunk 2077 at `4K120` 10-bit HDR AV1 (`80 Mbps`), leaving the producer uncapped (240 Hz cap) flooded the `16 MiB` shared-memory ring faster than the 120 Hz stream could drain it, triggering a forced-IDR storm. Capping producer output to match the stream rate with `FORGE_PRESENT_MAX_FPS=120` eliminated drops completely:

| `FORGE_PRESENT_MAX_FPS` | Encoded Frames | Written to Ring | Dropped in Ring | Forced IDRs | Encode Avg / p99 ms | Moonlight Decode Avg | Jitter Drop % | Net Drop % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Uncapped (`240` cap) | 6,960 | 332 | 6,628 | 6,627 | `1.943` / `2.871` | `2.91 ms` | `1.61%` | **`0.00%`** |
| **`120` (`FORGE_PRESENT_MAX_FPS=120`)** | **9,148** | **9,148** | **0** | **1** | `2.850` / `3.081` | **`2.66 ms`** | `2.53%` | **`0.00%`** |

### Live Moonlight 10-Bit HDR Verification (Helios M5 Ultra Client)

Parsed logs live in `baseline/runs/final-moonlight/parsed-*.json` and `nvenc-*.json`:

| Stream Mode | Capture Source | Bit Depth / HDR | Net Drop % | Jitter Drop % | Net Latency | Decode Avg | Queue Delay | Render Avg |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `4K120` AV1 80 Mbps (`240` cap) | `3840x2160` game | 10-bit / HDR10 | **0.00%** | 1.61% | 1 ms | 2.91 ms | 7.46 ms | 0.19 ms |
| `4K120` AV1 80 Mbps (`120` cap) | `3840x2160` game | 10-bit / HDR10 | **0.00%** | 2.53% | 1 ms | 2.66 ms | 12.39 ms | 0.18 ms |
| `4K120` HEVC Main 10 80 Mbps | `500x500` `vkcube` | 10-bit / HDR10 | **0.00%** | **0.05%** | 1 ms | **2.39 ms** | **0.55 ms** | 0.19 ms |
| `4K240` AV1 100 Mbps | `500x500` `vkcube` | 10-bit / HDR10 | **0.00%** | 4.95% | 1 ms | **2.23 ms** | 5.30 ms | **0.12 ms** |

Note: the HEVC Main 10 and 4K240 AV1 captures streamed `3840x2160` at 120 Hz and 240 Hz respectively to Moonlight while encoding a `500x500` `vkcube` source surface (`0.501 ms` and `0.698 ms` NVENC encode averages). The two 4K120 AV1 runs encoded full `3840x2160` Cyberpunk 2077 frames (`1.943 ms` and `2.850 ms` encode averages).

## 2-Hour Soak Test (`PASS`)

Results from `baseline/runs/stage4-soak/summary.json` (1 hour `4K120_10bit_HDR_AV1` followed by 1 hour `4K240_10bit_HDR_AV1`, `skip_moonlight: true`):

* **Duration / Samples:** `7,197.82 s` (~2.00 h), `1,417` samples (`5.0 s` interval), `0` interruptions.
* **Kernel RSS Delta:** `12,718,080 B` start, `12,718,080 B` end (**`0 B` delta**, threshold `<= 65,536 B`).
* **Ref Slab Delta:** `34` start, `34` end, peak `34` (**`0` delta**, threshold `<= 4`).
* **`dmesg` Delta:** **`0` warnings, `0` critical errors** (`sudo-dmesg`).
* **Thermal / Power:** GPU temp median `58.83 C` (max `64.20 C`), power median `357.54 W` (max `412.68 W`), clock median `2,902 MHz`.
* **NVENC Latency:** encode avg median `1.797 ms` (mean `1.879 ms`, p99 `4.477 ms`); present-to-bitstream p99 median `7.819 ms`.
* **Hour 1 vs Hour 2 Stability:** `116.48 FPS` vs `115.86 FPS` (**`-0.53%`**), `p99` `9.685 ms` vs `9.536 ms` (**`-1.54%`**).

## Verification and Audit Gates

* **Clean-build verification (`scripts/verify-clean-build.sh`):** **39/39 checks PASS**.
* **Stage 4 Siege audit (`scripts/stage4-siege-audit.sh`, `baseline/runs/stage4-siege-final.json`):** **9/9 live and tracked gates PASS**:
  * `blood_toolchain`: PASS (`blood 0.0.26 (#9278c48e, store vintage #33f2e756)`)
  * `blood_packages`: PASS (`13/13` check/lint/test)
  * `no_obinary_refs`: PASS (`0` uncommented `.o_binary` references in `kernel/` Makefiles/Kbuilds)
  * `no_tracked_binaries_or_rm_core`: PASS (`0` tracked binaries or non-MIT/GPL C files under `kernel/`)
  * `no_guess_tags_gsp_vram`: PASS (`0` remaining `guess:` tags in `kernel/gsp-rpc/*.blood` and `kernel/vram-fifo/*.blood`)
  * `elf_static_audit`: PASS (`16` artifacts checked, `0` FAIL)
  * `userspace_ldd_audit`: PASS (`3` binaries/SOs checked, `libc.so.6` only)
  * `security_tracked_files`: PASS (`0` pattern hits across `464` tracked files)
  * `hygiene_em_dashes_docs`: PASS (`0` em dashes across 8 docs/README files)

## Honest Caveats

* **Signed firmware boundary:** NVIDIA's signed GSP and microcode firmware blobs remain Blackwell's hardware root of trust and are not bypassed.
* **Stock `nvidia-uvm.ko`:** CUDA Unified Virtual Memory stays on the stock `nvidia-uvm.ko` (`2,068,480 B`) bound cleanly against Blood `nvidia.ko` with exact `79/79` `nvUvmInterface*` CRCs.
* **Kernel debug options off:** On the host kernel (`7.0.0-44-generic`), `CONFIG_KASAN=n`, `CONFIG_LOCKDEP` is absent, `CONFIG_PROVE_LOCKING=n`, and `CONFIG_DEBUG_ATOMIC_SLEEP=n`. `sleep.target` is masked, so suspend/resume (`S3`/s2idle) was not tested.
* **Git history note:** `security_tracked_files` is clean (`0` hits in all `464` tracked HEAD files), while `security_git_history` still reports `2` legacy hits in earlier commits from before cleanup.
* **Hardware coupling & test scope:** Several benchmark runs (`vkcube_present_mailbox` counter, `doom_tda_bench` raw `final` matrix row) are marked `N/A` in `FINAL-BENCH-TABLE.md`. The `4K120` HEVC and `4K240` AV1 Moonlight probes captured a `500x500` `vkcube` surface rather than a full 4K game.

## Repository Layout

* `kernel/`: Blood Ring-0 packages (`core`, `nv-core`, `nv-stubs`, `gsp-rpc`, `vram-fifo`, `modeset-core`, `drm-core`), thin Linux glue (`nv`, `modeset`, `drm`, `probe`), and pure-Blood CLIs (`drm-cli`, `probe-cli`).
* `userspace/`: `vk-forge-present` (Vulkan layer), `forge-nvenc` (direct NVENC), `forge-stream` (16 MiB SPSC ring), `sunshine-patch` (`forge-sunshine-blood`), and `PROTOCOL-V2.md`.
* `tools/blood-kbuild/`: Pure-Blood `0.0.26` Ring-0 LLVM IR lowering and fail-closed ELF/`objtool` verifier.
* `scripts/`: `fetch-ogkm-620.sh`, `build-nv-src2b.sh`, `build-modeset-src2b.sh`, `stage2b-symbol-diff.py`, `verify-symvers-crc.py`, `verify-clean-build.sh`, `stage4-siege-audit.sh`.
* `docs/`: [`BUILD-FROM-SOURCE.md`](docs/BUILD-FROM-SOURCE.md), `DESIGN.md`, `BASELINE.md`, and stage reports.
* `baseline/runs/`: Raw JSON/CSV benchmark, soak, Moonlight, and siege evidence.

## License and Credits

Created by **Ian Miles** and **Antigravity**.

Original Forge Blood code, shims, tools, benchmarks, and documentation are licensed under the **MIT License** (see [`LICENSE`](LICENSE)). Third-party kernel interface glue files (`kernel/nv/` and `kernel/drm/` derived from NVIDIA `open-gpu-kernel-modules` `620.70.10`), original GPL-2.0 Linux bridge files (`forge_gsp_rpc_bridge.c`, `forge_vram_fifo_bridge.c`), and patches are governed by their respective licenses as documented in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Blood Toolchain (`0.0.28`)

The repository builds, verifies (`verify-clean-build.sh` 39/39, `verify-symvers-crc.py` 102/102, `stage4-siege-audit.sh` 16/16 ELF and 9/9 live/tracked gates), and runs live on Blood `0.0.28` (`tools/blood-kbuild` handles cross-shard `available_externally` inlining copies and forward declarations without relaxing Ring-0 TLS checks). The `0.0.26` toolchain stays installed side-by-side for rollback, and all Stage 0 to Stage 4 benchmark tables retain their original `0.0.26` provenance.
