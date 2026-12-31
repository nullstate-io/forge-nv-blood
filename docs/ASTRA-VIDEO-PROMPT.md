# Astra Promo Video Prompt: forge-nv-blood

Make a fast, sharp 90 to 110 second promo video for **forge-nv-blood**, a first-principles Linux RTX 5090 (`GB202`) driver stack and zero-copy 10-bit HDR streaming engine written in Blood (`0.0.26`).

**Creators to credit clearly:** Ian Miles and Antigravity.
**Mandatory end card URL:** `https://github.com/nullstate-io/forge-nv-blood`

## Source Folder (All Files Ready)
`/Volumes/OWC Envoy Ultra/video/forge-nv-blood-promo/`

### Gameplay Video Clips
1. `cp2077-blood-driver-4k60.mp4` (45 s, 4K60 H.264 High, Cyberpunk 2077 El Coyote Cojo benchmark with live MangoHud FPS visible).
2. `cp2077-blood-zerocopy-preview-4k60.mp4` (10 s, 600 frames, H.264 edit-friendly preview of live Cyberpunk 2077 captured directly out of Vulkan with zero X11/NvFBC copy, `FPS: 157` visible in top-left).
3. `cp2077-blood-zerocopy-10bit-av1.mp4` (10 s, 600 frames, true 4K `yuv420p10le`, `bt2020nc`, `smpte2084` 10-bit HDR AV1 master file straight from our Blood encoder).
4. `doom-tda-blood-driver-4k60.mp4` (50 s, 4K60 H.264 High, DOOM: The Dark Ages `Hebeth` benchmark with live CPU/GPU/Frame graphs on screen).

### Written Materials & Voiceover
- `VOICEOVER-SCRIPT.md`: Ian's exact beat-by-beat voiceover script (follow its `SAY` / `SCREEN` / `SEE` structure and timing).
- `ONE-PAGER-LTT.md`: Plain-English summary for a Linus Tech Tips style audience.
- `FORGE-NV-BLOOD-REPORT.md`: Full technical details, bugs fixed, and honest caveats.
- `BENCH-TABLE.md`: Verified benchmark numbers.
- `README.md`: GitHub repository overview.

## Visual & Editorial Direction
- Aim for crisp PC-enthusiast energy (clean dark background, bold tabular numbers, real gameplay front and center, no cheesy sci-fi tropes or corporate stock graphics).
- Use the verified exact numbers only:
  - Cyberpunk 2077 4K120 AV1 Moonlight stream: **153.13 -> 171.54 FPS (+12.0%)**, 0.1% lows **71.65 -> 80.44 (+12.3%)**, p99.9 **10.594 -> 9.178 ms (-13.4%)**, network drops **0.33% -> 0.00%**, Mac decode **5.74 -> 3.36 ms (-41.5%)**.
  - Cyberpunk 2077 1080p Low 0.1% lows: **83.42 -> 108.58 FPS (+30.2%)**.
  - DOOM: The Dark Ages (`Hebeth` built-in JSON): **94.85 -> 96.30 FPS (+1.5%)**, 0.1% lows **64.86 -> 66.69 (+2.8%)**, GPU **98.16 -> 100.51 FPS (+2.4%)**.
  - Expedition 33 (`n=3` Lumière terrace): **97.78 FPS avg**, 0.1% lows **72.78 FPS (+1.9% vs Stock, +2.5% vs Tuned)**.
  - Driver trim: **34 dead C files (14,732 LOC) replaced by 169 Blood stubs**, `nvidia.ko` **-106,496 B** resident.
  - Zero-copy 10-bit HDR AV1: **119 KB** Vulkan layer + **219 KB** NVENC encoder (`libc.so.6` only), **1.580 ms** 4K 10-bit HDR AV1 encode (`P1`, `aq=off`), **6,100 live Cyberpunk frames** captured zero-copy (**157.76 FPS** concurrent benchmark run).
- Important accuracy note: `cp2077-blood-driver-4k60.mp4` and `doom-tda-blood-driver-4k60.mp4` were recorded via `ffmpeg x11grab` at 60 fps, so show the official `n=3` benchmark JSON numbers on graphics rather than the capture-limited HUD readout inside the DOOM clip.
- Include one brief honest beat near the end stating that NVIDIA's signed GSP firmware stays as the hardware root of trust and Stage 2B's clean-room GSP/VRAM engines are still in simulation testing.
- Close on a bold, legible end card for at least 4 seconds displaying:
  - `https://github.com/nullstate-io/forge-nv-blood`
  - `Created by Ian Miles & Antigravity`
