# 89 — Skip-to-Stage-2 Audit: Direct `10.8.5-OFC1` → `macOS 10.13.6` High Sierra Leap Impact, Risks & `chroot` Bring-Up Protocol (`WP-SKIP-TO-STAGE2`)

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Architectural Impact & Risk Audit (`0` edits to `README.md`, `State.md`, `.git`, or `192.168.10.200`)  
**Grounded Sources:**
- [83_Axis1_OSX_Post10_8_Relevance_Software_Internet_and_Crypto_Matrix.md](83_Axis1_OSX_Post10_8_Relevance_Software_Internet_and_Crypto_Matrix.md)
- [84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md](84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md)
- [85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md](85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md)
- [86_Master_Post10_8_OSX_Feature_Roadmap_Candidate_Verdict_and_Execution_Plan.md](86_Master_Post10_8_OSX_Feature_Roadmap_Candidate_Verdict_and_Execution_Plan.md)
- `post_10_8_candidate_matrix.json`  
**Date (UTC):** `2026-12-21`

---

## 1. Executive Verdict & Quantitative Delta Table

> **Verdict: `CONDITIONAL HYBRID` — `NO-GO` on a cold-boot full-OS leap directly to `10.13.6`; `GO` on keeping `10.8.5-OFC1` as host/PID 1 while probing `10.13.6` userland inside an isolated `chroot` (`/Volumes/HS1013_Lab`) first!**

Jumping straight from **`10.8.5-OFC1`** to a bootable `macOS 10.13.6` collapses **5 major architectural cliffs simultaneously** onto a single un-bisectable bring-up failure. By contrast, probing `10.13.6` CLI/`dyld`/`LibreSSL`/`OpenSSH 7.6p1` binaries inside a **`chroot` lab volume on `10.8.5-OFC1`** captures the early upside (exact syscall/ISA trap discovery against real `10.13.6` binaries!) with **zero risk to our live bootable beachhead**.

| Metric / Subsystem | `10.8.5-OFC1` (Live Beachhead) | `10.9.5` Mavericks (Open Stepping Stone) | `10.13.6` High Sierra (Direct Leap Target) |
|---|---|---|---|
| **Darwin / XNU** | `12.5.0` / `xnu-ml-ppc-kt` (`2050.48.11`) | `13.4.0` / `xnu-2422.115.4` | `17.7.0` / `xnu-4570.71.2` |
| **BSD Syscalls (`_nsysent`)** | **`440`** (`@ 0x0054de68`) | `~449` (small delta) | **`~532`** (`+92` syscalls!) |
| **`launchd` (`PID 1`)** | **Open (`442.26.2`)** | **Open (`842.92.1`)** | **CLOSED** (`xpcproxy`/`libxpc`) |
| **`dyld`** | Open (`210.2.3`) | Open (`239.4`) | Open (`551.4`) |
| **WindowServer** | `CoreGraphics` (OpenGL) | `CoreGraphics` (OpenGL) | **`SkyLight`** (OpenGL fallback) |
| **Filesystem Default** | `JHFS+` | `JHFS+` | `APFS` default (must force `JHFS+`) |
| **TLS / SSH Baseline** | Older OpenSSL / `OpenSSH 5.x` | `FF 78.15 ESR` floor | **`LibreSSL` / `OpenSSH 7.6p1` / `FF 115 ESR`** |
| **Script Score (`85_`/`86_`)** | **`89 / 100`** (`OFC2`) | **`83 / 100`** | **`62 / 100`** |
| **Specialist Composite (`86_`)** | **`76 / 100`** (`OFC2`) | **`74 / 100`** | **`52 / 100`** |
| **Hard Cliffs Hit Simultaneously** | `0` | `0` | **`3`–`5`** (`closed_launchd`, `SkyLight`, `requires_sse41`, `apfs_default`, `dyld 551`) |

*(Baseline `extracted_bins/` census from [85_](85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md): `91` Mach-Os — `ppc_only=45`, `x86_64=41`, `i386=5`, `0` fat binaries. `reroute` [PPC32, `1.65 MB`] has `7,054` symbols; `reroute64` [PPC64 `0xFEEDFACF`, `1.02 MB`] is **`STRIPPED` (`0` syms)**.)*

