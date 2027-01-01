/* Minimal process-global state anchor + AF_UNIX SCM_RIGHTS + Protocol v2
 * memfd/eventfd/atomic primitives for vk_forge_present.
 * Blood 0.0.26 forbids mutable globals and lacks CMSG_FIRSTHDR/SCM_RIGHTS/mmap in std.
 * All Vulkan layer logic, dispatch tables, swapchain tracking, capture pipeline,
 * mailbox protocol logic, barriers, copies, latency ring, and percentile math live in pure Blood.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/eventfd.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define FORGE_PRESENT_STATE_BYTES 32768u
#define FORGE_DEFAULT_SOCK "/tmp/forge-present.sock"

static pthread_mutex_t g_forge_present_lock = PTHREAD_MUTEX_INITIALIZER;
static _Alignas(16) uint8_t g_forge_present_state[FORGE_PRESENT_STATE_BYTES];
static uint32_t g_capture_enabled = 0u;
static uint32_t g_min_width = 0u;
static uint32_t g_target_fps = 0u;
static uint32_t g_async_transfer = 1u;
static uint32_t g_transfer_family_override = 0xFFFFFFFFu;
static char g_sock_path[108];

typedef struct {
    uint64_t key;
    uint64_t next_gipa;
    uint64_t next_destroy;
    uint64_t next_pdpa;
} forge_inst_ovf_t;

typedef struct {
    uint64_t key;
    uint64_t next_gdpa;
    uint64_t next_destroy;
    uint64_t next_create_sc;
    uint64_t next_destroy_sc;
    uint64_t next_present;
} forge_dev_ovf_t;

static forge_inst_ovf_t *g_inst_ovf = NULL;
static size_t g_inst_ovf_cap = 0u;
static uint32_t g_inst_ovf_oom = 0u;
static uint64_t g_inst_fb_gipa = 0u;
static uint64_t g_inst_fb_destroy = 0u;

static forge_dev_ovf_t *g_dev_ovf = NULL;
static size_t g_dev_ovf_cap = 0u;
static uint32_t g_dev_ovf_oom = 0u;
static uint64_t g_dev_fb_gdpa = 0u;
static uint64_t g_dev_fb_destroy = 0u;
static uint64_t g_dev_fb_create_sc = 0u;
static uint64_t g_dev_fb_destroy_sc = 0u;
static uint64_t g_dev_fb_present = 0u;

__attribute__((constructor))
static void forge_present_ctor(void) {
    const char *en = getenv("FORGE_PRESENT_CAPTURE");
    g_capture_enabled = (en && en[0] == '1' && en[1] == '\0') ? 1u : 0u;
    const char *mw = getenv("FORGE_PRESENT_MIN_W");
    g_min_width = (mw && mw[0] != '\0') ? (uint32_t)strtoul(mw, NULL, 10) : 0u;
    const char *mf = getenv("FORGE_PRESENT_MAX_FPS");
    g_target_fps = (mf && mf[0] != '\0') ? (uint32_t)strtoul(mf, NULL, 10) : 0u;
    const char *at = getenv("FORGE_PRESENT_ASYNC_TRANSFER");
    g_async_transfer = (at && at[0] == '1' && at[1] == '\0') ? 1u : 0u;
    const char *tf = getenv("FORGE_PRESENT_TRANSFER_FAMILY");
    if (tf && tf[0] != '\0') {
        char *end = NULL;
        unsigned long v = strtoul(tf, &end, 10);
        g_transfer_family_override = (end && end != tf && *end == '\0' && v < 0xFFFFFFFFul)
            ? (uint32_t)v : 0xFFFFFFFFu;
    } else {
        g_transfer_family_override = 0xFFFFFFFFu;
    }
    const char *sp = getenv("FORGE_PRESENT_SOCK");
    const char *use = (sp && sp[0] != '\0') ? sp : FORGE_DEFAULT_SOCK;
    memset(g_sock_path, 0, sizeof(g_sock_path));
    size_t ulen = strlen(use);
    if (ulen >= sizeof(g_sock_path)) ulen = sizeof(g_sock_path) - 1u;
    memcpy(g_sock_path, use, ulen);
}

uint32_t forge_present_capture_enabled(void) {
    return g_capture_enabled;
}

void forge_present_set_capture_enabled(uint32_t on) {
    g_capture_enabled = on ? 1u : 0u;
}

uint32_t forge_present_min_width(void) {
    return g_min_width;
}

uint32_t forge_present_target_fps(void) {
    return g_target_fps;
}

void forge_present_set_target_fps(uint32_t fps) {
    g_target_fps = fps;
}

uint32_t forge_present_async_transfer_enabled(void) {
    return g_async_transfer;
}

void forge_present_set_async_transfer_enabled(uint32_t on) {
    g_async_transfer = on ? 1u : 0u;
}

uint32_t forge_present_transfer_family_override(void) {
    return g_transfer_family_override;
}

uint64_t forge_present_anchor_base(void) {
    return (uint64_t)(uintptr_t)&g_forge_present_state[0];
}

uint64_t forge_present_anchor_size(void) {
    return (uint64_t)FORGE_PRESENT_STATE_BYTES;
}

void forge_present_anchor_lock(void) {
    (void)pthread_mutex_lock(&g_forge_present_lock);
}

void forge_present_anchor_unlock(void) {
    (void)pthread_mutex_unlock(&g_forge_present_lock);
}

uint64_t forge_present_clock_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0u;
    }
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

void forge_present_anchor_reset(void) {
    (void)pthread_mutex_lock(&g_forge_present_lock);
    memset(g_forge_present_state, 0, sizeof(g_forge_present_state));
    free(g_inst_ovf);
    g_inst_ovf = NULL;
    g_inst_ovf_cap = 0u;
    g_inst_ovf_oom = 0u;
    g_inst_fb_gipa = 0u;
    g_inst_fb_destroy = 0u;
    free(g_dev_ovf);
    g_dev_ovf = NULL;
    g_dev_ovf_cap = 0u;
    g_dev_ovf_oom = 0u;
    g_dev_fb_gdpa = 0u;
    g_dev_fb_destroy = 0u;
    g_dev_fb_create_sc = 0u;
    g_dev_fb_destroy_sc = 0u;
    g_dev_fb_present = 0u;
    (void)pthread_mutex_unlock(&g_forge_present_lock);
}

/* Overflow dispatch tables (called under g_forge_present_lock when static 8-slot .bss table is full). */
void forge_present_inst_ovf_put(uint64_t key, uint64_t next_gipa, uint64_t next_destroy, uint64_t next_pdpa) {
    if (key == 0u) return;
    size_t free_idx = g_inst_ovf_cap;
    for (size_t i = 0; i < g_inst_ovf_cap; i++) {
        if (g_inst_ovf[i].key == key) {
            g_inst_ovf[i].next_gipa = next_gipa;
            g_inst_ovf[i].next_destroy = next_destroy;
            g_inst_ovf[i].next_pdpa = next_pdpa;
            return;
        }
        if (free_idx == g_inst_ovf_cap && g_inst_ovf[i].key == 0u) {
            free_idx = i;
        }
    }
    if (free_idx == g_inst_ovf_cap) {
        size_t new_cap = (g_inst_ovf_cap == 0u) ? 16u : (g_inst_ovf_cap * 2u);
        forge_inst_ovf_t *grown = (forge_inst_ovf_t *)realloc(g_inst_ovf, new_cap * sizeof(forge_inst_ovf_t));
        if (!grown) {
            g_inst_ovf_oom = 1u;
            g_inst_fb_gipa = next_gipa;
            g_inst_fb_destroy = next_destroy;
            return;
        }
        memset(grown + g_inst_ovf_cap, 0, (new_cap - g_inst_ovf_cap) * sizeof(forge_inst_ovf_t));
        g_inst_ovf = grown;
        free_idx = g_inst_ovf_cap;
        g_inst_ovf_cap = new_cap;
    }
    g_inst_ovf[free_idx].key = key;
    g_inst_ovf[free_idx].next_gipa = next_gipa;
    g_inst_ovf[free_idx].next_destroy = next_destroy;
    g_inst_ovf[free_idx].next_pdpa = next_pdpa;
}

