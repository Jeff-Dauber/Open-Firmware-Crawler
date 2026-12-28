# 169 — OFC-Net Wave 21: Delta-Overlay `CSSVariableValues`, Quad-Core `e10s` Multi-Process, and Live Crypto/TLS Verification

**Date:** `2026-12-23`  
**Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `5,120 MB` RAM, `Mac OS X 10.8.5-OFC1`, `192.168.10.200`)  
**Patch:** [`68_w21_cssvars_delta_and_e10s.patch`](../ofc-net/patches/68_w21_cssvars_delta_and_e10s.patch) (`37 KB`)

---

## 1. Summary of Wave 21 Changes
1. **Delta-Overlay `CSSVariableValues` (`platform/layout/style/CSSVariableValues.h/.cpp`):**
   - Added a compact `nsTArray<OverrideEntry> mOverrides` (`kMaxOverrides = 8`) + `uint32_t mAddedCount` on top of the shared refcounted `RefPtr<Inner> mInner` CoW base.
   - Child elements overriding `1–8` custom properties avoid cloning `:root`'s `6,090` variables and `6,090`-entry `nsDataHashtable`, falling back to `MaterializeUnique()` only past `kMaxOverrides`.
   - Preserves exact `Count()`, `GetVariableAt()`, `Has()`, `Get()`, `Put()`, `Remove()`, `AddVariablesToResolver()`, and `O(1)` delta `operator==` invariants when sharing the same `mInner`.
2. **Quad-Core `e10s` Multi-Process Content Isolation (`Tier 2`):**
   - Restored `nsIXULRuntime::browserTabsRemoteAutostart` (`nsIXULRuntime.idl`, `nsAppRunner.cpp` with `MOZ_FORCE_DISABLE_E10S=1` instant bypass) and `CHROME_REMOTE_WINDOW` negotiation (`nsWindowWatcher.cpp`).
   - Updated `nsThread.cpp` Mach `THREAD_AFFINITY_POLICY` anti-packing: parent UI / `#urlbar` stays on `affinity_tag = 1`; `plugin-container` content processes spread across tags `2–4` (`1 + (getpid() % 3)`).
   - Restored `gMultiProcessBrowser` & remote tab creation in `basilisk/base/content/browser.js` and `tabbrowser.xml`, plus idle `UnifiedComplete` / `PlacesUtils` pre-warm (`+900 ms`).
   - Fixed `XUL` `libatomic.1.dylib` install name to **`@loader_path/libatomic.1.dylib`** and symlinked `XUL` + `MacOS/*.dylib` inside `plugin-container.app/Contents/MacOS/`.
3. **Userscripts, `crypto.randomUUID()`, `:4255` IPC, & CNN Navbar:**
   - Sorted `basilisk/internaluserscripts/moz.build` and bundled `video-offload.user.js`.
   - Updated `54_internaluserscripts.js` to load via `"GreD"` with `chrome://internaluserscripts/content/bundled-scripts/` fallback (works identically in `plugin-container`), added an Xray-safe **`crypto.randomUUID()`** polyfill (RFC 4122 v4), and wired `Services.cpmm` → `Services.ppmm` (`OFCVidPlay:Open`) fallback relay.
   - Updated `63_viewport_first_shield.user.js` (`v1.2.0`) to unhide `.header__nav-item` links and fire synthetic `resize` after CNN deferred bundle replay.

---

## 2. Critical Live Discoveries on PowerMac11,2 (`10.8.5-OFC1`)

### A. TenFourFox/ArcticFox PPC32 `bla` Sign-Extension Bug (`0xfc000000 → 0xfe000000`) — FIXED!
- First live `e10s` run spawned `plugin-container ... tab` cleanly, executed XPCOM + `TabChild::RecvLoadRemoteScript`, and exited `4.83 s` later with **no Darwin `.crash` file**.
- Caught live via Mach exception port (`w21_mach_exc_catcher.py`, `MSGH_ID=2401`, `EXC_BAD_ACCESS`, `KERN_INVALID_ADDRESS`, `XUL` slide `0x002b5000`):
  - Faulting `TH[0]`: `srr0 = 0xfff85e40`, `lr = 0x5bb811f0` (inside `EnterBaseline` → `js::jit::EnterBaselineMethod` → `mozJSComponentLoader::ObjectForLocation`).
