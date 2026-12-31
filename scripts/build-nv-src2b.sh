#!/usr/bin/env bash
set -euo pipefail

NV_KERNEL_ONLY=0
if [[ "${1:-}" == "--nv-kernel-only" ]]; then
    NV_KERNEL_ONLY=1
fi

OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"
WORK_DIR="${WORK_DIR:-/tmp/nv-src2b-work}"
REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
STOCK_BIN="/usr/src/nvidia-620.70.10/nvidia/nv-kernel.o_binary"
STOCK_UVM_ZST="/lib/modules/$(uname -r)/updates/dkms/nvidia-uvm.ko.zst"
STAGE2A_KO="$REPO_DIR/kernel/nv/nvidia.ko"
KDIR="${KDIR:-/lib/modules/$(uname -r)/build}"
JOBS="${JOBS:-$(nproc)}"

STUBS_2A="$REPO_DIR/kernel/nv-stubs/build/forge_nv_dead_stubs.o_shipped"
STUBS_2B_DIR="$REPO_DIR/kernel/nv-stubs/stage2b"
STUBS_2B="$STUBS_2B_DIR/build/forge_nv_rm_stubs_2b.o_shipped"
OS_CORE="$REPO_DIR/kernel/nv-core/build/forge_nv_os_core.o_shipped"
GSP_RPC="$REPO_DIR/kernel/gsp-rpc/build/forge_gsp_rpc.o_shipped"
VRAM_FIFO="$REPO_DIR/kernel/vram-fifo/build/forge_vram_fifo.o_shipped"
BLOOD_KBUILD="$REPO_DIR/tools/blood-kbuild/build/blood-kbuild"

if [[ ! -d "$OGKM_DIR/src/nvidia" ]]; then
    echo "ERROR: OGKM source not found at $OGKM_DIR" >&2
    exit 1
fi

mkdir -p "$WORK_DIR"

echo "=== [1/5] Baseline unstripped nv-kernel.o ==="
BASELINE_OBJ="$OGKM_DIR/src/nvidia/_out/Linux_x86_64/nv-kernel.o"
if [[ ! -f "$BASELINE_OBJ" ]]; then
    BASELINE_OBJ="$WORK_DIR/baseline/out/nv-kernel.o"
    mkdir -p "$WORK_DIR/baseline/out"
    make -C "$OGKM_DIR/src/nvidia" -j"$JOBS" \
        TARGET_ARCH=x86_64 \
        OUTPUTDIR="$WORK_DIR/baseline/out" \
        CC=gcc CXX=g++ LD=ld OBJCOPY=objcopy \
        > "$WORK_DIR/baseline.log" 2>&1
fi
STOCK_BYTES="$(stat -c %s "$STOCK_BIN")"
BASE_BYTES="$(stat -c %s "$BASELINE_OBJ")"
echo "stock    : $STOCK_BYTES B ($STOCK_BIN)"
echo "baseline : $BASE_BYTES B ($BASELINE_OBJ)"

echo "=== [2/5] Verify Blood Stage 2B pruned-RM stubs ==="
if [[ ! -f "$STUBS_2B" ]]; then
    mkdir -p "$STUBS_2B_DIR/build"
    "$BLOOD_KBUILD" --target x86_64-unknown-linux-kernel --trap-mode return \
        "$STUBS_2B_DIR" -o "$STUBS_2B" --keep-ir "$STUBS_2B_DIR/build/ir"
fi
echo "stubs_2b : $(stat -c %s "$STUBS_2B") B ($STUBS_2B)"

echo "=== [3/5] Prepare pruned GB202 ephemeral source tree ==="
PRUNE_TREE="$WORK_DIR/ogkm-pruned"
rm -rf "$PRUNE_TREE"
mkdir -p "$PRUNE_TREE/src"
cp -a "$OGKM_DIR/Makefile" "$OGKM_DIR/utils.mk" "$OGKM_DIR/version.mk" "$OGKM_DIR/nv-compiler.sh" "$PRUNE_TREE/"
cp -a "$OGKM_DIR/src/nvidia" "$OGKM_DIR/src/common" "$PRUNE_TREE/src/"
rm -rf "$PRUNE_TREE/src/nvidia/_out"

python3 - "$PRUNE_TREE" "$WORK_DIR/prune-stats.json" "$REPO_DIR/kernel/nv/ogkm-620-hooks.patch" << "PY"
import json, os, pathlib, re, sys

