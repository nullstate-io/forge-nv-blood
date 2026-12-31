#!/usr/bin/env bash
set -euo pipefail

OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"
WORK_DIR="${WORK_DIR:-/tmp/modeset-src2b-work}"
REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
STOCK_BIN="/usr/src/nvidia-620.70.10/nvidia-modeset/nv-modeset-kernel.o_binary"
STOCK_SYMVERS="$REPO_DIR/kernel/modeset/Module.symvers"
KDIR="${KDIR:-/lib/modules/$(uname -r)/build}"
JOBS="${JOBS:-$(nproc)}"

if [[ ! -d "$OGKM_DIR/src/nvidia-modeset" ]]; then
    echo "ERROR: OGKM source not found at $OGKM_DIR" >&2
    exit 1
fi

mkdir -p "$WORK_DIR"

echo "=== [1/4] Baseline unstripped nv-modeset-kernel.o ==="
if [[ ! -f "$WORK_DIR/baseline/out/nv-modeset-kernel.o" ]]; then
    make -C "$OGKM_DIR/src/nvidia-modeset" -j"$JOBS" \
        TARGET_ARCH=x86_64 \
        OUTPUTDIR="../../../$(basename "$WORK_DIR")/baseline/out" \
        CC=gcc CXX=g++ LD=ld OBJCOPY=objcopy \
        > "$WORK_DIR/baseline.log" 2>&1
fi
BASELINE_OBJ="$WORK_DIR/baseline/out/nv-modeset-kernel.o"
STOCK_BYTES="$(stat -c %s "$STOCK_BIN")"
BASE_BYTES="$(stat -c %s "$BASELINE_OBJ")"
echo "stock    : $STOCK_BYTES B ($STOCK_BIN)"
echo "baseline : $BASE_BYTES B ($BASELINE_OBJ)"

echo "=== [2/4] Prepare pruned GB202 ephemeral source tree ==="
PRUNE_TREE="$WORK_DIR/ogkm-pruned"
rm -rf "$PRUNE_TREE"
mkdir -p "$PRUNE_TREE/src"
cp -a "$OGKM_DIR/Makefile" "$OGKM_DIR/utils.mk" "$OGKM_DIR/version.mk" "$OGKM_DIR/nv-compiler.sh" "$PRUNE_TREE/"
cp -a "$OGKM_DIR/src/nvidia-modeset" "$OGKM_DIR/src/common" "$PRUNE_TREE/src/"
mkdir -p "$PRUNE_TREE/src/nvidia/arch/nvalloc/unix"
cp -a "$OGKM_DIR/src/nvidia/arch/nvalloc/unix/include" "$PRUNE_TREE/src/nvidia/arch/nvalloc/unix/"
rm -rf "$PRUNE_TREE/src/nvidia-modeset/_out"

python3 - "$PRUNE_TREE" << "PY"
import pathlib, re, sys

root = pathlib.Path(sys.argv[1])

def replace_exact(path, old, new):
    txt = path.read_text()
    if old not in txt:
        raise RuntimeError(f"pattern not found in {path}: {old[:80]!r}")
    path.write_text(txt.replace(old, new, 1))

# 1. Strip non-GB202 shader archives in Makefile (KEEP gb20x for BLACKWELL_B / GB202).
mk = root / "src/nvidia-modeset/Makefile"
for arch in ("turing", "ampere", "hopper", "blackwell"):
    replace_exact(mk, f"$(eval $(call COMPRESS_SHADERS,{arch}))\n", "")

# 2. Keep only GB20X shader table and BLACKWELL_B HAL entry in nvidia-3d-init.c.
n3d = root / "src/common/unix/nvidia-3d/src/nvidia-3d-init.c"
txt = n3d.read_text()
for arch_line in (
    "        _NV3D_CHANNEL_PROGRAMS_ENTRY(turing, Turing, TURING),\n",
    "        _NV3D_CHANNEL_PROGRAMS_ENTRY(ampere, Ampere, AMPERE),\n",
    "        _NV3D_CHANNEL_PROGRAMS_ENTRY(hopper, Hopper, HOPPER),\n",
    "        _NV3D_CHANNEL_PROGRAMS_ENTRY(blackwell, Blackwell, BLACKWELL),\n",
):
    assert arch_line in txt, f"missing {arch_line!r}"
    txt = txt.replace(arch_line, "", 1)
