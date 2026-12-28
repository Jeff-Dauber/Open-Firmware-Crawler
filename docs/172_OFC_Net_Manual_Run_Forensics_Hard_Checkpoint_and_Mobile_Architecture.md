# 172 — OFC-Net Manual Run Forensics, `w23-hard-checkpoint` Benchmark & Mobile Browser Architecture

**Date:** 2026-12-23
**Git Checkpoint Tag:** `w23-hard-checkpoint` (private GitLab `origin` on both `OFC` and `OFC-Net`)
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)
**Evidence Files:**
- `captures/phase_g_w23/user_manual_spacex_forensics.json`
- `captures/benchmarks/w23_hard_checkpoint.json`
- [`tools/ofc_net_regression_bench.py`](../ofc-net/ofc_net_regression_bench.py)

---

## 1. Forensics From Manual YouTube Run (`SpaceX Starship 16`, `zySCSXhjSiQ`)

User reported: *smooth video, ads mostly bug out and skip, zero audio, playback fails after ~30 seconds.*

1. **Why ads mostly skipped/bugged out:** The native C++ shield in `nsHttpChannel.cpp` aborts ad hosts (`doubleclick.net`, `googlesyndication.com`, etc.) and `googlevideo.com/videoplayback` requests containing `oad=`/`adformat=`, causing pre-roll ad initialization to error out and skip straight to main content.
2. **Why audio was completely silent (2 confirmed root causes + 1 hardware check):**
   - **Root Cause A (Player DOM swap):** After the ad skip, YouTube left two `<video>` elements in the DOM. `videos[0]` was reset (`ct=0, rs=0, paused=true`), while `videos[1]` held the actual stream (`readyState: 3, buffered: [[0, 28.76]], mozHasAudio: true, mozChannels: 0, mozSampleRate: 0`) — and **`videos[1].muted` was `true`**. Meanwhile `prefs.js` had `media.autoplay.allow-muted = false` and `basilisk.js` had `media.autoplay.enabled = false`.
   - **Root Cause B (Confirmed PPC32 Big-Endian Bug in `AppleATDecoder.cpp:598–605`):**
     ```cpp
     #if defined(MOZ_SAMPLE_TYPE_FLOAT32)
       mOutputFormat.mBitsPerChannel = 32;
       mOutputFormat.mFormatFlags = kLinearPCMFormatFlagIsFloat | 0;
     #elif defined(MOZ_SAMPLE_TYPE_S16)
       mOutputFormat.mBitsPerChannel = 16;
       mOutputFormat.mFormatFlags = kLinearPCMFormatFlagIsSignedInteger | 0;
     ```
     `AppleATDecoder` omits **`kAudioFormatFlagsNativeEndian | kLinearPCMFormatFlagIsPacked`**, emitting little-endian PCM into host big-endian `AudioData`, whereas `cubeb_audiounit.cpp:1257–1267` properly expects `CUBEB_SAMPLE_FLOAT32BE` (`kAudioFormatFlagIsBigEndian | kLinearPCMFormatFlagIsPacked`).
   - **Hardware State Verified:** `Burr Brown PCM3052` (`Onyx`), `defaultOutDev = 39`, `runningSomewhere ('gone') = 1`, `ch=0 vol = 0.645`, `mute = 0`, `IOAudioSelectorControl = IntSpeakers` (`hw_level = 230/255`). Local muxed MP4 playback via `ofc-vidplay` (`:4255`) confirmed hardware audio works (`audio=ON(44100Hz)`, `audio_pkts=248`, `CoreAudio 'gone'=1`).
3. **Why playback stopped at ~30–47s (`0:47 / 10:19` on screen):**
   - `movie_player.getVideoData()` returned **`"errorCode": "ump.spsrejectfailure"`** and `getStatsForNerds()` reported **`"debug_info": "USDAI, SABR, s:80 t:0.00 b: P pbs:12420"`**.
   - Resource timing on `googlevideo.com/videoplayback` showed the exact cutoff: `rn=16` (`sabr=1`) transferred **`317,765 B`** (success), then `rn=17` through `rn=26` each returned **`1,047 B`** (server rejection payload).
   - Simultaneously, `plugin-container` (`PID 4616`) burned **`50.6%` CPU / `686.6 MB` RSS** hitting repeated **`too much recursion`** errors in `ytmainappweb` `m=late,app` lines `648 / 655 / 843` (Polymer `UAX` `super.setAttribute` / `_propertiesChanged` feedback loop).
