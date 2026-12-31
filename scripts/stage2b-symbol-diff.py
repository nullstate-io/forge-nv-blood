#!/usr/bin/env python3
"""Compare two nv-kernel.o or nv-modeset-kernel.o relocatable objects.

Stdlib Python 3 only. Reports file bytes, ELF section sizes (.text, .rodata,
.data, .bss), defined/undefined global symbol counts, and exact boundary
symbol deltas against kernel/nv/ or kernel/modeset/ object files.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SECTIONS = (".text", ".rodata", ".data", ".bss")
EXCLUDED_OBJS = {
    "nv": {"nv-kernel.o", "nvidia.o", "nvidia.mod.o"},
    "modeset": {"nv-modeset-kernel.o", "nvidia-modeset.o", "nvidia-modeset.mod.o"},
}
DEFAULT_BOUNDARY = {
    "nv": "kernel/nv",
    "modeset": "kernel/modeset",
}


def run_cmd(cmd: List[str]) -> str:
    return subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE)


def detect_kind(path: str) -> str:
    name = os.path.basename(path)
    if "modeset" in name or "nvkms" in name:
        return "modeset"
    return "nv"


def section_sizes(obj_path: str) -> Dict[str, int]:
    out = run_cmd(["readelf", "-SW", obj_path])
    sizes = {s: 0 for s in SECTIONS}
    # Format: [ 1] .text PROGBITS <addr> <off> <hex_size> ...
    pat = re.compile(r"^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)")
    for line in out.splitlines():
        m = pat.match(line)
        if not m:
            continue
        sec, hex_sz = m.group(1), m.group(2)
        if sec in sizes:
            sizes[sec] += int(hex_sz, 16)
    return sizes


def nm_symbols(obj_path: str, flags: List[str]) -> Set[str]:
    out = run_cmd(["nm", *flags, obj_path])
    syms: Set[str] = set()
    for line in out.splitlines():
        parts = line.split()
        if parts:
            syms.add(parts[-1])
    return syms


def collect_boundary(boundary_dir: str, kind: str) -> Tuple[List[str], Set[str], Set[str]]:
    excl = EXCLUDED_OBJS.get(kind, set())
    objs = sorted(
        f for f in glob.glob(os.path.join(boundary_dir, "*.o"))
        if os.path.basename(f) not in excl
    )
    defs: Set[str] = set()
    unds: Set[str] = set()
    for o in objs:
        defs |= nm_symbols(o, ["-g", "--defined-only"])
        unds |= nm_symbols(o, ["-u"])
    return [os.path.basename(o) for o in objs], defs, unds


def pct(delta: int, base: int) -> Optional[float]:
    if base == 0:
        return None
    return round((delta / base) * 100.0, 2)


def compare_pair(
    base_path: str,
    cand_path: str,
    kind: str,
    boundary_dir: Optional[str],
    max_list: int,
) -> Dict[str, object]:
    for p in (base_path, cand_path):
        if not os.path.isfile(p):
            raise FileNotFoundError(f"object file not found: {p}")

    base_bytes = os.path.getsize(base_path)
    cand_bytes = os.path.getsize(cand_path)
    byte_delta = cand_bytes - base_bytes

    base_secs = section_sizes(base_path)
    cand_secs = section_sizes(cand_path)
    sec_diff = {}
    for s in SECTIONS:
        d = cand_secs[s] - base_secs[s]
        sec_diff[s] = {
            "base": base_secs[s],
            "candidate": cand_secs[s],
            "delta": d,
            "delta_pct": pct(d, base_secs[s]),
        }

    base_def = nm_symbols(base_path, ["-g", "--defined-only"])
    cand_def = nm_symbols(cand_path, ["-g", "--defined-only"])
    base_und = nm_symbols(base_path, ["-u"])
    cand_und = nm_symbols(cand_path, ["-u"])

    def_added = sorted(cand_def - base_def)
    def_removed = sorted(base_def - cand_def)
    und_added = sorted(cand_und - base_und)
    und_removed = sorted(base_und - cand_und)

    def maybe_cap(items: List[str]) -> List[str]:
        return items if max_list <= 0 else items[:max_list]

    result: Dict[str, object] = {
        "kind": kind,
        "base": base_path,
        "candidate": cand_path,
        "size_bytes": {
            "base": base_bytes,
            "candidate": cand_bytes,
            "delta": byte_delta,
            "delta_pct": pct(byte_delta, base_bytes),
        },
        "sections": sec_diff,
        "symbols": {
            "defined_globals": {
                "base": len(base_def),
                "candidate": len(cand_def),
                "delta": len(cand_def) - len(base_def),
                "added_count": len(def_added),
                "removed_count": len(def_removed),
                "added": maybe_cap(def_added),
                "removed": maybe_cap(def_removed),
            },
            "undefined": {
                "base": len(base_und),
                "candidate": len(cand_und),
                "delta": len(cand_und) - len(base_und),
                "added_count": len(und_added),
                "removed_count": len(und_removed),
                "added": maybe_cap(und_added),
                "removed": maybe_cap(und_removed),
            },
        },
        "boundary": None,
    }

    if boundary_dir and os.path.isdir(boundary_dir):
        b_objs, b_defs, b_unds = collect_boundary(boundary_dir, kind)
        if b_objs:
            base_imports = b_unds & base_def
            cand_imports = b_unds & cand_def
            base_exports = base_und & b_defs
            cand_exports = cand_und & b_defs
            base_ext_und = base_und - b_defs
            cand_ext_und = cand_und - b_defs
            result["boundary"] = {
                "dir": boundary_dir,
                "objects_count": len(b_objs),
                "objects": b_objs,
                "imports_from_core": {
                    "base": len(base_imports),
                    "candidate": len(cand_imports),
                    "missing": sorted(base_imports - cand_imports),
                    "added": sorted(cand_imports - base_imports),
                },
                "exports_to_core": {
                    "base": len(base_exports),
                    "candidate": len(cand_exports),
                    "dropped": sorted(base_exports - cand_exports),
                    "added": sorted(cand_exports - base_exports),
                },
                "core_undef_outside_boundary": {
                    "base": sorted(base_ext_und),
                    "candidate": sorted(cand_ext_und),
                    "added": sorted(cand_ext_und - base_ext_und),
                    "removed": sorted(base_ext_und - cand_ext_und),
                },
            }
    return result


def format_report(r: Dict[str, object]) -> str:
    lines = []
    sz = r["size_bytes"]
    kind = r["kind"]
    base = r["base"]
    cand = r["candidate"]
    lines.append(f"=== {kind} ===")
    lines.append(f"  base:      {base}")
    lines.append(f"  candidate: {cand}")
    dp = f" ({sz['delta_pct']:+.2f}%)" if sz["delta_pct"] is not None else ""
    lines.append(f"  bytes:     {sz['base']:,} -> {sz['candidate']:,} ({sz['delta']:+,}{dp})")
    lines.append("  sections:")
    for s in SECTIONS:
        sd = r["sections"][s]
        sdp = f" ({sd['delta_pct']:+.2f}%)" if sd["delta_pct"] is not None else ""
        lines.append(f"    {s:<8} {sd['base']:>10,} -> {sd['candidate']:>10,} ({sd['delta']:+,}{sdp})")
    dg = r["symbols"]["defined_globals"]
    un = r["symbols"]["undefined"]
    lines.append(
        f"  defined:   {dg['base']} -> {dg['candidate']} ({dg['delta']:+d}; "
        f"+{dg['added_count']} / -{dg['removed_count']})"
    )
    lines.append(
        f"  undefined: {un['base']} -> {un['candidate']} ({un['delta']:+d}; "
        f"+{un['added_count']} / -{un['removed_count']})"
    )
    b = r["boundary"]
    if b is not None:
        imp = b["imports_from_core"]
        exp = b["exports_to_core"]
        ext = b["core_undef_outside_boundary"]
        lines.append(f"  boundary ({b['dir']}, {b['objects_count']} objs):")
        lines.append(
            f"    imports (boundary <- core): {imp['base']} -> {imp['candidate']} "
            f"(missing={len(imp['missing'])}, added={len(imp['added'])})"
        )
        if imp["missing"]:
            lines.append(f"      MISSING IMPORTS: {imp['missing']}")
        lines.append(
            f"    exports (boundary -> core): {exp['base']} -> {exp['candidate']} "
            f"(dropped={len(exp['dropped'])}, added={len(exp['added'])})"
        )
        lines.append(
            f"    external undef (kernel):    {len(ext['base'])} -> {len(ext['candidate'])} "
            f"(added={ext['added']}, removed={ext['removed']})"
        )
    else:
        lines.append("  boundary: (not found or no .o files)")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff nv-kernel.o / nv-modeset-kernel.o builds.")
    parser.add_argument("base", nargs="?", help="Baseline object file (e.g. stock .o_binary)")
    parser.add_argument("candidate", nargs="?", help="Candidate object file (source-built or pruned .o)")
    parser.add_argument(
        "--pair",
        action="append",
        metavar="KIND:BASE:CAND[:BOUNDARY_DIR]",
        help="Repeatable pair spec for comparing multiple artifacts in one run.",
    )
    parser.add_argument("--kind", choices=("auto", "nv", "modeset"), default="auto")
    parser.add_argument("--boundary-dir", help="Directory with boundary .o files (default: kernel/<kind>)")
    parser.add_argument("--json", dest="json_out", help="Write structured JSON report to this path")
    parser.add_argument("--max-list", type=int, default=0, help="Cap added/removed global symbol lists in JSON (0 = unlimited)")
    parser.add_argument("--strict", action="store_true", help="Exit 2 if any boundary import is missing or new external undef appears")
    args = parser.parse_args()

    repo_root = str(Path(__file__).resolve().parent.parent)
    pairs: List[Tuple[str, str, str, Optional[str]]] = []

    if args.pair:
        for spec in args.pair:
            parts = spec.split(":")
            if len(parts) not in (3, 4):
                parser.error(f"invalid --pair spec: {spec}")
            kind, bpath, cpath = parts[0], parts[1], parts[2]
            if kind not in ("auto", "nv", "modeset"):
                parser.error(f"invalid kind in --pair: {kind}")
            if kind == "auto":
                kind = detect_kind(bpath)
            bdir = parts[3] if len(parts) == 4 else os.path.join(repo_root, DEFAULT_BOUNDARY[kind])
            pairs.append((kind, bpath, cpath, bdir))

    if args.base and args.candidate:
        kind = detect_kind(args.base) if args.kind == "auto" else args.kind
        bdir = args.boundary_dir or os.path.join(repo_root, DEFAULT_BOUNDARY[kind])
        pairs.append((kind, args.base, args.candidate, bdir))
    elif args.base or args.candidate:
        parser.error("provide both base and candidate positional arguments")

    if not pairs:
        parser.error("provide <base> <candidate> or at least one --pair")

    reports = [compare_pair(bp, cp, k, bd, args.max_list) for (k, bp, cp, bd) in pairs]
    for rep in reports:
        print(format_report(rep))

    if args.json_out:
        payload = reports[0] if len(reports) == 1 else {"comparisons": reports}
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        print(f"Wrote JSON: {args.json_out}")

    if args.strict:
        for rep in reports:
            b = rep["boundary"]
            if b is not None:
                if b["imports_from_core"]["missing"] or b["core_undef_outside_boundary"]["added"]:
                    return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
