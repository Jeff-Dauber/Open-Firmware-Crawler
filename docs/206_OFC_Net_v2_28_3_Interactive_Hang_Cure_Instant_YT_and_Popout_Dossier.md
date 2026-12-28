# Dossier 206 — `OFC-Net v2.28.3`: Interactive Hang Cure (`53–56×`), Instant YouTube fMP4 Streaming & Foreground Popout

**Date:** `2026-12-26`  
**Target:** Power Mac G5 Quad (`PowerMac11,2`, `6 GB` DDR2, `Mac OS X 10.8.5 OFC v2 RC1` / `12F45-OFC2-RC1`)  
**Components Shipped:**
- `OFC-Net.app v2.28.3` (`XUL` `lvx=43,581`, `mfocrf=2,397`, `fsqrt=373`, `0` `/root/` or `/opt/local/` install-name refs; `browser/omni.ja` store-mode `1,321` entries, `testzip=None`; `patches/ofc_net/77_w28_3_e10s_cardb_interactive_and_yt_instant.patch`)
- `ofc_yt_bridge.py v2.3.0` (warm in-process `yt_dlp` zipapp loader via `_resolve_ytdlp_zipapp()`, instant zero-download URL-only `/prepare`, live named-FIFO fragmented-MP4 `/stream`, instant pipe-fed `/play`)
- `ofc-vidplay` (`tools/ofc_vidplay/ofc_vidplay.m`, `74,728 B`, `TransformProcessType(kProcessTransformToForegroundApplication)` + `SetFrontProcess` + `NSFloatingWindowLevel`)
- `ofc_card_affinity_balancer.py v2.1.1` (single-process browser -> Card B `tag=2`; e10s UI -> Card A `tag=1`, `plugin-container`/media -> Card B `tag=2`)
- `ofc_memgovernor.py` (`e10s=true`, `dom.ipc.processCount=2`, `ofc.net.version="2.28.3"`)
- Userscripts: `63_viewport_first_shield.user.js v2.3.0`, `video-offload.user.js`, `youtube-video-first.user.js`

---

## 1. Root Causes Identified in Live `v2.28.2` Forensics

1. **Single-Process Saturation on Hot Card A (`20–70s` Interactive Hangs):**
   - `v2.28.2` disabled `e10s` (`multiProcess: false`, `procs: 1`) while `ofc_card_affinity_balancer` offlined `CPU 1` and pinned `ofc-net` (`tag=1`) to 1-core Card A (`CPU 0`), driving `th0 ON_CPU` to `96.7%` and Card A to **`90.09°C` PANIC (`1.25 GHz` throttle)**.
   - Permanent `{subtree: true}` `MutationObserver` hooks in `video-offload.user.js` and iframe deferral in `63_viewport_first_shield.user.js` stalled interactive web apps (`accounts.google.com` `2,231.7 ms`, `mail.google.com` `4,033.3 ms`).
2. **YouTube In-Box Stall & Multi-Minute Popout Delay (`UBVlL0FNbSE`, `33.7m`, `116 MB`):**
   - `ofc_yt_bridge v2.2.2` ran a full `112 MB` pre-download before `/prepare` returned `ready: true` or `/play` launched `ofc-vidplay`, while `showPosterOverlay()` blacked out `#movie_player`.
   - `ofc_yt_bridge v2.3.0`'s initial deployment hit one wrapper bug: `/usr/local/bin/yt-dlp` on OS X is a `68 B` `#!/bin/sh` wrapper pointing to the `3.08 MB` zipapp `/usr/local/ofc/yt-dlp`, so `init_warm_ytdlp()` previously inserted the shell wrapper onto `sys.path`. Fixed via `_resolve_ytdlp_zipapp()` (`init_warm_ytdlp()` loads in `8.32s`, `ytdlp_warm_ready: true`, unit-tested in `test_ofc_yt_bridge.py` `8/8 OK`).
3. **Backgrounded / Hidden Popout Window:**
   - `ofc-vidplay` lacked `TransformProcessType(&psn, kProcessTransformToForegroundApplication)`, `SetFrontProcess(&psn)`, and `NSFloatingWindowLevel`, causing OS X to spawn it behind `OFC-Net`.
4. **SSH Harness Fixes (`OS X 10.8.5` Specifics):**
   - OS X `10.8.5` lacks `pkill` (replaced with `/usr/bin/killall` + Python `os.kill`) and `launchctl asuser` (replaced with `launchctl bsexec <Dock_PID> /usr/bin/su - user -c ...`), which restored real desktop screenshots and `CGWindowListCopyWindowInfo` z-order readback in `tools/diag_live_browser_hangs.py`.

---

## 2. Before vs. After Live Evidence (`v2.28.2` vs. `v2.28.3`)

Sources: `captures/benchmarks/v2282_live_hang_forensics.json`, `captures/benchmarks/v2283_live_hang_forensics.json`, `captures/benchmarks/v2283_aqua_bsexec_popout.json`, `captures/benchmarks/std_bench_ofc_net_v2_28_2_g5_o3.json`, `captures/benchmarks/std_bench_ofc_net_v2283_dps.json`, `captures/benchmarks/std_bench_ofc_net_v2283.json`.

