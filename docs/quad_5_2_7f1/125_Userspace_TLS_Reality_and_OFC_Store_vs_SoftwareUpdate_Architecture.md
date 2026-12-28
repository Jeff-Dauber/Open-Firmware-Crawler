# 125 — Userspace TLS Reality on Darwin/PPC & `OFC-Store` vs. Apple `softwareupdate` Architecture

**Date:** 2026-12-22  
**Scope:** Strictly offline architectural scoping dossier (`0` SSH, `0` edits to `README.md`/`State.md`/`.git`).  
**Grounded Sources:** [`108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md`](108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md), [`117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md`](117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md), [`93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md`](93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md).

---

## Project-Goal Significance & High-Impact Takeaways

1. **There Is No "Kernel TLS" in XNU for Userspace Daemons:** Every Mac OS X network client (`softwareupdated`, `App Store.app`, `curl`, `git`, `Safari`, `PowerFox`) links its own **userspace** TLS library (`Security.framework`, `OpenSSL`, or `NSS`). Installing `openssl3-3.6.5` / `stunnel-5.78` / `nss-3.135` into `/opt/local` immediately gives **modern native `ppc` AltiVec TLS 1.3** (`371.3 MB/s` `-multi 4`) to opt-in tools and proxies — it does **not** magically upgrade Apple's system `Security.framework 7.0` or `OpenSSL 0.9.8y`.
2. **Option C (Hybrid Manifest) Beats Pure `softwareupdate` or Pure Store Alone:** One tiny, signed/SHA-256-verified **`ofc_catalog.json`** manifest should power **both** a Python 2.5+ **`ofc-pkg` / `OFC-Store` CLI (+ optional lightweight GUI)** and an optional host-side **`ofc_sucatalog_server.py`** plain-HTTP `.sucatalog` mirror for native `softwareupdate -l`.
3. **Macintosh Garden & Internet Archive Require Safety Gates, Not Blind Auto-Install:** Community archives contain great PPC software alongside **brick-trap installers** (e.g., Leopard `Xcode 3.1.4 DevSDK.pkg` overwriting Darwin 12 `/usr/lib/*.dylib` stubs), mixed `10.4` bundle `.pkg` vs `10.5–10.8` flat `xar` `.pkg` formats, and third-party copyright/rate-limit constraints. `ofc_catalog.json` must enforce **OS/arch/SHA-256 checks + an explicit brick-trap blocklist** and link rather than re-host third-party archives.

---

## 1. Misconception Check — Why System Services Cannot Use "Kernel TLS"

On Darwin / Mac OS X (`10.4`–`10.8.5`, XNU `8.x`–`12.5.0`), the kernel provides raw TCP/IP sockets (`BSD` `socket`/`send`/`recv`), **not** TLS termination or X.509 validation for userspace apps or system daemons. Every HTTP(S) client chooses and links its own **userspace** TLS stack at build time:

| TLS Component (Verified in Repo) | Location / Layer | Arch & Status | Max TLS / Notes |
|---|---|---|---|
| **XNU Kernel (`mach_kernel`)** | Kernel space | Native `ppc` (`12.5.0`) | **No TLS stack** — raw TCP/IP sockets only (`kTLS` does not exist on Darwin PPC) |
| **`Security.framework` `7.0` (`55179.13`)** | Userspace system framework | Native `ppc` | Pre-TLS-1.3; backs `softwareupdated`, `App Store.app`, `NSURLConnection` (`10.8.5`) |
| **Stock `openssl` CLI (`0.9.8y`, Feb 2013)** | Userspace `/usr/bin/openssl` | `ppc7400` | **NO TLS 1.2 / 1.3** (`93.1 MB/s` legacy, cannot handshake modern GitHub/CDNs) |
| **System `curl` `7.24.0`** | Userspace CLI | `powerpc-apple-darwin12.0` | Linked to **`OpenSSL/1.0.2u`** (`zlib/1.2.3`) — TLS 1.2 max, aging cipher list |
| **`PowerFox 52.9.26.4.1` (`NSS`)** | Userspace app-bundled | Native `ppc` | **TLS 1.3** (`fiat_secp384r1_mul` P-384 hotspot; only `6` `Hacl_` symbols) |
| **`/opt/local` `openssl3` `3.6.5` + `stunnel` `5.78` + `nss` `3.135`** *(from `macos-powerpc.org`, `+ 9` deps)* | Userspace opt-in (`/opt/local`) | **Native `ppc` AltiVec** (`OPENSSL_ppccap=0xb`) | **TLS 1.3**; `_ChaCha20_ctr32_vmx` (`191.7 MB/s` 1-core, **`371.3 MB/s` `-multi 4`**), `127` `Hacl_` symbols incl. 51-bit Curve25519 |

### Consequence for Apple System Daemons
- Because `softwareupdated` / `App Store.app` / `git` / legacy `curl` link against stock `Security.framework 7.0` or `OpenSSL 0.9.8y`, **installing `openssl3` into `/opt/local` will NOT fix them automatically**.
- Only three realistic paths give legacy daemons modern HTTPS access:
  1. **Local HTTP proxy / terminator (`OFC-Link` on host PC OR local native `ppc` `stunnel-5.78` / `openssl3` proxy on G5)** — serves plain `http://` locally while terminating TLS 1.3 upstream.
  2. **Rebuilt/opt-in userspace tools** linked against `/opt/local` `openssl3` (`curl`, `git`, `ofc-pkg`).
  3. **OS X generation upgrade (`10.9.5` / `10.11.6` / `10.13.6` lab)** for newer system `Security.framework` / `LibreSSL` (though note bundled `Safari` remains `x86_64`-only under `reroute64`, per [`108_`](108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md)).

---

