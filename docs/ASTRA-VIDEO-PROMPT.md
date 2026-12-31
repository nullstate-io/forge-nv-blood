# Astra Promo Video Prompt: forge-nv-blood

Assemble a tight 100 to 130 second showcase video for **forge-nv-blood**, a pruned, source-built NVIDIA open Linux driver (`620.70.10`) for one RTX 5090 (`GB202`) workstation paired with Blood kernel hooks and a Blood Vulkan capture and NVENC encode pipeline.

**Credits on screen and end card:** Ian Miles and Antigravity
**Voiceover pacing:** Follow `docs/VOICEOVER-SCRIPT.md` from the repository (`SAY` / `SCREEN` / `SEE` beats). Use only the verified numbers in this prompt; ignore any older markdown files in the external drive folder.

## Source Media Folder (Verified Existing Files Only)
`/Volumes/OWC Envoy Ultra/video/forge-nv-blood-promo/`

Use only these five existing media assets and follow their exact provenance and color-handling notes:

* `cp2077-blood-driver-4k60.mp4`: 18 s, 3840x2160, 60 fps, H.264 (`yuv420p`, SDR). Live Cyberpunk 2077 gameplay recorded on the Final (Stage 2B) build. Primary hero footage for the opening hook and local gaming beats.
* `doom-tda-blood-driver-4k60.mp4`: 50 s, 3840x2160, 60 fps, H.264 (`yuv420p`, SDR). DOOM: The Dark Ages (`Hebeth`) gameplay with live performance graphs. Recorded on the earlier Stage 2A build (predates the Final Stage 2B load); use as B-roll with a small corner label (`Stage 2A capture`) rather than presenting it as Final build footage.
* `cp2077-blood-zerocopy-10bit-av1.mp4`: 10 s, 3840x2160, 60 fps, AV1 (`yuv420p10le`, tagged `bt2020nc` / `smpte2084`). 10-bit AV1 output from the Blood Vulkan capture and NVENC pipeline, recorded on Stage 2A. **Color handling required:** the game rendered 8-bit SDR on Xorg and the frames decode like normal SDR (luma p99 170/255, max 222) despite the PQ/BT.2020 metadata tags. Override or strip the PQ/BT.2020 tags to BT.709 SDR on import so the picture does not clip or look over-bright. Do not label this footage as true 10-bit HDR.
* `cp2077-blood-zerocopy-preview-4k60.mp4`: 10 s, 3840x2160, 60 fps, H.264 (`yuv420p`, tagged `bt2020nc` / `smpte2084`). Edit-friendly 8-bit H.264 preview of the same Stage 2A Blood capture clip. **Color handling required:** also mis-tagged as `smpte2084` / `bt2020nc`; override to BT.709 SDR on import.
* `cp2077-4k60-mid.png`: 3840x2160, 8-bit RGB still frame from the Final build Cyberpunk 2077 capture. Use as a darkened backdrop for stat cards or the closing end card.

## Verified Numbers (Use Only These, With Spread Where Shown)

All local and streaming comparisons use the same measuring tool on both sides, with `n=3` medians and min to max spreads in brackets unless noted.

* **Headline streaming win (Cyberpunk 2077 4K in-game benchmark average while streaming 4K120 at 80 Mbps to Moonlight):**
  * Stock (8-bit NvFBC): `148.51 FPS` `[146.67 to 148.63]`, down `9.7%` from `164.40 FPS` unstreamed.
  * Tuned Stock (`600 W`, CCD1 pinned, 8-bit NvFBC): `151.69 FPS` `[151.12 to 159.51]`.
  * Final (`120` cap, Blood capture for about `73%` of the session plus NvFBC fallback between benchmark runs, 10-bit AV1 carrying 8-bit SDR): `163.58 FPS` `[161.69 to 165.15]`, down `0.3%` from `164.08 FPS` unstreamed (`+10.1%` vs Stock, `+7.8%` vs Tuned Stock, outside spread).
  * Pipeline note: one GPU-side copy from swapchain into an exportable linear image via Vulkan `OPAQUE_FD` into CUDA; no system RAM copies and none at the encoder.
  * Whole-session Moonlight client totals (blended Blood plus fallback, context only): `0.00%` network drops and `2.66 ms` Mac decode vs Stock `0.33%` drops and `5.74 ms` decode.
