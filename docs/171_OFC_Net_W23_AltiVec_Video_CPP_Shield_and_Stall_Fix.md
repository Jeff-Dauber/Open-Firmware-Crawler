# 171 — OFC-Net Wave 23: AltiVec Video Loops, Native C++ Pre-Connect Shield, `ofc-vidplay` Probe Fix & `OFC-Companion v1.1.1`

**Date:** 2026-12-23
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, Mac OS X `10.8.5-OFC1` / `Darwin 12.5.0`)
**Scope:** All Wave 23 fixes **excluding** the `en0` Windows 11 host filtering proxy.
**Patch Export:** [`patches/ofc_net/70_w23_altivec_video_and_cpp_shield.patch`](../ofc-net/patches/70_w23_altivec_video_and_cpp_shield.patch) (`1,120` lines, `.cpp`/`.cc`-only — zero `.h` ABI changes).
**Evidence Folder:** `captures/phase_g_w23/`

---

## 1. Summary of Changes

1. **PowerISA 2.01 AltiVec Video Pipeline (`.cpp`/`.cc`-only):**
   - `platform/media/libyuv/source/row_common.cc` (`I422ToRGBARow_C`) & `platform/gfx/ycbcr/scale_yuv_argb.cpp` (`I422ToRGBARow_AltiVec`): 8-pixel AltiVec YUV→RGBA conversion (`[255, B, G, R]` big-endian layout) using `vmuleuh`/`vmulouh`/`vmulesh`, 32-bit `int32_t` intermediate adds (preventing `int16_t` overflow past `32,767`), `vsraw(6)`, `vpkswss`/`vpkshus` saturating clamps, and scalar tail. Verified via `powerpc-apple-darwin10-otool -tV` on `row_common.o`.
     - **Key catch:** W22's `_I422ToRGBARow_C` hotspot (`24.6%` W22 / `31.4%` W23a) came from `_I420ToRGBAMatrix` (`convert_argb.cc:4398`), which calls `I422ToRGBARow_C` in `row_common.cc` directly and bypassed `scale_yuv_argb.cpp`. Vectorizing `row_common.cc` directly produced a **`31×` drop**.
   - `platform/gfx/skia/skia/src/core/SkBlitMask_D32.cpp` (`A8_RowProc_Opaque`): 4-pixel AltiVec fast path with `0`-skip, `0xFF`-copy, and exact `uint16_t` `vec_mladd` `SkPMLerp` (`max = 255 × 256 = 65,280 < 65,536`).
   - `platform/gfx/skia/skia/src/core/SkBitmapProcState.cpp` (`S32_opaque_D32_filter_DX_PPC`): hoisted `subY == 0 || row0 == row1` 1D horizontal loop, flat-quad `diff == 0` skip, and 4-pixel separable `uint16_t` AltiVec bilinear `vec_mladd` (`max = 255 × 16 × 16 = 65,280 < 65,536`).
   - `XUL` relinked cleanly with `@loader_path/libatomic.1.dylib` (verified via `otool -L`).

2. **Zero-XPConnect Native C++ Pre-Connect Shield (`platform/netwerk/protocol/http/nsHttpChannel.cpp`):**
   - Static binary-searched `kOfcAllowExact` (`26`), `kOfcAllowSuffix` (`3`), and `kOfcBlockSuffix` (`174`) executed right before `CallOnModifyRequestObservers()` inside `nsHttpChannel::BeginConnect()`.
   - Media shield rules: drops `i.ytimg.com/an_webp/*` and `googlevideo.com/videoplayback` with `oad=`/`adformat=` (removed `ctier=l` drop); redirects `i.ytimg.com/vi(_webp)?/<id>/(maxresdefault|sddefault|hq720|hqdefault)` → `mqdefault.jpg` and `media.cnn.com` `w=>640` → `w=640&q=70&ofc_ds=1`.
   - Uses UXP `nsIURI::GetPath(...)` (not `GetPathQueryRef`).
   - Lazy main-thread `nsIObserver` on `"ofc-net-read-shield-stats"` returns atomic counters as JSON.
   - `patches/ofc_net/54_internaluserscripts.js`: gates JS `http-on-modify-request` behind `ofc.net.shield.js_fallback` (default `false`), removes `ctier=l`, and merges live C++ stats into `:4256/status` & `:4256/media_stats` (`"engine": "cpp"`).

