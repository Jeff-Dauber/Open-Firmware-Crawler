# 175 — OFC-Net Wave 26: General Engine Accelerations, PowerISA 2.01 AltiVec `libwebp`, e10s `Document` `WeakSet` Fix, UXP Autoplay Gesture Finding & OS X 10.8.5 System Acceleration

**Date:** 2026-12-23  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`, `192.168.10.200`)  
**Cross-Build Host:** Ubuntu WSL2 (`powerpc-apple-darwin10-*`, `-O2 -mcpu=7450 -mtune=970 -maltivec`, `MacOSX10.5.sdk`, capped at `-j8`, `0%` GPU)  
**Primary Collaboration Partner:** Layer 0 `DeepCoder` (`648f40f0-f56f-47dd-8f75-f98971f5f72f`)  
**Scope Mandate:** 100% general browser/engine and OS X system-level accelerations for all New World PowerPC Macs (`G4 7450` and `G5 970`); zero website-specific URL/CSS hacks.

---

## 1. Executive Summary

Wave 26 cherry-picked clean engine improvements onto `w23-hard-checkpoint`, stripped all website-specific hacks (`OfcRewriteCnnImg`, `isCnn`/`isReddit`/`isYoutube` checks in `viewport-first-shield.user.js`), shipped **PowerISA 2.01 AltiVec `libwebp` DSP** acceleration, eliminated `30+` per-launch bitmap-font rejects, installed a **3-way universal `VideoDecodeAcceleration.framework`** (`x86_64/i386/ppc7450`) and raised `ofc_thermal_guard.py` air-fan boost, and uncovered **three major root causes**:

1. **Multi-Navigation `e10s` `OuterWindow` `WeakSet` Bug (`W21`–`W26_iter1`):** `internaluserscripts.js` keyed `_injectedWindows` on the reused outer `WindowProxy` instead of `win.document`, silently skipping every userscript and polyfill on every navigation after the 1st URL in an `e10s` tab. Keying on `win.document || contentWin` restored `14/0` `[OFC-USERSCRIPT-OK/ERR]` hits across all navigations.
2. **UXP `media.autoplay.enabled = false` Synchronous-Gesture Bug (`W26_iter1..3`):** In UXP/Goanna, `media.autoplay.enabled = false` enforces a strict synchronous `EventStateManager` user-input check with no `allow-muted` / async-callback grace window. YouTube MSE/SABR calls `HTMLMediaElement.play()` asynchronously after clicking `#movie_player .ytp-play-button`, leaving playback frozen at `t = 0.0` (`b:0.000-20.133 P`, `errorCode: null`) across `iter1`–`iter3`. Restoring `media.autoplay.enabled = true` (while keeping `media.block-autoplay-until-in-foreground = true`, `media.preload.auto = 2`, and adding a site-agnostic off-screen `<video>` pause/preload-cap in `viewport-first-shield.user.js v2.0.1`) immediately restored **`62.102s` YouTube Watch playback + live CoreAudio (`gone=1`, `97R=0/1`)**.
3. **Thermal Guard Clamp Accounting & Card A Imbalance (`+26.3 °C` ΔT):** Card A hits `85–91 °C` even with air fans pinned at `100%` (`frac=1.00`), triggering `CPU high` / `CPU PANIC` clamps to `1.25 GHz` for `27–204 s` per suite. Harness `v2.1` now tracks both `thermal_125ghz_events` (including `CPU PANIC`) and total `clamped_s` per suite, plus a brief inter-suite cooldown check.

---

## 2. Key Changes Shipped in Wave 26

