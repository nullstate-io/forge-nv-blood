/* Minimal process-global state anchor for vk_forge_present.
 * Blood 0.0.26 forbids mutable globals in Blood source (docs/guide/ffi.md).
 * All Vulkan layer logic, struct parsing, dispatch tables, swapchain tracking,
 * latency ring, and percentile math live in pure Blood.
 * This file provides only a zero-initialized .bss slab, one mutex, and
 * CLOCK_MONOTONIC nanoseconds — zero heap allocation, zero business logic.
 */
#include <pthread.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#define FORGE_PRESENT_STATE_BYTES 16384u

static pthread_mutex_t g_forge_present_lock = PTHREAD_MUTEX_INITIALIZER;
static _Alignas(16) uint8_t g_forge_present_state[FORGE_PRESENT_STATE_BYTES];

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
    (void)pthread_mutex_unlock(&g_forge_present_lock);
}
