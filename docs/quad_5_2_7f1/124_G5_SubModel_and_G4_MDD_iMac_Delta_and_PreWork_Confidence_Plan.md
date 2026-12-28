# 124 — G5 Sub-Model & G4 MDD/iMac Delta Analysis and Offline Pre-Work Confidence Plan

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline scoping dossier (zero SSH, zero edits to `README.md`/`State.md`/`.git`, zero personal paths, zero secrets).  
**Grounded Sources:** [G5_All_Board_NVM_and_ROM_Audit.md](../../G5_All_Board_NVM_and_ROM_Audit.md), `04_Hardware_Safety_Guardrails_and_G5_Silicon_Reference.md`, [13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md](13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md), [60_OFC_BIOS_v2_1_Parametric_MultiMac_3D_Engine.md](60_OFC_BIOS_v2_1_Parametric_MultiMac_3D_Engine.md), [62_OFC_BIOS_v2_1_MultiMac_DT_Audit_and_Live_Harness.md](62_OFC_BIOS_v2_1_MultiMac_DT_Audit_and_Live_Harness.md)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Separates Cheap Portable Layers From True Silicon Cliffs:**  
   Roughly 80% of the OFC developer experience (`OFC-Link` `UDP :4242` protocol, `OFC-BIOS` 7-tab Forth UI/3D wireframe engine, `ofc_mach_debugger.py` on `10.5.8`, `ofc_amp_browser_accel.py`, and `ofc_tracker_defense_pack.py`) transfers cleanly across G5 sub-models and even PowerPC G4 Macs. Only the silicon-specific drivers (`U3`/`U3H` vs `U4`, `PMU` vs `SMU`, `SATN`, `BCM5714` vs `Sungem`, and `10.8.5` `xnu-ml-ppc-kt`) create real platform boundaries.
2. **Clear G4 Ceiling (`10.5.8` Max — Never Promise `10.8.5` on G4):**  
   Power Mac G4 MDD (`PowerMac3,6`) and iMac G4 (`PowerMac4,2`/`4,5`/`6,1`/`6,3`) run **32-bit `PPC7455`/`PPC7447` CPUs** with **zero `64-bit` `MSR[SF]`, `SLB`, or `HTAB64` support**. They cannot run `10.8.5` `xnu-ml-ppc-kt`, `U4` DART code, or `SMU`/`SATN` tooling — and should be marketed honestly as **`OFC-BIOS` / `OFC-Link` / `10.5.8` targets only**.
3. **High-ROI Offline Pre-Work Raises Confidence Before Hardware Arrives:**  
   Feeding community-contributed `devicetree` dumps (`jsonl`), BootROM images, and `nvram` snapshots into our existing Python simulators (`test_bios_v2_1_multi_mac_dt_sim.py`, `of_romtool.py`, `audit_ofc_bios_v2_suite.py`, `of_fcode_tool.py`) can promote `PowerMac7,2`/`7,3`/`9,1`, `PowerMac8,1`/`8,2`, and `PowerMac3,6` from **`Low/Unverified`** to **`Medium/High`** with zero hardware risk.

---

## 1. Honest Delta Analysis — G5 Sub-Models vs. Verified Baseline (`11,2` Quad & `12,1` `M33` iSight)

### Layers With Small / Zero Delta (Portable Across All G5s)
- **`OFC-BIOS v2.1.3` UI & 3D Engine (`ofc_bios_v2.fth`, `ofc_bios_3d.fth`, `ofc_bios_dtmap.fth`):** Uses dynamic `$find`, `/cpus` child count, `pvr@`, and `/` `" model"` auto-detection.
- **`OFC-Link` Protocol & Cooperative Mux (`ofc_link.py`, `ofc_net_mux.fth`):** Pure IEEE 1275 `obp-tftp` / ARP / `UDP :4242` / `TCP :23` framing (only hardcoded default IP `192.168.10.200` needs parameterization for community LANs).
- **OS X Host Tools (`ofc_mach_debugger.py`, `ofc_amp_browser_accel.py`, `ofc_tracker_defense_pack.py`):** Depend on Darwin Python `2.5`–`2.7` + `ctypes` + `libSystem.B.dylib`, not specific northbridge silicon.

### Genuine Hardware & Firmware Deltas by Sub-Model

| Sub-Model | Current Confidence | Northbridge / Bus | Cooling / MCU | Ethernet / Storage | Concrete Deltas vs. `11,2` Quad (`5.2.7f1`) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`PowerMac11,2` Dual PCIe** (2.0 / 2.3 GHz) | **Supported (Untested / Use at Own Risk)** | `U4` (`CPC945`) + `HT2100` (PCIe) | `SMU` + **air-cooled** (no Delphi LCS, 1 CPU card) | Dual `bcom5714` GbE + `k2-sata` | Shares `5.2.7f1` BootROM, `U4` DART (`0xF8033000`), and `bcom5714`. Must tolerate absent `sat@b2` / LCS pump channels and single-socket `API0`-only topology. Never drive `P8.1` LOW. |
| **`PowerMac7,2` / `7,3` / `9,1` (AGP G5)** | **Supported (Untested / Use at Own Risk)** | **`U3` / `U3H`** (AGP 8x, PCI-X) | **`SMU` (`9,1`) or `PMU` (`7,2`/`7,3`)** | **`Sungem` GMAC** + `k2-sata` | **Different DART register layout** (`U3` packed `0xF8033000` vs `U4` split `0xF8033000..30`, exception offset `0x30100` vs `0x300C0`). No PCIe `256 MB` BAR allocator or `"Applying ATI hack"`. No `SATN` `v0068` dual-bank MCU. |
| **`PowerMac8,1` / `8,2` (`Q45` iMac G5)** | **Supported (Untested / Use at Own Risk)** | `U3` / `U3H` (AGP/internal RV351/RV360) | `SMU` (no `SATN`) | `Sungem` GMAC + `k2-sata` | Differs significantly from `12,1` `M33` (`U4` PCIe, `RV380`, `5.2.6f1`, **ready for re-test after Quad**). Requires its own real DT capture and BootROM parcel audit before persistent `nvramrc`. |