for entry_line in (
    "        ENTRY(BLACKWELL_A, BLACKWELL, BLACKWELL, Hopper),\n",
    "        ENTRY(HOPPER_A,    HOPPER,    HOPPER,    Hopper),\n",
    "        ENTRY(ADA_A,       AMPERE,    ADA,       Turing),\n",
    "        ENTRY(AMPERE_B,    AMPERE,    AMPERE,    Turing),\n",
    "        ENTRY(AMPERE_A,    AMPERE,    AMPERE,    Turing),\n",
    "        ENTRY(TURING_A,    TURING,    TURING,    Turing),\n",
):
    assert entry_line in txt, f"missing {entry_line!r}"
    txt = txt.replace(entry_line, "", 1)
n3d.write_text(txt)

# 3. Keep only GB202 EVO HAL (CA) in nvkms-hal.c; lets --gc-sections drop C5/C6/C8/C9/displayless.
hal = root / "src/nvidia-modeset/src/nvkms-hal.c"
htxt = hal.read_text()
for decl in (
    "extern NVEvoHAL nvEvoC5;\n",
    "extern NVEvoHAL nvEvoC6;\n",
    "extern NVEvoHAL nvEvoC8;\n",
    "extern NVEvoHAL nvEvoC9;\n",
    "extern NVEvoHAL nvDisplayless;\n",
):
    assert decl in htxt, f"missing {decl!r}"
    htxt = htxt.replace(decl, "", 1)
for line in (
    "        ENTRY_NVD(CC, CC, &nvEvoCA, 324, 0, 1, 16384, 1, 1),\n",
    "        ENTRY_NVD(CB, CB, &nvEvoCA, 324, 0, 1, 16384, 1, 1),\n",
    "        ENTRY_NVD(C9, C9, &nvEvoC9, 324, 1, 1, 16384, 1, 1),\n",
    "        ENTRY_NVD(C8, C8, &nvEvoC8, 324, 1, 0, 8192, 1, 1),\n",
    "        ENTRY_NVD(C7, C6, &nvEvoC6, 324, 1, 1, 8192, 0, 0),\n",
    "        ENTRY_NVD(C6, C6, &nvEvoC6, 324, 1, 0, 8192, 0, 0),\n",
    "        ENTRY_NVD(C5, C5, &nvEvoC5, 0,   1, 0, 8192, 0, 0),\n",
):
    assert line in htxt, f"missing {line!r}"
    htxt = htxt.replace(line, "", 1)
htxt_new, count = re.subn(
    r"        /\* GRID displayless \*/\n        \{\n.*?        \},\n",
    "",
    htxt,
    count=1,
    flags=re.S,
)
assert count == 1, "failed to strip GRID displayless block in nvkms-hal.c"
hal.write_text(htxt_new)

# 4. Keep only GB202 cursor HAL (CA) in nvkms-cursor.c.
cur = root / "src/nvidia-modeset/src/nvkms-cursor.c"
ctxt = cur.read_text()
for d in (
    "extern NVEvoCursorHAL nvEvoCursorC5;\n",
    "extern NVEvoCursorHAL nvEvoCursorC6;\n",
    "extern NVEvoCursorHAL nvEvoCursorC9;\n",
    "extern NVEvoCursorHAL nvEvoCursorCB;\n",
    "extern NVEvoCursorHAL nvEvoCursorCC;\n",
    "extern NVEvoCursorHAL nvDisplaylessCursor;\n",
    "        &nvEvoCursorC5,\n",
    "        &nvEvoCursorC6,\n",
    "        &nvEvoCursorC9,\n",
    "        &nvEvoCursorCB,\n",
    "        &nvEvoCursorCC,\n",
    "        &nvDisplaylessCursor,\n",
):
    assert d in ctxt, f"missing {d!r} in nvkms-cursor.c"
    ctxt = ctxt.replace(d, "", 1)
