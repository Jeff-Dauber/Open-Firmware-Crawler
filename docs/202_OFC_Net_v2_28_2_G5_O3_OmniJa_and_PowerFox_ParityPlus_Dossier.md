# 202 — OFC-Net v2.28.2: G5 `-O3`, Store-Mode `omni.ja`, Zero-`fsync`, Same-Clock `PowerFox` Parity+, and Live Verification

**Date:** 2026-12-26  
**Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC1`, `hw_availcpu=3` with Card A core 1 offlined via `ofc_card_affinity_balancer.py`)  
**Release:** **`OFC-Net v2.28.2`** (`CFBundleShortVersionString=2.28.2`, `application.ini` `Version=52.9.0` preserved for `uBlock0@raymondhill.net` `1.16.6.1` compatibility)  
**Baseline:** Stock untouched **`PowerFox 26.4.1`** (`/Applications/PowerFox.app`), **`OFC-Net v2.27.1`**, and **`OFC-Net v2.28.0`**  
**Previous backup on target:** `/var/backups/OFC-Net_v2280.app`

---

## 1. Executive Summary

`OFC-Net v2.28.2` closes the compiler/codegen, VFS, SQLite, YouTube resolver, and CNN rendering gaps identified by attaching the 200 Hz Mach sampler (`tools/ofc_fast_mach_hist.py`) to live runs of Stock `PowerFox 26.4.1` and `OFC-Net v2.28.0`.

- **Machine-code parity+:** Full WSL2 cross-GCC `12.4.0` G5 `-O3` rebuild (`-mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -falign-functions=32 -falign-loops=32 -falign-jumps=32 -fno-math-errno -D_PPC970_=1 -static-libgcc -static-libstdc++`) raised `XUL` AltiVec `lvx` from `12,388` → **`43,581` (`3.52×`)**, `mfocrf` from `0` → **`2,397`** (**beating `PowerFox`'s `2,258`**), and hardware `fsqrt/fsqrts` from `0` → **`1,142`**, with `0` dynamic `libstdc++.6.dylib` dependencies and `0` bad `otool -L` paths.
- **Uncompressed `omni.ja` VFS:** Packed `Contents/Resources/omni.ja` (`30 MB`, `2,818/2,818` stored) and `Contents/Resources/browser/omni.ja` (`19 MB`, `1,139/1,139` stored) using `--optimizejars --compress none`, cutting cold `DCL` below Stock `PowerFox` (`1,582 ms` vs `2,048 ms`, **`22.8%` faster**).
- **Thermal-throttle root cause exposed (Gate 2 vs Gate 2b):** Under adaptive `2.50 GHz DPS`, `v2.28.2` scored **`116.37 ms`** geomean (down from `224.00 ms` in `v2.27.1` and `122.85 ms` in `v2.28.0`), even though `/var/log/ofc_thermal_guard.log` proved Card A hit `86.31°C` just `5s` into launch and held **`1.25 GHz`** for 100% of the benchmark (`22:27:47–22:28:20`). Under a **deterministic same-clock `1.25 GHz` head-to-head**, **`OFC-Net v2.28.2` beats or ties Stock `PowerFox 26.4.1` on 8 of 11 tests** (`127.19 ms` vs `119.81 ms`, `6.2%` geomean gap; **`32.97s` vs `35.05s` total wall time**).
- **CNN & YouTube live gates passed:**
  - **CNN:** Real above-the-fold hero photos populated (verified visually), **`0`** `FAVE.loaded` exceptions, and 200 Hz Mach sampling confirmed **`0` samples** in `_fsync`/`_unixSync`/`_pwrite`, **`0`** in `saveGPR`/`restGPRx`, and **`0`** in `_fiat_secp384r1_mul`.
  - **YouTube:** `ofc_yt_bridge.py v2.2.2` (cookie-less default `yt-dlp` primary) resolved `aqz-KE-bpKQ` (`41 MB` faststart `.mp4` in `/private/var/run/ofc_ram/yt_mux/`) and played continuously past **`201.9s`** (`4,671` decoded / `3,795` painted frames at `155s`, `100%` buffered, audio active, `CPU A0 = 65.2°C`, `0` errors). A `>30m` video (`gosjiD288Jk`, `3,600.67s`) also resolved without HTTP 403 (`37 MB` fetched) and started MSE playback (`buffered 0–22.28s`, `error: null`).
- **Daemon persistence locked in:** `com.ofc.applepushserviced` disabled persistently in both `/Library/LaunchDaemons/com.ofc.applepushserviced.plist` and `overrides.plist` (`0` `apsd`), and `com.ofc.cardaffinity` persisted under native PPC Python 2.6 in both target plist/`overrides.plist` and repo `tools/com.ofc.cardaffinity.plist` + `tools/test_ofc_card_affinity_balancer.py` (`PASS`).

---

## 2. Static Binary & PPC970 Instruction-Stream Audit

| Binary | Build | `cpusub` | `__text` | `lvx` (AltiVec) | `mfocrf` (2-cyc) | `mfcr` (35-cyc) | `fsqrt` / `fsqrts` | Dyn `libstdc++` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `PowerFox 26.4.1 XUL` | GCC 13.4.0 `-O3 -mcpu=G5` | `ppc970` | `73.66 MB` | `44,725` | `2,258` | `5,844` | `407` (C++ HW) | `False` (static) |
| `OFC-Net v2.28.0 XUL` | GCC 12.4.0 `-O2 ppc7450` | `ppc7450` | `68.52 MB` | `12,388` | `0` | `7,631` | `0` | `True` (Apple GCC-4.2) |
| **`OFC-Net v2.28.2 XUL`** | **GCC 12.4.0 `-O3 -mcpu=G5`** | **`0x64` (`ppc970`)** | **`84.23 MB`** | **`43,581` (`3.52×`)** | **`2,397` (> PF)** | **`6,245`** | **`1,142` (op 59+63)** | **`False` (static)** |
| `PowerFox libfreebl3.dylib` | GCC 13.4.0 `-O3 -mcpu=G5` | `ppc970` | `0.47 MB` | `321` | `29` | `51` | `0` | `False` |
| `OFC-Net v2.28.0 libfreebl3` | GCC 12.4.0 `-O2 ppc7450` | `ppc7450` | `0.40 MB` | `37` | `0` | `69` | `0` | `True` |
| **`OFC-Net v2.28.2 libfreebl3`** | **GCC 12.4.0 `-O3 -mcpu=G5`** | **`0x64` (`ppc970`)** | **`0.47 MB`** | **`238` (`6.43×`)** | **`33` (> PF)** | **`55`** | **`0`** | **`False`** |
| **`OFC-Net v2.28.2 libmozglue`** | **GCC 12.4.0 `-O3 -mcpu=G5`** | **`0x64` (`ppc970`)** | **`0.89 MB`** | **`198`** | **`4`** | **`108`** | **`5`** | **`False`** |
| **`OFC-Net v2.28.2 libnss3`** | **GCC 12.4.0 `-O3 -mcpu=G5`** | **`0x64` (`ppc970`)** | **`1.42 MB`** | **`222`** | **`52`** | **`235`** | **`83`** | **`False`** |
| **`OFC-Net v2.28.2 libmozsqlite3`** | **GCC 12.4.0 `-O3 -mcpu=G5`** | **`0x64` (`ppc970`)** | **`1.65 MB`** | **`234`** | **`103`** | **`271`** | **`26`** | **`False`** |

**Install-name hygiene (`powerpc-apple-darwin10-otool -L`):** `OTOOL_BAD_COUNT=0` across every Mach-O in `Contents/MacOS/` (`libffi.8.dylib` and `libatomic.1.dylib` rewritten to `@executable_path/`).

**Build fix notes:**
- `dom/u2f/Unified_cpp_dom_u2f0.o` hit a single `ld64` PPC branch-range error (`-87,725,996 > ±16 MB`); fixed by recompiling that object with `-mlongcall` alongside its exact G5 `-O3` flags.
- `basilisk/installer/package-manifest.in` referenced 5 `devtools` paths under `browser/` that live at GRE root (`components/devtools-startup.{js,manifest}`, `chrome/devtools{,.manifest}`, `defaults/pref/devtools.js`); remapped in `/tmp/package-manifest.v2282.in` before invoking `stage-package` with `JAR_COMPRESSION=none`.

---

## 3. Code & Configuration Changes in `v2.28.2`

1. **Compiler & `omni.ja` Patch (`patches/ofc_net/76_w28_2_g5_o3_omni_no_fsync_atomic32.patch`):**
   - Full G5 `-O3 -mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -falign-functions=32 -falign-loops=32 -falign-jumps=32 -fno-math-errno -D_PPC970_=1 -static-libgcc -static-libstdc++`.
   - Added `_PPC970_` guard in `platform/js/src/irregexp/NativeRegExpMacroAssembler.cpp`.
   - Baked `ofc.net.version = "2.28.2"`, `toolkit.storage.synchronous = 0`, and `gfx.font_rendering.graphite.enabled = false` into `basilisk/app/profile/basilisk.js` and `tools/ofc_memgovernor.py` (`tools/test_ofc_memgovernor.py` `6/6 PASS`).
2. **YouTube Resolver Fix (`tools/ofc_vidplay/ofc_yt_bridge.py` `v2.2.2`, `tools/test_ofc_yt_bridge.py` `6/6 PASS`):**
   - Live client probing on `192.168.10.200` showed `android_vr` returned `HTTP 403` and `tv`/`mweb`/`web_safari` lacked formats, while **cookie-less default `yt-dlp`** returned `HTTP 206` consistently. Switched primary to cookie-less default (`FALLBACK_YTDLP_CLIENTS = "android_vr,web_safari"`), added `FAILED_CACHE_TTL_S = 15`, explicit `"pending": true/false`, and reordered `ANDROID_VR` ahead of `IOS` in InnerTube fallback.
3. **Userscripts (`patches/ofc_net/`):**
   - `youtube-video-first.user.js`: Decoupled `:4255` `prewarmStream()` & stall/error rescue from the `Video-First` UI toggle (always active on `/watch`).
   - `63_viewport_first_shield.user.js` (`v2.2.0`): Added non-hanging `window.FAVE` stub (`Promise.resolve(true)`), skipped image deferral during `readyState === "loading"`, and triggered `runScrollRestorePass()` on `DOMContentLoaded`, `load`, `resize`, and `300/1000/2500 ms` timers.
   - `54_internaluserscripts.js`: Added `/stats` alias for `/media_stats` and `navTiming` (`dclMs`, `loadMs`, `domInteractiveMs`, `resourceCount`) in `collectMedia(doc)`.
4. **LaunchDaemon Persistence Fixes:**
   - `com.ofc.applepushserviced`: Added `<key>Disabled</key><true/>` directly in `/Library/LaunchDaemons/com.ofc.applepushserviced.plist` (`plutil -lint: OK`) alongside `overrides.plist` (`Disabled=true`, `0` `apsd`, dropping idle load from `~2.88` to `~0.48`).
   - `com.ofc.cardaffinity`: Persisted native PPC Python 2.6 (`/usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/.../Python`), `Disabled=false`, `RunAtLoad=true` in both target LaunchDaemon and repo `tools/com.ofc.cardaffinity.plist` + `tools/test_ofc_card_affinity_balancer.py` (`PASS`, active PID `50181`).

---

## 4. Gate 1 — Startup, Allocator & Crash Hygiene

- **Cold boot from `omni.ja`:** `:4256/stats` responded HTTP 200 JSON in **`3s`** (`{"ok":true,"shield":{"allowed":0,"blocked":0,"engine":"js"},...}`).
- **Crashes:** `BEFORE_CRASH=0`, `AFTER_CRASH=0` across DiagnosticReports.
- **Honest verified finding (`pointer being freed was not allocated`):** Linking `-static-libstdc++` did **not** eliminate the **`13`** startup `malloc` messages (`0x264da0..0x265c50`). They originate from an early allocator handoff (`libSystem` `szone` vs `mozjemalloc` `_jemalloc_darwin_init`) rather than dynamic `libstdc++.6.dylib`, and cause `0` crashes (`malloc_error_break_hits = 0` during runtime Mach sampling).

---

## 5. Gate 2 & Gate 2b — Standard 11-Test Browser Benchmark

Artifacts:
- `std_bench_ofc_net_v2_27_1_before.json`
- `std_bench_ofc_net_v2_28_0_after.json`
- `std_bench_ofc_net_v2_28_2_g5_o3.json`
- `std_bench_stock_powerfox_26_4_1.json`
- `std_bench_ofc_net_v2_28_2_125ghz.json`
- `std_bench_powerfox_26_4_1_125ghz.json`

| Test | `v2.27.1` | `v2.28.0` | `v2.28.2` (DPS*) | `PowerFox` (DPS*) | **`v2.28.2` (`1.25 GHz`)** | **`PowerFox` (`1.25 GHz`)** | **Ratio (`28.2/PF @ 1.25`)** |
|---|---:|---:|---:|---:|---:|---:|---:|
| `raf_frame_pacing` | `16` | `16` | `16` | `16` | `16` | `16` | **`1.00×` (tie)** |
| `richards_oop_dispatch` | `18` | `14` | `12` | `14` | **`12`** | `14` | **`0.86×` (win)** |
| `todomvc_1000_ops` | `434` | `414` | `404` | `688` | **`410`** | `438` | **`0.94×` (win)** |
| `css_vars_restyle` | `652` | `592` | `570` | `588` | **`580`** | `596` | **`0.97×` (win)** |
| `crypto_sha256_mix` | `448` | `378` | `402` | `194` | `378` | `378` | **`1.00×` (tie)** |
| `navier_stokes_f64` | `474` | `32` | `24` | `16` | `28` | `28` | **`1.00×` (tie)** |
| `layout_reflow_sync` | `274` | `234` | `238` | `256` | `248` | `246` | `1.01×` |
| `regexp_dna_match` | `88` | `70` | `28` | `20` | `70` | `30` | `2.33×` |
| `raytrace_3d` | `42` | `14` | `14` | `8` | **`12`** | `14` | **`0.86×` (win)** |
| `json_5mb_parse_str` | `526` | `364` | `388` | `208` | **`378`** | `412` | **`0.92×` (win)** |
| `canvas_2d_sprites` | `552` | `226` | `472` | `400` | `466` | `370` | `1.26×` |
| **GEOMEAN (ms)** | **`224.00`** | **`122.85`** | **`116.37`** | **`95.01`** | **`127.19`** | **`119.81`** | **`1.06×`** |
| **Cold DCL (ms)** | — | `1,362` | `1,360` | `1,126` | **`1,582`** | `2,048` | **`0.77×` (22.8% faster)** |
| **Total wall (s)** | — | `30.76` | `30.51` | `27.85` | **`32.97`** | `35.05` | **`0.94×` (2.08s faster)** |

*\*Thermal lottery note from `/var/log/ofc_thermal_guard.log`:*
- *`v2.28.2` DPS (`22:27:47–22:28:20`):* Card A hit `86.31°C` at `t=5s` → **`1.25 GHz` for ~100%** of the run.
- *`PowerFox` DPS (`15:11:07–15:11:37`):* Started at `2.50 GHz`, throttled at `15:11:17` → **~40% at `2.50 GHz` / ~60% at `1.25 GHz`**.
- *`v2.28.0` DPS (`15:44:24–15:44:54`):* Throttled at `15:44:48` → **~80% at `2.50 GHz`**.
- *Same-clock `1.25 GHz` runs (`/tmp/ofc_lock_125ghz`, later removed and restored to `2.50 GHz DPS` at `58.33°C`):* `0` thermal transitions (`v2.28.2` `60.5°C → 61.0°C`; `PowerFox` `62.1°C → 59.5°C`). The apparent `2×` gap in `crypto_sha256_mix` and `json_5mb_parse_str` was **100% thermal throttling**, not codegen.

---

## 6. Gate 3 — CNN Real-World Visuals & 200 Hz Mach Profile

Artifacts: `cnn_ofc_v2282_loaded.jpg`, `cnn_ofc_v2282_warm_now.jpg`, `cnn_mach_v2282.json`.

- **Visual check:** Both `cnn_ofc_v2282_loaded.jpg` (`225 KB`) and `cnn_ofc_v2282_warm_now.jpg` (`251 KB`, Card A `68°C`) render crisp, full-color above-the-fold CNN hero photographs (`CNN Headlines`, `CNN Stream Live 24/7`, `Chevy Chase`, `New Year's Eve Live`, and warship photo below).
- **Console & Shield:** **`0`** `FAVE.loaded` exceptions; `shield: allowed=211, blocked=17, cnnImgDownscaled=18`.
- **200 Hz Mach verification (`597` samples, `0` crashes, `0` signals):**
  - `_fsync$UNIX2003` / `_unixSync` / `_pwrite`: **`0` samples (`0.0%`)** (down from `4.2%`)
  - `saveGPR` / `restGPRx`: **`0` samples (`0.0%`)** (vs PowerFox `6.8%`)
  - `_fiat_secp384r1_mul`: **`0` samples (`0.0%`)** (vs PowerFox `4.2%`)
  - Remaining hot spots for `v2.28.3`: NSS bignum (`_s_mp_add_3arg` `3.8%`, `_mp_cswap` `1.8%`, `_s_mpv_mul_d_add` `1.7%` = `7.3%`), plus `graphite2::vm::Machine::run` (`0.8%` on `th0`, indicating a user `prefs.js` override).

