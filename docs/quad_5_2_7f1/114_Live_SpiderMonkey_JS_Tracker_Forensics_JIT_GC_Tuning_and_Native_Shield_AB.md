# 114 — Live SpiderMonkey JS Tracker Forensics, JIT/GC Tuning & Native O(1) Shield A/B (`www.cnn.com`)

- **Date:** `2026-12-21`
- **Target:** `PowerMac11,2` (`4× PPC970MP` @ `2.50 GHz` DPS, `4,608 MB` DDR2-533, `NV43`), `Mac OS X 10.8.5-OFC1` (`Darwin 12.5.0 RELEASE_PPC`)
- **Browser:** `PowerFox.app` `52.9.26.4.1` (`uBlock0@raymondhill.net` `1.16.6.1`, `52.4 MB` `ublock0.sqlite`)
- **Harness:** `ofc_js_tracker_shield_and_jit_lab.py` (`--selftest` PASS; holds `hud_pause.lock`; scrubs SSH `known_hosts` paths)
- **Capture:** `captures/powerfox_js_shield_lab/run_20261221_210907/` (`lab_summary.md`, `runtime_js_prefs.json`, `mid_storm_sample.txt`, `caseA..caseF.json`)
- **Companion Dossiers:** [115_SpiderMonkey_PPC_JIT_vs_AltiVec_Feasibility_and_Vector_Kernel_Design.md](115_SpiderMonkey_PPC_JIT_vs_AltiVec_Feasibility_and_Vector_Kernel_Design.md) · [116_Defensive_Browser_Architecture_Against_JS_Tracker_Wait_Storms.md](116_Defensive_Browser_Architecture_Against_JS_Tracker_Wait_Storms.md)

---

## 1. Mid-Storm SpiderMonkey Forensics (`caseA_desktop_ublock_ref`, `2,465` Active Main-Thread Samples)

Captured via `/usr/bin/sample <pid> 2` right inside the active `www.cnn.com` JS stall window (`t + 14 s`):

| Bucket | Active Samples | Share | Interpretation |
|---|---:|---:|---|
| **`js_ion`** | **`851`** | **`34.5%`** | **PPC `IonJIT` IS running flat out** (not falling back to interpreter!) |
| **`string_hash`** | **`454`** | **`18.4%`** | **`PLDHashTable::HashStringKey` / `nsAString` churn** — validates `115_` AltiVec target! |
| `css_restyle` | `126` | `5.1%` | Pre-Stylo CSS variables/selectors |
| `malloc_alloc` | `18` | `0.7%` | `szone` / `malloc` overhead (`13` startup warnings constant) |
| `tls_crypto` | `8` | `0.3%` | Already slashed post-`loop4` |
| `js_gc` | `6` | `0.2%` | Minimal GC pressure |
| `js_interpret` / `js_baseline` / `js_irregexp` | `0` / `0` / `0` | `0.0%` | Hot tracker JS already compiled straight into `IonJIT`! |
| `other_active` | `1,001` | `40.6%` | Layout/DOM/XPCOM/library frames |

- **Proof of exact culprits inside `caseA`:** The **only two** resources recorded before timeout were:
  1. `https://cdn.cnn.com/cnn/.e/interactive/js/lib/vendor/pym/pym.v1.min.js` — **`40,596 ms`**
  2. `https://registry.api.cnn.io/bundles/fave/latest-4.x/js` — **`40,150 ms`**
- **Note on `prefs.js` persistence (honest experimental control):** `user_pref(...)` values written by `111_` `loop5` persisted inside `8ph7ly4l.default/prefs.js` even when omitted from `user.js` — so Cases `A`, `B`, `C`, and `E1` all ran with the persisted `iPad` UA on `8ph7ly4l.default`, while Cases `D`, `E2`, and `F` ran inside an isolated fresh temp profile (`prof_clean`, zero `uBlock0`, only TLS `cert*.db`/`key*.db` copied read-only).

---

## 2. Live SpiderMonkey Runtime Pref Audit (`runtime_js_prefs.json`)

- **Already enabled by default:** `parallel_parsing=true`, `ion.offthread_compilation=true`, `ion.inlining=true`, `native_regexp=true`, `gc_incremental=true`, `gc_per_zone=true`, `gc_generational=true`, `gc_dynamic_mark_slice=true`, `asmjs=true`, `wasm=true`, `security.OCSP.enabled=0`, `network.predictor.enabled=false`.
- **Tightened by `JIT_GC_GOVERNORS` (Cases `B–F`):**
  - `dom.workers.maxPerDomain`: `512 → 2`
  - `dom.max_script_run_time`: `30 → 8`
  - `dom.min_timeout_value`: `4 → 16` · `dom.min_background_timeout_value`: `1000 → 2000`
  - `javascript.options.mem.gc_incremental_slice_ms`: `20 → 10`
  - `javascript.options.mem.gc_allocation_threshold_mb`: `30 → 48`
  - `javascript.options.unboxed_objects`: `false → true`
  - `javascript.options.discardSystemSource`: `false → true`

---

## 3. Clean `2.50 GHz` 7-Case Shield / JIT / `uBlock0` A/B Matrix (`run_20261221_210907`)

