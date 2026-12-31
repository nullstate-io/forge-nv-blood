# forge-nv-blood

**Created by Ian Miles and Antigravity**

A first-principles Linux GPU driver stack and zero-copy 10-bit HDR streaming engine for a single NVIDIA GeForce RTX 5090 (`GB202`) workstation, written in [Blood](https://github.com/anomalyco/blood) (`0.0.26`).

## What We Built (In Plain English)

Standard Linux NVIDIA drivers have to support everything NVIDIA sells: data-center clusters, multi-GPU servers, NVLink switches, Tegra boards, embedded displays, and ten years of older cards. On a single desktop gaming rig running an RTX 5090 and a Ryzen 9 9950X3D, most of that code is dead weight. Worse, the default setup splits the GPU's interrupt threads across the wrong CPU cores, and stock Sunshine streaming on X11 hits a hard wall that disables 10-bit HDR AV1 and HEVC completely.

So we rebuilt the Linux driver layer around the physics of one machine instead of porting NVIDIA's C driver line by line. We built a custom compiler path so Blood runs directly in Ring-0 kernel space, cut 34 dead C files (14,732 lines) out of the driver and replaced them with 169 tiny Blood stubs, pinned all 8 GPU interrupt vectors and driver threads to the Ryzen 9 9950X3D's high-frequency CCD (keeping the 3D V-Cache CCD clear for games), and built a pure Blood zero-copy Vulkan-to-NVENC capture engine that skips X11, NvFBC, and host memory copies completely.

The numbers back it up. While live-streaming Cyberpunk 2077 at 4K 120 fps AV1 over Moonlight to a Mac, average frame rate jumped from **153.13 FPS to 171.54 FPS (+12.0%)**, the worst 0.1% stutters improved from **71.65 FPS to 80.44 FPS (+12.3%)**, tail frametime (p99.9) dropped from **10.594 ms to 9.178 ms (-13.4%)**, network dropped frames fell from **0.33% to 0.00%**, and client decode time dropped from **5.74 ms to 3.36 ms (-41.5%)**. Without streaming, Cyberpunk 2077 1080p Low 0.1% lows climbed **+30.2%** (83.42 to 108.58 FPS), DOOM: The Dark Ages hit **96.30 FPS avg (+1.5%)** and **66.69 0.1% low (+2.8%)**, and Expedition 33 improved 0.1% lows to **72.78 FPS (+1.9% vs Stock, +2.5% vs Tuned)**.

On top of the kernel gains, our Blood Vulkan layer and direct Blackwell NVENC encoder solved 10-bit HDR AV1 and HEVC encoding natively. On the RTX 5090, 4K 10-bit HDR AV1 encodes in **1.580 ms per frame** (and HEVC Main 10 in **1.589 ms**), leaving huge headroom inside a 240 Hz frame budget (4.17 ms). It already captured **6,100 live 4K 10-bit HDR AV1 frames** directly from Cyberpunk 2077's Vulkan swapchain while keeping the game at **157.76 FPS** (3.0% faster than Stock Sunshine's 8-bit SDR NvFBC capture).

## Honest Scope

This project does not bypass Blackwell's hardware root of trust: NVIDIA's signed GSP/ucode firmware blobs remain the silicon boundary. The live Stage 2A kernel stack replaces the Linux OS, modeset interface, DRM/KMS/fence/DMA-BUF layer, and dead-ballast stubs while keeping full binary ABI compatibility with `620.70.10` userspace libraries (Vulkan 1.4, Proton, DXVK, VKD3D-Proton, CUDA 13.5, NVENC) and the prebuilt RM core binary. Clean-room replacements for the GSP RPC ring and VRAM/GMMU/FIFO manager (`kernel/gsp-rpc/`, `kernel/vram-fifo/`) are built and unit-tested against simulated hardware as Stage 2B foundations, not yet loaded on live silicon.

## Full Benchmark Comparison

Target system: Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic` (`preempt=full`), AMD Ryzen 9 9950X3D, 62 GiB DDR5, RTX 5090 (`GB202`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`). All rows are `n=3` medians (`fps_limit=0`).

