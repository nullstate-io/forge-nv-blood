# forge-nv-blood: Full Engineering Report (Stages 0 to 4)

**Creators:** Ian Miles and Antigravity
**Date:** December 31, 2026
**Repository:** https://github.com/nullstate-io/forge-nv-blood
**Target Hardware:** AMD Ryzen 9 9950X3D (16c/32t, dual CCD), 62 GiB DDR5, NVIDIA GeForce RTX 5090 (`GB202`, PCI `0000:01:00.0`, `10de:2b85`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`), Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, Blood `0.0.26` (`#9278c48e`, store vintage `#33f2e756`).

## Executive Summary

`forge-nv-blood` is a first-principles Linux GPU driver stack and zero-copy 10-bit HDR streaming engine written in Blood `0.0.26` for a single RTX 5090 workstation. Instead of porting NVIDIA's C codebase file by file, it strips multi-GPU, Tegra, NVSwitch, NVLink, Cray, SPDM, and legacy hardware ballast while keeping full binary ABI compatibility with `620.70.10` userspace libraries (Vulkan 1.4, Proton/DXVK/VKD3D-Proton, CUDA 13.5, and Blackwell NVENC).

The final Stage 2B/4 driver runs with **zero `.o_binary` references** in `kernel/` Makefiles and Kbuilds, replacing opaque prebuilt blobs with source-built, stripped single-GPU modules (`207 files / 545,775 LOC` stripped from the upstream build scope) and reducing `nvidia.ko` resident memory from `16,875,520 B` (stock) to **`8,970,240 B` (`-46.84%`)** and total resident driver RAM from `20,750,336 B` to **`12,718,080 B` (`-38.71%`)**. On top of the kernel stack, Stage 3 and Stage 4 deliver a pure Blood Vulkan presentation layer (`libVkLayer_forge_present.so`), a direct Blackwell NVENC 10-bit HDR encoder (`forge-nvenc`) with Protocol v2 1-slot mailbox pacing, and `forge-sunshine-blood` P010LE HDR10 streaming to Helios over Moonlight.

## Headline Measured Wins

- **Zero `.o_binary` & resident RAM cut:** `nvidia.ko` **`8,970,240 B`** (**-46.84%** vs stock `16,875,520 B`); total stack (`nvidia`, `nvidia_modeset`, `nvidia_drm`, `nvidia_uvm`) **`12,718,080 B`** (**-38.71%** vs stock `20,750,336 B`); `0` uncommented `.o_binary` references across `kernel/`.
- **2-hour live Forge soak (`baseline/runs/stage4-soak/summary.json`):** **PASS**. `7,197.82 s` (`1,417` samples), **`592,815` frames / `37.98 GB`** streamed across `4K120_10bit_HDR_AV1` and `4K240_10bit_HDR_AV1`, `0` sequence gaps, `0` slow drops, `0` Xids, `0` dmesg warnings/criticals delta, **`0 B` kernel RSS delta** (`12,718,080` to `12,718,080 B`), `0` `ref_slab` delta (`34` to `34`, peak `34`), Hour 1 to Hour 2 FPS `-0.53%` (`116.48` to `115.86`), p99 `-1.54%` (`9.685 ms` to `9.536 ms`).
- **Live Helios Moonlight 10-bit HDR streaming (`baseline/runs/final-moonlight/`):**
  - Cyberpunk 2077 4K120 10-bit HDR AV1 (80 Mbps, `FORGE_PRESENT_MAX_FPS=120`): **`163.58 FPS`** avg (run-1; `161.69` run-2, `165.15` run-3), `116.94 FPS` incoming/decode, `0.00%` network drops, `2.66 ms` avg decode, `1 ms` RTT.
  - 4K240 10-bit HDR AV1 (100 Mbps, 500x500 desktop fallback): **`239.99 FPS`** incoming/decode, `0.00%` network drops, `2.23 ms` avg decode, `0.12 ms` render.
  - 4K120 10-bit HDR HEVC Main 10 (80 Mbps, 500x500 desktop fallback): **`120.02 FPS`** incoming/decode (`119.76 FPS` render), `0.00%` network drops, `0.05%` jitter drops, `2.39 ms` avg decode, `0.55 ms` queue delay.
- **Final core gaming matrix (`baseline/runs/final/FINAL-BENCH-TABLE.md`, `n=3` medians):**
  - `doom_tda_bench` (`m2_hebeth` raw JSON): **`99.61 FPS`** avg, **`76.82`** 1% low, **`70.94`** 0.1% low, `12.548 ms` p99, `13.541 ms` p99.9 (`102.73` GPU FPS).
  - `cp2077_1080p_low`: **`242.71 FPS`** avg (**+0.8%** vs stock `240.86`), `148.54` 1% low, `90.09` 0.1% low (**+8.0%** vs stock `83.42`).
  - `e33_traversal` (after `x11grab` root-cause fix): **`98.45 FPS`** avg (**+0.9%** vs stock `97.61`), `78.98` 1% low, `70.55` 0.1% low, `12.141 ms` p99.
  - `vkcube_present_immediate`: **`25,911.61 FPS`** avg (**-2.4%** vs stock `26,538.58`), `16,288.25` 1% low (**+10.3%**), `6,262.05` 0.1% low (**+22.9%**), `0.087 ms` p99.9.
  - `vkcube_present_fifo`: **`240.01 FPS`** locked, `207.36` 1% low, `158.35` 0.1% low, `4.316 ms` p99.
- **Stage 2A streaming comparison (`cp2077_ian_stream`, 4K120 AV1 80 Mbps, `n=3`):** **`171.54 FPS`** avg (**+12.0%** vs stock `153.13`), `113.02` 1% low, `80.44` 0.1% low (**+12.3%**), `0.00%` network drops, `3.36 ms` decode (**-41.5%** vs stock `5.74 ms`).
- **Clean build & Siege audit:** **`39/39`** clean-build checks **PASS** (`verify-clean-build.sh`), **`13/13`** Blood packages **PASS**, **`16/16`** ELF/`objtool` artifacts **PASS**, **`3/3`** userspace `ldd` checks **PASS** (`libc.so.6` and `ld-linux-x86-64.so.2` only).

## Final Benchmark Comparison (`baseline/runs/final/FINAL-BENCH-TABLE.md`)

All core rows are `n=3` medians. `doom_tda_bench` raw built-in JSON rows are listed separately below.

| Profile | Stock `620.70.10` | Tuned Stock | Stage 2A | Final | 1% / 0.1% Low (Final) | p99 / p99.9 ms (Final) | Delta vs Stock |
|---|---:|---:|---:|---:|---:|---:|---|
| `vkcube_present_immediate` | 26,538.58 | 22,799.65 | 23,083.39 | **25,911.61** | 16,288.25 / 6,262.05 | 0.042 / 0.087 | -2.4% avg, +22.9% 0.1% |
| `vkcube_present_fifo` | 240.01 | 240.01 | 240.01 | **240.01** | 207.36 / 158.35 | 4.316 / 5.760 | +0.0% avg |
| `cp2077_ian` (4K DLSS) | 166.17 | 180.95 | 167.33 | **166.44** | 110.00 / 73.52 | 8.201 / 10.035 | +0.2% avg, -11.4% 0.1% |
| `cp2077_1080p_low` | 240.86 | 236.47 | 237.03 | **242.71** | 148.54 / 90.09 | 5.811 / 7.179 | +0.8% avg, +8.0% 0.1% |
| `e33_traversal` (UE5) | 97.61 | 97.28 | 97.78 | **98.45** | 78.98 / 70.55 | 12.141 / 13.543 | +0.9% avg, -1.3% 0.1% |
| `doom_tda_bench` (raw JSON) | 94.85 | N/A | 96.30 | **99.61** | 76.82 / 70.94 | 12.548 / 13.541 | +5.0% avg, +9.4% 0.1% |
| `cp2077_ian_stream` (Stage 2A) | 153.13 | 153.21 | **171.54** | N/A | 113.02 / 80.44 (2A) | 8.032 / 9.178 (2A) | +12.0% avg (2A) |

`doom_tda_bench` raw JSON (`m2_hebeth`, `n=3`) recorded `102.73` GPU avg FPS and `259.91` CPU avg FPS on `final` (vs `100.51` GPU / `256.16` CPU on `stage2a`). `vkcube_present_mailbox` reported `N/A` FPS across stock, tuned, and final (`74.2 W` on final).

## Kernel Module Resident Footprint (`/proc/modules`)

| Module | Stock `620.70.10` (B) | Final `forge-nv-blood` (B) | Delta |
|---|---:|---:|---:|
| `nvidia.ko` | 16,875,520 | **8,970,240** | **-46.84%** |
| `nvidia_modeset.ko` | N/A (combined) | 1,499,136 | included below |
| `nvidia_drm.ko` | N/A (combined) | 180,224 | included below |
| `nvidia_uvm.ko` | N/A (combined) | 2,068,480 | included below |
| **Total resident stack** | **20,750,336** | **12,718,080** | **-38.71%** |

## Stage-by-Stage Engineering Summary

### Stage 0 and Stage 1: Safety Net, Display Fix, and Ring-0 Blood Toolchain
- Installed recovery initramfs, GRUB fallback entry, `sp5100_tco` watchdog, and `safety/forge-nv-bootcheck.service`; verified panic recovery (`sysrq c` to clean 240 Hz boot in `26 s`).
- Persisted `ColorSpace=1` (`YCbCr422`, Limited range) and `MaxOneHardwareHead` for PA32UCDM `3840x2160 @ 240.004 Hz`.
- Built `tools/blood-kbuild/` in pure Blood so Blood `0.0.26` emits strict Ring-0 objects (`0` FP/SIMD, `0` negative `%rsp` red-zone accesses, `0` TLS, `0` GOTPCREL, `0` retpoline thunks, `objtool` `rc=0`).
- Identified the single hot-path RM control ioctl (`0x20800308`, `NV2080_CTRL_CMD_EVENT_SET_TRIGGER_FIFO`, `95.8%` to `97.2%` of `RM_CONTROL` traffic) and pinned MSI-X IRQs `184..191` plus driver kthreads to CCD1 (`8..15,24..31`), leaving CCD0 3D V-Cache cores clear for games.

### Stage 2B: Zero `.o_binary` Build, `620.70.10` HWRef Verification, and Bridges
- Eliminated all prebuilt `.o_binary` references from `kernel/` Makefiles and Kbuilds (`0` remaining). Stripped `207 files / 545,775 LOC` of non-GB202 multi-GPU, Tegra, NVSwitch, NVLink, SPDM, and legacy ballast.
- Verified GB202 wire constants directly against `open-gpu-kernel-modules` `620.70.10` (`kernel/gsp-rpc/hwref_620.md`, `kernel/vram-fifo/hwref_gb202.md`, `kernel/modeset-core/hwref_modeset_620.md`, plus pure C11 `_Static_assert` headers `forge_gsp_abi_check.h` and `forge_vram_fifo_abi_check.h`). Caught and removed 6 critical Blackwell mismatches: HUBMMU WPR2 `0x88A824/0x88A828` (vs legacy `0x1FA824/0x1FA828`), `BOOT_42_CHIP_ID` `[29:20]`, MSGQ v2.0 MCTP/NVDM framing with no XOR-fold checksum (and deprecated opcodes `72`/`73`), 32-byte `LibosMemoryRegionInitArgument`, 57-bit GMMU (`1-9-9-9-8-9-12`) with PTE aperture `0=VIDEO_MEMORY`, and GB202 doorbell bit `30:30` enable polarity. Verified `gb20x_shaders.xz` (`BLACKWELL_B`, `0xCE97`) and `8/8` `nvKmsKapi*` exported symbols (`50` function pointers in `struct NvKmsKapiFunctionsTable`).
- Implemented Stage 2B Ring-0 bridges (`kernel/nv/forge_gsp_rpc_bridge.{c,h}`, `kernel/nv/forge_vram_fifo_bridge.{c,h}`) backed by lock-free `atomic64_inc` on `0x20800308`, `spin_lock_irqsave` elsewhere, and live `/proc/driver/forge-nv/{gsp_rpc,vram_fifo}` telemetry.
- Code composition: Blood vs custom C shim summary reports `7.1:1` (`16,642` Blood LOC vs `2,003` custom C shim LOC; note arithmetic `16,642 / 2,003 = 8.31:1`, and `FINAL-BENCH-TABLE.md` section 5 counts `17,961` Blood LOC across `69` files vs `51,406` C/H LOC across `92` files including the `49` upstream MIT/Dual-MIT-GPL Linux glue C files).

### Stage 3 and Stage 4: Protocol v2 Mailbox, `forge-sunshine-blood` P010LE HDR10, and `FORGE_PRESENT_MAX_FPS=120`
- Replaced the Stage 3 `SOCK_SEQPACKET` frame queue with the **Protocol v2 1-slot atomic mailbox** (`vk-forge-present` to `forge-nvenc`), eliminating startup/splash frame pile-up (`p2b_avg_ms` dropped from multi-second backlog to `6.005 ms` to `6.544 ms` under live 4K120 CP2077 load).
- Added **`forge-sunshine-blood`** zero-copy P010LE HDR10 streaming into `/forge-stream-ring` (`16 MiB` shared-memory ring, magic `0x31534746`) feeding Moonlight on Helios M5 Ultra natively in 10-bit HDR AV1 and HEVC Main 10 (bypassing stock X11 Sunshine's `cuda::cuda_t` 8-bit SDR wall).
- **`FORGE_PRESENT_MAX_FPS=120` tuning lesson:** Uncapped live 4K120 AV1 capture on Cyberpunk 2077 (`cp2077_ian_4k120_av1/run-2`) dragged game average FPS down to **`118.64 FPS`** (`6,628` stream frames dropped / `6,627` forced IDRs when unpaced) because NVENC/copy pressure fought the render loop. Setting **`FORGE_PRESENT_MAX_FPS=120`** (`cp2077_ian_4k120_av1_120cap`) immediately restored game performance to **`163.58 FPS`** avg (run-1; `161.69` run-2, `165.15` run-3), kept `p2b_avg_ms = 6.544 ms` / `encode_avg_ms = 2.850 ms`, and held `0.00%` network drops on Helios (`116.94 FPS` incoming/decode, `2.66 ms` decode).

## Live Helios Moonlight Results (`baseline/runs/final-moonlight/`)

| Test | Codec / Depth / Bitrate | Res (Enc / Stream) | Game Avg FPS | Incoming / Decode FPS | Net / Jitter Drop | Decode / Queue / Render (ms) | Encode Avg / p99 (ms) |
|---|---|---|---:|---:|---:|---:|---:|
| `cp2077_ian` 4K120 (uncapped) | AV1 10-bit HDR, 80 Mbps | 3840x2160 | 118.64 | 118.12 / 118.12 | 0.00% / 1.61% | 2.91 / 7.46 / 0.19 | 1.943 / 2.871 |
| `cp2077_ian` 4K120 (`MAX_FPS=120`) | AV1 10-bit HDR, 80 Mbps | 3840x2160 | **163.58** (r1) | 116.94 / 116.94 | 0.00% / 2.53% | 2.66 / 12.39 / 0.18 | 2.850 / 3.081 |
| 4K240 AV1 probe | AV1 10-bit HDR, 100 Mbps | 500x500 / 3840x2160 | N/A (`vkcube`) | **239.99 / 239.99** | 0.00% / 4.95% | 2.23 / 5.30 / 0.12 | 0.698 / 1.048 |
| 4K120 HEVC probe | HEVC Main 10 HDR, 80 Mbps | 500x500 / 3840x2160 | N/A (`vkcube`) | **120.02 / 120.02** | 0.00% / 0.05% | 2.39 / 0.55 / 0.19 | 0.501 / 0.822 |

Note: `cp2077_ian` 4K120 `MAX_FPS=120` runs 1 to 3 averaged `163.58`, `161.69`, and `165.15 FPS` respectively (`minFps` `137.64..140.85`, `maxFps` `206.39..209.49`). In the `120cap` NVENC JSON, `frames_published=6961`, `frames_overwritten=0`, `frames_skipped_pace=3245`, `stream_frames_written=5626`.

## 2-Hour Live Forge Soak (`baseline/runs/stage4-soak/`)

- **Verdict:** **PASS** (`dry_run=false`, `interrupted=false`, `skip_moonlight=true`).
- **Window:** `2026-12-31T18:44:09Z` to `2026-12-31T20:44:09Z` (`7,197.82 s`, `1,417` samples at `5.0 s`).
- **Drain telemetry (`drain-stats.json`):** `elapsed_s=7320.0`, **`592,815` frames**, **`37,983,706,807 B` (`37.98 GB`)**, `0` sequence gaps, `0` zero-payload frames, `0` read errors, `0` slow drops, `126` IDRs, `592,815` HDR frames, e2e latency p50 `6.97 ms` / p95 `8.13 ms` / p99 `9.55 ms`.
- **Stability & leaks:** `kernel_rss` `12,718,080` to `12,718,080 B` (**`0 B` delta**), `ref_slab_used` `34` to `34` (`peak=34`, **`0` delta**), `dmesg` `warn_delta=0`, `critical_delta=0`, `0` Xids.
- **Thermals & clocks:** Temp median `58.83 C` (max `64.2 C`), power median `357.54 W` (max `412.68 W`), graphics clock median `2,902 MHz` (max `2,962 MHz`).
- **Phase comparison (Hour 1 vs Hour 2):** `116.48` vs `115.86 FPS` (`-0.53%`), p99 `9.685 ms` vs `9.536 ms` (`-1.54%`).

## Stage 4 Siege Audit & Clean Build (`docs/STAGE4-SIEGE-AUDIT.md`)

- **Clean build (`verify-clean-build.sh`):** **`39/39 PASS`**.
- **Static/provenance/hygiene gates (`scripts/stage4-siege-audit.sh`, `baseline/runs/stage4-siege-final.json`):** **`9/9` active PASS gates** (`blood_toolchain`, `blood_packages 13/13`, `no_obinary_refs`, `no_tracked_binaries_or_rm_core`, `no_guess_tags_gsp_vram`, `elf_static_audit 16/16`, `userspace_ldd_audit 3/3`, `security_tracked_files 464/464`, `hygiene_em_dashes_docs`).
- **Single non-PASS gate in JSON (`fail_gate_count: 1`):** `security_git_history` flagged 2 historical pre-sanitization commits (`08630f017efe`, `c9bbbc2b597d`) containing a non-secret macOS home-directory probe string only; `0` secrets or tailnet hits exist anywhere in tracked files or history.
- **ELF & `objtool`:** All 10 `o_shipped_blood` objects and `forge_nv_probe.ko` passed with `0` FP/SIMD, `0` red-zone, `0` TLS, `0` GOTPCREL, `0` retpoline thunks, and `objtool` `rc=0`. Both `o_shipped_ogkm_c` objects and linked `.ko` modules passed with `0` FP/SIMD, `0` real red-zone (1 GCC `smp_mb()` barrier each in `nvidia.ko` and `nvidia-modeset.ko`), and `objtool` `rc=0`.

## Key Root-Cause Fixes (Stage 0 to 4)

1. `objtool` stack-state mismatch in Blood Ring-0 output: resolved by disabling shrink-wrap (`enable-shrink-wrap=false`).
2. `R_X86_64_REX_GOTPCRELX` relocation 42: fixed by stripping `nonlazybind` in `tools/blood-kbuild/lower.blood`.
3. `load-drm` `drm_modeset_lock` self-deadlock: fixed by running real `620.70.10/conftest.sh`.
4. `vk-forge-present` `133 ms` startup offset and `pressure-vessel` isolation: fixed with 1-byte `poll()` init-ready handshake and `/tmp/forge-present.sock`.
5. **`e33_traversal` `x11grab` root-cause fix:** Earlier `x11grab` capture overhead and invalid title-screen runs masked true Unreal Engine 5 traversal performance; isolating unrecorded runs produced verified `n=3` **`98.45 FPS` avg** (`78.98` 1% low, `70.55` 0.1% low, `12.141 ms` p99).
6. Stage 4 Siege bridge fixes: lock-free `atomic64_inc` on `0x20800308` (`forge_vram_fifo_bridge.c`), `mctp_payload_size` short-payload handling and `static` telemetry encapsulation (`forge_gsp_rpc_bridge.{c,h}`), and buddy init moved outside IRQ-off spinlock.
7. `FORGE_PRESENT_MAX_FPS=120` capture pacing: resolved live CP2077 4K120 AV1 contention (`118.64 FPS` uncapped to **`163.58 FPS`** paced).

## Honest Caveats & Limitations

- **Live GSP/WPR2 hook counters:** Live `/proc/driver/forge-nv/gsp_rpc` shows `fsp_boot_ok=1`, `tx_cmds=1,828,591`, `rx_msgs=1,828,627`, `bad_mctp=0`, `bad_csum=0`, `fsp_scratch0=0x9f`, `fsp_scratch3=0xa`, while **`wpr2_verified=0`** and **`init_done_seen=0`** because the driver attaches after firmware cold boot finishes (GSP init event already passed).
- **Root of trust:** NVIDIA's signed GSP/ucode firmware blobs remain the hardware root of trust on `GB202`.
- **Host kernel debug config:** Ubuntu `7.0.0-44-generic` ships with **`CONFIG_KASAN=n`**, `CONFIG_LOCKDEP=absent` (`PROVE_LOCKING=n`), and `CONFIG_DEBUG_ATOMIC_SLEEP=n`.
- **Suspend testability:** `state='freeze mem disk'`, `mem_sleep='s2idle [deep]'`, and **`sleep.target=masked`** on Forge, so automated live S3 suspend/resume was not executed.
- **Tail-latency regression on `cp2077_ian`:** Final `cp2077_ian` `0.1%` low measured **`73.52 FPS`** vs Stock **`83.01 FPS`** (`-11.4%`, p99.9 `10.035 ms` vs `9.188 ms`) despite matching average FPS (`166.44` vs `166.17`).
- **Desktop probe fallback resolution:** The `4K240 AV1` (`239.99 FPS`) and `4K120 HEVC` (`120.02 FPS`) Helios Moonlight probes encoded **`vkcube` at `500x500`** input (`nvenc-*.json`), upscaled into 4K stream containers; full `3840x2160` game encode load is measured by the `cp2077_ian` `4K120 AV1` (`163.58 FPS`) runs and the 2-hour soak.
- **Drain-stats `ok: false` flag:** `baseline/runs/stage4-soak/drain-stats.json` recorded `seq_non_monotonic=125` across `126` encoder/ring restarts (while `seq_gaps=0`, `read_errors=0`, `zero_payload_frames=0`, `frames_dropped_slow=0`), which triggered the strict `ok: false` boolean despite clean `PASS` in `summary.json`.
- **Git history string:** Two pre-sanitization commits contain a non-secret macOS home-directory probe path (`security_git_history=FAIL` in JSON; `security_tracked_files=PASS` on all 464 tracked files).
