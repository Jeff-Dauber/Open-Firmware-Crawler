# 191 — `OFC-Net v2.27.0`, RAM Governor `v2.0.0`, Visual Screen-Capture Load Times & `>1 min` YouTube Verification

**Date:** `2026-12-25`  
**Target:** `PowerMac11,2` (`6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC2-RC1`, `192.168.10.200`)  
**Baseline:** `captures/benchmarks/w27_rc1_6gb_live.json` (see [`docs/190_`](190_OFC_Net_RC1_Automated_Bench_Debugger_Capture_and_Team_Analysis.md))  
**Current Runs:**
- `captures/benchmarks/w27_v227_6gb_visual.json` (`--watch-seconds 105`, live Aqua `screencapture`)
- `captures/benchmarks/w27_v227_6gb_audio_trace.json` (isolated Suite A `--trace-audio`)
- `captures/benchmarks/w27_v227_cnn_mach_verify.json` (`8 s` CNN parent `ofc_fast_mach_hist.py v2`)
- Screenshots: `captures/benchmarks/screens_w27_v227_6gb_visual/{cnn.png,reddit.png,yt_home.png,yt_30s.png,yt_95s.png}`

---

## 1. Executive Summary

| Headline Outcome | Baseline (`w27_rc1_6gb_live`) | Verified (`v2.27.0`) | Verdict |
| :--- | ---: | ---: | :--- |
| YouTube Watch max `currentTime` | `62.137 s` (halted) | **`150.361 s`** (`directCt: 156.27 s`) | **FIXED (`2.42×`, `buffered: [[0, 634.57]]`)** |
| CNN parent `_fiat_secp384r1_*` CPU | `80.3–82.6%` | **`0.0%` (`[]` across `629` samples)** | **ELIMINATED** |
| Suite A2 WebAudio max RMS | `0.0` | **`0.010204`** (`0.012755` audio trace) | **FIXED (`non_finite: 0`, `ispk` active)** |
| Bundle `/root/` & `/opt/local/` dylib leaks | Multiple (`XUL`, `libav*`) | **`TOTAL_LEAK_FILES=0`** (`@loader_path`) | **FIXED (`ofc-net -version` `RC=0`)** |
| `ofc_memgovernor.py v2.0.0` (`6 GB` Tier 2) | Not deployed | **LIVE (`noatime`, `512 MB` RAM disk, `maxfiles 2048/10240`)** | **LIVE (`pageins: 0`, `5.50 GB` free)** |
| CNN `plugin-container` RSS | `543.7 MB` | **`433.7 MB` (`-110.0 MB`)** | **IMPROVED** |
| YouTube Home hover latency (avg) | `341.5 ms` (`4/4`) | **`245.5 ms` (`6/6`, `-28%`)** | **IMPROVED** |
| Crashes / signals (all Mach v2 runs) | `0` | **`0`** (`SIGSEGV`/`EXC_BAD_ACCESS`/`SIGILL`/`SIGBUS`/`SIGABRT`) | **CLEAN** |

---

## 2. What Was Deployed & Hardened Live

### A. RAM Optimizations (`tools/ofc_memgovernor.py v2.0.0`, `docs/184_`)
Why `docs/184_` had not previously taken effect: `ofc_memgovernor` was not yet installed on `192.168.10.200` (`/` lacked `noatime`, `/private/var/run/ofc_ram` did not exist, `maxfiles` was `256`, and sticky `user.js` entries overrode `00-ofc-hardware-tier.js`). Now live via `/Library/LaunchDaemons/com.ofc.memgovernor.plist`:
- **Root mount:** `/dev/disk0s4 on / (hfs, local, journaled, noatime)`.
- **RAM disk:** `/dev/disk2 on /private/var/run/ofc_ram` (`512 MB`, `hfs, local, noatime, nobrowse`) with `.metadata_never_index`, `x64_pcache`, `yt_mux`, and `ck_tmp`.
- **Kernel & descriptor limits:** `kern.maxvnodes = 58368`, `launchctl limit maxfiles` raised `256 → 2048/10240`, `memsize_gb = 6.0`, `tier = 2`, `free_ram_bytes = 5,506,445,312` (`~5.1 GiB` free at snapshot), `pageins = 0` across both YouTube Watch and CNN Mach captures.
- **Sticky preference cleanup:** Scrubbed overriding `user.js` (`4`) and `prefs.js` (`3`) entries so Tier 2 `00-ofc-hardware-tier.js` governs memory/surface caches (explaining parent RSS growth `206.7 → 473.1 MB` on CNN and `243.9 → 482.3 MB` on YT Watch with zero paging).
- **Thermal safety gate:** `--prewarm` properly deferred when CPU A was warm (`start_temp_hot: 89.61 °C`, then `76.77 °C`).

