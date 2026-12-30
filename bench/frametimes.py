#!/usr/bin/env python3
"""Parse MangoHud CSV frametime logs into summary metrics JSON."""
import csv, json, math, statistics, sys
from pathlib import Path

def compute_metrics(frametimes_ms):
    if not frametimes_ms:
        return {"error": "no frametime samples"}
    n = len(frametimes_ms)
    total_ms = sum(frametimes_ms)
    avg_fps = (n * 1000.0) / total_ms if total_ms > 0 else 0.0
    s = sorted(frametimes_ms)
    def pct(p):
        idx = min(n - 1, max(0, int(math.ceil(p * n)) - 1))
        return s[idx]
    worst_1pct_k = max(1, int(math.ceil(n * 0.01)))
    worst_01pct_k = max(1, int(math.ceil(n * 0.001)))
    mean_worst_1 = statistics.mean(s[-worst_1pct_k:])
    mean_worst_01 = statistics.mean(s[-worst_01pct_k:])
    return {
        "frames": n,
        "duration_s": round(total_ms / 1000.0, 3),
        "avg_fps": round(avg_fps, 2),
        "low_1pct_fps": round(1000.0 / mean_worst_1, 2) if mean_worst_1 > 0 else 0.0,
        "low_01pct_fps": round(1000.0 / mean_worst_01, 2) if mean_worst_01 > 0 else 0.0,
        "frametime_ms": {
            "min": round(s[0], 3),
            "median": round(statistics.median(s), 3),
            "mean": round(statistics.mean(s), 3),
            "p99": round(pct(0.99), 3),
            "p999": round(pct(0.999), 3),
            "max": round(s[-1], 3),
        },
    }

def parse_mangohud_csv(path):
    fts = []
    with open(path, newline="") as f:
        lines = f.readlines()
    # MangoHud puts 2-3 header/os-info lines before the column header containing "frametime"
    start = None
    for i, line in enumerate(lines):
        if "frametime" in line.lower().split(",")[0:3] or line.lower().startswith("fps,frametime"):
            start = i
            break
    if start is None:
        # fallback: find first line with "frametime"
        for i, line in enumerate(lines):
            if "frametime" in line.lower():
                start = i
                break
    if start is None:
        raise ValueError(f"Could not locate CSV header in {path}")
    reader = csv.DictReader(lines[start:])
    col = None
    for k in (reader.fieldnames or []):
        if k and k.strip().lower() == "frametime":
            col = k
            break
    if col is None:
        raise ValueError(f"No frametime column in {reader.fieldnames}")
    for row in reader:
        try:
            v = float(row[col])
            if 0 < v <= 10000.0:
                fts.append(v)
        except (TypeError, ValueError):
            continue
    return fts

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: frametimes.py <mangohud.csv> [out.json]", file=sys.stderr)
        sys.exit(2)
    fts = parse_mangohud_csv(sys.argv[1])
    res = {"source": str(sys.argv[1]), **compute_metrics(fts)}
    txt = json.dumps(res, indent=2) + "\n"
    if len(sys.argv) >= 3:
        Path(sys.argv[2]).write_text(txt)
    print(txt, end="")