cur.write_text(ctxt)

# 5. Remove dead sources from srcs.mk: displayless + unused hdmipkt siblings (C371, C771, CB71, CC71).
# Keep full GB202 hdmipkt inheritance chain: CA71 -> C971 -> C871 -> C671 -> 9171 plus 0073.
srcs = root / "src/nvidia-modeset/srcs.mk"
stxt = srcs.read_text()
for dead_src in (
    "SRCS += src/nvkms-displayless.c\n",
    "SRCS += ../common/modeset/hdmipacket/nvhdmipkt_C371.c\n",
    "SRCS += ../common/modeset/hdmipacket/nvhdmipkt_C771.c\n",
    "SRCS += ../common/modeset/hdmipacket/nvhdmipkt_CB71.c\n",
    "SRCS += ../common/modeset/hdmipacket/nvhdmipkt_CC71.c\n",
):
    assert dead_src in stxt, f"missing {dead_src!r}"
    stxt = stxt.replace(dead_src, "", 1)
srcs.write_text(stxt)

# 6. Null out dead hdmipkt sibling callbacks in nvhdmipkt.c while preserving enum array indices.
hdmi = root / "src/common/modeset/hdmipacket/nvhdmipkt.c"
hdtxt = hdmi.read_text()
for fn_name in (
    "initializeHdmiPktInterfaceC371",
    "hdmiConstructorC371",
    "hdmiDestructorC371",
    "initializeHdmiPktInterfaceC771",
    "hdmiConstructorC771",
    "hdmiDestructorC771",
    "initializeHdmiPktInterfaceCB71",
    "initializeHdmiPktInterfaceCC71",
):
    hdtxt = hdtxt.replace(fn_name, "NULL")
hdmi.write_text(hdtxt)

# 7. Stub nvkms-stereo.c (single-head HDMI-0, no stereo).
(root / "src/nvidia-modeset/src/nvkms-stereo.c").write_text("""\
#include "nvkms-evo.h"
#include "nvkms-stereo.h"

NvBool nvSetStereo(const NVDispEvoRec *pDispEvo, const NvU32 apiHead, NvBool enable)
{
    (void)pDispEvo; (void)apiHead; (void)enable;
    return FALSE;
}

NvBool nvGetStereo(const NVDispEvoRec *pDispEvo, const NvU32 apiHead)
{
    (void)pDispEvo; (void)apiHead;
    return FALSE;
}
""")

