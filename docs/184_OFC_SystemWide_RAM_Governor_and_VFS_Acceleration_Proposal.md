# 184 — Proposal: System-Wide RAM Governor & VFS Acceleration (`com.ofc.memgovernor`)

**Date:** `2026-12-24`  
**Status:** **REVISED — 4/4 ARCHITECTURE TEAM REVIEWS INTEGRATED** *(Ready for Live Baseline A/B & Implementation)*  
**Target Platforms:** Universal across `Mac OS X 10.8.5-OFC1` (`PowerMac11,2` `6.0–8.0 GB` G5 Quad, `PowerMac12,1` `1.5–2.0 GB` iMac G5, `PowerMac7,3` Dual G5), designed to carry forward to `10.9.5` / `10.11.6`  
**Cross-References:** [132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md](quad_5_2_7f1/132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md) | [160_Original_Apple_OS_On_PPC970MP_Max_Ceiling.md](160_Original_Apple_OS_On_PPC970MP_Max_Ceiling.md) | [176_OFC_Net_Clean_Retake_CardB_Affinity_10s_CNN_Trace_and_Seamless_Long_Video_Fix.md](176_OFC_Net_Clean_Retake_CardB_Affinity_10s_CNN_Trace_and_Seamless_Long_Video_Fix.md) | [181_OFC_BIOS_v2_1_5_Regression_Postmortem_6GB_Golden_U4_and_MultiTarget_Phase0.md](181_OFC_BIOS_v2_1_5_Regression_Postmortem_6GB_Golden_U4_and_MultiTarget_Phase0.md)

---

## 1. Empirical Baseline & Problem Statement

With `PowerMac11,2` upgraded to **`6,144 MB` (`6.000 GB`)** usable DDR2 RAM (`hw.memsize = 6,442,450,944`, `hw.physmem = 2,147,483,648` 32-bit clamp), our captured `W25–W26` telemetry shows we are **not swap-bound** — we are **disk-latency, barrier-flush, and metadata-bound** over unqueued `AppleK2SATA` (`SATA-I 1.5 Gbps`, `~125–135 MB/s`, zero NCQ) even on an enterprise SSD (`INTEL SSDSC2KB019T7`):

| Signal / Capture | Measured Value | Engineering Implication |
| :--- | :--- | :--- |
| **`TASK_EVENTS_INFO` `pageins`** (`w25_iter1`, `w26_retake_clean`, `w26_card_b_affinity`) | **`0`** (both parent & content) | Zero VM paging/swap pressure; `~3.0–3.5 GB` DDR2 sits idle during active browsing. |
| **Combined `OFC-Net` Peak RSS** | **`948–988 MB`** (`274.5 MB` parent + `673.7–714.0 MB` content on CNN; `~446 MB` on `:4255/stream`) | Single `ppc32` process cannot exceed `~3.5 GB` VA, leaving multi-GB headroom for OS caches & `e10s` workers. |
| **`syscalls_unix` / 15s (`Suite D`)** | **`34,212–78,408`** (`2,280–5,227/s`) | Heavy small-I/O & `cache2` / SQLite churn despite zero page-ins. |
| **Top Parent Wait Stacks (`w26_retake_clean`, `5 ms` Mach v2)** | `indexedDB::ConnectionPool` (**`445`**), `DOMStorageDBThread` (**`156`**) | Web-storage SQLite `fcntl(F_FULLFSYNC)` stalls block on physical `ATA FLUSH CACHE EXT`. |
| **Current `10.8.5-OFC1` `reroute64` env** (`ofc_ml_10_8_5_ofc1_provisioner.py:601-622`) | `REROUTE_GL_NO_DCBZ=1`, `REROUTE_CAREFUL=7`, **`X64_PCACHE_SYNC=1`**, `CI_DEFAULT_OPENCL_USAGE=0` | `X64_PCACHE_SYNC=1` is set in **both** `/usr/libexec/reroute/environment` and `/etc/launchd.conf`, forcing synchronous disk flushes of translated `x86_64` code caches! |
| **`BootCache.kext` Verbose Boot Log** | `BootCacheControl: could not unlink playlist (null): Unknown error: -1` | No sequential boot/login pre-fetch playlist active on `disk0s4`. |
| **Missing `dyld_shared_cache_ppc`** | `x86_64` cache exists; native `ppc32` has none | Cold launches of `XUL` (`~80+ MB`), `CoreGraphics`, `AudioToolbox`, and `/usr/local/ofc/lib/*.dylib` fault in 4 KB pages randomly over `AppleK2SATA`. |
| **Benchmark Harness Disk Noise** (`ofc_net_regression_bench.py:242-252`) | Always passes **`-purgecaches`**; `--trace-audio` leaves **`MOZ_DUMP_AUDIO=1` + `sync` log** active across CNN/Reddit/YT (`104 → 17` `.wav` files) | Inflates cold-start & media-storm disk I/O during regression tests. |