root = pathlib.Path(sys.argv[1])
stats_path = pathlib.Path(sys.argv[2])
nv = root / "src/nvidia"

# Only keep the 5 GB202 runtime firmware archives.
KEEP_BINDATA = {
    "g_bindata_kgspGetBinArchiveGspRmBoot_GB202.c",
    "g_bindata_kgspGetBinArchiveConcatenatedFMCDesc_GB202.c",
    "g_bindata_kgspGetBinArchiveConcatenatedFMC_GB202.c",
    "g_bindata_kgspGetBinArchiveGspRmFmcGfwProdSigned_GB202.c",
    "g_bindata_kgspGetBinArchiveGspRmFmcGfwDebugSigned_GB202.c",
}

# Verified zero-byte GC-discarded files (outside nvswitch/libspdm) from baseline linker map.
EXTRA_DEAD_SRCS = {
    "generated/g_ccsl_nvoc.c",
    "generated/g_instrumentation_manager_nvoc.c",
    "generated/g_kern_hwpm_common_defs_nvoc.c",
    "generated/g_kern_hwpm_power_nvoc.c",
    "generated/g_prereq_tracker_nvoc.c",
    "generated/g_pwr_events_nvoc.c",
    "generated/g_rpcstructurecopy_iom.c",
    "generated/g_spdm_proxy_nvoc.c",
    "../common/src/nvSha256.c",
    "../common/nvlink/kernel/nvlink/interface/nvlink_kern_initialize_entry.c",
    "arch/nvalloc/unix/src/exports-stubs.c",
    "arch/nvalloc/unix/src/gcc_helper.c",
    "interface/events/gpu/pwr/pwr_events.c",
    "src/kernel/diagnostics/profiler.c",
    "src/kernel/gpu/fifo/arch/blackwell/krlstgb202.c",
    "src/kernel/gpu/gpu_working_config_regkey_table.c",
    "src/kernel/gpu/gsp/kernel_gsp_fwsec.c",
    "src/kernel/gpu/mc/arch/blackwell/kernel_mc_gb100.c",
    "src/kernel/gpu/spdm_proxy/spdm_proxy.c",
    "src/libraries/containers/hashmap.c",
    "src/libraries/intervaltree/intervaltree.c",
    "src/libraries/ioaccess/ioaccess.c",
    "src/libraries/nvport/cpu/cpu_x86_amd64.c",
    "src/libraries/nvport/util/util_gcc_clang.c",
    "src/libraries/prereq_tracker/prereq_tracker.c",
    "src/libraries/resserv/src/rs_domain.c",
}

def count_loc(path: pathlib.Path) -> int:
    try:
        return sum(1 for _ in path.open("rb"))
    except OSError:
        return 0

stats = {
    "bindata_pruned_files": 0,
    "bindata_pruned_loc": 0,
    "bindata_pruned_src_bytes": 0,
    "bindata_kept_files": sorted(KEEP_BINDATA),
    "categories": {},
}

# 1. Filter g_bindata.c #includes AND renumber bindata_index_t enum consecutively (1..N).
gbd = nv / "generated/g_bindata.c"
gbd_txt = gbd.read_text()

# Collect every __idx_* identifier actually referenced by the kept files, in include order.
def_sec = re.search(
    r"#define\s+BINDATA_INCLUDE_STORAGE_PVT_DEFN(.*?)#undef\s+BINDATA_INCLUDE_STORAGE_PVT_DEFN",
    gbd_txt, re.S,
)
assert def_sec is not None, "BINDATA_INCLUDE_STORAGE_PVT_DEFN block not found"
kept_inc_order = [
    fn for fn in re.findall(r'#include\s+"(g_bindata_[^"]+\.c)"', def_sec.group(1))
    if fn in KEEP_BINDATA
]
kept_idx_names = []
for fn in kept_inc_order:
    ft = (nv / "generated" / fn).read_text()
    arch_sec = re.search(r"#if\s+defined\(BINDATA_INCLUDE_ARCHIVE\)(.*?)#endif", ft, re.S)
    assert arch_sec is not None, f"BINDATA_INCLUDE_ARCHIVE missing in {fn}"
    for idx_name in re.findall(r"(__idx_\w+)", arch_sec.group(1)):
        if idx_name not in kept_idx_names:
            kept_idx_names.append(idx_name)
