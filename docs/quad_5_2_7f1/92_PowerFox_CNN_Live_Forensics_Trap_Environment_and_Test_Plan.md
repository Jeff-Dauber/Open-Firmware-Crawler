# 92 — `PowerFox 26.4.1` `www.cnn.com` Live Forensics, Trap/Trace Environment & A/B Test Plan

- **Date:** `2026-12-21`
- **Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, `4,608 MB` RAM, `GeForce 6600` NV43, `Mac OS X 10.8.5-OFC1`)
- **Pre-Reset Evidence:** `captures/powerfox_cnn_trace/pre_reset_live_cnn_forensics/`
- **Harness:** `live_session/ofc_powerfox_profiler.py` (`--selftest` PASS; staged target probe `/usr/local/ofc/ofc_pf_target_probe.py`)
- **Environment State:** **`READY FOR CAPTURE`** (`RUNNING_PF=0`, profile backed up, caches cleared, `user.js` removed, CPU Card A cooled to **`59.80 °C <= 63.0 °C`** → **`2.50 GHz DPS`** active)

---

## 1. Pre-Reset Live Smoking Guns Already Caught (`PID 16766` on `www.cnn.com`)

Before shutting down `PowerFox` (`PID 16766`), we captured live stacks, `NVKernel` / `IOAudioEngine` `ioreg` dumps, `vmmap`, thermal logs, and `system.log` deltas. **`PID 16766` hit `349.7%` CPU (`981 MB` RSS / `2.89 GB` VSIZE), then `99.3%` CPU (`529 MB` RSS, `40:23.30` cumulative CPU time)** from **four stacked bottlenecks**:

| # | Root Cause | Exact Live Empirical Evidence | Impact |
| :-: | :--- | :--- | :--- |
| **1** | **`avcodec` Software Video Thread Storm → Thermal 50% Clock Cut** | `sample 16766 2` caught **`20+` concurrent software decoder threads** (`Thread_26864..26900+`: `avcodec_send_packet`, `avcodec_default_get_buffer2`, `avcodec_free_context`, `avpriv_h264_has_num_reorder_frames`, `avpriv_split_xiph_headers`). `ofc_thermal_guard.log` recorded **rapid `78.0 / 63.0 °C` throttle ping-pong**, peaking at **`91.94 °C`** (`20:56:57`) → `1.25 GHz`! | Saturates all 4 cores & cuts clock speed **in half** within 3–18 s of loading `www.cnn.com` |
| **2** | **`NVKernel` (`NV43`) GL Wait & Texture Page-In Thrashing** | `PID 16766` held **`3× NV30GLContext` + `1× NV40Surface` (`1280×696`)**. Compared to idle (`79_`): `hardwareWaitTime` jumped `35,042` → **`782,779,622`** (`22,338×`), `swapCompleteGLWaitTime` `17,521` → **`291,813,642`** (`16,655×`), `clientGLWaitTime = 50,806,873`, **`texturePageInBytesPerSample = 1,816,293,568`** (`1.82 GB`), `dataGLBytesPerSample = 1.05 GB`, `commandGLBytesPerSample = 528 MB`, `contextGLSwitchCount = 28,314`, `bufferSwapCount = 26,876`, `vramUsed = 101.9 MB / 256 MB` | Massive GPU/GART stall & compositor lag (even while `WindowServer` PID `142` sat mostly idle!) |
| **3** | **`CoreAudio` Default-Device Failure Loop** | `system.log` spammed **`powerfox[16766]: HALDefaultDevice::GetDefaultDevice: server returned 0 for the default device, so picking one locally`** **`70+` times** in 5 min (every 2–5 s) despite `AppleDBDMAAudio` being active (`IOAudioEngineState = 1`, `IntSpeakers`, `44100 Hz`, `coreaudiod` PID `143` attached). `MediaPlayback #1..#3` spun in `__psynch_mutexwait` + `resampler_basic_direct_single` | Continuous IPC + mutex contention during media playback |
| **4** | **`libmozglue` / Darwin 12 `malloc_zone_t` Incompatibility** | CLI `--version` emitted `13×` `malloc: *** error for object 0x28xxxx: pointer being freed was not allocated`. Live `vmmap 16766` failed with **`task_malloc_get_all_zones: error reading num_zones at 0`** (`Symbolication: Can't get malloc zones`). `sample 16766 5` also crashed with **`Bus error: 10`** (whereas `sample 16766 2` succeeded) | Breaks Apple heap/zone introspection; potential allocator overhead or corruption under heavy DOM churn |

*(Note: `/usr/bin/sample`, `/usr/sbin/spindump`, `/usr/sbin/dtrace`, `/usr/bin/fs_usage`, `/usr/bin/sc_usage`, `/usr/bin/vmmap`, `/usr/bin/notifyutil`, and `/usr/sbin/tcpdump` are all native `Mach-O executable ppc` on `10.8.5-OFC1`; `heap`, `leaks`, and `ktrace` are absent.)*