**Design Goal:** Instead of brittle per-app tweaks, intercept at the **four shared OS choke points** — (1) XNU/VFS, (2) `PID 1` `launchd` + `reroute64` environment, (3) Shared Page Cache / UBC, and (4) App-Bundle Hardware Defaults — via a single hardware-adaptive daemon (**`com.ofc.memgovernor`**) so **every** `ppc32`, `i386`, and `x86_64` (`reroute64`) process benefits automatically on one universal DMG.

---

## 2. Hardware-Auto-Scaling Memory Tiers (`com.ofc.memgovernor`)

Computed dynamically at every boot from `sysctl -n hw.memsize`, `sysctl -n hw.ncpu`, and optional NVRAM override `ofc-mem-profile` (`auto` | `stock-disk` | `turbo-ram`):

| Parameter | Tier 0 (`< 2.5 GB`)<br>*iMac G4 / 1.5–2 GB iMac G5* | Tier 1 (`2.5–4.5 GB`)<br>*4 GB Dual G5 / Base Quad* | Tier 2 (`>= 4.5 GB`)<br>*6.0–8.0 GB G5 Quad* |
| :--- | :---: | :---: | :---: |
| Hidden `ram://` volume (`/private/var/run/ofc_ram`, `nobrowse`) | `0 MB` (disabled) | `384 MB` | **`1,024–1,280 MB`** |
| Root `mount -u -o noatime /` | **ON** | **ON** | **ON** |
| XNU `F_FULLFSYNC` coalescing gate (`securityd` exempt) | **ON** | **ON** | **ON** |
| `kern.maxvnodes` target (`zone_map`-guarded) | Stock | `~60,000` | **`~90,000`** |
| `X64_PCACHE_DIR` | Stock disk | `ofc_ram/x64_pcache` | **`ofc_ram/x64_pcache`** |
| `X64_PCACHE_MAX_MB` / `X64_PCACHE_SYNC` | Stock / `1` | `192` / `0` *(verify!)* | **`384` / `0` *(verify!)*** |
| Working-set pre-warm (UBC / `mmap`+`mlock`) | Off | Sequential read only (`0` lock) | **`~128–192 MB` pinned** (auto-unpin `< 768 MB` free) |
| `OFC-Net` `dom.ipc.processCount` | `1` | `2` | **`4`** |
| `OFC-Net` `browser.cache.disk.enable` | `true` (bounded) | `false` (or RAM disk) | **`false`** |
| `OFC-Net` `browser.cache.memory.capacity` | `65536` (`64 MB`) | `196608` (`192 MB`) | **`327680` (`320 MB`)** |
| `OFC-Net` `image.mem.surfacecache.max_size_kb` | `32768` (`32 MB`) | `65536` (`64 MB`) | **`131072` (`128 MB`)** |

---

## 3. The 5 System-Wide Integration Choke Points

```mermaid
flowchart TD
    BOOT["Boot / Login: com.ofc.memgovernor\nReads hw.memsize, hw.ncpu, NVRAM ofc-mem-profile"] --> TIER{"RAM Tier\n(<2.5G | 2.5-4.5G | >=4.5G)"}
    TIER -->|"All Tiers (0 MB RAM)"| VFS["1. XNU & VFS Choke Point\n• mount -u -o noatime /\n• F_FULLFSYNC (51) -> VNOP_FSYNC gate\n• zone_map-safe kern.maxvnodes\n• BootCache.playlist repair"]
    TIER -->|">= 4.5 GB: 1.0-1.25 GB ram://\n(/private/var/run/ofc_ram, nobrowse)"| RAM["2. PID 1 launchd + reroute64 Overlay\n• Update /usr/libexec/reroute/environment & launchd env\n• X64_PCACHE_DIR + X64_PCACHE_MAX_MB=384\n• Drop X64_PCACHE_SYNC=1 + enable X64_CGS_CACHE=1\n• Volatile /tmp/ofc_* + shutdown tar persist"]
    TIER -->|">= 4.5 GB + idle load"| WARM["3. Pressure-Aware Page-Cache Pre-Warmer\n• Sequential 128 KB reads (125 MB/s)\n  reroute64, CoreGraphics, libavcodec, XUL\n• Auto-evict if free+inactive < 768 MB"]
    TIER -->|"All Tiers"| BUNDLE["4. Zero-Profile Bundle Defaults\n• Write OFC-Net .../defaults/pref/99-ofc-hardware-tier.js\n• Isolate bench -purgecaches & MOZ_DUMP_AUDIO"]
    TIER -->|"All Tiers"| CTRL["5. Master Switch & Telemetry\n• NVRAM ofc-mem-profile = auto | stock-disk | turbo-ram\n• ofc-memgovernor --off + /var/run/ofc_mem_tier.json"]
```

