
---

## Stage 2A Blood Driver Stack vs Stock & Tuned Stock `620.70.10` (2026-12-31, `n=3` medians)

| Workload | Stock Avg | Tuned Avg | Stage 2A Avg | Stage 2A 1% / 0.1% Low | Stage 2A p99 / p99.9 (ms) | Notes |
|---|---:|---:|---:|---:|---:|---|
| `vkcube_present_immediate` | `26,538.58` | `22,799.65` | **`23,083.39`** (+1.2% vs Tuned) | `7,358.92` / `4,308.57` | `0.110` / `0.139` | `vblank=Y` matches Tuned Stock; Stock was `vblank=N` |
| `vkcube_present_fifo` | `240.01` | `240.01` | `240.01` | `208.74` / `176.74` (+2.3% vs Tuned) | `4.559` / `5.277` | Full 4K240 lock |
| `cp2077_ian` (4K240 DLSS) | `166.17` | `180.95` | `167.33` (160.47–177.76) | `109.72` / `82.62` | `8.239` / `10.405` | Bimodal crowd variance; `2880 MHz`, `446.7 W`, `SW Power Cap` cleared |
| `cp2077_1080p_low` | `240.86` | `236.47` | **`237.03`** (+0.2% vs Tuned) | `149.21` / **`108.58`** (+30.2% vs Stock) | `6.044` / `7.591` | `2895 MHz`, `326.6 W` |
| `doom_tda_bench` (`Hebeth` built-in JSON) | `94.85` (Ian live) | — | **`96.30`** (+1.5% vs Stock) | **`71.83`** / **`66.53`** (+4.6% vs Stock) | **`13.383`** / **`14.647`** | `100.51` GPU FPS (+2.3% vs Stock `98.16`); MangoHud `aggregate.json` `95.84` (0.1% dipped on 2s load transition) |
| `e33_traversal` (Lumière terrace) | `97.61` | `97.28` | `114.4` (`n=1` + `114.8` w0) | `91.3` / `82.4` | — | **Partial:** `run-2`/`run-3` landed on title screen (`266.7`/`270.1` FPS) and were discarded |
| `cp2077_ian_stream` (4K120 AV1) | `153.13` (`enc=16%`) | `153.21` (`enc=16%`) | `171.54` (`enc=0.0%`) | — | — | **Excluded from stream delta:** Moonlight client did not attach during automated run (game + Sunshine ran 4/4 cleanly) |
