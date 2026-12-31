# forge-nvenc

Direct Blackwell NVENC encoder in pure Blood (`0.0.28`, `240,600 B`) with zero link-time GPU dependencies (`ldd` reports `libc.so.6` only). Loads `libcuda.so.1`, `libnvidia-encode.so.1`, and optionally `libforge_stream_bridge.so` dynamically via `dlopen` / `dlsym`.

Wire specification: [`../PROTOCOL-V2.md`](../PROTOCOL-V2.md).

## Architecture

- **Protocol v2 mailbox consumer (`zerocopy.blood`, `ipc_recv.c`):** Accepts connections on `/tmp/forge-present.sock` (`AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS`, `0600` permissions + `SO_PEERCRED` UID check), imports `OPAQUE_FD` linear VRAM images and binary semaphores (`cuImportExternalMemory`, `cuImportExternalSemaphore`), maps the `4096`-byte `memfd` mailbox (`MAP_SHARED`), responds with `0x52`, and blocks on `eventfd`. Also supports legacy Protocol v1 fallback.
- **No-copy encoder path (`session.blood`, `nvenc_abi.blood`, `config.blood`):** Registers imported VRAM buffers directly with NVENC (`nvEncRegisterResource`), waits asynchronously on the producer binary semaphore (`cuWaitExternalSemaphoresAsync`), and encodes with zero copies at the encoder (`gpu_copy_enc_avg_ms=0`; the single GPU-side `vkCmdCopyImage` occurs in `vk-forge-present`).
- **Output sinks:** Writes raw IVF (AV1) or Annex-B (HEVC) via `--out`, and/or publishes encoded packets directly into a `forge-stream` SPSC shared-memory ring via `--stream-shm`.
- **Dynamic reconnect (`--reconnect`):** Stays resident across swapchain recreations and game restarts, clearing and re-importing FDs cleanly for each new client.

**Colorimetry / HDR10 caveat:** On Xorg `:0`, live game capture delivers 8-bit SDR surfaces (`input_fmt: ARGB`, mapped from `B8G8R8A8`). `zerocopy.blood` currently sets `is_hdr` whenever `out_bd >= 10`, tagging 8-bit SDR frames with BT.2020/PQ (HDR10) metadata inside a 10-bit bitstream. True HDR output has not been verified on an HDR display.

## Measured Results (`P1`, `aq=off`, RTX 5090 / GB202)

| Run | Input / Output | Profile | Encode Timing | Notes |
| --- | --- | --- | --- | --- |
| `--zerocopy-bench` (synthetic 20-frame bench) | 4K `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `1.580 ms` avg / `1.613 ms` p99 | Synthetic 20-frame VRAM loop (`stage3/nvenc-matrix.json`) |
| `--zerocopy-bench` (synthetic 20-frame bench) | 4K `ABGR10 -> yuv420p10le` | HEVC Main 10, `P1`, `aq=off` | `1.589 ms` avg / `1.589 ms` p99 | Synthetic 20-frame VRAM loop (`stage3/nvenc-matrix.json`) |
| Live `cp2077_ian` (`MAX_FPS=120`, Moonlight) | 4K 8-bit `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `2.850 ms` avg / `3.081 ms` p99 | `9,148` encoded and written, `0` dropped in ring (`nvenc-4k120-av1-120cap.json`); `163.58 FPS` in-game (`n=3`) |
| 2-hour local soak (`skip_moonlight: true`) | 4K 8-bit `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `1.797 ms` median / `4.477 ms` p99 | `592,815` frames drained locally over 126 loops (`stage4-soak/summary.json`) |

## CLI Flags

| Flag | Default | Description |
| --- | --- | --- |
| `--probe` | (mode) | Probe CUDA and NVENC capabilities dynamically. |
| `--bench` | (mode) | Run host-buffer encode benchmark. |
| `--zerocopy-bench` | (mode) | Run synthetic VRAM-resident encode benchmark. |
| `--listen <sock>` | `/tmp/forge-present.sock` | Listen for `vk-forge-present` Protocol v2/v1 connections. |
| `--reconnect` | `false` | Accept subsequent game/swapchain sessions after disconnect. |
| `--stream-shm <name>` | `""` | Publish encoded bitstream packets into a `forge-stream` shm ring (e.g. `/forge-stream-ring`). |
| `--out <path>` | `""` | Write encoded IVF (AV1) or Annex-B (HEVC) bitstream to disk. |
| `--json <path>` | `""` | Write benchmark/run telemetry JSON. |
| `--codec av1\|hevc` | `av1` | Target encoder codec. |
| `--preset <n>` | `1` | NVENC preset number (`1` = `P1` ultra-low latency). |
| `--aq off\|spatial\|both` | `spatial` | Adaptive quantization mode (`off` recommended for `P1` 4K120). |
| `--multipass disabled\|quarter_res\|full_res` | `disabled` | NVENC multipass mode. |
| `--in-fmt abgr10\|argb10\|argb\|abgr\|p010` | `abgr10` | Input surface format. |
| `--in-bd <n>` | auto (`10`/`8`) | Input bit depth override. |
| `--out-bd <n>` | `0` (auto) | Output bit depth (`8` or `10`). |
| `--width <px>` | `3840` | Width for benchmark modes. |
| `--height <px>` | `2160` | Height for benchmark modes. |
| `--fps <n>` | `120` | Target frame rate for rate control and VBV sizing. |
| `--bitrate <mbps>` | `80` | Target bitrate in Mbps. |
| `--frames <n>` | `30` | Frame count for benchmark modes. |
| `--skip-frames <n>` | `0` | Initial frames skipped in `--listen` mode. |
| `--max-frames <n>` | `120` | Maximum frames encoded per session in `--listen` mode. |

### Example

```bash
./build/forge-nvenc \
  --listen /tmp/forge-present.sock \
  --reconnect \
  --stream-shm /forge-stream-ring \
  --codec av1 --preset 1 --aq off --out-bd 10 --fps 120 --bitrate 80
```

## Build and Test

```bash
blood check --offline
blood test --offline
blood build --opt 2 --offline
mv -f forge_nvenc build/forge-nvenc
ldd build/forge-nvenc
```
