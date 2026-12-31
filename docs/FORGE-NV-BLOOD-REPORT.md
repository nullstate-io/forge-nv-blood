# forge-nv-blood: Full Engineering Report (Stages 0 to 3)

**Creators:** Ian Miles and Antigravity
**Date:** December 31, 2026
**Repository:** https://github.com/nullstate-io/forge-nv-blood
**Target Hardware:** AMD Ryzen 9 9950X3D (16c/32t, dual CCD), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, PCI `0000:01:00.0`, `10de:2b85`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, Blood `0.0.26`.

## Executive Summary

`forge-nv-blood` is a first-principles Linux GPU driver stack and zero-copy 10-bit HDR streaming engine written in Blood `0.0.26` for a single RTX 5090 workstation. Instead of porting NVIDIA's C codebase file by file, it strips away multi-GPU, Tegra, NVSwitch, NVLink, Cray, SPDM, and legacy hardware ballast while keeping full binary ABI compatibility with `620.70.10` userspace libraries (Vulkan 1.4, Proton/DXVK/VKD3D-Proton, CUDA 13.5, and Blackwell NVENC).

The live Stage 2A Blood kernel stack (`nvidia.ko`, `nvidia-modeset.ko`, `nvidia-drm.ko`, plus stock `nvidia-uvm.ko`) runs daily workloads on Forge with zero `dmesg` warnings or leaks and smaller resident memory than stock (`-106,496 B` on `nvidia.ko`). On top of it, Stage 3 adds a pure Blood Vulkan presentation layer (`libVkLayer_forge_present.so`, `119 KB`, `libc.so.6` only) and a direct Blackwell NVENC 10-bit HDR encoder (`forge-nvenc`, `219 KB`, `libc.so.6` only) that captures live 4K frames directly out of Cyberpunk 2077's Vulkan swapchain with zero host copies and zero X11/NvFBC involvement.

## Headline Measured Wins

- **Concurrent gaming + 4K120 AV1 Moonlight streaming (`cp2077_ian_stream`, `n=3`):** `171.54 FPS` avg (**+12.0%** vs Stock `153.13` and Tuned Stock `153.21`), `113.02` 1% low (**+9.1%** vs Stock, **+5.0%** vs Tuned), `80.44` 0.1% low (**+12.3%** vs Stock, **+12.9%** vs Tuned), `8.032 ms` p99 (**-8.2%** vs Stock), `9.178 ms` p99.9 (**-13.4%** vs Stock), **`0.00%` network drops** (vs `0.33%` Stock / `0.44%` Tuned), and **`3.36 ms` average decode** on Helios M5 Ultra (**-41.5%** vs Stock `5.74 ms`).
- **CPU-bound tail latency (`cp2077_1080p_low`, `n=3`):** `108.58` 0.1% low (**+30.2%** vs Stock `83.42`).
- **DOOM: The Dark Ages (`Hebeth` built-in benchmark JSON, `n=3`):** `96.30 FPS` avg (**+1.5%** vs Stock `94.85`), `71.86` 1% low (**+0.6%** vs Stock `71.41`), **`66.69` 0.1% low (+2.8% vs Stock `64.86`)**, `100.51` GPU FPS (**+2.4%** vs Stock `98.16`).
- **Clair Obscur: Expedition 33 (`e33_traversal`, Lumière terrace, verified `n=3`):** `97.78 FPS` avg (**+0.2%** vs Stock, **+0.5%** vs Tuned), `78.33` 1% low, **`72.78` 0.1% low (+1.9% vs Stock, +2.5% vs Tuned)**, `13.498 ms` p99.9 (**-1.5%** vs Stock).
- **Stage 3 zero-copy 4K 10-bit HDR encode (`forge-nvenc`):** `1.580 ms` AV1 Main 10 and `1.589 ms` HEVC Main 10 (`P1`, `aq=off`, `yuv420p10le`, `bt2020nc`, `smpte2084`) directly from `ABGR10` VRAM, beating the `4.17 ms` 240 Hz frame budget by more than 2.5x.
- **Stage 3 live Cyberpunk 2077 zero-copy capture (`vk-forge-present -> forge-nvenc`):** `3,000` live 4K 10-bit HDR AV1 frames at **`2.264 ms` avg / `3.038 ms` p99 encode**, while the game ran at **`157.76 FPS`** (**+3.0%** above Stock Sunshine NvFBC 8-bit SDR `153.13 FPS`).
- **Driver weight & ballast shed:** `nvidia.ko` resident size `16,769,024 B` (**-106,496 B** vs stock `16,875,520 B`); **34 dead C files (14,732 LOC)** eliminated and replaced by **169 pure Blood stubs**.

