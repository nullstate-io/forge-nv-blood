# forge-stream

Lock-free single-producer / single-consumer (SPSC) shared-memory bitstream ring in pure Blood (`0.0.28`) with a small C shm/wakeup shim (`shm_glue.c`, validating shm names, `O_NOFOLLOW`, UID, and file type). Produces `libforge_stream_bridge.so`, linking strictly against `libc.so.6`.

Connects `forge-nvenc` (producer) to streaming servers such as `forge-sunshine-blood` (consumer) without socket serialization on encoded frames.

## Memory Layout (`"FGS1"`)

- **Header (`4096` bytes):** Magic `0x31534746` (`"FGS1"` LE), version `1`, codec (`1`=AV1, `2`=HEVC, `3`=H264), bit depth, HDR flag, geometry, FPS, active game PID, `force_idr_req`, ring capacity, `write_pos`, `read_pos`, `seq`, `last_idr_seq`, producer/consumer heartbeat timestamps, and packet counters (`frames_written`, `frames_dropped_slow`, `frames_read`).
- **Ring body (default `16 MiB`, `/forge-stream-ring`):** Contiguous 8-byte-aligned packets, each prefixed by a 40-byte header (`seq`, `payload_len`, `flags`, `present_ns`, `encode_done_ns`, `pts_us`).
- **Wakeup channel:** Optional pollable file descriptor returned by `forge_stream_poll_fd()` and signaled by the producer after releasing `write_pos`.

## Wrap, IDR, and Drop Semantics

- **Wraparound (`FORGE_STREAM_FLAG_WRAP = 1 << 1`):** If the remaining tail space is smaller than the aligned packet (`align8(40 + len)`), the producer writes a wrap sentinel header (when at least 40 bytes remain), advances `cur_write` to the start of the ring, and writes the full packet contiguously (never split across the ring boundary). The consumer advances `read_pos` past the tail when it sees `tail < 40` or `FORGE_STREAM_FLAG_WRAP`.
- **Slow-consumer drop (`FORGE_STREAM_ERR_FULL = -2`):** If `used + pad + pkt_sz > ring_capacity`, the producer increments `frames_dropped_slow`, refreshes `producer_alive_ns`, leaves `write_pos` unchanged, and returns `FORGE_STREAM_ERR_FULL` instead of blocking the encoder or overwriting unread data.
- **On-demand IDR:** The consumer calls `forge_stream_request_idr()` on client join or packet loss; the producer polls and clears the request with `forge_stream_take_idr_request()`. Every packet flagged `FORGE_STREAM_FLAG_IDR` updates `last_idr_seq` in the header.
- **Ordering:** Packet metadata and payload are copied before `write_pos` is updated atomically, ensuring the consumer only observes complete frames.

## Exported C ABI (`forge_stream_bridge.h`, 13 functions)

### Lifecycle (4)
- `ForgeStreamHandle *forge_stream_create(const char *name, uint64_t ring_bytes, uint32_t codec, uint32_t bit_depth, uint32_t hdr_active, uint32_t width, uint32_t height, uint32_t fps)`
- `ForgeStreamHandle *forge_stream_open(const char *name)`
- `void forge_stream_close(ForgeStreamHandle *h)`
- `int32_t forge_stream_unlink(const char *name)`

### Producer (4)
- `int32_t forge_stream_write_frame(ForgeStreamHandle *h, const uint8_t *data, uint32_t len, uint32_t flags, uint64_t present_ns, uint64_t encode_done_ns, uint64_t pts_us)`
- `int32_t forge_stream_take_idr_request(ForgeStreamHandle *h)`
- `int32_t forge_stream_set_format(ForgeStreamHandle *h, uint32_t codec, uint32_t bit_depth, uint32_t hdr_active, uint32_t width, uint32_t height, uint32_t fps)`
- `int32_t forge_stream_set_game_pid(ForgeStreamHandle *h, uint32_t pid)`

### Consumer (5)
- `int32_t forge_stream_read_frame(ForgeStreamHandle *h, uint8_t *out_buf, uint32_t out_cap, ForgeStreamFrameMeta *out_meta)`
- `int32_t forge_stream_request_idr(ForgeStreamHandle *h)`
- `int32_t forge_stream_is_alive(const ForgeStreamHandle *h, uint64_t max_age_ns)`
- `int32_t forge_stream_stats(const ForgeStreamHandle *h, ForgeStreamStats *out_stats)`
- `int32_t forge_stream_poll_fd(const ForgeStreamHandle *h)`

### Return Codes and Flags
- Return codes: `FORGE_STREAM_OK` (`0`), `FORGE_STREAM_ERR_INVALID` (`-1`), `FORGE_STREAM_ERR_FULL` (`-2`, ring full or output buffer too small), `FORGE_STREAM_ERR_TOO_BIG` (`-3`).
- Flags: `FORGE_STREAM_FLAG_IDR` (`1 << 0`), `FORGE_STREAM_FLAG_WRAP` (`1 << 1`), `FORGE_STREAM_FLAG_HDR` (`1 << 2`).

## Build and Test

```bash
blood check --offline
blood test --offline
blood build --emit cdylib --opt 2 --offline
mv -f libforge_stream_bridge.so build/libforge_stream_bridge.so
ldd build/libforge_stream_bridge.so
```
