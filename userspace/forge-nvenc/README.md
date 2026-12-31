# forge-nvenc

Direct Blackwell NVENC 10-bit HDR encoder in pure Blood (`0.0.26`) with zero link-time GPU dependencies (`ldd` reports `libc.so.6` only). Loads `libcuda.so.1`, `libnvidia-encode.so.1`, and optionally `libforge_stream_bridge.so` dynamically via `dlopen` / `dlsym`.

Wire specification: [`../PROTOCOL-V2.md`](../PROTOCOL-V2.md).

## Architecture

- **Protocol v2 mailbox consumer (`zerocopy.blood`, `ipc_recv.c`):** Accepts connections on `/tmp/forge-present.sock` (`AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS`), imports `OPAQUE_FD` linear VRAM images and binary semaphores (`cuImportExternalMemory`, `cuImportExternalSemaphore`), maps the `4096`-byte `memfd` mailbox (`MAP_SHARED`), responds with `0x52`, and blocks on `eventfd`. Also supports legacy Protocol v1 fallback.
- **Zero-copy encode path (`session.blood`, `nvenc_abi.blood`, `config.blood`):** Registers imported VRAM buffers directly with NVENC (`nvEncRegisterResource`), waits asynchronously on the producer binary semaphore (`cuWaitExternalSemaphoresAsync`), and encodes without host copies or NvFBC.
- **Output sinks:** Writes raw IVF (AV1) or Annex-B (HEVC) via `--out`, and/or publishes encoded packets directly into a `forge-stream` SPSC shared-memory ring via `--stream-shm`.
- **Dynamic reconnect (`--reconnect`):** Stays resident across swapchain recreations and game restarts, clearing and re-importing FDs cleanly for each new client.

## Measured Results (`P1`, `aq=off`, RTX 5090 / GB202)

From the project benchmark table (driver `620.70.10`, `3840x2160` 10-bit HDR, `n=3` medians):

| Run | Format | Profile | Encode p50 / p99 | Throughput / Latency |
| --- | --- | --- | --- | --- |
| `--zerocopy-bench` | 4K `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `1.580 ms` / `1.613 ms` | synthetic VRAM loop |
| `--zerocopy-bench` | 4K `ABGR10 -> yuv420p10le` | HEVC Main 10, `P1`, `aq=off` | `1.589 ms` / `1.589 ms` | synthetic VRAM loop |
| Live `vkcube --present_mode 2` | `500x500` `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `0.241 ms` / `0.272 ms` | `240 Hz` lock (`p2b_p50=8.621 ms`) |
| Live game (3,000 frames) | 4K `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `2.264 ms` / `3.038 ms` | `157.76 FPS` (+3.0% vs NvFBC) |

Disabling spatial AQ on `P1` drops 4K 10-bit HDR encode time from `2.72 ms` to `1.580 ms` (AV1) / `1.589 ms` (HEVC).

## CLI Flags

| Flag | Default | Description |
| --- | --- | --- |
| `--probe` | (mode) | Probe CUDA and NVENC capabilities dynamically. |
| `--bench` | (mode) | Run host-buffer encode benchmark. |
| `--zerocopy-bench` | (mode) | Run VRAM-resident zero-copy encode benchmark. |
| `--listen <sock>` | `/tmp/forge-present.sock` | Listen for `vk-forge-present` Protocol v2/v1 connections. |
| `--reconnect` | `false` | Accept subsequent game/swapchain sessions after disconnect. |
| `--stream-shm <name>` | `""` | Publish encoded bitstream packets into a `forge-stream` shm ring (e.g. `/forge-stream-ring`). |
| `--out <path>` | `""` | Write encoded IVF (AV1) or Annex-B (HEVC) bitstream to disk. |
| `--json <path>` | `""` | Write benchmark/run telemetry JSON. |
| `--codec av1\|hevc` | `av1` | Target encoder codec. |
| `--preset <n>` | `1` | NVENC preset number (`1` = `P1` ultra-low latency). |
| `--aq off\|spatial\|both` | `spatial` | Adaptive quantization mode (`off` recommended for `P1` 4K120/240). |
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
