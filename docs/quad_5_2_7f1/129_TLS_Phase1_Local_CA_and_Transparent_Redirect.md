# 129 — TLS Phase 1: Per-Machine Local Root CA & Loop-Free Transparent `:443` Redirect

> **Date:** `2026-12-22`  
> **Tool:** `live_session/ofc_tls_local_ca.py` (Python `2.6`/`2.7` & `3.x` pure stdlib, default `--dry-run` safe, `--selftest` PASS)  
> **Related Docs:** [`118_WP3_Native_PPC970MP_AltiVec_and_64Bit_Limb_Crypto_Dylib_Engineering.md`](118_WP3_Native_PPC970MP_AltiVec_and_64Bit_Limb_Crypto_Dylib_Engineering.md)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. Strictly offline (zero SSH, zero edits to `README.md`/`State.md`/`.git`).

---

## Project-Goal Significance & High-Impact Takeaways

- **Never Bundle a Shared Global Root CA Private Key:** Shipping one shared CA private key across community DMGs allows anyone with the key to MITM every user. `ofc_tls_local_ca.py` generates a **unique per-machine Root CA** inside `CA_DIR` (`/private/var/ofc_tls`) with strict **`0600`** key permissions and provides clean 1-command `System.keychain` trust install and uninstall (`remove-trusted-cert`).
- **Loop-Free Transparent `:443 → 127.0.0.1:8443` Redirect:** Both `ipfw` (`10.8.5`) and `pf` (`10.8.5+`) rule emitters explicitly bypass the dedicated **`_ofctls`** UID/GID (`uid _ofctls` / `user != _ofctls`) so the TLS proxy's own outbound upstream HTTPS connections never loop back into port `8443`.
- **Clean Module API for Worker 4's Local TLS Proxy:** Exposes `CA_DIR`, `REDIRECT_PORT = 8443`, `BYPASS_USER = "_ofctls"`, and `mint_leaf_cert(host, ...)` with SHA-256-keyed local caching, expiry checks, SAN `DNS:<host>`, and Python `2.6`/`2.7`/`3.x` compatibility for stock OS X `10.5.8`/`10.8.5`.

---

## 1. Module API & CLI Contract

| Symbol / Flag | Value / Behavior |
| :--- | :--- |
| **`CA_DIR`** | `"/private/var/ofc_tls"` (`0700` dir, `ofc_local_ca.key` `0600`, `ofc_local_ca.pem` `0644`, `leaves/` cache) |
| **`REDIRECT_PORT`** | `8443` (`127.0.0.1:8443`) |
| **`BYPASS_USER`** | `"_ofctls"` (dedicated proxy UID exempted in `ipfw`/`pf`) |
| **`mint_leaf_cert(host, ...)`** | Validates hostname (no shell/injection chars), returns `{host, key_path, cert_path, cached, dry_run, commands}` |
| **`--init-ca`** | Emits per-machine Root CA creation commands (`openssl3`/`openssl`, `2048`-bit, `SHA-256`, `0600` key) |
| **`--install-trust` / `--uninstall-trust`** | Emits `sudo security add-trusted-cert -d -r trustRoot` / `remove-trusted-cert -d` for `/Library/Keychains/System.keychain` |
| **`--emit-ipfw` / `--emit-pf`** | Emits loop-free `:443 -> 127.0.0.1:8443` rules bypassing `_ofctls`, with 1-line `ipfw delete` rollback |

