# Forge RTX 5090 — Stage 0 Baseline (Stock `620.70.10` vs Tuned Stock)

Generated: 2026-12-30 on `ian@forge` (Ubuntu 24.04.5, kernel `7.0.0-44-generic`, RTX 5090 `620.70.10`).
Another active session was using `blood-serve` (CUDA, 23.2 GiB VRAM, 499.78 W) and `codex` app-server during Stage 0, so GPU-heavy game benchmarks, runtime power/clock tweaks, and reboots were **not** run.

## Suggestions, not Ian's words
- Treating the current `forge-smoke.py` / `99-verify-forge.sh` results as the stock reference set for later regression comparisons.
- Deferring the `sysrq c` watchdog proof and Step 3 modprobe reboot until Ian approves a reboot window.
- Using `bench/run-game.sh` with `fps_limit=0` (overriding `/etc/forge/MangoHud.conf` without editing it).

## Key Stage 0 Findings
1. **Hidden FPS cap:** `/etc/forge/MangoHud.conf` sets `fps_limit=119`. Every game launched via `forge-gamescope-run` is capped at 119 FPS.
2. **Compute kernel budget is ~0%:** Under 100% GPU / 499.78 W `blood-serve` load, `nvidia*.ko` had **0.0000%** of 69,617 `perf` CPU samples (30 s) and only **22 ioctls / 12.428 ms** total over 60 s (**0.0207%** wall time).
3. **Sunshine Main10 is blocked by Sunshine, not NVENC:** `stock-nvfbc-nvenc`, `nvfbc-vulkan`, and `x11-vulkan` all fail HEVC/AV1 Main10 with `Error: cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P`. `capture = kms` fails on X11 `:0` (`WAYLAND_DISPLAY has not been defined`). 8-bit `h264_nvenc`, `hevc_nvenc`, `av1_nvenc` all probe OK even with 23.2 GiB VRAM occupied.
4. **Safety net installed (reboot proof deferred):** Backup initrd `/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`, GRUB entry `"Forge stock 620.70.10 (known-good)"` (`grub-script-check` passed), `safety/guard.sh` (`sp5100_tco` verified at `0xfeb00000`, `/dev/watchdog` 60s heartbeat, `efi_pstore` loaded), `safety/rollback.sh`, and enabled `forge-nv-bootcheck.service`. Note: `etc/modprobe.d/nvidia-forge.conf` IS inside the initramfs, so modprobe edits need `update-initramfs`. Also `kernel.sysrq=176` does not block root writes to `/proc/sysrq-trigger`.
5. **NVreg reality:** BAR1 is already 32 GiB from UEFI BIOS; `DynamicPowerManagement=3` already disables desktop D3 runtime PM (`nv-reg.h`); `amd_x3d_mode` is already `cache`; NVIDIA uses 8 MSI-X vectors (`184-191`), effective affinity CPUs `5-12` (spans CCD0 + CCD1).

## Metric Definitions
- `avg_fps`: `frames / (sum(frametime_ms) / 1000)`
- `1% low` / `0.1% low`: `1000 / mean(worst 1% or 0.1% frametimes_ms)`
- `p99` / `p99.9`: nearest-rank percentile of `frametime_ms` from MangoHud CSV (`bench/frametimes.py`)

## Stock `620.70.10` vs Tuned Stock Table

| Metric | Stock `620.70.10` | Tuned Stock `620.70.10` | Notes / Raw Artifact |
|---|---|---|---|
| Idle VRAM / Power / Temp / P-state / PCIe | Initial point: 457 MiB, 16.86 W, 41.7 C, P8, Gen 1 x16; 60s run contaminated by `blood-serve` (491-22549 MiB, 82-506 W, P1/P0, Gen 5 x16) | pending: GPU window + reboot | `baseline/raw/stock-busy-bloodserve-60s.json` |
| Enforced power limit | 500.00 W (max 600.00 W) | pending: GPU window | `LIVE-STATE.md` |
| Display mode | `HDMI-0` `3840x2160` @ `119.88 Hz`, `AllowGSYNC=Off` | pending: GPU window | `LIVE-STATE.md` |
| IRQ affinity (`184-191`) | `smp=0-31`, `eff=5-12` (straddles CCD0 & CCD1) | pending: GPU window | `safety/stock-manifest.json` |
| `amd_x3d_mode` | `cache` | `cache` (already set) | `LIVE-STATE.md` |
| `forge-smoke.py` | rc=1; `forged` & `forged-state` pass; failed: `comfyui`, `media-api` (listens 8189), `llama-server`, `aquinas`, `kino-upscaler` | pending: reboot | `baseline/raw/stock-smoke.txt` |
| `99-verify-forge.sh` | rc=1; **45 PASS, 3 WARN, 14 FAIL** (inactive on-demand services, missing GGUFs, Tailscale down, UDP GRO off) | pending: reboot | `baseline/raw/stock-verify.txt` |
| `blood-compute` Blackwell sanity | `helios-ultra doctor`: OK (`cuda-sm_120a / ptx-8.8`, 9/11 bins) | pending: reboot | stdout recorded |
| Compute kernel budget (`blood-serve`) | **0.0000%** `perf` CPU samples (30s, 69,617 samples); **22 ioctls / 12.428 ms** (60s = **0.0207%** wall time) | pending: GPU window | `baseline/raw/cuda-census-bloodserve.json` |
| Compute RM census (`blood-serve`, 20s) | `0x2a RM_CONTROL`: 7x `0x20801702` (`NV2080_CTRL_CMD_MC_SERVICE_INTERRUPTS`); 0 `RM_ALLOC` | pending: GPU window | `baseline/raw/cuda-census-bloodserve.json` |
| Cyberpunk 2077 4K / 1440p (RT Ultra + High) | pending: GPU window (`blood-serve` active) | pending: GPU window | `bench/run-game.sh` ready |
| Expedition 33 (60s fixed scene) | pending: GPU window + Ian save/input | pending: GPU window | AppID `1903340` |
| `vkmark` + `vkcube` present modes 0/1/2 | pending: GPU window (`vkmark` installed) | pending: GPU window | — |
| `nsys` Vulkan submit-to-present | pending: GPU window | pending: GPU window | — |
| Click-to-photon latency | not measured: needs photodiode/LDAT/high-speed camera | not measured | Ask Ian |
| Gaming kernel budget & RM census | pending: GPU window | pending: GPU window | — |
| Sunshine Main10 probe (`HEVC`/`AV1` 10-bit) | **FAIL** on `nvfbc-nvenc`, `nvfbc-vulkan`, `x11-vulkan` (`cuda::cuda_t` NV12/YUV444P limit); `kms` fails on X11 (`WAYLAND_DISPLAY` unset) | **Config-only fix does not exist on X11** | `baseline/raw/sunshine-probe-*.log` |
| Sunshine/Moonlight 4K60 / 4K120 / 4K240 latency | pending: GPU window + Moonlight pairing (`Moonlight 6.2.0` installed on Helios) | pending: GPU window + Moonlight pairing | — |
| `nv-kernel.o_binary` / `nv-modeset-kernel.o_binary` | 19,571,872 B / 2,148,168 B | 19,571,872 B / 2,148,168 B | `LIVE-STATE.md` |

## Automated Suite Comparison
See [baseline/BENCH-TABLE.md](baseline/BENCH-TABLE.md) (generated by `python3 bench/report.py`).