### B. `OFC-Net v2.27.0` (P0–P4 Fixes + `@loader_path` Hygiene)
- **P0 (`secp384r1`):** Switched `ecl.c:175` to `ec_group_set_gfp384` (`ecp_384.c`), reordered `sEnabledSignatureSchemes[]` in `nsNSSIOLayer.cpp:2284–2296` ahead of `ecdsa_secp384r1`, and removed `31_` `inline-unit-growth=10000` bloat.
- **P1/P3/P4:** Rebased `73_` (`AppleATDecoder.cpp` BE+packed PCM flags, `AppleDecoderModule.cpp` `CANoAudioComponentPlugIns=1` + `sIsVDAAvailable` + `supportsAudio = sInitialized`, `AppleVDADecoder.cpp` `CFRelease`), fixed `OfcRewriteCnnImg` (`q=.*?w_(\d+)`, scheme preservation), added SQLite `PRAGMA temp_store = MEMORY;`, widened PPC32 JS/worker stack quotas (`2 MB` worker stack), restored `#ofc-yt-popout-btn` + `2.0 s` `/prepare` polling + seamless `:4255/stream` swap in `youtube-video-first.user.js`, un-gated `viewportShield v2.1.0` during `loading`, scoped `internaluserscripts.js` CSP injection to YouTube, updated AltiVec loops (`I422ToRGBARow_C`, `S32_opaque_D32_filter_DX_PPC`, `Blur.cpp`), and scrubbed `/root/` pref leaks & `.purgecaches`.
- **Dynamic library path cleanup:** Rewrote `/root/ofc_ppc_cross/powerpc-apple-darwin10/lib/libatomic.1.dylib` in `libav{codec.60,format.60,util.58}.dylib` (and `XUL.bak_pre_ffi` `/opt/local/lib/libffi.8.dylib`) to `@loader_path/...`. Audit across both `/Applications/OFC-Net.app/Contents/MacOS/` and `/Applications/OFC-Vidplay.app/Contents/MacOS/` confirmed **`TOTAL_LEAK_FILES=0`**. `ofc-net -version` prints `Open Firmware Crawler OFC-Net 52.9.0` (`RC=0`).

### C. `>1 min` YouTube Playback Fix (`ofc_yt_bridge.py v2.1.0` + RAM-Disk Mux)
- `ofc_yt_bridge.py v2.1.0` (`PID 12619`, restarted fresh with empty RAM mux cache) uses `/usr/local/bin/yt-dlp` (`2026.12.12`, `visionos` extractor) + local `/usr/local/bin/ffmpeg` (`6.1.2`, `-nostdin -movflags +faststart`) writing directly to `/private/var/run/ofc_ram/yt_mux/`.
- Cold end-to-end test in Suite D: when YouTube served `ump.spsrejectfailure` at `t = 62 s`, `youtube-video-first.user.js` had already polled `/prepare` and seamlessly swapped `#movie_player` to `http://127.0.0.1:4255/stream?v=aqz-KE-bpKQ#t=62`.
- Result: `directActive: true`, `readyState: 4`, `buffered: [[0, 634.57]]` (full `10m34s` stream ready in RAM disk), `max_current_time_s: 150.361 s`, `directCt: 156.27 s`, CoreAudio `runningSomewhere: 1` (`ispk`, `vol 0.437`) start and end, `userscript ok/err: 3/0`.

---

## 3. Side-by-Side Metrics (`w27_rc1_6gb_live` vs `w27_v227_6gb_visual`)

