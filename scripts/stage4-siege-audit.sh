#!/usr/bin/env bash
# Stage 4 Siege Auditor & Kernel Verifier for forge-nv-blood.
# Read-only, reproducible, fail-closed static & hygiene audit.
# NEVER loads/unloads modules, runs games, runs forge-sunshine, runs rtcwake, or commits.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
JSON_OUT="/tmp/stage4-audit.json"
MD_OUT=""
SKIP_GIT_LOG=0
RUN_PROFILE=1

usage() {
    cat <<'USAGE'
usage: stage4-siege-audit.sh [options]
  --repo DIR        Repository root (default: parent of scripts/)
  --json PATH       Write structured JSON report (default: /tmp/stage4-audit.json)
  --md PATH         Write concise Markdown summary to PATH
  --skip-git-log    Skip git log --all -p secret scan (not recommended for release)
  --no-profile      Skip blood --self-profile compiler summary
  -h, --help        Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --repo) REPO_DIR="$2"; shift 2 ;;
        --json) JSON_OUT="$2"; shift 2 ;;
        --md) MD_OUT="$2"; shift 2 ;;
        --skip-git-log) SKIP_GIT_LOG=1; shift ;;
        --no-profile) RUN_PROFILE=0; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

# Locate Blood toolchain (prefer BLOOD_BIN override, then v0.0.28)
if [[ -n "${BLOOD_BIN:-}" && -x "${BLOOD_BIN}" ]]; then
    BLOOD_BIN="${BLOOD_BIN}"
elif [[ -x "$HOME/.blood/toolchains/v0.0.28/blood" ]]; then
    BLOOD_BIN="$HOME/.blood/toolchains/v0.0.28/blood"
elif command -v blood >/dev/null 2>&1; then
    BLOOD_BIN="$(command -v blood)"
else
    BLOOD_BIN=""
fi

OBJTOOL_BIN="/usr/src/linux-headers-$(uname -r)/tools/objtool/objtool"
if [[ ! -x "$OBJTOOL_BIN" ]]; then
    OBJTOOL_BIN="$(command -v objtool 2>/dev/null || true)"
fi

WORKDIR="$(mktemp -d /tmp/stage4-audit-work.XXXXXX)"
trap 'rm -rf "$WORKDIR"' EXIT

# Run the entire structured audit through Python 3 stdlib so JSON escaping,
# regex scanning (without leaking raw secrets), and fail-closed accounting are exact.
python3 - "$REPO_DIR" "$BLOOD_BIN" "$OBJTOOL_BIN" "$JSON_OUT" "$MD_OUT" "$SKIP_GIT_LOG" "$RUN_PROFILE" "$WORKDIR" <<'PYEOF'
import datetime as dt
import gzip
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

(
    repo_str,
    blood_bin,
    objtool_bin,
    json_out,
    md_out,
    skip_git_log_s,
    run_profile_s,
    workdir_str,
) = sys.argv[1:9]

repo = Path(repo_str).resolve()
workdir = Path(workdir_str)
skip_git_log = skip_git_log_s == "1"
run_profile = run_profile_s == "1"

EXPECTED_BLOOD_VERSION = "0.0.28"
PACKAGES = [
    "kernel/core",
    "kernel/nv-core",
    "kernel/nv-stubs",
    "kernel/drm-core",
    "kernel/gsp-rpc",
    "kernel/vram-fifo",
    "kernel/modeset-core",
    "kernel/probe-cli",
    "kernel/drm-cli",
    "tools/blood-kbuild",
    "userspace/vk-forge-present",
    "userspace/forge-nvenc",
    "userspace/forge-stream",
]

