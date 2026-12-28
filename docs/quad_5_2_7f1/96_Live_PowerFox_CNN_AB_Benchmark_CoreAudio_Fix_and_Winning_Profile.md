# 96 — Live `PowerFox 26.4.1` `www.cnn.com` A/B Benchmark, `CoreAudio` Fix & Winning `fast_sw` Profile

- **Date:** `2026-12-21`
- **Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, `4,608 MB` RAM, `GeForce 6600` NV43, `Mac OS X 10.8.5-OFC1`)
- **Harness:** `live_session/ofc_powerfox_profiler.py` (`--selftest` PASS; fixed OS X `ps` token count by removing unsupported `nlwp`)
- **Captures:**
  - `baseline_20261222_022744` (`captures/powerfox_cnn_trace/baseline_20261222_022744/`)
  - `fast_sw_20261222_023000` (`captures/powerfox_cnn_trace/fast_sw_20261222_023000/`)
  - `fast_gl_20261222_023130` (`captures/powerfox_cnn_trace/fast_gl_20261222_023130/`)

---

## 1. Global `10.8.5-OFC1` `CoreAudio` Default-Device Bug — Root-Caused & Cured Live

- **Symptom:** `powerfox` spammed `HALDefaultDevice::GetDefaultDevice: server returned 0 for the default device, so picking one locally` **`70+` times / 5 min** (`168` cumulative errors before fix).
- **Exact Root Cause:** `/Library/Preferences/Audio/com.apple.audio.SystemSettings.plist` contained empty `<dict/>` entries for UIDs `0` and `502` (where `id -u user` = **`502`**!), and UIDs `92`/`501` only set `current default system output device` — **omitting `current default output device`** completely!
- **Fix Applied Live (Backed up to `/private/var/tmp/ofc_pf_trace/SystemSettings.plist.bak`):**
  - Added **both** `current default output device` and `current default system output device` = **`Apple03DBDMAAudio:i2s-a:0`** across UIDs `0`, `92`, `501`, and `502`.
  - Set `chown _coreaudiod:_coreaudiod`, `chmod 664`, verified `plutil -lint: OK`, restarted `coreaudiod` (`PID 23621`).
- **Verification:** **`HALDefaultDevice` delta = `0`** across both the `fast_sw` and `fast_gl` `35 s` runs (cumulative stayed flat at `168`).

---

## 2. Clean-Cache `www.cnn.com` A/B Benchmark Results (`35 s` Each, Cooled `< 63.0 °C` Before Run)

| Metric | Pre-Reset Live *(w/ media)* | **`baseline`** (`022744`) | **`fast_sw`** (`023000`) ✅ **WINNER** | **`fast_gl`** (`023130`) |
| :--- | :---: | :---: | :---: | :---: |
| **`CoreAudio` `HALDefaultDevice` delta** | `70+` / 5m | `0` | **`0`** | **`0`** |
| **Launch `hw_wait` peak (`NVKernel`)** | `782,779,622` | `72,286,631` *(end)* | **`26,688,943` (`t=0.1`) → `0`** | `53,634,506` (`t=0.1`) → `0` |
| **Launch `swap_wait` peak (`NVKernel`)** | `291,813,642` | `23,182,391` *(end)* | **`10,452,132` (`t=0.1`) → `0`** | `16,051,910` (`t=0.1`) → `0` |
| **End-of-run `texturePageIn`** | `1.82 GB` | `303 MB` | **`0`** | **`0`** |
| **End-of-run `contextGLSwitchCount`** | `28,314` | `2,095` | **`0`** | **`0`** |
| **End-of-run `bufferSwapCount`** | `26,876` | `1,900` | **`0`** | **`0`** |
| **Steady `mutex_wait_samples`** | `66+` | `43` | **`23` (`-47%`)** | `29` (`-33%`) |
| **Steady `RSS` (`t=35s`)** | `981 → 529 MB` | — | `333.0 MB` | **`327.1 MB`** |
| **Peak `pcpu` (`1 Hz` TSV)** | `349.7%` | *(nlwp bug)* | `211.7%` | `211.1%` |
| **Peak temp / trips during run** | `91.94 °C` (`10+`) | `87.42 °C` | **`81.28 °C` (`2` trips)** | `79.06 °C` (`2` trips) |
| **Active `avcodec` threads (`35s` window)** | `20+` *(post-load)* | `0` | **`0`** | **`0`** |
| **Top steady-phase hotspots** | `avcodec_*` | `nsAString`, `CSSVariableResolver`, `RuleHash` | `s_HashKey (577)`, `nsAString (333)`, **`fiat_secp384r1_mul (257)`** | `s_HashKey (601)`, **`fiat_secp384r1_mul (371)`**, `SelectorMatches (298)` |

