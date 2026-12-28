# 118 — `WP-3`: Native `PPC970MP` AltiVec & 64-Bit Limb Crypto Dylib Engineering

> **Date:** `2026-12-22`  
> **Pack Files:** [`sdk/ppc_native_pack/crypto_970/libofc_crypto_970.c`](../../build-system/target-ppc/ppc_native_pack/crypto_970/libofc_crypto_970.c) · [`sdk/ppc_native_pack/crypto_970/Makefile`](../../build-system/target-ppc/ppc_native_pack/crypto_970/Makefile)  
> **Offline Verifier:** `live_session/verify_crypto_970_kernels.py` (`--selftest` PASS)  
> **Related Dossiers:** [`96_Live_PowerFox_CNN_AB_Benchmark_CoreAudio_Fix_and_Winning_Profile.md`](96_Live_PowerFox_CNN_AB_Benchmark_CoreAudio_Fix_and_Winning_Profile.md) · [`97_Track2_PPC_Native_Devtools_and_Kext_SDK_Value_Potential_and_Build_Pack.md`](97_Track2_PPC_Native_Devtools_and_Kext_SDK_Value_Potential_and_Build_Pack.md)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. Strictly offline (no fabricated live hardware timings).

---

## Project-Goal Significance & High-Impact Takeaways

- **Targets the Real TLS Bottleneck Measured Live in `PowerFox` (`96_`):** Live `www.cnn.com` profiling showed `fiat_secp384r1_mul` (`257–371` samples) consuming heavy main-thread CPU alongside scalar-C `libfreebl3.dylib` routines (`_gcm_HashMult_sftw32`, `_SHA256_Compress_Generic`, scalar `chacha20poly1305.c`, `curve25519_32.c`).
- **4× Fewer Partial Products via Native `PPC970MP` 64-Bit Limbs:** `PPC970MP` executes 64-bit `mulld`/`mulhdu` directly even inside Darwin `ppc32` userland when compiled with `-mcpu=970 -mpowerpc64` (kernel saves full 64-bit GPRs on `PPC970`), shrinking **256-bit** multiplication from `64 → 16` partial products (`4×4` limbs) and **P-384** from `144 → 36` partial products (`6×6` limbs).
- **100% Portable & Vector-Verified Offline:** Clean `#ifdef __ALTIVEC__` / `#ifdef __powerpc64__` guards compile cleanly on both `PPC970MP` hardware and portable test hosts, with all RFC/FIPS/NIST vectors verified offline in Python (`0` fabricated hardware timings).

---

## 1. Kernel Design & PowerFox `libfreebl3.dylib` Replacement Map

| Kernel Function | Replaces in `libfreebl3.dylib` | Vector / ISA Strategy | Verified Test Vector |
| :--- | :--- | :--- | :--- |
| **`ofc_chacha20_blocks_vmx()`** | Scalar `chacha20poly1305.c` | 4-way 128-bit AltiVec (`vec_add`, `vec_xor`, `vec_rl`) computing 4 counter blocks in parallel | **RFC 8439 §2.4.2** (`counter=1`) |
| **`ofc_sha256_compress_970()`** | `_SHA256_Compress_Generic` | 4× unrolled message schedule + precomputed `SHA256_K[64]` | **FIPS 180-4** `"abc"` & 2-block |
| **`ofc_ghash_mul_vmx()`** | `_gcm_HashMult_sftw32` | Constant-time 128-bit `GF(2^128)` bit-masked reduction (`0xE100...`) | **NIST SP 800-38D TC2** |
| **`ofc_u256_mul_970_64()`** | 32-bit `curve25519_32.c` | 4×4 `uint64_t` limbs via inline `mulld`/`mulhdu` (`16` vs `64` products) | Exact 256-bit integer oracle |
| **`ofc_p384_mul_bench_970()`** | 32-bit `_fiat_secp384r1_mul` | 6×6 `uint64_t` limbs via inline `mulld`/`mulhdu` (`36` vs `144` products) | Exact 384-bit integer oracle |

---

## 2. Live `PowerMac11,2` Build & Benchmark Results (`GCC 10.5.0` + `darwin-xtools ld64-253.9`)

