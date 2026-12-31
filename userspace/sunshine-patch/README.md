# forge-sunshine-blood

Custom Sunshine `v2026.914.233613` (`63d35f702ee9e362e43263742981836ec0710384`) build installed to `/usr/local/bin/forge-sunshine-blood` with Blackwell `sm_120` CUDA 13.1 support. Stock `/usr/bin/sunshine`, `~/.config/sunshine/` pairings/credentials, and the live `forge-sunshine.service` unit remain untouched until you activate the drop-in.

## Patches in `forge-blood-hdr10.patch`

1. **P010LE CUDA conversion (`src/platform/linux/cuda.h`, `cuda.cu`, `cuda.cpp`):**
   - Adds `RGBA_to_P010` kernel (`<< 6` MSB-aligned 10-bit values using Sunshine `unorm_output` BT.709/BT.2020 color matrix) and `sws_t::convert_p010`.
   - Allows `AV_PIX_FMT_P010LE` in `cuda_t::set_frame`, `cuda_t::apply_colorspace`, `cuda_ram_t::convert`, and `cuda_vram_t::convert` so both HEVC Main10 and AV1 Main10 pass X11 and NvFBC CUDA probes.
   - Note: on Xorg `:0`, desktop and game surfaces are 8-bit SDR (`RGBA` converted to 10-bit P010), not native HDR scanout. `AV_PIX_FMT_YUV444P16LE` (`Rext10_444`) is not implemented.

2. **Optional `forge-stream` ring bridge (`src/forge_stream_hook.hpp`, `src/video.cpp`):**
   - Loads `libforge_stream_bridge.so` at runtime via `dlopen` (no hard link dependency if missing).
   - Hooks `encode_run` and `encode_run_sync`: when `forge_stream_is_alive()` reports a live producer whose codec, resolution, and 10-bit depth match the Moonlight client config, encoded frames are injected directly as `packet_raw_generic` and IDR requests call `forge_stream_request_idr()`. Whenever the producer stops or mismatches (for example, a `500x500` surface during a 4K stream), Sunshine falls back automatically to desktop NvFBC + CUDA P010 capture.

3. **Scoped `CAP_SYS_NICE` for `setpriority` (`src/platform/linux/misc.cpp`):**
   - `drop_elevated_privileges(true)` clears `CAP_SYS_ADMIN` and removes `CAP_SYS_NICE` from `CAP_EFFECTIVE` while retaining it in `CAP_PERMITTED`.
   - An RAII guard inside `adjust_thread_priority()` raises `CAP_SYS_NICE` around `setpriority()` for nice `-10`/`-15`.

## Known Security Caveats (Audit 1, M-10)

- Keeping `CAP_SYS_NICE` in the permitted set for the lifetime of a network-facing server is broader than necessary if thread priority can be configured via systemd unit directives instead.
- `FORGE_STREAM_BRIDGE_SO` is currently read via `getenv()` before `dlopen()`; with file capabilities on the binary, `secure_getenv()` should be used so untrusted environment variables cannot control library loading.

## Environment Variables

- `FORGE_STREAM_BRIDGE_SO`: path to `libforge_stream_bridge.so` (set in your systemd drop-in to `<repo>/userspace/forge-stream/build/libforge_stream_bridge.so`).
- `FORGE_STREAM_RING_NAME`: POSIX shm ring name (default: `/forge-stream-ring`).
- `FORGE_STREAM_DISABLE`: set to `1` to disable ring injection and force desktop NvFBC capture.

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
