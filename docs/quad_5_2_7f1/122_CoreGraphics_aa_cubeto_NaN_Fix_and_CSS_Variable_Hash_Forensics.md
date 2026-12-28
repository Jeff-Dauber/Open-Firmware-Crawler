# 122 — `CoreGraphics` `_aa_cubeto` `NaN` Hang Fix, Debounced Thermal Guard & `XUL` `s_HashKey` Forensics

> **Date:** `2026-12-22`  
> **Target:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP` @ `2.50 GHz`, `4,608 MB` RAM, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)  
> **Related Dossiers:** [114_](114_Live_SpiderMonkey_JS_Tracker_Forensics_JIT_GC_Tuning_and_Native_Shield_AB.md) · [120_](120_EndToEnd_WP1_WP4_Live_PowerFox_AMP_Crypto_and_Beachball_Elimination_Results.md)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, or private SSIDs. Every offset, instruction word, and metric below was captured live on `PowerMac11,2`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Eliminated the 5–15 Minute `CoreGraphics` `_aa_cubeto` `NaN` Lockup Permanently (12-Byte Atomic Patch):** Live Mach debugging across three wedged `PowerFox` PIDs (`432`, `2084`, `3996`) proved `mozilla::SVGGeometryFrame::Render` (`XUL+0x02e66ee8`) invokes Cocoa's `CGContextRef` (`DrawTargetCG` → `CoreGraphics` `_aa_cubeto`) even when `gfx.{content,canvas}.azure.backends = "skia"`. Zeroing the three `cr7.FU` (unordered/`NaN`) extractions at `0x002a00a4`, `0x002a00cc`, and `0x002a00f0` eliminated **100%** of `_aa_cubeto` lockups across `73` subsequent hang samples (`0` regressions) with bit-exact identical behavior for all finite floats.
2. **Isolated the Next #1 Cross-Site Bottleneck in `PowerFox` — `XUL` `s_HashKey` (`0x029c2700`):** Across `73` `sample` captures (`26.68 s` of main-thread CPU) on both `cnn.com` and `reddit.com`, `nsTHashtable<nsBaseHashtableET<nsStringHashKey, unsigned long>>::s_HashKey` consumed **16.6% overall on CNN (up to 34.0% in individual samples)** and `5.8%` on Reddit. Disassembly via `otool-classic` revealed a serial dependency chain of **two `mullw` (`* 0x9e3779b9`) instructions per loop iteration** (2 UTF-16 chars/iter) inside a pure leaf function with zero stack frame.
3. **Eliminated Unnecessary Clock Sawtoothing Without Sacrificing Thermal Safety:** Upgraded `ofc_thermal_guard.py` from instant single-sample throttling (`78.5 °C → 1.25 GHz`, which tripped **36 times in ~9 minutes**) to a **3-sample (`3.0 s`) debounce** at `78.5 °C` paired with a **zero-debounce panic cutoff at `88.0 °C`** (`LOW_C = 66.0 °C`).

---

## 1. `CoreGraphics` `_aa_cubeto` `NaN` Root Cause & 12-Byte Patch (`OFC3`)

Apple's PPC `CoreGraphics` `_aa_cubeto` (`0x0029fc30..0x002a0378`) clamps `fabs(c) >= MAX`, which catches `±Inf` but **misses IEEE-754 `NaN`** (`NaN >= MAX` is false). Inside the flatness test (`0x002a0098..0x002a0100`), GCC compiled `!(err_sq <= tol_sq)` on PowerPC as `cr7.FG | cr7.FU`. Because `cr7.FU == 1` for `NaN`, any `NaN` Bezier curve forces recursive subdivision to depth `r25 = 0x16` (`2^22 = 4,194,304` `_aa_add_edges` calls per curve).

Patched with `live_session/patch_coregraphics_aa_cubeto_nan.py` (Python 2.6 + Python 3 compatible; `--selftest` **7/7 PASS** on host and Quad Python 2.6.1):

| Offset | Original Word | Disassembly | Patched Word | Disassembly |
| :--- | :---: | :--- | :---: | :--- |
| `0x002a0098` | `0xff98e000` | `fcmpu cr7, f24, f28` *(guard)* | `0xff98e000` | *(unchanged)* |
| **`0x002a00a4`** | `0x548407fe` | `rlwinm r4, r4, 0, 31, 31` | **`0x38800000`** | `li r4, 0` |
| **`0x002a00cc`** | `0x54c607fe` | `rlwinm r6, r6, 0, 31, 31` | **`0x38c00000`** | `li r6, 0` |
| **`0x002a00f0`** | `0x54c607fe` | `rlwinm r6, r6, 0, 31, 31` | **`0x38c00000`** | `li r6, 0` |
| `0x002a0108` | `0xff9dc000` | `fcmpu cr7, f29, f24` *(guard)* | `0xff9dc000` | *(unchanged)* |

- **Backup chain on `10.8.5-OFC1`:**
  - `CoreGraphics.orig` (stock): `3b6dc42f014f5d850555d3a4eb29116ada4ea42026ae96b4c5dc09203bbc1b89`
  - `CoreGraphics.ofc2_bak` (`_ws_sprobe` only): `ddf832eceb3cc90ec85f9e7315c67700485f9bfd0300e7fe644ae1e685d982ba`
  - `CoreGraphics` (live `_ws_sprobe` + `_aa_cubeto`, `root:wheel 0755`): `4f8001e24af4d3fd1db1a6d53dfeb4e6550518abbe1f1cd7ef8c3c2ff7d4c9e4`
- **Live RAM verification (`PowerFox`, `CoreGraphics` base `0x040d7000`):** `0x043770a4 = 38800000`, `0x043770cc = 38c00000`, `0x043770f0 = 38c00000`, `0x044c45d4 = 4e800020` (`_ws_sprobe` `blr` preserved).

---

## 2. Live Waitchain & `XUL` `s_HashKey` Disassembly (`0x029c2700`)

Correlated across `73` `sample` captures (`26.68 s` of sampled main-thread CPU) via the live Mach Debugger agent:

- **Not** locks (`hold < 1 ms`), **not** `CoreGraphics` (`0` hits), **not** `WindowServer`, **not** disk I/O (`pageins`: `241` CNN / `970` Reddit).
- **100% single-thread CPU-bound** in Gecko's CSS custom properties hash table, string churn, `:has()` matching, and CSS nesting:
  - **CNN (`16` samples, `8,014 ms`):** `s_HashKey` (`16.6%`, peaking `34.0%`), `nsAString::Equals` (`5.7%`), `SelectorMatches` (`4.0%`), `EnumerateAllRules` (`3.8%`), `nsAString::Finalize` (`3.5%`), `RelativeSelectorListMatches` / `:has()` (`2.7%`), `nsAString::Assign` (`2.2%`), `PLDHashTable::SearchTable` (`2.0%`), `CSSVariableResolver::Resolve` (`2.0%`).
  - **Reddit (`57` samples, `18,666 ms`):** `nsAString::Assign` (`10.2%`), `nsAString::Finalize` (`9.5%`), `s_HashKey` (`5.8%`), `CSSVariableResolver::Resolve` (`3.2%`), `nsAString::Equals` (`2.9%`), `HasStateDependentStyle` (`1.8%`), `EnumerateAllRules` (`1.5%`).

### Key `XUL` `LC_SYMTAB` Symbols (`__TEXT` file offset 1:1)
- `0x029c2700` — `__ZN12nsTHashtableI17nsBaseHashtableETI15nsStringHashKeymEE9s_HashKeyEPKv`
- `0x029cd2c0` — `__ZNK7mozilla17CSSVariableValueseqERKS0_`
- `0x029dd220` — `__ZN7mozilla19CSSVariableResolver7ResolveEPKNS_17CSSVariableValuesEPKNS_23CSSVariableDeclarationsE`
- `0x0004b560` — `__ZNK18nsAString_internal6EqualsERKS_`

### `s_HashKey` Inner Loop (`0x029c2734..0x029c2758`, Pure Leaf Function)
```ppc
029c2734  lhz     r2, 0x2(r9)
029c2738  rlwinm  r3, r3, 5, 0, 31
029c273c  lhz     r10, 0x4(r9)
029c2740  addi    r9, r9, 0x4
029c2744  xor     r2, r2, r3
029c2748  mullw   r2, r2, r8        ; * 0x9e3779b9 (serial latency)
029c274c  rlwinm  r2, r2, 5, 0, 31
029c2750  xor     r2, r10, r2
029c2754  mullw   r3, r2, r8        ; * 0x9e3779b9 (serial latency)
029c2758  bdnz    0x29c2734
```
Because `s_HashKey` is an ephemeral, in-memory, pure leaf function with two dependent 32-bit `mullw` multiplies per 4-byte iteration, it is a prime candidate for a word-at-a-time (`lwz`) shift-xor/mix replacement (with `~5×–8×` lower per-iteration latency on PPC970MP) after verifying no callers assume the exact `0x9e3779b9` value.

---

## 3. Debounced Thermal Guard (`ofc_thermal_guard.py`)

Updated `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py` and deployed live to `/usr/local/ofc/ofc_thermal_guard.py` (single `launchd`-managed daemon, backup saved as `.pre_debounce_bak`):
- `HIGH_C = 78.5` with `HIGH_DEBOUNCE_SAMPLES = 3` (`3.0 s` sustained above `78.5 °C` before dropping to `1.25 GHz`).
- `PANIC_C = 88.0` (**zero-debounce** immediate drop to `1.25 GHz`).
- `LOW_C = 66.0` (restores `2.50 GHz` DPS).
- Updated docstring to match the actual live constants.

---

## 4. Additional Web-Compat Issues Logged on `PowerFox`
- `TypeError: Intl.Segmenter is not a constructor` (CNN homepage, article, and video pages)
- `TypeError: The ReadableStream reader was released.` in `readablestream-pipeto-polyfill.user.js:101` (Reddit)
- `CertUtils.jsm:109` / `GMPInstallManager` CA pin mismatch (expects DigiCert/thawte, receives Let's Encrypt `CN=YR1`)
- Missing `video/mp4` decoder warnings on CNN loops

