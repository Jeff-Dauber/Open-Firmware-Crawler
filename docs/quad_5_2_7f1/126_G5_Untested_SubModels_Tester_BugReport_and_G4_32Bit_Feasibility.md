# 126 — Untested G5 Sub-Models, Privacy-Safe Tester Bug-Report System & G4 32-Bit Feasibility

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline design & feasibility dossier (zero SSH, zero edits to `README.md`/`State.md`/`.git`, zero personal paths, zero secrets).  
**Grounded Sources:** [124_G5_SubModel_and_G4_MDD_iMac_Delta_and_PreWork_Confidence_Plan.md](124_G5_SubModel_and_G4_MDD_iMac_Delta_and_PreWork_Confidence_Plan.md), [84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md](84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md), [62_OFC_BIOS_v2_1_MultiMac_DT_Audit_and_Live_Harness.md](62_OFC_BIOS_v2_1_MultiMac_DT_Audit_and_Live_Harness.md)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Clear, Honest Release Tiering Unblocks Community G5 Testing Without Over-Claiming:**  
   Classifying remaining G5 sub-models (`11,2` Dual PCIe, `7,2`/`7,3`/`9,1` AGP, `8,1`/`8,2` `Q45`) as **"Supported (Untested / Use at Own Risk)"** — while marking **`PowerMac12,1` `M33` iMac G5 iSight** ready for re-test right after the Quad — invites safe tester feedback with explicit hardware guardrails.
2. **One-Command Privacy-Safe Bug-Report Pipeline Turns Testers Into Real-DT Contributors:**  
   A single `ofc_link.py bugreport --out ofc_report.zip` (paired with `[F7] Net/Diag` in `OFC-BIOS` and `GET /bugreport` on Mission Control `127.0.0.1:4249`) captures the exact telemetry needed (`devicetree`, `pvr@`, ROM version, `SMU`/`PMU`/`SATN` status, log tail) while auto-scrubbing SSIDs, BSSIDs, usernames, serials, MLBs, and MACs before upload to GitHub Issues.
3. **Straight Answer on G4 (`10.8.5` / `reroute64` = Impractical):**  
   A G4 **32-bit `OFC-Link` / `OFC-BIOS` / `10.5.8` utility release** is completely practical and worthwhile. Porting **`10.8.5-OFC1` (`xnu-ml-ppc-kt`) or `reroute64`** to 32-bit `PPC7455/7447` G4s is **impractical and too slow** due to hard 64-bit `PPC970` architectural dependencies (`MSR[SF]`, `SLB`, `HPT64`, `SCOM`, and a `PPC64` `0xFEEDFACF` translator host).

---

## 1. Updated G5 Sub-Model Support Matrix

| Sub-Model | Release Tier / Status | Key Prep Items & Safety Guardrails |
| :--- | :--- | :--- |
| **`PowerMac11,2` G5 Quad** (`5.2.7f1`) | **Supported (Live-Verified — Primary)** | Keep `42 B` `1.25 GHz` SCOM cure; never drive `P8.1` LOW or touch pumps `#6`/`#7`. |
| **`PowerMac12,1` `M33` iMac G5 iSight** (`5.2.6f1`) | **Supported (Ready for Re-Test After Quad)** | `135`-node REAL DT (`10/10`) + `of_romtool.py` round-trip + `JC150` override bus already verified; re-test latest `OFC-BIOS v2.1.3` / `OFC-Net` post-Quad. |
| **`PowerMac11,2` Dual PCIe** (2.0 / 2.3 GHz) | **Supported (Untested / Use at Own Risk)** | Shares `5.2.7f1`, `U4` (`CPC945`), `HT2100`, `bcom5714`. Handle absent `sat@b2`, air-cooled fan map (no LCS pumps), single-socket `API0` only. Never drive `P8.1` LOW. |
| **`PowerMac7,2` / `7,3` / `9,1` (AGP G5)** | **Supported (Untested / Use at Own Risk)** | Gate on `pvr@` + northbridge rev: `U3`/`U3H` DART differs from `U4` (`0x30100` vs `0x300C0`), `PMU` (`7,2`/`7,3`) vs `SMU` (`9,1`), `Sungem` GMAC vs `bcom5714`, AGP vs PCIe. |
| **`PowerMac8,1` / `8,2` (`Q45` iMac G5)** | **Supported (Untested / Use at Own Risk)** | Distinct from `M33`: `U3`/`U3H`, `SMU` (no `SATN`), `Sungem` GMAC, internal `RV351`/`RV360`. Require read-only DT dump first before any persistent `nvramrc`. |

---

## 2. Privacy-Safe Community Tester Bug-Report System Design

