#!/usr/bin/env python3
"""Unit tests for Stage 4 soak and final benchmark comparison tools."""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BENCH_DIR = Path(__file__).resolve().parent


def _load_module(name: str, filename: str):
    path = BENCH_DIR / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


soak = _load_module("soak_2h", "soak-2h.py")
cmp_final = _load_module("compare_final", "compare-final.py")


class TestSoak2h(unittest.TestCase):
    def setUp(self) -> None:
        self.thresholds = {
            "max_vram_slope_mib_hr": 10.0,
            "max_slab_delta": 4,
            "max_kernel_rss_delta_bytes": 65536,
            "max_fps_drop_pct": 5.0,
            "max_p99_regression_pct": 5.0,
            "allow_dmesg_delta": 0,
        }

    def _sample(self, elapsed_s: float, vram: float, slab_used: int = 34, rss: int = 20660224,
                warn_delta: int = 0, crit_delta: int = 0) -> dict:
        return {
            "ts": "2026-12-31T00:00:00+00:00",
            "elapsed_s": elapsed_s,
            "phase": "phase1" if elapsed_s < 3600 else "phase2",
            "target_mode": "4K120_10bit_HDR_AV1" if elapsed_s < 3600 else "4K240_10bit_HDR_AV1",
            "gpu": {"temp_c": 58.0, "power_w": 220.0, "clock_gr_mhz": 2880, "vram_used_mib": vram},
            "kernel_modules": {"modules": {"nvidia": rss}, "total_bytes": rss},
            "slabinfo": {"kmalloc_active_bytes": 4 * 1024 * 1024},
            "forge_nv": {"stats": {"ioctl_total": 100}, "gsp_rpc": None, "vram_fifo": None},
            "forge_nv_modeset": {"ref_slab_used": slab_used, "ref_slab_peak": max(34, slab_used)},
            "dmesg": {"source": "sudo-dmesg", "warn_delta": warn_delta, "critical_delta": crit_delta, "last_critical": []},
            "nvenc": {"encode_avg_ms": 1.6, "p2b_p99_ms": 4.9, "frames_overwritten": 1, "frames_skipped_pace": 0},
        }

    def test_linear_slope_flat_and_positive(self) -> None:
        flat = [(float(i * 60), 4096.0) for i in range(10)]
        self.assertAlmostEqual(soak.linear_slope_per_hour(flat) or 0.0, 0.0, places=6)

        # +0.5 MiB per minute == +30.0 MiB/hr.
        rising = [(float(i * 60), 4096.0 + i * 0.5) for i in range(10)]
        self.assertAlmostEqual(soak.linear_slope_per_hour(rising) or 0.0, 30.0, places=4)
        self.assertIsNone(soak.linear_slope_per_hour([(0.0, 1.0)]))
        self.assertIsNone(soak.linear_slope_per_hour([(5.0, 1.0), (5.0, 2.0)]))

    def test_flat_soak_passes(self) -> None:
        samples = [self._sample(i * 600.0, 4096.0) for i in range(10)]
        fps_rows = [(i * 600.0, 165.0, 6.06) for i in range(10)]
        res = soak.evaluate_soak(samples, fps_rows, split_s=3600.0, thresholds=self.thresholds)
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["reasons"], [])
        self.assertEqual(res["leaks"]["vram_slope_mib_hr"], 0.0)
        self.assertEqual(res["phase_comparison"]["fps_change_pct"], 0.0)

    def test_positive_vram_leak_and_slab_delta_fail(self) -> None:
        samples = [self._sample(i * 600.0, 4096.0 + i * 5.0, slab_used=34 + i) for i in range(10)]
        res = soak.evaluate_soak(samples, [], split_s=3600.0, thresholds=self.thresholds)
        self.assertEqual(res["verdict"], "FAIL")
        joined = " ".join(res["reasons"])
        self.assertIn("vram_leak_slope", joined)
        self.assertIn("ref_slab_used delta", joined)

    def test_hour1_vs_hour2_regression_detected(self) -> None:
        samples = [self._sample(i * 600.0, 4096.0) for i in range(10)]
        fps_rows = [
            (100.0, 170.0, 6.0),
            (200.0, 170.0, 6.0),
            (3700.0, 150.0, 7.2),
            (3800.0, 150.0, 7.2),
        ]
        res = soak.evaluate_soak(samples, fps_rows, split_s=3600.0, thresholds=self.thresholds)
        self.assertEqual(res["verdict"], "FAIL")
        joined = " ".join(res["reasons"])
        self.assertIn("hour2_fps_drop", joined)
        self.assertIn("hour2_p99_regression", joined)

    def test_missing_optional_procfs_files_handled(self) -> None:
        with mock.patch.object(soak, "_read_text", return_value=None), \
             mock.patch.object(soak, "_run_cmd", return_value=(1, "")), \
             mock.patch.object(soak, "_read_slabinfo", return_value=""), \
             mock.patch.object(soak, "_read_kernel_log", return_value=("unavailable", "")):
            s = soak.collect_sample(
                elapsed_s=0.0,
                phase="phase1",
                target_mode="4K120_10bit_HDR_AV1",
                dmesg_baseline={"warn_count": 0, "critical_count": 0},
                nvenc_stats_path=None,
                nvenc_cmd=None,
                moonlight_skipped=True,
                dry_run=False,
            )
        self.assertIsNone(s["forge_nv"]["stats"])
        self.assertIsNone(s["forge_nv"]["gsp_rpc"])
        self.assertIsNone(s["forge_nv"]["vram_fifo"])
        self.assertIsNone(s["forge_nv_modeset"])
        self.assertIsNone(s["nvenc"])
        self.assertEqual(s["dmesg"]["source"], "unavailable")

    def test_dmesg_xid_warning_bug_matching(self) -> None:
        log = "\n".join([
            "eth0: link up",
            "NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.",
            "WARNING: CPU: 2 PID: 100 at drivers/gpu/test.c:42",
            "BUG: unable to handle page fault for address: ffff",
            "Call Trace:",
        ])
        counts = soak.parse_dmesg_counts(log)
        self.assertEqual(counts["warn_count"], 4)
        self.assertEqual(counts["critical_count"], 2)
        self.assertTrue(any("Xid" in ln for ln in counts["last_critical"]))
        self.assertTrue(any("BUG:" in ln for ln in counts["last_critical"]))


