#!/usr/bin/env python3
"""Protocol v2 mailbox + SCM_RIGHTS + C-level atomic stress test (stdlib Python 3).

Verifies:
1. AF_UNIX SOCK_SEQPACKET init header (64 bytes, "FGP2", version 2) + 8 SCM_RIGHTS FDs
   + 0x52 ready handshake matching userspace/PROTOCOL-V2.md byte-for-byte.
2. Shared 4096-byte memfd mmap offsets (0..80), force_idr_req, target_fps_dyn,
   consumer_alive_ns, shutdown bit, and eventfd wakeup.
3. Real C-level atomic stress compiled directly against state_anchor.c at 240 Hz
   and 1000 Hz producer rates with a slower ~60 Hz consumer:
   - zero VRAM slot collisions / zero tearing
   - frames_overwritten > 0 (zero FIFO backlog)
   - exact accounting: consumed + overwritten + (pending != INVALID) == published
   - clean shutdown wakeup via flags bit 0 + eventfd
"""

import array
import mmap
import os
import select
import socket
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_ANCHOR_C = os.path.join(HERE, "state_anchor.c")

MAGIC_FGP2 = 0x32504746
PROTO_VER = 2
MAILBOX_BYTES = 4096
SLOT_INVALID = 0xFFFFFFFF
FLAG_SHUTDOWN = 1
FLAG_HDR_ACTIVE = 2

MB_OFF_VERSION = 0
MB_OFF_FLAGS = 4
MB_OFF_ENCODING_SLOT = 8
MB_OFF_PENDING_SLOT = 12
MB_OFF_PENDING_SEQ = 16
MB_OFF_PENDING_PRESENT_NS = 24
MB_OFF_FRAMES_PUBLISHED = 32
MB_OFF_FRAMES_OVERWRITTEN = 40
MB_OFF_FRAMES_SKIPPED_PACE = 48
MB_OFF_FRAMES_SKIPPED_BUSY = 56
MB_OFF_FORCE_IDR_REQ = 64
MB_OFF_TARGET_FPS_DYN = 68
MB_OFF_CONSUMER_ALIVE_NS = 72
MB_OFF_RESERVED = 80

INIT_FMT = "<IIIIIIQIIIIQII"
assert struct.calcsize(INIT_FMT) == 64

C_HARNESS = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

extern int32_t forge_present_memfd_create(uint64_t size);
extern uint64_t forge_present_mmap_rw(int32_t fd, uint64_t size);
extern void forge_present_munmap(uint64_t addr, uint64_t size);
extern int32_t forge_present_eventfd_create(void);
extern int32_t forge_present_eventfd_signal(int32_t fd);
extern uint64_t forge_present_clock_ns(void);
extern void forge_present_close_fd(int32_t fd);
extern uint32_t forge_present_atomic_load_u32_acq(uint64_t addr);
extern void forge_present_atomic_store_u32_rel(uint64_t addr, uint32_t val);
extern uint32_t forge_present_atomic_xchg_u32_acqrel(uint64_t addr, uint32_t val);
extern void forge_present_atomic_or_u32_rel(uint64_t addr, uint32_t mask);
extern uint64_t forge_present_atomic_load_u64_acq(uint64_t addr);
extern void forge_present_atomic_store_u64_rel(uint64_t addr, uint64_t val);
extern uint64_t forge_present_atomic_fetch_add_u64_rel(uint64_t addr, uint64_t delta);

#define MB_VERSION 0u
#define MB_FLAGS 4u
#define MB_ENC_SLOT 8u
#define MB_PEND_SLOT 12u
#define MB_PEND_SEQ 16u
#define MB_PEND_NS 24u
#define MB_PUBLISHED 32u
#define MB_OVERWRITTEN 40u
#define MB_SKIP_PACE 48u
#define MB_SKIP_BUSY 56u
#define MB_FORCE_IDR 64u
#define MB_FPS_DYN 68u
#define MB_ALIVE_NS 72u
#define SLOT_INVALID 0xFFFFFFFFu
#define FLAG_SHUTDOWN 1u
#define FLAG_HDR 2u
#define N_SLOTS 3u

struct ctx {
    uint64_t mb;
    int32_t efd;
    uint32_t prod_hz;
    uint32_t prod_frames;
    uint32_t cons_sleep_us;
    uint64_t slot_gen[N_SLOTS];
    uint64_t slot_cookie[N_SLOTS];
    uint64_t consumed;
    uint64_t tears;
    uint64_t collisions;
    uint64_t wakeups;
    uint32_t cons_saw_shutdown;
    uint32_t busy_skips_local;
};

