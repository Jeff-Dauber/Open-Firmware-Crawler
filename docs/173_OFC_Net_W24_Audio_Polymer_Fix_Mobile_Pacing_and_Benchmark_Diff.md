# 173 — OFC-Net Wave 24: PPC32 Big-Endian WebAudio Fix, Iteration Diagnostics & Benchmark Progression

**Date:** 2026-12-23
**Target:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1`, `Burr Brown PCM3052` / `defaultOutDev = 39`)
**Build Host:** Windows 11 + Ubuntu WSL2, PPC32 cross-toolchain (`-j8`, `0%` GPU to protect Open Weight Dr. GRPO Round 3)
**Baseline Checkpoint:** `w23-hard-checkpoint` (`OFC` `1a8c1d9`, `OFC-Net` `e3f8483`, [docs/172](172_OFC_Net_Manual_Run_Forensics_Hard_Checkpoint_and_Mobile_Architecture.md))
**Final Patch:** [71_w24_audio_mobile_pacing_and_cnn_downscale.patch](../ofc-net/patches/71_w24_audio_mobile_pacing_and_cnn_downscale.patch) (`109` lines)

---

## 1. Executive Summary

Wave 24 resolved a **silent/corrupt PPC32 Big-Endian WebAudio `Float32Array` bug** that had turned real audio samples into `~1.65e+37` IEEE-754 garbage across the JS/WebAudio boundary, validated **end-to-end clean H.264 + AAC playback** (`webaudio_max_rms = 0.055746`, `webaudio_peak = 0.1282`, `webaudio_non_finite = 0`, `167/167` decoded/presented frames, `CoreAudio 'gone' = 1`), and sped up YouTube homepage load and hover latency dramatically while keeping YouTube Watch playback at the server-side `ump.spsrejectfailure` wall (`62.119 s`).

| Key Win | `w23_hard_checkpoint` | `w24_iter5` | Delta |
| --- | ---: | ---: | --- |
| Suite A WebAudio max RMS | `0.0` (suspended) / `1.6547e+37` (Iter 2) | **`0.055746` (`-25.1 dBFS`)** | Valid BE/LE PCM, `peak=0.1282`, `0` NaN/Inf |
| Suite A decoded / presented frames | `null` | **`167 / 167`** | `0` dropped frames, `CoreAudio 'gone'=1` |
| Suite C YouTube Home load | `15,962 ms` | **`9,245 ms`** | **−42.1%** |
| Suite C YouTube Home hover avg | `3,761.5 ms` | **`206.0 ms`** | **18.3× faster** |
| Suite C YouTube Home hover max | `14,402 ms` | **`630 ms`** | **22.9× faster** |
| Suite D YouTube Watch `max_current_time_s` | `62.113 s` | **`62.119 s`** | Restored to server-side `SABR` limit |

---

## 2. Root Causes Discovered (Forensic Chain)

### 2.1 PPC32 Big-Endian WebAudio `Float32Array` Corruption (`1.6547e+37`)
- After adding a trusted `nsIDOMWindowUtils` click on `#arm` in Suite A (`w24_iter2`), `AudioContext.state` transitioned cleanly to `"running"` and `AnalyserNode.getFloatTimeDomainData()` reported **`webaudio_max_rms = 1.6547114229379093e+37`**.
- Checking the IEEE-754 bit pattern proved this was **not** a broken FFmpeg decoder:
  - Big-Endian hex of `1.6547114229379093e+37`: **`0x7d472dbc`**
  - Byte-swapped (`__builtin_bswap32`): **`0xbc2d477d`** = **`-0.010576126f` (`-39.5 dBFS`)** — a completely normal audio sample!
