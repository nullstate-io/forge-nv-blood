# Forge RTX 5090 Blood Driver: Voiceover Script

Status: draft (not locked)
Target runtime: about 2 minutes (paced for natural spoken read)
Format: SAY / SCREEN / SEE beats (spoken voiceover, US English, ASCII punctuation)
Credits: Ian Miles and Antigravity

## Frame Zero
Line 1: STREAMING COST: 9.7% TO 0.3%
Line 2: KERNEL MODULES: 38.7% SMALLER
Line 3: RTX 5090 ON LINUX, HONEST NUMBERS

## Title Pair
Title: We Pruned NVIDIA's Open Linux Driver and Built a Direct Capture Path in Blood
Subtitle: Streaming overhead fell under 1 percent, modules shrank 38.7 percent, and we kept every regression in the table.

## Beat-by-Beat Script

### Beat 1: Hook (0:00 to 0:15)
SAY: Stream 4K Cyberpunk on Linux with stock Sunshine, and capture alone costs almost 10 percent of your frame rate, dropping from 164.4 to 148.5 FPS. We pruned NVIDIA's open driver for one RTX 5090 and built a Vulkan capture path in Blood. That same stream holds 163.6 FPS.
SCREEN: `CP2077 4K120 STREAM: 148.5 TO 163.6 FPS | OVERHEAD: 9.7% TO 0.3%`
SEE: Full-bleed Cyberpunk 2077 4K gameplay captured on the Final build (`cp2077-blood-driver-4k60.mp4`), cutting into the streaming overhead comparison card.

### Beat 2: What We Actually Built (0:15 to 0:34)
SAY: Let's be straight about what this is. It is not a ground-up driver rewrite. NVIDIA's open C still runs resource management, GSP RPC, VRAM, and channels, and signed GSP firmware stays intact. We compiled NVIDIA's open 620.70.10 source, cut 545,775 lines of dead C (mostly 59 generated firmware tables plus NVSwitch, Tegra, SLI, and libspdm), and added Blood hooks, CCD pinning, observers, and Blood capture and encode.
SCREEN: `OPEN RM 620.70.10 PRUNED | 545,775 C LINES CUT | 17,961 BLOOD LOC | SIGNED GSP STAYS`
SEE: Clean split architecture graphic showing NVIDIA's pruned open RM beside the Blood kernel hooks and Blood userspace capture and NVENC stack.

### Beat 3: Smaller Modules, Same Stock ABI (0:34 to 0:50)
SAY: All four kernel modules together shrank 38.7 percent in static image size, from 20,750,336 bytes down to 12,718,080 bytes on our 0.0.26 build, and 12,775,424 bytes on 0.0.28. Every ABI checksum matches stock: 79 of 79 UVM, 14 of 14 P2P, and 8 of 8 modeset. Steam, Proton, Vulkan, and CUDA 13.5 just work.
SCREEN: `STATIC MODULE IMAGE: 20,750,336 B TO 12,718,080 B (-38.7%) | ABI CRCS: 79/79 UVM | 14/14 P2P | 8/8 MODESET`
SEE: `/proc/modules` byte comparison beside the `verify-symvers-crc.py` pass readout.

### Beat 4: Cutting Streaming Overhead Under 1 Percent (0:50 to 1:14)
SAY: Streaming is the big win. Our Vulkan layer copies each frame once inside GPU memory and hands it to `forge-nvenc` over Vulkan `OPAQUE_FD` into CUDA, skipping system RAM copies. In Cyberpunk's 4K benchmark at 4K120 and 80 megabits, Stock NvFBC dropped to 148.5 FPS and Tuned Stock hit 151.7. Final held 163.6 FPS, just 0.3 percent off unstreamed. Blood capture covered about 73 percent of the session with NvFBC between runs, encoding 8-bit SDR inside a 10-bit AV1 stream, not true HDR.
SCREEN: `CP2077 4K120 STREAM (IN-GAME BENCH): STOCK 148.5 | TUNED STOCK 151.7 | FINAL 163.6 FPS (+7.8% VS TUNED)`
SEE: Blood capture clip (`cp2077-blood-zerocopy-preview-4k60.mp4`, PQ tags stripped to SDR) paired with the three-bar benchmark comparison showing Stock, Tuned Stock, and Final with min to max spreads.

