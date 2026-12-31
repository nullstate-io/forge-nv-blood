#!/usr/bin/env python3
import json, re, subprocess, sys
from pathlib import Path

BASE = Path("/home/ian/work/blood/forge-nv-blood/kernel/nv-stubs")
OBJ = BASE / "build" / "forge_nv_dead_stubs.o_shipped"
NV_KERNEL_O = Path("/usr/src/nvidia-620.70.10/nvidia/nv-kernel.o_binary")
OBJTOOL = Path("/usr/src/linux-headers-7.0.0-44-generic/tools/objtool/objtool")

syms = json.loads((BASE / "symbols.json").read_text())
expected_kernel = sorted(s for s, d in syms.items() if d["origin"] == "nv-kernel.o_binary")
expected_kept = sorted(s for s, d in syms.items() if d["origin"] == "kept-c-file")
expected_all = set(expected_kernel) | set(expected_kept)

# 1. nm on forge_nv_dead_stubs.o_shipped
nm_out = subprocess.check_output(["nm", str(OBJ)], text=True)
defined_T = set()
undef_U = set()
other_syms = []
for line in nm_out.splitlines():
    parts = line.strip().split()
    if len(parts) == 2 and parts[0] == "U":
        undef_U.add(parts[1])
    elif len(parts) == 3 and parts[1] == "T":
        defined_T.add(parts[2])
    elif parts:
        other_syms.append(line.strip())

# 2. Cross-check against nm -u nv-kernel.o_binary
nv_nm = subprocess.check_output(["nm", "-u", str(NV_KERNEL_O)], text=True)
nv_undef = set(
    line.strip().split()[1]
    for line in nv_nm.splitlines()
    if len(line.strip().split()) == 2 and line.strip().split()[0] == "U"
)

missing_from_obj_kernel = sorted(s for s in expected_kernel if s not in defined_T)
missing_from_obj_kept = sorted(s for s in expected_kept if s not in defined_T)
not_in_nv_undef = sorted(s for s in expected_kernel if s not in nv_undef)

# Ensure none of the 6 core OS symbols or 13 kernel thunks are shadowed
forbidden_shadow = {
    "nv_printf", "os_acquire_mutex", "os_alloc_mutex",
    "os_free_mutex", "os_mem_set", "os_release_mutex",
} | {s for s in nv_undef if s.startswith("__x86_indirect_thunk_")}
shadowed = sorted(forbidden_shadow & defined_T)

# Check unexpected undefs (only __x86_return_thunk allowed)
unexpected_U = sorted(u for u in undef_U if u != "__x86_return_thunk")

# 3. Verify objdump -dr for FP/SIMD, red-zone, TLS, GOTPCREL
dis = subprocess.check_output(["objdump", "-dr", str(OBJ)], text=True)
bad_patterns = {
    "FP/SIMD": r"\b(?:xmm|ymm|zmm|mm[0-7]|st\(|movaps|movups|movdqu|movdqa|pxor|addss|addsd|mulss|mulsd|cvtsi2|fld|fst|fild)\b",
    "red-zone": r"-[0-9a-fx]+\(%rsp\)",
    "TLS": r"%[fg]s:",
    "GOTPCREL": r"GOTPCREL|R_X86_64_GOT",
}
hazards = {}
for label, pat in bad_patterns.items():
    hits = re.findall(pat, dis)
    if hits:
        hazards[label] = hits[:10]

# 4. Run objtool check (matching Linux kernel kbuild flags)
objtool_cmd = [str(OBJTOOL), "--hacks=jump_label", "--hacks=noinstr", "--retpoline", "--rethunk", "--sls", "--stackval", "--dry-run", str(OBJ)]
ot = subprocess.run(objtool_cmd, capture_output=True, text=True)
objtool_warnings = [l for l in (ot.stdout + "\n" + ot.stderr).splitlines() if l.strip()]

print(f"Object: {OBJ} ({OBJ.stat().st_size} bytes)")
print(f"Defined T symbols: {len(defined_T)} (expected dead stubs: {len(expected_all)}, helpers: {len(defined_T - expected_all)})")
print(f"  nv-kernel.o_binary dead syms defined (T): {len(expected_kernel) - len(missing_from_obj_kernel)}/{len(expected_kernel)}")
print(f"  kept-c-file dead syms defined (T):        {len(expected_kept) - len(missing_from_obj_kept)}/{len(expected_kept)}")
print(f"  missing_from_obj_kernel: {missing_from_obj_kernel}")
print(f"  missing_from_obj_kept:   {missing_from_obj_kept}")
print(f"  not_in_nv_undef:         {not_in_nv_undef}")
print(f"  shadowed core/thunk:     {shadowed}")
print(f"  unexpected U symbols:    {unexpected_U} (allowed: __x86_return_thunk)")
print(f"  other non-T/U symbols:   {other_syms}")
print(f"  disasm hazards:          {hazards}")
print(f"  objtool cmd:             {' '.join(objtool_cmd)}")
print(f"  objtool rc={ot.returncode} warnings={len(objtool_warnings)}")
for w in objtool_warnings[:20]:
    print(f"    {w}")

# 5. Spot check actual return instructions for key symbols
print("\n=== SPOT-CHECK RETURN ENCODING ===")
for sym in ["libspdm_check_crypto_backend", "libspdm_x509_compare_date_time", "nv_bpmp_send_mrq",
            "nv_get_current_irq_type", "nvlink_acquire_fabric_mgmt_cap", "nvlink_cap_acquire",
            "nvlink_core_init", "nvswitch_init", "nv_register_rsync_driver", "nv_caps_imex_channel_get",
            "nv_caps_imex_init", "libspdm_rsa_free"]:
    m = re.search(rf"<({sym})>:\n((?:[^\n]*\n){{1,8}})", dis)
    if m:
        body = " | ".join(l.split("\t")[-1].strip() for l in m.group(2).splitlines() if "\t" in l and "nop" not in l)
        print(f"  {sym:36s}: {body}")

ok = (
    not missing_from_obj_kernel
    and not missing_from_obj_kept
    and not not_in_nv_undef
    and not shadowed
    and not unexpected_U
    and not hazards
    and ot.returncode == 0
    and len(objtool_warnings) == 0
)
print(f"\nOVERALL: {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
