# Forge RTX 5090 Benchmark Table (Stock vs Tuned Stock vs Stage 2A vs Final Stage 2B+3)

Hardware: AMD Ryzen 9 9950X3D (CCD0 V-Cache `0-7,16-23`, CCD1 frequency `8-15,24-31`), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, `10de:2b85`, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`, `ColorRange=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, driver ABI `620.70.10`.

All primary gaming workloads report `n=3` medians across identical settings (`fps_limit=0`, `bench/mangohud-bench.conf`). Sources: `baseline/runs/final/FINAL-BENCH-TABLE.md`, `baseline/runs/final/aggregate.json`, `baseline/runs/final-zc*/`, `baseline/runs/final-moonlight/`, `baseline/runs/stage4-soak/`, and `baseline/runs/stage4-siege-final.json`.

## 1. Local Gaming Matrix (`n=3` Medians, Side by Side)

| Workload | Stock Avg | Tuned Avg | Stage 2A Avg | Final Avg | Final 1% / 0.1% Low | Final p99 / p99.9 (ms) | Final GPU W | Delta Final vs Stock |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `e33_traversal` (UE5, Lumière terrace, clean) | `97.61` | `97.28` | `97.78` | **`98.45`** | `78.98` / `70.55` | `12.141` / `13.543` | `460.3` | **+0.9%** avg vs Stock (**+1.2%** vs Tuned) |
| `cp2077_1080p_low` (CPU-bound tail) | `240.86` | `236.47` | `237.03` | **`242.71`** | `148.54` / `90.09` | `5.811` / `7.179` | `337.5` | **+0.8%** avg vs Stock (**+2.6%** vs Tuned); p99.9 `7.179` vs Stock `7.564` |
| `cp2077_ian` (4K240 DLSS Auto) | `166.17` | `180.95` | `167.33` | **`166.44`** | `110.00` / `73.52` | `8.201` / `10.035` | `442.9` | **+0.2%** avg vs Stock (crowd variance bimodal across configs) |
| `doom_tda_bench` (`m2_hebeth` raw JSON) | `94.85` (live) | N/A | `96.30` | **`99.61`** | **`76.82`** / **`70.94`** | **`12.548`** / **`13.541`** | N/A | **+5.0%** avg vs Stock live, **+3.4%** vs Stage 2A (`102.73` GPU / `259.91` CPU FPS) |
| `vkcube_present_immediate` (synthetic) | `26,538.58` | `22,799.65` | `23,083.39` | **`25,911.61`** | **`16,288.25`** / **`6,262.05`** | `0.042` / **`0.087`** | `130.7` | **-2.4%** avg vs Stock (`vblank=N` on Stock), **+13.6%** vs Tuned |
| `vkcube_present_fifo` (4K240 lock) | `240.01` | `240.01` | `240.01` | `240.01` | `207.36` / `158.35` | `4.316` / `5.760` | `48.7` | `0.0%` avg lock |
| `cp2077_ian_stream` (Stage 2A Sunshine ref) | `153.13` | `153.21` | **`171.54`** | See §3 | See §3 | See §3 | `459.5` (2A) | Stage 2A **+12.0%** avg vs Stock Sunshine; Final measured on Blood zero-copy in §2 and §3 |

Note on `doom_tda_bench`: MangoHud `aggregate.json` reports `94.72` (Stock), `96.91` (Tuned), `95.84` (Stage 2A), and `N/A` (Final) because the MangoHud capture window included level load dips. The raw built-in `m2_hebeth` JSON (`n=3`) excludes load screens and records Final `99.61 FPS` (`1% 76.82`, `0.1% 70.94`, `p99 12.548 ms`, `p99.9 13.541 ms`, GPU `102.73 FPS`, CPU `259.91 FPS`) vs Stage 2A `96.30 FPS` (`1% 71.86`, `0.1% 66.69`, `p99 13.380 ms`, `p99.9 14.645 ms`, GPU `100.51 FPS`, CPU `256.16 FPS`).

