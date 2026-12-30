# PA32UCDM 4K240 / DSC Diagnosis (Read-Only, 2026-12-31)

No display mode, Xorg config, EDID, or service was modified. `display/try-mode.sh` and `display/candidates/*` are staged but NOT executed or installed.

## 1. Link Physics (Why 4K240 RGB Always Needs DSC)
- Monitor: **ASUS ProArt PA32UCDM** on `HDMI-0` (`card1-HDMI-A-1`).
- Ports (per ASUS specs / PCWorld): **1x HDMI 2.1 FRL**, **2x Thunderbolt 4** (no DisplayPort input). RTX 5090 has no USB-C, so HDMI 2.1 FRL is the only link.
- Maximum FRL payload: **4x12 Gbps = 48 Gbps raw / 42.67 Gbps payload** (Xorg reports `42666.7 MHz maximum pixel clock`).
- DisplayID 4K240 DTD pixel clock: **`2462.46 MHz`** (`4224 x 2429 x 240.004 Hz`).
  - RGB/4:4:4 @ **10 bpc** (current `max_output_color_depth=10`): `2462.46M * 30 bpp = 73.87 Gbps` -> **DSC mandatory**.
  - RGB/4:4:4 @ **8 bpc**: `2462.46M * 24 bpp = 59.10 Gbps` -> **DSC mandatory**.
  - YCbCr 4:2:0 @ **8 bpc**: `29.55 Gbps` (fits FRL 4x12G uncompressed); @ **10 bpc**: `36.94 Gbps` (fits FRL 4x12G uncompressed).
  - Over HDMI, YCbCr 4:2:2 uses a 24 bpp container, so it does not save bandwidth.

## 2. Full 3-Block EDID Facts (`display/edid-pa32ucdm.bin`, 384 bytes)
- **Block 0 (Base EDID 1.3):** AUS `12807`, `PA32UCDM`, manufactured week 34 of 2025. Range limits: `48-240 Hz V`, `15-250 kHz H`, max dotclock `2470 MHz`. DTD 1: `3840x2160 @ 60.00 Hz` (`533.280 MHz`).
- **Block 1 (CTA-861 Rev 3) — HDMI Forum VSDB (OUI `C4-5D-D8`):**
  - `Version: 1`, `Maximum TMDS Character Rate: 600 MHz`, `SCDC Present`
  - `Max Fixed Rate Link`: `3/6 Gbps` on 3 lanes; `6/8/10/12 Gbps` on 4 lanes (`FRL6`)
  - `Supports 10 bpc & 12 bpc Deep Color 4:2:0`
  - `Supports VESA DSC 1.2a compression`, `Compressed Video Transport for 4:2:0`, `10 bpc`, and `12 bpc`
  - `DSC Max Slices`: up to `8 slices`, up to `(340 MHz / Ksliceadjust)` per slice
  - `DSC Max FRL`: `6/8/10/12 Gbps` on 4 lanes
  - `Max bytes in a line of chunks`: `53248`
  - `VRRmin/VRRmax`, `ALLM`, `QMS`: **not advertised** in HDMI Forum VSDB.
  - `HDR Static Metadata`: SDR, HDR gamma, ST2084 (PQ), HLG; max luminance `1015.2 cd/m^2`, max FALL `265.0 cd/m^2`.
- **YCbCr 4:2:0 Capability Map Data Block (Block 1):**
  - **Only** `VIC 118` (`3840x2160@120`), `VIC 117` (`3840x2160@100`), `VIC 97` (`3840x2160@60`), `VIC 96` (`3840x2160@50`).
  - **4K240 is NOT in the YCbCr 4:2:0 Capability Map or Video Data Block.**
- **Block 2 (DisplayID 1.2):**
  - `3840x2160 @ 240.003602 Hz`, **`2462.460 MHz`**, Hfront 48 / Hsync 32 / Hback 304 (`htotal 4224`, **384 px H-blank**), Vfront 3 / Vsync 5 / Vback 261 (`vtotal 2429`, **269 line V-blank**).
  - `3840x2160 @ 59.912 Hz` (`532.500 MHz`, preferred), `@ 29.952 Hz` (`262.500 MHz`), `@ 23.970 Hz` (`209.500 MHz`), `2560x1440 @ 59.951 Hz` (`241.500 MHz`).
