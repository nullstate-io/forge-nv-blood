#!/usr/bin/env bash
# End-to-end clean-build verifier for forge-nv-blood (Stage 2B + Stage 4).
# Read-only with respect to live kernel state and toolchains; builds into a temp dir.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

BLOOD_BIN="${BLOOD_BIN:-$HOME/.blood/toolchains/v0.0.26/blood}"
OGKM_DIR="${OGKM_DIR:-/usr/src/nvidia-620.70.10}"
OBJTOOL_BIN="${OBJTOOL_BIN:-/usr/src/linux-headers-$(uname -r)/tools/objtool/objtool}"
KBUILD_BIN="${KBUILD_BIN:-$REPO_ROOT/tools/blood-kbuild/build/blood-kbuild}"
FORMAT="markdown"

usage() {
  cat <<'USAGE'
Usage: scripts/verify-clean-build.sh [--format markdown|json] [--json] [-h|--help]

Verifies end-to-end clean reproducibility of forge-nv-blood:
  1. Blood 0.0.26 toolchain and OGKM_DIR present
  2. Zero tracked *.o_binary, nv-kernel.o, nv-modeset-kernel.o, or src/nvidia*/ files
     (reports INFO count of kernel-open Linux OS interface shims under kernel/{nv,modeset,drm}/)
  3. Blood check/lint/test on tools/blood-kbuild, Ring-0 packages, and userspace packages
  4. Fresh blood-kbuild .o_shipped emission + independent objtool/objdump/readelf/nm checks
     (0 FP/SIMD, 0 red-zone, 0 TLS/GOT/reloc-42, 0 __x86_indirect_thunk_*)
  5. ldd check on userspace libs/CLIs (libc.so.6 only, plus vDSO/ld-linux)

Env overrides:
  BLOOD_BIN, OGKM_DIR, OBJTOOL_BIN, KBUILD_BIN
Exits non-zero if ANY check fails.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --format)
      [[ $# -ge 2 ]] || { echo "verify-clean-build: --format requires markdown|json" >&2; exit 2; }
      FORMAT="$2"
      shift 2
      ;;
    --json)
      FORMAT="json"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "verify-clean-build: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

case "$FORMAT" in
  markdown|json) ;;
  *) echo "verify-clean-build: invalid format '$FORMAT' (expected markdown|json)" >&2; exit 2 ;;
esac

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/forge-nv-clean-build.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

CHECK_NAMES=()
CHECK_STATUS=()
CHECK_DETAIL=()
FAIL_COUNT=0
PASS_COUNT=0
INFO_COUNT=0

record() {
  local name="$1"
  local status="$2"
  local detail="$3"
  CHECK_NAMES+=("$name")
  CHECK_STATUS+=("$status")
  CHECK_DETAIL+=("$detail")
  case "$status" in
    PASS) PASS_COUNT=$((PASS_COUNT + 1)) ;;
    INFO) INFO_COUNT=$((INFO_COUNT + 1)) ;;
    *)    FAIL_COUNT=$((FAIL_COUNT + 1)) ;;
  esac
}

# 1. Blood 0.0.26 presence
if [[ -x "$BLOOD_BIN" ]]; then
  blood_ver="$("$BLOOD_BIN" --version 2>&1 | head -n 1 || true)"
  if printf '%s' "$blood_ver" | grep -qF "0.0.26"; then
    record "toolchain:blood-0.0.26" "PASS" "$blood_ver ($BLOOD_BIN)"
  else
    record "toolchain:blood-0.0.26" "FAIL" "unexpected version: ${blood_ver:-<empty>}"
  fi
else
  record "toolchain:blood-0.0.26" "FAIL" "missing or not executable: $BLOOD_BIN"
fi

# 2. OGKM_DIR presence
if [[ -d "$OGKM_DIR" ]]; then
  record "env:ogkm-dir" "PASS" "$OGKM_DIR"
else
  record "env:ogkm-dir" "FAIL" "directory missing: $OGKM_DIR"
fi

# 3. objtool presence
if [[ -x "$OBJTOOL_BIN" ]]; then
  record "toolchain:objtool" "PASS" "$OBJTOOL_BIN"
else
  record "toolchain:objtool" "FAIL" "missing or not executable: $OBJTOOL_BIN"
fi

# 4. Zero tracked proprietary binaries or core RM sources in git
tracked_forbidden="$(git -C "$REPO_ROOT" ls-files | grep -E '(\.o_binary$|/(nv-kernel|nv-modeset-kernel)\.o$|^(nv-kernel|nv-modeset-kernel)\.o$|src/nvidia/|src/nvidia-modeset/)' || true)"
if [[ -z "$tracked_forbidden" ]]; then
  record "git:no-proprietary-or-binary" "PASS" "0 tracked .o_binary, nv-kernel.o, nv-modeset-kernel.o, or src/nvidia*/ files"
