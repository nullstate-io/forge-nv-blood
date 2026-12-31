# Forge RTX 5090: Baseline and Stage Comparison (`620.70.10`)

Completed: 2026-12-31 (audit revisions 2027-01-01) on `ian@forge` (Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, RTX 5090 `GB202`, driver ABI `620.70.10`, display fixed at `3840x2160 @ 240.004 Hz`, `YCbCr422` / `ColorSpace=1`, Limited range). Created by **Ian Miles** and **Antigravity**.

- **Recovery baseline:** Stock backup initrd (`/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`, sha256 `67717533b2e8410049e34df77890b0b5d56b2522dddc7835a9cbdb190a0f7ec0`), GRUB entry `"Forge stock 620.70.10 (known-good)"`, `safety/nvidia-forge.conf.stock`, and `tune/revert-to-stock.sh` stay intact.
- **Watchdog proof:** `sysrq c` controlled panic auto-recovered in **26 s** with full `efi_pstore` crash stack archived: see [safety/WATCHDOG-PROOF.md](safety/WATCHDOG-PROOF.md).
- **Fairness note:** All Stage 2A and Final Stage 2B benchmarks ran with the `600 W` power cap and CCD1 IRQ/kthread pinning, matching **Tuned Stock** rather than plain `500 W` unpinned Stock. Compare Final against **both** Stock and Tuned Stock, using Tuned Stock as the fair driver-to-driver baseline.

## Ian's Words (Verbatim)
- 2026-12-31: `"I approve of both. I have already set up Cyberpunk with the settings I use. I have never once played Expedition 33 so just start a new game. Moonlight is already paired."`
- 2026-12-31: `"Hey, let's also benchmark Doom: The Dark Ages, which has a built-in benchmark."`
- 2026-12-31: `"I would not bother with CS2."`
- 2026-12-31: `"I will set it up, hold on"` / `"The Benchmarks are in Extras -> Benchmarks."` / `"I just started a run, you can record the result after it's done"` / `"The benchmark is ready, go take a screenshot of it."`
- 2026-12-31: `"1. Add a UFW rule for Helios and pair Moonlight."`
- 2026-12-31: `"2. Yes, I approve."`
- 2026-12-31: `"This is intended for public consumption and the last thing we want is for people to get a bad product."` / `"Report regressions or dead ends as plainly as wins."`

## Suggestions, not Ian's words
- Using `bench/mangohud-bench.conf` (`fps_limit=0`) to override `/etc/forge/MangoHud.conf` (`fps_limit=119`) without editing the system file.
- Using a deterministic 3-cycle terrace step + camera yaw sweep (`bench/e33-route.sh`, ~54 s) for Expedition 33 on its auto-detected default settings.
- Selecting `Hebeth` (default first scene) for automated `n=3` `doom_tda_bench` passes alongside Ian's built-in JSON runs.
- Pairing Helios Moonlight via mutual public certificates after `sunshine -0` returned `Incorrect PIN`.
- Note on `tune/` vs `safety/`: `safety/` never writes `/lib/modules`, `/boot`, or `/etc/modprobe.d`, whereas `tune/apply-tuned-stock.sh` and `tune/revert-to-stock.sh` do write `/etc/modprobe.d/nvidia-forge.conf` and run `update-initramfs`.

## Key Findings (Stock -> Tuned Stock)
1. **`500 W` -> `600 W` unlocked Blackwell headroom:** Removing the `500 W` cap (`SW Power Cap` `0x4`) raised **DOOM: The Dark Ages** (MangoHud `n=3`) from `94.72 [93.89 to 95.24]` (`499.4 W`) to **`96.91 [96.06 to 97.19]` (`+2.3%`, `549.8 W`, `0x4` cleared)** and **Cyberpunk 2077 4K (`cp2077_ian`)** from `166.17 [165.26 to 179.68]` (`434.1 W`) to **`180.95 [162.30 to 181.13]` (`+8.9%` median, overlapping ranges, `471.1 W`)**.
2. **CCD1 IRQ/kthread pinning improved CPU-bound tail lows:** Moving all 8 MSI-X vectors (`184..191`) to cores `8..15` and 18 NVIDIA kthreads to `8-15,24-31` lifted **`cp2077_1080p_low` 0.1% low** from `83.42 [81.21 to 85.68]` to **`118.18 [95.98 to 128.30]` (`+41.7%`, outside spread)**, while average FPS dipped `-1.8%` (`240.86` to `236.47`, outside spread).
3. **Honest regressions and quirks in Tuned Stock:**
   - `vkcube_present_immediate` dropped **`26,538.58` -> `22,799.65 FPS` (`-14.1%`, outside spread)**, consistent with `nvidia-drm.vblank=1` adding vblank-notification overhead on sub-50 us synthetic presents.
   - `GPUPowerMizerMode=1` printed `assigned value 1` via `nvidia-settings` but read back `0` on RTX 5090 (`620.70.10`).
   - Moonlight client frame queue delay during `cp2077_ian_stream` was higher in the tuned run (`6.86` -> `11.79 ms`, jitter drops `0.63%` -> `1.53%`).
