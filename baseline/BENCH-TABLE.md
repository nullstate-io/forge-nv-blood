# Forge Benchmark Comparison Table

| Profile | Label | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | Clock MHz | Power W | PCIe Gen | Delta Avg | Assertions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `vkcube_present_immediate` | stock | 26538.58 | 14771.27 | 5095.03 | 0.041 | 0.093 | 2962 | 134.0 | 5 | baseline | — |
| `vkcube_present_immediate` | tuned-stock | 22799.65 | 7192.83 | 4269.10 | 0.119 | 0.142 | 2962 | 130.7 | 5 | -14.1% | — |
| `vkcube_present_mailbox` | stock | — | — | — | — | — | — | — | — | baseline | — |
| `vkcube_present_mailbox` | tuned-stock | — | — | — | — | — | — | — | — | — | — |
| `vkcube_present_fifo` | stock | 240.01 | 208.77 | 177.81 | 4.583 | 5.257 | 1065 | 50.2 | 2 | baseline | median_frametime_ms_range:PASS |
| `vkcube_present_fifo` | tuned-stock | 240.01 | 217.72 | 172.76 | 4.284 | 5.304 | 1065 | 48.9 | 2 | +0.0% | median_frametime_ms_range:PASS |
| `cp2077_ian` | stock | 166.17 | 112.31 | 83.01 | 8.258 | 9.188 | 2857 | 434.1 | 5 | baseline | — |
| `cp2077_ian` | tuned-stock | 180.95 | 111.83 | 83.64 | 8.179 | 9.333 | 2872 | 471.1 | 5 | +8.9% | — |
| `cp2077_1080p_low` | stock | 240.86 | 145.98 | 83.42 | 5.769 | 7.564 | 2880 | 329.7 | 5 | baseline | max_fps_gt:PASS |
| `cp2077_1080p_low` | tuned-stock | 236.47 | 153.70 | 118.18 | 6.019 | 7.154 | 2895 | 332.7 | 5 | -1.8% | max_fps_gt:PASS |
| `e33_traversal` | stock | 97.61 | 78.40 | 71.45 | 12.203 | 13.707 | 2820 | 431.6 | 5 | baseline | — |
| `e33_traversal` | tuned-stock | 97.28 | 77.56 | 70.98 | 12.315 | 13.675 | 2857 | 458.3 | 5 | -0.3% | — |
| `doom_tda_bench` | stock | 94.72 | 69.95 | 65.08 | 13.688 | 15.016 | 2767 | 499.4 | 5 | baseline | — |
| `doom_tda_bench` | tuned-stock | 96.91 | 71.10 | 64.95 | 13.437 | 14.709 | 2835 | 549.8 | 5 | +2.3% | — |
| `cp2077_ian_stream` | stock | 153.13 | 103.56 | 71.65 | 8.749 | 10.594 | 2857 | 406.5 | 5 | baseline | — |
| `cp2077_ian_stream` | tuned-stock | 153.21 | 107.61 | 71.25 | 8.558 | 9.825 | 2880 | 447.1 | 5 | +0.1% | — |
