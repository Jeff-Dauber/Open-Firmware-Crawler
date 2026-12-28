# 83 — Post-`10.8` OS X PowerPC Roadmap — Axis 1: Relevance (`0–35` pts: Modern Software, Internet Services & Crypto/TLS)

**Grounded Sources:**
- Live `10.8.5-OFC1` capture: `live_10_8_5_ui_waitchain_and_ssl_capture.txt`
- UI/Browser/TLS live audit: [79_OSX_10_8_5_UI_Waitchain_Quartz_AltiVec_64Bit_and_Browser_Audit.md](79_OSX_10_8_5_UI_Waitchain_Quartz_AltiVec_64Bit_and_Browser_Audit.md)
- Verified upstream macOS floor references: Mozilla Firefox ESR release notes (`45 ESR` = `10.6–10.8`, `78.15 ESR` = `10.9–10.11`, `115 ESR` = `10.12–10.14`), Apple `SecureTransport` / `LibreSSL` / `Network.framework` transition documentation.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Two Distinct Real-World Relevance Cliffs Govern Post-`10.8` Value (`10.9` vs `10.12`):**  
   - **`10.9.5` Mavericks (`20/35`):** Crosses the first major cliff (`Firefox 45.9 ESR` -> `Firefox 78.15 ESR`, `HTTP/2`, modern `App Transport`/`OpenSSH` era) while keeping `10.8`-era `xnu` assumptions relatively close.
   - **`10.12.6` Sierra (`29/35`) & `10.13.6` High Sierra (`31/35`):** Cross the **biggest modern web/crypto cliff** — unlocking **`Firefox 115 ESR`** (the final extended-support browser branch with modern JS/CSS/TLS 1.3), RC4 deprecation (`10.12`), SHA-1 deprecation + **system `LibreSSL`** (`10.13`), and modern developer CLI ecosystems.
2. **Crucial PowerPC Reality Check — Native PPC Browsers Already Bypass Most `10.8` TLS Limits:**  
   Because `10.8.5-OFC1` already achieved **`HTTP/1.1 200 OK` TLS 1.2** via bundled `curl 7.24.0 / OpenSSL 1.0.2u` + modern Root CAs (`ISRG Root X1/X2`, `DigiCert`, `GlobalSign`, `Amazon`, `GTS`) and runs native PowerPC AltiVec browsers with modern **NSS TLS 1.3** (`AquaFox`, `InterWebPPC`), **`10.8.5-OFC2` (`14/35`)** remains practically usable for browsing/CLI while **`10.9–10.13`** primarily unlock **translated Intel `x86_64` ecosystem apps** (`Firefox 78/115 ESR`, Electron, newer `OpenSSH`/Python/Rust/Go toolchains) — *assuming* `reroute64` eventually handles `SSE4.1+`!
3. **`10.14+` Mojave/Catalina (`34/35` on Axis 1 alone) Maximizes Relevance but Collides With Non-Relevance Axes:**  
   Native system **TLS 1.3** (`Network.framework`), APFS-era frameworks, and modern dev tools score highest purely on software relevance — but note that Axis 1 intentionally scores **demand/relevance only** (engineering feasibility & `Metal`/64-bit/AVX blockers belong to Axis 2/3).

---

## 1. TLS, Crypto & Internet Services Matrix (`10.8` → `10.14+`)

| OS X Target | System TLS Stack | Native Max TLS | `OpenSSH` / Crypto Highlights | Modern Root CA & HTTP/2–3 |
| :--- | :--- | :---: | :--- | :--- |
| **`10.8.5-OFC2`** | `SecureTransport` + `OpenSSL 0.9.8y` (`curl` uses `1.0.2u`) | TLS `1.2` (`curl` / NSS apps) | Legacy `ssh-rsa` default; requires custom `OpenSSH`/MacPorts for `Ed25519` | `ISRG Root X1/X2` + modern roots added in OFC1; HTTP/1.1 native, HTTP/2 via NSS/curl |
| **`10.9.5` Mavericks** | `SecureTransport` | TLS `1.2` | `OpenSSH 6.2p2` (pre-`Ed25519` default); weak ciphers still enabled | Modern roots installable; HTTP/2 in `Firefox 78 ESR` |
| **`10.10.5` Yosemite** | `SecureTransport` + `NSURLSession` | TLS `1.2` | `OpenSSH 6.2p2` (pre-`Ed25519` default) | `NSURLSession` improves async HTTPS; HTTP/2 in apps |
| **`10.11.6` El Capitan** | `SecureTransport` + **ATS** (App Transport Security) | TLS `1.2` | `OpenSSH 6.9p1` (**`Ed25519` + `chacha20-poly1305`!**) | ATS enforces TLS 1.2 + PFS; HTTP/2 via `CFNetwork` |
| **`10.12.6` Sierra** | `SecureTransport` + **RC4 deprecated** | TLS `1.2` | `OpenSSH 7.4p1` (strong modern defaults, `Ed25519` native) | Full HTTP/2 in `CFNetwork`; **`Firefox 115 ESR` floor** |
| **`10.13.6` High Sierra** | `SecureTransport` + **LibreSSL** + SHA-1 disallowed | TLS `1.2` (system) / `1.3` (NSS) | `OpenSSH 7.6p1` + **system `LibreSSL`** replacing OpenSSL `0.9.8` | SHA-1 certs blocked by default; RSA `<2048` deprecated |
| **`10.14+` Mojave/Catalina** | **`Network.framework` + LibreSSL** | **TLS `1.3` (native!)** | Modern `OpenSSH 7.9+` / `8.1+`, full `Ed25519`/`chacha20` | Native HTTP/2 + modern HTTP/3 in browsers/apps |

