# 190 — `OFC-Net` RC1 Automated Benchmark, `gdb-967` / `radare2` / Mach v2 Capture & Whole-Team Analysis

**Date:** `2026-12-25`  
**Target:** `PowerMac11,2` (G5 Quad, `192.168.10.200`, `6,144 MB` DDR2 RAM, `10.8.5` Build `12F45-OFC2-RC1`, `OFC-BIOS v2.2.0`)  
**Artifacts:**
- Clean Regression Benchmark: `captures/benchmarks/w27_rc1_6gb_live.json` (`all_hygiene_ok: true`, `pageins: 0`)
- Suite A Audio-Trace Pass: `captures/benchmarks/w27_rc1_6gb_audio_trace.json`
- Deep Debugger Capture: `captures/benchmarks/w27_rc1_debugger_deep_capture.json` (`47,410 B`, `leftover_browser_procs: 0`)
- **Related:** [186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md](186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md) · [189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md](189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md)

---

## 1. Executive Summary & Headline Breakthroughs (`5/5` Team Reviews Complete)

1. **`6 GB` DDR2 RAM adds headroom (`-130 MB` CNN RSS), while thermal throttling masks wall-clock gains:** Across all 4 live Mach v2 captures (`cnn_active_load` & `yt_watch_playback`, parent & content), **`pageins` was `0`** *(note: `w26_retake_clean` and `w26_long_yt_verify` already showed `pageins: 0` at `4.5 GB` — `6 GB` did not newly eliminate paging in those captures)*. CNN `plugin-container` RSS dropped **`-130 MB`** (`673.7 -> 543.7 MB`), YT Home dropped **`-20%`** (`12.4s -> 9.8s`), and YT hover avg dropped **`-39%`** (`562.8 -> 341.5 ms`). However, Card A still hit **`89.11–89.36 °C`** (`thermal_panic_events: 1` on Reddit, `98.4 s` clamped at `1.25 GHz`).
2. **SMOKING GUN #1 — `80.3%` (`82.6%` w/ bignum helpers) of ALL CNN parent CPU is software `secp384r1`:**
   - `ofc-net` parent (`164.5%` CPU, `CPU A0 = 89.11 °C`) spent **`59.5%`** in `_fiat_secp384r1_mul`, **`12.2%`** in `_fiat_secp384r1_square`, **`5.4%`** in `_fiat_secp384r1_add`, **`2.3%`** in `_fiat_secp384r1_divstep`, and **`0.9%`** in `_fiat_secp384r1_sub` (**`80.3%`**; plus `_mp_cswap` `0.9%`, `___umoddi3` `0.9%`, `_s_mp_add_3arg` `0.5%` = **`82.6%`**).
   - **Verified ground truth:** `platform/security/nss/lib/ssl/sslsock.c:166` **already lists `ssl_grp_ec_curve25519` first**, whereas **`nsNSSIOLayer.cpp:2284–2296` leaves `ssl_sig_ecdsa_secp384r1_sha384` at index 1** in `sEnabledSignatureSchemes[]`! So P-384 fires heavily on **ECDSA-P384 certificate-chain verifications** across modern CDN subresources. WSL2's `ecp_secp384r1.c` uses `word_by_word_montgomery ... 64` + **`unsigned __int128`** (emulated on 32-bit `ppc_7450`), compounded by `31_freebl_p384_opt_wave9.patch:12` (`--param inline-unit-growth=10000 --param large-function-growth=10000`) causing GPR pressure/spills (`LR` `0x0`/`0x1`/`0xffffffff`). *(Note: Windows' drifted copy of `ecp_secp384r1.c` has `LIMB_CNT 12`, unlike WSL2's 64-bit/`__int128` version!)*
   - **Ready-made in-tree fix:** Reorder `sEnabledSignatureSchemes[]` to prefer `ecdsa_secp256r1` / `rsa_pss` / `rsa_pkcs1` ahead of `secp384r1`, remove `31_`'s huge inline-growth params, and switch 32-bit PPC to `platform/security/nss/lib/freebl/ecl/ecp_384.c` (`ec_group_set_gfp384`, `ECL_THIRTY_TWO_BIT`, already compiled via `manifest.mn:109`).
