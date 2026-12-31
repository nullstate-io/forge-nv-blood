# forge-nv-blood: First-Principles RTX 5090 (GB202) Driver Design

Status: Stage 0 draft (no custom kernel module built or loaded yet).

## Ian's Words (quoted decisions from brief, 2026-12-30)
- "Do NOT port NVIDIA's C driver file-by-file. Apply `blood-native` doctrine: start from the physics of a single RTX 5090 workstation and rebuild only what this machine needs"
- "Keep NVIDIA's signed GSP/ucode firmware blobs as the hardware boundary; own 100% of the host-side driver stack above the GSP RPC queue and MMIO registers."
- "Do NOT write a 95% C kernel driver with a token Blood CLI. In Stage 1, extend the Blood compiler (`~/work/blood/blood-src`) or build a verified freestanding LLVM lowering path"
- "Preserve strict binary ABI compatibility with `620.70.10` UMDs so every game and AI workload runs on Day 1, while adding a **Blood-native low-latency fast path**"
- "Do NOT attempt to replace NVIDIA's closed Blackwell SASS Vulkan shader compiler before the KMD + capture/encode stack is proven faster than stock."
- "Keep stock `nvidia-620.70.10` modules and a known-good initramfs/GRUB boot entry intact at all times."

## Suggestions, not Ian's words
- Keeping Stage 2A scoped to the OS/DRM/KMS/fence/DMA-BUF layer while keeping `620.70.10` RM core built from open-gpu-kernel-modules source until the full gaming+stream UMD ABI census completes.
- Recommended Ring-0 path (option (a)+(b) hybrid below): extend Blood `v0.0.26` with a `LinuxKernelX64` freestanding target reusing Blood's existing `signal_safe` lowering, emitting LLVM IR compiled through an LLVM-23/kernel-flag backend with `objtool` compliance.
- Using `bench/run-game.sh` with `fps_limit=0` and CCD0 affinity (`taskset -c 0-7,16-23`), pinning IRQs `184-191` and `nv_*` kthreads to CCD1 (`8-15,24-31`).
- Choosing a Wayland/gamescope DRM-KMS session over Xorg `:0` for HDR10 + VRR scanout and direct DMA-BUF capture.
- Using `forge-nv-blood` private repo `nullstate-io/forge-nv-blood`.

## 1. Honest Physics & Measured Constraints (Stage 0)
1. **Compute kernel budget is ~0% of runtime.** During 30 to 60 s of `blood-serve` driving the RTX 5090 at **100% GPU util, 499.78 W, 23,208 MiB VRAM**:
   - `perf record -a -g` (69,617 samples, 0 lost): **`nvidia*.ko` = 0.0000%** of CPU samples (`libcuda.so.620.70.10` = 27.84%, `[vdso]` = 7.73%, `[kernel.kallsyms]` = 33.06% with 5.01% in `do_sched_yield`).
   - `bpftrace` on `nvidia_unlocked_ioctl` (60 s): only **22 calls total** (`0x2a NV_ESC_RM_CONTROL`), **12.428 ms cumulative** (**0.0207%** of wall time). In the 20 s `uptr` census, all 7 calls were `0x20801702` (`NV2080_CTRL_CMD_MC_SERVICE_INTERRUPTS`).
   - Because CUDA/Vulkan UMDs push work directly from user mode (GPFIFO + doorbell), a KMD rewrite **cannot** speed up steady-state kernel execution. The KMD affects gaming FPS/lows only through: (a) alloc/mmap/page-table stalls, (b) present/flip/vblank/IRQ latency and CCD contention, and (c) zero-copy DMA-BUF + explicit timeline syncobj handoff into NVENC. *(Gaming-workload kernel budget: pending GPU window.)*