- `ffmpeg-6.1.2-ppc` (`libavcodec.60.dylib`) was already built with `HAVE_BIGENDIAN=1` and emits valid Big-Endian floats.
- However, in TenFourFox/PowerFox (`platform/js/src/vm/TypedArrayCommon.h`, `#ifdef JS_CODEGEN_PPC_OSX`), both `SharedOps` and `UnsharedOps` store `Float32Array` elements in **Little-Endian** in memory and call `__builtin_bswap32` on JS indexed reads/writes.
- `AnalyserNode.cpp` (`GetFloatFrequencyData`, `GetFloatTimeDomainData`) and `AudioBuffer.cpp` (`RestoreJSChannelData`, `CopyFromChannel` from `mSharedChannels`, `StealJSArrayDataIntoSharedChannels`) copied native Big-Endian `float*` straight into/out of `Float32Array` backing buffers with no byte-swap.
- **Fix (W24 Iter 4/5):** Added `#if defined(XP_MACOSX) && (defined(__ppc__) || defined(__POWERPC__))` `mozilla::NativeEndian::swapToLittleEndianInPlace` / `swapFromLittleEndianInPlace` at all five `Float32Array` boundaries in `AnalyserNode.cpp` and `AudioBuffer.cpp`.

### 2.2 Why `AppleDecoderModule` Must Stay Disabled on OS X 10.8 PPC32
- `VideoDecodeAcceleration.framework` on `10.8.5-OFC1` is `i386`/`x86_64`-only (`sIsVDAAvailable == false`), while `AudioToolbox.framework` is native `ppc`.
- In `w24_iter3`, we tested removing the `VDA`/`VT` gate in `AppleDecoderModule::Startup()` so `AppleATDecoder` would handle AAC. That stalled **both** Suite A (`readyState: 1, currentTime: 0, mozDecodedFrames: 1`) and Suite D (`max_current_time_s: 0.0`, `"Media resource blob:... could not be decoded"`).
- **Subtle build trap caught in Iter 4:** Restoring `AppleDecoderModule.cpp` with `shutil.copy2` preserved its older original mtime (`2026-12-22 08:50:32` < `Unified_cpp_dom_media_platforms0.o` `2026-12-23 13:12:01`), so `make` skipped recompiling it until Iter 5 explicitly updated its mtime and deleted `Unified_cpp_dom_media_platforms*.o`.
- Once cleanly reverted (`w24_iter5`), `FFmpegAudioDecoder<60>` immediately decoded AAC cleanly with `167/167` frames and valid `-25.1 dBFS` RMS.
- `AppleATDecoder.cpp`'s `kAudioFormatFlagsNativeEndian | kLinearPCMFormatFlagIsPacked` fix (`kAudioFormatFlagsNativeEndian == 2 == kAudioFormatFlagIsBigEndian` verified via cross-GCC) is kept safely in place for any future Apple AudioToolbox work.

### 2.3 CNN Stellar CDN `&ofc_ds=1` `HTTP 400` & Necko Pacing Diagnosis
- Live `curl` probes on the G5 (`192.168.10.200`) proved CNN's Stellar CDN returns **`HTTP 400 Bad Request`** (`426 B` HTML) when `&ofc_ds=1` is appended after `/f_webp`:
  - `...?c=16x9&q=w_640,c_fill/f_webp&ofc_ds=1` → **`HTTP 400`** (`426 B`)
  - `...?c=16x9&q=w_640,c_fill/f_webp` → **`HTTP 200`** (`10,748 B`, `image/webp`)
  - `...?c=16x9&q=w_1280,c_fill/f_webp` → **`HTTP 200`** (`40,412 B`, `image/webp` — `3.76×` larger)
- In addition, `w24_iter1` set `dom.webcomponents.enabled = false` (breaking YouTube Polymer DOM mounting: `domNodes: 413`, `max_ct: 0.0`) and `w24_iter1/2` applied `PRIORITY_LOWEST | Throttleable` to `media.cnn.com` (because `media.cnn.com != www.cnn.com`).
- Iter 5 reverted `dom.webcomponents.enabled` back to `true`, restored `nsHttpChannel.cpp` (`Unified_cpp_protocol_http*.o` forcibly deleted & rebuilt) and `basilisk.js` Necko defaults (`max-connections=256`, `max-persistent-connections-per-server=8`, `spdy.default-concurrent=100`, `pacing.hz=120`) to isolate whether CNN's `40.8–42.8 s` timeout was caused by W24 patches or live CNN behavior. It remained `42,825 ms` with `blocked_delta: 5` (vs `1` in `w23_hard_checkpoint`), confirming the timeout is **not** from `OfcRewriteCnnImg` or Necko pacing.