3. **SMOKING GUN #2 — Stripped `libavcodec.60.dylib` symbol-aliasing proof (saves wasted engineering!):**
   - `ofc_fast_mach_hist.py v2` attributed **`6.9%`** of YT content CPU to `_av_parser_iterate` and **`3.2%`** (`10.0%` LR) to `_avcodec_default_get_buffer2`.
   - **WSL2 `nm -n` check proved this is a stripped-symbol alias, NOT a parser-lookup bug:** `/root/ofc_ppc_ffmpeg_out/lib/libavcodec.60.dylib` has a **`106,240 B` (`104 KB`) stripped static-function gap** (`0x001c9290..0x001e3190`). Those samples are internal `ff_h264_*` / `frame_worker_thread` software H.264 decode functions mapped to the nearest preceding global `T` symbol. Also note `FFmpegVideoDecoder.cpp:138–152` uses `decode_threads = 2` for 480p YT (A/B `1` vs `2` for the `41.2k` syscalls / `26.9k` csw per 10s).
4. **SMOKING GUN #3 — Live `XUL` binary drift proven via `radare2 5.9.8` `rafind2`:**
   - Live `/Applications/OFC-Net.app/Contents/MacOS/XUL` (`106,034,108 B`, `BuildID 20261223065221`) has **`CANoAudioComponentPlugIns: count=0`** (proving `73_apple_at_vda_ppc.patch` is NOT compiled into the live binary yet!), `IOSurface: 272`, `AppleATDecoder: 28`, `AppleVDADecoder: 34`, and **`/root/: 821`**. Prefs have **`67` `/root/` `//@line` leaks** (`basilisk.js: 62`, `basilisk-branding.js: 3`, `firefox-l10n.js: 2`).
5. **SMOKING GUN #4 — `FD=285`/`234` nearing Darwin's `256` `RLIMIT_NOFILE` cliff + broken YT auto-handoff (`ump.spsrejectfailure` @ `62.2s`):**
   - `ofc-net` parent (`24545`) held **`285` open FDs (`reg=257`, `tcp=13`)** and `plugin-container` (`24563`) held **`234` (`reg=221`, `tcp=0`)** — leaving content **~22 FDs** shy of Darwin's default `256` soft limit!
   - YouTube Watch stops at **`62.137 s`** (`buffered: [[0, 62.2]]`, `avc1.4D401F (135) / mp4a.40.2 (140)`, `resolution: "0x0@30 / 854x480@30"`, `debug_info: "USDAI, SABR, s:80 t:0.00 b: P pbs:4635"`, **`errorCode: "ump.spsrejectfailure"`**, `too_much_recursion: 16`, `directActive: false`, **`popoutBtns: 0`** — down from `2` in `w26_retake_clean`!).
   - **`Layer 0` root cause of missing fallback UI:** `74_w26_general_webp_altivec_and_e10s.patch:1668–1721` **deleted `popoutBtns`** and wired `checkAutoHandoff` to `swapInPageDirect(vid, ct)`, which silently returns `false` forever when `!_preparedMeta || !_preparedMeta.streamable_full` (`ofc_yt_bridge.py:178–190` sets `streamable_full = False` on a byte-2 MB range probe 403/timeout!).
6. **SMOKING GUN #5 — Existing W23 AltiVec kernels (`70_`) & CNN `viewportShield` / regex bugs (`Layer 0` follow-up):**
   - `patches/ofc_net/70_w23_altivec_video_and_cpp_shield.patch` **already** injects AltiVec inside `I422ToRGBARow_C` (`70_:150–241`, keeping the `_C` symbol name!) and `S32_opaque_D32_filter_DX_PPC` (`70_:268–428`), **but** both inner loops do scalar gathers + stack array packing (STLF stalls) + `memcpy` stores (and `subY == 0 || row0 == row1` falls back scalar). Total Skia share on YT Watch parent is **`55.0%`** (plus `7.7%` `I422ToRGBARow_C` + `3.6%` `BoxBlur_C` = **`66.3%`**!). `Blur.cpp:828–850` also requires all 4 integral-image pointers simultaneously 16B-aligned with an STLF stall on `sums[4]`.
   - `63_viewport_first_shield.user.js:767,793` **skips ALL passes while `readyState === "loading"`** (explaining CNN `viewportShield passes: 0`!), and both deleted CNN downscaler regexes (`74_:61,1735`, `?w=`/`&w=`) **do not match CNN's real CDN URL syntax** (`?c=16x9&q=w_1280,c_fill/f_webp` — must match **`q=.*?w_(\d+)`**!).

