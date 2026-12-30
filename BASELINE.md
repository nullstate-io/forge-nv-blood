# Forge RTX 5090 — Stage 0 Baseline (Stock `620.70.10` vs Tuned Stock)

Generated: 2026-12-30; Stock `620.70.10` exclusive GPU benchmark window completed 2026-12-31 on `ian@forge` (Ubuntu 24.04.5, kernel `7.0.0-44-generic`, RTX 5090 `620.70.10`, display fixed at `3840x2160 @ 240.004 Hz`, `YCbCr422` / `ColorSpace=1`, Limited range).

- `forge-blood-serve` was already `inactive` before the benchmark window began (`baseline/pre-window-services.txt`) and remains `inactive`.
- `forge-sunshine` was `inactive` before the window and remains `inactive`.
- Tuned Stock `620.70.10` (modprobe/initramfs reboot) and the `sysrq c` watchdog proof are deferred pending Ian's reboot approval.

## Ian's Words (Verbatim, 2026-12-31)
- `"I approve of both. I have already set up Cyberpunk with the settings I use. I have never once played Expedition 33 so just start a new game. Moonlight is already paired."`
- `"Hey, let's also benchmark Doom: The Dark Ages, which has a built-in benchmark."`
- `"I would not bother with CS2."`
- `"I will set it up, hold on"` / `"The Benchmarks are in Extras -> Benchmarks."` / `"I just started a run, you can record the result after it's done"` / `"The benchmark is ready, go take a screenshot of it."`

## Suggestions, not Ian's words
- Treating the Stage 0 `forge-smoke.py` / `99-verify-forge.sh` results as the stock reference set for later regression comparisons.
- Deferring the `sysrq c` watchdog proof and Tuned Stock modprobe/initramfs reboot until Ian approves a reboot window.
- Using `bench/mangohud-bench.conf` (`fps_limit=0`) to override `/etc/forge/MangoHud.conf` (`fps_limit=119`) without editing the system file.
- Using a deterministic 3-cycle terrace step + camera yaw sweep (`bench/e33-route.sh`, ~54 s) for Expedition 33 on its auto-detected default settings.
- Selecting `Hebeth` (default first scene) for the automated `n=3` MangoHud + GPU telemetry `doom_tda_bench` passes alongside Ian's live built-in JSON run.
- Setting `duration_s=105` for `doom_tda_bench` (vs 110.41 s full render) so MangoHud flushes cleanly before the end-of-run summary screen.
- Adding a UFW rule for Helios `192.168.1.227` and pairing Moonlight (or testing from the already-paired PS Portal) to unblock `cp2077_ian_stream`.

## Key Stage 0 & Stock Window Findings
1. **Hidden FPS cap:** `/etc/forge/MangoHud.conf` sets `fps_limit=119`. Every game launched via `forge-gamescope-run` is capped at 119 FPS unless overridden (our harness uses `bench/mangohud-bench.conf` with `fps_limit=0`).
2. **Display fix (4K240 clean):** ASUS ProArt PA32UCDM (`MCM109`) shows half-screen lines in `RGB` / `YCbCr444` at 4K240 on `620.70.10`. Setting `ColorSpace=1` (`YCbCr422`, Limited range) in `~/.config/forge/display-mode.sh` with `MaxOneHardwareHead` yields clean `3840x2160 @ 240.004 Hz`.
3. **500 W power cap bites in real games:** **DOOM: The Dark Ages** (`Hebeth`, 4K Ultra) sits pinned at **499.4 W** (`SW Power Cap` `0x4`) at 99% GPU utilization and 2767 MHz, proving the 500 W enforced limit (vs 600 W max) throttles real Blackwell gaming loads.
4. **Gaming kernel budget is < 0.01%:** During 30 s of live `cp2077_ian` gameplay (`game_pid=3575745`, `xorg_pid=3556680`, 579K `perf` samples, 0 lost), `nvidia*.ko` did not appear in the top 15 DSOs (`< 0.01%` CPU). Top DSOs: `[JIT] tid 3575745` 45.66%, `[kernel.kallsyms]` 30.29%, `libnvidia-gpucomp.so.620.70.10` 5.54%, `libnvidia-glcore.so.620.70.10` 4.73%, `ntdll.so` 3.32%, `libcef.so` 3.00%, `d3d12core.dll` 2.01%.
   - `drm_ioctl`: **0** calls
   - `nvkms_unlocked_ioctl`: **4,959** (**165.3/s**, ~1 per frame: 4,957 game, 2 Xorg)
   - `nvidia_unlocked_ioctl`: **9,131** (**304.4/s**: 8,767 game, 364 Xorg)
   - `RM_CONTROL`: **8,924** (**297.5/s**) across only 7 codes — **8,546 (95.8%)** are `0x20800308` (`NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`); remaining: `0x2080a0a8` (120, Xorg), `0x20801301` (120, Xorg), `0x2080a009` (60, Xorg), `0x2080a097` (60, Xorg), `0xd01` (12, game), `0x2080110b` (6, game). `RM_ALLOC`: **0**.