2. **620.70.10 UMD ABI is the RM API.** `/usr/src/nvidia-620.70.10` is the prebuilt-RM DKMS package (`nv-kernel.o_binary` 19.6 MB, `nv-modeset-kernel.o_binary` 2.1 MB). Preserving Day-1 compatibility with Vulkan 1.4, Proton/DXVK/VKD3D, CUDA 13.5, and NVENC requires servicing `/dev/nvidiactl`, `/dev/nvidia0`, `/dev/nvidia-modeset`, `/dev/nvidia-uvm`, and `/dev/dri/card1` (`RM_CONTROL 0x2a` / `NVOS54`, `RM_ALLOC 0x2b` / `NVOS21`/`NVOS64`). Stage 2B's clean-room scope equals the distinct `(hClass, cmd)` census across Cyberpunk 2077, CUDA, and NVENC. *(Game/NVENC census: pending GPU window.)*
3. **Display/HDR constraint on Xorg.** Xorg `:0` talks to NVKMS directly and locks `HDMI-0` to `3840x2160_119.88` with `{AllowGSYNC=Off}`. Moreover, `/etc/forge/MangoHud.conf` currently sets **`fps_limit=119`**, capping every game launched via `forge-gamescope-run`. True HDR10 + VRR scanout requires a DRM-KMS client (`gamescope` DRM backend or Wayland compositor); `gamescope` is not currently installed.
4. **Sunshine Main10 root cause (config cannot fix on X11).** Across `stock-nvfbc-nvenc`, `nvfbc-vulkan`, and `x11-vulkan`, Sunshine `2026.914.233613` logs verbatim:
   - `Error: cuda::cuda_t doesn't support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444P`
   - `Warning: Encoder [nvenc] does not support HEVC Main10 on this system`
   - `Warning: Encoder [nvenc] does not support AV1 Main10 on this system`
   And `capture = kms` fails on X11 `:0` with `[wayland] Environment variable WAYLAND_DISPLAY has not been defined` (plus `Failed to gain CAP_SYS_ADMIN` when invoked directly). Note: 8-bit `h264_nvenc`, `hevc_nvenc`, and `av1_nvenc` all probe OK even with `blood-serve` holding 23.2 GiB VRAM. Main10 requires bypassing Sunshine's `cuda::cuda_t` converter (either patching Sunshine or feeding NVENC P010 directly from a Blood Vulkan/DRM present layer).
5. **NVreg reality check (from `/usr/src/nvidia-620.70.10/nvidia/nv-reg.h`).**
   - BIOS ReBAR is already active (`BAR1 = 32 GiB` at `0x1800000000`).
   - `DynamicPowerManagement=3` already does **not** power down desktop GPUs (mode 2 applies only on Ampere+ notebooks); idle Gen 1 / P8 is link-speed scaling.
   - `amd_x3d_mode` is already `cache`.
   - NVIDIA uses **8 MSI-X vectors (IRQs `184-191`)**, not single IRQ 183; default effective affinity is CPUs `5-12`, which straddles V-Cache CCD0 (`0-7,16-23`) and frequency CCD1 (`8-15,24-31`).

## 2. Single-GPU GB202 State Machine (Blood Enum)
One enum replaces overlapping driver booleans:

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

Allowed transitions: `Init -> GspBoot -> Idle`; `Idle <-> Gaming <-> GamingStream`; `Idle <-> Compute`; any state -> `Reset -> GspBoot`; unrecoverable `Reset` or hardware error -> `Fault` (read-only recovery + stock fallback).

## 3. Typed `@repr(C)` Hardware & ABI Boundaries
- **`Bar0Map` / `Bar1Map`:** typed register/aperture descriptors (`phys_base: u64`, `len: u64`, `va: u64`), zero-bounds-checked volatile MMIO wrappers using Blood's existing volatile lowering (`compiler/llvm/volatile_tests.blood` confirms `load volatile` / `store volatile` already exist in LLVM codegen).
- **`MsixVector`:** vectors `0..7` (IRQs `184-191`) pinned to CCD1 (`8-15`), carrying atomic event-bit masks and wait-queue tags.
- **`GspRpcRing`:** lock-free SPSC command/status queues (`head: u32`, `tail: u32`, `elem_bytes: u32`, `ring_phys: u64`) with explicit `std.sync.fence(.Release/.Acquire)` ordering.
- **`DmaBufExport`:** `phys_or_iova: u64`, `size: u64`, `stride: u32`, `drm_fourcc: u32` (`NV12`/`P010`/`XR30`/`AB30`), `modifier: u64`, `sync_fd: i32`.
- **`KmsAtomicState`:** single-CRTC `HDMI-0` state (`width`, `height`, `refresh_mhz`, `vrr_enabled`, `hdr_eotf`, `max_cll`, `max_fall`, `fb_id`, `allow_tearing`, `fence_timeline`).
- **`SyncObjTimeline`:** `handle: u32`, `point: u64`, `signaled: Atomic<u64>`, zero-alloc fast path (`@budget(max_heap_allocs: 0)`).