# 8. Stub nvkms-framelock.c (Quadro Sync / House Sync unused on RTX 5090 single-head HDMI-0).
(root / "src/nvidia-modeset/src/nvkms-framelock.c").write_text("""\
#include "nvkms-framelock.h"

void nvAllocFrameLocksEvo(NVDevEvoPtr pDevEvo) { (void)pDevEvo; }
void nvFreeFrameLocksEvo(NVDevEvoPtr pDevEvo) { (void)pDevEvo; }
NvBool nvFrameLockSetUseHouseSyncEvo(NVFrameLockEvoPtr pFrameLockEvo, NvU32 val)
{
    (void)pFrameLockEvo; (void)val;
    return FALSE;
}
NvBool nvFrameLockGetStatusEvo(const NVFrameLockEvoRec *pFrameLockEvo,
                               enum NvKmsFrameLockAttribute attribute,
                               NvS64 *val)
{
    (void)pFrameLockEvo; (void)attribute; (void)val;
    return FALSE;
}
NvBool nvSetFrameLockDisplayConfigEvo(NVDpyEvoRec *pDpyEvo, NvS64 val)
{
    (void)pDpyEvo; (void)val;
    return FALSE;
}
NvBool nvGetFrameLockDisplayConfigEvo(const NVDpyEvoRec *pDpyEvo, NvS64 *val)
{
    (void)pDpyEvo;
    if (val != NULL) { *val = NV_KMS_DPY_ATTRIBUTE_FRAMELOCK_DISPLAY_CONFIG_DISABLED; }
    return TRUE;
}
NvBool nvGetFrameLockDisplayConfigValidValuesEvo(
    const NVDpyEvoRec *pDpyEvo,
    struct NvKmsAttributeValidValuesCommonReply *pValidValues)
{
    (void)pDpyEvo; (void)pValidValues;
    return FALSE;
}
NvBool nvSetDispAttributeEvo(NVDispEvoPtr pDispEvo,
                             struct NvKmsSetDispAttributeParams *pParams)
{
    (void)pDispEvo; (void)pParams;
    return FALSE;
}
NvBool nvGetDispAttributeEvo(NVDispEvoPtr pDispEvo,
                             struct NvKmsGetDispAttributeParams *pParams)
{
    (void)pDispEvo;
    if (pParams != NULL && pParams->request.attribute == NV_KMS_DISP_ATTRIBUTE_FRAMELOCK) {
        pParams->reply.value = 0;
        return TRUE;
    }
    return FALSE;
}
NvBool nvGetDispAttributeValidValuesEvo(
    const NVDispEvoRec *pDispEvo,
    struct NvKmsGetDispAttributeValidValuesParams *pParams)
{
    (void)pDispEvo;
    if (pParams != NULL && pParams->request.attribute == NV_KMS_DISP_ATTRIBUTE_FRAMELOCK) {
        pParams->reply.common.readable = TRUE;
        pParams->reply.common.writable = FALSE;
        pParams->reply.common.type = NV_KMS_ATTRIBUTE_TYPE_BOOLEAN;
        return TRUE;
    }
    return FALSE;
}
NvBool nvSetFrameLockAttributeEvo(
    NVFrameLockEvoRec *pFrameLockEvo,
    const struct NvKmsSetFrameLockAttributeParams *pParams)
{
    (void)pFrameLockEvo; (void)pParams;
    return FALSE;
}
NvBool nvGetFrameLockAttributeEvo(
    const NVFrameLockEvoRec *pFrameLockEvo,
    struct NvKmsGetFrameLockAttributeParams *pParams)
{
    (void)pFrameLockEvo; (void)pParams;
    return FALSE;
}
NvBool nvGetFrameLockAttributeValidValuesEvo(
    const NVFrameLockEvoRec *pFrameLockEvo,
    struct NvKmsGetFrameLockAttributeValidValuesParams *pParams)
{
    (void)pFrameLockEvo; (void)pParams;
    return FALSE;
}
NvU32 nvGetFramelockServerHead(const NVDispEvoRec *pDispEvo)
{
    (void)pDispEvo;
    return NV_INVALID_HEAD;
}
NvU32 nvGetFramelockClientHeadsMask(const NVDispEvoRec *pDispEvo)
{
    (void)pDispEvo;
    return 0;
}
void nvUpdateGLSFramelock(const NVDispEvoRec *pDispEvo, const NvU32 head,
                          const NvBool enable, const NvBool server)
{
    (void)pDispEvo; (void)head; (void)enable; (void)server;
}
""")
print("patched pruned tree OK")
PY

echo "=== [3/4] Build pruned GB202 nv-modeset-kernel.o ==="
make -C "$PRUNE_TREE/src/nvidia-modeset" -j"$JOBS" \
    TARGET_ARCH=x86_64 \
    OUTPUTDIR="_out_pruned" \
    CC=gcc CXX=g++ LD=ld OBJCOPY=objcopy \
    > "$WORK_DIR/pruned.log" 2>&1

PRUNED_OBJ="$PRUNE_TREE/src/nvidia-modeset/_out_pruned/nv-modeset-kernel.o"
PRUNED_BYTES="$(stat -c %s "$PRUNED_OBJ")"
echo "pruned   : $PRUNED_BYTES B ($PRUNED_OBJ)"
echo "delta vs baseline: $((PRUNED_BYTES - BASE_BYTES)) B"
echo "delta vs stock   : $((PRUNED_BYTES - STOCK_BYTES)) B"

