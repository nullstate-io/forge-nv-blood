#define _GNU_SOURCE
/* Minimal POSIX shm_open/mmap/FIFO/eventfd + C11 atomic glue with strict path & symlink checks. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/eventfd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int fgs_valid_char(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
           (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.';
}

static int fgs_norm(const char *in, char *out, size_t cap) {
    if (!in || !in[0] || cap < 3u) return -1;
    const char *p = (in[0] == '/') ? (in + 1) : in;
    if (!p[0]) return -1;
    /* Reject ".", "..", any ".." substring, or any interior '/'. */
    if (p[0] == '.' && (p[1] == '\0' || (p[1] == '.' && p[2] == '\0'))) return -1;
    size_t len = 0u;
    for (; p[len] != '\0'; len++) {
        unsigned char c = (unsigned char)p[len];
        if (!fgs_valid_char(c)) return -1;
        if (c == '.' && p[len + 1u] == '.') return -1;
        if (len + 2u >= cap) return -1;
    }
    int n = snprintf(out, cap, "/%s", p);
    if (n < 0 || (size_t)n >= cap) return -1;
    return 0;
}

static int fgs_wpath(const char *in, char *out, size_t cap) {
    char norm[128];
    if (fgs_norm(in, norm, sizeof(norm)) != 0) return -1;
    int n = snprintf(out, cap, "/dev/shm/%s.wake", norm + 1);
    if (n < 0 || (size_t)n >= cap) return -1;
    return 0;
}

uint64_t fgs_shm_create(const char *name, uint64_t total_bytes, int32_t *out_fd) {
    char norm[128];
    if (fgs_norm(name, norm, sizeof(norm)) != 0) return 0u;
    if (total_bytes < 4096u || total_bytes > (uint64_t)INT64_MAX) return 0u;
    int fd = shm_open(norm, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return 0u;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_uid != geteuid()) {
        close(fd);
        return 0u;
    }
    if (fchmod(fd, 0600) != 0) { close(fd); return 0u; }
    if (ftruncate(fd, (off_t)total_bytes) != 0) { close(fd); return 0u; }
    void *p = mmap(NULL, (size_t)total_bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { close(fd); return 0u; }
    if (out_fd) *out_fd = fd;
    return (uint64_t)(uintptr_t)p;
}

uint64_t fgs_shm_open(const char *name, uint64_t *out_total_bytes, int32_t *out_fd) {
    char norm[128];
    if (fgs_norm(name, norm, sizeof(norm)) != 0) return 0u;
    int fd = shm_open(norm, O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return 0u;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_uid != geteuid() || st.st_size < 4096) {
        close(fd);
        return 0u;
    }
    void *p = mmap(NULL, (size_t)st.st_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { close(fd); return 0u; }
    if (out_total_bytes) *out_total_bytes = (uint64_t)st.st_size;
    if (out_fd) *out_fd = fd;
    return (uint64_t)(uintptr_t)p;
}

void fgs_shm_unmap(uint64_t addr, uint64_t total_bytes, int32_t fd) {
    if (addr && total_bytes) (void)munmap((void *)(uintptr_t)addr, (size_t)total_bytes);
    if (fd >= 0) close(fd);
}

int32_t fgs_shm_unlink(const char *name) {
    char norm[128], wp[160];
    if (fgs_norm(name, norm, sizeof(norm)) != 0) return -1;
    if (fgs_wpath(name, wp, sizeof(wp)) == 0) {
        struct stat lst;
        if (lstat(wp, &lst) == 0 && S_ISFIFO(lst.st_mode) && lst.st_uid == geteuid()) {
            (void)unlink(wp);
        }
    }
    return shm_unlink(norm);
}

int32_t fgs_wake_open(const char *name) {
    char wp[160];
    if (fgs_wpath(name, wp, sizeof(wp)) != 0) return -1;
    if (mkfifo(wp, 0600) != 0) {
        if (errno != EEXIST) return -1;
        struct stat lst;
        if (lstat(wp, &lst) != 0 || !S_ISFIFO(lst.st_mode) || lst.st_uid != geteuid()) {
            return -1;
        }
    }
    int fd = open(wp, O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -1;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode) || st.st_uid != geteuid()) {
        close(fd);
        return -1;
    }
    return fd;
}

void fgs_wake_signal(int32_t fd) {
    if (fd < 0) return;
    uint64_t v = 1u;
    ssize_t r = write(fd, &v, 8u);
    (void)r;
}
void fgs_wake_drain(int32_t fd) {
    if (fd < 0) return;
    uint8_t tmp[64];
    while (read(fd, tmp, sizeof(tmp)) > 0) {}
}
void fgs_wake_close(int32_t fd) { if (fd >= 0) close(fd); }
uint64_t fgs_atomic_load_u64(uint64_t a) { return __atomic_load_n((uint64_t *)(uintptr_t)a, __ATOMIC_ACQUIRE); }
void fgs_atomic_store_u64(uint64_t a, uint64_t v) { __atomic_store_n((uint64_t *)(uintptr_t)a, v, __ATOMIC_RELEASE); }
uint32_t fgs_atomic_load_u32(uint64_t a) { return __atomic_load_n((uint32_t *)(uintptr_t)a, __ATOMIC_ACQUIRE); }
void fgs_atomic_store_u32(uint64_t a, uint32_t v) { __atomic_store_n((uint32_t *)(uintptr_t)a, v, __ATOMIC_RELEASE); }
uint32_t fgs_atomic_xchg_u32(uint64_t a, uint32_t v) { return __atomic_exchange_n((uint32_t *)(uintptr_t)a, v, __ATOMIC_ACQ_REL); }
uint64_t fgs_now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
