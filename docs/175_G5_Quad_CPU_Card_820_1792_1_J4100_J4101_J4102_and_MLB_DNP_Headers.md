# 175 — Power Mac G5 Quad (`820-1628-A` / `820-1792-1`): CPU-Card Edge Headers (`J4102` `FMAX`, `J4101` `SAT`, `J4100` `IBM`), MLB DNP Bring-Up Cluster (`J2902`, `S800`, `S801`, `D800`) & Prior-Art Check

**Date:** `2026-12-23`  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, MLB **`820-1628-A` / `630-7431/T6538`**, BootROM **`5.2.7f1`**, CPU Card **`820-1792-1`** `"A MPU"`, week `0542`, Dual `PPC970MP` + `U2600` Renesas `M16C/26A` `SATN v0x0068`)  
**Primary Photographic Evidence (`Reference Material Archive/100_Intake/drive_20261223/`):**
- `IMG_2646.jpg` & `_crop_2646_conns.jpg` (`820-1792-1` `J4102`/`J4101`/`J4100` + `U5170`)
- `IMG_2480.jpg` (`820-1628-A` `S800`/`S801`/`D800`/`J2902` DNP cluster)
- `IMG_2461.jpg` & `_crop_2461_pn.jpg` (`820-1628-A` full layout, `J4300`/`J4500`, `J6700..J7400`)
- `IMG_2477.jpg` (back side of `820-1628-A`, `U4` heatpipe block)

**Supporting Repo Disassemblies & Archive References:**
- [07_SATN_M16C_Firmware_and_CPUCard_SDB.md](quad_5_2_7f1/07_SATN_M16C_Firmware_and_CPUCard_SDB.md) (full `U2600` `M16C/26A` disassembly, `51` I2C regs `0x00..0x4B`, dual `UART0` monitors, `SDB 0x00F000`)
- [08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md](quad_5_2_7f1/08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md) (`fmax-override` & `SATN` `99 °C` cutoff)
- [164_G5_Quad_CPU_Card_A_vs_B_Vcore_Current_and_SATN_ROM_Comparison.md](164_G5_Quad_CPU_Card_A_vs_B_Vcore_Current_and_SATN_ROM_Comparison.md) (live `ioreg` vs `SDB 0xC4`/`0xC5` FVT Vcore binning, card serials `<REDACTED_MLB>` / `<REDACTED_MLB>`)
- `Reference Material Archive/06_Apple_Boards_PCIe_and_Hardware_RE/G5_CPU_Board_Pinouts_and_Cypher_RE/G5 Cypher CPU Board RevEng v0.1.zip` (`U2600`, `U5170 LMP2014MT`, `U5030 MAX8860`, 300-pin connector `.ods` spreadsheets)

---

## 1. Executive Summary: What Is Proven vs. Inferred

Along the bottom edge of the **`820-1792-1`** (`"A MPU"`) Cypher CPU card immediately beneath the 300-pin mating connector (`J3700`) sit **three 12-position SMD headers** (pin-1 arrows on the left of each):

