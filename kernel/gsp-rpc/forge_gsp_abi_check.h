/* Clean-room C11 compile-time ABI assertions for GB202 / GSP-RPC (620.70.10).
 * No NVIDIA headers included or vendored. Offsets/sizes verified in hwref_620.md.
 */
#ifndef FORGE_GSP_ABI_CHECK_H
#define FORGE_GSP_ABI_CHECK_H

#include <stddef.h>
#include <stdint.h>

/* ---- Constants (620.70.10) ---- */
#define FORGE_PMC_BOOT_0_OFF                    0x00000000u
#define FORGE_PMC_BOOT_42_OFF                   0x00000A00u
#define FORGE_GB202_CHIP_ID                     0x000001B2u /* BOOT_42[29:20] */

#define FORGE_THERM_I2CS_SCRATCH_OFF            0x00AD00BCu
#define FORGE_FSP_BOOT_COMPLETE_SUCCESS         0x000000FFu
#define FORGE_FSP_BOOT_TIMEOUT_US               5000000u
#define FORGE_PFSP_SCRATCH_GRP2_BASE            0x008F0320u /* + i*4, i=0..3 */

#define FORGE_HUBMMU0_PRI_BASE                  0x00880000u
#define FORGE_WPR2_ADDR_LO_GB202                (FORGE_HUBMMU0_PRI_BASE + 0xA824u)
#define FORGE_WPR2_ADDR_HI_GB202                (FORGE_HUBMMU0_PRI_BASE + 0xA828u)
#define FORGE_WPR_BLOCK_GRANULARITY             0x00020000ull /* 128 KiB */

#define FORGE_PGSP_FALCON_MAILBOX0              0x00110040u
#define FORGE_PGSP_FALCON_MAILBOX1              0x00110044u
#define FORGE_PGSP_QUEUE_HEAD_BASE              0x00110C00u /* + i*8 */
#define FORGE_PGSP_QUEUE_TAIL_BASE              0x00110C04u /* + i*8 */
#define FORGE_PGSP_MSGQ_HEAD_BASE               0x00110C80u /* + i*8 */
#define FORGE_PGSP_MSGQ_TAIL_BASE               0x00110C84u /* + i*8 */

#define FORGE_MCTP_MAGIC                        0x4D435450u /* "MCTP" */
#define FORGE_MCTP_MAGIC_SEEN                   0x5345454Eu /* "SEEN" */
#define FORGE_NVDM_TYPE_RM_RPC                  0x25u
#define FORGE_NVDM_TYPE_GMCAPI                  0x26u
#define FORGE_VGPU_RPC_SIGNATURE                0x43505256u /* "VRPC" */
#define FORGE_VGPU_RPC_HEADER_VERSION_3_0       0x03000000u

#define FORGE_DEFAULT_CMD_QUEUE_SIZE            0x00040000u /* 256 KiB */
#define FORGE_DEFAULT_STATUS_QUEUE_SIZE         0x00080000u /* 512 KiB */
#define FORGE_QUEUE_ELEM_SIZE_MIN               0x00001000u /* 4 KiB */
#define FORGE_QUEUE_ELEM_SIZE_MAX               0x00010000u /* 64 KiB */

#define FORGE_GSP_FW_WPR_META_MAGIC             0xDC3AAE21371A60B3ull
#define FORGE_GSP_FW_WPR_META_VERIFIED          0xA0A0A0A0A0A0A0A0ull
#define FORGE_GSP_FMC_BOOT_PARAMS_MAGIC         0x20434D46u /* "FMC " LE */

#define FORGE_USERMODE_NOTIFY_CHANNEL_PENDING   0x00000090u
#define FORGE_VF_DOORBELL_GB202                 0x00030090u
#define FORGE_VF_DOORBELL_RUNLIST_ENABLE_BIT    (1u << 30)

/* ---- Wire Struct Layouts ---- */
typedef struct {
    uint16_t version_major;
    uint16_t version_minor;
    uint32_t size;
    uint32_t msg_size;
    uint32_t msg_count;
    uint32_t entry_off;
    uint32_t reserved[3];
} forge_msgq_tx_header_t;

typedef struct {
    uint8_t auth_tag[16];
} forge_gsp_enc_tag_t;

