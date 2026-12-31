#!/usr/bin/env python3
"""Exact Blood vs C-shim LOC and binary weight auditor for forge-nv-blood.

Read-only, stdlib-only, zero guesses (100% measured).
Writes structured JSON to /tmp/stage4-loc-weights.json by default.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
from pathlib import Path
from typing import Any


def count_lines(path: Path, comment_prefixes: tuple[str, ...]) -> dict[str, int]:
    total = 0
    blank = 0
    comment = 0
    code = 0
    in_block = False
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        total += 1
        s = raw.strip()
        if not s:
            blank += 1
            continue
        if in_block:
            comment += 1
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*"):
            comment += 1
            if "*/" not in s:
                in_block = True
            continue
        if any(s.startswith(p) for p in comment_prefixes):
            comment += 1
            continue
        code += 1
    return {"total": total, "code": code, "comment": comment, "blank": blank}


def add_counts(dst: dict[str, int], src: dict[str, int]) -> None:
    for k in ("total", "code", "comment", "blank"):
        dst[k] = dst.get(k, 0) + src[k]


def empty_counts() -> dict[str, int]:
    return {"files": 0, "total": 0, "code": 0, "comment": 0, "blank": 0}


def fmt_bytes(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MiB"
    if n >= 1024:
        return f"{n / 1024:.1f} KiB"
    return f"{n} B"


def classify_c_file(rel: str) -> str:
    base = Path(rel).name
    if rel.startswith("userspace/"):
        return "userspace_c_shim"
    if base.startswith("forge_nv_"):
        return "kernel_forge_nv_c_shim"
    if rel.startswith("kernel/"):
        return "kernel_nvidia_or_vendor_c"
    return "other_c"


def inspect_object_pair(repo_path: Path, stock_path: Path) -> dict[str, Any]:
    repo_info: dict[str, Any] = {"path": str(repo_path), "exists": repo_path.exists() or repo_path.is_symlink()}
    if repo_info["exists"]:
        repo_info["is_symlink"] = repo_path.is_symlink()
        repo_info["symlink_target"] = os.readlink(repo_path) if repo_path.is_symlink() else None
        try:
            st = repo_path.stat()
            repo_info["resolved_size_bytes"] = st.st_size
            repo_info["resolved_path"] = str(repo_path.resolve())
        except OSError as exc:
            repo_info["resolved_size_bytes"] = None
            repo_info["error"] = str(exc)
        repo_info["is_stock_symlink"] = bool(
            repo_info["is_symlink"]
            and repo_info["symlink_target"]
            and repo_info["symlink_target"].endswith(".o_binary")
        )
    stock_info: dict[str, Any] = {"path": str(stock_path), "exists": stock_path.exists()}
    if stock_info["exists"]:
        stock_info["size_bytes"] = stock_path.stat().st_size
    delta = None
    if repo_info.get("resolved_size_bytes") is not None and stock_info.get("size_bytes") is not None:
        delta = repo_info["resolved_size_bytes"] - stock_info["size_bytes"]
    return {
        "repo_object": repo_info,
        "stock_object": stock_info,
        "delta_bytes": delta,
        "same_as_stock_symlink": repo_info.get("is_stock_symlink", False),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Measure Blood vs C-shim LOC and artifact sizes.")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--json", dest="json_out", default="/tmp/stage4-loc-weights.json")
    ap.add_argument("--md", dest="md_out", default="")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()

    # 1. Blood LOC grouped by package (top 2 path components under kernel/tools/userspace)
    blood_by_pkg: dict[str, dict[str, Any]] = {}
    blood_totals = empty_counts()
    blood_prod_totals = empty_counts()
    blood_test_totals = empty_counts()

    for bf in sorted(repo.rglob("*.blood")):
        if ".git" in bf.parts or "build" in bf.parts:
            continue
        rel = str(bf.relative_to(repo))
        parts = Path(rel).parts
        pkg = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
        is_test = bf.name.endswith("_tests.blood") or bf.name.startswith("test_") or bf.name == "tests.blood"
        cnt = count_lines(bf, ("//",))

        b = blood_by_pkg.setdefault(pkg, {"prod": empty_counts(), "test": empty_counts(), "all": empty_counts()})
        bucket = b["test"] if is_test else b["prod"]
        bucket["files"] += 1
        add_counts(bucket, cnt)
        b["all"]["files"] += 1
        add_counts(b["all"], cnt)

        blood_totals["files"] += 1
        add_counts(blood_totals, cnt)
        target = blood_test_totals if is_test else blood_prod_totals
        target["files"] += 1
        add_counts(target, cnt)

    # 2. C LOC split honestly into shims vs vendor/kernel C (skip generated *.mod.c and conftest)
    c_groups: dict[str, dict[str, int]] = {
        "kernel_forge_nv_c_shim": empty_counts(),
        "userspace_c_shim": empty_counts(),
        "kernel_nvidia_or_vendor_c": empty_counts(),
        "other_c": empty_counts(),
    }
    c_files_detail: list[dict[str, Any]] = []
    for cf in sorted(repo.rglob("*.c")):
        if ".git" in cf.parts or "conftest" in cf.parts or "build" in cf.parts:
            continue
        if cf.name.endswith(".mod.c"):
            continue
        rel = str(cf.relative_to(repo))
        grp = classify_c_file(rel)
        cnt = count_lines(cf, ("//",))
        c_groups[grp]["files"] += 1
        add_counts(c_groups[grp], cnt)
        c_files_detail.append({"file": rel, "group": grp, **cnt})

    shim_total_code = c_groups["kernel_forge_nv_c_shim"]["code"] + c_groups["userspace_c_shim"]["code"]
    blood_prod_code = blood_prod_totals["code"]
    blood_to_shim_ratio = round(blood_prod_code / shim_total_code, 2) if shim_total_code > 0 else None

    # 3. Binary weights: .o_shipped, .ko, userspace .so / binaries
    o_shipped_list: list[dict[str, Any]] = []
    ko_list: list[dict[str, Any]] = []
    for p in sorted((repo / "kernel").rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(repo))
        if p.name.endswith(".o_shipped"):
            o_shipped_list.append({"file": rel, "size_bytes": p.stat().st_size})
        elif p.name.endswith(".ko"):
            ko_list.append({"file": rel, "size_bytes": p.stat().st_size})

    userspace_list: list[dict[str, Any]] = []
    for udir in sorted((repo / "userspace").glob("*")):
        if not udir.is_dir():
            continue
        for sub in ("build", "bin"):
            sdir = udir / sub
            if not sdir.is_dir():
                continue
            for p in sorted(sdir.iterdir()):
                if not p.is_file():
                    continue
                if p.suffix in (".json", ".md", ".txt", ".sh", ".py"):
                    continue
                if p.name.endswith(".so") or ".so." in p.name or os.access(p, os.X_OK):
                    userspace_list.append({"file": str(p.relative_to(repo)), "size_bytes": p.stat().st_size})

    # 4. Stock vs repo nv-kernel.o / nv-modeset-kernel.o comparison
    nv_stock_roots = sorted(Path("/usr/src").glob("nvidia-*"))
    nv_stock_root = nv_stock_roots[0] if nv_stock_roots else Path("/usr/src/nvidia-620.70.10")
    core_objects = {
        "stock_root": str(nv_stock_root),
        "nv_kernel_o": inspect_object_pair(
            repo / "kernel/nv/nv-kernel.o",
            nv_stock_root / "nvidia/nv-kernel.o_binary",
        ),
        "nv_modeset_kernel_o": inspect_object_pair(
            repo / "kernel/modeset/nv-modeset-kernel.o",
            nv_stock_root / "nvidia-modeset/nv-modeset-kernel.o_binary",
        ),
    }

    report: dict[str, Any] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "host": platform.node(),
        "repo": str(repo),
        "blood_loc": {
            "total": blood_totals,
            "production": blood_prod_totals,
            "tests": blood_test_totals,
            "by_package": blood_by_pkg,
        },
        "c_loc": {
            "groups": c_groups,
            "shim_total_code": shim_total_code,
            "blood_prod_to_c_shim_code_ratio": blood_to_shim_ratio,
            "shims": [f for f in c_files_detail if f["group"] in ("kernel_forge_nv_c_shim", "userspace_c_shim")],
        },
        "weights": {
            "o_shipped": o_shipped_list,
            "o_shipped_total_bytes": sum(x["size_bytes"] for x in o_shipped_list),
            "ko": ko_list,
            "ko_total_bytes": sum(x["size_bytes"] for x in ko_list),
            "userspace": userspace_list,
            "userspace_total_bytes": sum(x["size_bytes"] for x in userspace_list),
        },
        "nv_core_objects": core_objects,
    }

    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n")

    lines = [
        "# Stage 4 LOC & Binary Weights",
        "",
        f"- Host: `{report['host']}` | Timestamp: `{report['timestamp_utc']}`",
        f"- Blood LOC: **{blood_totals['code']} code** ({blood_totals['total']} total; prod={blood_prod_totals['code']}, test={blood_test_totals['code']}, files={blood_totals['files']})",
        f"- Our C shim LOC (`forge_nv_*.c` + `userspace/*.c`): **{shim_total_code} code** ({c_groups['kernel_forge_nv_c_shim']['files'] + c_groups['userspace_c_shim']['files']} files)",
        f"- Kernel vendor/NVIDIA C LOC (excl. `*.mod.c`, `conftest`): **{c_groups['kernel_nvidia_or_vendor_c']['code']} code** ({c_groups['kernel_nvidia_or_vendor_c']['files']} files)",
        f"- Blood prod : C shim code ratio: **{blood_to_shim_ratio}:1**",
        f"- JSON: `{json_path}`",
        "",
        "## Blood LOC by Package",
        "",
        "| Package | Files | Prod Code | Test Code | Total Lines |",
        "|---|---|---|---|---|",
    ]
    for pkg in sorted(blood_by_pkg):
        b = blood_by_pkg[pkg]
        lines.append(f"| `{pkg}` | {b['all']['files']} | {b['prod']['code']} | {b['test']['code']} | {b['all']['total']} |")

    lines.extend(["", "## Kernel `.o_shipped` & `.ko` Weights", "", "| Artifact | Bytes | Size |", "|---|---|---|"])
    for item in o_shipped_list + ko_list:
        lines.append(f"| `{item['file']}` | {item['size_bytes']} | {fmt_bytes(item['size_bytes'])} |")

    lines.extend(["", "## Userspace Binary / `.so` Weights", "", "| Artifact | Bytes | Size |", "|---|---|---|"])
    for item in userspace_list:
        lines.append(f"| `{item['file']}` | {item['size_bytes']} | {fmt_bytes(item['size_bytes'])} |")

    lines.extend(["", "## Stock vs Repo `nv-kernel.o` / `nv-modeset-kernel.o`", "", "| Object | Repo Size | Stock Size | Delta | Symlink to `.o_binary` |", "|---|---|---|---|---|"])
    for label in ("nv_kernel_o", "nv_modeset_kernel_o"):
        obj = core_objects[label]
        r_sz = obj["repo_object"].get("resolved_size_bytes")
        s_sz = obj["stock_object"].get("size_bytes")
        d = obj["delta_bytes"]
        lines.append(
            f"| `{label}` | {fmt_bytes(r_sz) if r_sz is not None else 'missing'} | {fmt_bytes(s_sz) if s_sz is not None else 'missing'} | {d if d is not None else 'n/a'} | {obj['same_as_stock_symlink']} |"
        )

    md_text = "\n".join(lines) + "\n"
    if args.md_out:
        Path(args.md_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md_out).write_text(md_text)
    print(md_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
