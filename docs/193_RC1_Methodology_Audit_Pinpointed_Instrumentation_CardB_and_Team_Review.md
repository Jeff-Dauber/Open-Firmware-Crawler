# 193 — OFC v2 RC1 Methodology Audit, Pinpointed Live Instrumentation, Card B Load Balancing & 11-Agent Team Review (**HOLD FOR APPROVAL**)

> **Status:** **READ-ONLY DIAGNOSTIC AUDIT COMPLETE — HOLDING FOR USER APPROVAL.**  
> **Zero** permanent source, bundle, plist, LaunchDaemon, or DMG edits were made during this pass. Temporary Card B inversion (`hw.availcpu = 3`) and temp profile (`/tmp/ofc_probe_noubo_prof`) were cleanly restored/removed (`final_hw_availcpu = 4`, `0` leftover browser processes).  
> **RC1 Release Verdict (Unanimous 11/11 Team Consensus):** **HOLD — DO NOT CUT RC1 FINAL** until the P0 wiring, CSS, userscript, BIOS mouse, DMG parity, and benchmark gate defects below are resolved and re-verified in one clean proof run.

---

## 0. Evidence Artifacts Collected in This Pass

- **Live Probe A (`cnn_baseline_4core`, `cnn_card_b_inversion`, `cnn_card_b_no_ublock`):**
  - Mach 5 ms PPC32 profile (100% symbolicated, `202` regions, `865` samples): `cnn_baseline_4core_mach_5ms.json`
  - Screenshots (Arm 1 — 4-core SMP): `t10s`, `t25s`, `t45s`
  - Screenshots (Arm 2 — Card B inversion): `t10s`, `t25s`, `t45s`
  - Screenshot (Arm 3 — Card B inversion, no uBlock0): `cnn_card_b_no_ublock_now.png`
- **Live Probe A3 + Restore + Probe B (`v=2GgV7bgBS4Q`):**
  - Structured results (`dom_img`, `a3_gdb`, `restore`, `probe_b`, `plist_ytbridge`, `yt-dlp` CLI, `curl -sI -r 0-1023`): `probe_a3_b_results.json`
  - Screenshots: `yt_probe_b_t8s.png` (live `320×240` bottom-right box capture!), `yt_probe_b_end.png` (blank white frame w/ active audio + `:4255` pills)
  - Prior user-tab screenshot: `live_user_yt_bug.png` (`"Something went wrong. Refresh or try again later."`)

> *Note on initial `run_pinpointed_probes.py` (`task-18829`):* Timed out at `600 s` during Arm 3 (`cnn_card_b_no_ublock`) due to stacked `90 s` cooldown waits. Arm 1 & Arm 2 finished cleanly; `finish_probe_a3_and_b.py` (`task-18866`, `2m3s`, exit `0`) captured Arm 3 + `gdb-967`, restored `hw.availcpu = 4`, and completed all of Probe B.

---

## 1. CPU Affinity & Card B Load Balancing Audit

### Why Card B Inversion Was Not Running
1. `tools/ofc_card_affinity_balancer.py` (`v2.0.0`, SHA `99bcefad...`) has **NO LaunchDaemon** in `/Library/LaunchDaemons/` and is **NOT invoked** by `tools/ofc_net_regression_bench.py`, `tools/ofc_memgovernor.py`, or `tools/ofc_thermal_guard.py`. `live_session/build_ofc_ml_10_8_5_community_dmg.py` only copies it passively to `OFC Tools/UI-Invoked Helpers/` (`:1074`). `/var/log/ofc_card_affinity.log` is `0 B` (`docs/189_:45`).
2. `config/ofc_release_manifest.json:133` overstates its status as `"verified_on_quad"`.
3. Every `w27`–`w29b` benchmark JSON ran at **`hw.availcpu = 4`** (`card_b_share_pct` averaged `47.5–54.0%` across balanced 4-core SMP runs; our live idle snapshot before Probe A showed `card_b_share_pct = 30.0%`, `CPU A0 = 75.94 °C`, `A1 = 74.98 °C`, `B0 = 40.56 °C`, `B1 = 42.09 °C` — Card A runs `24–35 °C` and `+10–13 W` hotter due to master CPU 0 IRQs/WindowServer + chassis/TIM/leakage asymmetry).