### Layer 1 — XNU VFS & `fcntl(F_FULLFSYNC)` Boundary
- **`noatime` on `/`:** `mount -u -o noatime /` stops catalog B-tree timestamp updates & journal writes on every icon, font, `.nib`, and `.dylib` read.
- **Global `F_FULLFSYNC` (`cmd=51`) coalescing:** Intercepts `fcntl(fd, F_FULLFSYNC)` (issued by `/usr/lib/libsqlite3.dylib`, `libmozsqlite3`, Cocoa CoreData, `cookied`, etc.) and downgrades to HFS+-journaled `VNOP_FSYNC` (preserving real `F_FULLFSYNC` for `securityd`/Keychain and explicit opt-out paths).
  - *Implementation options to evaluate:* (a) loadable `PPC32` kext hooking `fcntl` / `VNOP_FSYNC` vs (b) minimal `mach_kernel` patch alongside `sAutounloadEnabled` (`0x546BFC` / `0x546CA8`) vs (c) `DYLD_INSERT_LIBRARIES` interpose shim (note: static/translated SQLite caveat!).
- **`kern.maxvnodes` scaling:** Raise above 32-bit XNU's conservative `hw.physmem`-based default *only* after checking `zone_map` headroom via `zprint`.
- **`BootCache.kext` repair:** Fix the `(null)` playlist error so boot/login blocks read sequentially.

### Layer 2 — `PID 1` `launchd` + `reroute64` + Hidden `ram://` Volume
- Mount hidden (`nobrowse`) HFS+ RAM disk at `/private/var/run/ofc_ram` via `hdiutil attach -nomount ram://<sectors>` + `newfs_hfs` + `mount_hfs -o nobrowse,noatime`.
- Set `X64_PCACHE_DIR=/private/var/run/ofc_ram/x64_pcache`, `X64_PCACHE_MAX_MB=384`, drop `X64_PCACHE_SYNC=1`, and test `X64_CGS_CACHE=1` across **both** `/usr/libexec/reroute/environment` and `launchd` global env (`launchctl setenv`).
- Redirect volatile `/private/tmp/ofc_*` scratch (e.g., `ofc_yt_bridge.py` `cookies.sqlite` temp copy, optional audio dumps).
- **Persistence:** On clean `SIGTERM` shutdown, archive `x64_pcache` to a single contiguous `/private/var/db/ofc_pcache.tar`; stream back sequentially at boot (`< 0.5s` @ `125 MB/s`). Never rely on random writes surviving hard reset.

### Layer 3 — Pressure-Aware Working-Set Pre-Warmer
- Once `loadavg < 1.0` and `free + inactive RAM > 2.0 GB`, sequentially read (`128 KB` buffer) `reroute64`, `CoreGraphics`, `AudioToolbox`, `/usr/local/ofc/lib/*.dylib`, and `OFC-Net`'s `XUL` into XNU's Unified Buffer Cache.
- Optional `mmap` + `mlock` pinning of `128–192 MB` hottest pages, automatically `munlock`ing if free RAM drops below `768 MB`.

### Layer 4 — Zero-Profile App-Bundle Defaults & Benchmark Hygiene
- Dynamically generate `/Applications/OFC-Net.app/Contents/Resources/defaults/pref/99-ofc-hardware-tier.js` from `hw.memsize` / `hw.ncpu` so every macOS account and fresh profile inherits optimal tier settings (and adapts if DIMMs are swapped).
- Remove global `-purgecaches` and scope `MOZ_DUMP_AUDIO=1` strictly to Suite A in `ofc_net_regression_bench.py` (with an explicit `--cold-purge` A/B flag).

