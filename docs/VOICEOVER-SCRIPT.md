# forge-nv-blood Voiceover Script

Status: draft (ready for Ian's read)
Creators: Ian Miles and Antigravity
Target length: ~95 to 110 seconds (about 285 spoken words at ~170 wpm; adjust to Ian's natural read pace)
Repository: https://github.com/nullstate-io/forge-nv-blood

## Frame Zero (Sound Off)
Line 1: RTX 5090 LINUX DRIVER
Line 2: REBUILT IN BLOOD
Line 3: +12% FPS STREAMING · 1.58 MS 4K HDR

## Title Pair
Title: We Stripped Down the Linux RTX 5090 Driver (And Got +12% FPS)
Subtitle: One workstation, zero dead server code, real 4K 10-bit HDR AV1.

## Beat-by-Beat Script

### Beat 1: Hook (0:00 to 0:11)
SAY: Your stock NVIDIA Linux driver carries code for data centers, NVLink switches, and Tegra boards your gaming PC does not have. We stripped it out for one RTX 5090 and got 12 percent more FPS while streaming.
SCREEN: `+12.0% FPS · 4K120 AV1 STREAMING`
SEE: Fast opening cut of Cyberpunk 2077 El Coyote Cojo bar (`cp2077-blood-driver-4k60.mp4`), MangoHud FPS visible in the top-left corner.

### Beat 2: The Problem (0:11 to 0:26)
SAY: On a Ryzen 9 9950X3D, the default driver sprays GPU interrupts right across the 3D V-Cache cores your games want. And stock Sunshine on X11 flat-out kills 10-bit HDR, kicking you back to 8-bit SDR.
SCREEN: `CCD0 = GAMES · CCD1 = GPU IRQS · X11 SUNSHINE = 8-BIT SDR ONLY`
SEE: Simple diagram showing 9950X3D CCD0 (V-Cache) vs CCD1 (high-frequency), then flashing red on `cuda::cuda_t`.

### Beat 3: What We Built (0:26 to 0:44)
SAY: So instead of porting NVIDIA's C driver line by line, Antigravity and I rebuilt the layer in Blood. We built a compiler path that runs Blood inside Linux Ring-0, deleted 34 dead C files, 14,732 lines of ballast, and swapped in 169 tiny Blood stubs. All 8 GPU interrupts stay pinned to the frequency CCD.
SCREEN: `34 DEAD C FILES CUT · 14,732 LOC REMOVED · 169 BLOOD STUBS · -106,496 B KERNEL RAM`
SEE: Terminal scrolling Blood Ring-0 build and `/proc/driver/forge-nv/stats` readout, cutting to `nvidia.ko` size delta.

### Beat 4: Gaming & Live Moonlight Numbers (0:44 to 1:06)
SAY: Here is what changed in real games. Streaming Cyberpunk 2077 at 4K 120 AV1 over Moonlight jumped from 153 to 171.5 FPS, with 0.1 percent lows up 12.3 percent, zero network drops, and Mac decode time cut from 5.74 milliseconds to 3.36. Without streaming, DOOM: The Dark Ages hit 96.3 FPS with 0.1 percent lows up 2.8 percent, Expedition 33 improved its 0.1 percent lows too, and Cyberpunk 1080p Low 0.1 percent lows jumped 30.2 percent.
SCREEN: `CP2077 STREAM: 153.1 -> 171.5 FPS (+12.0%) · 0.00% NET DROPS · 3.36 MS DECODE · DOOM TDA: 96.3 FPS (+1.5%) · E33 0.1%: +1.9% · CP2077 1080P 0.1%: +30.2%`
SEE: Side-by-side stat bars over `cp2077-blood-driver-4k60.mp4` and `doom-tda-blood-driver-4k60.mp4` (`Hebeth` benchmark HUD graphs visible).

### Beat 5: Zero-Copy 10-bit HDR (1:06 to 1:26)
SAY: Then we fixed 10-bit HDR properly. Our 119 kilobyte Blood Vulkan layer hands GPU frames straight to our 219 kilobyte Blood NVENC encoder with zero copies and no X11. On Blackwell, 4K 10-bit HDR AV1 encodes in 1.58 milliseconds, less than half of a 240 hertz frame. Live inside Cyberpunk 2077, it grabbed 6,100 straight frames in 10-bit HDR while holding 157.8 FPS.
SCREEN: `119 KB VK LAYER · 219 KB NVENC · 1.580 MS 4K 10-BIT HDR AV1 · 6,100 LIVE CP2077 FRAMES · 157.8 FPS`
SEE: Cut to `cp2077-blood-zerocopy-preview-4k60.mp4` (El Coyote Cojo bar, `FPS: 157` in top-left, real 10-bit HDR AV1 source `cp2077-blood-zerocopy-10bit-av1.mp4`).

### Beat 6: Honest Caveat & Close (1:26 to 1:42)
SAY: Let us be honest about what stays. NVIDIA's signed GSP firmware stays as the hardware root of trust, and the clean-room GSP and VRAM engines are still in simulation tests. Even so, the whole live stack, raw benchmarks, and crash-recovery safety net are open on GitHub right now. Check it out at github.com/nullstate-io/forge-nv-blood.
SCREEN: `github.com/nullstate-io/forge-nv-blood` · `Created by Ian Miles & Antigravity`
SEE: Clean dark end-card showing the GitHub URL, creator credits, and 26-second `sp5100_tco` watchdog recovery note.

## Fact Sheet
- `cp2077_ian_stream`: Stock `153.13` -> Stage 2A `171.54` (+12.0%), 0.1% `71.65` -> `80.44` (+12.3%), net drops `0.33%` -> `0.00%`, decode `5.74 ms` -> `3.36 ms` (`-41.5%`). Source: `baseline/runs/{stock,stage2a}/aggregate.json` & `stream-telemetry.json`.
- `cp2077_1080p_low`: 0.1% `83.42` -> `108.58` (+30.2%). Source: `bench/BENCH-TABLE.md`.
- `doom_tda_bench` (`Hebeth` built-in JSON): `94.85` -> `96.30` (+1.5%), 0.1% `64.86` -> `66.69` (+2.8%). Source: `bench/BENCH-TABLE.md`.
- `e33_traversal` (`n=3` verified Lumière terrace): `97.61` -> `97.78` (+0.2%), 0.1% `71.45` -> `72.78` (+1.9% vs Stock, +2.5% vs Tuned). Source: `baseline/runs/stage2a/aggregate.json`.
- Dead C shed: 34 files / 14,732 LOC replaced by 169 Blood stubs; `nvidia.ko` resident `-106,496 B`. Source: `docs/FORGE-NV-BLOOD-REPORT.md`.
- Stage 3 zero-copy: `libVkLayer_forge_present.so` `119 KB`, `forge-nvenc` `219 KB`, `1.580 ms` 4K `ABGR10 -> yuv420p10le` AV1 (`P1`, `aq=off`), live `cp2077_ian` `157.76 FPS` (+3.0% vs NvFBC `153.13`), `6,100` frames clip run. Source: `baseline/runs/stage3/`.
