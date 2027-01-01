# Forge RTX 5090 Benchmark Table (Stock vs Tuned Stock vs Stage 2A vs Final Stage 2B+3)

Created by **Ian Miles** and **Antigravity**.

Hardware: AMD Ryzen 9 9950X3D (CCD0 V-Cache `0-7,16-23`, CCD1 frequency `8-15,24-31`), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, `10de:2b85`, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`, `ColorRange=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, driver ABI `620.70.10`.

**Methodology and fairness note:** The main matrix below ran on the Blood `0.0.26` build with tuned workstation settings (`600 W` power limit, CCD1 IRQ/kthread pinning), matching **Tuned Stock** rather than plain `500 W` unpinned **Stock**. A subsequent quiet-host `cp2077_ian` rerun (`final-cp2077-quiet`, `n=3`, `baseline/runs/final-cp2077-quiet/`) on the post-audit fixed Blood `0.0.28` driver (`600 W` cap, opt-in Tuned Stock `NVreg_*` params active) is reported alongside the earlier busy-host `0.0.26` `final` run (`166.44 FPS`) for full transparency. Compare Final against **both** Stock and Tuned Stock; **Final vs Tuned Stock** is the fair driver-to-driver comparison. Every row uses the **same measuring tool on both sides**, reports `n=3` medians with `[min to max]` spread unless noted, and labels differences inside overlapping run-to-run ranges as **no measurable change** (or **no measurable difference**). Averages and 1%/0.1% lows reproduce exactly from raw MangoHud CSVs via `bench/frametimes.py`; `p99`/`p99.9` use linear interpolation (within ~`0.1 ms` of `metrics.json`).

## 1. Local Gaming Matrix (`n=3` Medians `[min to max]`, MangoHud Unless Noted)

