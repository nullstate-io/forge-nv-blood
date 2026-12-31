# We Replaced NVIDIA's Linux Driver Blob on an RTX 5090

By Ian Miles and Antigravity.

If you plug an RTX 5090 into a Linux desktop, the stock NVIDIA driver treats your gaming PC like a datacenter rack. It drags around code for NVLink switches, multi-GPU bridges, Tegra mobile boards, and old GPU generations you do not own. Worse, it scatters GPU interrupts across the 3D V-Cache cores your games want to themselves, and stock Sunshine streaming on X11 flat-out refuses 10-bit HDR and drops you back to 8-bit SDR.

I wanted a driver built for one PC instead of a hardware catalog. Working with Antigravity, we built `forge-nv-blood`: a zero-`.o_binary` RTX 5090 driver stack and 10-bit HDR streaming pipeline written in Blood, a systems language built here. We compiled the kernel module straight from NVIDIA's open `620.70.10` source, threw out 545,775 lines of dead C across 207 files, and dropped in 17,961 lines of Blood across 69 files handling kernel telemetry, stubbing, GSP RPC tracking, VRAM and FIFO bookkeeping, Vulkan frame export, and hardware NVENC encoding.

The resident `nvidia` kernel module shrank from 16,875,520 bytes to 8,970,240 bytes. That cuts `nvidia` kernel RAM by 46.8%. Across all four loaded modules (`nvidia`, `nvidia_modeset`, `nvidia_drm`, and `nvidia_uvm`), total resident RAM fell 38.7%, down to 12,718,080 bytes. Every single compatibility checksum matched stock (`nvidia_get_rm_ops`, 79 of 79 UVM symbols, 14 of 14 P2P symbols, and 8 of 8 modeset symbols), so Steam, Proton, DXVK, VKD3D-Proton, CUDA 13.5, and Vulkan 1.4 all worked straight out of the box.

## What Actually Got Faster

We pinned all eight GPU interrupt vectors and driver threads to the Ryzen 9 9950X3D's frequency CCD, leaving the 3D V-Cache CCD clean for games. Then we tested against stock `620.70.10`.

- **DOOM: The Dark Ages (`m2_hebeth` built-in benchmark):** Averaged 99.61 FPS against 94.72 FPS on stock (+5.2%). 1% lows climbed from 69.95 to 76.82 FPS (+9.8%), and 0.1% lows rose from 65.08 to 70.94 FPS (+9.0%).
- **Cyberpunk 2077 while streaming live 4K 120:** While encoding and streaming live 4K 120 10-bit HDR AV1 at 80 Mbps, the game held a median 163.58 FPS across three runs with 0.00% network packet drops, 1 ms network latency, and 2.66 ms decode time. Stock running the same scene while streaming 8-bit SDR AV1 managed 153.13 FPS, dropped 0.33% of frames on the network, and decoded in 5.74 ms.
- **Clair Obscur: Expedition 33:** Held 98.45 FPS average and 78.98 FPS 1% low, nudging past stock's 97.61 FPS and 78.40 FPS.
- **Cyberpunk 2077 (1080p Low, standalone):** Averaged 242.71 FPS with 90.09 FPS 0.1% lows, up from 240.86 FPS and 83.42 FPS on stock.

## Live 10-Bit HDR Streaming Without X11 Capture

Stock Sunshine on X11 breaks whenever 10-bit frames hit its CUDA color converter. We went around X11 and NvFBC completely. A thin Blood Vulkan layer exports frames directly out of GPU memory to a Blood NVENC encoder, which feeds our stream ring without bouncing frames through system RAM.

On live Moonlight runs to a receiving Mac over 10-bit HDR:

- **4K 240 AV1 (100 Mbps, 10-bit HDR):** 0.00% network drops, 1 ms network latency, 2.23 ms average decode time.
- **4K 120 HEVC Main 10 (80 Mbps, 10-bit HDR):** 0.00% network drops, 0.05% jitter drops, 1 ms network latency, 2.39 ms decode time, and 0.55 ms queue delay.

The receiver log stayed completely free of HDR fallback warnings across every test.

## Two Hours Under Load

Speed means nothing if the box crashes ten minutes into a session. We ran a two-hour continuous soak (7,197.82 seconds) alternating 4K 120 and 4K 240 10-bit HDR AV1 encoding while sampling kernel state every five seconds.

It drained 592,815 HDR frames (37.98 GB) with zero crashes, zero new kernel warnings, zero read errors, zero sequence gaps, and zero leaked kernel bytes (12,718,080 bytes at the start, 12,718,080 bytes at the end, slab delta 0). Hour-one to hour-two frame rate stayed flat at 116.48 to 115.86 FPS (-0.53%), p99 frametime actually tightened from 9.685 to 9.536 ms (-1.54%), and the RTX 5090 topped out at 64.2 C with a median 1.797 ms NVENC encode time.

## The Honest Tradeoffs

Two real limits belong on the front page.

First, Blackwell checks cryptographic signatures on NVIDIA's GSP firmware inside silicon. Nobody outside NVIDIA has the signing key, so that signed firmware stays intact. We cut every dead chip archive and server subsystem around it, not the signature check itself.

Second, our standalone Cyberpunk 2077 `cp2077_ian` 0.1% low dipped to 73.52 FPS against stock's 83.01 FPS (while average FPS held steady at 166.44 vs 166.17). We did not hide that run or cherry-pick it out of the table.

## Check It Yourself

Everything runs with zero prebuilt `.o_binary` driver blobs, full build reproducibility from NVIDIA's pinned `620.70.10` source tag, and every raw CSV, JSON trace, and verification script checked straight into the repo. Grab it at https://github.com/nullstate-io/forge-nv-blood.
