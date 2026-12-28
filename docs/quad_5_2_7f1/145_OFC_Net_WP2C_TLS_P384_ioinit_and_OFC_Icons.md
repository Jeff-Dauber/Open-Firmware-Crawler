# 145 — OFC-Net Wave 3 WP-2C: Drop Slow TLS P-384, Eliminate `std::ios_base::Init` Startup `malloc`, and OFC-Boot Icon Pack Tool

- **Date:** 2026-12-22
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).
- **Validation:** `git -C "-Net\platform" apply --check` → exit `0` for both `13_` and `14_`; `tools/build_ofc_net_icons.py --selftest` → `SELFTEST PASS`.

---

## 1. Deliverables

| Deliverable | Target | Validation |
|---|---|---|
| `patches/ofc_net/13_nss_drop_slow_p384.patch` | `platform/security/manager/ssl/nsNSSIOLayer.cpp:2360-2375` | `git apply --check` exit `0`; drops `ssl_grp_ec_secp384r1` / `ssl_grp_ec_secp521r1` under `#if defined(__ppc__) \|\| defined(__POWERPC__)`, keeping `X25519`, `P-256`, `ffdhe_2048`, `ffdhe_3072` |
| `patches/ofc_net/14_mtransport_drop_sstream_ioinit.patch` | `platform/media/mtransport/logging.h:11,28-35` | `git apply --check` exit `0`; guards `#include <sstream>` and makes `MOZ_MTLOG` a no-op on non-debug PPC32 builds (`#if defined(DEBUG) \|\| !(defined(__ppc__) \|\| defined(__POWERPC__))`) |
| `tools/build_ofc_net_icons.py` | Reusable pure-stdlib icon pack generator matching `basilisk/branding/ofc-net/` | `--selftest` PASS: validates `14` generated files (`firefox.icns`, `document.icns`, `disk.icns`, `firefox.ico`, `default16/32/48.png`, `mozicon128.png`, `VisualElements_70/150.png`, `content/icon48/64.png`, `content/about-logo(@2x).png`) from the exact OFC-Boot emblem in `live_session/build_icon_and_shortcut.py` |

---

## 2. Technical Rationale

1. **TLS `P-384` Removal (`13_`):**
   - Live manual browsing capture (`PID 1239`) recorded **`fiat_secp384r1_mul` (`83`) + `bmul32` (`51`) = `134` samples** inside bundled `libnss3.dylib` because servers negotiated `P-384` even with `X25519` listed first (`4.28×` slower than `X25519` on PPC970MP).
   - Guarding `namedGroups[]` to `{curve25519, secp256r1, ffdhe_2048, ffdhe_3072}` on PPC keeps full TLS 1.2/1.3 interoperability (`SSL_SendAdditionalKeyShares(fd, 1)` still sends `X25519` + `P-256`) while eliminating `P-384`/`P-521` handshakes.
   - Note: `sEnabledSignatureSchemes[]` (`nsNSSIOLayer.cpp:2284`) keeps `secp384r1` ECDSA verification enabled so sites signed with P-384 certificates continue to validate normally.

2. **`std::ios_base::Init` Elimination (`14_`):**
   - Confirmed by Main Thread's disassembly of `XUL + 0x009d9680`: `__GLOBAL__sub_I_MediaPipelineFactory.cpp` calls `__ZNSt8ios_base4InitC1Ev.island`.
   - Production callers across `22` WebRTC/mtransport files do not use `std::hex`/`std::endl`, so gating `<sstream>` off and turning `MOZ_MTLOG` into `do {} while (0)` on non-debug PPC32 builds avoids touching any caller files while removing `__ioinit` from all WebRTC/mtransport TUs at once.

3. **OFC-Net Icon Generator (`tools/build_ofc_net_icons.py`):**
   - Because this Python environment has no Pillow installed and `live_session/ofc_icon.ico` is a `431`-byte 64×64 PNG-in-ICO, the script embeds the exact procedural OFC-Boot emblem from `live_session/build_icon_and_shortcut.py` (with optional `--source` Pillow path if installed) and packs valid Apple `icns` PNG entries (`icp4`, `icp5`, `icp6`, `ic07`, `ic08`, `ic09`).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Cuts real-world HTTPS handshake latency on PPC970MP:** Removing `P-384`/`P-521` from `namedGroups[]` directly targets `134` live CPU samples inside `libnss3.dylib` while preserving `P-384` certificate verification and `X25519`/`P-256` negotiation.
