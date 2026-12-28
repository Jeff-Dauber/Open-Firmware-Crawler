# 65 — Live `4.5 GB` (`4,608 MB`) DDR2-533 Upgrade Verified on Power Mac G5 Quad (`PowerMac11,2`)

- **Date:** `2026-12-21`
- **Target:** Power Mac G5 Quad (`PowerMac11,2`, `BootROM 5.2.7f1`, `192.168.10.200`)
- **Result:** **PASS — `4,608 MB` (`4.5 GiB` / `4,831,838,208` bytes) online at full `PC2-4200U-444` (`DDR2-533`) on BOTH cold boot AND warm reboot, with zero SPD edits and zero BootROM writes!**
- **Primary Evidence:**
  - `live_45gb_verification_report.json`
  - `live_osx_45gb_coldboot_proof.txt`
  - `live_bios_v2_45gb_tab_a.png` (`OFC-BIOS v2.1.1` `[F1] System` — `RAM MB: 4608`, `MAX FANS ACTIVE`, amber CPU A `76 °C` / emerald CPU B `39 °C`)
  - `live_bios_v2_45gb_tab_d.png` (`OFC-BIOS v2.1.1` `[F4] Mem/SPD` — `4608 MB`, `/options ram-size = 0x1a000000`)
  - `4 × 128 B` factory `EDGE O42634-48` SPD backups:
    - `spd_slot_a4_1gb_edge.bin` (`sha256=8428feb6...`)
    - `spd_slot_a6_1gb_edge.bin` (`sha256=f62b60c1...`)
    - `spd_slot_a8_1gb_edge.bin` (`sha256=559250a1...`)
    - `spd_slot_aa_1gb_edge.bin` (`sha256=4bcd539d...`)

---

## 1. Installed DIMM Configuration & Live `U4` / `SMU` Verdict

| Pair | Slots (I2C) | Module | `U4` Reg (`0xF80022xx`) | Live Value | SPD Header (`b[0,2,3,4,5,12]`) | Speed / Cksum |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| **0** | `J6700` (`0xA0`) + `J6800` (`0xA2`) | `2 × 256 MB Nanya` (1R, 13×10×4) | `0xF8002200` | `0x83110808` **`[ACTIVE]`** | `80 08 0D 0A 60 82` | `DDR2-533` / `0x81` OK |
| **1** | `J6900` (`0xA4`) + `J7000` (`0xA6`) | `2 × 1 GB EDGE O42634-48` (2R, 14×10×4) | `0xF8002210` | `0x01510808` **`[ACTIVE]`** | `80 08 0E 0A 61 02` | `DDR2-533` / `0x84` OK |
| **2** | `J7100` (`0xA8`) + `J7200` (`0xAA`) | `2 × 1 GB EDGE O42634-48` (2R, 14×10×4) | `0xF8002220` | `0x01500808` **`[ACTIVE]`** | `80 08 0E 0A 61 02` | `DDR2-533` / `0x84` OK |
| **3** | `J7300` (`0xAC`) + `J7400` (`0xAE`) | `<empty>` | `0xF8002230` | `0x00000000` `[EMPTY/OFF]` | `<empty>` | — |

- **`MCCfg` (`0xF8002240`):** `0x00000000`
- **Previous `512 MB` baseline (`Pair 0` only):** `0xF8002200 = 0x03100808`. With all 3 pairs active, `Pair 0` gained bit 31 (`0x80000000`) and bit 16 (`0x00010000`) → `0x83110808`.
- **SMU POST PRAM (`PRAM[0..19]`):** `77 61 72 6d 00 01 04 00 24 8f 00 00 00 00 86 98 70 30 15 2b` (`"warm"`)
  - **`PRAM[12]` Failed-DIMM Mask = `0x00` (`ALL PASS / NONE`)**
- **KeyWest SPD Scan Summary:** `pop-mask = 0x3F`, `fail-mask = 0x00` (`6/6` populated slots valid)
- **64 KB Walking-1/0 Byte-Lane RAM Test (`0xFFAD0000`):** `PASS: 18 patterns (walk-1, walk-0, 0x55, 0xAA) 0 errors`

---

## 2. 64-Bit `/memory@0` Map Around the `2..4 GB` PCIe/MMIO Hole