---

## 2. Side-by-Side Automated Regression Benchmark (`tools/ofc_net_regression_bench.py`)

| Metric | `w26_retake_clean` | `w26_card_b_affinity` | `w27_rc1_6gb_live` | Notes |
| --- | ---: | ---: | ---: | :--- |
| `hw_availcpu` | `4` | `3` | `4` | Adaptive `2.5 GHz` (`/tmp/ofc_lock_125ghz` absent) |
| `all_hygiene_ok` | `True` | `True` | **`True`** | Zero stray/duplicate `ofc-net`/`powerfox` PIDs |
| CNN `load_ms` | `61,263` | `62,624` | **`55,813`** | `-5.5 s`; `domInteractive=9,068 ms`, `DCL=18,246 ms`, `loadEventEnd=null` |
| CNN `content` RSS (MB) | `673.7` | `714.0` | **`543.7`** | **`-130.0 MB`** |
| CNN `shield_blocked` | `20` | `0` | `15` | `viewportShield`: `passes: 0`, `domNodes: 0` (`63_` skips during `loading`) |
| CNN `1.25 GHz` events / `clamped_s` | `1 / 0.0` | `2 / 134.2` | `1 / 0.0` | Peak **`89.19 °C`** |
| CNN `card_b_share_pct` | `51.0` | `66.4` | `48.7` | — |
| Reddit `load_ms` | `41,128` | `40,162` | `40,520` | Thermally poisoned by panic clamp! |
| Reddit `domNodes` | `1,454` | `1,459` | `1,442` | — |
| Reddit `1.25 GHz` / `panic_events` | `1 / 1` | `0 / 0` | `1 / 1` | Peak **`89.36 °C`**, **`98.4 s` clamped** |
| YT Home `load_ms` | `12,374` | `15,846` | **`9,847`** | **`-20.4%`** |
| YT Hover `tested` / `avg_ms` / `max_ms` | `5 / 562.8 / 1,302` | `6 / 322.3 / 1,318` | **`4 / 341.5 / 1,048`** | **`-39.3%` avg latency** |
| YT Home `clamped_s` / `peak_temp_c` | `42.9 / 87.09` | `25.8 / 85.33` | `45.9 / 83.52` | — |
| YT Watch `max_ct_s` | `62.125` | `62.113` | `62.137` | `buffered: [[0, 62.2]]` |
| YT Watch `errorCode` / `popoutBtns` | `ump.spsrejectfailure` / `2` | `ump.spsrejectfailure` / — | `ump.spsrejectfailure` / **`0`** | `74_` deleted `popoutBtns`! |
| YT Watch `too_much_recursion` | `16` | `16` | `16` | Unchanged |
| YT Watch `webgl_warn` | `5` | `5` | **`3`** | — |
| YT Watch `userscript ok / err` | `3 / 0` | `3 / 0` | `3 / 0` | Clean |
| YT Watch `97R` threads (C) | `1` | `1` | `1` | `coreaudio.runningSomewhere: 1 -> 0` |
| YT Watch `clamped_s` / `peak_temp_c` | `113.8 / 62.77` | `70.4 / 88.12` | `65.0 / 84.67` | `card_b_share_pct: 50.6` |

- **Clean Cold-Boot (`:4256` verified closed before each launch):** `-purgecaches`: **`6,931 ms`** vs normal warm #1 **`8,077 ms`** / warm #2 **`5,548 ms`**. Cold startup is `5.5–8.1 s` total; `-purgecaches` adds ~`1.4 s` vs warm #2.
- **Suite A (`w27_rc1_6gb_audio_trace.json`):** `/tmp/ofc_test_sample.mp4` had been cleared on reboot. Target `ffmpeg 6.1.2` lacks `libx264`, so the regenerated `mpeg4 + aac` sample was not demuxed by Gecko (`readyState: 0`, `mozDecodedFrames: 0`). Stage a reusable **`avc1` H.264 + AAC** fixture so Suite A exercises YouTube's real decoder path (`avc1.4D401F / mp4a.40.2`).

