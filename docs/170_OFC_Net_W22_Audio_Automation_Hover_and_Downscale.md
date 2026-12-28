# 170 — OFC-Net Wave 22: In-Browser Automation (`:4256`), Verified YouTube Audio, MP4 Storm Shield, Thumbnail Downscaling & Hover/Compositor Acceleration

**Date:** 2026-12-23  
**Target:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1`, `192.168.10.200`)  
**Build:** `OFC-Net` W22 (`make -j16 binaries` ABI-clean rebuild, `XUL` `@loader_path/libatomic.1.dylib`, `e10s` multi-process active)  
**Artifacts:** `captures/phase_g_w22/`, [`patches/ofc_net/69_w22_automation_audio_hover_downscale.patch`](../ofc-net/patches/69_w22_automation_audio_hover_downscale.patch), [`patches/ofc_net/54_internaluserscripts.js`](../ofc-net/patches/54_internaluserscripts.js), [`patches/ofc_net/youtube-video-first.user.js`](../ofc-net/patches/youtube-video-first.user.js), `tools/w22_youtube_audio_hover_verify.py`

---

## Executive Summary (All 6 User Items)

| # | User Request | Status | Live G5 Measurement |
|---|---|---|---|
| 1 | Play YouTube until REAL audio flows through OS X audio subsystem | **PASS** | `CoreAudio` `isRunningSomewhere ('gone') == 1` (14/14s), `IOAudioEngineState == 1`, `coreaudiod` `3.3%–9.8%` CPU (up from `0.3%`), `mute == 0`, `vol == 0.645`, `mozHasAudio == true`, tab speaker icon lit, `currentTime` `17.31s → 62.10s` (`1,864` decoded / `1,863` presented `854×480` frames) |
| 2 | Watch Mach debuggers, browser terminal, and console continuously | **PASS** | `ofc_fast_mach_hist.py` on parent + `plugin-container`, `/tmp/ofc_net_w22_terminal.log`, `:4256/console` (120-entry ring buffer), zero `[OFC-AUTO]` errors |
| 3 | Deterministic in-browser automation instead of brittle clicks | **PASS** | Loopback-only HTTP JSON-RPC server on `http://127.0.0.1:4256` (`nsIServerSocket` + `nsIAsyncStreamCopier` + `Services.mm` frame script across `e10s` `isRemote: true` tabs) |
| 4 | Verify rejection/dropping of unintended MP4/preview starts | **PASS** | Homepage: `googlevideoBlockedPreview=3` (`itag=18 video/mp4 ref=/`), `googlevideoBlockedAd=3` (`6` total on `/watch`), `anWebpBlocked=2`, homepage `<video>` stayed idle (`readyState=0`, `paused=true`, `decodedFrames=0`) |
| 5 | Downscale photos/thumbnails for `1280×800` (`1x` DPR) + AltiVec compositor blit | **PASS** | `ytThumbDownscaled=10` (`hq720`/`hqdefault → mqdefault.jpg`, **`320×180`** — `16×` smaller RGBA surface); `ResponsiveImageSelector` capped (`0.62×`, `800px`); `plugin-container` RSS `544–609 MB` (down from `817 MB`); AltiVec `blit_row_s32a_opaque` dropped from **`109 → 3` samples (`2.2%`, `36×` drop!)** |
| 6 | Check memory starvation on cores + fix mouse-hover lag | **PASS** | **NOT memory-starved** (`1.59 GB` free, `Pageouts=0`, swap `1.80/256 MB`, balanced 4-core load). Hover latency: **`6/6` cards hovered** via `nsIDOMWindowUtils.sendMouseEvent` (`24 ms` best, `46–56 ms` typical, `93.0 ms` avg, `202 ms` max); stationary `DOMIntersectionObserver::Update` dropped **`~25% → <0.8%`** (vanished from Top 20) |

---

## 1. Key Engineering Fixes Shipped in Wave 22

### A. C++ Engine Changes (`patches/ofc_net/69_w22_automation_audio_hover_downscale.patch`)
1. **`platform/dom/ipc/TabChild.h/.cpp` — `e10s` Mouse-Move Coalescing:**
   - Coalesces queued `RecvRealMouseMoveEvent` / `RecvSynthMouseMoveEvent` IPDL events into `mPendingMouseMoveEvent` flushed via a `12 ms` cadence (`NS_DispatchToCurrentThread` immediately if `>= 12 ms` elapsed, else one-shot `nsITimer`).
   - Synchronously flushes pending mouse move via shared `DispatchRealMouseEventInternal(...)` before `RecvRealMouseButtonEvent`, `RecvMouseWheelEvent`, and `RecvRealDragEvent` so clicks always see the exact hovered element with zero recursion.