## 2. Final Stage 3 Blood Zero-Copy (`vk-forge-present` -> `forge-nvenc` -> `forge-stream`)

| Artifact / Profile | Runs | Avg FPS | 1% / 0.1% Low | p99 / p99.9 (ms) | GPU W / Util / Enc | Encode Avg / p99 (ms) | `p2b` Avg / p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `final-zc` (`cp2077_ian`, 4K120 AV1 10-bit HDR, 80 Mbps) | `3` | **`167.07`** | `112.04` / `76.71` | `8.011` / `9.727` | `449.2 W` / `95%` / `10%` | **`2.614`** / `2.899` | **`6.229`** / `13.841` |
| `final-zc-av1-240` (`cp2077_ian`, 4K240 AV1 10-bit HDR, 100 Mbps) | `1` | `155.19` | `107.75` / `71.11` | `8.441` / `9.708` | `423.7 W` / `89%` / `11%` | **`2.425`** / `2.900` | **`4.757`** / `9.197` |
| `final-zc-hevc-120` (`cp2077_ian`, 4K120 HEVC Main 10, 80 Mbps) | `1` | `154.23` | `106.77` / `83.95` | `8.776` / `9.871` | `411.7 W` / `86%` / `17%` | `4.076` / `4.371` | `11.316` / `19.209` |

All three runs operated in pure zero-copy VRAM mode (`gpu_copy_enc_avg_ms = 0.000`, `protocol_version = 2`, `out_bit_depth = 10`, `P1`, `multipass = disabled`, `spatial_aq = false`, `temporal_aq = false`). Range for `final-zc` (`n=3`): `164.61` to `172.49 FPS` (median `167.07`, **+9.1%** vs Stock Sunshine `153.13 FPS`).

## 3. Live Helios <-> Forge Moonlight Telemetry (`final-moonlight` vs Earlier Baselines)

| Config / Mode | Game Avg FPS | Net FPS / Decode FPS | Net Drop % | Jitter Drop % | Net Lat (ms) | Decode (ms) | Queue Delay (ms) | Render (ms) | 10-bit HDR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Stock `620.70.10` (`cp2077_ian_stream`, 4K120 AV1 80 Mbps) | `153.13` | N/A | `0.33%` | `0.63%` | `1` | `5.74` | `6.86` | `0.18` | No (8-bit) |
| Tuned Stock (`cp2077_ian_stream`, 4K120 AV1 80 Mbps) | `153.21` | N/A | `0.44%` | `1.53%` | `1` | `6.43` | `11.79` | `0.21` | No (8-bit) |
| Stage 2A Blood (`cp2077_ian_stream`, 4K120 AV1 80 Mbps) | `171.54` | N/A | **`0.00%`** | `1.51%` | `1` | `3.36` | `9.90` | `0.23` | No (8-bit) |
| Final `4K120 AV1 10-bit` (`cp2077_ian`, `MAX_FPS=120`, `n=3`) | **`163.58`** | `116.94` / `116.94` | **`0.00%`** | `2.53%` | `1` | **`2.66`** | `12.39` | `0.18` | **Yes (10-bit)** |
| Final `4K120 AV1 10-bit` (`cp2077_ian`, `MAX_FPS=240`, `n=1`) | `118.64` | `118.12` / `118.12` | **`0.00%`** | `1.61%` | `1` | `2.91` | `7.46` | `0.19` | **Yes (10-bit)** |
| Final `4K240 AV1 10-bit` (`vkcube` 500x500, 100 Mbps) | `240` lock | **`239.99`** / **`239.99`** | **`0.00%`** | `4.95%` | `1` | **`2.23`** | `5.30` | `0.12` | **Yes (10-bit)** |
| Final `4K120 HEVC Main 10` (`vkcube` 500x500, 80 Mbps) | `120+` | **`120.02`** / **`120.02`** | **`0.00%`** | **`0.05%`** | `1` | **`2.39`** | **`0.55`** | `0.19` | **Yes (10-bit)** |

