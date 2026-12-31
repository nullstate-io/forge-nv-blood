#!/usr/bin/env python3
"""Parse Moonlight client stderr/stdout logs into structured JSON.

Supports summary JSON as well as outputs compatible with
baseline/runs/*/cp2077_ian_stream/stream-telemetry.json and mode-probes.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

HIGHLIGHT_RE = re.compile(
    r"(Video bitrate:|Frame 0:.*size |bitdepth\s+\d+|decode get format:|"
    r"Video decode unit queue overflow|doesn't support HDR|HDR.*(enabled|active|disabled|fallback)|"
    r"Frames? (received|dropped)|Average (network|decoding|frame queue|rendering)|"
    r"Minimum decoding|Maximum decoding|Video stream|Quit event received|codec:)",
    re.IGNORECASE,
)


def parse_moonlight_text(text: str) -> dict[str, Any]:
    """Extract streaming metrics, codec, geometry, bitdepth, and HDR state."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    highlights: list[str] = []

    codec: str | None = None
    best_pixels = 0
    width: int | None = None
    height: int | None = None
    bitdepth: int | None = None
    fps: float | None = None
    bitrate_kbps: int | None = None
    frames_received: int | None = None
    net_drop_pct: float | None = None
    jitter_drop_pct: float | None = None
    net_latency_ms: float | None = None
    net_variance_ms: float | None = None
    decode_avg_ms: float | None = None
    decode_min_ms: float | None = None
    decode_max_ms: float | None = None
    queue_delay_ms: float | None = None
    render_ms: float | None = None
    queue_overflows = 0
    hdr_unsupported_warning = False
    hdr_signal_seen = False

    for ln in lines:
        if HIGHLIGHT_RE.search(ln):
            highlights.append(ln)

        if "Video decode unit queue overflow" in ln:
            queue_overflows += 1

        if re.search(r"doesn't support HDR|HDR is not supported", ln, re.IGNORECASE):
            hdr_unsupported_warning = True

        if re.search(r"(HDR10|smpte2084|bt2020|PQ|HDR\s*(enabled|active|mode:\s*on|streaming enabled))", ln, re.IGNORECASE):
            hdr_signal_seen = True

        # Codec detection.
        m_ff_codec = re.search(r"FFmpeg:\s*\[(av1|hevc|h265|h264)", ln, re.IGNORECASE)
        if m_ff_codec:
            raw_c = m_ff_codec.group(1).lower()
            codec = "hevc" if raw_c == "h265" else raw_c
        else:
            m_codec = re.search(r"\bcodec[:=]\s*(av1|hevc|h\.?265|h\.?264)\b", ln, re.IGNORECASE)
            if m_codec:
                raw_c = m_codec.group(1).lower().replace(".", "")
                codec = "hevc" if raw_c == "h265" else raw_c
            elif re.search(r"\b(AV1)\s+decode get format", ln, re.IGNORECASE):
                codec = "av1"
            elif re.search(r"\b(HEVC|H\.?265)\s+decode get format", ln, re.IGNORECASE):
                codec = "hevc"
            elif re.search(r"\b(H\.?264)\s+decode get format", ln, re.IGNORECASE):
                codec = "h264"

        # FFmpeg Frame 0 line (prefer largest resolution so handshake 1280x720 is replaced by 3840x2160).
        m_frame0 = re.search(
            r"size\s+(\d+)x(\d+).*?bitdepth\s+(\d+)",
            ln,
            re.IGNORECASE,
        )
        if m_frame0:
            w, h, bd = int(m_frame0.group(1)), int(m_frame0.group(2)), int(m_frame0.group(3))
            px = w * h
            if px >= best_pixels:
                best_pixels = px
                width, height, bitdepth = w, h, bd
        else:
            m_res = re.search(r"\b(\d{3,5})x(\d{3,5})(?:\s*@?\s*(\d+(?:\.\d+)?)\s*(?:fps|hz)|x(\d+))\b", ln, re.IGNORECASE)
            if m_res:
                w, h = int(m_res.group(1)), int(m_res.group(2))
                px = w * h
                if px >= best_pixels:
                    best_pixels = px
                    width, height = w, h
                fps_raw = m_res.group(3) or m_res.group(4)
                if fps_raw:
                    fps = float(fps_raw)
            m_bd = re.search(r"\bbitdepth\s+(\d+)\b", ln, re.IGNORECASE)
            if m_bd:
                bitdepth = int(m_bd.group(1))
            elif re.search(r"\b(10-bit|main\s*10|p010|yuv420p10)\b", ln, re.IGNORECASE):
                bitdepth = 10

        m_fps = re.search(r"\b(\d+(?:\.\d+)?)\s*fps\b", ln, re.IGNORECASE)
        if m_fps and fps is None:
            fps = float(m_fps.group(1))

        m_br = re.search(r"Video bitrate:\s*(\d+)\s*kbps", ln, re.IGNORECASE)
        if m_br:
            bitrate_kbps = int(m_br.group(1))

        m_recv = re.search(r"(?:Total\s+)?Frames?\s+received[:\s]+(\d+)", ln, re.IGNORECASE)
        if m_recv:
            frames_received = int(m_recv.group(1))

        m_net_drop = re.search(r"Frames dropped by your network connection:\s*([0-9.]+)%", ln, re.IGNORECASE)
        if m_net_drop:
            net_drop_pct = float(m_net_drop.group(1))

        m_jit_drop = re.search(r"Frames dropped due to network jitter:\s*([0-9.]+)%", ln, re.IGNORECASE)
        if m_jit_drop:
            jitter_drop_pct = float(m_jit_drop.group(1))

        m_lat = re.search(
            r"Average network latency:\s*([0-9.]+)\s*ms(?:\s*\(variance:\s*([0-9.]+)\s*ms\))?",
            ln,
            re.IGNORECASE,
        )
        if m_lat:
            net_latency_ms = float(m_lat.group(1))
            if m_lat.group(2) is not None:
                net_variance_ms = float(m_lat.group(2))

        m_dec_avg = re.search(r"Average decoding time:\s*([0-9.]+)\s*ms", ln, re.IGNORECASE)
        if m_dec_avg:
            decode_avg_ms = float(m_dec_avg.group(1))

        m_dec_min = re.search(r"(?:Minimum|Min)\s+decoding time:\s*([0-9.]+)\s*ms", ln, re.IGNORECASE)
        if m_dec_min:
            decode_min_ms = float(m_dec_min.group(1))

        m_dec_max = re.search(r"(?:Maximum|Max)\s+decoding time:\s*([0-9.]+)\s*ms", ln, re.IGNORECASE)
        if m_dec_max:
            decode_max_ms = float(m_dec_max.group(1))

        m_q = re.search(r"Average frame queue delay:\s*([0-9.]+)\s*ms", ln, re.IGNORECASE)
        if m_q:
            queue_delay_ms = float(m_q.group(1))

        m_ren = re.search(r"Average rendering time.*?:\s*([0-9.]+)\s*ms", ln, re.IGNORECASE)
        if m_ren:
            render_ms = float(m_ren.group(1))

    hdr_active = bool((bitdepth == 10 or hdr_signal_seen) and not hdr_unsupported_warning)
    if bitdepth == 8:
        hdr_active = False

    resolution = f"{width}x{height}" if (width and height) else None
    return {
        "codec": codec,
        "resolution": resolution,
        "width": width,
        "height": height,
        "fps": fps,
        "bitrate_kbps": bitrate_kbps,
        "bitdepth": bitdepth,
        "hdr_active": hdr_active,
        "hdr_unsupported_warning": hdr_unsupported_warning,
        "frames_received": frames_received,
        "dropped_network_pct": net_drop_pct,
        "dropped_jitter_pct": jitter_drop_pct,
        "network_latency_ms": net_latency_ms,
        "network_variance_ms": net_variance_ms,
        "decode_avg_ms": decode_avg_ms,
        "decode_min_ms": decode_min_ms,
        "decode_max_ms": decode_max_ms,
        "queue_delay_ms": queue_delay_ms,
        "render_ms": render_ms,
        "queue_overflows": queue_overflows,
        "highlights": highlights,
    }