2. **`platform/dom/base/nsDocument.h/.cpp` — Stationary `IntersectionObserver` Throttle:**
   - Throttles `nsDocument::UpdateIntersectionObservations()` to `180 ms` (`~5.5 Hz`) when root scroll position and viewport size are unchanged, preserving full `60 Hz` during scrolling/resize.
   - **Result:** Eliminated `DOMIntersectionObserver::Update` from `plugin-container` `th0` Top 20 (was `~25%` idle CPU).
3. **`platform/dom/base/ResponsiveImageSelector.cpp` — `1280×800` `srcset` Cap:**
   - Caps `displayDensity <= 1.0`, `computedWidth <= 800.0`, and uses `targetDensity = displayDensity * 0.62` so `480w–640w` images satisfy `600–800px` slots instead of pulling `2000w–3840w` assets.
4. **`platform/gfx/skia/skia/src/opts/SkBlitRow_opts.h` — AltiVec `blit_row_s32a_opaque`:**
   - Added `#elif defined(__PPC__) && defined(__VEC__) && defined(SK_CPU_BENDIAN)` fast path (`static_assert(SK_A32_SHIFT == 24)`) with 4-pixel transparent skip, 4-pixel opaque copy, and 16-byte aligned AltiVec premul `SrcOver` (`vec_perm`, `vec_cmpeq`, `vec_mladd`, `vec_sr`, `vec_pack`, `vec_adds`).
   - **Result:** Parent `Compositor` `portable::blit_row_s32a_opaque` fell from **`109` samples (`#1` hotspot)** to **`3` samples (`2.2%`, `36×` reduction!)**.
   - *Build Pitfall Fixed:* Adding fields to `nsDocument.h` and `TabChild.h` required a full `make -j16 binaries` rebuild (`52s`) so all `27+` dependent TUs outside `dom/base` and `dom/ipc` matched the new object sizes, followed by `install_name_tool -change /root/ofc_ppc_cross/powerpc-apple-darwin10/lib/libatomic.1.dylib @loader_path/libatomic.1.dylib`.

### B. Loopback Automation Server, Pre-SSL Media Guard & Thumbnail Downscaler (`patches/ofc_net/54_internaluserscripts.js`)
- **`http://127.0.0.1:4256` (`ofc.net.automation.port`, loopback-only):**
  - Endpoints: `GET /status`, `GET /console`, `GET /media_stats`, `POST /navigate`, `POST /tab_cmd` (`video_state`, `play_unmuted`, `hover_sweep`, `click_selector`, `scroll_to`, `eval`).
  - Uses `nsIStringInputStream` + `nsIAsyncStreamCopier` to prevent synchronous write truncation (`curl` exit `52` fixed; zero `[OFC-AUTO]` errors).
  - Resolves parent document URL via `nsILoadContext.topFrameElement.currentURI` (with active tab fallback) so `strict-origin-when-cross-origin` never strips `/watch` to `/` on cross-origin `googlevideo.com/videoplayback` requests.
- **Media Blocking & Downscaling:**
  - Drops `i.ytimg.com/an_webp/*`, `googlevideo.com/videoplayback` ad streams (`oad=`, `adformat=`, `ctier=L`), and non-`/watch` inline hover preview streams.
  - Redirects `i.ytimg.com/vi/<id>/(maxresdefault|sddefault|hq720|hqdefault)*.(jpg|webp)` → `mqdefault.jpg` (`320×180`) and clamps `media.cnn.com` `?w=>640` → `w=640&q=70` (using JS replacer functions to avoid `$1640` ambiguity).
- **`youtube-video-first.user.js` & Profile Prefs (`basilisk.js`, `tools/ofc_net_prepare_clean_profile.sh`):**
  - Expanded `@match` to `*://*.youtube.com/*`, suppresses `ytd-video-preview` / `#video-preview` / `#mouseover-overlay` on non-`/watch`, caps `yt-player-quality` to `360p/480p`, and adds side-by-side `Popout Player (:4255)`.
  - Enabled `media.autoplay.enabled=true` + `media.block-autoplay-until-in-foreground=true`, `image.downscale-during-decode.enabled=true`, `image.mem.surfacecache.max_size_kb=32768`, `image.mem.surfacecache.min_expiration_ms=20000`.
  - *XPCOM Cache Note:* Always purge `startupCache` / pass `-purgecaches` when updating `components/internaluserscripts.js` without bumping `BuildID`.

---

## 2. Live G5 Telemetry & CoreAudio Proof

