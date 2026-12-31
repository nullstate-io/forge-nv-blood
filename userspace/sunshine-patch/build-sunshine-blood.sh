#!/usr/bin/env bash
set -euo pipefail

# Build custom /usr/local/bin/forge-sunshine-blood from Sunshine v2026.914.233613
# WITHOUT touching /usr/bin/sunshine or ~/.config/sunshine/.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH_FILE="${SCRIPT_DIR}/forge-blood-hdr10.patch"
SUNSHINE_COMMIT="63d35f702ee9e362e43263742981836ec0710384"
SRC_DIR="${SRC_DIR:-/tmp/sunshine-blood-build}"
BUILD_DIR="${SRC_DIR}/build"
OUT_BIN="/usr/local/bin/forge-sunshine-blood"
CUDA_HOME="${CUDA_HOME:-/usr/local/cuda-13.1}"

if [[ ! -d "${SRC_DIR}/.git" ]]; then
  git clone --depth 1 --branch v2026.914.233613 https://github.com/LizardByte/Sunshine.git "${SRC_DIR}" || {
    mkdir -p "${SRC_DIR}"
    git -C "${SRC_DIR}" init
    git -C "${SRC_DIR}" remote add origin https://github.com/LizardByte/Sunshine.git
    git -C "${SRC_DIR}" fetch --depth 1 origin "${SUNSHINE_COMMIT}"
    git -C "${SRC_DIR}" checkout FETCH_HEAD
  }
fi

git -C "${SRC_DIR}" submodule update --init --depth 1 \
  third-party/build-deps third-party/glad third-party/libdisplaydevice \
  third-party/libvirtualhid third-party/lizardbyte-common third-party/moonlight-common-c \
  third-party/plasma-wayland-protocols third-party/Simple-Web-Server \
  third-party/TPCircularBuffer third-party/tray third-party/wayland-protocols \
  third-party/wlr-protocols

git -C "${SRC_DIR}" submodule update --init --recursive --depth 1 \
  third-party/libdisplaydevice third-party/libvirtualhid third-party/lizardbyte-common \
  third-party/moonlight-common-c third-party/Simple-Web-Server third-party/tray

if git -C "${SRC_DIR}" apply --check "${PATCH_FILE}" 2>/dev/null; then
  git -C "${SRC_DIR}" apply "${PATCH_FILE}"
fi

# Reuse installed Sunshine web UI assets if node/vite build is skipped.
mkdir -p "${BUILD_DIR}/assets"
if [[ -d /usr/share/sunshine/web && ! -d "${BUILD_DIR}/assets/web" ]]; then
  cp -a /usr/share/sunshine/web "${BUILD_DIR}/assets/web"
fi

cmake -S "${SRC_DIR}" -B "${BUILD_DIR}" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=gcc-14 \
  -DCMAKE_CXX_COMPILER=g++-14 \
  -DCMAKE_CUDA_COMPILER="${CUDA_HOME}/bin/nvcc" \
  -DCMAKE_CUDA_HOST_COMPILER=g++-14 \
  -DCUDA_TOOLKIT_ROOT_DIR="${CUDA_HOME}" \
  -DSUNSHINE_ENABLE_CUDA=ON \
  -DSUNSHINE_ENABLE_TRAY=OFF \
  -DSUNSHINE_ENABLE_WAYLAND=ON \
  -DSUNSHINE_ENABLE_KWIN=OFF \
  -DSUNSHINE_ENABLE_VULKAN=OFF \
  -DSUNSHINE_ASSETS_DIR=/usr/share/sunshine \
  -DBUILD_DOCS=OFF \
  -DBUILD_TESTS=OFF \
  -DBUILD_WERROR=OFF \
  -DSUNSHINE_PUBLISHER_NAME="forge-nv-blood" \
  -DSUNSHINE_PUBLISHER_WEBSITE="https://github.com/nullstate-io/forge-nv-blood"

cmake --build "${BUILD_DIR}" --target sunshine -j"$(nproc)"
sudo install -m 0755 "${BUILD_DIR}/sunshine" "${OUT_BIN}"
sudo setcap cap_sys_admin,cap_sys_nice+p "${OUT_BIN}"
echo "Installed ${OUT_BIN} ($(stat -c %s "${OUT_BIN}") bytes)"
