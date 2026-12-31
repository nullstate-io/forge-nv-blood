> **Superseded historical dump:** generated before the claims audit. See `bench/BENCH-TABLE.md` for audited comparisons against Stock and Tuned Stock with run-to-run spread (note the Stage 2A `171.54 FPS` / `+12.0%` row below mixes two sessions; the clean rerun median is `159.80 FPS` / `+4.4%` with `CAP_SYS_NICE`). `Resident Bytes` below refers to `/proc/modules` image size.

# Forge RTX 5090 Final Benchmark Comparison

## 1. Core Workload Matrix (`aggregate.json` medians)

| Profile | Label | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | Delta Avg vs stock | GPU W |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `vkcube_present_immediate` | `stock` | 26538.58 | 14771.27 | 5095.03 | 0.041 | 0.093 | baseline | 134.0 |
| `vkcube_present_immediate` | `tuned-stock` | 22799.65 | 7192.83 | 4269.10 | 0.119 | 0.142 | -14.1% | 130.7 |
| `vkcube_present_immediate` | `stage2a` | 23083.39 | 7358.92 | 4308.57 | 0.110 | 0.139 | -13.0% | 129.7 |
| `vkcube_present_immediate` | `final` | 25911.61 | 16288.25 | 6262.05 | 0.042 | 0.087 | -2.4% | 130.7 |
| `vkcube_present_mailbox` | `stock` | N/A | N/A | N/A | N/A | N/A | baseline | N/A |
| `vkcube_present_mailbox` | `tuned-stock` | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| `vkcube_present_mailbox` | `final` | N/A | N/A | N/A | N/A | N/A | N/A | 74.2 |
| `vkcube_present_fifo` | `stock` | 240.01 | 208.77 | 177.81 | 4.583 | 5.257 | baseline | 50.2 |
| `vkcube_present_fifo` | `tuned-stock` | 240.01 | 217.72 | 172.76 | 4.284 | 5.304 | +0.0% | 48.9 |
| `vkcube_present_fifo` | `stage2a` | 240.01 | 208.74 | 176.74 | 4.559 | 5.277 | +0.0% | 48.9 |
| `vkcube_present_fifo` | `final` | 240.01 | 207.36 | 158.35 | 4.316 | 5.760 | +0.0% | 48.7 |
| `cp2077_ian` | `stock` | 166.17 | 112.31 | 83.01 | 8.258 | 9.188 | baseline | 434.1 |
| `cp2077_ian` | `tuned-stock` | 180.95 | 111.83 | 83.64 | 8.179 | 9.333 | +8.9% | 471.1 |
| `cp2077_ian` | `stage2a` | 167.33 | 109.72 | 82.62 | 8.239 | 10.405 | +0.7% | 446.7 |
| `cp2077_ian` | `final` | 166.44 | 110.00 | 73.52 | 8.201 | 10.035 | +0.2% | 442.9 |
| `cp2077_1080p_low` | `stock` | 240.86 | 145.98 | 83.42 | 5.769 | 7.564 | baseline | 329.7 |
| `cp2077_1080p_low` | `tuned-stock` | 236.47 | 153.70 | 118.18 | 6.019 | 7.154 | -1.8% | 332.7 |
| `cp2077_1080p_low` | `stage2a` | 237.03 | 149.21 | 108.58 | 6.044 | 7.591 | -1.6% | 326.6 |
| `cp2077_1080p_low` | `final` | 242.71 | 148.54 | 90.09 | 5.811 | 7.179 | +0.8% | 337.5 |
| `e33_traversal` | `stock` | 97.61 | 78.40 | 71.45 | 12.203 | 13.707 | baseline | 431.6 |
| `e33_traversal` | `tuned-stock` | 97.28 | 77.56 | 70.98 | 12.315 | 13.675 | -0.3% | 458.3 |
| `e33_traversal` | `stage2a` | 97.78 | 78.33 | 72.78 | 12.306 | 13.498 | +0.2% | 456.5 |
| `e33_traversal` | `final` | 98.45 | 78.98 | 70.55 | 12.141 | 13.543 | +0.9% | 460.3 |
| `doom_tda_bench` | `stock` | 94.72 | 69.95 | 65.08 | 13.688 | 15.016 | baseline | 499.4 |
| `doom_tda_bench` | `tuned-stock` | 96.91 | 71.10 | 64.95 | 13.437 | 14.709 | +2.3% | 549.8 |
| `doom_tda_bench` | `stage2a` | 95.84 | 57.18 | 21.92 | 13.580 | 15.292 | +1.2% | 533.8 |
| `doom_tda_bench` | `final` | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| `cp2077_ian_stream` | `stock` | 153.13 | 103.56 | 71.65 | 8.749 | 10.594 | baseline | 406.5 |
| `cp2077_ian_stream` | `tuned-stock` | 153.21 | 107.61 | 71.25 | 8.558 | 9.825 | +0.1% | 447.1 |
| `cp2077_ian_stream` | `stage2a` | 171.54 | 113.02 | 80.44 | 8.032 | 9.178 | +12.0% | 459.5 |

