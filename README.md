# forge-nv-blood

An experimental Linux GPU driver build and Vulkan-to-NVENC capture/streaming stack for a single NVIDIA GeForce RTX 5090 (Blackwell `GB202`), built by **Ian Miles** and **Antigravity**.

`forge-nv-blood` compiles NVIDIA's open-source `620.70.10` RM and NVKMS core from upstream source with non-GB202 code pruned, pairs it with small Ring-0 [Blood](https://github.com/blood-lang/blood) modules (observer hooks, opt-in policies, refcount slab, and dead-code stubs), and adds a pure-Blood userspace Vulkan capture layer, direct Blackwell NVENC encoder, and shared-memory bitstream ring. It preserves strict `620.70.10` kernel and userspace ABI compatibility (`102/102` symbol CRCs match stock `620.70.10`).

## What Holds Up

* **Same `620.70.10` stock ABI:** `scripts/verify-symvers-crc.py` passes `102/102` cross-module symbol CRCs (`nvidia_get_rm_ops=0x076341e1`, `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*`, `8/8` `nvKmsKapi*`). Stock `nvidia-uvm.ko` binds unchanged, and CUDA 13.5, Vulkan 1.4, and Proton/DXVK/VKD3D-Proton run without userspace changes.
* **38.7% smaller loaded kernel module image:** Total static image size in `/proc/modules` across `nvidia`, `nvidia_modeset`, `nvidia_drm`, and `nvidia_uvm` dropped from **20,750,336 B (19.79 MiB)** on stock `620.70.10` (`DESIGN.md` table; no raw stock `/proc/modules` capture is committed) to **12,718,080 B (12.13 MiB)** on the Blood `0.0.26` benchmark build (**`-38.7%`**, `-8,032,256 B`; live Blood `0.0.28` build is **12,775,424 B**, `-38.4%`). Almost all of that reduction comes from pruning NVIDIA's open RM C sources: `nv-kernel` `.text` shrank from `14,301,710 B` to `6,582,290 B` (`-54%`), and of the `545,775` pruned lines across `207` files, `432,365` lines (`79.2%`) are `59` generated `g_bindata_*.c` firmware data files for other GPU families, with the rest from NVSwitch, `libspdm`, Tegra, SLI, and zero-byte GC units.
* **DOOM: The Dark Ages gain vs 500 W Stock (with tool and power caveats):** Using DOOM's built-in `m2_hebeth` benchmark JSON on both sides, Final averaged **`99.61 FPS`** (`[99.42 to 99.90]`, `n=3`) vs Stock **`94.80 FPS`** (`94.74, 94.85`, `n=2`), a **`+5.1%`** gain outside run-to-run spread (1% low `71.41` to `76.82`, 0.1% low `64.86` to `70.94`). Earlier summaries quoted `+5.2%` by comparing Final built-in JSON (`99.61`) against Stock MangoHud (`94.72`), which mixes tools. Stock ran capped at `500 W` while Final ran at `600 W`, and Tuned Stock was not measured with DOOM's built-in JSON (MangoHud showed Tuned Stock already gained `+2.3%` over Stock from the `600 W` cap alone).
* **Blood capture cuts streaming's in-game FPS cost from ~10% to under 1%:** In Cyberpunk 2077's built-in 4K benchmark (`summary.json`, `n=3` medians) while streaming 4K120 AV1 (80 Mbps) to Moonlight, Final (`FORGE_PRESENT_MAX_FPS=120`) held **`163.58 FPS`** (`[161.69 to 165.15]`, vs `164.08` unstreamed, `-0.3%` cost) compared to Stock **`148.51 FPS`** (`[146.67 to 148.63]`, vs `164.40` unstreamed, `-9.7%` cost) and Tuned Stock **`151.69 FPS`** (`[151.12 to 159.51]`). That is **`+10.1%` vs Stock** and **`+7.8%` vs Tuned Stock**, outside spread on both comparisons. Caveat: the Blood capture bypass was active for about `73%` of that session (~`236 s` of ~`322 s`), with patched Sunshine falling back to NvFBC between benchmark loops.
* **Clean 2-hour local soak (with `kmalloc` growth noted):** `baseline/runs/stage4-soak/summary.json` passed `7,197.82 s` (`1,417` samples) draining `592,815` frames (`37.98 GB`) locally (`skip_moonlight: true`) across 126 benchmark loops with `0` `dmesg` warning/critical delta, `0` Xids, `0` growth in Blood's fixed `ref_slab` (`34` to `34`), and `-0.53%` Hour 1 to Hour 2 FPS drift (`116.48` to `115.86`). System-wide `kmalloc` active memory grew **`+3.634 MiB/h`** (`208.6 MiB` to `231.8 MiB`, not attributed to a specific subsystem).

