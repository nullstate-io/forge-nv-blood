# Astra Promo Video Prompt: forge-nv-blood

Assemble a tight, high-energy 90 to 110 second showcase video for **forge-nv-blood**, a first-principles Linux RTX 5090 (`GB202`) driver stack and zero-copy 10-bit HDR streaming engine written in Blood (`0.0.26`).

**Credits on screen and end card:** Ian Miles & Antigravity
**Mandatory end card URL:** `https://github.com/nullstate-io/forge-nv-blood`

## Source Folder
`/Volumes/OWC Envoy Ultra/video/forge-nv-blood-promo/`

### Refreshed Gameplay Clips
1. `cp2077-blood-driver-4k60.mp4`: Cyberpunk 2077 4K60 H.264 gameplay on the final Blood driver stack with live MangoHud frametimes.
2. `doom-tda-blood-driver-4k60.mp4`: DOOM: The Dark Ages (`Hebeth`) 4K60 H.264 gameplay on the final Blood driver stack with live CPU/GPU/Frame graphs.
3. `cp2077-blood-zerocopy-10bit-av1.mp4`: True 4K `yuv420p10le` (`bt2020nc`, `smpte2084`) 10-bit HDR AV1 master output straight from our Blood zero-copy encoder.
4. `cp2077-blood-zerocopy-preview-4k60.mp4`: Edit-friendly 4K60 H.264 preview of live Cyberpunk 2077 captured directly from Vulkan with zero X11/NvFBC copy.

### Written Sources
- `VOICEOVER-SCRIPT.md`: Beat-by-beat voiceover pacing (`SAY` / `SCREEN` / `SEE`).
- `ONE-PAGER-LTT.md`: Plain-English framing for PC enthusiasts.
- `FORGE-NV-BLOOD-REPORT.md`: Architecture, bugs fixed, and honest caveats.
- `BENCH-TABLE.md`: Verified comparison tables (pair with `FINAL-BENCH-TABLE.md` below for final Stage 4 numbers).

## Exact Final Verified Numbers (Use Only These)
- **DOOM: The Dark Ages (`m2_hebeth` built-in JSON, `n=3`):** **99.61 FPS** avg (up from `96.30` Stage 2A and `94.85` Stock, **+5.0%** vs Stock), 1% low **76.82**, 0.1% low **70.94**, p99 **12.548 ms**, p99.9 **13.541 ms**, GPU **102.73 FPS**, CPU **259.91 FPS**.
- **Clair Obscur: Expedition 33 (`e33_traversal`, `n=3`):** **98.45 FPS** avg (**+0.9%** vs Stock `97.61`), 1% low **78.98**, p99 **12.141 ms**, p99.9 **13.543 ms**.
- **Cyberpunk 2077 1080p Low (`n=3`):** **242.71 FPS** avg (**+0.8%** vs Stock `240.86`), 1% low **148.54**, p99.9 **7.179 ms** (Stage 2A 0.1% low peaked at **108.58 FPS**, **+30.2%** vs Stock `83.42`).
- **Cyberpunk 2077 4K120 AV1 Moonlight (`cp2077_ian_stream`, `n=3` Stage 2A vs Stock):** **153.13 to 171.54 FPS (+12.0%)**, 0.1% low **71.65 to 80.44 (+12.3%)**, p99.9 **10.594 to 9.178 ms (-13.4%)**.
- **Final 4K120 10-bit HDR AV1 live stream (zero-copy Blood):** true **10-bit HDR** (`bitdepth 10`, `hdr_active: true`), **0.00%** network drops, **2.91 ms** Mac decode (down from `5.74 ms` Stock, **-49.3%**), **7.46 ms** queue delay, **0.19 ms** render; NVENC **1.943 ms** avg (**1.519 ms** p50, **2.871 ms** p99) across **6,960 frames**, **0.000 ms** GPU copy.
- **Final 4K240 10-bit HDR AV1 live stream (zero-copy Blood):** true **10-bit HDR**, **0.00%** network drops, **2.23 ms** Mac decode, **5.30 ms** queue delay, **0.12 ms** render.
- **Zero-copy 4K VRAM encode benchmark (`P1`, `aq=off`):** **1.580 ms** AV1 Main 10, **1.589 ms** HEVC Main 10; live Cyberpunk zero-copy capture held **157.76 FPS** over **3,000 frames** (beat Stock 8-bit SDR NvFBC `153.13 FPS` by **+3.0%**).
- **Kernel footprint & Blood codebase:** final `nvidia.ko` **8,970,240 B** resident (**12,718,080 B** total across all four modules), **17,961** Blood LOC (`69` files) vs **51,406** C/H LOC (`92` files); userspace binaries are **119 KB** (`libVkLayer_forge_present.so`) and **219 KB** (`forge-nvenc`), linking `libc.so.6` only.
- **2-hour continuous soak:** **PASS** (**1,417 samples** over **7,197.82 s**), **0** slab delta (`34` to `34`), **0 B** kernel RSS delta (`12,718,080 B`), **0** `dmesg` warnings or criticals, GPU median **58.83 C**, encode median **1.797 ms**, FPS drift **-0.53%**, p99 drift **-1.54%**.

## Visual & Editorial Direction
- Pace like a sharp PC-hardware launch reel: clean near-black canvas, crisp tabular numerals, full-bleed gameplay cuts, zero cheesy sci-fi graphics or stock corporate visuals.
- Open with the hook on frame zero: `153 -> 171 FPS` and `4K240 10-bit HDR AV1` flashed over real Cyberpunk 2077 gameplay.
- Use the `n=3` JSON benchmark figures on lower-thirds and stat cards rather than capture-limited HUD numbers from `x11grab` clips.
- Include one brief honest caveat beat: NVIDIA's signed GSP firmware stays as the hardware root of trust, and the kernel stack links cleanly against the `620.70.10` open interface.
- Hold the final end card for at least 4 seconds with bold, legible type:
  - `https://github.com/nullstate-io/forge-nv-blood`
  - `Ian Miles & Antigravity`
