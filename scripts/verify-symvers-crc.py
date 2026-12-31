#!/usr/bin/env python3
"""Verify kernel/nv and kernel/modeset Module.symvers CRCs against stock.

Stdlib Python 3 only. Never invokes modprobe/insmod/rmmod; parses ELF sections
(__versions and __kcrctab/__kcrctab_gpl) directly in memory from .ko / .ko.zst.
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

EXPECTED_RM_OPS_CRC = 0x076341E1
EXPECTED_COUNTS = {
    "nvUvmInterface": 79,
    "nvidia_p2p_": 14,
    "nvKmsKapi": 8,
}


def load_symvers(path: str) -> Dict[str, int]:
    syms: Dict[str, int] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2:
                syms[parts[1]] = int(parts[0], 16)
    return syms


def read_elf_bytes(path: str) -> bytes:
    if path.endswith(".zst"):
        return subprocess.check_output(["zstd", "-dc", path])
    with open(path, "rb") as f:
        return f.read()


def parse_elf_sections(raw: bytes) -> Tuple[List[Tuple], Dict[str, Tuple]]:
    if raw[:4] != b"\x7fELF" or raw[4] != 2 or raw[5] != 1:
        raise ValueError("expected little-endian ELF64 object")
    e_shoff = struct.unpack_from("<Q", raw, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", raw, 58)
    secs = [
        struct.unpack_from("<IIQQQQIIQQ", raw, e_shoff + i * e_shentsize)
        for i in range(e_shnum)
    ]
    shstr_off = secs[e_shstrndx][4]
    by_name: Dict[str, Tuple] = {}
    for s in secs:
        p = shstr_off + s[0]
        q = raw.index(b"\x00", p)
        by_name[raw[p:q].decode("ascii", "replace")] = s
    return secs, by_name


def parse_modversions_from_ko(path: str) -> Dict[str, int]:
    raw = read_elf_bytes(path)
    _, by_name = parse_elf_sections(raw)
    versions: Dict[str, int] = {}
    if "__versions" in by_name:
        sec = by_name["__versions"]
        off, size = sec[4], sec[5]
        for pos in range(off, off + size, 64):
            crc = struct.unpack_from("<Q", raw, pos)[0] & 0xFFFFFFFF
            name = raw[pos + 8 : pos + 64].split(b"\x00", 1)[0].decode("ascii", "replace")
            if name:
                versions[name] = crc
    return versions


def parse_exported_crcs_from_ko(path: str) -> Dict[str, int]:
    raw = read_elf_bytes(path)
    secs, by_name = parse_elf_sections(raw)
    if ".symtab" not in by_name or ".strtab" not in by_name:
        return {}
    symtab = by_name[".symtab"]
    strtab = by_name[".strtab"]
    sh_off, sh_sz, ent = symtab[4], symtab[5], symtab[9]
    st_off = strtab[4]
    crcs: Dict[str, int] = {}
    for pos in range(sh_off, sh_off + sh_sz, ent):
        st_name, _, _, st_shndx, st_value, _ = struct.unpack_from("<IBBHQQ", raw, pos)
        end = raw.index(b"\x00", st_off + st_name)
        name = raw[st_off + st_name : end].decode("ascii", "replace")
        if not name.startswith("__crc_"):
            continue
        sym_name = name[6:]
        if 0 < st_shndx < len(secs) and secs[st_shndx][1] != 0:
            # Modern kernels place CRC u32 inside __kcrctab/__kcrctab_gpl at st_value.
            sec_off = secs[st_shndx][4]
            sec_sz = secs[st_shndx][5]
            if st_value + 4 <= sec_sz:
                crcs[sym_name] = struct.unpack_from("<I", raw, sec_off + st_value)[0]
                continue
        crcs[sym_name] = st_value & 0xFFFFFFFF
    return crcs


def check_group(
    label: str,
    prefix: str,
    expected_count: int,
    actual: Dict[str, int],
    reference: Dict[str, int],
    failures: List[str],
) -> None:
    ref_syms = sorted(k for k in reference if k.startswith(prefix))
    act_syms = sorted(k for k in actual if k.startswith(prefix))
    matched = 0
    mismatches = []
    missing = []
    for k in ref_syms:
        if k not in actual:
            missing.append(k)
        elif actual[k] != reference[k]:
            mismatches.append((k, reference[k], actual[k]))
        else:
            matched += 1
    status = "PASS"
    if len(ref_syms) != expected_count or len(act_syms) != expected_count or missing or mismatches:
        status = "FAIL"
        failures.append(
            f"{label}: ref={len(ref_syms)}/{expected_count} actual={len(act_syms)}/{expected_count} "
            f"matched={matched} missing={len(missing)} mismatch={len(mismatches)}"
        )
    print(f"[{status}] {label}: {matched}/{expected_count} exact CRC match (missing={len(missing)}, mismatch={len(mismatches)})")
    for k in missing[:10]:
        print(f"  MISSING:  {k} (expected 0x{reference[k]:08x})")
    for k, exp_c, act_c in mismatches[:10]:
        print(f"  MISMATCH: {k} expected=0x{exp_c:08x} actual=0x{act_c:08x}")


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    kver = os.uname().release
    parser = argparse.ArgumentParser(description="Verify Module.symvers CRCs against stock NVIDIA modules.")
    parser.add_argument("--nv-symvers", default=str(repo_root / "kernel/nv/Module.symvers"))
    parser.add_argument("--modeset-symvers", default=str(repo_root / "kernel/modeset/Module.symvers"))
    parser.add_argument("--stock-nv-symvers", default=str(repo_root / "kernel/modeset/stock_nvidia.symvers"))
    parser.add_argument("--stock-ms-symvers", default=str(repo_root / "kernel/drm/stock_modeset.symvers"))
    parser.add_argument("--stock-dkms-dir", default=f"/lib/modules/{kver}/updates/dkms")
    args = parser.parse_args()

    nv_actual = load_symvers(args.nv_symvers)
    ms_actual = load_symvers(args.modeset_symvers)
    stock_nv_ref = load_symvers(args.stock_nv_symvers)
    stock_ms_ref = load_symvers(args.stock_ms_symvers)

    uvm_ko = os.path.join(args.stock_dkms_dir, "nvidia-uvm.ko.zst")
    nv_ko = os.path.join(args.stock_dkms_dir, "nvidia.ko.zst")
    drm_ko = os.path.join(args.stock_dkms_dir, "nvidia-drm.ko.zst")

    uvm_ref = parse_modversions_from_ko(uvm_ko)
    nv_ko_crcs = parse_exported_crcs_from_ko(nv_ko)
    drm_ref = parse_modversions_from_ko(drm_ko)

    failures: List[str] = []

    # 1. nvidia_get_rm_ops exact CRC
    rm_exp = stock_nv_ref.get("nvidia_get_rm_ops")
    rm_act = nv_actual.get("nvidia_get_rm_ops")
    rm_ko = nv_ko_crcs.get("nvidia_get_rm_ops")
    ok_rm = (rm_exp == EXPECTED_RM_OPS_CRC and rm_act == EXPECTED_RM_OPS_CRC and rm_ko == EXPECTED_RM_OPS_CRC)
    print(
        f"[{'PASS' if ok_rm else 'FAIL'}] nvidia_get_rm_ops: "
        f"expected=0x{EXPECTED_RM_OPS_CRC:08x} stock_symvers={f'0x{rm_exp:08x}' if rm_exp is not None else 'NONE'} "
        f"stock_ko={f'0x{rm_ko:08x}' if rm_ko is not None else 'NONE'} "
        f"actual={f'0x{rm_act:08x}' if rm_act is not None else 'NONE'}"
    )
    if not ok_rm:
        failures.append("nvidia_get_rm_ops CRC mismatch")

    # 2. nvUvmInterface* (79 symbols against nvidia-uvm.ko.zst __versions)
    check_group("nvUvmInterface* (vs nvidia-uvm.ko.zst)", "nvUvmInterface", EXPECTED_COUNTS["nvUvmInterface"], nv_actual, uvm_ref, failures)

    # 3. nvidia_p2p_* (14 symbols against nvidia.ko.zst __kcrctab_gpl)
    check_group("nvidia_p2p_* (vs nvidia.ko.zst)", "nvidia_p2p_", EXPECTED_COUNTS["nvidia_p2p_"], nv_actual, nv_ko_crcs, failures)

    # 4. nvKmsKapi* (8 symbols against stock_modeset.symvers and nvidia-drm.ko.zst __versions)
    check_group("nvKmsKapi* (vs stock_modeset.symvers)", "nvKmsKapi", EXPECTED_COUNTS["nvKmsKapi"], ms_actual, stock_ms_ref, failures)
    check_group("nvKmsKapi* (vs nvidia-drm.ko.zst)", "nvKmsKapi", EXPECTED_COUNTS["nvKmsKapi"], ms_actual, drm_ref, failures)

    if failures:
        print(f"RESULT: FAIL ({len(failures)} group(s) failed)")
        return 1
    print("RESULT: PASS (all CRCs verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
