#!/usr/bin/env python3
import re
import subprocess
from pathlib import Path

SRC_DIR = Path("/usr/src/nvidia-620.70.10/nvidia")
NV_KERNEL_O = SRC_DIR / "nv-kernel.o_binary"

CANDIDATES = sorted([
    "libspdm_aead.c", "libspdm_aead_aes_gcm.c", "libspdm_ec.c", "libspdm_ecc.c",
    "libspdm_hkdf.c", "libspdm_hkdf_sha.c", "libspdm_hmac_sha.c",
    "libspdm_internal_crypt_lib.c", "libspdm_rand.c", "libspdm_rsa.c",
    "libspdm_rsa_ext.c", "libspdm_sha.c", "libspdm_shash.c", "libspdm_x509.c",
    "nvlink_linux.c", "nvlink_caps.c", "linux_nvswitch.c", "procfs_nvswitch.c",
    "i2c_nvswitch.c",
    "nv-platform.c", "nv-dsi-parse-panel-props.c", "nv-bpmp.c", "nv-gpio.c",
    "nv-backlight.c", "nv-imp.c", "nv-platform-pm.c", "nv-ipc-soc.c",
    "nv-cray.c", "nv-clk.c", "nv-tegra-clk.c", "nv-os-carveout-memory.c",
    "nv-host1x.c", "nv-rsync.c", "nv-caps-imex.c",
])

nm_out = subprocess.check_output(["nm", "-u", str(NV_KERNEL_O)], text=True)
undef_syms = sorted(set(
    line.strip().split()[1]
    for line in nm_out.splitlines()
    if len(line.strip().split()) == 2 and line.strip().split()[0] == "U"
))

sym_pat = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(undef_syms, key=len, reverse=True)) + r")\b")

all_c_files = sorted(p.name for p in SRC_DIR.glob("*.c"))
sym_hits_dead = {s: [] for s in undef_syms}
sym_hits_kept = {s: [] for s in undef_syms}

for fname in all_c_files:
    text = (SRC_DIR / fname).read_text(errors="replace")
    text_nc = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text_nc = re.sub(r"//.*", "", text_nc)
    hits = set(sym_pat.findall(text_nc))
    for s in hits:
        if fname in CANDIDATES:
            sym_hits_dead[s].append(fname)
        else:
            sym_hits_kept[s].append(fname)

only_dead = []
both = []
only_kept = []
neither = []
for s in undef_syms:
    d, k = sym_hits_dead[s], sym_hits_kept[s]
    if d and not k:
        only_dead.append((s, d))
    elif d and k:
        both.append((s, d, k))
    elif k and not d:
        only_kept.append((s, k))
    else:
        neither.append(s)

print(f"Total undefs: {len(undef_syms)}")
print(f"  only_dead: {len(only_dead)}")
print(f"  both (dead & kept): {len(both)}")
print(f"  only_kept: {len(only_kept)}")
print(f"  neither (external/kernel/macro): {len(neither)}")

print("\n=== BOTH (mentioned in dead AND kept) ===")
for s, d, k in both:
    print(f"  {s:45s} dead={d} kept={k}")

print("\n=== ONLY_DEAD (not found in any kept file) — check for non-defs! ===")
for s, d in only_dead:
    # quick check if defined in d
    is_def = False
    for f in d:
        t = (SRC_DIR / f).read_text(errors="replace")
        t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
        t = re.sub(r"//.*", "", t)
        if re.search(rf"\b{re.escape(s)}\s*\([^;{{}}]*\)\s*\{{", t):
            is_def = True
        elif re.search(rf"(?m)^(?![ \t]*(?:extern|typedef)\b)[^;()\n]*\b{re.escape(s)}\s*(?:=|\[)", t):
            is_def = True
    if not is_def:
        print(f"  NON-DEF? {s:40s} dead={d}")

print("\n=== NEITHER (check if any libspdm/nvswitch/nvlink/tegra!) ===")
for s in neither:
    if any(tok in s.lower() for tok in ("spdm", "nvswitch", "nvlink", "tegra", "bpmp", "imp", "host1x", "carveout", "dsi", "backlight", "cray", "rsync", "imex", "clk")):
        print(f"  {s}")
print(f"\nAll NEITHER ({len(neither)}):")
print("  " + ", ".join(neither))
