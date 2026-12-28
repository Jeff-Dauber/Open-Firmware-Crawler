# 116 — Defensive Browser Architecture Against JS Tracker Wait Storms (`Stream C`)

> **Date:** `2026-12-22`  
> **Companion Tool:** `live_session/ofc_tracker_defense_pack.py` (pure Python 3 stdlib, strictly offline, `--selftest` PASS)  
> **Related Dossiers:** [`95_PowerFox_26_4_1_PPC_Engine_JIT_AltiVec_and_Graphics_Anatomy.md`](95_PowerFox_26_4_1_PPC_Engine_JIT_AltiVec_and_Graphics_Anatomy.md) · [`96_Live_PowerFox_CNN_AB_Benchmark_CoreAudio_Fix_and_Winning_Profile.md`](96_Live_PowerFox_CNN_AB_Benchmark_CoreAudio_Fix_and_Winning_Profile.md) · [`109_Where_We_Are_and_Master_Strategic_Decision_Roadmap.md`](109_Where_We_Are_and_Master_Strategic_Decision_Roadmap.md)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. Strictly offline (zero SSH, zero live target edits).

---

## Project-Goal Significance & High-Impact Takeaways

- **Stop Blocking Trackers With Heavy JS WebExtensions on Single-Threaded `PPC970MP`:** On `PowerFox 52.9.26.4.1`, five third-party tracker scripts (`z.cdp-dev.cnn.com`, `lightning.cnn.com`, `registry.api.cnn.io`, `static.chartbeat.com`, and `cdn.cnn.com/.../pym.v1.min.js`) trigger `35–37 s` wait storms — yet `uBlock0` (`1.16.6.1`) adds a `52.4 MB` SQLite DB, `~5,000 ms` arming delay, and per-request regex evaluation right on the same single-threaded SpiderMonkey main loop.
- **Zero-Overhead Layered Defense Strictly Dominates:** Pairing an **OS `/etc/hosts` sinkhole** (`0.0.0.0`, exact subdomains only, zero browser CPU, protects *every* browser and `curl`) with a lightweight **Gecko `http-on-modify-request` `NS_BINDING_ABORTED` observer** backed by an **O(1) `Object.create(null)` label-suffix map** kills both network wait storms *and* URL-path scripts (`pym.v1.min.js`) in `< 1 ms` startup with zero socket or SQLite overhead.
- **Exact-Subdomain Discipline Protects First-Party Content:** Never block apex `cnn.com` or shared asset CDNs (`www.cnn.com`, `cdn.cnn.com`, `media.cnn.com`, `edition.cnn.com`, `lite.cnn.com`). Host-level tools (`/etc/hosts`, PAC) handle exact tracker subdomains; **URL-path** rules (`cdn.cnn.com/*/pym.v1.min.js`) require Necko request-level interception.

---

## 1. Comparative Matrix — 4 Tracker Defense Layers on `PowerMac11,2`

| Defense Layer | Startup / RAM Overhead | Per-Request Cost | Handles URL Paths? | Scope | Key Operational Trade-Off |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **1. JS WebExtension (`uBlock0 1.16.6.1`)** | **Heavy** (`52.4 MB` SQLite DB, `~5,000 ms` arm) | High (SpiderMonkey JS + regex filters on main loop) | **Yes** | Single browser | Rich cosmetic filtering, but directly competes with page layout & TLS on `PPC970MP`. |
| **2. Gecko Necko `http-on-modify-request` (`NS_BINDING_ABORTED`)** | **Minimal (`< 1 ms`)** | **O(1)** `Object.create(null)` label-suffix lookup; **no socket** | **Yes** (`pym.v1.min.js`) | Single browser | Cleanest browser-native kill switch; requires AutoConfig/observer hook at startup. |
| **3. OS `/etc/hosts` Sinkhole (`0.0.0.0`)** | **Zero** | Zero browser CPU (instant local DNS sinkhole) | **No** (host only) | **System-wide** (all browsers + `curl`) | Reversible via `# BEGIN/END OFC_TRACKER_SHIELD`; **exact-host only** (no wildcards), needs `dscacheutil -flushcache`. |
| **4. Blackhole PAC (`PROXY 127.0.0.1:9`) + `dom.timeout.*` Backpressure** | **Tiny** | O(1) JS PAC lookup; caps runaway timer storms | **Limited** | Browser / system proxy | Fails fast to discard port `9`; pairs well with SpiderMonkey `dom.timeout.*` clamps for heavy pages. |

---

## 2. Exact-Subdomain vs. URL-Path Rules (Why Host Matchers Alone Aren't Enough)

- **Exact Tracker Subdomains (Safe for `/etc/hosts`, PAC, and Necko):**
  - `z.cdp-dev.cnn.com`, `lightning.cnn.com`, `registry.api.cnn.io`, `static.chartbeat.com`, `ping.chartbeat.net`, `b.scorecardresearch.com`, `securepubads.g.doubleclick.net`, etc.
  - **O(1) label-suffix matching** splits `a.b.c` and checks `a.b.c`, `b.c`, `c` in a `set`/`Object.create(null)` — preventing substring false positives like `notdoubleclick.net` and keeping apex `cnn.com` + `www.cnn.com`/`cdn.cnn.com`/`media.cnn.com`/`lite.cnn.com` 100% reachable.
- **URL-Path Rule (Necko Only):**
  - `cdn.cnn.com/.../pym.v1.min.js` shares its hostname with legitimate CNN JS/CSS/images. Blocking `cdn.cnn.com` in `/etc/hosts` would break page rendering; blocking it strictly via `http-on-modify-request` path rule cancels only the offending embed script.

---

## 3. Offline Generator Usage (`live_session/ofc_tracker_defense_pack.py`)

```sh
python live_session/ofc_tracker_defense_pack.py --selftest
python live_session/ofc_tracker_defense_pack.py --emit-hosts            # /etc/hosts block (BEGIN/END markers)
python live_session/ofc_tracker_defense_pack.py --emit-pac              # PROXY 127.0.0.1:9 blackhole PAC
python live_session/ofc_tracker_defense_pack.py --emit-autoconfig-rules # O(1) Object.create(null) JS map
```