uint64_t forge_present_inst_ovf_get_gipa(uint64_t key) {
    if (key == 0u) return 0u;
    for (size_t i = 0; i < g_inst_ovf_cap; i++) {
        if (g_inst_ovf[i].key == key) {
            return g_inst_ovf[i].next_gipa;
        }
    }
    return g_inst_ovf_oom ? g_inst_fb_gipa : 0u;
}

uint64_t forge_present_inst_ovf_remove(uint64_t key) {
    if (key == 0u) return 0u;
    for (size_t i = 0; i < g_inst_ovf_cap; i++) {
        if (g_inst_ovf[i].key == key) {
            uint64_t nd = g_inst_ovf[i].next_destroy;
            memset(&g_inst_ovf[i], 0, sizeof(forge_inst_ovf_t));
            return nd;
        }
    }
    return g_inst_ovf_oom ? g_inst_fb_destroy : 0u;
}

void forge_present_dev_ovf_put(uint64_t key, uint64_t next_gdpa, uint64_t next_destroy,
                               uint64_t next_create_sc, uint64_t next_destroy_sc, uint64_t next_present) {
    if (key == 0u) return;
    size_t free_idx = g_dev_ovf_cap;
    for (size_t i = 0; i < g_dev_ovf_cap; i++) {
        if (g_dev_ovf[i].key == key) {
            g_dev_ovf[i].next_gdpa = next_gdpa;
            g_dev_ovf[i].next_destroy = next_destroy;
            g_dev_ovf[i].next_create_sc = next_create_sc;
            g_dev_ovf[i].next_destroy_sc = next_destroy_sc;
            g_dev_ovf[i].next_present = next_present;
            return;
        }
        if (free_idx == g_dev_ovf_cap && g_dev_ovf[i].key == 0u) {
            free_idx = i;
        }
    }
    if (free_idx == g_dev_ovf_cap) {
        size_t new_cap = (g_dev_ovf_cap == 0u) ? 16u : (g_dev_ovf_cap * 2u);
        forge_dev_ovf_t *grown = (forge_dev_ovf_t *)realloc(g_dev_ovf, new_cap * sizeof(forge_dev_ovf_t));
        if (!grown) {
            g_dev_ovf_oom = 1u;
            g_dev_fb_gdpa = next_gdpa;
            g_dev_fb_destroy = next_destroy;
            g_dev_fb_create_sc = next_create_sc;
            g_dev_fb_destroy_sc = next_destroy_sc;
            g_dev_fb_present = next_present;
            return;
        }
        memset(grown + g_dev_ovf_cap, 0, (new_cap - g_dev_ovf_cap) * sizeof(forge_dev_ovf_t));
        g_dev_ovf = grown;
        free_idx = g_dev_ovf_cap;
        g_dev_ovf_cap = new_cap;
    }
    g_dev_ovf[free_idx].key = key;
    g_dev_ovf[free_idx].next_gdpa = next_gdpa;
    g_dev_ovf[free_idx].next_destroy = next_destroy;
    g_dev_ovf[free_idx].next_create_sc = next_create_sc;
    g_dev_ovf[free_idx].next_destroy_sc = next_destroy_sc;
    g_dev_ovf[free_idx].next_present = next_present;
}