| RefDes | Silkscreen | Physical State | Pin Count | Confidence | Purpose |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **`J4102`** | **`FMAX`** | **DNP** (unpopulated pads) | `12` | Inferred *(naming + silicon)* | Bench **`F_max` / voltage-frequency / thermal characterization & margining** (matches Apple's internal `fmax-override` naming in BootROM `5.2.7f1`). |
| **`J4101`** | **`SAT`** | **Populated** (white horizontal `ACES` connector) | `12` | **High** *(firmware proven, pinout unprobed)* | **`SATN` (`U2600` Renesas `M16C/26A`) factory flash, `SDB 0x00F000` provisioning, standalone bring-up, and live `UART0` Forth REPL / crash monitor.** |
| **`J4100`** | **`IBM`** | **DNP** (unpopulated pads) | `12` | Inferred *(silkscreen + `U2600`)* | **IBM `PPC970MP` direct factory debug / JTAG / SCOM / FSI access** (note silkscreen reads **`IBM`**, not `10G`). |

Adjacent board features visible in `_crop_2646_conns.jpg` and `IMG_2646.jpg`:
- **`U5170`** (`LMP2014MT` precision op-amp, identified from `G5 Cypher CPU Board IC & Wiring Doc v0.1.ods`) sits directly to the right of `J3700` above `R5143/R5144/R5150/R5151`.
- **`2×3` empty through-hole vias** immediately to the right of `J4100` (classic factory test/debug/probe footprint).

> **Honest Scope Caveat:** We do **not** have the `820-1792-1` or `820-1628-A` Apple schematics in the repo. All exact **pin-by-pin electrical assignments** on `J4100`, `J4101`, `J4102`, and `J2902` remain **unverified** until continuity-checked with an unpowered multimeter.

---

## 2. Deep Dive: Firmware Evidence Behind Each CPU-Card Header

### 2.1 `J4101` — `SAT` (12-Pin Populated White `ACES` Connector)
Disassembly of `U2600` (`02A1F4UB5322A`, Renesas **`M16C/26A`**, `SATN v0x0068`) in [07_SATN_M16C_Firmware_and_CPUCard_SDB.md](quad_5_2_7f1/07_SATN_M16C_Firmware_and_CPUCard_SDB.md) proves the CPU card is **completely capable of standalone bring-up, debugging, and binning without a `U4` northbridge**:

1. **Dual `UART0` Debug Interfaces (`SAT_TXD`/`SAT_RXD`, `U0BRG=0x0A`, `8N1`):**
   - **Binary Forth Packet REPL (`0xF8200`):** Entered when strap pin **`P6_1` is held high** (prints `\x05SAT\n\r` / `\x05 OK\n\r`), allowing live execution of big-endian Forth XTs written to RAM `0x046C`. RX byte `0x69` (`'i'`) prints `0x43CC` plus header CRC without mutating flash.
   - **ASCII Hex Crash/Debug Monitor (`0xF9134`):** Entered on WDT/Osc-Stop reset (`0xFBFF0` → `0xFBA76`, writes `0x5744` `"WD"` to `0x06FC`), exposing `@W`, `@B`, `!W`, `!B`, `.`, `DW`, `EX` (`jmpi.w R0`), and `RS` (`PM0_3=1`).
   - **Asynchronous Fault Telemetry Pushes:**
     - `'A', 0xE0, ADC2, ADC3` — `99 °C` autonomous overtemp Vcore kill (`main_thermal_overtemp` `0xB7D2` → `power_off_cpu_rails` `0xA5CE`)
     - `'A', 0xED` — fatal halt (`W_A6BA`)
     - `'B', 0xA0/0xA8/0xA9` — SCOM status (`poll_scom_status_uart` `0xA50C`)
     - `'B', 0xB0/0xC0` — sequencer progress (`reg11_sequencer_cmd` `0xAAE4`)
     - `0xEE` / `0xEF` — command echo / reply (`uart0_poll_cmd` `0x923C`)
2. **Standalone Power-On & Silicon Bring-Up Sequencer (`I2C reg 0x11`):**
   - `0x00` power off → `0x10` Vcore ramp on → `0x20` JTAG core probe → `0x30` wait SCOM `0x0A` → `0x40` load `SDB 0xC0`/`0xC1` scan + SCOM `0x600001` → `0x50` PLL/SCOM `0x86000`/`0x86101`/`0x83000` → `0x60` wait SCOM `0x15` → `0x70` bus/PLL `0x18` + apply `SDB 0xC2`/`0xC3` → `0x80` wait SCOM `0x18`.
3. **Why `J4101` Stayed Populated on Production Cards:**
   - Allows bench fixtures to flash `0x0F8000`/`0x0FC000` `SATN` firmware and program each card's unique `0x00F000` **18-partition SDB** (`0x06` serial, `0x18` diode cal, `0xC4`/`0xC5` FVT Vcore, `0xE0` die UID, `0xFE` CRC-16) even after potting/sealing the LCS assembly.
4. **Extra Undocumented `SATN` Capabilities (I2C `0xB0`/`0xB2`):**
   - `reg 0x04`: quiesce/freeze I2C slave task (`0x068E |= 0x80`).
   - `reg 0x14`/`0x16`/`0x18`/`0x19`: FVT operating-point loader, active Vcore A/B words, PLL/bus config bytes, JTAG/reset/clock-ratio control.
   - `reg 0x20..0x25`, `0x29..0x2B`: full **bit-banged `PPC970MP` JTAG / 64-bit SCOM / streaming burst-scan bridge** on `P6_4..P6_7`.
   - `reg 0x40` cmd `0xE0`: **arbitrary native M16C code execution** (`CALL_NATIVE`).
   - `reg 0x44..0x46`: **arbitrary `0x0000..0xFFFF` M16C memory peek/poke**.

### 2.2 `J4102` — `FMAX` (12-Pad DNP)
- **`fmax-override` in BootROM `5.2.7f1`:** Our ROM analysis found Apple's own `get-config` hook **`setenv fmax-override true`** inside `set-normal-os-cpu-point` (`0xFF98CEB8`) and `smu-reduce-power` (`0xFF98CFF0` / `0xFF99DFF8`), which skips OF/SMU down-clocking and publishes `fmax-override = 1` on `/` for OS X (`G5_Firmware_Schematic_CrossReference_and_Hidden_Secrets.md:L34-L35`, `08_:L124`).
- **Role (inferred):** In IBM/Apple PowerPC characterization, **`FMAX`** denotes sweeping core voltage vs. maximum stable operating frequency under controlled thermal conditions — exactly what populates `SDB 0xC4`/`0xC5` (`1.2600 V` on `A0` vs `1.3650 V` on `A1` in [164_](164_G5_Quad_CPU_Card_A_vs_B_Vcore_Current_and_SATN_ROM_Comparison.md)). Once production testing moved to automated fixture commands over `J4101` / bed-of-nails pads, `J4102` was left DNP.

### 2.3 `J4100` — `IBM` (12-Pad DNP)
- **Silkscreen reads `IBM` (not `10G`).**
- **Role (inferred):** IBM `PPC970MP` direct factory debug/bring-up interface (JTAG / SCOM / COP / reset / clock test pins), consistent with `U2600`'s `P6_4..P6_7` JTAG/SCOM bridge and IBM's `970xx` debug notes (`DSASW0048128`).

---

## 3. Main Logic Board (`820-1628-A`) DNP Bring-Up Cluster (`IMG_2480.jpg`)

Located along the lower board edge directly beside the `DIMM` slots (`ZH24`–`ZH23`, adjacent to `CR2032` battery and `SMU_RESET` button):

| RefDes | Silkscreen | State | Description |
| :--- | :--- | :---: | :--- |
| **`S800`** | **`SYS_RESET`** | DNP | 4-pad SMD tactile switch footprint (`R2801`, `R806` pads above). |
| **`S801`** | **`POWER`** | DNP | 4-pad SMD tactile switch footprint. |
| **`D800`** | **`SYS_LED`** | DNP | Indicator LED footprint (`DS800` DNP; tiny SMD `R810` populated nearby). |
| **`J2902`** | **`J2902`** | DNP | **30-pin (`2×15`)** unpopulated SMD mezzanine/debug/FPC header — classic EVT/DVT bare-board bench bring-up header (exact nets unconfirmed without `820-1628-A` schematic). |

*(Also recorded from `IMG_2461.jpg` silkscreen zooms: **`J6700 (1)..J7300 (4)`** sit on the **lower** bank near `CR2032`/`+12V` bus bars and **`J6800 (1)..J7400 (4)`** on the **upper** bank near the 4 PCIe slots; CPU sockets read **`J4500`** lower/left and **`J4300`** upper/right. Match serial stickers `<REDACTED_MLB>` = `CPU A`/`sat@b0` vs `<REDACTED_MLB>` = `CPU B`/`sat@b2` when opening the case to confirm `J4300` vs `J4500`.)*

---

## 4. Prior-Art Check: Are We the First Public Members to Discover These?

Based on targeted public web searches (`2026-12-23`) across Google, MacRumors, 68kMLA, GitHub, and Linux `windfarm`/`pmac` keywords, **be honest and precise — credit prior community RE where it exists, and distinguish what appears genuinely novel:**

### Already Public Before Us
- **300-pin `G5 Cypher` CPU board connector & IC list:** Community reverse-engineering already exists (captured in our archive's `G5 Cypher CPU Board RevEng v0.1.zip` — mapping `J3700` signals, `ADIN29`/`ADIN35` swap vs Omega, and cataloging `U2600`, `U5170 LMP2014MT`, `U5030 MAX8860`).
- **General `Renesas M16C` serial bootloaders & Apple `SMU` / `windfarm` telemetry:** Well-known in open-source Linux/retro-Mac communities.
- **Retail board numbers:** `820-1628-A` (Late 2005 Power Mac G5 MLB) and `820-1792` (CPU module) appear publicly in repair/marketplace listings (e.g., Badcaps, eBay).

### Zero Public Hits Found (Appears Genuinely Novel in Public Literature)
*(Caveat: "no public web hits" does not prove nobody discussed them privately, on closed Discord servers, or inside leaked non-indexed schematics — only that nothing showed up in public web/forum/GitHub indexing as of `2026-12-23`.)*

1. **Named documentation of `820-1792-1`'s three 12-pin edge headers (`J4102` `FMAX`, `J4101` `SAT`, `J4100` `IBM`)** — zero public matches on MacRumors, 68kMLA, GitHub, or general search.
2. **Named documentation of `820-1628-A`'s `J2902` (30-pin DNP) / `S800` `SYS_RESET` / `S801` `POWER` / `D800` `SYS_LED` cluster** — zero public matches.
3. **Full disassembly of `U2600` (`Renesas M16C/26A` `SATN v0x0068`)** — including Apple's **16-bit indirect-threaded Forth VM**, **`0xF8200` `UART0` binary Forth REPL** (`P6_1=1`), **`0xF9134` ASCII hex crash monitor**, **`reg 0x11` standalone bring-up sequencer**, **`reg 0x20..0x2B` bit-banged `PPC970MP` JTAG/SCOM bridge**, **`reg 0x40=0xE0` `CALL_NATIVE`**, **`reg 0x44..0x46` peek/poke**, and **`0x00F000` 18-partition SDB diff (`0x06`/`0x18`/`0xC4`/`0xC5`/`0xE0`/`0xFE`)**.
4. **PowerMac11,2 BootROM `5.2.7f1` `fmax-override` hook** — zero public matches connecting Apple's `fmax-override` Open Firmware word to `PowerMac11,2` (search results only returned unrelated AMD Ryzen PBO `Fmax` guides).

---

## 5. Safe Next Step: Unpowered Continuity Pinout Procedure

**Never apply external voltage or probe live before mapping pins.** Using a spare **unpowered** `820-1792-1` card and a multimeter in diode/continuity mode:
1. **`J4101` (`SAT`, 12-pin):** Beep pins `1..12` to `GND`, `3.3 V` (`U5030` `MAX8860` LDO output), and `U2600` (`M16C/26A`) pins (`UART0 TXD/RXD`, `P6_1` REPL strap, `RESET*`, `CNVSS`, and optional `SDA`/`SCL`). Once verified, this unlocks standalone serial telemetry/REPL on a bare or non-booting CPU card.
2. **`J4100` (`IBM`, 12-pad DNP):** Check continuity to `U2600` `P6_4..P6_7` (bit-banged JTAG/SCOM bridge) and nearby `PPC970MP` pull-up/pull-down resistors.
3. **`J4102` (`FMAX`, 12-pad DNP):** Check continuity to `U4600`/`U4620` VRM feedback/VID lines, `U5170` (`LMP2014MT`) sense outputs, clock nets, or `U2600` ADC/GPIO pins.
4. **`J2902` (30-pin DNP on `820-1628-A`):** Optional check of `GND` / `3.3 V` / `SMU` / `UART` / `I2C` traces when the MLB is out of the chassis.
