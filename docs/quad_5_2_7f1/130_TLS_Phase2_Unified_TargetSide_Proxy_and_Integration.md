# 130 — TLS Phase 2: Unified Target-Side Proxy Daemon & Local-CA Integration

**Date:** 2026-12-22  
**Exclusive Code Deliverable:** `live_session/ofc_tls_proxy_daemon.py` (pure stdlib Python `2.6`/`2.7` & `3.x`, default `--dry-run`, `--selftest` exit `0`).  
**Scope:** Strictly offline integration & verification (`0` SSH, `0` edits to `README.md`/`State.md`/`.git`, `0` live PF/system mutations).  
**Peer Modules:** `live_session/ofc_tls_local_ca.py` (Worker 2 Phase 1 contract) + `live_session/ofc_amp_browser_accel.py` (`O(1)` tracker blackhole, `<script>` stripping, `cnn.com` `301` shortcut).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Host-PC Target-Side TLS 1.3 Upgrade Path Ready for Dry-Run Integration:** `ofc_tls_proxy_daemon.py` unifies local-CA leaf cert minting (`REDIRECT_PORT = 8443`, `BYPASS_USER = "_ofctls"`), `ofc_amp_browser_accel.py`'s `O(1)` tracker defense & `<script>` stripping, a `3`-worker pool targeting `PowerMac11,2` Cores `1..3`, and native PPC `openssl3` (`OPENSSL_ppccap=0xb`, `X25519` + `ChaCha20-Poly1305`) config generation in one pure-stdlib Python `2.6+`/`3.x` module.
2. **Hard PF Loop-Bypass Safety Built Into the Request Pipeline:** Requests whose `effective_user != _ofctls` are rejected with HTTP `508` (`LOOP_GUARD`), preventing infinite `lo0:443 -> 8443 -> 443` redirect loops before any upstream TLS socket is ever opened.
3. **Clean Parallel-Build Decoupling:** Ships a deterministic in-memory `FallbackLocalCA` hook when `ofc_tls_local_ca.py` is not yet present on disk, and automatically switches to the real `ofc_tls_local_ca.mint_leaf_cert(host)` once Worker 2 lands it.

---

## 1. Module Architecture & Exact Peer Contract

| Component | Contract / Symbol | Behavior |
|---|---|---|
| **Worker 2 Phase 1 CA** | `ofc_tls_local_ca.mint_leaf_cert(host)`, `REDIRECT_PORT = 8443`, `BYPASS_USER = "_ofctls"` | Imported cleanly with automatic `FallbackLocalCA` mock if absent; `CertCache` memoizes leaf certs thread-safely (`hits`/`misses`). |
| **AMP Tracker Defense** | `ofc_amp_browser_accel.is_blocked_tracker`, `is_js_path`, `canonicalize_cnn_url`, `strip_tracker_scripts` | Returns `301` for bare `http://cnn.com/*`, `204` for blocked trackers, `200 /*ofc*/` for blocked `.js`, and strips third-party tracker `<script src="...">` tags while preserving `cdn.cnn.com`. |
| **Multi-Core Worker Pool** | `WorkerPool(router, workers=3)` | Dispatches requests across `ofc-tls-w1..w3` mapped logically to `target_cores = [1, 2, 3]` (leaving Core `0` for `PowerFox` UI/IonJIT). |
| **Native PPC `openssl3` Upstream** | `build_openssl3_upstream_config()` | `/opt/local/bin/openssl`, `OPENSSL_ppccap=0xb`, `TLSv1.3` (`TLSv1.2` fallback), `TLS_CHACHA20_POLY1305_SHA256`, preferred groups `["X25519", "P-256"]`. |
| **PF Redirect Preview (Dry-Run)** | `build_pf_redirect_rule(8443, "_ofctls")` | Renders `lo0:443 -> 127.0.0.1:8443` + `user { _ofctls }` quick pass rules without touching live PF. |

---

## 2. Offline Verification (`--selftest` & `--dry-run`)

Verified on host Python `3.x`:
- `python live_session/ofc_tls_proxy_daemon.py --selftest` → exit `0` confirming:
  - Runtime plan (`redirect_port=8443`, `bypass_user=_ofctls`, `target_cores=[1, 2, 3]`, `OPENSSL_ppccap=0xb`, `min_tls=TLSv1.3`).
  - `http://cnn.com/world` → `301 https://www.cnn.com/world`.
  - `securepubads.g.doubleclick.net` → `204`; `static.chartbeat.com/js/chartbeat.js` → `200 /*ofc*/`.
  - Loop-bypass check: `effective_user="root"` → `508 LOOP_GUARD`.
  - Cert-cache miss (`www.cnn.com`) → hit (`www.cnn.com/tech`), `hits=1`, `misses=1`.
  - HTML `<script>` stripping removed `chartbeat.com` (`stripped_scripts=1`) while keeping `cdn.cnn.com/app.js`.
- Default `python live_session/ofc_tls_proxy_daemon.py` (`--dry-run`) emits clean JSON plan with zero sockets opened and zero system changes.

---


