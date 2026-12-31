# Forge RTX 5090 Benchmark Table (Verified Live Measurements)

Hardware: AMD Ryzen 9 9950X3D (CCD0 V-Cache `0-7,16-23`, CCD1 frequency `8-15,24-31`), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, `10de:2b85`, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, driver ABI `620.70.10`.

All measured workloads report `n=3` medians across identical settings (`fps_limit=0` via `bench/mangohud-bench.conf`).

## Gaming & Streaming Matrix (Stock vs Tuned Stock vs Stage 2A Blood)

| Workload | Stock Avg | Tuned Avg | Stage 2A Avg | Stage 2A 1% / 0.1% Low | Stage 2A p99 / p99.9 (ms) | Delta & Notes |
|---|---:|---:|---:|---:|---:|---|
| `cp2077_ian_stream` (4K120 AV1 80 Mbps, live Moonlight) | `153.13` | `153.21` | **`171.54`** | **`113.02`** / **`80.44`** | **`8.032`** / **`9.178`** | **+12.0%** avg vs Stock & Tuned, **+12.3%** 0.1% vs Stock (**+12.9%** vs Tuned), **-13.4%** p99.9 vs Stock; `enc_util=16.0%` verified every run |
| `cp2077_1080p_low` (CPU-bound tail test) | `240.86` | `236.47` | **`237.03`** | `149.21` / **`108.58`** | `6.044` / `7.591` | **+30.2%** 0.1% low vs Stock (`83.42`), **+0.2%** avg vs Tuned (`2895 MHz`, `326.6 W`) |
| `cp2077_ian` (4K240 DLSS Auto, Ian settings) | `166.17` | `180.95` | `167.33` | `109.72` / `82.62` | `8.239` / `10.405` | Range `160.47` to `177.76` (bimodal crowd variance across all configs); `446.7 W`, `SW Power Cap` cleared |
| `doom_tda_bench` (`Hebeth` built-in JSON) | `94.85` (Ian live) | N/A | **`96.30`** | **`71.86`** / **`66.69`** | **`13.383`** / **`14.647`** | **+1.5%** avg, **+2.8%** 0.1% low vs Stock `64.86`, **+2.4%** GPU FPS (`100.51` vs `98.16`); MangoHud `aggregate.json` `95.84` (includes 2 s load dip) |
| `e33_traversal` (Lumière terrace, UE5, `n=3` verified) | `97.61` | `97.28` | **`97.78`** | **`78.33`** / **`72.78`** | **`12.306`** / **`13.498`** | **+0.2%** avg vs Stock (**+0.5%** vs Tuned), **+1.9%** 0.1% vs Stock (**+2.5%** vs Tuned), **-1.5%** p99.9 vs Stock |
| `vkcube_present_immediate` (synthetic) | `26,538.58` | `22,799.65` | **`23,083.39`** | `7,358.92` / `4,308.57` | **`0.110`** / **`0.139`** | **+1.2%** avg vs Tuned (`vblank=Y`); Stock used `vblank=N` |
| `vkcube_present_fifo` (synthetic 4K240 lock) | `240.01` | `240.01` | `240.01` | `208.74` / **`176.74`** | `4.559` / `5.277` | **+2.3%** 0.1% low vs Tuned (`172.76`) |

## Live Moonlight Client Telemetry (Helios <-> Forge `cp2077_ian_stream`, 4K120 AV1 80 Mbps)

| Metric | Stock `620.70.10` | Tuned Stock `620.70.10` | Stage 2A Blood | Delta vs Stock |
|---|---:|---:|---:|---:|
| Network dropped frames | `0.33%` | `0.44%` | **`0.00%`** | Eliminated |
| Jitter dropped frames | `0.63%` | `1.53%` | `1.51%` | Flat vs Tuned |
| Avg network latency | `1 ms` | `1 ms` | `1 ms` | Parity |
| Avg decode time (Helios M5 Ultra VideoToolbox) | `5.74 ms` | `6.43 ms` | **`3.36 ms`** | **-41.5%** (**-47.7%** vs Tuned) |
| Avg frame queue delay | `6.86 ms` | `11.79 ms` | **`9.90 ms`** | +44.3% vs Stock, **-16.0%** vs Tuned |
| Avg render time | `0.18 ms` | `0.21 ms` | `0.23 ms` | Sub-millisecond |
| NVENC utilization | `16%` | `16%` | `16%` | Parity |

