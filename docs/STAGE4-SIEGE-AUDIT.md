# Stage 4 Siege Audit: `forge-nv-blood`

Status: **`overall: FAIL` (`9 PASS, 1 FAIL, 3 INFO` in `baseline/runs/stage4-siege-final.json`)**; clean-build (`39/39`) and 2-hour local soak passed, with open caveats noted below.

Created by **Ian Miles** and **Antigravity**.

- **Host / Kernel:** `forge` / `7.0.0-44-generic`
- **Blood toolchain at capture:** `blood 0.0.26 (#9278c48e, store vintage #33f2e756)` (post-audit update runs on `blood 0.0.28`)
- **Audit script:** `scripts/stage4-siege-audit.sh`
- **Final JSON report:** `baseline/runs/stage4-siege-final.json`
- **Soak summary:** `baseline/runs/stage4-soak/summary.json`
- **Legal files:** `LICENSE` (MIT, 2026 Ian Miles) and `THIRD_PARTY_NOTICES.md`

## 1. Static, Provenance, and Hygiene Gates (`stage4-siege-final.json`)

| Gate | Status in JSON | Detail |
| --- | --- | --- |
| `blood_toolchain` | PASS | `blood 0.0.26 (#9278c48e, store vintage #33f2e756)` |
| `blood_packages` | PASS | `13/13 PASS, 0 FAIL, 0 MISSING` |
| `no_obinary_refs` | PASS | `0` uncommented `.o_binary` refs in `kernel/` Makefiles/Kbuilds |
| `no_tracked_binaries_or_rm_core` | PASS | `0` tracked binaries or non-MIT/GPL C files under `kernel/` |
| `tracked_linux_glue_c` | INFO | Tracked MIT/Dual-MIT-GPL/Forge-bridge C files under `kernel/nv/` and `kernel/drm/` (`50` `.c` files total as of post-audit count: `47` NVIDIA glue + `3` Forge bridges) |
| `no_guess_tags_gsp_vram` | PASS | `0` `guess:` tags in `kernel/gsp-rpc/*.blood` and `kernel/vram-fifo/*.blood` |
| `elf_static_audit` | PASS | `16/16 PASS, 0 FAIL` (10 `o_shipped_blood`, 4 `ko_linked`, 2 `o_shipped_ogkm_c` with `objtool` `--link` `rc=0`) |
| `userspace_ldd_audit` | PASS | `3/3 PASS` (`forge-nvenc`, `libforge_stream_bridge.so`, `libVkLayer_forge_present.so`: `libc.so.6` and `ld-linux-x86-64.so.2` only) |
| `security_tracked_files` | PASS | `0` secret, tailnet, or local home-path hits across `464` tracked HEAD files |
| `security_git_history` | **FAIL** | `fail_gate_count: 1`. Two pre-sanitization commits (`c9bbbc2b597d` and `08630f017efe`) contain a non-secret macOS home-directory path string; `0` secrets or tailnet hits in history |
| `hygiene_em_dashes_docs` | PASS | `0` em dashes across the 8 checked public docs (`docs/*.md` and `README.md`; note that 4 other tracked markdown files outside that set still had em dashes at `7f8ea2e`) |
| `kernel_config_honesty` | INFO | `CONFIG_KASAN=n`, `CONFIG_LOCKDEP=absent` (`LOCKDEP_SUPPORT=y`, `PROVE_LOCKING=n`), `CONFIG_DEBUG_ATOMIC_SLEEP=n`, `CONFIG_BPF=y`, `CONFIG_FTRACE=y` |
| `suspend_capability_probe` | INFO | `state='freeze mem disk'`, `mem_sleep='s2idle [deep]'`, `rtcwake=/usr/sbin/rtcwake`, `sleep.target=masked` (suspend/resume untested) |

## 2. Clean-Build, Runtime Smoke, and 2-Hour Local Soak

