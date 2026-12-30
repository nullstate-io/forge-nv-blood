# Forge Live State (Verified 2026-12-30)

Verified directly on `ian@forge` before any config or driver change.

## Matches Brief
- **Host / OS:** Ubuntu 24.04.5 LTS x86_64, kernel `7.0.0-44-generic`
- **Cmdline:** `BOOT_IMAGE=/vmlinuz-7.0.0-44-generic root=/dev/mapper/ubuntu--vg-ubuntu--lv ro quiet splash nvidia-drm.modeset=1 nvidia-drm.fbdev=1 amd_pstate=active preempt=full nowatchdog transparent_hugepage=madvise vt.handoff=7`
- **Secure Boot:** disabled
- **Kernel headers:** `/usr/src/linux-headers-7.0.0-44-generic`
- **GPU:** NVIDIA GeForce RTX 5090 (`0000:01:00.0`, `10de:2b85`), VBIOS `98.02.2E.40.E1`, 32607 MiB GDDR7
- **BARs:** BAR0 `64M` at `0xd8000000`, BAR1 `32G` prefetchable at `0x1800000000` (BIOS ReBAR already enabled), BAR3 `32M` at `0x2010000000`, IO ports `f000` (128B)
- **Power limit:** `500.00 W` enforced (`600.00 W` max)
- **Stock driver:** `620.70.10`, Open Kernel Modules at `/usr/src/nvidia-620.70.10/`
  - `nvidia/nv-kernel.o_binary`: 19,571,872 B
  - `nvidia-modeset/nv-modeset-kernel.o_binary`: 2,148,168 B
  - Firmware: `/lib/firmware/nvidia/620.70.10/{gsp_ga10x.bin,gsp_tu10x.bin,ucodes_ga10x.bin,ucodes_tu10x.bin}`
- **NVreg params (stock):**
  - `InitializeSystemMemoryAllocations: 1`
  - `DynamicPowerManagement: 3` (`DynamicPowerManagementVideoMemoryThreshold: 200`)
  - `EnablePCIERelaxedOrderingMode: 0`
  - `EnableResizableBar: 0`
  - `EnableGpuFirmware: 18`, `EnableGpuFirmwareLogs: 2`
  - `OpenRmEnableUnsupportedGpus: 1`
- **`nvidia_drm` params:** `modeset=Y`, `fbdev=Y`, `vblank=N`, `color_pipeline` present
- **Display:** Xorg `:0` (`vt7`), `HDMI-0` connected primary `3840x2160` at `119.88 Hz` (`240.00 Hz` mode available); `/etc/X11/xorg.conf.d/10-forge-nvidia.conf` sets `metamodes` with `{AllowGSYNC=Off}`, `UseNvKmsCompositionPipeline=Off`, `TripleBuffer=Off`.
- **Initramfs:** contains `etc/modprobe.d/nvidia-forge.conf` and `usr/lib/modprobe.d/nvidia-graphics-drivers.conf` (does NOT contain `nvidia.ko`, only hid/forcedeth/typec_nvidia). Because `nvidia-forge.conf` is inside initramfs, modprobe changes should rebuild initramfs.
- **CPU topology (Ryzen 9 9950X3D):** 16c/32t, single NUMA node.
  - V-Cache CCD0: CPUs `0-7,16-23` (96 MiB L3)
  - High-frequency CCD1: CPUs `8-15,24-31` (32 MiB L3)
  - `amd_x3d_mode`: `cache` (`/sys/bus/platform/drivers/amd_x3d_vcache/AMDI0101:00/amd_x3d_mode`)
- **Installed Steam titles:** Cyberpunk 2077 (`1091500`), Clair Obscur: Expedition 33 (`1903340`), Fallout (`38400`), Proton Experimental (`1493710`), Steam Linux Runtime 4.0 (`4183110`).

