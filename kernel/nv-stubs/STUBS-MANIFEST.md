# Dead Ballast Stubs Manifest (`forge_nv_dead_stubs`)

Generated from `/usr/src/nvidia-620.70.10/nvidia/` and `nm -u /usr/src/nvidia-620.70.10/nvidia/nv-kernel.o_binary`.

## Summary

- **Eliminated C files:** 34 (14 SPDM + 2 NVLink + 3 NVSwitch + 15 Tegra/SoC/Misc)
- **Total NVIDIA C LOC eliminated:** 14,732
- **Total Blood stubs emitted:** 169 (`142` from `nv-kernel.o_binary` + `27` called by kept C files)
- **Kept C files:** 27 core desktop RTX 5090 files (`nv.c`, `nv-pci.c`, `os-interface.c`, etc.)
- **Kept symbols NOT stubbed:**
  - 6 core OS/printf symbols also called inside dead files: `nv_printf`, `os_acquire_mutex`, `os_alloc_mutex`, `os_free_mutex`, `os_mem_set`, `os_release_mutex` (defined in kept `os-interface.c`)
  - 13 Linux kernel retpoline thunks: `__x86_indirect_thunk_{rax,rbx,rcx,rdx,rsi,r8..r15}`
  - 277 remaining `nv-kernel.o_binary` undefined symbols defined in the 27 kept C files

## Notes on the 34-file exact set vs. the 31-file estimate

The initial brief listed 14 SPDM + 5 NVSwitch/NVLink + 15 named Tegra/SoC/misc files (`14 + 5 + 15 = 34` files, `14,732` LOC). All 34 are confirmed dead on a single RTX 5090 (GB202) x86_64 desktop workstation:
- `libspdm_hkdf.c` (158 LOC) and `libspdm_shash.c` (181 LOC) export 0 symbols needed by `nv-kernel.o_binary` or kept C files (pure internal helpers).
- `nvlink_caps.c` (148 LOC), `procfs_nvswitch.c` (212 LOC), `i2c_nvswitch.c` (351 LOC), `nv-dsi-parse-panel-props.c` (1,014 LOC), `nv-platform-pm.c` (118 LOC), `nv-cray.c` (217 LOC), `nv-tegra-clk.c` (1,456 LOC), `nv-rsync.c` (161 LOC), `nv-caps-imex.c` (240 LOC) export 0 symbols to `nv-kernel.o_binary`, and the subset called by kept C files (`nvlink_cap_acquire`, `nv_cray`, `nv_tegra_clk`, `nv_rsync`, `nv_caps_imex`) are stubbed cleanly here.
- Zero `EXPORT_SYMBOL` directives exist in any of the 34 dead files.

## Eliminated C Files (34)