4. **Sunshine / streaming bottlenecks:**
   - Stock X11 Sunshine fails Main 10: logs `cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P` and `"Your host PC doesn't support HDR streaming."`, falling back to 8-bit SDR.
   - Stock and Tuned Stock Sunshine both logged 7 `setpriority failed` lines (no `CAP_SYS_NICE`).
5. **Gaming & compute kernel CPU share is `< 0.01%`:** Both Stock (`579K` samples) and Tuned Stock (`604K` samples) `cp2077_ian` `perf` profiles show zero `nvidia*.ko` entries in top DSOs, and `95.8%` to `97.2%` of `RM_CONTROL` ioctls are `0x20800308` (`NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`).

## Stock `620.70.10` vs Tuned Stock `620.70.10` (`n=3` Medians `[min to max]`)

| Workload (MangoHud unless noted) | Stock `620.70.10` (500 W, unpinned) | Tuned Stock `620.70.10` (600 W, CCD1 pinned) | Delta Tuned vs Stock |
| --- | ---: | ---: | --- |
| `vkcube_present_immediate` (synthetic avg) | `26,538.58` `[26,085.84 to 26,867.65]` | `22,799.65` `[19,027.31 to 23,162.39]` | `-14.1%` (outside spread; `vblank=1`) |
| `vkcube_present_fifo` (avg / 0.1% low) | `240.01` / `177.81` `[164.22 to 178.85]` | `240.01` / `172.76` `[168.46 to 186.53]` | `0.0%` avg; 0.1% within spread |
| `cp2077_ian` (4K DLSS avg / 0.1% low) | `166.17` `[165.26 to 179.68]` / `83.01` `[71.87 to 93.70]` | `180.95` `[162.30 to 181.13]` / `83.64` `[82.36 to 90.84]` | `+8.9%` median (ranges overlap) |
| `cp2077_1080p_low` (avg / 0.1% low) | `240.86` `[240.45 to 242.67]` / `83.42` `[81.21 to 85.68]` | `236.47` `[236.09 to 240.15]` / `118.18` `[95.98 to 128.30]` | `-1.8%` avg; `+41.7%` 0.1% low (outside spread) |
| `e33_traversal` (UE5 avg) | `97.61` `[97.36 to 98.20]` | `97.28` `[97.09 to 99.44]` | `-0.3%`, no measurable change |
| `doom_tda_bench` (MangoHud `Hebeth`) | `94.72` `[93.89 to 95.24]` (`499.4 W`) | `96.91` `[96.06 to 97.19]` (`549.8 W`) | `+2.3%` (outside spread; `600 W` cap) |
| `doom_tda_bench` (built-in JSON) | `94.80` (`n=2`: `94.74, 94.85`) | not measured with this tool | N/A |
| `cp2077_ian_stream` (MangoHud, 4K120 AV1 8-bit) | `153.13` `[150.59 to 153.33]` | `153.21` `[153.15 to 161.83]` | `+0.1%`, no measurable change |
| `cp2077_ian_stream` (in-game `summary.json`) | `148.51` `[146.67 to 148.63]` | `151.69` `[151.12 to 159.51]` | `+2.1%`, outside spread |

Environment notes: Stock ran `vblank=N`, `RelaxedOrdering=0`, `InitSysMem=1`, `GpuFwLogs=2`, `DPM=3`, `500 W`, unpinned. Tuned Stock ran `vblank=Y`, `RelaxedOrdering=1`, `InitSysMem=0`, `GpuFwLogs=0`, `DPM=3`, `600 W`, IRQs `184..191` pinned to `8..15` and 18 kthreads pinned to `8-15,24-31`. `vkcube_present_mailbox` is unsupported on X11 (`620.70.10`). `cs2_benchmark` was skipped per Ian (2026-12-31).

## Stage 2A vs Stock & Tuned Stock (`n=3` Medians `[min to max]`)

| Workload | Stock Avg | Tuned Stock Avg | Stage 2A Avg | Notes |
| --- | ---: | ---: | ---: | --- |
| `cp2077_ian_stream` (4K120 AV1, rerun with Moonlight logs) | `153.13` (MH) / `148.51` (in-game) | `153.21` (MH) / `151.69` (in-game) | **`159.80`** `[143.98 to 160.05]` (MH) / **`157.88`** `[143.79 to 157.94]` (in-game) | `+4.4%` vs Stock MH; ran with `CAP_SYS_NICE` (Stock/Tuned lacked it). Prior `171.54` figure mixed 18:19 CSVs with 20:07 rerun metadata and Moonlight telemetry. |
| `cp2077_1080p_low` | `240.86` | `236.47` | `237.03` `[236.13 to 238.75]` | 0.1% low `108.58` `[91.25 to 118.15]` (overlaps Tuned `95.98 to 128.30`) |
| `cp2077_ian` (4K DLSS) | `166.17` | `180.95` | `167.33` `[160.47 to 177.76]` | 0.1% low `82.62` `[66.04 to 88.80]`; overlaps Stock and Tuned |
| `doom_tda_bench` (built-in JSON) | `94.80` (`n=2`) | not measured | `96.30` `[94.44 to 96.79]` | 1% `71.86`, 0.1% `66.69`, `100.51` GPU FPS (game-folder JSONs, not yet committed) |
| `e33_traversal` | `97.61` | `97.28` | `97.78` `[96.68 to 98.58]` | No measurable change |
| `vkcube_present_immediate` | `26,538.58` | `22,799.65` | `23,083.39` `[20,625.09 to 24,226.77]` | Matches Tuned (`vblank=Y`) |
| `vkcube_present_fifo` | `240.01` | `240.01` | `240.01` | 0.1% low `176.74` `[166.84 to 186.75]` |