### Live Pinpointed 3-Way Probe A Comparison (CNN `https://www.cnn.com/`)

| Arm | `hw.availcpu` | Card B Share / Temps | `plugin-container` RSS / CPU | Visual Observation & Trackers |
| :--- | :---: | :--- | :--- | :--- |
| **A1: `cnn_baseline_4core`** | `4` | Default SMP (~50%)<br>Menu bar: `64 °C` (`t10s`) → `67 °C` (`t25s`) → `63 °C` (`t45s`) | High (with `uBlock0` 12 KB DB) | `t10s`: `"CNN Headlines"` still **grey placeholder**; status bar: `"Performing a TLS handshake to www.ugdturner.com..."`. `t45s`: `"CNN Headlines"` populated. |
| **A2: `cnn_card_b_inversion`** | `3`<br>(slot 1 parked) | **`60.9%` on Card B**<br>CPU A1 `0.0%` / `60.63 °C` (cooled from `75 °C`!)<br>B0 `42.41 °C`, B1 `41.44 °C`<br>Menu bar: `75 °C` (`t10s` burst) → **`64 °C` (`t25s` & `t45s`)** | `866 MB` (`127.4%` CPU mid-run) | `t10s`: `"CNN Headlines"` **already popped in** + bottom story cards visible earlier than A1. Status bar at `t25s`: `"The TLS handshake finished for www.dianomi.com..."` (native-ad tracker bypassing stripped `12 KB` DB). |
| **A3: `cnn_card_b_no_ublock`** | `3`<br>(slot 1 parked) | `A0 = 72.31 °C`, `A1 = 62.08 °C`, `B0 = 42.56 °C`, `B1 = 46.05 °C`<br>Menu bar: `71 °C` | **`666.6 MB` (`204.2%` CPU)**<br>Parent: `222.1 MB` (`2.8%`) | `domNodes: 5800`, `all_imgs: 116` (`115` decoded!), `total_res: 211`, **`img_dur_ms: p50 = 2,100 ms, p90 = 51,904 ms, max = 52,556 ms`**, **`img_ttfb_ms: p50 = 0, p90 = 0`**. CNN `"Legal Terms and Privacy"` modal appeared without uBlock0. Proves **CNN itself** (not uBlock0) drives `666–901 MB` content RSS! |

*(Note: System Preferences `Sharing` window remained open across A1/A2 captures from an earlier session; untouched per read-only scope.)*

### Bugs Found in `tools/ofc_card_affinity_balancer.py` (Must Fix Before Daemonizing)
- `:298`: `--daemon` blindly calls `set_cpu_slot_online(1, False)` on **any `hw.ncpu >= 2`** — would halve a Dual-Core `PowerMac11,2` to **1 core**! Must gate on `hw.ncpu == 4` and Card A−B thermal delta.
- `:44-52`: `get_processor_ports()` leaks `plist` OOL memory (missing `vm_deallocate`) and processor send rights.
- `:205-207`: `tag_process_threads()` leaks `task.value` Mach port on `task_threads` error.
- `:297-335`: `--daemon` forks `ps auxww` every `1.0 s`, matches any process containing `"ffmpeg"` (`:321`), re-tags unchanged threads every tick, and has **no `SIGTERM` handler** to bring CPU slot 1 back online on shutdown.
- `:140-163`: `read_temps()` forks `/usr/sbin/ioreg` instead of ctypes `IOKit`.

---

## 2. Benchmark Methodology Escapes (`w27`–`w29b` Audit)

The team independently verified **8 concrete harness escapes** explaining why reported numbers looked greener than empirical experience:

1. **False `yt_home.png` settlement (`17.9 s` vs `36.3 s` actual save, `w29b`):**
   - `measure_true_e2e_load()` (`tools/ofc_net_regression_bench.py:824-863`) latched `settled_ms = 17,881 ms` while `visImgs` was **`"0/0"`** (`realPending = 2`). At `24,276 ms`, a **`45.21%` repaint** collapsed `diff_blank_pct` from `44.17% → 6.27%`, yet `settled_ms` was **never invalidated**. The loop exited at **`36,303 ms`** via `realPending: null` (`rp is None or rp == 0` at `:847`), saving `yt_home.png` with **0 video thumbnails** (avatars/icons counted as `11/11` `img.complete`) and a **live Sponsored Roblox ad** (`"Casual Roblox Fishing Game"`).
   - Earlier in `w29`, `yt_home` falsely locked `4,819 ms` on a blank shell (`domNodes: 581`, `diff_blank_pct: 0.24%`, `hover_ok: False`).
2. **CNN & Reddit timeouts masked by `first_content_ms` and `all_hygiene_ok: true`:**
   - `w29b` CNN: `visual_first_content_ms = 13,885 ms`, **but `timed_out = true` (`81,493 ms`, `screenshot: null`, `audit_end: {}`, `pending_requests: timed out`, `RSS = 901.6 MB`, `329.7%` CPU)**. A final failed `screencapture` at `t=63,830 ms` overwrote `last_png` with `None` (`:843,853-857`).
   - `w29b` Reddit: `visual_first_content_ms = 14,152 ms`, **but `timed_out = true` (`56,626 ms`, `readyState: "interactive"`, status bar `"Transferring data..."`)**.
   - `all_hygiene_ok` (`:1832`) checks **only** process counts — it ignores `timed_out`, `mach` `rc`, `errorCode`, `hover_ok`, and `sample_rate`.
3. **Missing `/tmp/ofc_fast_mach_hist.py` (`rc=2`) & `yt_30s.png` blank race:**
   - `ofc_net_regression_bench.py:912` calls ephemeral `/tmp/ofc_fast_mach_hist.py` (failed `Errno 2` in `w27`, `w29`, and `w29b`). Worse, in `suite_d_yt_watch` (`:1609-1633`), that instant `rc=2` failure stripped **~30 s of hydration lead time**, causing `snap30` (`el_s >= 28.0`) to capture blank white `yt_30s.png` (active tab speaker icon, zero video box yet).
   - Also discovered: `live_session/ofc_fast_mach_hist.py` (`v1`, SHA `bed2810f...`) drifted from `tools/ofc_fast_mach_hist.py` (`v2.1`, SHA `9a454115...`).
4. **Thermal clamp & cooldown bypass across ALL `w29b` suites:**
   - Docstring claims mandatory `<= 60 °C` `wait_thermal_cool_strict`, yet callers invoke `wait_thermal_cool(20)`/`(25)` (`:1414,1475,1512,1555`), ignore return values, and fail open on `max_c is None` (`:683`). `temps_start` is `{}` in **all 5 JSONs**.
   - **Every single suite in `w29b` ended clamped at `1.25 GHz`:** CNN `peak 86.64 °C` (`1` panic), YT Home **`peak 91.75 °C`** (`1` panic — only `7.25 °C` below `SATN` `99 °C` cutoff!), YT Watch `peak 86.94 °C` (`1` panic, `144.4 s` clamped), Reddit `peak 83.06 °C` (`49.0 s` clamped).
   - `thermal_log_slice()` (`:376-438`) also over-counts `clamped_s` (`129.5 s` inside an `81.5 s` CNN run) because it adds full `held=Xs` lines without clipping to `suite_start_ts`.