## Regressions and Open Issues

* **Cyberpunk 2077 4K (`cp2077_ian`) quiet-host rerun on fixed `0.0.28` vs earlier busy-host `0.0.26` regression:** Because Final ran with the same `600 W` limit and CCD1 pinning as Tuned Stock, **Final vs Tuned Stock** is the fair local comparison. On the earlier busy-host `0.0.26` `final` run, `cp2077_ian` was **`-8.0%`** slower on average (`166.44 [159.48 to 172.52]` vs `180.95 [162.30 to 181.13]`, overlapping ranges) and **`-12.1%`** lower on 0.1% lows (`73.52 [69.24 to 74.84]` vs `83.64 [82.36 to 90.84]`, **no overlap**; `-11.4%` vs Stock `83.01 [71.87 to 93.70]` inside Stock's wide range). On a quiet-host rerun on the fixed Blood `0.0.28` driver (`baseline/runs/final-cp2077-quiet/`, `n=3`, idle host `load 0.81, 1.24, 1.44`, `0%` GPU, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active, `0` `dmesg` warnings), MangoHud median rose **`+4.9%`** (`+8.15 FPS`) to **`174.59 FPS`** (`[157.15 to 176.57]`; `warmup-0` `176.15`, `run-1` `176.57`, `run-2` `174.59`, `run-3` `157.15` at `84%` GPU util), 1% low reached **`115.39 FPS`** (`[107.29 to 117.33]`, highest of all 5 stacks), 0.1% low rose to **`79.74 FPS`** (`[65.41 to 83.09]`), p99 tightened to **`7.732 ms`** (`[7.514 to 8.674]`, lowest of all 5 stacks; p99.9 `9.777 ms`), and in-game `summary.json` median reached **`166.86 FPS`** (`[166.86, 168.75, 158.96]`). Against Tuned Stock, that narrows the median gap to `-3.5%` (0.1% `-4.7%`, 1% `+3.2%`, p99 `-5.5%`, in-game `-4.7%`) and against Stock gives `+5.1%` median (`1% +2.7%`, `0.1% -3.9%`, `p99 -6.4%`). Because `n=3` spreads overlap completely (`[157.15 to 176.57]` vs `[162.30 to 181.13]`), the quiet-host rerun shows **no measurable difference vs Tuned Stock**; the earlier busy-host `166.44` run stays in the table alongside it for transparency.
* **Other local games show no measurable change vs Tuned Stock:** `e33_traversal` ranges overlap completely across Stock, Tuned Stock, and Final. `cp2077_1080p_low` avg is `+2.6%` above Tuned Stock outside spread, but its 0.1% low is `-23.8%` below Tuned Stock with high run-to-run noise (`84.83` to `119.30`).
* **Kernel `kmalloc` growth during soak:** System-wide `kmalloc` rose `+3.634 MiB/h` during the 2-hour soak (unattributed; `/proc/modules` size is static code/data and does not measure heap allocations).
* **`"Flip event timeout on head 0"` resolved after removing the candidate gates (0 occurrences across 2 clean reloads and a CP2077 gameplay smoke):** Observed in `dmesg` on 3 of 3 loads of the forge-built modules (0 of 3 stock loads), along with one unattributed Xid 109 (`CTX SWITCH TIMEOUT`) and `"Idling display engine timed out"`. Bisection between pruned NVKMS, the modeset shim, and `nvidia.ko` is open.
* **Inactive co-resident AI services:** On Forge, `llama-server` (`llama.cpp`), `ComfyUI`, `kino-upscaler`, and `media-api` were inactive during Stage 4 smoke checks, so those workloads were not exercised on the Final driver.
* **`security_git_history` gate (`FAIL`):** `baseline/runs/stage4-siege-final.json` reports `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`) because 2 older pre-sanitization commits (`c9bbbc2b597d`, `08630f017efe`) contain a local macOS directory path string (`0` secrets or tailnet hits in tracked files or history).
* **No native 10-bit HDR capture:** All live `nvenc*.json` captures have `input_fmt: ARGB` (8-bit SDR rendered on Xorg, `ms_hdr_enabled=0`). `forge-nvenc` currently sets HDR10 (BT.2020/PQ) signaling whenever output bit depth is 10-bit, producing an 8-bit SDR picture inside an HDR10-tagged 10-bit stream. Appearance on an HDR display has not been verified.
* **4K240 AV1 and 4K120 HEVC Moonlight probes did not use the Blood capture path:** Sunshine logs confirm `Screencasting with NvFBC` for both sessions because the `500x500` `vkcube` producer did not match the 4K stream. Those runs tested patched Sunshine's NvFBC + CUDA P010 path only.