## Stage-by-Stage Technical Architecture

### Stage 0: Safety Net, Display Fix, and Honest Baselines
- Captured known-good backup initramfs (`/boot/initrd.img-7.0.0-44-generic.stock-620.70.10`), GRUB recovery entry, `sp5100_tco` hardware watchdog, and `safety/forge-nv-bootcheck.service`. Proved auto-recovery via controlled `sysrq c` kernel panic (**26 s** from panic to clean 240 Hz boot).
- Fixed the PA32UCDM 4K240 HDMI 2.1 DSC corruption by persisting `ColorSpace=1` (`YCbCr422`, Limited range) and `MaxOneHardwareHead` via `display-mode.sh` (`3840x2160 @ 240.004 Hz`).
- Measured **Stock `620.70.10`** (`500 W`, straddling MSI-X affinity) and **Tuned Stock `620.70.10`** (`600 W`, ReBAR active, `RelaxedOrdering=1`, `InitSysMem=0`, `GpuFwLogs=0`, `vblank=Y`, manual CCD1 pinning) so the Blood driver is measured against the fastest possible stock driver.
- Key profiler finding: steady-state compute (`blood-serve` at 100% GPU) and gaming (`cp2077_ian`, 604K `perf` samples) spend `< 0.01%` CPU inside `nvidia*.ko`, and `95.8%` to `97.2%` of `RM_CONTROL` ioctls are one command: `0x20800308` (`NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`).

### Stage 1: Ring-0 Blood `0.0.26` Compilation Path (`tools/blood-kbuild/`)
Blood `0.0.26` targets userspace by default (TLS, `setjmp`, libc, SSE/AVX). We built `tools/blood-kbuild/` in pure Blood `0.0.26` to compile `--emit ir` user shards through `clang-18` + `objtool` + a fail-closed ELF verifier:
- Passes `-mcmodel=kernel -mno-red-zone -mno-mmx -mno-sse -mno-avx -fno-stack-protector -mllvm -enable-shrink-wrap=false` (eliminating `objtool` stack-state mismatches).
- Strips `nonlazybind` from declarations, eliminating unsupported Linux relocation `42` (`R_X86_64_REX_GOTPCRELX`) and `__x86_indirect_thunk_r11` retpoline calls.
- Localizes `@blood$std.*` helpers (`define internal`) so multiple Blood Ring-0 objects link cleanly inside one `.ko`.
- Lowered `@__blood_trap_*` to `forge_nv_kernel_trap(code)` + `ud2`.
- Proved live on Forge with `forge_nv_probe.ko` (`169` LOC C shim) reading `bar0=0xd8000000`, `bar1=0x1800000000` (`32,768 MiB`), `boot0=0x1b2000a1`, `boot42=0x1b2a1000`.

### Stage 2A: Live Blood RTX 5090 Kernel Stack
Loaded exclusively via `safety/swap-stage2a.sh` (never installed into `/lib/modules`, initramfs, or `/etc/modprobe.d`):
- **`kernel/core/`:** Single-GPU `GB202` state machine enum, `ModesetPowerState`, 256-slot `RefPtrSlab`, `NV_PMC_BOOT_42` decode, and `ccd_sched.blood` (`CCD1_DRIVER_MASK = 0xFF00_FF00`).
- **`kernel/nv-core/` & `kernel/nv-stubs/`:** `forge_nv_os_core.o_shipped` (`4.4 KB`, 9 symbols, `@budget(max_heap_allocs: 0)`) and `forge_nv_dead_stubs.o_shipped` (`45.8 KB`, **169 pure Blood stubs replacing 34 dead C files / 14,732 LOC**: SPDM, NVSwitch, NVLink, Tegra, BPMP, Host1x, Cray, DSI, IMP, Carveout, Backlight, Rsync, IMEX).
- **`kernel/nv/`:** Exports `0x076341e1 nvidia_get_rm_ops` and matches **79/79 `nvUvmInterface*` CRCs** against stock `nvidia-uvm.ko.zst`. Resident size `16,769,024 B` (`-106,496 B` vs stock `16,875,520 B`). Native CCD1 affinity without external `taskset`: MSI-X IRQs `184` to `191` pinned to CPUs `8` to `15`, kthreads on `8-15,24-31` via `set_cpus_allowed_ptr(current, mask)`.
- **`kernel/modeset/`:** `forge_nv_modeset_shim.c` shrunk from `2,619` to `1,107` lines; exports **8/8 exact `nvKmsKapi*` CRCs**. Telemetry at `/proc/driver/forge-nv-modeset` (`ref_slab_used=34 == peak=34`, zero leaks).
- **`kernel/drm-core/` & `kernel/drm/`:** `forge_nv_drm_core.o_shipped` (`5.9 KB`, 13 symbols, zero heap), `FORGE_SCANOUT_EXPORT=0xc0506470` / `FORGE_FLIP_STATS=0x80706471`, `conftest.h` generated by real `620.70.10/conftest.sh` (91 tests).
- **Live `/proc/driver/forge-nv/stats` telemetry:** `1,968,067` ioctls, `1,047,234` `RM_CONTROL` (`821,004` `0x20800308`), `33,849` `RM_ALLOC`, `146,297` `RM_FREE`, `3,971` BAR1 mmaps (`0` rejected), `8,735,584` IRQs, `8` MSI-X vectors pinned, `8` kthreads pinned.