static void sleep_ns(uint64_t ns) {
    struct timespec ts;
    ts.tv_sec = (time_t)(ns / 1000000000ull);
    ts.tv_nsec = (long)(ns % 1000000000ull);
    while (nanosleep(&ts, &ts) != 0 && errno == EINTR) {}
}

static void *consumer_fn(void *arg) {
    struct ctx *c = (struct ctx *)arg;
    struct pollfd pfd = { .fd = c->efd, .events = POLLIN, .revents = 0 };
    uint32_t idr_counter = 0;

    for (;;) {
        uint32_t s = forge_present_atomic_load_u32_acq(c->mb + MB_PEND_SLOT);
        if (s == SLOT_INVALID) {
            if (forge_present_atomic_load_u32_acq(c->mb + MB_FLAGS) & FLAG_SHUTDOWN) {
                c->cons_saw_shutdown = 1u;
                break;
            }
            int pr = poll(&pfd, 1, 200);
            if (pr > 0) {
                uint64_t cnt = 0;
                ssize_t r = read(c->efd, &cnt, sizeof(cnt));
                if (r == (ssize_t)sizeof(cnt)) c->wakeups++;
            }
            continue;
        }
        /* C2: claim slot before CAS-clearing pending_slot */
        forge_present_atomic_store_u32_rel(c->mb + MB_ENC_SLOT, s);
        uint32_t expected = s;
        uint32_t *pp = (uint32_t *)(uintptr_t)(c->mb + MB_PEND_SLOT);
        if (!__atomic_compare_exchange_n(pp, &expected, SLOT_INVALID, 0,
                                         __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
            /* Replaced with newer slot while claiming: release and retry immediately. */
            forge_present_atomic_store_u32_rel(c->mb + MB_ENC_SLOT, SLOT_INVALID);
            continue;
        }
        if (s >= N_SLOTS) {
            c->collisions++;
            forge_present_atomic_store_u32_rel(c->mb + MB_ENC_SLOT, SLOT_INVALID);
            continue;
        }
        /* Verify slot contents are untouched throughout simulated NVENC read. */
        uint64_t g0 = __atomic_load_n(&c->slot_gen[s], __ATOMIC_ACQUIRE);
        uint64_t k0 = __atomic_load_n(&c->slot_cookie[s], __ATOMIC_ACQUIRE);
        if (k0 != (g0 ^ 0xA5A55A5A12345678ull)) {
            c->tears++;
        }
        sleep_ns((uint64_t)c->cons_sleep_us * 1000ull);
        uint64_t g1 = __atomic_load_n(&c->slot_gen[s], __ATOMIC_ACQUIRE);
        uint64_t k1 = __atomic_load_n(&c->slot_cookie[s], __ATOMIC_ACQUIRE);
        if (g1 != g0 || k1 != k0) {
            c->collisions++;
        }
        c->consumed++;
        if ((c->consumed % 4u) == 0u) {
            idr_counter++;
            forge_present_atomic_store_u32_rel(c->mb + MB_FORCE_IDR, idr_counter);
        }
        forge_present_atomic_store_u64_rel(c->mb + MB_ALIVE_NS, forge_present_clock_ns());
        forge_present_atomic_store_u32_rel(c->mb + MB_ENC_SLOT, SLOT_INVALID);
    }
    return NULL;
}

static int run_case(uint32_t prod_hz, uint32_t prod_frames, uint32_t cons_sleep_us) {
    struct ctx c = {0};
    int32_t mfd = forge_present_memfd_create(4096u);
    int32_t efd = forge_present_eventfd_create();
    if (mfd < 0 || efd < 0) return 10;
    uint64_t mb = forge_present_mmap_rw(mfd, 4096u);
    if (!mb) return 11;

    c.mb = mb;
    c.efd = efd;
    c.prod_hz = prod_hz;
    c.prod_frames = prod_frames;
    c.cons_sleep_us = cons_sleep_us;

    forge_present_atomic_store_u32_rel(mb + MB_VERSION, 2u);
    forge_present_atomic_store_u32_rel(mb + MB_FLAGS, FLAG_HDR);
    forge_present_atomic_store_u32_rel(mb + MB_ENC_SLOT, SLOT_INVALID);
    forge_present_atomic_store_u32_rel(mb + MB_PEND_SLOT, SLOT_INVALID);

    pthread_t th;
    if (pthread_create(&th, NULL, consumer_fn, &c) != 0) return 12;

    uint64_t interval_ns = 1000000000ull / (uint64_t)prod_hz;
    uint32_t last_slot = N_SLOTS - 1u;
    uint64_t seq = 0;

    for (uint32_t i = 0; i < prod_frames; i++) {
        uint64_t now = forge_present_clock_ns();
        /* Strict producer read order: pending_slot BEFORE encoding_slot. */
        uint32_t prev_p = forge_present_atomic_load_u32_acq(mb + MB_PEND_SLOT);
        uint32_t enc = forge_present_atomic_load_u32_acq(mb + MB_ENC_SLOT);
        uint32_t start = (last_slot + 1u) % N_SLOTS;
        uint32_t chosen = SLOT_INVALID;
        for (uint32_t k = 0; k < N_SLOTS; k++) {
            uint32_t cand = (start + k) % N_SLOTS;
            if (cand != prev_p && cand != enc) {
                chosen = cand;
                break;
            }
        }
        if (chosen == SLOT_INVALID) {
            c.busy_skips_local++;
            forge_present_atomic_fetch_add_u64_rel(mb + MB_SKIP_BUSY, 1u);
            sleep_ns(interval_ns);
            continue;
        }
        seq++;
        __atomic_store_n(&c.slot_gen[chosen], seq, __ATOMIC_RELEASE);
        __atomic_store_n(&c.slot_cookie[chosen], seq ^ 0xA5A55A5A12345678ull, __ATOMIC_RELEASE);

        forge_present_atomic_store_u64_rel(mb + MB_PEND_NS, now);
        forge_present_atomic_store_u64_rel(mb + MB_PEND_SEQ, seq);
        uint32_t old = forge_present_atomic_xchg_u32_acqrel(mb + MB_PEND_SLOT, chosen);
        if (old != SLOT_INVALID) {
            forge_present_atomic_fetch_add_u64_rel(mb + MB_OVERWRITTEN, 1u);
        }
        forge_present_atomic_fetch_add_u64_rel(mb + MB_PUBLISHED, 1u);
        last_slot = chosen;
        (void)forge_present_eventfd_signal(efd);
        sleep_ns(interval_ns);
    }

    /* Signal shutdown and wake consumer. */
    forge_present_atomic_or_u32_rel(mb + MB_FLAGS, FLAG_SHUTDOWN);
    (void)forge_present_eventfd_signal(efd);
    pthread_join(th, NULL);

    uint64_t pub = forge_present_atomic_load_u64_acq(mb + MB_PUBLISHED);
    uint64_t ov = forge_present_atomic_load_u64_acq(mb + MB_OVERWRITTEN);
    uint32_t pend = forge_present_atomic_load_u32_acq(mb + MB_PEND_SLOT);
    uint32_t flags = forge_present_atomic_load_u32_acq(mb + MB_FLAGS);
    uint32_t idr = forge_present_atomic_load_u32_acq(mb + MB_FORCE_IDR);
    uint64_t alive = forge_present_atomic_load_u64_acq(mb + MB_ALIVE_NS);
    uint64_t pending_left = (pend != SLOT_INVALID) ? 1ull : 0ull;

    printf("case %uHz: published=%llu consumed=%llu overwritten=%llu pending_left=%llu "
           "tears=%llu collisions=%llu busy_skips=%u wakeups=%llu idr=%u flags=0x%x alive=%s\n",
           prod_hz, (unsigned long long)pub, (unsigned long long)c.consumed,
           (unsigned long long)ov, (unsigned long long)pending_left,
           (unsigned long long)c.tears, (unsigned long long)c.collisions,
           c.busy_skips_local, (unsigned long long)c.wakeups, idr, flags,
           alive > 0 ? "ok" : "zero");

    int fail = 0;
    if (c.tears != 0 || c.collisions != 0) fail = 1;
    if (c.busy_skips_local != 0) fail = 2; /* N=3 must always yield a free slot */
    if (pub != prod_frames) fail = 3;
    if (ov == 0) fail = 4; /* producer > consumer must overwrite unconsumed slot */
    if (c.consumed + ov + pending_left != pub) fail = 5;
    if (!c.cons_saw_shutdown || (flags & (FLAG_SHUTDOWN | FLAG_HDR)) != (FLAG_SHUTDOWN | FLAG_HDR)) fail = 6;
    if (idr == 0 || alive == 0) fail = 7;

    forge_present_munmap(mb, 4096u);
    forge_present_close_fd(efd);
    forge_present_close_fd(mfd);
    return fail;
}

int main(void) {
    int rc1 = run_case(240u, 120u, 12000u);
    if (rc1 != 0) { fprintf(stderr, "FAIL 240Hz rc=%d\n", rc1); return rc1; }
    int rc2 = run_case(1000u, 300u, 8000u);
    if (rc2 != 0) { fprintf(stderr, "FAIL 1000Hz rc=%d\n", rc2); return rc2; }
    return 0;
}
"""


def test_seqpacket_scm_rights_and_mmap_contract():
    with tempfile.TemporaryDirectory() as td:
        sock_path = os.path.join(td, "forge-present.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        srv.bind(sock_path)
        srv.listen(1)

        cli = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        cli.connect(sock_path)
        conn, _ = srv.accept()

        mfd = os.memfd_create("forge-test-mb", os.MFD_CLOEXEC)
        os.ftruncate(mfd, MAILBOX_BYTES)
        efd = os.eventfd(0, os.EFD_NONBLOCK | os.EFD_CLOEXEC)
        dummy_fds = [os.memfd_create(f"slot-{i}", os.MFD_CLOEXEC) for i in range(6)]
        send_fds = [mfd, efd] + dummy_fds
        assert len(send_fds) == 8

        mb_prod = mmap.mmap(mfd, MAILBOX_BYTES, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        struct.pack_into("<IIII", mb_prod, MB_OFF_VERSION, PROTO_VER, FLAG_HDR_ACTIVE, SLOT_INVALID, SLOT_INVALID)
        struct.pack_into("<QQQQQQ", mb_prod, MB_OFF_PENDING_SEQ, 0, 0, 0, 0, 0, 0)

        hdr = struct.pack(
            INIT_FMT,
            MAGIC_FGP2, PROTO_VER, 3840, 2160, 64, 15360,
            33177600, 3, 120, 3, 1000104008, 256, 1, 0,
        )
        cmsg = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", send_fds).tobytes())]
        cli.sendmsg([hdr], cmsg)

        data, ancdata, _, _ = conn.recvmsg(128, socket.CMSG_SPACE(8 * 4))
        assert len(data) == 64
        unpacked = struct.unpack(INIT_FMT, data)
        assert unpacked[0] == MAGIC_FGP2 and data[:4] == b"FGP2"
        assert unpacked[1] == PROTO_VER
        assert unpacked[2:6] == (3840, 2160, 64, 15360)
        assert unpacked[6] == 33177600
        assert unpacked[7:11] == (3, 120, 3, 1000104008)
        assert unpacked[11:14] == (256, 1, 0)

        recv_fds = array.array("i")
        for level, ctype, cdata in ancdata:
            if level == socket.SOL_SOCKET and ctype == socket.SCM_RIGHTS:
                recv_fds.frombytes(cdata[: len(cdata) - (len(cdata) % recv_fds.itemsize)])
        assert len(recv_fds) == 8

        mb_cons = mmap.mmap(recv_fds[0], MAILBOX_BYTES, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        assert struct.unpack_from("<IIII", mb_cons, MB_OFF_VERSION) == (2, FLAG_HDR_ACTIVE, SLOT_INVALID, SLOT_INVALID)

        # Consumer sends 0x52 ready handshake.
        conn.send(b"\x52")
        assert cli.recv(1) == b"\x52"

        # Consumer writes control fields on cache line 1; producer observes them in shared page.
        struct.pack_into("<IIQ", mb_cons, MB_OFF_FORCE_IDR_REQ, 7, 90, 123456789)
        assert struct.unpack_from("<IIQ", mb_prod, MB_OFF_FORCE_IDR_REQ) == (7, 90, 123456789)

        # Producer signals eventfd and sets shutdown flag.
        os.write(efd, struct.pack("<Q", 1))
        struct.pack_into("<I", mb_prod, MB_OFF_FLAGS, FLAG_HDR_ACTIVE | FLAG_SHUTDOWN)
        poller = select.poll()
        poller.register(recv_fds[1], select.POLLIN)
        ev = poller.poll(100)
        assert ev and (ev[0][1] & select.POLLIN)
        assert struct.unpack("<Q", os.read(recv_fds[1], 8))[0] == 1
        assert struct.unpack_from("<I", mb_cons, MB_OFF_FLAGS)[0] == (FLAG_HDR_ACTIVE | FLAG_SHUTDOWN)

        mb_cons.close()
        mb_prod.close()
        for fd in list(recv_fds) + send_fds:
            os.close(fd)
        conn.close()
        cli.close()
        srv.close()
    print("case seqpacket+scm_rights+mmap: ok (8 FDs, 64B FGP2 header, 0x52 handshake, eventfd, shutdown)")


def test_c_atomic_stress():
    with tempfile.TemporaryDirectory() as td:
        c_path = os.path.join(td, "stress.c")
        bin_path = os.path.join(td, "stress")
        with open(c_path, "w", encoding="utf-8") as f:
            f.write(C_HARNESS)
        subprocess.run(
            ["cc", "-O2", "-Wall", "-Wextra", "-pthread", c_path, STATE_ANCHOR_C, "-o", bin_path],
            check=True,
        )
        subprocess.run([bin_path], check=True)


def main():
    test_seqpacket_scm_rights_and_mmap_contract()
    test_c_atomic_stress()
    print("PASS: Protocol v2 mailbox stress suite passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