---

## 3. Multi-Tool Debugger Forensics (`ofc_fast_mach_hist.py v2`, `gdb-967`, `radare2 5.9.8`)

### A. Live `ofc_fast_mach_hist.py v2` Hot PCs, Wait States & `TASK_EVENTS_INFO`
| Phase / Process | CPU / RSS / `th0` | `TASK_EVENTS_INFO` Delta | Top `srr0` Hotspots | Top `lr` / Blocked Highlights |
| --- | :--- | :--- | :--- | :--- |
| **CNN `ofc-net` parent** (`PID 24545`, `XUL` `0x095a4000`, `FD=285`) | `164.5%` / `187.7 MB` / `th0 90.6% WAIT_MACH_MSG` (`CPU A0=89.11 °C`) | `pageins=0`, `faults=71`, `syscalls_mach=7,195`, `syscalls_unix=9,473`, `csw=4,225` | **`59.5%` `_fiat_secp384r1_mul`**, **`12.2%` `_fiat_secp384r1_square`**, **`5.4%` `_fiat_secp384r1_add`**, **`2.3%` `_fiat_secp384r1_divstep`**, **`0.9%` `_fiat_secp384r1_sub`** (`80.3%`; `82.6%` w/ helpers) | LR: `_point_double` (`8.1%`), `_point_add_proj` (`4.0%`), `0x0`/`0x1`/`0xffffffff` spills (from `31_` inline-growth); `93.3%` blocked in `WAIT_CV_LOCK` |
| **CNN `plugin-container`** (`PID 24563`, `XUL` `0x002b5000`, `FD=230`) | `99.4%` / `144.5 MB` / **`th0 99.4% ON_CPU`** | `pageins=0`, **`faults=21,758`**, `cow=2,076`, `syscalls_unix=2,945`, `csw=3,855` | `9.3%` `nsCSSRuleUtils::SelectorMatches`, `4.0%` `RuleHash::EnumerateAllRules`, `2.9%` `GetAttr`, `2.9%` `TokenStream::getTokenInternal`, `2.4%` `SelectorMatchesTree`, `2.1%` `DoGetClasses` | LR: `SelectorMatches` (`15.7%`), `RuleHash` (`4.0%`), `TokenStream` (`3.4%`), `Fold` (`2.0%`), `MOZ_Z_deflate_fast` (`2.0%`) |
| **YT `ofc-net` parent** (`PID 24545`, `FD=285`, `tcp=13`) | `1.0%` (at snap) / `200.8 MB` / `th0 96.8% WAIT_MACH_MSG` | `pageins=0`, `faults=596`, `syscalls_mach=4,573`, `syscalls_unix=9,328`, `csw=5,366` | **`55.0%` Skia** (`19.6%` `S32_opaque_D32_filter_DX_PPC`, `15.3%` `SA8_alpha_D32_nofilter_DX`, `11.0%` `SkA8_Shader_Blitter::blitH`, `3.3%` `A8_RowProc_Opaque`, `2.9%` `ClampX_ClampY`, `1.9%` `decal`, `1.0%` `nofilter_trans`) + **`7.7%` `_I422ToRGBARow_C`** (`70_` AltiVec wrapper w/ scalar gather!) | LR: `BitmapProcShaderContext::shadeSpan` (`18.3%`), `SkA8_Shader_Blitter::blitH` (`10.6%`), `_I420ToRGBAMatrix` (`7.3%`), `_kq_dispatch` (`4.6%`), **`GeForceFXGLDriverPPC+0x2cc28` (`4.6%`)** |
| **YT `plugin-container`** (`PID 24563`, `FD=234`, `reg=221`) | `119.4%` / `425.9 MB` / **`th0 98.7% ON_CPU`** | `pageins=0`, `faults=12,991`, **`syscalls_unix=41,205`**, **`csw=26,943`** (10s!) | `6.9%` `_av_parser_iterate`*, **`3.6%` `AlphaBoxBlur::BoxBlur_C`**, `3.2%` `_avcodec_default_get_buffer2`*, `2.0%` `nsTHashtable::s_HashKey`, `2.0%` `ReleaseData` | LR: `_avcodec_default_get_buffer2`* (`10.0%`), **`EnterBaseline` (`7.9%`)**, `nsAString::Assign` (`3.7%`), `BoxBlur_C` (`2.3%`), `_pthread_mutex_lock` (`1.9%`), `PLDHashTable::Search` (`1.9%`) |