# Patterns that must never appear in a public repo.
SECRET_PATTERNS = [
    ("tailscale_tailnet", re.compile(r"tail0d10f5", re.IGNORECASE)),
    ("tailscale_ip_100_125", re.compile(r"\b100\.125\.\d{1,3}\.\d{1,3}\b")),
    ("private_key_header", re.compile(r"BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY")),
    ("github_oauth_token", re.compile(r"\bgho_[A-Za-z0-9_]{16,}")),
    ("github_pat_token", re.compile(r"\bghp_[A-Za-z0-9_]{16,}")),
    ("api_sk_token", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("hardcoded_users_nullstate", re.compile(r"/Users/nullstate")),
]

# Avoid self-flagging this audit script's own literal regex definitions.
SELF_SKIP_FILES = {"scripts/stage4-siege-audit.sh"}


def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: int = 120) -> dict[str, Any]:
    t0 = dt.datetime.now(dt.timezone.utc)
    try:
        cp = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        elapsed_ms = int((dt.datetime.now(dt.timezone.utc) - t0).total_seconds() * 1000)
        return {
            "rc": cp.returncode,
            "stdout": cp.stdout,
            "stderr": cp.stderr,
            "elapsed_ms": elapsed_ms,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        elapsed_ms = int((dt.datetime.now(dt.timezone.utc) - t0).total_seconds() * 1000)
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "rc": -1,
            "stdout": out,
            "stderr": err,
            "elapsed_ms": elapsed_ms,
            "timed_out": True,
        }
    except FileNotFoundError as exc:
        return {"rc": 127, "stdout": "", "stderr": str(exc), "elapsed_ms": 0, "timed_out": False}


def tail_lines(text: str, n: int = 12) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


def record_gate(gates: list[dict[str, Any]], name: str, status: str, detail: str) -> None:
    gates.append({"name": name, "status": status, "detail": detail})


gates: list[dict[str, Any]] = []
report: dict[str, Any] = {
    "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    "host": platform.node(),
    "kernel_release": platform.release(),
    "repo": str(repo),
    "gates": gates,
}

# 1. Blood toolchain check
toolchain: dict[str, Any] = {"path": blood_bin or None, "version": None, "ok": False}
if blood_bin:
    res = run_cmd([blood_bin, "--version"], timeout=15)
    ver_line = (res["stdout"] or res["stderr"]).strip().splitlines()
    toolchain["version"] = ver_line[0] if ver_line else ""
    toolchain["ok"] = res["rc"] == 0 and EXPECTED_BLOOD_VERSION in toolchain["version"]
report["toolchain"] = toolchain
record_gate(
    gates,
    "blood_toolchain",
    "PASS" if toolchain["ok"] else "FAIL",
    f"expected {EXPECTED_BLOOD_VERSION}, got: {toolchain['version'] or 'MISSING'}",
)

# 2. All Blood packages
pkg_results: list[dict[str, Any]] = []
pkg_pass = 0
pkg_fail = 0
pkg_missing = 0
for rel in PACKAGES:
    pdir = repo / rel
    entry: dict[str, Any] = {"package": rel, "exists": pdir.is_dir()}
    if not pdir.is_dir() or not (pdir / "package.blood").is_file():
        entry["status"] = "MISSING"
        pkg_missing += 1
        pkg_results.append(entry)
        continue

    if not blood_bin:
        entry["status"] = "FAIL"
        entry["error"] = "blood binary not found"
        pkg_fail += 1
        pkg_results.append(entry)
        continue

    chk_cmd = [blood_bin, "check", "--offline"]
    if run_profile:
        chk_cmd.append("--self-profile")
    chk = run_cmd(chk_cmd, cwd=pdir, timeout=180)
    lint = run_cmd([blood_bin, "lint"], cwd=pdir, timeout=180)
    tst = run_cmd([blood_bin, "test", "--offline"], cwd=pdir, timeout=240)

    def parse_profile(stderr: str, stdout: str) -> str:
        blob = stdout + "\n" + stderr
        interesting = [
            ln.strip()
            for ln in blob.splitlines()
            if any(k in ln.lower() for k in ("self-profile", "total", "ms", "typecheck", "codegen", "parse", "wall"))
        ]
        return "; ".join(interesting[:4]) if interesting else "ok (no profile lines)"

    lint_blob = (lint["stdout"] + "\n" + lint["stderr"]).strip()
    test_blob = (tst["stdout"] + "\n" + tst["stderr"]).strip()
    has_no_tests = "no test" in test_blob.lower() or "0 passed" in test_blob.lower()

    entry["check"] = {"rc": chk["rc"], "elapsed_ms": chk["elapsed_ms"], "tail": tail_lines(chk["stdout"] + "\n" + chk["stderr"], 6)}
    entry["lint"] = {"rc": lint["rc"], "elapsed_ms": lint["elapsed_ms"], "tail": tail_lines(lint_blob, 10)}
    entry["test"] = {"rc": tst["rc"], "elapsed_ms": tst["elapsed_ms"], "tail": tail_lines(test_blob, 10), "zero_tests": has_no_tests}
    entry["profile_summary"] = parse_profile(chk["stderr"], chk["stdout"]) if run_profile else "skipped (--no-profile)"

    if chk["rc"] == 0 and lint["rc"] == 0 and tst["rc"] == 0:
        entry["status"] = "PASS"
        pkg_pass += 1
    else:
        entry["status"] = "FAIL"
        pkg_fail += 1
    pkg_results.append(entry)

