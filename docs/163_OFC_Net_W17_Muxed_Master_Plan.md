# 163 — OFC-Net Wave 17 Muxed Master Plan (`4/4` Idle Workers Reviewed)

- **Date:** `2026-12-23`
- **Status:** **LOCKED FOR BUILD** *(waiting for Open Weight `b540f444` Round 2 GRPO/RLVR GPU run to complete before WSL2 compile)*
- **Contributors Muxed:**
  - **Worker 1** (`9ae1bad2-f6bb-460b-a7f6-50d765913977`) — Priorities, ABI/crash traps, binary gate
  - **Worker 2** (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`) — Network / NSS / AltiVec / Polyfills / `internaluserscripts.js`
  - **Worker 3** (`e0549a52-6365-49ab-8bc5-659599394dbf`) — `WindowServer` / `_ws_sprobe` / thermal guard / graphics
  - **Worker 4** (`ce756a85-fe48-49d5-91e3-edf003b4b843`) — Disk audit (`Info.plist.in`), e10s smoke & port-leak soak tests

---

## 1. Baseline Already Proven Live (W16 Prefs Fix)
Fixing UXP's renamed pref (`layers.acceleration.disabled` → **`layers.acceleration.enabled = false`**) plus `layers.async-pan-zoom.enabled = false`, `gfx.canvas.azure.accelerated = false`, `image.mem.surfacecache.max_size_kb = 65536`:
- `NVKernel contextGLSwitchCount`: `126,006 → 227` (**`-99.8%`**)
- `NVKernel bufferSwapCount`: `42,352 → 93` (**`-99.8%`**)
- `texturePageInBytesPerSample`: `245 MB → 13 MB` (**`-94.6%`**)
- `hardwareWaitTime`: `443.2M → 92.8M` (**`-79.1%`**)
- Load `sample`: `gldUpdateDispatch` `83 → 0`, `CompositorOGL::DrawGeometry` `10 → 0`, `RuleHash::EnumerateAllRules` `39 → 0`, `SelectorMatches` `15 → 0`.
- New #1 JS hotspot: **`EmitterScope::searchInEnclosingScope` (`219` samples)**.

---

## 2. Final W17 Scope (Unanimous Muxed Verdict)

### P0 — Ship Must-Haves
1. **`49_` `nsThread.cpp:391-392` Mach Port Leak Fix:** Add `mach_port_deallocate(mach_task_self(), th)` after `thread_policy_set(mach_thread_self(), ...)` *(Worker 3 & 4 confirmed `FFmpegDataDecoder.cpp` and `DecodePool.cpp` already deallocate; only `nsThread.cpp` leaked).*
2. **Bake W16 Software Rendering Prefs into `basilisk/app/profile/basilisk.js`** *(Worker 1)*:
   - `layers.acceleration.enabled = false` *(remove dead `layers.acceleration.disabled`)*
   - `layers.async-pan-zoom.enabled = false`
   - `gfx.canvas.azure.accelerated = false`
   - `image.mem.surfacecache.max_size_kb = 65536`
3. **Wire Universal `video-offload.user.js` into `internaluserscripts.js`** *(Workers 1 & 2)*:
   - Keep `XCurProcD`/`CurProcD` `file://` URI fallback (so incremental builds skipping `internaluserscripts.jar` still auto-load it).
   - Preserve **`09_` `WeakSet` polyfill dedup**, **`33_` host-gate on `webauthn-microsoft-shim.user.js`**, and **`50_` literal `PROCESS_SCRIPT_URI` (`Services.ppmm.loadProcessScript`)** for e10s compatibility.
   - Restart `/usr/local/ofc/ofc_yt_bridge.py` cleanly by PID (`cookies.sqlite` read-only export; verify `/health` includes `"mode": "universal_all_sites"`).
4. **TLS Group Sanity Check** *(Worker 2)*: Confirm `13_nss_drop_slow_p384.patch` is active (`secp256r1` + `curve25519` retained; note `rfc4492_tls12_p384cert_x25519_strict` caveat for strict TLS 1.2 servers without `X25519`).

### P1 — High-ROI Performance Fixes
1. **`38_` `EmitterScope.cpp:186` Negative-Only Bloom Fast-Path** *(Worker 1)*:
   - Skip linear scan **only** when Bloom bit is `0`; on hit, always fall through to the exact existing `BindingIter` so shadowed/`with`/`eval`/aliased bindings have **zero false negatives**.
2. **`11_` Inline GPR Save/Restore Stubs (`-mno-sched-prolog`)** *(Workers 1 & 4)*:
   - Drive `XUL` `restGPRx`/`saveGPR` count down from regressed **`38` → `0`**.

### P2 — Audit Only / Deferred Out of W17
- **`42_` `BoxBlur` VMX:** Cheap `nm`/`otool` verification only (must stay pure PowerISA 2.01: `vsubuwm`/`vadduwm`, zero VSX).
- **`44_` BE32 AltiVec ChaCha20:** **DEFERRED (4/4 unanimous vote)** — `chacha20-ppc64le.s` is ELFv2 LE64-only and `gcm-ppc.c` uses POWER8 VSX/`vpmsumd`; writing a safe PowerISA 2.01 BE32 `vec_perm` kernel is high-risk/low-ROI vs freeze schedule.

### P3 — Strictly Isolated A/B Experiments (Separate From Main W17 Build)
1. **`--enable-jemalloc` (`21_` `MOZ_MEMORY=1`)** *(all 4/4 agree: isolated A/B ONLY)*:
   - Check malloc-zone mismatch with system `szone` (CoreAudio/CoreFoundation/`libmozavcodec`) and verify 16-byte AltiVec alignment (`lvx`/`stvx`) on PPC32 BE before keeping.
2. **OS-Level `CoreGraphics` `_ws_sprobe` Patch (`live_session/patch_coregraphics_ws_sprobe.py`)** *(Worker 3)*:
   - Run **after** W17 freezes so browser-only vs OS-level gains stay cleanly attributed.
3. **Thermal Guard Hysteresis (`ofc_thermal_guard.py`)** *(Worker 3)*:
   - Damp Card A bang-bang oscillation (`2.50 ↔ 1.25 GHz` every ~15–20 s): throttle down at `>= 82 °C`, restore `2.50 GHz` only after `<= 62 °C` sustained for `>= 20–30 s`. Optional A/B knob: `layout.frame_rate = 30`.

---

## 3. Mandatory Post-Build Binary & Live Verification Gate

1. **Binary checks:**
   - `otool -L` across bundle has **zero `/root/`** references.
   - **Fix `Info.plist.in` catch (Worker 4):** `basilisk/app/macbuild/Contents/Info.plist.in:145-146` still specifies `CFBundleExecutable == powerfox`. Either rename both `Info.plist.in` and binary to `ofc-net` together, or gate on `Contents/MacOS/<CFBundleExecutable>` existing and being executable (zero stale duplicate stubs).
   - `basilisk.js` has `layers.acceleration.enabled == false`.
   - `XUL` `restGPRx`/`saveGPR` count `== 0` (or `<=` W15 baseline with zero regressions).
   - `ofc-vidplay` bundled in `Contents/MacOS/` and A/V clock verified (`aq_samples_played`).
2. **Live smoke & soak checks (Worker 4):**
   - `e10s` content-process smoke check confirming `video-offload.user.js` runs in a remote YouTube process (`ppmm.loadProcessScript`).
   - Mach port-count soak test across repeated tab + video open/close cycles confirming `nsThread.cpp:391-392` stays flat.
   - W16 vs W17 live delta (`ofc_fast_mach_hist.py` after `bisect` fix + `ofc_powerfox_profiler.py`): confirm `NVKernel` switches/swaps stay low, `EmitterScope` drops sharply, and `CPU A0` peak temp improves.
   - Re-run `audit_training_corpus_accuracy.py --max-ratio 2.25` after logging W17 outcomes (`0 errors / 0 warnings`).

---

## 4. Strategic Freeze Decision
All **4/4 workers** endorse freezing `OFC-Net` on `Mac OS X 10.8.5` at **W17/W18** and pivoting effort to **`10.9.5` / `10.11.6` + `reroute64` SSE4.1/4.2/POPCNT** (logging the `32-bit reroute` `_cgs_sync+0x194` finding from Dossier `162_` as well).