## 4. Zero-Alloc Hot Paths & Minimal C Shim Boundary
Hot paths (`ioctl` dispatch, MSI-X top-half, GPFIFO doorbell ack, `dma_fence` signal/query, atomic flip commit, DMA-BUF handoff) must carry `@budget(max_heap_allocs: 0)` with preallocated per-CPU / ring-slot storage.

Irreducible Kbuild C shim symbols (everything else in `.blood`):
- `module_init` / `module_exit` / `MODULE_LICENSE` / `MODULE_DESCRIPTION` metadata macros
- `pci_register_driver` / `pci_unregister_driver` / `pci_enable_device` / `pci_alloc_irq_vectors` / `pci_iomap`
- `misc_register` / `cdev_init` / `drm_driver` static function-pointer table registration
- `spin_lock_irqsave` / `spin_unlock_irqrestore` / `rcu_read_lock` / `rcu_read_unlock` / `wait_event_*` (inline/macro kernel primitives)
- `copy_from_user` / `copy_to_user` / `access_ok` (must emit `.extable` / `uaccess` annotations checked by `objtool`)
- `dma_alloc_coherent` / `dma_free_coherent` / `dma_map_sg` / `dma_buf_export`
- `ioread32` / `iowrite32` / `wmb` / `rmb` / `mb` (fallback until Blood exposes volatile MMIO intrinsics directly in `std`)
- `__ref_stack_chk_guard` / `objtool` thunk glue if emitted objects require `__x86_return_thunk` / `__x86_indirect_thunk_*`

## 5. Ring-0 Blood Compilation Verdict (Step 4 Probe Evidence)
Tested directly on Forge with Blood `0.0.26` (`~/.blood/toolchains/v0.0.26/blood`), `blood-src` worktree at tag `v0.0.26` (`5e39bf1d`), `llc-18`, kernel `scripts/target.json`, and kernel `objtool`:

| Check | Measured Result |
|---|---|
| `--target x86_64-unknown-none` / `x86_64-unknown-linux-kernel` | **Rejected** (`error: unrecognized target`). `compiler/codegen/target_profile.blood` only marks `Wasm32Unknown` as `is_freestanding()`. |
| `--emit staticlib --opt 2` (`@export` fn `probe_add(a, b)`) | Emits **203-byte wrapper** with 296-byte stack frame, **`setjmp` recovery buffer**, **204 `R_X86_64_TLSLD` + 690 `R_X86_64_DTPOFF32` relocs**, **499 `xmm/ymm/zmm` insns**, **286 unique undefined symbols** (including `std.rt`, `atexit`, `calloc`, `__blood_export_jmp`, `__blood_rt_tls`). Same for `x86_64-unknown-linux-musl`. |
| `--emit ir` (without `--opt`) | Emits **31 textual LLVM IR shards** (`probe_host.ll/*.ll`). User shard `0022-shard_0.ll` has **clean internal IR** (`probe_add` = checked add + trap branch, **zero TLS, zero alloc, zero `setjmp`**). |
| `llc-18` with `-code-model=kernel -mattr=-mmx,-sse,-sse2,-avx,+soft-float,+retpoline-external-thunk -relocation-model=static` | **30/31 shards compile.** Only `0024-shard_std_1.ll` aborts `llc-18` (AVX2 `<32 x i8>` ops from `std.rt`). User shard `0022-shard_0.ll` compiles cleanly with **0 `xmm/ymm/zmm`**, clean `mov (%rdi), %eax; ret` for `reg_ctl`, only 3 trap symbols (`__blood_trap_*`) + `.fn_*` blame symbols. |
| `objtool --retpoline --rethunk --sls --stackval --link --module` on `0022-shard_0.o` | Flags missing kernel mitigations: `naked return` (`RETHUNK`), `indirect jump` (`RETPOLINE`), `falls through to next function`. |
| Blood LLVM version & lowering | `blood` embeds LLVM internally (no `libLLVM` in `ldd`, invokes `llvm-ar-18` for staticlib); internal string references `clang-23` (5 majors ahead of Ubuntu `clang-18`/`llc-18`). |
| Existing compiler building blocks (`blood-src-0.0.26`) | Already has `signal_safe: true` (zero `_setjmp`, zero `threadlocal.address`, zero `@__blood_trap_*`, zero `@.site_*`: verified in `signal_safe_tests.blood`), `load volatile`/`store volatile` (`volatile_tests.blood`), `target_is_freestanding()`, and `+soft-float` (`llvm_simd_tests.blood`). |

