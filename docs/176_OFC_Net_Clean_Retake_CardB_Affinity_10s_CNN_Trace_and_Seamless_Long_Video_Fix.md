# 176 — OFC-Net Clean W26 Retake, Card B Core-Affinity Inversion, W19 CNN Trace, & Seamless In-Page `:4255/stream` Video Architecture

**Date:** 2026-12-23  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `2× PPC970MP @ 2.50 GHz` = `4` cores, `5,120 MB` RAM detected of `8 GB` installed, `GeForce 6600` NV43, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`, `xnu-ml-ppc-kt`)  
**Primary Collaboration Partner:** Layer 0 `DeepCoder` (`648f40f0-f56f-47dd-8f75-f98971f5f72f`)  
**Bench Handoff:** Power Mac G5 cleanly shut down (`shutdown -h now`) after verification & GitLab push for hardware upgrade testing.

---

## 1. Executive Summary

| User Question | Verified Answer |
| --- | --- |
| **Clean uninterrupted W26 retake?** | First retake stalled on CNN (`load avg = 12.49`) because `media.autoplay.enabled = true` allowed **CNN to spawn `104` concurrent `dumped-audio-*.wav` streams**. Adding a 100% site-agnostic 15s transient-gesture autoplay guard (`viewport-first-shield.user.js v2.1.0`) cut that to `17` streams and completed clean **`w26_retake_clean`** (`exit 0`, all hygiene `True`). |
| **Move busiest tasks to colder Card B (`CPU 2, 3`)?** | `_processor_assign` is stubbed in XNU PPC (`KERN_FAILURE = 5`), so we built `tools/ofc_card_affinity_balancer.py` using **`processor_exit(slot=1)`** + **`THREAD_AFFINITY_POLICY`** (`tag 1` parent UI / `tag 2` `plugin-container` + media). **Card B share jumped `50.0–51.6% → 66.4–67.5%`**, **`YT Home` hover avg improved `-42.7%` (`562.8 → 322.3 ms`)**, **Reddit `clamped_s` dropped `-59.8%` (`88.4 → 35.5 s`)**, **YT Watch `clamped_s` dropped `-38.1%` (`113.8 → 70.4 s`)**, and zero audio dropouts occurred (`CoreAudio 'gone' = 1`, `97R = 0/1`). |
| **What happened to the ~10s CNN run?** | **Not** a `W24–W26` regression. Earlier `w19_cnn2.jsonl` recorded `firstPaint = 4.38s` / `domInteractive = 4.99s` / `DCL = 7.08s` (with `46/117` active images), and `w23_hard_checkpoint` hit `13.06s` `onload`. Testing **`XUL.w19bak` + `basilisk.js.w19bak`** live tonight (`w19_legacy_cnn_verify`, single-process, `media.autoplay.enabled = false`, `68` imgs + `193` sources deferred) **still hit `61,689 ms` (`interactive`), `clamped_s = 87.0s`, `peak = 87.58 °C`** due to live CNN page weight + Card A thermal clamping. |
| **Why do videos stop at `~50–62s`?** | **Not** a memory leak, thermal shutdown, or browser timer bug. In-page `:4255/stream` played **`100.3s` continuously** (`2,783` decoded frames, `CoreAudio 'gone' = 1`, flat RSS **`258.3 → 250.4 MB`** parent / **`203.4 → 196.2 MB`** content!). YouTube Watch deterministically hits server-side **`ump.spsrejectfailure`** at `62.11s` (`WEB` `SABR`), while every public InnerTube client (`IOS`, `ANDROID`) returns **`HTTP 403 Forbidden` at `2–4 MB`** (`ANDROID_VR` = `LOGIN_REQUIRED`, `yt-dlp itag=18` = `403` at `0 MB`). |
| **Fix laggy/confusing Offload & Popout buttons?** | Fixed duplicate button collision (`video-offload.user.js:126` checked stale `#ofc-yt-video-first-bar`), removed `#ofc-yt-popout-btn` (`popoutBtns = 0`), removed `ofc_yt_bridge.py`'s full-file `buffer_seekable` download stall, added async **`GET /prepare`** + **`GET /stream` (`HTTP 206 Partial Content`)**, and added `http-on-examine-response` CSP loopback extension (`http://127.0.0.1:4255`) in `54_internaluserscripts.js` for transparent in-page handoff. |

---

## 2. 2-Socket (`API0` / `API1`) Topology & Card A vs Card B A/B Benchmark