report["blood_packages"] = {
    "summary": {"total": len(PACKAGES), "pass": pkg_pass, "fail": pkg_fail, "missing": pkg_missing},
    "packages": pkg_results,
}
record_gate(
    gates,
    "blood_packages",
    "PASS" if (pkg_fail == 0 and pkg_missing == 0) else "FAIL",
    f"{pkg_pass}/{len(PACKAGES)} PASS, {pkg_fail} FAIL, {pkg_missing} MISSING",
)

# 3. Zero .o_binary build references in kernel/ Makefiles/Kbuilds & zero tracked NVIDIA C/bin files
obinary_hits: list[dict[str, Any]] = []
for mf in sorted((repo / "kernel").rglob("*")):
    if not mf.is_file():
        continue
    if mf.name not in ("Makefile", "Kbuild") and mf.suffix != ".mk":
        continue
    rel = str(mf.relative_to(repo))
    for i, line in enumerate(mf.read_text(errors="replace").splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        code_part = line.split("#", 1)[0]
        if ".o_binary" in code_part:
            obinary_hits.append({"file": rel, "line": i, "text": code_part.strip()[:160]})

ls_files_res = run_cmd(["git", "ls-files"], cwd=repo, timeout=30)
tracked_files = [ln for ln in ls_files_res["stdout"].splitlines() if ln.strip()]

tracked_binaries_or_rm_core: list[dict[str, str]] = []
tracked_linux_glue_c: list[dict[str, str]] = []
glue_license_counts: dict[str, int] = {}
for rel in tracked_files:
    if not rel.startswith("kernel/"):
        continue
    base = Path(rel).name
    if rel.endswith((".o_binary", ".o_shipped", ".ko", ".bin", ".o")):
        tracked_binaries_or_rm_core.append({"file": rel, "reason": "tracked_binary"})
    elif rel.endswith(".c") and not base.startswith("forge_nv_"):
        head = (repo / rel).read_text(errors="replace")[:1500]
        if "SPDX-License-Identifier: MIT" in head:
            lic = "SPDX-MIT"
        elif "SPDX-License-Identifier: GPL-2.0" in head:
            lic = "SPDX-GPL-2.0"
        elif "Permission is hereby granted" in head or "Dual MIT/GPL" in head:
            lic = "MIT_or_Dual_MIT_GPL"
        else:
            tracked_binaries_or_rm_core.append({"file": rel, "reason": "non_mit_gpl_c"})
            continue
        glue_license_counts[lic] = glue_license_counts.get(lic, 0) + 1
        tracked_linux_glue_c.append({"file": rel, "license": lic})

report["kernel_provenance"] = {
    "obinary_makefile_refs": obinary_hits,
    "tracked_binaries_or_rm_core": tracked_binaries_or_rm_core,
    "tracked_linux_glue_c": tracked_linux_glue_c,
    "tracked_linux_glue_c_licenses": glue_license_counts,
}
record_gate(
    gates,
    "no_obinary_refs",
    "PASS" if not obinary_hits else "FAIL",
    f"{len(obinary_hits)} uncommented .o_binary refs in kernel/ Makefiles/Kbuilds",
)
record_gate(
    gates,
    "no_tracked_binaries_or_rm_core",
    "PASS" if not tracked_binaries_or_rm_core else "FAIL",
    f"{len(tracked_binaries_or_rm_core)} tracked binaries or non-MIT/GPL C files under kernel/",
)
lic_summary = ", ".join(f"{k}={v}" for k, v in sorted(glue_license_counts.items()))
record_gate(
    gates,
    "tracked_linux_glue_c",
    "INFO",
    f"{len(tracked_linux_glue_c)} tracked MIT/Dual-MIT-GPL/Forge-bridge C files ({lic_summary})",
)

# 4. Zero guess: tags in kernel/gsp-rpc/*.blood and kernel/vram-fifo/*.blood
guess_re = re.compile(r"\bguess:", re.IGNORECASE)
guess_hits: list[dict[str, Any]] = []
for sub in ("kernel/gsp-rpc", "kernel/vram-fifo"):
    sdir = repo / sub
    if not sdir.is_dir():
        continue
    for bf in sorted(sdir.glob("*.blood")):
        rel = str(bf.relative_to(repo))
        for i, line in enumerate(bf.read_text(errors="replace").splitlines(), 1):
            if guess_re.search(line):
                guess_hits.append({"file": rel, "line": i, "text": line.strip()[:160]})
report["guess_tags"] = guess_hits
record_gate(
    gates,
    "no_guess_tags_gsp_vram",
    "PASS" if not guess_hits else "FAIL",
    f"{len(guess_hits)} guess: tags in kernel/gsp-rpc/*.blood & kernel/vram-fifo/*.blood",
)

# 5. ELF / objdump / readelf / objtool static audit on every .o_shipped and .ko under kernel/
# .o_shipped Blood objects: strictly fail-closed on ALL checks (incl. any negative %rsp, thunks, objtool).
# Linked .ko modules: distinguish GCC kernel smp_mb() (`lock addl $0x0,-0x4(%rsp)`) from real red-zone,
# and report kernel retpoline `__x86_indirect_thunk_*` separately (still strict on `forge_nv_*.ko`).
fp_simd_re = re.compile(
    r"(%xmm\d+|%ymm\d+|%zmm\d+|%mm[0-7]\b|%st\(|\b(?:movss|movsd|movaps|movups|movdqa|movdqu|pxor|xorps|xorpd|vzero\w*|cvtsi\w*|fild\w*|fstp\w*|fld\w*)\b)"
)
red_zone_re = re.compile(r"-0x[0-9a-fA-F]+\(%rsp\)|-[0-9]+\(%rsp\)")
smp_mb_re = re.compile(r"\block\s+addl\s+\$0x0,-0x4\(%rsp\)")
tls_reloc_re = re.compile(
    r"(R_X86_64_TLS|R_X86_64_TPOFF|R_X86_64_DTPOFF|R_X86_64_GOTTPOFF|R_X86_64_TLSGD|R_X86_64_TLSLD|__tls_get_addr)"
)
ind_thunk_re = re.compile(r"__x86_indirect_thunk_\w+")

kmod_artifacts = sorted(
    [p for p in (repo / "kernel").rglob("*") if p.is_file() and (p.name.endswith(".o_shipped") or p.name.endswith(".ko"))]
)
elf_results: list[dict[str, Any]] = []
elf_failures = 0
for art in kmod_artifacts:
    rel = str(art.relative_to(repo))
    is_ko = art.name.endswith(".ko")
    is_ogkm_c = art.name in ("nv-kernel.o_shipped", "nv-modeset-kernel.o_shipped")
    kind = "ko_linked" if is_ko else ("o_shipped_ogkm_c" if is_ogkm_c else "o_shipped_blood")
    is_strict_blood = art.name.startswith("forge_nv_") if is_ko else (not is_ogkm_c)
    objdump_r = run_cmd(["objdump", "-d", str(art)], timeout=120)
    fp_cnt = 0
    raw_rz_cnt = 0
    smp_mb_cnt = 0
    real_rz_cnt = 0
    fp_hits: list[str] = []
    real_rz_hits: list[str] = []
    smp_mb_hits: list[str] = []
    for ln in objdump_r["stdout"].splitlines():
        if "\t" not in ln:
            continue
        if fp_simd_re.search(ln):
            fp_cnt += 1
            if len(fp_hits) < 5:
                fp_hits.append(ln.strip()[:140])
        if red_zone_re.search(ln):
            raw_rz_cnt += 1
            if (is_ko or is_ogkm_c) and smp_mb_re.search(ln):
                smp_mb_cnt += 1
                if len(smp_mb_hits) < 5:
                    smp_mb_hits.append(ln.strip()[:140])
            else:
                real_rz_cnt += 1
                if len(real_rz_hits) < 5:
                    real_rz_hits.append(ln.strip()[:140])

    reloc_r = run_cmd(["readelf", "-rW", str(art)], timeout=60)
    tls_hits = [ln.strip()[:140] for ln in reloc_r["stdout"].splitlines() if tls_reloc_re.search(ln)]
    r42_hits = [ln.strip()[:140] for ln in reloc_r["stdout"].splitlines() if "R_X86_64_REX_GOTPCRELX" in ln or "GOTPCREL" in ln]

    sym_r = run_cmd(["readelf", "-sW", str(art)], timeout=60)
    thunk_hits = sorted(set(ind_thunk_re.findall(sym_r["stdout"] + "\n" + objdump_r["stdout"])))

    # Run objtool on a temp copy so original artifact is NEVER modified.
    objtool_status = "UNAVAILABLE"
    objtool_tail = ""
    if objtool_bin and Path(objtool_bin).is_file():
        tmp_obj = workdir / f"ot_{art.name.replace('.o_shipped', '.o')}"
        shutil.copy2(art, tmp_obj)
        if is_ko:
            ot_args = [objtool_bin, "--dump=orc", str(tmp_obj)]
        elif is_ogkm_c:
            ot_args = [objtool_bin, "--stackval", "--retpoline", "--noabs", "--link", str(tmp_obj)]
        else:
            ot_args = [objtool_bin, "--stackval", "--retpoline", "--noabs", str(tmp_obj)]
        ot_r = run_cmd(ot_args, timeout=60)
        objtool_status = "PASS" if ot_r["rc"] == 0 else f"FAIL_RC_{ot_r['rc']}"
        objtool_tail = tail_lines(ot_r["stderr"] + "\n" + ot_r["stdout"], 4)
        tmp_obj.unlink(missing_ok=True)

    objtool_ok = objtool_status == "PASS"
    thunk_ok = (len(thunk_hits) == 0) if is_strict_blood else True
    rz_ok = (raw_rz_cnt == 0) if is_strict_blood else (real_rz_cnt == 0)
    is_ok = (
        fp_cnt == 0
        and rz_ok
        and len(tls_hits) == 0
        and len(r42_hits) == 0
        and thunk_ok
        and objtool_ok
    )
    if not is_ok:
        elf_failures += 1

    elf_results.append({
        "file": rel,
        "kind": kind,
        "strict_profile": is_strict_blood,
        "size_bytes": art.stat().st_size,
        "fp_simd_count": fp_cnt,
        "red_zone_raw_count": raw_rz_cnt,
        "red_zone_real_count": real_rz_cnt,
        "smp_mb_barrier_count": smp_mb_cnt,
        "tls_reloc_count": len(tls_hits),
        "reloc_gotpcrel_count": len(r42_hits),
        "indirect_thunk_syms": thunk_hits,
        "retpoline_thunk_note": ("strict_zero_required" if is_strict_blood else "kernel_retpoline_info"),
        "objtool_status": objtool_status,
        "objtool_tail": objtool_tail,
        "fp_samples": fp_hits,
        "red_zone_samples": real_rz_hits,
        "smp_mb_samples": smp_mb_hits,
        "tls_samples": tls_hits[:5],
        "reloc_samples": r42_hits[:5],
        "status": "PASS" if is_ok else "FAIL",
    })

report["elf_audit"] = {
    "artifact_count": len(kmod_artifacts),
    "fail_count": elf_failures,
    "objtool_bin": objtool_bin or None,
    "artifacts": elf_results,
}
record_gate(
    gates,
    "elf_static_audit",
    "PASS" if (len(kmod_artifacts) > 0 and elf_failures == 0) else "FAIL",
    f"{len(kmod_artifacts)} artifacts checked, {elf_failures} FAIL",
)

# 6. ldd audit on every userspace .so and executable binary
allowed_libs = {"libc.so.6", "linux-vdso.so.1"}
userspace_bins: list[Path] = []
for udir in sorted((repo / "userspace").glob("*")):
    if not udir.is_dir():
        continue
    for sub in ("build", "bin"):
        sdir = udir / sub
        if not sdir.is_dir():
            continue
        for f in sorted(sdir.iterdir()):
            if not f.is_file():
                continue
            if f.name.endswith(".so") or ".so." in f.name or os.access(f, os.X_OK):
                if f.suffix in (".json", ".md", ".txt", ".sh", ".py"):
                    continue
                userspace_bins.append(f)

ldd_results: list[dict[str, Any]] = []
ldd_failures = 0
for ub in userspace_bins:
    rel = str(ub.relative_to(repo))
    ldd_r = run_cmd(["ldd", str(ub)], timeout=20)
    libs: list[str] = []
    disallowed: list[str] = []
    for ln in ldd_r["stdout"].splitlines():
        s = ln.strip()
        if not s:
            continue
        if "=>" in s:
            name = s.split("=>", 1)[0].strip()
            libs.append(name)
            if name not in allowed_libs and not name.startswith("ld-linux"):
                disallowed.append(name)
        elif s.startswith("/lib") and "ld-linux" in s:
            libs.append(s.split()[0])
    ok = ldd_r["rc"] == 0 and len(disallowed) == 0
    if not ok:
        ldd_failures += 1
    ldd_results.append({
        "file": rel,
        "libs": libs,
        "disallowed": disallowed,
        "status": "PASS" if ok else "FAIL",
    })

report["userspace_ldd"] = {
    "binary_count": len(userspace_bins),
    "fail_count": ldd_failures,
    "binaries": ldd_results,
}
record_gate(
    gates,
    "userspace_ldd_audit",
    "PASS" if ldd_failures == 0 else "FAIL",
    f"{len(userspace_bins)} binaries/SOs checked, {ldd_failures} FAIL (libc.so.6 only)",
)

# 7. Public-repo security & hygiene scan (tracked files + git log --all -p)
tracked_secret_hits: list[dict[str, Any]] = []
for rel in tracked_files:
    if rel in SELF_SKIP_FILES:
        continue
    fpath = repo / rel
    if not fpath.is_file():
        continue
    try:
        raw = fpath.read_bytes()
    except OSError:
        continue
    if b"\x00" in raw[:4096]:
        continue
    text = raw.decode("utf-8", "replace")
    for i, line in enumerate(text.splitlines(), 1):
        for pname, preg in SECRET_PATTERNS:
            if preg.search(line):
                tracked_secret_hits.append({"file": rel, "line": i, "pattern": pname})

git_log_hits: list[dict[str, Any]] = []
git_log_scanned = not skip_git_log
if git_log_scanned:
    proc = subprocess.Popen(
        ["git", "log", "--all", "-p", "--no-color", "--format=COMMIT:%H"],
        cwd=str(repo),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        errors="replace",
    )
    cur_commit = "unknown"
    cur_file = "unknown"
    seen_commit_pat: set[tuple[str, str, str]] = set()
    assert proc.stdout is not None
    for line in proc.stdout:
        if line.startswith("COMMIT:"):
            cur_commit = line[7:].strip()[:12]
            continue
        if line.startswith("+++ b/"):
            cur_file = line[6:].strip()
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        if cur_file in SELF_SKIP_FILES:
            continue
        for pname, preg in SECRET_PATTERNS:
            if preg.search(line):
                key = (cur_commit, cur_file, pname)
                if key not in seen_commit_pat:
                    seen_commit_pat.add(key)
                    git_log_hits.append({"commit": cur_commit, "file": cur_file, "pattern": pname})
    proc.wait()

# Em dashes in docs/*.md and README.md
em_dash_hits: list[dict[str, Any]] = []
doc_candidates: list[Path] = []
if (repo / "README.md").is_file():
    doc_candidates.append(repo / "README.md")
if (repo / "docs").is_dir():
    doc_candidates.extend(sorted((repo / "docs").glob("*.md")))
for df in doc_candidates:
    rel = str(df.relative_to(repo))
    for i, line in enumerate(df.read_text(errors="replace").splitlines(), 1):
        cnt = line.count("\u2014")
        if cnt > 0:
            em_dash_hits.append({"file": rel, "line": i, "count": cnt})

report["security_hygiene"] = {
    "tracked_file_count": len(tracked_files),
    "tracked_hits": tracked_secret_hits,
    "git_log_scanned": git_log_scanned,
    "git_log_hits": git_log_hits,
    "em_dash_hits": em_dash_hits,
}
record_gate(
    gates,
    "security_tracked_files",
    "PASS" if not tracked_secret_hits else "FAIL",
    f"{len(tracked_secret_hits)} pattern hits across {len(tracked_files)} tracked files",
)
record_gate(
    gates,
    "security_git_history",
    ("SKIP" if not git_log_scanned else ("PASS" if not git_log_hits else "FAIL")),
    ("skipped" if not git_log_scanned else f"{len(git_log_hits)} unique (commit,file,pattern) hits in git log --all -p"),
)
record_gate(
    gates,
    "hygiene_em_dashes_docs",
    "PASS" if not em_dash_hits else "WARN",
    f"{sum(h['count'] for h in em_dash_hits)} em dashes across {len(doc_candidates)} docs/README files",
)

# 8. Kernel config honesty check
kcfg_keys = [
    "CONFIG_KASAN",
    "CONFIG_LOCKDEP",
    "CONFIG_LOCKDEP_SUPPORT",
    "CONFIG_PROVE_LOCKING",
    "CONFIG_DEBUG_ATOMIC_SLEEP",
    "CONFIG_BPF",
    "CONFIG_FTRACE",
]
kcfg_path = Path(f"/boot/config-{platform.release()}")
kcfg_text = ""
kcfg_source = None
if kcfg_path.is_file():
    kcfg_text = kcfg_path.read_text(errors="replace")
    kcfg_source = str(kcfg_path)
elif Path("/proc/config.gz").is_file():
    with gzip.open("/proc/config.gz", "rt", errors="replace") as gz:
        kcfg_text = gz.read()
    kcfg_source = "/proc/config.gz"

kcfg_vals: dict[str, str] = {}
for k in kcfg_keys:
    m_set = re.search(rf"^{k}=(.*)$", kcfg_text, re.MULTILINE)
    m_off = re.search(rf"^# {k} is not set$", kcfg_text, re.MULTILINE)
    if m_set:
        kcfg_vals[k] = m_set.group(1)
    elif m_off:
        kcfg_vals[k] = "n"
    else:
        kcfg_vals[k] = "absent"

report["kernel_config"] = {"source": kcfg_source, "flags": kcfg_vals}
record_gate(
    gates,
    "kernel_config_honesty",
    "INFO",
    ", ".join(f"{k}={v}" for k, v in kcfg_vals.items()),
)

# 9. Safe suspend/resume capability probe (read-only)
def read_sys(path: str) -> str:
    p = Path(path)
    return p.read_text(errors="replace").strip() if p.is_file() else "missing"

rtcwake_r = run_cmd(["which", "rtcwake"], timeout=5)
sleep_tgt_r = run_cmd(["systemctl", "is-enabled", "sleep.target"], timeout=5)
sleep_status_r = run_cmd(["systemctl", "status", "sleep.target", "--no-pager"], timeout=5)

suspend_info = {
    "sys_power_state": read_sys("/sys/power/state"),
    "sys_power_mem_sleep": read_sys("/sys/power/mem_sleep"),
    "rtcwake_path": rtcwake_r["stdout"].strip() if rtcwake_r["rc"] == 0 else None,
    "sleep_target_enabled": (sleep_tgt_r["stdout"] or sleep_tgt_r["stderr"]).strip(),
    "sleep_target_status_head": "\n".join(sleep_status_r["stdout"].splitlines()[:4]),
}
report["suspend_capability"] = suspend_info
record_gate(
    gates,
    "suspend_capability_probe",
    "INFO",
    f"state='{suspend_info['sys_power_state']}' mem_sleep='{suspend_info['sys_power_mem_sleep']}' sleep.target={suspend_info['sleep_target_enabled']}",
)

# Overall verdict (fail-closed on any FAIL gate)
hard_fails = [g for g in gates if g["status"] == "FAIL"]
report["overall"] = "PASS" if not hard_fails else "FAIL"
report["fail_gate_count"] = len(hard_fails)

# Write JSON
Path(json_out).parent.mkdir(parents=True, exist_ok=True)
Path(json_out).write_text(json.dumps(report, indent=2) + "\n")

# Build concise Markdown summary
md_lines = [
    f"# Stage 4 Siege Audit ({report['overall']})",
    "",
    f"- Timestamp: `{report['timestamp_utc']}`",
    f"- Host / Kernel: `{report['host']}` / `{report['kernel_release']}`",
    f"- Repo: `{report['repo']}`",
    f"- Blood: `{toolchain['version'] or 'MISSING'}`",
    f"- JSON: `{json_out}`",
    "",
    "| Gate | Status | Detail |",
    "|---|---|---|",
]
for g in gates:
    md_lines.append(f"| `{g['name']}` | **{g['status']}** | {g['detail'].replace('|', '/')} |")

md_lines.extend(["", "## Blood Packages", "", "| Package | Status | check | lint | test | profile |", "|---|---|---|---|---|---|"])
for p in pkg_results:
    if p["status"] == "MISSING":
        md_lines.append(f"| `{p['package']}` | MISSING | - | - | - | - |")
    elif "error" in p:
        md_lines.append(f"| `{p['package']}` | FAIL | {p['error']} | - | - | - |")
    else:
        md_lines.append(
            f"| `{p['package']}` | {p['status']} | rc={p['check']['rc']} | rc={p['lint']['rc']} | rc={p['test']['rc']} | {p['profile_summary'].replace('|', '/')[:80]} |"
        )

md_lines.extend(["", "## ELF / objtool Static Audit", "", "| Artifact | Kind | Status | FP/SIMD | Red-zone (real/smp_mb) | TLS | GOTPCREL | ind_thunk | objtool |", "|---|---|---|---|---|---|---|---|---|"])
for e in elf_results:
    rz_cell = f"{e['red_zone_real_count']}/{e['smp_mb_barrier_count']}"
    thunk_cell = f"{len(e['indirect_thunk_syms'])}" if e["strict_profile"] else f"{len(e['indirect_thunk_syms'])} (info)"
    md_lines.append(
        f"| `{e['file']}` | {e['kind']} | {e['status']} | {e['fp_simd_count']} | {rz_cell} | {e['tls_reloc_count']} | {e['reloc_gotpcrel_count']} | {thunk_cell} | {e['objtool_status']} |"
    )

md_lines.extend(["", "## Userspace ldd Audit", "", "| Binary | Status | Disallowed | Libs |", "|---|---|---|---|"])
for u in ldd_results:
    md_lines.append(f"| `{u['file']}` | {u['status']} | {', '.join(u['disallowed']) or 'none'} | {', '.join(u['libs'])} |")

md_text = "\n".join(md_lines) + "\n"
if md_out:
    Path(md_out).parent.mkdir(parents=True, exist_ok=True)
    Path(md_out).write_text(md_text)

print(md_text)
sys.exit(0 if report["overall"] == "PASS" else 1)
PYEOF
