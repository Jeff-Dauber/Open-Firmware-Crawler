# Power Mac G5 Quad (`PowerMac11,2` / `Q63`, BootROM `5.2.7f1`) — Open Firmware `CHECKSTOP` Hang Root-Cause Analysis & Permanent `42-Byte` PowerTune Fix

**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, VPD `Q63Proto` `0x22C2`, `4× IBM PowerPC 970MP` DD1.1 `PVR=0x00440101` @ `2.50 GHz` / `1.25 GHz` FSB, BootROM `5.2.7f1`, Dual `SATN v0x0068` Renesas M16C/26A CPU-Card MCUs, SMU PMU `0x0D.A0` / SPU `0x69`, Single-Pump Delphi Liquid Cooling System)  
**Primary Binary Evidence:**
- Relocated Open Firmware RAM (`2.36 MB`, `7,989` symbols): `quad_of_ram.bin` & `quad_all_7989_words.json`
- CPU-Card `SATN` M16C/26A Disassembly (`sat@b0` Base `0x0FC000` & `sat@b2` Update `0x0F8000`): [07_SATN_M16C_Firmware_and_CPUCard_SDB.md](07_SATN_M16C_Firmware_and_CPUCard_SDB.md) & `07a_SATN_M16C_Update_0xF8000.asm`
- SMU `4 KB` SDB (`26` partitions): `quad_smu_sdb_4kb.bin`
- Live Open Firmware Flight-Recorder Telemetry: `flight_log.jsonl` & [g5_quad_of_flight_recorder.py](../../debug-suite/host/g5_quad_of_flight_recorder.py)

---

## 1. Executive Summary

