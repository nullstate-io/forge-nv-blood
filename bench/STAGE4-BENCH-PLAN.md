# Stage 4 Final Benchmark and Two-Hour Soak Plan

Exact command sequence for the orchestrator to execute the final Stage 2B + 3 + 4 validation pass on Forge (`~/work/blood/forge-nv-blood`), capture refreshed 4K showcase clips, and produce publication-ready comparison tables.

## 0. Preflight and Snapshot

Confirm the final kernel modules are loaded, the display is at 240 Hz, `bench/.approved` exists, and save `/proc/modules` for resident footprint comparison:

```bash
mkdir -p baseline/runs/final
cp /proc/modules baseline/runs/final/proc-modules.txt
python3 bench/bench.py preflight
python3 bench/bench.py plan --label final
```

For streaming profiles, verify `bench/.moonlight_paired` exists and `forge-sunshine-blood` is running during streaming runs only (inactive during non-stream profiles).

## 1. Two-Hour Continuous Soak (Split 4K120 / 4K240 10-Bit HDR AV1)

Terminal A: start the Blood-capture listener feeding the shared-memory ring and live JSON stats:

```bash
./userspace/forge-nvenc/build/forge-nvenc \
  --listen /tmp/forge-present.sock --reconnect \
  --stream-shm /forge-stream-ring \
  --codec av1 --preset 1 --aq off --out-bd 10 \
  --fps 120 --bitrate 80 \
  --json /tmp/forge-nvenc-live.json
```

Terminal B: loop `cp2077_ian` for 120 minutes, emitting per-iteration FPS / 1% / 0.1% / p99 JSONL lines:

```bash
bench/run-soak-cp2077.sh \
  --duration-min 120 \
  --fps-log baseline/runs/stage4-soak/fps.jsonl
```

Terminal C: run the continuous 5 s telemetry sampler (switches from `4K120_10bit_HDR_AV1` to `4K240_10bit_HDR_AV1` at minute 60; add `--skip-moonlight` if running local-only):

```bash
python3 bench/soak-2h.py \
  --duration-min 120 \
  --split-min 60 \
  --interval-s 5 \
  --nvenc-stats /tmp/forge-nvenc-live.json \
  --fps-log baseline/runs/stage4-soak/fps.jsonl \
  --out-dir baseline/runs/stage4-soak
```

At minute 60, switch the Moonlight client stream to 4K240 10-bit HDR10-tagged (8-bit ARGB input) AV1 (100 Mbps). Inspect `baseline/runs/stage4-soak/summary.json` for `verdict == "PASS"`, VRAM slope, `ref_slab_used` delta, kernel RSS delta, `dmesg` warning/Xid delta, and hour-1 vs hour-2 FPS/p99 change.

## 2. Final `n=3` Benchmark Suite (`--label final`)

Run non-stream profiles with `forge-sunshine` inactive:

```bash
python3 bench/bench.py run --label final --only vkcube_present_immediate
python3 bench/bench.py run --label final --only vkcube_present_mailbox
python3 bench/bench.py run --label final --only vkcube_present_fifo
python3 bench/bench.py run --label final --only cp2077_ian
python3 bench/bench.py run --label final --only cp2077_1080p_low
python3 bench/bench.py run --label final --only e33_traversal
python3 bench/bench.py run --label final --only doom_tda_bench
```

`doom_tda_bench` is assisted (Extras, Benchmarks, Hebeth). Save matching Proton `benchmark-*.m2_hebeth.json` files into `baseline/runs/final/doom_tda_bench/` for direct raw JSON archiving.

Note: `bench/bench.py` exits `1` if any profile produces zero valid measured runs or fails an assertion.

## 3. Moonlight Streaming Matrix and Telemetry Schema

Execute `cp2077_ian_stream` and idle mode probes against `forge-sunshine-blood` across three target modes:

1. `4K120_AV1_10bit_HDR` (80 Mbps)
2. `4K240_AV1_10bit_HDR` (100 Mbps)
3. `4K120_HEVC_10bit_HDR` (80 Mbps)

```bash
python3 bench/bench.py run --label final --only cp2077_ian_stream
```

Archive client logs using the exact Stage 2A schemas so `bench/compare-final.py` parses them cleanly:

- `baseline/runs/final/cp2077_ian_stream/stream-telemetry.json`:
  - `label`: `"final"`
  - `mode`: e.g. `"4K120_AV1_10bit_HDR_80Mbps"`
  - `moonlight_log`: path to Moonlight log file
  - `moonlight_stats`: list of log lines containing `bitdepth 10`, `Video decode unit queue overflow`, `Frames dropped by your network connection`, `Frames dropped due to network jitter`, `Average network latency`, `Average decoding time`, `Average frame queue delay`, and `Average rendering time`
  - `sunshine_setpriority_warnings`: integer count
  - `sunshine_highlights`: key server log lines
- `baseline/runs/final/cp2077_ian_stream/mode-probes.json`:
  - `label`: `"final"`
  - `probes`: array of `{mode, forge_smi, moonlight_log, highlights}` covering `4K120_AV1_10bit_HDR`, `4K240_AV1_10bit_HDR`, and `4K120_HEVC_10bit_HDR`

Verify `bitdepth 10` appears in the FFmpeg decode lines (confirming no fallback to 8-bit SDR).

## 4. Refreshed 4K Showcase Captures and Midpoint Visual Check

Preview commands first, then run each capture cleanly:

```bash
bench/record-showcase.sh --dry-run --stream-shm /forge-stream-ring
bench/record-showcase.sh \
  --out-dir /tmp/forge-promo-final \
  --clips zerocopy \
  --stream-shm /forge-stream-ring \
  --require-v2-fields \
  --seconds 15
bench/record-showcase.sh --out-dir /tmp/forge-promo-final --clips cp2077 --seconds 15
bench/record-showcase.sh --out-dir /tmp/forge-promo-final --clips doom --seconds 15
```

Inspect `/tmp/forge-promo-final/ffprobe-summary.json` (confirm `yuv420p10le`, `bt2020nc`, `smpte2084` on the AV1 master) and open all four midpoint PNGs (`cp2077-zerocopy-mid.png`, `cp2077-zerocopy-preview-mid.png`, `cp2077-4k60-mid.png`, `doom-tda-4k60-mid.png`) for visual verification.

## 5. Generate Final Comparison Tables and Docs

```bash
python3 bench/compare-final.py \
  --runs-dir baseline/runs \
  --labels stock,tuned-stock,stage2a,final \
  --out docs/FINAL-BENCH-TABLE.md
```

Populate `docs/TEMPLATE-FINAL-METRICS.md` strictly from `docs/FINAL-BENCH-TABLE.md`, `baseline/runs/stage4-soak/summary.json`, and `/tmp/forge-promo-final/ffprobe-summary.json`, then update top-level `README.md` and `docs/*.md`.