- **Clean build (`scripts/verify-clean-build.sh`):** `39/39 PASS`.
- **Symbol CRCs (`scripts/verify-symvers-crc.py`):** `102/102 PASS`.
- **Runtime smoke (`/tmp/stage4-runtime-smoke.json`, not committed at `7f8ea2e`):** Reported `overall: PASS`, while `forge_smoke` and `verify_forge` were `WARN_OR_FAIL` (not wired into `overall`) because co-resident host services (`llama-server` / `llama.cpp`, `ComfyUI`, `kino-upscaler`, `media-api`) were inactive on Forge (`verify_forge`: `47 PASS, 5 WARN, 13 FAIL`). In addition, the original script ran `dmesg` unprivileged under `kernel.dmesg_restrict=1` (`rc=1`, treating empty output as clean). Both issues are addressed in the post-audit `scripts/stage4-runtime-smoke.sh` fix (privileged kernel log check, fail-closed on `rc != 0`, driver checks separated from host services).
- **2-hour live Forge soak (`baseline/runs/stage4-soak/summary.json`):** **PASS** (`skip_moonlight: true`, local test reader drained `/forge-stream-ring`, no network client)
  - Window: `2026-12-31T18:44:09Z` to `2026-12-31T20:44:09Z` (`7,197.82 s`, `1,417` samples at `5.0 s` interval)
  - Workload: 1 hour at `4K120` settings followed by 1 hour at `4K240` settings (one switch at 60 min), 126 benchmark loops at ~`116 to 119 FPS` (`GPU util` median `68%`, lighter than ~`465 W` standalone local benches)
  - Local drain (`drain-stats.json`): `592,815` frames / `37.98 GB`, `0` sequence gaps, `0` read errors, `0` zero-payload frames (`seq_non_monotonic=125` across 126 session restarts set `ok: false` in `drain-stats.json`; `ring.frames_dropped_slow=0` covers the last session only)
  - Kernel health: `0` Xids, `0` `dmesg` warnings/criticals delta (`warn_delta=0`, `critical_delta=0`)
  - Memory & slabs: static `/proc/modules` image `12,718,080 B` (`0 B` delta; static code/data, does not measure heap); Blood fixed `ref_slab` `34` to `34` (`0` delta, peak `34`); **system-wide `kmalloc` active memory grew `+3.634 MiB/h`** (`208.6 MiB` to `231.8 MiB`, unattributed)
  - Phase stability (Hour 1 to Hour 2): FPS `-0.53%` (`116.48` to `115.86`), p99 `-1.54%` (`9.685 ms` to `9.536 ms`)
  - GPU thermals/power: temp median `58.83 C` (max `64.2 C`), power median `357.54 W` (max `412.68 W`), graphics clock median `2,902 MHz`

## 3. Open Kernel Issue and Post-Audit Fixes (2027-01-01)

- **Open kernel warning (Audit M-4):** `"Flip event timeout on head 0"` appeared in `dmesg` after 3 of 3 loads of the forge-built modules (0 of 3 stock loads), along with one unattributed Xid 109 and `"Idling display engine timed out"`. Resolved after removing the candidate gates: 0 occurrences across 2 clean reloads and a CP2077 gameplay smoke (177.69 FPS, 17,987 flips, 0 Xids/warnings).
- **Code audit fixes shipped after `7f8ea2e`:** Removed silent registry overrides (`InitializeSystemMemoryAllocations=1` default, tuned options opt-in in `tune/forge-tuned.modprobe.conf.example`); removed scanout-export ioctl `0x30` and DRM vblank gate; moved DRM state per-device; unlinked `kernel/modeset-core` and restored all 17 upstream `nvidia-modeset` parameters (`disable_vrr_memclk_switch=false`); switched BAR1 validation to runtime PCI resource, added `BOOT42` GB202 probe guard, and made CPU pinning opt-in (`forge_affinity_cpus` / `forge_ccd1_affinity`); updated `safety/rollback.sh`, `scripts/stage4-runtime-smoke.sh`, and `tools/blood-kbuild/` (Blood `0.0.28`).

## 4. ELF and `objtool` Notes

- All 10 Blood-emitted `o_shipped_blood` artifacts and `kernel/probe/forge_nv_probe.ko` passed with `0` FP/SIMD, `0` negative `%rsp`, `0` TLS, `0` GOTPCREL, `0` `__x86_indirect_thunk_*`, and `objtool` `rc=0`.
- Both `o_shipped_ogkm_c` objects (`kernel/nv/nv-kernel.o_shipped` and `kernel/modeset/nv-modeset-kernel.o_shipped`) passed with `0` FP/SIMD, `0` real red-zone, `0` TLS, `0` GOTPCREL, 13 kernel retpoline thunks (info), and `objtool` `--link` `rc=0`.
- Linked `.ko` modules (`nvidia-drm.ko`, `nvidia-modeset.ko`, `nvidia.ko`) passed with `0` FP/SIMD, `0` real red-zone (1 GCC `smp_mb()` barrier each in `nvidia.ko` and `nvidia-modeset.ko`), `0` TLS, `0` GOTPCREL, and `objtool` `rc=0`.

## 5. Reproduction Command

```bash
./scripts/stage4-siege-audit.sh --json baseline/runs/stage4-siege-final.json
```
