# vk-forge-present

Vulkan implicit layer in pure Blood (`0.0.28`, `19/19` unit tests pass, `libc.so.6` only, `test_v2_mailbox_stress.py` PASS) implementing **Protocol v2**: an atomic 1-slot mailbox (`memfd` + `eventfd`) that copies swapchain frames on the GPU (`vkCmdCopyImage`) into three exportable linear VRAM images (`OPAQUE_FD` imported into CUDA, not DMA-BUF) for `forge-nvenc`, with no copies through host system RAM and none at the encoder.

Wire specification: [`../PROTOCOL-V2.md`](../PROTOCOL-V2.md).

## Architecture

- **Pure Blood core (`layer.blood`, `export_bridge.blood`, `swapchain_table.blood`, `latency_ring.blood`):** Vulkan dispatch chaining, swapchain tracking, external memory/semaphore `OPAQUE_FD` export, layout barriers, single GPU-side `vkCmdCopyImage` submission, pacing, busy-guard slot selection, and present latency percentiles.
- **Minimal C anchor (`state_anchor.c`):** process-global mutex/slab, cached environment flags, `AF_UNIX SOCK_SEQPACKET` + `SCM_RIGHTS` init sender, `memfd_create`/`mmap`/`eventfd`, and C11 `__atomic_*` primitives.
- **Zero external dependencies:** links strictly against `libc.so.6` (no `libcuda`, `libvulkan`, or `libwayland`).
- **Disabled fast path:** when `FORGE_PRESENT_CAPTURE` is not `1`, `vkQueuePresentKHR` returns after a single cached `u32` check with zero locks and zero heap allocations.

### Protocol v2 Frame Flow

1. On swapchain creation, the layer connects to `/tmp/forge-present.sock`, allocates `N=3` linear exportable `OPAQUE_FD` images and binary semaphores, creates a `4096`-byte `memfd` mailbox and non-blocking `eventfd`, and sends one 64-byte `ForgeInitHeaderV2` (`"FGP2"`, version `2`) with 8 FDs `[memfd, eventfd, img0..2, sem0..2]`.
2. The consumer imports the FDs, maps the mailbox (`MAP_SHARED`), and replies with 1 byte `0x52` (`'R'`).
3. On each eligible `vkQueuePresentKHR`, the producer checks `pending_slot` first. Under the **Option B strict 1:1 semaphore invariant (`export_bridge.blood`)**, an unconsumed `pending_slot` is treated as busy (`frames_skipped_busy`) rather than overwritten. When `pending_slot` is empty, the producer picks a slot disjoint from `encoding_slot` whose GPU fence is signaled, runs one `vkCmdCopyImage` from the swapchain image into that slot, publishes the slot atomically into `pending_slot`, and writes `u64(1)` to `eventfd`. This enforces a strict 1:1 Vulkan-signal to CUDA-wait invariant with max depth `<= 1` and `0` overwrites.
4. Live `/proc/<nvp>/fd/5` mailbox dumps and `perf` profiling proved that overwriting an unconsumed `OPAQUE_FD` binary semaphore (`ovr: 1`) deadlocked `cuStreamSynchronize` inside `libcuda.so` (even after testing a separate zero-CB drain submit, which timed out with `rc=124`). Option B eliminates that deadlock completely. Verified with `vkcube --width 1280 --height 720 --c 600` at `FORGE_PRESENT_MAX_FPS=0` (`rc=0`, `200` frames, `0` overwrites, `102` busy skips, `0.525 ms` avg encode) and `SIGKILL` reconnect (`c1: 279`, `c2: 132`, `0` overwrites).
5. On swapchain teardown or socket hangup, the producer sets mailbox `flags` bit 0 (`shutdown`), signals `eventfd`, unmaps the mailbox, and closes FDs.

### Dedicated Copy Engine Offload (`FORGE_PRESENT_ASYNC_TRANSFER`)

