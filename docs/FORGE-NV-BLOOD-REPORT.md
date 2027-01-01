# forge-nv-blood: Full Engineering Report (Stages 0 to 4, Post-Audit Revision)

**Creators:** Ian Miles and Antigravity
**Date:** December 31, 2026 (audit revision January 1, 2027)
**Repository:** https://github.com/nullstate-io/forge-nv-blood
**Target Hardware:** AMD Ryzen 9 9950X3D (16c/32t, dual CCD), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, PCI `0000:01:00.0`, `10de:2b85`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`.
**Toolchains:** Main benchmark matrix ran on Blood `0.0.26` (`#9278c48e`, store vintage `#33f2e756`); the post-audit repository and the quiet-host `cp2077_ian` rerun (`final-cp2077-quiet`) run and verify on Blood `0.0.28` (`#de7e0ab5`, store vintage `#b6a0044a`).

## Executive Summary

`forge-nv-blood` is a pruned, source-built NVIDIA `620.70.10` open Linux GPU driver for a single RTX 5090 workstation paired with small Ring-0 Blood modules (observer hooks, opt-in policies, refcount slab, and dead-code stubs) and a pure-Blood userspace Vulkan capture, direct NVENC encode, and shared-memory streaming stack. It keeps strict `620.70.10` kernel and userspace ABI compatibility (`102/102` symbol CRCs match stock `620.70.10`), so Vulkan 1.4, Proton/DXVK/VKD3D-Proton, CUDA 13.5, and NVENC work unchanged.

Stock Ubuntu `nvidia-dkms-open` (`Dual MIT/GPL`) already ships NVIDIA's open RM, precompiled into `nv-kernel.o_binary` and `nv-modeset-kernel.o_binary`. Stage 2B replaces those precompiled objects by building `nv-kernel.o_shipped` and `nv-modeset-kernel.o_shipped` directly from pinned upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10` with non-GB202 code pruned (`207` files, `545,775` lines removed, of which `432,365` lines are `59` generated `g_bindata_*.c` firmware data files). That pruning cuts loaded `/proc/modules` image size from `20,750,336 B` to `12,718,080 B` (`-38.7%` on `0.0.26`; `12,775,424 B` / `-38.4%` on `0.0.28`). Over 99% of kernel runtime behavior remains NVIDIA's open C (`Blood` `.text` is `33,636 B` out of `4,838,658 B`, or `0.70%`; `0.41%` without stubs).

## What Holds Up vs Regressions

### Measured Wins
- **ABI parity:** `scripts/verify-symvers-crc.py` passes `102/102` symbol CRCs (`nvidia_get_rm_ops=0x076341e1`, `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*`, `8/8` `nvKmsKapi*`).
- **38.7% smaller kernel module image (`/proc/modules`):** `nvidia.ko` fell from `16,875,520 B` to `8,970,240 B` (`-46.8%`, `9,019,392 B` on `0.0.28`); total 4-module image fell from `20,750,336 B` to `12,718,080 B` (`-38.7%`; `12,775,424 B` on `0.0.28`). `nv-kernel` `.text` dropped from `14,301,710 B` to `6,582,290 B` (`-54%`). Note: `/proc/modules` reports static module image size, not runtime heap, and Stock `20,750,336 B` comes from the `DESIGN.md` table (no raw stock `/proc/modules` capture is committed).
- **Blood capture cuts streaming's in-game FPS cost from ~10% to under 1%:** In Cyberpunk 2077's built-in 4K benchmark (`summary.json`, `n=3` medians) while streaming 4K120 AV1 (80 Mbps) to Helios Moonlight, Final (`FORGE_PRESENT_MAX_FPS=120`) held **`163.58 FPS [161.69 to 165.15]`** (vs `164.08` unstreamed, `-0.3%` cost), compared to Stock **`148.51 FPS [146.67 to 148.63]`** (vs `164.40` unstreamed, `-9.7%` cost) and Tuned Stock **`151.69 FPS [151.12 to 159.51]`**. That is **`+10.1%` vs Stock** and **`+7.8%` vs Tuned Stock**, outside spread on both. Caveat: the Blood capture bypass was active for ~`73%` of that session (~`236 s` of ~`322 s`), with patched Sunshine falling back to NvFBC between benchmark loops.
- **DOOM: The Dark Ages vs 500 W Stock:** Same-tool built-in `m2_hebeth` JSON averaged **`99.61 FPS [99.42 to 99.90]`** (`n=3`) vs Stock **`94.80 FPS`** (`94.74, 94.85`, `n=2`), **`+5.1%`** outside spread (1% low `71.41` to `76.82`, 0.1% low `64.86` to `70.94`). Caveats: Stock ran capped at `500 W` while Final ran at `600 W`, no Tuned Stock built-in JSON exists (MangoHud showed Tuned Stock already gained `+2.3%` over Stock from the `600 W` cap), and an earlier `+5.2%` figure mixed Final JSON (`99.61`) with Stock MangoHud (`94.72`).
- **2-hour local soak (`baseline/runs/stage4-soak/summary.json`):** **PASS**. `7,197.82 s` (`1,417` samples), `592,815` frames / `37.98 GB` drained locally (`skip_moonlight: true`) across 126 benchmark loops, `0` sequence gaps, `0` read errors, `0` Xids, `0` `dmesg` warn/crit delta, `0` growth in Blood's fixed `ref_slab` (`34` to `34`), Hour 1 to Hour 2 FPS `-0.53%`, p99 `-1.54%`.