## What Blood Actually Does vs NVIDIA's Open C

`forge-nv-blood` does **not** replace NVIDIA's Resource Manager, GSP RPC engine, VRAM allocator, GMMU, channels, or modeset core in Blood. Over 99% of runtime kernel behavior comes from NVIDIA's open-source `620.70.10` C code compiled from source with pruning.

* **Kernel `.text` share (audited on `7f8ea2e`):** Blood objects contribute `33,636 B` of `.text` out of `4,838,658 B` across `nvidia.ko`, `nvidia-modeset.ko`, and `nvidia-drm.ko` (**`0.70%`**); excluding dead-code stubs (`kernel/nv-stubs`), Blood is `20,041 B` (**`0.41%`**).
* **Kernel Blood responsibilities:** Observer/telemetry hooks (ioctl classification, IRQ counters, GSP RPC TX/RX counters, TSG/channel alloc counters, DRM scanout/fence shadow tracking), opt-in policies (PCI-resource BAR1 mmap validation, GB202 `BOOT42` probe check, opt-in CPU affinity masks, NVKMS ioctl size validation, `nvkms_ref_ptr` refcount slab), and dead-code stubs for pruned multi-GPU/SoC/SPDM paths.
* **Userspace Blood responsibilities:** `vk-forge-present` (`libVkLayer_forge_present.so`, `125,304 B` on `0.0.28`), `forge-nvenc` (`240,600 B` on `0.0.28`), `forge-stream` (`libforge_stream_bridge.so`), `kernel/drm-cli`, `kernel/probe-cli`, and `tools/blood-kbuild`. All 3 streaming userspace binaries/SOs link against `libc.so.6` only.
* **Tracked source line counts** (excluding `build/`, `open-gpu-kernel-modules/`, `*.mod.c`, `conftest/`, `tools/blood-kbuild/`): `17,961` Blood LOC (`69` files) vs `51,406` C/H LOC (`92` files, of which ~`48,400` LOC are NVIDIA's MIT/Dual-MIT-GPL `kernel-open` interface files copied and modified under `kernel/nv/` and `kernel/drm/`).

## Benchmarks (Stock vs Tuned Stock vs Final)

Reference machine: Ubuntu 24.04.5 LTS, Linux `7.0.0-44-generic` (`preempt=full`), AMD Ryzen 9 9950X3D, 62 GiB DDR5, RTX 5090 (`GB202`, 32 GiB GDDR7, 32 GiB BAR1, PCIe Gen 5 x16), ASUS PA32UCDM `3840x2160 @ 240.004 Hz` (`ColorSpace=1`).

The main matrix below ran on the Blood `0.0.26` build with tuned workstation settings (`600 W` power cap, CCD1 IRQ/kthread pinning); the quiet-host `cp2077_ian` rerun (`final-cp2077-quiet`, `n=3`) ran on the post-audit fixed Blood `0.0.28` driver (`600 W` cap, Tuned Stock opt-in `NVreg_*` params active) and is listed beside the earlier busy-host `final` run. Plain Stock ran at `500 W` unpinned; Tuned Stock ran the stock `620.70.10` driver with the same `600 W` cap and CCD1 pinning. **Final vs Tuned Stock is the fair driver comparison.** Medians are `n=3` with `[min to max]` spread unless noted. Same tool on both sides of every row.

### Local Workloads (MangoHud unless noted)

| Workload | Stock (500 W, unpinned) | Tuned Stock (600 W, pinned) | Final (600 W, pinned) | Final vs Stock | Final vs Tuned Stock |
| --- | ---: | ---: | ---: | --- | --- |
| `doom_tda_bench` (built-in JSON avg) | `94.80` (`n=2`: `94.74, 94.85`) | not measured (JSON) | **`99.61`** `[99.42 to 99.90]` | **+5.1%**, outside spread (500 W vs 600 W) | unknown (MangoHud: Tuned `+2.3%` over Stock) |
| `doom_tda_bench` (JSON 1% / 0.1% low) | `71.41 / 64.86` (02:58 run) | not measured | `76.82 / 70.94` | `+7.6% / +9.4%` | unknown |
| `cp2077_ian` (4K DLSS avg, busy-host `0.0.26`) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | `166.44` `[159.48 to 172.52]` | `+0.2%`, no measurable change | **`-8.0%`**, ranges overlap |
| `cp2077_ian` (4K DLSS 0.1% low, busy-host `0.0.26`) | `83.01` `[71.87 to 93.70]` | `83.64` `[82.36 to 90.84]` | **`73.52`** `[69.24 to 74.84]` | `-11.4%`, no measurable change | **`-12.1%` regression (no overlap)** |
| `cp2077_ian` (4K DLSS avg, quiet-host `0.0.28` rerun) | `166.17` `[165.26 to 179.68]` | `180.95` `[162.30 to 181.13]` | **`174.59`** `[157.15 to 176.57]` | `+5.1%` median, spreads overlap | `-3.5%`, **no measurable difference vs Tuned Stock** (spreads overlap) |
| `cp2077_ian` (4K DLSS 1% / 0.1% low, quiet `0.0.28`) | `112.31` / `83.01` `[71.87 to 93.70]` | `111.83` / `83.64` `[82.36 to 90.84]` | **`115.39`** `[107.29 to 117.33]` / **`79.74`** `[65.41 to 83.09]` | `1% +2.7%`, `0.1% -3.9%` (spreads overlap) | `1% +3.2%` (highest of 5 stacks), `0.1% -4.7%` (spreads overlap) |
| `cp2077_ian` (4K DLSS p99 ms, quiet `0.0.28`) | `8.258` | `8.179` | **`7.732`** `[7.514 to 8.674]` | `-6.4%` (lowest of 5 stacks; spreads overlap) | `-5.5%` (lowest of 5 stacks; spreads overlap) |
| `cp2077_1080p_low` (avg) | `240.86` `[240.45 to 242.67]` | `236.47` `[236.09 to 240.15]` | `242.71` `[242.38 to 242.72]` | `+0.8%`, no measurable change | `+2.6%`, outside spread |
| `cp2077_1080p_low` (0.1% low) | `83.42` `[81.21 to 85.68]` | `118.18` `[95.98 to 128.30]` | `90.09` `[84.83 to 119.30]` | `+8.0%`, no measurable change | `-23.8%`, no measurable change (noisy) |
| `e33_traversal` (UE5 avg) | `97.61` `[97.36 to 98.20]` | `97.28` `[97.09 to 99.44]` | `98.45` `[97.37 to 98.92]` | `+0.9%`, no measurable change | `+1.2%`, no measurable change |
| `vkcube_present_immediate` (synthetic avg) | `26,538.58` `[26,085.84 to 26,867.65]` | `22,799.65` `[19,027.31 to 23,162.39]` | `25,911.61` `[25,880.77 to 25,973.76]` | **`-2.4%`**, outside spread | `+13.6%`, outside spread |
| `vkcube_present_fifo` (4K240 avg / 0.1% low) | `240.01` / `177.81` `[164.22 to 178.85]` | `240.01` / `172.76` `[168.46 to 186.53]` | `240.01` / `158.35` `[158.33 to 178.80]` | `-10.9%` 0.1% low, no measurable change | `-8.3%` 0.1% low, no measurable change |

### Streaming (`cp2077_ian`, 4K120 AV1 80 Mbps to Moonlight on Helios)

Measured with Cyberpunk 2077's built-in benchmark (`summary.json`, `n=3` medians) on every row:

| Config | Game FPS (in-game `summary.json`) | Pipeline | Notes |
| --- | ---: | --- | --- |
| Stock `620.70.10` | `148.51` `[146.67 to 148.63]` | Sunshine NvFBC, 8-bit AV1 | Unstreamed: `164.40` (`-9.7%` cost); client `0.33%` net drops, `5.74 ms` decode |
| Tuned Stock | `151.69` `[151.12 to 159.51]` | Sunshine NvFBC, 8-bit AV1 | Client `0.44%` net drops, `6.43 ms` decode |
| Stage 2A (rerun with Moonlight logs) | `157.88` `[143.79 to 157.94]` | Sunshine NvFBC, 8-bit AV1, `CAP_SYS_NICE` | MangoHud rerun median `159.80` (`+4.4%` vs Stock); prior `171.54` mixed two sessions |
| **Final (`FORGE_PRESENT_MAX_FPS=120`)** | **`163.58`** `[161.69 to 165.15]` | Blood capture (~73% of session) + NvFBC fallback, 10-bit AV1 of SDR source | Unstreamed: `164.08` (`-0.3%` cost); **`+10.1%` vs Stock, `+7.8%` vs Tuned** (outside spread); client `0.00%` net drops, `2.66 ms` decode (whole-session average) |

Note on capture path: `vk-forge-present` performs **one GPU-side `vkCmdCopyImage`** per frame into one of three exportable linear VRAM images (`OPAQUE_FD` into CUDA, not DMA-BUF), with no copies through host RAM and none at the encoder (`gpu_copy_enc_avg_ms=0`). Client decode time is measured on the Mac receiver and reflects bitstream and client load rather than the Forge kernel driver alone.

### Kernel Module Image Size (`/proc/modules`)

| Module | Stock `620.70.10` (B) | Stage 2A (B) | Final `0.0.26` (B) | Live `0.0.28` (B) | Final `0.0.26` vs Stock |
| --- | ---: | ---: | ---: | ---: | ---: |
| `nvidia.ko` | `16,875,520` | `16,769,024` | `8,970,240` | `9,019,392` | `-46.8%` (`-7,905,280 B`) |
| `nvidia-modeset.ko` | `1,638,400` | `1,642,496` | `1,499,136` | `1,507,328` | `-8.5%` (`-139,264 B`) |
| `nvidia-drm.ko` | `167,936` | `180,224` | `180,224` | `180,224` | `+7.3%` (`+12,288 B`) |
| `nvidia-uvm.ko` (stock) | `2,068,480` | `2,068,480` | `2,068,480` | `2,068,480` | `0%` |
| **Total** | **`20,750,336`** | **`20,660,224`** | **`12,718,080`** | **`12,775,424`** | **`-38.7%` (`-8,032,256 B`)** |

`/proc/modules` reports static module image size (code and data), not runtime kernel heap allocations.

## Audit Fixes Shipping in This Update

A code and claims audit (2027-01-01) identified security, portability, and telemetry defects in the `7f8ea2e` build. The following fixes ship in this update:

1. **User `NVreg_*` module parameters win:** Removed the silent registry override loop so `kernel/nv/os-registry.c` has zero diff against stock `620.70.10`. Upstream defaults apply when unset (including `InitializeSystemMemoryAllocations=1`, zeroing system memory handed to GPU clients, and `EnablePCIERelaxedOrderingMode=0`). Opt-in workstation tuning lives in [`tune/forge-tuned.modprobe.conf.example`](tune/forge-tuned.modprobe.conf.example).
2. **Scanout-export ioctl `0x30` removed:** Removed `DRM_IOCTL_NVIDIA_FORGE_SCANOUT_EXPORT` (`0x30`, now reserved) from `nvidia-drm` and `kernel/drm-cli` because any render-node process could read or write the live framebuffer without DRM master consent. Read-only `FLIP_STATS` (`0x31`) remains.
3. **DRM vblank gate removed and per-device state added:** Restored `nv_drm_crtc_enable_vblank` to upstream (removing the async-flip denial that could unbalance DRM vblank refcounts) and moved scanout ring and fence slab state into `struct nv_drm_device`.
4. **`kernel/modeset-core` unlinked and telemetry cleaned up:** Removed hard-coded monitor constants and synthetic `ms_*` procfs fields; `/proc/driver/forge-nv-modeset` reports real counters (`set_mode_ok`, `flip_ok`, opens, ioctls, ref slab). Under `/proc/driver/forge-nv/`: `stats` uses per-CPU (`local_irq_save`) counters plus atomic gauges (`ioctl_total`, `rm_control_calls`, `trigger_fifo_0x20800308_calls`, `rm_alloc_calls`, `rm_free_calls`, `bar1_mmaps`, `bar1_rejected`, `dmabuf_exports`, `irq_total`, `msix_vectors_pinned`, `kthreads_pinned`); `gsp_rpc` drops uncomputable fields and publishes `fsp_boot_ok`, `tx_cmds`, `rx_msgs`, `bad_mctp`, `last_tx_nvdm_type`, `last_rx_nvdm_type`, `bytes_tx`, `bytes_rx`, `fsp_scratch0..3`; `vram_fifo` publishes `tsg_allocs`, `ch_allocs`, and `trigger_fifo_calls`.
5. **All 17 upstream `nvidia-modeset` parameters restored:** Restored upstream names, types, permissions, and defaults (including `disable_vrr_memclk_switch=false` and `config_file`). Narrowed `forge_nv_ms_validate_ioctl_cmd` to size checks only.
6. **Runtime BAR1, GB202 probe guard, opt-in CPU pinning, and trap/MSI-X hardening:** BAR1 base and size are read from `pci_resource_start`/`len` at runtime; `nv-pci.c` enforces GB202 via `forge_nv_os_boot42_decode`; CPU pinning is opt-in and default off (`nvidia`: `forge_affinity_cpus=<cpulist>`; `nvidia-modeset` and `nvidia-drm`: `forge_ccd1_affinity=1`); `forge_nv_kernel_trap` in `nvidia.ko` uses `WARN_ONCE` + `pr_err_ratelimited` with `--trap-mode return` (`0` `ud2`); MSI-X affinity hints are cleared on `nv_start_device` failure.
7. **Safety, smoke, and `blood-kbuild` fixes:** Updated `safety/rollback.sh` to unload custom `nvidia*` modules and verify stock reload; updated `scripts/stage4-runtime-smoke.sh` to run kernel log checks with privileges, fail closed, and separate driver checks from host services; upgraded the default toolchain to **Blood `0.0.28`** with tightened ELF, bridge-symbol, frame-size, and attribute verification in `tools/blood-kbuild/`.

## Verification and Gates

* **Clean-build script (`scripts/verify-clean-build.sh`):** `39/39 PASS`.
* **Symbol CRC check (`scripts/verify-symvers-crc.py`):** `102/102 PASS`.
* **Stage 4 Siege audit (`baseline/runs/stage4-siege-final.json`):** `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`):
  * **PASS (9):** `blood_toolchain`, `blood_packages` (`13/13`), `no_obinary_refs` (`0` in `kernel/` Makefiles/Kbuilds), `no_tracked_binaries_or_rm_core`, `no_guess_tags_gsp_vram` (`0`), `elf_static_audit` (`16/16`), `userspace_ldd_audit` (`3/3` `libc.so.6` only), `security_tracked_files` (`0` hits across `464` tracked files), `hygiene_em_dashes_docs` (`0` across the 8 checked public docs).
  * **FAIL (1):** `security_git_history` (2 older pre-sanitization commits contain a local macOS directory path; `0` secrets).
  * **INFO (3):** `tracked_linux_glue_c`, `kernel_config_honesty` (`CONFIG_KASAN=n`, no `CONFIG_LOCKDEP`, `CONFIG_DEBUG_ATOMIC_SLEEP=n`), `suspend_capability_probe` (`sleep.target=masked`, suspend untested).