### Recommendation: Option (a)+(b) Hybrid (Add `LinuxKernelX64` target in `blood-src-0.0.26`)
- **(a) Pure compiler target (best long-term):** Add `LlvmTarget.X86_64LinuxKernel` in `compiler/codegen/target_profile.blood` + `compiler/llvm/` reusing `signal_safe` lowering (no `setjmp`, no TLS, no `std.rt`, `llvm.trap` -> `BUG()`/`WARN()`), `code-model=kernel`, `-red-zone`, `+soft-float`, `-mmx,-sse,-sse2,-avx`, `+retpoline-external-thunk`, `+harden-sls-ijmp`, `+harden-sls-ret`, `function-return=thunk-extern`, `frame-pointer=all`, matching `/usr/src/linux-headers-7.0.0-44-generic/scripts/target.json`. Expose `volatile_read`/`volatile_write` intrinsics already present in Blood's LLVM backend.
- **(b) IR post-pass + `llc-18` (viable immediately for Stage 1 prototype only):** Filter out `std.rt` shards, lower/strip `.blood_blame` and `__blood_trap_*`, compile user `.ll` shards via `llc-18` with kernel flags + `-function-return=thunk-extern -mharden-sls=all`, verify with `objtool`. Fragile long-term due to LLVM-23 vs LLVM-18 skew.
- **(c) Wrapping `--emit staticlib` directly:** Rejected. Pulls in 675 KB of TLS/`setjmp`/AVX2/`std.rt`/libc incompatible with Ring-0.

## 6. Open Decisions for Ian
1. **Stage 2B scope:** Keep open RM core under a Blood OS/DRM/KMS layer (Stage 2A), or commit to full clean-room GSP-RPC replacement sized after the gaming/NVENC UMD census?
2. **Display session for HDR10 + VRR:** Stay on Xorg `:0` (SDR only, no native HDR10), install/switch to `gamescope` DRM backend, or move to KDE Wayland?
3. **10-bit HDR streaming path:** Patch Sunshine's `cuda::cuda_t` / capture path to accept P010 DMA-BUF, or have the Blood Vulkan/DRM present layer feed Blackwell NVENC directly with Sunshine as transport only?
4. **Tuned Stock defaults:** Once measured, keep Tuned Stock (`600 W` cap, CCD affinity, `fps_limit=0`, `4K240` G-SYNC, `InitializeSystemMemoryAllocations=0`, `EnablePCIERelaxedOrderingMode=1`, `EnableGpuFirmwareLogs=0`) permanently or revert to stock after benchmarking?
5. **Click-to-photon hardware:** Do you have a photodiode / LDAT / high-speed camera for true end-to-end click-to-photon measurement?
6. **Debug kernel:** Build a non-default `7.0.0-44` debug kernel (KASAN + lockdep) GRUB entry for Stage 2 kernel QA?

---

## 7. Stage 1 Complete: Ring-0 Blood Toolchain & Live `forge_nv_probe.ko` Proof (2026-12-31)

**Ian's words (quoted verbatim):**
- `"Do NOT port NVIDIA's C driver file-by-file. Apply blood-native doctrine: start from the physics of a single RTX 5090 workstation and rebuild only what this machine needs"` (Stage 0 kickoff prompt)
- `"Okay do it."` (2026-12-31 14:21, approving Stage 1)

