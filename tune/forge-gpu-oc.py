#!/usr/bin/env python3
"""Opt-in RTX 5090 (Blackwell) P0 clock tuning via libnvidia-ml.so.1.

Strictly opt-in and ephemeral (resets on reboot or --reset).
Clamps offsets to safe ranges: core in [-500, +400] MHz, mem in [-1000, +3000] MHz.
"""
from __future__ import annotations

import argparse
import ctypes
import sys

CORE_MIN, CORE_MAX = -500, 400
MEM_MIN, MEM_MAX = -1000, 3000
LOCK_MIN_FLOOR, LOCK_MAX_CEIL = 1500, 3500
NVML_CLK_GRAPHICS = 0
NVML_CLK_MEM = 2
NVML_PSTATE_0 = 0


class NvmlClockOffset(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("pstate", ctypes.c_uint32),
        ("clockOffsetMHz", ctypes.c_int32),
        ("minClockOffsetMHz", ctypes.c_int32),
        ("maxClockOffsetMHz", ctypes.c_int32),
    ]


OFFSET_VER = (1 << 24) | ctypes.sizeof(NvmlClockOffset)


def load_nvml():
    nvml = ctypes.CDLL("libnvidia-ml.so.1")
    rc = nvml.nvmlInit_v2()
    if rc != 0:
        raise RuntimeError(f"nvmlInit_v2 failed: rc={rc}")
    handle = ctypes.c_void_p()
    rc = nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle))
    if rc != 0:
        nvml.nvmlShutdown()
        raise RuntimeError(f"nvmlDeviceGetHandleByIndex_v2 failed: rc={rc}")
    return nvml, handle


def get_offset(nvml, handle, clk_type: int) -> NvmlClockOffset:
    co = NvmlClockOffset(version=OFFSET_VER, type=clk_type, pstate=NVML_PSTATE_0)
    rc = nvml.nvmlDeviceGetClockOffsets(handle, ctypes.byref(co))
    if rc != 0:
        raise RuntimeError(f"nvmlDeviceGetClockOffsets(type={clk_type}) failed: rc={rc}")
    return co


def set_offset(nvml, handle, clk_type: int, mhz: int) -> None:
    co = NvmlClockOffset(version=OFFSET_VER, type=clk_type, pstate=NVML_PSTATE_0, clockOffsetMHz=int(mhz))
    rc = nvml.nvmlDeviceSetClockOffsets(handle, ctypes.byref(co))
    if rc != 0:
        raise RuntimeError(f"nvmlDeviceSetClockOffsets(type={clk_type}, mhz={mhz}) failed: rc={rc}")


def print_status(nvml, handle) -> None:
    g = get_offset(nvml, handle, NVML_CLK_GRAPHICS)
    m = get_offset(nvml, handle, NVML_CLK_MEM)
    print(f"core_offset_mhz={g.clockOffsetMHz} range=[{g.minClockOffsetMHz},{g.maxClockOffsetMHz}]")
    print(f"mem_offset_mhz={m.clockOffsetMHz} range=[{m.minClockOffsetMHz},{m.maxClockOffsetMHz}]")


def main() -> int:
    ap = argparse.ArgumentParser(description="Opt-in RTX 5090 NVML clock tuning")
    ap.add_argument("--status", action="store_true", help="Print current P0 clock offsets")
    ap.add_argument("--core", type=int, default=None, help=f"P0 graphics offset MHz ({CORE_MIN}..{CORE_MAX})")
    ap.add_argument("--mem", type=int, default=None, help=f"P0 memory offset MHz ({MEM_MIN}..{MEM_MAX})")
    ap.add_argument("--lock-min", type=int, default=None, help=f"Lock min GPU clock MHz ({LOCK_MIN_FLOOR}..{LOCK_MAX_CEIL}, max=3500)")
    ap.add_argument("--reset", action="store_true", help="Reset offsets and locked clocks to stock defaults")
    args = ap.parse_args()

    if args.core is not None and not (CORE_MIN <= args.core <= CORE_MAX):
        print(f"Refusing --core {args.core}: outside safe clamp [{CORE_MIN}, {CORE_MAX}]", file=sys.stderr)
        return 2
    if args.mem is not None and not (MEM_MIN <= args.mem <= MEM_MAX):
        print(f"Refusing --mem {args.mem}: outside safe clamp [{MEM_MIN}, {MEM_MAX}]", file=sys.stderr)
        return 2
    if args.lock_min is not None and not (LOCK_MIN_FLOOR <= args.lock_min <= LOCK_MAX_CEIL):
        print(f"Refusing --lock-min {args.lock_min}: outside safe clamp [{LOCK_MIN_FLOOR}, {LOCK_MAX_CEIL}]", file=sys.stderr)
        return 2

    nvml, handle = load_nvml()
    try:
        if args.reset:
            set_offset(nvml, handle, NVML_CLK_GRAPHICS, 0)
            set_offset(nvml, handle, NVML_CLK_MEM, 0)
            rc = nvml.nvmlDeviceResetGpuLockedClocks(handle)
            if rc != 0:
                print(f"warning: nvmlDeviceResetGpuLockedClocks rc={rc}", file=sys.stderr)
            print_status(nvml, handle)
            return 0
        if args.core is not None:
            set_offset(nvml, handle, NVML_CLK_GRAPHICS, args.core)
        if args.mem is not None:
            set_offset(nvml, handle, NVML_CLK_MEM, args.mem)
        if args.lock_min is not None:
            rc = nvml.nvmlDeviceSetGpuLockedClocks(handle, int(args.lock_min), 3500)
            if rc != 0:
                raise RuntimeError(f"nvmlDeviceSetGpuLockedClocks failed: rc={rc}")
        print_status(nvml, handle)
        return 0
    finally:
        nvml.nvmlShutdown()


if __name__ == "__main__":
    raise SystemExit(main())