### CoreAudio Hardware & Playback Timeline (`https://www.youtube.com/watch?v=aqz-KE-bpKQ`)
- **Hardware Output:** Default output device `id=39` (**Burr-Brown PCM3052 / Onyx**, internal speakers), `mute = 0`, `volumeScalar = 0.645`, `IOAudioEngineState = 1`, `coreaudiod` (`PID 44214`) CPU rose **`0.3% → 9.8%` (`3.3%` steady)**.
- **Note on CoreAudio FourCC:** `kAudioDevicePropertyDeviceIsRunningSomewhere` is **`'gone'`** (not `'goin'`, which only reports whether the calling process itself has the device running). `'gone'` returned **`1`** continuously across **14/14 seconds**.
- **In-Browser `e10s` Playback (`isRemote: true`, `854×480`):**
  - `T+00s` (`play_unmuted` check): `ct=17.31s`, `dec=531`, `pres=520`, `buffered=[0, 52.1]`, `mozHasAudio=true`, `muted=false`, `paused=false`.
  - `T+01s..T+08s`: `ct=18.47 → 22.21 → 33.81 → 43.42 → 52.84 → 53.89 → 56.31 → 58.06s` (`dec=629 → 1,864`, `pres=618 → 1,853`, `rs=4`, `gone=1`).
  - `T+09s..T+14s`: `ct=62.102s`, `rs=2` (`HAVE_CURRENT_DATA`), `dec=1,864`, `pres=1,863`, `gone=1`.
  - **Key Finding (`~1:02` Stall):** The `62.102s` stall reproduces the user's reported `~1:03` stall right as Google BotGuard (`www.google.com/js/th/...`) triggered `FEATURE_FAILURE_WEBGL_PPC` warnings in the console while `buffered` needed refill past `52–62s`!

### External `ofc-vidplay` (`:4255`) Check
- Played `aqz-KE-bpKQ` (`854×480 → 640×358`) via `innertube_ios` at **`30.0–30.5 fps`**, **`0` dropped frames** (`242` frames in `8.03s`).
- **Open Gap:** `ofc-vidplay` reported `audio=OFF(0Hz), audio_pkts=0` because `innertube_ios` selected a video-only DASH format without progressive audio (or failed split-audio download); fix in Wave 23 by preferring progressive `itag 18` or validating `--audio-file`.

### Live Mach Stack Profiles (`captures/phase_g_w22/w22_watch_{parent,content}.json`)
- **Parent `ofc-net` (`th0` = `98.3%` idle in `_mach_msg_trap`):**
  1. `_I422ToRGBARow_C`: `33` (`24.6%`) — **new #1 video hotspot (scalar libyuv YUV→RGBA!)**
  2. `S32_opaque_D32_filter_DX`: `29` (`21.6%`) — **Skia video scaling**
  3. `A8_RowProc_Opaque`: `21` (`15.7%`)
  4. `portable::blit_row_s32a_opaque`: **`3` (`2.2%`)** — down from `109` (`36×` reduction!)
- **Content `plugin-container` (`th0` = `97.5%` on-CPU during JS/video startup):**
  - `DOMIntersectionObserver::Update`: **`< 0.8%` (gone from Top 20; was `~25%`)**
  - Top symbols: `Interpret` (`3.3%`), `ShapeTable::searchUnchecked` (`2.5%`), `ObjectGroup::getProperty` (`2.5%`), `EnsureTrackPropertyTypes` (`2.5%`), `EnterBaseline` (`18.3%` LR — native PPC32 JIT active!).

### Per-Core CPU & Memory Starvation Check
- **CPU (`host_processor_info`, 1.0s delta during live playback + audio):**
  - `Core 0`: `79.6% user / 6.8% sys / 13.6% idle`
  - `Core 1`: `33.0% user / 13.2% sys / 53.8% idle`
  - `Core 2`: `29.2% user / 14.2% sys / 56.6% idle`
  - `Core 3`: `44.5% user / 18.2% sys / 37.3% idle`
- **Memory (`vm_stat` / `sysctl vm.swapusage`):**
  - `Pages free`: `407,106` (**`1.59 GB` free** of `5,120 MB`), `Pages inactive`: `171,566` (`670 MB`), **`Pageouts: 0`**, `swap: 1.80 MB / 256.00 MB`.
  - Process RSS: `ofc-net` parent `232–241 MB`, `plugin-container` `544–609 MB` (down from `817 MB`).
  - **Verdict:** Cores are **not** memory-starved or swapping.

### Homepage Hover Latency (`hover_sweep`, 6/6 cards hovered)
- `24 ms`, `46 ms`, `56 ms`, `56 ms`, `174 ms`, `202 ms` (**avg `93.0 ms`, max `202 ms`**; down from `300–800 ms`).

---

## 3. Next High-ROI Targets (Wave 23)
1. **AltiVec `I422ToRGBARow_C` & `S32_opaque_D32_filter_DX`:** Together account for **`46.2%`** of parent `ofc-net` CPU during live video playback.
2. **Investigate `~1:02` (`ct=62.102s`, `rs=2`) MSE Stall:** Log `googlevideo.com` chunk requests and check BotGuard / `ctier` interaction around `t=50–65s`.
3. **`ofc-vidplay` (`:4255`) Audio Fix:** Prefer progressive `itag=18` or diagnose split-audio `--audio-file` failure on `innertube_ios`.
4. **Userscript Injection Check on `/watch`:** Verify why `#secondary` sidebar remained visible in `w22_youtube_verified.png` (`youtube-video-first.user.js` SPA timing / `localStorage` flag).