kept_idx_set = set(kept_idx_names)

# Renumber typedef enum { ... } bindata_index_t; to match kept g_bindata_pvt[] positions 1:1.
em = re.search(r"(typedef\s+enum\s*\{\n)(.*?)(\}\s*bindata_index_t;)", gbd_txt, re.S)
assert em is not None, "bindata_index_t enum not found"
new_enum = ["    BINDATA_INDEX_ZERO_UNUSED = 0,\n"]
for new_val, idx_name in enumerate(kept_idx_names, start=1):
    new_enum.append(f"    {idx_name} = {new_val},\n")
# Sanity-check every kept name existed in the original enum.
orig_enum_names = set(re.findall(r"(__idx_\w+)\s*=", em.group(2)))
missing_enum = kept_idx_set - orig_enum_names
assert not missing_enum, f"Missing enum entries in g_bindata.c: {missing_enum}"
gbd_txt = gbd_txt[:em.start(2)] + "".join(new_enum) + gbd_txt[em.end(2):]

pruned_bd = set()
new_lines = []
for line in gbd_txt.splitlines(keepends=True):
    m = re.match(r'^#include\s+"(g_bindata_[^"]+\.c)"\s*$', line.strip())
    if m and m.group(1) not in KEEP_BINDATA:
        pruned_bd.add(m.group(1))
        continue
    new_lines.append(line)
gbd.write_text("".join(new_lines))
stats["bindata_kept_enum_entries"] = len(kept_idx_names)
stats["bindata_pvt_expected_count"] = 1 + len(kept_idx_names)
for fn in sorted(pruned_bd):
    p = nv / "generated" / fn
    if p.exists():
        stats["bindata_pruned_files"] += 1
        stats["bindata_pruned_src_bytes"] += p.stat().st_size
        stats["bindata_pruned_loc"] += count_loc(p)
        p.unlink()

# 2. Filter srcs.mk by verified dead categories.
srcs_mk = nv / "srcs.mk"
kept_lines = []
cats = {}
def bump(cat, rel):
    p = (nv / rel).resolve()
    entry = cats.setdefault(cat, {"files": 0, "loc": 0, "src_bytes": 0})
    entry["files"] += 1
    if p.exists():
        entry["loc"] += count_loc(p)
        entry["src_bytes"] += p.stat().st_size

for line in srcs_mk.read_text().splitlines(keepends=True):
    m = re.match(r"^\s*SRCS\s*\+=\s*(\S+)\s*$", line)
    if not m:
        kept_lines.append(line)
        continue
    rel = m.group(1)
    if rel.startswith("../common/nvswitch/"):
        bump("nvswitch", rel)
    elif rel.startswith("src/libraries/libspdm/"):
        bump("libspdm", rel)
    elif rel == "src/kernel/platform/sli/sli.c":
        bump("sli", rel)
    elif rel == "arch/nvalloc/unix/src/power-management-tegra.c":
        bump("tegra", rel)
    elif rel in EXTRA_DEAD_SRCS:
        bump("gc_dead_zero_byte", rel)
    else:
        kept_lines.append(line)
srcs_mk.write_text("".join(kept_lines))
stats["categories"] = cats

# 2a. Apply Blood telemetry hooks patch idempotently on the ephemeral tree.
HOOKS_PATCH = pathlib.Path(sys.argv[3])
if HOOKS_PATCH.exists():
    import subprocess
    dry = subprocess.run(
        ["patch", "-p1", "--forward", "--dry-run", "-i", str(HOOKS_PATCH)],
        cwd=str(root), capture_output=True, text=True,
    )
    if dry.returncode == 0:
        subprocess.check_call(["patch", "-p1", "--forward", "-i", str(HOOKS_PATCH)], cwd=str(root))
        stats["hooks_patch"] = "applied"
    else:
        rev = subprocess.run(
            ["patch", "-p1", "-R", "--dry-run", "-i", str(HOOKS_PATCH)],
            cwd=str(root), capture_output=True, text=True,
        )
        if rev.returncode == 0:
            stats["hooks_patch"] = "already-applied"
        else:
            raise RuntimeError(f"ogkm-620-hooks.patch failed dry-run:\n{dry.stdout}\n{dry.stderr}")
