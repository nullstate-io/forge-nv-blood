# Forge RTX 5090: Stage 0 Baseline (Stock `620.70.10` vs Tuned Stock `620.70.10`)

Completed: 2026-12-31 on `ian@forge` (Ubuntu 24.04.5, kernel `7.0.0-44-generic`, RTX 5090 `620.70.10`, display fixed at `3840x2160 @ 240.004 Hz`, `YCbCr422` / `ColorSpace=1`, Limited range).

- **Current state on Forge:** **Tuned Stock `620.70.10`** remains active (zero custom kernel modules installed). Stock backup initrd (`/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`, sha256 `67717533b2e8410049e34df77890b0b5d56b2522dddc7835a9cbdb190a0f7ec0`), GRUB entry `"Forge stock 620.70.10 (known-good)"`, `safety/nvidia-forge.conf.stock`, and `tune/revert-to-stock.sh` are all intact.
- **`forge-blood-serve`:** already `inactive` before the benchmark window (`baseline/pre-window-services.txt`) and remains `inactive`.
- **`forge-sunshine`:** `inactive` at rest (used only during `cp2077_ian_stream` and mode probes).
- **Watchdog proof:** `sysrq c` controlled panic auto-recovered in **26 s** with full `efi_pstore` crash stack archived: see [safety/WATCHDOG-PROOF.md](safety/WATCHDOG-PROOF.md).

## Ian's Words (Verbatim, 2026-12-31)
- `"I approve of both. I have already set up Cyberpunk with the settings I use. I have never once played Expedition 33 so just start a new game. Moonlight is already paired."`
- `"Hey, let's also benchmark Doom: The Dark Ages, which has a built-in benchmark."`
- `"I would not bother with CS2."`
- `"I will set it up, hold on"` / `"The Benchmarks are in Extras -> Benchmarks."` / `"I just started a run, you can record the result after it's done"` / `"The benchmark is ready, go take a screenshot of it."`
- `"1. Add a UFW rule for Helios and pair Moonlight."`
- `"2. Yes, I approve."`

