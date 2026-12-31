# `kernel/drm-cli`

Pure-Blood userspace CLI for inspecting `nvidia-drm` Forge ioctl telemetry and validating zero-copy scanout DMA-BUF exports, emitting machine-readable JSON.

## Usage

```bash
drm-cli [DEVICE_PATH] [--no-export]
```

- `DEVICE_PATH`: DRM render/card node (defaults to `DEFAULT_DEV_PATH` in `main.blood`).
- `--no-export`: query flip stats only (`ioctl_flip_stats`) without calling `ioctl_scanout_export`.

## Files

- `main.blood`: read-only device open (`open`), `ioctl` wrappers (`ioctl_flip_stats`, `ioctl_scanout_export`), `lseek`/`fstat` verification, FourCC decoder, errno names, and JSON formatter.
- `drm_cli_tests.blood`: unit tests for argument parsing, formatting, and helpers.
- `package.blood`: Blood package manifest (`0.0.26`).

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
```
