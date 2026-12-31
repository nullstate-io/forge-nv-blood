#!/usr/bin/env bash
set -euo pipefail

# Capture refreshed 4K showcase clips and midpoint verification PNGs into /tmp/forge-promo-final/.
# Pass --dry-run to preview commands without launching games or encoders.

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="/tmp/forge-promo-final"
DISPLAY_NUM="${DISPLAY:-:0}"
RESOLUTION="3840x2160"
SECONDS_CAPTURE=15
CLIPS="all"
DRY_RUN=0
SKIP_LAUNCH=0
VIDEO_ENC="libx264"
DOOM_DELAY_S=35
CP2077_DELAY_S=28
ZC_SKIP_FRAMES=600
ZC_MAX_FRAMES=1200
ZC_FPS=120
ZC_BITRATE=80
ZC_SOCK="/tmp/forge-present.sock"
ZC_STREAM_SHM=""
MAX_P2B_P50_MS="0"
REQUIRE_V2_FIELDS=0
NVENC_BIN="${REPO_DIR}/userspace/forge-nvenc/build/forge-nvenc"
LAYER_DIR="${REPO_DIR}/userspace/vk-forge-present/build"
CP2077_CMD=""
DOOM_CMD=""
NVENC_PID=""

usage() {
    cat <<'EOF'
Usage: bench/record-showcase.sh [options]

Options:
  --out-dir DIR         Output directory (default: /tmp/forge-promo-final)
  --clips SET           all | zerocopy | cp2077 | doom (default: all)
  --seconds N           Capture length for x11grab clips (default: 15)
  --display DISP        X11 display (default: :0)
  --resolution WxH      Capture resolution (default: 3840x2160)
  --encoder ENC         x11grab encoder: libx264 | h264_nvenc | hevc_nvenc (default: libx264)
  --skip-launch         Assume game is already running on screen
  --cp2077-delay-s N    Wait before CP2077 x11grab capture (default: 28)
  --doom-delay-s N      Wait before DOOM TDA x11grab capture (default: 35)
  --zc-skip-frames N    Skip initial frames in forge-nvenc listener (default: 600)
  --zc-max-frames N     Frames to encode in zero-copy clip (default: 1200)
  --zc-fps N            Target fps metadata for zero-copy encode (default: 120)
  --zc-bitrate MBPS     Target bitrate Mbps for zero-copy encode (default: 80)
  --stream-shm PATH     Optional Protocol v2 shared-memory ring path for forge-nvenc
  --max-p2b-p50-ms MS   Optional p2b_p50_ms ceiling check on forge-nvenc JSON (0 = off)
  --require-v2-fields   Fail if p2b_p50_ms, frames_overwritten, or frames_skipped_pace missing
  --cp2077-cmd CMD      Override CP2077 launch command
  --doom-cmd CMD        Override DOOM TDA launch command
  --dry-run             Print commands without executing captures or launching games
  -h, --help            Show this help text
EOF
}

run_cmd() {
    if [[ "$DRY_RUN" -eq 1 ]]; then
        printf '[dry-run]'
        printf ' %q' "$@"
        printf '\n'
    else
        "$@"
    fi
}

cleanup() {
    if [[ -n "$NVENC_PID" ]] && kill -0 "$NVENC_PID" 2>/dev/null; then
        kill "$NVENC_PID" 2>/dev/null || true
        wait "$NVENC_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

while [[ $# -gt 0 ]]; do
    case "$1" in
        --out-dir) OUT_DIR="$2"; shift 2 ;;
        --clips) CLIPS="$2"; shift 2 ;;
        --seconds) SECONDS_CAPTURE="$2"; shift 2 ;;
        --display) DISPLAY_NUM="$2"; shift 2 ;;
        --resolution) RESOLUTION="$2"; shift 2 ;;
        --encoder) VIDEO_ENC="$2"; shift 2 ;;
        --skip-launch) SKIP_LAUNCH=1; shift ;;
        --cp2077-delay-s) CP2077_DELAY_S="$2"; shift 2 ;;
        --doom-delay-s) DOOM_DELAY_S="$2"; shift 2 ;;
        --zc-skip-frames) ZC_SKIP_FRAMES="$2"; shift 2 ;;
        --zc-max-frames) ZC_MAX_FRAMES="$2"; shift 2 ;;
        --zc-fps) ZC_FPS="$2"; shift 2 ;;
        --zc-bitrate) ZC_BITRATE="$2"; shift 2 ;;
        --stream-shm) ZC_STREAM_SHM="$2"; shift 2 ;;
        --max-p2b-p50-ms) MAX_P2B_P50_MS="$2"; shift 2 ;;
        --require-v2-fields) REQUIRE_V2_FIELDS=1; shift ;;
        --cp2077-cmd) CP2077_CMD="$2"; shift 2 ;;
        --doom-cmd) DOOM_CMD="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
done

case "$CLIPS" in
    all|zerocopy|cp2077|doom) ;;
    *) echo "Invalid --clips value: $CLIPS" >&2; exit 2 ;;
esac

run_cmd mkdir -p "$OUT_DIR"