5. **Optical loopback sample-rate regression (`48 kHz` → `44.1 kHz`):**
   - `w28` ran at `48,000 Hz` (`drift_ms_per_min: -91.05`, though inline loopback was contaminated at `4.23 dB` / `corr_peak 0.0332` by Suite A2 — bypass `or OPTICAL_LOOPBACK` at `:1379`).
   - **`w29` and `w29b` silently ran at `44,100 Hz`** despite `requested_rate: 48000` (likely locked by `44.1 kHz` `ofc_test_sample.mp4` at `:1140` + no `--force-rate` passed), causing **`drift_ms_per_min: -340.06 ms/min` (3.7× worse)** and `zero_cb_during_active: 355` (up from `104`).
6. **`OFC-Companion` temp skew (`10.0 °C`):** `w29b` `rc1_platform_snapshot` logged `companion.cpu_temp_c = 57.7 °C` while `ioreg` reported `CPU A0 = 67.7 °C`.
7. **Manifest & `docs/186_` whitewashing / drift:**
   - `config/ofc_release_manifest.json:276` **inverts** `gdb-967` (`-gstabs` vs `-gdwarf-2` — live `rc1_live_dogfood_report.json` shows **`stabs_ok = False, dwarf2_ok = True`**!).
   - `docs/186_:203-214` presents `w29b` timeouts, blank `yt_30s.png`, Roblox ad + blank `yt_home.png`, `ump.spsrejectfailure`, `901.6 MB` RSS, `91.75 °C` panic, `mach rc=2`, and `44.1 kHz` drift as `"IMPROVED" / "PASS"`.
   - `w27_v227_6gb_visual.json` logged **`malloc_error_break: 26`** in both `mach_parent` and `mach_content` (never rechecked in `w29`/`w29b` due to `rc=2`).

---

## 3. Pinpointed Live Root-Cause Proofs (All 3 Browser/YT Bugs Proven)

### A. YouTube `320×240` Bottom-Right Video Box — **PROVEN WITH PIXEL RECTS & SCREENSHOT**
- **Live capture:** `yt_probe_b_t8s.png` shows Big Buck Bunny literally collapsed into a tiny `320×240` box in the bottom-right quadrant of the black player frame!
- **Exact DOM geometry (`probe_a3_b_results.json`, `t=8s, 16s, 24s, 28s`):**
  - `#movie_player`: `x:24, y:80, w:830, h:435, display: flex, alignItems: center, justifyContent: center, position: relative`
  - `.html5-video-container`: **`x:439, y:297, w:0, h:0`** (flex-centered dead center of `#movie_player`!)
  - `<video>`: inline **`style="width: 773px; height: 435px; left: 28px; top: 0px;"`**, computed **`x:467, y:297, w:320, h:240, minWidth: 320px, minHeight: 240px`**
- **Exact offending lines (`patches/ofc_net/youtube-video-first.user.js:148-154`):**
  - Line `151` overrides line `148` (`display: block !important`) with `#movie_player { display: flex !important; align-items: center !important; justify-content: center !important; }` (also set inline in `swapInPageDirect()` at `:490-492`).
  - Lines `152-154` force `#movie_player video:not(#ofc-direct-video) { min-width: 320px !important; min-height: 240px !important; height: auto !important; }`, collapsing YouTube's inline `773×435` / `996×560` box to `320×240`.
- **Blank white `yt_probe_b_end.png` (`t=36s`):** Identical to `w29b` `yt_30s.png` — active speaker icon playing audio (`v_ct=15.56s`) behind a blank white viewport with `"Popout / Direct :4255"` + `"Video-First: ON"` pills; `:4256` returned `HTTP 504 Gateway Timeout` at `t=20s, 32s, 36s` as main thread stalled. `showPosterOverlay()` (`:317-351`) never calls `syncSkeletonPlayerStacking()` (`:465`), which only elevates `body > #player.skeleton` *after* `DIRECT_VID_ID` exists.

### B. YouTube `"Something went wrong..."` (`ump.spsrejectfailure`) & `:4255` Failure — **PROVEN 100%**
- Live LaunchAgent `/Users/user/Library/LaunchAgents/org.ofc.ytbridge.plist` (NOT committed in repo!):
  ```xml
  <key>OFC_YTDLP_BIN</key>
  <string>/usr/local/ofc/yt-dlp</string>
  ```