uint64_t forge_present_dev_ovf_get(uint64_t key, uint32_t field) {
    if (key == 0u) return 0u;
    for (size_t i = 0; i < g_dev_ovf_cap; i++) {
        if (g_dev_ovf[i].key == key) {
            switch (field) {
                case 0u: return g_dev_ovf[i].next_gdpa;
                case 1u: return g_dev_ovf[i].next_destroy;
                case 2u: return g_dev_ovf[i].next_create_sc;
                case 3u: return g_dev_ovf[i].next_destroy_sc;
                case 4u: return g_dev_ovf[i].next_present;
                default: return 0u;
            }
        }
    }
    if (!g_dev_ovf_oom) return 0u;
    switch (field) {
        case 0u: return g_dev_fb_gdpa;
        case 1u: return g_dev_fb_destroy;
        case 2u: return g_dev_fb_create_sc;
        case 3u: return g_dev_fb_destroy_sc;
        case 4u: return g_dev_fb_present;
        default: return 0u;
    }
}

uint64_t forge_present_dev_ovf_remove(uint64_t key) {
    if (key == 0u) return 0u;
    for (size_t i = 0; i < g_dev_ovf_cap; i++) {
        if (g_dev_ovf[i].key == key) {
            uint64_t nd = g_dev_ovf[i].next_destroy;
            memset(&g_dev_ovf[i], 0, sizeof(forge_dev_ovf_t));
            return nd;
        }
    }
    return g_dev_ovf_oom ? g_dev_fb_destroy : 0u;
}