else:
    raise RuntimeError(f"Missing hooks patch: {HOOKS_PATCH}")

# 2b. Emit return thunks (Linux 7.0 objtool) and enable Blood hooks.

mk = nv / "Makefile"
mk_txt = mk.read_text()
needle = "CONDITIONAL_CFLAGS += $(call TEST_CC_ARG, -mindirect-branch=thunk-extern)"
if needle in mk_txt and "-mfunction-return=thunk-extern" not in mk_txt:
    mk_txt = mk_txt.replace(
        needle,
        needle + "\n    CONDITIONAL_CFLAGS += $(call TEST_CC_ARG, -mfunction-return=thunk-extern)\n    CFLAGS += -DFORGE_NV_BLOOD_HOOKS",
        1,
    )
    mk.write_text(mk_txt)

# 3. Filter nvswitch_lib_* exports from exports_link_command.txt (0 callers in src/nvidia or kernel/nv).
exp = nv / "exports_link_command.txt"
exp_lines = exp.read_text().splitlines(keepends=True)
kept_exp = []
dropped_exp = []
for line in exp_lines:
    if line.strip().startswith("--undefined=nvswitch_lib_"):
        dropped_exp.append(line.strip())
    else:
        kept_exp.append(line)
exp.write_text("".join(kept_exp))
stats["exports_dropped_count"] = len(dropped_exp)

stats_path.write_text(json.dumps(stats, indent=2) + "\n")
print(json.dumps(stats, indent=2))
PY

echo "=== [4/5] Compile pruned GB202 nv-kernel.o (ZERO .o_binary) ==="
PRUNED_OUT="$PRUNE_TREE/src/nvidia/_out/Linux_x86_64"
make -C "$PRUNE_TREE/src/nvidia" -j"$JOBS" \
    TARGET_ARCH=x86_64 \
    CC=gcc CXX=g++ LD=ld OBJCOPY=objcopy \
    > "$WORK_DIR/pruned-build.log" 2>&1
PRUNED_OBJ="$PRUNED_OUT/nv-kernel.o"
PRUNED_BYTES="$(stat -c %s "$PRUNED_OBJ")"
PRUNED_CC_WARNS="$(grep -cE ': warning:' "$WORK_DIR/pruned-build.log" || true)"
echo "pruned   : $PRUNED_BYTES B ($PRUNED_OBJ) | CC warnings: $PRUNED_CC_WARNS"
cp -f "$PRUNED_OBJ" "$REPO_DIR/kernel/nv/nv-kernel.o_shipped"
echo "shipped  : $REPO_DIR/kernel/nv/nv-kernel.o_shipped"
if [[ "$NV_KERNEL_ONLY" == "1" ]]; then
    exit 0
fi

echo "=== [5/5] Standalone Kbuild link of Stage 2B nvidia.ko (NO insmod/modprobe) ==="
KBUILD_DIR="$WORK_DIR/kbuild-nv"
rm -rf "$KBUILD_DIR"
mkdir -p "$KBUILD_DIR"

# Symlink sibling kernel/ dirs needed by relative includes (../nv-core, ../gsp-rpc, ../vram-fifo).
for d in nv-core gsp-rpc vram-fifo nv-stubs; do
    ln -sfn "$REPO_DIR/kernel/$d" "$WORK_DIR/$d"
done

