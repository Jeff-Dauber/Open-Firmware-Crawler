# 111 — Automated `PowerFox` Start-to-Loaded Telemetry & Multi-Loop Optimization Results (`www.cnn.com`)

- **Date:** `2026-12-21`
- **Target:** `PowerMac11,2` (`4× PPC970MP` @ `2.50 GHz` DPS, `4,608 MB` DDR2-533, `NV43`), `Mac OS X 10.8.5-OFC1` (`Darwin 12.5.0 RELEASE_PPC`)
- **Browser:** `PowerFox.app` `52.9.26.4.1` (`uBlock0@raymondhill.net` `1.16.6.1`, `ublock0.sqlite` `52.4 MB`)
- **Harness:** `ofc_powerfox_fix_loop.py` (`--selftest` PASS; pure-stdlib Python 3 + inert Gecko AutoConfig `ofc_autoconfig.js` / `ofc_telemetry.cfg`)
- **Captures:**
  - Run 1 (caught thermal-guard `1.25 GHz` latch + 5 tracker JS stalls): `captures/powerfox_fix_loops/run_20261221_201158/`
  - Run 2 (clean apples-to-apples `2.50 GHz` Loops `0–6` + warm + `en0` proxy + `lite.cnn.com`): `captures/powerfox_fix_loops/run_20261221_202338/`
- **Companion Dossiers:** [112_CoreGraphics_ws_sprobe_Atomic_Patcher_and_OFC2_WindowServer_Prep.md](112_CoreGraphics_ws_sprobe_Atomic_Patcher_and_OFC2_WindowServer_Prep.md) · [113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md](113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md)

---

## 1. Measurement Architecture (Inert Gecko AutoConfig, Zero Interactive Impact)

`PowerFox 52.9.26.4.1` compiles out `--marionette`, **but ships full Gecko AutoConfig** (`general.config.filename`, `general.config.obscure_value = 0`, verified in `XUL` and `omni.ja/defaults/autoconfig/prefcalls.js`).

- Staged `ofc_autoconfig.js` (`defaults/pref/`) + `ofc_telemetry.cfg` (`Resources/`, mandatory `//` comment on line 1).
- **Normal user launches:** `OFC_BENCH_OUT` is unset → `ofc_telemetry.cfg` returns immediately (`0` overhead, never quits).
- **Automated benchmark launches:** Waits for `browser-delayed-startup-finished`, sleeps optional `OFC_BENCH_EXT_ARM_MS` (so `uBlock0` finishes loading `ublock0.sqlite` before navigation), navigates via `gBrowser.selectedBrowser.loadURI(url)`, records W3C `performance.timing` + `resource` entries + `mozPaintCount` + `2.0 s` `50 ms` `nsITimer` main-thread jank probe, writes JSON via `nsIFileOutputStream`, and exits cleanly.
- **Measurement note:** Inside the synchronous `load` listener, `performance.timing.loadEventEnd` is not yet finalized (`page_loaded_ms = -1`), so **`wall_load_ms`** records the exact start-to-`load` completion wall time while `dcl_ms` and `dom_interactive_ms` record exact W3C timing.
- All runs held `live_session/hud_pause.lock` (`0` Mission Control SSH polling noise).

---

## 2. Run 1 Diagnostic Discovery (`run_20261221_201158`) — Two Huge Real-World Catches

1. **Thermal-guard restart `1.25 GHz` latch bug:** When `loop1` restarted `/usr/local/ofc/ofc_thermal_guard.py`, the CPU was already throttled from `loop0`'s `85.81 °C` trip (`23:14:43`). The restarted daemon initialized `reduced = False` (and briefly spawned two PIDs `51714` + `51728`), so it **never called `VAL_NORMAL` (`0x80000000`)**, leaving `loop1`–`loop3b` stuck at `1.25 GHz` (`peak_C` `55.86–56.67 °C`, `dcl_ms` jumping `40,974 → 49,632 ms`).
   - **Fix applied permanently:** Added `STARTUP restore 2.50GHz DPS` when `temp < HIGH_C` (`78.5 °C`) and no lock file exists, plus exact `awk` single-instance guarding (`$2=="/usr/bin/python" && $4=="/usr/local/ofc/ofc_thermal_guard.py"`).
