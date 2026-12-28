# 64c — Live `0xA4` `EDGE` SPD Write-Protect Probe Harness, Split-RPC `f2`/`f5` Fix & 10-Module Suite / 13-File Stager (`Task 64C`)

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Task:** `64C` (Strictly offline — zero live touches, zero `State.md`/`README.md`/Worker 1–2 edits, zero git actions)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

| Deliverable | File | Selftest Status |
|---|---|---|
| Live `0xA4` `EDGE` WP + `U4 MC` + `F2` Harness | `probe_live_edge_spd_and_u4.py` | `PASS` — `rpcs=7, wp=WP_UNLOCKED_RESTORE_OK, pop_mask=0x07, fans=8, temps=4, 0 forbidden tokens` |
| Split-RPC `f2`/`f3`/`f5` Fix | `verify_ofc_bios_v2_live.py` | `PASS` — `127.0.0.1` simultaneous UDP+TCP loopback green; 2-step load-then-exec avoids OF `-13` |
| 10-Module Suite Auditor | [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py) → `master_audit_report.json` | `PASS` — `PASS=9 FAIL=0 PENDING=1 collisions=0 traps_ok=True` (`9/9` synthetic traps green) |
| 13-File Stager | [stage_and_verify_ofc_bios_v2.py](../../ofc-bios/stage_and_verify_ofc_bios_v2.py) | `READY` — `13` `Str31`-safe entries, Py2.5 `2/2` passed, `dry_stage_only=True flip_boot=False`; waiting only on `ofc_spd_retag.fth` |

---

## Key Implementation Details

1. **Split-RPC `0xA4` `EDGE` WP + `U4 MC` Probe (`probe_live_edge_spd_and_u4.py`):**
   - Uses `hud_pause.lock` inside `try/finally`, native `ssh -i` with `SSH_LEGACY_OPTS`, `udp.sock.settimeout(5.0)` (restores `1.0` in `finally:`).
   - Executes every load and call in **separate `eval_forth` RPCs** (verified by mock server assertions):
     1. Pause countdown (`1 to _ob_pause`)
     2. Load `" hd:3,\ofc_u4_spd.fth" _v12_eval` (auto-runs `ofc-u4-dimm-status` + `ofc-spd-scan-all`)
     3. Call `ofc-edge-a4-wp-probe` → parses `WP_UNLOCKED` + `RESTORE_OK` vs `WP_LOCKED`
     4. Load `" hd:3,\ofc_bios_mem_f2.fth" _v12_eval`
     5. Call `ofc-bios-f2` → parses `f2-pop-mask` (expect `0x07` for `2×Nanya + 1×EDGE`)
     6. Capture `captures/ofc_bios_v2_build/live_bios_v2_tab_a.png` (`1280×800` VRAM)
     7. Poll SMU fan tachs (`0,1,2,3,4,5,6,8`) + `SATN` core temps, return cleanly to OS X `10.5.8` (`1 to _ob_go`)
   - Saves JSON report to `captures/quad_ddr2_45gb_rescue/live_edge_a4_wp_and_u4_report.json`.

2. **Fixed `f2`/`f3`/`f5` Open Firmware `-13` Risk (`verify_ofc_bios_v2_live.py`):**
   - Each module probe now splits into two separate `eval_forth` calls: (1) load via `_v12_eval`, (2) execute newly defined words (`ofc-f2-memmap f2-tot-mb u. depth u.`, `f3-exp-chk u. depth u.`, `ofcv-status depth u.`).

3. **`ofc_spd_retag.fth` Safety Allowlist & 10-Module / 13-File Gate:**
   - Added `ofc_spd_retag.fth` to `EXPECTED_MODULES` (`10` total) and `stage_and_verify_ofc_bios_v2.py` (`13` total, `Str31` len `17`).
   - Enforces two new synthetic traps in `audit_ofc_bios_v2_suite.py`:
     - `catches_retag_missing_edge_guard`: rejects `ofc_spd_retag.fth` lacking `EDGE` `b[31] == 0x80` signature guard.
     - `catches_retag_autowrite_eof`: rejects any auto-executing `ofc-spd-w` / `ofc-spd-retag-400` at EOF.
   - Preserves Python 2.5 `REMOTE_PY25_SHA256_SCRIPT` (`import hashlib, os, sys`, zero `json`).

### Exact Selftest Outputs
```text
[PASS] probe_live_edge_spd_and_u4 selftest OK (127.0.0.1:63562): rpcs=7, wp=WP_UNLOCKED_RESTORE_OK, pop_mask=0x07, fans=8, temps=4, 0 forbidden tokens.
=== ALL CP-3 VERIFY_OFC_BIOS_V2_LIVE SELFTESTS PASSED 100%! ===
[OK] Wrote master_audit_report.json: PASS=9 FAIL=0 PENDING=1 collisions=0 traps_ok=True
[PASS] selftest OK: all synthetic safety/compiler traps verified.
```

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Risk Definitive Answer on `EDGE` SPD Write-Protect (`0xA4`):** `probe_live_edge_spd_and_u4.py --run-live --reboot` gives Coordinator a single command to prove `WP_UNLOCKED` + `RESTORE_OK` vs `WP_LOCKED` on the live `J6900` stick while simultaneously capturing `U4 MC` `0xF8002200..2240`, `SMU 0x39`, and `MAX FANS ACTIVE` Tab A telemetry.
2. **Eliminates OF `-13` Lookup Failures During Live Probes:** Splitting `_v12_eval` file loads from word execution in both `probe_live_edge_spd_and_u4.py` and `verify_ofc_bios_v2_live.py` prevents Open Firmware from failing word lookups before compilation.
3. **Hard Safety Gate on Future SPD Retagging (`ofc_spd_retag.fth`):** The updated master auditor (`9/9` traps green) mechanically enforces both the `EDGE` `b[31] == 0x80` signature guard and the zero-auto-write-at-EOF rule before any retag script can ever be staged to hardware.
