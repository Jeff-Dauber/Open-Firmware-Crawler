# 164 — Power Mac G5 Quad: CPU Card A vs Card B Vcore, Current, Thermal Anomaly & `SATN` ROM Comparison

- **Date:** `2026-12-23`
- **Target:** Power Mac G5 Quad (`PowerMac11,2`, `192.168.10.200`, `Mac OS X 10.8.5-OFC1`, `hw.memsize = 5,368,709,120 B`)
- **Primary Evidence:**
  - Live `ioreg` (`IOHWSensor`, `IOHWControl`, `sat@b0`, `sat@b2`) captured via `tools/probe_tracks_1_2_3.py` and `tools/probe_satb2_and_track3.py`
  - Archived read-only `SATN` Data Flash dumps (`captures/quad_osx_live/sat_and_smu_rip/sat_b0_datablock_0x00f000_2kb_driver.bin`, `sat_b2_datablock_0x00f000_2kb_driver.bin`) diffed by `tools/compare_sat_cards_ab.py`
  - Full `SATN` disassembly reference: [07_SATN_M16C_Firmware_and_CPUCard_SDB.md](quad_5_2_7f1/07_SATN_M16C_Firmware_and_CPUCard_SDB.md)

---

## 1. Direct Verdict: Is the Hot Core's High Vcore Built-In Calibration or Live-Adjusted?

**It is 100% built-in factory FVT binning stored in each CPU card's `SATN` Data Flash (`SDB 0xC4` / `0xC5`) — NOT live-adjusted for thermals or stability.**

- **Live `ioreg` Vcore matches the factory ROM (`P8_1=0`, `2.50 GHz`) within `0.3–2.2 mV` on all 4 cores.**
- **Card A does NOT have a higher average voltage than Card B** — both cards average **`1.3125 V`**!
  - Card A holds **both** the *lowest* core (`A0`: `1.2600 V`) and the *highest* core (`A1`: `1.3650 V`).
  - Card B sits in the middle (`B0`: `1.2949 V`, `B1`: `1.3301 V`).
- **Total card power is nearly identical** (`59.90 W` Card A vs `57.25 W` Card B, only **`+2.65 W` / `+4.6%`**), yet **Card A runs `+32.5 °C` hotter (`80.4 °C` vs `47.9 °C`)**.
  - This proves definitively that the temperature gap is **thermal transfer** (upper Card A coldplate / air pocket / paste in the vertical Delphi LCS loop), **not** voltage binning or runaway current!
- **Why `CPU A0` pulls higher current (`23.31 A`) despite *lower* voltage (`1.262 V`) than `CPU A1` (`22.34 A`, `1.365 V`):**
  - Static subthreshold leakage (`I_leak(T)`) rises exponentially with die temperature (`80.4 °C` vs `47.9 °C` on Card B) **and** faster/leakier silicon corners (`A0`) pass `2.50 GHz` FVT at lower voltage (`1.260 V`) while drawing slightly higher leakage current than slower/less-leaky dies (`A1`, `1.365 V`).

---

## 2. Live `ioreg` Telemetry vs Factory `SATN` SDB (`0xC4` / `0xC5`)

*(All `ioreg` fixed-point sensor values are `Q16`, divided by `65,536`.)*

| Metric | **CPU A0** (`sat@b0`) | **CPU A1** (`sat@b0`) | **CPU B0** (`sat@b2`) | **CPU B1** (`sat@b2`) |
| :--- | :---: | :---: | :---: | :---: |
| **Live Diode Temp** | **`80.39 °C`** | **`78.53 °C`** | **`47.94 °C`** | **`48.34 °C`** |
| **Live Vcore** | **`1.2622 V`** | **`1.3647 V`** | **`1.2939 V`** | **`1.3281 V`** |
| **ROM `SDB 0xC4`/`0xC5` (`P8_1=0`, 2.5 GHz)** | **`1.2600 V`** (`0x1429`) | **`1.3650 V`** (`0x15D7`) | **`1.2949 V`** (`0x14B8`) | **`1.3301 V`** (`0x1548`) |
| **Live − ROM Delta** | **`+2.2 mV`** | **`−0.3 mV`** | **`−1.0 mV`** | **`−2.0 mV`** |
| **ROM `P8_1=1` (1.25 GHz)** | `1.1550 V` (`0x127B`) | `1.1550 V` (`0x127B`) | `1.1550 V` (`0x127B`) | `1.1550 V` (`0x127B`) |
| **Live Core Current** | **`23.31 A`** | **`22.34 A`** | **`21.73 A`** | **`21.94 A`** |
| **Live Core Power (`V × I`)** | **`29.42 W`** | **`30.48 W`** | **`28.11 W`** | **`29.14 W`** |
| **Card Mean Vcore** | **`1.3135 V`** | *(ROM avg `1.3125 V`)* | **`1.3110 V`** | *(ROM avg `1.3125 V`)* |
| **Card Total Power** | **`59.90 W`** | | **`57.25 W`** | **`+4.6%` diff** |

