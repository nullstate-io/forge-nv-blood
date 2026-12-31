#!/usr/bin/env python3
"""Stress test for libforge_stream_bridge.so (FGS1 lock-free SPSC shm ring)."""
import ctypes
import mmap
import os
import select
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SO_PATH = os.path.join(HERE, "build", "libforge_stream_bridge.so")

FGS_CODEC_AV1 = 1
FGS_CODEC_HEVC = 2
FGS_FLAG_IDR = 1 << 0
FGS_FLAG_HDR = 1 << 2
FGS_OK = 0
FGS_ERR_FULL = -2
FGS_OFF_PRODUCER_ALIVE_NS = 88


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


def load_lib():
    lib = ctypes.CDLL(SO_PATH)
    lib.forge_stream_create.argtypes = [
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
    ]
    lib.forge_stream_create.restype = ctypes.c_void_p
    lib.forge_stream_open.argtypes = [ctypes.c_char_p]
    lib.forge_stream_open.restype = ctypes.c_void_p
    lib.forge_stream_close.argtypes = [ctypes.c_void_p]
    lib.forge_stream_close.restype = None
    lib.forge_stream_unlink.argtypes = [ctypes.c_char_p]
    lib.forge_stream_unlink.restype = ctypes.c_int32
    lib.forge_stream_write_frame.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64,
    ]
    lib.forge_stream_write_frame.restype = ctypes.c_int32
    lib.forge_stream_read_frame.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(ForgeStreamFrameMeta),
    ]
    lib.forge_stream_read_frame.restype = ctypes.c_int32
    lib.forge_stream_request_idr.argtypes = [ctypes.c_void_p]
    lib.forge_stream_request_idr.restype = ctypes.c_int32
    lib.forge_stream_take_idr_request.argtypes = [ctypes.c_void_p]
    lib.forge_stream_take_idr_request.restype = ctypes.c_int32
    lib.forge_stream_is_alive.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.forge_stream_is_alive.restype = ctypes.c_int32
    lib.forge_stream_stats.argtypes = [ctypes.c_void_p, ctypes.POINTER(ForgeStreamStats)]
    lib.forge_stream_stats.restype = ctypes.c_int32
    lib.forge_stream_poll_fd.argtypes = [ctypes.c_void_p]
    lib.forge_stream_poll_fd.restype = ctypes.c_int32
    return lib


def pct(samples, p):
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = min(len(s) - 1, int((len(s) - 1) * p))
    return s[idx]