# Symlink all 27 live C files + iface header + conftest generator from kernel/nv/.
for f in "$REPO_DIR"/kernel/nv/*.c "$REPO_DIR"/kernel/nv/*.h "$REPO_DIR"/kernel/nv/gen_conftest.sh; do
    ln -sf "$f" "$KBUILD_DIR/$(basename "$f")"
done
rm -f "$KBUILD_DIR/nvidia.mod.c" "$KBUILD_DIR/nv_compiler.h"
cp -a "$REPO_DIR/kernel/nv/conftest" "$KBUILD_DIR/conftest"

# Optional Agent 3 / 4 C bridges (included automatically when present).
EXTRA_BRIDGE_OBJS=""
for b in forge_gsp_rpc_bridge.c forge_vram_fifo_bridge.c; do
    if [[ -f "$REPO_DIR/kernel/nv/$b" ]]; then
        EXTRA_BRIDGE_OBJS+=" ${b%.c}.o"
    elif [[ -f "$REPO_DIR/kernel/gsp-rpc/$b" ]]; then
        ln -sf "$REPO_DIR/kernel/gsp-rpc/$b" "$KBUILD_DIR/$b"
        EXTRA_BRIDGE_OBJS+=" ${b%.c}.o"
    elif [[ -f "$REPO_DIR/kernel/vram-fifo/$b" ]]; then
        ln -sf "$REPO_DIR/kernel/vram-fifo/$b" "$KBUILD_DIR/$b"
        EXTRA_BRIDGE_OBJS+=" ${b%.c}.o"
    fi
done

cat > "$KBUILD_DIR/Kbuild" << KEOF
NV_STOCK_SRC := /usr/src/nvidia-620.70.10

NV_LIVE_OBJECTS := \
	nv.o nv-pci.o nv-dmabuf.o nv-nano-timer.o nv-acpi.o nv-dma.o nv-i2c.o \
	nv-mmap.o nv-p2p.o nv-procfs.o nv-usermap.o nv-vm.o nv-vtophys.o \
	os-interface.o os-mlock.o os-pci.o os-registry.o os-usermap.o \
	nv-modeset-interface.o nv-pci-table.o nv-kthread-q.o nv-memdbg.o \
	nv-report-err.o nv-report-gpu-op-event.o nv-msi.o nv-caps.o \
	nv_uvm_interface.o${EXTRA_BRIDGE_OBJS}

obj-m += nvidia.o
nvidia-y := \$(NV_LIVE_OBJECTS)

# Source-built GB202-pruned nv-kernel.o (no prebuilt binary blob)
\$(obj)/nv-kernel.o: $PRUNED_OBJ FORCE
	@ln -sf $PRUNED_OBJ \$@
	@printf "savedcmd_%s := ln -sf %s %s\n" \$@ $PRUNED_OBJ \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += nv-kernel.o

# Blood Ring-0 .o_shipped objects
\$(obj)/forge_nv_os_core.o: $OS_CORE FORCE
	@cp \$< \$@
	@printf "savedcmd_%s := cp %s %s\n" \$@ \$< \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += forge_nv_os_core.o

\$(obj)/forge_nv_dead_stubs.o: $STUBS_2A FORCE
	@cp \$< \$@
	@printf "savedcmd_%s := cp %s %s\n" \$@ \$< \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += forge_nv_dead_stubs.o

\$(obj)/forge_nv_rm_stubs_2b.o: $STUBS_2B FORCE
	@cp \$< \$@
	@printf "savedcmd_%s := cp %s %s\n" \$@ \$< \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += forge_nv_rm_stubs_2b.o

\$(obj)/forge_nv_gsp_rpc.o: $GSP_RPC FORCE
	@cp \$< \$@
	@printf "savedcmd_%s := cp %s %s\n" \$@ \$< \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += forge_nv_gsp_rpc.o

\$(obj)/forge_nv_vram_fifo.o: $VRAM_FIFO FORCE
	@cp \$< \$@
	@printf "savedcmd_%s := cp %s %s\n" \$@ \$< \$@ > \$(dir \$@).\$(notdir \$@).cmd
nvidia-y += forge_nv_vram_fifo.o

\$(obj)/nv_compiler.h:
	@echo "#define NV_COMPILER \"\`\$(CC) -v 2>&1 | tail -n 1\`\"" > \$@
\$(obj)/nv-procfs.o: \$(obj)/nv_compiler.h
clean-files += nv_compiler.h

ccflags-y += -I\$(src)
ccflags-y += -I\$(NV_STOCK_SRC)/common/inc
ccflags-y += -I\$(NV_STOCK_SRC)/nvidia
ccflags-y += -I\$(NV_STOCK_SRC)
ccflags-y += -Wall -Wno-cast-qual -Wno-format-extra-args -Wno-unused-function
ccflags-y += -Wno-error
ccflags-y += -D__KERNEL__ -DMODULE -DNVRM
ccflags-y += -DNV_VERSION_STRING=\"620.70.10\"
ccflags-y += -DNV_FILESYSTEM_ACCESS_AVAILABLE=1
ccflags-y += -DNV_SPECTRE_V2=0
ccflags-y += -DNV_UVM_ENABLE
ccflags-y += -DNV_KERNEL_INTERFACE_LAYER
ccflags-y += -DNVIDIA_UNDEF_LEGACY_BIT_MACROS
ccflags-y += -DLIBSPDM_CONFIG=\"nvspdm_rmconfig.h\"
ccflags-y += -UDEBUG -U_DEBUG -DNDEBUG
ccflags-y += -Wuninitialized -fno-strict-aliasing -ffreestanding
ccflags-y += -mno-red-zone -mcmodel=kernel
ccflags-y += \$(call cc-option,-Werror=undef,)
KEOF

make -C "$KDIR" M="$KBUILD_DIR" -j"$JOBS" modules > "$WORK_DIR/kbuild-link.log" 2>&1

# Check zero .o_binary references
OBIN_REFS="$(grep -rc 'o_binary' "$KBUILD_DIR"/Kbuild "$KBUILD_DIR"/.*.cmd 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')"
KO_BYTES="$(stat -c %s "$KBUILD_DIR/nvidia.ko")"
STAGE2A_BYTES="$(stat -c %s "$STAGE2A_KO")"
KBUILD_WARNS="$(grep -cE 'warning:|WARNING:' "$WORK_DIR/kbuild-link.log" || true)"
OBJTOOL_WARNS="$(grep -c 'warning: objtool:' "$WORK_DIR/kbuild-link.log" || true)"
MODPOST_WARNS="$(grep -cE 'WARNING: modpost:' "$WORK_DIR/kbuild-link.log" || true)"

# Verify CRCs against stock nvidia-uvm.ko.zst
python3 - "$KBUILD_DIR/Module.symvers" "$STOCK_UVM_ZST" "$REPO_DIR/kernel/nv/Module.symvers" << "PY"
import re, subprocess, sys

symvers_2b = {}
for line in open(sys.argv[1]):
    parts = line.split()
    if len(parts) >= 2:
        symvers_2b[parts[1]] = parts[0].lower()

rm_ops = symvers_2b.get("nvidia_get_rm_ops", "MISSING")
print(f"nvidia_get_rm_ops CRC : {rm_ops} (expected 0x076341e1)")
assert rm_ops == "0x076341e1", f"CRC mismatch for nvidia_get_rm_ops: {rm_ops}"

# Dump modversions from stock nvidia-uvm.ko.zst
zst_path = sys.argv[2]
uvm_syms = {}
raw = subprocess.check_output(["zstdcat", zst_path])
tmp_uvm = "/tmp/stock_uvm_check.ko"
with open(tmp_uvm, "wb") as f:
    f.write(raw)
import struct
sec = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=__versions", tmp_uvm, "/dev/stdout"])
for off in range(0, len(sec) - 63, 64):
    crc, name_b = struct.unpack_from("<Q56s", sec, off)
    name = name_b.split(b"\0", 1)[0].decode("ascii", "ignore")
    if name.startswith("nvUvmInterface"):
        uvm_syms[name] = f"0x{crc:08x}" 
os_rm = __import__("os").unlink
os_rm(tmp_uvm)

matched = 0
mismatched = []
for sym, crc in sorted(uvm_syms.items()):
    got = symvers_2b.get(sym, "MISSING")
    if got == crc:
        matched += 1
    else:
        mismatched.append((sym, crc, got))
print(f"nvUvmInterface* CRCs  : {matched}/{len(uvm_syms)} match stock nvidia-uvm.ko.zst")
if mismatched:
    for m in mismatched[:10]:
        print("  MISMATCH:", m)
    sys.exit(1)
PY

echo "=== SUMMARY ==="
echo "stock nv-kernel.o_binary : $STOCK_BYTES B"
echo "baseline nv-kernel.o     : $BASE_BYTES B"
echo "pruned nv-kernel.o       : $PRUNED_BYTES B"
echo "stage2a nvidia.ko        : $STAGE2A_BYTES B"
echo "stage2b nvidia.ko        : $KO_BYTES B"
echo "o_binary references      : $OBIN_REFS"
echo "pruned CC warnings       : $PRUNED_CC_WARNS"
echo "kbuild warnings          : $KBUILD_WARNS (objtool=$OBJTOOL_WARNS, modpost=$MODPOST_WARNS)"
echo "extra bridge objs        : ${EXTRA_BRIDGE_OBJS:-none (not yet present)}"
echo "OK: Stage 2B nvidia.ko built at $KBUILD_DIR/nvidia.ko"
