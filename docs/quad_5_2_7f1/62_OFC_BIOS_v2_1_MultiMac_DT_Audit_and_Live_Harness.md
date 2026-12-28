# 62 — OFC-BIOS v2.1 Multi-Mac Real-DT Simulator, 9-Module Suite Auditor, 12-File Stager & Live 7-Tab Harness (`WP-C` / `62A`)

**Worker:** 3rd Worker — Gemini Helium (Medium) (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Assignment:** `WP-C` / Task `62A` (Offline Only — zero touches to `192.168.10.200`, `README.md`, `State.md`, or `git`)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

| Deliverable | File | Selftest Status |
|---|---|---|
| 9-Module Suite Auditor | [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py) → `master_audit_report.json` | `PASS` — `PASS=7 FAIL=0 PENDING=2 collisions=0 traps_ok=True` (7/7 synthetic traps green, incl. `< 60,000 B` ceiling & `#6/#7` pump write rejection) |
| 12-File Stager | [stage_and_verify_ofc_bios_v2.py](../../ofc-bios/stage_and_verify_ofc_bios_v2.py) | `READY` — `12` `Str31`-safe entries, Py2.5 checks `passed=True` (2/2), `dry_stage_only=True flip_boot=False`; waiting only on peer files `ofc_bios_3d.fth` & `ofc_bios_dtmap.fth` |
| Live 7-Tab Verifier | `verify_ofc_bios_v2_live.py` | `PASS` — `127.0.0.1` simultaneous UDP+TCP loopback green, `tab_a..tab_g`, Tab `0` 3D/DT/scoped-boot checks, colon-wrapped probes (zero bare interpret-mode `if/else/then`) |
| Multi-Mac Real-DT Sim | `test_bios_v2_1_multi_mac_dt_sim.py` → `multi_mac_dt_sim_report.json` | `PASS` — `6` Mac profiles (`2` REAL, `4` synthetic), `Quad=10/10`, `iMac=10/10`, `3D profiles 0..5 exact` |

---

## Key Updates & Real-DT Discoveries

### 1. 9-Module Suite Auditor (`audit_ofc_bios_v2_suite.py`)
- Expanded `EXPECTED_MODULES` to **9** modules by adding `ofc_bios_3d.fth` and `ofc_bios_dtmap.fth` (gracefully reported as `PENDING` until emitted by peers).
- Enforced **`ofc_bios_v2.fth < 60,000 B`** (`MAX_BIOS_V2_BYTES = 60_000`) to protect the Stage-0 `0x10000` (`65,536 B`) `alloc-mem` buffer (currently `37,010 B`).
- Preserved the exact single-line `_b2_fsc` MAX-air-fan allowlist (`ofc_bios_v2.fth`, `ofc_bios.fth`, `ofc_boot.fth`) and `#6/#7` pump write rejection.
- Added two new synthetic traps (`catches_bios_v2_oversize`, `catches_pump_fan_write`); all **7/7** traps pass (`traps_ok=True`).

### 2. 12-File Stager (`stage_and_verify_ofc_bios_v2.py`)
- Added `(BUILD_DIR / "ofc_bios_3d.fth", "/ofc_bios_3d.fth", "forth")` and `(BUILD_DIR / "ofc_bios_dtmap.fth", "/ofc_bios_dtmap.fth", "forth")` (`12` total staged entries, all `Str31 <= 21` chars).
- Switched pre-flight gate to `expected_forth = len(suite_aud.EXPECTED_MODULES)` (`9`).
- Preserved Python 2.5 `REMOTE_PY25_SHA256_SCRIPT` (`import hashlib, os, sys` — zero `json`), default scratch SSH key, `/ofc_boot_v1_2_bak.fth` backup guard, and safe defaults (`dry_stage_only=True`, `flip_boot=False`).

### 3. Live 7-Tab Verifier (`verify_ofc_bios_v2_live.py`)
- Captures all **7** `1280×800` VRAM tabs (`live_bios_v2_tab_a.png` .. `live_bios_v2_tab_g.png`).
- On Tab `0` (`[F1] System`), verifies:
  - 3D model rotation (`ofc-3d-init` → `ofc-3d-step` → `ofc-3d-yaw`)
  - Interactive DT node selection (`1 dtm-nav` → `dtm-sel` → restore `9`)
  - Scoped boot key safety (non-destructive `_ob_tab` + `$find` on `_b2_sc_boot`, never invoking `mac-boot`)
- **Fixed interpret-mode module probes:** wrapped `$find if ... else ... then` inside temporary flat colon definitions (`_vp_f2`, `_vp_f3`, `_vp_fv`) so zero bare interpret-mode `if/else/then` tokens ever execute over UDP `:4242`, keeping `depth == 0`.
- Preserved `udp.sock.settimeout(5.0)` guard (`finally:` restores `1.0`), simultaneous `UDP :4242` + `TCP :23` Telnet check, SMU fan tachs (`0,1,2,3,4,5,6,8`) + `SATN` temps, and clean OS X `10.5.8` SSH return check.

### 4. Multi-Mac Real-DT Simulator (`test_bios_v2_1_multi_mac_dt_sim.py`)

| Profile ID | Model | Source | Rows | Nodes Found | Absent Fallbacks |
|---:|---|---|---:|---:|---|
| `0` | `PowerMac11,2` (G5 Quad) | **REAL** (`quad_devicetree.jsonl`) | `193` | `10/10` | `[]` |
| `1` | `PowerMac12,1` (iMac G5 iSight) | **REAL** (`devicetree_manifest.jsonl`) | `135` | `10/10` | `[]` |
| `2` | `PowerMac7,3` (Dual G5 Tower) | Synthetic | `8` | `10/10` | `[]` |
| `3` | `RackMac3,1` (Xserve G5 1U) | Synthetic | `7` | `9/10` | `['display_gpu']` |
| `4` | `PowerMac10,1` (Mac mini G4) | Synthetic | `6` | `10/10` | `[]` |
| `5` | `PowerMac3,6` (PM G4 MDD) | Synthetic | `6` | `9/10` | `['i2c']` |

> [!IMPORTANT]
> **Real-DT Catch — `/ht/pci/bcom5714`:** On the real `PowerMac11,2` G5 Quad DT (`quad_devicetree.jsonl`, lines 34 & 40), Apple named both Broadcom BCM5714 GbE nodes **`bcom5714`** (NOT `bcm5714` and NOT `ethernet`). Our first simulator run caught this immediately (`9/10, absent=['ethernet']`). Adding `"bcom5714"` brought the Quad to **`10/10`**. Worker 2's `ofc_bios_dtmap.fth` should match `bcom5714` so the Quad's dual GbE lights up in the interactive DT map!

---

## Project-Goal Significance & High-Impact Takeaways

1. **Real-Hardware DT Testing Caught `bcom5714` Before Live Bring-Up:** Testing against the actual `PowerMac11,2` (`193` nodes) and `PowerMac12,1` (`135` nodes) JSONL captures prevented a silent missing-Ethernet node bug on the Quad (`bcom5714` vs `bcm5714`).
2. **Stage-0 Memory Ceiling & Pump Safety Now Enforced Automatically:** `audit_ofc_bios_v2_suite.py` enforces `ofc_bios_v2.fth < 60,000 B` (currently `37,010 B`, leaving `22,990 B` headroom below `0x10000`) and rejects any `#6/#7` LCS pump write with verified synthetic traps.
3. **Zero-Risk Live 7-Tab & Interpret-Mode Harness:** Colon-wrapping `$find` probes in `verify_ofc_bios_v2_live.py` removes the last interpret-mode `if/else/then` hazard over `OFC-Link` UDP `:4242` while verifying all 7 tabs, 3D rotation, DT node selection, and scoped boot keys non-destructively.
