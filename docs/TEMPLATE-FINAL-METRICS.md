# Forge RTX 5090 Final Metrics Template (Stage 2B + 3 + 4)

Populate every `[TBD: ...]` field exclusively from verified outputs of:
- `bench/compare-final.py`
- `bench/soak-2h.py` (`baseline/runs/stage4-soak/summary.json`)
- `bench/record-showcase.sh` (`/tmp/forge-promo-final/ffprobe-summary.json`)

Hardware platform: AMD Ryzen 9 9950X3D (CCD0 V-Cache `0-7,16-23`, CCD1 frequency `8-15,24-31`), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, `10de:2b85`, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz`, Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, ABI `620.70.10`.

## 1. Headline Verdict

- **Final stack verdict:** `[TBD: PASS / FAIL]`
- **2-hour continuous soak verdict:** `[TBD: PASS / FAIL]` (`[TBD: sample_count]` samples, `[TBD: duration_s]` s)
- **Peak concurrent streaming FPS (`cp2077_ian_stream`):** `[TBD: final avg FPS]` (`[TBD: delta vs stock]`% vs stock, `[TBD: delta vs stage2a]`% vs Stage 2A)
- **Blood-capture 4K 10-bit HDR10-tagged (8-bit ARGB input) AV1 mailbox encode:** `[TBD: encode_avg_ms]` ms avg, `[TBD: p2b_p50_ms]` ms p50, `[TBD: p2b_p99_ms]` ms p99
- **Resident kernel footprint (`nvidia.ko`):** `[TBD: final bytes]` B (`[TBD: delta vs stock]` B vs stock `16,875,520` B)
- **Blood versus C source:** `[TBD: blood LOC]` Blood LOC across `[TBD: blood files]` files vs `[TBD: c LOC]` C/H LOC

## 2. Core Benchmark Matrix (`n=3` medians)

Replace this block with the output of `python3 bench/compare-final.py --runs-dir baseline/runs`.

| Profile | Stock Avg | Tuned Avg | Stage 2A Avg | Final Avg | Final 1% / 0.1% Low | Final p99 / p99.9 (ms) | Delta vs Stock | GPU W |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cp2077_ian_stream` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `cp2077_1080p_low` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `cp2077_ian` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `doom_tda_bench` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `e33_traversal` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `vkcube_present_immediate` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `vkcube_present_fifo` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

## 3. DOOM: The Dark Ages Raw Built-In JSON (`m2_hebeth`)

| Label | Runs | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | GPU Avg FPS | CPU Avg FPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `stock` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `stage2a` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `final` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

## 4. Moonlight Live Stream Telemetry (`cp2077_ian_stream`)

| Label | Mode | Net Drop % | Jitter Drop % | Net Latency ms | Decode ms | Queue Delay ms | Render ms | Queue Overflows |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `stock` | `4K120_AV1_8bit` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `tuned-stock` | `4K120_AV1_8bit` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `stage2a` | `4K120_AV1_8bit` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `final` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

## 5. Stage 3 Zero-Copy Vulkan to NVENC Mailbox Metrics

| Metric | Value | Source |
| --- | ---: | --- |
| Codec / profile / depth | `[TBD: AV1 Main 10 / yuv420p10le / bt2020nc / smpte2084]` | `forge-nvenc-zerocopy.json` |
| `encode_avg_ms` / `encode_p99_ms` | `[TBD]` / `[TBD]` | `forge-nvenc-zerocopy.json` |
| `p2b_p50_ms` / `p2b_p99_ms` | `[TBD]` / `[TBD]` | `forge-nvenc-zerocopy.json` |
| `frames_overwritten` | `[TBD]` | `forge-nvenc-zerocopy.json` |
| `frames_skipped_pace` | `[TBD]` | `forge-nvenc-zerocopy.json` |
| Concurrent game FPS | `[TBD]` | `metrics.json` |

## 6. Two-Hour Continuous Soak Summary (`baseline/runs/stage4-soak/summary.json`)

- **Phase 1 (min 0 to 60):** `4K120_10bit_HDR_AV1`
- **Phase 2 (min 60 to 120):** `4K240_10bit_HDR_AV1`
- **Moonlight status:** `[TBD: active / skipped]`

| Metric | Result | Limit | Verdict |
| --- | ---: | ---: | --- |
| VRAM leak slope (MiB/hr) | `[TBD]` | `<= 10.0` | `[TBD]` |
| `kmalloc-*` slope (MiB/hr) | `[TBD]` | Informational | `[TBD]` |
| `ref_slab_used` delta / peak | `[TBD]` / `[TBD]` | delta `<= 4` | `[TBD]` |
| Kernel module RSS delta (B) | `[TBD]` | `<= 65,536` | `[TBD]` |
| `dmesg` warning delta | `[TBD]` | `0` | `[TBD]` |
| `dmesg` critical/Xid/oops delta | `[TBD]` | `0` | `[TBD]` |
| Hour-1 vs Hour-2 avg FPS | `[TBD]` vs `[TBD]` (`[TBD]`%) | `>= -5.0%` | `[TBD]` |
| Hour-1 vs Hour-2 p99 (ms) | `[TBD]` vs `[TBD]` (`[TBD]`%) | `<= +5.0%` | `[TBD]` |
| Peak GPU temp (C) / power (W) | `[TBD]` / `[TBD]` | Informational | `[TBD]` |

## 7. Driver Weight and Source Footprint

Paste the `/proc/modules` and LOC tables generated by `bench/compare-final.py`.

## 8. Showcase Video Verification Manifest (`/tmp/forge-promo-final/`)

| File | Codec / Pix Fmt | Color Primaries / TRC / Space | Resolution / FPS | Duration (s) | Midpoint PNG Inspected |
| --- | --- | --- | --- | ---: | --- |
| `cp2077-blood-zerocopy-10bit-av1.mp4` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `cp2077-zerocopy-mid.png` |
| `cp2077-blood-zerocopy-preview-h264.mp4` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `cp2077-zerocopy-preview-mid.png` |
| `cp2077-blood-driver-4k60.mp4` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `cp2077-4k60-mid.png` |
| `doom-tda-blood-driver-4k60.mp4` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `doom-tda-4k60-mid.png` |

## 9. Honest Caveats

- `[TBD: record any remaining hardware, firmware, GSP root-of-trust, or Moonlight fallback caveats observed during Stage 2B+3+4.]`