3. **YouTube Userscript Cleanup (`patches/ofc_net/youtube-video-first.user.js`):**
   - High-specificity `#secondary` CSS rules re-appended as last child of `<head>` (`secondaryDisplay: "none"`, `secondaryWidth: 0`).
   - Non-`/watch` `<video>.play()` blocker stops inline homepage hover previews without relying on stripped cross-origin `Referrer` paths.
   - Removed intrusive `HTMLCanvasElement.prototype.getContext` WebGL `null` override, `250 ms` (`4 Hz`) `requestAnimationFrame` throttle, and `sendBeacon`/`fetch`/`XHR` monkey-patching so YouTube's first-party player state machine runs normally.

4. **`ofc_yt_bridge.py` (`:4255`) Probe & User-Agent Propagation:**
   - Added non-DRC original audio sorting (`itag 140` then `139`).
   - Updated `_probe_stream_url` to probe both `Range: bytes=0-2047` and (when `total > 1 MB`) `Range: bytes=1048576-1050623` so unauthenticated YouTube `innertube_ios` DASH URLs that return `HTTP 403` past `1 MB` fall through to `resolve_with_ytdlp`.
   - Propagated per-format `http_headers["User-Agent"]` (`ua` / `audio_ua`) from `yt-dlp` into `_run_stream_worker`.

5. **`OFC-Companion v1.1.1` (`tools/ofc_companion/OFCCompanion.m`):**
   - Replaced clipped Unicode status dot (`●`/`○`) on `NSStatusItem` with crisp `NSImage` dot (`make_status_dot`) + padded `@"OFC "` title so the trailing `C` is completely unclipped.
   - Cross-compiled with `-std=gnu99`, corrected bundle executable name to `OFCCompanion` and `Info.plist` version to `1.1.1`, packed to `OFC-Companion.app.tar.gz` (`13 KB`).

---

## 2. Live G5 Verification Results

### 2.1 Active Parent Video Mach Profile (`w23_watch_parent_active.json`, 15s @ 20 Hz)

| Metric / Hotspot | W22 Baseline | W23a (`scale_yuv_argb.cpp` only) | W23b (`row_common.cc` + AltiVec Skia) | Result |
| --- | ---: | ---: | ---: | --- |
| Active parent samples | — | `296` | **`196`** | **`-33.8%` total parent CPU** |
| `_I422ToRGBARow_C` | `24.6%` | `93` (`31.4%`) | **`3` (`1.5%`)** | **`31×` reduction** |
| `A8_RowProc_Opaque` | `15.7%` | `14` (`4.7%`) | **`13` (`6.6%` of 196)** | **`~2.4×–3.3×` reduction** |
| `S32_opaque_D32_filter_DX*` | `21.6%` | `103` (`34.8%`) | `106` (`54.1%` of 196) | Dominant remaining item (scattered gather — W24 target) |
| `ClampX_ClampY_filter_scale` | — | `4` (`1.4%`) | `13` (`6.6%`) | Secondary W24 target |

### 2.2 Visual Verification (`captures/phase_g_w23/w23_youtube_verified.png`)
- **YUV Colors:** Verified exact (green leaves, brown trunk, yellow apples, purple-gray bird, orange beak/feet, pastel sky — zero R/B swap or corruption).
- **Video-First Layout:** `#secondary` computed `display: "none"`, `width: 0`, full-width player, tab speaker icon lit, `Popout Player (:4255)` button visible.
- **Menu Bar (`OFC-Companion v1.1.1`):** Crisp green `NSImage` dot next to unclipped **`OFC`**; `:4250/status.json` confirms `"version":"1.1.1"`, `"mc_connected":true`, `"mc_version":"v2.4"`, `"mc_link_mode":"mc-push"`.

