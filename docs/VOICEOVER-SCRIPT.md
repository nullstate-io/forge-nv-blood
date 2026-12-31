# Forge RTX 5090 Blood Driver: Voiceover Script

Status: draft (not locked)
Target runtime: 2:05 to 2:20 (estimated at ~155 to 165 wpm narration)
Format: SAY / SCREEN / SEE beats (spoken voiceover, US English, ASCII punctuation)

## Frame Zero
Line 1: RTX 5090 LINUX DRIVER
Line 2: REBUILT IN BLOOD
Line 3: 10-BIT HDR | 2-HOUR SOAK PASS

## Title Pair
Title: We Rebuilt the Linux RTX 5090 Driver in Blood
Subtitle: One workstation, zero dead server code, real 10-bit HDR over Moonlight.

## Beat-by-Beat Script

### Beat 1: Hook (0:00 to 0:15)
SAY: Your stock NVIDIA Linux driver ships with code for data centers, NVLink switches, and boards your desktop does not have. We stripped it down for one RTX 5090. Then we rebuilt the layer around it in Blood.
SCREEN: `RTX 5090 (GB202) | 69 BLOOD FILES | 17,961 LOC`
SEE: Cyberpunk 2077 gameplay on Forge, FPS counter readable in the top left corner, cutting straight to the Blood build summary.

### Beat 2: Why Stock Hurts (0:15 to 0:30)
SAY: On a Ryzen 9 9950X3D, the default driver sprays GPU interrupts across the V-Cache cores your games want. Worse, stock Sunshine on X11 drops 10-bit HDR straight back to 8-bit SDR.
SCREEN: `CCD0: GAMES | CCD1: GPU IRQS | X11 SUNSHINE: 8-BIT SDR`
SEE: Clean split graphic of CCD0 (3D V-Cache) and CCD1 (high-frequency cores), followed by a frame showing Sunshine falling back from 10-bit HDR to 8-bit SDR.

### Beat 3: The Blood Stack (0:30 to 0:50)
SAY: So we moved the control layer into Blood. That comes out to 69 Blood files and 17,961 lines of code across kernel and userspace. All four kernel modules together sit at 12.7 megabytes resident. And modeset links with zero `.o_binary` blob.
SCREEN: `69 BLOOD FILES | 17,961 LOC | 12.7 MB RESIDENT | 0 .o_binary IN MODESET`
SEE: `/proc/modules` resident byte readout beside the `kernel/modeset` build output showing all eight `nvKmsKapi` symbol CRCs matching stock.

### Beat 4: Local Game Numbers (0:50 to 1:18)
SAY: Now for the games. In DOOM: The Dark Ages, stock averaged 94.7 FPS. Our final driver hit 99.6 FPS. Its 0.1 percent lows climbed from 65.08 to 70.9. Expedition 33 moved from 97.6 to 98.5 FPS. Cyberpunk at 1080p Low went from 240.9 to 242.7 FPS.
SCREEN: `DOOM TDA: 94.7 -> 99.6 FPS | 0.1%: 65.08 -> 70.9 | E33: 97.6 -> 98.5 | CP2077 AT 1080P: 240.9 -> 242.7`
SEE: Side-by-side benchmark bar overlay on DOOM: The Dark Ages (`m2_hebeth`), Expedition 33 traversal, and Cyberpunk 2077 at 1080p Low footage.

### Beat 5: Real 10-bit HDR Over Moonlight (1:18 to 1:45)
SAY: Streaming is where the difference really shows. On the earlier Stage 2A driver, Cyberpunk at 4K at 120 AV1 jumped from 153.1 to 171.5 FPS. That is up 12 percent, with zero network drops. On the final stack, Moonlight runs actual 10-bit HDR. At 4K at 120 AV1, network drops stayed at zero percent. Helios decoded each frame in 2.91 milliseconds. At 4K at 240 AV1 HDR, decode hit 2.23 milliseconds. Network drops stayed at zero.
SCREEN: `STAGE 2A CP2077 STREAM: 153.1 -> 171.5 FPS (+12.0%) | FINAL 4K120 AV1 HDR: 0.0% DROP | 2.91 MS | 4K240 AV1 HDR: 0.0% DROP | 2.23 MS`
SEE: Cyberpunk 2077 streamed live to Moonlight on Helios with the client stats overlay showing `10-bit`, HDR active, `0.00%` network drops, and decode latency.