## Final Stage 2B + Stage 3 + Stage 4 Summary (Corrected Audit Numbers)

Benchmarks below ran on Blood `0.0.26` with tuned settings (`600 W`, CCD1 pinned), plus a quiet-host `cp2077_ian` rerun (`baseline/runs/final-cp2077-quiet/`, `n=3`) on the post-audit fixed Blood `0.0.28` driver (`600 W` cap, Tuned Stock opt-in `NVreg_*` params active). Subsequent audit fixes (opt-in defaults, `0x30` removal, `modeset-core` unlinking, upstream `nvidia-modeset` params, Blood `0.0.28`) are documented in [README.md](README.md).

| Metric | Measured Result | Reference / Caveat |
| --- | --- | --- |
| `nvidia.ko` image size (`/proc/modules`) | **`8,970,240 B`** (`0.0.26`), `9,019,392 B` (`0.0.28`) | `-46.8%` vs Stock `16,875,520 B` (static image size from pruned NVIDIA RM) |
| 4-module total image size (`/proc/modules`) | **`12,718,080 B`** (`0.0.26`), `12,775,424 B` (`0.0.28`) | `-38.7%` vs Stock `20,750,336 B` (runtime heap not measured by `/proc/modules`) |
| Blood `.text` share in kernel modules | `33,636 B / 4,838,658 B` (`0.70%`; `0.41%` without stubs) | >99% of kernel runtime is source-built NVIDIA open C (`17,961` Blood LOC vs `51,406` C/H LOC) |
| `doom_tda_bench` (built-in JSON, `n=3`) | **`99.61 FPS`** `[99.42 to 99.90]` | `+5.1%` vs Stock JSON `94.80` (`500 W` vs `600 W`); no Tuned Stock JSON |
| `cp2077_ian` (4K DLSS, busy-host `0.0.26`, `n=3`) | `166.44` `[159.48 to 172.52]`, 1% `110.00`, 0.1% **`73.52`** `[69.24 to 74.84]`, p99 `8.201 ms`, game `164.08` | **Earlier busy-host regression vs Tuned Stock:** `-8.0%` avg, **`-12.1%` 0.1% low** (no overlap); kept for transparency |
| `cp2077_ian` (4K DLSS, quiet-host `0.0.28` rerun, `n=3`) | **`174.59`** `[157.15 to 176.57]`, 1% **`115.39`** `[107.29 to 117.33]`, 0.1% **`79.74`** `[65.41 to 83.09]`, p99 **`7.732 ms`** `[7.514 to 8.674]` (p99.9 `9.777 ms`), game **`166.86`** `[158.96 to 168.75]` | **No measurable difference vs Tuned Stock** (`-3.5%` avg, `+3.2%` 1% low, `-4.7%` 0.1% low, `-5.5%` p99, `-4.7%` game; spreads overlap completely); `+4.9%` (`+8.15 FPS`) vs earlier busy-host `final`, `+5.1%` vs Stock; highest 1% low and lowest p99 of all 5 stacks; idle host (`load 0.81, 1.24, 1.44`, `0%` GPU, `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C`, `0` `dmesg` warnings) |
| `cp2077_ian` streaming (in-game `summary.json`, `n=3`) | **`163.58 FPS`** `[161.69 to 165.15]` | **`+10.1%` vs Stock `148.51`, `+7.8%` vs Tuned `151.69`** (outside spread; Blood capture ~73% of session, 10-bit AV1 of 8-bit SDR source) |
| 2-hour local soak (`skip_moonlight: true`) | **PASS** (`592,815` frames, `37.98 GB`, `0` dmesg warn/crit, `ref_slab` `34 -> 34`) | System-wide **`kmalloc` grew `+3.634 MiB/h`** (`208.6` to `231.8 MiB`, unattributed); local reader only |
| Stage 4 Siege (`baseline/runs/stage4-siege-final.json`) | `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`) | Single FAIL is `security_git_history` (2 older commits); `39/39` clean build PASS, `102/102` CRCs PASS |

Full comparison tables with spreads live in [bench/BENCH-TABLE.md](bench/BENCH-TABLE.md) and [docs/FORGE-NV-BLOOD-REPORT.md](docs/FORGE-NV-BLOOD-REPORT.md).
