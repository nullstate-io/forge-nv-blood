#define _GNU_SOURCE
/* Minimal POSIX AF_UNIX SOCK_SEQPACKET + SCM_RIGHTS fd receiver and Protocol v2
 * memfd/eventfd/atomic mailbox glue for forge-nvenc.
 */
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

int32_t forge_ipc_listen(const char *path) {
    if (!path || strlen(path) >= sizeof(((struct sockaddr_un *)0)->sun_path)) {
        return -1;
    }
    int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (fd < 0) return -1;
    (void)unlink(path);
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, path, sizeof(addr.sun_path) - 1);
    mode_t old_umask = umask(0177);
    int brc = bind(fd, (struct sockaddr *)&addr, sizeof(addr));
    umask(old_umask);
    if (brc != 0) {
        close(fd);
        return -1;
    }
    if (chmod(path, 0600) != 0) {
        close(fd);
        (void)unlink(path);
        return -1;
    }
    if (listen(fd, 1) != 0) {
        close(fd);
        (void)unlink(path);
        return -1;
    }
    return fd;
}

int32_t forge_ipc_accept(int32_t listen_fd) {
    uid_t my_uid = geteuid();
    for (;;) {
        int cfd = accept4(listen_fd, NULL, NULL, SOCK_CLOEXEC);
        if (cfd >= 0) {
            struct ucred cred;
            socklen_t clen = sizeof(cred);
            if (getsockopt(cfd, SOL_SOCKET, SO_PEERCRED, &cred, &clen) != 0 ||
                clen != sizeof(cred) || cred.uid != my_uid) {
                close(cfd);
                continue;
            }
            return cfd;
        }
        if (errno == EINTR) continue;
        return -1;
    }
}

int32_t forge_ipc_recv_fds(int32_t fd, uint8_t *buf, uint64_t buf_cap,
                           int32_t *out_fds, int32_t max_fds, int32_t *out_nfds) {
    if (out_nfds) *out_nfds = 0;
    struct iovec iov;
    iov.iov_base = buf;
    iov.iov_len = (size_t)buf_cap;
    union {
        char buf[CMSG_SPACE(sizeof(int) * 16)];
        struct cmsghdr align;
    } cmsg_buf;
    memset(&cmsg_buf, 0, sizeof(cmsg_buf));
    struct msghdr msg;
    memset(&msg, 0, sizeof(msg));
    msg.msg_iov = &iov;
    msg.msg_iovlen = 1;
    msg.msg_control = cmsg_buf.buf;
    msg.msg_controllen = sizeof(cmsg_buf.buf);
    ssize_t n;
    for (;;) {
        n = recvmsg(fd, &msg, MSG_CMSG_CLOEXEC);
        if (n >= 0) break;
        if (errno == EINTR) continue;
        return -1;
    }
    int nfds = 0;
    for (struct cmsghdr *cm = CMSG_FIRSTHDR(&msg); cm != NULL; cm = CMSG_NXTHDR(&msg, cm)) {
        if (cm->cmsg_level == SOL_SOCKET && cm->cmsg_type == SCM_RIGHTS) {
            if (cm->cmsg_len < CMSG_LEN(0)) continue;
            size_t data_len = cm->cmsg_len - CMSG_LEN(0);
            int cnt = (int)(data_len / sizeof(int));
            int *fds = (int *)CMSG_DATA(cm);
            for (int i = 0; i < cnt; i++) {
                if (out_fds && nfds < max_fds) {
                    out_fds[nfds++] = fds[i];
                } else {
                    close(fds[i]);
                }
            }
        }
    }
    if (out_nfds) *out_nfds = nfds;
    if (n > (ssize_t)INT32_MAX) return INT32_MAX;
    return (int32_t)n;
}

void forge_ipc_close(int32_t fd) {
    if (fd >= 0) close(fd);
}

int32_t forge_ipc_unlink(const char *path) {
    return path ? unlink(path) : -1;
}

int32_t forge_ipc_send_ready(int32_t fd) {
    uint8_t b = 0x52u;
    ssize_t n = send(fd, &b, 1, MSG_DONTWAIT | MSG_NOSIGNAL);
    return (n == 1) ? 0 : -1;
}

uint64_t forge_ipc_mmap_mailbox(int32_t memfd) {
    if (memfd < 0) return 0u;
    void *p = mmap(NULL, 4096u, PROT_READ | PROT_WRITE, MAP_SHARED, memfd, 0);
    return (p == MAP_FAILED) ? 0u : (uint64_t)(uintptr_t)p;
}

void forge_ipc_munmap_mailbox(uint64_t addr) {
    if (addr) (void)munmap((void *)(uintptr_t)addr, 4096u);
}

int32_t forge_ipc_poll_fd(int32_t fd, int32_t timeout_ms) {
    if (fd < 0) return -1;
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    for (;;) {
        int rc = poll(&pfd, 1, timeout_ms);
        if (rc < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (rc == 0) return 0;
        if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL)) return -1;
        return (pfd.revents & POLLIN) ? 1 : 0;
    }
}

uint64_t forge_ipc_drain_eventfd(int32_t fd) {
    uint64_t v = 0u;
    if (fd < 0) return 0u;
    for (;;) {
        ssize_t n = read(fd, &v, sizeof(v));
        if (n == (ssize_t)sizeof(v)) return v;
        if (n < 0 && errno == EINTR) continue;
        return 0u;
    }
}

uint64_t forge_ipc_dlopen_env(const char *env_name, int32_t flags) {
    if (!env_name) return 0u;
    const char *p = getenv(env_name);
    if (!p || !p[0]) return 0u;
    void *h = dlopen(p, flags);
    return h ? (uint64_t)(uintptr_t)h : 0u;
}

uint32_t forge_ipc_atomic_load_u32(uint64_t addr) {
    return __atomic_load_n((uint32_t *)(uintptr_t)addr, __ATOMIC_ACQUIRE);
}

void forge_ipc_atomic_store_u32(uint64_t addr, uint32_t v) {
    __atomic_store_n((uint32_t *)(uintptr_t)addr, v, __ATOMIC_RELEASE);
}

int32_t forge_ipc_atomic_cas_u32(uint64_t addr, uint32_t expected, uint32_t desired) {
    uint32_t exp = expected;
    return __atomic_compare_exchange_n(
        (uint32_t *)(uintptr_t)addr, &exp, desired, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE
    ) ? 1 : 0;
}

uint64_t forge_ipc_atomic_load_u64(uint64_t addr) {
    return __atomic_load_n((uint64_t *)(uintptr_t)addr, __ATOMIC_ACQUIRE);
}

void forge_ipc_atomic_store_u64(uint64_t addr, uint64_t v) {
    __atomic_store_n((uint64_t *)(uintptr_t)addr, v, __ATOMIC_RELEASE);
}