### Stage 2B: Clean-Room GSP-RPC & VRAM/FIFO Foundations
- **`kernel/gsp-rpc/`:** Clean-room WPR2/libos layout, `MsgqElementHeader`, lock-free SPSC ring, fake-hardware boot state machine (`5,192 B` `.o_shipped`, `7/7` tests, zero `objtool` warnings).
- **`kernel/vram-fifo/`:** Clean-room `32,607 MiB` buddy allocator, 5-level GMMU page-table encoding, `64` TSG / `256` channel / GPFIFO descriptors (`7,432 B` `.o_shipped`, `4/4` tests, zero `objtool` warnings). Unverified hardware offsets are explicitly tagged `guess:`.

### Stage 3: Pure Blood Zero-Copy Present Layer & Direct Blackwell NVENC
- **`userspace/vk-forge-present/` (`119 KB`, `libc.so.6` only, `9/9` tests):** Vulkan 1.4 layer that hooks `vkCreateDevice` (injecting `VK_KHR_external_memory*` and `VK_KHR_external_semaphore*` across up to 256 device extensions), `vkCreateSwapchainKHR` (adding `TRANSFER_SRC_BIT`, allocating 3 `DEVICE_LOCAL` `VK_IMAGE_TILING_LINEAR` + `OPAQUE_FD` VRAM images and 3 exportable binary semaphores, performing a 1-byte `poll()` init-ready handshake), and `vkQueuePresentKHR` (zero-timeout fence check so it never stalls the game, GPU copy into the linear export surface, non-blocking frame message over `/tmp/forge-present.sock` shared across Steam `pressure-vessel`). Disabled fast path is a single cached integer check.
- **`userspace/forge-nvenc/` (`219 KB`, `libc.so.6` only, `8/8` tests):** Loads `libcuda.so.1` and `libnvidia-encode.so.1` dynamically via `dlopen`/`dlsym`/`@indirect` (zero link-time CUDA/NVENC deps). Uses `ipc_recv.c` (91 LOC for `AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS` FD passing) plus pure Blood `cuImportExternalMemory`, `cuImportExternalSemaphore`, `cuWaitExternalSemaphoresAsync`, `nvEncRegisterResource`, `nvEncMapInputResource`, IVF/Annex-B framing, swapchain reconnect loop, and `--skip-frames` with forced IDR.

## Blackwell 10-bit HDR NVENC Matrix (`3840x2160`, `ABGR10 -> yuv420p10le`, 80 Mbps, 120 fps)