| File | Category | LOC | `nv-kernel.o_binary` Syms | Kept-C-File Syms |
|---|---|---:|---:|---:|
| `libspdm_aead.c` | SPDM | 481 | 4 | 0 |
| `libspdm_aead_aes_gcm.c` | SPDM | 117 | 2 | 0 |
| `libspdm_ec.c` | SPDM | 142 | 4 | 0 |
| `libspdm_ecc.c` | SPDM | 409 | 2 | 0 |
| `libspdm_hkdf.c` | SPDM | 158 | 0 | 0 |
| `libspdm_hkdf_sha.c` | SPDM | 63 | 4 | 0 |
| `libspdm_hmac_sha.c` | SPDM | 197 | 14 | 0 |
| `libspdm_internal_crypt_lib.c` | SPDM | 49 | 1 | 0 |
| `libspdm_rand.c` | SPDM | 31 | 1 | 0 |
| `libspdm_rsa.c` | SPDM | 613 | 3 | 0 |
| `libspdm_rsa_ext.c` | SPDM | 85 | 2 | 0 |
| `libspdm_sha.c` | SPDM | 185 | 14 | 0 |
| `libspdm_shash.c` | SPDM | 181 | 0 | 0 |
| `libspdm_x509.c` | SPDM | 696 | 20 | 0 |
| `nvlink_linux.c` | NVLink | 647 | 17 | 2 |
| `nvlink_caps.c` | NVLink | 148 | 0 | 1 |
| `linux_nvswitch.c` | NVSwitch | 2,817 | 35 | 2 |
| `procfs_nvswitch.c` | NVSwitch | 212 | 0 | 0 |
| `i2c_nvswitch.c` | NVSwitch | 351 | 0 | 0 |
| `nv-platform.c` | Tegra/SoC/Misc | 1,792 | 2 | 6 |
| `nv-dsi-parse-panel-props.c` | Tegra/SoC/Misc | 1,014 | 0 | 0 |
| `nv-bpmp.c` | Tegra/SoC/Misc | 108 | 1 | 0 |
| `nv-gpio.c` | Tegra/SoC/Misc | 263 | 0 | 0 |
| `nv-backlight.c` | Tegra/SoC/Misc | 81 | 2 | 0 |
| `nv-imp.c` | Tegra/SoC/Misc | 413 | 4 | 0 |
| `nv-platform-pm.c` | Tegra/SoC/Misc | 118 | 0 | 0 |
| `nv-ipc-soc.c` | Tegra/SoC/Misc | 143 | 4 | 0 |
| `nv-cray.c` | Tegra/SoC/Misc | 217 | 0 | 1 |
| `nv-clk.c` | Tegra/SoC/Misc | 940 | 4 | 2 |
| `nv-tegra-clk.c` | Tegra/SoC/Misc | 1,456 | 0 | 3 |
| `nv-os-carveout-memory.c` | Tegra/SoC/Misc | 121 | 1 | 0 |
| `nv-host1x.c` | Tegra/SoC/Misc | 83 | 1 | 0 |
| `nv-rsync.c` | Tegra/SoC/Misc | 161 | 0 | 6 |
| `nv-caps-imex.c` | Tegra/SoC/Misc | 240 | 0 | 4 |
| **Total** | **34 files** | **14,732** | **142** | **27** |

## ABI & Return-Value Policy

- `NV_ERR_NOT_SUPPORTED` = `0x56` (`common/inc/nvstatuscodes.h:115`) for all `NV_STATUS` functions.
- `NVL_ERR_NOT_SUPPORTED` = `13` (`nvidia/nvlink_errors.h:42`, positive `NvlStatus`) for all `NvlStatus` functions.
- `NV_SOC_IRQ_INVALID_TYPE` = `6` (`common/inc/nv.h:404`) for `nv_get_current_irq_type`.
- `libspdm_check_crypto_backend` returns `false` (`0u8`), matching `#else` in `libspdm_internal_crypt_lib.c:46`, preventing GSP from starting SPDM.
- `libspdm_x509_compare_date_time` returns `-3`, matching NVIDIA's own stub in `libspdm_x509.c:695`.
- Init hooks called unconditionally by `nv.c` / `nv-pci.c` (`nv_caps_imex_init`, `nv_get_rsync_info`, `nv_pci_tegra_register_devfreq`, `nvlink_core_init`, `nvswitch_init`, `nv_platform_register_driver`) return `0` so desktop probe never aborts.
- `nvlink_cap_acquire` returns `-1` (`nv.c:5963` maps `< 0` to `NV_ERR_INSUFFICIENT_PERMISSIONS`); `nv_caps_imex_channel_get` returns `-1`; `nv_caps_imex_channel_count` returns `0`.
- High-arity (`>6` args) and varargs (`...`) functions use 0-arg Blood `@c_fn` stubs; under x86_64 SysV ABI the caller cleans all stack arguments and return-only stubs never touch variadic regs (`al`/`xmm`).

## All 169 Stubs