* **Kernel module footprint and ABI:**
  * Four-module static image size (`/proc/modules`, static code and data, not runtime heap): Stock `20,750,336 B` (`DESIGN.md` baseline table) down to `12,718,080 B` on the `0.0.26` build (`-38.7%`; live `0.0.28` build is `12,775,424 B`, `-38.4%`). `nvidia.ko` fell from `16,875,520 B` to `8,970,240 B`, and `nv-kernel` text fell `54%` (`14,301,710 B` to `6,582,290 B`).
  * Source of savings: pruning `545,775` lines of NVIDIA's open C (`432,365` lines across `59` generated `g_bindata` firmware data files plus NVSwitch, Tegra, SLI, and `libspdm`).
  * Codebase: `17,961` Blood LOC (`69` files) alongside `51,406` C/H LOC (`92` files, about `48,400` NVIDIA MIT/GPL `kernel-open` lines). Userspace binaries on `0.0.28`: `libVkLayer_forge_present.so` (`125,304 B`) and `forge-nvenc` (`240,600 B`), linking `libc.so.6` only.
  * Exact stock ABI match: `nvidia_get_rm_ops` (`0x076341e1`), `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*`, `8/8` `nvKmsKapi*`; CUDA `13.5` works out of the box.
* **Local gaming (compare against Tuned Stock with spread):**
  * **DOOM: The Dark Ages (built-in benchmark JSON):** Stock (`500 W`, unpinned) `94.80 FPS` (`n=2`: `94.74`, `94.85`) to Final (`600 W`, CCD1 pinned) `99.61 FPS` `[99.42 to 99.90]`, `+5.1%` outside spread; 1% low `71.41` to `76.82` (`+7.6%`), 0.1% low `64.86` to `70.94` (`+9.4%`). Note on screen: Tuned Stock was not measured with the built-in JSON (MangoHud shows Tuned `+2.3%` over Stock).
  * **Clair Obscur: Expedition 33 (`e33_traversal`, MangoHud):** Stock `97.61` `[97.36 to 98.20]`, Tuned Stock `97.28` `[97.09 to 99.44]`, Final `98.45` `[97.37 to 98.92]`. Ranges overlap: no measurable difference.
  * **Cyberpunk 2077 1080p Low (MangoHud):** Stock `240.86` `[240.45 to 242.67]`, Tuned Stock `236.47` `[236.09 to 240.15]`, Final `242.71` `[242.38 to 242.72]`. Same as Stock within spread (`+2.6%` vs Tuned); 0.1% lows vary `84.83` to `119.30` (median `90.09`, `-23.8%` vs Tuned `118.18`).
  * **Cyberpunk 2077 4K DLSS (`cp2077_ian`, MangoHud, show both runs plainly):**
    * Stock: `166.17` `[165.26 to 179.68]` (1% `112.31`, 0.1% `83.01` `[71.87 to 93.70]`, p99 `8.258 ms`, in-game `164.40`).
    * Tuned Stock (`600 W`, CCD1 pinned): `180.95` `[162.30 to 181.13]` (1% `111.83`, 0.1% `83.64` `[82.36 to 90.84]`, p99 `8.179 ms`, in-game `175.17`).
    * Earlier busy-host Final (`0.0.26`): `166.44` `[159.48 to 172.52]` (`-8.0%` vs Tuned, within spread; 1% `110.00`, p99 `8.201 ms`, in-game `164.08`), with 0.1% low `73.52` `[69.24 to 74.84]` (`-12.1%` regression vs Tuned with zero range overlap). Keep this run visible for full transparency.
    * Quiet-host rerun on fixed Blood `0.0.28` (`final-cp2077-quiet`, idle host `load 0.81, 1.24, 1.44`, `0%` GPU, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active, `0` `dmesg` warnings): `174.59 FPS` `[157.15 to 176.57]` (`+4.9%` / `+8.15 FPS` vs earlier busy-host `final`, `+5.1%` vs Stock, `-3.5%` vs Tuned Stock), 1% low `115.39 FPS` `[107.29 to 117.33]` (highest of all 5 stacks, `+3.2%` vs Tuned), 0.1% low `79.74 FPS` `[65.41 to 83.09]` (`-4.7%` vs Tuned, down from `-12.1%`), p99 `7.732 ms` `[7.514 to 8.674]` (lowest of all 5 stacks, `-5.5%` vs Tuned; p99.9 `9.777 ms`), in-game `summary.json` `166.86 FPS` (`[166.86, 168.75, 158.96]`, `-4.7%` vs Tuned), GPU `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C`. Because `n=3` spreads overlap completely (`[157.15 to 176.57]` vs `[162.30 to 181.13]`), label this **no measurable difference vs Tuned Stock**.
