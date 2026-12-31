#!/usr/bin/env python3
"""Lightweight local consumer/drainer for libforge_stream_bridge.so (FGS1 shm ring).

Exercises the vk-forge-present -> forge-nvenc -> forge-stream path during a
local Forge soak without requiring a remote streaming client.
"""
import argparse
import collections
import ctypes
import json
import mmap
import os
import select
import signal
import struct
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SO = os.path.join(REPO_ROOT, "userspace", "forge-stream", "build", "libforge_stream_bridge.so")

FGS_MAGIC = 0x31534746  # "FGS1" little-endian
FGS_VERSION = 1
FGS_FLAG_IDR = 1 << 0
FGS_FLAG_HDR = 1 << 2
FGS_OK = 0
FGS_ERR_FULL = -2
FGS_MAX_BUF = 16 * 1024 * 1024
CODEC_NAMES = {1: "AV1", 2: "HEVC", 3: "H264"}


class ForgeStreamFrameMeta(ctypes.Structure):
    _fields_ = [
        ("seq", ctypes.c_uint64),
        ("payload_len", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("present_ns", ctypes.c_uint64),
        ("encode_done_ns", ctypes.c_uint64),
        ("pts_us", ctypes.c_uint64),
    ]


class ForgeStreamStats(ctypes.Structure):
    _fields_ = [
        ("codec", ctypes.c_uint32),
        ("bit_depth", ctypes.c_uint32),
        ("hdr_active", ctypes.c_uint32),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("fps", ctypes.c_uint32),
        ("active_game_pid", ctypes.c_uint32),
        ("force_idr_req", ctypes.c_uint32),
        ("ring_capacity", ctypes.c_uint64),
        ("write_pos", ctypes.c_uint64),
        ("read_pos", ctypes.c_uint64),
        ("seq", ctypes.c_uint64),
        ("last_idr_seq", ctypes.c_uint64),
        ("producer_alive_ns", ctypes.c_uint64),
        ("consumer_alive_ns", ctypes.c_uint64),
        ("frames_written", ctypes.c_uint64),
        ("frames_dropped_slow", ctypes.c_uint64),
        ("frames_read", ctypes.c_uint64),
    ]


def load_lib(so_path):
    lib = ctypes.CDLL(so_path)
    lib.forge_stream_open.argtypes = [ctypes.c_char_p]
    lib.forge_stream_open.restype = ctypes.c_void_p
    lib.forge_stream_close.argtypes = [ctypes.c_void_p]
    lib.forge_stream_close.restype = None
    lib.forge_stream_read_frame.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ForgeStreamFrameMeta),
    ]
    lib.forge_stream_read_frame.restype = ctypes.c_int32
    lib.forge_stream_stats.argtypes = [ctypes.c_void_p, ctypes.POINTER(ForgeStreamStats)]
    lib.forge_stream_stats.restype = ctypes.c_int32
    lib.forge_stream_poll_fd.argtypes = [ctypes.c_void_p]
    lib.forge_stream_poll_fd.restype = ctypes.c_int32
    return lib


def check_shm_header(shm_name):
    norm = shm_name if shm_name.startswith("/") else "/" + shm_name
    path = "/dev/shm" + norm
    if not os.path.exists(path):
        return False, None, None
    try:
        with open(path, "rb") as f:
            with mmap.mmap(f.fileno(), 16, access=mmap.ACCESS_READ) as mm:
                magic, version = struct.unpack_from("<II", mm, 0)
                return (magic == FGS_MAGIC and version == FGS_VERSION), magic, version
    except OSError:
        return False, None, None


def payload_is_nonzero(buf, n):
    if n <= 0:
        return False
    # Fast path: real encoded bitstreams are non-zero in the first 64 bytes.
    head_n = min(n, 64)
    head = ctypes.string_at(buf, head_n)
    if any(head):
        return True
    if n <= head_n:
        return False
    return any(ctypes.string_at(ctypes.addressof(buf) + head_n, n - head_n))


def percentile(samples, p):
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = min(len(s) - 1, int((len(s) - 1) * p))
    return round(s[idx], 2)


