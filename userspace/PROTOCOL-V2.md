# Forge Present Protocol v2: Low-Copy Mailbox Atomic 1-Slot Mailbox

Wire specification shared byte-for-byte between producer (`vk-forge-present`) and consumer (`forge-nvenc`).
All multi-byte integers are **little-endian**. All structs use natural `@repr(C)` alignment with zero implicit padding.

## 1. Transport

- **Socket path**: `/tmp/forge-present.sock` (override via `FORGE_PRESENT_SOCK`).
  - Placed in `/tmp` so Steam `pressure-vessel` containers share the exact socket path.
- **Socket type**: `AF_UNIX`, `SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC`.
- **Steady-state IPC**: zero socket traffic per frame. Frames move via shared `memfd` atomics + `eventfd` wakeup.
- **Disconnect detection**: producer polls `ipc_fd` (`POLLHUP | POLLERR`) periodically (never blocking) and tears down capture cleanly without affecting the game.

## 2. Init Message (sent once per swapchain creation)

Producer connects to `/tmp/forge-present.sock`, allocates `N` linear exportable Vulkan images + `N` binary exportable semaphores (`N = 3`), creates the `4096`-byte `memfd` mailbox and non-blocking `eventfd`, initializes the mailbox page, and sends **one** `sendmsg()` packet:

- **Payload**: 64-byte `ForgeInitHeaderV2` (`@repr(C)`).
- **Ancillary data**: `SOL_SOCKET` / `SCM_RIGHTS` carrying `2 + 2*N` FDs (`8` FDs for `N = 3`):

```
fds[0]           = memfd_fd       (4096-byte shared mailbox, RW)
fds[1]           = eventfd_fd     (EFD_NONBLOCK | EFD_CLOEXEC wakeup fd)
fds[2 .. 2+N-1]  = image_fd[0..N-1]  (VK_EXTERNAL_MEMORY_HANDLE_OPAQUE_FD_BIT)
fds[2+N .. 2+2N-1] = sem_fd[0..N-1]  (VK_EXTERNAL_SEMAPHORE_HANDLE_OPAQUE_FD_BIT)
```

For `N = 3`: `[memfd_fd, eventfd_fd, img0, img1, img2, sem0, sem1, sem2]`.

### `ForgeInitHeaderV2` (64 bytes, LE)

| Offset | Size | Type  | Field         | Description |
|-------:|-----:|-------|---------------|-------------|
| `0`    | 4    | `u32` | `magic`       | `0x32504746` (`"FGP2"` bytes: `46 47 50 32`) |
| `4`    | 4    | `u32` | `version`     | `2` |
| `8`    | 4    | `u32` | `width`       | Image width in pixels |
| `12`   | 4    | `u32` | `height`      | Image height in pixels |
| `16`   | 4    | `u32` | `vk_format`   | Raw `VkFormat` (e.g. `44` = `B8G8R8A8_UNORM`, `64` = `A2B10G10R10_UNORM_PACK32`) |
| `20`   | 4    | `u32` | `row_pitch`   | `VkSubresourceLayout.rowPitch` in bytes |
| `24`   | 8    | `u64` | `alloc_size`  | Dedicated `VkDeviceMemory` allocation size in bytes |
| `32`   | 4    | `u32` | `slot_count`  | `N` (default `3`, max `4`) |
| `36`   | 4    | `u32` | `target_fps`  | Producer `FORGE_PRESENT_MAX_FPS` (`0` = uncapped mailbox) |
| `40`   | 4    | `u32` | `hdr_flags`   | Bitmask (see below) |
| `44`   | 4    | `u32` | `color_space` | Raw `VkColorSpaceKHR` |
| `48`   | 8    | `u64` | `mem_offset`  | `VkSubresourceLayout.offset` in bytes |
| `56`   | 4    | `u32` | `dedicated`   | `1` if `VK_MEMORY_DEDICATED_ALLOCATE_INFO` was used |
| `60`   | 4    | `u32` | `reserved`    | `0` |

### `hdr_flags` bits