* **Two-hour soak (`stage4-soak`):**
  * `PASS`, `1,417` samples over `7,197.82 s` (one hour at 4K120 settings, then one hour at 4K240), drained locally with no Moonlight client across `126` benchmark loops at about `118 FPS`.
  * Drained `592,815` frames (`37.98 GB`), `0` gaps, `0` read errors, `0` new `dmesg` warnings or criticals, GPU temp `58.83 C` median (`64.2 C` max), `357.54 W` median power, NVENC encode `1.797 ms` median, hour-1 to hour-2 FPS `-0.53%`, p99 `-1.54%`.
  * Memory honesty: fixed Blood pools (`ref_slab` `34` to `34`) and static module image (`12,718,080 B`) stayed flat, while system-wide `kmalloc` rose `3.6 MiB/h` (`208.6 MB` to `231.8 MB`, not attributed).

## Editorial Guardrails

* Use only the verified metrics in this prompt; do not pull older figures from unedited files on the drive.
* State plainly that NVIDIA's open RM C and signed GSP firmware still run the GPU; never describe the stack as a ground-up driver rewrite.
* Do not present any clip or benchmark as true 10-bit HDR, and do not credit the Blood capture path with streaming sessions that fell back to NvFBC desktop capture.
* Do not claim flat system kernel memory during the soak without showing `kmalloc +3.6 MiB/h`.

## Visual and Editorial Direction

* Pace like a sharp engineering showcase: near-black canvas, crisp tabular numerals, full-bleed gameplay cuts, no cheesy sci-fi graphics or stock filler.
* Open on frame zero over `cp2077-blood-driver-4k60.mp4` with the honest hook: `148.5 to 163.6 FPS` while streaming 4K120 (`9.7%` overhead cut to `0.3%`) and `38.7%` smaller kernel modules.
* Show min to max spread bars whenever comparing Stock, Tuned Stock, and Final so viewers see real variance.
* Dedicate one clear beat to regressions, reruns, and open issues: show both the earlier busy-host 4K Cyberpunk regression (`166.44` avg / `73.52` 0.1% low vs Tuned Stock) and the quiet-host fixed `0.0.28` rerun (`174.59` avg, `115.39` 1% low, `79.74` 0.1% low, `7.732 ms` p99, no measurable difference vs Tuned Stock), note that the `Flip event timeout on head 0` warning was resolved after removing the candidate gates (0 occurrences across 2 clean reloads, a CP2077 smoke, and the quiet `0.0.28` rerun), keep `kmalloc +3.6 MiB/h` during the soak visible, and state that NVIDIA's signed GSP firmware stays as the hardware root of trust.
* Hold the final end card for at least 4 seconds over a darkened `cp2077-4k60-mid.png` frame with crisp, legible type:
  * `Ian Miles and Antigravity`
  * `https://github.com/nullstate-io/forge-nv-blood`