### 2.4 YouTube `ensureUnmutedOnWatch` & Internal Userscript Sandbox Fix
- `patches/ofc_net/youtube-video-first.user.js` now binds `ensureUnmutedOnWatch` to `play`, `playing`, `canplay`, and `loadedmetadata` (capture phase) to unmute swapped secondary `<video>` tags after ad-skip unless the user muted manually.
- `patches/ofc_net/54_internaluserscripts.js` `_loadInternalScript()` was updated to wrap scripts in `new Cu.Sandbox(win, { sandboxPrototype: win, wantXrays: false, sandboxName: "ofc-userscript:" + filename })` instead of calling `loadSubScript` directly inside XPCOM `BackstagePass` (where lexical `window` is `undefined`).
- Note: `Suite D` still reported `videoFirstStyle: false` and `secondaryDisplay: "block"` on `w24_iter5` — logging any `loadSubScript` exception explicitly (instead of silent `catch (e) {}`) is queued first in Wave 25.

---

## 3. Full Benchmark Progression (`w23_hard_checkpoint` → `w24_iter5`)

| Metric | `w23_hard_checkpoint` | `w24_iter1` | `w24_iter2` | `w24_iter3` | `w24_iter4` | `w24_iter5` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Suite A: `ctx_state_end`** | *(no btn)* | `suspended` | `running` | `running` | `running` | **`running`** |
| **Suite A: WebAudio max RMS** | `0.0` | `0.0` | `1.6547e+37` | `0.0` | `0.0` | **`0.055746`** |
| **Suite A: WebAudio peak** | `null` | `null` | `null` | `0.0` | `0.0` | **`0.1282`** |
| **Suite A: non-finite samples** | `null` | `null` | `null` | `0` | `0` | **`0`** |
| **Suite A: `readyState` / `currentTime`** | `null` | `4` / `3.82 s` | `4` / `4.357 s` | `1` / `0 s` | `1` / `0 s` | **`2` / `5.759 s`** |
| **Suite A: decoded / presented** | `null` | `120 / 114` | `132 / 130` | `1 / 0` | `1 / 0` | **`167 / 167`** |
| **Suite A: `CoreAudio 'gone'`** | `1` | `1` | `1` | `1` | `1` | **`1`** |
| **Suite B: CNN `load_ms`** | `13,060` | `41,692` | `41,798` | `40,831` | `40,860` | `42,825` |
| **Suite B: CNN `blocked_delta`** | `1` | `5` | `5` | `5` | `5` | `5` |
| **Suite B: CNN `img_ds_delta`** | `0` | `8` | `8` | `8` | `0` | `0` |
| **Suite B: CNN content RSS (MB)** | `532.0` | `548.2` | `556.3` | `478.6` | `463.5` | `523.0` |
| **Suite C: YT Home `load_ms`** | `15,962` | `7,367` | `14,685` | `13,585` | `13,209` | **`9,245`** |
| **Suite C: YT Home `domNodes`** | `1,309` | `413` | `1,308` | `1,309` | `1,308` | `1,309` |
| **Suite C: YT hover avg (ms)** | `3,761.5` | `-1` | `911.5` | `152.5` | `315.6` | **`206.0`** |
| **Suite C: YT hover max (ms)** | `14,402` | `-1` | `1,978` | `450` | `1,360` | **`630`** |
| **Suite C: YT `thumb_ds_delta`** | `6` | `0` | `6` | `3` | `5` | `5` |
| **Suite C: YT `videos_after_hover`** | `0` | `0` | `1` | `2` | `2` | `2` |
| **Suite D: YT Watch `max_ct` (s)** | `62.113` | `0.0` | `62.137` | `0.0` | `0.0` | **`62.119`** |
| **Suite D: `errorCode`** | `ump.spsrejectfailure` | `ump.spsrejectfailure` | `ump.spsrejectfailure` | `None` | `None` | `ump.spsrejectfailure` |
| **Suite D: `too_much_recursion`** | `16` | `0` | `16` | `16` | `16` | `22` |
| **Suite D: `videoFirstStyle`** | `null` | `null` | `null` | `null` | `false` | `false` |
| **Suite D: `secondaryDisplay`** | `block` | `null` | `block` | `block` | `block` | `block` |
| **Suite D: parent active Mach** | `287` | `265` | `291` | `127` | `7` | `288` |
| **Suite D: content active Mach** | `409` | `184` | `428` | `314` | `314` | `439` |