### Beat 5: Local Games and Honest Regressions (1:14 to 1:42)
SAY: Local gaming is mixed once you compare against Tuned Stock at 600 watts and CCD1 pinning. DOOM's built-in benchmark rose 5.1 percent over 500-watt Stock, from 94.8 to 99.6 FPS, though Tuned Stock was not measured with that tool. Expedition 33 and 1080p Cyberpunk sat inside run-to-run spread. Our earlier busy-host 4K Cyberpunk run regressed against Tuned Stock at 166.4 vs 180.95 FPS, with 0.1 percent lows down 12.1 percent to 73.5 FPS. On a quiet-host rerun with our fixed 0.0.28 driver, Cyberpunk climbed 4.9 percent to 174.6 FPS, posted the highest 1 percent low at 115.4 FPS and lowest p99 at 7.73 milliseconds of all five stacks, and landed within Tuned Stock's spread with no measurable difference. We keep both runs in the table.
SCREEN: `DOOM JSON: 94.8 TO 99.6 FPS (+5.1% VS 500 W STOCK) | CP2077 4K: 166.4 BUSY -> 174.6 QUIET 0.0.28 (NO MEASURABLE DIFF VS TUNED)`
SEE: DOOM gameplay B-roll (labeled Stage 2A clip) followed by a clean comparison table highlighting DOOM's gain alongside both the earlier busy-host 4K Cyberpunk regression and the quiet-host fixed 0.0.28 rerun (`174.59` avg, `115.39` 1% low, `79.74` 0.1% low, `7.732 ms` p99) plus the overlapping ranges in Expedition 33 and 1080p Cyberpunk.

### Beat 6: Two-Hour Soak and Fixed vs Open Issues (1:42 to 1:58)
SAY: Stability held over a two-hour soak drained locally across 126 loops at 118 FPS. It moved 592,815 frames with zero crashes and zero new kernel warnings, peaking at 64.2 C. Fixed Blood pools stayed flat, while system kmalloc grew 3.6 MiB per hour, unattributed. The head 0 flip timeout warning from earlier builds went away once we pulled the candidate gates, with zero hits across fresh reloads, a gameplay smoke, and the quiet 0.0.28 rerun.
SCREEN: `2-HR SOAK: PASS | 592,815 FRAMES | 0 DMESG WARNS | KMALLOC +3.6 MIB/H | HEAD 0 FLIP TIMEOUT: CLEARED`
SEE: Soak readout card showing `1,417` samples, `58.83 C` median / `64.2 C` max GPU temp, `1.797 ms` median encode, flat `ref_slab` (`34`), `kmalloc +3.6 MiB/h`, and the cleared head 0 flip timeout note.

### Beat 7: Close and Repo (1:58 to 2:08)
SAY: That is the real scoreboard, wins and regressions on the same page. Built by Ian Miles and Antigravity. Check the code and benchmark summaries at https://github.com/nullstate-io/forge-nv-blood.
SCREEN: `IAN MILES AND ANTIGRAVITY | https://github.com/nullstate-io/forge-nv-blood`
SEE: Clean near-black end card held for at least 4 seconds over a darkened still frame (`cp2077-4k60-mid.png`) with the credit line and repository URL.