else
  fb_cnt="$(printf '%s\n' "$tracked_forbidden" | wc -l | tr -d '[:space:]')"
  fb_sample="$(printf '%s\n' "$tracked_forbidden" | head -n 5 | paste -sd ',' -)"
  record "git:no-proprietary-or-binary" "FAIL" "$fb_cnt forbidden tracked file(s) (e.g. $fb_sample)"
fi

# 5. INFO: count Linux OS interface files (kernel-open GPL/MIT shims) under kernel/{nv,modeset,drm}/
tracked_os_shims="$(git -C "$REPO_ROOT" ls-files 'kernel/nv/*.c' 'kernel/drm/*.c' 'kernel/modeset/*.c' 2>/dev/null | grep -vE '/forge_nv_[^/]*\.c$' || true)"
if [[ -z "$tracked_os_shims" ]]; then
  record "git:kernel-open-os-shims" "INFO" "0 kernel-open OS interface .c shims tracked"
else
  shim_cnt="$(printf '%s\n' "$tracked_os_shims" | wc -l | tr -d '[:space:]')"
  record "git:kernel-open-os-shims" "INFO" "$shim_cnt kernel-open Linux OS interface .c shim(s) tracked under kernel/{nv,modeset,drm}/ (GPL/MIT)"
fi

# Helper: run blood check/lint/test in package dir
verify_blood_pkg() {
  local rel="$1"
  local pkg_dir="$REPO_ROOT/$rel"
  local logf="$TMP_DIR/$(printf '%s' "$rel" | tr '/' '_').log"
  if [[ ! -f "$pkg_dir/package.blood" ]]; then
    record "pkg:$rel" "FAIL" "missing package.blood"
    return
  fi

  local err=""
  if ! (cd "$pkg_dir" && "$BLOOD_BIN" check --offline) >"$logf" 2>&1; then
    err="check failed: $(tail -n 3 "$logf" | tr '\n' ' ')"
  elif ! (cd "$pkg_dir" && "$BLOOD_BIN" lint) >"$logf" 2>&1; then
    err="lint failed: $(tail -n 3 "$logf" | tr '\n' ' ')"
  elif ! (cd "$pkg_dir" && "$BLOOD_BIN" test --offline) >"$logf" 2>&1; then
    err="test failed: $(tail -n 3 "$logf" | tr '\n' ' ')"
  fi

  if [[ -z "$err" ]]; then
    local test_summary
    test_summary="$(tail -n 1 "$logf" | tr '\n' ' ')"
    record "pkg:$rel" "PASS" "check/lint/test ok ($test_summary)"
  else
    record "pkg:$rel" "FAIL" "$err"
  fi
}