## Stage 2A Moonlight Mode Probes (Idle Desktop, Helios <-> Forge)

| Mode | NVENC | GPU | Power | Net Drop | Jitter Drop | Avg Decode | Queue Delay | Render | 10-bit HDR Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `4K240_AV1_8bit` (100 Mbps) | `32%` | `3%` | `104.93 W` | **`0.00%`** | `0.77%` | **`3.30 ms`** | **`5.66 ms`** | `0.16 ms` | 8-bit SDR |
| `4K120_AV1_HDR` (80 Mbps) | `16%` | `2%` | `90.24 W` | **`0.00%`** | `4.51%` | `4.37 ms` | `17.93 ms` | `0.24 ms` | Fallback to 8-bit SDR (X11 Sunshine `cuda::cuda_t`) |

## Stage 3 Blood Zero-Copy Vulkan -> `OPAQUE_FD` -> CUDA -> Blackwell NVENC

| Test | Resolution / Format | Codec / Preset | Encode Avg / p99 | Concurrent Game FPS | Notes |
|---|---|---|---:|---:|---|
| `forge-nvenc --zerocopy-bench` | `3840x2160` `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`1.580 ms`** / **`1.613 ms`** | N/A (VRAM bench) | `bt2020nc`, `smpte2084`, PSNR `66.10 dB` vs P4 QR |
| `forge-nvenc --zerocopy-bench` | `3840x2160` `ABGR10 -> yuv420p10le` | HEVC Main 10, `P1`, `aq=off` | **`1.589 ms`** / **`1.589 ms`** | N/A (VRAM bench) | `bt2020nc`, `smpte2084`, PSNR `63.94 dB` vs P4 QR |
| `forge-nvenc --zerocopy-bench` | `3840x2160` `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=spatial` | `2.719 ms` / `2.751 ms` | N/A (VRAM bench) | Spatial AQ adds ~`1.14 ms` on P1 |
| Live `vkcube --present_mode 2` | `500x500` `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`0.241 ms`** / **`0.272 ms`** | `240 Hz` lock | `p2b_p50=8.621 ms`, `p2b_p99=8.661 ms` (jitter `0.040 ms`) |
| Live `cp2077_ian` (3,000 frames) | `3840x2160` `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | **`2.264 ms`** / **`3.038 ms`** | **`157.76 FPS`** | **+3.0%** vs Stock Sunshine NvFBC `153.13 FPS`; true 10-bit HDR AV1; `1% 104.87`, `0.1% 72.8` |
| Live `cp2077_ian` (6,100 frames, clip) | `3840x2160` `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `2.647 ms` / `3.180 ms` | N/A (clip run) | Verified El Coyote Cojo bar gameplay (`FPS: 157` on HUD); 600-frame `.mp4` saved |

## Honest Caveats
1. Uncapped splash/intro screens in `cp2077_ian` exceed encode throughput and queue frames inside `AF_UNIX SOCK_SEQPACKET`, raising `p2b_avg_ms` to `3,487 ms` during zero-copy capture; switching to a 1-slot mailbox or target-FPS pacing removes that startup backlog.
2. Stock X11 Sunshine still logs `7` `setpriority` warnings and cannot negotiate 10-bit HDR because its `cuda::cuda_t` converter rejects `P010`. Stage 3 Blood (`vk-forge-present -> forge-nvenc`) handles 10-bit HDR directly.
3. The live Stage 2A stack keeps NVIDIA's signed GSP firmware as the hardware root of trust and keeps the prebuilt RM binary core until Stage 2B (`kernel/gsp-rpc/`, `kernel/vram-fifo/`) completes live bring-up.