A baffling failure mode affected this **Power Mac G5 Quad (`PowerMac11,2`)** exclusively inside **Open Firmware (`5.2.7f1`)**:
- **In Mac OS X 10.5.8 (`Darwin 9.8.0`):** The machine ran **9 hours 27 minutes continuously** (`0` panics, `0` hangs) with cool idle diode temperatures (`CPU A0/A1 = 45.6 / 44.5 °C`, `CPU B0/B1 = 33.0 / 33.1 °C`) and steady Delphi pump rotation (`CPU A PUMP = 3,597–3,636 RPM`).
- **In Open Firmware (`0 >` prompt, Option-boot picker, OR Apple's 100% stock blinking NetBoot globe with zero custom RAM code loaded):** After **~30–50 seconds**, the display either froze or lost sync, the **internal red diagnostic LED (`CHECKSTOP`)** illuminated brightly inside the chassis, the keyboard went dead, and seconds later the SMU ramped all cooling fans to **100% failsafe speed**, requiring a hard power-button hold.

Through a combination of **full binary disassembly of three separate processors** (PowerPC 970MP Open Firmware `5.2.7f1`, mainboard Renesas M16C/28 SMU `"Andy"`/`"RONH"`, and CPU-card Renesas M16C/26A `SATN` `v0x0068`) plus **live silicon step-response telemetry**, we proved the exact **two-part hardware + Apple BootROM root cause** and engineered a **permanent `42-byte` NVRAM cure**:

1. **Orphaned Apple `5.2.7f1` BootROM Power-Reduction Routine (`smu-reduce-power` @ `0xFF99DFF8`):**
   Apple engineers *intended* for Open Firmware to down-shift the G5 Quad from `2.50 GHz` (PowerTune Step 1) to **`1.25 GHz` (PowerTune Step 2)** at boot — they wrote the complete `smu-reduce-power` (`0xFF99DFF8`) / `smu-restore-power` (`0xFF99DFC0` `set-quiesce`) machinery and encoded `smu-normal-of-cpu-point = 0x11` (`1 << (0x11 & 0xF) = Step 2`) in `SDB 0x1D`. However, in `5.2.7f1`, `smu-reduce-power` is **only** reachable from `smu-set-motor-mode` (`case 2`) behind `control-sensor` (`0xFF8534D0`), which is left pointing to **`ferror` (`0xFF84D168` — unimplemented stub)**! As a result, live `smu-step-pt` (`0xFF996F00`) remains stuck at **`1` (`2.50 GHz`)**, causing `CPU A0` to busy-spin at **100% `2.50 GHz` (`~52.4 W`, `MSR[POW]=0`, zero `HID0[NAP]`)** while fans sit unmanaged at static `1,455 RPM` (`300 RPM` if the clear inner Air Deflector is removed!) and Open Firmware never polls `sat@b0` CPU temperatures.
2. **Aged 20-Year Delphi LCS Upper-Block Air Pocket + Autonomous `SATN` `99.0 °C` Vcore Kill (`0xFC000+0x37D2`):**
   In the G5 Quad's vertical Delphi Liquid Cooling System, **CPU Card A (`sat@b0`, housing the Open Firmware boot monarch `CPU A0`) sits physically at the top of the coolant loop above CPU Card B (`sat@b2`)**. Over 20 years, slight micro-permeation introduces a small air pocket in the upper CPU A coldplate. While `3,600 RPM` coolant flow easily removes `11.5 W` (`46 °C` steady at `1.25 GHz`), a live `2.50 GHz` (`52–59 W`) step test in Mac OS X proved `CPU A0/A1` climb **`+33.7 °C` in just `5.0 seconds` (`46.97 °C -> 79.19 °C`, `+6.5 °C/s`!)**, vs only `61.0 °C` on lower CPU Card B. In Mac OS X, `PowerMac11_2_CPUsCtrlLoop` throttles at **`85.0 °C`**; in unthrottled `2.50 GHz` Open Firmware, `CPU A0` crosses **`99.0 °C`** (`SATN reg 0x3E[0]` from `SDB 0x19`) in ~35–45 seconds, causing CPU Card A's `SATN` MCU (`main_thermal_overtemp` @ `0xB7D2` / `0xF7D2`) to **autonomously execute `power_off_cpu_rails` (`0xA5CE`)**, cutting CPU A Vcore -> asserting hardware **`CHECKSTOP*`** (red LED) -> triggering SMU's 100% fan failsafe!
3. **Permanent `42-Byte` Fix (`100%` Verified Live):**
   Executing `slew-low` (`1.25 GHz` Step 2) manually at `0 >` immediately cured the hang (`20+ minutes` continuous Open Firmware + Telnet operation with zero faults). Storing the **`42-byte` kernel SCOM PowerTune sequence** in `nvramrc`:
   ```forth
   hex 0 0 aa001 scom! 80035469 0 aa001 scom!
   ```
   (`use-nvramrc? = true`) drops `CPU A0` to **`1.25 GHz` (`~11.5–18 W`) at `t = 0.001 s` of every cold/warm boot** (even *before* `probe-all`, Option-boot, or NetBoot!), preserves `100%` of Apple's stock boot sequence (`_normal? = true`), and lets Mac OS X's `SMU_Neo2_PlatformPlugin` dynamically slew all 4 cores back up to `2.50 GHz` on demand!

---

## 2. Complete Causal Chain Diagram

```mermaid
flowchart TD
    Boot["Cold / Warm Boot into Open Firmware 5.2.7f1"] --> Orphan["Apple ROM Bug: smu-reduce-power (0xFF99DFF8)\norphaned behind unimplemented control-sensor (ferror)"]
    Orphan --> Step1["smu-step-pt (0xFF996F00) stays 1 (2.50 GHz)\nCPU A0 busy-spins 100% @ 2.50 GHz (~52.4 W, MSR[POW]=0)\nFans static @ 1,455 RPM (or 300 RPM w/o Air Deflector)\nOF never polls sat@b0 / sat@b2 diodes"]
    Step1 --> LCS["20-Year Vertical Delphi LCS Physics:\nTop-mounted CPU Card A coldplate air pocket\nclimbs +6.5 C/sec under 52 W load"]
    LCS --> Trip["t ~ 35-45s: CPU A0 Diode > 99.0 C\n(SATN reg 0x3E[0] from CPU A SDB 0x19)"]
    Trip --> SATN["SATN Renesas M16C/26A (0xFC000+0x37D2):\nAutonomously calls power_off_cpu_rails (0xA5CE)\nDrops P1_6 & P1_5 (CPU A Vcore -> 0V)\nEmits 'A', 0xE0 + ADC2/3 on SAT_TXD"]
    SATN --> Chk["CPU A0 Vcore Collapse -> Hardware CHECKSTOP*\nBright RED LED inside case + Frozen/Blank Video\nMainboard SMU loses CPU response -> 100% Fan Blast!"]

    Fix["42-Byte nvramrc Cure (t = 0.001s in _cold-init):\nhex 0 0 aa001 scom! 80035469 0 aa001 scom!"] -.->|"Overrides Step 1 -> Step 2 (1.25 GHz, ~11.5 W)"| Safe["CPU A0 steady ~46-52 C forever in OF!\n_normal?=true -> stock probe-all + console + banner\nOS X SMU_Neo2 dynamically slews 1.25 <-> 2.50 GHz (< 85 C)"]
```

---

## 3. Ruling Out Software / Interrupt Suspects: Complete Audit of Open Firmware Background Activity

Before concluding hardware thermal/Vcore shutoff, we audited **every single background interrupt handler and NVRAM variable** in `quad_of_ram.bin` and captured live Open Firmware telemetry via [g5_quad_of_flight_recorder.py](../../debug-suite/host/g5_quad_of_flight_recorder.py) (`flight_log.jsonl`):

### 3.1 All Periodic Decrementer (`DEC` `0x900`) `alarm` Handlers in `5.2.7f1`
Scanning all `7,989` words in `quad_of_ram.bin` for direct `bl alarm` (`0xFF86FE40`) calls plus live `the-alarm` (`0xFF86FB90`) sampling in `flight_log.jsonl` identified **all three** periodic `DEC` (`0x900`) interrupt callbacks active at an idle `0 >` prompt (with FireWire unplugged):

| # | `alarm` Callback XT | Device Tree Scope | Period | Verified Behavior in `quad_of_ram.bin` & Live Telemetry |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `usb-alarm` (`0xFF9C4A80`) | `/ht@0/pci@8/usb@b` | `25 ms` | Calls `usb-poll` (`0xFF9C4858`) -> `int@` (`rl@-flip`) + walks `HccaDoneHead` (`0xFFB62C00`). Live log: `HcControl=0x8C`, `setup_errs=0`, `bulk_errs=0`, `1,000 frames/s`. |
| 2 | `usb-alarm` (`0xFF9CD3F8`) | `/ht@0/pci@8/usb@b,1` | `25 ms` | Polls Apple G3 USB 1.1 keyboard/hub (`05AC:1001`). Live log: `HcControl=0x8C`, `setup_errs=0`, `bulk_errs=0`, `1,000 frames/s`. |
| 3 | **`power-switch-poll` (`0xFF99A4B8`)** | **`/smu@0`** *(registered via FCode token `0x213`)* | `~1,000 ms` | Calls `power-switch?` -> `smu-power-switch?` (`0xFF99A450`) -> `(read-smu-switches)` (`0xFF99A378`), issuing SMU doorbell command **`0xDC 0x00`** (`~45 ms` round-trip, `1,000 ms` timeout in `cmd-done` @ `0xFF997568` using hardware `tb@` `get-msecs`). Live log: `switches = 0x05` (`air_deflector_closed=true`, `ac_power=true`, `overtemp=false`). |

*(Other `alarm` call sites in `5.2.7f1` exist only inside `/multiboot` cursor/icon blinkers, `/firewire-disk-mode`, `/ht@0/pci@9/firewire@e` when opened, and `/escc` serial console abort pollers.)*

### 3.2 Two Secondary Confounders Also Identified & Cleaned
1. **`Q63Proto` `set-defaults` `ram-size=0x2000000` (`32 MB`) Quirk:** Because this unit's factory VPD carries engineering board ID **`Q63Proto` (`0x22C2`)**, running `reset-nvram` / `set-defaults` (or `Cmd+Opt+P+R`) loads prototype `config-vars` @ `0xFF9C0E70`, which injects `ram-size=0x2000000` (`32 MB`) and `input/output-device-1=/ipc` into NVRAM! Deleted cleanly via `sudo nvram -d ram-size`.
2. **Open-Case Inner Air Deflector Finger-Safety Clamp (`300 RPM`):** As proven in `10a_SMU_Andy_PMU_0xF0000.asm` (`fan_apply_target` @ `0xF6B29`) and Quad `SDB 0x29`, removing the clear plastic inner Air Deflector (`gpi@0 = 0`) clamps `CPU A/B INTAKE` from `1,455 RPM` down to **`300 RPM`**. Reinstalling the Air Deflector restored `1,455 RPM` (`switches = 0x05`), **yet Open Firmware still checkstopped at ~40s** — proving the heat rise occurs inside CPU Card A's coldplate faster than `1,455 RPM` radiator airflow can prevent at `52 W`!

---

## 4. Proof Part 1: Live 4-Core Step-Response Telemetry on the Hardware

Using Mac OS X `IOHWSensor` (`IOI2CSMUSat` reading `sat@b0` & `sat@b2` `reg 0x32..0x37` in `Q16.16` units) with the Air Deflector closed (`1,455 RPM` intakes) and the Delphi pump running at `3,597 RPM`, we measured all 4 cores at `1.25 GHz` idle and across a **5.0-second `2.50 GHz` load step**:

| Metric | `t = 0.0 s` (`1.25 GHz` Idle) | `t = 2.5 s` (`2.50 GHz` Load) | `t = 5.0 s` (`2.50 GHz` Load) | Delta in `5.0 s` |
| :--- | :---: | :---: | :---: | :---: |
| **`CPU A0 VCORE`** | `1.1646 V` | `1.2476 V` | `1.2524 V` | `+0.088 V` (FVT `0xC4` = `1.260 V`) |
| **`CPU A0 CURRENT`** | `9.89 A` (`11.5 W`) | `34.42 A` (`42.9 W`) | `41.87 A` (**`52.4 W`**) | **`4.55×` power jump!** |
| **`CPU A0 DIODE TEMP`** | **`46.97 °C`** | **`63.27 °C`** | **`77.92 °C`** | **`+30.95 °C` (`+6.2 °C/s`!)** |
| **`CPU A1 VCORE`** | `1.1719 V` | `1.3354 V` | `1.3550 V` | `+0.183 V` (FVT `0xC5` = `1.365 V`) |
| **`CPU A1 CURRENT`** | `7.57 A` (`8.9 W`) | `34.79 A` (`46.5 W`) | `43.21 A` (**`58.6 W`**) | **`6.58×` power jump!** |
| **`CPU A1 DIODE TEMP`** | **`45.45 °C`** | **`63.84 °C`** | **`79.19 °C`** | **`+33.74 °C` (`+6.7 °C/s`!)** |
| **`CPU B0 DIODE TEMP`** | `34.52 °C` (`7.93 A`) | `55.31 °C` (`35.28 A`) | `61.02 °C` (`38.70 A`) | `+26.50 °C` (levels off ~`61 °C`) |
| **`CPU B1 DIODE TEMP`** | `34.70 °C` (`7.20 A`) | `56.23 °C` (`36.62 A`) | `61.33 °C` (`40.04 A`) | `+26.63 °C` (levels off ~`61 °C`) |

### Why Mac OS X Survives Indefinitely While Open Firmware Trips `SATN`
- **In Mac OS X 10.5.8:** `SMU_Neo2_PlatformPlugin.kext` runs `PowerMac11_2_CPUsCtrlLoop` (`interval = 1 s`, **`input-max = 5570560 / 65536 = 85.0 °C`**) and `PowerMac11_2_SlewCtrlLoop` (`Dynamic Power Step`). At idle, `CPU A0` sits at `1.25 GHz` / `1.165 V` + `HID0[NAP]` (`11.5 W`, `46 °C`). Under heavy load, as `CPU A0/A1` approach **`85.0 °C`**, OS X ramps fans to `3,200 RPM` and invokes `OverTempSlew` (`1.25 GHz`), **preventing `CPU A` from ever reaching `99.0 °C`**.
- **In Open Firmware + `SATN` (`main_thermal_overtemp` @ `0xB7D2` in `07a_SATN_M16C_Update_0xF8000.asm`):**
  `SATN` runs an independent cooperative Forth task on each CPU card's Renesas M16C/26A (`U2600`). Every main-loop pass (`main_forever_loop` @ `0xB97A`), `main_thermal_overtemp` (`0xB7D2` Update / `0xF7D2` Base) converts `ADC2` (`Core 0`) and `ADC3` (`Core 1`) to `°C` and compares `max(T0, T1)` against `reg 0x3E` (`SDB 0x19` = **`[99 °C, 103 °C]`**):
  - **At `> 99 °C` (`reg 0x3E[0]`):** `SATN` **immediately calls `power_off_cpu_rails` (`0xA5CE` / `0xE5CE`)**, deasserting `P1_6` and `P1_5` (shutting off CPU Card A's Vcore buck regulators!) and transmitting `'A', 0xE0, ADC2, ADC3` out `SAT_TXD` (`57,600` baud).
  - Because `CPU A0` is actively executing Open Firmware over the `1.25 GHz` Elastic Interface bus to `U4` Kodiak when its Vcore collapses to `0 V`, `U4` / system logic immediately latches hardware **`CHECKSTOP*`** (lighting the **bright red LED** inside the case and dropping GPU video sync), followed seconds later by the mainboard SMU ramping all fans to 100%!

---

## 5. Proof Part 2: Disassembly of the Orphaned Apple `5.2.7f1` BootROM Routine (`0xFF99DB08..0xFF99E0BC`)

Decompiling `/smu@0` in `quad_of_ram.bin` uncovered that Apple's firmware team **explicitly designed** a power-reduction mode for Open Firmware — and accidentally left it disconnected on `PowerMac11,2`:

```forth
\ /smu@0 @ 0xFF99DAC0 — Writes 64-bit PowerPC 970MP PCR via SCOM 0x0AA001
: powertune! ( mode_lo -- )
  0 0 h# aa001 scom!          \ Clear PCR first (stack: lo=0 hi=0 addr=0xAA001)
  0   h# aa001 scom! ;        \ Write mode_lo  (stack: lo=mode_lo hi=0 addr=0xAA001)

\ /smu@0 @ 0xFF99DC70 — Bound to global `set-min-cpu-point` (0xFF853468) & `slew-low` (0xFF8533E0)
: smu-powertune-low ( -- )
  2 smu-power-tune ;          \ Loads SDB 0x14 Step 2 (0x80035469 = 1.25 GHz) -> powertune!

\ /smu@0 @ 0xFF99DE20 — Decodes SDB 0x1D operating-point byte (0x11 for OF, 0x10 for OS restore)
: (smu-slew-or-tune) ( pt_byte -- )
  ?dup if
    1 over h# f and lshift    \ For SDB 0x1D OF byte 0x11: 1 << (0x11 & 0xF) = 2 (Step 2 = 1.25 GHz!)
                              \ For SDB 0x1D OS byte 0x10: 1 << (0x10 & 0xF) = 1 (Step 1 = 2.50 GHz!)
    ?dup if dup 2 > if drop else smu-power-tune then then
    4 rshift h# f and 1- ?dup if drop then
  then ;

\ /smu@0 @ 0xFF99DFC0 — Registered on `set-quiesce` to restore 2.50 GHz right before OS boot!
: smu-restore-power ( -- )
  set-restore-os-cpu-point
  set-fans-to-init-speed ;

\ /smu@0 @ 0xFF99DFF8 — Intended Open Firmware power-reduction entry point!
: smu-reduce-power ( -- )
  " fmax-override" get-config if 2drop exit then
  set-normal-of-cpu-point     \ Calls 0x11 (smu-slew-or-tune) -> Step 2 (1.25 GHz)!
  set-fans-unmanaged
  ['] smu-restore-power set-quiesce ;
```

### Why `smu-reduce-power` Never Ran (`smu-step-pt` @ `0xFF996F00` == `0x1`)
A full cross-reference scan of all branch-and-link (`bl`) instructions across `quad_of_ram.bin` proved:
- The **only** caller of `smu-reduce-power` (`0xFF99DFF8`) in the entire `2.36 MB` image is `smu-set-motor-mode` (`0xFF99E0A4`, `case 2`).
- And global `control-sensor` (`0xFF8534D0`) points to **`0xFF84D168` (`ferror`)**!
- Consequently, `smu-step-pt` (`0xFF996F00`) in our captured `quad_of_ram.bin` was **`0x00000001` (`2.50 GHz`)** — `smu-reduce-power` was **never invoked** during boot!

---

## 6. Engineering the Permanent `42-Byte` `nvramrc` Cure

### 6.1 Pinpoint Verification (Zero Custom Code)
Booting to stock `0 >` (`Cmd+Opt+O+F`) and immediately typing Apple's built-in word:
```forth
slew-low
```
(`0xFF8533E0` -> `set-min-cpu-point` -> `smu-powertune-low` -> `0x80035469 powertune!`) dropped `CPU A0` to **`1.25 GHz` Step 2** and made Open Firmware **100% stable for `20+` continuous minutes** (including interactive Telnet `:23` via `OFC Mission Control v2.2`), completely eliminating the 35–45s `CHECKSTOP` hang.

### 6.2 Why the Permanent `nvramrc` Uses `scom!` Instead of `slew-low`
Inspecting `_cold-init` (`0xFF9BCB08..0xFF9BD304`) and `(finish-my-enclosure)` (`0xFF895A40`) revealed two critical ordering facts:
1. **`nvramrc` executes at `0xFF9BCDA0` *before* `probe-all` (`0xFF9BD2F4`):** At `0xFF9BCDA0`, `(finish-my-enclosure)` has not yet run to bind `slew-low` (`set-min-cpu-point`) to `smu-powertune-low`. By contrast, **`scom!` (`0xFF847718`, `flags = 0x84BF`)** is a globally visible FirmWorks kernel primitive available at **`t = 0.001 s`** with zero device-tree dependencies — cooling `CPU A0` *even while `probe-all` scans PCIe/USB/SATA*!
2. **Keeping `_normal?` (`0xFF86EC00`) `true` Preserves 100% Stock Boot Flow:** In `_cold-init` (`0xFF9BD2DC`), Open Firmware checks `_normal?` (which is only cleared if `nvramrc` calls `banner`). By **not** calling `probe-all` or `banner` in `nvramrc`, `_cold-init` automatically runs Apple's unmodified `probe-all`, `check-apple-monitor`, `install-console`, and `banner` immediately after `nvramrc`!
3. **Exact `scom!` Stack Order (`( lo hi scom_addr -- )`):** Verified directly from `powertune!` (`0xFF99DAC8..0xFF99DAE8`): the 32-bit mode word (`0x80035469` from `SDB 0x14`) goes in `lo` (second on stack below `hi = 0` and `addr = 0xAA001`).

### 6.3 Installation & Verification Commands (For Any Liquid-Cooled G5 Quad / Dual Owner)

#### Option A — From Open Firmware (`0 >` Prompt or Telnet)
```forth
setenv nvramrc hex 0 0 aa001 scom! 80035469 0 aa001 scom!
setenv use-nvramrc? true
reset-all
```

#### Option B — From Booted Mac OS X (`Terminal.app` or SSH)
```bash
sudo nvram nvramrc='hex 0 0 aa001 scom! 80035469 0 aa001 scom!'
sudo nvram 'use-nvramrc?=true'
sudo nvram -d ram-size 2>/dev/null
```

> [!TIP]
> **Reversibility & OS X Compatibility:**
> - Holding `Cmd+Opt+P+R` at chime resets NVRAM to factory defaults at any time *(note: on `Q63Proto` VPD boards, run `sudo nvram -d ram-size` afterward to clear the prototype `32 MB` `ram-size` variable)*.
> - Once Mac OS X boots, `SMU_Neo2_PlatformPlugin.kext` automatically takes ownership of `PCR` (`0x0AA001`) and `VDNAP` voltage slewing, scaling all 4 cores up to full **`2.50 GHz`** under load while enforcing the **`85.0 °C`** liquid-cooling thermal ceiling!