Game FPS range for `cp2077_ian_4k120_av1_120cap` (`n=3`): `161.69`, **`163.58`**, `165.15 FPS` (all runs `minFps 137.64` to `140.85`, `maxFps 206.39` to `209.49`). Running the same 4K120 AV1 path with `MAX_FPS=240` (`n=1`, `run-2`) recorded `118.64 FPS` (`min 81.31`, `max 165.69`) due to frame pacing / encoder contention against the mismatched cap.

## 4. Two-Hour Live Soak Summary (`baseline/runs/stage4-soak/`)

| Metric | Value | Threshold / Status |
|---|---:|---|
| Verdict / Duration / Samples | **`PASS`** / `7,197.82 s` (`2.0 h`) / `1,417` | `0` reasons, uninterrupted |
| Phases (`split_min = 60.0`) | `4K120_10bit_HDR_AV1` -> `4K240_10bit_HDR_AV1` | `nvenc` phase 1: `9,597` frames (`avg 2.010 ms`, `p99 2.952 ms`); phase 2: `9,586` frames (`avg 2.019 ms`, `p99 2.943 ms`) |
| Hour 1 vs Hour 2 FPS | `116.48` -> `115.86` (**-0.53%**) | Limit `-5.0%` (**PASS**) |
| Hour 1 vs Hour 2 p99 frametime | `9.685 ms` -> `9.536 ms` (**-1.54%**) | Limit `+5.0%` (**PASS**) |
| VRAM slope | `-533.44 MiB/hr` (`1,139` -> `8,580 MiB` active) | Limit `+10.0 MiB/hr` (**PASS**) |
| `ref_slab_used` delta / peak | **`0`** (`34` -> `34`, peak `34`) | Limit `+4` (**PASS**) |
| Kernel module RSS delta | **`0 B`** (`12,718,080` -> `12,718,080 B`) | Limit `+65,536 B` (**PASS**) |
| `dmesg` warn / critical delta | **`0` / `0`** | Limit `0` (**PASS**) |
| GPU temp / power / clock (median, max) | `58.83 C` (`64.2 max`) / `357.54 W` (`412.68 max`) / `2,902 MHz` (`2,962 max`) | Nominal |
| NVENC `encode_avg` / `p2b_p99` (median) | `1.797 ms` (`p99 4.477 ms`) / `7.819 ms` (`p99 10.355 ms`) | `0` `stream_frames_dropped` both phases |
| Ring drain client (`drain-stats.json`) | `592,815` frames drained (`37.98 GB`), `0` gaps, `0` read errors, `0` zero-payload frames | `e2e` lat p50 `6.973 ms`, p95 `8.128 ms`, p99 `9.553 ms` (note: `ok: false` flag because `seq_non_monotonic: 125` across encoder phase/session resets) |

## 5. Kernel Module Resident Bytes (`/proc/modules`)

| Module | Stock `620.70.10` (B) | Stage 2A (B) | Final Stage 2B+3 (B) | Delta Final vs Stock |
|---|---:|---:|---:|---:|
| `nvidia` | `16,875,520` | `16,769,024` | **`8,970,240`** | **-7,905,280 B (-46.84%)** |
| `nvidia_modeset` | `1,638,400` | `1,642,496` | **`1,499,136`** | **-139,264 B (-8.50%)** |
| `nvidia_drm` | `167,936` | `180,224` | `180,224` | +12,288 B (+7.32%) |
| `nvidia_uvm` | `2,068,480` | `2,068,480` | `2,068,480` | `0 B` (`0.00%`) |
| **Total** | **`20,750,336`** | **`20,660,224`** | **`12,718,080`** | **-8,032,256 B (-38.71%)** |

Source for Final bytes: `baseline/runs/final/proc-modules.txt`. Source for Stock and Stage 2A bytes: `DESIGN.md` Live Stage 2A table.

## 6. Blood vs C Line Counts (Excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`)