int32_t forge_present_ipc_connect(void) {
    int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0) return -1;
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    size_t plen = strnlen(g_sock_path, sizeof(addr.sun_path) - 1u);
    memcpy(addr.sun_path, g_sock_path, plen);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
        return -1;
    }
    /* Verify server peer owns the same effective UID before passing frame FDs (audit M-10). */
    struct ucred cred;
    socklen_t clen = sizeof(cred);
    if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &cred, &clen) != 0 ||
        clen != sizeof(cred) || cred.uid != geteuid()) {
        close(fd);
        return -1;
    }
    return fd;
}

int32_t forge_present_ipc_send_init(int32_t fd, const uint8_t *hdr, uint64_t len,
                                    const int32_t *fds, int32_t nfds) {
    if (fd < 0 || nfds < 0 || nfds > 16) return -1;
    struct iovec iov;
    iov.iov_base = (void *)hdr;
    iov.iov_len = (size_t)len;
    union {
        char buf[CMSG_SPACE(sizeof(int) * 16)];
        struct cmsghdr align;
    } cmsg_buf;
    memset(&cmsg_buf, 0, sizeof(cmsg_buf));
    struct msghdr msg;
    memset(&msg, 0, sizeof(msg));
    msg.msg_iov = &iov;
    msg.msg_iovlen = 1;
    if (nfds > 0) {
        msg.msg_control = cmsg_buf.buf;
        msg.msg_controllen = CMSG_SPACE(sizeof(int) * (size_t)nfds);
        struct cmsghdr *cm = CMSG_FIRSTHDR(&msg);
        cm->cmsg_level = SOL_SOCKET;
        cm->cmsg_type = SCM_RIGHTS;
        cm->cmsg_len = CMSG_LEN(sizeof(int) * (size_t)nfds);
        memcpy(CMSG_DATA(cm), fds, sizeof(int) * (size_t)nfds);
    }
    ssize_t n = sendmsg(fd, &msg, MSG_NOSIGNAL);
    return (n == (ssize_t)len) ? (int32_t)n : -1;
}

int32_t forge_present_ipc_wait_ready(int32_t fd) {
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    for (;;) {
        int pr = poll(&pfd, 1, 3000);
        if (pr < 0 && errno == EINTR) continue;
        if (pr <= 0) return -1;
        uint8_t b = 0;
        ssize_t n = recv(fd, &b, 1, MSG_DONTWAIT);
        return (n == 1 && b == 0x52u) ? 0 : -1;
    }
}

int32_t forge_present_ipc_peer_alive(int32_t fd) {
    if (fd < 0) return 0;
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLRDHUP;
    pfd.revents = 0;
    int pr = poll(&pfd, 1, 0);
    if (pr < 0) return (errno == EINTR) ? 1 : 0;
    if (pfd.revents & (POLLHUP | POLLERR | POLLNVAL | POLLRDHUP)) return 0;
    return 1;
}

