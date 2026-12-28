# 58 — OFC-BIOS v2.0 Phase 2 ML-PPC 10.8.5 Preflight Cross-Check & Extended Vault Tests

**Worker:** 3rd Worker — Gemini Helium (Medium) (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Tasks:** `58A` (`audit_phase2_ml_ppc_vs_bios_v2.py`), `58B` (`ofc_coredump_browser.py` extended unit tests), plus full `57C` re-audit (`CP-2` green!)  
**Contract:** [55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md](55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

| Check | Script / Output | Result |
|---|---|---|
| `58A` Phase 2 vs `OFC-BIOS v2.0` | `audit_phase2_ml_ppc_vs_bios_v2.py` → `phase2_bios_v2_preflight.json` | `PASS` — `overall_ok: true`, `7/7` bundle SHA-256 verified, `14` kexts + `AirPortBrcm43xx` quarantine, `hd:5 BootX`, `REROUTE_GL_NO_DCBZ=1` |
| `58B` Extended `OFCV` Vault Tests | [ofc_coredump_browser.py](../../debug-suite/host/ofc_coredump_browser.py) → `coredump_browser_selftest.json` | `PASS` — `ext_tests=5/5 PASS` (8-slot mixed CRC, truncated tail bounds-guard, empty vault, short header, bad magic) |
| `57C` Master Suite Audit (`CP-2`) | [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py) → `master_audit_report.json` | **`PASS=7 FAIL=0 PENDING=0 collisions=0 traps_ok=True`** |

---

## 58A — Phase 2 `ML-PPC 10.8.5` vs `OFC-BIOS v2.0` Cross-Check

- **Bundle integrity (`7/7` OK):** All 7 files in `captures/ml_ppc_quad_port_build/phase2_bundle/` match their `phase2_plan_summary.json` byte sizes and SHA-256 hashes; `disk0s3` protected, `64 GiB` `disk0s5` (`ML-PPC-10.8.5`), `>= 100 GiB` free guard, DMG size verified (`cached_md5 = efed58c0a627c48385cdab1b7de8a562`).
- **Boot path & args (`OK`):**
  - `ofc_bios_v2.fth` lines 538–539 boot `hd:5,\System\Library\CoreServices\BootX` with `-v keepsyms=1`.
  - `launchd.conf` sets `REROUTE_GL_NO_DCBZ=1` and `REROUTE_CAREFUL=7`.
- **Kext-skew rules (`14` synced + quarantine):**
  - `IOPlatformPluginFamily.kext`: `3.4.0a20` (skewed) → `3.4.0a17` (cohesive)
  - `AppleSMUMonitor.kext`: `1.8d1` → `1.9d0`
  - `IOI2CSMUSat.kext`: `1.8d1` → `1.9d0`
  - `IONDRVSupport.kext`: `1.6` → `1.7.3`
  - `AirPortBrcm43xx.kext` quarantined in `ofc_phase2_ml_ppc_installer.py`.
- **Optical `4000–8000 bps` panic-stream compatibility:**
  - `osx_boot_beacon_remote.py` currently runs at `1,000 bps` (`SR=48000`, `BIT_SAMPLES=48`, `F0=1500 Hz`, `F1=3000 Hz`, `crc16_x25`).
  - All three higher tiers (`4000/6000/8000 bps`) yield exact integer samples/bit (`12 / 8 / 6 spb`) and fit cleanly under the `24 kHz` Nyquist limit at `48 kHz`.
- **`OFCV` crash-vault & symbols:**
  - `AAPL,OSXPanic` hook present in `ofc_bios_v2.fth` (lines 504–505).
  - `ofc_vault.fth` is now **`PRESENT`** (landed from `WP-1`).
  - `quad_of_symbols.sym` provides `8,161` symbols for `ofc_coredump_browser.py`.
  - Note: `captures/quad_osx_live/quad_osx_boot_and_kext_catalog.json` was not at that path (`mach_kernel_catalog_present: false`); `15_` catalog JSON is stored elsewhere if kernel symbolication is wired in later.
- **Installer safety:** AST scan confirmed `0` calls to `setfanspeedbyid`.

### Exact Selftest Outputs

```text
[PASS] selftest OK: bundle=7/7 OK, hd:5 BootX + -v keepsyms=1 + REROUTE_GL_NO_DCBZ=1, kexts=14 (+AirPortBrcm43xx quarantine), beacon=1000bps (4000-8000bps Nyquist OK), AAPL,OSXPanic=OK, OF_syms=8161, vault=PRESENT -> phase2_bios_v2_preflight.json.
[PASS] selftest OK: OFCV (327,680 B), hdr_crc=OK, slot0 CRC32=OK, srr0=open__FF8A2280+0x14 (0xff8a2294), RONH=96B, symtab=8161 syms, ext_tests=5/5 PASS, HTML=1124B -> coredump_browser_selftest.json.
[OK] Wrote master_audit_report.json: PASS=7 FAIL=0 PENDING=0 collisions=0 traps_ok=True
[PASS] selftest OK: all synthetic safety/compiler traps verified.
```

---

## 58B — Hardening & Extended Unit Tests in `ofc_coredump_browser.py`

Added bounds checking in `parse_vault_bytes()` (`pos + nstk * 4 + plen + rlen > len(raw_body)` marks `entry["truncated"] = True` instead of raising `struct.error` on truncated `OFCD` records) and added `run_extended_unit_tests(symtab)` verifying all 5 edge cases:
1. `multi_slot_8_mixed_crc_ok`: 8-slot vault with valid CRCs (`0, 2, 4, 6`), corrupt CRCs (`1, 5`), and empty slots (`3, 7`).
2. `truncated_tail_handled_ok`: mid-payload truncation marks slot `6` `crc32_ok: false, truncated: true` with no exception.
3. `empty_vault_ok`: valid header with `used_count=0` and `0` slots.
4. `too_small_header_rejected`: raises `ValueError`.
5. `bad_magic_rejected`: raises `ValueError`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **`CP-2` Cross-Module Gate Is Fully Green (`PASS=7 FAIL=0 PENDING=0`):** With `WP-1` and `WP-2` files now on disk, `audit_ofc_bios_v2_suite.py` cleared all 7 `OFC-BIOS v2.0` Forth files with `0` compiler errors, `0` cross-file word collisions, and `0` safety violations — ready for Coordinator `CP-3` live bring-up whenever you finish the optical loopback.
2. **Real Crash-Parser Bug Fixed Before Live Vaults (`58B`):** Writing the truncated-tail unit test exposed a potential `struct.error` inside `parse_vault_bytes()` when an `OFCD` header claims more stack/panic/RONH bytes than remain in a truncated ring slot. That path is now bounds-checked and flags `truncated: true`.
3. **Clear Upgrade Path for `4000–8000 bps` Optical Panic Streaming (`58A`):** `phase2_bundle/osx_boot_beacon_remote.py` is locked to `1,000 bps` (`BIT_SAMPLES=48`); all higher tiers (`4000/6000/8000 bps`) hit exact integer samples/bit (`12/8/6`) under `24 kHz` Nyquist and can be bumped cleanly once the optical loopback confirms SNR margin.