- **Root Cause (PowerPC ISA):** `MacroAssembler-ppc.cpp` (`lines 3997, 4002`) and `Trampoline-ppc.cpp` (`lines 851, 979`) checked `if ((uint32_t)fun & 0xfc000000)` before emitting `bla target`. In PowerPC ISA, `bla` sign-extends the 26-bit `LI || 0b00` field, so bit 25 (`0x02000000`) is the sign bit! Targets in `32–64 MB` (`0x02000000..0x03fffffc`, e.g., `0x03f85e40` in `plugin-container`'s `XUL` mapped at `0x002b5000`) wrapped to **`0xfff85e40`**.
- **Permanent Fix:** Changed all 4 masks from `0xfc000000` → **`0xfe000000`** (`>= 32 MB` uses `lis/ori/mtctr/bctrl`). Re-enabled **both `javascript.options.baselinejit = true` and `javascript.options.ion = true`**.
- **Verified Live (`w21_jit3.log`, `ZERO_IPC_ERRORS`):** **4 concurrent processes** (`1 parent + 3 plugin-container` tabs loading `CNN`, `Reddit`, `Wikipedia`):
  - `ofc-net` (`PID 74583`): `116.6%` CPU, `211 MB` RSS
  - `plugin-container` (`PID 74624`): `92.1%` CPU, `457 MB` RSS
  - `plugin-container` (`PID 74606`): `32.7%` CPU, `372 MB` RSS
  - `plugin-container` (`PID 74628`): `3.1%` CPU, `141 MB` RSS
  - Combined **`244.5%` CPU** across all 4 `PPC970MP` cores at `2.50 GHz`, **`CPU A0 71.7°C`, `A1 68.7°C`, `B0 46.6°C`, `B1 47.2°C`**!

### B. UXP Default TLS Range (`1.0–1.2`) vs Modern (`1.2–1.3`)
- Probing `OFC-Net`'s Necko/NSS stack (`nsISSLStatusProvider`) against local `openssl-3` mock TLS servers and live sites revealed `nsNSSComponent.cpp` defaults to `security.tls.version.min = 1` (`TLS 1.0`) and `security.tls.version.max = 3` (`TLS 1.2`).
- Setting `security.tls.version.min = 3` and `security.tls.version.max = 4` immediately:
  - **Rejected legacy `TLS 1.0`** (`:18445` → `0x805a2ff7` `SSL_ERROR_UNSUPPORTED_VERSION`).
  - **Negotiated real `TLSv1.3` `AES-GCM-128`** across live `CNN` (`364 ms`), `Reddit` (`384 ms`), `GitHub` (`574 ms`), and `GitLab` (`560 ms`)!
- Also noted: `openssl-3` TLS 1.2 `ECDHE-RSA` defaults to `rsa_pss_rsae_sha256`, which triggered `SEC_ERROR_BAD_SIGNATURE` (`0x805a1ff6`) on the mock `:18443/:18444` handshake prior to CA:TRUE import.

---

## 3. Verified Live Results (`captures/phase_f_w21/`)

### Suite A — Physically Clicked WebCrypto (`15/15 PASS` in live `e10s` `plugin-container` tab)
Artifact: `w21_crypto_tls_smoke.json`, `w21_crypto_e10s_pass.png`

| Test | Status | Time (ms) | Detail |
| :--- | :---: | :---: | :--- |
| `crypto.getRandomValues(64)` | **PASS** | `10.0` | `diffBytes=64/64` |
| `crypto.randomUUID()` | **PASS** | `2.0` | RFC 4122 v4 (`48005bd3-...`) |
| `Subtle.digest SHA-1/256/384/512` (NIST `'abc'`) | **PASS** | `0–70` | All 4 NIST vectors exact |
| `AES-GCM-256` enc/dec + tamper reject | **PASS** | `6.0` | `roundtrip=38B`, `tamperRejected=true` |
| `AES-CBC-256` enc/dec | **PASS** | `2.0` | `ctLen=32` |
| `HMAC-SHA-256` sign/verify + tamper | **PASS** | `4.0` | `valid=true`, `tamper=false` |
| `ECDSA P-256` keygen/sign/verify + tamper | **PASS** | `58.0` | `sigBytes=64`, `tamper=false` |
| `ECDH P-256` shared secret match | **PASS** | `58.0` | 256-bit shared secret match |
| `PBKDF2-SHA-256` (100k iter) | **PASS** | `542.0` | 256-bit DK |
| `HKDF-SHA-256` deriveBits | **PASS** | `16.0` | 256-bit OKM |
| `RSA-OAEP-2048` keygen/enc/dec | **PASS** | `5374.0` | `ctBytes=256` |
| `RSA-PSS-2048` sign/verify + tamper | **PASS** | `2942.0` | `sigBytes=256`, `tamper=false` |

### Live Necko/NSS Public HTTPS Matrix (`8/8 HTTP 200`, `TLSv1.3`!)
- Default (`min=1, max=3`): `CNN` (`290 ms`), `Reddit` (`348 ms`), `GitHub` (`250 ms`), `GitLab` (`726 ms`), `Wikipedia` (`602 ms`), `Archive.org` (`326 ms`, `256-bit`), `MacintoshGarden` (`636 ms`, `256-bit`), `iCloud` (`188 ms`, `256-bit`) — all `HTTP 200`, `TLSv1.2 AES-GCM`.
- Modern (`min=3, max=4`, now baked into `basilisk.js` & `user.js`):
  - **Live `8/8` ALL `HTTP 200`, `TLSv1.3 AES-GCM`:** `CNN` (`348 ms`, `128-bit`), `Reddit` (`300 ms`, `128-bit`), `GitHub` (`260 ms`, `128-bit`), `GitLab` (`538 ms`, `128-bit`), `Wikipedia` (`314 ms`, `128-bit`), `Archive.org` (`194 ms`, `256-bit`), `MacintoshGarden` (`652 ms`, `256-bit`), `iCloud` (`234 ms`, `256-bit`).
  - **Legacy `:18445` (`TLS 1.0`)**: **REJECTED** (`0x805a2ff7`, `SSL_ERROR_UNSUPPORTED_VERSION`).
  - Note: local `openssl-3` self-signed mocks hit `0x805a2f9e` (`PROTOCOL_VERSION_ALERT`) on `-tls1_3` (`:18441/:18442/:18446`) and `0x805a1ff6` (`SEC_ERROR_BAD_SIGNATURE`) on `-tls1_2` (`:18443/:18444`), whereas all 8 real production CDNs negotiated `TLSv1.3` cleanly.

### Live `e10s` `CNN.com` Render & Thermals
- `ofc-net` parent (`PID 69451`): **`4.5–5.3%` CPU**, `206–209 MB` RSS (responsive Apple menu while WebCrypto ran in child!).
- `plugin-container` (`PID 69474`): **`12.6–13.4%` CPU**, `362–364 MB` RSS — crisp full-color CNN hero grid, green lock icon, and `Offload Video` button (`w21_cnn_desktop_nav2.png`).
- Thermals at `2.50 GHz`: **`CPU A0 70.3°C`, `A1 70.1°C`, `B0 44.8°C`, `B1 44.6°C`**.

## 4. Reusable Tooling Added
- `tools/w21_crypto_smoke_server.py` — ephemeral `openssl-3` mock TLS (`18441–18446`) + clickable WebCrypto dashboard (`18440`).
- `tools/w21_tls_probe.cfg` — autoconfig Necko/NSS `nsISSLStatusProvider` matrix probe.
- `tools/w21_aqua_click.py` — OS X `10.8.5` Quartz CoreGraphics mouse/keyboard automation helper.
- `tools/ofc_net_prepare_clean_profile.sh` — clean community release profile generator (`e10s` + modern `TLS 1.2–1.3` + `baselinejit=false`).