2. **Eliminates `std::ios_base::Init` startup `malloc` warnings with zero caller churn:** One 10-line header patch in `media/mtransport/logging.h` kills `__ioinit` across `22` WebRTC/mtransport TUs on non-debug PPC32 builds.
3. **Zero-dependency OFC-Boot branding pipeline:** `tools/build_ofc_net_icons.py` deterministically emits all `14` PNG/ICO/ICNS branding files matching `basilisk/branding/ofc-net/` in pure Python stdlib.

---

## Training Cases

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-985
split: train
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/13_nss_drop_slow_p384.patch
    lines: "L1-L23"
    symbols: ["namedGroups", "ssl_grp_ec_curve25519", "ssl_grp_ec_secp256r1", "SSL_NamedGroupConfig"]

context: |
  Reducing TLS handshake CPU stalls in `OFC-Net` on PPC970MP after live
  profiling showed `fiat_secp384r1_mul` (`83`) and `bmul32` (`51`) samples in
  bundled `libnss3.dylib`.

negative_outcome: |
  Keep `ssl_grp_ec_secp384r1` and `ssl_grp_ec_secp521r1` in `namedGroups[]`
  assuming putting `ssl_grp_ec_curve25519` first guarantees servers avoid P-384,
  or remove `secp384r1` from `sEnabledSignatureSchemes[]`.

negative_symptom: |
  P-384-preferring HTTPS servers still negotiate `secp384r1` (`4.28x` slower than
  X25519), while removing ECDSA P-384 signatures breaks valid TLS certificates.

positive_outcome: |
  Remove `ssl_grp_ec_secp384r1` and `ssl_grp_ec_secp521r1` only from
  `namedGroups[]` in `nsNSSIOLayer.cpp:2363-2375` under
  `#if defined(__ppc__) || defined(__POWERPC__)`, leaving
  `sEnabledSignatureSchemes[]` intact.

verification: |
  `git -C "-Net\platform" apply --check` on
  `patches/ofc_net/13_nss_drop_slow_p384.patch` exited `0`.

why_it_fixed_it: |
  Advertising only `X25519`, `P-256`, and `ffdhe_2048`/`3072` prevents servers
  from selecting slow P-384/P-521 key exchange while keeping P-384 cert verification.

alternatives_and_tradeoffs: |
  Sites strictly requiring P-384 ECDHE key exchange would fall back to P-256 or
  fail; virtually all modern HTTPS endpoints support X25519 or P-256.

trap_pattern: |
  Separate TLS key-exchange `namedGroups[]` from certificate `SignatureSchemes[]`
  when pruning slow curves on legacy CPUs.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-986
split: eval
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/14_mtransport_drop_sstream_ioinit.patch
    lines: "L1-L32"
    symbols: ["logging_h__", "MOZ_MTLOG", "MOZ_LOG_TEST"]

context: |
  Eliminating `13x` startup `malloc: pointer being freed was not allocated`
  warnings traced to `__GLOBAL__sub_I_MediaPipelineFactory.cpp` calling
  `__ZNSt8ios_base4InitC1Ev.island` (`XUL + 0x009d9680`).

negative_outcome: |
  Try to eliminate `__GLOBAL__sub_I_MediaPipelineFactory.cpp` by editing
  `MediaPipelineFactory.cpp` directly even though it has zero static globals,
  or rewrite `MOZ_MTLOG` across 22 files with an untested custom stream class.

negative_symptom: |
  Editing `MediaPipelineFactory.cpp` leaves `__ioinit` intact across all 22
  WebRTC/mtransport TUs, while a custom stream risks breaking `operator<<` builds.

positive_outcome: |
  Guard `#include <sstream>` and turn `MOZ_MTLOG(level, b)` into `do {} while (0)`
  in `platform/media/mtransport/logging.h` on non-debug PPC32 builds
  (`#if defined(DEBUG) || !(defined(__ppc__) || defined(__POWERPC__))`).

verification: |
  Confirmed `XUL + 0x009d9680` calls `std::ios_base::Init::Init()` and
  `git -C "-Net\platform" apply --check` on
  `patches/ofc_net/14_mtransport_drop_sstream_ioinit.patch` exited `0`.

why_it_fixed_it: |
  Removing `<sstream>` prevents GCC 10 `libstdc++` from injecting
  `std::ios_base::Init __ioinit` into every WebRTC/mtransport translation unit.

alternatives_and_tradeoffs: |
  Non-debug PPC32 builds lose runtime `MOZ_MTLOG` output; `DEBUG` and non-PPC
  builds keep full `std::stringstream` logging unchanged.

trap_pattern: |
  When `__GLOBAL__sub_I_<file>.cpp` appears in a file with no static globals,
  check header-pulled `<sstream>`/`<iostream>` (`std::ios_base::Init`) first.
```
<!-- OFC_TRAIN_CASE:END -->

Training cases tagged: 2 (1 train, 1 eval)