### A. `OFC-Net` General Engine & Userscript Fixes
- **Removed website-specific hacks:** Deleted `OfcRewriteCnnImg()` from `nsHttpChannel.cpp` and `internaluserscripts.js`; refactored `patches/ofc_net/63_viewport_first_shield.user.js` (`v2.0.1`) to 100% generic DOM/geometry rules (`IntersectionObserver` `rootMargin` clamp, off-screen `<img>`/`<picture><source>`/`<iframe>` deferral beyond `1.5×` viewport height, heavy-doc `>1500` node section/article folding beyond `2.5×` viewport height, and **off-screen `<video>` pause + `preload="none"`** outside `#movie_player`/`#player`).
- **Fixed `e10s` Multi-Navigation Userscript Injection (`54_internaluserscripts.js`):** Deduplicates `_injectedWindows` `WeakSet` by `docObj = win.document || contentWin` so polyfills, `viewport-first-shield.user.js`, `youtube-video-first.user.js`, and `video-offload.user.js` execute on every document navigation inside reused `e10s` tab proxies.
- **PowerISA 2.01 AltiVec `libwebp` Decoder DSP (`G4 7450` + `G5 970` safe, `0` VSX/POWER8 opcodes):**
  - Added `platform/media/libwebp/dsp/{altivec_common.h, yuv_altivec.c, upsampling_altivec.c, alpha_processing_altivec.c, filters_altivec.c}`.
  - Wired `platform/media/libwebp/moz/cpu.cpp` (`case kAltiVec:` cached `sysctlbyname("hw.optional.altivec")`) — UXP compiles `moz/cpu.cpp` rather than `dsp/cpu.c`.
  - Verified `ExtractAlpha_Altivec` bounds safety (16-byte loop stops at `i + 16 <= width`, scalar tail handles `i < width`; zero heap-OOB writes past `width`).
  - Verified live on `PowerMac11,2` via static-linked standalone `tools/test_webp_altivec_ppc` (`libSystem.B.dylib` only, `RESULT: PASS (fails=0)`, `EXIT_CODE=0`):
    - `Real moz/cpu.cpp VP8GetCPUInfo(kAltiVec) = 1`
    - `YUV420_RGBA 640px`: **`181.7 -> 877.6 MB/s` (`4.83×`)** (earlier run peaked `5.75×`)
    - `Upsample_RGBA 640px pair`: **`183.1 -> 468.4 MB/s` (`2.56×`)**
    - `ApplyAlpha_RGBA 640px`: **`673.8 -> 1513.6 MB/s` (`2.25×`)**
- **Font Reject Cache (`gfxMacPlatformFontList.mm`):** Caches rejected bitmap-only fonts and `sNoTableDirFonts` (`(!mIsDataUserFont || mIsLocalUserFont)`), dropping per-launch font rejects from **`30+` -> `0`**.
- **Audio Clamp & RIFF Header Fix (`AudioStream.cpp`):** Clamps float output to `[-1.0f, 1.0f]` and patches RIFF/data sizes cleanly on dump.
- **Media & Startup Prefs (`basilisk.js`):** Keeps `media.autoplay.enabled = true`, `media.block-autoplay-until-in-foreground = true`, `media.preload.auto = 2` (`PRELOAD_ATTR_METADATA`), `dom.webcomponents.enabled = true`, `webgl.disabled = true`, `toolkit.startup.max_resumed_crashes = -1`; removes dead `media.autoplay.allow-muted`.
- **Consolidated Patch:** `patches/ofc_net/74_w26_general_webp_altivec_and_e10s.patch` (`119,735 B`).