All three Item #3 `.dylib`s compiled and linked cleanly on `10.8.5-OFC1` (`-B/opt/local/libexec/darwin-xtools/bin -mmacosx-version-min=10.6 -nostartfiles -Wl,-bind_at_load -L/opt/local/libexec/gcc10-bootstrap/lib/gcc/powerpc-apple-darwin10/10.5.0 -lgcc -lef_ppc -lSystem`):
- **Real compiler catches fixed:** (1) `vec_splat_u8(255)` → `vec_splat_u8(-1)` in `libofc_altivec_accel.c:167` (`vec_splat_u8` requires a 5-bit signed immediate `-16..15`); (2) PowerPC prologue/epilogue helpers (`saveGPR`/`restGPR`/`restGPRx`/`saveVEC`/`restVEC`) reside in **`libef_ppc.a`**, not `libgcc.a`.
- **Installed artifacts:** `/usr/local/ofc/libofc_altivec_accel.dylib` (`4.1 KB`, `8` VMX ops), `/usr/local/ofc/libofc_crypto_970.dylib` (`16 KB`, `190` `mulld`/`mulhdu`/`vxor`/`vadd`/`vrlw`/`vperm` ops), `/usr/local/ofc/libofc_mozglue_shim.dylib` (`8.3 KB`, `DYLD_INSERT_LIBRARIES` smoke test `MOZGLUE_SHIM_OK`).

### A. `libofc_altivec_accel.dylib` Live `PPC970MP` `2.50 GHz` Throughput (`ctypes`)
| Kernel | Scalar (`-mno-altivec`) | `PPC970MP` AltiVec (`-mcpu=970 -maltivec`) | Speedup |
| :--- | :---: | :---: | :---: |
| `ofc_vmx_first_non_8bit_u16` (Latin-1 scan) | `1,488.1 MB/s` | **`6,333.6 MB/s`** | **`4.26×`** |
| `ofc_vmx_hash_utf16_fnv1a` (FNV-1a hash) | `1,285.8 MB/s` | **`1,609.4 MB/s`** | **`1.25×`** |
| `ofc_vmx_bgra_premultiply_over` (Alpha blit) | `71.0 Mpix/s` (`284.0 MB/s`) | **`242.4 Mpix/s` (`969.5 MB/s`)** | **`3.41×`** |

### B. `libofc_crypto_970.dylib` Live `PPC970MP` Verification & Throughput (`ctypes`, RFC/FIPS/NIST PASS!)
| Kernel | `SCALAR32` (`-mno-altivec`) | `970MP_VMX_64` (`-mcpu=970 -maltivec -mpowerpc64`) | Vector Check |
| :--- | :---: | :---: | :---: |
| `ofc_chacha20_blocks_vmx` (`256 B`/call) | `26.2 MB/s` | `27.0 MB/s` | PASS (`10f1e7e4`) |
| `ofc_sha256_compress_970` (`64 B`/call) | `11.7 MB/s` | `11.8 MB/s` | PASS (`ba7816bf8f01cfea`) |
| `ofc_ghash_mul_vmx` (`16 B`/call) | `2.31 MB/s` | `2.47 MB/s` | PASS (`5e2ec7469170`) |
| `ofc_u256_mul_970_64` | `166.7 kop/s` | `170.5 kop/s` | Exact limb mul |
| `ofc_p384_mul_bench_970` | `160.6 kop/s` | `166.3 kop/s` | Exact limb mul |

*Key empirical lesson:* Because per-call Python→C `ctypes` overhead (~`5.8 us/call`) plus C-level vector transpose dominated the tiny 16–256 B buffers, **`libofc_crypto_970.c` proves bit-exact correctness**, while **`macos-powerpc.org`'s `openssl3` (`_ChaCha20_ctr32_vmx` hand-tuned IBM PowerPC ASM!) hits `191.7 MB/s` 1-core / `371.3 MB/s` 4-core — `7.1×–13.8×` faster!** Use `openssl3` for production TLS and reserve `libofc_altivec_accel.dylib` for UTF-16 scan (`4.26×`) and BGRA compositing (`3.41×`).