| Workload | Stock (500 W, unpinned) | Tuned Stock (600 W, pinned) | Stage 2A (600 W, pinned) | Final (600 W, pinned) | Final vs Stock | Final vs Tuned Stock |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `doom_tda_bench` (`m2_hebeth` JSON avg) | `94.80` (`n=2`: `94.74, 94.85`) | not measured (JSON) | `96.30` `[94.44 to 96.79]` | **`99.61`** `[99.42 to 99.90]` | **+5.1%**, outside spread (500 W vs 600 W) | unknown (MangoHud: Tuned `+2.3%` over Stock) |
| `doom_tda_bench` (JSON 1% / 0.1% low) | `71.41 / 64.86` (02:58 run) | not measured | `71.86 / 66.69` | `76.82 / 70.94` | `+7.6% / +9.4%` | unknown |
| `cp2077_ian` (4K DLSS avg, busy-host `0.0.26`) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | `167.33` `[160.47 to 177.76]` | `166.44` `[159.48 to 172.52]` | `+0.2%`, no measurable change | **`-8.0%`**, ranges overlap |
| `cp2077_ian` (4K DLSS 0.1% low, busy-host `0.0.26`) | `83.01` `[71.87 to 93.70]` | `83.64` `[82.36 to 90.84]` | `82.62` `[66.04 to 88.80]` | **`73.52`** `[69.24 to 74.84]` | `-11.4%`, no measurable change | **`-12.1%` regression (no overlap)** |
| `cp2077_ian` (4K DLSS avg, quiet-host `0.0.28` rerun) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | `167.33` `[160.47 to 177.76]` | **`174.59`** `[157.15 to 176.57]` | `+5.1%` median, spreads overlap | **`-3.5%`**, **no measurable difference vs Tuned Stock** (spreads overlap) |
| `cp2077_ian` (4K DLSS 1% low, quiet-host `0.0.28` rerun) | `112.31` `[108.97 to 114.12]` | `111.83` `[111.41 to 117.95]` | `109.72` `[108.65 to 110.94]` | **`115.39`** `[107.29 to 117.33]` | `+2.7%` (highest median of all 5 stacks; spreads overlap) | `+3.2%` (highest median of all 5 stacks; spreads overlap) |
| `cp2077_ian` (4K DLSS 0.1% low, quiet-host `0.0.28` rerun) | `83.01` `[71.87 to 93.70]` | `83.64` `[82.36 to 90.84]` | `82.62` `[66.04 to 88.80]` | **`79.74`** `[65.41 to 83.09]` | `-3.9%`, spreads overlap | `-4.7%` (down from `-12.1%`; spreads overlap) |
| `cp2077_ian` (4K DLSS p99 ms, quiet-host `0.0.28` rerun) | `8.258` `[8.074 to 8.422]` | `8.179` `[7.756 to 8.299]` | `8.239` `[8.173 to 8.310]` | **`7.732`** `[7.514 to 8.674]` | `-6.4%` (lowest median of all 5 stacks; spreads overlap) | `-5.5%` (lowest median of all 5 stacks; spreads overlap) |
| `cp2077_ian` (4K DLSS in-game `summary.json`, quiet `0.0.28`) | `164.40` | `175.17` | `n/a` | **`166.86`** `[158.96 to 168.75]` | `+1.5%` median | `-4.7%` median (vs busy-host `final` `164.08`) |
| `cp2077_1080p_low` (avg) | `240.86` `[240.45 to 242.67]` | `236.47` `[236.09 to 240.15]` | `237.03` `[236.13 to 238.75]` | `242.71` `[242.38 to 242.72]` | `+0.8%`, no measurable change | `+2.6%`, outside spread |
| `cp2077_1080p_low` (0.1% low) | `83.42` `[81.21 to 85.68]` | `118.18` `[95.98 to 128.30]` | `108.58` `[91.25 to 118.15]` | `90.09` `[84.83 to 119.30]` | `+8.0%`, no measurable change | `-23.8%`, no measurable change (noisy) |
| `e33_traversal` (UE5 avg) | `97.61` `[97.36 to 98.20]` | `97.28` `[97.09 to 99.44]` | `97.78` `[96.68 to 98.58]` | `98.45` `[97.37 to 98.92]` | `+0.9%`, no measurable change | `+1.2%`, no measurable change |
| `vkcube_present_immediate` (synthetic avg) | `26,538.58` `[26,085.84 to 26,867.65]` | `22,799.65` `[19,027.31 to 23,162.39]` | `23,083.39` `[20,625.09 to 24,226.77]` | `25,911.61` `[25,880.77 to 25,973.76]` | **`-2.4%`**, outside spread | `+13.6%`, outside spread |
| `vkcube_present_fifo` (4K240 avg / 0.1% low) | `240.01` / `177.81` `[164.22 to 178.85]` | `240.01` / `172.76` `[168.46 to 186.53]` | `240.01` / `176.74` `[166.84 to 186.75]` | `240.01` / `158.35` `[158.33 to 178.80]` | `-10.9%` 0.1% low, no measurable change | `-8.3%` 0.1% low, no measurable change |