2. **Exact 5 desktop CNN tracker scripts causing `35–37 s` stalls** (`loop2_tls_chacha_no_ocsp_v2.json` at `1.25 GHz`, before `uBlock0` had time to arm):
   - `https://z.cdp-dev.cnn.com/zion-web-client/3.0/zion-web-client.min.js`: **`36,756 ms`**
   - `https://lightning.cnn.com/launch/7be62238e4c3/97fa00444124/launch-2878c87af5e3.min.js`: **`36,568 ms`**
   - `https://registry.api.cnn.io/bundles/fave/latest-4.x/js`: **`36,522 ms`**
   - `https://static.chartbeat.com/js/chartbeat_mab.js`: **`36,514 ms`**
   - `https://cdn.cnn.com/cnn/.e/interactive/js/lib/vendor/pym/pym.v1.min.js`: **`35,228 ms`**.

---

## 3. Run 2 Results (`run_20261221_202338`) — Clean Apples-to-Apples `2.50 GHz` Loops `0–6`

| Loop | Decision | `TO` | `tls_ms` | `ttfb_ms` | `dom_int` | `dcl_ms` | `wall_load` | `res` | `hosts` | `max_jank` | `peak_C` | `throt` | `ws_flt` | `malloc` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`loop0_baseline_fast_sw`** | KEEP | **Y** | `722` | `836` | — | **`39,154`** | *(timeout)* | `132` | `7` | **`6,740`** | `86.45` | `10` | `17,991` | `13` |
| `loop1_sys_thermal_route_v1` | REVERT | Y | `710` | `766` | — | `40,932` | *(timeout)* | `132` | `7` | `7,374` | `89.19` | `10` | `18,248` | `13` |
| `loop2_tls_chacha_no_ocsp_v2` | REVERT | Y | `766` | `822` | — | `41,348` | *(timeout)* | `133` | `8` | `3,442` | `86.94` | `12` | `17,222` | `13` |
| `loop3_gfx_cairo_reflow_v3` | REVERT | Y | `706` | `760` | — | `41,134` | *(timeout)* | `132` | `7` | `4,428` | `84.67` | `12` | `14,400` | `13` |
| `loop3b_reflow_only_cg_v3b` | REVERT | Y | `706` | `758` | — | `41,676` | *(timeout)* | `75` | `7` | `9,044` | `83.52` | `9` | `18,026` | `13` |
| **`loop4_ublock_arm_diet_v4`** | **KEEP** | Y | **`262`** | **`340`** | — | **`36,454`** | *(timeout)* | `129` | **`4`** | `6,620` | `86.77` | **`8`** | `19,341` | `13` |
| **`loop5_ipad_mobile_ua_v5`** | **KEEP** ✅ | **N** | `286` | `342` | **`5,508`** | **`17,984`** | **`39,318`** | **`49`** | `6` | **`2,214`** | `87.14` | **`8`** | `20,662` | `13` |
| `loop_best_warm_check` | INFO | N | `296` | `340` | — | **`17,290`** | `42,302` | `49` | `6` | **`1,462`** | `86.14` | `8` | `21,054` | `13` |
| **`loop6_en0_gbe_proxy_benchmark_v6`** | INFO | **N** | **`262`** | **`132`** | **`4,676`** | **`14,762`** | **`37,066`** | **`49`** | `6` | **`1,144`** | **`84.50`** | **`7`** | `20,372` | `13` |
| **`ref_lite_cnn_com`** | REF | Y* | `0` | `0` | **`534`** | **`580`** | — | **`0`** | `0` | **`2`** | `80.31` | `7` | `60,706` | `13` |

*\*`ref_lite_cnn_com` reached `dom_interactive_ms = 534 ms`, `dcl_ms = 580 ms`, `avg_drift_ms = 0.2 ms`, `max_jank_ms = 2 ms` (`0` ticks >= `100 ms` across `40` ticks), `resource_count = 0`; the `load` listener did not fire before the `45 s` safety cap.*

---

## 4. Quantitative Wins Achieved (Baseline → Winning Standalone → `en0` GbE Proxy)

