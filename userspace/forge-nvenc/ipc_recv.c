#define _GNU_SOURCE
/* Minimal POSIX AF_UNIX SOCK_SEQPACKET + SCM_RIGHTS fd receiver for forge-nvenc.
 * Blood 0.0.26 std does not expose CMSG_FIRSTHDR/SCM_RIGHTS ancillary buffers.
 */
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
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
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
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
    for (;;) {
        int cfd = accept4(listen_fd, NULL, NULL, SOCK_CLOEXEC);
        if (cfd >= 0) return cfd;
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
            int cnt = (int)((cm->cmsg_len - CMSG_LEN(0)) / sizeof(int));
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