### Fan & Pump Telemetry (`IOHWControl`)
- `CPU A PUMP`: **`3,615 RPM`** | **`CPU B PUMP`: `0 RPM`** *(unchanged across runs; CPU B holds `47.9–48.3 °C`, confirming coolant circulates through Card B and `CPU B PUMP` is an unpopulated/unwired tach read or single-tach Delphi LCS assembly, not a stalled pump on Card B).*
- `DRIVE BAY A INTAKE`: `3,999 RPM` | `BACKSIDE`: `2,990 RPM` | `EXPANSION SLOTS INTAKE`: `4,481 RPM`
- `CPU A/B INTAKE/EXHAUST`: `3,199–3,205 RPM`

---

## 3. Card A (`sat@b0`) vs Card B (`sat@b2`) `SATN` Firmware & SDB Diff

- **Firmware bank (`0x0FC000` Base / `0x0F8000` Update):** Live `ioreg` confirms **both** cards carry identical `sat-version = 0x0068`, `base-crc = 0x8731`, `update-crc = 0xebb6`. Per Dossier `07_` §8, Base and Update are **bit-for-bit identical** after `+0x4000` bank relocation (`0` code/data diffs).
- **Data Flash SDB (`0x00F000`, `2 KB`, `18` partitions, `sha256`: A=`baf6515a577f8c4b...`, B=`0c49f93505bf0beb...`):**
  - **12/18 partitions are BYTE-FOR-BYTE IDENTICAL** — including `0x19` (thermal slew `99 °C` / crit `103 °C`), **`0x21` (current sensor scale `0x01F4` = `500`)**, `0x22` (OP/PID table), `0xC0`/`0xC1`/`0xC2` (JTAG scan/SCOM init), **`0xC6`/`0xC7` (FVT trim offsets — identical!)**, and `0xC8`/`0xC9` (LCS PID tables).
  - **Only 6/18 partitions differ:**
    | PID | Size | Preserve? | Card A (`sat@b0`) | Card B (`sat@b2`) | Meaning |
    | :---: | :---: | :---: | :--- | :--- | :--- |
    | `0x06` | `20 B` | Yes | `<REDACTED_MLB>` | `<REDACTED_MLB>` | Card serial |
    | `0x18` | `12 B` | Yes | `c0=(43158,-2926)` `c1=(42318,-2825)` | `c0=(43949,-3112)` `c1=(43081,-2964)` | Per-core diode cal (`slope_q12, off_q6`) |
    | `0xC4` | `16 B` | Card-binned | `0x1429` (`1.2600 V`) / `0x127B` | `0x14B8` (`1.2949 V`) / `0x127B` | Core 0 FVT Vcore |
    | `0xC5` | `16 B` | Card-binned | `0x15D7` (`1.3650 V`) / `0x127B` | `0x1548` (`1.3301 V`) / `0x127B` | Core 1 FVT Vcore |
    | `0xE0` | `36 B` | Yes | 9 differing bytes | 9 differing bytes | Factory/die UID |
    | `0xFE` | `16 B` | Recompute | `CRC16=0xB601` (`"Cy9a"`) | `CRC16=0x84E9` (`"Cy9a"`) | SDB checksum + build hash |

---

## 4. Operational Thermal Storm Found Live (`/var/log/ofc_thermal_guard.log`)
- Total lines: **`6,245`** — **`1,457` `PANIC` events (`>=88.0 °C`)** and **`1,571` `CPU high` events (`>=83.0 °C`)**!
- Live sawtooth period is **`~15 seconds`** (`6 s` cool down to `72.5 °C → 2.50 GHz` → `9 s` spike to `90.6–93.7 °C PANIC → 1.25 GHz`).
- **Recommendation:** Widen `ofc_thermal_guard.py` hysteresis (`throttle down >= 82 °C`, `restore 2.50 GHz only after <= 62 °C sustained 20–30 s`) and test the 3 incoming replacement CPU cards with `live_session/quad_osx_sat_and_smu_ripper.py` (100% read-only) to archive each card's `0x00F000` SDB (`0x06`/`0x18`/`0x21`/`0xC4`/`0xC5`/`0xE0`/`0xFE`) before benchmarking thermals.