- **All 3840x2160 timings:** 240.00 Hz (`2462.46 MHz`, DisplayID), 120.00 Hz (`1188.00 MHz`, VIC 118), 100.00 Hz (`1188.00 MHz`, VIC 117), 60.00 Hz (`533.28 MHz` DTD 1 / `594.00 MHz` VIC 97), 59.91 Hz (`532.50 MHz`, DisplayID), 50.00 Hz (`594.00 MHz`, VIC 96), 30/25/24 Hz (`297.00 MHz`, HDMI/CTA VICs), 29.95 Hz (`262.50 MHz`), 23.97 Hz (`209.50 MHz`).
- Note: `/sys/class/drm/card1-HDMI-A-1/edid` exposed only 256 bytes (Blocks 0–1); `xrandr --verbose` exposed the full **384 bytes** (Blocks 0–2, matching `HDMI Forum EDID Extension Override Data Block: 2`).

## 3. Past 240 Hz Attempts & `dmesg` Check
- `/var/log/Xorg.0.log.old` shows three `3840x2160_240` mode sets (no `NVRM` or `Xid` errors logged by `nvidia-modeset`):
  - `[   8.760]` `Setting mode "HDMI-0: 3840x2160_240 @3840x2160 +0+0 {AllowGSYNCCompatible=On, ...}"` -> next mode probe `0.865 s` later.
  - `[ 858.971]` `Setting mode "HDMI-0:3840x2160_240+0+0{AllowGSYNC=Off}"` -> **25.2 s gap**, then `[884.221]` reverted to `3840x2160_120`.
  - `[ 894.465]` `Setting mode "HDMI-0:3840x2160_240+0+0{AllowGSYNCCompatible=On}"` -> **25.2 s gap** before next probe.
- **`dmesg` stack trace at `[270962.034888]`:** **Unrelated to 240 Hz.** It occurred ~122 min before this check (275 s after `sp5100_tco` load) and is a benign `WARNING: kernel stack frame pointer ... in chrome:2535 has bad value` inside `kgspHealthCheck_TU102` / `_kgspRpcDrainEvents` / `nvkms_unlocked_ioctl` triggered by our `perf record -g` frame-pointer unwinder.

## 4. NVIDIA `620.70.10` Driver Knobs (Doc + Open-GPU Source Audit)
Source ref: `NVIDIA/open-gpu-kernel-modules` tag **`620.70.10`** + `/usr/share/doc/nvidia-driver-open/README.txt.gz` + `/usr/src/nvidia-620.70.10/nvidia-modeset/nvidia-modeset-linux.c`.