### Regressions, Caveats, and Dead Ends
- **`cp2077_ian` (4K DLSS) quiet-host `0.0.28` rerun vs earlier busy-host `0.0.26` regression:** Final ran at `600 W` with CCD1 pinning, matching Tuned Stock. On the earlier busy-host `0.0.26` `final` run, Final was **`-8.0%` on average** (`166.44 [159.48 to 172.52]` vs `180.95 [162.30 to 181.13]`, overlapping ranges) and **`-12.1%` on 0.1% low** (`73.52 [69.24 to 74.84]` vs `83.64 [82.36 to 90.84]`, **no overlap**; `-11.4%` vs Stock `83.01 [71.87 to 93.70]` inside Stock's wide range). On a quiet-host rerun on the fixed Blood `0.0.28` driver (`baseline/runs/final-cp2077-quiet/`, `n=3`, Forge idle `load 0.81, 1.24, 1.44`, GPU `0%`, `668 MiB` VRAM, `P0`, PCIe Gen 5 x16, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active: `RelaxedOrdering=1`, `InitializeSystemMemoryAllocations=0`, `GpuFirmwareLogs=0`, `DynamicPowerManagement=3`, `0` `dmesg` flip-timeout/Xid/warning lines, `3840x2160`, `DLSS Q0`, `FG=False`, `vsync=False`), MangoHud median rose **`+4.9%`** (`+8.15 FPS`) to **`174.59 FPS`** (`[157.15 to 176.57]`; `warmup-0` `176.15`, `run-1` `176.57`, `run-2` `174.59`, `run-3` `157.15` at `84%` GPU util), 1% low reached **`115.39 FPS`** (`[107.29 to 117.33]`, highest of all 5 stacks, `+5.39` vs busy-host `110.00`), 0.1% low climbed to **`79.74 FPS`** (`[65.41 to 83.09]`, `+6.22` vs `73.52`), p99 tightened to **`7.732 ms`** (`[7.514 to 8.674]`, lowest of all 5 stacks, `-0.469 ms` vs `8.201 ms`; p99.9 `9.777 ms` `[8.922 to 10.853]`), in-game `summary.json` median rose to **`166.86 FPS`** (`[166.86, 168.75, 158.96]` vs busy-host `164.08`), and GPU medians were `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C`. Compared against Tuned Stock (`180.95`, 1% `111.83`, 0.1% `83.64`, p99 `8.179 ms`, game `175.17`), that is `-3.5%` median, `1% +3.2%`, `0.1% -4.7%`, `p99 -5.5%`, and in-game `-4.7%`; against Stock (`166.17`, 1% `112.31`, 0.1% `83.01`, p99 `8.258 ms`, game `164.40`), it is `+5.1%` median, `1% +2.7%`, `0.1% -3.9%`, `p99 -6.4%`. Because `n=3` spreads overlap completely (`[157.15 to 176.57]` vs `[162.30 to 181.13]`), the quiet-host rerun shows **no measurable difference vs Tuned Stock**; the earlier busy-host `166.44` run remains documented alongside it.
- **No measurable gain in other local games:** `e33_traversal` ranges overlap completely across Stock, Tuned Stock, and Final (`p99` delta `0.06 ms`). `cp2077_1080p_low` avg is `+2.6%` above Tuned Stock outside spread, while its 0.1% low is `-23.8%` below Tuned Stock with high variance (`84.83` to `119.30`, overlapping Tuned `95.98` to `128.30`). `vkcube_present_immediate` avg is `-2.4%` vs Stock (outside spread) and `+13.6%` vs Tuned Stock (`vblank=Y`). `vkcube_present_fifo` 0.1% low (`158.35`) is `-10.9%` vs Stock (`177.81`) and `-8.3%` vs Tuned (`172.76`), within overlapping spread.
- **System-wide `kmalloc` grew `+3.634 MiB/h` during the 2-hour soak:** Active `kmalloc` rose from `208.6 MiB` to `231.8 MiB` (`kmalloc_slope_mib_hr: 3.634`, system-wide, not attributed to a specific subsystem). Static `/proc/modules` size (`0 B` delta) does not measure runtime kernel leaks.
- **`"Flip event timeout on head 0"` resolved after removing the candidate gates (0 occurrences across 2 clean reloads and a CP2077 gameplay smoke):** Appeared in `dmesg` after 3 of 3 loads of the forge-built modules and 0 of 3 stock loads (`nvidia-drm-modeset.c:846`), plus one unattributed Xid 109 (`CTX SWITCH TIMEOUT`) and `"Idling display engine timed out"`. Bisection between pruned NVKMS, the modeset shim, and `nvidia.ko` is pending.
- **4K240 AV1 and 4K120 HEVC Moonlight probes did not use the Blood capture path:** Sunshine's journal shows `Screencasting with NvFBC` (no `zero-copy bypass ACTIVE`) because the `500x500` `vkcube` producer did not match the 4K stream. Those runs reflect patched Sunshine's NvFBC + CUDA P010 conversion path only.
- **HDR10 capture requires opt-in Gamescope DRM-direct (historical Stage 3/4 Xorg `:0` runs were 8-bit SDR):** All earlier Stage 3/4 live `nvenc*.json` records on Xorg `:0` showed `input_fmt: ARGB` (8-bit SDR, `ms_hdr_enabled=0`), and pre-fix `zerocopy.blood` forced `is_hdr` whenever `out_bd >= 10` (raw decode luma `p99=170`, `max=222` confirmed SDR values inside BT.2020/PQ tags). Opt #3 subsequently fixed SDR 10-bit signaling (`bt709`, `hdr_active: false`, verified by `ffprobe`), and Opt #4 added opt-in Valve `gamescope 3.16.23.6` DRM-direct (`tune/forge-run-gamescope-drm.sh`), proving true 10-bit HDR10 PQ capture (`ABGR10`, `bt2020nc` / `smpte2084` / `bt2020`, `hdr_active: true`) at the cost of `-11.2 FPS` (`-6.0%`) in SDR vs Xorg `:0` (see dedicated Opt #3 and Opt #4 sections below).
- **Stage 2A `+12.0%` (`171.54 FPS`) streaming figure retracted:** The three Stage 2A stream folders mixed 18:19 MangoHud CSVs (`metrics.json`) with 20:07 rerun metadata and Moonlight logs. The rerun's own MangoHud median is **`159.80 FPS [143.98 to 160.05]`** (`+4.4%` vs Stock `153.13`), in-game `157.88 [143.79 to 157.94]`, and Stage 2A Sunshine ran with `CAP_SYS_NICE` while Stock and Tuned Stock both failed `setpriority`.
- **Inactive host AI services:** During `/tmp/stage4-runtime-smoke.json` (not committed), `llama-server` (`llama.cpp`), `ComfyUI`, `kino-upscaler`, and `media-api` were inactive (`verify_forge`: `47 PASS, 5 WARN, 13 FAIL`), so co-resident AI services were not exercised on the Final driver.
- **Siege gate `security_git_history` (`FAIL`):** `baseline/runs/stage4-siege-final.json` reports `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`) due to 2 pre-sanitization commits containing a non-secret macOS home-directory path.