**Suggestions, not Ian's words:**
- Kept `blood-src-0.0.26` untouched in Stage 1 and built `tools/blood-kbuild/` (pure Blood `0.0.26`) to lower `--emit ir` user shards via `clang-18` + `objtool` + fail-closed ELF verifier, avoiding a 73-file `Wasm32Unknown` compiler fork.
- Stripped ` nonlazybind` from `declare` lines in `tools/blood-kbuild/lower.blood` after live `insmod` flagged Linux reloc `42` (`R_X86_64_REX_GOTPCRELX`). That eliminated both the unsupported relocation and `__x86_indirect_thunk_r11` retpoline calls, turning every MMIO/DMA/fence/trap call into a direct `R_X86_64_PLT32` call.
- Lowered `@__blood_trap_*` into non-noreturn `call @forge_nv_kernel_trap(i32 <code>)` followed by `call @llvm.trap()` (`ud2`) so `objtool` passes with zero warnings.
- Ran `objtool --link --module` on a verification copy inside `blood-kbuild` so Kbuild runs `objtool --link --module` once on the final linked `forge_nv_probe.o` without duplicate-section warnings.
- Added `HwBus` test seam in `kernel/core/` because Blood `0.0.26` forbids mocking `extern service KernelMmio` directly; `@c_fn(..., signal_safe: true)` entries call `KernelMmio` directly with zero `provide` overhead.

### Stage 0 Finalized Reference (Stock vs Tuned Stock `620.70.10`, `n=3` medians)
- `vkcube_present_immediate`: `26,538.58` -> `22,799.65` (-14.1%; 1% `14,771` -> `7,193`, likely `vblank=1` notification overhead)
- `vkcube_present_fifo`: `240.01` -> `240.01` (1% `208.77` -> `217.72`, +4.3%)
- `cp2077_ian`: `166.17` -> `180.95` (+8.9%, 434.1 -> 471.1 W)
- `cp2077_1080p_low`: `240.86` -> `236.47` (-1.8%, 1% +5.3%, 0.1% `118.18` +41.7%, p99.9 -5.4%)
- `e33_traversal`: `97.61` -> `97.28` (-0.3%, 431.6 -> 458.3 W)
- `doom_tda_bench` (`Hebeth`): `94.72` -> `96.91` (+2.3%, 1% +1.6%, p99.9 -2.0%, 499.4 -> 549.8 W, `SW Power Cap` cleared)
- `cp2077_ian_stream` (4K120 AV1 80 Mbps): `153.13` -> `153.21` (+0.1%, 1% +3.9%, p99.9 -7.3%, NVENC 16%; Moonlight queue delay 6.86 -> 11.79 ms)

### Stage 1 Artifacts & Code Breakdown
| Component | Files | LOC | Verification |
|---|---|---:|---|
| `tools/blood-kbuild/` (pure Blood `0.0.26`) | 5 `.blood` | 865 | `4/4` tests, `check` ok, `0 lint findings`, `488K` binary |
| `kernel/core/` (Ring-0 Blood GB202 core) | 9 `.blood` | 862 | `4/4` tests (`@budget(max_heap_allocs: 0)`), `check` ok, `0 lint findings`, `5.7K` `.o_shipped` |
| `kernel/probe-cli/` (pure Blood ioctl client) | 2 `.blood` | 281 | `check` ok, 1 advisory (`large_copy_struct` on 72B `ProbeInfo`), `132K` binary |
| `kernel/probe/forge_nv_probe_shim.c` | 1 `.c` | 169 | 0 CC warnings, 0 `modpost` warnings, 0 `objtool` warnings |
| `kernel/probe/forge_nv_probe_uapi.h` | 1 `.h` | 102 | `_Static_assert` on all 8 struct sizes |

### Minimal C Shim Justification (`forge_nv_probe_shim.c`, 169 LOC)
- `module_init`/`module_exit`, `pci_get_device(0x10de, 0x2b85, NULL)` / `pci_dev_put`: kernel PCI device lookup (no driver binding).
- `ioremap` (read-only 4 KiB BAR0) / `iounmap` + `readl` / `mb()`: hardware I/O & barrier macros not yet exposed as `std` intrinsics in Blood `0.0.26`.
- `dma_alloc_coherent` / `dma_free_coherent`: Linux DMA coherent page allocator.
- `misc_register` / `misc_deregister`, `spin_lock_irqsave`, `copy_from_user` / `copy_to_user`: kernel VFS/ioctl/uaccess `.extable` macros checked by `objtool`.
- `forge_nv_kernel_trap`: `pr_err` + `BUG()` bridge for Blood trap calls.

