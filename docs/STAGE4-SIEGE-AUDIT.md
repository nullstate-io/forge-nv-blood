# Stage 4 Siege Audit: `forge-nv-blood`

Status: **PASS (final static, hygiene, clean-build, and 2-hour live Forge soak gates recorded)**

- **Host / Kernel:** `forge` / `7.0.0-44-generic`
- **Blood toolchain:** `blood 0.0.26 (#9278c48e, store vintage #33f2e756)`
- **Audit script:** `scripts/stage4-siege-audit.sh`
- **Final JSON report:** `baseline/runs/stage4-siege-final.json`
- **Soak summary:** `baseline/runs/stage4-soak/summary.json`
- **Legal files:** `LICENSE` (MIT, 2026 Ian Miles) and `THIRD_PARTY_NOTICES.md`

## 1. Final Static, Provenance, and Hygiene Gates

| Gate | Status | Detail |
|---|---|---|
| `blood_toolchain` | PASS | `blood 0.0.26 (#9278c48e, store vintage #33f2e756)` |
| `blood_packages` | PASS | `13/13 PASS, 0 FAIL, 0 MISSING` |
| `no_obinary_refs` | PASS | `0` uncommented `.o_binary` refs in `kernel/` Makefiles/Kbuilds |
| `no_tracked_binaries_or_rm_core` | PASS | `0` tracked binaries or non-MIT/GPL C files under `kernel/` |
| `tracked_linux_glue_c` | INFO | `49` tracked MIT/Dual-MIT-GPL/Forge-bridge C files (`SPDX-MIT=29`, `MIT_or_Dual_MIT_GPL=18`, `SPDX-GPL-2.0=2`) |
| `no_guess_tags_gsp_vram` | PASS | `0` `guess:` tags in `kernel/gsp-rpc/*.blood` and `kernel/vram-fifo/*.blood` |
| `elf_static_audit` | PASS | `16/16 PASS, 0 FAIL` (10 `o_shipped_blood`, 4 `ko_linked`, 2 `o_shipped_ogkm_c` with `objtool` `--link` `rc=0`) |
| `userspace_ldd_audit` | PASS | `3/3 PASS` (`forge-nvenc`, `libforge_stream_bridge.so`, `libVkLayer_forge_present.so`: `libc.so.6` and `ld-linux-x86-64.so.2` only) |
| `security_tracked_files` | PASS | `0` secret, tailnet, or `<MAC_HOME>` hits in tracked files (prior `<MAC_HOME>` probe paths in `baseline/runs/tuned-stock/blood-compute.txt` sanitized to `<user-home>`) |
| `security_git_history` | INFO | Historical commits before sanitization held non-secret `<MAC_HOME>` probe strings only (`c9bbbc2b597d` in `baseline/runs/tuned-stock/blood-compute.txt`, `08630f017efe` in earlier draft of this file); `0` secrets or tailnet hits |
| `hygiene_em_dashes_docs` | PASS | `0` em dashes across `docs/*.md` and `README.md` |
| `kernel_config_honesty` | INFO | `CONFIG_KASAN=n`, `CONFIG_LOCKDEP=absent` (`LOCKDEP_SUPPORT=y`, `PROVE_LOCKING=n`), `CONFIG_DEBUG_ATOMIC_SLEEP=n`, `CONFIG_BPF=y`, `CONFIG_FTRACE=y` |
| `suspend_capability_probe` | INFO | `state='freeze mem disk'`, `mem_sleep='s2idle [deep]'`, `rtcwake=/usr/sbin/rtcwake`, `sleep.target=masked` |

## 2. Final Clean-Build and 2-Hour Live Forge Soak

- **Clean build (`verify-clean-build.sh`):** `39/39 PASS`.
- **2-hour live Forge soak (`baseline/runs/stage4-soak/summary.json`):** **PASS**
  - Window: `2026-12-31T18:44:09Z` to `2026-12-31T20:44:09Z` (`7,197.82 s`, `1,417` samples at `5.0 s` interval)
  - Throughput: `592,815` frames / `37.98 GB` streamed (`4K120_10bit_HDR_AV1` phase 1, `4K240_10bit_HDR_AV1` phase 2)
  - Errors and drops: `0` sequence gaps, `0` errors, `0` slow drops
  - Kernel health: `0` Xids, `0` dmesg warnings/criticals delta (`warn_delta=0`, `critical_delta=0`)
  - Memory and slabs: `0 B` kernel RSS delta (`12,718,080` to `12,718,080` B), `0` `ref_slab` delta (`34` to `34`, peak `34`)
  - Phase stability (Hour 1 to Hour 2): FPS `-0.53%` (`116.48` to `115.86`), p99 `-1.54%` (`9.685 ms` to `9.536 ms`)
  - GPU thermals/power: temp median `58.83 C` (max `64.2 C`), power median `357.54 W` (max `412.68 W`), graphics clock median `2,902 MHz`

## 3. Baseline vs Final Delta

Initial baseline (`2026-12-31T16:51:52Z`, `/tmp/stage4-audit-initial.json`) captured:
- `blood_packages`: `9/13 PASS` (improved to `13/13 PASS`)
- `no_obinary_refs`: `2` Kbuild `.o_binary` refs (reduced to `0`)
- `no_guess_tags_gsp_vram`: `25` `guess:` tags (reduced to `0`)
- `elf_static_audit`: `8/11 PASS` before OGKM classifier refinement (now `16/16 PASS`)
- `security_tracked_files`: `3` `<MAC_HOME>` probe paths (sanitized to `0`)

## 4. ELF and `objtool` Notes

- All 10 Blood-emitted `o_shipped_blood` artifacts and `kernel/probe/forge_nv_probe.ko` passed strictly with `0` FP/SIMD, `0` negative `%rsp`, `0` TLS, `0` GOTPCREL, `0` `__x86_indirect_thunk_*`, and `objtool` `rc=0`.
- Both `o_shipped_ogkm_c` objects (`kernel/nv/nv-kernel.o_shipped` and `kernel/modeset/nv-modeset-kernel.o_shipped`) passed with `0` FP/SIMD, `0` real red-zone, `0` TLS, `0` GOTPCREL, 13 kernel retpoline thunks (info), and `objtool` `--link` `rc=0`.
- Linked NVIDIA `.ko` modules (`nvidia-drm.ko`, `nvidia-modeset.ko`, `nvidia.ko`) passed with `0` FP/SIMD, `0` real red-zone (1 `lock addl $0x0,-0x4(%rsp)` GCC `smp_mb()` barrier each in `nvidia.ko` and `nvidia-modeset.ko`), `0` TLS, `0` GOTPCREL, kernel retpoline thunks (info), and `objtool` `rc=0`.

## 5. Reproduction Command

```bash
./scripts/stage4-siege-audit.sh --json baseline/runs/stage4-siege-final.json
```
