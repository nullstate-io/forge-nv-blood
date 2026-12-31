#ifndef FORGE_NV_MODESET_CORE_H
#define FORGE_NV_MODESET_CORE_H

#ifdef __KERNEL__
#include <linux/types.h>
#define FORGE_MS_STATIC_ASSERT _Static_assert
#else
#include <stdint.h>
#define FORGE_MS_STATIC_ASSERT _Static_assert
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t  s32;
#endif

#define FORGE_MS_PA32UCDM_WIDTH            3840U
#define FORGE_MS_PA32UCDM_HEIGHT           2160U
#define FORGE_MS_PA32UCDM_NATIVE_MHZ       240004U
#define FORGE_MS_COLORSPACE_YCBCR422       1U
#define FORGE_MS_COLOR_RANGE_LIMITED       1U
#define FORGE_MS_HDR_EOTF_ST2084           2U

enum forge_ms_head_state {
	FORGE_MS_STATE_UNINIT       = 0,
	FORGE_MS_STATE_PROBE        = 1,
	FORGE_MS_STATE_MODE240      = 2,
	FORGE_MS_STATE_VRR_ACTIVE   = 3,
	FORGE_MS_STATE_HDR10_ACTIVE = 4,
	FORGE_MS_STATE_TEARING_FLIP = 5,
	FORGE_MS_STATE_SUSPEND      = 6,
	FORGE_MS_STATE_FAULT        = 7,
};

struct forge_ms_mode_timing {
	u32 hactive;
	u32 vactive;
	u32 htotal;
	u32 vtotal;
	u32 pixel_clk_khz;
	u32 refresh_mhz;
	u32 colorspace;
	u32 color_range;
	u32 bpc;
	u32 frl_lanes;
	u32 frl_rate_gbps;
	u32 dsc_enable;
};
FORGE_MS_STATIC_ASSERT(sizeof(struct forge_ms_mode_timing) == 48, "ModeTiming size");

struct forge_ms_dsc_pps {
	u32 dsc_enable;
	u32 bpc;
	u32 bpp_x16;
	u32 slice_width;
	u32 slice_height;
	u32 slice_count;
	u32 chunk_size;
	u32 _pad;
};
FORGE_MS_STATIC_ASSERT(sizeof(struct forge_ms_dsc_pps) == 32, "DscPpsParams size");

struct forge_ms_hdr_vrr_cfg {
	u32 vrr_enable;
	u32 vrr_min_mhz;
	u32 vrr_max_mhz;
	u32 hdr_enable;
	u32 eotf;
	u32 max_cll;
	u32 max_fall;
	u32 min_luma_x10000;
};
FORGE_MS_STATIC_ASSERT(sizeof(struct forge_ms_hdr_vrr_cfg) == 32, "HdrVrrConfig size");

struct forge_ms_state {
	u32 state;
	u32 prev_state;
	u32 hactive;
	u32 vactive;
	u32 refresh_mhz;
	u32 clamped_refresh_mhz;
	u32 colorspace;
	u32 color_range;
	u32 bpc;
	u32 dsc_active;
	u32 vrr_enabled;
	u32 vrr_min_mhz;
	u32 vrr_max_mhz;
	u32 hdr_enabled;
	u32 hdr_eotf;
	u32 max_cll;
	u32 max_fall;
	u32 last_error;
	u64 atomic_commits;
	u64 tearing_flips;
	u64 sync_flips;
	u64 mode_rejects;
	u64 dsc_rejects;
	u64 hdr_rejects;
	u64 vrr_clamps;
	u64 state_transitions;
	u64 fault_count;
	u64 suspend_count;
};
FORGE_MS_STATIC_ASSERT(sizeof(struct forge_ms_state) == 152, "ModesetState size");

struct forge_ms_snapshot {
	u32 state;
	u32 prev_state;
	u32 hactive;
	u32 vactive;
	u32 refresh_mhz;
	u32 clamped_refresh_mhz;
	u32 colorspace;
	u32 color_range;
	u32 bpc;
	u32 dsc_active;
	u32 vrr_enabled;
	u32 hdr_enabled;
	u32 hdr_eotf;
	u32 max_cll;
	u32 max_fall;
	u32 last_error;
	u64 atomic_commits;
	u64 tearing_flips;
	u64 sync_flips;
	u64 mode_rejects;
	u64 dsc_rejects;
	u64 hdr_rejects;
	u64 vrr_clamps;
	u64 state_transitions;
	u64 fault_count;
	u64 suspend_count;
};
FORGE_MS_STATIC_ASSERT(sizeof(struct forge_ms_snapshot) == 144, "ModesetSnapshot size");

/* Blood Ring-0 entrypoints (forge_nv_modeset_core.o_shipped). */
/* Return codes: 0 = OK, -22 = EINVAL, -34 = ERANGE, -71 = EPROTO. */
extern s32 forge_ms_core_validate_mode(struct forge_ms_state *st,
				       const struct forge_ms_mode_timing *timing,
				       const struct forge_ms_dsc_pps *dsc);
extern s32 forge_ms_core_set_hdr_vrr(struct forge_ms_state *st,
				     const struct forge_ms_hdr_vrr_cfg *cfg,
				     u32 requested_mhz,
				     u32 *out_clamped_mhz);
extern s32 forge_ms_core_record_commit(struct forge_ms_state *st,
				       u32 width, u32 height, u32 refresh_mhz,
				       u32 colorspace, u32 color_range,
				       u32 is_tearing);
extern u64 forge_ms_core_record_flip(struct forge_ms_state *st,
				     u32 is_tearing, u32 vrr_active, u32 hdr_active);
extern s32 forge_ms_core_snapshot(const struct forge_ms_state *st,
				  struct forge_ms_snapshot *out);

#endif
