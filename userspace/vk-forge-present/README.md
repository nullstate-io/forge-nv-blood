# vk-forge-present

Zero-allocation Vulkan implicit layer implementing **Protocol v2**: a zero-copy atomic 1-slot mailbox (`memfd` + `eventfd`) for feeding linear VRAM swapchain frames directly to `forge-nvenc` with minimal present latency overhead.

Wire specification: [`../PROTOCOL-V2.md`](../PROTOCOL-V2.md).

## Architecture

- **Pure Blood core** (`layer.blood`, `export_bridge.blood`, `swapchain_table.blood`, `latency_ring.blood`): Vulkan dispatch chaining, swapchain tracking, external memory/semaphore `OPAQUE_FD` export, layout barriers, GPU copy command submission, pacing, busy-guard slot selection, and present latency percentiles.
- **Minimal C anchor** (`state_anchor.c`): process-global mutex/slab, cached environment flags, `AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS` init sender, `memfd_create`/`mmap`/`eventfd`, and C11 `__atomic_*` primitives.
- **Zero external dependencies**: links strictly against `libc.so.6` (no `libcuda`, `libvulkan`, or `libwayland`).
- **Disabled fast path**: when `FORGE_PRESENT_CAPTURE` is not `1`, `vkQueuePresentKHR` returns after a single cached `u32` check with zero locks and zero heap allocations.

### Protocol v2 Frame Flow

1. On swapchain creation, the layer connects to `/tmp/forge-present.sock`, allocates `N=3` linear exportable `OPAQUE_FD` images and binary semaphores, creates a `4096`-byte `memfd` mailbox and non-blocking `eventfd`, and sends one 64-byte `ForgeInitHeaderV2` (`"FGP2"`, version `2`) with 8 FDs `[memfd, eventfd, img0..2, sem0..2]`.
2. The consumer imports the FDs, maps the mailbox (`MAP_SHARED`), and replies with 1 byte `0x52` (`'R'`).
3. On each eligible `vkQueuePresentKHR`, the producer reads `pending_slot` then `encoding_slot`, picks a disjoint slot whose GPU fence is signaled, copies the swapchain image, publishes the slot atomically into `pending_slot` (incrementing `frames_overwritten` if replacing an unconsumed frame), and writes `u64(1)` to `eventfd`.
4. With `N=3`, at least one slot is always free of both `encoding_slot` and `pending_slot`, guaranteeing zero tearing and zero FIFO backlog.
5. On swapchain teardown or socket hangup, the producer sets mailbox `flags` bit 0 (`shutdown`), signals `eventfd`, unmaps the mailbox, and closes FDs cleanly without disturbing the application.

## Layer Manifest

Install `build/libVkLayer_forge_present.so` and `VkLayer_forge_present.json` together (for example, in a directory passed via `VK_ADD_LAYER_PATH`, or in `~/.local/share/vulkan/implicit_layer.d/` with `library_path` updated to the `.so` path).

`VkLayer_forge_present.json` declares:

- `enable_environment`: `{"FORGE_PRESENT_CAPTURE": "1"}`
- `disable_environment`: `{"DISABLE_FORGE_PRESENT": "1"}`
- `library_path`: `"./libVkLayer_forge_present.so"`

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `FORGE_PRESENT_CAPTURE` | `0` | Set to `1` to enable zero-copy capture; anything else uses the single-check fast path. |
| `FORGE_PRESENT_MAX_FPS` | `0` | Producer capture pacing cap (`0` = uncapped mailbox). Consumer may override via mailbox `target_fps_dyn`. |
| `FORGE_PRESENT_MIN_W` | `0` | Skip capture for swapchains narrower than this width in pixels. |
| `FORGE_PRESENT_SOCK` | `/tmp/forge-present.sock` | Control socket path (shared across Steam `pressure-vessel`). |
| `FORGE_PRESENT_DEBUG` | `0` | Set to `1` to print stage/rc diagnostics to stderr. |
| `DISABLE_FORGE_PRESENT` | `0` | Set to `1` to disable the layer at Vulkan loader level. |

## Build and Verify

```bash
blood check --offline
blood test --offline
blood build --emit cdylib --opt 2 --offline
mv -f libvk_forge_present.so build/libVkLayer_forge_present.so
ldd build/libVkLayer_forge_present.so
python3 test_v2_mailbox_stress.py
```

The built library exports 11 layer symbols: `vkNegotiateLoaderLayerInterfaceVersion`, `vkGetInstanceProcAddr`, `vkGetDeviceProcAddr`, `vkCreateInstance`, `vkDestroyInstance`, `vkCreateDevice`, `vkDestroyDevice`, `vkCreateSwapchainKHR`, `vkDestroySwapchainKHR`, `vkQueuePresentKHR`, and `forge_present_get_stats`.