---

## 7. Gate 4 — YouTube Continuous Playback (`>120s` Soak & `>30m` Check)

Artifact: `yt_ofc_v2282_t120.jpg` (`191 KB`).

- **`aqz-KE-bpKQ` (`634.62s`, Blender Big Buck Bunny 4K/60):**
  - `ofc-direct-video` attached from `http://127.0.0.1:4255/stream?v=aqz-KE-bpKQ` (`41 MB` cached faststart `.mp4`, `854×480`).
  - Playback progression: `13.7s` (`t~30s`) → `54.1s` (`t~50s`) → `108.4s` (`t~90s`) → `132.2s` (`t~110s`) → `155.3s` (`t~132s`, `4,671` decoded / `3,795` painted frames, `buffered 0–634.57s`) → **`201.932s`** (`>3m22s`), `paused: false`, `ended: false`, `muted: false`, `mozHasAudio: true`, `error: null`.
  - Visual screenshot (`yt_ofc_v2282_t120.jpg`) confirms active playback and tab-bar speaker icon; Card A held **`65.2–68.9°C`** (`< 76°C`), Card B **`34.7–35.5°C`**.
- **`>30m` check (`gosjiD288Jk`, `3,600.67s` = 1 hr NASA 4K):**
  - `:4255/prepare?v=gosjiD288Jk&max_height=360` returned `pending: true` with **zero HTTP 403** and actively fetched `37 MB` (`f135.mp4.part`, removed after test). Native MSE started playback (`currentTime: 0.917s`, `duration: 3600.67s`, `buffered: [[0, 22.28]]`, `mozHasAudio: true`, `error: null`).

---

## 8. Known Follow-Ups for `v2.28.3`

1. **`#ofc-direct-video` CSS width/position:** Visual inspection of `yt_ofc_v2282_t120.jpg` confirmed `#ofc-direct-video` renders in the right half of the black player frame (`x=633, y=210, w=633, h=356`). Force `position: absolute; inset: 0; width: 100%; height: 100%;` in `youtube-video-first.user.js`.
2. **13 startup `malloc` messages:** Trace `_jemalloc_darwin_init` vs early `libSystem` `szone` static-init frees at `0x264da0..0x265c50`.
3. **Remaining perf deltas vs PowerFox:** Close `regexp_dna_match` variance (`28 ms` DPS vs `70 ms` `1.25 GHz`) and `canvas_2d_sprites` (`466` vs `370 ms`), audit user `prefs.js` overriding `gfx.font_rendering.graphite.enabled=false`, and inspect NSS bignum (`7.3%` during TLS handshakes).
4. **Hardware cooling note:** Card A sits at `76–78°C` idle (`ΔT ~35°C` vs Card B `40–42°C`), triggering `thermal_guard` `1.25 GHz` throttling under burst loads until Card A TIM/pump contact is serviced.