### 2.3 `ofc-vidplay` (`:4255`) Audio Verification
- **Local muxed H.264+AAC MP4 (`/tmp/ofc_test_sample.mp4`):**
  - `OPEN OK: h264 1920x1080 -> 640x360 audio=ON(44100Hz)`
  - `pts=1.93s frames=59 dropped=0 fps=29.4 audio_pkts=248 vq=108 aq=67`
  - CoreAudio `defaultOutDev=39 isRunningSomewhere('gone')=1`.
- **Unauthenticated YouTube `innertube_ios` DASH (`aqz-KE-bpKQ`):**
  - Direct probe on the G5 confirmed `itag 140` returns `HTTP 206` on `bytes=0-262143` and `bytes=0-1048575`, then **`HTTP 403`** at `bytes=1048576-1310719` (`itag 139` returns `HTTP 403` on `bytes=0-1048575`). Video plays smoothly at `30.0 fps`, `dropped=0`, while unauthenticated DASH audio past 1 MB is rejected server-side by YouTube.

### 2.4 C++ Shield & Homepage Verification (`captures/phase_g_w23/w23_final_summary.json`)
- **Shield Engine:** Confirmed **`"engine": "cpp"`** (`allowed: 294`, `blocked: 10`, `googlevideoAllowed: 28`, **`ytThumbDownscaled: 7`**).
- **CNN (`cnn.com`):** `domNodes: 5658`, `images: 118/118 loaded`, `shield: allowed=252, blocked=9 (cpp)`. Note: `cnnImgDownscaled: 0` (`maxW: 1280`, `otherLarge: 5`), likely due to CNN image query parameters/CDN hosts not using `w=` on `media.cnn.com` — follow-up for W24.
- **YouTube Homepage (`youtube.com`):** `load_ms: 14,685 ms`, `ytThumbDownscaled: 7`, `hover_sweep`: `3/3` hovered (`videos_after_hover: []` — zero inline hover `<video>` previews spawned), `avgLatencyMs: 4368` (one `12,872 ms` spike during initial hydration).

### 2.5 Root-Cause Diagnosis of YouTube `~1:02` (`ct=62.148s`) Stall
- Both W23a (with WebGL `null` + `rAF` throttle + `fetch`/`XHR` blocks) and W23b (with all of those removed) buffered to `[[0, 62.2]]`, paused at `ct=62.137–62.148s` (`rs=2`), logged `too much recursion` in `ytmainappweb` `m=late,app` lines `648`/`655`/`843` (Polymer `UAX` `super.setAttribute` / `_propertiesChanged`), and reset the `<video>` element (`ct=0, rs=0`).
- `movie_player.getVideoData()` and `getStatsForNerds()` reported:
  - `"errorCode": "ump.spsrejectfailure"`
  - `"debug_info": "USDAI, SABR, s:80 t:0.00 b: P pbs:5194"`
- **Conclusion:** Removing `ctier=l` and `rAF`/`fetch`/`XHR`/`getContext` overrides did not change the `62.2 s` cap because the server rejects unauthenticated `c=WEB` `SABR` continuation (`ump.spsrejectfailure`), not our client shield. We do not attempt to bypass YouTube's SPS/SABR protection.

---

## 3. Open Wave 24 Targets
1. **Scattered bilinear gather in `S32_opaque_D32_filter_DX_PPC` (`106` samples, `54.1%` of remaining `196`) & `ClampX_ClampY_filter_scale` (`13` samples):** optimize UV/coordinate setup and cache-line locality, or pre-scale decoded frames once per frame before compositing.
2. **CNN `media.cnn.com` downscaler (`cnnImgDownscaled: 0`):** inspect live `maxW: 1280` image URLs on CNN to catch non-`w=` query formats/hosts.
3. **YouTube homepage hydration hover latency (`12.8 s` max spike):** verify hover latency after full idle hydration.
4. **Windows Firewall rule for inbound TCP `:4249`:** optional if `2-way` link mode (vs current `mc-push`) is desired for `OFC-Companion v1.1.1`.
