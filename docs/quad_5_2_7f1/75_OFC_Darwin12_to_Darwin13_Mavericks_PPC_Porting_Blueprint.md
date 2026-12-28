# 75 — `Darwin 12.5.0` (`10.8.5-OFC1`) → `Darwin 13.x` (`10.9 Mavericks`) / `10.10+` PPC Porting Blueprint (`WP-DARWIN13-BLUEPRINT`)

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Auditor:** `audit_darwin12_to_darwin13_stepping_stone.py` → `darwin12_to_darwin13_gap_report.json`  
**Source Kernel:** `Darwin 12.5.0` (`10.8.5-OFC1`, `xnu-ml-ppc-kt`, `0xfeedface` BE)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

- **Exact `--selftest` output (exit `0`):**
  ```text
  [PASS] darwin12->13 audit OK: lc_symtab=76,288 (defined=24,734), nsysent=440, mach_traps=128, prims=1/9 present, IOService_RES=58 (first=6), reroute_bins=49 -> darwin12_to_darwin13_gap_report.json.
  ```
- **Analyzed binaries:**
  - `mach_kernel`: `7,401,144 B`, `76,288` `LC_SYMTAB` entries (`24,734` unique defined symbols)
  - `dyld`: `399,236 B`, `3,868` `LC_SYMTAB` entries (`1,124` unique defined symbols)
  - `usr/libexec/reroute/`: **`49`** binaries, **`206`** unique `REROUTE_*`/`X64_*` env toggles

---

## Quantified `Darwin 12.5.0` → `Darwin 13.x` (`10.9`) / `14.x` (`10.10+`) Gap Matrix

| Subsystem / Metric | `Darwin 12.5.0` (`10.8.5-OFC1`) | `Darwin 13.x` (`10.9`) / `14.x` (`10.10+`) Note |
|---|---|---|
| BSD Syscall Table (`_nsysent`) | **`440`** (`_sysent @ 0x005592fc`, `_nsysent @ 0x0054de68`) | Needs `Darwin 13+` slots (e.g. `getattrlistbulk`, `workq_open`, persona/QoS extensions) |
| Mach Trap Table (`_mach_trap_count`) | **`128`** (`_mach_trap_table @ 0x0055607c`, `_mach_trap_count @ 0x00535258`) | Needs `voucher_mach_msg` / QoS traps |
| `OSMetaClass` symbols | **`337`** | Good IOKit C++ RTTI baseline |
| `_RESERVEDIOService*` headroom | **`58` slots (`6..63`, first remaining = `6`)** | Huge room to add `10.9`/`10.10` virtuals without breaking `10.5.8` kext ABI |
| `_RESERVEDIOUserClient*` headroom | **`14` slots (`2..15`, first remaining = `2`)** | Adequate for modern user-client ABI shims |
| `reroute` / `reroute64` binary count | **`49`** (`206` unique `REROUTE_*`/`X64_*` toggles) | Strong baseline; **`AES=23`, `TLS=16`, `MMX=6`, `CPUID=2`, `DCBZ=1`**, **`AVX=0`, `SSE4=0`** |

### `Darwin 13+` Primitive Audit (`1/9` Present, `8/9` Missing)

| Primitive | Status | Detail |
|---|---|---|
| `workq_kernreturn` | **PRESENT** | `_workq_kernreturn` (`1` symbol hit) |
| `voucher_mach_msg` | MISSING | Required for `10.9+`/`10.10+` Mach IPC vouchers |
| `kevent_qos` | MISSING | Required for `10.10+` GCD QoS kqueue |
| `vm_compressor` | MISSING | Introduced in `10.9` Mavericks (can be stubbed/disabled cleanly on `4.5 GB+` RAM) |
| `COALITION` | MISSING | Process coalition accounting (`10.10+` launchd) |
| `kaslr` | MISSING | Optional on PPC (no bootrom ASLR required) |
| `sfi` | MISSING | Selective Forced Idle (`10.9+` timer coalescing) |
| `persona` | MISSING | Process persona (`10.10+`/`10.11+`) |
| `getattrlistbulk` | MISSING | Bulk directory attr syscall (`10.10` Yosemite) |

*(Note: Initial raw substring scan hit false positives on `sfi` [e.g. `_hfsfifo_write`, `_bridge_ioctl_sfilt`] and `persona` [e.g. `addPersonality`]; tightened word-boundary regexes confirm both `sfi` and `persona` are truly absent.)*

---

## Recommended Staged Porting Order

1. **Stage 1 — `reroute64` + Userland `dyld` / Framework Shims (Fastest Value, Zero Kernel Risk):**
   - Keep `Darwin 12.5.0` kernel intact on `disk0s4`.
   - Extend `reroute`/`reroute64` `CPUID` reporting and add `SSE4` / `AVX` graceful traps (`AVX=0`, `SSE4=0` today are the biggest modern x86_64 app blockers).
   - Shim `getattrlistbulk`, `kevent_qos`, and `voucher_mach_msg` fallbacks in userland `libsystem` / `dyld` where possible.
2. **Stage 2 — Kernel Syscall / Trap & `_RESERVED*` KPI Extensions (`xnu-ml-ppc-kt`):**
   - Append `Darwin 13+` BSD syscalls past `_nsysent=440` and Mach traps past `_mach_trap_count=128`.
   - Implement lightweight `voucher_mach_msg` pass-through, `getattrlistbulk`, and stubbed `sfi`/`COALITION` hooks while leaving `vm_compressor` off on `4.5–16 GB` Quad RAM.
   - Use **`_RESERVEDIOService6+`** (`58` free slots!) and **`_RESERVEDIOUserClient2+`** (`14` free slots!) to preserve full `PowerMac11,2` `10.5.8` kext ABI compatibility.
3. **Stage 3 — `OFC-BIOS v2.1` Direct XNU Handoff:**
   - Reuse the proven `OFC-BIOS v2.1` BootX/direct-XNU boot path (`hd:4`/`hd:5`, `debug=0x14e` for Ethernet `KDP`) so `10.5.8`, `10.8.5-OFC1`, and future `10.9-OFC2` stay cleanly multi-bootable side-by-side.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Clear, Bounded Gap (`1/9` Present, `8/9` Missing):** `Darwin 12.5.0` (`_nsysent=440`, `_mach_trap_count=128`) already covers the core POSIX/Mach/GCD `workq_kernreturn` foundation — reaching `10.9`/`10.10` is mostly a bounded set of `8` shims rather than a full kernel rewrite.
2. **Generous IOKit ABI Headroom (`58` `IOService` + `14` `IOUserClient` Slots):** First remaining slots (`_RESERVEDIOService6`, `_RESERVEDIOUserClient2`) mean `PowerMac11,2`'s `108` live kexts (SMU/SATN/NV43/BCM5714/Audio) can remain binary-compatible during a `10.9` bring-up.
3. **`SSE4=0, AVX=0` Are the Top `reroute64` Gaps:** While `reroute` already packs `49` binaries and `206` env toggles (with `AES=23`, `TLS=16`, `CPUID=2`), zero `SSE4`/`AVX` hits mark the exact instruction-set ceiling for running `10.9+`/`10.10+` x86_64 binaries on `PPC970MP`.

---