| Metric | Baseline (`w27_rc1_6gb_live`) | Current (`w27_v227_6gb_visual`) | Notes |
| :--- | ---: | ---: | :--- |
| Hygiene: all checkpoints OK | `True` | `True` | `0` leftover browser procs |
| Suite A1: direct MP4 `ct` (s) | `0` | `0` | `paused: true`, `runningSomewhere: 0` (`null` in audio trace) |
| Suite A2: WebAudio max RMS | `0.0` | **`0.010204`** | `0.012755` in `w27_v227_6gb_audio_trace` |
| Suite A2: WebAudio peak | `0.0` | **`0.024926`** | `0.033371` in audio trace, `non_finite: 0` |
| Suite A2: `rt_97r_content` / CoreAudio | `1` / `1` | `1` / `1` | `dumped_wavs: []`, `mozDecodedFrames: 174` |
| Suite B: CNN DOM load (ms) | `55,813` | `55,433` | `timed_out: true` (`interactive`), `domNodes: 5452` |
| Suite B: CNN visual first / settled (ms) | `n/a` | **`39,900 / None`** | Real content `15.5 s` before timeout |
| Suite B: CNN `domInteractive` / `DCL` (ms) | `9,068 / 18,246` | `16,206 / 27,094` | `ttfb_ms: 318` |
| Suite B: CNN parent / content RSS (MB) | `206.7 / 543.7` | `473.1 / 433.7` | Tier 2 parent cache up; content `-110 MB` |
| Suite B: CNN `shield` / `cnn_img_ds_delta` | `15` / `0` | `14` / **`8`** | `OfcRewriteCnnImg` active; `imgsDeferred: 59` |
| Suite B: CNN peak temp / `clamped_s` | `89.19 °C / 0.0 s` | `90.81 °C / 0.0 s` | `1` panic event; Card B share `50.7%` |
| Suite E: Reddit DOM load (ms) | `40,520` | `42,724` | `domInteractive: 1210 ms`, `DCL: 1554 ms` |
| Suite E: Reddit visual first / settled (ms) | `n/a` | **`2,006 / 42,724`** | First paint in `2.0 s`; settled cleanly |
| Suite E: Reddit `domNodes` / `clamped_s` | `1,442 / 98.4 s` | `1,441 / 96.6 s` | Peak `87.8 °C` (`vs 89.36 °C`) |
| Suite C: YT Home DOM load (ms) | `9,847` | `40,175` | **`complete` at `18,749 ms`**; see Reviewer A #3 |
| Suite C: YT Home visual first (ms) | `n/a` | **`18,749`** | `diff_blank_pct: 44.17%` (`complete`) |
| Suite C: YT Home hover avg (ms) / tested | `341.5` (`4`) | **`245.5` (`6`)** | `-28%` latency, `6/6 ok`, `videos_after_hover: 2` |
| Suite C: YT Home `yt_thumb_ds_delta` / `clamped_s` | `3 / 45.9 s` | **`6 / 45.2 s`** | Peak `87.25 °C` |
| Suite D: YT Watch `max_current_time_s` | `62.137 s` | **`150.361 s`** | **`directCt: 156.27 s`**, `readyState: 4` |
| Suite D: YT Watch `buffered` / `directActive` | `[[0, 62.2]]` / `False` | **`[[0, 634.57]]` / `True`** | `:4255/stream?v=aqz-KE-bpKQ#t=62` |
| Suite D: YT Watch `too_much_recursion` | `16` | `16` | Unchanged (track JS stack in `v2.27.1`) |
| Suite D: YT Watch userscript `ok/err` | `3/0` | `3/0` | `videoFirstStyle: true`, `secondaryDisplay: none` |
| Suite D: YT Watch CoreAudio start/end | `1/0` | **`1/1`** | `rt_97r_parent:0, content:1`, `ispk` active |
| Suite D: YT Watch `clamped_s` / peak / Card B % | `65.0 s / 84.67 °C / 50.6%` | `122.7 s / 85.33 °C / 50.0%` | `3` clamp events, `0` panics |
| Suite D: YT Watch parent / content RSS (MB) | `243.9 / 770.1` | `482.3 / 714.1` | Content `-56 MB` |

---

## 4. Visual Ground-Truth Inspection (`screencapture` via `su - user -c`)

1. **`cnn.png` (`OFC 68C | MC`):** Crisp CNN masthead, Breaking/Developing headlines, full-color hero cards, `Offload Video` button, zero truncation in Companion top bar. Minor polish note: leftmost vertical card displays alt text `CNNHeadlines_WebDTC_1:` (possible `viewportShield` over-deferral) and status bar reads `Transferring data from media.cnn.com...`.
2. **`reddit.png` (`OFC 63C | MC`):** Complete rendered Reddit feed (`r/managers`), right-hand Popular Communities sidebar, Login buttons, readable typography.
3. **`yt_home.png` (`OFC 70C | MC`):** Clean YouTube homepage with sponsored card, course card, and Big Buck Bunny card (`10:35`) — rendered cleanly (note `visual_samples` caught `complete` at `18.7 s`, while `yt_home.png` was taken at `30.6 s` during progressive re-render).
4. **`yt_30s.png` (`OFC 66C | MC`):** Tab speaker icon active, `Popout / Direct :4255` and `Video-First: ON` buttons visible, **but player box is blank white at `t = 30 s`** while YouTube's pre-`62 s` MSE window (`0x0@30`) waits for `:4255/stream` swap.
5. **`yt_95s.png` (`OFC 67C | MC`):** **Crisp full-width Big Buck Bunny holding the red apple** with full blue sky/trees, YouTube search bar, Sign In button, active speaker icon, and `Popout / Direct :4255` / `Video-First: ON` badges. Confirmed continuous playback past `95 s` (telemetry reached `150.361 s` / `directCt: 156.27 s`).

*(Cosmetic Dock note: one stale `?` icon next to Photo Booth remains from previously removed Wine/PowerFox.)*