Notes on local rows:
- **`final-cp2077-quiet` (`baseline/runs/final-cp2077-quiet/`, fixed Blood `0.0.28`):** Rerun on an idle Forge host (`load 0.81, 1.24, 1.44`, GPU `0%`, `668 MiB` VRAM, `P0`, PCIe Gen 5 x16, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active: `RelaxedOrdering=1`, `InitializeSystemMemoryAllocations=0`, `GpuFirmwareLogs=0`, `DynamicPowerManagement=3`, `0` `dmesg` flip-timeout/Xid/warning lines) at `3840x2160`, `DLSS Q0`, `FG=False`, `vsync=False`. Per-run MangoHud averages: `warmup-0` `176.15`, `run-1` `176.57`, `run-2` `174.59`, `run-3` `157.15` (at `84%` GPU util); p99.9 `9.777 ms` `[8.922 to 10.853]`; in-game `summary.json` runs `[166.86, 168.75, 158.96]` (median `166.86`); GPU medians `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C`. Compared against the earlier busy-host `final` run (`166.44`, 1% `110.00`, 0.1% `73.52`, p99 `8.201 ms`, game `164.08`), the quiet rerun gained `+4.9%` (`+8.15 FPS`), `+5.39` on 1% low, `+6.22` on 0.1% low, and `-0.469 ms` on p99. Because `n=3` spreads overlap completely with Tuned Stock (`[157.15 to 176.57]` vs `[162.30 to 181.13]`), the quiet rerun shows **no measurable difference vs Tuned Stock**.
- **`doom_tda_bench`:** Earlier drafts compared Final built-in JSON (`99.61`) against Stock MangoHud (`94.72`, `+5.2%`), which mixes tools. MangoHud `n=3` values were Stock `94.72 [93.89 to 95.24]` (`499.4 W` `SW Power Cap`), Tuned Stock `96.91 [96.06 to 97.19]` (`+2.3%`, `549.8 W`), Stage 2A `95.84 [93.94 to 96.32]` (included a 2 s load dip), and Final `N/A`. Final JSON also logged `102.73` GPU FPS, `259.91` CPU FPS, `12.548 ms` p99, and `13.541 ms` p99.9.
- **`vkcube_present_immediate`:** Synthetic microbenchmark (~`0.04 ms` frametimes). Stock ran `vblank=N` while Tuned Stock and Stage 2A ran `vblank=Y`. Final 1% low (`16,288.25 [15,699.41 to 18,275.04]`) overlaps Stock (`14,771.27 [12,229.66 to 16,095.60]`); 0.1% low (`6,262.05 [5,585.86 to 6,602.55]`) is above Stock (`5,095.03 [5,074.72 to 5,234.91]`, ~`0.16 ms` frametimes).
- **`vkcube_present_mailbox`:** Unsupported on X11 (`620.70.10`) across all configurations.

## 2. Capture and Encode Overhead Test (No Moonlight Client, `final-zc*`)

These runs measure `vk-forge-present` (one GPU-side `vkCmdCopyImage` to exportable linear `OPAQUE_FD` VRAM images, no host RAM copies, `gpu_copy_enc_avg_ms = 0.000`) plus `forge-nvenc` with **no Moonlight client draining `/forge-stream-ring`** (for `final-zc`, `8,183` of `8,515` frames were dropped in the ring with one forced IDR each). Compare against `final/cp2077_ian` (`166.44 FPS` without capture), not against Stock streaming to a live client (`153.13`).

| Profile (`cp2077_ian`, 8-bit SDR input -> 10-bit stream) | `n` | MangoHud Avg FPS `[spread]` | 1% / 0.1% Low | p99 / p99.9 (ms) | Encode Avg / p99 (ms) | `p2b` Avg / p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `final-zc` (4K120 AV1 10-bit, 80 Mbps, no client) | `3` | `167.07` `[164.61 to 172.49]` | `112.04` / `76.71` | `8.011` / `9.727` | `2.614` / `2.899` | `6.229` / `13.841` |
| `final-zc-av1-240` (4K240 AV1 10-bit, 100 Mbps, no client) | `1` | `155.19` | `107.75` / `71.11` | `8.441` / `9.708` | `2.425` / `2.900` | `4.757` / `9.197` |
| `final-zc-hevc-120` (4K120 HEVC Main 10, 80 Mbps, no client) | `1` | `154.23` | `106.77` / `83.95` | `8.776` / `9.871` | `4.076` / `4.371` | `11.316` / `19.209` |

## 3. Live Helios Moonlight Streaming (`cp2077_ian`, 4K120 AV1 80 Mbps)

Game FPS uses Cyberpunk 2077's built-in benchmark (`summary.json`, `n=3` medians) on every row so all configs use the same measuring tool. Client decode time is measured on the Helios Mac receiver and reflects bitstream and client load rather than the Forge driver alone.

