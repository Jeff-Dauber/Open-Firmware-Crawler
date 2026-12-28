# 146 — Formal Automated `OFC-Net` Regression Test Plan (`WP-3D`, Wave 4A/4B)

- **Date:** 2026-12-22
- **Author:** Worker 3 (`e0549a52-6365-49ab-8bc5-659599394dbf`, Gemini Helium)
- **Target Hardware:** `PowerMac11,2` (`4× PPC970MP @ 2.50 GHz`, `4,608 MB` DDR2-533, `NV43`, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)
- **Fixed Test Profile:** `fast_sw` (`media.ffmpeg.enabled=false`, `media.mediasource.mp4.enabled=false`, clean profile backup/restore around every run)
- **Primary Test URL:** `https://www.cnn.com` (live multi-origin page with CSS variables, TLS 1.2/1.3, XHR, and images), preceded by `about:blank` attach so RDP accept is never starved.
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).

---

## Project-Goal Significance & High-Impact Takeaways
1. **Turns every Wave 1–4 `OFC-Net` rebuild into a pass/fail gate instead of ad-hoc eyeballing:** One deterministic `fast_sw` suite verifies stability (crashes, HAL/malloc syslog), JS/console hygiene, CSS/TLS/compiler CPU hotspots, context-switch/mutex pressure, branding assets, and thermal safety against exact numeric baselines.
2. **Directly guards Wave 4's biggest wins:** Explicitly tracks `restGPRx + saveGPR` (`1,259` samples / `8.2%` steady `th[0]` target → `0` with `11_gcc12_rs6000_inline_gpr_savres.patch`), `fiat_secp384r1_mul` (`83` → `0` with `13_`), `Assign + Finalize` (`1,401` → sharp drop with `08_`/`10_`), and `console_api_total` (`29` → `≤ 5` with `09_`/`09b_`).
3. **Documents the exact telemetry blind spots to close next:** Flags missing call-stack flamegraph capture, DNS/TLS/image-decode phase breakdown, and cold-boot-to-interactive timing so Wave 5 can automate them cleanly.

---

## 1. Fixed Test Harness & Automated CLI Invocation

Every candidate build (`/Applications/OFC-Net.app/Contents/MacOS/powerfox`) is run under the fixed `fast_sw` profile using the existing host tools in `live_session/`:

```powershell
# 1. Start live RDP console/network/error trace (launches on about:blank, attaches
#    consoleActor on forwarded 127.0.0.1:16000 -> 127.0.0.1:6000, navigates to CNN,
#    backs up & restores user.js automatically).
python live_session/ofc_rdp_console_capture.py `
  --host 127.0.0.1 --port 16000 `
  --url https://www.cnn.com `
  --duration 30

# 2. Profile steady-state CPU symbols, mutex waits, and context switches (csw).
python live_session/ofc_powerfox_profiler.py `
  --profile fast_sw `
  --duration 30

# 3. Verify Mach-level health, crash/exception absence, and loaded dylibs.
python live_session/ofc_mach_debugger.py `
  --process powerfox `
  --verify-clean
```

> **Rule:** Always launch `about:blank` before attaching the RDP debugger. Direct launch onto `https://www.cnn.com` pins the main thread at `~200%` CPU and causes the `10 s` RDP `hello` timeout.

---

## 2. Baseline vs. Wave 1–4 Pass/Fail Thresholds Table

All baseline values come from live `PowerMac11,2` captures documented in reports `139_`, `140_`, `141_`, `142_`, `143_`, `144_`, and `145_`.