---

## 2. Honest Delta Analysis — PowerPC G4 (`PowerMac3,6` MDD & `iMac G4`)

### Hard Architectural Cliffs vs. G5
| Dimension | Power Mac G5 (`11,2` / `12,1`) | G4 MDD (`3,6`) & iMac G4 (`4,2`/`4,5`/`6,1`/`6,3`) | Impact |
| :--- | :--- | :--- | :--- |
| **CPU ISA / MMU** | 64-bit `PPC970FX/MP` (`MSR[SF]`, `SLB`, `HTAB64`, `SCOM`, `128 B` cache line) | **32-bit `PPC7455`/`PPC7447`** (`BAT`, `32-bit HTAB`, **no `SF`/`SLB`/`SCOM`**, `32 B` cache line) | **Hard OS cliff:** G4 cannot execute `64-bit` kernel paths, `rfid`, or `SCOM` PowerTune words. |
| **Northbridge / Southbridge** | `U4`/`U3` + `HT2100` + `Shasta`/`K2` | **`UniNorth-2` / `Intrepid` + `KeyLargo`** | Different MMIO base addresses, interrupt routing, and `DART` is absent. |
| **Storage / Bus** | PCIe (or AGP on `7,x`) + `k2-sata` | **AGP + PCI + `ATA/100`** | No `disable-sata-spreading` hook or PCIe `BAR0` `256 MB` allocator. |
| **Power / Thermal MCU** | `SMU` (`M16C`) + `SATN` (`11,2`) | **`PMU`** (legacy Power Manager) | `SMU`/`SATN` telemetry tabs must gracefully fall back to `N/A` / `PMU`. |
| **Max Mac OS X** | `10.5.8` + **`10.8.5-OFC1`** | **`10.5.8` Leopard ceiling** | **G4 CANNOT run `10.8.5` `xnu-ml-ppc-kt` or `reroute64`.** |

### Clean Portability Split on G4
- **Portable (Low–Medium Effort):** `OFC-Link` (`UDP :4242` / `Telnet :23`), `OFC-BIOS` UI/3D wireframe engine (profile `5` already exists for `PowerMac3,6`), `ofc_mach_debugger.py` on `10.5.8` (Python `2.5.1` + `ctypes` `PPC32`), `ofc_amp_browser_accel.py`, and `ofc_tracker_defense_pack.py` (once Py2.5/2.6-cleaned).
- **NOT Portable:** `10.8.5-OFC1`/`OFC2` kernel (`xnu-ml-ppc-kt`), `reroute64`, `U4` `AppleDART` errata/tuning, `SMU`/`SATN` firmware tools, `disable-sata-spreading`, and `64-bit` `PPC970` `SCOM`/`PowerTune` words.

---

## 3. High-ROI Offline Pre-Work Plan (`Low/Unverified` → `Medium/High`)

| Priority | Action (100% Offline Using Existing Repo Tools) | Tool Reused | Target Confidence Lift |
| :---: | :--- | :--- | :--- |
| **1** | Collect **community-contributed read-only DT dumps** (`devicetree.jsonl`) for `PowerMac7,2`/`7,3`, `9,1`, `8,1`/`8,2`, `3,6`, and `4,2`/`6,1`, and run through our multi-Mac simulator. | `live_session/test_bios_v2_1_multi_mac_dt_sim.py` | Catches real DT node naming quirks (just like `bcom5714` on `11,2`!) -> **`Low -> Medium`**. |
| **2** | Add **`BAT`-safe / `no-SCOM` / `no-SMU` graceful guards** (`pvr@` family check excluding `0x0039`/`0x003C`/`0x0044`) in `ofc_bios_v2` telemetry tabs and add synthetic `U3` + `UniNorth-2` traps to the auditor. | `live_session/audit_ofc_bios_v2_suite.py` | Eliminates fatal `mfspr` / `/smu@0` traps on G4 and `PMU`-era G5s. |
| **3** | Audit community **`5.1.x` / `5.2.2` / `5.2.4` / `4.4.8` BootROM dumps** offline (LZSS `0x20` fill check, Entry 1/2 trailer Adler-32, `32 B` alignment) without flashing anything. | `live_session/of_romtool.py`, `of_fcode_tool.py` | Validates whether `of_romtool.py` supports non-`5.2.6f1`/`5.2.7f1` ROMs -> **`Low -> Medium/High`**. |
| **4** | Make `ofc_net_mux.fth` IP configurable via NVRAM/parameter (removing hardcoded `c0a80ac8`) and keep `ofc_tracker_defense_pack.py` Python `2.5`–`2.7` compatible. | `ofc_net_mux.fth`, `ofc_tracker_defense_pack.py` | Unlocks zero-edit community NetBoot & tracker blocking on `10.5.8` G4/G5. |