*\*Stripped-symbol alias inside `libavcodec.60.dylib`'s `104 KB` static-function gap (`0x001c9290..0x001e3190`) — actual work is internal `ff_h264_*` / `frame_worker_thread` software decode.*

### B. `gdb-967`, `radare2 5.9.8` & Harness Caveats
- **`gdb-967` attached & detached cleanly (`rc=0`)** across all 5 targets (`ofc-net`, `plugin-container`, `coreaudiod`). Caught `0x041c741c` on YT `plugin-container` — verified in WSL2 (`0x041c741c - 0x002b5000 = 0x03f1241c`) -> **`__ZN2js3jit11MBasicBlock11BackupPoint4initERNS0_13TempAllocatorE + 0x3c`** (100% exact match; confirms PPC32 Baseline/Ion JIT active alongside `EnterBaseline` `7.9%` LR).
- **Practical `gdb-967` lesson:** Passing `info sharedlibrary XUL` halted batch continuation right after `attach`; use `set auto-solib-add 0` and `set pagination off` (no argument on `info sharedlibrary`) for full multi-thread `bt` dumps.
- **Practical `radare2 5.9.8` lesson:** `rabin2 -L` lists *plugins* (not linked libraries); use **`rabin2 -l`** to list Mach-O linked dylibs.
- **Harness & telemetry caveats (`Layer 0` follow-up):**
  - `tools/ofc_net_regression_bench.py` requires the newer `v2` [`tools/ofc_fast_mach_hist.py`](../debug-suite/target/ofc_fast_mach_hist.py) (`28,781 B`), not `live_session/ofc_fast_mach_hist.py` (`21,999 B`). Also stop discarding `stderr` (`:494`), prefer fresh eval over stale `cnn_state`/`red_state` (`:793–797`, `:829–833`), fix `thermal_log_slice` boundary loss (`:340–366`), and fix `print_compare` asymmetric hover row (`:1047`).
  - `ofc_fast_mach_hist.py:165–170` scans up to 12 old `/tmp/ofc_net*.log` files (creating cross-run marker bleed) and hits `~19–20 Hz` effective sampling on parent under 64-thread suspend.
  - Note `procs_idle` in `w27_rc1_debugger_deep_capture.json` recorded **`59.7%` parent + `78.5%` content (`138.2%`)** CPU right after warm launch — check during the next live capture!

---

## 4. Consolidated `Layer 0` (`648f40f0`) `OFC-Net` Cleanup Inventory & Open RC1 Bugs

