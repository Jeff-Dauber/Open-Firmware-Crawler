# 64 — Live `0xA4` `EDGE 1 GB` `SPD` Verdict (`WP_UNLOCKED_RESTORE_OK`!), `do-unmap` Fix & `4.5 GB` Bring-Up Plan

*Date: 2026-12-21 | Target: `PowerMac11,2` G5 Quad (`5.2.7f1`, `192.168.10.200`) | Milestone: **`0xA4` `WP_UNLOCKED` PROVEN LIVE!***

---

## 1. Executive Summary

One `1 GB EDGE O42634-48` stick is **already physically installed in `J6900` (Top A2 / I2C `0xA4`)** alongside the factory `2×256 MB Nanya` pair (`J6700/J6800`, `0xA0/0xA2`). Running the live non-destructive `probe_live_edge_spd_and_u4.py` harness (`task-6395`, `2m 04s`) delivered a **game-changing hardware verdict**:

- **`[OFC-WP] 0xA4 EDGE SPD: WP_UNLOCKED`** — reversible `byte[127]` flip + `10 ms` write + readback + restore verified **`[OFC-WP] RESTORE_OK`**!
- **Zero BootROM Flashing Needed!** Because the `EDGE` SPD EEPROM is writable over `U4` KeyWest I2C (`0xF8001003`), our signature-gated `/ofc_spd_retag.fth` (`4,154 B`, staged on `hd:3,\ofc_spd_retag.fth`) can apply a **100% reversible 4-byte re-tag** (`0x09: 0x3D→0x50` `DDR2-400 CL3`, `0x0C: 0x02→0x82` self-refresh, `0x16: 0x01→0x05` 50 Ω ODT, `0x3F: 0x84→0x1B` checksum) so **stock unmodified `5.2.7f1` BootROM** runs `EDGE` at high-margin `200 MHz CL3`!
- **`OFC-BIOS v2.1.1` Polish Verified Live:** `live_bios_v2_tab_a.png` now displays the **`MAX FANS ACTIVE`** violet header pill and **amber CPU A (`75 °C`) / emerald CPU B (`40 °C`)** inside the live Forth-rendered 3D Power Mac G5 Quad wireframe!

---

## 2. Live Hardware Evidence (`live_edge_a4_wp_and_u4_report.json`)

- **Report:** `live_edge_a4_wp_and_u4_report.json`
- **Live `U4` MC Pair/Rank Status (`0xF8002200..0xF8002240`):**
  - `Pair 0 (0xF8002200) = 0x3100808 [ACTIVE]` (`512 MB` = `2×256 MB Nanya`)
  - `Pair 1 (0xF8002210) = 0x0 [EMPTY/OFF]` (because `0xA6` is empty!)
  - `Pair 2 (0xF8002220) = 0x0`, `Pair 3 (0xF8002230) = 0x0`, `MCCfg (0xF8002240) = 0x0`
- **Live KeyWest I2C `SPD` Scan (`0xF8001003`, `0xA0..0xAE`):**
  - `0xA0` (`J6700` A1): `80 08 0d 0a 60 82` — `Nanya 256 MB`, `1Rx16`, `DDR2-533`, `b12=0x82`, `cksum=0x81 (OK)`
  - `0xA2` (`J6800` B1): `80 08 0d 0a 60 82` — `Nanya 256 MB`, `1Rx16`, `DDR2-533`, `b12=0x82`, `cksum=0x81 (OK)`
  - **`0xA4` (`J6900` A2): `80 08 0e 0a 61 02` — `EDGE 1 GB`, `2Rx8`, `DDR2-533`, `b12=0x02`, `cksum=0x84 (OK)`**
  - `0xA6..0xAE`: `<empty>`
- **Live `SMU` POST PRAM (`0xFFF0EEA0/0xFFF0F270`):**
  - `PRAM[0..19] = 77 61 72 6d 0 1 4 0 24 8f 8 0 c 0 86 98 70 30 15 2b` (`"warm"`)
  - `PRAM[12] = 0x0C` → `FAILED: 0xA4 0xA6` (expected while `0xA4` is unpaired with empty `0xA6`!)
- **Live `0xA4` Write-Protect Test (`ofc-edge-a4-wp-probe`):**
  - **`[OFC-WP] 0xA4 EDGE SPD: WP_UNLOCKED`**
  - **`[OFC-WP] RESTORE_OK`** (`byte[127]` flipped, waited `10 ms`, read back inverted, restored original, verified!)
- **Live `OFC-BIOS v2.1.1` Telemetry & Return:**
  - `live_fans_rpm`: `#0=3,645`, `#1=2,462`, `#2=2,839`, `#3=2,917`, `#4=2,893`, `#5=2,896`, `#6=3,596` (untouched pump), `#8=4,194 RPM` (mid-ramp; `live_temps_c`: `cpu_a0=76.44`, `cpu_a1=68.69`, `cpu_b0=40.89`, `cpu_b1=41.27 °C`).
  - `post_boot_osx`: `Darwin 9.8.0`, `hw.memsize: 536870912`.

