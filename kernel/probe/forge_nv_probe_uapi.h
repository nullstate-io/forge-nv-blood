#ifndef FORGE_NV_PROBE_UAPI_H
#define FORGE_NV_PROBE_UAPI_H

#ifdef __KERNEL__
#include <linux/types.h>
#include <linux/ioctl.h>
#define FORGE_STATIC_ASSERT _Static_assert
#else
#include <stdint.h>
#include <sys/ioctl.h>
#define FORGE_STATIC_ASSERT _Static_assert
typedef uint32_t __u32;
typedef uint64_t __u64;
#endif

struct forge_nv_boot0_decoded {
	__u32 boot0_raw;
	__u32 boot42_raw;
	__u32 arch;
	__u32 impl_id;
	__u32 rev_major;
	__u32 rev_minor;
	__u32 is_gb202;
	__u32 _pad;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_boot0_decoded) == 32, "boot0 size");

struct forge_nv_state_snapshot {
	__u32 state_tag;
	__u32 fault_code;
	__u32 transition_count;
	__u32 flags;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_state_snapshot) == 16, "state size");

struct forge_nv_dma_result {
	__u32 ring_bytes;
	__u32 msgs_sent;
	__u32 msgs_recvd;
	__u32 wrap_events;
	__u32 checksum_tx;
	__u32 checksum_rx;
	__u32 passed;
	__u32 _pad;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_dma_result) == 32, "dma size");

struct forge_nv_slab_result {
	__u32 capacity;
	__u32 alloc_ok;
	__u32 exhaust_rejected;
	__u32 free_ok;
	__u32 reuse_ok;
	__u32 leak_count;
	__u32 passed;
	__u32 _pad;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_slab_result) == 32, "slab size");

struct forge_nv_timeline_result {
	__u64 initial;
	__u64 after_advance;
	__u32 regress_rejected;
	__u32 signaled_check;
	__u32 passed;
	__u32 _pad;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_timeline_result) == 32, "timeline size");

struct forge_nv_probe_info {
	__u32 abi_version;
	__u32 bar0_map_bytes;
	__u64 bar0_phys;
	__u64 bar1_phys;
	__u64 bar1_size;
	__u64 dma_addr;
	struct forge_nv_boot0_decoded boot;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_probe_info) == 72, "info size");

struct forge_nv_state_req {
	__u32 event;
	__u32 _pad;
	struct forge_nv_state_snapshot snap;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_state_req) == 24, "state_req size");

struct forge_nv_dma_req {
	__u32 ring_bytes;
	__u32 _pad;
	struct forge_nv_dma_result result;
};
FORGE_STATIC_ASSERT(sizeof(struct forge_nv_dma_req) == 40, "dma_req size");

#define FORGE_NV_IOC_MAGIC 'F'
#define FORGE_NV_IOC_INFO          _IOR(FORGE_NV_IOC_MAGIC, 1, struct forge_nv_probe_info)
#define FORGE_NV_IOC_STATE_STEP    _IOWR(FORGE_NV_IOC_MAGIC, 2, struct forge_nv_state_req)
#define FORGE_NV_IOC_DMA_TEST      _IOWR(FORGE_NV_IOC_MAGIC, 3, struct forge_nv_dma_req)
#define FORGE_NV_IOC_SLAB_TEST     _IOR(FORGE_NV_IOC_MAGIC, 4, struct forge_nv_slab_result)
#define FORGE_NV_IOC_TIMELINE_TEST _IOR(FORGE_NV_IOC_MAGIC, 5, struct forge_nv_timeline_result)

#endif
