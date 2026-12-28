# 150 — OFC-Net Wave 6 E2E Proof & Wave 7 Feedback: `P-384` ECDSA Cert Verify & Hardcoded `/f_webp`

- **Date:** 2026-12-22
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).

---

## 1. Wave 6 Live E2E Baseline (`120 s` + `60 s` Mach Histogram)

| Metric | Live Wave 6 Value | Assessment |
|---|---|---|
| `WindowServer` (Quartz) CPU | **`0.0%`** | Compositor off the bottleneck |
| `mDNSResponder` CPU | **`0.0%`** | DNS prefetch/cache clean |
| `OFC-Net th[0]` CPU / RSS | **`98-102%`** / **`401 -> 469 MB`** | Main-thread compute bound |
| `_fiat_secp384r1_mul` | **`8.3%`** | Still firing via ECDSA cert verify |
| `wave6_rdp` image mix (`41` events) | `webp=22, jpg=16, png=7` | Hardcoded `/f_webp` bypasses `Accept:` |

---

## 2. Crisp Wave 7 Engineering Feedback

### 2.1 `P-384` ECDH vs ECDSA (`platform/security/manager/ssl/nsNSSIOLayer.cpp`)
- `13_` removed `ssl_grp_ec_secp384r1` and `ssl_grp_ec_secp521r1` from **ECDH `namedGroups[]`** (`nsNSSIOLayer.cpp:2360-2375`).
- The remaining **`8.3%` `_fiat_secp384r1_mul`** comes from **ECDSA `P-384` server certificate signature verification** via **`sEnabledSignatureSchemes[]`** (`nsNSSIOLayer.cpp:2284-2296`, specifically `ssl_sig_ecdsa_secp384r1_sha384` at **L2286**).
- **Recommendation:** Do **NOT** delete `ssl_sig_ecdsa_secp384r1_sha384` blindly — that breaks TLS validation for any site signed with an ECDSA `P-384` leaf/intermediate cert (common on Cloudflare/Fastly/CNN edges). Instead:
  1. **Fast path:** Replace/accelerate `fiat_secp384r1_mul` with PPC970MP 64-bit limb math (see `sdk/ppc_native_pack/crypto_970/libofc_crypto_970.c`) inside `libnss3`.
  2. **Low-risk companion:** Verify TLS session resumption / ticket reuse avoids re-verifying identical chains across `media.cnn.com` sub-connections.

### 2.2 Hardcoded `/f_webp` URLs (`media.cnn.com`, `webp=22, jpg=16, png=7`)
- `22_` (`all.js:1477-1478`) only affects servers performing `Accept:` content negotiation; Cloudinary-style hardcoded `/f_webp` path segments ignore `Accept:`.
- **Two clean Wave 7 options:**
  - **Option A (Fastest, zero C++ churn):** Rewrite `/f_webp` -> `/f_jpg` on `media.cnn.com` image paths inside the local proxy or an internal userscript (routes straight into `media/libjpeg/`'s `11` `-maltivec` `.c` files).
  - **Option B (General, permanent):** Add VMX v1 AltiVec YUV->RGBA / loopfilter DSP kernels under `platform/media/libwebp/dsp/` (currently `0` PPC/AltiVec paths).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Explains why `_fiat_secp384r1_mul` survived `13_`:** Pruning ECDH `namedGroups[]` stopped P-384 key exchange, isolating the remaining `8.3%` squarely in `sEnabledSignatureSchemes[]` (`nsNSSIOLayer.cpp:2286`) ECDSA certificate verification — preventing a breaking edit that would reject P-384-signed HTTPS sites.
2. **Reveals the ceiling of HTTP `Accept:` negotiation:** With `webp=22, jpg=16, png=7` on hardcoded `/f_webp` URLs, further WebP wins require either CDN path rewriting (`/f_webp` -> `/f_jpg`) or native VMX v1 DSP inside `media/libwebp/dsp/`.

---

## Training Cases








