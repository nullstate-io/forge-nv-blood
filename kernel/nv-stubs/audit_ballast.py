#!/usr/bin/env python3
import os
import re
import subprocess
from pathlib import Path

SRC_DIR = Path("/usr/src/nvidia-620.70.10/nvidia")
NV_KERNEL_O = SRC_DIR / "nv-kernel.o_binary"

# Candidate dead ballast files (34 files total across the 3 categories)
SPDM_FILES = sorted([
    "libspdm_aead.c",
    "libspdm_aead_aes_gcm.c",
    "libspdm_ec.c",
    "libspdm_ecc.c",
    "libspdm_hkdf.c",
    "libspdm_hkdf_sha.c",
    "libspdm_hmac_sha.c",
    "libspdm_internal_crypt_lib.c",
    "libspdm_rand.c",
    "libspdm_rsa.c",
    "libspdm_rsa_ext.c",
    "libspdm_sha.c",
    "libspdm_shash.c",
    "libspdm_x509.c",
])

NVSWITCH_NVLINK_FILES = [
    "nvlink_linux.c",
    "nvlink_caps.c",
    "linux_nvswitch.c",
    "procfs_nvswitch.c",
    "i2c_nvswitch.c",
]

TEGRA_SOC_MISC_FILES = [
    "nv-platform.c",
    "nv-dsi-parse-panel-props.c",
    "nv-bpmp.c",
    "nv-gpio.c",
    "nv-backlight.c",
    "nv-imp.c",
    "nv-platform-pm.c",
    "nv-ipc-soc.c",
    "nv-cray.c",
    "nv-clk.c",
    "nv-tegra-clk.c",
    "nv-os-carveout-memory.c",
    "nv-host1x.c",
    "nv-rsync.c",
    "nv-caps-imex.c",
]

ALL_CANDIDATES = SPDM_FILES + NVSWITCH_NVLINK_FILES + TEGRA_SOC_MISC_FILES

# Also check if DKMS built .o files exist
nm_out = subprocess.check_output(["nm", "-u", str(NV_KERNEL_O)], text=True)
undef_syms = set()
for line in nm_out.splitlines():
    parts = line.strip().split()
    if len(parts) == 2 and parts[0] == "U":
        undef_syms.add(parts[1])

print(f"Total undefined symbols in nv-kernel.o_binary: {len(undef_syms)}")

# For every .c file in SRC_DIR, find likely defined symbols (function defs & non-static globals)
all_c_files = sorted(p.name for p in SRC_DIR.glob("*.c"))
print(f"Total .c files in nvidia/: {len(all_c_files)}")

kept_c_files = [f for f in all_c_files if f not in ALL_CANDIDATES]
print(f"Candidate dead files: {len(ALL_CANDIDATES)}, Kept files: {len(kept_c_files)}")

def find_defs_in_text(text):
    # strip C comments roughly
    text_nc = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text_nc = re.sub(r"//.*", "", text_nc)
    # Match word followed by ( at start of line or after type
    defs = set()
    for sym in undef_syms:
        if sym in text_nc:
            # check if appears as a definition (not just call/extern)
            if re.search(rf"(?<!extern\s)(?<!\w){re.escape(sym)}\s*\([^;]*\)\s*\{{", text_nc):
                defs.add(sym)
            elif re.search(rf"(?m)^(?!\s*extern\b)[^;\n]*\b{re.escape(sym)}\s*(?:=|\[|;)", text_nc):
                defs.add(sym)
    return defs

# Faster: invert using regex matching all undef symbols once per file
sym_pat = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(undef_syms, key=len, reverse=True)) + r")\b")