extract_midpoint_png() {
    local video="$1"
    local png="$2"
    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] extract midpoint PNG from ${video} -> ${png}"
        return 0
    fi
    if [[ ! -f "$video" ]]; then
        echo "Missing video for midpoint extract: $video" >&2
        return 1
    fi
    local dur
    dur="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$video" 2>/dev/null || echo "0")"
    local mid
    mid="$(python3 -c "d = float('${dur}' or 0); print(f'{max(0.0, d / 2.0):.3f}')")"
    ffmpeg -y -hide_banner -loglevel error -ss "$mid" -i "$video" -frames:v 1 "$png"
    echo "Midpoint frame: ${png} (t=${mid}s)"
}

enc_args() {
    case "$VIDEO_ENC" in
        libx264) echo "-c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p" ;;
        h264_nvenc) echo "-c:v h264_nvenc -preset p4 -cq 20 -pix_fmt yuv420p" ;;
        hevc_nvenc) echo "-c:v hevc_nvenc -preset p4 -cq 22 -pix_fmt yuv420p" ;;
        *) echo "-c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p" ;;
    esac
}

verify_nvenc_json() {
    local json_path="$1"
    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] verify forge-nvenc JSON ${json_path} (ok, p2b_p50_ms, frames_overwritten, frames_skipped_pace)"
        return 0
    fi
    python3 - "$json_path" "$MAX_P2B_P50_MS" "$REQUIRE_V2_FIELDS" <<'PY'
import json
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
max_p2b_p50 = float(sys.argv[2])
require_v2 = int(sys.argv[3]) == 1

if not p.is_file():
    raise SystemExit(f"Missing forge-nvenc JSON: {p}")
line = ""
for cand in reversed(p.read_text(errors="replace").strip().splitlines()):
    if cand.strip().startswith("{"):
        line = cand.strip()
        break
if not line:
    raise SystemExit(f"No JSON object found in {p}")
data = json.loads(line)
if not data.get("ok"):
    raise SystemExit(f"forge-nvenc reported failure: {data}")

v2_fields = ("p2b_p50_ms", "frames_overwritten", "frames_skipped_pace")
missing = [k for k in v2_fields if k not in data]
print(
    "forge-nvenc JSON: "
    f"encode_avg_ms={data.get('encode_avg_ms')} "
    f"encode_p99_ms={data.get('encode_p99_ms')} "
    f"p2b_p50_ms={data.get('p2b_p50_ms')} "
    f"p2b_p99_ms={data.get('p2b_p99_ms')} "
    f"frames_overwritten={data.get('frames_overwritten')} "
    f"frames_skipped_pace={data.get('frames_skipped_pace')}"
)
if missing:
    msg = f"Missing Protocol v2 JSON fields: {', '.join(missing)}"
    if require_v2:
        raise SystemExit(msg)
    print(f"Note: {msg}")

p2b = data.get("p2b_p50_ms")
if max_p2b_p50 > 0 and isinstance(p2b, (int, float)) and p2b > max_p2b_p50:
    raise SystemExit(f"p2b_p50_ms {p2b} exceeded limit {max_p2b_p50}")
PY
}

capture_zerocopy() {
    local ivf="${OUT_DIR}/cp2077-blood-zerocopy-10bit-av1.ivf"
    local hdr_mp4="${OUT_DIR}/cp2077-blood-zerocopy-10bit-av1.mp4"
    local preview_mp4="${OUT_DIR}/cp2077-blood-zerocopy-preview-h264.mp4"
    local nvenc_json="${OUT_DIR}/forge-nvenc-zerocopy.json"
    local mid_hdr="${OUT_DIR}/cp2077-zerocopy-mid.png"
    local mid_prev="${OUT_DIR}/cp2077-zerocopy-preview-mid.png"
    local -a nvenc_args=(
        --listen "$ZC_SOCK"
        --codec av1
        --preset 1
        --aq off
        --out-bd 10
        --fps "$ZC_FPS"
        --bitrate "$ZC_BITRATE"
        --skip-frames "$ZC_SKIP_FRAMES"
        --max-frames "$ZC_MAX_FRAMES"
        --out "$ivf"
    )
    if [[ -n "$ZC_STREAM_SHM" ]]; then
        nvenc_args+=(--stream-shm "$ZC_STREAM_SHM")
    fi

    echo "=== Clip 1: CP2077 Blood zero-copy 10-bit HDR AV1 ==="
    run_cmd rm -f "$ZC_SOCK" "$ivf"

    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] ${NVENC_BIN} ${nvenc_args[*]} > ${nvenc_json}"
        if [[ "$SKIP_LAUNCH" -eq 0 ]]; then
            echo "[dry-run] FORGE_PRESENT_CAPTURE=1 FORGE_PRESENT_SOCK=${ZC_SOCK} FORGE_PRESENT_MIN_W=1920 VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present VK_LAYER_PATH=${LAYER_DIR} ${CP2077_CMD:-steam -applaunch 1091500 --launcher-skip -skipStartScreen -benchmark}"
        fi
    else
        "${NVENC_BIN}" "${nvenc_args[@]}" > "$nvenc_json" &
        NVENC_PID=$!
        sleep 1

        if [[ "$SKIP_LAUNCH" -eq 0 ]]; then
            env DISPLAY="$DISPLAY_NUM" \
                FORGE_PRESENT_CAPTURE=1 \
                FORGE_PRESENT_SOCK="$ZC_SOCK" \
                FORGE_PRESENT_MIN_W=1920 \
                VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present \
                VK_LAYER_PATH="$LAYER_DIR" \
                bash -c "${CP2077_CMD:-steam -applaunch 1091500 --launcher-skip -skipStartScreen -benchmark}" &
        fi

        wait "$NVENC_PID"
        NVENC_PID=""
    fi

    verify_nvenc_json "$nvenc_json"

    # Remux preserving 10-bit BT.2020 PQ metadata.
    run_cmd ffmpeg -y -hide_banner -loglevel error \
        -i "$ivf" \
        -c:v copy \
        -color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc \
        -movflags +faststart \
        "$hdr_mp4"

    # Edit-friendly 8-bit H.264 preview (zscale tonemap if ffmpeg built with libzimg).
    if [[ "$DRY_RUN" -eq 0 ]] && ffmpeg -hide_banner -filters 2>/dev/null | grep -q " zscale "; then
        run_cmd ffmpeg -y -hide_banner -loglevel error \
            -i "$hdr_mp4" \
            -vf "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p" \
            -c:v libx264 -preset veryfast -crf 18 -movflags +faststart \
            "$preview_mp4"
    else
        run_cmd ffmpeg -y -hide_banner -loglevel error \
            -i "$hdr_mp4" \
            -vf "format=yuv420p" \
            -c:v libx264 -preset veryfast -crf 18 -movflags +faststart \
            "$preview_mp4"
    fi

    extract_midpoint_png "$hdr_mp4" "$mid_hdr"
    extract_midpoint_png "$preview_mp4" "$mid_prev"
}

