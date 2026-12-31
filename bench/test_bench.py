import json
import sys
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
import importlib.util

def _load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

bench = _load("bench_mod") if False else None
spec_b = importlib.util.spec_from_file_location("bench_script", BENCH_DIR / "bench.py")
bench = importlib.util.module_from_spec(spec_b)
sys.modules["bench_script"] = bench
spec_b.loader.exec_module(bench)
frametimes = _load("frametimes")
report = _load("report")


class TestBenchHarness(unittest.TestCase):
    def test_frametimes_synthetic_csv(self):
        # 99 frames of 10 ms + 1 frame of 100 ms => total 1090 ms, avg FPS = 100000/1090 = 91.74
        # worst 1% = 1 frame (100 ms) => 1% low = 10.0 FPS; 0.1% low = 10.0 FPS; p99 = 10.0 ms
        rows = ["os,cpu", "linux,9950x3d", "fps,frametime"]
        rows.extend(["100,10.0"] * 99)
        rows.append("10,100.0")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "mh.csv"
            p.write_text("\n".join(rows) + "\n")
            fts = frametimes.parse_mangohud_csv(p)
            m = frametimes.compute_metrics(fts)
        self.assertEqual(m["frames"], 100)
        self.assertAlmostEqual(m["avg_fps"], 91.74, places=2)
        self.assertAlmostEqual(m["low_1pct_fps"], 10.0, places=2)
        self.assertAlmostEqual(m["low_01pct_fps"], 10.0, places=2)
        self.assertAlmostEqual(m["frametime_ms"]["p99"], 10.0, places=2)
        self.assertAlmostEqual(m["frametime_ms"]["max"], 100.0, places=2)

    def test_aggregation_and_assertions(self):
        r1 = {"avg_fps": 100.0, "low_1pct_fps": 70.0, "low_01pct_fps": 50.0, "frametime_ms": {"min": 4.0, "median": 4.1, "p99": 12.0, "p999": 16.0}}
        r2 = {"avg_fps": 110.0, "low_1pct_fps": 75.0, "low_01pct_fps": 55.0, "frametime_ms": {"min": 3.5, "median": 4.2, "p99": 11.0, "p999": 15.0}}
        r3 = {"avg_fps": 120.0, "low_1pct_fps": 80.0, "low_01pct_fps": 60.0, "frametime_ms": {"min": 5.0, "median": 4.3, "p99": 10.0, "p999": 14.0}}
        g = [{"clock_gr_mhz": {"median": 2800}, "power_w": {"median": 420}, "pcie_gen": {"median": 5}, "throttle_reasons": []}]
        agg = bench.aggregate_measured([r1, r2, r3], g)
        self.assertEqual(agg["n_measured"], 3)
        self.assertEqual(agg["avg_fps"], {"min": 100.0, "median": 110.0, "max": 120.0})
        res = bench.evaluate_assertions({"max_fps_gt": 125.0, "median_frametime_ms_range": [3.87, 4.47]}, agg)
        self.assertTrue(res["max_fps_gt"]["ok"])
        self.assertTrue(res["median_frametime_ms_range"]["ok"])

    def test_plan_env_disabled_and_blocked(self):
        suite = bench.load_suite(BENCH_DIR / "suite.json")
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            plan = bench.make_plan(suite, "stock", bench_dir=bdir)
            by_id = {p["id"]: p for p in plan["profiles"]}
            self.assertEqual(by_id["cs2_benchmark"]["status"], "disabled")
            self.assertIn("moonlight_paired", by_id["cp2077_ian_stream"]["status"])
            cp_env = by_id["cp2077_1080p_low"]["runs"][0]["env"]
            self.assertIn("fps_limit=0", cp_env["MANGOHUD_CONFIG"])
            self.assertTrue(cp_env["MANGOHUD_CONFIGFILE"].endswith("mangohud-bench.conf"))
            self.assertIn("autostart_log=12", cp_env["MANGOHUD_CONFIG"])
            e33_env = by_id["e33_traversal"]["runs"][0]["env"]
            self.assertIn("autostart_log=0", e33_env["MANGOHUD_CONFIG"])
            self.assertIn("toggle_logging=Shift_L+F2", e33_env["MANGOHUD_CONFIG"])
            self.assertEqual(by_id["vkcube_present_immediate"]["runs"][0]["cmd"][:2], ["timeout", "20"])
            self.assertEqual(len(by_id["cp2077_1080p_low"]["runs"]), 4)  # 1 warmup + 3 measured
            (bdir / ".moonlight_paired").touch()
            plan2 = bench.make_plan(suite, "stock", bench_dir=bdir)
            by_id2 = {p["id"]: p for p in plan2["profiles"]}
            self.assertNotIn("moonlight_paired", by_id2["cp2077_ian_stream"]["status"])

    def test_preflight_busy_idle_and_120hz(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            (bdir / ".approved").touch()
            # Busy GPU -> fail
            pf_busy = bench.run_preflight(
                bench_dir=bdir,
                sample_gpu_fn=lambda: [{"util_pct": 98.0, "mem_mib": 22000.0}],
                steam_running_fn=lambda: [],
                x_socket_fn=lambda: True,
                sunshine_active_fn=lambda: False,
                display_fn=lambda: {"refresh_rate_hz": 240.004, "color_space": "1", "color_range": "1"},
            )
            self.assertFalse(pf_busy["ok"])
            self.assertFalse(pf_busy["checks"]["gpu_exclusive"]["ok"])
            self.assertTrue(pf_busy["checks"]["display_240hz"]["ok"])

            # Idle GPU @ 240 Hz -> pass
            pf_ok = bench.run_preflight(
                bench_dir=bdir,
                sample_gpu_fn=lambda: [{"util_pct": 0.5, "mem_mib": 500.0}],
                steam_running_fn=lambda: [],
                x_socket_fn=lambda: True,
                sunshine_active_fn=lambda: False,
                display_fn=lambda: {"refresh_rate_hz": 240.004, "color_space": "1", "color_range": "1"},
            )
            self.assertTrue(pf_ok["ok"])

            # 120 Hz display -> fail with display-mode.sh hint
            pf_120 = bench.run_preflight(
                bench_dir=bdir,
                sample_gpu_fn=lambda: [{"util_pct": 0.5, "mem_mib": 500.0}],
                steam_running_fn=lambda: [],
                x_socket_fn=lambda: True,
                sunshine_active_fn=lambda: False,
                display_fn=lambda: {"refresh_rate_hz": 119.88, "color_space": "0", "color_range": "0"},
            )
            self.assertFalse(pf_120["ok"])
            self.assertFalse(pf_120["checks"]["display_240hz"]["ok"])
            self.assertIn("display-mode.sh", pf_120["checks"]["display_240hz"]["hint"])

    def test_placeholder_preset_refused(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            (bdir / "presets").mkdir()
            (bdir / "presets" / "cp2077-4k-rt.json").write_text(json.dumps({"_placeholder": True}))
            prof = {"id": "cp2077_4k_rt", "enabled": True, "requires": [], "preset_file": "presets/cp2077-4k-rt.json"}
            status, _ = bench.profile_status(prof, bench_dir=bdir)
            self.assertEqual(status, "blocked: placeholder_preset")

    def test_report_renders_two_aggregates(self):
        aggs = {
            "stock": {
                "profiles": {
                    "cp2077_4k_rt": {
                        "avg_fps": {"median": 100.0},
                        "low_1pct_fps": {"median": 75.0},
                        "low_01pct_fps": {"median": 60.0},
                        "frametime_p99_ms": {"median": 13.5},
                        "frametime_p999_ms": {"median": 16.2},
                        "clock_gr_mhz": {"median": 2700},
                        "power_w": {"median": 495.0},
                        "pcie_gen": {"median": 5},
                        "assertions": {},
                    }
                }
            },
            "tuned": {
                "profiles": {
                    "cp2077_4k_rt": {
                        "avg_fps": {"median": 110.0},
                        "low_1pct_fps": {"median": 84.0},
                        "low_01pct_fps": {"median": 68.0},
                        "frametime_p99_ms": {"median": 12.0},
                        "frametime_p999_ms": {"median": 14.8},
                        "clock_gr_mhz": {"median": 2880},
                        "power_w": {"median": 585.0},
                        "pcie_gen": {"median": 5},
                        "assertions": {"max_fps_gt": {"ok": True}},
                    }
                }
            },
        }
        md = report.render_table(aggs)
        self.assertIn("`cp2077_4k_rt`", md)
        self.assertIn("+10.0%", md)
        self.assertIn("max_fps_gt:PASS", md)

    def test_pick_mangohud_csv_skips_summary_and_gpu(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "gpu.csv").write_text("x" * 5000)
            (d / "game_summary.csv").write_text("x" * 9000)
            (d / "game_small.csv").write_text("x" * 100)
            (d / "game_main.csv").write_text("x" * 2000)
            picked = bench.pick_mangohud_csv(d)
            self.assertEqual(picked.name, "game_main.csv")

    def test_parse_bpftrace_census(self):
        raw = "@nv_cnt[Cyberpunk2077.e, 42]: 15\n@rm_ctrl[1234, 545265410]: 7\n@drm_cnt[Xorg, 160]: 99\n"
        parsed = bench.parse_bpftrace_census(raw)
        self.assertEqual(parsed["nv_cnt"]["Cyberpunk2077.e, 42"], 15)
        self.assertEqual(parsed["rm_ctrl"]["1234, 545265410"], 7)
        self.assertEqual(parsed["drm_cnt"]["Xorg, 160"], 99)

    def test_aggregate_measured_handles_error_and_zero_min(self):
        err_only = [{"error": "no frametime samples"}]
        self.assertEqual(bench.aggregate_measured(err_only), {"error": "no measured runs"})
        zero_min = [{
            "avg_fps": 100.0,
            "low_1pct_fps": 80.0,
            "low_01pct_fps": 60.0,
            "frametime_ms": {"min": 0.0, "median": 10.0, "p99": 12.0, "p999": 14.0},
        }]
        agg = bench.aggregate_measured([{"error": "no frametime samples"}, *zero_min])
        self.assertEqual(agg["n_measured"], 1)
        self.assertEqual(agg["max_fps_est"], {})

    def test_report_orders_tuned_stock_after_stock(self):
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td)
            for lbl in ("final", "stage2a", "tuned-stock", "stock"):
                d = runs / lbl
                d.mkdir()
                (d / "aggregate.json").write_text(json.dumps({"profiles": {}}))
            aggs = report.load_aggregates(runs)
            self.assertEqual(list(aggs.keys()), ["stock", "tuned-stock", "stage2a", "final"])


if __name__ == "__main__":
    unittest.main()