5. **Compute kernel budget is ~0%:** Under 100% GPU / 499.78 W `blood-serve` load, `nvidia*.ko` had **0.0000%** of 69,617 `perf` CPU samples (30 s) and only **22 ioctls / 12.428 ms** total over 60 s (**0.0207%** wall time).
6. **Sunshine Main10 is blocked by Sunshine, not NVENC:** `stock-nvfbc-nvenc`, `nvfbc-vulkan`, and `x11-vulkan` all fail HEVC/AV1 Main10 with `Error: cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P`. `capture = kms` fails on X11 `:0` (`WAYLAND_DISPLAY has not been defined`). 8-bit `h264_nvenc`, `hevc_nvenc`, `av1_nvenc` all probe OK even with 23.2 GiB VRAM occupied.
7. **Safety net installed (reboot proof deferred):** Backup initrd `/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`, GRUB entry `"Forge stock 620.70.10 (known-good)"` (`grub-script-check` passed), `safety/guard.sh` (`sp5100_tco` verified at `0xfeb00000`, `/dev/watchdog` 60s heartbeat, `efi_pstore` loaded), `safety/rollback.sh`, and enabled `forge-nv-bootcheck.service`. Note: `/etc/modprobe.d/nvidia-forge.conf` IS inside the initramfs, so modprobe edits need `update-initramfs`. Also `kernel.sysrq=176` does not block root writes to `/proc/sysrq-trigger`.
8. **NVreg reality:** BAR1 is already 32 GiB from UEFI BIOS; `DynamicPowerManagement=3` already disables desktop D3 runtime PM (`nv-reg.h`); `amd_x3d_mode` is already `cache`; NVIDIA uses 8 MSI-X vectors (`184-191`), effective affinity CPUs `5-12` (spans CCD0 + CCD1).

## Metric Definitions
- `avg_fps`: `frames / (sum(frametime_ms) / 1000)`
- `1% low` / `0.1% low`: `1000 / mean(worst 1% or 0.1% frametimes_ms)`
- `p99` / `p99.9`: nearest-rank percentile of `frametime_ms` from MangoHud CSV (`bench/frametimes.py`)
- Multi-run aggregate (`baseline/runs/stock/aggregate.json`): median across `n=3` measured runs (min–max noted where relevant).

## Stock `620.70.10` vs Tuned Stock Table