# Helper: emit Ring-0 .o_shipped via blood-kbuild and independently verify ELF + objtool
verify_ring0_emit() {
  local rel="$1"
  local pkg_dir="$REPO_ROOT/$rel"
  local safe_name
  safe_name="$(printf '%s' "$rel" | tr '/' '_')"
  local out_obj="$TMP_DIR/${safe_name}.o_shipped"
  local check_copy="$TMP_DIR/${safe_name}.objtool-check"
  local logf="$TMP_DIR/${safe_name}.kbuild.log"

  if [[ ! -x "$KBUILD_BIN" ]]; then
    record "kbuild:$rel" "FAIL" "blood-kbuild binary missing: $KBUILD_BIN"
    return
  fi
  if ! "$KBUILD_BIN" --target x86_64-unknown-linux-kernel "$pkg_dir" -o "$out_obj" >"$logf" 2>&1; then
    record "kbuild:$rel" "FAIL" "$(tail -n 3 "$logf" | tr '\n' ' ')"
    return
  fi
  local summary
  summary="$(tail -n 1 "$logf")"
  record "kbuild:$rel" "PASS" "$summary"

  # Independent objtool check
  cp "$out_obj" "$check_copy"
  local ot_out
  if ! ot_out="$("$OBJTOOL_BIN" --hacks=jump_label --hacks=noinstr --hacks=skylake --prefix=16 --retpoline --rethunk --sls --stackval --static-call --uaccess --link --module "$check_copy" 2>&1)"; then
    rm -f "$check_copy"
    record "elf:$rel" "FAIL" "objtool failed: $(printf '%s' "$ot_out" | tr '\n' ' ')"
    return
  fi
  rm -f "$check_copy"
  if [[ -n "${ot_out//[[:space:]]/}" ]]; then
    record "elf:$rel" "FAIL" "objtool warning: $(printf '%s' "$ot_out" | tr '\n' ' ')"
    return
  fi

  # Independent objdump / readelf / nm checks
  local fp_hits rz_hits rel_hits thunk_hits
  fp_hits="$(objdump -d "$out_obj" | grep -E '(%xmm|%ymm|%zmm|%mm[0-7]|%st\(|[[:space:]](movss|movsd|movaps|movups|movdqa|movdqu|pxor|xorps|xorpd|vzero|emms|fxsave|xsave|ldmxcsr|stmxcsr|fadd|fmul|fsub|fdiv|cvtsi|fild|fstp|fld))' || true)"
  rz_hits="$(objdump -d "$out_obj" | grep -E -- '-0x[0-9a-fA-F]+\(%rsp([,)])' || true)"
  rel_hits="$(readelf -r "$out_obj" | awk '{ if ($3 == "42" || $0 ~ /(TLS|TPOFF|DTPOFF|GOTTPOFF|GOTPCREL|REX_GOTP|__tls_get_addr)/) print }' || true)"
  thunk_hits="$(nm -u "$out_obj" | grep -E '__x86_indirect_thunk_' || true)"

  if [[ -n "$fp_hits" ]]; then
    record "elf:$rel" "FAIL" "FP/SIMD instruction detected"
  elif [[ -n "$rz_hits" ]]; then
    record "elf:$rel" "FAIL" "red-zone stack access detected"
  elif [[ -n "$rel_hits" ]]; then
    record "elf:$rel" "FAIL" "TLS/GOT/reloc-42 detected"
  elif [[ -n "$thunk_hits" ]]; then
    record "elf:$rel" "FAIL" "__x86_indirect_thunk_* detected"
  else
    record "elf:$rel" "PASS" "objtool clean, 0 FP/SIMD, 0 red-zone, 0 TLS/reloc42, 0 indirect thunk"
  fi
}

# Helper: verify userspace binary/library links libc.so.6 only (+ vDSO/ld-linux)
verify_ldd() {
  local rel="$1"
  local bin="$REPO_ROOT/$rel"
  if [[ ! -f "$bin" ]]; then
    record "ldd:$rel" "FAIL" "artifact missing: $bin"
    return
  fi
  local ldd_out bad
  if ! ldd_out="$(ldd "$bin" 2>&1)"; then
    record "ldd:$rel" "FAIL" "ldd error: $(printf '%s' "$ldd_out" | tr '\n' ' ')"
    return
  fi
  bad="$(printf '%s\n' "$ldd_out" | awk '
    /^[[:space:]]*$/ { next }
    /linux-vdso\.so\.1/ { next }
    /libc\.so\.6/ { next }
    /ld-linux-x86-64\.so\.2/ { next }
    { print }
  ')"
  if [[ -n "$bad" ]]; then
    record "ldd:$rel" "FAIL" "unexpected deps: $(printf '%s' "$bad" | tr '\n' ';')"
  else
    record "ldd:$rel" "PASS" "libc.so.6 only (+ vDSO/ld-linux)"
  fi
}

# 6. Build/verify blood-kbuild first
verify_blood_pkg "tools/blood-kbuild"
if [[ -x "$BLOOD_BIN" && -f "$REPO_ROOT/tools/blood-kbuild/package.blood" ]]; then
  KBUILD_OUT="$TMP_DIR/blood-kbuild"
  if (cd "$REPO_ROOT/tools/blood-kbuild" && "$BLOOD_BIN" build --opt 2 -o "$KBUILD_OUT" .) >"$TMP_DIR/kbuild-self.log" 2>&1; then
    KBUILD_BIN="$KBUILD_OUT"
    record "build:tools/blood-kbuild" "PASS" "built fresh blood-kbuild"
  else
    record "build:tools/blood-kbuild" "FAIL" "$(tail -n 3 "$TMP_DIR/kbuild-self.log" | tr '\n' ' ')"
  fi
fi

# 7. Ring-0 Blood packages (auto-include upcoming kernel/modeset-core when present)
RING0_PKGS=(
  "kernel/core"
  "kernel/nv-core"
  "kernel/nv-stubs"
  "kernel/drm-core"
  "kernel/gsp-rpc"
  "kernel/vram-fifo"
)
if [[ -f "$REPO_ROOT/kernel/modeset-core/package.blood" ]]; then
  RING0_PKGS+=("kernel/modeset-core")
fi

for pkg in "${RING0_PKGS[@]}"; do
  verify_blood_pkg "$pkg"
  verify_ring0_emit "$pkg"
done