| Metric | Category | Observed Baseline (Pre-Wave 4) | Wave 4 Pass Threshold | Hard Fail / Rollback Trigger | Governing Patch(es) |
|---|---|---|---|---|---|
| Crash / exception / `EXC_BAD_ACCESS` | Stability | `0` | `0` | `≥ 1` | All |
| HAL / `malloc` syslog warnings (`__ioinit`) | Stability | Present (`__ZNSt8ios_base4InitC1Ev.island`) | `0` startup `__ioinit` malloc warnings | Regression or new `malloc` storm | `14_mtransport_drop_sstream_ioinit.patch` |
| `console_api_total` (`www.cnn.com`, `30 s`) | Console / JS | `29` (`24` dup polyfill + `5` other) | `≤ 5` (`0` duplicate polyfills) | `> 12` | `09_polyfill_dedup_and_startup_errors.patch` |
| `commonjs` `SyntaxError` at startup | Console / JS | `3–4×` per launch | `0` | `≥ 1` | `09b_platform_framescript_sourceless_fix.patch` |
| `js_errors` (RDP `PageError`) | Console / JS | `0` | `0` | `≥ 1` | `01_`, `09_`, `09b_`, `19_` |
| `nsAString_internal::Assign` + `Finalize` | CSS / String | `689 + 712 = 1,401` (Window 2) | `≤ 50%` of baseline (`≤ 700`) | `> 1,200` | `06_`, `08_`, `10_` |
| `nsCSSRuleUtils::SelectorMatches` | CSS / Style | `98` (30 s CNN sample `2246`) | `≤ 70` (or `≥ 25%` drop in matched ratio) | `> 120` | `06_`, `08_`, `10_` |
| `:has()` / `CSSVariableResolver` churn | CSS / Style | `s_HashKey = 243` (Window 2) | `≤ 100` (fast-path skips resolver) | `> 220` | `06_`, `10_` |
| `fiat_secp384r1_mul` (+ `bmul32`) | TLS / Crypto | `83` (`134` combined, `PID 1239`) | `0` (`X25519`/`P-256` only; P-384 certs still verify) | `≥ 1` handshake via `P-384` or TLS error | `13_nss_drop_slow_p384.patch` |
| `restGPRx` + `saveGPR` | Compiler ABI | `140 + 105 = 245` (`~8.2%` steady `th[0]`; `1,259` in 2-min `PID 1239`) | `0` (inlined prologues/epilogues, no `stmw`/`lmw`) | `≥ 10` or any ABI/unwind crash | `11_gcc12_rs6000_inline_gpr_savres.patch` |
| `mutex_wait` samples | Concurrency | Tracked per `powerfox` sample | `≤` baseline (no new lock contention) | `> 1.25×` baseline | `05_`, `11_` |
| Context switches (`csw`) | Scheduler / UI | Tracked via WindowServer blit load (`7–9 MB/frame`) | `≤ 0.85×` baseline | `> 1.15×` baseline | `05_nsChildView_dirty_rect_clip.patch`, `01_` |
| `firefox.icns` / `document.icns` | Branding | `8,037 B` (unbranded/legacy) | Present, valid PNG-in-ICNS (`icp4`..`ic09`), matches `tools/build_ofc_net_icons.py --selftest` | Missing, corrupt, or `0 B` | `tools/build_ofc_net_icons.py` |
| Peak CPU / LCS thermal envelope | Thermals | Normal `PowerMac11,2` LCS envelope | No thermal throttling, `cpu_temp` stays below warning ceiling, fans recover to idle post-run | Sustained throttle or fan-stuck fault | `01_` (`dom.min_background_timeout_value`), `05_` |

---

## 3. Execution Matrix & Sign-Off Rules

1. **Smoke Gate (`< 2 min`):** Verify `powerfox` launches cleanly on `about:blank`, `0` crashes, `0` `SyntaxError`, `firefox.icns`/`document.icns` valid, `0` `__ioinit` malloc warnings.
2. **Steady-State Gate (`30 s` × 3 runs):** Run `ofc_rdp_console_capture.py` + `ofc_powerfox_profiler.py` on `https://www.cnn.com` under `fast_sw`; compare **median** of 3 runs against Table §2.
3. **TLS Interop Spot-Check:** Confirm `X25519` / `P-256` negotiation succeeds on `https://www.cnn.com`, and verify a site using a `P-384` ECDSA certificate still validates (`sEnabledSignatureSchemes[]` untouched by `13_`).
4. **JIT Correctness Gate (for `19_`):** Exercise Ion/Baseline conditional branches and `bdnz` loops across both short (`bindS`) and long (`bind`) jump trampolines; verify `0` miscompilations or `EXC_BAD_INSTRUCTION` on `PPC970MP`.

---

## 4. Known Coverage Gaps (Wave 5 Backlog)

1. **Automated call-stack flamegraph capture:** `ofc_powerfox_profiler.py` aggregates flat symbol counts (`restGPRx`, `Assign`, `SelectorMatches`), not folded call stacks — add automatic folded-stack export so callers of `s_HashKey` and `ImageLoader::findExportedSymbol` (`118` load samples) are attributed automatically.
2. **DNS / TLS / image-decode phase breakdown:** RDP currently logs total request durations (e.g., `304` image revalidations taking `1,141–1,411 ms`), but does not split DNS resolution, TCP connect, TLS handshake (`X25519` vs `P-384`), server wait, and `ImageLib` decode time.
3. **Cold-boot-to-interactive timing:** No automated wall-clock measurement from `execve(powerfox)` to `about:blank` RDP `hello` and first non-empty paint (needed to quantify `03_` `-dead_strip`, `14_` `__ioinit` drop, and `ImageLoader` startup gains).
4. **Automated `zlib` / `FilterProcessing` microbenchmarks:** No standalone harness yet to A/B `inffast.c` unroll factors on `128 B` `PPC970MP` cache lines or SVG/Canvas `FilterProcessingVMX` throughput.
5. **Thermal CSV correlation:** Sample `PowerMac11,2` CPU/intake/LCS sensor deltas alongside each `30 s` `fast_sw` capture automatically instead of checking thermals manually.

---

## Training Cases

No new `OFC_TRAIN_CASE` blocks added in this test-plan document (patch-level rationale for `19_` and Wave 4 verification will be appended after GCC `12.4.0` rebuild & live `fast_sw` validation).