def write_stats_atomic(path, payload):
    if not path:
        return
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description="Drain an FGS1 forge-stream shm ring and record stats.")
    ap.add_argument("--shm", default="/forge-stream-ring", help="POSIX shm ring name (default: /forge-stream-ring)")
    ap.add_argument("--so", default=DEFAULT_SO, help="Path to libforge_stream_bridge.so")
    ap.add_argument("--duration-s", type=float, default=0.0, help="Run duration in seconds (0 = until signal/stop-file)")
    ap.add_argument("--stats-json", default="", help="Write JSON stats atomically every 5s and on exit")
    ap.add_argument("--stop-file", default="", help="Exit cleanly if this file exists")
    ap.add_argument("--report-interval-s", type=float, default=5.0, help="Stats flush interval (default: 5.0)")
    args = ap.parse_args()

    assert ctypes.sizeof(ForgeStreamFrameMeta) == 40
    assert ctypes.sizeof(ForgeStreamStats) == 112

    stop_flag = {"stop": False, "reason": ""}

    def on_signal(signum, _frame):
        stop_flag["stop"] = True
        stop_flag["reason"] = f"signal:{signum}"

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    lib = load_lib(args.so)
    shm_bytes_name = args.shm.encode("utf-8")

    t_start = time.monotonic()
    t_end = (t_start + args.duration_s) if args.duration_s > 0 else None
    t_next_report = t_start + args.report_interval_s

    handle = None
    poll_fd = -1
    buf_cap = 4 * 1024 * 1024
    buf = ctypes.create_string_buffer(buf_cap)
    meta = ForgeStreamFrameMeta()
    ring_st = ForgeStreamStats()

    magic_ok = False
    magic_val = None
    version_val = None
    frames_drained = 0
    bytes_drained = 0
    idr_frames = 0
    hdr_frames = 0
    seq_first = None
    seq_last = None
    seq_gaps = 0
    seq_non_monotonic = 0
    zero_payload_frames = 0
    read_errors = 0
    lat_us_samples = collections.deque(maxlen=10000)

    def build_snapshot(now, final=False):
        elapsed = max(now - t_start, 1e-6)
        ring_dict = None
        if handle:
            if lib.forge_stream_stats(handle, ctypes.byref(ring_st)) == FGS_OK:
                ring_dict = {
                    "codec": CODEC_NAMES.get(ring_st.codec, str(ring_st.codec)),
                    "bit_depth": ring_st.bit_depth,
                    "hdr_active": bool(ring_st.hdr_active),
                    "width": ring_st.width,
                    "height": ring_st.height,
                    "fps": ring_st.fps,
                    "active_game_pid": ring_st.active_game_pid,
                    "ring_capacity": ring_st.ring_capacity,
                    "frames_written": ring_st.frames_written,
                    "frames_dropped_slow": ring_st.frames_dropped_slow,
                    "frames_read": ring_st.frames_read,
                    "seq": ring_st.seq,
                    "last_idr_seq": ring_st.last_idr_seq,
                }
        errors = seq_non_monotonic + zero_payload_frames + read_errors
        ok = (not magic_ok and frames_drained == 0 and not final) or (
            (magic_ok or frames_drained == 0) and errors == 0
        )
        return {
            "ts_unix": round(time.time(), 3),
            "shm": args.shm,
            "connected": handle is not None,
            "elapsed_s": round(elapsed, 3),
            "magic_ok": magic_ok,
            "magic_hex": f"0x{magic_val:08x}" if magic_val is not None else None,
            "version": version_val,
            "frames_drained": frames_drained,
            "bytes_drained": bytes_drained,
            "fps_avg": round(frames_drained / elapsed, 2),
            "mbps_avg": round((bytes_drained * 8.0) / (elapsed * 1e6), 3),
            "idr_frames": idr_frames,
            "hdr_frames": hdr_frames,
            "seq_first": seq_first,
            "seq_last": seq_last,
            "seq_gaps": seq_gaps,
            "seq_non_monotonic": seq_non_monotonic,
            "zero_payload_frames": zero_payload_frames,
            "read_errors": read_errors,
            "e2e_lat_us_p50": percentile(lat_us_samples, 0.50),
            "e2e_lat_us_p95": percentile(lat_us_samples, 0.95),
            "e2e_lat_us_p99": percentile(lat_us_samples, 0.99),
            "stop_reason": stop_flag["reason"] if final else "",
            "ok": bool(ok),
            "ring": ring_dict,
        }

    def flush(now, final=False):
        snap = build_snapshot(now, final=final)
        write_stats_atomic(args.stats_json, snap)
        print(json.dumps(snap, separators=(",", ":")), flush=True)
        return snap

    try:
        while not stop_flag["stop"]:
            now = time.monotonic()
            if args.stop_file and os.path.exists(args.stop_file):
                stop_flag["stop"] = True
                stop_flag["reason"] = "stop-file"
                break
            if t_end is not None and now >= t_end:
                stop_flag["stop"] = True
                stop_flag["reason"] = "duration"
                break

            if handle is None:
                m_ok, m_val, v_val = check_shm_header(args.shm)
                if m_val is not None:
                    magic_ok = m_ok
                    magic_val = m_val
                    version_val = v_val
                if m_ok:
                    h = lib.forge_stream_open(shm_bytes_name)
                    if h:
                        handle = h
                        poll_fd = lib.forge_stream_poll_fd(handle)
                if handle is None:
                    if now >= t_next_report:
                        flush(now)
                        t_next_report = now + args.report_interval_s
                    time.sleep(0.25)
                    continue

            drained_any = False
            while not stop_flag["stop"]:
                rc = lib.forge_stream_read_frame(handle, buf, buf_cap, ctypes.byref(meta))
                if rc > 0:
                    drained_any = True
                    n = int(rc)
                    frames_drained += 1
                    bytes_drained += n
                    if meta.flags & FGS_FLAG_IDR:
                        idr_frames += 1
                    if meta.flags & FGS_FLAG_HDR:
                        hdr_frames += 1
                    cur_seq = int(meta.seq)
                    if seq_first is None:
                        seq_first = cur_seq
                    elif cur_seq <= seq_last:
                        seq_non_monotonic += 1
                    elif cur_seq > seq_last + 1:
                        seq_gaps += cur_seq - seq_last - 1
                    seq_last = cur_seq
                    if not payload_is_nonzero(buf, n):
                        zero_payload_frames += 1
                    if meta.payload_len != n:
                        read_errors += 1
                    if meta.present_ns > 0 and meta.encode_done_ns >= meta.present_ns:
                        lat_us_samples.append((meta.encode_done_ns - meta.present_ns) / 1000.0)
                    # Check timers periodically even under continuous 240 fps firehose.
                    if frames_drained % 32 == 0:
                        now = time.monotonic()
                        if args.stop_file and os.path.exists(args.stop_file):
                            stop_flag["stop"] = True
                            stop_flag["reason"] = "stop-file"
                            break
                        if t_end is not None and now >= t_end:
                            stop_flag["stop"] = True
                            stop_flag["reason"] = "duration"
                            break
                        if now >= t_next_report:
                            flush(now)
                            t_next_report = now + args.report_interval_s
                elif rc == FGS_ERR_FULL and buf_cap < FGS_MAX_BUF:
                    buf_cap = min(FGS_MAX_BUF, buf_cap * 2)
                    buf = ctypes.create_string_buffer(buf_cap)
                elif rc == 0:
                    # Ring empty right now.
                    break
                else:
                    read_errors += 1
                    break

            now = time.monotonic()
            if now >= t_next_report:
                flush(now)
                t_next_report = now + args.report_interval_s

            if not drained_any and not stop_flag["stop"]:
                timeout_s = 0.25
                if t_end is not None:
                    timeout_s = max(0.01, min(timeout_s, t_end - now))
                if poll_fd >= 0:
                    try:
                        select.select([poll_fd], [], [], timeout_s)
                    except InterruptedError:
                        pass
                else:
                    time.sleep(timeout_s)

        final = flush(time.monotonic(), final=True)
        return 0 if final["ok"] else 1
    finally:
        if handle is not None:
            lib.forge_stream_close(handle)


if __name__ == "__main__":
    sys.exit(main())
