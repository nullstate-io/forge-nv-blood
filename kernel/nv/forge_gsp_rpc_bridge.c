// SPDX-License-Identifier: GPL-2.0
/*
 * Minimal Ring-0 C shim bridging source-built GSP-RPC / FSP hooks to the pure
 * Blood object forge_gsp_rpc.o_shipped and exposing /proc/driver/forge-nv/gsp_rpc.
 */

#include <linux/kernel.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/spinlock.h>

#include "forge_gsp_rpc_bridge.h"

static struct forge_gsp_rpc_telemetry g_forge_gsp_rpc_stats;
static DEFINE_SPINLOCK(g_forge_gsp_rpc_lock);
static struct proc_dir_entry *g_forge_gsp_rpc_proc;

void forge_gsp_rpc_hook_tx(u32 fn_id, u32 payload_bytes, u32 mctp_ok)
{
	unsigned long flags;

	spin_lock_irqsave(&g_forge_gsp_rpc_lock, flags);
	(void)forge_gsp_rpc_record_tx(&g_forge_gsp_rpc_stats,
				      fn_id, payload_bytes, mctp_ok);
	spin_unlock_irqrestore(&g_forge_gsp_rpc_lock, flags);
}

void forge_gsp_rpc_hook_rx(u32 fn_id, u32 payload_bytes,
			   u32 mctp_magic, u32 mctp_hdr, u32 nvdm_hdr,
			   u32 csum_ok)
{
	/* Keep csum_ok in signature for ogkm-620-hooks.patch compatibility;
	 * MSGQ v2.0 (620.70.10) has no wire checksum.
	 */
	u32 mctp_bytes = (payload_bytes < FORGE_GSP_MSGQ_HDR_PLAIN_BYTES) ?
			 (FORGE_GSP_MSGQ_HDR_PLAIN_BYTES + payload_bytes) :
			 payload_bytes;
	unsigned long flags;

	(void)csum_ok;
	spin_lock_irqsave(&g_forge_gsp_rpc_lock, flags);
	(void)forge_gsp_rpc_record_rx(&g_forge_gsp_rpc_stats,
				      fn_id, mctp_bytes,
				      mctp_magic, mctp_hdr, nvdm_hdr,
				      1U);
	spin_unlock_irqrestore(&g_forge_gsp_rpc_lock, flags);
}

s32 forge_gsp_rpc_hook_fsp_status(u32 therm_scratch,
				  u32 s0, u32 s1, u32 s2, u32 s3,
				  u32 elapsed_us)
{
	unsigned long flags;
	s32 rc;

	spin_lock_irqsave(&g_forge_gsp_rpc_lock, flags);
	rc = forge_gsp_rpc_check_fsp_status(therm_scratch, s0, s1, s2, s3,
					    elapsed_us, &g_forge_gsp_rpc_stats);
	spin_unlock_irqrestore(&g_forge_gsp_rpc_lock, flags);
	return rc;
}

s32 forge_gsp_rpc_hook_wpr2_meta(u64 magic, u64 revision, u64 verified)
{
	unsigned long flags;
	s32 rc;

	spin_lock_irqsave(&g_forge_gsp_rpc_lock, flags);
	rc = forge_gsp_rpc_verify_wpr2_meta(magic, revision, verified,
					    &g_forge_gsp_rpc_stats);
	spin_unlock_irqrestore(&g_forge_gsp_rpc_lock, flags);
	return rc;
}

static int forge_gsp_rpc_proc_show(struct seq_file *s, void *v)
{
	struct forge_gsp_rpc_telemetry snap;
	unsigned long flags;

	(void)v;
	spin_lock_irqsave(&g_forge_gsp_rpc_lock, flags);
	(void)forge_gsp_rpc_snapshot_stats(&g_forge_gsp_rpc_stats, &snap);
	spin_unlock_irqrestore(&g_forge_gsp_rpc_lock, flags);

	/*
	 * Not published because the hooks cannot compute them:
	 *  - wpr2_verified: the WPR meta hook runs when the CPU first fills the
	 *    metadata, before the booter sets "verified".
	 *  - bad_csum: MSGQ v2.0 has no wire checksum; the rx hook passes 1.
	 *  - init_done_seen / gsp_state_tag: the hooks pass the NVDM type, not the
	 *    RPC function, so GSP_INIT_DONE (0x1001) is never observed.
	 */
	seq_printf(s, "fsp_boot_ok %u\n", snap.fsp_boot_ok);
	seq_printf(s, "tx_cmds %llu\n", (unsigned long long)snap.tx_cmds);
	seq_printf(s, "rx_msgs %llu\n", (unsigned long long)snap.rx_msgs);
	seq_printf(s, "bad_mctp %llu\n", (unsigned long long)snap.bad_mctp);
	seq_printf(s, "last_tx_nvdm_type 0x%x\n", snap.last_tx_fn);
	seq_printf(s, "last_rx_nvdm_type 0x%x\n", snap.last_rx_fn);
	seq_printf(s, "bytes_tx %llu\n", (unsigned long long)snap.bytes_tx);
	seq_printf(s, "bytes_rx %llu\n", (unsigned long long)snap.bytes_rx);
	seq_printf(s, "fsp_scratch0 0x%08x\n", snap.fsp_scratch0);
	seq_printf(s, "fsp_scratch1 0x%08x\n", snap.fsp_scratch1);
	seq_printf(s, "fsp_scratch2 0x%08x\n", snap.fsp_scratch2);
	seq_printf(s, "fsp_scratch3 0x%08x\n", snap.fsp_scratch3);
	return 0;
}

int forge_gsp_rpc_proc_init(struct proc_dir_entry *parent)
{
	if (!parent)
		return -EINVAL;
	if (g_forge_gsp_rpc_proc)
		return 0;
	g_forge_gsp_rpc_proc = proc_create_single("gsp_rpc", 0444, parent,
						  forge_gsp_rpc_proc_show);
	return g_forge_gsp_rpc_proc ? 0 : -ENOMEM;
}

void forge_gsp_rpc_proc_exit(void)
{
	if (g_forge_gsp_rpc_proc) {
		proc_remove(g_forge_gsp_rpc_proc);
		g_forge_gsp_rpc_proc = NULL;
	}
}