---

## 5. Mach v2 Histograms

### CNN Parent (`w27_v227_cnn_mach_verify.json`, `629` samples, `active: 1059`, `th0 ON_CPU: 100.0%`, `pageins: 0`, `0` crashes)
- **`_fiat_secp384r1_*`:** **`[]` (`0.0%`, down from `80.3–82.6%`)**
- Top SRR0: `libsystem_kernel.dylib` (`6.8% + 4.2% + 2.6% = 13.6%`), NSS generic bignum (`_s_mp_add_3arg 3.7%`, `_mp_cswap 3.1%`, `_s_mp_sub_3arg 1.3%`, `_s_mpv_mul_d_add 1.2%`, `_s_mp_pad 1.1%` — caller LR `_s_mp_invmod_odd_m 3.8%`), `AtomizeString 3.4%`, `SnowWhiteKiller 1.1%`, `BacktrackingAllocator 1.8%`, `arena_malloc`/`dalloc 1.9%`.
- *(Note: `ofc_fast_mach_hist.py` child symbolicator forked/hung on CNN `plugin-container`; killed cleanly after parent JSON saved.)*

### YouTube Watch (`w27_v227_6gb_visual.json`, `0` crashes, `pageins: 0`)
- **Parent (`502` samples, `th0 ON_CPU: 10.4%`):** `S32_opaque_D32_filter_DX_PPC 22.5%`, `_I422ToRGBARow_C 13.2%`, commpage `0xffff8b20`/`0xffff8a50` `14.2%`, `A8_RowProc_Opaque 6.6%`, `decal_filter_scale 3.8%`. (**`~49.9%` pixel/blit/copy loops!**)
- **Content (`635` samples, `th0 ON_CPU: 98.3%`):** `libavcodec` (`_av_parser_iterate 7.3%`, `_avcodec_default_get_buffer2 6.1%`, `_avpriv_h264_has_num_reorder_frames 2.2%`), `EmitterScope::searchInEnclosingScope 3.6%`, `Interpret 1.3%`.

---

## 6. Blind Reviewer Sign-Off (`f2dfba30` & `b68b9b41`) & Actionable Follow-Ups

Both reviewers independently confirmed the **real, verified wins** (`_fiat_secp384r1_* → 0.0%`, `TOTAL_LEAK_FILES=0`, `pageins: 0`, `ofc_memgovernor v2.0.0`, CNN content `-110 MB`, Suite A2 WebAudio live, YT Watch `62.137 s → 150.361 s` with crisp `yt_95s.png`), and flagged the following **concrete next-wave / RC2 items**:

1. **Swap YouTube to `:4255/stream` immediately on `/watch` (or keep poster visible)** — eliminates the `yt_30s.png` blank white pre-`62 s` MSE box (`0x0@30`) entirely.
2. **Enforce `<= 60 °C` cooldown gate between benchmark suites** — prevents `1.25 GHz` clamping (`clamped_s: 122.7 s` YT Watch, `96.6 s` Reddit, `90.81 °C` CNN spike) from skewing cross-run deltas; also re-test `YT Home` (`9.8 s → 40.2 s` DOM while `complete` was `18.7 s` visual) after cooldown to rule out any `v2.27.0` regression.
3. **Fix `Suite A1` direct `<video>` MP4 (`ct: 0, paused: true`) & `dumped_wavs: []`** — also fix `audio_trace` reporting `null` instead of `0` for `runningSomewhere`.
4. **Vectorize `_I422ToRGBARow_C` (`13.2%`) & optimize `S32_opaque_D32_filter_DX_PPC` (`22.5%`) / frame copies (`14.2%`)** — now `~49.9%` of YouTube Watch parent CPU.
5. **Investigate remaining crypto floor (`~10–14%` NSS generic bignum)** — check `X25519` preference / TLS negotiation and why `ofc-net` still hits `_s_mp_invmod_odd_m` / `_s_mp_add_3arg`.
6. **Capture JS stack for `too_much_recursion: 16` & verify W17.1 Bloom patch** (`EmitterScope::searchInEnclosingScope 3.6%` reappeared in YT content).
7. **Fix `ofc_fast_mach_hist.py` child-symbolicator hang** (per-child timeout + non-blocking pipe drain) so CNN `plugin-container` captures cleanly.
8. **Bundle hygiene & `zprint` check:** Delete `XUL.bak_pre_ffi` (and any `.bak_*`) before cutting RC1 DMG; confirm `maxvnodes 58368` leaves comfortable 32-bit `zone_map` headroom via `zprint`.
9. **Thermal guard responsiveness:** Inspect why Suite B CNN hit `90.81 °C` with `clamped_s: 0.0 s` (poll interval vs rapid Card A thermal ramp).
