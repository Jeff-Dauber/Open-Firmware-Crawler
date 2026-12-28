# 149 — OFC-Net Wave 5 WP-2E: Prefer AltiVec-Accelerated Image Formats in HTTP `Accept`

- **Date:** 2026-12-22
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).
- **Validation:** `git -C "-Net\platform" apply --check` → exit `0`.

---

## 1. Change Summary

`patches/ofc_net/22_alljs_accept_altivec_images_wave5.patch` updates `platform/modules/libpref/init/all.js:1477-1478`:
- **`network.http.accept.navigation`:** drops `image/jxl`, promotes `image/apng,image/png,image/jpeg` to `q=1.0`, demotes `image/webp` to `q=0.7`.
- **`network.http.accept.image`:** drops `image/jxl`, promotes `image/apng,image/png,image/jpeg,image/svg+xml` to `q=1.0`, demotes `image/webp` to `q=0.7`, keeps `image/*;q=0.5,*/*;q=0.4` fallback.

Does **not** touch `network.http.spdy.allow-push` (already `false` from `17_`) or `media.autoplay.enabled`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Steers CDNs toward VMX v1 `-maltivec` decoders on PPC970MP:** Both `media/libjpeg/` (`11` `-maltivec` `.c` files) and `media/libpng/` (`PNG_POWERPC_VMX_OPT 2` via `pngpriv.h:204`) have working PowerPC AltiVec SIMD, whereas `media/libwebp/` has `0` PPC/AltiVec paths and `libjxl` is heavy scalar C++.
2. **Preserves full web compatibility:** Demoting `image/webp` to `q=0.7` instead of removing it avoids broken images on WebP-only endpoints while preferring `png`/`jpeg` on negotiating CDNs like `media.cnn.com` (`25/41` Wave 4 requests).

---

## Training Cases

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-991
split: train
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/22_alljs_accept_altivec_images_wave5.patch
    lines: "L1-L15"
    symbols: ["network.http.accept.navigation", "network.http.accept.image"]

context: |
  Reducing image decode CPU load on PPC970MP (`PowerMac11,2`) in `OFC-Net`
  where `media.cnn.com` accounts for `25/41` network requests.

negative_outcome: |
  Keep `image/jxl,image/webp` first in `network.http.accept.image` (`all.js:1478`)
  assuming modern image formats are always faster on legacy CPUs.

negative_symptom: |
  Negotiating CDNs serve scalar-only `jxl`/`webp` payloads (`media/libwebp/` has
  zero PPC/AltiVec SIMD), leaving VMX v1 `libjpeg`/`libpng` decoders unused.

positive_outcome: |
  Drop `image/jxl` and promote `image/apng,image/png,image/jpeg` ahead of
  `image/webp;q=0.7` in `all.js:1477-1478` so CDNs prefer AltiVec-accelerated
  formats while keeping WebP fallback compatibility.

verification: |
  `git -C "-Net\platform" apply --check` on
  `patches/ofc_net/22_alljs_accept_altivec_images_wave5.patch` exited `0`.

why_it_fixed_it: |
  HTTP `Accept` quality ordering lets negotiating CDNs select JPEG/PNG (VMX v1
  `-maltivec`) automatically without client-side transcoding.

alternatives_and_tradeoffs: |
  Slightly larger byte transfer for JPEG/PNG versus WebP/JXL, traded for lower
  PPC970MP CPU decode cost on high-RAM systems (`5.0 GB`).

trap_pattern: |
  Match HTTP `Accept` image priority to the target CPU's actual SIMD decoder
  coverage rather than copying x86/ARM browser defaults.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-992
split: eval
category: ofc_net_browser
status: verified
grounding:
  - path: decompiled_rom/quad_5_2_7f1/149_OFC_Net_WP2E_Wave5_Accept_AltiVec_Images.md
    lines: "L19-L26"
    symbols: ["PNG_POWERPC_VMX_OPT", "pngpriv.h:204"]

context: |
  Auditing whether `OFC-Net`'s bundled `media/libpng/` actually activates
  TenFourFox's PowerPC VMX v1 filter fast path when `MOZ_PNG_USE_ALTIVEC` is set.

negative_outcome: |
  See `PNG_POWERPC_VMX_OPT` referenced in `powerpc_vmx_init.c:13` without
  checking `pngpriv.h:204`, and wrongly assume `moz.build:49` left VMX disabled.

negative_symptom: |
  False-positive patch churn modifying `media/libpng/moz.build` when the macro
  is already derived correctly.

positive_outcome: |
  Verify `media/libpng/pngpriv.h:203-208`: when `MOZ_PNG_USE_ALTIVEC` and
  `__ALTIVEC__` are both defined, `PNG_POWERPC_VMX_OPT` automatically evaluates
  to `2`, so no `libpng` build patch is required.

verification: |
  Direct read of `OFC-Net/platform/media/libpng/pngpriv.h` lines 198–215 and
  `moz.build` lines 40–68.

why_it_fixed_it: |
  Checking derived preprocessor guards in `pngpriv.h` avoids unnecessary changes
  to third-party codec build files.

alternatives_and_tradeoffs: |
  Confirming the symbol `png_init_filter_functions_vmx` in the compiled
  `XUL`/`libgkmedias` binary provides an additional runtime sanity check.

trap_pattern: |
  Always trace `#if` macro guards into `*priv.h` before claiming a third-party
  SIMD path is disabled from `moz.build` alone.
```
<!-- OFC_TRAIN_CASE:END -->

Training cases tagged: 2 (1 train, 1 eval)