print("\n=== PER CANDIDATE FILE AUDIT ===")
total_loc = 0
sym_to_dead_file = {}
for fname in ALL_CANDIDATES:
    p = SRC_DIR / fname
    text = p.read_text(errors="replace")
    loc = len(text.splitlines())
    total_loc += loc
    # strip comments
    text_nc = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text_nc = re.sub(r"//.*", "", text_nc)
    hits = set(sym_pat.findall(text_nc))
    defs = set()
    for sym in hits:
        # definition check: signature followed by { (multi-line allowed)
        if re.search(rf"\b{re.escape(sym)}\s*\([^;{{}}]*\)\s*\{{", text_nc):
            defs.add(sym)
        # data/variable definition check (not extern)
        elif re.search(rf"(?m)^(?![ \t]*(?:extern|typedef)\b)[^;()\n]*\b{re.escape(sym)}\s*(?:=|\[)", text_nc):
            defs.add(sym)
    # also record mentions that are just calls/externs? No, focus on defs
    print(f"{fname:32s} {loc:5d} LOC  {len(defs):3d} undef-defs  {sorted(defs)[:6]}")
    for s in defs:
        sym_to_dead_file.setdefault(s, []).append(fname)

print(f"\nTotal candidate LOC (34 files): {total_loc}")
print(f"Total unique nv-kernel.o_binary undef symbols defined in candidate 34 files: {len(sym_to_dead_file)}")

# Check if any of these symbols are referenced in kept_c_files (calls!)
kept_refs = {}
for fname in kept_c_files:
    p = SRC_DIR / fname
    text = p.read_text(errors="replace")
    text_nc = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text_nc = re.sub(r"//.*", "", text_nc)
    hits = set(sym_pat.findall(text_nc))
    for s in hits:
        if s in sym_to_dead_file:
            kept_refs.setdefault(s, []).append(fname)

print(f"\nDead-file symbols also mentioned in KEPT C files: {len(kept_refs)}")
for s in sorted(kept_refs):
    print(f"  {s:45s} def={sym_to_dead_file[s]} ref={kept_refs[s]}")

# Check for any symbols in ALL_CANDIDATES that are called from kept_c_files even if NOT in nv-kernel.o_binary undefs!
print("\n=== CHECKING KEPT C FILES FOR CALLS TO NON-KERNEL-BINARY DEAD SYMS ===")
# First collect all function names defined in candidate files
def_pat = re.compile(r"(?m)^[a-zA-Z_][\w\s\*]*\b([a-zA-Z_]\w*)\s*\([^;{}]*\)\s*\{")
all_dead_defs = {}
for fname in ALL_CANDIDATES:
    p = SRC_DIR / fname
    text = re.sub(r"/\*.*?\*/", "", p.read_text(errors="replace"), flags=re.S)
    text = re.sub(r"//.*", "", text)
    for m in def_pat.finditer(text):
        sym = m.group(1)
        if sym in ("if", "for", "while", "switch", "return", "else", "sizeof"):
            continue
        if sym not in undef_syms:
            # check not static
            prefix = text[max(0, m.start()-40):m.start()+len(m.group(0))-len(sym)-1]
            line_start = text.rfind("\n", 0, m.start()) + 1
            sig_chunk = text[line_start:m.end()]
            if not re.search(r"\bstatic\b", sig_chunk):
                all_dead_defs.setdefault(sym, []).append(fname)

if all_dead_defs:
    dpat = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(all_dead_defs, key=len, reverse=True)) + r")\s*\(")
    kept_extra = {}
    for fname in kept_c_files:
        p = SRC_DIR / fname
        text = re.sub(r"/\*.*?\*/", "", p.read_text(errors="replace"), flags=re.S)
        text = re.sub(r"//.*", "", text)
        for m in dpat.finditer(text):
            s = m.group(1)
            kept_extra.setdefault(s, set()).add(fname)
    print(f"Non-nv-kernel.o_binary dead functions called by kept C files: {len(kept_extra)}")
    for s in sorted(kept_extra):
        print(f"  {s:45s} def={all_dead_defs[s]} ref={sorted(kept_extra[s])}")