---

## 2. Staged Trap / Trace Environment (Armed & Ready)

1. **Profile Backup (Reversible):** `/private/var/tmp/ofc_pf_trace/profile_backup.tar.gz` (preserves bookmarks & pre-bundled `uBlock0@raymondhill.net` `1.16.6.1` + `jid1-TSgSxBhncsPBWQ@jetpack`).
2. **Cache Wiped Clean:** `/Users/user/Library/Caches/PowerFox/*` (`0` entries remaining) + profile `cache2`, `startupCache`, `OfflineCache`, `thumbnails`, `sessionstore*`, `shader-cache`.
3. **On-Target `1 Hz` Probe Staged:** `/usr/local/ofc/ofc_pf_target_probe.py` (Python 2.6+ compatible, logs `pcpu`, `rss_kb`, `vsz_kb`, `NVKernel` `hardwareWaitTime`/`swapCompleteGLWaitTime`/`vramUsedBytes`, `HALDefaultDevice` count, `malloc` error count, and last thermal-guard line).
4. **Target Cooldown Verified:** `2026-12-21T21:08:36 CPU cooled 59.80C <= 63.0C -> 2.50GHz DPS (rc=0)`.
5. **Note on `vmmap` / `sample` quirks:** `10.8.5` `vmmap` lacks `-summary` (harness updated to `-resident`); `sample` `-file <path>` is used for both load-phase (`8s`) and steady-phase (`8s`) captures, with `|| true` guarding against the `Bus error: 10` edge case.

---

## 3. 4-Phase Clean-Cache `www.cnn.com` A/B Capture & Acceleration Test Plan

> **Stop Gate:** Nothing has been auto-launched yet so you can either say "fire automated baseline" or browse interactively while we attach with `--attach-only`.

| Phase | Preset Mode | What Changes | Command | Success Metrics |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **`baseline`** | Clean cache, stock `PowerFox 26.4.1` defaults (empty `user.js`) | `python live_session/ofc_powerfox_profiler.py --capture --mode baseline --url https://www.cnn.com --duration 35` | Establishes cold-cache CPU%, `avcodec` thread count, `hardwareWaitTime` delta, peak °C, `HALDefaultDevice` count |
| **2** | **`media_off`** | Kills autoplay/MSE/`ffmpeg`/`ffvpx`/`mp4` storm, mutes `cubeb`, disables IPv6 DNS fallback & tab animations | `--prep-clean --mode media_off` then `--capture --mode media_off --url https://www.cnn.com --duration 35` | Expect dramatic drop in `avcodec` threads, CPU% (`350%` → `< 100%`), & **zero** `91 °C` / `1.25 GHz` throttle trips! |
| **3** | **`tuned_v1`** vs **`gl_accel`** | A/B test software compositor relief (`layout.frame_rate=30`, `128 MB` RAM cache, `OMTC`, `baselinejit`/`ion`) vs forced OpenGL (`layers.acceleration.force-enabled=true`, `layers.prefer-opengl=true`, `gfx.canvas.azure.accelerated=true`) | Repeat `--prep-clean` + `--capture` for `tuned_v1` and `gl_accel` | Compare `hardwareWaitTime`, `swapCompleteGLWaitTime`, `texturePageInBytesPerSample`, `vramUsed`, and interactive scroll feel |
| **4** | **Native Shim / Rebuild** *(only if needed after Phases 1–3)* | Target `libmozglue` `malloc_zone_t` mismatch (`DYLD_INSERT_LIBRARIES` interpose), `CoreAudio` default-output plist fix (`com.apple.audio.SystemSettings`), or custom `ppc` dylib rebuild once isolated `/Developer_PPC` SDK (`93_`, `94_`) is installed | Informed by `95_` engine dissection & Phases 1–3 deltas | Eliminate `malloc` zone mismatch & `HALDefaultDevice` spam completely |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Performance Regression Is Root-Caused, Not Mysterious Slowness:** On `www.cnn.com`, stock `PowerFox 26.4.1` triggers a **compounding thermal + GL + audio feedback loop**: `20+` software `avcodec` threads push CPU Card A to `91.94 °C` (tripping a `50%` clock cut to `1.25 GHz`), while `NV43` thrashes `1.82 GB` of texture page-ins (`hardwareWaitTime = 782.8M`) and `CoreAudio` spams `HALDefaultDevice` `70+` times/5 min.
2. **Every Bottleneck Is Directly Actionable Without Throwing Away `PowerFox`:** Config-level `user.js` presets (`media_off`, `tuned_v1`, `gl_accel`) can test disabling the storm in `< 2 min` per run, while the `malloc_zone_t` / `CoreAudio` bugs point cleanly to targeted OS/shim fixes.
3. **Reusable Live Performance Harness (`ofc_powerfox_profiler.py`):** Provides reproducible clean-cache `sample` + `1 Hz` `NVKernel` + thermal + `syslog` delta capture for every browser/GPU/driver change on `PowerMac11,2`.



