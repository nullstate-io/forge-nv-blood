# Forge Benchmark Comparison Table

| Profile | Label | Avg FPS | 1% Low | 0.1% Low | p99 ms | p99.9 ms | Clock MHz | Power W | PCIe Gen | Delta Avg | Assertions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `vkcube_present_immediate` | stock | 26538.58 | 14771.27 | 5095.03 | 0.041 | 0.093 | 2962 | 134.0 | 5 | baseline | — |
| `vkcube_present_mailbox` | stock | — | — | — | — | — | — | — | — | baseline | — |
| `vkcube_present_fifo` | stock | 240.01 | 208.77 | 177.81 | 4.583 | 5.257 | 1065 | 50.2 | 2 | baseline | median_frametime_ms_range:PASS |
| `cp2077_ian` | stock | 166.17 | 112.31 | 83.01 | 8.258 | 9.188 | 2857 | 434.1 | 5 | baseline | — |
| `cp2077_1080p_low` | stock | 240.86 | 145.98 | 83.42 | 5.769 | 7.564 | 2880 | 329.7 | 5 | baseline | max_fps_gt:PASS |
| `e33_traversal` | stock | 97.61 | 78.40 | 71.45 | 12.203 | 13.707 | 2820 | 431.6 | 5 | baseline | — |
| `doom_tda_bench` | stock | 94.72 | 69.95 | 65.08 | 13.688 | 15.016 | 2767 | 499.4 | 5 | baseline | — |
