# OS X 10.8.5 Live App Forensics (`Messages`, `Calendar`, `iCloud`) & `OFC-Net v2.28.0` vs. Stock `PowerFox 26.4.1` Benchmark Dossier

**Date:** `2026-12-26`  
**Target:** `PowerMac11,2` (G5 Quad, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC2-RC1`)  
**Predecessor Dossier:** [200_OSX_10_8_5_PPC_Platform_Remediation_PrefPanes_Launchd_and_Accounts_Dossier.md](200_OSX_10_8_5_PPC_Platform_Remediation_PrefPanes_Launchd_and_Accounts_Dossier.md)  
**Quick Start & Index:** [OFC_QUICKSTART_GUIDE.md](../OFC_QUICKSTART_GUIDE.md) | [000_MASTER_DOSSIER_INDEX.md](000_MASTER_DOSSIER_INDEX.md)  
**Key Artifacts:**
- Live app forensics: `messages_icloud_live_forensics.json`
- Standard benchmark runner: [ofc_browser_standard_bench.py](../ofc-net/ofc_browser_standard_bench.py)
- Standard benchmark JSONs: `std_bench_stock_powerfox_26_4_1.json`, `std_bench_ofc_net_v2_27_1_before.json`, `std_bench_ofc_net_v2_28_0_after.json`
- Real-world CNN & YouTube E2E JSONs: `e2e_v228_vs_powerfox.json`, `e2e_v228_api_cnn_yt95.json`
- Patches: [54_internaluserscripts.js](../ofc-net/patches/54_internaluserscripts.js), [youtube-video-first.user.js](../ofc-net/patches/youtube-video-first.user.js), [63_viewport_first_shield.user.js](../ofc-net/patches/63_viewport_first_shield.user.js), [75_w28_ppc970_ionjit_mfocrf_fsqrt.patch](../ofc-net/patches/75_w28_ppc970_ionjit_mfocrf_fsqrt.patch)

---

## 1. Honest Technical Post-Mortems — `Messages.app`, `Calendar.app`, and `System Preferences -> iCloud`

All personal Apple IDs and email addresses are redacted (`<APPLE_ID_REDACTED>`). Zero hardware-attestation or FairPlay spoofing was performed.

### 1.1 `Messages.app` (`7.0.1`) — Indexing Hang & Silent Relaunch
1. **Why `"Updating Messages..."` hung at 0%:** ML-PPC omitted LaunchDaemon/LaunchAgent plists on `/` for `root64`'s `imagent` (`IMCore.framework/imagent.app`) and `apsd` (`ApplePushService.framework/apsd`). Launching `Messages.app` logged:
   ```text
   Messages[57948]: [Warning] Bad response from daemon for setup info
   ```
2. **Why force-quitting prevented relaunching visibly:** Force-quitting mid-modal left `/Users/user/Library/Saved Application State/com.apple.iChat.savedState` instructing AppKit to restore zero visible windows on subsequent launches (`window_count = 0`).
3. **What we repaired:**
   - Moved stale `com.apple.iChat.savedState` to `/tmp/ofc_ichat_savedstate_bak`.
   - Installed & loaded `/Library/LaunchDaemons/com.ofc.applepushserviced.plist` (`apsd` via `reroute64`, `rc=0`) and `/Library/LaunchAgents/com.ofc.imagent.plist` (`imagent` via `reroute64`, `load_rc=0`, `PID 65394`).
   - Copied native PPC `ATSHI.dylib` from `/Volumes/G5Quad` and symlinked `genatsdb`, `fontmover`, and `FontRegistryUIAgent.app` to `root64` (eliminating `fontd` crash-loops).
4. **Honest remaining limit (live `system.log` after starting `imagent`):**
   ```text
   imagent[65394]: [Warning] Setting up a new messages database.
   apsd[65406]: sandbox_init(apsd): apsd: profile not found
   apsd[65406]: Failed entitlement check 'com.apple.private.aps-connection-initiate' for reroute64[65394]
   imagent[65394]: [Warning] Remote loader crashed for request: <NSMutableURLRequest http://init.ess.apple.com/WebObjects/VCInit.woa/wa/getBag?ix=1>
   imagent[65394]: [Warning] Bag loading failed! Error (__kIMRemoteURLConnectionErrorDomain:-1)
   ```
   Because `imagent` runs inside `reroute64`, the Mach audit token presented to `apsd` belongs to `reroute64` rather than an Apple-signed/entitled `imagent` binary, and `IMRemoteURLConnectionAgent` fails loading Apple's `VCInit` bag. Local `Messages` UI / XMPP/AIM plumbing can initialize once database setup completes, but Apple iMessage registration requires valid entitled APS push connections and server attestation.

### 1.2 `Calendar.app`
- Opened cleanly (`CalendarAgent` running). No calendar sync ran simply because **zero CalDAV accounts are configured** yet.
- **Supported working path:** Add an iCloud `CalDAV` account (`caldav.icloud.com`) or `Mail 6.6` `IMAPS` (`imap.mail.me.com`) using an official Apple **App-Specific Password** (generated at `appleid.apple.com`).

### 1.3 `System Preferences -> iCloud`
- `com.apple.iCloudHelper` executes cleanly past `_KxmB0CKvgWt` (no `SIGTRAP` after `ofc_ppc_sysfix.dylib`).
- Live trace sent `POST https://setup.icloud.com/setup/login_or_create_account` with:
  ```text
  X-Mme-Client-Info: <PowerMac11,2> <Mac OS X;10.8.5;12F45-OFC1> <com.apple.AOSKit/152.4 (com.apple.systempreferences/12.0)>
  ```
- Apple returned **`HttpStatusCode=401`**, **`AOSErrorDomain Code=5002`**, `DialogType=Unknown`, `responseBody=(null)`.
- **Why:** Modern iCloud interactive sign-in requires modern 2FA session handling / device attestation (`AppleSMC` / FairPlay) that OS X `10.8.5` on `PowerMac11,2` does not natively possess. Spoofing or synthesizing attestation tokens is intentionally out of scope. Use App-Specific Passwords for `Mail 6.6` / `Calendar` / `Contacts`.

---

## 2. Why `OFC-Net v2.27.1` Was `2.36×`–`29.6×` Slower Than Stock `PowerFox 26.4.1`

Every root cause below was verified directly on `192.168.10.200` and in WSL2 `/root/ofc_net_build_src`:

1. **Compiler Macro Bug (`_PPC970_` Undefined in FSF GCC 12.4.0):**
   - Apple's legacy GCC defined `_PPC970_=1` on G5; FSF `powerpc-apple-darwin10-g++ 12.4.0` with `-mcpu=7450 -mtune=970 -maltivec` does **not**.
   - As a result, `IonJIT`/`BaselineJIT` compiled for G3/G4:
     - `MacroAssembler-ppc.h`: `#define MFCR0(x) mfcr(x)` (microcoded, ~35-cycle pipeline-serializing full-CR read) instead of `mfocrf(x,cr0)`.
     - `CodeGenerator-ppc.cpp:454`: `FPRSqrt` emitted `#warning using software square root` (6× serializing `mtfsb0` + Newton-Raphson) instead of single-instruction hardware `fsqrt`.
     - `MacroAssembler-ppc.h/.cpp`: omitted G5 dispatch-group NOPs separating `stw -> lfd`, causing Load-Hit-Store pipeline flushes.
     - `Assembler-ppc.cpp`: skipped PowerISA 2.01 `at`-bit branch hints.
   - **Fix (`75_w28_ppc970_ionjit_mfocrf_fsqrt.patch`):** Auto-defined `_PPC970_` in `Assembler-ppc.h` (`OFC_PPC970_JIT`), rebuilt **all `65/65` `js/src/*.o` TUs with `-maltivec -mtune=970`**, compiled `Unified_cpp_js_src{10,23,24}.o` with `-mpowerpc-gpopt -mpowerpc-gfxopt -D_PPC970_=1 -DOFC_PPC970_JIT=1` (verified compiler printed `#warning using native POWER4/970 square root`), relinked `XUL` (`MH_MAGIC PPC ppc970`, `106,041,740 B`), and rewrote `libffi.8.dylib` + `libatomic.1.dylib` install names to `@executable_path/`.
2. **`uBlock0` Auto-Disabled:** `extensions.autoDisableScopes=15` + `extensions.e10sBlocksEnabling=true` disabled `uBlock0@raymondhill.net` v1.16.6.1 in `extensions.json`. Fixed in `ofc_memgovernor.py` + `extensions.json` (`active: true, userDisabled: false`).
3. **`e10s` Multi-Process Overhead & Broken XHR Relay:** `e10s` added `+11.9 s` DCL overhead (`1,126 ms -> 13,016 ms`) and triggered a content-process XHR `status=0` race. Switched Tier 2 back to single-process (`browser.tabs.remote.autostart=false`, `dom.ipc.processCount=1`) and routed e10s `OFCVidPlay:Open` directly via `Services.cpmm`.
4. **`ofc_memgovernor.py` Running Under `reroute` x86 Emulation:** `/usr/bin/python` dropped `-ppc` and spun under `reroute` (`>8 min` hang). Updated `LAUNCHD_PLIST_TEMPLATE` & `com.ofc.memgovernor.plist` to invoke `/usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python` (**`1.2 s`** runtime!).
5. **Card Affinity Daemon Disabled (`com.ofc.cardaffinity.plist`):** Re-enabled (`PID 57914`), actively offloading `OFC-Net` from hot Card A (`75.8°C -> 71.0°C`) onto cool Card B (`41.2°C -> 51.3°C`).

---

## 3. Standardized 11-Test Browser Benchmark — Apples-to-Apples Results

Run identically via `tools/ofc_browser_standard_bench.py` (`127.0.0.1:4280`, local HTTP beacon, zero browser-specific APIs). Lower `ms` is better:

| Test | Stock `PowerFox 26.4.1` | `OFC-Net v2.27.1` (Before) | **`OFC-Net v2.28.0` (After)** | Gain vs `v2.27.1` | vs `PowerFox` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `nav_timing_dcl_ms` | `1,126 ms` | `13,016 ms` | **`1,362 ms`** | **`9.56×` faster** | `1.21×` |
| `navier_stokes_f64` | `16 ms` | `474 ms` | **`32 ms`** | **`14.81×` faster** | `2.00×` |
| `raytrace_3d` | `8 ms` | `42 ms` | **`14 ms`** | **`3.00×` faster** | `1.75×` |
| `richards_oop_dispatch` | `14 ms` | `18 ms` | **`14 ms`** | **`1.29×` faster** | **`1.00×` tie** |
| `canvas_2d_sprites` | `400 ms` | `552 ms` | **`226 ms`** | **`2.44×` faster** | **`1.77×` faster** |
| `todomvc_1000_ops` | `688 ms` | `434 ms` | **`414 ms`** | **`1.05×` faster** | **`1.66×` faster** |
| `layout_reflow_sync` | `256 ms` | `274 ms` | **`234 ms`** | **`1.17×` faster** | **`1.09×` faster** |
| `raf_frame_pacing` (`p95`) | `72 ms` | `24 ms` | **`24 ms`** | `1.00×` | **`3.00×` better** |
| `css_vars_restyle` | `588 ms` | `652 ms` | **`592 ms`** | **`1.10×` faster** | **`1.01×` tie** |
| `json_5mb_parse_str` | `208 ms` | `526 ms` | **`364 ms`** | **`1.45×` faster** | `1.75×` |
| `crypto_sha256_mix` | `194 ms` | `448 ms` | **`378 ms`** | **`1.19×` faster** | `1.95×` |
| `regexp_dna_match` | `20 ms` | `88 ms` | **`70 ms`** | **`1.26×` faster** | `3.50×` |
| **Geomean (11 tests)** | **`95.01 ms`** | **`224.00 ms`** | **`122.85 ms`** | **`1.82×` faster** | **`1.29×`** |

**Thermal telemetry during benchmark (`OFC-Net v2.28.0`):** `A0: 75.78°C -> 71.00°C`, `A1: 68.69°C -> 65.63°C`, `B0: 41.23°C -> 51.28°C`, `B1: 40.78°C -> 51.30°C` (active Card B offload verified).

---

## 4. Real-World Live E2E (`CNN` + `YouTube >95s`) & Honest Open Gap

Captured via `OFC-Net`'s `:4256` HTTP automation API (`/navigate`, `/tab_cmd video_state`, `/console`) + Aqua-session `screencapture` (`captures/benchmarks/{cnn_ofc_v228.jpg, yt_ofc_v228_t25.jpg, yt_ofc_v228_t95.jpg}`):

- **Top bar (`OFC-Companion`):** Clean, un-truncated `OFC 64C | MC` / `OFC 68C | MC`.
- **CNN (`https://www.cnn.com/`, `t=30s`):** Clean layout with `uBlock0` + `viewport-first-shield` active (`RSS = 357.7 MB`, `CPU A0 = 75.4°C -> 66.5°C`), zero ad storms.
- **YouTube (`https://www.youtube.com/watch?v=aqz-KE-bpKQ`):**
  - Player sizing bug **FIXED**: `<video>` fills the player container cleanly (`830×467` at `t=29.4s`, `873×491` at `t=95.7s`, `x=16, y=68`, `mozHasAudio: true`, `muted: false`).
  - **Two exact root causes found for the `~62s` stall:**
    1. User profile `webappsstore.sqlite` contained a stale override `ofc_yt_video_first = "0"` (visible as **`Video-First: OFF`** in the bottom-right corner of `yt_ofc_v228_t25.jpg` and `yt_ofc_v228_t95.jpg`), disabling `:4255` handoff and letting YouTube load `4,898` DOM nodes and freeze right at MSE `buffered.end = 62.20s` (`currentTime: 62.195`). **Cleared `ofc_yt_video_first` from `webappsstore.sqlite`** so `Video-First` defaults `ON`.
    2. Direct probe of `http://127.0.0.1:4255/prepare?v=aqz-KE-bpKQ&max_width=854` returned:
       ```json
       {"ok": true, "has_audio_split": true, "local_mux_ready": false, "resolver": "innertube_ios",
        "error": "ERROR: unable to download video data: HTTP Error 403: Forbidden; HTTP Error 403: Forbidden",
        "ready": false, "streamable_full": false}
       ```
       **Next action (`v2.28.1`):** Update `ofc_yt_bridge.py` / `yt-dlp` client fallback strategy (beyond `innertube_ios` `HTTP 403`) so `:4255` completes local muxing cleanly past `62s`.

---

## 5. Rollback & Verification
- Previous `XUL` backed up at `/var/backups/ofc_net_v228_bak/XUL.v2271` on `192.168.10.200` and `/root/ofc_net_build_src/obj-ofc-net-ppc-cross/toolkit/library/XUL.pre_v228_bak` in WSL2.
- `tools/ofc_memgovernor.py --selftest` -> `PASS`; `tools/test_ofc_memgovernor.py` -> `6/6 PASS`.