typedef struct {
    uint32_t mctp_magic;
    uint32_t mctp_payload_size;
    uint32_t mctp_header;
    uint32_t nvdm_header;
    uint32_t nvdm_payload_size;
    uint32_t reserved;
} forge_gsp_msgq_elem_noenc_t;

typedef struct {
    uint32_t            mctp_magic;
    uint32_t            mctp_payload_size;
    uint32_t            mctp_header;
    uint32_t            nvdm_header;
    forge_gsp_enc_tag_t enc_tag;
    uint32_t            nvdm_payload_size;
    uint32_t            reserved;
} forge_gsp_msgq_elem_enc_t;

typedef struct {
    uint32_t header_version;
    uint32_t signature;
    uint32_t length;
    uint32_t function;
    uint32_t rpc_result;
    uint32_t rpc_result_private;
    uint32_t sequence;
    uint32_t cpu_rm_gfid;
} forge_rpc_msg_hdr_v3_t;

typedef struct {
    uint64_t id8;
    uint64_t pa;
    uint64_t size;
    uint8_t  kind;
    uint8_t  loc;
} forge_libos_mem_region_arg_t;

typedef struct {
    uint32_t entry0;
    uint32_t entry1;
} forge_gpfifo_entry_t;

/* ---- Compile-Time ABI Assertions ---- */
_Static_assert(sizeof(forge_msgq_tx_header_t) == 32, "msgqTxHeader size");
_Static_assert(offsetof(forge_msgq_tx_header_t, version_major) == 0, "msgq versionMajor");
_Static_assert(offsetof(forge_msgq_tx_header_t, version_minor) == 2, "msgq versionMinor");
_Static_assert(offsetof(forge_msgq_tx_header_t, size) == 4, "msgq size");
_Static_assert(offsetof(forge_msgq_tx_header_t, msg_size) == 8, "msgq msgSize");
_Static_assert(offsetof(forge_msgq_tx_header_t, msg_count) == 12, "msgq msgCount");
_Static_assert(offsetof(forge_msgq_tx_header_t, entry_off) == 16, "msgq entryOff");
_Static_assert(offsetof(forge_msgq_tx_header_t, reserved) == 20, "msgq reserved");

_Static_assert(sizeof(forge_gsp_enc_tag_t) == 16, "encryptionTag size");
_Static_assert(sizeof(forge_gsp_msgq_elem_noenc_t) == 24, "GSP_MSG_QUEUE_ELEMENT noEncryption size");
_Static_assert(offsetof(forge_gsp_msgq_elem_noenc_t, nvdm_payload_size) == 16, "noEnc nvdmPayloadSize");
_Static_assert(sizeof(forge_gsp_msgq_elem_enc_t) == 40, "GSP_MSG_QUEUE_ELEMENT withEncryption size");
_Static_assert(offsetof(forge_gsp_msgq_elem_enc_t, enc_tag) == 16, "enc tag offset");
_Static_assert(offsetof(forge_gsp_msgq_elem_enc_t, nvdm_payload_size) == 32, "enc offset / nvdmPayloadSize");
_Static_assert(sizeof(forge_gsp_msgq_elem_enc_t) ==
               sizeof(forge_gsp_msgq_elem_noenc_t) + sizeof(forge_gsp_enc_tag_t),
               "enc/noEnc delta");

_Static_assert(sizeof(forge_rpc_msg_hdr_v3_t) == 32, "rpc_message_header_v03_00 size");
_Static_assert(offsetof(forge_rpc_msg_hdr_v3_t, signature) == 4, "rpc signature");
_Static_assert(offsetof(forge_rpc_msg_hdr_v3_t, function) == 12, "rpc function");
_Static_assert(offsetof(forge_rpc_msg_hdr_v3_t, sequence) == 24, "rpc sequence");

_Static_assert(sizeof(forge_libos_mem_region_arg_t) == 32, "LibosMemoryRegionInitArgument size");
_Static_assert(offsetof(forge_libos_mem_region_arg_t, pa) == 8, "libos pa");
_Static_assert(offsetof(forge_libos_mem_region_arg_t, size) == 16, "libos size");
_Static_assert(offsetof(forge_libos_mem_region_arg_t, kind) == 24, "libos kind");
_Static_assert(offsetof(forge_libos_mem_region_arg_t, loc) == 25, "libos loc");

_Static_assert(sizeof(forge_gpfifo_entry_t) == 8, "GP_ENTRY size");

#endif /* FORGE_GSP_ABI_CHECK_H */
