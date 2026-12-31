# Stage 4 Siege Audit: `forge-nv-blood`

Status: **DRAFT (initial baseline captured; awaiting Stage 2B + 3 + 4 live runs)**

- **Baseline run:** `2026-12-31T16:51:52Z`
- **Host / Kernel:** `forge` / `7.0.0-44-generic`
- **Blood toolchain:** `blood 0.0.26 (#9278c48e, store vintage #33f2e756)`
- **Audit script:** `scripts/stage4-siege-audit.sh`
- **Initial JSON report:** `/tmp/stage4-audit-initial.json`

## 1. Initial Baseline Static & Hygiene Gates

| Gate | Baseline Status | Detail |
|---|---|---|
| `blood_toolchain` | PASS | `blood 0.0.26 (#9278c48e, store vintage #33f2e756)` |
| `blood_packages` | FAIL | `9/13 PASS, 4 FAIL, 0 MISSING` (see section 2) |
| `no_obinary_refs` | FAIL | 2 uncommented `.o_binary` refs: `kernel/modeset/Kbuild:15`, `kernel/nv/Kbuild:41` |
| `no_tracked_nv_c_or_bin` | FAIL | 47 tracked non-`forge_nv_*` C/binary files under `kernel/` |
| `no_guess_tags_gsp_vram` | FAIL | 25 `guess:` tags (`gsp-rpc`: 8, `vram-fifo`: 17) |
| `elf_static_audit` | FAIL | 8/11 PASS; all 6 `.o_shipped` + `forge_nv_probe.ko` PASS; 3 `.ko` modules have retpoline thunks and 1 `smp_mb()` (`lock addl $0x0,-0x4(%rsp)`) each in `nvidia.ko` / `nvidia-modeset.ko` |
| `userspace_ldd_audit` | PASS | `forge-nvenc`, `libVkLayer_forge_present.so`: `libc.so.6` + `ld-linux-x86-64.so.2` only |
| `security_tracked_files` | FAIL | 3 hits of `/Users/nullstate` in `baseline/runs/tuned-stock/blood-compute.txt` (lines 30, 31, 34); 0 secret/tailnet hits |
| `security_git_history` | FAIL | 1 unique hit (`c9bbbc2b597d`, `baseline/runs/tuned-stock/blood-compute.txt`, `/Users/nullstate`); 0 secret/tailnet hits |
| `hygiene_em_dashes_docs` | PASS | 0 em dashes in `docs/*.md` and `README.md` |
| `kernel_config_honesty` | INFO | `CONFIG_KASAN=n`, `CONFIG_LOCKDEP=absent` (`LOCKDEP_SUPPORT=y`, `PROVE_LOCKING=n`), `CONFIG_DEBUG_ATOMIC_SLEEP=n`, `CONFIG_BPF=y`, `CONFIG_FTRACE=y` |
| `suspend_capability_probe` | INFO | `state='freeze mem disk'`, `mem_sleep='s2idle [deep]'`, `rtcwake=/usr/sbin/rtcwake`, `sleep.target=masked` |

## 2. Blood Package Matrix (Baseline)

| Package | Status | check | lint | test | Notes |
|---|---|---|---|---|---|
| `kernel/core` | PASS | rc=0 | rc=0 | rc=0 | 9.9 ms self-profile |
| `kernel/nv-core` | PASS | rc=0 | rc=0 | rc=0 | 115.9 ms self-profile |
| `kernel/nv-stubs` | PASS | rc=0 | rc=0 | rc=0 | 62.9 ms self-profile |
| `kernel/drm-core` | PASS | rc=0 | rc=0 | rc=0 | 116.3 ms self-profile |
| `kernel/gsp-rpc` | PASS | rc=0 | rc=0 | rc=0 | 136.7 ms self-profile (8 `guess:` tags) |
| `kernel/vram-fifo` | PASS | rc=0 | rc=0 | rc=0 | 248.7 ms self-profile (17 `guess:` tags) |
| `kernel/modeset-core` | FAIL | rc=0 | rc=0 | rc=2 | 0 tests listed (in flight) |
| `kernel/probe-cli` | FAIL | rc=0 | rc=0 | rc=2 | 0 tests listed |
| `kernel/drm-cli` | PASS | rc=0 | rc=0 | rc=0 | 127.1 ms self-profile |
| `tools/blood-kbuild` | PASS | rc=0 | rc=0 | rc=0 | 2.0 ms self-profile |
| `userspace/vk-forge-present` | PASS | rc=0 | rc=0 | rc=0 | 257.0 ms self-profile |
| `userspace/forge-nvenc` | FAIL | rc=0 | rc=1 | rc=0 | `unwired_export` warnings + `empty_catch_swallow` (`main.blood:70`) |
| `userspace/forge-stream` | FAIL | rc=1 | rc=1 | rc=2 | missing `needs { std.Unsafe }` at `ring.blood:440:5` (in flight) |

## 3. ELF / objtool Notes (Baseline)

All Blood-emitted `.o_shipped` artifacts and `kernel/probe/forge_nv_probe.ko` passed with 0 FP/SIMD, 0 red-zone, 0 TLS, 0 GOTPCREL, 0 `__x86_indirect_thunk_*`, and `objtool` rc=0.

Linked NVIDIA `.ko` modules:
- `kernel/drm/nvidia-drm.ko`: 4 `__x86_indirect_thunk_*` symbols, 0 red-zone, `objtool` PASS.
- `kernel/modeset/nvidia-modeset.ko`: 13 `__x86_indirect_thunk_*` symbols, 1 `lock addl $0x0,-0x4(%rsp)` (`smp_mb()` C kernel barrier, not red-zone), `objtool` PASS.
- `kernel/nv/nvidia.ko`: 13 `__x86_indirect_thunk_*` symbols, 1 `lock addl $0x0,-0x4(%rsp)` (`smp_mb()` C kernel barrier, not red-zone), `objtool` PASS.

## 4. Tooling & Smoke Probes (Read-Only)

- `forge-smoke.py`: `/opt/forge/bench/forge-smoke.py` verified (`--no-vram --timeout 3 --format text`). `forged`, `forged-state`, `aquinas` PASS; `comfyui`, `media-api`, `llama-server`, `kino-upscaler` down during baseline.
- `blood-compute`: `/home/ian/work/blood/blood-compute/bin/helios-ultra` and `blood-serve` `--help` and `helios-ultra profiles` verified (5 hardware profiles including `5090-32GB`).
- `safety/swap-stage2a.sh status`: read-only check healthy; stock `nvidia` 620.70.10 loaded, `HDMI-0 3840x2160@240Hz ColorSpace=1`, 8 MSI-X vectors pinned to CPUs 8-15.

## 5. Live Stage 2B + 3 + 4 Verification (TBD)

- [ ] Stage 2B module swap & display bring-up (`swap-stage2a.sh status`, `dmesg` clean, no taint regressions beyond unsigned OOT)
- [ ] Stage 3 `vk-forge-present` + `forge-nvenc` + `forge-stream` live capture/encode/zero-copy smoke
- [ ] `forge-smoke.py --require-gpu` live run
- [ ] `blood-compute` live CUDA/VRAM smoke on RTX 5090
- [ ] Suspend/resume decision (note: `sleep.target` is currently masked on Forge)
- [ ] Final `scripts/stage4-siege-audit.sh --json /tmp/stage4-audit-final.json --md /tmp/stage4-audit-final.md`

## 6. Repro Command

```bash
./scripts/stage4-siege-audit.sh --json /tmp/stage4-audit-final.json --md /tmp/stage4-audit-final.md
```