| Workload | Stock `620.70.10` | Tuned Stock `620.70.10` | Stage 2A Blood | 1% / 0.1% Low | p99 / p99.9 (ms) | Delta |
|---|---:|---:|---:|---:|---:|---|
| `cp2077_ian_stream` (4K120 AV1 80 Mbps, Moonlight) | `153.13` | `153.21` | **`171.54`** | **`113.02`** / **`80.44`** | **`8.032`** / **`9.178`** | **+12.0%** avg, **+12.3%** 0.1% vs Stock |
| `cp2077_1080p_low` (CPU-bound tail) | `240.86` | `236.47` | **`237.03`** | `149.21` / **`108.58`** | `6.044` / `7.591` | **+30.2%** 0.1% vs Stock |
| `cp2077_ian` (4K240 DLSS Auto) | `166.17` | `180.95` | `167.33` | `109.72` / `82.62` | `8.239` / `10.405` | Bimodal crowd variance (`160.47` to `177.76`) |
| `doom_tda_bench` (`Hebeth` built-in JSON) | `94.85` | N/A | **`96.30`** | **`71.86`** / **`66.69`** | **`13.383`** / **`14.647`** | **+1.5%** avg, **+2.8%** 0.1% low, GPU `100.51` (+2.4%) |
| `e33_traversal` (Lumière terrace, UE5) | `97.61` | `97.28` | **`97.78`** | **`78.33`** / **`72.78`** | **`12.306`** / **`13.498`** | **+1.9%** 0.1% vs Stock (**+2.5%** vs Tuned) |
| `vkcube_present_immediate` | `26,538.58` | `22,799.65` | **`23,083.39`** | `7,358.92` / `4,308.57` | `0.110` / `0.139` | **+1.2%** vs Tuned (`vblank=Y`; Stock was `vblank=N`) |
| `vkcube_present_fifo` (4K240 lock) | `240.01` | `240.01` | `240.01` | `208.74` / **`176.74`** | `4.559` / `5.277` | **+2.3%** 0.1% vs Tuned |

### Live Moonlight Client Telemetry (`cp2077_ian_stream`, 4K120 AV1 80 Mbps)

| Metric | Stock `620.70.10` | Tuned Stock | Stage 2A Blood |
|---|---:|---:|---:|
| Network dropped frames | `0.33%` | `0.44%` | **`0.00%`** |
| Jitter dropped frames | `0.63%` | `1.53%` | `1.51%` |
| Avg decode time (Helios M5 Ultra) | `5.74 ms` | `6.43 ms` | **`3.36 ms`** |
| Avg frame queue delay | `6.86 ms` | `11.79 ms` | **`9.90 ms`** |
| NVENC utilization | `16%` | `16%` | `16%` |

Mode probes (idle desktop): `4K240_AV1_8bit` (100 Mbps) hit `32%` NVENC, `104.93 W`, `0.00%` network drops, `3.30 ms` decode, `5.66 ms` queue delay, `0.16 ms` render. `4K120_AV1_HDR` still falls back to 8-bit SDR inside X11 Sunshine (`cuda::cuda_t`), which is why Stage 3 bypasses Sunshine's converter completely.

### Stage 3 Zero-Copy 10-bit HDR Engine (`vk-forge-present` + `forge-nvenc`)

| Test | Input -> Output | Codec / Preset | Encode Avg / p99 | Game FPS |
|---|---|---|---:|---:|
| `forge-nvenc --zerocopy-bench` | 4K `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`1.580 ms`** / **`1.613 ms`** | N/A |
| `forge-nvenc --zerocopy-bench` | 4K `ABGR10 -> yuv420p10le` | HEVC Main 10, `P1`, `aq=off` | **`1.589 ms`** / **`1.589 ms`** | N/A |
| Live `vkcube --present_mode 2` | `500x500` `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`0.241 ms`** / **`0.272 ms`** | `240 Hz` lock (`p2b_p50=8.621 ms`) |
| Live `cp2077_ian` (3,000 frames) | 4K `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`2.264 ms`** / **`3.038 ms`** | **`157.76 FPS`** (**+3.0%** vs NvFBC) |

## Architecture & Repository Map

```text
forge-nv-blood/
  tools/blood-kbuild/         Pure Blood 0.0.26 Ring-0 LLVM IR lowering + ELF verifier
  kernel/core/                Single-GPU GB202 state machine, MMIO, CCD1 scheduler, RefPtrSlab
  kernel/nv-core/             Zero-alloc Blood OS/BAR1/MSI-X core (4.4 KB .o_shipped)
  kernel/nv-stubs/            169 pure Blood stubs replacing 34 dead C files (14,732 LOC)
  kernel/nv/                  nvidia.ko (16.77 MB resident, -106 KB vs stock, 79/79 UVM CRCs)
  kernel/modeset/             nvidia-modeset.ko (1,107 LOC shim vs 2,619 stock, 8/8 KAPI CRCs)
  kernel/drm-core/            Zero-alloc Blood scanout ring & timeline fence slab
  kernel/drm/                 nvidia-drm.ko (FORGE_SCANOUT_EXPORT & FORGE_FLIP_STATS ioctls)
  kernel/drm-cli/             Blood DRM verification CLI
  kernel/probe/ & probe-cli/  Stage 1 Ring-0 probe module (live MMIO/BAR proof)
  kernel/gsp-rpc/             Stage 2B clean-room WPR2/libos/SPSC GSP RPC ring (7/7 tests)
  kernel/vram-fifo/           Stage 2B clean-room 32 GiB buddy, 5-level GMMU, FIFO/TSG (4/4 tests)
  userspace/vk-forge-present/ Blood Vulkan 1.4 zero-copy swapchain export layer (119 KB, libc only)
  userspace/forge-nvenc/      Blood direct Blackwell NVENC 10-bit HDR engine (219 KB, libc only)
  safety/                     Watchdog (sp5100_tco), backup initrd guards, clean rollback swapper
  bench/                      Automated benchmark harness, presets, frametime stats, BENCH-TABLE.md
  docs/                       Full report, LTT one-pager, voiceover script, and Astra video prompt