## Final Benchmark Comparison (`n=3` Medians `[min to max]`)

Main matrix ran on the Blood `0.0.26` build with tuned settings (`600 W`, CCD1 pinned); the quiet-host `cp2077_ian` rerun (`final-cp2077-quiet`, `n=3`) ran on the fixed Blood `0.0.28` build (`600 W`, Tuned Stock opt-in `NVreg_*` params active) and is shown beside the earlier busy-host `final` run. Same tool on both sides of every row. Percentile method: averages and lows reproduce exactly from MangoHud CSVs via `bench/frametimes.py`; `p99`/`p99.9` use linear interpolation (reproducing within ~`0.1 ms` of `metrics.json`).

| Workload (MangoHud unless noted) | Stock (500 W, unpinned) | Tuned Stock (600 W, pinned) | Final (600 W, pinned) | Final vs Stock | Final vs Tuned Stock |
| --- | ---: | ---: | ---: | --- | --- |
| `doom_tda_bench` (built-in JSON avg) | `94.80` (`n=2`: `94.74, 94.85`) | not measured (JSON) | **`99.61`** `[99.42 to 99.90]` | **+5.1%**, outside spread (500 W vs 600 W) | unknown (MangoHud: Tuned `+2.3%`) |
| `doom_tda_bench` (JSON 1% / 0.1% low) | `71.41 / 64.86` (02:58 run) | not measured | `76.82 / 70.94` | `+7.6% / +9.4%` | unknown |
| `cp2077_ian` (4K DLSS avg, busy-host `0.0.26`) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | `166.44` `[159.48 to 172.52]` | `+0.2%`, no measurable change | **`-8.0%`**, ranges overlap |
| `cp2077_ian` (4K DLSS 0.1% low, busy-host `0.0.26`) | `83.01` `[71.87 to 93.70]` | `83.64` `[82.36 to 90.84]` | **`73.52`** `[69.24 to 74.84]` | `-11.4%`, no measurable change | **`-12.1%` regression (no overlap)** |
| `cp2077_ian` (4K DLSS avg, quiet-host `0.0.28` rerun) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | **`174.59`** `[157.15 to 176.57]` | `+5.1%` median, spreads overlap | `-3.5%`, **no measurable difference vs Tuned Stock** (spreads overlap) |
| `cp2077_ian` (4K DLSS 1% / 0.1% low, quiet `0.0.28`) | `112.31` / `83.01` `[71.87 to 93.70]` | `111.83` / `83.64` `[82.36 to 90.84]` | **`115.39`** `[107.29 to 117.33]` / **`79.74`** `[65.41 to 83.09]` | `1% +2.7%`, `0.1% -3.9%` (spreads overlap) | `1% +3.2%` (highest of 5 stacks), `0.1% -4.7%` (spreads overlap) |
| `cp2077_ian` (4K DLSS p99 ms, quiet `0.0.28`) | `8.258` `[8.074 to 8.422]` | `8.179` `[7.756 to 8.299]` | **`7.732`** `[7.514 to 8.674]` | `-6.4%` (lowest of 5 stacks; spreads overlap) | `-5.5%` (lowest of 5 stacks; spreads overlap) |
| `cp2077_ian` (4K DLSS in-game `summary.json`, quiet `0.0.28`) | `164.40` | `175.17` | **`166.86`** `[158.96 to 168.75]` | `+1.5%` median | `-4.7%` median (vs busy-host `final` `164.08`) |
| `cp2077_1080p_low` (avg) | `240.86` `[240.45 to 242.67]` | `236.47` `[236.09 to 240.15]` | `242.71` `[242.38 to 242.72]` | `+0.8%`, no measurable change | `+2.6%`, outside spread |
| `cp2077_1080p_low` (0.1% low) | `83.42` `[81.21 to 85.68]` | `118.18` `[95.98 to 128.30]` | `90.09` `[84.83 to 119.30]` | `+8.0%`, no measurable change | `-23.8%`, no measurable change (noisy) |
| `e33_traversal` (UE5 avg) | `97.61` `[97.36 to 98.20]` | `97.28` `[97.09 to 99.44]` | `98.45` `[97.37 to 98.92]` | `+0.9%`, no measurable change | `+1.2%`, no measurable change |
| `vkcube_present_immediate` (synthetic avg) | `26,538.58` `[26,085.84 to 26,867.65]` | `22,799.65` `[19,027.31 to 23,162.39]` | `25,911.61` `[25,880.77 to 25,973.76]` | **`-2.4%`**, outside spread | `+13.6%`, outside spread |
| `vkcube_present_fifo` (0.1% low) | `177.81` `[164.22 to 178.85]` | `172.76` `[168.46 to 186.53]` | `158.35` `[158.33 to 178.80]` | `-10.9%`, no measurable change | `-8.3%`, no measurable change |