| Config / Mode | `n` | In-Game FPS (`summary.json`) | Pipeline & Path Active | Net Drop % / Jitter Drop % | Decode / Queue / Render (ms) |
| --- | ---: | ---: | --- | ---: | ---: |
| Stock `620.70.10` | `3` | `148.51` `[146.67 to 148.63]` | Sunshine NvFBC, 8-bit AV1 (`-9.7%` vs `164.40` unstreamed) | `0.33%` / `0.63%` | `5.74` / `6.86` / `0.18` |
| Tuned Stock | `3` | `151.69` `[151.12 to 159.51]` | Sunshine NvFBC, 8-bit AV1 | `0.44%` / `1.53%` | `6.43` / `11.79` / `0.21` |
| Stage 2A (rerun with Moonlight logs) | `3` | `157.88` `[143.79 to 157.94]` | Sunshine NvFBC, 8-bit AV1, `CAP_SYS_NICE` (MangoHud median `159.80`, `+4.4%` vs Stock) | `0.00%` / `1.51%` | `3.36` / `9.90` / `0.23` |
| **Final (`MAX_FPS=120`)** | `3` | **`163.58`** `[161.69 to 165.15]` | Blood capture (~73% of session, ~236 s of ~322 s) + NvFBC fallback, 10-bit AV1 of 8-bit SDR source (`-0.3%` vs `164.08` unstreamed; **`+10.1%` vs Stock, `+7.8%` vs Tuned**) | `0.00%` / `2.53%` | `2.66` / `12.39` / `0.18` |
| Final (`MAX_FPS=240`, stalled) | `1` | `118.64` | Bypass active `83 s` (`332` frames written, then ring stalled); mostly NvFBC fallback; cause not isolated | `0.00%` / `1.61%` | `2.91` / `7.46` / `0.19` |

Notes on streaming sessions:
- **Stage 2A correction:** The earlier `171.54 FPS` (`+12.0%`) figure came from mixing 18:19 MangoHud CSVs (`metrics.json`) with 20:07 rerun metadata and Moonlight logs. The table above reports the consistent 20:07 rerun (`157.88` in-game, `159.80` MangoHud), which also ran with `CAP_SYS_NICE` while Stock and Tuned Stock did not.
- **4K240 AV1 and 4K120 HEVC Main 10 Moonlight sessions (excluded from Blood-path claims):** Both sessions ran `Screencasting with NvFBC` in `forge-sunshine-blood` (patched Sunshine NvFBC + CUDA P010 conversion, `0.00%` net drops, `2.23 ms` / `2.39 ms` decode) because the `500x500` `vkcube` producer did not match the 4K stream. The Blood capture path was not exercised in those two runs.
- **10-bit SDR vs HDR10 (historical Stage 3/4 runs):** During the earlier Stage 3/4 Moonlight sessions on Xorg `:0`, live `nvenc*.json` showed `input_fmt: ARGB` (8-bit SDR, `ms_hdr_enabled=0`) while `forge-nvenc` forced BT.2020/PQ signaling whenever output was 10-bit. Opt #3 fixed 10-bit SDR vs HDR10 tagging (`bt709`, `hdr_active: false` for SDR `--out-bd 10`), and Opt #4 proved true 10-bit HDR10 PQ capture (`ABGR10`, `bt2020nc` / `smpte2084` / `bt2020`, `hdr_active: true`) via Gamescope DRM-direct (see Sections 9 and 10).
- **`120`-cap NVENC counters (`nvenc-4k120-av1-120cap.json`):** `9,172` published, `24` overwritten, `7,464` skipped_pace, `9,148` encoded and written, `0` dropped in ring, `1` forced IDR, encode avg `2.850 ms`, p99 `3.081 ms`.

## 4. Two-Hour Live Soak Summary (`baseline/runs/stage4-soak/`)