### Live Forge Proof (`kernel/probe/STAGE1-PROOF.json`)
- Module: `forge_nv_probe.ko` (`403K` on disk with debug info, `12,288` bytes resident in `lsmod`, `retpoline: Y`, `vermagic: 7.0.0-44-generic SMP preempt mod_unload modversions`).
- Static binary gates: 0 FP/SIMD instructions (`KO_NO_FP_SIMD=true`), 0 red-zone accesses, 0 TLS relocations, 0 `GOTPCREL`/`REX_GOTPCRELX` relocations, 0 `__x86_indirect_thunk_*`, only direct `R_X86_64_PLT32` calls into shim + `__x86_return_thunk`.
- Live hardware read from Blood Ring-0 code (under `safety/guard.sh arm`, never installed to `/lib/modules`):
  - `bar0_phys`: `0xd8000000` (`4096` B read-only), `bar1_phys`: `0x1800000000`, `bar1_size_mib`: `32768`
  - `dma_addr`: `0x6f7bf000`
  - `boot0_raw`: `0x1b2000a1`, `boot42_raw`: `0x1b2a1000` -> `arch: 0x1b`, `impl_id: 0x2`, `is_gb202: 1`
- All 5 ioctl self-tests **PASS** (`probe_cli_rc=0`, valid JSON):
  - `info`: PASS
  - `state_step`: PASS (`7` transitions, `gaming_stream=4`, `gaming=3`, `idle=2`, `fault=7`, `fault_code=258`)
  - `dma_ring`: PASS (`256` B, `19/19` msgs, `2` wraps, `tx=rx=0x8034088a`)
  - `slab64`: PASS (`64/64` alloc, exhaust rejected, `2` freed, double-free rejected + reused, `0` leaks)
  - `timeline`: PASS (`10 -> 25`, regression rejected, signaled check passed)
- Unload & dmesg: `forge_nv_probe: loaded abi=1 bar0=0xd8000000 bar1=32768 MiB dma=0x6f7bf000` -> `forge_nv_probe: unloaded cleanly`. Zero warnings/oopses/new taint bits (`tainted=12288`, unchanged from stock `nvidia.ko`). Post-unload `600.00 W`, `3840x2160_240`, `ColorSpace=1`, `forged`/`forge-media-api`/`forge-blood-serve` active.

### Known Stage 1 Finding Queued for Stage 2A
- Live `NV_PMC_BOOT_42` read `0x1b2a1000`: `mmio.blood` currently decodes `rev_major` from `[15:12]` (`1`) and `rev_minor` from `[11:8]` (`0`). On Blackwell `GB202`, `A1` stepping sits at `[19:16]=0xA` and `[15:12]=0x1` (matching `boot0_raw=0x1b2000a1`). Fix bit shifts in Stage 2A and add unit test with `0x1b2a1000`.

---

## 8. Stage 2A Live Stack + Stage 2B/3 Blood Foundations (12-Agent Blitz, 2026-12-31)

**Ian's words (quoted verbatim):**
- `"I'm ready. Let's go"` (2026-12-31)
- `"Put a dozen agents on this."` (2026-12-31)