capture_x11_clip() {
    local label="$1"
    local out_mp4="$2"
    local mid_png="$3"
    local delay_s="$4"
    local launch_cmd="$5"

    echo "=== Clip: ${label} ==="
    if [[ "$SKIP_LAUNCH" -eq 0 && -n "$launch_cmd" ]]; then
        if [[ "$DRY_RUN" -eq 1 ]]; then
            echo "[dry-run] DISPLAY=${DISPLAY_NUM} ${launch_cmd}"
            echo "[dry-run] sleep ${delay_s}"
        else
            DISPLAY="$DISPLAY_NUM" bash -c "$launch_cmd" &
            sleep "$delay_s"
        fi
    fi

    # shellcheck disable=SC2207
    local eargs=($(enc_args))
    run_cmd ffmpeg -y -hide_banner -loglevel error \
        -f x11grab -framerate 60 -video_size "$RESOLUTION" -i "${DISPLAY_NUM}.0" \
        -t "$SECONDS_CAPTURE" \
        "${eargs[@]}" \
        -movflags +faststart \
        "$out_mp4"

    extract_midpoint_png "$out_mp4" "$mid_png"
}

write_ffprobe_summary() {
    local summary="${OUT_DIR}/ffprobe-summary.json"
    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] write ffprobe JSON summary -> ${summary}"
        return 0
    fi
    python3 - "$OUT_DIR" "$summary" <<'PY'
import json, pathlib, subprocess, sys
out_dir = pathlib.Path(sys.argv[1])
summary_path = pathlib.Path(sys.argv[2])
items = {}
for mp4 in sorted(out_dir.glob("*.mp4")):
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,profile,pix_fmt,color_space,color_transfer,color_primaries,width,height,nb_frames,r_frame_rate:format=duration,size",
        "-of", "json", str(mp4),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    items[mp4.name] = json.loads(r.stdout) if r.returncode == 0 and r.stdout else {"error": r.stderr}
summary_path.write_text(json.dumps(items, indent=2) + "\n")
print(f"Wrote {summary_path}")
PY
}

if [[ "$CLIPS" == "all" || "$CLIPS" == "zerocopy" ]]; then
    capture_zerocopy
fi
if [[ "$CLIPS" == "all" || "$CLIPS" == "cp2077" ]]; then
    capture_x11_clip \
        "CP2077 4K60 Blood driver" \
        "${OUT_DIR}/cp2077-blood-driver-4k60.mp4" \
        "${OUT_DIR}/cp2077-4k60-mid.png" \
        "$CP2077_DELAY_S" \
        "${CP2077_CMD:-steam -applaunch 1091500 --launcher-skip -skipStartScreen -benchmark}"
fi
if [[ "$CLIPS" == "all" || "$CLIPS" == "doom" ]]; then
    capture_x11_clip \
        "DOOM The Dark Ages 4K60 Blood driver" \
        "${OUT_DIR}/doom-tda-blood-driver-4k60.mp4" \
        "${OUT_DIR}/doom-tda-4k60-mid.png" \
        "$DOOM_DELAY_S" \
        "${DOOM_CMD:-steam -applaunch 3017860 +com_skipIntroVideo 1}"
fi

write_ffprobe_summary
echo "Showcase capture complete: ${OUT_DIR}"
