#ifndef FORGE_STREAM_BRIDGE_H
#define FORGE_STREAM_BRIDGE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define FORGE_STREAM_MAGIC        0x31534746u /* "FGS1" little-endian */
#define FORGE_STREAM_VERSION      1u
#define FORGE_STREAM_HDR_SIZE     4096u
#define FORGE_STREAM_DEFAULT_RING (16u * 1024u * 1024u)
#define FORGE_STREAM_DEFAULT_NAME "/forge-stream-ring"

/* Codec identifiers */
#define FORGE_STREAM_CODEC_AV1    1u
#define FORGE_STREAM_CODEC_HEVC   2u
#define FORGE_STREAM_CODEC_H264   3u

/* Frame packet flags */
#define FORGE_STREAM_FLAG_IDR     (1u << 0)
#define FORGE_STREAM_FLAG_WRAP    (1u << 1)
#define FORGE_STREAM_FLAG_HDR     (1u << 2)

/* Return codes */
#define FORGE_STREAM_OK           0
#define FORGE_STREAM_ERR_INVALID  (-1)
#define FORGE_STREAM_ERR_FULL     (-2) /* ring full (slow consumer) or out_buf too small */
#define FORGE_STREAM_ERR_TOO_BIG  (-3)

/* Opaque handle allocated by forge_stream_create / forge_stream_open */
typedef struct ForgeStreamHandle ForgeStreamHandle;

/* Per-frame metadata returned by forge_stream_read_frame (40 bytes) */
typedef struct ForgeStreamFrameMeta {
    uint64_t seq;
    uint32_t payload_len;
    uint32_t flags;
    uint64_t present_ns;
    uint64_t encode_done_ns;
    uint64_t pts_us;
} ForgeStreamFrameMeta;

/* Snapshot of ring header telemetry returned by forge_stream_stats (112 bytes) */
typedef struct ForgeStreamStats {
    uint32_t codec;
    uint32_t bit_depth;
    uint32_t hdr_active;
    uint32_t width;
    uint32_t height;
    uint32_t fps;
    uint32_t active_game_pid;
    uint32_t force_idr_req;
    uint64_t ring_capacity;
    uint64_t write_pos;
    uint64_t read_pos;
    uint64_t seq;
    uint64_t last_idr_seq;
    uint64_t producer_alive_ns;
    uint64_t consumer_alive_ns;
    uint64_t frames_written;
    uint64_t frames_dropped_slow;
    uint64_t frames_read;
} ForgeStreamStats;

/* Lifecycle */
ForgeStreamHandle *forge_stream_create(
    const char *name,
    uint64_t ring_bytes,
    uint32_t codec,
    uint32_t bit_depth,
    uint32_t hdr_active,
    uint32_t width,
    uint32_t height,
    uint32_t fps
);
ForgeStreamHandle *forge_stream_open(const char *name);
void forge_stream_close(ForgeStreamHandle *h);
int32_t forge_stream_unlink(const char *name);

/* Producer (forge-nvenc) */
int32_t forge_stream_write_frame(
    ForgeStreamHandle *h,
    const uint8_t *data,
    uint32_t len,
    uint32_t flags,
    uint64_t present_ns,
    uint64_t encode_done_ns,
    uint64_t pts_us
);
int32_t forge_stream_take_idr_request(ForgeStreamHandle *h);
int32_t forge_stream_set_format(
    ForgeStreamHandle *h,
    uint32_t codec,
    uint32_t bit_depth,
    uint32_t hdr_active,
    uint32_t width,
    uint32_t height,
    uint32_t fps
);
int32_t forge_stream_set_game_pid(ForgeStreamHandle *h, uint32_t pid);

/* Consumer (forge-sunshine-blood) */
int32_t forge_stream_read_frame(
    ForgeStreamHandle *h,
    uint8_t *out_buf,
    uint32_t out_cap,
    ForgeStreamFrameMeta *out_meta
);
int32_t forge_stream_request_idr(ForgeStreamHandle *h);
int32_t forge_stream_is_alive(const ForgeStreamHandle *h, uint64_t max_age_ns);
int32_t forge_stream_stats(const ForgeStreamHandle *h, ForgeStreamStats *out_stats);
int32_t forge_stream_poll_fd(const ForgeStreamHandle *h);

#ifdef __cplusplus
}
#endif

#endif /* FORGE_STREAM_BRIDGE_H */