| Bit | Mask   | Name               | Meaning |
|----:|--------|--------------------|---------|
| `0` | `0x01` | `FORGE_HDR_ACTIVE` | Swapchain uses an HDR colorspace |
| `1` | `0x02` | `FORGE_HDR_PQ`     | `VK_COLOR_SPACE_HDR10_ST2084_EXT` (`1000104008`) |
| `2` | `0x04` | `FORGE_HDR_HLG`    | `VK_COLOR_SPACE_HDR10_HLG_EXT` (`1000104009`) |
| `3` | `0x08` | `FORGE_HDR_LINEAR` | `VK_COLOR_SPACE_EXTENDED_SRGB_LINEAR_EXT` (`1000104002`) |

### Ready Handshake

After importing all `image_fd[]` / `sem_fd[]` handles and `mmap(MAP_SHARED)`-ing `memfd_fd`, consumer sends **1 byte `0x52` (`'R'`)** over the control socket. Producer waits with `poll()` (3000 ms timeout) before publishing frames. If the handshake times out or receives any other byte, producer tears down capture cleanly and leaves the game running.

Producer closes its local duplicates of `image_fd[]` and `sem_fd[]` immediately after `sendmsg()`, keeping `ipc_fd`, `memfd_fd` (mapped), and `eventfd_fd`.

## 3. Shared Mailbox Page (`memfd`, 4096 bytes)

Mapped `PROT_READ | PROT_WRITE, MAP_SHARED` on both sides. All accesses use atomic operations (`acquire` / `release` / `acq_rel`).

`FORGE_MAILBOX_SLOT_INVALID = 0xFFFFFFFF` (`u32`).

| Offset | Size | Type  | Field                | Writer   | Semantics |
|-------:|-----:|-------|----------------------|----------|-----------|
| `0`    | 4    | `u32` | `version`            | Producer | Constant `2` (initialized before `sendmsg`) |
| `4`    | 4    | `u32` | `flags`              | Producer | Bit `0` (`0x1`): `shutdown`; Bit `1` (`0x2`): `hdr_active` |
| `8`    | 4    | `u32` | `encoding_slot`      | Consumer | Slot `0..N-1` currently locked by consumer/NVENC, or `0xFFFFFFFF` when idle |
| `12`   | 4    | `u32` | `pending_slot`       | Producer / Consumer | Newest unconsumed slot `0..N-1`, or `0xFFFFFFFF` if none |
| `16`   | 8    | `u64` | `pending_seq`        | Producer | Monotonic frame sequence counter (starts at `1`) |
| `24`   | 8    | `u64` | `pending_present_ns` | Producer | `CLOCK_MONOTONIC` ns when producer entered `vkQueuePresentKHR` |
| `32`   | 8    | `u64` | `frames_published`   | Producer | Total frames published into mailbox |
| `40`   | 8    | `u64` | `frames_overwritten` | Producer | Times producer replaced an unconsumed `pending_slot` (proves zero FIFO backlog) |
| `48`   | 8    | `u64` | `frames_skipped_pace`| Producer | Frames skipped by `FORGE_PRESENT_MAX_FPS` / `target_fps_dyn` |
| `56`   | 8    | `u64` | `frames_skipped_busy`| Producer | Frames skipped because all eligible slots had busy GPU fences |
| `64`   | 4    | `u32` | `force_idr_req`      | Consumer | Atomic counter incremented on packet loss or new client (producer never writes) |
| `68`   | 4    | `u32` | `target_fps_dyn`     | Consumer | Dynamic target FPS override (`0` = use producer env default) |
| `72`   | 8    | `u64` | `consumer_alive_ns`  | Consumer | Consumer `CLOCK_MONOTONIC` heartbeat timestamp |
| `80`   | 4016 | `u8[]`| `reserved`           | Producer | Zero-filled |

Cache-line note: offsets `0..63` occupy cache line 0 (slot handoff + producer counters); consumer-written control fields (`force_idr_req`, `target_fps_dyn`, `consumer_alive_ns`) sit on cache line 1 (`64..127`) to avoid false sharing with per-frame producer stat updates.

## 4. Lock-Free Slot Ownership Protocol (Zero Tearing, Zero FIFO)

With `N = 3`, at most one slot is held by `encoding_slot` and at most one by `pending_slot`, guaranteeing at least one slot is always eligible for the producer.

### Producer (`vkQueuePresentKHR`)