**Suggestions, not Ian's words:**
- Fixed `tools/blood-kbuild/` shrink-wrap (`-mllvm -enable-shrink-wrap=false`, eliminating `objtool` stack state mismatch) and localized `@blood$std.*` helpers (`define internal`) so multiple Blood Ring-0 objects link cleanly into `nvidia.ko`.
- Fixed `kernel/core/mmio.blood` `NV_PMC_BOOT_42` stepping decode (`rev_major` `[19:16]`, `rev_minor` `[15:12]`), verified against live silicon (`0x1b2000a1` / `0x1b2a1000` -> `0xA` / `0x1`).
- Regenerated `kernel/drm/conftest/` with real `/usr/src/nvidia-620.70.10/conftest.sh` (`91/91` tests -> `NV_DRM_MODESET_LOCK_ALL_END_ARGUMENT_COUNT 3`), fixing the `drm_modeset_lock` self-deadlock caught during the first `load-drm` attempt (watchdog recovered Forge cleanly to stock `620.70.10` in ~1 min).
- Switched CCD1 kthread pinning to `set_cpus_allowed_ptr(current, mask)` inside kthread entry functions (because `kthread_bind_mask` is not exported on Ubuntu `7.0.0-44-generic`) and verified all `nv_queue`, `nvkms-ccd1/*`, `nvidia-drm-vblank-notification`, and `nvidia-drm/timeline-*` kthreads natively pin to `8-15,24-31` and MSI-X IRQs `184..191` natively pin to `8..15` with zero external `taskset`.
- Moved modeset telemetry procfs entry to `/proc/driver/forge-nv-modeset` to avoid colliding with `kernel/nv` `proc_mkdir("driver/forge-nv")`, giving zero `dmesg` warnings.
- Left the verified full Stage 2A Blood stack live on Forge (`600.00 W`, `P0`, PCIe Gen 5 x16, `3840x2160 @ 240Hz`, `ColorSpace=1`), never installed to `/lib/modules`, initramfs, or `/etc/modprobe.d`.

### Live Stage 2A Driver Stack (Modules & Resident Memory vs Stock `620.70.10`)
| Module | Stock Resident (B) | Stage 2A Resident (B) | Delta | Blood Object(s) | CRC / Link Status |
|---|---:|---:|---:|---|---|
| `nvidia.ko` | `16,875,520` | **`16,769,024`** | **-106,496 B** | `forge_nv_os_core.o_shipped` (`4.4K`, 9 syms) + `forge_nv_dead_stubs.o_shipped` (`45K`, 169 stubs, **34 dead C files / 14,732 LOC shed**) | `0x076341e1 nvidia_get_rm_ops`, **79/79** `nvUvmInterface*` CRCs match |
| `nvidia-modeset.ko` | `1,638,400` | `1,642,496` | +4,096 B | `forge_nv_core.o_shipped` (`11K`, 20 syms) + `forge_nv_modeset_shim.c` (`1,107` lines vs `2,619` stock) | **8/8** `nvKmsKapi*` CRCs match, 0 shim/core `objtool` warnings |
| `nvidia-drm.ko` | `167,936` | `180,224` | +12,288 B | `forge_nv_drm_core.o_shipped` (`5.8K`, 13 syms) + `0x30`/`0x31` fast ioctls + `vblank_gate` + `ScanoutRing` | **8/8** `nvKmsKapi*` CRCs match, 0 CC/`modpost` warnings |
| `nvidia-uvm.ko` | `2,068,480` | `2,068,480` (stock) | 0 |: | Clean bind against Blood `nvidia.ko` |

### Live Blood Ring-0 Telemetry Across Full Benchmark Window
- `/proc/driver/forge-nv/stats`: **`3,197,799` ioctls**, **`2,181,285` `RM_CONTROL`** (**`1,856,765` `0x20800308` trigger-FIFO = 85.1%**), `32,445` `RM_ALLOC`, `121,182` `RM_FREE`, **`4,143` BAR1 mmaps (`0` rejected)**, **`18,673,335` IRQs**, `msix_vectors_pinned=8`, `ccd1_kthreads_pinned=8`.
- `/proc/driver/forge-nv-modeset`: `1,740` opens, `7` active opens, **`565,542` ioctls**, `232` KAPI ioctls, `ccd1_kthreads_pinned=2`, **`ref_slab_used=34 == peak=34` (0 leaks)**.
- `kernel/drm-cli /dev/dri/card0 --no-export`: `all_passed: true` (`atomic_commits=8`, `3840x2160 XR24`). Note: `scanout_export` returned `ENOENT` on fbcon FB `1245` because Xorg presents via NVKMS rather than DRM atomic GEM FB (Stage 3 direct bridge target).
- Compatibility: `CUDA_OK devices=1`, `forged`/`aquinas`/`gpu-vram` pass, `99-verify-forge.sh` **`46 PASS · 4 WARN · 12 FAIL`** (vs Stage 0 `45 PASS · 3 WARN · 14 FAIL`).
- Rollback proof: `sudo safety/swap-stage2a.sh restore-stock --arm` unloaded all custom modules on attempt 1 and restored stock `620.70.10` cleanly; `load-all --arm` reloaded cleanly with zero `dmesg` warnings.