def format_output(
    parsed: dict[str, Any],
    fmt: str,
    label: str,
    mode: str,
    log_ref: str,
    forge_smi: str,
) -> dict[str, Any]:
    if fmt == "stream-telemetry":
        return {
            "label": label,
            "mode": mode,
            "moonlight_log": log_ref,
            "moonlight_stats": parsed["highlights"],
            "parsed": {k: v for k, v in parsed.items() if k != "highlights"},
            "sunshine_setpriority_warnings": 0,
            "sunshine_highlights": [],
        }
    if fmt == "mode-probe":
        return {
            "label": label,
            "probes": [
                {
                    "mode": mode,
                    "forge_smi": forge_smi,
                    "moonlight_log": log_ref,
                    "highlights": parsed["highlights"],
                    "parsed": {k: v for k, v in parsed.items() if k != "highlights"},
                }
            ],
        }
    return parsed


def run_self_test() -> int:
    # 1. Stage 2A AV1 8-bit fallback log.
    s2a_log = "\n".join([
        "00:00:01 - SDL Info (0): Video bitrate: 80000 kbps",
        "00:00:01 - FFmpeg: [av1 @ 0x7c] Frame 0:  size 1280x720  upscaled 1280  render 1280x720  subsample 2x2  bitdepth 8  tiles 1x1.",
        "00:00:01 - Qt Warning: Your host PC doesn't support HDR streaming.",
        "00:00:03 - SDL Info (0): Video decode unit queue overflow",
        "00:00:04 - FFmpeg: [av1 @ 0x7c] Frame 0:  size 3840x2160  upscaled 3840  render 3840x2160  subsample 2x2  bitdepth 8  tiles 2x1.",
        "Frames dropped by your network connection: 0.00%",
        "Frames dropped due to network jitter: 1.51%",
        "Average network latency: 1 ms (variance: 0 ms)",
        "Average decoding time: 3.36 ms",
        "Average frame queue delay: 9.90 ms",
        "Average rendering time (including monitor V-sync latency): 0.23 ms",
    ])
    p1 = parse_moonlight_text(s2a_log)
    assert p1["codec"] == "av1"
    assert p1["resolution"] == "3840x2160"
    assert p1["bitdepth"] == 8
    assert p1["hdr_active"] is False
    assert p1["hdr_unsupported_warning"] is True
    assert p1["queue_overflows"] == 1
    assert p1["dropped_jitter_pct"] == 1.51
    assert p1["decode_avg_ms"] == 3.36
    assert p1["queue_delay_ms"] == 9.90
    assert p1["render_ms"] == 0.23

    # 2. Stage 3/4 AV1 10-bit HDR active log with min/max decode and frames received.
    hdr_log = "\n".join([
        "00:00:00 - SDL Info (0): Video stream: 3840x2160 120 FPS (codec: AV1)",
        "00:00:01 - SDL Info (0): Video bitrate: 100000 kbps",
        "00:00:01 - FFmpeg: [av1 @ 0x1] Frame 0:  size 1280x720  upscaled 1280  render 1280x720  subsample 2x2  bitdepth 8  tiles 1x1.",
        "00:00:02 - FFmpeg: [av1 @ 0x1] Frame 0:  size 3840x2160  upscaled 3840  render 3840x2160  subsample 2x2  bitdepth 10  tiles 2x1.",
        "Total frames received: 7200",
        "Frames dropped by your network connection: 0.00%",
        "Frames dropped due to network jitter: 0.12%",
        "Average network latency: 1 ms (variance: 0 ms)",
        "Minimum decoding time: 1.80 ms",
        "Average decoding time: 2.45 ms",
        "Maximum decoding time: 4.10 ms",
        "Average frame queue delay: 3.10 ms",
        "Average rendering time (including monitor V-sync latency): 0.18 ms",
    ])
    p2 = parse_moonlight_text(hdr_log)
    assert p2["codec"] == "av1"
    assert p2["resolution"] == "3840x2160"
    assert p2["fps"] == 120.0
    assert p2["bitdepth"] == 10
    assert p2["hdr_active"] is True
    assert p2["frames_received"] == 7200
    assert p2["decode_min_ms"] == 1.80
    assert p2["decode_max_ms"] == 4.10
    assert p2["queue_overflows"] == 0

    # 3. HEVC 10-bit HDR and wrapper formats.
    hevc_log = "FFmpeg: [hevc @ 0x2] Frame 0: size 3840x2160 upscaled 3840 render 3840x2160 subsample 2x2 bitdepth 10\n"
    p3 = parse_moonlight_text(hevc_log)
    assert p3["codec"] == "hevc" and p3["bitdepth"] == 10 and p3["hdr_active"] is True

    st = format_output(p2, "stream-telemetry", "final", "4K120_AV1_10bit_HDR", "moonlight.log", "")
    assert st["label"] == "final" and isinstance(st["moonlight_stats"], list)
    mp = format_output(p2, "mode-probe", "final", "4K120_AV1_10bit_HDR", "moonlight.log", "16 %, 3 %, 95.0 W")
    assert mp["probes"][0]["parsed"]["hdr_active"] is True

    print("parse-moonlight-log.py self-test: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Parse Moonlight client logs into structured JSON")
    ap.add_argument("log_file", nargs="?", default="-", help="Log file path or '-' for stdin")
    ap.add_argument("--format", choices=("summary", "stream-telemetry", "mode-probe"), default="summary")
    ap.add_argument("--label", default="final")
    ap.add_argument("--mode", default="")
    ap.add_argument("--forge-smi", default="")
    ap.add_argument("--out", default="", help="Optional output JSON path (default stdout)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if args.log_file == "-":
        text = sys.stdin.read()
        log_ref = "stdin"
    else:
        log_path = Path(args.log_file)
        text = log_path.read_text(errors="replace")
        log_ref = str(log_path)

    parsed = parse_moonlight_text(text)
    out_obj = format_output(parsed, args.format, args.label, args.mode, log_ref, args.forge_smi)
    rendered = json.dumps(out_obj, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered)
        print(f"Wrote {out_path}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