| Category | File / Target | Issue (Verified) | Required Fix |
| :--- | :--- | :--- | :--- |
| **Bidirectional drift** | `dom/media/AudioStream.cpp` | **WSL2 is ahead of Windows** (`a4ae5995` vs `66b15ece`, 52 lines): RIFF/data chunk rewrite on close + NaN/`[-1,1]` clamp | Pull **WSL2 -> Windows** BEFORE syncing; never overwrite WSL2! |
| **Bidirectional drift** | `netwerk/protocol/http/nsHttpChannel.cpp` | Win ahead (`OfcRewriteCnnImg`, 76 lines); forces `https://` even on `http://` (multiplying P-384!); `RedirectTo` immediately calls `BeginConnectContinue()` (bypasses `CallOnModifyRequestObservers`); permanent observer | Preserve original scheme, fix redirect flow, match `q=.*?w_(\d+)`, unregister observer on shutdown, sync to WSL2 |
| **Patch `73_` bug** | `AppleATDecoder.cpp`, `AppleDecoderModule.cpp`, `AppleVDADecoder.cpp` | Uncompiled in live `XUL` (`CANoAudioComponentPlugIns: 0`); `73_` drops **`kLinearPCMFormatFlagIsPacked`** & hunk context mismatches WSL2 | Rebase `73_` onto WSL2 preserving `kLinearPCMFormatFlagIsPacked \| kLinearPCMFormatFlagIsBigEndian` |
| **Security / CSP** | `internaluserscripts.js` & `tools/ofc_vidplay/ofc_yt_bridge.py` | `internaluserscripts.js` injects `http://127.0.0.1:4255` into **every** site's CSP; `ofc_yt_bridge.py` sends `Access-Control-Allow-Origin: *`, allows `file://` in `/stream`, drops `max_height` on `/stream` (`:1041`) & 403 retry (`:622`), suffix `Range: bytes=-N` bug (`:997`), ignores `_STREAM_CACHE` on `/play`, global `_ACTIVE_TMP_FILES` race, no `ffmpeg` fallback | Restrict CSP/CORS + block `file://` + add per-session token; pass `max_height`; fix suffix Range; isolate temp files; wire `ffmpeg` fallback |
| **Packaging** | `dist/OFC-Net.app/Contents/MacOS/ofc-vidplay` | Links `@executable_path/libav{format.60,codec.60,util.58}.dylib`, **missing** from `dist/OFC-Net.app/Contents/MacOS/` | Bundle all 3 dylibs from `/root/ofc_ppc_ffmpeg_out/lib/` next to `ofc-vidplay` |
| **Player bugs** | `tools/ofc_vidplay/ofc_vidplay.m` | `:877` div-by-zero if `vid_w<=0`; `:470` missing NaN clamp; `:525` silent unsupported sample format; `:416` `pthread_mutex_lock` in RT `aq_callback`; `:550` `fb_mu` held across `CGContextDrawImage`; `:800` unchecked `--max-width`; `:944` false `OPEN OK` | Fix all 7; use lock-free SPSC ring in `aq_callback`; blit outside `fb_mu` |
| **Prefs & leaks** | `basilisk-branding.js:38`, `51_`, `dist/`, `XUL` | `app.update.enabled=true` overrides `basilisk.js:false` (`Z->A` load order); `51_:228` leftover `Firefox` in `connectionFailure`; `4` `.purgecaches` in `dist/`; `67` `/root/` pref leaks (`686` across `95` files); `44` stale `.o` files; `BuildID` drift (`20261223065221` vs `20261223135609`) | Flip `app.update.enabled=false`, scrub `connectionFailure` & `/root/` directives, strip all 4 `.purgecaches`, check in `00-ofc-hardware-tier.js` (`6 GB` tier), verify no dual-`libstdc++` via `rabin2 -l` |
| **Target / OS bugs** | `tools/ofc_safe_reboot.py`, `<THIRD_PARTY_GAME>`, `/etc/launchd.conf`, `CURL_CA_BUNDLE`, `ofc_net_regression_bench.py` | `pmset -a reduce 1` unsupported on `10.8.5`; `<THIRD_PARTY_GAME>` bundled `libgcc_s.1.1.dylib` has `/root/` `LC_ID_DYLIB` (`168` `/root/` strings); `/etc/launchd.conf:3` `X64_PCACHE_SYNC=1`; avoid global `CURL_CA_BUNDLE`; `ofc_net_regression_bench.py` harness gaps & missing `avc1` sample | Touch `/tmp/ofc_lock_125ghz` in `ofc_safe_reboot.py`; `install_name_tool -id @executable_path/libgcc_s.1.1.dylib`; raise `RLIMIT_NOFILE >= 1024`; scope `CURL_CA_BUNDLE` to CLI wrapper; add `avc1` Suite A sample |

---

## 5. Whole-Team Cross-Analysis Consensus (`5/5` Reviews Complete) & Ranked Smash Plan

All **5/5 team reviews** (**`648f40f0` `Layer 0`**, **`f2dfba30` Blind Reviewer A**, **`b68b9b41` Blind Reviewer B**, **`79feac85` PPC970/SIMD Architect**, **`7cbf21af` Peer Toolchain/ABI**) converged on the same priority order:

| Priority | Action | Target Impact | Consensus |
| :---: | :--- | :--- | :---: |
| **P0** | **Kill `80.3–82.6%` CNN parent `secp384r1` hotspot**: reorder `sEnabledSignatureSchemes[]` (`nsNSSIOLayer.cpp:2284–2296`) to prefer `ecdsa_secp256r1`/`rsa_pss`/`rsa_pkcs1`, remove `31_`'s `inline-unit-growth=10000`, and switch 32-bit PPC to `ecp_384.c` (`ECL_THIRTY_TWO_BIT`) *(do NOT flip global `-mcpu=970`!)* | Eliminates **`80.3–82.6%` CNN parent CPU burn**, fixes ECDSA-P384 certs & P-384 ECDHE, stops **`89.36 °C` thermal panics & `46–98 s` `1.25 GHz` clamps** | **5/5** |
| **P1** | **Bidirectional reconcile & compile `OFC-Net v2.27.0` (`XUL`)**: pull WSL2 `AudioStream.cpp`, rebase `73_` (keep **`IsBigEndian \| IsPacked`**, flip `CANoAudioComponentPlugIns=1`), fix `nsHttpChannel.cpp` scheme/redirect (`q=.*?w_(\d+)` CNN regex!), check in `00-ofc-hardware-tier.js`, scrub `app.update.enabled=false` + `51_` `Firefox` + `67` `/root/` pref leaks, strip 4 `.purgecaches`, bundle `libav*` beside `ofc-vidplay` + `libffi.8.dylib` | Closes live `XUL` drift, restores audio ABI correctness, enables `VDA.framework` HW/FFmpeg decode path, removes update/leak traps | **5/5** |
| **P2** | **Close RC1 security & OS stability bugs**: lock down `ofc_yt_bridge.py` (`ACAO:*`, `file://`, session token, `max_height`, suffix Range, `_ACTIVE_TMP_FILES`, `ffmpeg` fallback) + narrow `internaluserscripts.js` CSP; fix `ofc_vidplay.m` RT mutex/`fb_mu`/div-by-zero/NaN; raise `RLIMIT_NOFILE >= 1024` (`FD=285/234`); patch `ofc_safe_reboot.py` (`touch /tmp/ofc_lock_125ghz`); fix `<THIRD_PARTY_GAME>` `libgcc_s` `LC_ID_DYLIB`; scrub `/etc/launchd.conf:3`; inspect `procs_idle` `138%` CPU | Eliminates local-origin exfiltration, RT audio dropouts, silent `EMFILE` cliff, reboot cool-down timeout, and community-Mac `<THIRD_PARTY_GAME>` crash | **5/5** |
| **P3** | **Fix YT `62.2 s` fallback (`74_:1615,1668–1721` deleted `popoutBtns`!) + CNN `viewportShield` (`63_:767,793` skipped during `loading`) + A/B `FF_THREAD_FRAME` (`1` vs `2`)** | Restores YT fallback UI / bridge remux when `!streamable_full`, activates `viewportShield` during CNN load with `q=.*?w_(\d+)` regex, and tests cutting `41.2k` syscalls / `26.9k` csw per 10 s | **5/5** |
| **P4** | **Rewrite existing W23 AltiVec kernels (`70_`) + unaligned `Blur.cpp` VMX + re-benchmark unthrottled at `2.50 GHz`**: replace scalar-gather/stack-pack loops in `I422ToRGBARow_C` (`70_:181–232`) and `S32_opaque_D32_filter_DX_PPC` (`70_:329–380`, incl. `subY == 0`) with `lvsl`/`lvx`/`vperm`; fix `Blur.cpp:828–850` alignment gate & `sums[4]` STLF stall; investigate `SA8_alpha_D32_nofilter_DX` + `SkA8_Shader_Blitter::blitH` (`26.3%`); stage `avc1` Suite A fixture | Targets **`66.3%` of YT paint/YUV/blur CPU** (`55.0%` Skia + `7.7%` `I422` + `3.6%` `BoxBlur`) with valid unthrottled baselines | **5/5** |