| # | Symbol | Origin | Source File | C Return | C Args | Blood Ret | Value | Rationale |
|---:|---|---|---|---|---:|---|---|---|
| 1 | `libspdm_aead_aes_gcm_decrypt` | `nv-kernel.o_binary` | `libspdm_aead_aes_gcm.c` | `bool` | `12` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 2 | `libspdm_aead_aes_gcm_decrypt_prealloc` | `nv-kernel.o_binary` | `libspdm_aead.c` | `bool` | `13` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 3 | `libspdm_aead_aes_gcm_encrypt` | `nv-kernel.o_binary` | `libspdm_aead_aes_gcm.c` | `bool` | `12` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 4 | `libspdm_aead_aes_gcm_encrypt_prealloc` | `nv-kernel.o_binary` | `libspdm_aead.c` | `bool` | `13` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 5 | `libspdm_aead_free` | `nv-kernel.o_binary` | `libspdm_aead.c` | `void` | `1` | `void` | `{}` | void no-op |
| 6 | `libspdm_aead_gcm_prealloc` | `nv-kernel.o_binary` | `libspdm_aead.c` | `bool` | `1` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 7 | `libspdm_asn1_get_tag` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 8 | `libspdm_check_crypto_backend` | `nv-kernel.o_binary` | `libspdm_internal_crypt_lib.c` | `bool` | `0` | `u8` | `0u8` | false (disables SPDM backend, matches #else in libspdm_internal_crypt_lib.c:46) |
| 9 | `libspdm_decode_base64` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 10 | `libspdm_ec_compute_key` | `nv-kernel.o_binary` | `libspdm_ec.c` | `bool` | `5` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 11 | `libspdm_ec_free` | `nv-kernel.o_binary` | `libspdm_ecc.c` | `void` | `1` | `void` | `{}` | void no-op |
| 12 | `libspdm_ec_generate_key` | `nv-kernel.o_binary` | `libspdm_ec.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 13 | `libspdm_ec_get_public_key_from_x509` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 14 | `libspdm_ec_new_by_nid` | `nv-kernel.o_binary` | `libspdm_ecc.c` | `void *` | `1` | `u64` | `0u64` | NULL (0) |
| 15 | `libspdm_ecdsa_sign` | `nv-kernel.o_binary` | `libspdm_ec.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 16 | `libspdm_ecdsa_verify` | `nv-kernel.o_binary` | `libspdm_ec.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 17 | `libspdm_encode_base64` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 18 | `libspdm_hkdf_sha256_expand` | `nv-kernel.o_binary` | `libspdm_hkdf_sha.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 19 | `libspdm_hkdf_sha256_extract` | `nv-kernel.o_binary` | `libspdm_hkdf_sha.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 20 | `libspdm_hkdf_sha384_expand` | `nv-kernel.o_binary` | `libspdm_hkdf_sha.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 21 | `libspdm_hkdf_sha384_extract` | `nv-kernel.o_binary` | `libspdm_hkdf_sha.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 22 | `libspdm_hmac_sha256_all` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `5` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 23 | `libspdm_hmac_sha256_duplicate` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 24 | `libspdm_hmac_sha256_final` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 25 | `libspdm_hmac_sha256_free` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `void` | `1` | `void` | `{}` | void no-op |
| 26 | `libspdm_hmac_sha256_new` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 27 | `libspdm_hmac_sha256_set_key` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 28 | `libspdm_hmac_sha256_update` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 29 | `libspdm_hmac_sha384_all` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `5` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 30 | `libspdm_hmac_sha384_duplicate` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 31 | `libspdm_hmac_sha384_final` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 32 | `libspdm_hmac_sha384_free` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `void` | `1` | `void` | `{}` | void no-op |
| 33 | `libspdm_hmac_sha384_new` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 34 | `libspdm_hmac_sha384_set_key` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 35 | `libspdm_hmac_sha384_update` | `nv-kernel.o_binary` | `libspdm_hmac_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 36 | `libspdm_random_bytes` | `nv-kernel.o_binary` | `libspdm_rand.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 37 | `libspdm_rsa_free` | `nv-kernel.o_binary` | `libspdm_rsa.c` | `void` | `1` | `void` | `{}` | void no-op |
| 38 | `libspdm_rsa_get_public_key_from_x509` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 39 | `libspdm_rsa_new` | `nv-kernel.o_binary` | `libspdm_rsa.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 40 | `libspdm_rsa_pss_sign` | `nv-kernel.o_binary` | `libspdm_rsa_ext.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 41 | `libspdm_rsa_pss_verify` | `nv-kernel.o_binary` | `libspdm_rsa_ext.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 42 | `libspdm_rsa_set_key` | `nv-kernel.o_binary` | `libspdm_rsa.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 43 | `libspdm_sha256_duplicate` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 44 | `libspdm_sha256_final` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 45 | `libspdm_sha256_free` | `nv-kernel.o_binary` | `libspdm_sha.c` | `void` | `1` | `void` | `{}` | void no-op |
| 46 | `libspdm_sha256_hash_all` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 47 | `libspdm_sha256_init` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `1` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 48 | `libspdm_sha256_new` | `nv-kernel.o_binary` | `libspdm_sha.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 49 | `libspdm_sha256_update` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 50 | `libspdm_sha384_duplicate` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 51 | `libspdm_sha384_final` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `2` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 52 | `libspdm_sha384_free` | `nv-kernel.o_binary` | `libspdm_sha.c` | `void` | `1` | `void` | `{}` | void no-op |
| 53 | `libspdm_sha384_hash_all` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 54 | `libspdm_sha384_init` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `1` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 55 | `libspdm_sha384_new` | `nv-kernel.o_binary` | `libspdm_sha.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 56 | `libspdm_sha384_update` | `nv-kernel.o_binary` | `libspdm_sha.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 57 | `libspdm_x509_compare_date_time` | `nv-kernel.o_binary` | `libspdm_x509.c` | `int32_t` | `2` | `i32` | `-3i32` | -3 (matches NVIDIA stub in libspdm_x509.c:695) |
| 58 | `libspdm_x509_get_cert_from_cert_chain` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `5` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 59 | `libspdm_x509_get_extended_basic_constraints` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 60 | `libspdm_x509_get_extended_key_usage` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 61 | `libspdm_x509_get_extension_data` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 62 | `libspdm_x509_get_issuer_name` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 63 | `libspdm_x509_get_key_usage` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 64 | `libspdm_x509_get_serial_number` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 65 | `libspdm_x509_get_signature_algorithm` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 66 | `libspdm_x509_get_subject_name` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 67 | `libspdm_x509_get_validity` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `6` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 68 | `libspdm_x509_get_version` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 69 | `libspdm_x509_set_date_time` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `3` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 70 | `libspdm_x509_verify_cert` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 71 | `libspdm_x509_verify_cert_chain` | `nv-kernel.o_binary` | `libspdm_x509.c` | `bool` | `4` | `u8` | `0u8` | false (0u8, SPDM unsupported) |
| 72 | `nv_bpmp_send_mrq` | `nv-kernel.o_binary` | `nv-bpmp.c` | `NV_STATUS NV_API_CALL` | `8` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 73 | `nv_caps_imex_channel_count` | `kept-c-file` | `nv-caps-imex.c` | `int NV_API_CALL` | `0` | `i32` | `0i32` | 0 IMEX channels on single RTX 5090 desktop |
| 74 | `nv_caps_imex_channel_get` | `kept-c-file` | `nv-caps-imex.c` | `int NV_API_CALL` | `1` | `i32` | `-1i32` | -1 invalid IMEX channel (matches nv-caps-imex.c:63) |
| 75 | `nv_caps_imex_exit` | `kept-c-file` | `nv-caps-imex.c` | `void NV_API_CALL` | `0` | `void` | `{}` | void no-op |
| 76 | `nv_caps_imex_init` | `kept-c-file` | `nv-caps-imex.c` | `int NV_API_CALL` | `0` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 77 | `nv_clk_clear_handles` | `kept-c-file` | `nv-clk.c` | `void NV_API_CALL` | `1` | `void` | `{}` | void no-op |
| 78 | `nv_clk_get_handles` | `kept-c-file` | `nv-clk.c` | `NV_STATUS NV_API_CALL` | `1` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 79 | `nv_destroy_rsync_info` | `kept-c-file` | `nv-rsync.c` | `void` | `0` | `void` | `{}` | void no-op |
| 80 | `nv_disable_clk` | `nv-kernel.o_binary` | `nv-clk.c` | `void NV_API_CALL` | `2` | `void` | `{}` | void no-op |
| 81 | `nv_enable_clk` | `nv-kernel.o_binary` | `nv-clk.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 82 | `nv_get_carveout_info` | `nv-kernel.o_binary` | `nv-os-carveout-memory.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 83 | `nv_get_current_irq_priv_data` | `nv-kernel.o_binary` | `nv-platform.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 84 | `nv_get_current_irq_type` | `nv-kernel.o_binary` | `nv-platform.c` | `nv_soc_irq_type_t NV_API_CALL` | `1` | `u32` | `NV_SOC_IRQ_INVALID_TYPE` | NV_SOC_IRQ_INVALID_TYPE (6, common/inc/nv.h:404) |
| 85 | `nv_get_max_freq` | `nv-kernel.o_binary` | `nv-clk.c` | `NV_STATUS NV_API_CALL` | `3` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 86 | `nv_get_rsync_info` | `kept-c-file` | `nv-rsync.c` | `int` | `0` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 87 | `nv_get_syncpoint_aperture` | `nv-kernel.o_binary` | `nv-host1x.c` | `NV_STATUS` | `4` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 88 | `nv_get_tegra_brightness_level` | `nv-kernel.o_binary` | `nv-backlight.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 89 | `nv_imp_enable_disable_rfl` | `nv-kernel.o_binary` | `nv-imp.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 90 | `nv_imp_get_import_data` | `nv-kernel.o_binary` | `nv-imp.c` | `NV_STATUS NV_API_CALL` | `1` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 91 | `nv_imp_get_uefi_data` | `nv-kernel.o_binary` | `nv-imp.c` | `NV_STATUS NV_API_CALL` | `3` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 92 | `nv_imp_icc_set_bw` | `nv-kernel.o_binary` | `nv-imp.c` | `NV_STATUS NV_API_CALL` | `3` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 93 | `nv_init_rsync_info` | `kept-c-file` | `nv-rsync.c` | `void` | `0` | `void` | `{}` | void no-op |
| 94 | `nv_pci_tegra_boost_clocks` | `kept-c-file` | `nv-tegra-clk.c` | `void` | `1` | `void` | `{}` | void no-op |
| 95 | `nv_pci_tegra_register_devfreq` | `kept-c-file` | `nv-tegra-clk.c` | `int` | `1` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 96 | `nv_pci_tegra_unregister_devfreq` | `kept-c-file` | `nv-tegra-clk.c` | `void` | `1` | `void` | `{}` | void no-op |
| 97 | `nv_platform_count_devices` | `kept-c-file` | `nv-platform.c` | `int` | `0` | `i32` | `0i32` | 0 SoC platform devices on x86_64 desktop |
| 98 | `nv_platform_get_screen_info_dt` | `kept-c-file` | `nv-platform.c` | `NV_STATUS` | `6` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 99 | `nv_platform_register_driver` | `kept-c-file` | `nv-platform.c` | `int` | `0` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 100 | `nv_platform_unregister_driver` | `kept-c-file` | `nv-platform.c` | `void` | `0` | `void` | `{}` | void no-op |
| 101 | `nv_put_rsync_info` | `kept-c-file` | `nv-rsync.c` | `void` | `0` | `void` | `{}` | void no-op |
| 102 | `nv_register_rsync_driver` | `kept-c-file` | `nv-rsync.c` | `int` | `7` | `i32` | `ENODEV_NEG` | -ENODEV (-19; unsupported on desktop PCIe RTX 5090) |
| 103 | `nv_set_freq` | `nv-kernel.o_binary` | `nv-clk.c` | `NV_STATUS NV_API_CALL` | `3` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 104 | `nv_set_tegra_brightness_level` | `nv-kernel.o_binary` | `nv-backlight.c` | `NV_STATUS NV_API_CALL` | `2` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 105 | `nv_soc_free_irqs` | `kept-c-file` | `nv-platform.c` | `void` | `1` | `void` | `{}` | void no-op |
| 106 | `nv_soc_register_irqs` | `kept-c-file` | `nv-platform.c` | `int` | `1` | `i32` | `ENODEV_NEG` | -ENODEV (-19; unsupported on desktop PCIe RTX 5090) |
| 107 | `nv_tegra_dce_client_ipc_send_recv` | `nv-kernel.o_binary` | `nv-ipc-soc.c` | `NV_STATUS` | `3` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 108 | `nv_tegra_dce_register_ipc_client` | `nv-kernel.o_binary` | `nv-ipc-soc.c` | `NV_STATUS` | `4` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 109 | `nv_tegra_dce_unregister_ipc_client` | `nv-kernel.o_binary` | `nv-ipc-soc.c` | `NV_STATUS` | `1` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 110 | `nv_tegra_get_rm_interface_type` | `nv-kernel.o_binary` | `nv-ipc-soc.c` | `NvU32` | `1` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, matches nv-ipc-soc.c:114) |
| 111 | `nv_unregister_rsync_driver` | `kept-c-file` | `nv-rsync.c` | `void` | `7` | `void` | `{}` | void no-op |
| 112 | `nvlink_acquireLock` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 113 | `nvlink_acquire_fabric_mgmt_cap` | `nv-kernel.o_binary` | `nvlink_linux.c` | `NvlStatus` | `2` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 114 | `nvlink_allocLock` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void *` | `0` | `u64` | `0u64` | NULL (0) |
| 115 | `nvlink_assert` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 116 | `nvlink_cap_acquire` | `kept-c-file` | `nvlink_caps.c` | `int` | `2` | `i32` | `-1i32` | -1 (denied; nv.c:5963 maps <0 to NV_ERR_INSUFFICIENT_PERMISSIONS) |
| 117 | `nvlink_core_exit` | `kept-c-file` | `nvlink_linux.c` | `void` | `0` | `void` | `{}` | void no-op |
| 118 | `nvlink_core_init` | `kept-c-file` | `nvlink_linux.c` | `int` | `0` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 119 | `nvlink_free` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 120 | `nvlink_freeLock` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 121 | `nvlink_get_platform_time` | `nv-kernel.o_binary` | `nvlink_linux.c` | `NvU64` | `0` | `u64` | `0u64` | 0 |
| 122 | `nvlink_is_admin` | `nv-kernel.o_binary` | `nvlink_linux.c` | `int` | `0` | `i32` | `0i32` | 0 (false / no fabric manager) |
| 123 | `nvlink_is_fabric_manager` | `nv-kernel.o_binary` | `nvlink_linux.c` | `int` | `1` | `i32` | `0i32` | 0 (false / no fabric manager) |
| 124 | `nvlink_malloc` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void *` | `1` | `u64` | `0u64` | NULL (0) |
| 125 | `nvlink_memcpy` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void *` | `3` | `u64` | `0u64` | NULL (0) |
| 126 | `nvlink_memset` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void *` | `3` | `u64` | `0u64` | NULL (0) |
| 127 | `nvlink_releaseLock` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 128 | `nvlink_sleep` | `nv-kernel.o_binary` | `nvlink_linux.c` | `void` | `1` | `void` | `{}` | void no-op |
| 129 | `nvlink_strcmp` | `nv-kernel.o_binary` | `nvlink_linux.c` | `int` | `2` | `i32` | `-1i32` | -1 (non-equal; never entered on desktop) |
| 130 | `nvlink_strcpy` | `nv-kernel.o_binary` | `nvlink_linux.c` | `char *` | `2` | `u64` | `0u64` | NULL (0) |
| 131 | `nvlink_strlen` | `nv-kernel.o_binary` | `nvlink_linux.c` | `NvLength` | `1` | `u64` | `0u64` | 0 |
| 132 | `nvos_forward_error_to_cray` | `kept-c-file` | `nv-cray.c` | `NV_STATUS` | `4` | `u32` | `NV_ERR_NOT_SUPPORTED` | NV_ERR_NOT_SUPPORTED (0x56, common/inc/nvstatuscodes.h:115) |
| 133 | `nvswitch_exit` | `kept-c-file` | `linux_nvswitch.c` | `void` | `0` | `void` | `{}` | void no-op |
| 134 | `nvswitch_init` | `kept-c-file` | `linux_nvswitch.c` | `int` | `0` | `i32` | `0i32` | 0 (no-op success so nv.c/nv-pci.c init paths do not abort) |
| 135 | `nvswitch_os_acquire_fabric_mgmt_cap` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `2` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 136 | `nvswitch_os_add_client_event` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `3` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 137 | `nvswitch_os_alloc_contig_memory` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `4` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 138 | `nvswitch_os_assert_log` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `2...` | `void` | `{}` | void no-op |
| 139 | `nvswitch_os_free` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `1` | `void` | `{}` | void no-op |
| 140 | `nvswitch_os_free_contig_memory` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `3` | `void` | `{}` | void no-op |
| 141 | `nvswitch_os_get_os_version` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `3` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 142 | `nvswitch_os_get_pid` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `1` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 143 | `nvswitch_os_get_platform_time` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvU64` | `0` | `u64` | `0u64` | 0 |
| 144 | `nvswitch_os_get_platform_time_epoch` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvU64` | `0` | `u64` | `0u64` | 0 |
| 145 | `nvswitch_os_get_supported_register_events_params` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `2` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 146 | `nvswitch_os_is_admin` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `int` | `0` | `i32` | `0i32` | 0 (false / no fabric manager) |
| 147 | `nvswitch_os_is_fabric_manager` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `int` | `1` | `i32` | `0i32` | 0 (false / no fabric manager) |
| 148 | `nvswitch_os_is_uuid_in_blacklist` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvBool` | `1` | `u8` | `0u8` | NV_FALSE (0u8) |
| 149 | `nvswitch_os_malloc_trace` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void *` | `3` | `u64` | `0u64` | NULL (0) |
| 150 | `nvswitch_os_map_dma_region` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `5` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 151 | `nvswitch_os_mem_read32` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvU32` | `1` | `u32` | `0u32` | 0 |
| 152 | `nvswitch_os_mem_write32` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `2` | `void` | `{}` | void no-op |
| 153 | `nvswitch_os_memcpy` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void *` | `3` | `u64` | `0u64` | NULL (0) |
| 154 | `nvswitch_os_memset` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void *` | `3` | `u64` | `0u64` | NULL (0) |
| 155 | `nvswitch_os_notify_client_event` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `3` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 156 | `nvswitch_os_override_platform` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `2` | `void` | `{}` | void no-op |
| 157 | `nvswitch_os_print` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `3...` | `void` | `{}` | void no-op |
| 158 | `nvswitch_os_read_registry_dword` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `3` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 159 | `nvswitch_os_remove_client_event` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `2` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 160 | `nvswitch_os_report_error` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `4...` | `void` | `{}` | void no-op |
| 161 | `nvswitch_os_set_dma_mask` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `2` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 162 | `nvswitch_os_sleep` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `void` | `1` | `void` | `{}` | void no-op |
| 163 | `nvswitch_os_snprintf` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `int` | `4...` | `i32` | `0i32` | 0 bytes formatted |
| 164 | `nvswitch_os_strlen` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvLength` | `1` | `u64` | `0u64` | 0 |
| 165 | `nvswitch_os_strncmp` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `int` | `3` | `i32` | `-1i32` | -1 (non-equal; never entered on desktop) |
| 166 | `nvswitch_os_sync_dma_region_for_cpu` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `4` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 167 | `nvswitch_os_sync_dma_region_for_device` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `4` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 168 | `nvswitch_os_unmap_dma_region` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `NvlStatus` | `5` | `i32` | `NVL_ERR_NOT_SUPPORTED` | NVL_ERR_NOT_SUPPORTED (13, nvidia/nvlink_errors.h:42) |
| 169 | `nvswitch_os_vsnprintf` | `nv-kernel.o_binary` | `linux_nvswitch.c` | `int` | `4` | `i32` | `0i32` | 0 bytes formatted |