- **Live CLI proof (`probe_a3_b_results.json`):**
  - `/usr/local/ofc/yt-dlp --version` → **`rc=127`, `env: python3: No such file or directory`** (MacPorts only has `/opt/local/bin/python3.12`).
  - `/usr/local/bin/yt-dlp` (`#!/bin/sh\nexec /opt/local/bin/python3.12 /usr/local/ofc/yt-dlp "$@"`) → **`rc=0`, `2026.12.12`**.
  - `/usr/local/bin/yt-dlp --no-warnings -g -f "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480][ext=mp4]" "https://www.youtube.com/watch?v=2GgV7bgBS4Q"` → **`rc=0`**.
  - `curl -sI -r 0-1023` on **BOTH** returned URLs → **`HTTP/1.1 206 Partial Content`** (`video/mp4` and `audio/mp4`)! **Zero 403!**
- Because the plist override shadowed `ofc_yt_bridge.py:48`'s correct default (`/usr/local/bin/yt-dlp`), `/prepare` silently fell back to `innertube_ios` (`403`), leaving YouTube on native MSE UMP until **`ytErrCode: "ump.spsrejectfailure"`** killed it (`live_user_yt_bug.png`, `w29b` `player_diag`). Note: `ofc_yt_bridge.py`'s `/health` (`:1626-1648`) only checks `os.path.isfile(YTDLP_BIN)`, which passes falsely even when `env: python3` fails!
- Also note: `MOZ_LOG`/`NSPR_LOG_FILE` media logs produced **`0`-byte files** (`probe_b_media.log`, `probe_b_media.log.child-1`), confirming release UXP strips/disables runtime `MediaDecoder:4` logging.

### C. CNN Slow Image Pop-In & `666–901 MB` RSS — **PROVEN WITH MACH 5 ms + `ResourceTiming`**
- **Mach 5 ms profile (`cnn_baseline_4core_mach_5ms.json`, `865` samples, `202` regions, `2,066` unique addresses, `0` crashes):**
  - **`image::DecodePoolWorker` is completely IDLE** (`1,213` samples in `WAIT_CV_LOCK` → `PR_WaitCondVar` → `___psynch_cvwait`)! Image decoding CPU is **NOT** the bottleneck.
  - Main thread **`th0` spends `48.9%` (`423/865`) in `_mach_msg_trap` (`WAIT_MACH_MSG`)** and **`50.2%` (`434/865`) `ON_CPU`**, led by:
    - JS GC marking: `js::GCMarker::processMarkStackTop` (`2.2%`) + `markAndScan<js::Shape>` (`0.9%`) = **`3.1%`**
    - Layout / display-list rebuilds: `nsIFrame::BuildDisplayListForChild` (`1.5%`) + `nsLayoutUtils::GetNearestScrollableFrame` (`1.1%`) + `nsIFrame::GetOffsetToCrossDoc` (`1.1%`) = **`3.7%`**
    - **`jemalloc` churn** *(OFC-Net DOES use `jemalloc`, correcting Worker 4)*: `_arena_malloc` (`1.3%`) + `_je_malloc` (`1.1%`) + `_ozone_free_definite_size` (`0.7%`) = **`3.1%`**
    - `nsTArray_base::ShiftData` (`1.5%`), `_objc_msgSend` (`1.3%`), `_logb` (`1.1%`), `graphite2::vm::Machine::run` (`0.9%`), `nsCSSRuleUtils::SelectorMatches` (`0.9%`)
  - `task_events_delta` (`15.3 s`): `3,920` page faults (`0` pageins, `864` CoW), `10,253` Mach syscalls, `7,331` Unix syscalls, `4,630` context switches.