class TestCompareFinal(unittest.TestCase):
    def test_zero_division_guard(self) -> None:
        self.assertEqual(cmp_final._delta_pct(0.0, 100.0), "N/A")
        self.assertEqual(cmp_final._delta_pct(None, 100.0), "N/A")
        self.assertEqual(cmp_final._delta_pct(100.0, None), "N/A")
        self.assertEqual(cmp_final._delta_pct(100.0, 125.0), "+25.0%")

    def test_missing_final_and_partial_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            runs = root / "runs"
            (runs / "stock").mkdir(parents=True)
            (runs / "stage2a").mkdir(parents=True)

            # stock has zero avg_fps on one profile and lacks cp2077_ian_stream.
            (runs / "stock" / "aggregate.json").write_text(json.dumps({
                "label": "stock",
                "profiles": {
                    "zero_prof": {
                        "avg_fps": {"median": 0.0},
                        "low_1pct_fps": {"median": 0.0},
                        "low_01pct_fps": {"median": 0.0},
                        "frametime_p99_ms": {"median": None},
                        "frametime_p999_ms": {"median": None},
                        "power_w": {"median": 25.0},
                    }
                },
            }))
            # stage2a has both zero_prof and an extra profile; final is intentionally missing.
            (runs / "stage2a" / "aggregate.json").write_text(json.dumps({
                "label": "stage2a",
                "profiles": {
                    "zero_prof": {
                        "avg_fps": {"median": 120.0},
                        "low_1pct_fps": {"median": 90.0},
                        "low_01pct_fps": {"median": 70.0},
                        "frametime_p99_ms": {"median": 9.1},
                        "frametime_p999_ms": {"median": 10.2},
                        "power_w": {"median": 320.0},
                    },
                    "extra_prof": {
                        "avg_fps": {"median": 200.0},
                    },
                },
            }))

            aggs = {
                "stock": json.loads((runs / "stock" / "aggregate.json").read_text()),
                "stage2a": json.loads((runs / "stage2a" / "aggregate.json").read_text()),
            }
            md = cmp_final.render_markdown(
                aggs=aggs,
                doom={},
                moonlight={},
                mod_bytes={},
                loc_rows=[],
                missing_labels=["tuned-stock", "final"],
            )
            self.assertIn("missing `aggregate.json` for label(s): `tuned-stock`, `final`", md)
            self.assertIn("`zero_prof`", md)
            self.assertIn("`extra_prof`", md)
            self.assertIn("N/A", md)
            self.assertNotIn("—", md)

    def test_empty_doom_json_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "benchmark-empty.json"
            p.write_text(json.dumps({"frames": []}))
            self.assertIsNone(cmp_final.parse_doom_json(p))
            p2 = Path(td) / "benchmark-bad.json"
            p2.write_text("{not-json")
            self.assertIsNone(cmp_final.parse_doom_json(p2))


if __name__ == "__main__":
    unittest.main()
