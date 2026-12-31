# Third-Party Notices

This repository contains original Forge Blood code licensed under the MIT License (see `LICENSE`), alongside third-party interface files and patches governed by their own licenses.

## 1. Linux Kernel Interface Glue (`kernel/nv/` and `kernel/drm/`)

Of the 49 C files under `kernel/nv/` (29) and `kernel/drm/` (20):

* 46 Linux kernel interface glue C files are derived from NVIDIA's `open-gpu-kernel-modules` release `620.70.10` and retain their original copyright notices and SPDX MIT or Dual MIT/GPL-2.0 licenses (`kernel/nv/`: 27 files, `kernel/drm/`: 19 files).
* `kernel/nv/forge_gsp_rpc_bridge.c` and `kernel/nv/forge_vram_fifo_bridge.c` are original clean-room Forge bridge files licensed under GPL-2.0 for Linux kernel module linkage.
* `kernel/drm/nv-kthread-q.c` is an original clean-room Forge kthread queue shim licensed under MIT.

## 2. Upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10`

Upstream `NVIDIA/open-gpu-kernel-modules` `620.70.10` is used as a wire-format and build-time source reference (MIT / Dual MIT/GPL-2.0). Upstream source trees are fetched at build time and are never vendored here as proprietary `.o_binary` blobs or closed-source RM core binaries.

## 3. Sunshine HDR10 and Zero-Copy Patch

`userspace/sunshine-patch/forge-blood-hdr10.patch` is distributed under the GNU General Public License v3.0 (GPL-3.0) to match upstream `LizardByte/Sunshine`.

## 4. Trademarks and Ownership

NVIDIA, GeForce, RTX, and Blackwell are trademarks of NVIDIA Corporation. This is an independent experimental project and is not affiliated with or endorsed by NVIDIA Corporation or LizardByte.