### Layer 5 — Unified Master Switch, Safe Rollback & Telemetry
- Controlled by `OFC-BIOS` NVRAM `ofc-mem-profile` (`auto` | `stock-disk` | `turbo-ram`) or `sudo /usr/local/ofc/ofc_memgovernor --off` (re-enables disk fallback, unmounts RAM disk safely on next boot).
- Publishes `/var/run/ofc_mem_tier.json` for `OFC-Companion` + Mission Control telemetry.

---

## 4. Open Questions for Architecture Team Review

Please review **strictly read-only** (zero edits, zero `192.168.10.200` / SSH / UDP access) and critique from your own project experience:

1. **XNU `ppc32` `ram://` Accounting & `zone_map` Safety:** On `xnu-ml-ppc-kt` (`hw.memsize=6 GB`, `hw.physmem=2 GB`), does a `1.0–1.25 GB` `hdiutil ram://` (`IOHDIXController`) allocate from **high physical RAM** cleanly, or does it consume precious 32-bit `kernel_map`/`kalloc` VA and risk panicking the kernel? What about `kern.maxvnodes = 90000`?
2. **`F_FULLFSYNC` Strategy:** Loadable `PPC32` kext vs `mach_kernel` binary patch vs `DYLD_INSERT_LIBRARIES` interpose (`libreroute_tls.dylib` precedent) — which is safest, cleanest, and easiest to carry across `10.8.5` → `10.9.5` → `10.11.6`?
3. **`reroute64` `X64_PCACHE_SYNC=0` Safety:** Based on `131_`/`132_` disassembly of `reroute64`, is `X64_PCACHE_SYNC=1` protecting **multi-process `pcache` write corruption**, or is it strictly a `fsync` durability / `PPC970MP` cross-socket coherency guard (note `REROUTE_CAREFUL=7`!)? Does `/usr/libexec/reroute/environment` take precedence over `launchctl setenv`?
4. **Boot-Order & `launchd` Race Conditions:** `WindowServer` and early `x86_64` daemons start before `RunAtLoad` LaunchDaemons finish `hdiutil attach` + `newfs_hfs`! How should `ofc_ram` + `launchctl setenv` be sequenced (`rc.local`? early `StartupItem`? `launchd` wait?), and should `X64_PCACHE_DIR` fall back cleanly if absent?
5. **UXP `defaults/pref/` Load Order & Sticky `prefs.js` Trap:** Does UXP load `defaults/pref/*.js` in reverse-alpha (`Z→A`) or `A→Z` order (i.e. `99-` vs `00-`), and will `prefs.js` `user_pref()` entries override it unless locked or stripped from the community image?
6. **Pre-Warmer `mlock` vs `UBC` & `ppc64` Helper Opportunity:** Is `mlock` in a `ppc32` daemon risky (VA + `RLIMIT_MEMLOCK` + kernel wired-page pressure), or is pure sequential `read()` into UBC (or a `ppc64` helper) strictly better?
7. **`BootCache.kext` on `10.8.5-OFC1` (`disk0s4` APM):** Why does `BootCacheControl` log `could not unlink playlist (null): Unknown error: -1` — is it worth fixing or intentionally dormant/unsupported on `xnu-ml-ppc-kt`?
8. **Blindspots From Your Lane:** Any *other* major disk/RAM/cache bottleneck on `10.8.5-OFC1`, `<THIRD_PARTY_GAME>`/Wine/XQuartz, `CoreGraphics`, `AudioToolbox`, `VDA`, or `OFC-Net` that this proposal missed?

---

## 5. Architecture Team Review Synthesis (4/4 Reviewers, Read-Only Verified)

All 4 independent specialists returned **`Approve with Required Changes`** — endorsing the core diagnosis (`0` pageins, `F_FULLFSYNC` barrier stalls on unqueued `SATA-I`, `X64_PCACHE_SYNC=1`, missing `dyld_shared_cache_ppc`, and benchmark I/O noise) while catching **10 concrete traps/bugs** directly from local disassembly and source:

| Reviewer | Lane | Verdict | Top Verified Catches & Contributions |
| :--- | :--- | :---: | :--- |
| **`79feac85`** | Rust PPC32-Darwin / Cross-OS | `Approve w/ Changes` | Avoid `mach_kernel` patch for `F_FULLFSYNC` (breaks on `10.9.5`/`10.11.6`); drop `mlock()` for pure sequential UBC `read()`; keep `/etc/ofc_mem_profile` primary (NVRAM optional read-only override); build `ofc_memgovernor` as tiny native `ppc32` C binary (`-O2 -mcpu=7450 -mtune=970 -maltivec`, patched `ld64-253.9`); checksum + atomic rename for `ofc_pcache.tar`. |
| **`f2dfba30`** | Toolchain / `reroute64` / `OFC-Net` | `Approve w/ Changes` | **Caught 2 silent-breakers:** (1) UXP `defaults/pref/*.js` sorts **`Z → A`** (`Preferences.cpp:1054-1136`), so `99-` gets overridden by `basilisk.js` → must use `00-`; (2) `reroute64` matches literal 17-byte **`'X64_PCACHE_SYNC=1'`** (`132a:5937`) — `=0` is ignored! Also keep `browser.cache.disk.enable=false` (faster than `cache2` on RAM disk), avoid `DYLD_INSERT_LIBRARIES` collision with `libreroute_tls.dylib`, defer `BootCache`. |
| **`b68b9b41`** | Darwin ABI / `xnu-ml-ppc-kt` | `Approve w/ Changes` | **`kern.maxvnodes=90000` risks 32-bit `zone_map` exhaustion** (`~90–135 MB` kalloc) → cap at **`~49,152`** gated on `zprint`; start Tier 2 `ram://` at **`512–640 MB`** before scaling up; verify `*(0x001c1070)` xrefs in `reroute64`; mount `ofc_ram` synchronously *before* `loginwindow`; add `PRAGMA temp_store=MEMORY` + `synchronous=NORMAL` in `OFC-Net` SQLite; defer `BootCache`. |
| **`648f40f0`** | Layer 0 `10.8.5-OFC1` Partner | `Approve w/ Changes` | **Caught 4 more real bugs:** (1) `OFC-Net` defaults dir is **`Contents/Resources/browser/defaults/preferences/`** (not `defaults/pref/`), `ofc_net_prepare_clean_profile.sh` writes overriding `user.js`, and Tier 0 must pair `processCount=1` with `browser.tabs.remote.autostart=false`; (2) **`X64_CGS_CACHE=1` is a no-op** (`132a:61601`, already ON unless `"off"`!), `reroute64` reads **`/var/db/reroute64.conf`** (`132a:5223`), and `X64_PCACHE_SYNC=1` also lives in `build_ofc_ml_10_8_5_community_dmg.py:376,384` + `ofc_ml_10_8_5_ofc1_provisioner.py:1416`; (3) `ofc_yt_bridge.py` `ofc_aud_*` (`512 MB` max, `ofc_vid_*` is dead code) uses `TMPDIR` — keep global `TMPDIR` & `ofc_aud_*` **off** `ofc_ram`; (4) **`384 MB` tar @ `125 MB/s` = `~3.1 s`**, not `< 0.5 s`! Also gate pre-warm on `not reduced` + `max_cpu_c < 64.0 °C` + `coreaudio gone == 0`, add `i386` `<THIRD_PARTY_GAME>.cache`, fix `ofc_net_regression_bench.py` multi-content aggregation, and replace `ioreg` fork/exec in `ofc_thermal_guard.py` with direct `IOKit`. |