## Fact Sheet (exact source values)
* Credits: Ian Miles and Antigravity.
* Codebase: `17,961` Blood LOC (`69` files) alongside `51,406` C/H LOC (`92` files, about `48,400` NVIDIA MIT/GPL `kernel-open` lines). Pruned `545,775` lines of NVIDIA RM C (`432,365` lines in `59` generated `g_bindata` firmware data files plus NVSwitch, Tegra, SLI, and `libspdm`).
* Static module image size (`/proc/modules`, code and data, not runtime heap): Stock `20,750,336 B` (`DESIGN.md` table, no raw capture) vs Final `0.0.26` `12,718,080 B` (`-38.7%`, `nvidia` `8,970,240` + `nvidia_modeset` `1,499,136` + `nvidia_drm` `180,224` + `nvidia_uvm` `2,068,480`), live `0.0.28` `12,775,424 B` (`-38.4%`). `nv-kernel` text `14,301,710 B` to `6,582,290 B` (`-54%`).
* ABI verification (`verify-symvers-crc.py`): PASS, `nvidia_get_rm_ops` `0x076341e1`, `79/79` `nvUvmInterface*`, `14/14` `nvidia_p2p_*`, `8/8` `nvKmsKapi*`. CUDA `13.5`.
* Streaming (CP2077 4K in-game benchmark average, `n=3`, 4K120 80 Mbps to Moonlight): Stock 8-bit NvFBC `148.51 FPS` (`146.67` to `148.63`, `-9.7%` vs `164.40` unstreamed); Tuned Stock 8-bit NvFBC `151.69 FPS` (`151.12` to `159.51`); Final 120 cap `163.58 FPS` (`161.69` to `165.15`, `-0.3%` vs `164.08` unstreamed, `+10.1%` vs Stock, `+7.8%` vs Tuned Stock, outside spread). Blood capture active about `73%` of session, NvFBC fallback between runs; `10-bit` AV1 stream carries 8-bit SDR picture (`input_fmt: ARGB`, `ms_hdr_enabled 0`). Client session totals (blended): `0.00%` drops, `2.66 ms` decode vs Stock `0.33%` drops, `5.74 ms` decode.
* DOOM: The Dark Ages (built-in JSON): Stock (`500 W`, unpinned) `94.80 FPS` (`n=2`: `94.74`, `94.85`) vs Final (`600 W`, CCD1 pinned) `99.61 FPS` (`99.42` to `99.90`, `n=3`), `+5.1%` outside spread; 1% low `71.41` to `76.82` (`+7.6%`); 0.1% low `64.86` to `70.94` (`+9.4%`). Tuned Stock not measured with built-in JSON (MangoHud shows Tuned `+2.3%` over Stock).
* Local games (MangoHud, `n=3` medians with min to max spread):
* `cp2077_ian` (4K DLSS): Stock `166.17` (`165.26` to `179.68`) / `112.31` 1% / `83.01` 0.1% (`71.87` to `93.70`) / `8.258 ms` p99 / `164.40` game; Tuned Stock `180.95` (`162.30` to `181.13`) / `111.83` 1% / `83.64` 0.1% (`82.36` to `90.84`) / `8.179 ms` p99 / `175.17` game; earlier busy-host Final `0.0.26` `166.44` (`159.48` to `172.52`, `-8.0%` vs Tuned) / `110.00` 1% / `73.52` 0.1% (`69.24` to `74.84`, `-12.1%` regression vs Tuned, no range overlap) / `8.201 ms` p99 / `164.08` game; quiet-host rerun on fixed `0.0.28` (`final-cp2077-quiet`, idle host, `600 W` cap, Tuned Stock opt-in `NVreg_*` params active, `0` `dmesg` warnings) `174.59` (`157.15` to `176.57`, `+4.9%` vs busy-host `final`, `+5.1%` vs Stock, `-3.5%` vs Tuned) / `115.39` 1% (`107.29` to `117.33`, highest of all 5 stacks) / `79.74` 0.1% (`65.41` to `83.09`, `-4.7%` vs Tuned) / `7.732 ms` p99 (`7.514` to `8.674`, lowest of all 5 stacks; p99.9 `9.777 ms`) / `166.86` game (`158.96` to `168.75`, `-4.7%` vs Tuned) at `445.48 W`, `2,872 MHz`, `62.56 to 63.09 C` (ranges overlap completely with Tuned Stock: no measurable difference vs Tuned Stock).
* `e33_traversal`: Stock `97.61` (`97.36` to `98.20`), Tuned Stock `97.28` (`97.09` to `99.44`), Final `98.45` (`97.37` to `98.92`), inside spread.
* Cyberpunk 2077 at 1080p Low: Stock `240.86` (`240.45` to `242.67`), Tuned Stock `236.47` (`236.09` to `240.15`), Final `242.71` (`242.38` to `242.72`), inside Stock spread (`+2.6%` vs Tuned); 0.1% low `90.09` (`84.83` to `119.30`, `-23.8%` vs Tuned `118.18`).
* Two-hour soak (`stage4-soak/summary.json`): PASS, `1,417` samples over `7,197.82 s`, 1 hour at 4K120 settings then 1 hour at 4K240, drained locally (`skip_moonlight: true`) across `126` loops at about `118 FPS`: `592,815` frames (`37.98 GB`), `0` gaps, `0` read errors, `0` new `dmesg` warnings/criticals, GPU temp median `58.83 C` (`64.2 C` max), power median `357.54 W`, encode median `1.797 ms`, FPS `-0.53%`, p99 `-1.54%`, `ref_slab` `34` to `34`, static module image `12,718,080 B`, system `kmalloc_slope_mib_hr` `+3.634` (`208.6 MB` to `231.8 MB`, not attributed).
* Head 0 flip timeout warning: `Flip event timeout on head 0` showed up in `dmesg` on `3/3` loads of the earlier build (never on stock) and cleared once the candidate gates came out (zero hits across two fresh reloads, a CP2077 gameplay smoke, and the quiet `0.0.28` rerun).
* Public repo URL: `https://github.com/nullstate-io/forge-nv-blood`.