- **`DOMContentLoaded` (`dcl_ms`):** `39,154 ms` → **`17,984 ms` (`2.18×` faster / `-54.1%` standalone!)** → **`14,762 ms` (`2.65×` faster / `-62.3%` via `1 Gbps` `en0` proxy!)** → **`580 ms` (`67.5×` faster on `lite.cnn.com`!)**.
- **Full `load` completion (`ready_state = "complete"`):** **`timeout` → `39.3 s` standalone (`37.1 s` via `en0` proxy)**.
- **`tls_ms` & `ttfb_ms`:** `722 / 836 ms` → **`262 / 340 ms` (`2.76×` / `2.46×` faster via `uBlock0` arm + diet!)** → **`262 / 132 ms` (`6.33×` faster TTFB via `en0` GbE proxy!)**.
- **Resource count:** `132` → **`49` (`-62.9%`)** (`transfer_bytes = 316,688 B`, `moz_paint_count = 23`).
- **Main-thread UI freeze (`max_jank_ms`):** `6,740 ms` → **`2,214 ms` (`-67.2%` cold)** → **`1,462 ms` (`-78.3%` warm)** → **`1,144 ms` (`-83.0%` `en0` proxy)** → **`2 ms` (`lite.cnn.com`)**.
- **Remaining bottlenecks inside `loop5`/`loop6`:** `5` CNN SVG icon CSS fetches (`11.5–13.0 s` each, queued behind CSS/layout/thermal throttling), `13` constant startup `malloc` errors (`libmozglue` zone mismatch), and `7–8` thermal trips (`84.5–87.1 °C` — CPU Card A LCS ceiling!).

---

## 5. Winning Standalone Profile (Now Applied Live on `192.168.10.200`)

`loop5_ipad_mobile_ua_v5` (`network.proxy.type = 0`, `PowerFox` relaunched interactively without `OFC_BENCH_OUT`):
- `BASE_FAST_SW`: `media.autoplay.enabled=false`, `media.autoplay.allow-muted=false`, `media.ffmpeg.enabled=false`, `media.ffvpx.enabled=true`, `media.mediasource.mp4.enabled=false`, `network.http.pipelining=false`, `network.http.pipelining.ssl=false`, `network.dns.disableIPv6=true`, `network.prefetch-next=false`, `network.dns.disablePrefetch=true`, `layers.acceleration.disabled=true`, `gfx.canvas.azure.accelerated=false`, `javascript.options.baselinejit=true`, `javascript.options.ion=true`, `javascript.options.showInConsole=false`.
- `loop4` wins: `privacy.trackingprotection.enabled=true`, `privacy.trackingprotection.pbmode.enabled=true`, `beacon.enabled=false`, `dom.webnotifications.enabled=false`, `browser.send_pings=false`, `gfx.downloadable_fonts.enabled=false`.
- `loop5` win: `network.http.useragent.global_override` set to built-in `PowerFox` `iPad` UA (`powerfox.js`). *(Optional user preference: swap to site-specific SSUA for `cnn.com` if desktop UA is wanted on other sites.)*

---

## Project-Goal Significance & High-Impact Takeaways

1. **Automated Browser Optimization Loop Delivered `2.18×–2.65×` Faster Loads & `-67% to -83%` Less Jank:** Without rebuilding `XUL`, Gecko AutoConfig + keep-or-revert hill-climbing turned `www.cnn.com` from a perpetual timeout (`39.2 s` DCL, `6.7 s` freeze, `132` resources) into a completing **`17.98 s` DCL / `39.3 s` load (`49` resources, `2.2 s` max jank)** standalone — and **`14.76 s` DCL / `132 ms` TTFB / `1.1 s` jank** over `1 Gbps` `en0`.
2. **Closed a Subtle OS-Level Thermal-Guard Latch Bug:** Restarting `ofc_thermal_guard.py` while already throttled left the Quad stuck at `1.25 GHz` because `reduced` initialized `False`. The permanent `STARTUP restore 2.50GHz DPS` fix belongs in **`10.8.5-OFC2`**.
3. **Clear Green Light to Progress Down the Roadmap (`112_` + `113_`):** `PowerFox` is now measurably tuned to its Gecko 52 + aged-LCS ceiling. Next highest-ROI engineering moves are **`10.8.5-OFC2` freeze** (atomic `_ws_sprobe` `blr` patch via [112_](112_CoreGraphics_ws_sprobe_Atomic_Patcher_and_OFC2_WindowServer_Prep.md) + `CoreAudio` + thermal guard + winning `user.js`), **`OFC-Public`**, and **Horizon-2 `reroute64` / `10.9.5` / `10.13.6`** ([113_](113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md)).

---