| Metric | Value | Notes / Status |
| --- | ---: | --- |
| Verdict / Duration / Samples | **PASS** / `7,197.82 s` (`2.0 h`) / `1,417` | `skip_moonlight: true` (local reader drained ring; no network client) |
| Phases (`split_min = 60.0`) | 1 h `4K120` settings -> 1 h `4K240` settings | One phase switch at 60 min; 126 benchmark loops at ~`116 to 119 FPS` (`GPU util` median `68%`) |
| Hour 1 vs Hour 2 FPS / p99 | `116.48` -> `115.86` (`-0.53%`) / `9.685` -> `9.536 ms` (`-1.54%`) | PASS (limits `-5.0%` / `+5.0%`) |
| Static `/proc/modules` image | `12,718,080 B` -> `12,718,080 B` (`0 B` delta) | Static code/data size; does not measure runtime heap |
| Blood fixed `ref_slab_used` | `34` -> `34` (peak `34`, `0` delta) | PASS (limit `+4`) |
| **System-wide `kmalloc` slope** | **`+3.634 MiB/h`** (`208.6` -> `231.8 MiB`) | **System-wide growth (unattributed)** |
| `dmesg` warn / critical delta | `0` / `0` | PASS (`0` Xids) |
| GPU temp / power / clock (median, max) | `58.83 C` (`64.2`) / `357.54 W` (`412.68`) / `2,902 MHz` (`2,962`) | Lighter than ~`465 W` local benches |
| NVENC `encode_avg` / `p2b_p99` (median) | `1.797 ms` (`p99 4.477 ms`) / `7.819 ms` | `ring.frames_dropped_slow=0` covers last of 126 sessions only |
| Local drain (`drain-stats.json`) | `592,815` frames (`37.98 GB`), `0` gaps, `0` read errors | `seq_non_monotonic: 125` across 126 restarts set `ok: false` |

## 5. Kernel Module Image Size (`/proc/modules`)

| Module | Stock `620.70.10` (B) | Stage 2A (B) | Final `0.0.26` (B) | Live `0.0.28` (B) | Final `0.0.26` vs Stock |
| --- | ---: | ---: | ---: | ---: | ---: |
| `nvidia` | `16,875,520` | `16,769,024` | `8,970,240` | `9,019,392` | `-46.84%` (`-7,905,280 B`) |
| `nvidia_modeset` | `1,638,400` | `1,642,496` | `1,499,136` | `1,507,328` | `-8.50%` (`-139,264 B`) |
| `nvidia_drm` | `167,936` | `180,224` | `180,224` | `180,224` | `+7.32%` (`+12,288 B`) |
| `nvidia_uvm` (stock) | `2,068,480` | `2,068,480` | `2,068,480` | `2,068,480` | `0.00%` |
| **Total** | **`20,750,336`** | **`20,660,224`** | **`12,718,080`** | **`12,775,424`** | **`-38.71%` (`-8,032,256 B`)** |

Source for Final `0.0.26`: `baseline/runs/final/proc-modules.txt`. Source for Stock and Stage 2A: `DESIGN.md` table (no raw stock `/proc/modules` capture is committed). Almost all of the reduction comes from pruning NVIDIA's open RM C sources (`432,365` of `545,775` pruned lines are `59` generated `g_bindata` files).

## 6. Blood vs C Line Counts (`git ls-files` at `7f8ea2e`)

Excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`, and `tools/blood-kbuild/`: **`17,961` Blood LOC (`69` files)** vs **`51,406` C/H LOC (`92` files)**, of which ~`48,400` LOC are NVIDIA's MIT/Dual-MIT-GPL `kernel-open` interface files under `kernel/nv/` and `kernel/drm/`. Compiled Blood `.text` across `nvidia.ko`, `nvidia-modeset.ko`, and `nvidia-drm.ko` is `33,636 B` out of `4,838,658 B` (`0.70%`; `0.41%` without dead-code stubs). Over 99% of runtime kernel behavior is NVIDIA's source-built open C.

## 7. Stage 4 Siege Snapshot (`baseline/runs/stage4-siege-final.json`)

- **Overall:** **`FAIL`** (`9 PASS, 1 FAIL, 3 INFO`).
- **PASS (9):** `blood_toolchain`, `blood_packages` (`13/13`), `no_obinary_refs` (`0`), `no_tracked_binaries_or_rm_core`, `no_guess_tags_gsp_vram` (`0`), `elf_static_audit` (`16/16`), `userspace_ldd_audit` (`3/3`, `libc.so.6` only), `security_tracked_files` (`0` across `464` files), `hygiene_em_dashes_docs` (`0` across 8 checked public docs).
- **FAIL (1):** `security_git_history` (2 older pre-sanitization commits `c9bbbc2b597d` and `08630f017efe` contain a non-secret macOS home-directory path; `0` secrets).
- **INFO (3):** `tracked_linux_glue_c`, `kernel_config_honesty`, `suspend_capability_probe`.
- **Clean build & CRCs:** `scripts/verify-clean-build.sh` `39/39 PASS`; `scripts/verify-symvers-crc.py` `102/102 PASS`.

## 8. Optional Hardware & Topology Tuning (Forge RTX 5090 + 9950X3D)

These results are **strictly separate** from the stock-clock driver comparisons above. Everything here is opt-in (`tune/forge-gpu-oc.py`, `tune/forge-run-ccd0.sh`, `tune/pin-host-ccd1.sh`, `tune/forge-tuned.modprobe.conf.example`, and `bench/bench.py --cpu-pin`) and never modifies `/etc/modprobe.d` or overrides default safe driver settings. GPU clock offsets are ephemeral and reset on reboot or `sudo python3 tune/forge-gpu-oc.py --reset`.

Strict `n=3` `cp2077_ian` ablation on Forge (`3840x2160`, `DLSS Q0`, `FG=False`, `vsync=False`, `600 W` cap, fixed Blood `0.0.28` driver, `0` flip timeouts, `0` Xids):

| Configuration (`n=3`) | MangoHud Median `[min to max]` | 1% Low | 0.1% Low | p99 ms | In-Game Median | Clocks / Power / Util |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Stock (`500 W`, reference) | `166.17` `[165.26 to 179.68]` | `112.31` | `83.01` | `8.258` | `164.40` | stock / `434 W` |
| Tuned Stock (`600 W`, reference) | `180.95` `[162.30 to 181.13]` | `111.83` | `83.64` | `8.179` | `175.17` | stock / `471 W` |
| Quiet Final (`0.0.28`, `600 W`, no pinning/ReBAR) | `174.59` `[157.15 to 176.57]` | `115.39` | `79.74` | `7.732` | `166.86` | `2,872` / `14,001` MHz, `445 W`, `93%` |
| Layer A: CCD0 (`0-7,16-23`) + ReBAR + CCD1 isolation (`0/0` OC) | `182.07` `[166.60 to 183.30]` | `112.96` | `75.47` | `7.636` | `179.83` | `2,872` / `14,001` MHz, `478 W`, `97%` |
| Layer A+B: CCD0 + ReBAR + NVML OC (`+325` core / `+2500` mem) | `187.12` `[174.88 to 188.19]` | `117.16` | `78.49` | `7.563` | `183.16` | `3,180` / `15,251` MHz, `488 W`, `63.4 C`, `97%` |

Single-run OC probes before the `n=3` run (in-game `summary.json`): `+250` core / `+2000` mem hit `189.77 FPS` (`3,112 MHz`, `65.8 C`, `0` Xids); `+325` core / `+2500` mem hit `192.15 FPS` (`3,180 MHz`, `66.1 C`, `0` Xids).

## 9. Opt #3: Capture Deadlock/Tagging Fixes & Async Copy Engine A/B (Layer A+B)

Strictly separate from the stock-clock driver matrix above. All runs below have Layer A+B active (CCD0 game, CCD1 capture, NVML OC `+325`/`+2500`) on fixed Blood `0.0.28` (`vk-forge-present`: `19/19` unit tests pass, `libc.so.6` only, `test_v2_mailbox_stress.py` PASS; `forge-nvenc`: `13/13` unit tests pass, `libc.so.6` only).

**Fixes shipped before the A/B:**
- **Inert-by-default implicit layer manifest:** Installed `~/.local/share/vulkan/implicit_layer.d/VkLayer_forge_present.json` (`enable_environment: FORGE_PRESENT_CAPTURE=1`, `PRESSURE_VESSEL_FILESYSTEMS_RO`) so Steam/Proton games inside `srt-bwrap` discover `VK_LAYER_FORGE_present` cleanly.
- **Option B strict 1:1 semaphore deadlock fix (`export_bridge.blood`):** Live `/proc/<nvp>/fd/5` mailbox dump + `perf` proved overwriting an unconsumed `OPAQUE_FD` binary semaphore (`ovr: 1`) deadlocked `cuStreamSynchronize` inside `libcuda.so` (even after trying a separate zero-CB drain submit, which timed out `rc=124`). Treating an unconsumed `pending_slot` as busy (`frames_skipped_busy`) enforces a strict 1:1 Vulkan-signal to CUDA-wait invariant with max depth `<= 1` and `0` overwrites. Verified with `vkcube --width 1280 --height 720 --c 600` at `FORGE_PRESENT_MAX_FPS=0` (`rc=0`, `200` frames, `0` overwrites, `102` busy skips, `0.525 ms` avg encode) and `SIGKILL` reconnect (`c1: 279`, `c2: 132`, `0` overwrites).
- **10-bit HDR10 vs 10-bit SDR tagging fix (`config.blood`, `zerocopy.blood`, `main.blood`):** Replaced `is_hdr = out_bd >= 10u32 || hdr_from_init` with `resolve_stream_hdr_mode` (`is_hdr = hdr_from_init && out_bd >= 10u32`) and `validate_zc_profile`, added `FMT_ARGB10` to `validate_hdr_profile`, and added `in_bd`, `out_bd`, `hdr_active`, `color_primaries`, `transfer`, and `matrix_coeffs` to `ZcResult` and `zc_json`. Verified live with `ffprobe`: SDR `--out-bd 10` now outputs `yuv420p10le`, `color_space=bt709`, `color_transfer=bt709`, `color_primaries=bt709`, `hdr_active: false` (never fake PQ/BT.2020).
- **`POLLHUP` reconnect fix (`zerocopy.blood`):** Added `ipc_poll_fd(cfd, 0)` in the idle wait loop so `forge-nvenc --reconnect` detects killed clients (`SIGTERM`/`SIGKILL`) immediately instead of blocking on `evfd` forever.
- **Dedicated Copy Engine (`queueFamily 1`) offload (`FORGE_PRESENT_ASYNC_TRANSFER`):** Implemented exclusive non-graphics queue injection (`queueFamily 1` dedicated CE, family `2` async compute fallback), `CONCURRENT` swapchain sharing with automatic `EXCLUSIVE` retry fallback, and transfer-safe zero-access barriers (`stage=12 rc=1`, `stage=13 rc=1` verified live on RTX 5090). **Defaults to `0`** (`=1` opt-in).

Live `cp2077_ian` (`3840x2160`, Layer A+B active, CCD0 game / CCD1 capture, live AV1 `P1`, `aq=off`, `out_bd=10` SDR BT.709, `hdr_active=false`, `0` Xids, `0` ring drops, `0` overwrites):

| Configuration | `n` | MangoHud Median `[min to max]` | 1% / 0.1% Low | p99 ms | GPU / NVENC / Power | Encode & Pipeline Telemetry |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Reference: `final-ccd0-rebar-oc` (no capture) | `3` | `187.12` `[174.88 to 188.19]` | `117.16` / `78.49` | `7.563` | `97%` / `0%` / `488 W`, `3180 MHz` | No capture |
| `final-legacy-gfx-240` (`async_tx=0`, `MAX_FPS=240`) | `3` | `176.99` `[175.99 to 179.10]` | `112.83` / `69.90` | `7.671` | `97%` / `15%` / `482.2 W` | `12,363` encoded, `encode_avg 2.774 ms`, `p2b_p50 10.202 ms`, `e2e_p50 10.440 ms`, `46,232` drained (`0` dropped, `0` overwrites) |
| `final-async-ce-240` (`async_tx=1`, `MAX_FPS=240`) | `1` | `174.02` (warmup `156.83`; `run-1`/`run-2` stalled at `1%` GPU) | `112.97` / `78.50` | `7.778` | `0` Xids | `12,334` encoded, `encode_avg 2.795 ms`, `p2b_p50 9.947 ms` (`-0.255 ms`), `e2e_p50 10.167 ms` (`-0.273 ms`), `22,252` drained (`0` dropped, `0` overwrites) |
| `final-async-ce-120` (`async_tx=1`, `MAX_FPS=120`) | `2` | `173.00` `[171.45 to 174.54]` (warmup `162.73`; `run-1` stalled) | `114.16` / `78.86` | `7.816` | `90%` / `10%` / `447.2 W` | `9,187` encoded, `encode_avg 2.803 ms`, `p2b_p50 10.012 ms`, `e2e_p50 10.052 ms`, `26,590` drained (`0` dropped, `0` overwrites) |

**Engineering takeaway:** Option B + `POLLHUP` + Layer A+B cut most of the old `118.6 FPS` penalty down to `-10.1 FPS` (`176.99` vs `187.12`). Dedicated CE offload trimmed `p2b_p50` by `0.25 ms` but was `3.0 FPS` slower and had `3/8` non-launch flakes, so `FORGE_PRESENT_ASYNC_TRANSFER` defaults to `0` (`=1` opt-in).

## 10. Opt #4: Valve `gamescope 3.16.23.6` DRM-Direct HDR10 Proof & SDR Benchmark vs Xorg `:0`

Strictly separate from stock-clock driver comparisons. Installed `/usr/local/bin/gamescope` (`3.16.23.6`, no `cap_sys_nice`, static `wayland-server 1.23.1`, 1-line `wlr_shm.c` clamp to `wl_shm_interface.version` to match Ubuntu 24.04 system `libwayland-client 1.22.0`), `/usr/local/lib/x86_64-linux-gnu/libVkLayer_FROG_gamescope_wsi_x86_64.so`, and `/usr/local/share/vulkan/implicit_layer.d/VkLayer_FROG_gamescope_wsi.x86_64.json`. Default `greetd` Xorg `:0` desktop is untouched; opt-in `tune/forge-run-gamescope-drm.sh` stops `greetd`, acquires `/dev/dri/card0` (`HDMI-A-1`, `AUS PA32UCDM`) at `3840x2160@240Hz` (`4.17 ms` refresh) with `--hdr-enabled --adaptive-sync --immediate-flips`, scopes `--capture` env vars to the nested child (`-- env ...`), and auto-restores `greetd` on exit (`0` Xids, `0` flip timeouts; note harmless gamescope `3.16.23.6` exit SEGV after primary child shuts down).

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

Note: `warmup-0` hit `205.94` avg / `16.03` 1% due to shader warmup/menu transition and is excluded from the `n=3` median.

**Engineering takeaway:** Keep Xorg `:0` as default for maximum raw SDR FPS, and use opt-in `tune/forge-run-gamescope-drm.sh` whenever true 10-bit HDR10, VRR, or tighter 0.1% lows are desired.