`vk-forge-present` supports optional non-graphics queue injection (`queueFamily 1` dedicated Copy Engine, with `queueFamily 2` async compute fallback), `CONCURRENT` swapchain image sharing with automatic `EXCLUSIVE` retry fallback, and transfer-safe zero-access barriers (`stage=12 rc=1`, `stage=13 rc=1` verified live on RTX 5090).

`FORGE_PRESENT_ASYNC_TRANSFER` **defaults to `0`** (`=1` opt-in). In live Cyberpunk 2077 4K capture A/B runs on Layer A+B (CCD0 game, CCD1 capture, live AV1 `P1`, `aq=off`, `out_bd=10` SDR BT.709), CE offload trimmed `p2b_p50` by `0.255 ms` (`9.947 ms` vs `10.202 ms`) and `e2e_p50` by `0.273 ms` (`10.167 ms` vs `10.440 ms`), but ran `3.0 FPS` slower (`174.02` vs `176.99 FPS`) and hit `3/8` non-launch stalls (`1%` GPU before benchmark).

## Known Limitations (Audit 1: M-8, M-9, M-10)

- **Binary-semaphore reuse on overwritten slots (M-8, resolved):** Resolved by the Option B strict 1:1 invariant in `export_bridge.blood` (unconsumed `pending_slot` skips via `frames_skipped_busy`, giving max depth `<= 1` and `0` overwrites). Swapchain teardown still waits `100 ms` per fence before destroying resources; timeline semaphores and `vkDeviceWaitIdle` on teardown remain optional cleanup items.
- **Fixed dispatch table limits (M-9):** Instance and device tables hold 8 entries each and present wait semaphores clamp at 8 when `FORGE_PRESENT_CAPTURE=1`.
- **Producer-side peer check (M-10):** `state_anchor.c` connects to `/tmp/forge-present.sock` without `SO_PEERCRED` verification (the `forge-nvenc` consumer side does enforce `0600` + `SO_PEERCRED`). On a multi-user host, another local user who binds `/tmp/forge-present.sock` first could receive exported frame FDs.

## Layer Manifest

Install `build/libVkLayer_forge_present.so` and `VkLayer_forge_present.json` together. On Forge, the inert-by-default implicit layer manifest is installed at `~/.local/share/vulkan/implicit_layer.d/VkLayer_forge_present.json` (with `enable_environment: {"FORGE_PRESENT_CAPTURE": "1"}` and `PRESSURE_VESSEL_FILESYSTEMS_RO`) so Steam/Proton games inside `srt-bwrap` discover `VK_LAYER_FORGE_present` cleanly without activating capture unless explicitly enabled.

`VkLayer_forge_present.json` declares:

- `enable_environment`: `{"FORGE_PRESENT_CAPTURE": "1"}`
- `disable_environment`: `{"DISABLE_FORGE_PRESENT": "1"}`
- `library_path`: `"./libVkLayer_forge_present.so"`

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `FORGE_PRESENT_CAPTURE` | `0` | Set to `1` to enable capture; anything else uses the single-check fast path. |
| `FORGE_PRESENT_ASYNC_TRANSFER` | `0` | Set to `1` to opt into dedicated Copy Engine (`queueFamily 1`, family `2` fallback) transfer offload. Defaults to `0` due to `-3.0 FPS` and `3/8` launch stalls in live CP2077 A/B testing. |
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

Verified on Blood `0.0.28`: `19/19` unit tests pass, `ldd` reports `libc.so.6` only, and `test_v2_mailbox_stress.py` passes. The built library exports 11 layer symbols: `vkNegotiateLoaderLayerInterfaceVersion`, `vkGetInstanceProcAddr`, `vkGetDeviceProcAddr`, `vkCreateInstance`, `vkDestroyInstance`, `vkCreateDevice`, `vkDestroyDevice`, `vkCreateSwapchainKHR`, `vkDestroySwapchainKHR`, `vkQueuePresentKHR`, and `forge_present_get_stats`.