int32_t forge_present_memfd_create(uint64_t size) {
    int fd = memfd_create("forge-present-mb", MFD_CLOEXEC);
    if (fd < 0) return -1;
    if (ftruncate(fd, (off_t)size) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

uint64_t forge_present_mmap_rw(int32_t fd, uint64_t size) {
    if (fd < 0 || size == 0u) return 0u;
    void *p = mmap(NULL, (size_t)size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) return 0u;
    return (uint64_t)(uintptr_t)p;
}

void forge_present_munmap(uint64_t addr, uint64_t size) {
    if (addr != 0u && size != 0u) {
        (void)munmap((void *)(uintptr_t)addr, (size_t)size);
    }
}

int32_t forge_present_eventfd_create(void) {
    int fd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);
    return (fd >= 0) ? fd : -1;
}

int32_t forge_present_eventfd_signal(int32_t fd) {
    if (fd < 0) return -1;
    uint64_t one = 1u;
    ssize_t n = write(fd, &one, sizeof(one));
    if (n == (ssize_t)sizeof(one)) return 0;
    if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return 0;
    return -1;
}

uint32_t forge_present_atomic_load_u32_acq(uint64_t addr) {
    return __atomic_load_n((const uint32_t *)(uintptr_t)addr, __ATOMIC_ACQUIRE);
}

void forge_present_atomic_store_u32_rel(uint64_t addr, uint32_t val) {
    __atomic_store_n((uint32_t *)(uintptr_t)addr, val, __ATOMIC_RELEASE);
}

uint32_t forge_present_atomic_xchg_u32_acqrel(uint64_t addr, uint32_t val) {
    return __atomic_exchange_n((uint32_t *)(uintptr_t)addr, val, __ATOMIC_ACQ_REL);
}

void forge_present_atomic_or_u32_rel(uint64_t addr, uint32_t mask) {
    (void)__atomic_fetch_or((uint32_t *)(uintptr_t)addr, mask, __ATOMIC_RELEASE);
}

uint64_t forge_present_atomic_load_u64_acq(uint64_t addr) {
    return __atomic_load_n((const uint64_t *)(uintptr_t)addr, __ATOMIC_ACQUIRE);
}

void forge_present_atomic_store_u64_rel(uint64_t addr, uint64_t val) {
    __atomic_store_n((uint64_t *)(uintptr_t)addr, val, __ATOMIC_RELEASE);
}

uint64_t forge_present_atomic_fetch_add_u64_rel(uint64_t addr, uint64_t delta) {
    return __atomic_fetch_add((uint64_t *)(uintptr_t)addr, delta, __ATOMIC_RELEASE);
}

void forge_present_close_fd(int32_t fd) {
    if (fd >= 0) close(fd);
}

uint64_t forge_present_ptr(const void *p) {
    return (uint64_t)(uintptr_t)p;
}

void forge_present_dbg(int32_t stage, int32_t rc) {
    static int32_t s_dbg = -1;
    if (s_dbg < 0) {
        const char *e = getenv("FORGE_PRESENT_DEBUG");
        s_dbg = (e && e[0] == '1') ? 1 : 0;
    }
    if (s_dbg) {
        char buf[64];
        int n = 0;
        const char *p = "[forge-present] stage=";
        while (*p) buf[n++] = *p++;
        if (stage < 0) { buf[n++] = '-'; stage = -stage; }
        char d[16]; int dn = 0;
        if (stage == 0) d[dn++] = '0';
        while (stage > 0) { d[dn++] = (char)('0' + (stage % 10)); stage /= 10; }
        while (dn > 0) buf[n++] = d[--dn];
        const char *q = " rc=";
        while (*q) buf[n++] = *q++;
        if (rc < 0) { buf[n++] = '-'; rc = -rc; }
        dn = 0;
        if (rc == 0) d[dn++] = '0';
        while (rc > 0) { d[dn++] = (char)('0' + (rc % 10)); rc /= 10; }
        while (dn > 0) buf[n++] = d[--dn];
        buf[n++] = '\n';
        ssize_t _w = write(2, buf, (size_t)n);
        (void)_w;
    }
}