## Differences from Brief
- **NVIDIA IRQs:** 8 MSI-X vectors `184-191` (not single IRQ 183). Default `smp_affinity_list=0-31`, `effective_affinity_list` = CPUs `5,6,7,8,9,10,11,12` (spans both CCDs).
- **irqbalance:** `inactive`.
- **Sunshine:** `forge-sunshine.service` is `enabled` but `inactive` (stopped Dec 27 01:29). Last start (Dec 26 06:43) logged:
  - `cuda::cuda_t doesnt support any format other than AV_PIX_FMT_NV12 and AV_PIX_FMT_YUV444PCouldnt release NvFBC context from current thread:`
  - `Warning: Encoder [nvenc] does not support HEVC Main10 on this system`
  - `Warning: Encoder [nvenc] does not support AV1 Main10 on this system`
  - `Found HEVC encoder: hevc_nvenc [nvenc]`, `Found AV1 encoder: av1_nvenc [nvenc]`
- **Services/ports:** `forged` (`:7090` / `:5191`), `forge-blood-serve`, `forge-media-api`, `forge-idle-dim` active. Ports `:8188`, `:11435`, `:8790` not listening (on-demand). Zero active GPU compute apps at idle (457 MiB used, 16.86 W, 41.7 C, P8, PCIe Gen 1 x16).
- **Blood toolchain:** binary is `~/.blood/toolchains/v0.0.26/blood` (no `bin/` dir). Supports `--target TRIPLE` and `--emit exe|dylib|cdylib|staticlib|ir`.
- **`~/work/blood/blood-src`:** detached HEAD at `0d07ddc release: prepare v0.0.22` (not `v0.0.26`).
- **`forge-gamescope-run`:** `gamescope` binary is NOT installed. The script launches Steam natively on X11 `:0` with `MANGOHUD=1`, `PROTON_ENABLE_NVAPI=1`, `VKD3D_CONFIG=dxr,dxr11`.
- **Watchdog / panic defaults:** no `/dev/watchdog*`; `sp5100_tco` module exists but not loaded; `kernel.panic=0`, `panic_on_oops=0`, `softlockup_panic=0`, `hung_task_panic=0`.
- **Kernel build config:** `gcc-13.3.0`, `CONFIG_RETPOLINE=y`, `CONFIG_MITIGATION_RETHUNK=y`, `CONFIG_MITIGATION_CALL_DEPTH_TRACKING=y`, `CONFIG_MITIGATION_SLS=y`, `CONFIG_OBJTOOL=y`, `CONFIG_MODVERSIONS=y`, `CONFIG_STACKPROTECTOR_STRONG=y`, `CONFIG_FUNCTION_TRACER=y`, `CONFIG_HARDLOCKUP_DETECTOR=y`, `CONFIG_PSTORE=y`, `CONFIG_EFI_VARS_PSTORE=m`, `CONFIG_PSTORE_RAM=m`, `CONFIG_RUST=y`, `CONFIG_KEXEC=y`, `CONFIG_CRASH_DUMP=y`. No KASAN or lockdep (non-debug distro kernel). `scripts/target.json` exists in kernel headers.
- **Missing tools:** `gh` (on Forge), `moonlight` (on Helios initially), `xprintidle`, `gamescope`, `llc` on PATH (check `llc-18`).
- **Present tools:** `perf`, `bpftrace`, `trace-cmd`, `bpftool`, `nsys`, `vkcube`, `vulkaninfo`, `mangohud`, `xdotool`, `nvidia-settings`, `ffmpeg`, `clang 18.1.3`, `ld.lld`.

## Display Fix Update (2026-12-31)
- **Live mode:** `HDMI-0` `3840x2160` @ **`240.004 Hz`**, `CurrentColorSpace=1` (`YCbCr422`), `CurrentColorRange=1` (`Limited`), `AllowGSYNC=Off`, `MaxOneHardwareHead`.
- **Persisted via:** `/home/ian/.config/forge/display-mode.sh` (invoked by `/usr/local/bin/forge-x11-init`) + `/etc/X11/xorg.conf.d/10-forge-nvidia.conf` (backup at `10-forge-nvidia.conf.stock`).