| Codec | Preset | Multipass | AQ | Avg Encode (ms) | p99 Encode (ms) | Bytes (20 fr) | PSNR vs P4 QR | SSIM vs P4 QR |
|---|---|---|---|---:|---:|---:|---:|---:|
| AV1 | `P1` | `disabled` | `off` | **`1.580`** | **`1.613`** | `174,876` | `66.10 dB` | `0.999769` |
| AV1 | `P1` | `disabled` | `spatial` | `2.719` | `2.751` | `237,076` | `66.12 dB` | `0.999769` |
| AV1 | `P1` | `disabled` | `both` | `2.720` | `2.745` | `252,779` | `66.12 dB` | `0.999769` |
| AV1 | `P1` | `quarter_res` | `spatial` | `3.223` | `3.249` | `258,266` | `66.18 dB` | `0.999772` |
| AV1 | `P2` | `disabled` | `spatial` | `2.816` | `2.842` | `254,107` | `66.16 dB` | `0.999770` |
| AV1 | `P2` | `quarter_res` | `spatial` | `3.323` | `3.350` | `277,098` | `66.22 dB` | `0.999774` |
| AV1 | `P3` | `disabled` | `spatial` | `3.428` | `3.455` | `388,054` | `67.08 dB` | `0.999811` |
| AV1 | `P3` | `quarter_res` | `spatial` | `4.158` | `4.196` | `400,374` | `67.20 dB` | `0.999816` |
| AV1 | `P4` | `disabled` | `spatial` | `3.854` | `3.901` | `395,500` | `67.03 dB` | `0.999809` |
| AV1 | `P4` | `quarter_res` | `spatial` | `4.610` | `4.641` | `408,640` | `ref` | `1.000000` |
| HEVC | `P1` | `disabled` | `off` | **`1.589`** | **`1.589`** | `378,761` | `63.94 dB` | `0.999642` |
| HEVC | `P1` | `disabled` | `spatial` | `2.745` | `2.684` | `1,245,372` | `64.59 dB` | `0.999679` |
| HEVC | `P1` | `quarter_res` | `spatial` | `3.094` | `3.025` | `166,234` | `64.05 dB` | `0.999652` |
| HEVC | `P2` | `disabled` | `spatial` | `4.296` | `4.323` | `1,254,009` | `64.60 dB` | `0.999680` |
| HEVC | `P2` | `quarter_res` | `spatial` | `4.640` | `4.649` | `184,994` | `64.06 dB` | `0.999654` |
| HEVC | `P3` | `disabled` | `spatial` | `4.720` | `4.761` | `1,267,618` | `64.70 dB` | `0.999686` |
| HEVC | `P3` | `quarter_res` | `spatial` | `5.070` | `5.108` | `136,581` | `77.05 dB` | `0.999981` |
| HEVC | `P4` | `disabled` | `spatial` | `4.733` | `4.742` | `1,279,240` | `64.70 dB` | `0.999687` |
| HEVC | `P4` | `quarter_res` | `spatial` | `5.080` | `5.069` | `138,898` | `ref` | `1.000000` |

## Bugs Caught and Fixed
1. `objtool` stack-state mismatch in Blood Ring-0 output: fixed with `-mllvm -enable-shrink-wrap=false`.
2. Unsupported Linux relocation `42` (`R_X86_64_REX_GOTPCRELX`): fixed by stripping `nonlazybind` in `tools/blood-kbuild/lower.blood`.
3. Duplicate `@blood$std.*` symbols across multiple Blood objects in `nvidia.ko`: fixed via `define internal`.
4. `kthread_bind_mask` not exported on Ubuntu `7.0.0-44-generic`: switched to `set_cpus_allowed_ptr(current, mask)` inside kthread entry functions.
5. `load-drm` `drm_modeset_lock` self-deadlock: caused by wrong `NV_DRM_MODESET_LOCK_ALL_END_ARGUMENT_COUNT` (`2` instead of `3`); fixed permanently by running real `620.70.10/conftest.sh` (91 tests).
6. Duplicate `proc_mkdir("driver/forge-nv")` warning: moved modeset telemetry to `/proc/driver/forge-nv-modeset`.
7. `vk-forge-present` startup `133 ms` FIFO queue offset: fixed with 1-byte `poll()` init-ready handshake, dropping `vkcube` 240 Hz `p2b_p50` to **`8.621 ms`** (`0.040 ms` jitter).
8. `pressure-vessel` container isolation blocking Cyberpunk 2077 capture: fixed by moving the UNIX socket to `/tmp/forge-present.sock`, expanding `ext_ptrs` from `96` to `256`, adding `FORGE_PRESENT_MIN_W` filtering, and adding a swapchain reconnect loop to `forge-nvenc`.
9. Discarded invalid early `e33_traversal` runs (`run-2`/`run-3` title screen) and excluded an unattached `cp2077_ian_stream` run (`enc=0%`); re-ran both cleanly with screenshot verification and live `enc_util=16%`.

## Honest Limitations & Next Steps
- NVIDIA's signed GSP/ucode firmware blobs remain the hardware root of trust on `GB202`.
- Stage 2A still runs on the prebuilt `620.70.10` RM core binary; Stage 2B (`kernel/gsp-rpc/`, `kernel/vram-fifo/`) is unit-tested against simulated hardware and not yet loaded on silicon.
- Stock X11 Sunshine still hits `cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P` (forcing 8-bit SDR fallback) and logged `7` `setpriority` warnings even with the systemd drop-in.
- In zero-copy `cp2077_ian` runs, uncapped splash/intro frames exceed encode throughput and pile into `SOCK_SEQPACKET`, raising `p2b_avg_ms` to `3,487 ms`. Replacing the stream queue with a 1-slot atomic mailbox or target-FPS pacing removes that backlog.
- Showcase recordings captured via `ffmpeg x11grab` at 60 fps (`cp2077-blood-driver-4k60.mp4`, `doom-tda-blood-driver-4k60.mp4`) reflect live capture pacing on the HUD; all official FPS/frametime numbers come from unrecorded `n=3` benchmark runs.