Raw JSON captures:
- `w23_hard_checkpoint.json`
- `w24_iter1.json`
- `w24_iter2.json`
- `w24_iter3.json`
- `w24_iter4.json`
- `w24_iter5.json`

---

## 4. External Bridge (`:4255`) Probe Results

`tools/ofc_vidplay/ofc_yt_bridge.py` was deployed with automatic `yt-dlp` retry on `HTTP 403` inside `_run_stream_worker` and probed against `aqz-KE-bpKQ` (`max_width=640`):
- `0–15 s`: `status: "buffering"`, `resolver: "innertube_ios"`, `last_error: null`.
- `20 s`: `status: "playing"`, `vidplay_pid: 36980`, `last_error: "HTTP Error 403: Forbidden"` (unauthenticated DASH past `1 MB` cap), cleanly stopped via `/stop`.
- Server-side YouTube `SABR` / `SPS` (`ump.spsrejectfailure`) and unauthenticated `403` caps remain honestly documented with zero bypass attempts.

---

## 5. Wave 25 Roadmap

1. **Parent Video Compositor Hotspot (`42.0%` of parent Mach in `w24_iter5`):**
   - `S32_opaque_D32_filter_DX_PPC`: `121` samples (`42.0%`), `_I422ToRGBARow_C`: `45` (`15.6%`), `A8_RowProc_Opaque`: `25` (`8.7%`), `decal_filter_scale`: `8`, `ClampX_ClampY_filter_scale`: `7`, `___fixunssfdi`: `4`, `___fixsfdi`: `3`.
   - First check whether compositor is **redundantly re-scaling identical video frames** or mismatching exact display dimensions (`854×480` → window size) before optimizing the pixel gather loop (informed by `<THIRD_PARTY_GAME>`'s `34.3 → 286.6 FPS` lesson).
2. **Surface Silent Exceptions in `_loadInternalScript()`:**
   - Log `e` to `Services.console` / `/console` instead of silent `catch (e) {}` to fix `videoFirstStyle: false` / `secondaryDisplay: "block"` / `videos_after_hover: 2` on YouTube.
3. **CNN `42.8 s` `window.onload` & Clean `w_640` Rewrite:**
   - Identify which CNN request stays pending past `40 s` (and test re-applying `OfcRewriteCnnImg` **without** `&ofc_ds=1`, which already proved `40,412 B → 10,748 B` WebP `3.76×` smaller via `curl`).
4. **Audio Hygiene Check:**
   - Confirm `FFmpegAudioDecoder<60>` across non-AAC codecs (MP3/Opus/Vorbis) and keep checking `webaudio_max_rms`, `webaudio_peak`, and `webaudio_non_finite == 0` in `ofc_net_regression_bench.py`.
   - Note CoreAudio playbook verified on `PowerMac11,2`: never `kill -9 coreaudiod` (clean `sudo killall coreaudiod` only); verify `dOut=39`, `'ispk'`, `mute=0`, `'gone'=1`.
