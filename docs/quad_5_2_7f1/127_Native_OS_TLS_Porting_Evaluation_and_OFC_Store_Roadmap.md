# 127 — Native OS-Wide TLS/SSL Porting Evaluation & `OFC-Store` / `ofc-pkg` Architecture Roadmap

**Date:** 2026-12-22  
**Status:** Architecture & Roadmap ONLY (`0` code built, `0` SSH, `0` edits to `README.md`/`State.md`/`.git`).  
**Builds On:** [`108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md`](108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md), [`117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md`](117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md), [`125_Userspace_TLS_Reality_and_OFC_Store_vs_SoftwareUpdate_Architecture.md`](125_Userspace_TLS_Reality_and_OFC_Store_vs_SoftwareUpdate_Architecture.md).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Porting Latest TLS/SSL to `/opt/local` Does *NOT* Automatically Upgrade Existing OS X Apps:** Every macOS daemon and app binds to a specific **userspace** TLS library ABI (`Security.framework`/`SecureTransport`, `/usr/lib/libssl.0.9.8.dylib`, or its own bundled `NSS`/`OpenSSL`). There is no drop-in swap that transparently upgrades `softwareupdated`, `App Store`, old `Safari`, or `Mail` without rebuilding them or shimming `SecureTransport`.
2. **Pragmatic 3-Tier TLS Strategy Minimizes Brick Risk While Maximizing Speed:** Use **`stunnel-5.78` / host TLS-1.3 proxy immediately** (zero system-file mutation), adopt **opt-in `/opt/local` `openssl3-3.6.5` + `nss-3.135`** for rebuilt CLI/package tools (`371.3 MB/s` `-multi 4` AltiVec), and treat any **`SecureTransport` ABI shim strictly as a Horizon-3 stretch** due to X.509 keychain/sandbox/dyld brick risk.
3. **Phased `OFC-Store` / `ofc-pkg` Roadmap Ships Safe Value First (No Code Built Yet):** Start with a single SHA-256-pinned **`ofc_catalog.json`** schema (Phase 0), then a tiny Python `2.5+` **`ofc-pkg`** CLI with brick-trap safety gates (Phase 1), optional host-side **`ofc_sucatalog_server.py`** plain-HTTP mirror (Phase 2), and finally a lightweight GUI with polite link-outs to Macintosh Garden & Internet Archive (Phase 3).

---

## 1. Honest Answer — *"If We Port Latest TLS/SSL to the OS, Will Local Apps Automatically Use It?"*

**Short answer: NO.** Because Darwin/XNU has no kernel TLS terminator ([`125_`](125_Userspace_TLS_Reality_and_OFC_Store_vs_SoftwareUpdate_Architecture.md)), whether an app gains TLS 1.2/1.3 depends entirely on **which userspace TLS library it links**:

| App / Daemon Group | Linked Userspace TLS Library | Auto-Upgrades if Latest TLS Ported? | Exact Technical Reason, ABI Risk & Complexity |
|---|---|---|---|
| **`softwareupdated`, `App Store.app`, old `Safari`, `Mail`, `CFNetwork`, Finder WebDAV** | `Security.framework` `7.0` (`SecureTransport` C API: `SSLCreateContext`, `SSLSetIOFuncs`, `SSLHandshake`, `SecTrustEvaluate`) | **NO** *(unless `SecureTransport` itself is shimmed/replaced)* | **Very High Risk / Complexity:** Replacing `/System/Library/Frameworks/Security.framework` breaks Mach-O symbol/vtable ABI, `Keychain` / `SecTrust` policy checks, code-signing, `securityd` IPC, and `loginwindow` boot stability. A `DYLD_INSERT_LIBRARIES` shim for `SSL*` functions still must translate non-blocking `SSLRead`/`SSLWrite` state machines, `CFArrayRef` cert chains, ALPN, and trust anchors into `openssl3`/`nss` — easy to crash or bypass cert verification. |
| **System CLI & Legacy Daemons** (`openssl`, older `ruby`/`perl`/`php`, legacy `python` builds) | `/usr/lib/libssl.0.9.8.dylib` & `/usr/lib/libcrypto.0.9.8.dylib` | **NO** *(hard ABI break)* | **ABI Incompatible:** OpenSSL `3.x` (`libssl.3.dylib` / `libcrypto.3.dylib`) completely removed/changed `SSL_CTX`, `EVP_MD_CTX`, `RSA`, `X509`, and `ENGINE` struct layouts from `0.9.8y`. Symlinking `libssl.3.dylib` over `libssl.0.9.8.dylib` causes immediate `dyld` symbol-not-found crashes. |
| **Self-Bundled / Opt-In Tools** (`PowerFox 52.9.26.4.1`, `curl 7.24.0` w/ `1.0.2u`, `/opt/local` tools, Python `ofc-pkg`) | Bundled `NSS`, static/linked `OpenSSL 1.0.2u`, or `/opt/local/lib/libssl.3.dylib` | **YES — *only* if rebuilt/configured against `openssl3`/`nss-3.135`, or routed through a local proxy** | **Low Risk / High Reward:** `PowerFox` already ships its own `NSS` TLS 1.3 (can benefit from `nss-3.135`'s `127` `Hacl_` Curve25519 symbols or `stunnel` loopback). Opt-in `/opt/local` `curl`/`git`/`wget` linked to `openssl3-3.6.5` gain full TLS 1.3 + AltiVec (`OPENSSL_ppccap=0xb`) with **zero** changes to `/System/Library` or `/usr/lib`. |

### Recommended Pragmatic 3-Tier TLS Strategy
1. **Tier 1 (Immediate — Zero System Mutation):** Run a local TLS-1.3 terminator (**native `ppc` `/opt/local` `stunnel-5.78` / `openssl3`** on the G5, or **host-PC `OFC-Link` HTTP proxy** on `1 Gbps` LAN) so legacy HTTP-capable clients talk over plain localhost/LAN HTTP while upstream uses modern TLS 1.3 + verified CAs.
2. **Tier 2 (Near-Term — Opt-In Modern Userspace Stack):** Use `/opt/local` `openssl3-3.6.5` + `nss-3.135` (`darwin_10.ppc` already installed cleanly per [`117_`](117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md)) for **rebuilt/opt-in** CLI tools (`curl`, `git`, `ofc-pkg`, and future `PowerFox` crypto/NSS bumps).
3. **Tier 3 (Horizon-3 Stretch ONLY — `SecureTransport` Shim):** Prototype an opt-in, **per-app `DYLD_INSERT_LIBRARIES`** `SecureTransport` → `openssl3` shim (never overwriting `/System/Library/Frameworks/Security.framework` on disk!) strictly for non-critical legacy apps like `Mail` or `CFNetwork` CLI helpers — only after Tier 1 & Tier 2 are complete and rock-solid.

---

## 2. `OFC-Store` / `ofc-pkg` Community Package Manager — Architecture Roadmap *(No Code Built)*

```mermaid
flowchart LR
    CAT["ofc_catalog.json (Phase 0)\nSHA-256 + OS/Arch Gates + Blocklist"]
    CLI["ofc-pkg CLI (Phase 1)\nPython 2.5+ stdlib"]
    SU["ofc_sucatalog_server.py (Phase 2)\nOptional Host HTTP Mirror"]
    GUI["Lightweight GUI / Web UI (Phase 3)\nOFC-Link / Mission Control"]
    GH["GitHub Releases\n(OFC-authored tools)"]
    EXT["Macintosh Garden / Archive.org\n(link-out only, no re-hosting)"]

    GH --> CAT
    EXT --> CAT
    CAT --> CLI
    CAT --> SU
    CLI --> GUI
    SU --> SWU["OS X softwareupdate -l"]
```

### Phase 0 — `ofc_catalog.json` Schema *(Single Source of Truth)*
Keep one human-readable, version-controlled JSON manifest containing **metadata and pinned checksums only** (never copyrighted third-party binaries):
- **Identity & Versioning:** `id`, `name`, `version`, `category` (`browser`, `dev_tools`, `crypto`, `system_util`, `kext_patch`, `docs`).
- **Integrity:** `sha256` (lowercase 64-hex, mandatory before install), `size_bytes`.
- **Compatibility & Hardware Tags:** `min_osx`, `max_osx`, `arch` (`ppc`, `ppc64`, `universal`), `hw_tags` (e.g., `PowerMac11,2`, `NV43`, `AltiVec`).
- **Safety Gates & Brick-Trap Blocklist:**
  - `pkg_format` (`flat_xar_pkg`, `bundle_pkg`, `dmg`, `tarball`, `link_only`).
  - `blocked_on_osx` (explicit blocklist, e.g., Darwin 9 `Xcode 3.1.4 DevSDK.pkg` blocked on `10.8.5-OFC1` per [`93_`](93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md)).
  - `install_mode` (`target_root`, `extract_prefix`, `manual_link_out`) and `requires_kext_rebuild` (boolean reminding user to rebuild `Extensions.mkext`).
- **Source Type (`source_type`):**
  - `github_release` — OFC-authored open-source releases (direct fetch via Tier 1/2 TLS or host proxy).
  - `macgarden_link` — polite metadata + link-out to Macintosh Garden entry (user downloads or provides local file for SHA-256 verification).
  - `archive_org_link` — polite metadata + link-out to Internet Archive item (no unauthorized re-hosting or scraping storms).

### Phase 1 — `ofc-pkg` CLI *(Pure Python `2.5+` Stdlib, Offline-First)*
- **Design target:** Single pure-ASCII script compatible with Python `2.5`/`2.6`/`2.7` + `3.x` (no `with`, no f-strings, no third-party deps; `--selftest` assertion gate mandatory before release).
- **Planned subcommands:** `list` (filtered by detected OS X / arch / HW), `info <id>`, `verify <id> <file>` (SHA-256 check via `hashlib`, fallback `/usr/bin/openssl dgst -sha256` on Tiger), `install-local <id> <file>` (enforces `min_osx`/`max_osx`/`blocked_on_osx` before calling `installer -pkg ... -target /` or `pax` into an isolated prefix), and `fetch <id>` (supports Tier 1 `http://` proxy or Tier 2 `/opt/local` `curl`).
- **Format fallback:** On `10.5–10.8.5`, handle `xar` flat `.pkg` + bundle `.pkg` + `.dmg`. On `10.4` Tiger, require legacy **bundle `.pkg`** (flag `flat_xar_pkg` as unsupported with a clear message).

### Phase 2 — Optional Host-Side `ofc_sucatalog_server.py` *(Plain-HTTP LAN `.sucatalog` Mirror)*
- Runs on the user's companion host PC (Python 3 stdlib HTTP server) over `1 Gbps` LAN (`en0`).
- Dynamically renders Apple-compatible `.sucatalog` XML + minimal `.dist` checks from `ofc_catalog.json` for `github_release` / cached packages, terminating TLS 1.3 on the host and serving plain `http://` to stock `softwareupdate -l` on `10.4`–`10.8.5` (with documented `defaults write` + revert commands for `CatalogURL`).
- Never attempts to resurrect dead `App Store.app` authentication.

### Phase 3 — Lightweight `OFC-Store` GUI *(Web UI via `OFC-Link` / Mission Control or Minimal Cocoa)*
- **Preferred lowest-maintenance UI:** Localhost HTML/JS storefront served by `OFC-Link` / `ofc-pkg` (works immediately in `PowerFox` and modern host browsers without maintaining separate `ppc`/`ppc64` Objective-C nibs across `10.4`–`10.8.5`).
- Displays compatibility badges (`10.5.8 OK`, `10.8.5-OFC1 BLOCKED — Darwin 9 DevSDK trap`), SHA-256 verification status, and **polite link-outs** to Macintosh Garden & Internet Archive with clear attribution and zero unauthorized re-hosting.

---


