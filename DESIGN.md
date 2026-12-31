# forge-nv-blood: Single-GPU RTX 5090 (GB202) Driver Design & Shipped Architecture

Status: **Stage 4 complete, post-audit hardened (`Blood 0.0.28`, 2027-01-01)**. Sections 1 to 6 preserve the original Stage 0 design analysis; Sections 7 to 9 document what was actually built, measured, and corrected after the code and claims audit.

Created by **Ian Miles** and **Antigravity**.

## Ian's Words (quoted decisions)
- 2026-12-30: `"Do NOT port NVIDIA's C driver file-by-file. Apply blood-native doctrine: start from the physics of a single RTX 5090 workstation and rebuild only what this machine needs"`
- 2026-12-30: `"Keep NVIDIA's signed GSP/ucode firmware blobs as the hardware boundary; own 100% of the host-side driver stack above the GSP RPC queue and MMIO registers."`
- 2026-12-30: `"Do NOT write a 95% C kernel driver with a token Blood CLI. In Stage 1, extend the Blood compiler (~/work/blood/blood-src) or build a verified freestanding LLVM lowering path"`
- 2026-12-30: `"Preserve strict binary ABI compatibility with 620.70.10 UMDs so every game and AI workload runs on Day 1, while adding a Blood-native low-latency fast path"`
- 2026-12-30: `"Do NOT attempt to replace NVIDIA's closed Blackwell SASS Vulkan shader compiler before the KMD + capture/encode stack is proven faster than stock."`
- 2026-12-30: `"Keep stock nvidia-620.70.10 modules and a known-good initramfs/GRUB boot entry intact at all times."`
- 2026-12-31: `"This is intended for public consumption and the last thing we want is for people to get a bad product."` / `"Report regressions or dead ends as plainly as wins."`
- 2027-01-01: `"Rewrite every public doc, the one-pager, voiceover script and Astra prompt from the corrected numbers: compare against Tuned Stock with spread, drop the 4K240/HEVC/HDR/zero-blob/7.1:1 claims, list regressions plainly"`

## Suggestions, not Ian's words
- Scoping the shipped kernel stack to NVIDIA's open-source `620.70.10` RM (`src/nvidia`) and NVKMS (`src/nvidia-modeset`) compiled from source with pruning, plus small Blood Ring-0 modules for telemetry, opt-in policies, refcount tracking, and dead-code stubs (rather than replacing RM or GSP RPC in Blood).
- Building `tools/blood-kbuild/` to lower `--emit ir` user shards through `clang-18` and fail-closed `objtool`/ELF verification instead of forking the Blood compiler.
- Making workstation tuning (`NVreg_*` overrides, CPU affinity) opt-in so default module behavior matches upstream security and portability expectations.

## 1. Honest Physics & Measured Constraints (Stage 0)
1. **Compute kernel budget is ~0% of runtime.** During 30 to 60 s of `blood-serve` driving the RTX 5090 at **100% GPU util, 499.78 W, 23,208 MiB VRAM**:
   - `perf record -a -g` (69,617 samples, 0 lost): **`nvidia*.ko` = 0.0000%** of CPU samples (`libcuda.so.620.70.10` = 27.84%, `[vdso]` = 7.73%, `[kernel.kallsyms]` = 33.06% with 5.01% in `do_sched_yield`).
   - `bpftrace` on `nvidia_unlocked_ioctl` (60 s): only **22 calls total** (`0x2a NV_ESC_RM_CONTROL`), **12.428 ms cumulative** (**0.0207%** of wall time).
   - Because CUDA/Vulkan UMDs push work directly from user mode (GPFIFO + doorbell), a KMD change cannot speed up steady-state kernel execution. Gaming impact comes from alloc/mmap stalls, present/IRQ/CCD contention, and the userspace capture/encode path into NVENC.