echo "=== Shader archive verification ==="
PRUNED_SYMS="$(nm "$PRUNED_OBJ")"
grep "_shaders_xz_" <<< "$PRUNED_SYMS" || true
for bad in turing ampere hopper blackwell; do
    if grep -q "_binary_${bad}_shaders_xz_" <<< "$PRUNED_SYMS"; then
        echo "ERROR: non-GB202 shader archive still present: $bad" >&2
        exit 1
    fi
done
if ! grep -q "_binary_gb20x_shaders_xz_start" <<< "$PRUNED_SYMS"; then
    echo "ERROR: required GB202 shader archive missing: gb20x" >&2
    exit 1
fi
echo "shader check: ONLY gb20x_shaders_xz present (OK)"

echo "=== [4/4] Verify zero-.o_binary nvidia-modeset.ko link + 8/8 nvKmsKapi* CRCs ==="
LINK_DIR="$WORK_DIR/ko-link"
rm -rf "$LINK_DIR"
mkdir -p "$LINK_DIR"
cp "$REPO_DIR/kernel/modeset/forge_nv_modeset_shim.c" "$LINK_DIR/"
cp "$REPO_DIR/kernel/modeset/forge_nv_core.o_shipped" "$LINK_DIR/"
cp "$REPO_DIR/kernel/modeset-core/forge_nv_modeset_core.o_shipped" "$LINK_DIR/"
cp "$REPO_DIR/kernel/modeset/stock_nvidia.symvers" "$LINK_DIR/"
cp "$PRUNED_OBJ" "$LINK_DIR/nv-modeset-kernel.o_shipped"

cat > "$LINK_DIR/Kbuild" << "KBUILD"
NVSRC := /usr/src/nvidia-620.70.10

obj-m := nvidia-modeset.o
nvidia-modeset-y := forge_nv_modeset_shim.o forge_nv_core.o forge_nv_modeset_core.o nv-modeset-kernel.o

ccflags-y += -I$(NVSRC)/nvidia-modeset -I$(NVSRC)/common/inc
ccflags-y += -DNV_KERNEL_INTERFACE_LAYER -DNV_LINUX
ccflags-y += -DNV_VERSION_STRING=\"620.70.10\"
ccflags-y += -UDEBUG -U_DEBUG -DNDEBUG -DNV_BUILD_MODULE_INSTANCES=0

$(obj)/forge_nv_core.o: $(src)/forge_nv_core.o_shipped
	cp $< $@
	printf "savedcmd_%s := cp %s %s\n" $@ $< $@ > $(dir $@).$(notdir $@).cmd

$(obj)/forge_nv_modeset_core.o: $(src)/forge_nv_modeset_core.o_shipped
	cp $< $@
	printf "savedcmd_%s := cp %s %s\n" $@ $< $@ > $(dir $@).$(notdir $@).cmd

$(obj)/nv-modeset-kernel.o: $(src)/nv-modeset-kernel.o_shipped
	cp $< $@
	printf "savedcmd_%s := cp %s %s\n" $@ $< $@ > $(dir $@).$(notdir $@).cmd
KBUILD

cat > "$LINK_DIR/Makefile" << "MAKE"
KDIR ?= /lib/modules/$(shell uname -r)/build

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) KBUILD_EXTRA_SYMBOLS=$(CURDIR)/stock_nvidia.symvers modules
MAKE

make -C "$LINK_DIR" KDIR="$KDIR" > "$WORK_DIR/ko-link.log" 2>&1
KO_BYTES="$(stat -c %s "$LINK_DIR/nvidia-modeset.ko")"
echo "linked ko: $KO_BYTES B ($LINK_DIR/nvidia-modeset.ko)"
if find "$LINK_DIR" -name "*.o_binary" | grep -q .; then
    echo "ERROR: .o_binary found in link dir" >&2
    exit 1
fi

echo "=== CRC verification ==="
diff -u <(sort "$STOCK_SYMVERS") <(sort "$LINK_DIR/Module.symvers")
echo "CRC check: 8/8 EXACT MATCH vs stock Module.symvers"
cat "$LINK_DIR/Module.symvers"