## Kernel Module Image Footprint (`/proc/modules`) & Code Composition

| Module | Stock `620.70.10` (B) | Final `0.0.26` (B) | Live `0.0.28` (B) | Final `0.0.26` vs Stock |
| --- | ---: | ---: | ---: | ---: |
| `nvidia.ko` | `16,875,520` | `8,970,240` | `9,019,392` | `-46.84%` |
| `nvidia_modeset.ko` | `1,638,400` | `1,499,136` | `1,507,328` | `-8.50%` |
| `nvidia_drm.ko` | `167,936` | `180,224` | `180,224` | `+7.32%` |
| `nvidia_uvm.ko` (stock) | `2,068,480` | `2,068,480` | `2,068,480` | `0.00%` |
| **Total image size** | **`20,750,336`** | **`12,718,080`** | **`12,775,424`** | **`-38.71%`** |

- **Pruned upstream RM breakdown (`prune-stats.json`):** `545,775` lines across `207` files removed from `src/nvidia`: `59` generated `g_bindata_*.c` firmware data files (`432,365` lines), `71` `nvswitch` files (`83,586` lines), `49` `libspdm` files (`23,667` lines), `26` zero-byte GC files (`5,751` lines), `1` `sli` file (`306` lines), and `1` `tegra` file (`100` lines).
- **Blood vs C breakdown:** Tracked repository counts (excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`, `tools/blood-kbuild/`) are **`17,961` Blood LOC (`69` files)** vs **`51,406` C/H LOC (`92` files)**, of which ~`48,400` LOC are NVIDIA's MIT/Dual-MIT-GPL `kernel-open` interface files copied and modified under `kernel/nv/` and `kernel/drm/`. Compiled Blood `.text` across the three `.ko` modules is `33,636 B` out of `4,838,658 B` (`0.70%`; `0.41%` without dead-code stubs).

## Streaming Results (`baseline/runs/final-moonlight/` & `final-zc/`)

### Live Moonlight 4K120 AV1 (80 Mbps, Cyberpunk 2077 `summary.json`, `n=3` medians)

| Config | Game FPS (`summary.json`) | Pipeline | Client Telemetry (whole-session avg) |
| --- | ---: | --- | --- |
| Stock `620.70.10` | `148.51` `[146.67 to 148.63]` | Sunshine NvFBC, 8-bit AV1 | `0.33%` net drops, `0.63%` jitter, `5.74 ms` decode, `6.86 ms` qdelay |
| Tuned Stock | `151.69` `[151.12 to 159.51]` | Sunshine NvFBC, 8-bit AV1 | `0.44%` net drops, `1.53%` jitter, `6.43 ms` decode, `11.79 ms` qdelay |
| Stage 2A (rerun) | `157.88` `[143.79 to 157.94]` | Sunshine NvFBC, 8-bit AV1 (`CAP_SYS_NICE`) | `0.00%` net drops, `1.51%` jitter, `3.36 ms` decode, `9.90 ms` qdelay |
| **Final (`MAX_FPS=120`)** | **`163.58`** `[161.69 to 165.15]` | Blood capture (~73% of session) + NvFBC fallback, 10-bit AV1 of SDR source | `0.00%` net drops, `2.53%` jitter, `2.66 ms` decode, `12.39 ms` qdelay |

- **120-cap NVENC counters (`nvenc-4k120-av1-120cap.json`):** `frames_published=9,172`, `frames_overwritten=24`, `frames_skipped_pace=7,464`, `stream_frames_written=9,148`, `stream_frames_dropped=0`, `1` forced IDR, encode avg `2.850 ms`, p99 `3.081 ms`. (An earlier draft misquoted `6,961 / 0 / 3,245 / 5,626`.)
- **Uncapped (`MAX_FPS=240`) session (`n=1`):** Bypass was active for only `83 s`, writing `332` frames before every frame dropped with a forced IDR (matching `16 MiB` ring capacity when not drained, also seen in `final/cp2077_ian_zc` with no client). The `118.64 FPS` figure is `n=1` (`run-1` and `run-3` have no `summary.json`), and root cause is not isolated.
- **4K240 AV1 (100 Mbps) and 4K120 HEVC Main 10 (80 Mbps) Moonlight runs:** Both ran patched Sunshine NvFBC + CUDA P010 conversion (`0.00%` net drops, `2.23 ms` and `2.39 ms` Mac client decode) rather than the Blood capture path, because the producer was a `500x500` `vkcube`.
- **`final-zc` (`167.07 FPS [164.61 to 172.49]`, `n=3`):** Capture and encode overhead test with no Moonlight client (`8,183` of `8,515` frames dropped in `/forge-stream-ring`); compare against `166.44` without capture (not against Stock streaming to a client).
- **Capture copy mechanics:** `vk-forge-present` executes one GPU-side `vkCmdCopyImage` per frame into one of three exportable linear VRAM images (`OPAQUE_FD` imported into CUDA, not DMA-BUF), with zero copies through host RAM and zero copies at the encoder (`gpu_copy_enc_avg_ms=0`).

## 2-Hour Live Forge Soak (`baseline/runs/stage4-soak/`)

- **Verdict:** **PASS** (`dry_run=false`, `interrupted=false`, `skip_moonlight=true`).
- **Window & workload:** `7,197.82 s` (`1,417` samples at `5.0 s`), one hour at `4K120` settings followed by one hour at `4K240` settings (one switch at 60 min), drained locally by a test reader (no network client) over 126 benchmark loops at ~`116 to 119 FPS` (`GPU util` median `68%`, power median `357.54 W`, max `412.68 W`, temp median `58.83 C`, max `64.2 C`, graphics clock median `2,902 MHz`).
- **Drain telemetry (`drain-stats.json`):** `592,815` frames, `37,983,706,807 B` (`37.98 GB`), `0` sequence gaps, `0` zero-payload frames, `0` read errors, `126` IDRs (`seq_non_monotonic=125` across 126 session resets triggered `ok: false` in `drain-stats.json`; `ring.frames_dropped_slow=0` covers the last session only).
- **Stability & memory:** `dmesg` `warn_delta=0`, `critical_delta=0`, `0` Xids; Hour 1 to Hour 2 FPS `-0.53%` (`116.48` to `115.86`), p99 `-1.54%` (`9.685 ms` to `9.536 ms`); static `/proc/modules` image `12,718,080 B` (`0 B` delta); fixed Blood `ref_slab` `34` to `34` (`0` delta); **system-wide `kmalloc` active memory grew `+3.634 MiB/h`** (`208.6 MiB` to `231.8 MiB`, unattributed).

## Audit Fixes Shipping in This Update (2027-01-01)

Following Audit 1 (code & safety) and Audit 2 (claims), the following fixes ship in the repository:

1. **User `NVreg_*` parameters win (C-1):** Deleted silent registry overrides so `kernel/nv/os-registry.c` has zero diff vs stock `620.70.10`. Upstream defaults apply when unset (including `InitializeSystemMemoryAllocations=1` and `EnablePCIERelaxedOrderingMode=0`); workstation tuned options are opt-in in `tune/forge-tuned.modprobe.conf.example`.
2. **Removed scanout-export ioctl `0x30` (H-1):** Removed `DRM_IOCTL_NVIDIA_FORGE_SCANOUT_EXPORT` (`0x30`, marked reserved) from `nvidia-drm` and `kernel/drm-cli`. Read-only `FLIP_STATS` (`0x31`) remains.
3. **Removed DRM vblank gate and fixed per-device state (H-2, L-6):** Restored `nv_drm_crtc_enable_vblank` to upstream and moved scanout ring and fence slab state into `struct nv_drm_device`.
4. **Unlinked `kernel/modeset-core` and cleaned up procfs telemetry (M-1, M-2):** Removed hard-coded monitor constants and synthetic `ms_*` fields (`/proc/driver/forge-nv-modeset` reports `set_mode_ok` and `flip_ok`). Under `/proc/driver/forge-nv/`: `stats` uses per-CPU (`local_irq_save`) counters plus atomic gauges (`ioctl_total`, `rm_control_calls`, `trigger_fifo_0x20800308_calls`, `rm_alloc_calls`, `rm_free_calls`, `bar1_mmaps`, `bar1_rejected`, `dmabuf_exports`, `irq_total`, `msix_vectors_pinned`, `kthreads_pinned`); `gsp_rpc` publishes `fsp_boot_ok`, `tx_cmds`, `rx_msgs`, `bad_mctp`, `last_tx_nvdm_type`, `last_rx_nvdm_type`, `bytes_tx`, `bytes_rx`, `fsp_scratch0..3`; `vram_fifo` publishes `tsg_allocs`, `ch_allocs`, `trigger_fifo_calls`.
5. **Restored all 17 upstream `nvidia-modeset` parameters and narrowed ioctl gate (M-3, M-5):** Upstream parameters and defaults restored (`disable_vrr_memclk_switch=false`, `config_file`, etc.); `forge_nv_ms_validate_ioctl_cmd` performs size check only.
6. **Runtime BAR1, GB202 probe guard, opt-in CPU pinning, and trap/MSI-X hardening (M-1, L-1, L-8):** BAR1 window read from `pci_resource_start`/`len` at runtime; `nv-pci.c` enforces GB202 via `forge_nv_os_boot42_decode`; CPU pinning is opt-in and default off (`nvidia`: `forge_affinity_cpus=<cpulist>`; `nvidia-modeset` and `nvidia-drm`: `forge_ccd1_affinity=1`); `forge_nv_kernel_trap` in `nvidia.ko` uses `WARN_ONCE` + `pr_err_ratelimited` (`--trap-mode return`, `0` `ud2`); MSI-X affinity hints are cleared on `nv_start_device` failure.
7. **Safety, smoke, and `blood-kbuild` fixes (H-3, M-6, L-4, L-5, L-7):** Fixed `safety/rollback.sh` to unload custom `nvidia*` modules and verify stock reload; fixed `scripts/stage4-runtime-smoke.sh` to run kernel log checks with privileges, fail closed, and separate driver checks from host services; upgraded default toolchain to Blood `0.0.28` with tightened `tools/blood-kbuild` ELF, bridge-symbol, and frame-size verification.

## Additional Honest Caveats

- **Signed firmware boundary:** NVIDIA's signed GSP/ucode firmware blobs remain the hardware root of trust on `GB202`.
- **Host kernel debug config:** Ubuntu `7.0.0-44-generic` runs with `CONFIG_KASAN=n`, no `CONFIG_LOCKDEP` (`PROVE_LOCKING=n`), and `CONFIG_DEBUG_ATOMIC_SLEEP=n`.
- **Suspend untested:** `sleep.target=masked` on Forge; S3/s2idle suspend/resume was not tested.
- **Raw artifacts:** Summaries (`aggregate.json`, `FINAL-BENCH-TABLE.md`, `summary.json`, `stage4-siege-final.json`) are committed; full raw MangoHud CSVs (`359` on Forge vs `6` tracked), DOOM raw JSONs, and Moonlight logs are not all tracked in git.
- **Userspace open items from Audit 1:** Binary-semaphore reuse on overwritten mailbox slots (M-8) is now resolved by Opt #3's Option B strict 1:1 signaling (`0` overwrites). Remaining open items tracked for follow-up are fixed 8-slot instance/device tables (M-9) and producer-side `SO_PEERCRED` verification on `/tmp/forge-present.sock` (M-10) in `vk-forge-present`, plus `CAP_SYS_NICE` / `secure_getenv` hardening in `userspace/sunshine-patch/forge-blood-hdr10.patch`.

## Optimization #3: Capture Deadlock/Tagging Fixes and Async Copy Engine A/B (Layer A+B)

This section is **strictly separate** from the stock-clock driver comparison tables above. All Opt #3 userspace updates compile and pass on Blood `0.0.28` with `libc.so.6` only (`vk-forge-present`: `19/19` unit tests pass, `test_v2_mailbox_stress.py` PASS; `forge-nvenc`: `13/13` unit tests pass).

### Userspace Fixes Shipped
- **Inert-by-default Steam/Proton layer discovery:** Installed `~/.local/share/vulkan/implicit_layer.d/VkLayer_forge_present.json` (`enable_environment: FORGE_PRESENT_CAPTURE=1`, `PRESSURE_VESSEL_FILESYSTEMS_RO`) so Steam/Proton games inside `srt-bwrap` discover `VK_LAYER_FORGE_present` cleanly without enabling capture by default.
- **Option B strict 1:1 semaphore deadlock fix (`userspace/vk-forge-present/export_bridge.blood`):** Live `/proc/<nvp>/fd/5` mailbox dump plus `perf` proved that overwriting an unconsumed `OPAQUE_FD` binary semaphore (`ovr: 1`) deadlocked `cuStreamSynchronize` inside `libcuda.so` (even after testing a separate zero-CB drain submit, which timed out with `rc=124`). Treating an unconsumed `pending_slot` as busy (`frames_skipped_busy`) enforces a strict 1:1 Vulkan-signal to CUDA-wait invariant with max depth `<= 1` and `0` overwrites. Verified with `vkcube --width 1280 --height 720 --c 600` at `FORGE_PRESENT_MAX_FPS=0` (`rc=0`, `200` frames, `0` overwrites, `102` busy skips, `0.525 ms` avg encode) and `SIGKILL` reconnect (`c1: 279`, `c2: 132`, `0` overwrites).
- **10-bit HDR10 vs 10-bit SDR tagging fix (`userspace/forge-nvenc/config.blood`, `zerocopy.blood`, `main.blood`):** Replaced `is_hdr = out_bd >= 10u32 || hdr_from_init` with `resolve_stream_hdr_mode` (`is_hdr = hdr_from_init && out_bd >= 10u32`) and `validate_zc_profile`, added `FMT_ARGB10` to `validate_hdr_profile`, and added `in_bd`, `out_bd`, `hdr_active`, `color_primaries`, `transfer`, and `matrix_coeffs` to `ZcResult` and `zc_json`. Verified live with `ffprobe`: SDR `--out-bd 10` now outputs `yuv420p10le`, `color_space=bt709`, `color_transfer=bt709`, `color_primaries=bt709`, `hdr_active: false` (never fake PQ/BT.2020).
- **`POLLHUP` reconnect fix (`userspace/forge-nvenc/zerocopy.blood`):** Added `ipc_poll_fd(cfd, 0)` in the idle wait loop so `forge-nvenc --reconnect` detects killed clients (`SIGTERM`/`SIGKILL`) immediately instead of blocking on `evfd` forever.
- **Dedicated Copy Engine (`queueFamily 1`) offload (`FORGE_PRESENT_ASYNC_TRANSFER`):** Implemented exclusive non-graphics queue injection (`queueFamily 1` dedicated CE, family `2` async compute fallback), `CONCURRENT` swapchain sharing with automatic `EXCLUSIVE` retry fallback, and transfer-safe zero-access barriers (`stage=12 rc=1`, `stage=13 rc=1` verified live on RTX 5090). **Defaults to `0`** (`=1` opt-in).

### Live CP2077 Capture A/B (`cp2077_ian`, Layer A+B Active)

`3840x2160`, Layer A+B active (CCD0 game, CCD1 capture, NVML OC `+325`/`+2500`), live AV1 `P1`, `aq=off`, `out_bd=10` SDR BT.709, `hdr_active=false`, `0` Xids, `0` ring drops, `0` overwrites:

| Configuration | `n` | MangoHud Median `[min to max]` | 1% / 0.1% Low | p99 ms | GPU / NVENC / Power | Encode & Pipeline Telemetry |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Reference: `final-ccd0-rebar-oc` (no capture) | `3` | `187.12` `[174.88 to 188.19]` | `117.16` / `78.49` | `7.563` | `97%` / `0%` / `488 W`, `3180 MHz` | Non-capturing Layer A+B reference |
| `final-legacy-gfx-240` (`async_tx=0`, `MAX_FPS=240`) | `3` | `176.99` `[175.99 to 179.10]` | `112.83` / `69.90` | `7.671` | `97%` / `15%` / `482.2 W` | `12,363` encoded, `encode_avg 2.774 ms`, `p2b_p50 10.202 ms`, `e2e_p50 10.440 ms`, `46,232` drained (`0` dropped, `0` overwrites) |
| `final-async-ce-240` (`async_tx=1`, `MAX_FPS=240`) | `1` | `174.02` (warmup `156.83`; `run-1`/`run-2` stalled at `1%` GPU) | `112.97` / `78.50` | `7.778` | `0` Xids | `12,334` encoded, `encode_avg 2.795 ms`, `p2b_p50 9.947 ms` (`-0.255 ms`), `e2e_p50 10.167 ms` (`-0.273 ms`), `22,252` drained (`0` dropped, `0` overwrites) |
| `final-async-ce-120` (`async_tx=1`, `MAX_FPS=120`) | `2` | `173.00` `[171.45 to 174.54]` (warmup `162.73`; `run-1` stalled) | `114.16` / `78.86` | `7.816` | `90%` / `10%` / `447.2 W` | `9,187` encoded, `encode_avg 2.803 ms`, `p2b_p50 10.012 ms`, `e2e_p50 10.052 ms`, `26,590` drained (`0` dropped, `0` overwrites) |

**Engineering takeaway:** Option B + `POLLHUP` + Layer A+B cut most of the old `118.6 FPS` penalty down to `-10.1 FPS` (`176.99` vs `187.12`). Dedicated CE offload trimmed `p2b_p50` by `0.25 ms` but was `3.0 FPS` slower and had `3/8` non-launch flakes, so `FORGE_PRESENT_ASYNC_TRANSFER` defaults to `0` (`=1` opt-in).

## Optimization #4: Valve `gamescope 3.16.23.6` DRM-Direct HDR10 Proof and SDR Benchmark

This section is **strictly separate** from the stock-clock driver comparison tables above.

### Installation & Opt-In Wrapper (`tune/forge-run-gamescope-drm.sh`)
- Installed `/usr/local/bin/gamescope` (`3.16.23.6`, no `cap_sys_nice`, static `wayland-server 1.23.1`, 1-line `wlr_shm.c` clamp to `wl_shm_interface.version` to match Ubuntu 24.04 system `libwayland-client 1.22.0`), `/usr/local/lib/x86_64-linux-gnu/libVkLayer_FROG_gamescope_wsi_x86_64.so`, and `/usr/local/share/vulkan/implicit_layer.d/VkLayer_FROG_gamescope_wsi.x86_64.json`.
- Default `greetd` Xorg `:0` desktop is untouched. Opt-in `tune/forge-run-gamescope-drm.sh` stops `greetd`, acquires `/dev/dri/card0` (`HDMI-A-1`, `AUS PA32UCDM`) at `3840x2160@240Hz` (`4.17 ms` refresh) with `--hdr-enabled --adaptive-sync --immediate-flips`, scopes `--capture` env vars to the nested child (`-- env ...`), and auto-restores `greetd` on exit (`0` Xids, `0` flip timeouts; note harmless gamescope `3.16.23.6` exit SEGV after primary child shuts down).

### True 10-Bit HDR10 End-to-End Capture Proof (`baseline/runs/final-gamescope-hdr10/nvenc.json`)
Cyberpunk 2077 (`HDRModes: "HDR10_PQ"`, `ENABLE_HDR_WSI=1 DXVK_HDR=1`; `UserSettings.json` backed up and restored byte-exact afterward) inside Gamescope DRM-direct:
- **Gamescope WSI:** `format: VK_FORMAT_A2B10G10R10_UNORM_PACK32`, `colorspace: VK_COLOR_SPACE_HDR10_ST2084_EXT`, `flip: true`.
- **`forge-nvenc`:** `input_fmt: "ABGR10"`, `in_bd: 10`, `out_bd: 10`, `hdr_active: true`, `color_primaries: 9`, `transfer: 16`, `matrix_coeffs: 9`, `480` frames, `0` overwrites, `0` busy skips, `encode_avg_ms: 1.861`, `encode_p50_ms: 1.850`, `encode_p99_ms: 2.347`, `p2b_avg_ms: 2.509`, `p2b_p50_ms: 2.418`, `gpu_copy_enc_avg_ms: 0.000`.
- **`ffprobe`:** `av1`, `Main`, `3840x2160`, `yuv420p10le`, `color_space=bt2020nc`, `color_transfer=smpte2084`, `color_primaries=bt2020`.
- **Visual verification:** Decoded frame was the dark CD PROJEKT RED PQ fade-in logo (visually verified, no banding or channel swap).

### Gamescope DRM-Direct vs Xorg `:0` SDR Benchmark (`baseline/runs/final-gamescope-drm-sdr/`)
`cp2077_ian`, Layer A+B active, Ian's original SDR settings, `n=3`, `0` Xids, `0` flip timeouts:

| Display Path (`n=3`, Layer A+B, SDR) | MangoHud Median `[min to max]` | 1% Low | 0.1% Low | p99 ms | GPU / Power / Clock | Delta vs Xorg `:0` |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Xorg `:0` (default) | `187.12` `[174.88 to 188.19]` | `117.16` | `78.49` | `7.563` | `97%` / `488 W` / `3180 MHz` | baseline |
| Gamescope DRM-direct (`3840x2160@240Hz`, VRR + immediate flips) | `175.92` `[172.35 to 177.63]` | `113.39` | `83.31` | `8.127` | `96%` / `500.1 W` / `3180 MHz` | `-11.2 FPS` (`-6.0%`), 0.1% `+4.82 FPS`, `+12 W` |

`warmup-0` hit `205.94` avg / `16.03` 1% due to shader warmup/menu transition and is excluded from the `n=3` median.

**Engineering takeaway:** Keep Xorg `:0` as default for maximum raw SDR FPS, and use opt-in `tune/forge-run-gamescope-drm.sh` whenever true 10-bit HDR10, VRR, or tighter 0.1% lows are desired.
