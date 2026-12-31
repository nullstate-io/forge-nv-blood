# forge-sunshine-blood

Custom Sunshine `v2026.914.233613` (`63d35f702ee9e362e43263742981836ec0710384`) build installed to `/usr/local/bin/forge-sunshine-blood` with native Blackwell `sm_120` CUDA 13.1. Stock `/usr/bin/sunshine`, `~/.config/sunshine/` pairings/credentials, and the live `forge-sunshine.service` unit remain untouched until you activate the drop-in.

## Patches in `forge-blood-hdr10.patch`

1. **P010LE CUDA conversion (`src/platform/linux/cuda.h`, `cuda.cu`, `cuda.cpp`)**
   - Adds `RGBA_to_P010` kernel (`<< 6` MSB-aligned 10-bit values using Sunshine `unorm_output` BT.709/BT.2020 color matrix) and `sws_t::convert_p010`.
   - Allows `AV_PIX_FMT_P010LE` in `cuda_t::set_frame`, `cuda_t::apply_colorspace`, `cuda_ram_t::convert`, and `cuda_vram_t::convert` so both HEVC Main10 and AV1 Main10 pass X11 and NvFBC CUDA probes.
   - Note: `AV_PIX_FMT_YUV444P16LE` (HEVC Main10 Rext10_444) is intentionally not implemented because 4:2:0 Main10 is the target path for AV1 and HEVC HDR10 streaming; one benign probe error line still appears for Rext10_444.

2. **Optional `forge-stream` zero-copy bridge (`src/forge_stream_hook.hpp`, `src/video.cpp`)**
   - Loads `libforge_stream_bridge.so` at runtime via `dlopen` (no hard link dependency if missing).
   - Hooks `encode_run` and `encode_run_sync`: when `forge_stream_is_alive()` reports a live producer whose codec, resolution, and 10-bit depth match the Moonlight client config, encoded frames are injected directly as `packet_raw_generic`, IDR/ref-invalidation events call `forge_stream_request_idr()`, and the loop falls back automatically to desktop P010 capture if the producer stops or mismatches.

3. **Scoped `CAP_SYS_NICE` for `setpriority` (`src/platform/linux/misc.cpp`)**
   - `drop_elevated_privileges(true)` clears `CAP_SYS_ADMIN` completely and clears `CAP_SYS_NICE` from `CAP_EFFECTIVE` while keeping it permitted-only.
   - An RAII guard inside `adjust_thread_priority()` raises `CAP_SYS_NICE` solely around `setpriority()` for nice `-10`/`-15`, logging `EPERM`/`EACCES` at `debug` if run without that capability.

## Environment Variables

- `FORGE_STREAM_BRIDGE_SO`: path to `libforge_stream_bridge.so` (default: `/home/ian/work/blood/forge-nv-blood/userspace/forge-stream/build/libforge_stream_bridge.so`).
- `FORGE_STREAM_RING_NAME`: POSIX shm ring name (default: `/forge-stream-ring`).
- `FORGE_STREAM_DISABLE`: set to `1` to disable zero-copy bypass and force desktop capture.

## Rebuild

```bash
./userspace/sunshine-patch/build-sunshine-blood.sh
```

Requires `g++-14`, CUDA 13.1 (`nvcc`, `cudart-dev`, `driver-dev`, `cccl`, `crt` only, no driver packages), and standard Ubuntu 24.04 X11/Wayland/PipeWire/DRM/VA/Opus/cap `-dev` packages. Reuses `/usr/share/sunshine` assets.

## Activate / Roll Back

Activate (switches `forge-sunshine.service` to `/usr/local/bin/forge-sunshine-blood`):

```bash
sudo cp tune/forge-sunshine-blood.conf /etc/systemd/system/forge-sunshine.service.d/20-forge-sunshine-blood.conf
sudo systemctl daemon-reload
sudo systemctl restart forge-sunshine.service
journalctl -u forge-sunshine -n 80 --no-pager | grep -E "Main10|setpriority|forge-stream"
```

Roll back to stock `/usr/bin/sunshine`:

```bash
sudo rm -f /etc/systemd/system/forge-sunshine.service.d/20-forge-sunshine-blood.conf
sudo systemctl daemon-reload
sudo systemctl restart forge-sunshine.service
```
