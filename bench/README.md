# Forge Automated Benchmark Harness

GPU-free orchestration harness (`stdlib` Python 3) for measuring Stock `620.70.10`, Tuned Stock, and future `forge-nv-blood` driver builds.

## Suggestions, not Ian's words
- Python-stdlib harness reusing `bench/frametimes.py` and the `run-game.sh` environment contract (test tooling, not driver code).
- The profile set in `suite.json` (Cyberpunk 4K RT Ultra + 1080p Low, Expedition 33 assisted traversal, concurrent 4K120 AV1 stream, `vkcube` present modes 0/1/2, CS2 disabled).
- The preflight refusal rules (10 s `nvidia-smi` util < 5% and VRAM < 2048 MiB, no running Steam client, X `:0` socket, inactive `forge-sunshine` unless streaming, `bench/.approved` marker, display >= 239 Hz).

## Display Prerequisite
`bench.py run` **never** changes the display mode. Forge must already be running at 4K240 (`HDMI-0`, `YCbCr422`, `MaxOneHardwareHead`, persisted via `/home/ian/.config/forge/display-mode.sh`). Preflight fails below `239 Hz` with the hint to run `~/.config/forge/display-mode.sh`. Every run records `RefreshRate3`, `CurrentColorSpace`, and `CurrentColorRange` in `run-meta.json` and `aggregate.json`.

## Profiles & What Each Tests
| Profile | Duration (1+3 runs) | Tests | Status |
|---|---|---|---|
| `cp2077_4k_rt` | ~12 min | GPU-bound DX12/VKD3D no-regression + VRAM pressure | Ready (needs template preset) |
| `cp2077_1080p_low` | ~12 min | CPU-bound submit/present/IRQ latency; asserts `max_fps > 125` | Ready (needs template preset) |
| `e33_traversal` | ~8 min | UE5 streaming & shader stutter (0.1% lows); waits for `bench/.ready` | Assisted |
| `cp2077_4k_rt_stream` | ~12 min | Game + 4K120 AV1 encode/capture contention | Blocked: `moonlight_paired` |
| `vkcube_present_{immediate,mailbox,fifo}` | ~15 min | Isolated flip / mailbox / vblank pacing (FIFO asserts `4.17 ± 0.3 ms`) | Ready |
| `cs2_benchmark` | ~12 min | Native Vulkan 400+ FPS present/IRQ sensitivity | Disabled (needs Ian's OK for 35 GB download) |

Expected total runtime for enabled, unblocked profiles (with `--kernel-profile` + `--nsys` overhead): **~90 minutes** of exclusive GPU time.

## How to Run (During Approved GPU Window)
1. Pause `blood-serve` and any active GPU users.
2. Mark approval: `touch ~/work/blood/forge-nv-blood/bench/.approved`
3. Verify preflight: `python3 bench/bench.py preflight`
4. One-time Cyberpunk template: `python3 bench/bench.py capture-template` (fill `presets/cp2077-*.json`, remove `_placeholder`).
5. Dry-run: `python3 bench/bench.py plan --label stock`
6. Execute: `python3 bench/bench.py run --label stock --kernel-profile`
   - For `e33_traversal`, once your save is loaded, run `touch bench/.ready`.
   - For `cp2077_4k_rt_stream`, pair Moonlight first and create `bench/.moonlight_paired`.
7. Report: `python3 bench/report.py` -> writes `baseline/BENCH-TABLE.md`.
8. Clean up approval marker: `rm -f bench/.approved`

## Status (2026-12-31)
Harness complete (`bench.py`, `report.py`, `test_bench.py`, `suite.json`, `frametimes.py`, `run-game.sh`), not yet run against the GPU. Waiting for Ian's GPU window and CS2 download decision. `steam -applaunch` flags (`--launcher-skip -skipStartScreen -benchmark`) should be verified in the first GPU window.

## Note on `--nsys`
Do not use `--nsys` with `steam -applaunch`: wrapping the Steam IPC launcher does not trace the game process itself.
