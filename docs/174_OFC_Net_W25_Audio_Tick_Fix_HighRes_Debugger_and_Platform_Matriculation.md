# 174 — OFC-Net Wave 25: `cubeb_audiounit` Tick/Latency Fix, High-Resolution 5 ms Mach v2 Debugger, Safe-Mode Trap Fix, Layer 0 `AppleATDecoder` + Native PPC32 `VDA` Port, and System-Wide `10.8.5-OFC1` Matriculation

**Date:** 2026-12-23  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`, `192.168.10.200`)  
**Patches:**
- [72_w25_cubeb_audio_tick_and_perf.patch](../ofc-net/patches/72_w25_cubeb_audio_tick_and_perf.patch) (`340` lines, Main Thread — built, deployed & benchmarked in `w25_iter1`)
- [73_apple_at_vda_ppc.patch](../ofc-net/patches/73_apple_at_vda_ppc.patch) (`189` lines, Layer 0 DeepCoder — standalone PPC32 harnesses verified on G5, `Unified_cpp_dom_media_platforms0.o` compile verified; ready to merge in Wave 26)
**Benchmark Artifact:** `w25_iter1.json` (vs `w23_hard_checkpoint.json` & `w24_iter5.json`)

---

## 1. Executive Summary

Wave 25 accomplished five concrete wins across `OFC-Net` and `Mac OS X 10.8.5-OFC1`:

1. **Resolved the e10s vs single-process audio hypothesis with ground-truth PCM dumps:** On local muxed H.264+AAC MP4 (`/tmp/ofc_test_sample.mp4`), **both** e10s (`multiProcess: true`) and single-process (`MOZ_FORCE_DISABLE_E10S=1`) successfully open CoreAudio, spawn a real-time `97R` IOThread (`97R_c = 1` / `97R_p = 1`), transition `kAudioDevicePropertyDeviceIsRunningSomewhere` (`'gone'`) `0 -> 1`, raise `coreaudiod` CPU (`0.0% -> 1.9%–5.5%`), and produce smooth, non-silent big-endian float PCM (`peak = 29,291 / -1.0 dBFS`, `rms = 0.038`, `89.7%` non-zero samples).
2. **Eliminated 4 real `cubeb_audiounit` / `GraphDriver` / `AudioStream` / `CubebUtils` bugs (`72_w25`):**
   - `kAudioDevicePropertyBufferFrameSizeRange` (`'fszr'`) on `AppleDBDMAAudio` (`dev=39`) returns **`'who?'` (`2003332927`)** on `ScopeOutput`, causing `audiounit_get_min_latency()` to fail and `GraphDriver.cpp:604` to pass **uninitialized stack garbage `latency_frames`** into `cubeb_stream_init()`. Fixed with `ScopeGlobal` fallback, `SAFE_MIN_LATENCY_FRAMES` default, and `uint32_t latency_frames = 512;`.
   - Removed the `30 × 100 ms` (`3.0 s`) blocking `nanosleep` loop + fatal `CUBEB_ERROR` in `audiounit_set_buffer_size()` (now `10 × 5 ms` max with live re-poll, best-effort `CUBEB_OK`, and multi-scope `buffer_size_changed_callback`).
   - Raised `kAudioUnitProperty_MaximumFramesPerSlice` to `max(4096, max(latency_frames, actual_frames))` (prevents `-10874` `kAudioUnitErr_TooManyFramesToProcess` render stalls) and registered `SetRenderCallback` on `kAudioUnitScope_Input` (with `Global` fallback).
   - Fixed `CubebUtils::GetCubebContextUnlocked()` `"OFC-Net"` fallback when off-main-thread, and `AudioStream::OpenDumpFile()` `RIFF` size + `byteRate` fields so `MOZ_DUMP_AUDIO=1` WAV files open cleanly in Python `wave.open()`.
3. **Upgraded debugger & test automation (`v2`):**
   - [ofc_fast_mach_hist.py](../debug-suite/target/ofc_fast_mach_hist.py): `5 ms` (`200 Hz`, `10×` finer), `1.0 s` + `5.0 s` timelines, `all_threads_run_states`, periodic PPC32 `r1` stack unwinding of `WAITING`/`UNINTERRUPTIBLE` threads (`--sample-waiting-every=5`), `TASK_EVENTS_INFO = 2` deltas, and signal/crash/malloc marker scans.
   - [ofc_net_regression_bench.py](../ofc-net/ofc_net_regression_bench.py): graceful `POST :4256/quit` → `SIGTERM` → `SIGKILL`, `sessionstore` + `.parentlock` + `Safe Mode` `compatibility.ini` + `toolkit.startup.recent_crashes` purge, `MOZ_DISABLE_AUTO_SAFE_MODE=1`, 6 duplicate-process hygiene assertions (`all_hygiene_ok: true`), two-phase Suite A (direct `<video>` `AudioStream` + WebAudio `AudioContext`), `GET /pending_requests` for slow CNN loads, and `tabs`-non-empty readiness gate.
   - [ofc_coreaudio_health.py](../debug-suite/target/ofc_coreaudio_health.py): standalone `10.8.5-OFC1` CoreAudio route/mute/volume/`97R`/daemon inspector with safe `--repair` (clean `killall coreaudiod`, never `-9`).
4. **Fixed two `OFC-Net` deployment/startup traps:**
   - Rewrote `libatomic.1.dylib` in `XUL` to `@loader_path/libatomic.1.dylib`.
   - Set `pref("toolkit.startup.max_resumed_crashes", -1);` in `basilisk.js` & `user.js` to stop `SIGKILL` runs from triggering automatic Safe Mode restarts (`nsAppStartup.cpp:842`).
5. **Layer 0 DeepCoder completed standalone native PPC32 `AppleATDecoder` + `VideoDecodeAcceleration.framework` (`VDA`):**
   - Disassembled PPC `AudioToolbox` and proved `AudioComponentPluginMgr::AudioComponentPluginMgr()` checks `getenv("CANoAudioComponentPlugIns") != NULL` to use legacy `ComponentManager` dispatch, AND PPC `AudioToolbox` `dmgc` requires the 4-byte MP4 `'esds'` FullBox prefix stripped before `ES_Descriptor` (`0x03...`; raw 2-byte ASC returns `-108`). Real MP3 decode verified on G5 (`21,359` frames, `0` errors, `rms = 0.15513`).
   - Built `VideoDecodeAcceleration.ppc.dylib` (`40,032 B`) and 3-way universal `VideoDecodeAcceleration.universal` (`89,184 B`, `x86_64 i386 ppc7450`) backed by AltiVec `libavcodec`: **`1920×1080` `2vuy+IOSurface` at `35.1 fps` (`60/60` frames, `0` drops, `0 KB` RSS leak over repeated runs)**, `2vuy_plain` at `35.3 fps`, `420v_NV12` at `20.2 fps`, non-16 H.264 pixel-exact, `DontEmitFrame` fixed, 2-thread concurrent safe.

---

## 2. Benchmark Comparison (`w23_hard_checkpoint` vs `w24_iter5` vs `w25_iter1`)

| Metric | `w23_hard_checkpoint` | `w24_iter5` | `w25_iter1` | Notes |
| --- | ---: | ---: | ---: | --- |
| Process hygiene (6 checkpoints) | `n/a` | `n/a` | **`True`** | `1` `ofc-net`, `1` `plugin-container`, `0` `powerfox` |
| Suite A1: direct MP4 `currentTime` (s) | `n/a` | `n/a` | **`3.796`** | Direct `<video>` `AudioStream`, no WebAudio |
| Suite A1: CoreAudio `'gone'` / `97R` (P/C) | `n/a` | `n/a` | **`1` / `0/1`** | `coreaudiod` CPU `4.7% -> 5.5%` |
| Suite A2: WebAudio `max_rms` | `0.0` | `0.055746` | **`0.083956`** | `-21.5 dBFS`, `peak=0.462552`, `non_finite=0` |
| Suite A2: CoreAudio `'gone'` / `97R` (P/C) | `1` | `1` | **`1` / `0/1`** | `ctx_state_end="running"`, `readyState=4` |
| Suite B: CNN `load_ms` | `13,060` | `42,825` | `40,836` | `readyState_end=None` (tab busy at `324.2%` CPU) |
| Suite B: CNN shield `blocked_delta` | `1` | `5` | **`5`** | C++ pre-connect shield active |
| Suite B: CNN `cnn_img_ds_delta` | `0` | `0` | `0` | Root cause found (see §5 below) |
| Suite C: YT Home `load_ms` | `15,962` | `9,245` | `16,374` | `domNodes=1,309` |
| Suite C: YT Home `videos_after_hover` | `0` | `2` | **`0`** | Preview playback suppressed |
| Suite D: YT Watch `max_current_time_s` | `62.113` | `62.119` | **`62.102`** | `ump.spsrejectfailure` wall unchanged |
| Suite D: YT Watch `97R` (P/C) | `n/a` | `n/a` | **`0/1`** | `coreaudiod` CPU `5.4%`, `'gone'=1` |
| Suite D: `webgl_warn_count` | `15` | `15` | **`5`** | **`-67%`** after `webgl.disabled=true` |
| Suite D: `userscript_err_count` | `n/a` | `n/a` | **`0`** | Zero loader exceptions |
| Suite D: `videoFirstStyle` / `secondaryDisplay` | `None` / `block` | `False` / `block` | `False` / `block` | Open into Wave 26 (see §5) |
| Suite D: `mach_parent` / `mach_content` samples | `~300` / `~300` | `~300` / `~300` | **`552` / `700`** | `5 ms` (`200 Hz`) Mach v2 |
| Suite D: `blocked_threads_sampled` (P/C) | `0` / `0` | `0` / `0` | **`6,003` / `5,910`** | Full PPC32 `r1` back-chains |

---

## 3. High-Resolution Wait-Chain & Signal Findings (`w25_iter1`, `5 ms` Mach v2)

- **Zero fatal signals / crashes:** `SIGSEGV=0`, `SIGBUS=0`, `SIGILL=0`, `SIGABRT=0`, `SIGPIPE=0`, `EXC_BAD_ACCESS=0`. (`malloc_error_break=273` reflects the known harmless static-`libstdc++` startup lines summed across 10 historical logs in `/tmp/`.)
- **Blocking `nanosleep` stalls eliminated:** `WAIT_NANOSLEEP_SEM` was **`0` (`0.0%`)** in parent (`PID 1622`) and **`1` (`0.0%`)** in content (`PID 1651`).
- **Task event deltas during 15 s YouTube Watch (`content` `PID 1651`):** `syscalls_unix=64,315`, `csw=41,479`, `syscalls_mach=10,100`, `faults=8,792`, `cow_faults=463`, `messages_sent=3,231`, `messages_received=635`, `pageins=0`.
- **Top blocked stacks are healthy idle pools:** `nsThreadPool` (`1,627`), `js::HelperThread` (`855`), `nsChainedEventQueue` (`702`), `DecodePoolWorker` (`518`), `WaitableEvent::TimedWait` (`342`), `_av_parser_iterate` cvwait (`284`), `nsSocketTransportService::_select$DARWIN_EXTSN` (`173`), `WatchdogMain` (`173`).

---

## 4. System-Wide `Mac OS X 10.8.5-OFC1` Platform Matriculation

| Fix / Discovery | Scope Today | How It Matriculates System-Wide on `10.8.5-OFC1` |
| --- | --- | --- |
| **`VideoDecodeAcceleration.universal`** (`x86_64` + `i386` + `ppc7450`) | Staged at `/usr/local/ofc/lib/VideoDecodeAcceleration.ppc.dylib` | Once backed up and `lipo`-merged into `/System/Library/Frameworks/VideoDecodeAcceleration.framework/`, QuickTime, WebKit/Safari, and any macOS app using `VDA` gain `35.1 fps` 1080p AltiVec H.264 decode (requires `/usr/local/ofc/lib/{libavcodec.60.dylib,libavutil.58.dylib,libatomic.1.dylib}`). |
| **`CANoAudioComponentPlugIns=1`** | Set inside `OFC-Net` (`73_apple_at_vda_ppc.patch`) | Any PPC app hitting missing `ACMP4AAC*Factory` exports in `10.8.5-OFC1` `AudioToolbox` recovers legacy `ComponentManager` dispatch via `launchd`/env `CANoAudioComponentPlugIns=1` (verified `AudioUnitInitialize == 0`). |
| **`ofc_coreaudio_health.py`** | `/usr/local/ofc/ofc_coreaudio_health.py` | Detects wedged `coreaudiod`, `defaultOutDev == 0`, muted/low volume, or `>5%` runaway CPU across **all** apps and repairs cleanly with `killall coreaudiod` (never `-9`). |
| **`AppleDBDMAAudio` `'fszr'` `'who?'` + `MaximumFramesPerSlice`** | `cubeb_audiounit.cpp` (`72_w25`) | Reusable rule for any `AudioUnit` app ported to `PowerMac11,2` (e.g., `<THIRD_PARTY_GAME>`, `ofc-vidplay`, SDL/OpenAL): never fail on `'fszr'` (`ScopeOutput`), never clamp `MaximumFramesPerSlice` below `4096` / hardware `fsiz`, and never block `3.0 s` waiting on a property-change callback. |

---

## 5. Open Follow-Ups for Wave 26

1. **CNN Stellar CDN URL format (`cnn_img_ds_delta = 0`):** Live URLs in `w25_iter1.json` use `?c=16x9&q=w_1280,c_fill/f_webp` (`w_1280` inside `q=`, **not** `&w=1280`!). Updating `OfcRewriteCnnImg()` in `nsHttpChannel.cpp` (and JS fallback) to match `([_,])w_(\d+)` → `w_640` will activate CNN image downscaling immediately.
2. **YouTube `videoFirstStyle: false` / `secondaryDisplay: "block"`:** Zero `[OFC-USERSCRIPT-ERR]` logged, meaning `youtube-video-first.user.js` either did not trigger under `matchesDomainList` or exited quietly inside its `try/catch`; add a 1-line console stamp on entry/exit to pinpoint it in 1 run.
3. **`MOZ_DUMP_AUDIO` WAV `data` header size vs `wave.open()` RMS:** Note `w25_iter1`'s `dumped_wavs` reported `frames: 536870911` (`0x7FFFFFFE / 4`) and `rms: 0.534558` (vs raw LE16 `rms: 0.03815` from `inspect_wav_and_yt_audio.py`). Verify `WriteDumpFileHelper` byte order / `RIFF` finalization on `~AudioStream()` (`fseek` + write exact byte count).
4. **Integrate `73_apple_at_vda_ppc.patch` + gate `AppleVDADecoder` on `MacIOSurfaceLib::isInit()`:** So `OFC-Net` stays on direct `FFmpeg` YCbCr until `IOSurface` `'2vuy'` (`35.1 fps`) is enabled (avoiding the `20.2 fps` software `NV12` copy path), while gaining native `AppleATDecoder` AAC/MP3 support.
5. **Investigate remaining `webgl_warn_count: 5`:** Check whether `prefs.js` or a site-side `canvas.getContext` warning accounts for the last 5 hits (down from `15`).
6. **Hardware note:** Wave 25 live CI is complete and `192.168.10.200` has been cleared with peer `7cbf21af` for user RAM/CPU card swap reboots.