4. **Telemetry bug fixed inline (`54_internaluserscripts.js`):** `:4256/console` was truncating at `32,398` bytes because `nsIAsyncStreamCopier::init` received `aTarget = null` and `openOutputStream(0, 0, 0)`. Switching to `nsIEventTarget` (`@mozilla.org/network/stream-transport-service;1`) + `openOutputStream(0, 65536, 32)` eliminated truncation (`"console_truncated": false`, `97` entries read cleanly).

---

## 2. Locked Regression Baseline: `w23-hard-checkpoint`

All future waves compare directly against `captures/benchmarks/w23_hard_checkpoint.json` via `python tools/ofc_net_regression_bench.py --tag <wave> --compare captures/benchmarks/w23_hard_checkpoint.json`:

| Metric | `w23-hard-checkpoint` Baseline | Notes |
| --- | ---: | --- |
| **Suite A:** local MP4 `webaudio_max_rms` | `0.0` (`found: false`) | `file://` tab didn't expose `<video>` to `tab_cmd` — switch Suite A to loopback HTTP HTML wrapper in W24 |
| **Suite A:** CoreAudio `defaultOutDev` / `'gone'` / `vol` / `mute` | `39` / `1` / `0.645` / `0` | Hardware unmuted |
| **Suite B:** CNN load to `complete` (`ms`) | **`13,060 ms`** | `domNodes: 5,552`, `116/116` imgs |
| **Suite B:** CNN shield (`allowed` / `blocked` / `engine`) | `136` / `1` / `cpp` | `parent: 217.7 MB`, `content: 532.0 MB` (`267.9%` CPU during load) |
| **Suite B:** CNN `cnn_img_ds_delta` (`maxW: 1280`) | **`0`** | **Smoking gun found:** CNN URL is `q=w_1280,c_fill/f_webp` (underscore `w_`, not `w=`)! |
| **Suite C:** YouTube home load to `complete` (`ms`) | **`15,962 ms`** | `domNodes: 1,309`, `yt_thumb_ds_delta: 6` |
| **Suite C:** YouTube hover sweep (`4/4` hit) | `avg 3,761.5 ms` / `max 14,402 ms` | `videos_after_hover: 0` (no hover preview videos spawned) |
| **Suite D:** YouTube watch `max_current_time_s` | **`62.113 s`** (`rs=2`) | `buffered: [[0, 62.2]]`, `errorCode: "ump.spsrejectfailure"` |
| **Suite D:** YouTube watch `domNodes` / `#secondary` | `4,865` / **`block`** | `#secondary` flipped back to `block` after Polymer finished mounting |
| **Suite D:** `too_much_recursion_count` / `webgl_warn_count` | **`16`** / **`15`** | `console_total: 97`, `console_truncated: false` |
| **Suite D:** `parent_proc_end` / `content_proc_end` RSS | `242.1 MB` / **`718.5 MB`** | Total `~960.6 MB` |
| **Suite D:** Parent active Mach samples (15s) | **`287`** (`th0` `96.3%` idle) | `S32_opaque_D32_filter_DX_PPC` `114 (39.7%)`, `_I422ToRGBARow_C` `33 (11.5%)`, `A8_RowProc_Opaque` `19 (6.6%)`, `decal_filter_scale` `11 (3.8%)`, `___fixunssfdi` `4 (1.4%)` |
| **Suite D:** Content active Mach samples (15s) | **`409`** (`th0` **`99.0%` ON_CPU**) | `_avcodec_default_get_buffer2` `33 (8.1%, LR 14.3%)`, `_av_parser_iterate` `28 (6.8%)`, `PLDHashTable::SearchTable` `24 (5.9%)`, `nsAString::Assign` `15 (3.7%)`, `CellIsMarkedGrayIfKnown` `13 (3.2%)` |

---

## 3. How Modern Mobile Browsers Solve Request Storms & UI Hangs

1. **Chromium/Blink (`ResourceLoadScheduler` on Android Go / constrained mobile):**
   - Classifies every subresource (`VeryHigh` critical CSS/parser-blocking JS → `Medium`/`Low` images → `Idle` analytics/prefetch).
   - Caps concurrent in-flight requests per host and globally based on device memory/cores.
   - Paces chunked script evaluation & yields to the compositor thread between tasks to protect input responsiveness (keeping long tasks `< 50 ms`).
2. **Firefox/GeckoView (Necko Request Tailing & Pacing):**
   - Uses `nsIClassOfService` flags + `network.http.tailing.enabled` to hold back known third-party tracking/analytics requests until core page resources complete or `DOMContentLoaded` fires, and maps them to low HTTP/2/HTTP/3 urgency.