- **`a3_gdb` (`gdb-967` on PID `39492`):** Attached cleanly and caught main thread at `0x06fd2f08 in mach_msg_trap ()`, corroborating Mach 5 ms. *(Caveat: `quit` emitted a harmless stderr notice and truncated after thread 0's leaf due to dyld debug-info warnings.)*
- **`ResourceTiming` (`cnn_card_b_no_ublock`):** `img_dur_ms` **`p50 = 2,100 ms, p90 = 51,904 ms, max = 52,556 ms`** while **`img_ttfb_ms: p50 = 0, p90 = 0`**, proving images sit queued/blocked behind JS/GC/layout/IPC/ad-tracker storms (`www.ugdturner.com`, `www.dianomi.com`).
- **NV43 VRAM pressure (`w29b`):** `texturePageInBytesPerSample = 494.5 MB`, `surfacePageOutBytesPerSample = 143.4 MB`, `contextGLSwitchCount = 55,195`.

---

## 4. Full 11-Agent RC1 Audit Synthesis

Every single requested conversation replied in full (**11/11**):

| Agent / Conversation | Domain Focus | Key Unique Catches & Contributions |
| :--- | :--- | :--- |
| **`Layer 0 Coding Worker`** (`7cbf21af`) | PPC toolchain, XNU, thermals | `OFC-Companion` `10.0 °C` skew (`57.7` vs `67.7 °C`); `ofc_ports` wrapper parity check (`gdb-967`, `cmake_ppc32_static`, `collect2`/`ld`, `CURL_CA_BUNDLE`) in DMG; fail-loud `OFC-Companion` `ytdlp_ok` + `--doctor` self-test. |
| **`OFC v2 RC1 Release Integrator`** (`eef64369`) | DMG, manifest, leak checks | **`is_py3_tool` selftest bypass** hiding IP leaks (`ofc_yt_bridge.py:11`, `ofc_xnu_slppc_dualboot_builder.py:14`, `ofc_universal_gpu_pkg.py:672`) + hex IP **`c0a80ac8`** (`install_ofc_link_local.py:15,17`); Step 14 only scans 3 files; `OFC-ML-PPC-10.8.5-OFC2-RC1.dmg` not built yet; legal docs omitted from DMG; `ofc_card_affinity_balancer.py` `task.value` leak & no `SIGTERM` restore. |
| **`Main Thread`** (`e40da341`) | Orchestration, cross-check | `youtube-video-first.user.js:148-154` exact `display:block`→`display:flex` override; `temps_start: {}` empty in all 5 JSONs; `ofc_memgovernor.py` missing from DMG/provisioner; `videos_after_hover: 1` & `526.8 ms` hover regression (`+115%`). |
| **`1st Worker (Helium)`** (`9ae1bad2`) | Performance, GPU/VRAM | Caught **NV43 `texturePageInBytesPerSample = 494.5 MB`**, `contextGLSwitchCount = 55,195`, `surfacePageOutBytesPerSample = 143.4 MB` in `w29b`; thermal panic `7.25 °C` below `SATN` `99 °C` cutoff. |
| **`2nd Worker (Helium)`** (`5bc72262`) | Bench gates, packaging | Launchd minimal-`PATH` (`env -i PATH=/usr/bin:/bin`) `yt-dlp` selftest gate; separate `first_paint_ms` / `hero_media_ready_ms` / `onload_ms` verdicts; dogfood honest `XFAIL` tags. |
| **`3rd Worker (Helium)`** (`e0549a52`) | Thermal, optical, YT | Flagged `w29b` `44.1 kHz` vs `48 kHz` optical mismatch (`-340.06 ms/min` drift), `yt_home.png` Sponsored Roblox ad escape, and fail-closed bench gate spec (`w30_rc1_final.json`). |
| **`4th Worker (local agent)`** (`ce756a85`) | Dogfood, `gdb`, `r2` | `gdb-967` manifest inversion (`stabs=False, dwarf2=True`), `r2 5.9.8` `rasm2` PPC asm fail, vacuous `0/0` `visImgs` bug, `too_much_recursion_count: 16` alert. *(Note: Mach 5 ms corrected its no-`jemalloc` guess.)* |
| **`5th Worker (Helium)`** (`3bfe397d`) | Cross-wave regressions | Full `w27`→`w29b` table showing CNN RSS doubled (`433.7 → 901.6 MB`), `yt_home.png` `45.21%` repaint at `24.3 s`, `docs/186_` whitewashing, and missing `ofc_memgovernor`/`uBlock0`/`accept-encoding` in DMG builder. |
| **`Wave 16, Wine <THIRD_PARTY_GAME>, BIOS Mouse & Release Executor`** (`648f40f0`) | BIOS mouse, <THIRD_PARTY_GAME>, W16 userscript | **FATAL:** `ofc_bios_mouse.fth:28` `_om_clamp` (`rot max min` **always returns `0`!**) + `7`-vs-`8` tab math (`:82`); **FATAL:** `onlink_launcher_gate.py` (both copies) Py3.10+ syntax/`input()` breaks stock OS X 10.8.5 Python 2.7; **`ofc_card_affinity_balancer.py:298` halves Dual-Core G5s** + `host_processors` VM leak; `w27_v227` **`malloc_error_break: 26`**; `youtube-video-first.user.js` dropped W16 `BLOCK_API_RE`/`PRUNE_SEL`/`rAF` throttle + added `-moz-crisp-edges` (`:519`); `/health` vs `/status` endpoint fix. |
| **`OFC v2 RC1 Gap-Closure & GDB Fixer`** (`9332819d`) | Optical, Mach v2.1, `gdb-967` | **`ofc_optical_loopback.c` `--force-rate` never passed by bench**; `live_session/` vs `tools/` `ofc_fast_mach_hist.py` v1/v2.1 drift; `w28_cnn` `13,596` page faults + `TASK_DYLD_INFO` drop; `OFCCompanion.m:556` `popen()` fallback; `docs/189_` leftovers (`libffi.8.dylib`, `app.update.enabled=true`, `/opt/local/bin/ld`). |
| **`RC1 Target Binary & Config Forensic Scout`** (`7b6e471f`) | Community payload, CA, UIDs, plist | **5-cert (`8,178 B`) `ofc_modern_roots.pem`** vs `185 KB` MacPorts bundle; **UID `501` vs `502` mismatch** (`build_ofc_ml_10_8_5_community_dmg.py:943`, `apply_community_ofc1.py:128`); `44.1 kHz` `ofc_test_sample.mp4` sample-rate lock; `run_mach` instant `rc=2` stripping `30 s` lead time before `yt_30s.png`; `uBlock0` filter file lacks modern YT in-feed ad rules; stray `run_detached.sh`; legal docs DO exist at root (`LICENSE`, `EULA.md`, `PRIVACY.md`, `THIRD_PARTY_NOTICES.md`). |

---

## 5. Deduplicated Action Plan (HOLDING FOR USER APPROVAL)

### P0 — Must Fix Before Cutting RC1 Final
1. **Fix `org.ofc.ytbridge.plist` + commit canonical LaunchAgent/Daemon plists** (`OFC_YTDLP_BIN=/usr/local/bin/yt-dlp`, plus startup `--version` probe & `ytdlp_ok`/`ytdlp_version` on `:4255/health`; refuse silent `innertube_ios` masking on missing `python3`).
2. **Fix `patches/ofc_net/youtube-video-first.user.js`** (`:148-154`, `:317-351`, `:465`, `:490-492`, `:519`): scope `display: flex` strictly to `#movie_player.ofc-direct-active`, keep `.html5-video-container { width: 100%; height: 100%; }`, drop `min-width:320px; min-height:240px; height:auto !important;` on native `<video>`, call `syncSkeletonPlayerStacking()` from `showPosterOverlay()`, remove `-moz-crisp-edges`, and restore W16's safe `BLOCK_API_RE` / `PRUNE_SEL` / `rAF` throttle.
3. **Fix `captures/ofc_bios_v2_build/ofc_bios_mouse.fth`** (`:28` `_om_clamp` → `>r max r> min`; `:82` `8 * r> / 0 7 _om_clamp`).
4. **Fix `onlink_launcher_gate.py`** (both copies) for Python 2.7 + 3.12 compatibility (`raw_input`/`input`, drop `from __future__ import annotations` & `dict | None` & `pathlib` & `datetime.utcnow()`).
5. **Restore static ad/tracker blocking in `uBlock0`:** Add YT in-feed ad selectors (`ytd-ad-slot-renderer`, `ytd-in-feed-ad-layout-renderer`, `ytd-banner-promo-renderer`, `ytd-promoted-*`) and baseline tracker rules (`ugdturner.com`, `dianomi.com`) without re-enabling `autoUpdate` poisoning.
6. **Sync DMG builder (`live_session/build_ofc_ml_10_8_5_community_dmg.py`) & fix UID/CA/IP leaks:** Bundle `ofc_memgovernor.py` + `com.ofc.memgovernor.plist`, `org.ofc.ytbridge.plist`, `org.ofc.companion.plist`, legal docs (`LICENSE`/`EULA.md`/`PRIVACY.md`/`THIRD_PARTY_NOTICES.md`), full CA bundle (`>= 100 KB`), dynamic UID (`502` on Quad, not hardcoded `501`), remove `is_py3_tool` bypass + hex IP `c0a80ac8` + stray `run_detached.sh`, decide whether `OFC-Net.app`/`OFC-Vidplay.app`/`VDA` belong inside the community DMG.
7. **Fix `tools/ofc_net_regression_bench.py` & unify `ofc_fast_mach_hist.py`:** Install canonical v2.1 to `/usr/local/ofc/ofc_fast_mach_hist.py` (drop `live_session/` v1), reset `settled_ms` on `diff_prev >= 0.35%`, forbid `visImgs: "0/0"` & `rp is None`, retain last PNG on capture failure, enforce `wait_thermal_cool(90, 60.0)` fail-closed, clip `thermal_log_slice` to `suite_start_ts`, remove `or OPTICAL_LOOPBACK` bypass, generate `ofc_test_sample.mp4` at `48 kHz` / pass `--force-rate 48000`, and gate `all_hygiene_ok` on `timed_out`, `mach rc`, `errorCode`, `video` rect `>= 600×330`, `hover_ok`, and `sample_rate`.

### P1 — High-Value Hardening & Truthful Docs
8. **Harden `tools/ofc_card_affinity_balancer.py` before enabling as LaunchDaemon:** Gate CPU 1 park on `hw.ncpu == 4` + Card A−B delta, fix `host_processors` & `task.value` leaks, cache tagged threads, add `SIGTERM` restore, switch `read_temps()` to `IOKit`.
9. **Reconcile `config/ofc_release_manifest.json` & `docs/185_`, `186_`, `189_`:** Fix `gdb-967` (`-gdwarf-2` PASS / `-gstabs` offset-`0x0` XFAIL), `r2 5.9.8` `rasm2` decode-only XFAIL, `OFC-Companion` `10.0 °C` skew, `OFCCompanion.m:556` `popen()` fallback, `/etc/launchd.conf` live verification, `libffi.8.dylib` / `app.update.enabled` / `/opt/local/bin/ld` leftovers, and `27` vs `30` payload count.
10. **Clean target CNN JS/GC/layout & `jemalloc` follow-up + `malloc_error_break` re-check** in `w30_rc1_final.json` (plus `OFC-Companion` `--doctor` health check and `ytdlp_ok` HUD pill).

### P2 — Defer to RC2
- Full `OFC-Net.app` C++ multi-process / `image.mem.surfacecache` tuning after `w30` confirms exact impact of tracker blocking + Card B inversion.
- Re-evaluating `r2` assembler (`vasm`) or `gdb-967` offset-`0x0` `N_SLINE` patch.

---

**HOLDING:** Reply with approval (all P0+P1, or any subset) and we will execute the fixes cleanly, re-run `w30_rc1_final.json` + dogfood, and cut the RC1 final DMG.
