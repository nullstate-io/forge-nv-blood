#!/usr/bin/env python3
"""Render baseline/BENCH-TABLE.md from aggregate.json files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RUNS = REPO_DIR / "baseline" / "runs"
DEFAULT_OUT = REPO_DIR / "baseline" / "BENCH-TABLE.md"


def _fmt(v: Any, digits: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return str(v)


def _delta(base: Any, cur: Any) -> str:
    try:
        b = float(base)
        c = float(cur)
        if b == 0:
            return "—"
        return f"{((c - b) / b) * 100.0:+.1f}%"
    except (TypeError, ValueError):
        return "—"


def render_table(aggs: dict[str, dict[str, Any]]) -> str:
    labels = list(aggs.keys())
    lines = ["# Forge Benchmark Comparison Table", ""]
    if not labels:
        lines.append("No `aggregate.json` files found yet.")
        return "\n".join(lines) + "\n"

    all_profiles: list[str] = []
    for agg in aggs.values():
        for pid in agg.get("profiles", {}):
            if pid not in all_profiles:
                all_profiles.append(pid)

    base_label = "stock" if "stock" in aggs else labels[0]
    header = ["Profile", "Label", "Avg FPS", "1% Low", "0.1% Low", "p99 ms", "p99.9 ms", "Clock MHz", "Power W", "PCIe Gen", "Delta Avg", "Assertions"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(["---"] * len(header)) + " |")

    for pid in all_profiles:
        base_fps = aggs.get(base_label, {}).get("profiles", {}).get(pid, {}).get("avg_fps", {}).get("median")
        for lbl in labels:
            p = aggs[lbl].get("profiles", {}).get(pid)
            if not p:
                continue
            avg_fps = p.get("avg_fps", {}).get("median")
            d_str = "baseline" if lbl == base_label else _delta(base_fps, avg_fps)
            asserts = p.get("assertions", {})
            if asserts:
                a_str = ", ".join(f"{k}:{'PASS' if v.get('ok') else 'FAIL'}" for k, v in asserts.items())
            else:
                a_str = "—"
            row = [
                f"`{pid}`",
                lbl,
                _fmt(avg_fps),
                _fmt(p.get("low_1pct_fps", {}).get("median")),
                _fmt(p.get("low_01pct_fps", {}).get("median")),
                _fmt(p.get("frametime_p99_ms", {}).get("median"), 3),
                _fmt(p.get("frametime_p999_ms", {}).get("median"), 3),
                _fmt(p.get("clock_gr_mhz", {}).get("median"), 0),
                _fmt(p.get("power_w", {}).get("median"), 1),
                _fmt(p.get("pcie_gen", {}).get("median"), 0),
                d_str,
                a_str,
            ]
            lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def load_aggregates(runs_dir: Path) -> dict[str, dict[str, Any]]:
    aggs: dict[str, dict[str, Any]] = {}
    if runs_dir.is_dir():
        for lbl in ("stock", "tuned-stock", "tuned", "stage2a", "final"):
            p = runs_dir / lbl / "aggregate.json"
            if p.exists():
                aggs[lbl] = json.loads(p.read_text())
        for p in sorted(runs_dir.glob("*/aggregate.json")):
            lbl = p.parent.name
            if lbl not in aggs:
                aggs[lbl] = json.loads(p.read_text())
    return aggs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render BENCH-TABLE.md from aggregate.json files")
    ap.add_argument("--runs-dir", default=str(DEFAULT_RUNS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)

    runs_dir = Path(args.runs_dir)
    aggs = load_aggregates(runs_dir)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_table(aggs))
    print(f"Wrote {out} ({len(aggs)} label(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