def main():
    assert ctypes.sizeof(ForgeStreamFrameMeta) == 40, ctypes.sizeof(ForgeStreamFrameMeta)
    assert ctypes.sizeof(ForgeStreamStats) == 112, ctypes.sizeof(ForgeStreamStats)

    lib = load_lib()
    shm_name = f"/forge-stream-stress-{os.getpid()}".encode()
    shm_path = b"/dev/shm" + shm_name
    wake_path = shm_path + b".wake"
    lib.forge_stream_unlink(shm_name)

    prod = None
    cons = None
    try:
        # Phase 1: 10,000 frames across small 4096-byte ring (forces hundreds of wraps,
        # variable non-8-byte-aligned payload sizes, and dynamic request_idr/take_idr_request).
        prod = lib.forge_stream_create(shm_name, 4096, FGS_CODEC_AV1, 10, 1, 3840, 2160, 240)
        assert prod, "forge_stream_create failed"
        cons = lib.forge_stream_open(shm_name)
        assert cons, "forge_stream_open failed"
        poll_fd = lib.forge_stream_poll_fd(cons)
        assert poll_fd >= 0, "invalid poll_fd"

        total_frames = 10000
        out_buf = ctypes.create_string_buffer(2048)
        meta = ForgeStreamFrameMeta()
        idr_requests = 0
        idr_taken = 0
        expected_last_idr = 0
        wr_ns = []
        rd_ns = []
        t_start = time.monotonic_ns()

        for i in range(total_frames):
            seq = i + 1
            if i % 97 == 0:
                assert lib.forge_stream_request_idr(cons) == FGS_OK
                idr_requests += 1
            want_idr = lib.forge_stream_take_idr_request(prod)
            assert lib.forge_stream_take_idr_request(prod) == 0, "take_idr_request must clear"
            if want_idr:
                idr_taken += 1
            # Variable sizes 17..777 bytes (exercises odd alignments and tail wrap < 40B)
            plen = 17 + ((i * 73) % 761)
            tag = (i & 0xFF)
            payload = bytes([tag, (i >> 8) & 0xFF]) + bytes([tag]) * (plen - 2)
            flags = FGS_FLAG_HDR | (FGS_FLAG_IDR if (want_idr or i == 0) else 0)
            if flags & FGS_FLAG_IDR:
                expected_last_idr = seq
            p_ns = 1_000_000 + i
            e_ns = 2_000_000 + i
            pts = 3_000_000 + i

            tw0 = time.monotonic_ns()
            rc = lib.forge_stream_write_frame(prod, payload, plen, flags, p_ns, e_ns, pts)
            tw1 = time.monotonic_ns()
            assert rc == FGS_OK, f"write failed at {i}: {rc}"

            tr0 = time.monotonic_ns()
            n = lib.forge_stream_read_frame(cons, out_buf, len(out_buf), ctypes.byref(meta))
            tr1 = time.monotonic_ns()
            assert n == plen, f"len mismatch at {i}: {n} != {plen}"
            assert meta.seq == seq, f"seq mismatch: {meta.seq} != {seq}"
            assert meta.payload_len == plen
            assert meta.flags == flags
            assert meta.present_ns == p_ns
            assert meta.encode_done_ns == e_ns
            assert meta.pts_us == pts
            got = out_buf.raw[:plen]
            assert got == payload, f"payload corruption at frame {i}"

            if i % 10 == 0:
                wr_ns.append(tw1 - tw0)
                rd_ns.append(tr1 - tr0)

        elapsed_ms = (time.monotonic_ns() - t_start) / 1e6
        assert idr_taken == idr_requests, f"idr mismatch: {idr_taken} != {idr_requests}"

        st = ForgeStreamStats()
        assert lib.forge_stream_stats(cons, ctypes.byref(st)) == FGS_OK
        assert st.frames_written == total_frames
        assert st.frames_read == total_frames
        assert st.frames_dropped_slow == 0
        assert st.last_idr_seq == expected_last_idr

        # Phase 2: Slow-consumer drop stress (fill 4096B ring with 1000B payloads -> 1040B pkts).
        big = b"\x5A" * 1000
        accepted = 0
        dropped = 0
        for _ in range(25):
            rc = lib.forge_stream_write_frame(prod, big, len(big), FGS_FLAG_HDR, 10, 20, 30)
            if rc == FGS_OK:
                accepted += 1
            elif rc == FGS_ERR_FULL:
                dropped += 1
            else:
                raise AssertionError(f"unexpected rc={rc}")
        assert accepted > 0 and dropped > 0, (accepted, dropped)
        assert lib.forge_stream_stats(prod, ctypes.byref(st)) == FGS_OK
        assert st.frames_dropped_slow == dropped
        drained = 0
        while lib.forge_stream_read_frame(cons, out_buf, len(out_buf), ctypes.byref(meta)) > 0:
            assert out_buf.raw[0] == 0x5A and out_buf.raw[999] == 0x5A
            drained += 1
        assert drained == accepted, (drained, accepted)

        # Phase 3: Concurrent 2-thread SPSC (2000 frames over poll() wakeup).
        conc_frames = 2000
        conc_errs = []
        conc_drops = [0]

        def writer():
            try:
                for k in range(conc_frames):
                    sz = 128 + ((k * 37) % 512)
                    buf = bytes([(k & 0xFF)]) * sz
                    while True:
                        r = lib.forge_stream_write_frame(prod, buf, sz, FGS_FLAG_HDR, k, k + 1, k + 2)
                        if r == FGS_OK:
                            break
                        if r == FGS_ERR_FULL:
                            conc_drops[0] += 1
                            time.sleep(0.00005)
                        else:
                            raise AssertionError(f"conc write err {r}")
            except Exception as e:
                conc_errs.append(e)

        def reader():
            try:
                got_cnt = 0
                p = select.poll()
                p.register(poll_fd, select.POLLIN)
                while got_cnt < conc_frames:
                    r = lib.forge_stream_read_frame(cons, out_buf, len(out_buf), ctypes.byref(meta))
                    if r > 0:
                        exp_b = got_cnt & 0xFF
                        exp_sz = 128 + ((got_cnt * 37) % 512)
                        assert r == exp_sz, f"conc len {r} != {exp_sz} at {got_cnt}"
                        assert out_buf.raw[0] == exp_b and out_buf.raw[r - 1] == exp_b
                        got_cnt += 1
                    elif r == 0:
                        p.poll(50)
                    else:
                        raise AssertionError(f"conc read err {r}")
            except Exception as e:
                conc_errs.append(e)

        tw = threading.Thread(target=writer)
        tr = threading.Thread(target=reader)
        tr.start()
        tw.start()
        tw.join(timeout=15)
        tr.join(timeout=15)
        assert not tw.is_alive() and not tr.is_alive(), "concurrent SPSC deadlock/timeout"
        assert not conc_errs, f"concurrent errors: {conc_errs}"

        # Phase 4: Stale-producer detection via direct mmap of producer_alive_ns (offset 88).
        assert lib.forge_stream_is_alive(cons, 2_000_000_000) == 1
        with open(shm_path, "r+b") as f:
            mm = mmap.mmap(f.fileno(), 4096, access=mmap.ACCESS_WRITE)
            cur = int.from_bytes(mm[FGS_OFF_PRODUCER_ALIVE_NS:FGS_OFF_PRODUCER_ALIVE_NS + 8], "little")
            stale = max(1, cur - 5_000_000_000)
            mm[FGS_OFF_PRODUCER_ALIVE_NS:FGS_OFF_PRODUCER_ALIVE_NS + 8] = stale.to_bytes(8, "little")
            mm.flush()
            assert lib.forge_stream_is_alive(cons, 2_000_000_000) == 0, "stale heartbeat reported alive"
            mm[FGS_OFF_PRODUCER_ALIVE_NS:FGS_OFF_PRODUCER_ALIVE_NS + 8] = (0).to_bytes(8, "little")
            mm.flush()
            assert lib.forge_stream_is_alive(cons, 2_000_000_000) == 0, "zero heartbeat reported alive"
            mm.close()

        print(
            f"RING_STRESS_OK frames={total_frames} elapsed_ms={elapsed_ms:.1f} "
            f"fps={total_frames / (elapsed_ms / 1000.0):.0f} "
            f"wr_p50_us={pct(wr_ns, 0.50)/1000:.2f} wr_p99_us={pct(wr_ns, 0.99)/1000:.2f} "
            f"rd_p50_us={pct(rd_ns, 0.50)/1000:.2f} rd_p99_us={pct(rd_ns, 0.99)/1000:.2f} "
            f"idr_req={idr_requests} idr_taken={idr_taken} "
            f"slow_accepted={accepted} slow_dropped={dropped} "
            f"conc_frames={conc_frames} conc_backpressure={conc_drops[0]} stale_ok=1"
        )
    finally:
        if cons:
            lib.forge_stream_close(cons)
        if prod:
            lib.forge_stream_close(prod)
        lib.forge_stream_unlink(shm_name)
        assert not os.path.exists(shm_path), f"leftover shm: {shm_path}"
        assert not os.path.exists(wake_path), f"leftover wake: {wake_path}"


if __name__ == "__main__":
    main()