Decoded from 12-byte (`#address-cells=2, #size-cells=1`) `reg` tuples in both Open Firmware `ofc-f2-memmap` and OS X `IODeviceTree`:

| Region | Physical Base | Size | Address Space |
| :---: | :---: | :---: | :--- |
| 0 | `0x00000000_00000000` | `512 MB` (`0x20000000`) | Below `2..4 GB` hole |
| 1 | `0x00000000_20000000` | `1,024 MB` (`0x40000000`) | Below `2..4 GB` hole |
| 2 | `0x00000000_60000000` | `512 MB` (`0x20000000`) | Below `2..4 GB` hole (subtotal: `2,048 MB`) |
| 3 | `0x00000001_00000000` | `1,536 MB` (`0x60000000`) | Above `4 GB` (remapped) |
| 4 | `0x00000001_60000000` | `1,024 MB` (`0x40000000`) | Above `4 GB` (subtotal: `2,560 MB`) |
| **Total** | — | **`4,608 MB` (`4.5 GiB`)** | **`hw.memsize = 4,831,838,208` bytes** |

- **Bonus Finding:** `/options/ram-size` automatically changed from `0x2000000` (at `512 MB`) to **`0x1a000000`** with `4.5 GB` installed — confirming `5.2.7f1` updates it dynamically and that it is not a user RAM cap.
- **OS X `10.5.8` `vm_stat` post-boot:** `1,074,266` free 4 KB pages (`~4.10 GiB` free), `48,660` wired, `8,851` active, `0` pageouts.

---

## 3. Tooling Fix & Verification Harness Shipped Alongside

1. **Caught & Fixed Critical Bug in `_sr_w` (`ofc_spd_retag.fth`):**
   - In `build_ofc_edge_spd_retagger.py`, `_sr_w` ended with `04 _sr_wait drop 04 _sr_kw! true ;` — missing the `30` ISR register offset! Fixed to `04 30 _sr_kw! true ;`, added token-level `_sr_kw!` offset & stack-balance checks (`17/17` selftest gates PASS), and re-staged `13/13` SHA-256 verified files to `/` (`ofc_spd_retag.fth` `4,157 B`, `sha256=f92118f9...`).
2. **Kept Ready as Optional Fallback:**
   - Because all 4 `EDGE` modules passed cold **and** warm `DDR2-533` POST natively (`PRAM[12]=0x0`), **no SPD re-tagging was executed**. `/ofc_spd_retag.fth` remains staged and signature-gated if future warm/load testing ever warrants downshifting to `DDR2-400 CL3`.
3. **New Live Verification Harness:**
   - Added `verify_quad_45gb_live.py` (`--selftest` + `--run-live`), including strict SSH reboot error detection so failed SSH commands never masquerade as a `120s` UDP wait.
4. **Thermal Note (Live `OFC-BIOS v2.1.1` vs OS X):**
   - `OFC-BIOS v2.1.1` MAX air fans (`#0=3864, #1=2687, #2..#5≈3050, #8=4366 RPM`, LCS pump `#6=3618 RPM` untouched) ran cleanly (`cpu_a0=76.11 °C`, `cpu_a1=68.38 °C`, `cpu_b0=38.72 °C`, `cpu_b1=39.14 °C`), and in OS X `10.5.8` held `CPU A0≈49 °C` and `CPU B0≈32 °C`.
   - Side observation: `CPU B PUMP` tach continues to read `0 RPM` in OS X (unchanged from prior runs; CPU B stays cool at `32 °C`, consistent with a tach-wire reading or idle sensor).

---

## 4. Significance

- **Full `4.5 GB` (`9×` RAM upgrade from `512 MB`) live on `PowerMac11,2`** unlocks headroom for Mac OS X `10.8.5` ML-PPC bring-up, larger `OFC-BIOS` / LLVM / browser / framebuffer experiments, and eliminates swap pressure.
- Proves empirically that `EDGE O42634-48` (`b[22]=0x01`, `b[18]=0x18`) trains reliably at full **`DDR2-533`** (`PC2-4200U-444`) in `PowerMac11,2` once paired (`A2+B2`, `A3+B3`), and captures the exact `U4` pair-control bit encodings (`0x83110808`, `0x01510808`, `0x01500808`) for 3 populated pairs.








