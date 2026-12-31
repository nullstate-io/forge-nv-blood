# `kernel/drm-cli`

Pure-Blood userspace CLI for inspecting `nvidia-drm` Forge flip-stats ioctl telemetry (`DRM_IOCTL_NVIDIA_FORGE_FLIP_STATS`, `0x31`), emitting machine-readable JSON. The scanout DMA-BUF export ioctl (`0x30`) was removed from the public driver (audit H-1), so the `export` section always reports `skipped: true, removed: true`.

## Usage

```bash
drm-cli [DEVICE_PATH] [--no-export]
```

- `DEVICE_PATH`: DRM render/card node (defaults to `DEFAULT_DEV_PATH` in `main.blood`).
- `--no-export`: accepted for compatibility with older scripts; has no effect (export ioctl is removed).

## Files

- `main.blood`: read-only device open (`open`), `ioctl` wrapper (`ioctl_flip_stats`), FourCC decoder, errno names, and JSON formatter.
- `drm_cli_tests.blood`: unit tests for argument parsing, formatting, and helpers.
- `package.blood`: Blood package manifest (builds on Blood `0.0.28`).

## Build & Verify

```bash
blood check --offline
blood lint
blood test --offline
```