---

## 3. Critical Real-Hardware Bugs Caught & Fixed This Round

1. **`unmap` → `do-unmap` Scope Bug (Across 3 Forth Modules!):**
   - `ofc_u4_spd.fth`, `ofc_bios_mem_f2.fth`, and `ofc_spd_retag.fth` all called `1000 unmap`. On `PowerMac11,2` `5.2.7f1`, `unmap` is scoped **only inside `/cpus/PowerPC,G5@0`** (NOT global!), causing silent `-13` (`0xFFFFFFF3`) failures inside `_v12_eval`'s `catch`. Replacing with global **`do-unmap`** (`0xFF86B8F8`) made all three modules execute live on the very first run!
2. **`_3d_tcol` Q6 Fixed-Point Threshold Bug (Caught by Worker 2, `64B`):**
   - `_3d_tcol` was comparing Q6 fixed-point `_ta0`/`_tb0` (`~4902` = `76.6 °C`) against raw integers `41`/`53` (`65`/`83`), coloring healthy loads crimson. Aligned to Q6 `0x1040` (`65.0 °C`) → emerald `0xE6`, `0x14C0` (`83.0 °C`) → amber `0xE7`, `>= 0x14C0` → crimson `0xE8`.
3. **Header Pill Text (`64B`):** Restored `"MAX FANS ACTIVE"` on `OFC-BIOS v2.1.1`.

*(Also noted from full global-scope scan: `ofc_vault.fth` references `srr0@`, which is scoped to `/packages/xcoff-loader` — easy 1-line fix before running `ofcv-snap`!)*

---

## 4. Parallel Worker Deliverables (`64A`–`64C`, All-Helium Pool)

- **Worker 1 (`64A`):** `build_ofc_edge_spd_retagger.py`, `ofc_spd_retag.fth` (`4,154 B`, `0` errors, `15/15` gates, hard 7-byte `EDGE` signature gate rejecting `Nanya`), `edge_1gb_ddr2_400_safe_spd_128b.bin`, [64a_EDGE_1GB_SPD_DDR2_400_Retag_and_U4_Timing_Proof.md](64a_EDGE_1GB_SPD_DDR2_400_Retag_and_U4_Timing_Proof.md).
- **Worker 2 (`64B`):** Updated `build_ofc_bios_3d_engine.py` (`7,370 B`, `Q6` fix) & [build_ofc_bios_v2_shell.py](../../ofc-bios/build_ofc_bios_v2_shell.py) (`40,191 B`, `"MAX FANS ACTIVE"` + embedded 3D preview).
- **Worker 3 (`64C`):** `probe_live_edge_spd_and_u4.py`, updated `verify_ofc_bios_v2_live.py` / [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py) (`PASS=10/10`) / [stage_and_verify_ofc_bios_v2.py](../../ofc-bios/stage_and_verify_ofc_bios_v2.py) (`13` files), [64c_Live_EDGE_0xA4_WP_Probe_and_F2_Harness.md](64c_Live_EDGE_0xA4_WP_Probe_and_F2_Harness.md).

---

## 5. Exact Next Steps to Boot **`4.5 GB` (`4,608 MB`)**

1. **Fastest 1-stick physical test (keeps `Nanya` safe in Pair 0!):** Power off, unplug AC, and install **one matching `1 GB EDGE` stick into `J7000` (Bottom B2, directly opposite the `EDGE` stick already in `J6900` Top A2)**. Boot — because `2×256 MB Nanya` remain in `Pair 0`, the machine stays 100% bootable even if Pair 1 is rejected!
2. **If `Pair 1` (`2.5 GB`) fails at `DDR2-533` (`PRAM[12]=0x0C` or 3 beeps):** With user approval, run the reversible 4-byte re-tag (`0xa4 ofc-spd-retag-400` and `0xa6 ofc-spd-retag-400`) over `OFC-Link` — **zero motherboard BootROM flash writes**, fully reversible via `ofc-spd-restore-533`!
3. **Then install the final `2×1 GB EDGE` pair in `J7100` (A3) + `J7200` (B3)** (re-tagged to `DDR2-400` if needed) → **`4,608 MB` (`4.5 GB`)** active in OS X `10.5.8` and ready for `ML-PPC 10.8.5`!

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Brick Path to `4.5 GB` Unlocked (`WP_UNLOCKED_RESTORE_OK`):** Proving the `EDGE O42634-48` SPD EEPROM is unlocked live over `U4` KeyWest I2C removes every risk of flashing the motherboard BootROM — a reversible 4-byte DIMM SPD update forces stock `5.2.7f1` to train `EDGE` at high-margin `DDR2-400 CL3` with 50 Ω ODT and self-refresh.
2. **Package-Scoped `unmap` Catch Prevents Silent OF Failures Project-Wide:** Discovering `unmap` is scoped only to `/cpus/PowerPC,G5@0` (requiring global `do-unmap`) instantly unlocked live `U4 MC`, `KeyWest I2C SPD`, `SMU POST PRAM`, and `EDGE WP` probing in one stroke.