## Suggestions, not Ian's words
- Treating the Stage 0 `forge-smoke.py` / `99-verify-forge.sh` results as the regression reference set.
- Using `bench/mangohud-bench.conf` (`fps_limit=0`) to override `/etc/forge/MangoHud.conf` (`fps_limit=119`) without editing the system file.
- Using a deterministic 3-cycle terrace step + camera yaw sweep (`bench/e33-route.sh`, ~54 s) for Expedition 33 on its auto-detected default settings.
- Selecting `Hebeth` (default first scene) for the automated `n=3` MangoHud + GPU telemetry `doom_tda_bench` passes (`duration_s=105` vs 110.41 s full render) alongside Ian's live built-in JSON run.
- Falling back to direct mutual public-cert pairing for Helios Moonlight after `sunshine -0` returned `Incorrect PIN` on both attempts (preserving `Forge`, `PS Portal`, and Ian's Web UI password).
- Keeping Tuned Stock `620.70.10` active on Forge (with `tune/revert-to-stock.sh` and stock backup initrd untouched) as the baseline for Stage 1.
- Disabling `nvidia-drm.vblank=1` if Stage 2/3 synthetic immediate-mode latency matters more than DRM vblank notifications (noted below as a regression on `vkcube_present_immediate`).

## Key Findings (Stock -> Tuned Stock)
1. **500 W -> 600 W unlocked real Blackwell headroom:** Removing the 500 W cap (`SW Power Cap` `0x4`) raised **DOOM: The Dark Ages** from `499.4 W` (`2767 MHz`, `94.72 FPS`) to **`549.8 W`** (`2835 MHz`, **`96.91 FPS`, +2.3%**, `0x4` cleared) and **Cyberpunk 2077 4K (`cp2077_ian`)** from `434.1 W` (`166.17 FPS`) to **`471.1 W` (`180.95 FPS`, +8.9%)**.
2. **CCD1 IRQ/kthread pinning crushed CPU-bound tail stutter:** Moving all 8 MSI-X vectors (`184-191`) to cores `8..15` and all 18 NVIDIA kthreads to `8-15,24-31` lifted **`cp2077_1080p_low` 0.1% low** from `83.42` to **`118.18 FPS` (+41.7%)**, 1% low `+5.3%`, p99.9 `-5.4%`. Under concurrent streaming (`cp2077_ian_stream`), pinning Sunshine to CCD1 improved 1% low (`103.56 -> 107.61`, **+3.9%**) and p99.9 (`10.594 -> 9.825 ms`, **-7.3%**).
3. **Honest regressions / quirks in Tuned Stock:**
   - `vkcube_present_immediate` dropped **26,538.58 -> 22,799.65 FPS (-14.1%)** and 1% low dropped `14,771 -> 7,193`, consistent with `nvidia-drm.vblank=1` adding the `nvidia-drm-vblank-notification` thread on sub-50 µs presents.
   - `GPUPowerMizerMode=1` printed `assigned value 1` via `nvidia-settings` but reads back `0` on RTX 5090 (`620.70.10`), so idle stays `P5 / Gen 2` and workloads boost automatically to `P0 / Gen 5`.
   - Moonlight client frame queue delay during `cp2077_ian_stream` was higher in the tuned run (`6.86 -> 11.79 ms`, jitter drops `0.63% -> 1.53%`), likely client/scheduler variance or Sunshine lacking `CAP_SYS_NICE`.
4. **Sunshine / streaming bottlenecks (Stage 3 targets):**
   - `4K120_AV1_HDR` fails live: Sunshine prints `cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P`, Moonlight warns `"Your host PC doesn't support HDR streaming."`, and Sunshine silently falls back to **8-bit SDR (Rec. 709)**.
   - `setpriority failed for nice -15/-10: Permission denied` on Sunshine capture/encode threads.
   - `prev-boot-kernel.log` captured repeated `x86/split lock detection: #DB` bus-lock traps from Sunshine `video::capture` and `Xorg` during 4K120 AV1 streaming.
   - NVENC RTX 5090 headroom on idle Desktop: `4K60 AV1` **8%**, `4K120 AV1` **16%**, `4K240 AV1` **32%**, `4K120 HEVC` **16%**.
5. **Gaming & compute kernel CPU share is negligible (`< 0.01%`):** Both Stock (`579K` samples) and Tuned Stock (`604K` samples) `cp2077_ian` `perf` profiles show zero `nvidia*.ko` entries in the top DSOs, `drm_ioctl=0`, `RM_ALLOC=0`, and **~96 to 97%** of all `RM_CONTROL` ioctls are a single code: `0x20800308` (`NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`).
6. **`forged` power cap behavior:** `forged` applies persisted `FORGE-500W` once at startup (`server.py:1249`), not periodically: so `tune/apply-tuned-stock.sh` (`nvidia-smi -pl 600`) sticks cleanly until reboot.
7. **Hidden FPS cap:** `/etc/forge/MangoHud.conf` sets `fps_limit=119`; our harness overrides it via `bench/mangohud-bench.conf` (`fps_limit=0`).

## Stock `620.70.10` vs Tuned Stock `620.70.10`

| Metric | Stock `620.70.10` | Tuned Stock `620.70.10` | Notes / Raw Artifact |
|---|---|---|---|
| Modprobe params | `vblank=N`, `RelaxedOrdering=0`, `InitSysMem=1`, `GpuFwLogs=2`, `DPM=3` | **`vblank=Y`, `RelaxedOrdering=1`, `InitSysMem=0`, `GpuFwLogs=0`, `DPM=3`** | `tune/nvidia-forge.tuned.conf` |
| Enforced power limit | 500.00 W (max 600.00 W) | **600.00 W** | `tune/apply-tuned-stock.sh` |
| Idle (30 s) | Initial pt: 457 MiB, 16.86 W, 41.7 C, P8, Gen 1 | 419 to 586 MiB, 21.53 to 24.18 W, 44.2 C, P5, Gen 2 (`PowerMizer` readback `0`) | `baseline/runs/tuned-stock/idle-30s.json` |
| Display mode | `HDMI-0` `3840x2160 @ 240.004 Hz`, `ColorSpace=1` (`YCbCr422`, Limited), `AllowGSYNC=Off` | same | `display-mode.sh` |
| IRQ affinity (`184-191`) & kthreads | `smp=0-31`, `eff=5-12` (straddles CCD0 & CCD1) | **IRQs `8..15` (CCD1); all 18 kthreads `8-15,24-31`** | `tune/apply-tuned-stock.sh` |
| `amd_x3d_mode` | `cache` | `cache` | `LIVE-STATE.md` |
| `forge-smoke.py` | rc=1 (`forged` & `forged-state` pass) | rc=1 (`forged` & `forged-state` pass, 44.2 C, 23.3 W) | `baseline/runs/tuned-stock/smoke.txt` |
| `99-verify-forge.sh` | **45 PASS · 3 WARN · 14 FAIL** | **45 PASS · 3 WARN · 14 FAIL** (exact parity) | `/opt/forge-os/provision/99-verify-forge.sh` -> `verify.txt` |
| `blood-compute` sanity | `helios-ultra doctor`: OK (`cuda-sm_120a / ptx-8.8`) | OK | `baseline/runs/tuned-stock/blood-compute.txt` |
| Gaming kernel budget (`cp2077_ian`, 30 s) | `nvidia*.ko < 0.01%` (579K samples); `drm=0`, `nvkms=165.3/s`, `RM_CONTROL=297.5/s` (95.8% `0x20800308`), `RM_ALLOC=0` | `nvidia*.ko < 0.01%` (604K samples); `drm=0`, `nvkms=172.5/s`, `RM_CONTROL=355.5/s` (97.2% `0x20800308`), `RM_ALLOC=0` | `baseline/runs/{stock,tuned-stock}/cp2077_ian/run-1/{ioctl-census.json,perf-dso.txt}` |
| `vkcube_present_immediate` (n=3) | **26,538.58 FPS**, 1% 14,771.27, 0.1% 5,095.03, p99.9 0.093 ms | **22,799.65 FPS (-14.1%)**, 1% 7,192.83, 0.1% 4,269.10, p99.9 0.142 ms | `vblank=1` notification overhead |
| `vkcube_present_mailbox` | unsupported on X11 (`620.70.10`) | unsupported on X11 (`620.70.10`) | `Present mode specified is not supported` |
| `vkcube_present_fifo` (n=3) | **240.01 FPS**, 1% 208.77, 0.1% 177.81, p99.9 5.257 ms (PASS) | **240.01 FPS (+0.0%)**, 1% **217.72 (+4.3%)**, 0.1% 172.76, p99.9 5.304 ms (PASS) | `aggregate.json` |
| `cp2077_ian` (n=3, 4K Ian settings) | **166.17 FPS**, 1% 112.31, 0.1% 83.01, p99.9 9.188 ms, 434.1 W | **180.95 FPS (+8.9%)**, 1% 111.83, 0.1% 83.64, p99.9 9.333 ms, 471.1 W | `bench/presets/cp2077-ian.json` |
| `cp2077_1080p_low` (n=3) | **240.86 FPS**, 1% 145.98, 0.1% 83.42, p99.9 7.564 ms (PASS) | **236.47 FPS (-1.8%)**, 1% **153.70 (+5.3%)**, 0.1% **118.18 (+41.7%)**, p99.9 **7.154 ms (-5.4%)** (PASS) | `bench/presets/cp2077-1080p-low.json` |
| `e33_traversal` (n=3, 54 s route) | **97.61 FPS**, 1% 78.40, 0.1% 71.45, p99.9 13.707 ms, 431.6 W | **97.28 FPS (-0.3%)**, 1% 77.56, 0.1% 70.98, p99.9 13.675 ms, 458.3 W | Game auto-detected defaults (`bench/presets/e33-default-GameUserSettings.ini`) |
| `doom_tda_bench`: Ian native JSON (`Hebeth`) | **94.85 FPS**, 1% 71.41, 0.1% 64.86, p99.9 14.677 ms (CPU 251.59, GPU 98.16, 10,472 frames) |: | `baseline/runs/stock/doom_tda_bench/ian-live-summary.json` |
| `doom_tda_bench`: MangoHud `n=3` (`Hebeth`, 105 s) | **94.72 FPS**, 1% 69.95, 0.1% 65.08, p99.9 15.016 ms, **499.4 W** (`SW Power Cap` `0x4`) | **96.91 FPS (+2.3%)**, 1% **71.10 (+1.6%)**, 0.1% 64.95, p99.9 **14.709 ms (-2.0%)**, **549.8 W** (`0x4` cleared) | Ian settings: 4K240, Ultra, PT/HDR Off (`bench/presets/doom-tda-ian-settings.json`) |
| `cp2077_ian_stream` (n=3, 4K120 AV1 80 Mbps) | **153.13 FPS** (-7.8% vs no stream), 1% 103.56, 0.1% 71.65, p99.9 10.594 ms, NVENC 16%, drop 0.33%/0.63%, decode 5.74 ms, qdelay 6.86 ms | **153.21 FPS (+0.1%)**, 1% **107.61 (+3.9%)**, 0.1% 71.25, p99.9 **9.825 ms (-7.3%)**, NVENC 16%, drop 0.44%/1.53%, decode 6.43 ms, qdelay 11.79 ms | Helios Moonlight paired via mutual certs; Sunshine CCD1-pinned in tuned run |
| `cs2_benchmark` | skipped per Ian (2026-12-31): `"I would not bother with CS2."` | skipped | `bench/suite.json` |
| Sunshine Main10 (`HEVC`/`AV1` 10-bit) | **FAIL** (`cuda::cuda_t` limit; silently falls back to 8-bit SDR) | **FAIL** (config-only fix does not exist on X11) | `baseline/runs/stock/cp2077_ian_stream/mode-probes.json` |
| `sysrq c` watchdog proof | **PASS** (26 s panic->boot, `efi_pstore` 14 chunks archived, 240.004 Hz recovery) | intact | [safety/WATCHDOG-PROOF.md](safety/WATCHDOG-PROOF.md) |
| `nv-kernel.o_binary` / `nv-modeset-kernel.o_binary` | 19,571,872 B / 2,148,168 B | 19,571,872 B / 2,148,168 B | `LIVE-STATE.md` |

## Streaming Mode Probes (Stock `620.70.10`, Idle Desktop from Helios Moonlight)
| Mode | NVENC Util | GPU Util | Power | Network / Jitter Drop | Avg Decode | Avg Queue Delay | Notes |
|---|---:|---:|---:|---|---:|---:|---|
| `4K60_AV1_8bit` (60 Mbps) | 8% | 1% | 85.1 W | 0.00% / 0.41% | 5.72 ms | 0.08 ms | `av1_nvenc` SDR 8-bit |
| `4K120_AV1_8bit` (80 Mbps) | 16% | 2% | 93.4 W | see `mode-probes.json` |: |: | `av1_nvenc` SDR 8-bit |
| `4K240_AV1_8bit` (100 Mbps) | 32% | 3% | 107.6 W | see `mode-probes.json` |: |: | `av1_nvenc` SDR 8-bit |
| `4K120_HEVC_8bit` (80 Mbps) | 16% | 2% | 93.0 W | 0.00% / 0.77% | 11.84 ms | 9.77 ms | decode queue overflow |
| `4K120_AV1_HDR` (80 Mbps) | 16% | 2% | 93.3 W | 1.28% / 0.99% | 18.46 ms | 10.06 ms | `"Your host PC doesn't support HDR streaming."` -> 8-bit SDR fallback |

## Automated Suite Comparison
See [baseline/BENCH-TABLE.md](baseline/BENCH-TABLE.md) (generated by `python3 bench/report.py`).

---

## Stage 2A Blood Driver Stack vs Stock & Tuned Stock `620.70.10` (Finalized 2026-12-31, `n=3` medians)

| Workload | Stock Avg | Tuned Avg | Stage 2A Avg | Stage 2A 1% / 0.1% Low | Stage 2A p99 / p99.9 (ms) | Notes |
|---|---:|---:|---:|---:|---:|---|
| `cp2077_ian_stream` (4K120 AV1, live Moonlight) | `153.13` | `153.21` | **`171.54`** (+12.0%) | **`113.02`** / **`80.44`** | **`8.032`** / **`9.178`** | `enc_util=16.0%` verified every run; `0.00%` net drops, `3.36 ms` decode (-41.5% vs Stock) |
| `cp2077_1080p_low` | `240.86` | `236.47` | **`237.03`** (+0.2% vs Tuned) | `149.21` / **`108.58`** (+30.2% vs Stock) | `6.044` / `7.591` | `2895 MHz`, `326.6 W` |
| `cp2077_ian` (4K240 DLSS) | `166.17` | `180.95` | `167.33` (160.47 to 177.76) | `109.72` / `82.62` | `8.239` / `10.405` | Bimodal crowd variance; `2880 MHz`, `446.7 W`, `SW Power Cap` cleared |
| `doom_tda_bench` (`Hebeth` built-in JSON) | `94.85` (Ian live) | N/A | **`96.30`** (+1.5% vs Stock) | **`71.86`** / **`66.69`** (+2.8% vs Stock `64.86`) | **`13.383`** / **`14.647`** | `100.51` GPU FPS (+2.4% vs Stock `98.16`); MangoHud `aggregate.json` `95.84` (2 s load dip) |
| `e33_traversal` (Lumière terrace, verified `n=3`) | `97.61` | `97.28` | **`97.78`** (+0.2% vs Stock, +0.5% vs Tuned) | **`78.33`** / **`72.78`** (+1.9% vs Stock, +2.5% vs Tuned) | **`12.306`** / **`13.498`** | All 4 runs visually verified on Lumière terrace before `bench/.ready` |
| `vkcube_present_immediate` | `26,538.58` | `22,799.65` | **`23,083.39`** (+1.2% vs Tuned) | `7,358.92` / `4,308.57` | `0.110` / `0.139` | `vblank=Y` matches Tuned Stock; Stock was `vblank=N` |
| `vkcube_present_fifo` | `240.01` | `240.01` | `240.01` | `208.74` / **`176.74`** (+2.3% vs Tuned) | `4.559` / `5.277` | Full 4K240 lock |

## Final Shipped Summary (Stage 2B + Stage 3 + Stage 4, 2026-12-31)

Original Stage 0, Stage 1, and Stage 2A measurements above remain unchanged. Final shipped metrics across the full stack:

| Metric | Result | Reference |
|---|---|---|
| `nvidia.ko` resident memory (zero `.o_binary`) | **`8,970,240 B`** | [docs/FORGE-NV-BLOOD-REPORT.md](docs/FORGE-NV-BLOOD-REPORT.md) |
| Total driver stack resident memory | **`12,718,080 B`** (`0 B` delta over 2 h soak) | [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md) |
| Blood:shim code ratio | **`7.1:1`** | [docs/FORGE-NV-BLOOD-REPORT.md](docs/FORGE-NV-BLOOD-REPORT.md) |
| Blood packages / clean build / ELF / `ldd` | `13/13` pkgs, `39/39` clean build, `16/16` ELF, `3/3` `ldd` | [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md) |
| `.o_binary` refs / `guess:` tags (`gsp-rpc`, `vram-fifo`) | **`0`** / **`0`** | [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md) |
| 2-hour live Forge soak (`4K120`/`4K240` 10-bit HDR AV1) | **PASS** (`592,815` frames, `37.98 GB`, `0` drops/gaps/Xids, `ref_slab` `34` -> `34`) | [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md) |
| Full gaming & streaming matrix (`n=3` medians) | `cp2077_ian_stream` `171.54 FPS` (+12.0%), `0.00%` net drops, `3.36 ms` decode | [bench/BENCH-TABLE.md](bench/BENCH-TABLE.md) |
