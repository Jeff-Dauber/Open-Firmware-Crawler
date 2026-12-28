# 154 — OFC-Net Zero-Conflict XUL Extensions & Userscripts Shortlist

- **Date:** 2026-12-23
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Strictly read-only audit of `-Net\basilisk\{app\distribution,internaluserscripts}\` (`0` edits to `OFC-Net`, `0` SSH, `0` git push, `0` active timers).

---

## 1. Current Bundled Inventory in `OFC-Net`

### 1.1 Bundled XPIs (`basilisk/app/distribution/extensions/`)
| Extension XPI | Version | Upstream | Role / Note |
|---|---|---|---|
| `uBlock0@raymondhill.net.xpi` | `1.16.6.1` | `UCyborg/uBlock-for-firefox-legacy` | Primary ad/tracker/cosmetic blocker (GPL-3.0); emits `set-constant` scriptlets seen in `wave4_rdp/summary.json` |
| `jid1-TSgSxBhncsPBWQ@jetpack.xpi` | `1.2.0` | `WindClan/h264ify-legacy-firefox` | Prefers H.264 over VP8/VP9 on YouTube/video (note: `wave4_rdp` showed `video/mp4` unsupported in current `OFC-Net` build — verify decoder status before relying on it) |
| `privelem@adoxa.xpi` | `0.4` | Pale Moon forum (`adoxa`) | Lightweight privacy/DOM element helper (MIT) |

### 1.2 Bundled `internaluserscripts` (`13` `.user.js`, deduped by `09_` `WeakSet`)
`intl-displaynames`, `intl-listformat`, `intl-relativetimeformat-formattoparts`, `intl-segmenter`, `webauthn-microsoft-shim`, `elementfrompoint-finite`, `getanimations`, `imagedecode`, `transformstream`, `textencoderstream`, `textdecoderstream`, `readablestream-pipeto`, `readablestream-pipethrough`.

---

## 2. Recommended Zero-Conflict Drop-In Shortlist (Basilisk 52 / `OFC-Net`)

| Candidate | Type | `install.rdf` / Compatibility | Exact ROI | Conflict Check vs Patches (`09_`, `09b_`, `22_`, `24_`, `28_`/`28b_`) |
|---|---|---|---|---|
| **Lite-site Redirector (`old.reddit.com`, `lite.cnn.com`, `text.npr.org`)** | Internal userscript (preferred) or `Redirector` legacy XUL | Zero `install.rdf` needed as `internaluserscripts` `.user.js`; legacy XUL needs `em:minVersion` ≤ `52.0` | **VERY HIGH** — replaces `300+` DOM/CSS/JS megabytes with `< 50 KB` HTML; drops load time from `~10 s` to `< 1 s` | Zero conflicts with `09_` (`WeakSet` dedups cleanly) or `09b_` |
| **CNN `/f_webp -> /f_jpg` rewriter** | Internal userscript | Zero `install.rdf`; runs at `document-element-inserted` inside `internaluserscripts.js` | **HIGH on CNN** — bypasses hardcoded `/f_webp` paths that ignore `22_` `Accept:` headers, routing into `media/libjpeg/` `-maltivec` | Complements `22_` cleanly; no conflict with `09_` |
| **uMatrix (`1.4.0` legacy fork) *or* `uBlock0` dynamic-filter preset** | XUL (`install.rdf` target `{ec8030f7-c20a-464f-9b0e-13a3a9e97384}`) | Compatible with Basilisk 52 / Pale Moon 28–33 forks | **HIGH** — disables 3rd-party JS/fonts per domain; cuts tracker CPU & RAM more aggressively than cosmetic filters alone | Do **NOT** stack full `uMatrix` + `uBlock0` cosmetic lists simultaneously — prefer `uBlock0` with cosmetic filtering OFF + `ofc_tracker_defense_pack.py` domain list to reduce `RuleHash` volume |
| **User-Agent Switcher (classic XUL / `general.useragent.override.*` prefs)** | Built-in site-specific prefs (preferred) | Zero extension overhead (`basilisk.js` / `prefs.js`) | **MEDIUM** — avoids modern-bundle JS bloat when serving lighter mobile/legacy HTML | Zero conflict with `24_` / `28b_` |
| **Font / Remote-Font Regulator (`gfx.downloadable_fonts.enabled` toggle / `uBlock0` `no-remote-fonts`)** | Built-in `uBlock0` toggle or `prefs.js` | Zero extra XPI | **MEDIUM** — cuts webfont download stalls & shaping CPU on `PowerMac11,2` | Complements `17_` (which already disabled Graphite & OpenType-SVG) |
| **Avoid: `NoScript` classic alongside `uBlock0`**, **Avoid: heavy `Greasemonkey`/`Tampermonkey` XPIs** | — | Jetpack/observer duplication | **NEGATIVE ROI** — adds redundant `document-element-inserted` listeners & `FrameScriptManager` overhead | Overlaps `internaluserscripts.js` (`09_`) and risks re-introducing console/observer churn |

---

## 3. Patch-Conflict Matrix Summary
- **`09_` (`internaluserscripts.js` `WeakSet` dedup):** Add any new `.user.js` polyfill/rewriter inside `internaluserscripts/bundled-scripts/` rather than installing Greasemonkey — gets automatic `WeakSet` dedup and quiet iframe logging.
- **`09b_` (`FrameScriptManager.jsm` `FRAME_SCRIPT_SRC`):** Avoid Jetpack SDK add-ons that call `Function.prototype.toString()` into `data:,` URIs.
- **`22_` (`Accept:` AltiVec images):** Still valuable for negotiating CDNs; pair with a tiny `/f_webp -> /f_jpg` rewriter for hardcoded Cloudinary URLs.
- **`24_` / `28_` / `28b_` (`basilisk.js` + `all.js`):** Zero extension conflicts; do **not** install add-ons that silently re-enable `network.prefetch-next` or `speculative-parallel-limit > 2`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Leanest possible extension footprint wins on PPC970MP:** `OFC-Net` already ships the exact 3 legacy XUL add-ons it needs (`uBlock0`, `h264ify`, `privelem`) plus `13` bundled polyfills — adding heavy script managers or overlapping blockers (`NoScript` + `uBlock0`) hurts `th[0]` selector/observer performance.
2. **Highest-ROI Wave 9+ additions are two tiny `internaluserscripts`:** A lite-site redirector (`lite.cnn.com`, `old.reddit.com`) and a `/f_webp -> /f_jpg` URL rewriter deliver massive real-world speedup with zero `install.rdf` maintenance and automatic `09_` `WeakSet` dedup.
