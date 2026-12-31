#!/usr/bin/env bash
set -euo pipefail
SRC_NV="${SRC_NV:-/usr/src/nvidia-620.70.10}"
KDIR="${KDIR:-/lib/modules/7.0.0-44-generic/build}"
OUT="$(realpath -m "${1:-$(cd "$(dirname "$0")" && pwd)/conftest}")"
DRM_DIR="$(dirname "$OUT")"
CC="${CC:-cc}"
ARCH="x86_64"

WORK="$(mktemp -d /tmp/drm_conftest.XXXXXX)"
trap "rm -rf \"$WORK\"" EXIT
cp "$SRC_NV/conftest.sh" "$WORK/conftest.sh"
chmod +x "$WORK/conftest.sh"
CT="$WORK/conftest.sh"
cd "$WORK"

mkdir -p "$OUT/compile-tests" "$OUT/header_presence"

BASE_CFLAGS="$($CT "$CC" $ARCH $KDIR $KDIR build_cflags)"
CFLAGS="$BASE_CFLAGS -I$SRC_NV/common/inc -I$SRC_NV/nvidia-drm -I$SRC_NV -D__KERNEL__ -DMODULE -DNVRM -DNV_VERSION_STRING=\"620.70.10\" -DNV_FILESYSTEM_ACCESS_AVAILABLE=1 -DNV_KERNEL_INTERFACE_LAYER -fno-pie -fno-strict-aliasing -ffreestanding -mno-red-zone -mcmodel=kernel -Wno-error -Wno-pointer-sign -fshort-wchar -fms-extensions -I$DRM_DIR -std=gnu11"

echo "// Kernel version: $($CT "$CC" $ARCH $KDIR $KDIR compile_tests "$CFLAGS" uts_release)" > "$OUT/uts_release"
$CT "$CC" $ARCH $KDIR $KDIR patch_check > "$OUT/patches.h"

HDRS=$(awk "/^NV_HEADER_PRESENCE_TESTS/{flag=1;next} flag && /^[^ \t]/{flag=0} flag{gsub(/\\\\/,\"\"); print}" "$SRC_NV/header-presence-tests.mk" | awk "NF{print \$1}")
export CT KDIR CC ARCH CFLAGS OUT
echo "$HDRS" | xargs -P "$(nproc)" -I{} bash -c '
  h="{}"
  p="$OUT/header_presence/${h//\//_}.part"
  "$CT" "$CC" "$ARCH" "$KDIR" "$KDIR" test_kernel_header "$CFLAGS" "$h" > "$p"
'
: > "$OUT/headers.h"
for h in $HDRS; do
  cat "$OUT/header_presence/${h//\//_}.part" >> "$OUT/headers.h"
done

extract_tests() {
  local kind="$1"
  grep "^NV_CONFTEST_${kind}_COMPILE_TESTS +=" "$SRC_NV/nvidia-drm/nvidia-drm-sources.mk" | awk "{print \$3}" || true
}

for kind in FUNCTION SYMBOL TYPE GENERIC MACRO; do
  case "$kind" in
    FUNCTION) fname="functions.h" ;;
    SYMBOL)   fname="symbols.h" ;;
    TYPE)     fname="types.h" ;;
    GENERIC)  fname="generic.h" ;;
    MACRO)    fname="macros.h" ;;
  esac
  tests=$(extract_tests "$kind")
  if [[ -z "$tests" ]]; then
    : > "$OUT/$fname"
    continue
  fi
  echo "$tests" | xargs -P "$(nproc)" -I{} bash -c '
    t="{}"
    "$CT" "$CC" "$ARCH" "$KDIR" "$KDIR" compile_tests "$CFLAGS" "$t" > "$OUT/compile-tests/${t}.h"
  '
  : > "$OUT/$fname"
  for t in $tests; do
    cat "$OUT/compile-tests/${t}.h" >> "$OUT/$fname"
  done
done
echo "#define NV_FILESYSTEM_ACCESS_AVAILABLE 1" >> "$OUT/generic.h"
echo "#define NV_SPECTRE_V2 0" >> "$OUT/generic.h"
echo "Generated real drm conftest in $OUT ($(ls "$OUT/compile-tests"/*.h | wc -l) tests)"
