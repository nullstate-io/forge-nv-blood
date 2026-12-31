#!/usr/bin/env bash
set -euo pipefail

# Loop cp2077_ian (or vkcube with --quick-test) for a timed soak window and
# emit per-iteration FPS, 1% low, 0.1% low, and p99 JSONL lines for soak-2h.py.
# Pass --dry-run to preview commands without launching games.

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DURATION_MIN=120
FPS_LOG="${REPO_DIR}/baseline/runs/stage4-soak/fps.jsonl"
DISPLAY_NUM="${DISPLAY:-:0}"
WAIT_S=95
POLL_S=3
VKCUBE_S=15
QUICK_TEST=0
DRY_RUN=0
SKIP_STEAM_STOP=0
VK_LAYER=0
MAX_FPS=240
PRESENT_SOCK="${FORGE_PRESENT_SOCK:-${FORGE_PRESENT_SOCKET:-/tmp/forge-present.sock}}"
STEAM_APPID=1091500
CP2077_ARGS="--launcher-skip -skipStartScreen -benchmark"
BENCH_RESULTS_DIR="${HOME}/.local/share/Steam/steamapps/compatdata/${STEAM_APPID}/pfx/drive_c/users/steamuser/Documents/CD Projekt Red/Cyberpunk 2077/benchmarkResults"
MANGOHUD_DIR="${HOME}/.local/share/Steam/steamapps/compatdata/${STEAM_APPID}/pfx/drive_c/users/steamuser"
CHILD_PID=""

usage() {
    cat <<'EOF'
Usage: bench/run-soak-cp2077.sh [options]

Options:
  --duration-min N     Total soak loop duration in minutes (default: 120)
  --fps-log PATH       JSONL output path for soak-2h.py --fps-log
  --display DISP       X11 display (default: :0)
  --wait-s N           Max seconds to wait per cp2077 benchmark run (default: 95)
  --vkcube-s N         Duration per vkcube iteration in --quick-test (default: 15)
  --quick-test         Loop vkcube instead of Cyberpunk 2077
  --vk-layer           Enable VK_LAYER_FORGE_present capture env + MANGOHUD=1
  --max-fps N          FORGE_PRESENT_MAX_FPS when --vk-layer is set (default: 240)
  --skip-steam-stop    Do not terminate game processes on exit
  --dry-run            Print commands and sample JSONL without launching workloads
  -h, --help           Show this help text
EOF
}

cleanup() {
    local rc=$?
    [[ -n "${MARKER:-}" ]] && rm -f "$MARKER"
    if [[ "$DRY_RUN" -eq 0 ]]; then
        if [[ -n "$CHILD_PID" ]] && kill -0 "$CHILD_PID" 2>/dev/null; then
            kill -TERM "$CHILD_PID" 2>/dev/null || true
            wait "$CHILD_PID" 2>/dev/null || true
        fi
        if [[ "$SKIP_STEAM_STOP" -eq 0 ]]; then
            if [[ "$QUICK_TEST" -eq 1 ]]; then
                pkill -TERM -f '[v]kcube' 2>/dev/null || true
            else
                pkill -TERM -f '[C]yberpunk2077.exe' 2>/dev/null || true
            fi
        fi
    fi
    exit "$rc"
}
trap cleanup EXIT INT TERM

while [[ $# -gt 0 ]]; do
    case "$1" in
        --duration-min) DURATION_MIN="$2"; shift 2 ;;
        --fps-log) FPS_LOG="$2"; shift 2 ;;
        --display) DISPLAY_NUM="$2"; shift 2 ;;
        --wait-s) WAIT_S="$2"; shift 2 ;;
        --vkcube-s) VKCUBE_S="$2"; shift 2 ;;
        --quick-test) QUICK_TEST=1; shift ;;
        --vk-layer) VK_LAYER=1; shift ;;
        --max-fps) MAX_FPS="$2"; shift 2 ;;
        --skip-steam-stop) SKIP_STEAM_STOP=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
done

