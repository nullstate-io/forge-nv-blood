#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$REPO/safety/stock-manifest.json"
python3 - "$OUT" << "PYEOF"
import hashlib, json, os, pathlib, subprocess, sys, datetime

def sha256(path):
    p = pathlib.Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def run(cmd):
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    return r.stdout.strip()

manifest = {
    "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "kernel": run("uname -r"),
    "cmdline": pathlib.Path("/proc/cmdline").read_text().strip(),
    "files": {},
    "nvidia_params": {},
    "nvidia_drm_params": {},
    "irq_affinities": {},
    "services": {},
    "power_limit_w": run("nvidia-smi --query-gpu=enforced.power.limit --format=csv,noheader,nounits"),
    "persistence_mode": run("nvidia-smi --query-gpu=persistence_mode --format=csv,noheader"),
    "xorg_current_mode": run("DISPLAY=:0 xrandr --current 2>/dev/null | grep \"\\*\" | head -1"),
    "amd_x3d_mode": run("cat /sys/bus/platform/drivers/amd_x3d_vcache/AMDI0101:00/amd_x3d_mode 2>/dev/null"),
    "sysctls": {},
}

paths = [
    "/boot/vmlinuz-7.0.0-44-generic",
    "/boot/initrd.img-7.0.0-44-generic",
    "/etc/forge/sunshine.conf",
]
for d in ["/lib/modules/7.0.0-44-generic/updates/dkms", "/etc/modprobe.d", "/etc/X11/xorg.conf.d"]:
    dp = pathlib.Path(d)
    if dp.is_dir():
        for f in sorted(dp.iterdir()):
            if f.is_file() and (d != "/lib/modules/7.0.0-44-generic/updates/dkms" or f.name.startswith("nvidia")):
                paths.append(str(f))
for p in paths:
    if os.path.exists(p):
        manifest["files"][p] = sha256(p)

pfile = pathlib.Path("/proc/driver/nvidia/params")
if pfile.exists():
    for line in pfile.read_text().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            manifest["nvidia_params"][k.strip()] = v.strip()

dparam = pathlib.Path("/sys/module/nvidia_drm/parameters")
if dparam.is_dir():
    for f in sorted(dparam.iterdir()):
        if f.is_file():
            manifest["nvidia_drm_params"][f.name] = f.read_text().strip()

for line in pathlib.Path("/proc/interrupts").read_text().splitlines():
    if "nvidia" in line.lower():
        irq = line.split(":", 1)[0].strip()
        aff = pathlib.Path(f"/proc/irq/{irq}/smp_affinity_list")
        eff = pathlib.Path(f"/proc/irq/{irq}/effective_affinity_list")
        manifest["irq_affinities"][irq] = {
            "smp_affinity_list": aff.read_text().strip() if aff.exists() else None,
            "effective_affinity_list": eff.read_text().strip() if eff.exists() else None,
        }

for svc in ["forged", "forge-blood-serve", "forge-media-api", "forge-sunshine", "irqbalance"]:
    manifest["services"][svc] = {
        "active": run(f"systemctl is-active {svc} 2>/dev/null || true"),
        "enabled": run(f"systemctl is-enabled {svc} 2>/dev/null || true"),
    }

for sc in [
    "kernel.panic",
    "kernel.panic_on_oops",
    "kernel.watchdog",
    "kernel.nmi_watchdog",
    "kernel.hardlockup_panic",
    "kernel.softlockup_panic",
    "kernel.hung_task_timeout_secs",
    "kernel.hung_task_panic",
]:
    manifest["sysctls"][sc] = run(f"sysctl -n {sc} 2>/dev/null || true")

out = pathlib.Path(sys.argv[1])
out.write_text(json.dumps(manifest, indent=2) + "\n")
print(f"Wrote {out} ({len(manifest['files'])} files)")
PYEOF