## 2. Head-to-Head Comparison: `softwareupdate` vs. `OFC-Store` vs. Hybrid

| Dimension | Option A — Re-aim Apple `softwareupdate` (`CatalogURL` + `ofc_sucatalog_server.py`) | Option B — Native `OFC-Store` / `ofc-pkg` (CLI + lightweight Cocoa/Web/Tk GUI) | **Option C — Hybrid *(Recommended)*** |
|---|---|---|---|
| **Backend Sources** | Local HTTP `.sucatalog` XML mirror (host proxies GitHub Releases) | GitHub Releases + **Macintosh Garden** + **Internet Archive (`archive.org`)** links/mirrors | **Single `ofc_catalog.json`** feeding **both** `ofc-pkg` AND `ofc_sucatalog_server.py` |
| **TLS 1.2/1.3 Path** | Host PC terminates TLS 1.3, serves plain HTTP `.sucatalog` + `.pkg` over `1 Gbps` LAN `en0` | Native `ppc` `/opt/local` `openssl3`/`stunnel-5.78` proxy **or** host `OFC-Link` HTTP proxy **or** local file install | Works in **all 3 modes**: standalone via `openssl3`/`stunnel`, LAN via host mirror, or offline `install-local` |
| **Package Trust** | Fights Apple `xar` Developer ID / WWDR cert expiry & `softwareupdated` caching | Explicit **SHA-256** verification (`hashlib`) + version/OS/brick-trap gates | SHA-256 source of truth in `ofc_catalog.json`; optional `.sucatalog` generation skips broken Apple store auth |
| **OS X `10.4`–`10.8.5` Compat** | CLI `softwareupdate -l` works; `10.8.5` merged GUI into dead `App Store.app` | Pure Python `2.5`/`2.6` stdlib CLI works on `10.5–10.8.5` (and `2.5` on `10.4` w/ bundle `.pkg`) | Full coverage: `ofc-pkg` CLI for everyone, tiny web UI served on `localhost` for GUI feel, `softwareupdate` optional |
| **Brick-Trap Safety** | Low by default — `.dist` JS is awkward to maintain for OS-variant traps | High — explicit `min_osx`, `max_osx`, `blocked_ids`, `post_cmd` (e.g., `Extensions.mkext` note) | High — safety policy lives once in `ofc_catalog.json` |
| **Implementation Cost** | Medium (must emit valid `.sucatalog` + `.dist` + `ServerMetadataURL`) | Low (`~200`-line Python 2.5 stdlib CLI + optional local web UI) | Low-to-Medium (build `ofc-pkg` MVP first; add `ofc_sucatalog_server.py` as optional adapter) |

### Why **Option C (Hybrid)** Wins
- **Zero lock-in:** One curated, version-controlled `ofc_catalog.json` in the repo defines `id`, `name`, `version`, `arch` (`ppc`/`ppc64`/`universal`), `min_osx`, `max_osx`, `pkg_format` (`bundle`/`flat`/`dmg`/`tarball`), `source_url` (GitHub Release / Archive.org / MacGarden), `sha256`, `install_target`, `requires_kext_rebuild`, and `safety_notes`.
- **Degrades gracefully:** Users **with** a host PC get fast `1 Gbps` LAN caching + optional native `softwareupdate -l`; users **without** a host PC can pull via native `/opt/local` `openssl3`/`stunnel` (from `117_`) or drop a `.dmg`/`.pkg` downloaded in `PowerFox` into `ofc-pkg install-local`.

---

## 3. Practical Caveats for Macintosh Garden, Internet Archive (`archive.org`), & Legacy `.pkg`s

1. **Legal, Respectful Mirroring & Rate Limits:**
   - **Never** redistribute copyrighted Apple/commercial binaries in our GitHub repo or mirror third-party catalogs wholesale.
   - Store **metadata + upstream link + verified SHA-256** only, apply polite `User-Agent` and single-threaded caching (avoid hammering Macintosh Garden or `archive.org`), and keep local host caches strictly ephemeral.
2. **Mandatory SHA-256 Verification (Never Trust Unverified HTTP/Mirrors):**
   - Plain HTTP over LAN (or community mirrors) has no transport authenticity. Every downloaded artifact **must** match the pinned `sha256` in `ofc_catalog.json` before invoking `installer` or `pax`.
3. **Explicit Brick-Trap Blocklist (`10.8.5-OFC1` Safety):**
   - Some classic PPC installers **instantly brick `10.8.5-OFC1` if installed to `-target /`**. Example verified in [`93_`](93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md): Leopard **`Xcode 3.1.4 DevSDK.pkg`** overwrites `/usr/include` and `/usr/lib/*.dylib` symlinks with Darwin 9 stubs, breaking `dyld` on Darwin 12.5.0.
   - `ofc-pkg` must enforce an explicit `blocked_on_darwin12` / `extract_only_prefix` policy (e.g., extract CLI tools into `/Developer_PPC` via `pkgutil --expand` + `pax` instead of `-target /`), and warn whenever a package touches `/System/Library/Extensions/` (requiring `Extensions.mkext` rebuild).
4. **Package Format Split (`10.4` vs `10.5`–`10.8.5`):**
   - **`10.4` Tiger:** Uses legacy **bundle `.pkg`** directories (no native `xar` flat-pkg installer support) and ships Python `2.3`/`2.5` (no `hashlib` in stock `2.3` — fall back to `/usr/bin/openssl dgst -sha256` or Python `2.5+`).
   - **`10.5`–`10.8.5`:** Support **`xar` flat `.pkg`** (`pkgutil --expand`), bundle `.pkg`, and `.dmg`, and include Python `2.5`/`2.6`/`2.7` with `hashlib`. Unsigned community flat `.pkg`s require CLI `installer` / explicit trust bypass rather than `App Store.app`.

---