```

## Key Technical Breakthroughs

1. **Real Ring-0 Blood (`0.0.26`):** `tools/blood-kbuild` compiles `--emit ir` shards with `-mcmodel=kernel -mno-red-zone -mno-mmx -mno-sse -mno-avx -fno-stack-protector -mllvm -enable-shrink-wrap=false`, strips `nonlazybind` (eliminating Linux relocation `42` and `__x86_indirect_thunk_r11`), localizes `@blood$std.*` helpers (`define internal`) for multi-object `.ko` links, and passes `objtool` cleanly.
2. **ABI & Hardware Parity:** Exports exact `0x076341e1 nvidia_get_rm_ops`, **79/79 `nvUvmInterface*` CRCs**, and **8/8 `nvKmsKapi*` CRCs**, with live telemetry reporting `1,968,067` ioctls, `3,971` BAR1 mmaps (`0` rejected), `8,735,584` IRQs, and `ref_slab_used=34 == peak=34` (zero leaks).
3. **Zero-Copy Vulkan -> NVENC 10-bit HDR:** `VK_IMAGE_TILING_LINEAR` + `VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT` + `DEVICE_LOCAL` exports 4K frames directly into CUDA (`cuImportExternalMemory`) and Blackwell NVENC (`nvEncRegisterResource`), bypassing X11, NvFBC, and host copies. Disabling spatial AQ on `P1` drops 4K 10-bit HDR encode time from `2.72 ms` to **`1.580 ms` (AV1)** / **`1.589 ms` (HEVC)**.
4. **Never-Brick Safety Net:** Custom modules are never installed into `/lib/modules`, initramfs, or `/etc/modprobe.d`. `safety/swap-stage2a.sh` swaps live with a hardware `sp5100_tco` watchdog tested against a controlled `sysrq c` panic (26 s automatic recovery).

## Known Limits

- Uncapped game splash screens can outpace encode throughput and queue into `AF_UNIX SOCK_SEQPACKET`, raising `p2b_avg_ms` to `3,487 ms` during zero-copy capture; a 1-slot mailbox or target-FPS pacing fixes that backlog.
- Stock X11 Sunshine still logs `7` `setpriority` warnings and cannot negotiate 10-bit HDR via `cuda::cuda_t`.
- `kernel/gsp-rpc/` and `kernel/vram-fifo/` carry unverified hardware offsets tagged `guess:` and have only run against simulated hardware.

## Build & Test Quickstart (Blood `0.0.26`)

```bash
# Userspace Stage 3 unit tests & builds (separate BLOOD_DB per package)
cd userspace/forge-nvenc && BLOOD_DB=/tmp/blood-nvenc.db blood test && blood build --opt 2
cd userspace/vk-forge-present && BLOOD_DB=/tmp/blood-present.db blood test && blood build --emit cdylib --opt 2

# Kernel Ring-0 compiler driver & pure Blood unit tests
cd tools/blood-kbuild && BLOOD_DB=/tmp/blood-kbuild.db blood test
cd kernel/core && BLOOD_DB=/tmp/blood-core.db blood test
cd kernel/gsp-rpc && BLOOD_DB=/tmp/blood-gsp.db blood test
cd kernel/vram-fifo && BLOOD_DB=/tmp/blood-vram.db blood test
```

## Documentation

- [Full Engineering Report](docs/FORGE-NV-BLOOD-REPORT.md)
- [One-Pager for Gamers & PC Enthusiasts](docs/ONE-PAGER-LTT.md)
- [Voiceover Script](docs/VOICEOVER-SCRIPT.md)
- [Astra Video Prompt](docs/ASTRA-VIDEO-PROMPT.md)
- [Benchmark Table](bench/BENCH-TABLE.md)
- [Architecture Design](DESIGN.md)
- [Stage 0 Baseline](BASELINE.md)

## License & Credits

Created by **Ian Miles** and **Antigravity**. Kernel shim interfaces derived from NVIDIA's open `620.70.10` kernel module headers remain MIT/GPLv2 dual-licensed as noted in their SPDX headers.