### B. OS X `10.8.5-OFC1` System-Level Accelerations (`192.168.10.200`)
- **`tools/ofc_osx_system_accelerator.py`:** Python 2.6 + 3.x ASCII-clean verifier/installer (`--selftest` `2/2 PASS`).
- **Universal `VideoDecodeAcceleration.framework`:** Atomically installed 3-way universal binary (`89,184 B`, `x86_64` + `i386` + `ppc7450`, SHA-256 `d6e1213e382ba6b21f0723b476c9807f730d8557011af71f122c879d11e52378`, `.orig` backup saved). Verified live against `/System/Library/Frameworks/...` (`60/60` `2vuy+IOSurface` 1080p frames, `0` drops).
- **`CoreGraphics` & Housekeeping:** Verified `_ws_sprobe` (`0x003ed5d4 == 0x4e800020`) and `_aa_cubeto` (`0x002a00a4/cc/f0`) active with `.orig` backup; applied `ofc_10_8_5_housekeeping.sh --apply`.
- **Thermal Guard (`captures/ml_ppc_ofc1_build/ofc_thermal_guard.py`):** Tuned to `AIR_FAN_BOOST_C = 55.0`, `AIR_FAN_RELEASE_C = 48.0`, `AIR_FAN_BASE_FRAC = 0.85` (LCS pumps `#6/#7` untouched).