| Metric | Stock `620.70.10` | Tuned Stock `620.70.10` | Notes / Raw Artifact |
|---|---|---|---|
| Idle VRAM / Power / Temp / P-state / PCIe | Initial point: 457 MiB, 16.86 W, 41.7 C, P8, Gen 1 x16; Stage 0 60s run contaminated by `blood-serve` | pending: reboot | `baseline/raw/stock-busy-bloodserve-60s.json` |
| Enforced power limit | 500.00 W (max 600.00 W; actively caps DOOM at 499.4 W) | pending: reboot | `LIVE-STATE.md`, `aggregate.json` |
| Display mode | `HDMI-0` `3840x2160` @ `240.004 Hz`, `ColorSpace=1` (`YCbCr422`, Limited), `AllowGSYNC=Off` | same (already fixed) | `display-mode.sh` |
| IRQ affinity (`184-191`) | `smp=0-31`, `eff=5-12` (straddles CCD0 & CCD1) | pending: reboot | `safety/stock-manifest.json` |
| `amd_x3d_mode` | `cache` | `cache` (already set) | `LIVE-STATE.md` |
| `forge-smoke.py` | rc=1; `forged` & `forged-state` pass; failed: `comfyui`, `media-api` (listens 8189), `llama-server`, `aquinas`, `kino-upscaler` | pending: reboot | `baseline/raw/stock-smoke.txt` |
| `99-verify-forge.sh` | rc=1; **45 PASS, 3 WARN, 14 FAIL** (inactive on-demand services, missing GGUFs, Tailscale down, UDP GRO off) | pending: reboot | `baseline/raw/stock-verify.txt` |
| `blood-compute` Blackwell sanity | `helios-ultra doctor`: OK (`cuda-sm_120a / ptx-8.8`, 9/11 bins) | pending: reboot | stdout recorded |
| Compute kernel budget (`blood-serve`) | **0.0000%** `perf` CPU samples (30s, 69,617 samples); **22 ioctls / 12.428 ms** (60s = **0.0207%** wall time) | pending: reboot | `baseline/raw/cuda-census-bloodserve.json` |
| Compute RM census (`blood-serve`, 20s) | `0x2a RM_CONTROL`: 7x `0x20801702` (`NV2080_CTRL_CMD_MC_SERVICE_INTERRUPTS`); 0 `RM_ALLOC` | pending: reboot | `baseline/raw/cuda-census-bloodserve.json` |
| Gaming kernel budget (`cp2077_ian`, 30s) | **`nvidia*.ko` < 0.01%** (579K samples); `drm_ioctl=0`, `nvkms=165.3/s`, `nvidia=304.4/s`, `RM_CONTROL=297.5/s` (**95.8%** `0x20800308`), `RM_ALLOC=0` | pending: reboot | `baseline/runs/stock/cp2077_ian/run-1/{ioctl-census.json,perf-dso.txt}` |
| `vkcube_present_immediate` (n=3) | **26,538.58 FPS** avg, 1% low **14,771.27**, 0.1% low **5,095.03**, p99 **0.041 ms**, p99.9 **0.093 ms** | pending: reboot | `baseline/runs/stock/aggregate.json` |
| `vkcube_present_mailbox` | **unsupported** on NVIDIA X11 (`620.70.10`) (`Present mode specified is not supported`) | pending: reboot | `baseline/runs/stock/vkcube_present_mailbox/` |
| `vkcube_present_fifo` (n=3) | **240.01 FPS** avg, median ft **4.167 ms** (PASS), 1% low **208.77**, 0.1% low **177.81** | pending: reboot | `baseline/runs/stock/aggregate.json` |
| `cp2077_ian` (n=3, 4K Borderless, Ian settings) | **166.17 FPS** avg (`165.26–179.68`), 1% low **112.31**, 0.1% low **83.01**, p99 **8.258 ms**, p99.9 **9.188 ms**, 2857 MHz, 434.1 W | pending: reboot | `bench/presets/cp2077-ian.json` (DLSS Auto Transformer2, FG/RT/PT/VSync Off, Reflex On) |
| `cp2077_1080p_low` (n=3, derived 1080p Low) | **240.86 FPS** avg (`240.45–242.67`), 1% low **145.98**, 0.1% low **83.42**, p99 **5.769 ms**, p99.9 **7.564 ms**, max_fps_gt 125 **PASS** | pending: reboot | `bench/presets/cp2077-1080p-low.json` |
| `e33_traversal` (n=3, 54s terrace route) | **97.61 FPS** avg (`97.36–98.20`), 1% low **78.40**, 0.1% low **71.45**, p99 **12.203 ms**, p99.9 **13.707 ms**, 2820 MHz, 431.6 W | pending: reboot | Auto-detected game defaults (NOT Ian's choices): 4K, Epic (3), DLSS Quality=2, FG=251, VSync Off (`bench/presets/e33-default-GameUserSettings.ini`) |
| `doom_tda_bench` — Ian live native JSON (`Hebeth`) | **94.85 FPS** avg, 1% low **71.41**, 0.1% low **64.86**, p99 **13.450 ms**, p99.9 **14.677 ms**, max **19.105 ms** (CPU 251.59, GPU 98.16, 10,472 frames / 110.41 s) | — | `baseline/runs/stock/doom_tda_bench/ian-live-summary.json` |
| `doom_tda_bench` — MangoHud `n=3` (`Hebeth`, 105s) | **94.72 FPS** avg (`93.89–95.24`), 1% low **69.95**, 0.1% low **65.08**, p99 **13.688 ms**, p99.9 **15.016 ms**, 2767 MHz, **499.4 W** (`SW Power Cap`) | pending: reboot | Ian settings: 4K240, Ultra (`U`), PathTracing/HDR Off, Reflex=1, Present From Compute On, native scale 1.00 (`bench/presets/doom-tda-ian-settings.json`, `doom-tda-ian.local`) |
| `cs2_benchmark` | **skipped** per Ian (2026-12-31): `"I would not bother with CS2."` (partial download removed) | skipped | `bench/suite.json` |
| `cp2077_ian_stream` (4K120 AV1 Moonlight) | **pending**: Helios Moonlight has no paired host (`Forge` / `PS Portal` paired on Forge); Forge UFW allows Sunshine only from `192.168.50.0/24` and `tailscale0` (not Helios `192.168.1.227`) | pending: pairing / UFW | Ask Ian |
| Click-to-photon latency | not measured: needs photodiode/LDAT/high-speed camera | not measured | Ask Ian |
| Sunshine Main10 probe (`HEVC`/`AV1` 10-bit) | **FAIL** on `nvfbc-nvenc`, `nvfbc-vulkan`, `x11-vulkan` (`cuda::cuda_t` NV12/YUV444P limit); `kms` fails on X11 (`WAYLAND_DISPLAY` unset) | **Config-only fix does not exist on X11** | `baseline/raw/sunshine-probe-*.log` |
| `nv-kernel.o_binary` / `nv-modeset-kernel.o_binary` | 19,571,872 B / 2,148,168 B | 19,571,872 B / 2,148,168 B | `LIVE-STATE.md` |

## Automated Suite Comparison
See [baseline/BENCH-TABLE.md](baseline/BENCH-TABLE.md) (generated by `python3 bench/report.py`).