2. **620.70.10 UMD ABI is the RM API.** `/usr/src/nvidia-620.70.10` (Ubuntu's `nvidia-dkms-open`, `Dual MIT/GPL`) ships NVIDIA's open RM precompiled as `nv-kernel.o_binary` (19.6 MB) and `nv-modeset-kernel.o_binary` (2.1 MB). Preserving Day-1 compatibility with Vulkan 1.4, Proton/DXVK/VKD3D, CUDA 13.5, and NVENC requires servicing `/dev/nvidiactl`, `/dev/nvidia0`, `/dev/nvidia-modeset`, `/dev/nvidia-uvm`, and `/dev/dri/card1`.
3. **Display/HDR constraint on Xorg.** Xorg `:0` renders SDR (`ms_hdr_enabled=0`) and talks to NVKMS directly. True native 10-bit HDR scanout requires a Wayland or DRM-KMS compositor (`gamescope` DRM backend or KDE Wayland); on Xorg, `forge-nvenc` receives 8-bit `ARGB` surfaces.
4. **Sunshine Main10 root cause (config cannot fix on X11).** Stock Sunshine `2026.914.233613` logs:
   - `Error: cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P`
   - `Warning: Encoder [nvenc] does not support HEVC Main10 on this system`
   - `Warning: Encoder [nvenc] does not support AV1 Main10 on this system`
   Enabling 10-bit encoding on X11 requires either patching Sunshine's CUDA P010 conversion or injecting pre-encoded bitstreams from a Vulkan present layer and `forge-nvenc`.
5. **NVreg reality check (from `/usr/src/nvidia-620.70.10/nvidia/nv-reg.h`).**
   - BIOS ReBAR is already active on Forge (`BAR1 = 32 GiB`).
   - `DynamicPowerManagement=3` is already the upstream default.
   - `InitializeSystemMemoryAllocations=1` is upstream's security default so GPU clients cannot read stale system memory; setting it to `0` is documented by NVIDIA as appropriate only for single-user trusted workstations and is therefore opt-in only (`tune/forge-tuned.modprobe.conf.example`).
   - NVIDIA uses **8 MSI-X vectors (IRQs `184..191`)**; default affinity straddles CCD0 (`0-7,16-23`) and CCD1 (`8-15,24-31`).

## 2. Single-GPU GB202 State Machine (Blood Enum)
Original Stage 0 target design implemented in `kernel/core/` and `kernel/nv-core/`:

```blood
pub enum Gb202State {
    Init { pci_bdf: u32, bar0_phys: u64, bar1_phys: u64 },
    GspBoot { fw_size: u64, cmd_q_phys: u64, msg_q_phys: u64, seq: u32 },
    Idle { vram_used: u64, pstate: u8, pcie_gen: u8 },
    Gaming { pid: u32, target_hz: u16, vrr_active: bool, hdr10: bool, sync_timeline: u64 },
    GamingStream { game_pid: u32, target_hz: u16, vrr_active: bool, hdr10: bool, enc_session: u32, dmabuf_id: u64 },
    Compute { active_contexts: u32, vram_used: u64 },
    Reset { reason: ResetReason, attempt: u8 },
    Fault { xid: u32, detail: u64 },
}
```

In the shipped driver, NVIDIA's source-built RM still drives live hardware state transitions; `kernel/nv-core/` implements `Gb202DevState`, `BOOT42` GB202 probe enforcement, PCI-resource BAR1 mmap validation, and per-CPU telemetry counters.

## 3. Typed `@repr(C)` Hardware & ABI Boundaries
- `kernel/nv-core/forge_nv_os_core.h`: per-CPU `NvOsStats`, `BOOT42` decoder, BAR1 mmap bounds validation (runtime PCI resource base and length).
- `kernel/gsp-rpc/forge_gsp_abi_check.h`: MCTP/NVDM/VRPC wire descriptors and telemetry counters (`forge_gsp_rpc_record_tx/rx`, `forge_gsp_rpc_check_fsp_status`).
- `kernel/vram-fifo/forge_vram_fifo_abi_check.h`: GB202 5-level GMMU v3, GPFIFO/doorbell, buddy allocator library, and RM channel/TSG allocation counters.
- `kernel/drm-core/forge_nv_drm_core.h`: per-device 8-slot `ScanoutRing`, 256-slot `FenceTimelineSlab` shadow, and commit evaluation.
- `userspace/PROTOCOL-V2.md`: 64-byte `FGP2` init header + 4,096-byte `memfd` atomic 1-slot mailbox + `eventfd` wakeup, passing 3 linear `OPAQUE_FD` VRAM images and 3 binary semaphores from `vk-forge-present` to `forge-nvenc`.

## 4. Zero-Alloc Hot Paths & Kernel C Boundary
Blood Ring-0 exports use `@c_fn(..., signal_safe: true)` with zero heap allocation, zero TLS, zero FP/SIMD, and zero red-zone accesses, verified by `tools/blood-kbuild/`.

Irreducible Linux kernel C interface code (47 MIT/Dual-MIT-GPL files copied and modified from NVIDIA `open-gpu-kernel-modules` `620.70.10` under `kernel/nv/` and `kernel/drm/`, plus `kernel/modeset/forge_nv_modeset_shim.c` and 3 Forge bridge files) provides:
- `module_init`/`module_exit`, PCI driver binding, `ioremap`, DMA allocation, and `misc`/`drm_driver` tables
- Locking (`spin_lock_irqsave`, `rwsem`, RCU), `copy_from_user`/`copy_to_user` (`.extable`/`uaccess`), and procfs views
- Bridge calls into NVIDIA's source-built `nv-kernel.o_shipped` and `nv-modeset-kernel.o_shipped`

## 5. Ring-0 Blood Compilation Verdict (Step 4 Probe Evidence)
Tested directly on Forge (`blood 0.0.26`, later upgraded to `blood 0.0.28`):
- Direct `--target x86_64-unknown-linux-kernel` is not built into the Blood compiler, and `--emit staticlib` embeds TLS, `setjmp`, AVX2, and `std.rt`.
- `--emit ir` emits textual LLVM IR shards where user shards have clean internal IR.
- **`tools/blood-kbuild/`** lowers user and constant shards to kernel-safe LLVM IR (stripping runtime/TLS/`nonlazybind`, localizing `@blood$std.*` helpers, rewriting traps with `--trap-mode ud2|return`, normalizing kernel attributes), compiles with `clang-18 -mcmodel=kernel -mllvm -enable-shrink-wrap=false`, and runs fail-closed `objtool`, `objdump`, `readelf`, `nm`, and C-bridge symbol checks.

## 6. Architectural Decisions Resolved Through Stage 4
1. **Stage 2B scope:** Kept NVIDIA's open `620.70.10` RM and NVKMS C core compiled from source with non-GB202 pruning (cutting module image size `-38.7%`), rather than rewriting RM/GSP-RPC/VRAM in Blood. Blood objects provide `0.70%` of module `.text` (`0.41%` without stubs).
2. **Display session:** Stayed on Xorg `:0` (`3840x2160 @ 240.004 Hz`, `ColorSpace=1`), meaning captured game frames remain 8-bit SDR (`input_fmt: ARGB`), not native 10-bit HDR.
3. **Streaming path:** Built `vk-forge-present` (1 GPU-side `vkCmdCopyImage` to exportable `OPAQUE_FD` VRAM images, no host RAM copy) -> `forge-nvenc` -> `forge-stream` 16 MiB SPSC ring -> `forge-sunshine-blood`.
4. **Defaults:** Post-audit update reverted all silent registry overrides, removed the `0x30` scanout-export ioctl and vblank gate, restored all 17 upstream `nvidia-modeset` parameters (`disable_vrr_memclk_switch=false`), unlinked `kernel/modeset-core`, and made CPU pinning opt-in (default off).

---

## 7. Stage 1 Complete: Ring-0 Blood Toolchain & Live `forge_nv_probe.ko` Proof (2026-12-31)

- Built `tools/blood-kbuild/` (pure Blood) and `kernel/core/` + `kernel/probe/` (`forge_nv_probe.ko`, 169-line C shim, `12,288 B` in `lsmod`).
- Live RTX 5090 read: `bar0_phys=0xd8000000`, `bar1_phys=0x1800000000` (`32,768 MiB`), `boot0_raw=0x1b2000a1`, `boot42_raw=0x1b2a1000` (`arch=0x1b`, `impl_id=0x2`, `is_gb202=1`).
- All 5 ioctl self-tests (`info`, `state_step`, `dma_ring`, `slab64`, `timeline`) passed with zero `dmesg` warnings and clean unload.
- Fixed `NV_PMC_BOOT_42` stepping decode (`rev_major` `[19:16]`, `rev_minor` `[15:12]`) in Stage 2A (`0xA`/`0x1`).

---

## 8. Stage 2A & Stage 2B Shipped Kernel Architecture

| Module | Stock `620.70.10` (B) | Final `0.0.26` (B) | Live `0.0.28` (B) | Blood Object(s) Linked | CRC / Link Status |
| --- | ---: | ---: | ---: | --- | --- |
| `nvidia.ko` | `16,875,520` | `8,970,240` (`-46.8%`) | `9,019,392` | `forge_nv_os_core.o_shipped`, `forge_nv_dead_stubs.o_shipped` (`169` stubs + `94` Stage 2B stubs), `forge_gsp_rpc.o_shipped` (observer), `forge_vram_fifo.o_shipped` (observer) | `0x076341e1 nvidia_get_rm_ops`, `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*` |
| `nvidia-modeset.ko` | `1,638,400` | `1,499,136` (`-8.5%`) | `1,507,328` | `forge_nv_core.o_shipped` (ref slab, ioctl size check, opt-in CCD1 mask) + `forge_nv_modeset_shim.c`; `kernel/modeset-core` unlinked post-audit | `8/8` `nvKmsKapi*` CRCs match |
| `nvidia-drm.ko` | `167,936` | `180,224` (`+7.3%`) | `180,224` | `forge_nv_drm_core.o_shipped` (per-device `ScanoutRing`, `FenceTimelineSlab` shadow, commit eval, opt-in CCD1 mask) + `0x31` `FLIP_STATS` ioctl (`0x30` `SCANOUT_EXPORT` removed post-audit) | `8/8` `nvKmsKapi*` CRCs match |
| `nvidia-uvm.ko` | `2,068,480` | `2,068,480` (stock) | `2,068,480` (stock) | none | Clean bind against `nvidia.ko` |
| **Total** | **`20,750,336`** | **`12,718,080` (`-38.7%`)** | **`12,775,424` (`-38.4%`)** | Blood `.text` = `33,636 B` (`0.70%` of `4,838,658 B`; `0.41%` without stubs) | `102/102` CRCs PASS |

### What Each Blood Kernel Object Actually Does
- **`kernel/nv-core`:** Per-CPU (`local_irq_save`) `NvOsStats` counters plus atomic gauges (`/proc/driver/forge-nv/stats`: `ioctl_total`, `rm_control_calls`, `trigger_fifo_0x20800308_calls`, `rm_alloc_calls`, `rm_free_calls`, `bar1_mmaps`, `bar1_rejected`, `dmabuf_exports`, `irq_total`, `msix_vectors_pinned`, `kthreads_pinned`), runtime `pci_resource_start`/`len` BAR1 mmap validation, and `BOOT42` GB202 enforcement in `nv-pci.c` (refuses non-GB202 GPUs). Registry overrides were removed (`os-registry.c` has zero diff vs stock `620.70.10`), CPU affinity is opt-in (`forge_affinity_cpus`), MSI-X affinity hints are cleared on `nv_start_device` failure, and `forge_nv_kernel_trap` uses `WARN_ONCE` + `pr_err_ratelimited` (`--trap-mode return`, `0` `ud2`).
- **`kernel/nv-stubs`:** 169 dead-ballast stubs replacing 34 removed multi-GPU/NVSwitch/Tegra/SPDM C files from `kernel-open/nvidia/` (plus 94 Stage 2B stubs in the RM build for pruned firmware archives, CC/libspdm, and single-GPU `RmInitScalability`).
- **`kernel/gsp-rpc`:** Weak observer hooks patched into NVIDIA's `message_queue_cpu.c` (`ogkm-620-hooks.patch`) via `forge_gsp_rpc_bridge.c`, publishing `/proc/driver/forge-nv/gsp_rpc` (`fsp_boot_ok`, `tx_cmds`, `rx_msgs`, `bad_mctp`, `last_tx_nvdm_type`, `last_rx_nvdm_type`, `bytes_tx`, `bytes_rx`, `fsp_scratch0..3`). NVIDIA RM performs all actual GSP RPCs.
- **`kernel/vram-fifo`:** Observer hook via `forge_vram_fifo_bridge.c`, publishing `/proc/driver/forge-nv/vram_fifo` (`tsg_allocs`, `ch_allocs`, `trigger_fifo_calls`). Its buddy allocator, GMMU, and GPFIFO helpers are unit-tested Blood code but do not manage live VRAM or channels (NVIDIA RM owns VRAM and channels).
- **`kernel/core` (linked into `nvidia-modeset.ko`):** `nvkms_ref_ptr` reference-counting slab, NVKMS ioctl size check, power-state telemetry tag, and opt-in CCD1 affinity mask (`forge_ccd1_affinity=1`, default off).
- **`kernel/modeset-core`:** **Unlinked from `nvidia-modeset.ko` (post-audit M-1/M-2)** because the shim had fed it hard-coded PA32UCDM monitor constants instead of the real NVKMS request. Retained in the tree as a reference package; `/proc/driver/forge-nv-modeset` reports only real shim counters (`set_mode_ok`, `flip_ok`, opens, ioctls, ref slab).
- **`kernel/drm-core`:** Per-device `ScanoutRing`, `FenceTimelineSlab` shadow, upstream-equivalent commit evaluation, and opt-in CCD1 mask (`forge_ccd1_affinity=1`, default off). `DRM_IOCTL_NVIDIA_FORGE_SCANOUT_EXPORT` (`0x30`) and `forge_nv_drm_vblank_gate` were removed in the post-audit update; only read-only `DRM_IOCTL_NVIDIA_FORGE_FLIP_STATS` (`0x31`) remains (`kernel/drm-cli` reports `export.skipped: true, removed: true`).

---

## 9. Shipped Final State: Stage 3, Stage 4, and Post-Audit Status (2027-01-01)

- **Stage 2B source build:** Zero `.o_binary` references in `kernel/` Kbuilds/Makefiles. `nv-kernel.o_shipped` and `nv-modeset-kernel.o_shipped` build from pinned upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10`, pruning `545,775` lines across `207` files (`432,365` lines in `59` generated `g_bindata` files plus NVSwitch, `libspdm`, Tegra, SLI, and zero-byte GC units).
- **Stage 3 userspace pipeline:** `vk-forge-present` (`libVkLayer_forge_present.so`, 1 GPU-side `vkCmdCopyImage` into 3 exportable linear `OPAQUE_FD` VRAM images, Protocol v2 atomic 1-slot `memfd` mailbox + `eventfd`, `libc.so.6` only) -> `forge-nvenc` (imports `OPAQUE_FD` into CUDA, encodes 10-bit AV1/HEVC Main 10 from 8-bit SDR Xorg input, `libc.so.6` only) -> `forge-stream` (`libforge_stream_bridge.so`, 16 MiB SPSC shm ring, `libc.so.6` only) -> `forge-sunshine-blood`.
- **Stage 4 verification & honest status:**
  - `39/39` clean-build checks PASS, `102/102` symbol CRCs PASS, `13/13` Blood packages PASS, `16/16` ELF/`objtool` audits PASS, `3/3` userspace `ldd` audits PASS.
  - `baseline/runs/stage4-siege-final.json`: `overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO`; the 1 FAIL is `security_git_history` flagging 2 older pre-sanitization commits with a non-secret macOS directory path).
  - 2-hour local soak (`skip_moonlight: true`, `7,197.82 s`, `1,417` samples, 126 loops): **PASS** (`592,815` frames / `37.98 GB`, `0` gaps/errors/Xids/dmesg delta, `ref_slab` `34 -> 34`, Hour 1 to Hour 2 FPS `-0.53%`, p99 `-1.54%`; system-wide `kmalloc` grew `+3.634 MiB/h`, unattributed).
  - Quiet-host `cp2077_ian` rerun on fixed Blood `0.0.28` (`baseline/runs/final-cp2077-quiet/`, `n=3`, idle host `load 0.81, 1.24, 1.44`, `0%` GPU, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active, `0` `dmesg` warnings): MangoHud median **`174.59 FPS`** `[157.15 to 176.57]` (`+4.9%` vs earlier busy-host `0.0.26` `final` `166.44` `[159.48 to 172.52]`, `+5.1%` vs Stock `166.17`, `-3.5%` vs Tuned Stock `180.95` `[162.30 to 181.13]`), 1% low **`115.39 FPS`** `[107.29 to 117.33]` (highest of all 5 stacks), 0.1% low **`79.74 FPS`** `[65.41 to 83.09]` (up from `73.52`), p99 **`7.732 ms`** `[7.514 to 8.674]` (lowest of all 5 stacks; p99.9 `9.777 ms`), in-game `summary.json` **`166.86 FPS`** (`[166.86, 168.75, 158.96]` vs busy-host `164.08` and Tuned Stock `175.17`), GPU `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C`. Spreads overlap completely with Tuned Stock (**no measurable difference vs Tuned Stock**); the earlier busy-host `166.44` run remains documented alongside it.
  - Open kernel issue: `"Flip event timeout on head 0"` on 3/3 loads of the forge build (resolved after removing the candidate gates; 0 occurrences across 2 clean reloads, a CP2077 gameplay smoke, and the quiet-host `0.0.28` `cp2077_ian` rerun).

References: [bench/BENCH-TABLE.md](bench/BENCH-TABLE.md), [docs/FORGE-NV-BLOOD-REPORT.md](docs/FORGE-NV-BLOOD-REPORT.md), and [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md).
