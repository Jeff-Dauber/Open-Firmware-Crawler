# 128 — 100% Target-Side TLS (`Option 2+3` Synergy & Real `ppc`/`x86_64` `SecureTransport` Shim Effort Audit)

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline architecture & effort audit under hard constraint: **100% target-side on `PowerMac11,2` (NO host PC crypto offload!)**. Zero SSH, zero edits to `README.md`/`State.md`/`.git`, zero personal paths, zero secrets.  
**Grounded Sources:** [117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md](117_WP2_Local_Crypto_Acceleration_reroute64_GPU_vs_PPC970_AltiVec_and_AMP_Proxy.md), [118_WP3_Native_PPC970MP_AltiVec_and_64Bit_Limb_Crypto_Dylib_Engineering.md](118_WP3_Native_PPC970MP_AltiVec_and_64Bit_Limb_Crypto_Dylib_Engineering.md), [125_Userspace_TLS_Reality_and_OFC_Store_vs_SoftwareUpdate_Architecture.md](125_Userspace_TLS_Reality_and_OFC_Store_vs_SoftwareUpdate_Architecture.md), [127_Native_OS_TLS_Porting_Evaluation_and_OFC_Store_Roadmap.md](127_Native_OS_TLS_Porting_Evaluation_and_OFC_Store_Roadmap.md), `ofc_amp_browser_accel.py`

---

## Project-Goal Significance & High-Impact Takeaways

1. **`Option 2 + Option 3` Unifies Into One Fast, Zero-System-Mutation Target-Side Daemon:**  
   Running **both** transparent `:443` TLS upgrade (`Option 2`: local `pf`/`ipfw` redirect + per-machine removable OFC Root CA) and explicit proxy/tracker filtering (`Option 3`: `ofc_amp_browser_accel.py` + `stunnel-5.78`) inside **one target-side daemon** on `PowerMac11,2` Cores `1..3` gives **every** OS X app native `ppc` `openssl3-3.6.5` AltiVec TLS 1.3 (`371.3 MB/s` `-multi 4`) with **zero** host PC dependency and **zero** system dylib patching.
2. **Real `Option 1` (`SecureTransport` Shim) Effort Is Asymmetric — `ppc` Medium, `x86_64` High:**  
   Repo audit confirms `sdk/ppc_native_pack/` holds **only `ppc` C sources** (`crypto_970`, `altivec_accel`, `mozglue_shim`, `ffmpeg_altivec`, `OFCProbeKext`) — **zero** `x86_64` cross-compiler and **zero** `SecureTransport` shim code exist today. A narrow `ppc`-only shim takes ~`5–10` focused days; adding an `x86_64` shim under stripped `reroute64` (`0` syms, `SSE4=0`, `AES-NI=0`) multiplies complexity to ~`3–6+` weeks with high crash/sandbox risk.
3. **Clear Build-Order Verdict:**  
   **Ship `Option 2+3` unified target-side daemon FIRST** (~`3–5` days to clean MVP on `PowerMac11,2`). Treat `Option 1` strictly as a **narrow, opt-in per-app experiment** (`DYLD_INSERT_LIBRARIES` on one `ppc` CLI/app at a time), never as a global `launchd` injection.

---

## 1. Unified Target-Side `Option 2 + Option 3` Architecture (No Host PC!)

```mermaid
flowchart LR
    Apps["OS X Apps & Daemons\n(Safari, App Store, curl,\nsoftwareupdated, PowerFox)"]
    PF["pf / ipfw Redirect\n(:443 -> 127.0.0.1:8443)\nUID/GID bypass prevents loops"]
    Daemon["Unified Target-Side Daemon\n(PowerMac11,2 Cores 1..3)\n1. ofc_amp_browser_accel (tracker 204/strip/301)\n2. Single OpenSSL 3.6.5 AltiVec pool\n3. Per-machine OFC Root CA (0600 key)\n4. Single config/stats HTTP port"]
    Net["Live Internet\n(TLS 1.3 Upstream)"]

    Apps -->|"Transparent :443"| PF
    PF --> Daemon
    Apps -->|"Explicit HTTP/HTTPS Proxy\nor stunnel-5.78 Fixed Port"| Daemon
    Daemon -->|"Outbound :443\n(bypassed via dedicated uid/gid)"| Net
```