emit_iteration_json() {
    local iter="$1"
    local elapsed_s="$2"
    local workload="$3"
    local summary_json="$4"
    local csv_path="$5"
    local fallback_fps="$6"

    python3 - "$FPS_LOG" "$iter" "$elapsed_s" "$workload" "$summary_json" "$csv_path" "$fallback_fps" <<'PY'
import datetime as dt
import json
import math
import pathlib
import sys

out_path = pathlib.Path(sys.argv[1])
iteration = int(sys.argv[2])
elapsed_s = float(sys.argv[3])
workload = sys.argv[4]
summary_file = pathlib.Path(sys.argv[5]) if sys.argv[5] else None
csv_file = pathlib.Path(sys.argv[6]) if sys.argv[6] else None
fallback_fps = float(sys.argv[7]) if sys.argv[7] else 0.0

def pct(vals, p):
    if not vals:
        return None
    xs = sorted(vals)
    if len(xs) == 1:
        return xs[0]
    rank = (p / 100.0) * (len(xs) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (rank - lo)

avg_fps = None
low_1 = None
low_01 = None
p99_ms = None
source = "none"

if csv_file and csv_file.is_file():
    fts = []
    for raw in csv_file.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.lower().startswith("fps,"):
            continue
        parts = [x.strip() for x in line.split(",")]
        if len(parts) >= 2:
            try:
                ft = float(parts[1])
                if ft > 0:
                    fts.append(ft)
            except ValueError:
                continue
    if fts:
        total_s = sum(fts) / 1000.0
        avg_fps = len(fts) / total_s if total_s > 0 else None
        desc = sorted(fts, reverse=True)
        n1 = max(1, int(math.ceil(len(desc) * 0.01)))
        n01 = max(1, int(math.ceil(len(desc) * 0.001)))
        low_1 = 1000.0 / (sum(desc[:n1]) / n1)
        low_01 = 1000.0 / (sum(desc[:n01]) / n01)
        p99_ms = pct(fts, 99.0)
        source = csv_file.name

if avg_fps is None and summary_file and summary_file.is_file():
    try:
        data = json.loads(summary_file.read_text())
        block = data.get("Data", data)
        if isinstance(block.get("averageFps"), (int, float)):
            avg_fps = float(block["averageFps"])
            source = "summary.json"
        if isinstance(block.get("minFps"), (int, float)) and low_1 is None:
            low_1 = float(block["minFps"])
    except (OSError, json.JSONDecodeError):
        pass

if avg_fps is None and fallback_fps > 0:
    avg_fps = fallback_fps
    source = "iteration_fallback"

rec = {
    "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
    "elapsed_s": round(elapsed_s, 3),
    "iteration": iteration,
    "workload": workload,
    "fps": round(avg_fps, 2) if avg_fps is not None else None,
    "low_1pct_fps": round(low_1, 2) if low_1 is not None else None,
    "low_01pct_fps": round(low_01, 2) if low_01 is not None else None,
    "frametime_p99_ms": round(p99_ms, 3) if p99_ms is not None else None,
    "frametime_ms": round(1000.0 / avg_fps, 3) if avg_fps and avg_fps > 0 else None,
    "source": source,
}
out_path.parent.mkdir(parents=True, exist_ok=True)
with out_path.open("a") as fh:
    fh.write(json.dumps(rec) + "\n")
print(json.dumps(rec))
PY
}

latest_file_after() {
    local dir="$1"
    local pattern="$2"
    local marker="$3"
    [[ -d "$dir" ]] || return 0
    find "$dir" -type f -name "$pattern" -newer "$marker" -printf '%T@ %p\n' 2>/dev/null \
        | sort -n | tail -n 1 | cut -d' ' -f2- || true
}

if [[ "$DRY_RUN" -eq 1 ]]; then
    if [[ "$QUICK_TEST" -eq 1 ]]; then
        if [[ "$VK_LAYER" -eq 1 ]]; then
            echo "[dry-run] env VK_LAYER_PATH=${REPO_DIR}/userspace/vk-forge-present/build VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present FORGE_PRESENT_CAPTURE=1 FORGE_PRESENT_SOCK=${PRESENT_SOCK} FORGE_PRESENT_MAX_FPS=${MAX_FPS} MANGOHUD=1"
        fi
        echo "[dry-run] loop vkcube --present_mode 2 for ${DURATION_MIN} min (${VKCUBE_S}s per iter) on DISPLAY=${DISPLAY_NUM}"
        echo "[dry-run] cleanup pattern: pkill -TERM -f '[v]kcube'"
        echo "[dry-run] sample JSONL -> ${FPS_LOG}:"
        echo '{"ts":"2026-12-31T00:00:00+00:00","elapsed_s":15.0,"iteration":1,"workload":"vkcube_present_fifo","fps":240.0,"low_1pct_fps":208.0,"low_01pct_fps":176.0,"frametime_p99_ms":4.56,"frametime_ms":4.167,"source":"dry-run"}'
    else
        if [[ "$VK_LAYER" -eq 1 ]]; then
            echo "[dry-run] env VK_LAYER_PATH=${REPO_DIR}/userspace/vk-forge-present/build VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present FORGE_PRESENT_CAPTURE=1 FORGE_PRESENT_SOCK=${PRESENT_SOCK} FORGE_PRESENT_MAX_FPS=${MAX_FPS} MANGOHUD=1"
        fi
        echo "[dry-run] loop steam -applaunch ${STEAM_APPID} ${CP2077_ARGS} for ${DURATION_MIN} min (wait ${WAIT_S}s per iter) on DISPLAY=${DISPLAY_NUM}"
        echo "[dry-run] benchmarkResults dir: ${BENCH_RESULTS_DIR}"
        echo "[dry-run] cleanup pattern: pkill -TERM -f '[C]yberpunk2077.exe'"
        echo "[dry-run] sample JSONL -> ${FPS_LOG}:"
        echo '{"ts":"2026-12-31T00:00:00+00:00","elapsed_s":95.0,"iteration":1,"workload":"cp2077_ian","fps":170.0,"low_1pct_fps":112.0,"low_01pct_fps":80.0,"frametime_p99_ms":8.10,"frametime_ms":5.882,"source":"dry-run"}'
    fi
    exit 0
fi

LAYER_ENV=()
if [[ "$VK_LAYER" -eq 1 ]]; then
    LAYER_ENV=(
        "VK_LAYER_PATH=${REPO_DIR}/userspace/vk-forge-present/build"
        "VK_INSTANCE_LAYERS=VK_LAYER_FORGE_present"
        "FORGE_PRESENT_CAPTURE=1"
        "FORGE_PRESENT_SOCK=${PRESENT_SOCK}"
        "FORGE_PRESENT_MAX_FPS=${MAX_FPS}"
        "MANGOHUD=1"
    )
fi

mkdir -p "$(dirname "$FPS_LOG")"
MARKER="$(mktemp)"

START_EPOCH="$(date +%s)"
DURATION_S="$(python3 -c "print(int(round(float('${DURATION_MIN}') * 60.0)))")"
ITER=0

while true; do
    NOW_EPOCH="$(date +%s)"
    ELAPSED_S=$((NOW_EPOCH - START_EPOCH))
    if [[ "$ELAPSED_S" -ge "$DURATION_S" && "$ITER" -gt 0 ]]; then
        break
    fi

    ITER=$((ITER + 1))
    touch "$MARKER"

    if [[ "$QUICK_TEST" -eq 1 ]]; then
        env DISPLAY="$DISPLAY_NUM" "${LAYER_ENV[@]}" timeout "$VKCUBE_S" vkcube --present_mode 2 >/dev/null 2>&1 &
        CHILD_PID=$!
        wait "$CHILD_PID" 2>/dev/null || true
        CHILD_PID=""
        CSV_PATH="$(latest_file_after "/tmp" "vkcube_*.csv" "$MARKER")"
        emit_iteration_json "$ITER" "$(( $(date +%s) - START_EPOCH ))" "vkcube_present_fifo" "" "$CSV_PATH" "240.0"
    else
        # Launch Cyberpunk 2077 benchmark mode and wait for process completion or timeout.
        env DISPLAY="$DISPLAY_NUM" "${LAYER_ENV[@]}" steam -applaunch "$STEAM_APPID" $CP2077_ARGS >/dev/null 2>&1 &
        CHILD_PID=$!
        WAITED=0
        while [[ "$WAITED" -lt "$WAIT_S" ]]; do
            sleep "$POLL_S"
            WAITED=$((WAITED + POLL_S))
            if [[ "$WAITED" -ge 20 ]] && ! pgrep -f '[C]yberpunk2077.exe' >/dev/null 2>&1; then
                break
            fi
        done
        if pgrep -f '[C]yberpunk2077.exe' >/dev/null 2>&1; then
            pkill -TERM -f '[C]yberpunk2077.exe' 2>/dev/null || true
            sleep 3
        fi
        CHILD_PID=""
        SUMMARY_JSON="$(latest_file_after "$BENCH_RESULTS_DIR" "summary.json" "$MARKER")"
        CSV_PATH="$(latest_file_after "$MANGOHUD_DIR" "Cyberpunk2077_*.csv" "$MARKER")"
        emit_iteration_json "$ITER" "$(( $(date +%s) - START_EPOCH ))" "cp2077_ian" "$SUMMARY_JSON" "$CSV_PATH" "0"
    fi
done

echo "Completed ${ITER} soak iteration(s) -> ${FPS_LOG}"
