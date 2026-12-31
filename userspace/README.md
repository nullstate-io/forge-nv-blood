# Forge Userspace Zero-Copy 10-Bit HDR Streaming Stack

This directory holds the Stage 3 zero-copy capture, encoding, and streaming pipeline for Forge (`GB202`, RTX 5090). Frames move directly from the game's Vulkan swapchain in VRAM to Blackwell NVENC and out through a lock-free shared-memory bitstream ring into a patched Sunshine streamer, with zero X11 capture, zero NvFBC, and zero host CPU frame copies.

## Architecture

```text
+-----------------------------------------------------------------------+
| Game (Vulkan / DXVK / VKD3D-Proton)                                   |
|   +---------------------------------------------------------------+   |
|   | vk-forge-present (libVkLayer_forge_present.so)                |   |
|   |  * Single-check fast path when FORGE_PRESENT_CAPTURE != 1     |   |
|   |  * Exports N=3 linear OPAQUE_FD images + binary semaphores    |   |
|   |  * Initializes 4 KiB memfd atomic mailbox + eventfd           |   |
|   +-------------------------------+-------------------------------+   |
+-----------------------------------+-----------------------------------+
                                    |
        PROTOCOL-V2.md              |  Init once: AF_UNIX SOCK_SEQPACKET
        (FGP2, 64 B + 8 FDs)        |  (/tmp/forge-present.sock)
        Steady state: 0 socket I/O  |  memfd atomics + eventfd wakeup
                                    v
+-----------------------------------------------------------------------+
| forge-nvenc (userspace/forge-nvenc/build/forge-nvenc)                 |
|  * Imports OPAQUE_FD VRAM images/semaphores via CUDA external memory  |
|  * Encodes AV1 Main 10 / HEVC Main 10 (BT.2020 PQ, yuv420p10le)       |
|  * Writes encoded packets to --out (.ivf) and/or --stream-shm ring    |
|  * Exports JSON stats (--json): encode_*, p2b_*, overwritten, skipped |
+-----------------------------------+-----------------------------------+
                                    |
        FGS1 SPSC ring              |  16 MiB POSIX shm ring (4 KiB hdr)
        (/forge-stream-ring)        |  libforge_stream_bridge.so
                                    v
+-----------------------------------------------------------------------+
| forge-sunshine-blood (/usr/local/bin/forge-sunshine-blood)            |
|  * Built from Sunshine v2026.914.233613 + forge-blood-hdr10.patch     |
|  * dlopen()s libforge_stream_bridge.so via src/forge_stream_hook.hpp  |
|  * Consumes pre-encoded 10-bit HDR AV1/HEVC packets + requests IDR    |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
                        Moonlight Client (4K120 / 4K240 HDR)
```

## Components

| Component | Path | Role |
| --- | --- | --- |
| Vulkan capture layer | `userspace/vk-forge-present/` | Implicit/explicit Vulkan layer exporting swapchain frames through `OPAQUE_FD` images, semaphores, `memfd` mailbox, and `eventfd`. |
| Wire specification | `userspace/PROTOCOL-V2.md` | Little-endian `@repr(C)` contract (`FGP2`, 64-byte init header, `0x52` ready byte, 4096-byte atomic 1-slot mailbox). |
| NVENC encoder | `userspace/forge-nvenc/` | Direct Blood NVENC client supporting hardware probe, VRAM zero-copy benchmark, live listener, auto-reconnect, JSON telemetry, and ring output. |
| Bitstream ring bridge | `userspace/forge-stream/` | Shared library (`libforge_stream_bridge.so`) implementing the 16 MiB `FGS1` single-producer/single-consumer shared-memory ring (`AV1`, `HEVC`, `H264`). |
| Sunshine patch | `userspace/sunshine-patch/` | Minimal patch (`forge-blood-hdr10.patch`) and isolated builder (`build-sunshine-blood.sh`) producing `/usr/local/bin/forge-sunshine-blood` without touching `/usr/bin/sunshine`. |

## Key Controls

### `vk-forge-present` Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `FORGE_PRESENT_CAPTURE` | `0` | Set to `1` to enable zero-copy capture. Any other value uses the single-check fast path. |
| `FORGE_PRESENT_MAX_FPS` | `0` | Producer pacing cap (`0` leaves the mailbox uncapped). |
| `FORGE_PRESENT_MIN_W` | `0` | Skip capture for swapchains narrower than this width in pixels. |
| `FORGE_PRESENT_SOCK` | `/tmp/forge-present.sock` | Control socket path shared across Steam `pressure-vessel`. |
| `FORGE_PRESENT_DEBUG` | `0` | Set to `1` to print stage diagnostics to stderr. |
| `DISABLE_FORGE_PRESENT` | `0` | Set to `1` to disable the layer at loader level. |

### `forge-nvenc` Flags

- `--probe` queries hardware codec/10-bit capabilities and prints JSON.
- `--zerocopy-bench` benchmarks VRAM-to-NVENC throughput (`--codec av1|hevc`, `--preset 1..4`, `--aq off|spatial|both`, `--out-bd 10`, `--frames N`).
- `--listen SOCK` accepts Protocol v2 producers (`--reconnect` keeps listening across game restarts).
- `--stream-shm NAME` publishes encoded packets into a `forge-stream` ring (default `/forge-stream-ring`).
- `--out PATH` writes an IVF bitstream file for inspection or showcase remuxing.
- `--json PATH` writes live/final JSON telemetry (`encode_avg_ms`, `encode_p99_ms`, `p2b_p50_ms`, `p2b_p99_ms`, `frames_overwritten`, `frames_skipped_pace`).

## Quickstart

Run commands from the repository root.

1. Probe Blackwell NVENC 10-bit HDR capabilities:

```bash
./userspace/forge-nvenc/build/forge-nvenc --probe
```

2. Run a standalone 4K 10-bit HDR AV1 zero-copy VRAM benchmark:

```bash
./userspace/forge-nvenc/build/forge-nvenc \
  --zerocopy-bench --codec av1 --preset 1 --aq off \
  --in-fmt abgr10 --out-bd 10 --width 3840 --height 2160 \
  --fps 120 --bitrate 80 --frames 120
```

3. Build the patched Sunshine binary into `/usr/local/bin/forge-sunshine-blood`:

```bash
./userspace/sunshine-patch/build-sunshine-blood.sh
```

4. Start a live zero-copy listener feeding both a shared-memory ring and JSON telemetry:

```bash
./userspace/forge-nvenc/build/forge-nvenc \
  --listen /tmp/forge-present.sock --reconnect \
  --stream-shm /forge-stream-ring \
  --codec av1 --preset 1 --aq off --out-bd 10 \
  --fps 120 --bitrate 80 --json /tmp/forge-nvenc-live.json
```

5. Launch a Vulkan application with capture enabled:

```bash
FORGE_PRESENT_CAPTURE=1 \
FORGE_PRESENT_MIN_W=1920 \
FORGE_PRESENT_SOCK=/tmp/forge-present.sock \
VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present \
VK_LAYER_PATH="$PWD/userspace/vk-forge-present/build" \
vkcube --present_mode 2
```

6. For automated 4K showcase capture and midpoint frame verification, see `bench/record-showcase.sh --dry-run`.

## Stress Verification

Validate the Protocol v2 1-slot mailbox without modifying kernel modules:

```bash
python3 userspace/vk-forge-present/test_v2_mailbox_stress.py
```

Detailed wire layouts and C bridge signatures live in `userspace/PROTOCOL-V2.md`, `userspace/vk-forge-present/README.md`, and `userspace/forge-stream/forge_stream_bridge.h`.