## 2. DOOM: The Dark Ages Raw Built-In JSON (`m2_hebeth`)

| Label | Runs | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | GPU Avg FPS | CPU Avg FPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `final` | 3 | 99.61 | 76.82 | 70.94 | 12.548 | 13.541 | 102.73 | 259.91 |
| `stage2a` | 3 | 96.30 | 71.86 | 66.69 | 13.380 | 14.645 | 100.51 | 256.16 |

## 3. Moonlight Live Stream Telemetry (`cp2077_ian_stream`)

| Label | Mode | Net Drop % | Jitter Drop % | Net Latency ms | Decode ms | Queue Delay ms | Render ms | Queue Overflows |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `stock` | `4K120_AV1_8bit_80Mbps` | 0.33 | 0.63 | 1 | 5.74 | 6.86 | 0.18 | 13 |
| `tuned-stock` | `4K120_AV1_8bit_80Mbps_CCD1_pinned` | 0.44 | 1.53 | 1 | 6.43 | 11.79 | 0.21 | 19 |
| `stage2a` | `4K120_AV1_8bit_80Mbps_CCD1_CAP_SYS_NICE` | 0.00 | 1.51 | 1 | 3.36 | 9.90 | 0.23 | 6 |

## 4. Kernel Module Resident Bytes (`/proc/modules`)

| Label | `nvidia` (B) | `nvidia_modeset` (B) | `nvidia_drm` (B) | `nvidia_uvm` (B) | Total (B) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `final` | 8,970,240 | 1,499,136 | 180,224 | 2,068,480 | 12,718,080 |

## 5. Blood vs C Line Counts (excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`)

| Component | Blood Files | Blood LOC | C/H Files | C/H LOC |
| --- | ---: | ---: | ---: | ---: |
| `kernel/core` | 11 | 1,212 | 0 | 0 |
| `kernel/drm` | 0 | 0 | 47 | 18,855 |
| `kernel/drm-cli` | 3 | 569 | 0 | 0 |
| `kernel/drm-core` | 6 | 646 | 1 | 113 |
| `kernel/gsp-rpc` | 7 | 2,022 | 1 | 143 |
| `kernel/modeset` | 0 | 0 | 1 | 1,294 |
| `kernel/modeset-core` | 5 | 937 | 1 | 153 |
| `kernel/nv` | 0 | 0 | 33 | 29,567 |
| `kernel/nv-core` | 6 | 513 | 1 | 117 |
| `kernel/nv-stubs` | 5 | 2,018 | 0 | 0 |
| `kernel/probe` | 0 | 0 | 2 | 271 |
| `kernel/probe-cli` | 3 | 320 | 0 | 0 |
| `kernel/vram-fifo` | 6 | 2,343 | 1 | 172 |
| `userspace/forge-nvenc` | 8 | 3,382 | 1 | 195 |
| `userspace/forge-stream` | 3 | 827 | 2 | 259 |
| `userspace/vk-forge-present` | 6 | 3,172 | 1 | 267 |
| **Total** | **69** | **17,961** | **92** | **51,406** |