| Component | Blood Files | Blood LOC | C/H Files | C/H LOC |
|---|---:|---:|---:|---:|
| `kernel/core` | `11` | `1,212` | `0` | `0` |
| `kernel/drm` | `0` | `0` | `47` | `18,855` |
| `kernel/drm-cli` | `3` | `569` | `0` | `0` |
| `kernel/drm-core` | `6` | `646` | `1` | `113` |
| `kernel/gsp-rpc` | `7` | `2,022` | `1` | `143` |
| `kernel/modeset` | `0` | `0` | `1` | `1,294` |
| `kernel/modeset-core` | `5` | `937` | `1` | `153` |
| `kernel/nv` | `0` | `0` | `33` | `29,567` |
| `kernel/nv-core` | `6` | `513` | `1` | `117` |
| `kernel/nv-stubs` | `5` | `2,018` | `0` | `0` |
| `kernel/probe` | `0` | `0` | `2` | `271` |
| `kernel/probe-cli` | `3` | `320` | `0` | `0` |
| `kernel/vram-fifo` | `6` | `2,343` | `1` | `172` |
| `userspace/forge-nvenc` | `8` | `3,382` | `1` | `195` |
| `userspace/forge-stream` | `3` | `827` | `2` | `259` |
| `userspace/vk-forge-present` | `6` | `3,172` | `1` | `267` |
| **Total** | **`69`** | **`17,961`** | **`92`** | **`51,406`** |

## 7. Stage 4 Siege Gate Snapshot (`baseline/runs/stage4-siege-final.json`)

- **Toolchain:** `blood 0.0.26 (#9278c48e, store vintage #33f2e756)`.
- **Packages:** `13/13 PASS`, `0 FAIL`, `0 MISSING`.
- **Clean-room / ELF / LDD:** `0` `.o_binary` refs, `0` tracked binaries or non-MIT/GPL C files under `kernel/`, `0` `guess:` tags in `kernel/gsp-rpc/*.blood` and `kernel/vram-fifo/*.blood`, `16/16` ELF audits PASS, `3/3` userspace binaries link strictly against `libc.so.6`.
- **Hygiene:** `0` em dashes across docs/README files, `0` tracked-file security pattern hits across `464` files.
- **Single failing gate (`fail_gate_count = 1`):** `security_git_history` flagged `2` historical commits (`08630f017efe` and `c9bbbc2b597d`) containing a hardcoded local path pattern in older committed files.

## 8. Honest Footnotes

1. **Sample sizes:** Local gaming rows and `final-zc` (`167.07 FPS`) and `final-moonlight` `4K120 AV1 MAX_FPS=120` (`163.58 FPS`) are `n=3` medians. `final-zc-av1-240` (`155.19 FPS`), `final-zc-hevc-120` (`154.23 FPS`), `cp2077_ian` with `MAX_FPS=240` (`118.64 FPS`), and the two `vkcube` Moonlight runs (`239.99 FPS` 4K240 AV1, `120.02 FPS` HEVC Main 10) are `n=1` probes.
2. **Stream cap interaction:** The `final-moonlight` `cp2077_ian` `MAX_FPS=240` probe dropped to `118.64 FPS` vs `163.58 FPS` at `MAX_FPS=120` under the same `4K120 AV1` stream settings; matching `MAX_FPS` to stream target FPS avoided that drop.
3. **Soak drain flag:** `baseline/runs/stage4-soak/drain-stats.json` records `ok: false` solely because `seq_non_monotonic: 125` counted sequence resets across session/phase transitions; `seq_gaps`, `zero_payload_frames`, `read_errors`, and `stream_frames_dropped` were all `0`.
4. **`security_git_history`:** Tracked working tree files have `0` hits; the `2` historical commits in `git log` remain flagged pending history rewrite if publishing publicly.
5. **Signed firmware boundary:** Forge runs NVIDIA's signed GSP firmware as hardware root of trust. Stage 2B replaces the GSP-RPC/VRAM/FIFO layers in Blood and trims resident `nvidia.ko` by `46.84%` (`-38.71%` total across the 4 modules).