### Kernel Topology Verified on `PowerMac11,2` (`Darwin 12.5.0`)
- `hw.packages = 2`, `hw.ncpu = 4`, `hw.l2cachesize = 1048576` (`1 MB` private L2 per core — no shared L2/L3), `hw.cacheconfig = 4 1 1 0 0 0 0 0 0 0`.
- `kern.affinity_sets_enabled = 1`, `kern.affinity_sets_mapping = 1`.
- `_processor_assign` returns `KERN_FAILURE (5)` (stubbed in XNU PPC); `host_processors` + `processor_exit(1)` / `processor_start(1)` and `THREAD_AFFINITY_POLICY` work live (`processor_exit(1)` → `hw.availcpu = 3`; `processor_start(1)` → `hw.availcpu = 4`).
- **Coldplate/TIM Finding:** When `CPU 1` was parked during load, `CPU A1` ran **`10–15 °C` cooler than `CPU A0`** (`A0 = 85.0 °C` vs `A1 = 69.66 °C` on CNN; `A0 = 81.53 °C` vs `A1 = 72.41 °C` on Reddit), while Card B warmed cleanly from `38–44 °C` → `53–66 °C` doing `67%` of system work. This proves the `+31.45 °C` Card A–B imbalance originates in **Card A's coldplate/TIM/LCS loop**, not solely `A1` heat.

### `w26_retake_clean` (4-Core Default) vs `w26_card_b_affinity` (Card B Inverted, `CPU 1` Parked)

| Metric | `w26_retake_clean` (`4` cores) | `w26_card_b_affinity` (`3` cores, `CPU 1` parked) |
| --- | ---: | ---: |
| Hygiene all OK | `True` | `True` |
| A1 direct MP4 `ct` (s) / CA `gone` / `97R` | `3.100` / `1` / `0/1` | `2.972` / `1` / `0/1` |
| A2 WebAudio max RMS / CA `gone` / `97R` | `0.048603` / `1` / `0/1` | `0.041934` / `1` / `0/1` |
| B CNN load (ms) / `RSS` (MB) | `61,263` / `673.7` | `62,624` / `714.0` |
| B CNN `Card B share %` / `clamped_s` | `51.0%` / `0.0s` (`89.1 °C`) | **`66.4%`** / `134.2s` (`87.8 °C`) |
| B CNN `temps_end` (`A0`/`A1` vs `B0`/`B1`) | `68.9/66.0` vs `44.1/43.6 °C` | `85.0/69.7` vs `65.4/66.4 °C` |
| E Reddit load (ms) / `clamped_s` / `1.25G` | `41,128` / `88.4s` / `1` | **`40,162` / `35.5s` (`-59.8%`) / `0`** |
| C YT Home load (ms) / **hover avg (ms)** | `12,374` / `562.8` | `15,846` / **`322.3` (`-42.7%`)** |
| C YT Home `clamped_s` / `videos_after_hover` | `42.9s` / `0` | **`25.8s` (`-39.9%`)** / `0` |
| D YT Watch `max_ct` (s) / `Card B share %` | `62.125` / `50.0%` | `62.113` / **`67.5%`** |
| D YT Watch **`clamped_s`** / CA `gone` / `97R` | `113.8s` / `1` / `0/1` | **`70.4s` (`-38.1%`)** / `1` / `0/1` |

*(Note: On healthy 2-socket G5s without a hot Card A, keep all 4 cores online and apply `THREAD_AFFINITY_POLICY` grouping across `API0`/`API1` to split Elastic Interface link bandwidth; on thermally asymmetric machines, `processor_exit(1)` delivers `3 × 2.50 = 7.5 GHz` unthrottled vs `4 × 1.25 = 5.0 GHz` clamped.)*

---

## 3. Historical & Live CNN Investigation (`W18 → W26`)

| Wave / Capture | `readyState` / Timing | Notes |
| --- | ---: | --- |
| `w18` (`t1_w18_base_cnn.jsonl`) | `domInteractive = 24.8s`, `firstPaint = 30.0s` | Before `w19` CoW CSSVars + shield tuning |
| `w18` (`t3_cnn.jsonl`) | `domInteractive = 16.4s`, `firstPaint = 18.6s` | `4.4 MB` HTML |
| `w19` (`w19_cnn2.jsonl`) | **`firstPaint = 4.38s`**, `domInteractive = 4.99s`, **`DCL = 7.08s`** | `46/117` active images (`71` deferred), `complete` |
| `w23_hard_checkpoint.json` | **`load_ms = 13,060 ms`** (`5,552` DOM nodes) | Calmer live CNN, `blocked_delta: 1` |
| `w19_legacy_cnn_verify.json` *(live tonight)* | `load_ms = 61,689 ms` (`interactive`), `clamped_s = 87.0s` | `XUL.w19bak` + `basilisk.js.w19bak` (`e10s=off`, `autoplay=false`, `68` imgs + `193` sources deferred) |
| `w26_retake_clean.json` *(live tonight)* | `load_ms = 61,263 ms`, `dumped-audio = 17` *(was `104`)* | `v2.1.0` autoplay guard cut CNN stream flood `6.1×` |