---

## 2. Browser, Runtime & Developer Toolchain Cutoff Cliffs

| Software / Ecosystem | `10.8.5` | `10.9.5` | `10.10.5` | `10.11.6` | `10.12.6` | `10.13.6` | `10.14+` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`AquaFox` / `InterWebPPC` (Native PPC TLS 1.3)** | **YES** | **YES** | **YES** | **YES** | **YES** | **YES** | **YES** |
| **`Firefox 45.9 ESR`** (`10.6–10.8` floor) | YES | YES | YES | YES | YES | YES | YES |
| **`Firefox 78.15 ESR`** (`10.9–10.11` floor) | NO | **YES** | **YES** | **YES** | YES | YES | YES |
| **`Firefox 115 ESR`** (`10.12–10.14` floor) | NO | NO | NO | NO | **YES** | **YES** | **YES** |
| **`Chromium Legacy` (`blueboxd`, Intel)** | Legacy `10.7+` | `10.9+` | `10.10+` | `10.11+` | **`10.12+`** | **`10.13+`** | Modern |
| **Modern `Electron` Apps** | NO | NO | Very old | Old | Limited | Better | **Broad** |
| **`Python 3.12+` / `Rust` / `Go` / `Git`** | MacPorts PPC | Better | Better | Good | **Strong** | **Very Strong** | **Current** |
| **MacPorts PPC vs Intel Homebrew** | MacPorts PPC | MacPorts / Old HB | MacPorts / Old HB | MacPorts / Old HB | Modern CLI | Modern CLI | Modern CLI |

*(Note: Official `Firefox 115 ESR` minimum is **macOS `10.12` Sierra**; `Firefox 78 ESR` minimum is **macOS `10.9` Mavericks**; `Firefox 45 ESR` minimum is **OS X `10.6` Snow Leopard**. On `10.8.5-OFC1`, running Intel `x86_64` browsers under `reroute64` additionally hits the `SSE4.1=0, AVX=0` translator gap documented in [75_](75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md).)*

---

## 3. Explicit Axis 1 Relevance Score Table (`0–35` Points)

| Target OS X | Score (`/ 35`) | Primary Justification |
| :--- | :---: | :--- |
| **`10.8.5-OFC2`** | **`14 / 35`** | Native PPC `AquaFox`/`InterWebPPC` + `curl/OpenSSL 1.0.2u` + modern roots cover basic web/CLI, but capped at `Firefox 45.9 ESR` & legacy `OpenSSL 0.9.8y` / `ssh-rsa`. |
| **`10.9.5` Mavericks** | **`20 / 35`** | First major jump: crosses **`Firefox 78.15 ESR`** floor (`+6 pts`) and improves C++11/libc++ app compatibility; still pre-`Ed25519` OpenSSH & pre-ATS. |
| **`10.10.5` Yosemite** | **`22 / 35`** | Adds `NSURLSession` modern async HTTPS & modest modern app floor gains (`+2 pts`), still capped at `Firefox 78.15 ESR`. |
| **`10.11.6` El Capitan** | **`25 / 35`** | Adds **`OpenSSH 6.9p1` (`Ed25519` + `chacha20`)** and **ATS** TLS 1.2 + PFS enforcement (`+3 pts`), still capped at `Firefox 78.15 ESR`. |
| **`10.12.6` Sierra** | **`29 / 35`** | Major cliff: crosses **`Firefox 115 ESR`** floor (`+4 pts`), deprecates RC4, adds `OpenSSH 7.4p1` & full `CFNetwork` HTTP/2. |
| **`10.13.6` High Sierra** | **`31 / 35`** | Replaces OpenSSL `0.9.8` with **system `LibreSSL`**, disallows SHA-1 TLS certs, adds `OpenSSH 7.6p1` (`+2 pts`), supports `Firefox 115 ESR`. |
| **`10.14+` Mojave/Catalina** | **`34 / 35`** | Native system **TLS 1.3 (`Network.framework`)**, modern `OpenSSH`, `Firefox 115 ESR`, broadest modern CLI/Electron ecosystem *(pure software relevance — ignores Metal/AVX porting cost)*. |

---