1. **Fast exit**: if `FORGE_PRESENT_CAPTURE != 1`, return immediately after a single cached `u32` check.
2. **Pacing**: read `dyn = atomic_load_acquire(target_fps_dyn)`; `fps = (dyn > 0) ? dyn : env_target_fps`. If `fps > 0` and inside the `1e9 / fps` window (phase-accumulated), `fetch_add_release(frames_skipped_pace, 1)` and present untouched (zero GPU copy).
3. **Busy-guard slot pick** (strict order: `pending_slot` first, then `encoding_slot`):
   - `prev_pending = atomic_load_acquire(pending_slot)`
   - `enc = atomic_load_acquire(encoding_slot)`
   - Starting from `(last_slot + 1) % N`, choose the first `cand` where:
     - `cand != prev_pending`
     - `cand != enc`
     - `vkWaitForFences(fence[cand], timeout = 0) == VK_SUCCESS`
   - If none eligible: `fetch_add_release(frames_skipped_busy, 1)` and present untouched.
4. **GPU copy + present**: reset fence & CB, copy swapchain image -> `exp_img[cand]` (with layout barriers), submit signaling `exp_sem[cand]`, `pres_sem[cand]`, and `fence[cand]`. Forward `vkQueuePresentKHR` waiting only on `pres_sem[cand]`.
5. **Publish** (release order):
   - `atomic_store_release(pending_present_ns, present_ns)`
   - `atomic_store_release(pending_seq, seq)`
   - `old = atomic_exchange_acq_rel(pending_slot, cand)`
   - If `old != 0xFFFFFFFF`: `atomic_fetch_add_release(frames_overwritten, 1)`
   - `atomic_fetch_add_release(frames_published, 1)`
   - Write `u64(1)` to `eventfd_fd` (`EFD_NONBLOCK`, ignore `EAGAIN`).

### Consumer (`forge-nvenc`)

1. Wait on `eventfd_fd` (e.g. `poll`/`epoll`) and drain the `u64` counter.
2. Claim loop:
   - `s = atomic_load_acquire(pending_slot)`
   - If `s == 0xFFFFFFFF`: check `flags & 1` (`shutdown`); otherwise go back to step 1.
   - `atomic_store_release(encoding_slot, s)` (claims `s` before clearing `pending_slot`)
   - `seq = atomic_load_acquire(pending_seq)`
   - `present_ns = atomic_load_acquire(pending_present_ns)`
   - Try `CAS_acq_rel(pending_slot, expected = s, desired = 0xFFFFFFFF)`:
     - If **failed**: producer replaced `s` with a newer slot while claiming. Store `atomic_store_release(encoding_slot, 0xFFFFFFFF)` and loop to claim the newest slot immediately.
     - If **succeeded**: consumer exclusively owns VRAM slot `s` until step 4.
3. Wait on CUDA external semaphore `sem[s]`, copy/convert `img[s]` -> NVENC input, encode (checking `force_idr_req` delta), synchronize GPU read completion on slot `s`.
4. Release: `atomic_store_release(encoding_slot, 0xFFFFFFFF)`.
5. Periodically update `consumer_alive_ns` and loop back to step 1/2 (checking if a newer `pending_slot` already arrived while encoding).

## 5. Shutdown

On `vkDestroySwapchainKHR` or detected socket hangup:

1. Producer calls `atomic_fetch_or_release(flags, 1)` (sets `shutdown` bit).
2. Producer writes `u64(1)` to `eventfd_fd` to wake a blocked consumer immediately.
3. Producer unmaps `memfd` (`munmap(4096)`) and closes `eventfd_fd`, `memfd_fd`, and `ipc_fd`.
4. Consumer checks `flags & 1` on wakeup and exits cleanly after releasing any held slot.

## 6. Environment Variables (Producer)

| Variable                | Default                  | Effect |
|-------------------------|--------------------------|--------|
| `FORGE_PRESENT_CAPTURE` | `0`                      | `1` enables capture; anything else hits single cached `u32` fast path |
| `FORGE_PRESENT_SOCK`    | `/tmp/forge-present.sock`| Control socket path |
| `FORGE_PRESENT_MIN_W`   | `0`                      | Skip swapchains with `width < min_w` |
| `FORGE_PRESENT_MAX_FPS` | `0`                      | Producer frame pacing cap (`0` = uncapped mailbox) |
| `FORGE_PRESENT_DEBUG`   | `0`                      | `1` logs stage/rc diagnostics to stderr |
| `DISABLE_FORGE_PRESENT` | `0`                      | `1` disables the Vulkan layer via loader manifest (`disable_environment`) |