---

## 2. Upside of Skipping Intermediate Stages (`10.9.5` / `10.10.5` / `10.11.6`)

1. **Eliminates Throwaway Packaging & Validation:** Avoids building, stabilizing, and maintaining 3 intermediate disk slices, kext caches, and userland shims (`10.9.5`, `10.10.5`, `10.11.6`) that are eventually superseded.
2. **Jumps Straight to the Modern Non-Metal Floor:** Immediately targets `10.13.6`'s **`LibreSSL`**, **`OpenSSH 7.6p1`**, modern `Security.framework`, **`Firefox 115 ESR`** userland API floor, and the last `32-bit i386` macOS release.
3. **Reveals the *Real* End-State Blockers Early:** Probing real `10.13.6` binaries exposes exact missing `xnu` syscalls, `dyld` load commands, and `SSE4.1`/`SSE4.2`/`POPCNT` trap sites instead of guessing them from `10.9`/`10.11` proxies.

---

## 3. The 5 Simultaneous Technical Cliffs of a Direct `10.8.5` → `10.13.6` Leap

### Cliff 1 — `SkyLight` Window-Server Split (vs `CoreGraphics`/`WindowServer`)
In `10.12+`, Apple factored the closed-source window server out of `CoreGraphics` into **`SkyLight.framework`**. While `10.13.6` still retains a non-Metal OpenGL fallback (unlike `10.14+`'s `metal_only_windowserver` cliff at `32/100`), debugging `SkyLight` + `CoreAnimation` + `IOGraphicsFamily 2.3.7` / `IONDRVSupport 1.6` simultaneously with a dead `PID 1` or broken `dyld` makes graphics failure diagnosis nearly impossible.

### Cliff 2 — Closed `launchd` v2 / `libxpc` / `os_log`
Skipping `10.9.5` forfeits Apple's **last open-source `PID 1` (`launchd-842.92.1`)** documented in [84_](84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md). Running closed `10.13.6` `x86_64` `launchd` under `reroute64` as `PID 1` imposes translation overhead and crash risk on *every* Mach/XPC IPC message, `posix_spawn`, and `os_log` call during early boot.

### Cliff 3 — `dyld` v3 (`551.4`) / `LC_BUILD_VERSION` / `LC_FUNCTION_STARTS`
Jumping from `dyld-210.2.3` (`10.8.5`) to `dyld-551.4` (`10.13.6`) leaps **341 minor revisions**, introducing newer Mach-O loader expectations (`LC_BUILD_VERSION`, `LC_FUNCTION_STARTS`, weak-symbol/re-export conventions, `LC_MAIN`, and `libsystem` split-library initialization order) that break silently before `main()`.

### Cliff 4 — Stripped `0`-Symbol `reroute64` + Missing `SSE4.1` / `SSE4.2` / `POPCNT`
While PPC32 `reroute` (`1.65 MB`) preserves **`7,054` symbols** (`AES=23`, `SSE3=21`, `SSSE3=3`, `SSE4=0`, `POPCNT=0`, `AVX=0`), PPC64 **`reroute64` (`1.02 MB`) is completely `STRIPPED` (`0` symbols)**. Jumping straight to `10.13.6` exposes `x86_64` system binaries and frameworks to `SSE4.1`, `SSE4.2` (`crc32`, `pcmp*str*`), `POPCNT`, and potentially `AES-NI`/`AVX` instructions inside an un-symbolicated translator.

### Cliff 5 — Kernel ABI Leap (`_nsysent 440` → `~532`, Vouchers, `ulock`, `kevent_id`, `csrctl`, `persona`)
A direct jump demands `~92` new BSD syscall slots plus Mach vouchers (`host_create_mach_voucher_trap`), `ulock_wait`/`ulock_wake`, `kevent_id`/`kevent_qos`, `csrctl` (`0x7F` disabled stub), `persona`, `getattrlistbulk`, and `clonefile` (`ENOTSUP` on `JHFS+`). Debugging all of these at cold boot (`PID 1` panic before `sshd` starts) is far slower than trapping them one syscall at a time inside a live `10.8.5-OFC1` session with `ofc_kdp_debugger.py` (`debug=0x14e`).

---

## 4. De-Risked `chroot` `/Volumes/HS1013_Lab` Bring-Up Protocol (Staged Go/No-Go Gates)

Instead of overwriting or cold-booting `10.13.6`, mount a dedicated `JHFS+` test volume **`/Volumes/HS1013_Lab`** under live **`10.8.5-OFC1`** and climb **4 isolated Go/No-Go gates**:

| Gate | Target Under `/Volumes/HS1013_Lab` (`10.8.5-OFC1` Kernel & `PID 1` Intact) | Pass / Go Criteria | No-Go Fallback |
|---|---|---|---|
| **Gate 0 — Static Inventory** | Mount `10.13.6` `JHFS+` image read-only; scan `LC_BUILD_VERSION` / `LC_LOAD_DYLIB` / `SSE4` opcode histograms on core CLI (`sh`, `ssh`, `openssl`, `curl`). | Exact missing syscall & opcode list recorded offline. | Stay on `10.8.5-OFC2` / `10.9.5` while tooling gaps are closed. |
| **Gate 1 — Minimal CLI `chroot`** | Run `/Volumes/HS1013_Lab/bin/echo` and `openssl version` under `reroute64` with `REROUTE_GL_NO_DCBZ=1 REROUTE_CAREFUL=7`. | Zero illegal-instruction (`SIGILL`) or `dyld` aborts; exit `0`. | Cross-map `reroute` (`7,054` syms) → `reroute64` (`0` syms) & lower missing `SSE4`/`POPCNT` ops first. |
| **Gate 2 — Crypto & Network CLI** | Verify `OpenSSH 7.6p1` (`ssh -V`, Ed25519 keygen) and `LibreSSL` TLS 1.2/1.3 loopback inside `chroot`. | Clean TLS handshake & SSH binary execution without kernel panic. | Add targeted `xnu-ml-ppc-kt` syscall shims (`ulock`, `kevent_id`, `getattrlistbulk`) tested via `KDP`. |
| **Gate 3 — Isolated Boot Attempt** | Only after Gates 0–2 pass: copy `10.13.6` to spare `JHFS+` slice (`disk0s5`), keep `10.8.5-OFC1` untouched on `disk0s4`, test `launchd` + `SkyLight` OpenGL fallback with `debug=0x14e`. | Multi-boot `OFC-BIOS v2.1.3` selects `10.13.6` while `10.8.5-OFC1` stays instant fallback. | Fall back immediately to `10.9.5` (`launchd-842.92.1` open `PID 1`) or `10.11.6` (`CoreGraphics` OpenGL). |

---

## 5. Project-Goal Significance & High-Impact Takeaways

1. **Best of Both Worlds (`Conditional Hybrid`):** A cold-boot leap directly to `10.13.6` fails on 5 coupled cliffs at once, whereas a **`chroot` `/Volumes/HS1013_Lab` probe inside live `10.8.5-OFC1`** keeps our bootable beachhead 100% safe while giving immediate visibility into real `10.13.6` `dyld`/`SSE4`/`syscall` failures.
2. **Protects Open-Source `PID 1` Insurance (`10.9.5`):** Keeping `10.9.5` (`launchd-842.92.1`, `83/100`) and `10.11.6` (`CoreGraphics` OpenGL, `76/100`) ready as fallback milestones guarantees the project never dead-ends on closed `10.13.6` `launchd` v2 or `SkyLight`.
3. **Focuses Reverse-Engineering Effort Where It Pays Most:** Cross-mapping `reroute`'s **`7,054` symbols** into stripped **`reroute64` (`0` syms)** and lowering **`SSE4.1`/`SSE4.2`/`POPCNT`** unlocks *both* `10.8.5-OFC2` modern apps AND the `10.13.6` ceiling.