### Key Unanimous Consensus (Locked for v1)
1. **Pure sequential `128 KB` UBC `read()` pre-warmer (`nice 20`, ZERO `mlock()`)** on all tiers — gated on `not reduced`, `max_cpu_c < 64.0 °C`, and `coreaudio gone == 0`. Never chase a custom `dyld_shared_cache_ppc`.
2. **Delete/unset `X64_PCACHE_SYNC=1`** from **all 4 sites** (`/usr/libexec/reroute/environment`, `/etc/launchd.conf`, `/var/db/reroute64.conf`, plus both DMG/provisioner builders) — never rely on `=0`. Drop the `X64_CGS_CACHE=1` no-op, and keep `REROUTE_CAREFUL=7` (never use `build_reroute64_tuning_and_sse4_cave.py`'s `=0` spinloop!).
3. **Fix `OFC-Net` hardware-tier pref path & overrides:** write **`Contents/Resources/browser/defaults/preferences/00-ofc-hardware-tier.js`** (NOT `99-`, NOT `defaults/pref/`, and do NOT edit `basilisk.js` so `check_w17_binary_gate.py`'s `65536` check stays green); strip conflicting `user_pref()` overrides from `ofc_net_prepare_clean_profile.sh`; pair Tier 0 `dom.ipc.processCount=1` with `browser.tabs.remote.autostart=false`.
4. **Use `/usr/bin/hdid -nomount ram://<sectors>` + `/sbin/newfs_hfs` (NO `-J` journal!) + `chmod` + `.metadata_never_index`**, keeping global `TMPDIR` and `ofc_yt_bridge.py`'s `ofc_aud_*` (`512 MB`) **off** `ofc_ram` (redirect only `x64_pcache`, `<THIRD_PARTY_GAME>.cache`, and tiny `ofc_ck_*` exports).
5. **Conservative v1 Tier 2 sizing:** **`512–640 MB` `ram://`**, **`kern.maxvnodes ~49,152`** (gated on `zprint`), **`dom.ipc.processCount = 2`** (A/B vs `4` once multi-content RSS is tracked — remember `surfacecache = 128 MB` is **per content process**!), and **`browser.cache.disk.enable = false`** (avoid `cache2` syscall churn).
6. **Defer `BootCache.kext`** `(null)` playlist repair; fix `ofc_net_regression_bench.py` (`-purgecaches`, `MOZ_DUMP_AUDIO=1` + `...sync` scoping, multi-content `get_procs()` / `len(contents)` / `97R`) **first** so before/after gains are cleanly attributed.
7. **Primary config in `/etc/ofc_mem_profile`** (NVRAM `ofc-mem-profile` optional read-only rescue override only); atomic checksummed `ofc_pcache.tar` save/restore (`~3.1 s` realistic @ `384 MB`). Build `ofc_memgovernor` as a tiny native `ppc32` C binary (`-O2 -mcpu=7450 -mtune=970 -maltivec`) and wire health checks into `ofc_osx_system_accelerator.py`.

### One Open Design Decision for User Greenlight (`F_FULLFSYNC` Layer)
Reviewers split cleanly on **how** to coalesce `F_FULLFSYNC` (`cmd=51`):
- **Option A (`79feac85` + `b68b9b41` — Recommended for v1):** **App-level SQLite `PRAGMA synchronous=NORMAL` + `temp_store=MEMORY` inside `OFC-Net`** (zero kernel risk, kills the measured `indexedDB 445` + `DOMStorage 156` waits immediately) — optionally paired later with a scoped `libofc_fsync.dylib` interpose strictly for opt-in native `ppc32` apps.
- **Option B (`f2dfba30` + `648f40f0` — Caution on global `DYLD_INSERT_LIBRARIES`):** Never inject a global `DYLD_INSERT_LIBRARIES` (collides with `reroute64`'s `libreroute_tls.dylib` and `onlink_launcher.m`'s `ofc_appledri_swap.dylib` / `unsetenv`). If truly *system-wide* `F_FULLFSYNC` coalescing is desired beyond `OFC-Net`, build a narrow, opt-in **`PPC32` kext** gated per kernel version (exempting `securityd`/Keychain), **not** a fragile `mach_kernel` binary patch.

### Revised Phased Rollout Plan
1. **Phase 0 (Zero-Risk Clean Baseline):** Fix `ofc_net_regression_bench.py` (`-purgecaches`, `MOZ_DUMP_AUDIO`/`sync` scoping, multi-content tracking) and capture a clean `6.0 GB` baseline.
2. **Phase 1 (Safe Immediate Wins):** `noatime` on `/`, `OFC-Net` `00-ofc-hardware-tier.js` (`browser/defaults/preferences/`, `disk.enable=false`, SQLite `synchronous=NORMAL` + `temp_store=MEMORY`), UBC-only sequential `read()` pre-warmer, and direct `IOKit` `IOHWSensor` reads inside `ofc_thermal_guard.py`.
3. **Phase 2 (Live A/B Verified `ram://` + `reroute64`):** Live `zprint` + `vm_stat` test with `512–640 MB` `ofc_ram` + `kern.maxvnodes ~49,152`; confirm `*(0x001c1070)` runtime safety in `reroute64` before removing `X64_PCACHE_SYNC=1` across all 4 sites; mount before `loginwindow` with disk fallback + checksummed `ofc_pcache.tar` + `<THIRD_PARTY_GAME>.cache`.
4. **Phase 3 (Optional Kernel Gate):** Only if `F_FULLFSYNC` still stalls non-browser apps in live profiling, add a version-gated `PPC32` kext (exempting `securityd`).
