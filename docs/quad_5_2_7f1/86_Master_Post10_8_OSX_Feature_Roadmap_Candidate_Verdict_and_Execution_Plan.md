# 86 — Master Post-`10.8.5` OS X / macOS Feature Roadmap, 3-Axis Candidate Verdict & Execution Plan

**Date:** 2026-12-21  
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, `4,608 MB` `DDR2-533`, `GeForce 6600 NV43`, `BCM4318` Wi-Fi, live **`Mac OS X 10.8.5-OFC1`**)  
**Grounded Specialist Dossiers & Evidence:**
- **Axis 1 (Relevance — Worker 1):** [`83_Axis1_OSX_Post10_8_Relevance_Software_Internet_and_Crypto_Matrix.md`](83_Axis1_OSX_Post10_8_Relevance_Software_Internet_and_Crypto_Matrix.md)
- **Axis 2 (Code & Binary Availability — Worker 2):** [`84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md`](84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md)
- **Axis 3 (`10.8.5-OFC1` Beachhead Compatibility — Worker 3):** [`85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md`](85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md)
- **Deterministic Scorer & JSON:** `live_session/audit_post_10_8_candidates.py` -> `post_10_8_candidate_matrix.json`
- **Paired Local Qwen `WP6` Grades:** `captures/training_corpus/ofc_local_llm_eval_grades.jsonl` (`WP6-EVAL-014..016`)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Clear 3-Track Winner Strategy (Stop Treating `10.10.5` or `10.14+` as Goals):**
   - **Track 0 — `10.8.5-OFC2` (Immediate / Weeks — Best ROI & Zero Breakage):** Keep our live `10.8.5-OFC1` beachhead (`89/100` script, `76/100` specialist composite), add native PPC TLS 1.3 browser (`AquaFox`/`InterWebPPC`), `OpenSSH 9.x` (`Ed25519`), TLS 1.3 proxy, and begin `reroute64` `SSE4.1`/`SSE4.2`/`POPCNT` work in isolation.
   - **Track 1A — `OS X 10.9.5` Mavericks (`Darwin 13.4` — Best Open-Source Post-10.8 Stepping Stone):** **Last release with open-source `launchd` (`launchd-842.92.1`)**, still `CoreGraphics` OpenGL, `JHFS+`, `SSE3`-friendly, and unlocks **`Firefox 78.15 ESR`**!
   - **Track 1B — `OS X 10.11.6` El Capitan (`Darwin 15.6` — Milestone #1):** **Strictly dominates `10.10.5` Yosemite** at the exact same `closed_launchd` cliff (`76` vs `73` script), stays pre-`SkyLight` (`CoreGraphics` OpenGL) and native `JHFS+`, adds `OpenSSH 6.9p1` (`Ed25519`) + `ATS`, and requires only a stubbed `csrctl` (`0x7F`).
   - **Track 2 — `macOS 10.13.6` High Sierra (`Darwin 17.7` on `JHFS+` — Ultimate Non-Metal PowerPC Ceiling):** Unlocks **`Firefox 115 ESR`**, system **`LibreSSL`**, **`OpenSSH 7.6p1`**, and the last `32-bit i386` + non-Metal `SkyLight` OpenGL fallback.
   - **Hard Stop — `macOS 10.14+` Mojave/Catalina:** **Infeasible on `NV43`** (`metal_only_windowserver` cliff!).
2. **Critical Newly Discovered Binary Blocker (`reroute64` Is Stripped!):**
   - Worker 2 (`84_`) empirically proved `extracted_bins/usr/libexec/reroute/reroute` (`PPC32`, `1.65 MB`) preserves **`7,054` symbols**, while **`reroute64` (`PPC64` `0xFEEDFACF`, `1.02 MB`) is completely `STRIPPED` (`0` symbols)!** Any `SSE4.1`/`SSE4.2`/`POPCNT` upgrade to `reroute64` should therefore start by cross-mapping `reroute`'s `7,054` symbols + `206` env toggles into `reroute64` (or building an external `LD`/patch trampoline module).
3. **Empirically Grounded `10.8.5-OFC1` Split Architecture (`85_`):**
   - Across `extracted_bins/` (`91` Mach-O binaries audited from `10,563` targeted manifest entries out of `338,256` total DMG files): **`45` `ppc`-only (`22` kexts, `mach_kernel`, `3` Frameworks, `3` `/usr/lib`, `1` `/sbin`), `41` `x86_64`-only, `5` `i386`-only (incl. `AirPortAtheros.kext`), and `0` fat binaries!** `reroute` already handles `dyld` (`1,489` refs), `shared cache` (`49`), `syscall` (`46`), `AES` (`23`), `SSE3` (`21`), `SSSE3` (`3`), with **`SSE4=0`, `POPCNT=0`, `AVX=0`**.

---

## 1. Unified 3-Axis Candidate Scorecard (`0–100`)

*(Both the **specialist-dossier composite** from `83_` + `84_` + `85_` and the **deterministic script score** from `post_10_8_candidate_matrix.json` agree on the exact priority order!)*

| Rank | Candidate | Darwin / XNU | Rel (`0–35`, `83_`) | Code (`0–30`, `84_`) | Compat (`0–35`, `85_`) | Specialist Total | Script Total | Hard Cliffs / Flags | Recommended Role |
| :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **1** | **`10.8.5-OFC2`** | `12.5.0` / `xnu-ml-ppc-kt` | `14` | **`27`** | **`35`** | **`76`** | **`89`** | *(none)* | **Track 0 — Immediate** (harden live beachhead + `reroute64` lab) |
| **2** | **`OS X 10.9.5`** | `13.4.0` / `xnu-2422` | `20` | **`24`** | **`30`** | **`74`** | **`83`** | *(none — last open `launchd`!)* | **Track 1A — Lowest-Risk Jump** (`FF 78.15 ESR`, open `PID 1`) |
| **3** | **`OS X 10.11.6`** | `15.6.0` / `xnu-3248` | `25` | `15` | `22` | **`62`** | **`76`** | `closed_launchd` | **Track 1B — Milestone #1** (skip `10.10.5`!) |
| **4** | `OS X 10.10.5` | `14.5.0` / `xnu-2782` | `22` | `17` | `23` | `62` | `73` | `closed_launchd` | *Skip — dominated by `10.11.6`* |
| **5** | `macOS 10.12.6` | `16.7.0` / `xnu-3789` | `29` | `12` | `14` | `55` | `66` | `closed_launchd`, `requires_sse41` | *Stepping stone (`FF 115 ESR` floor)* |
| **6** | **`macOS 10.13.6`** | `17.7.0` / `xnu-4570` | **`31`** | `10` | `11` | **`52`** | **`62`** | `closed_launchd`, `requires_sse41`, `apfs_default` | **Track 2 — Ultimate PPC Ceiling** (keep `JHFS+`!) |
| **—** | `macOS 10.14+` | `18+` / `xnu-4903+` | `34` | `6` | `2` | `42` | **`32`** | **`metal_only_windowserver`** | **HARD STOP (Infeasible on NV43)** |

---

## 2. Sequenced Feature Roadmap & Gated Checkpoints (`WP-A` → `WP-E`)

```mermaid
flowchart LR
    T0["WP-A: 10.8.5-OFC2\n(AquaFox + OpenSSH 9 + TLS 1.3 Proxy\n+ reroute64 Symbol Recovery)"] --> T1["WP-B: reroute64 ISA Lab\n(SSE4.1 / SSE4.2 / POPCNT w/ SWAR\n+ AES-NI Lowering, Test on 10.8.5)"]
    T1 --> T2["WP-C: OS X 10.9.5 Mavericks\n(Open launchd-842.92.1 + xnu-ml-ppc-kt\nvouchers/vm_compressor=off + FF 78 ESR)"]
    T2 --> T3["WP-D: OS X 10.11.6 El Capitan\n(csrctl 0x7F stub + CoreGraphics OpenGL\n+ JHFS+ + OpenSSH 6.9 Ed25519)"]
    T3 --> T4["WP-E: macOS 10.13.6 High Sierra\n(SkyLight OpenGL fallback + ulock/kevent_id\n+ LibreSSL + FF 115 ESR on JHFS+)"]
```

| Work Package | Target | Concrete Engineering Deliverables | Exit Gate / Checkpoint |
| :--- | :--- | :--- | :--- |
| **`WP-A`** | **`10.8.5-OFC2`** | Install native PPC TLS 1.3 browser (`AquaFox` / `InterWebPPC`), modern `OpenSSH` (`Ed25519`), verify `ofc_ml_10_8_5_wifi_and_tls_doctor.py`, and **cross-map unstripped `reroute` (`7,054` syms) onto stripped `reroute64` (`0` syms)**. | Live HTTPS/TLS 1.3 browser + `reroute64` `CPUID`/translator dispatch function map verified. |
| **`WP-B`** | **`reroute64` ISA Upgrade** | Implement & unit-test `SSE4.1`, `SSE4.2` (`crc32`, `pcmp*str*`), `POPCNT` (**check `popcntb` vs branchless 6-op SWAR on `PPC970MP` DD1.1!**), and `AES-NI` lowering; only flip `CPUID.01H` `ECX` bits `19/20/23/25` after unit tests pass! | Synthetic `x86_64` SSE4.2/POPCNT test binary exits `0` under `reroute64` on `10.8.5-OFC2`. |
| **`WP-C`** | **`10.9.5` Mavericks** | Acquire retail `10.9.5` (`13F34`) + `xnu-2422` + **`launchd-842.92.1`**; append `10.9` syscalls/traps to `xnu-ml-ppc-kt` (`vm_compressor=off`), boot on spare `disk0s5` slice (`JHFS+`). | Clean `10.9.5` login + `PowerMac11,2` kexts + `Firefox 78.15 ESR` launch! |
| **`WP-D`** | **`10.11.6` El Capitan** | Acquire `10.11.6` (`15G31`) + `xnu-3248`; add `csrctl` (`0x7F` disabled), `getattrlistbulk`, `kevent_qos`, `COALITION` stub, closed `launchd` v2 shim (or extended `10.9.5` `launchd` compat!). | Clean `10.11.6` desktop (`CoreGraphics` OpenGL, `JHFS+`, `OpenSSH 6.9p1` `Ed25519`). |
| **`WP-E`** | **`10.13.6` High Sierra** | Acquire `10.13.6` (`17G65`/`17G14042`) + `xnu-4570`; add `ulock_wait`/`ulock_wake`, `kevent_id`, `os_log`, `clonefile` (`ENOTSUP` on `JHFS+`), and `SkyLight` non-Metal OpenGL fallback. | **`Firefox 115 ESR`** + system `LibreSSL` running on `PowerMac11,2` (`JHFS+`)! |

---

## 3. Paired Local Qwen (`qwen3:8b`, `GRID_10_SURGICAL`) Evaluation Summary (`Round 4`)

| Eval ID | Task | Elapsed | Overall (/5) | Key Takeaway |
|---|---|---:|---:|---|
| `WP6-EVAL-014` (`R4-T3`) | `local_draft_script` (Py3 3-axis candidate scorer) | `11.62 s` | **`1.3`** | **FAIL** — hard `SyntaxError` (`metal_only=True` inside tuple literal), inverted `10.14+` `metal_only`, missing dict key (`OFC-TC-20261221-862`) |
| `WP6-EVAL-015` (`R4-T1`) | `local_analyze_code` (`80_` L1–90 ranking & `popcntb`) | `8.79 s` | **`3.7`** | Exact verbatim `popcntb` `0x700` SWAR caution @ L81, **but** gave `10.13.6` 5 stars on ALL 3 axes (`OFC-TC-20261221-861`) |
| `WP6-EVAL-016` (`R4-T2`) | `local_analyze_code` (`67_` L1–110 kext verdicts) | `13.28 s` | **`3.7`** | Exact `25/1/0` counts & `AirPortAtheros` `i386`-only caveat; minor `"u=19 (no unresolved symbols)"` self-contradiction |