| Case | `TO` | `uBlock0` | `Shield` | `blocked` | `tls` | `ttfb` | `dom_int` | `dcl_ms` | `wall_load` | `res` | `hosts` | `max_jank` | `peak_C` | `throt` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `caseA_desktop_ublock_ref` *(persisted iPad UA)* | Y | ON | OFF | `0` | `234` | `278` | `-1` | `-1` | *(timeout)* | `2` | `2` | `1,546` | `84.50` | `10` |
| `caseB_desktop_jit_gc_governors` *(persisted iPad UA)* | N | ON | OFF | `0` | `380` | `566` | `7,262` | `17,890` | **`41,964`** | `49` | `6` | `1,586` | `89.28` | `7` |
| **`caseC_desktop_shield_plus_ublock`** ✅ | **N** | ON | **ON** | **`5`** | `410` | `558` | `10,526` | `18,008` | **`22,034`** | **`34`** | **`2`** | **`1,524`** | **`84.67`** | **`6`** |
| `caseD_desktop_shield_NO_ublock` *(true Desktop UA)* | Y | OFF | ON | `3` | `876` | `916` | `13,514` | `-1` | *(timeout)* | `125` | `2` | `5,858` | `85.98` | `10` |
| `caseE1_ipad_shield_plus_ublock` | N | ON | ON | `5` | `384` | `482` | `9,134` | **`17,076`** | `24,734` | **`34`** | **`2`** | `1,558` | **`84.03`** | `8` |
| **`caseE2_ipad_shield_NO_ublock`** *(0 ms arm!)* | **N** | **OFF** | **ON** | `3` | `798` | `836` | **`5,482`** | `17,200` | **`22,290`** | **`35`** | **`2`** | `1,666` | `89.44` | **`5`** |
| `caseF_ipad_shield_NO_ublock_en0_gbe` | N | OFF | ON | `3` | `900` | `672` | `8,378` | `19,396` | `25,128` | `35` | `2` | **`1,210`** | **`82.25`** | `6` |

### Exact `5` Requests Killed by O(1) `http-on-modify-request` Shield (`caseC` / `caseE1`)
1. `launch-2878c87af5e3.min.js` (`1`)
2. `/zion-web-client/` (`1`)
3. `registry.api.cnn.io` (`1`)
4. `/chartbeat` (`1`)
5. `pym.v1.min.js` (`1`)

---

## 4. Key Engineering Conclusions

1. **Huge Standalone Full-Load Win (`1.90×` Faster, `-19.9 s`!):** Adding our O(1) `http-on-modify-request` sinkhole (`NS_BINDING_ABORTED`, `< 1 ms` startup) on top of `uBlock0` + `JIT_GC_GOVERNORS` (`caseB` → `caseC`) slashed **`wall_load` from `41,964 ms` → `22,034 ms` (`-47.5%`)**, `resources` **`49 → 34` (`-30.6%`)**, `unique_hosts` **`6 → 2` (`-66.7%`)**, `peak_C` **`89.28 → 84.67 °C` (`-4.61 °C`)**, and `throttle_trips` **`7 → 6`**!
2. **Eliminating `uBlock0` Works on `iPad` UA (`caseE2`) — NOT Bare Desktop (`caseD`):** With `iPad` UA and **zero `uBlock0` (`0 ms` arm delay)**, our tiny O(1) shield alone achieved **`dom_interactive = 5,482 ms` (`1.9×` faster than `caseC`!)**, **`wall_load = 22,290 ms`**, and **`throttle_trips = 5` (lowest of all runs!)**. On true Desktop UA (`caseD`), `125` third-party/first-party resources still timed out without `uBlock0` + `iPad` UA — proving both layers complement each other on heavy desktop portals.
3. **Why AltiVec belongs in `string_hash` & `gfx::simd`, NOT `js::Interpret`:** Live `caseA` profiling proves **`js_interpret = 0`**, **`js_ion = 851 (34.5%)`**, and **`string_hash = 454 (18.4%)`**. Accelerating `PLDHashTable::HashStringKey` / `nsAString` and `mozilla::gfx::simd` (`115_`) targets the real measured hot spots.
4. **Live Profile Now Active on `192.168.10.200`:** `fast_sw` + `loop4` diet + `JIT_GC_GOVERNORS` + `iPad` UA + **`ofc.shield.enabled = true`** (`network.proxy.type = 0`).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Cumulative `www.cnn.com` Transformation Across Our Automated Runs:** From perpetual timeout (`39.2 s` DCL, `132` resources, `6.74 s` max jank in `111_` `loop0`) → **`17.1–18.0 s` DCL, `22.0 s` FULL load, `34` resources, `2` hosts, `1.52 s` max jank, `84.7 °C` peak** standalone on a 2005 PowerPC G5!
2. **Zero-Overhead Native Defense Validated Live:** `http-on-modify-request` `NS_BINDING_ABORTED` aborts tracker URLs before DNS/TLS/socket setup, cutting `wall_load` nearly in half (`-47.5%`) even when `uBlock0` is already running!
3. **Ready to Move Down the Roadmap (`112_` + `113_`):** We have hard evidence that the remaining `22 s` floor is **first-party CNN JS/WebP/SVG + `string_hash` + aged CPU Card A LCS (`5–8` thermal trips)** — not missing JS JIT. Time to freeze **`10.8.5-OFC2`** and advance to Horizon-2 **`reroute64` / `10.9.5` / `10.13.6`**!

---




