/* SPDX-License-Identifier: GPL-2.0 */
#ifndef FORGE_GSP_RPC_BRIDGE_H
#define FORGE_GSP_RPC_BRIDGE_H

#ifdef __KERNEL__
#include <linux/types.h>
#include <linux/stddef.h>
struct proc_dir_entry;
#else
#include <stdint.h>
#include <stddef.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t  s32;
#endif

/* Exact 620.70.10 wire constants (verified against hwref_620.md). */
#define FORGE_GSP_THERM_I2CS_SCRATCH_GB202     0x00AD00BCu
#define FORGE_GSP_FSP_BOOT_COMPLETE_SUCCESS    0x000000FFu
#define FORGE_GSP_FSP_BOOT_TIMEOUT_US          5000000u
#define FORGE_GSP_PFSP_SCRATCH_G2_BASE         0x008F0320u
#define FORGE_GSP_HUBMMU_WPR2_ADDR_LO          0x0088A824u
#define FORGE_GSP_HUBMMU_WPR2_ADDR_HI          0x0088A828u
#define FORGE_GSP_MCTP_MAGIC                   0x4D435450u
#define FORGE_GSP_MCTP_MAGIC_SEEN              0x5345454Eu
#define FORGE_GSP_OP_GSP_INIT_DONE             0x00001001u
#define FORGE_GSP_MSGQ_HDR_PLAIN_BYTES         24u

/* Exact @repr(C) mirror of Blood forge_nv_gsp_rpc.GspRpcTelemetry (88 bytes). */
struct forge_gsp_rpc_telemetry {
	u32 fsp_boot_ok;
	u32 wpr2_verified;
	u32 last_tx_fn;
	u32 last_rx_fn;
	u64 tx_cmds;
	u64 rx_msgs;
	u64 bad_mctp;
	u64 bad_csum;
	u64 bytes_tx;
	u64 bytes_rx;
	u32 init_done_seen;
	u32 gsp_state_tag;
	u32 fsp_scratch0;
	u32 fsp_scratch1;
	u32 fsp_scratch2;
	u32 fsp_scratch3;
};

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(struct forge_gsp_rpc_telemetry) == 88, "GspRpcTelemetry size");
_Static_assert(offsetof(struct forge_gsp_rpc_telemetry, tx_cmds) == 16, "tx_cmds offset");
_Static_assert(offsetof(struct forge_gsp_rpc_telemetry, init_done_seen) == 64, "init_done_seen offset");
_Static_assert(offsetof(struct forge_gsp_rpc_telemetry, fsp_scratch3) == 84, "fsp_scratch3 offset");
#endif

/* Pure lockless/heapless Blood @c_fn Ring-0 entrypoints (forge_gsp_rpc.o_shipped). */
s32 forge_gsp_rpc_record_tx(struct forge_gsp_rpc_telemetry *st,
			    u32 fn_id, u32 payload_bytes, u32 mctp_ok);
s32 forge_gsp_rpc_record_rx(struct forge_gsp_rpc_telemetry *st,
			    u32 fn_id, u32 payload_bytes,
			    u32 mctp_magic, u32 mctp_hdr, u32 nvdm_hdr,
			    u32 csum_ok);
s32 forge_gsp_rpc_validate_mctp(u32 mctp_magic, u32 mctp_payload_size,
				u32 mctp_hdr, u32 nvdm_hdr, u32 encrypted);
s32 forge_gsp_rpc_check_fsp_status(u32 therm_scratch,
				   u32 s0, u32 s1, u32 s2, u32 s3,
				   u32 elapsed_us,
				   struct forge_gsp_rpc_telemetry *st);
s32 forge_gsp_rpc_verify_wpr2_meta(u64 magic, u64 revision, u64 verified,
				   struct forge_gsp_rpc_telemetry *st);
s32 forge_gsp_rpc_snapshot_stats(const struct forge_gsp_rpc_telemetry *src,
				 struct forge_gsp_rpc_telemetry *dst);

/* C shim helpers for message_queue_cpu.c, kern_fsp_gb202.c, and nv-procfs.c. */
void forge_gsp_rpc_hook_tx(u32 fn_id, u32 payload_bytes, u32 mctp_ok);
void forge_gsp_rpc_hook_rx(u32 fn_id, u32 payload_bytes,
			   u32 mctp_magic, u32 mctp_hdr, u32 nvdm_hdr,
			   u32 csum_ok);
s32  forge_gsp_rpc_hook_fsp_status(u32 therm_scratch,
				   u32 s0, u32 s1, u32 s2, u32 s3,
				   u32 elapsed_us);
s32  forge_gsp_rpc_hook_wpr2_meta(u64 magic, u64 revision, u64 verified);

#ifdef __KERNEL__
int  forge_gsp_rpc_proc_init(struct proc_dir_entry *parent);
void forge_gsp_rpc_proc_exit(void);
#endif

#endif /* FORGE_GSP_RPC_BRIDGE_H */
