# 133 — `reroute`/`reroute64` `libreroute_tls.dylib` Interposition Discovery & TLS Plan Reassessment

> **Date:** `2026-12-22`  
> **Scope:** Strictly offline empirical binary audit of `captures/ml_ppc_10_8_5_dissection/extracted_bins/usr/libexec/reroute/{reroute,reroute64}` + reassessment of TLS Phase 1/2 (`129_`, `ofc_tls_local_ca.py`, `ofc_tls_proxy_daemon.py`) vs `Option 1` (`x86_64` `SecureTransport` shim).  
> **Related Docs:** [`98_reroute64_ZeroSym_Function_and_CPUID_Recovery_Atlas.md`](98_reroute64_ZeroSym_Function_and_CPUID_Recovery_Atlas.md) · [`129_TLS_Phase1_Local_CA_and_Transparent_Redirect.md`](129_TLS_Phase1_Local_CA_and_Transparent_Redirect.md)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. Strictly offline (zero SSH, zero edits to `README.md`/`State.md`/`.git`).

---

## Project-Goal Significance & High-Impact Takeaways

- **Native TLS Interposition Already Exists Inside Both `reroute` and `reroute64`:** Both translators contain built-in `DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib` injection hooks controlled by `REROUTE_NO_TLS`, `X64_NO_TLS_SHIM`, `REROUTE_TLS_*`, and `X64_TLS_*` — meaning **every translated `x86_64` / `i386` app on `10.8.5-OFC1` already has a first-class TLS shim architecture!**
- **Local Capture Gap Identified:** `libreroute_tls.dylib` is **NOT** present in local `captures/ml_ppc_10_8_5_dissection/extracted_bins/` (only `reroute` and `reroute64` were extracted). Inspecting `/usr/lib/reroute/libreroute_tls.dylib` read-only on `192.168.10.200` (arch, `LC_SYMTAB`, linked `OpenSSL`/`LibreSSL`/`SecureTransport` version) is the single highest-value next live probe before writing any new `x86_64` `SecureTransport` shim.
- **Plan Reassessment — What Just Got Dramatically Easier:**
  - **`Option 1` (`x86_64` `SecureTransport` shim) just shrank massively:** Instead of inventing a custom translator hook or patching `Security.framework`, we can either extend or wrap `libreroute_tls.dylib` directly (or disable it cleanly per-app via `REROUTE_NO_TLS=1` / `X64_NO_TLS_SHIM=1`!).
  - **`Option 2+3` (`ofc_tls_local_ca.py` + `ofc_tls_proxy_daemon.py`) remains essential for *native PPC* apps** (like `PowerFox 52.9.26.4.1`, `curl`, Python, `git`, and CLI tools) that never pass through `reroute`/`reroute64` — and now **complements** `libreroute_tls.dylib` cleanly because `REROUTE_NO_TLS=1` prevents double-interception on translated apps!

---

## 1. Empirical Binary Findings (Offline Mach-O Scan)

### 1.1 Local Extraction Check (`captures/ml_ppc_10_8_5_dissection/`)
- **Found locally:** `extracted_bins/usr/libexec/reroute/reroute` (`1,649,612 B`), `extracted_bins/usr/libexec/reroute/reroute64` (`1,017,088 B`).
- **Missing locally:** `/usr/lib/reroute/libreroute_tls.dylib` (`0` `*tls*` dylibs found anywhere under `captures/ml_ppc_10_8_5_dissection/`).

### 1.2 Exact `__cstring` & `LC_SYMTAB` TLS References

| Binary (Magic / Syms) | VA | File Offset | Literal / Symbol |
| :--- | :---: | :---: | :--- |
| **`reroute`** (`0xFEEDFACE`, `7,054` syms) | `0x1012bbb3` | `0x12bbb3` | `'DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib'` |
| **`reroute`** | `0x1012bbef` | `0x12bbef` | `'REROUTE_NO_TLS'` |
| **`reroute`** | `0x1012bbfe` | `0x12bbfe` | `'DYLD_INSERT_LIBRARIES='` |
| **`reroute`** | `0x1012d2b3` | `0x12d2b3` | `'/usr/lib/reroute/libreroute_tls.dylib'` |
| **`reroute` (`LC_SYMTAB`)** | `0x1013a8bc` | — | `_tls_env_wanted.lib` |
| **`reroute` (`LC_SYMTAB`)** | `0x101cb7e4` | — | `_g_tls` |
| **`reroute64`** (`0xFEEDFACF`, `0` syms) | `0x00197f48` | `0x96f48` | `'X64_NO_TLS_SHIM'` |
| **`reroute64`** | `0x00197f58` | `0x96f58` | `'REROUTE_NO_TLS'` |
| **`reroute64`** | `0x00197f68` | `0x96f68` | `'/usr/lib/reroute/libreroute_tls.dylib'` |
| **`reroute64`** | `0x00197ff8` | `0x96ff8` | `'DYLD_INSERT_LIBRARIES='` |
| **`reroute64`** | `0x00198018` | `0x97018` | `'REROUTE_TLS_'` |
| **`reroute64`** | `0x00198028` | `0x97028` | `'X64_TLS_'` |
| **`reroute64`** | `0x00198038` | `0x97038` | `'DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib'` |

*(Per `98_`, stripped `reroute64` function `0x108278` [file off `0x07278`] is the master env/toggle parser consuming `REROUTE_NO_TLS` and `REROUTE_TLS_`.)*

---

## 2. TLS Roadmap Reassessment (`Option 1` vs. `Option 2+3`)

| Path | Before This Discovery | After This Discovery | Verdict |
| :--- | :--- | :--- | :--- |
| **`Option 1`: `x86_64` `SecureTransport` shim** | Looked like a greenfield hook/injection project | **`reroute`/`reroute64` already inject `/usr/lib/reroute/libreroute_tls.dylib`!** Must inspect live dylib first before duplicating work. | **Defer new shim** until live `libreroute_tls.dylib` is inspected |
| **`Option 2+3`: `ofc_tls_local_ca.py` + `ofc_tls_proxy_daemon.py`** | Covers all apps transparently (`:443 -> :8443`, `_ofctls` bypass) | Still **essential for native `ppc` apps** (`PowerFox`, `curl`, `git`, Python) — and `REROUTE_NO_TLS=1` / `X64_NO_TLS_SHIM=1` prevents double-interception! | **Keep & run in parallel** (zero wasted work!) |

### Exact Next Live Probe (Read-Only, When Target Returns)
1. Check `ls -la /usr/lib/reroute/libreroute_tls.dylib` and `file` / `otool -L` on `192.168.10.200`.
2. Pull a read-only copy into `captures/ml_ppc_10_8_5_dissection/extracted_bins/` to audit symbols, TLS library linkage, and `REROUTE_TLS_*` / `X64_TLS_*` toggles.

