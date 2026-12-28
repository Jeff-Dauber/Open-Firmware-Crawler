# 203 — `10.8.5 OFC (v2 RC1)` Pre-QA Gap Closure, Sanitized GitHub Exporter, DMG Builder Sync & Target Readiness

**Date:** 2026-12-26  
**Target:** Power Mac G5 Quad (`PowerMac11,2`, `6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC1`)  
**Status:** **READY & HELD FOR FINAL QA** *(no `git push`, no reboot, no 20-min DMG conversion run yet)*

---

## 1. Gaps Closed in This Pre-QA Pass

1. **YouTube `#ofc-direct-video` Full-Width CSS Fix (`patches/ofc_net/youtube-video-first.user.js` + repacked `browser/omni.ja`):**
   - Root cause: `#movie_player` uses `display: flex`, pushing `position: relative; margin: auto` `#ofc-direct-video` into the right half (`x=633, w=633×356`).
   - Fix: Set `position: absolute; left: 0; top: 0; right: 0; bottom: 0; width: 100%; height: 100%; max-width: 100%; max-height: 100%; object-fit: contain; margin: 0;` in both initial `cssText` and `applyContainerDims` (`!important`).
   - Repacked uncompressed store-mode `browser/omni.ja` (`1,139/1,139` entries stored, `0` compressed), deployed to `/Applications/OFC-Net.app`, and visually verified in `yt_ofc_v2282_fullwidth_fix.jpg` — centered, full-width, crisp playback with tab-bar speaker icon active, Card A `69°C`, and warm `3.5 MB` `startupCache.4.big` preserved.

2. **`ofc_memgovernor.py v2.1.2` SQLite Pref Scrub (`tools/ofc_memgovernor.py`):**
   - Added `"toolkit.storage.synchronous"` to `SCRUB_EXACT_KEYS` so stale `prefs.js` overrides cannot re-enable blocking `_fsync$UNIX2003` barriers.
   - Deployed to `/usr/local/ofc/ofc_memgovernor.py` and applied live (`test_ofc_memgovernor.py` **`6/6 PASS`**).

3. **Mission Control `v2.4` UI Layout Clipping Fixes (`live_session/live_of_window.py`):**
   - Packed `Attach Telnet :23` and `▸ Show Console Mirror` (`side=tk.RIGHT`) *before* the expanding header label so Tkinter never clips button text at narrow widths.
   - Converted `Target Services Matrix` from a single overflowing row to a responsive **2×3 `grid`** (`weight=1, uniform="svc_col"`).
   - Widened `Live Target Profile` display slices from `[:36]`/`[:26]` to `[:48]`/`[:38]` so `BootDev` and `Uptime` stop truncating mid-word.
   - Verified via `python live_session/live_of_window.py --selftest` (**`100% PASS`**).

4. **Sanitized Public GitHub Exporter (`tools/export_public_github.py v2.0.0` + `tools/test_export_public_github.py`):**
   - Implements the allowlist-only orphan export from `166_GitHub_Public_Release_Repo_and_Branch_Plan.md`.
   - Deterministically scrubs local host paths, `file:///` URIs, agent cache paths, SSH key names, and board-unique serials/MLBs/MACs (`00:14:51:XX:XX:f2/f3`).
   - Hard-fails on secrets, personal emails, forbidden binary extensions (`.dmg`, `.bin`, `.rom`, `.kext`, `.pdf`, `.pt`, `.dylib`, `.tar.gz`, `.zip`, etc.), files `> 2 MB`, or missing legal docs.
   - Verified via `test_export_public_github.py` (**`PASS`**) and `--dry-run`: **`367` files, `6,520,281 B` (`6.22 MB`), `0` violations, `SHA256SUMS.txt` generated**.