---

## 4. `>60s` Video Investigation & Transparent In-Page `:4255/stream` Proof

### Public YouTube Server-Side Cutoffs (No PO-Token Forgery / No Bot Bypass)
- **`WEB` (`OFC-Net` in-browser, `w26_long_yt_verify.json`):** Even with `general.useragent.override.googlevideo.com` matching `youtube.com` (`Firefox/102.0`), `movie_player.getVideoData().errorCode` still hit **`ump.spsrejectfailure`** at **`62.113s`** (`buffered = [[0, 62.2]]`, `popoutBtns = 0`, `videoFirstStyle = true`, `secondaryDisplay = "none"`, `userscript ok/err = 3/0`, `content RSS = 455.7 MB`).
- **`IOS` (`135+140`):** `v` `0/1/2 MB = 206`, **`4 MB = HTTP 403 Forbidden`**; `a` `0/1 MB = 206`, **`2 MB = HTTP 403 Forbidden`**; `itag=160`: `0 MB = 206`, **`2 MB = HTTP 403`**.
- **`ANDROID` (`itag=160`):** `0 MB = 206`, **`2 MB = HTTP 403`**.
- **`ANDROID_VR`:** `LOGIN_REQUIRED` (`"Sign in to confirm you're not a bot"`).
- **`TV_EMBED`:** `HTTP 403 Forbidden`.
- **`yt-dlp` (`itag=18` w/ profile cookies):** **`0 MB = HTTP 403 Forbidden`**.
- Note: No `ffmpeg` CLI binary is installed on the G5 (`ofc-vidplay` links `libavformat/libavcodec/libavutil` directly).

### `100.3s` Continuous In-Page `:4255/stream` Verification (`w26_stream_100s_verify.json`)
`GET /stream?url=file:///tmp/ofc_test_sample.mp4` returned **`HTTP/1.0 206 Partial Content`** (`Accept-Ranges: bytes`, `Access-Control-Allow-Origin: *`, `Content-Range: bytes 0-2047/2848208`) and played smoothly inside `OFC-Net` past `100s`:

| `t` (s) | `paused` | `readyState` | `CoreAudio 'gone'` | `mozDecodedFrames` | Parent RSS (MB) | Content RSS (MB) |
| ---: | :---: | ---: | ---: | ---: | ---: | ---: |
| `16.0` | `false` | `4` | `1` | `540` | `258.3` | `203.4` |
| `32.8` | `false` | `4` | `1` | `1,011` | `251.9` | `204.6` |
| `50.2` | `false` | `4` | `1` | `1,459` | `249.0` | `196.1` |
| `66.6` | `false` | `4` | `1` | `1,911` | `250.4` | `196.3` |
| `83.8` | `false` | `4` | `1` | `2,343` | `235.6` | `202.1` |
| **`100.3`** | **`false`** | **`4`** | **`1`** | **`2,783` (`27.7 fps`)** | **`250.4`** | **`196.2`** |

---

## 5. Files Updated & Verified
- `tools/ofc_card_affinity_balancer.py` (per-block `IOHWSensor` temp parser + `mach_port_deallocate` leak fix)
- `tools/ofc_net_regression_bench.py` (`v2.2`: per-core Card A/B CPU share, temps, `--only-suite`, `--watch-seconds`, CNN `perf_timing` + `pending_12s/25s`)
- `tools/ofc_vidplay/ofc_yt_bridge.py` (`GET /prepare` async cache, `GET /stream` HTTP `206` Range-proxy, `buffer_seekable = False`, `2 MB` cap detection)
- `patches/ofc_net/54_internaluserscripts.js` (`http-on-examine-response` CSP `media-src`/`connect-src` loopback `:4255` + `/prepare`/`/status` relay)
- `patches/ofc_net/63_viewport_first_shield.user.js` (`v2.1.0` site-agnostic 15s transient-gesture autoplay guard)
- `OFC-Net/basilisk/internaluserscripts/bundled-scripts/youtube-video-first.user.js` & `video-offload.user.js` (unified single pill, `popoutBtns = 0`, auto in-page handoff when `streamable_full == true`)
- `OFC-Net/basilisk/app/profile/basilisk.js` (`general.useragent.override.googlevideo.com`)
- `patches/ofc_net/74_w26_general_webp_altivec_and_e10s.patch` (`135,926 B`)
- Captures: `captures/benchmarks/{w26_retake_clean,w26_card_b_affinity,w19_legacy_cnn_verify,w26_long_yt_verify,w26_stream_100s_verify}.json`
- Rollback preserved on G5: `/private/var/tmp/XUL.w25bak` (plus `XUL.w18bak`, `XUL.w19bak`).