### Shared Synergy Benefits (One Daemon Instead of Two)
- **Single `openssl3-3.6.5` AltiVec Engine (`Cores 1..3`):** Reuses `vpaes-ppc` / `chacha-ppc` / `poly1305-ppc` / `sha256-ppc` / `ppc-mont` (`371.3 MB/s` `-multi 4` measured in `125_`/`127_`) for both transparent `:443` upgrades and explicit proxy traffic.
- **Single Connection Pool & Session Cache:** Reuses upstream TLS 1.3 connections and tickets across `Option 2` and `Option 3` callers — cutting expensive ECDHE handshakes on `PowerMac11,2`.
- **Single Config & Stats Surface:** One unified allowlist/blocklist (`ofc_tracker_defense_pack.py`), one `stats` JSON endpoint, and one launchd toggle.
- **Mandatory Loop Prevention:** Run the unified daemon under a dedicated unprivileged account (e.g., `_ofctls`), and add an explicit `pf`/`ipfw` **UID/GID bypass rule** so the daemon's own outbound `:443` sockets go straight to the NIC and never loop back into `:8443`.
- **Per-Machine Removable Root CA Hygiene:** Generate the local OFC Root CA key **uniquely on each `PowerMac11,2`**, store private key mode **`0600`** owned by `_ofctls`, never bundle a shared private key in any repo/installer, and ship a 1-command CA removal script (`security remove-trusted-cert`).

---

## 2. Repo-Grounded Effort Audit: `Option 1` (`DYLD_INSERT_LIBRARIES` `SecureTransport` Shim)

### Actual Repo Baseline (Verified Offline)
- **Present:** `sdk/ppc_native_pack/` contains `libofc_crypto_970.c`, `libofc_altivec_accel.c`, `libofc_mozglue_shim.c`, `build_libavcodec61_g5_altivec.sh`, and `OFCProbeKext` (`ppc` only).
- **Absent:** **Zero** `SecureTransport` shim code, **zero** `x86_64` cross-compiler config, and **zero** verified proof that `reroute64` honors `DYLD_INSERT_LIBRARIES` cleanly for `x86_64` GUI/sandboxed apps.

### Minimal Viable ABI Surface (`~12–18` Symbols vs `100+` Full Apple ABI)
Core functions any HTTP/TLS client requires:
- Context lifecycle: `SSLCreateContext`, `SSLNewContext`, `SSLDisposeContext`, `SSLClose`
- Transport callbacks: `SSLSetIOFuncs`, `SSLSetConnection`, `SSLGetConnection`
- Naming & options: `SSLSetPeerDomainName`, `SSLSetSessionOption`, `SSLSetProtocolVersionMin`/`Max`, `SSLSetEnabledCiphers`
- Data plane: `SSLHandshake`, `SSLRead`, `SSLWrite`, `SSLGetBufferedReadSize`
- Trust evaluation: `SSLCopyPeerTrust`, `SSLSetPeerID` *(must bridge OpenSSL `X509_STORE` results back to Apple `SecTrustRef` / Keychain cleanly!)*

### Per-Architecture Effort & Risk Breakdown

| Dimension | `ppc` Shim (Opt-In) | `x86_64` Shim Under `reroute64` |
| :--- | :--- | :--- |
| **Toolchain Readiness** | Ready once `/Developer_PPC` (`gcc-4.2`) is staged (avoid `DevSDK.pkg`!) | **Missing** — needs `x86_64-apple-darwin12` cross-compiler & SDK headers |
| **Runtime Translation** | Native `ppc` (`371.3 MB/s` `openssl3` AltiVec) | Translated by **stripped `reroute64` (`0` syms, `SSE4=0`, `AES-NI=0`)** |
| **App Targets** | Native `ppc` `curl`, older `ppc` CLI/Cocoa apps | `Safari 6.0.5`, `WebKit2`, `App Store.app` (multi-process + sandboxed!) |
| **`DYLD_INSERT_LIBRARIES`** | Standard Darwin `dyld` behavior | **Unverified** across `reroute64` + sandboxed `WebKit2` / `launchd` daemons |
| **Trust / Keychain Bridge** | Medium (`SecTrustRef` / `Keychain` quirks) | High (sandbox + XPC trustd + `reroute64` ABI marshaling) |
| **Honest Effort Estimate** | **`5–10` days** (Phase 1 MVP, single non-sandboxed app) | **`3–6+` weeks** (toolchain + `reroute64` interposition + `SecTrustRef` + sandboxing) |

### Recommended Build Order
1. **Phase 1 (`3–5` days) — Unified `Option 2+3` Target-Side Daemon:** Combine `ofc_amp_browser_accel.py`, native `ppc` `openssl3-3.6.5` AltiVec, `pf`/`ipfw` `:443` redirect with `_ofctls` UID bypass, and per-machine `0600` removable Root CA.
2. **Phase 2 (`1–2` days) — Harden & Benchmark:** Measure real `PowerMac11,2` TLS 1.3 handshake/throughput on Cores `1..3` and test clean CA uninstall / rollback.
3. **Phase 3 (Optional, `5–10` days) — Narrow `ppc` `Option 1` Experiment:** Opt-in `DYLD_INSERT_LIBRARIES` `SecureTransport` shim on one non-sandboxed `ppc` app only. Defer `x86_64` `Option 1` until `reroute64` interposition and cross-toolchain prerequisites exist.