| Knob | Location | Behavior / Relevance |
|---|---|---|
| `nvidia_modeset.max_output_color_depth` (current: **`10`**) | `nvidia-modeset-linux.c:96` | Capping to `8` reduces 4K240 RGB uncompressed rate from `73.87` to `59.10 Gbps`, lowering DSC ratio on FRL6. Requires modprobe + `update-initramfs -u` + reboot. |
| `nvidia_modeset.force_frl_rate` (current: `0`) | `nvidia-modeset-linux.c:123`, `nvkms-hdmi.c:2752-2767,2943` | `0`=default, `1`=max FRL **with `forceDisableDSC=TRUE`**, `2`=max FRL **with DSC**. Mode `1` would reject 4K240 RGB (needs DSC); mode `2` forces max FRL6 + DSC. |
| `nvidia_modeset.debug_force_color_space` (current: `0`) | `nvidia-modeset-linux.c:102`, `nvkms-dpy.c:3822-3849`, `os-interface.h:70-76` | `0`=NONE, `1`=RGB, `2`=YUV444, `3`=YUV422. **No YUV420 value exists.** |
| `nvidia_modeset.disable_hdmi_frl` (current: `N`) | `nvidia-modeset-linux.c:87`, `nvkms-hdmi.c:2371` | Disables HDMI 2.1 FRL completely (caps at TMDS 600 MHz -> no 4K120/240 RGB). |
| `Option "ModeValidation" "MaxOneHardwareHead"` | `README.txt.gz:13006-13023`, `nvkms-hdmi.c:2773-2776` | Disables 2Heads1Or. Per `nvkms-hdmi.c:2776`, 2Heads1Or without `NV_YUV420_MODE_HW` forces DSC; forcing single-head avoids 2Heads1Or if unneeded. |
| `Option "ModeValidation" "PreferHDMIFrlMode"` | `README.txt.gz:13033` | Prefers FRL when possible (4K240 already uses FRL). |
| `Option "ModeValidation" "NoEdidHDMI2Check"` | `README.txt.gz:12997` | Disables HDMI 2.0 4:2:0 validation check; does not add a DSC-off toggle. |
| `nvkms-hdmi.c:149` | `open-gpu-kernel-modules` | `// XXX HDR TODO: Support YUV420 + HDR` — confirms **no YUV420 + HDR10** in stock NVKMS! |
| **No `DisableDSC` option exists** | README + `nvkms-hdmi.c:2744` | `NVKMS_DSC_MODE_FORCE_DISABLE` is internal only; not exposed as an Xorg option or module param. |