# Optional Stage 2B stub package (may have no unit tests; still enforce check/lint/kbuild/ELF)
if [[ -f "$REPO_ROOT/kernel/nv-stubs/stage2b/package.blood" ]]; then
  s2b_log="$TMP_DIR/kernel_nv-stubs_stage2b.log"
  if ! (cd "$REPO_ROOT/kernel/nv-stubs/stage2b" && "$BLOOD_BIN" check --offline) >"$s2b_log" 2>&1; then
    record "pkg:kernel/nv-stubs/stage2b" "FAIL" "check failed: $(tail -n 3 "$s2b_log" | tr '
' ' ')"
  elif ! (cd "$REPO_ROOT/kernel/nv-stubs/stage2b" && "$BLOOD_BIN" lint) >"$s2b_log" 2>&1; then
    record "pkg:kernel/nv-stubs/stage2b" "FAIL" "lint failed: $(tail -n 3 "$s2b_log" | tr '
' ' ')"
  elif (cd "$REPO_ROOT/kernel/nv-stubs/stage2b" && "$BLOOD_BIN" test --offline) >"$s2b_log" 2>&1; then
    record "pkg:kernel/nv-stubs/stage2b" "PASS" "check/lint/test ok ($(tail -n 1 "$s2b_log" | tr '
' ' '))"
  elif grep -qF "no matching tests" "$s2b_log"; then
    record "pkg:kernel/nv-stubs/stage2b" "PASS" "check/lint ok (0 tests defined)"
    record "tests:kernel/nv-stubs/stage2b" "INFO" "no matching tests yet in kernel/nv-stubs/stage2b"
  else
    record "pkg:kernel/nv-stubs/stage2b" "FAIL" "test failed: $(tail -n 3 "$s2b_log" | tr '
' ' ')"
  fi
  verify_ring0_emit "kernel/nv-stubs/stage2b"
fi

# 8. Userspace / CLI Blood packages
USERSPACE_PKGS=(
  "kernel/drm-cli"
  "kernel/probe-cli"
  "userspace/forge-nvenc"
  "userspace/vk-forge-present"
)
for pkg in "${USERSPACE_PKGS[@]}"; do
  verify_blood_pkg "$pkg"
done

# 9. ldd audit on userspace libs/CLIs (built artifacts)
USERSPACE_BINS=(
  "tools/blood-kbuild/build/blood-kbuild"
  "kernel/drm-cli/build/drm-cli"
  "kernel/probe-cli/build/probe-cli"
  "userspace/forge-nvenc/build/forge-nvenc"
  "userspace/vk-forge-present/build/libVkLayer_forge_present.so"
)
for bin in "${USERSPACE_BINS[@]}"; do
  verify_ldd "$bin"
done

# 10. Emit summary
TOTAL=$((PASS_COUNT + FAIL_COUNT))
ROWS_FILE="$TMP_DIR/rows.tsv"
: > "$ROWS_FILE"
for i in "${!CHECK_NAMES[@]}"; do
  printf '%s\t%s\t%s\n' "${CHECK_NAMES[$i]}" "${CHECK_STATUS[$i]}" "${CHECK_DETAIL[$i]}" >> "$ROWS_FILE"
done

if [[ "$FORMAT" == "json" ]]; then
  python3 - "$PASS_COUNT" "$FAIL_COUNT" "$INFO_COUNT" "$TOTAL" "$REPO_ROOT" "$OGKM_DIR" "$ROWS_FILE" <<'PY'
import json, sys
passed, failed, info, total = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
repo, ogkm, rows_path = sys.argv[5], sys.argv[6], sys.argv[7]
rows = []
with open(rows_path, "r", encoding="utf-8") as f:
    for line in f:
        line = line.rstrip("\n")
        if not line:
            continue
        name, status, detail = line.split("\t", 2)
        rows.append({"check": name, "status": status, "detail": detail})
print(json.dumps({
    "repo": repo,
    "ogkm_dir": ogkm,
    "passed": passed,
    "failed": failed,
    "info": info,
    "total": total,
    "ok": failed == 0,
    "checks": rows,
}, indent=2))
PY
else
  echo "## forge-nv-blood Clean-Build Verification"
  echo ""
  echo "| Check | Status | Detail |"
  echo "|---|---|---|"
  for i in "${!CHECK_NAMES[@]}"; do
    printf '| `%s` | **%s** | %s |\n' "${CHECK_NAMES[$i]}" "${CHECK_STATUS[$i]}" "${CHECK_DETAIL[$i]}"
  done
  echo ""
  echo "**Summary:** ${PASS_COUNT}/${TOTAL} passed, ${FAIL_COUNT} failed, ${INFO_COUNT} info."
fi

[[ "$FAIL_COUNT" -eq 0 ]]