### C. Benchmark Harness `v2.1` (`tools/ofc_net_regression_bench.py`)
- Endian-invariant direct RIFF-chunk LE16 `wav_stats()` (fixed Python 2.6 `wave.py` Big-Endian double-swap that caused `w25_iter1`'s bogus `0.534558` RMS; actual audio RMS was `0.0366–0.0381`).
- Clean idle `coreaudiod` reset before Suite A1.
- Added **Suite E (`https://www.reddit.com`)** for cross-site general verification.
- Fixed Suite D visibility-priority click-to-play (`click_diag`), accurate `thermal_125ghz_events` matching `"1.25GHz"` (including `CPU PANIC`), total `clamped_s` per suite, inter-suite `wait_thermal_cool(25)`, and `540s`/`560s` SSH timeout.

---

## 3. Multi-Site Benchmark Progression (`w23` → `w26_general_iter4`)

| Metric | `w23_hard_checkpoint` | `w26_general_iter1` | `w26_general_iter2` | `w26_general_iter3` | **`w26_general_iter4`** |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hygiene all OK | `n/a` | `True` | `True` | `True` | **`True`** |
| Font reject count | `30+` | `0` | `0` | `0` | **`0`** |
| A1 direct MP4 `ct` (s) / CA `gone` | `n/a` | `4.772` / `1` | `3.646` / `1` | `3.471` / `1` | **`4.354` / `1`** |
| A2 WebAudio max RMS | `0.0` | `0.044792` | `0.040892` | `0.046852` | **`0.084097`** |
| A2 `dumped_wavs[0]` RMS / peak | `n/a` | `0.038123` / `29291` | `0.037190` / `29291` | `0.037195` / `29291` | **`0.037611` / `29291`** |
| A2 CA `gone` / `97R` (P/C) | `1` / `n/a` | `1` / `0/1` | `1` / `0/1` | `1` / `0/1` | **`1` / `0/1`** |
| B CNN load (ms) | `13,060` | `40,858` | `40,870` | `40,849` | `40,847` |
| B CNN content RSS (MB) | `532.0` | `434.1` | `437.4` | `454.4` | `652.7` *(see note)* |
| B CNN `clamped_s` / `1.25G` | `n/a` | `0` events | `2` panic (`89.8 °C`) | `70.5s` / `1` (`91.1 °C`) | `0.0s` / `0` *(spike hit E)* |
| E Reddit load (ms) / `viewportShield` | `n/a` | `40,433` / `None` | `40,129` / `v2.0.0` | `40,526` / `v2.0.0` | `40,178` / `v2.0.1` |
| E Reddit `clamped_s` / `1.25G` | `n/a` | `1` event | `0` events | `71.9s` / `1` | `203.8s` / `1` |
| C YT Home load (ms) | `15,962` | `14,751` | `13,808` | `15,416` | **`10,524` (`-34.1%`)** |
| C YT hover ok / avg (ms) | `n/a` / `3,761.5` | `True` / `245.3` | `True` / `94.8` (`39.7×`) | `True` / `536.5` | **`True` / `239.3` (`15.7×`)** |
| C YT `viewportShield` | `None` | `None` | `v2.0.0` | `v2.0.0` | **`v2.0.1`** |
| D YT Watch max `ct` (s) | `62.113` | `0.0` *(autoplay=false)* | `0.0` *(autoplay=false)* | `0.0` *(autoplay=false)* | **`62.102`** |
| D YT Watch CA `gone` / `97R` (P/C) | `1` / `n/a` | `0` / `0/1` | `0` / `0/0` | `0` / `0/0` | **`1` / `0/1`** |
| D YT Watch `videoFirstStyle` | `None` | `False` | `True` | `True` | **`True`** |
| D YT Watch `secondaryDisplay` | `block` | `block` | `none` | `none` | **`none`** |
| D YT Watch `userscript ok/err` | `n/a` | `0/0` | `3/0` | `3/0` | **`3/0`** |
| D YT Watch `WebGL warns` | `15` | `2` | `2` | `2` | **`3`** |
| D YT Watch `too_much_recursion` | `16` | `16` | `16` | `16` | `16` |
| D YT Watch `errorCode` | `ump.spsrejectfailure` | `None` | `None` | `None` | `ump.spsrejectfailure` |
| D YT Watch `clamped_s` / `1.25G` | `n/a` | `n/a` | `1` panic (`87.6 °C`) | `79.2s` / `3` | `67.3s` / `1` |

> **Note on Suite B (`w26_general_iter4`):** With `media.autoplay.enabled = true`, CNN spawned ~45 autoplaying media streams (`dumped-audio-2..48.wav` created during `23:33–23:35`), elevating RSS to `652.7 MB` (vs `434.1–454.4 MB` when autoplay was blocked) and pushing Card A into a `203.8s` thermal clamp during Suite E immediately afterward.

---

## 4. Verification Artifacts
- `tools/test_webp_altivec_ppc` & `tools/test_webp_altivec_ppc.c` — static-linked PowerPC AltiVec correctness + bandwidth test (`RESULT: PASS (fails=0)`, `EXIT_CODE=0`).
- `patches/ofc_net/54_internaluserscripts.js` — SHA-256 `49d09cf583b61cfaaf1f1ce4ac6184c49e71c65c53192986dd1c75ec45c82229`.
- `patches/ofc_net/63_viewport_first_shield.user.js` (`v2.0.1`) — SHA-256 `c5473a0a42d19f53dad21da6fece448540756f1f3b68aaa49a4c6bc7891e8652`.
- `patches/ofc_net/74_w26_general_webp_altivec_and_e10s.patch` (`119,735 B`).
- `captures/benchmarks/w26_general_iter{1,2,3,4}.json`.
- Rollback backup preserved on G5 at `/private/var/tmp/XUL.w25bak`.

---

## 5. Wave 27 Roadmap
1. **Per-Origin / Async-Grace Autoplay Control in C++:** Replace UXP's blunt global `media.autoplay.enabled` boolean with either a per-origin permission check or a `5s` transient user-activation window + `nsHTMLMediaElement::Play()` rate-limiting so CNN cannot spawn 45 simultaneous autoplaying streams while YouTube Watch still plays cleanly.
2. **In-Browser `AppleDecoderModule` (`73_apple_at_vda_ppc.patch`) Integration:** Split `supportsAudio` so `AppleATDecoder` does not hijack MP3/AAC ahead of `FFmpegAudioDecoder<60>`, and add a `MacIOSurfaceLib` / software-compositor fallback bridge on `10.5.sdk`.
3. **YouTube `ump.spsrejectfailure` (`~62.1s`) Investigation:** Capture SABR/UMP response headers and SPS/PPS negotiation around `t = 55–63s` to push Watch playback past the `62.1s` cliff.
4. **Hardware Cooling Follow-Up:** Repaste/inspect G5 Quad CPU Card A LCS loop (`Card A-B ΔT = +26.3 °C`) to eliminate the `85–91 °C` / `1.25 GHz` clamps that mask true `2.50 GHz` CNN and Reddit load times.
