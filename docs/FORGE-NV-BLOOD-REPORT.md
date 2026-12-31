# forge-nv-blood: Full Engineering Report (Stages 0 to 4, Post-Audit Revision)

**Creators:** Ian Miles and Antigravity
**Date:** December 31, 2026 (audit revision January 1, 2027)
**Repository:** https://github.com/nullstate-io/forge-nv-blood
**Target Hardware:** AMD Ryzen 9 9950X3D (16c/32t, dual CCD), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, PCI `0000:01:00.0`, `10de:2b85`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`.
**Toolchains:** Benchmarks ran on Blood `0.0.26` (`#9278c48e`, store vintage `#33f2e756`); the post-audit repository builds and verifies on Blood `0.0.28` (`#de7e0ab5`, store vintage `#b6a0044a`).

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
- **`cp2077_ian` (4K DLSS) regression vs Tuned Stock:** Final ran at `600 W` with CCD1 pinning, matching Tuned Stock. Against Tuned Stock, Final is **`-8.0%` on average** (`166.44 [159.48 to 172.52]` vs `180.95 [162.30 to 181.13]`, overlapping ranges) and **`-12.1%` on 0.1% low** (`73.52 [69.24 to 74.84]` vs `83.64 [82.36 to 90.84]`, **no overlap**). Against Stock (`83.01 [71.87 to 93.70]`), Final's 0.1% low is `-11.4%` inside Stock's wide range.
- **No measurable gain in other local games:** `e33_traversal` ranges overlap completely across Stock, Tuned Stock, and Final (`p99` delta `0.06 ms`). `cp2077_1080p_low` avg is `+2.6%` above Tuned Stock outside spread, while its 0.1% low is `-23.8%` below Tuned Stock with high variance (`84.83` to `119.30`, overlapping Tuned `95.98` to `128.30`). `vkcube_present_immediate` avg is `-2.4%` vs Stock (outside spread) and `+13.6%` vs Tuned Stock (`vblank=Y`). `vkcube_present_fifo` 0.1% low (`158.35`) is `-10.9%` vs Stock (`177.81`) and `-8.3%` vs Tuned (`172.76`), within overlapping spread.
- **System-wide `kmalloc` grew `+3.634 MiB/h` during the 2-hour soak:** Active `kmalloc` rose from `208.6 MiB` to `231.8 MiB` (`kmalloc_slope_mib_hr: 3.634`, system-wide, not attributed to a specific subsystem). Static `/proc/modules` size (`0 B` delta) does not measure runtime kernel leaks.
- **`"Flip event timeout on head 0"` resolved after removing the candidate gates (0 occurrences across 2 clean reloads and a CP2077 gameplay smoke):** Appeared in `dmesg` after 3 of 3 loads of the forge-built modules and 0 of 3 stock loads (`nvidia-drm-modeset.c:846`), plus one unattributed Xid 109 (`CTX SWITCH TIMEOUT`) and `"Idling display engine timed out"`. Bisection between pruned NVKMS, the modeset shim, and `nvidia.ko` is pending.
- **4K240 AV1 and 4K120 HEVC Moonlight probes did not use the Blood capture path:** Sunshine's journal shows `Screencasting with NvFBC` (no `zero-copy bypass ACTIVE`) because the `500x500` `vkcube` producer did not match the 4K stream. Those runs reflect patched Sunshine's NvFBC + CUDA P010 conversion path only.
- **No native 10-bit HDR capture:** All live `nvenc*.json` records show `input_fmt: ARGB` (8-bit SDR from Xorg, `ms_hdr_enabled=0`). `zerocopy.blood` forces `is_hdr` whenever `out_bd >= 10`, producing an 8-bit SDR picture with BT.2020/PQ (HDR10) tags inside a 10-bit bitstream. Raw decode luma (`p99=170`, `max=222`) confirms SDR values; behavior on an HDR panel has not been tested.
- **Stage 2A `+12.0%` (`171.54 FPS`) streaming figure retracted:** The three Stage 2A stream folders mixed 18:19 MangoHud CSVs (`metrics.json`) with 20:07 rerun metadata and Moonlight logs. The rerun's own MangoHud median is **`159.80 FPS [143.98 to 160.05]`** (`+4.4%` vs Stock `153.13`), in-game `157.88 [143.79 to 157.94]`, and Stage 2A Sunshine ran with `CAP_SYS_NICE` while Stock and Tuned Stock both failed `setpriority`.
- **Inactive host AI services:** During `/tmp/stage4-runtime-smoke.json` (not committed), `llama-server` (`llama.cpp`), `ComfyUI`, `kino-upscaler`, and `media-api` were inactive (`verify_forge`: `47 PASS, 5 WARN, 13 FAIL`), so co-resident AI services were not exercised on the Final driver.
- **Siege gate `security_git_history` (`FAIL`):** `baseline/runs/stage4-siege-final.json` reports `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`) due to 2 pre-sanitization commits containing a non-secret macOS home-directory path.

## Final Benchmark Comparison (`n=3` Medians `[min to max]`)

Benchmarks ran on the Blood `0.0.26` build with tuned settings (`600 W`, CCD1 pinned). Same tool on both sides of every row. Percentile method: averages and lows reproduce exactly from MangoHud CSVs via `bench/frametimes.py`; `p99`/`p99.9` use linear interpolation (reproducing within ~`0.1 ms` of `metrics.json`).

| Workload (MangoHud unless noted) | Stock (500 W, unpinned) | Tuned Stock (600 W, pinned) | Final (600 W, pinned) | Final vs Stock | Final vs Tuned Stock |
| --- | ---: | ---: | ---: | --- | --- |
| `doom_tda_bench` (built-in JSON avg) | `94.80` (`n=2`: `94.74, 94.85`) | not measured (JSON) | **`99.61`** `[99.42 to 99.90]` | **+5.1%**, outside spread (500 W vs 600 W) | unknown (MangoHud: Tuned `+2.3%`) |
| `doom_tda_bench` (JSON 1% / 0.1% low) | `71.41 / 64.86` (02:58 run) | not measured | `76.82 / 70.94` | `+7.6% / +9.4%` | unknown |
| `cp2077_ian` (4K DLSS avg) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | `166.44` `[159.48 to 172.52]` | `+0.2%`, no measurable change | **`-8.0%`**, ranges overlap |
| `cp2077_ian` (4K DLSS 0.1% low) | `83.01` `[71.87 to 93.70]` | `83.64` `[82.36 to 90.84]` | **`73.52`** `[69.24 to 74.84]` | `-11.4%`, no measurable change | **`-12.1%` regression (no overlap)** |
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
- **Userspace open items from Audit 1:** Known items tracked for follow-up include binary-semaphore reuse on overwritten mailbox slots and fixed 8-slot instance/device tables in `vk-forge-present`, producer-side `SO_PEERCRED` check on `/tmp/forge-present.sock`, and `CAP_SYS_NICE` / `secure_getenv` hardening in `userspace/sunshine-patch/forge-blood-hdr10.patch`.