### Beat 6: Two-Hour Soak Test (1:45 to 2:04)
SAY: A fast benchmark means nothing if it leaks after twenty minutes. We ran a two-hour soak across 1,417 samples. Halfway through, it switched from 4K at 120 to 4K at 240 with 10-bit HDR AV1. Kernel memory delta was zero bytes. Slab delta was zero. Kernel warnings were zero.
SCREEN: `2-HR SOAK: PASS | 1,417 SAMPLES | KERNEL RSS DELTA: 0 B | SLAB DELTA: 0 | DMESG DELTA: 0`
SEE: Two-hour soak time-series plot (`samples.jsonl`) showing flat kernel RSS (`12,718,080` bytes), flat ref slab (`34` to `34`), and peak GPU temp at `64.2 C`.

### Beat 7: Honest Limits and Repo (2:04 to 2:24)
SAY: Two honest limits stay on the table. NVIDIA's signed GSP firmware stays as the hardware root of trust. And local 4K Cyberpunk saw a 0.1 percent low dip, from 83.0 down to 73.5 FPS. That tradeoff sits right beside every win in the table. Check out the code and raw logs at https://github.com/nullstate-io/forge-nv-blood.
SCREEN: `CAVEATS: SIGNED GSP FIRMWARE STAYS | CP2077 4K 0.1% LOW: 83.0 -> 73.5 FPS | https://github.com/nullstate-io/forge-nv-blood`
SEE: Plain dark end card showing the two caveats above the full repository URL and raw benchmark path.

## Fact Sheet (exact source values)
* Blood footprint (`baseline/runs/final/FINAL-BENCH-TABLE.md`): 69 Blood files, 17,961 Blood LOC; 92 C/H files, 51,406 C/H LOC.
* Resident kernel modules (`final`, `/proc/modules`): `nvidia` 8,970,240 + `nvidia_modeset` 1,499,136 + `nvidia_drm` 180,224 + `nvidia_uvm` 2,068,480 = **12,718,080 B** (12.7 MB decimal, 12.1 MiB binary).
* Modeset zero-`.o_binary` build: `kernel/modeset/Kbuild` (0 `.o_binary` refs), `kernel/modeset/nvidia-modeset.ko` (8/8 exact `nvKmsKapi*` CRCs).
* `doom_tda_bench` (`m2_hebeth`, `n=3`): stock `94.72` avg / `65.08` 0.1% low vs `final` `99.61` avg / `70.94` 0.1% low (raw built-in JSON).
* `e33_traversal`: stock `97.61` vs `final` `98.45` (+0.9%).
* `CP2077 at 1080p Low`: stock `240.86` vs `final` `242.71` (+0.8%).
* `cp2077_ian` (local 4K240 DLSS Auto): stock `166.17` avg / `83.01` 0.1% low vs `final` `166.44` avg / `73.52` 0.1% low.
* `cp2077_ian_stream` (Stage 2A, 4K120 AV1 80 Mbps): stock `153.13` vs `stage2a` `171.54` (+12.0%), `0.33%` -> `0.00%` network drops.
* `baseline/runs/final-moonlight/parsed-4k120-av1-240cap.json`: 10-bit HDR active, 4K120 AV1 80 Mbps stream (`3840x2160x120`), `0.0%` network drops, `2.91 ms` decode avg.
* `baseline/runs/final-moonlight/parsed-4k240-av1.json`: 10-bit HDR active, 4K240 AV1 100 Mbps (`3840x2160x240`), `0.0%` network drops, `2.23 ms` decode avg.
* `baseline/runs/stage4-soak/summary.json`: verdict `PASS`, `1,417` samples, `7,197.82 s` (~2 hr), `4K120 with 10-bit HDR AV1` -> `4K240 with 10-bit HDR AV1`, `kernel_rss_delta_bytes=0` (`12,718,080`), `ref_slab_used_delta=0` (`34` -> `34`), `dmesg.warn_delta=0`, `dmesg.critical_delta=0`, max GPU temp `64.2 C`.
* Public repo URL: `https://github.com/nullstate-io/forge-nv-blood`.