## Repository Layout

* `kernel/`: Blood Ring-0 packages (`core`, `nv-core`, `nv-stubs`, `gsp-rpc`, `vram-fifo`, `drm-core`, plus unlinked reference `modeset-core`), NVIDIA MIT/Dual-MIT-GPL Linux interface glue and Forge bridges (`nv`, `modeset`, `drm`, `probe`), and Blood CLIs (`drm-cli`, `probe-cli`).
* `userspace/`: `vk-forge-present` (Vulkan capture layer), `forge-nvenc` (direct NVENC), `forge-stream` (16 MiB SPSC ring), `sunshine-patch` (`forge-sunshine-blood`), and `PROTOCOL-V2.md`.
* `tools/blood-kbuild/`: Blood `0.0.28` Ring-0 LLVM IR lowering and fail-closed ELF/`objtool` verifier.
* `scripts/`: `fetch-ogkm-620.sh`, `build-nv-src2b.sh`, `build-modeset-src2b.sh`, `stage2b-symbol-diff.py`, `verify-symvers-crc.py`, `verify-clean-build.sh`, `stage4-siege-audit.sh`, `stage4-runtime-smoke.sh`.
* `docs/`: [`BUILD-FROM-SOURCE.md`](docs/BUILD-FROM-SOURCE.md), [`FORGE-NV-BLOOD-REPORT.md`](docs/FORGE-NV-BLOOD-REPORT.md), [`STAGE4-SIEGE-AUDIT.md`](docs/STAGE4-SIEGE-AUDIT.md), plus [`DESIGN.md`](DESIGN.md), [`BASELINE.md`](BASELINE.md), and [`bench/BENCH-TABLE.md`](bench/BENCH-TABLE.md).
* `baseline/runs/`: Committed benchmark summaries, soak JSON, and Siege JSON (full raw CSVs and Moonlight logs are not all tracked in git and are available on request).

## License and Credits

Created by **Ian Miles** and **Antigravity**.

Original Forge Blood code, shims, tools, benchmarks, and documentation are licensed under the **MIT License** (see [`LICENSE`](LICENSE)). Third-party kernel interface files (`kernel/nv/` and `kernel/drm/` derived from NVIDIA `open-gpu-kernel-modules` `620.70.10`), GPL-2.0 Linux bridges (`forge_gsp_rpc_bridge.c`, `forge_vram_fifo_bridge.c`), and the GPL-3.0 Sunshine patch are governed by their respective licenses as listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Optional Hardware & Topology Tuning (Forge RTX 5090 + 9950X3D)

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