### Stage 2B & Stage 3 Blood Foundations Built & Verified (Ready to Wire)
| Component | Path | Size / Tests | Key Verified Result |
|---|---|---|---|
| Stage 2B GSP-RPC Core | `kernel/gsp-rpc/` | `5,192 B` `.o_shipped` · `7/7` tests · 0 lint · 0 `objtool` | WPR2, libos, `MsgqElementHeader`, SPSC ring, fake-hw boot handshake (`guess:` wire offsets tagged) |
| Stage 2B VRAM & FIFO Engine | `kernel/vram-fifo/` | `7,432 B` `.o_shipped` · `4/4` tests · 0 lint · 0 `objtool` | 32,607 MiB buddy allocator, 5-level GMMU, 64 TSG / 256 channel / GPFIFO (`guess:` bits tagged) |
| Stage 3 Blood Vulkan Present Layer | `userspace/vk-forge-present/` | `87K` `.so` (only `libc.so.6`) · `8/8` tests | 11/11 `vk*` exports, `dlopen` smoke pass, **~350 ns** zero-alloc hot present |
| Stage 3 Direct Blackwell NVENC 10-bit HDR | `userspace/forge-nvenc/` | `162K` binary (only `libc.so.6`) · `5/5` tests | **Live RTX 5090 4K P010 10-bit HDR (3 NVENC engines):** AV1 Main10 P1 **2.673 ms/frame** (~374 FPS), P2 `2.768 ms`, P3 `3.412 ms`, P4 `3.836 ms`; HEVC Main10 P1 **2.684 ms/frame**: proving native Main10 HDR works directly on Blackwell, bypassing Sunshine's broken `cuda::cuda_t` 8-bit fallback! |

---

## 9. Shipped Final State: Stage 2B, Stage 3, and Stage 4 (2026-12-31)

All Stage 2B, Stage 3, and Stage 4 deliverables are shipped and verified on Forge:

- **Stage 2B (zero `.o_binary`):** Replaced remaining binary core references (`0` uncommented `.o_binary` refs in `kernel/` Kbuilds/Makefiles), eliminated all `guess:` tags across `kernel/gsp-rpc/` and `kernel/vram-fifo/` (`0` remaining), and shipped verified `forge_gsp_rpc.o_shipped` and `forge_vram_fifo.o_shipped`. Resident `nvidia.ko` memory dropped to **`8,970,240 B`** and total stack resident memory dropped to **`12,718,080 B`**, with a **`7.1:1`** Blood:shim ratio.
- **Stage 3 (Protocol v2 mailbox + `forge-sunshine-blood`):** Shipped pure Blood zero-copy Vulkan capture (`userspace/vk-forge-present/`, `libVkLayer_forge_present.so`, `libc.so.6` only) paired with `userspace/forge-nvenc/` (Protocol v2 1-slot mailbox pacing, 10-bit HDR AV1/HEVC Main 10, `libc.so.6` only) and `forge-sunshine-blood` integration (`tune/forge-sunshine-blood.conf`, `userspace/forge-stream/`).
- **Stage 4 (Siege audit & 2-hour soak): PASS.** `13/13` Blood packages, `39/39` clean build, `16/16` ELF/`objtool` audits, `3/3` userspace `ldd` audits, `0` tracked secrets or personal paths. The 2-hour live Forge soak (`7,197.82 s`, `1,417` samples) streamed **`592,815` frames** (`37.98 GB`, `4K120`/`4K240` 10-bit HDR AV1) with `0` sequence gaps, `0` errors, `0` drops, `0` Xids, `0 B` kernel RSS delta (`12,718,080 B` to `12,718,080 B`), `0` `ref_slab` delta (`34` to `34`, peak `34`), hour 1 to hour 2 FPS delta `-0.53%`, and p99 delta `-1.54%`.

References: [bench/BENCH-TABLE.md](bench/BENCH-TABLE.md), [docs/FORGE-NV-BLOOD-REPORT.md](docs/FORGE-NV-BLOOD-REPORT.md), and [docs/STAGE4-SIEGE-AUDIT.md](docs/STAGE4-SIEGE-AUDIT.md).