## 5. Known Issues (Web Research)
- **ASUS PA32UCDM firmware:** Latest cited release (`MCM109`) fixes preset-switch black-screen flicker, adds no-blanking preset switch, fixes Light Sync vs OLED Screen Saver conflict, and preserves Uniform Brightness settings ([ASUS Support](https://www.asus.com/us/support/faq/1041883/)). High-bandwidth HDMI 2.1 FRL+DSC handshake stability relies on current monitor firmware + certified cable.
- **NVIDIA Linux 59x–620 HDMI 2.1 FRL+DSC 4K240:** Community/NVIDIA forum reports document static/snow, flicker strips, cursor/split-screen scanout artifacts, and wake-from-standby SCDC/FRL failures at 4K240 with DSC on OLED panels. Common mitigations are certified Ultra High Speed cables, dropping to 120/144 Hz, or disabling VRR/G-SYNC Compatible.

## 6. Ranked Candidate Fixes
1. **(A) Certified Ultra High Speed HDMI 2.1 cable (≤2 m, 48 Gbps)** — Lowest risk, instant revert. At 4K240 DSC, FRL6 runs 4x12G where marginal cables produce sparkles, dropouts, or blackouts.
2. **(B) Update PA32UCDM firmware** (check OSD -> Information vs `MCM109`) — Low risk, fixes known ASUS OLED blanking/handshake issues.
3. **(D1) Lower output depth to 8 bpc (`candidates/d-8bpc-frl.conf`)** — Low risk, revert by removing file + `update-initramfs -u` + reboot. Reduces DSC compression ratio (`73.87 -> 59.10 Gbps`). Trade-off: 8-bit SDR desktop instead of 10-bit.
4. **(C) Custom CVT-RB2 4K240 ModeLine (`candidates/c-cvt-rb2-240.conf`)** — Low/medium risk, needs Xorg restart (revert: delete file, restart X). Cuts pixel clock from `2462.46` to `2285.20 MHz` (`-177.26 MHz`), reducing FRL/DSC pressure. Some monitors reject non-EDID timings.
5. **(D2) Force YCbCr 4:2:0 without DSC via CustomEDID** — **Not directly viable from `edid-pa32ucdm.bin`** because 4K240 is a DisplayID DTD (`Block 2`), not in Block 1's `YCbCr 4:2:0 Capability Map` (`VIC 118/117/97/96` only), and stock NVKMS has no `YUV420 + HDR` (`nvkms-hdmi.c:149`). Would also soften colored text on a ProArt panel.
6. **(E) Blood-native NVKMS DSC/FRL policy (Stage 2B)** — Long-term; gives explicit DSC bpp/slice/FRL rate control and YUV420+HDR policy. Out of scope until Stage 2.

## 7. Live Tests (2026-12-31, Ian watching screen)
- **Cable / FW verified by Ian:** 1 m certified Ultra High Speed HDMI 2.1 cable, clean at 4K240 on Windows with same cable; monitor firmware `MCM109`. Glitch: half-screen white/colored lines.
- **Repro (`3840x2160_240`, RGB, `nvidia_modeset.debug=1`):** `half-screen lines`. `dmesg` logged only two `HdmiPacketLibrary: MoreInfoframe` lines (`head=3 subdev=0`).
- **NVKMS upstream diff (`620.70.10` vs `620.73.04` / `620.85.02`):** `nvkms-hdmi.c` and `nvkms-modeset.c` are **unchanged** across all three releases.
- **`ModeDebug` + `MaxOneHardwareHead`:** EDID `3840x2160_240` (`2462.46 MHz`) validated with `DSCPassThrough: No` and **`DualHead Mode: No`** — ruling out 2Heads1Or. Live 60 s test at `240.004 Hz` (`CurrentColorSpace=0` RGB) still showed **`half-screen lines`**. (Note: custom modelines were rejected only because `NoHorizSyncCheck` wasn't set against the EDID's `15-250 kHz` range.)
- **T1a (`ColorSpace=2` / YCbCr444 @ `240.004 Hz`):** `half-screen lines at 240`.
- **T1b (`ColorSpace=1` / YCbCr422 @ `240.004 Hz`, `CurrentColorRange=1` Limited):**
  - Run 1: **`clean at 240`**
  - Run 2: **`clean at 240`**
  - Run 3 + 60 s motion/window-drag check: **`clean at 240 — motion and cursor look solid`**

## 8. Final Persisted Fix (2026-12-31)
- Root cause: single-head `RGB` / `YCbCr444` at `3840x2160 @ 240.004 Hz` over HDMI 2.1 FRL + DSC on `PA32UCDM` (`620.70.10`) produces half-screen line corruption; switching to **`YCbCr422` (`NV_CTRL_COLOR_SPACE_YCbCr422 = 1`)** eliminates it completely.
- Note: Xorg `Option "ColorSpace"` accepts only `"RGB"` and `"YCbCr444"` (`README.txt.gz:13054-13075`), logging `Unrecognized ColorSpace token "YCbCr422"` if placed in `xorg.conf`.
- **Persisted via Forge's existing hook:**
  - `/etc/X11/xorg.conf.d/10-forge-nvidia.conf` (saved as `display/final-10-forge-nvidia.conf`): `MaxOneHardwareHead`, `120 Hz` first (safe boot), `240 Hz` and `60 Hz` available, `ModeDebug` removed. Backup at `10-forge-nvidia.conf.stock` and `display/backup/10-forge-nvidia.conf.orig`.
  - `/home/ian/.config/forge/display-mode.sh` (saved as `display/final-display-mode.sh`, called by `/usr/local/bin/forge-x11-init`): sets `nvidia-settings -a "[dpy:HDMI-0]/ColorSpace=1"` **before** `CurrentMetaMode="HDMI-0: 3840x2160_240 +0+0 {AllowGSYNC=Off}"`.
- **Post-restart verification (`sudo systemctl restart greetd`):** `Xorg :0 ready after 18s`, `RefreshRate3=240.004 Hz`, `CurrentColorSpace=1`, `CurrentColorRange=1`, `nvidia_modeset.debug=0`, zero ColorSpace warnings in `/var/log/Xorg.0.log`.
- **Trade-off:** YCbCr 4:2:2 limited range (slight chroma subsampling on fine colored text vs RGB). T2 (custom lower-clock modelines) and T3 (8 bpc RGB via `max_output_color_depth=8`) remain untested alternatives if full RGB 4:4:4 at 240 Hz is ever wanted.