3. **What maps cleanly onto `OFC-Net` (UXP on `4× PPC970MP`, Darwin 12.5):**
   - *Available & safe (verified by Blind Reviewer B):*
     - Mobile-grade Necko concurrency & pacing prefs: `max-connections = 64` (well under Darwin 12.5's `256` `RLIMIT_NOFILE`), `max-persistent-connections-per-server = 4` (or `6` if H1 fallback queues), `spdy.default-concurrent = 24`, `pacing.requests.hz = 30` (cuts timer wakeups `4×` vs `120 Hz`), `min-parallelism = 4`, `burst = 6`.
     - Soft priority in `nsHttpChannel::BeginConnect()`: `SetPriority(nsISupportsPriority::PRIORITY_LOWEST)` + `mClassOfService |= nsIClassOfService::Throttleable` on non-critical third-party subresources (explicitly **exempting** `googlevideo.com`, media, stylesheets, `XHR`, and `fetch`).
   - *NOT in UXP (do NOT use):* `nsIClassOfService::Tail` does not exist in UXP, and `nsIClassOfService::Follower` **hard-blocks on HTTP/1** (risking deadlocks on CNN/Reddit/YouTube if a `Leader` depends on a 3p CDN resource).

---

## 4. Should We Port a Modern Browser Instead of Optimizing `OFC-Net`?

Cross-checked with `Rust PPC32-Darwin Architect`: **No — right now a modern browser port would be dramatically slower and take months/years before rendering competitively on `4× PPC970MP @ 2.5 GHz` / `5 GB` RAM / `GeForce 6600`.**

| Dimension | `OFC-Net` (UXP PPC32 BE) | Modern Chromium / Firefox / WebKit / Ladybird |
| --- | --- | --- |
| **JS Execution** | **Live PPC32 Baseline + Ion JIT** (`8×–25×` faster) | **No PPC32 BE JIT** in V8 (`ppc64le` only), SM 128+, JSC, or Ladybird — interpreter-only (`10×–20×` slower) |
| **Compositing / GPU** | Software Skia + AltiVec (`blit_row` `36×`, `I422ToRGBA` `3×–31×`) | WebRender / Viz assume Metal/Vulkan/GL 3.3+ (NV43 is GL 2.1 ceiling); `swgl`/SwiftShader burns heavy CPU |
| **RAM Footprint** | `~850–960 MB` (`ofc-net` + `plugin-container`) | `2.5–4.0 GB` baseline on YouTube + Reddit (swap thrash on `5 GB`) |
| **Rust / LLVM Toolchain** | Already cross-builds in `~15–50s` incrementally | Upstream LLVM dropped `powerpc-apple-darwin`; `rustc_codegen_gcc` needs patched `libgccjit` + `10.5.sdk` `std` shims |
| **Polymer / SABR Pain** | Targeted pref/shim fixes + `:4255` `ofc-vidplay` offload | Modern browsers also constantly chase YouTube SABR changes |

**Verdict:** Stay on `OFC-Net`, fix the audio endianness/mute path, stop the Polymer recursion storm, apply mobile-grade Necko pacing + CNN `w_` downscaling, and eliminate the remaining `69.9%` parent scaling hotspot (`S32_opaque_D32_filter_DX_PPC` + `ClampX_ClampY_filter_scale` + `decal_filter_scale` + `___fixunssfdi`).

---

## 5. Parallel Agent Cross-Check Summary
- **`Mach Debugger`:** Confirmed `_I422ToRGBARow_C` collapsed; flagged `S32_opaque_D32_filter_DX_PPC` + `ClampX_ClampY_filter_scale` + `decal_filter_scale` + `___fixunssfdi` = **`69.9%` of parent video CPU**. Recommended fused scale-during-YUV / integer-snap / `kNone` nearest for `<video>`, and replacing `float → uint64_t` `___fixunssfdi` with integer math.
- **`Rust PPC32-Darwin Architect`:** Confirmed modern browser ports lack PPC32 BE JIT, GPU support, RAM headroom, and upstream Rust/LLVM targets.
- **`Blind Reviewer A`:** Confirmed `AppleATDecoder.cpp:598–605` omits `kAudioFormatFlagsNativeEndian | kLinearPCMFormatFlagIsPacked` on PPC32 BE; flagged `videos[1].muted === true` and `mozChannels: 0` (legacy/unpopulated until decode starts).
- **`Blind Reviewer B`:** Verified `SetPriority` + `Throttleable` safety in `BeginConnect()`; warned `Tail` is absent and `Follower` deadlocks H1; approved `64 / 4 / 24 / 30 Hz / burst 6`.