```mermaid
flowchart LR
    BIOS["OFC-BIOS [F7] Net/Diag\n(Compact diag bundle in\nRAM / 'OFCV' slot)"]
    LINK["OFC-Link Host CLI\nofc_link.py bugreport\n--out ofc_report.zip"]
    MC["Mission Control\n127.0.0.1:4249/bugreport\n(1-Click Download)"]
    SCRUB["Auto-Scrubber\n(Redacts SSID, BSSID, user,\nserial, MLB, MAC, IP)"]
    GH["User Reviews & Uploads\nto GitHub Issues"]

    BIOS --> LINK
    BIOS --> MC
    LINK --> SCRUB
    MC --> SCRUB
    SCRUB --> GH
```

### Collected Payload (Read-Only, `< 256 KB` Compressed)
1. **`summary.json`:** `model`, `pvr@`, BootROM version, `OFC-BIOS` version, RAM total (`12 B` `/memory@0` tuple check), active transport (`:4242`/`:23`/`:22`), OS version (`none`/OF vs `10.5.8`/`10.8.5`).
2. **`devicetree_summary.jsonl`:** Node paths, `compatible`, `device_type`, `reg` sizes — **omitting** `serial-number`, `mlb`, `local-mac-address`, and `nvram` raw secrets.
3. **`thermal_status.txt`:** Read-only `SMU` / `PMU` / `SATN` presence, fan RPMs, die temperatures (zero writes!).
4. **`logs_tail.txt`:** Last `200` lines of `OFC-Link` / Mission Control / `ofc_mach_debugger` session logs.
5. **`scrub_manifest.json`:** Exact counts of every redacted field class so the tester can audit what was stripped before uploading.

### Mandatory Auto-Scrub Rules (Host-Side Before Zipping)
- Replace **Wi-Fi SSIDs / BSSIDs**, **host & target usernames / home paths**, **board serial numbers & MLBs**, **MAC addresses** (preserving only the first 3 OUI bytes if needed, e.g., `00:14:51:xx:xx:xx`), and **non-RFC1918 public IPs** with deterministic tokens (`<REDACTED_SERIAL>`, `<REDACTED_MAC>`, `<USER>`).
- Never include raw NVRAM dumps, SSH keys, or passwords.
- Provide a `--dry-run` flag displaying exact zip contents before writing.

---

## 3. Honest G4 32-Bit Feasibility & 64-Bit Dependency Audit

### Exact 64-Bit Dependencies Blocking G4 (`PPC7455` / `PPC7447`)
| Dependency | G5 (`PPC970FX/MP`) | G4 (`PPC7455`/`7447`) | Blocker Severity |
| :--- | :--- | :--- | :---: |
| **`MSR[SF]` (64-bit mode) + `rfid`** | Hardware native (`IBM MSB-0 bit 0`) | **Absent** (32-bit `rfi` only) | **Hard** |
| **`SLB` + `HPT64` (`SDR1` 64-bit)** | Hardware native | **Absent** (32-bit `BAT` + `HTAB32`) | **Hard** |
| **`SCOM` (`SPR 276/277`) / PowerTune** | Hardware native | **Absent** | **Hard** |
| **`xnu-ml-ppc-kt` (`10.8.5` kernel)** | Built for `PPC970` + `U4`/`DART` | No `UniNorth-2`/`BAT`/`32-bit` support | **Hard** |
| **`reroute64` (`0xFEEDFACF` `PPC64`)** | Runs natively as 64-bit guest host | **Cannot execute `PPC64` binaries** | **Hard** |

### Verdict: What *Is* vs. *Is Not* Feasible on G4
- **Feasible & Recommended (`32-bit G4 Edition`):**
  - `OFC-Link` (`UDP :4242` / `Telnet :23`) and `OFC-BIOS` UI/3D wireframe (profile `5` for `PowerMac3,6`)
  - `ofc_mach_debugger.py` on **Mac OS X `10.5.8`** (built-in Python `2.5.1` + `ctypes` `PPC32`)
  - `ofc_amp_browser_accel.py`, `ofc_tracker_defense_pack.py` (once Py2.5-safe), and `ofc-pkg`
- **Impractical / Too Slow (Explicit Non-Goal):**
  - Porting **`10.8.5-OFC1` (`xnu-ml-ppc-kt`)** or **`reroute64`** (`x86_64` translation on a 32-bit `PPC7455/7447` host) is **impractical**: it would require rewriting the entire `64-bit` MMU/translation layer, `UniNorth-2`/`KeyLargo` platform kexts, and running software-emulated 64-bit integer arithmetic on a single-issue/dual-issue 32-bit core at unacceptable speed.