| Metric | `v2.28.2` (Before) | `v2.28.3` (After) | Change |
| :--- | :---: | :---: | :---: |
| `multiProcess` (`e10s`) | `false` (`1` proc) | **`true`** (`ofc-net` + `plugin-container`) | Restored |
| `SIGNAL_MARKERS` (`SIGSEGV`, `malloc_error_break`, etc.) | `0` | **`0`** | Clean |
| `accounts.google.com` max `/status` ping | `2,231.7 ms` | **`39.8 ms`** | **`56.1×` faster** |
| `mail.google.com` max `/status` ping | `4,033.3 ms` | **`75.5 ms`** | **`53.4×` faster** |
| `mail.google.com` `viewportShield` | Active (stalling) | **`bypassed: true` (`interactive_app`)** | Fixed |
| YouTube `UBVlL0FNbSE` in-box `#ofc-direct-video` | Not playing (`videos: []`) | **`854×480`, `rs=4`, `386.94s` buffered, `mozHasAudio=true`, `err=null`** | Fixed |
| YouTube Popout button click latency | `10,004.6 ms` timeout | **`393.8 ms`** | **`25.4×` faster** |
| Popout resolver (`:4255`) | Full `112 MB` pre-download | **`ytdlp_warm_cache` (instant URL-only + live fMP4)** | Instant |
| Popout `ofc-vidplay` z-order | Behind `OFC-Net` | **`layer=3` (`z=7`) above `OFC-Net` (`layer=0`, `z=8`)** | Foreground |
| Popout playback telemetry | `785` frames (`26.16s`) | **`2,239` frames (`74.67s`), `29.8–30.2 FPS`, `0` dropped, `44.1 kHz` audio** | Rock-solid |
| Popout Card A temp (menu bar HUD) | `90.09°C` panic | **`68°C` (in-box) -> `65°C` (Popout offload)** | `-25°C` peak |

### Visual Verification (`launchctl bsexec <Dock_PID>` Real Desktop Captures)
- In-box YouTube playback (`UBVlL0FNbSE`): `captures/benchmarks/v2283_yt_inbox.jpg` (`145,713 B`, `OFC 68C | MC`, speaker active, full player box rendered with zero black poster).
- Foreground Popout (`ofc-vidplay`): `captures/benchmarks/v2283_yt_popout.jpg` (`160,838 B`, `OFC 65C | MC`, floating `2025 world's strongest handheld laser` window centered on top of `OFC-Net`, in-box video underneath cleanly paused).

### Standardized Benchmark (`tools/ofc_browser_standard_bench.py`)

| Suite Test | `v2.28.2` (single-proc DPS) | `v2.28.3` (`e10s` DPS) | `v2.28.3` (`e10s` `1.25 GHz`) |
| :--- | :---: | :---: | :---: |
| **`geomean_ms`** | `116.37 ms` | **`121.02 ms`** | `138.31 ms` |
| `raf_frame_pacing` (`p50` / `p95`) | `16` / `38 ms` | **`16` / `18 ms`** | `50` / `52 ms` |
| `raytrace_3d` | `14 ms` | **`12 ms`** | `12 ms` |
| `richards_oop_dispatch` | `12 ms` | **`12 ms`** | `16 ms` |
| `crypto_sha256_mix` | `402 ms` | **`376 ms`** | `486 ms` |
| `navier_stokes_f64` | `24 ms` | `28 ms` | `30 ms` |
| `regexp_dna_match` | `28 ms` | `34 ms` | `38 ms` |
| `layout_reflow_sync` | `238 ms` | `244 ms` | `288 ms` |
| `todomvc_1000_ops` | `404 ms` | `428 ms` | `422 ms` |
| `canvas_2d_sprites` | `472 ms` | `482 ms` | `490 ms` |
| `css_vars_restyle` | `570 ms` | `572 ms` | `628 ms` |
| `json_5mb_parse_str` | `388 ms` | `454 ms` | `644 ms` |
| Total suite JS wall (`ts_end - ts_start`) | `21.76 s` | **`4.16 s`** | `5.12 s` |

---

## 3. Known Caveats Observed (Honest Telemetry)

- **Heavy `cnn.com` under `e10s`:** Navigating directly to `https://www.cnn.com/` right after YouTube drove `plugin-container` to `189.8%` CPU across Card B (load avg `13.08`, Card A thermal panic `90.00°C -> 1.25 GHz`), timing out `7/8` `:4256/status` pings at `8,001–8,011 ms` (`captures/benchmarks/v2283_aqua_zorder_and_cnn.json`). Follow-up work for RC2 should investigate CNN's remaining JS/ad/video loops in `plugin-container` and confirm why `shield.engine` reported `"js"` instead of `"cpp"` in `/status`.
- **Native YouTube `<video>` pre-swap:** During `youtube_inbox`, the native YouTube `<video id="">` decoded `470` frames before `#ofc-direct-video` took over and paused it (cleanly paused once `#ofc-direct-video` activates).
- **Clean Public Hygiene:** Removed hardcoded scratch paths from `tools/diag_live_browser_hangs.py` and `tools/build_10_8_5_file_changelist.py` (now driven by `OFC_QSSH` env var with clean `ssh` fallback).
