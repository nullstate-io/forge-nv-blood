# forge-nvenc

Direct Blackwell NVENC encoder in pure Blood (`0.0.28`, `13/13` unit tests pass) with zero link-time GPU dependencies (`ldd` reports `libc.so.6` only). Loads `libcuda.so.1`, `libnvidia-encode.so.1`, and optionally `libforge_stream_bridge.so` dynamically via `dlopen` / `dlsym`.

Wire specification: [`../PROTOCOL-V2.md`](../PROTOCOL-V2.md).

## Architecture

- **Protocol v2 mailbox consumer (`zerocopy.blood`, `ipc_recv.c`):** Accepts connections on `/tmp/forge-present.sock` (`AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS`, `0600` permissions + `SO_PEERCRED` UID check), imports `OPAQUE_FD` linear VRAM images and binary semaphores (`cuImportExternalMemory`, `cuImportExternalSemaphore`), maps the `4096`-byte `memfd` mailbox (`MAP_SHARED`), responds with `0x52`, and blocks on `eventfd`. Also supports legacy Protocol v1 fallback.
- **No-copy encoder path (`session.blood`, `nvenc_abi.blood`, `config.blood`):** Registers imported VRAM buffers directly with NVENC (`nvEncRegisterResource`), waits asynchronously on the producer binary semaphore (`cuWaitExternalSemaphoresAsync`), and encodes with zero copies at the encoder (`gpu_copy_enc_avg_ms=0`; the single GPU-side `vkCmdCopyImage` occurs in `vk-forge-present`).
- **Output sinks:** Writes raw IVF (AV1) or Annex-B (HEVC) via `--out`, and/or publishes encoded packets directly into a `forge-stream` SPSC shared-memory ring via `--stream-shm`.
- **Dynamic reconnect with `POLLHUP` detection (`--reconnect`, `zerocopy.blood`):** Stays resident across swapchain recreations and game restarts, clearing and re-importing FDs cleanly for each new client. Added `ipc_poll_fd(cfd, 0)` in the idle wait loop so `--reconnect` detects killed clients (`SIGTERM`/`SIGKILL`) immediately instead of blocking on `evfd` forever.

**10-bit SDR vs HDR10 colorimetry (`config.blood`, `zerocopy.blood`, `main.blood`):** Replaced the old `is_hdr = out_bd >= 10u32 || hdr_from_init` rule with `resolve_stream_hdr_mode` (`is_hdr = hdr_from_init && out_bd >= 10u32`) and `validate_zc_profile`, added `FMT_ARGB10` to `validate_hdr_profile`, and added `in_bd`, `out_bd`, `hdr_active`, `color_primaries`, `transfer`, and `matrix_coeffs` to `ZcResult` and `zc_json`. Verified live with `ffprobe`: SDR `--out-bd 10` now outputs `yuv420p10le`, `color_space=bt709`, `color_transfer=bt709`, `color_primaries=bt709`, `hdr_active: false` (never fake PQ/BT.2020). Earlier Stage 3/4 Moonlight benchmark sessions predated this fix. True 10-bit HDR10 PQ capture (`ABGR10`, `in_bd: 10`, `out_bd: 10`, `hdr_active: true`, `color_primaries: 9`, `transfer: 16`, `matrix_coeffs: 9`, `ffprobe` `bt2020nc` / `smpte2084` / `bt2020`) is verified live under Gamescope DRM-direct (`final-gamescope-hdr10/nvenc.json`).

## Measured Results (`P1`, `aq=off`, RTX 5090 / GB202)

| Run | Input / Output | Profile | Encode Timing | Notes |
| --- | --- | --- | --- | --- |
| `--zerocopy-bench` (synthetic 20-frame bench) | 4K `ABGR10 -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `1.580 ms` avg / `1.613 ms` p99 | Synthetic 20-frame VRAM loop (`stage3/nvenc-matrix.json`) |
| `--zerocopy-bench` (synthetic 20-frame bench) | 4K `ABGR10 -> yuv420p10le` | HEVC Main 10, `P1`, `aq=off` | `1.589 ms` avg / `1.589 ms` p99 | Synthetic 20-frame VRAM loop (`stage3/nvenc-matrix.json`) |
| Live `cp2077_ian` (`MAX_FPS=120`, Moonlight, Stage 4) | 4K 8-bit `ARGB -> yuv420p10le` (pre-tagging fix) | AV1 Main 10, `P1`, `aq=off` | `2.850 ms` avg / `3.081 ms` p99 | `9,148` encoded and written, `0` dropped in ring (`nvenc-4k120-av1-120cap.json`); `163.58 FPS` in-game (`n=3`) |
| 2-hour local soak (`skip_moonlight: true`) | 4K 8-bit `ARGB -> yuv420p10le` | AV1 Main 10, `P1`, `aq=off` | `1.797 ms` median / `4.477 ms` p99 | `592,815` frames drained locally over 126 loops (`stage4-soak/summary.json`) |
| Live `cp2077_ian` Opt #3 (`final-legacy-gfx-240`, Layer A+B) | 4K 8-bit `ARGB -> yuv420p10le` SDR BT.709 (`hdr_active=false`) | AV1 Main 10, `P1`, `aq=off` | `2.774 ms` avg (`p2b_p50 10.202 ms`, `e2e_p50 10.440 ms`) | `12,363` encoded, `46,232` drained, `0` dropped, `0` overwrites; `176.99 FPS` (`n=3`) |
| Live `cp2077_ian` Opt #4 HDR10 proof (`final-gamescope-hdr10`) | 4K 10-bit `ABGR10 -> yuv420p10le` HDR10 PQ/BT.2020 (`hdr_active=true`) | AV1 Main 10, `P1`, `aq=off` | `1.861 ms` avg (`p50 1.850 ms`, `p99 2.347 ms`; `p2b_p50 2.418 ms`) | Gamescope DRM-direct (`3840x2160@240Hz`); `480` frames, `0` overwrites, `0` busy skips, `gpu_copy_enc_avg_ms: 0.000` |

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

Verified on Blood `0.0.28`: `13/13` unit tests pass and `ldd` reports `libc.so.6` only.