5. **Release Manifest & 1-Shot Community DMG Builder Sync:**
   - Updated [config/ofc_release_manifest.json](../sdk/ofc_release_manifest.json): `ofc_net` → `v2.28.2`, `ofc_yt_bridge` → `v2.2.2`, `ofc_memgovernor` → `v2.1.2`, `ofc_card_affinity_balancer` → live verified, added `ofc_github_exporter` (`v2.0.0`) & `ofc_applepushserviced_disabled`.
   - Upgraded `live_session/build_ofc_ml_10_8_5_community_dmg.py`:
     - Bundles `OFC_QUICKSTART_GUIDE.md` in `/Users/Shared/` and `/Users/Shared/OFC Tools/`.
     - Builds and bundles portable **`OFC-Host-Mission-Control-v2.4.zip`** in `/Users/Shared/OFC Tools/Mission Control/`.
     - Stages `*.fth` + `/ofc_boot.fth` / `/ofc_bios.fth` aliases at partition root (`hd:N,\ofc_boot.fth` works 1-shot).
     - Removes respawn-looping `com.ofc.applepushserviced.plist` if present.
     - Uses SSD disk-backed shadow (`/private/var/tmp/ofc2_rc1_community.shadow`) instead of `512 MB` RAM shadow and `ditto`s live Darwin 12 apps (`OFC-Net.app v2.28.2`, `OFC-Vidplay.app`, `VideoDecodeAcceleration.framework`, `Mail.app 6.6`, `TISwitcher.app` if present).
   - Verified via `--selftest`: **`ALL GATES PASS (70 community payload files verified, zero lab leaks, zero X64_PCACHE_SYNC, CA bundle=223646 B)`**.

---

## 2. Live G5 Quad (`192.168.10.200`) Pre-QA Readiness Snapshot

| Component | Live Verified State |
|---|---|
| **`OFC-Net.app`** | **`v2.28.2`** (G5 `-O3`, store-mode `omni.ja` + `browser/omni.ja`, full-width `#ofc-direct-video` CSS, warm `3.5 MB` `startupCache.4.big`, `uBlock0 1.16.6.1` active, `0` stray instances) |
| **`OFC-Companion.app`** | **`v2.1.1`** running in Aqua (`:4250/status` OK, `mc_connected: true`, `mc_version: "v2.4"`, `ofc_bios_version: "OFC-BIOS v2.2.0"`) |
| **`OFC-Vidplay.app` / `Mail.app` / `<THIRD_PARTY_GAME>`** | Present (`Mail.app = 6.6`, `OFC-Vidplay.app`, `<THIRD_PARTY_GAME>`) |
| **Root BIOS & Vault** | **`100%` SHA-256 match** vs repo (`ofc_boot.fth`/`ofc_bios.fth`/`ofc_bios_v2.fth` = `3fa5cdb6e8a07232`, `ofc_bios_readme.fth` = `848fe7bd938a1bd8`, all siblings verified); `/ofc_dumps.vault` = `16 MB` |
| **`/Users/Shared/OFC Tools` (`~/Desktop/OFC Tools`)** | Fully synced (`Dec 27 00:42`, **zero `1969` mtimes**), includes `OFC_QUICKSTART_GUIDE.md` (also at `/OFC_QUICKSTART_GUIDE.md`), `README_OFC_TOOLS.md`, `BIOS/`, `Target Scripts/`, `UI-Invoked Helpers/`, `Debug & Diagnostics/`, `Apps & Visuals/`, `UNTESTED/`, and `Mission Control/OFC-Host-Mission-Control-v2.4.zip` (`138,545 B`) |
| **LaunchDaemons & Agents** | `com.ofc.thermalguard` (`PID 120`, SHA-1 `72445b1e...` exact match), `com.ofc.cardaffinity` (`PID 50181`, native PPC Python 2.6, `Disabled=false`), `org.ofc.ytbridge` (`v2.2.2`, `idle`, `41 MB` cached `aqz-KE-bpKQ` MP4), `com.ofc.memgovernor` (`v2.1.2`), `com.ofc.icloudpref`, `com.ofc.nosleep`, `com.ofc.netssh`; **`com.ofc.applepushserviced` disabled (`0` `apsd`)** |
| **Thermals & Cleanliness** | `CPU A0 = 73.97°C`, `CPU A1 = 73.53°C`, `CPU B0 = 40.89°C`, `CPU B1 = 44.06°C`; `0` stray browsers; temp screenshots/logs removed |

*Note:* Base image `/Volumes/G5Quad/private/var/tmp/ML-PPC-alpha-r3c.dmg` (`5.2 GB`) is present and ready whenever you want to run `python live_session/build_ofc_ml_10_8_5_community_dmg.py --build-live` post-QA. Also note `TISwitcher.app` was not found at `/System/Library/CoreServices/TISwitcher.app` on the live image (optional; builder guards with `os.path.exists`).

---

## 3. Holding Points (Awaiting User Approval After QA)
- Do **not** run `--build-live` (20-min `5.5 GB` DMG build) until QA signs off.
- Do **not** push to private remote (`origin`) or public GitHub (`Jeff-Dauber/Open-Firmware-Crawler`) until approved.
- Hardware follow-up remains open: check pump harness wire count (`4` vs `8` wires) / read-only I2C `0x30` probe for CPU A/B thermal imbalance (`ΔT ~33°C`).
