#!/usr/bin/env bash
# Fetch NVIDIA/open-gpu-kernel-modules tag 620.70.10 without vendoring it.
# Idempotent; verifies both tag object SHA and peeled commit SHA.
set -euo pipefail

OGKM_REPO="${OGKM_REPO:-https://github.com/NVIDIA/open-gpu-kernel-modules.git}"
OGKM_TAG="620.70.10"
OGKM_EXPECTED_COMMIT="794d19b17afe4a1fedd59e5ef358ffb2dec826bf"
OGKM_EXPECTED_TAG_OBJ="26397b6fa3b497d201c18d67a30975f751bb7f68"
OGKM_DIR="${OGKM_DIR:-/tmp/ogkm-620.70.10}"

verify_checkout() {
    local dir="$1"
    if [[ ! -d "$dir/.git" ]]; then
        return 1
    fi
    local head_sha
    head_sha="$(git -C "$dir" rev-parse HEAD 2>/dev/null || true)"
    if [[ "$head_sha" != "$OGKM_EXPECTED_COMMIT" ]]; then
        echo "ERROR: $dir HEAD is ${head_sha:-<none>}, expected ${OGKM_EXPECTED_COMMIT} (tag ${OGKM_TAG})" >&2
        return 2
    fi
    local tag_obj
    tag_obj="$(git -C "$dir" rev-parse "refs/tags/${OGKM_TAG}" 2>/dev/null || true)"
    if [[ -n "$tag_obj" && "$tag_obj" != "$OGKM_EXPECTED_TAG_OBJ" && "$tag_obj" != "$OGKM_EXPECTED_COMMIT" ]]; then
        echo "ERROR: $dir tag ${OGKM_TAG} points to ${tag_obj}, expected ${OGKM_EXPECTED_TAG_OBJ}" >&2
        return 2
    fi
    return 0
}

if [[ -e "$OGKM_DIR" ]]; then
    if verify_checkout "$OGKM_DIR"; then
        echo "OK: ${OGKM_DIR} already at ${OGKM_TAG} (${OGKM_EXPECTED_COMMIT})"
        exit 0
    fi
    rc=$?
    if [[ "$rc" -eq 2 ]]; then
        echo "Refusing to overwrite mismatched checkout at ${OGKM_DIR}" >&2
        exit 2
    fi
    echo "ERROR: ${OGKM_DIR} exists and is not a valid git checkout" >&2
    exit 1
fi

mkdir -p "$(dirname "$OGKM_DIR")"
git clone --depth 1 --branch "$OGKM_TAG" "$OGKM_REPO" "$OGKM_DIR"

if ! verify_checkout "$OGKM_DIR"; then
    echo "ERROR: cloned ${OGKM_DIR} failed commit verification" >&2
    exit 2
fi

echo "OK: fetched ${OGKM_TAG} (${OGKM_EXPECTED_COMMIT}) into ${OGKM_DIR}"