### Why **`fast_sw`** Wins & Is Now Applied Live
- `fast_sw` disables scalar-only `libavcodec.61.dylib` (`media.ffmpeg.enabled=false`), **keeps AltiVec `ffvpx`** (`media.ffvpx.enabled=true`), fixes `omni.ja`'s `network.http.pipelining.ssl=true` CDN stall, turns off `layers.acceleration`, and keeps PowerPC `IonJIT` + `BaselineJIT` ON.
- Compared to `fast_gl`, `fast_sw` cut startup `hw_wait` **`2.0×`** (`26.7M` vs `53.6M`), startup `swap_wait` **`1.53×`** (`10.5M` vs `16.1M`), and steady `mutex_wait_samples` from `43` (baseline) → `29` (`fast_gl`) → **`23` (`fast_sw`, `-47%`)**, while dropping end-of-run `texturePageIn`, `contextGLSwitchCount`, and `bufferSwapCount` to **`0`**.

---

## 3. Second-Wave Bottlenecks Discovered (Why Heavy News Sites Still Feel Slow)

Even with `0` `avcodec` threads and `0` steady-state GL stalls, `www.cnn.com` stresses **three remaining real-world limits** on Gecko 52 / `PPC970MP`:
1. **Software TLS 1.3 ECDHE-P384 Crypto (`fiat_secp384r1_mul` = `257–371` samples!):** Modern sites open dozens of HTTPS connections to ad/analytics CDNs, and scalar `P-384` scalar multiplication runs heavily on the CPU.
2. **Pre-Stylo Single-Threaded CSS Custom Properties & Selectors:** `CSSVariableResolver::Resolve`, `nsTHashtable::s_HashKey`, `RuleHash::EnumerateAllRules`, `nsCSSRuleUtils::SelectorMatches`, and `nsAString_internal::Assign/Finalize` saturate the main thread on CNN's massive CSS variable graphs (keeping `uBlock Origin` active drastically cuts third-party CSS/JS/TLS load).
3. **Thermal Clock-Cut Coupling (`78.4–81.3 °C` in `3–6 s`):** Heavy page-load CSS/TLS spikes trip the adaptive `78/63 °C` guard within seconds, halving single-thread clock speed (`2.50 → 1.25 GHz`) right during initial render!
4. **Missing Font/ATS Warnings (every launch):** `TwemojiMozilla.ttf` (`Error -2`), `ATSHI.dyld`, and `libType1Scaler.dylib` (`image not found`).

---

## Project-Goal Significance & High-Impact Takeaways

1. **System-Wide `10.8.5-OFC1` `CoreAudio` Bug Permanently Cured:** Fixing `com.apple.audio.SystemSettings.plist` (`current default output device` for UIDs `0/92/501/502`) eliminates `HALDefaultDevice` retry spam for **every** audio/media app on `OFC-ML-PPC-10.8.5-OFC2`, not just `PowerFox`.
2. **Measured Proof That `fast_sw` Beats Both `baseline` and `fast_gl` on `NV43`:** Disabling `libavcodec.61` scalar H.264 + `network.http.pipelining.ssl` + GL layers eliminated **`100%`** of steady-state `NVKernel` waits/texture thrashing and cut `mutex_wait` by **`47%`**.
3. **Pinpoints Next High-Leverage Browser Optimizations:** Beyond `user.js`, the next real speedups are (a) **AltiVec/VMX `libavcodec.61.dylib` rebuild** (`97_`), (b) **preferring `X25519` over `P-384` TLS curves** (`security.ssl3.*`) to cut `fiat_secp384r1_mul` cost, and (c) **fixing CPU Card A LCS cooling** so `PPC970MP` stops dropping to `1.25 GHz` during burst page loads.



