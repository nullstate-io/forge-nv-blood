#!/usr/bin/env python3
import json, re, subprocess
from pathlib import Path

SRC = Path("/usr/src/nvidia-620.70.10/nvidia")
NV_KERNEL_O = SRC / "nv-kernel.o_binary"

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

KEPT_FILES = sorted(p.name for p in SRC.glob("*.c") if p.name not in CANDIDATES)

nm_out = subprocess.check_output(["nm", "-u", str(NV_KERNEL_O)], text=True)
undef_syms = set(
    line.strip().split()[1]
    for line in nm_out.splitlines()
    if len(line.strip().split()) == 2 and line.strip().split()[0] == "U"
)

def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"//.*", "", s)
    return s

# First collect exact list of:
# (a) 142 undef syms defined in CANDIDATES
# (b) 27 non-undef syms defined in CANDIDATES and called in KEPT_FILES
sym_defs = {} # sym -> list of (file, ret_type, params, is_vararg, raw_sig)

def extract_sig(text, sym):
    # Find function definition: return_type sym ( params ) {
    # Handle newlines between return type and sym, and inside params
    pat = re.compile(
        r"((?:[A-Za-z_][\w]*[\s\*]+){1,6})"
        + re.escape(sym)
        + r"\s*\(([^;{}]*?)\)\s*\{",
        re.S
    )
    for m in pat.finditer(text):
        ret_raw = " ".join(m.group(1).split())
        # trim anything before a previous };#
        for sep in ["}", ";", "\n#"]:
            if sep in m.group(1):
                ret_raw = " ".join(m.group(1).rsplit(sep, 1)[-1].split())
        # skip preprocessor directives or static
        if ret_raw.startswith("#"):
            continue
        params_raw = " ".join(m.group(2).split())
        # Remove leading attributes or storage class
        ret_clean = re.sub(r"\b(NV_API_CALL|LIBSPDM_API|__init|__exit|inline|NvlStatus)\b", lambda x: x.group(0), ret_raw)
        if params_raw == "" or params_raw == "void":
            params = []
            vararg = False
        else:
            parts = [p.strip() for p in params_raw.split(",")]
            vararg = any("..." in p for p in parts)
            params = parts
        return (ret_clean.strip(), params, vararg, m.group(0)[:180].replace("\n", " "))
    return None

# Scan all candidate files
sym_pat = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(undef_syms, key=len, reverse=True)) + r")\b")
for f in CANDIDATES:
    txt = strip_comments((SRC / f).read_text(errors="replace"))
    for s in sorted(set(sym_pat.findall(txt))):
        if s in ("nv_printf", "os_acquire_mutex", "os_alloc_mutex", "os_free_mutex", "os_mem_set", "os_release_mutex"):
            continue
        sig = extract_sig(txt, s)
        if sig:
            sym_defs.setdefault(s, []).append((f, "nv-kernel.o_binary", *sig))

# Also add the 27 kept-file-called syms
kept_extra = [
    "nv_caps_imex_channel_count", "nv_caps_imex_channel_get",
    "nv_caps_imex_exit", "nv_caps_imex_init",
    "nv_clk_clear_handles", "nv_clk_get_handles",
    "nv_destroy_rsync_info", "nv_get_rsync_info", "nv_init_rsync_info",
    "nv_pci_tegra_boost_clocks", "nv_pci_tegra_register_devfreq", "nv_pci_tegra_unregister_devfreq",
    "nv_platform_count_devices", "nv_platform_get_screen_info_dt",
    "nv_platform_register_driver", "nv_platform_unregister_driver",
    "nv_put_rsync_info", "nv_register_rsync_driver",
    "nv_soc_free_irqs", "nv_soc_register_irqs",
    "nv_unregister_rsync_driver",
    "nvlink_cap_acquire", "nvlink_core_exit", "nvlink_core_init",
    "nvos_forward_error_to_cray",
    "nvswitch_exit", "nvswitch_init",
]
for s in kept_extra:
    for f in CANDIDATES:
        txt = strip_comments((SRC / f).read_text(errors="replace"))
        if s in txt:
            sig = extract_sig(txt, s)
            if sig:
                sym_defs.setdefault(s, []).append((f, "kept-c-file", *sig))

# Check missing
missing_u = sorted([s for s in undef_syms if s not in sym_defs and s not in ("nv_printf", "os_acquire_mutex", "os_alloc_mutex", "os_free_mutex", "os_mem_set", "os_release_mutex") and not s.startswith("__x86_indirect_thunk_")])
print(f"Matched symbols: {len(sym_defs)}")
print(f"Unmatched (should only be kept-file-defined): check count = {len(missing_u)}")
# verify none of kept_extra missing
missing_k = [s for s in kept_extra if s not in sym_defs]
print(f"Missing kept_extra: {missing_k}")

# Save full JSON
out = {}
for s in sorted(sym_defs):
    entries = sym_defs[s]
    # prefer first
    f, origin, ret, params, vararg, raw = entries[0]
    out[s] = {
        "file": f,
        "all_files": sorted(set(e[0] for e in entries)),
        "origin": origin,
        "ret": ret,
        "nargs": len(params),
        "params": params,
        "vararg": vararg,
    }
Path("/home/ian/work/blood/forge-nv-blood/kernel/nv-stubs/symbols.json").write_text(json.dumps(out, indent=2))

print("\n=== ALL SIGNATURES ===")
for i, s in enumerate(sorted(out), 1):
    d = out[s]
    va = "..." if d["vararg"] else ""
    print(f"{i:3d} [{d[origin][0]}] {d[file]:28s} | {d[ret]:22s} | {s}({d[nargs]}{va})")
