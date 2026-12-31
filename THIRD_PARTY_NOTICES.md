# Third-Party Notices

This repository contains original Forge Blood code licensed under the MIT License (see `LICENSE`), alongside third-party interface files and patches governed by their own licenses.

Created by **Ian Miles** and **Antigravity**.

## 1. Linux Kernel Interface Glue (`kernel/nv/` and `kernel/drm/`)

Of the 50 `.c` files tracked under `kernel/nv/` (29) and `kernel/drm/` (21):

* **47 Linux kernel interface glue C files** are copied and modified from NVIDIA's `open-gpu-kernel-modules` release `620.70.10` (`kernel-open/`) and retain their original copyright notices and SPDX MIT or Dual MIT/GPL-2.0 licenses (`kernel/nv/`: 27 files; `kernel/drm/`: 20 files, including `nv-kthread-q.c` restored to upstream with one opt-in affinity hook).
* **2 original Forge Linux bridge files**, `kernel/nv/forge_gsp_rpc_bridge.c` and `kernel/nv/forge_vram_fifo_bridge.c`, are licensed under GPL-2.0 for Linux kernel module linkage.
* **1 original Forge DRM bridge file**, `kernel/drm/forge_nv_drm_bridge.c`, is licensed under MIT.

## 2. Upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10`

Upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10` (MIT / Dual MIT/GPL-2.0) provides the open-source RM core (`src/nvidia`) and NVKMS core (`src/nvidia-modeset`). Those source trees are fetched at build time by `scripts/fetch-ogkm-620.sh`, pruned for single-GPU `GB202`, and compiled from source rather than using the precompiled `nv-kernel.o_binary` and `nv-modeset-kernel.o_binary` objects shipped in Ubuntu's `nvidia-dkms-open` package. Stock `nvidia-dkms-open` is itself open-source (`Dual MIT/GPL`) with precompiled objects; `forge-nv-blood` compiles those objects from the pinned `620.70.10` source tag instead.

## 3. Sunshine P010LE and `forge-stream` Patch

`userspace/sunshine-patch/forge-blood-hdr10.patch` is distributed under the GNU General Public License v3.0 (GPL-3.0) to match upstream `LizardByte/Sunshine`.

## 4. Trademarks and Ownership

NVIDIA, GeForce, RTX, and Blackwell are trademarks of NVIDIA Corporation. This is an independent experimental project and is not affiliated with or endorsed by NVIDIA Corporation or LizardByte.
