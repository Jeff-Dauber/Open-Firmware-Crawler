# 179 — `PowerMac11,2` (`Q63`) SMU `M30280F8-LF` (`U2800`) Complete Pin Map & Root-Cause Correction: `P8.1 = NB_RESET*`, `P0.7 = SMU_SER_SEL`

**Date:** `2026-12-23`  
**Status:** **PRIMARY-SOURCE PROVEN** *(Apple `M33 REV 07` `051-6863` schematic `stream 23`/`26` × live `quad_smu_sfr_ram_16kb.bin` × `quad_smu_m16c_flash_64kb.bin` disassembly)*  
**Corrects:** Earlier mislabeling of `P8.1` (`0x03F0` bit 1) as `SMU_SER_SEL` in [26_](quad_5_2_7f1/26_Quad_SMU_Embedded_SATN_v0051_vs_Live_v0068_and_TOSLINK_Debug.md), [54_](quad_5_2_7f1/54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md), [54b_](quad_5_2_7f1/54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md), and [177_](177_G5_Quad_TOSLINK_SPDIF_Optical_Debug_Master_Dossier.md).

---

## 1. Executive Discovery (Solved the Entire `SMU_SER_SEL` Mystery!)

Cross-referencing Apple's **actual** `U2800` `M30280F8-LF` (`QFP-80`) schematic (`APPLE IMAC G5 M33 MLB FINO PROTO2 - 051-6863 - REV 07.pdf`, `stream 23` + `stream 26`: *"ALIASES ARE ONLY NECESSARY WHERE USE DIFFERS FROM Q63."*) against our captured `Q63` SMU `64 KB` Flash and `16 KB` SFR/RAM dump resolves **every single anomaly at once**:

1. **`P8.1` (`0x03F0` bit 1, `19` bit-ops in `"Andy"`) is literally `NB_RESET*` (Northbridge `U4` active-LOW Reset)!**
   - Every power-down/reset path in `"Andy"` (`0xF377F`, `0xF3AF7`, `0xF3D0E`, `0xF3E39`, `0xF3F1E`, `0xF3F6D`, `0xF3FCC`, **`0xF3FEE`**, `0xF40BB`) executes `bclr P8.1` (`0x1F81`) + `bset PD8.1` (`0x1F91`).
   - That is why `Mode2` (`0xEE 0x02 0x00 0x03F0 0x02`) in `54b_` triggered an **instantaneous cold reset** over Ethernet — it literally pulled **`U4` `NB_RESET*`** LOW!
2. **`SMU_SER_SEL` (`SPDIF-SMU-DEBUG`) is actually on `P0.7` (`QFP-80` pin `60`, SFR `P0 = 0x03E0` bit 7 / `PD0 = 0x03E2` bit 7)!**
   - Verbatim schematic note (`stream 26`): **`Q63 USES SMU_SER_SEL FOR SPDIF-SMU-DEBUG. NOT M23/M33 FEATURE.`**
   - **Never tested in `54_` or `54b_`!**
   - **Critical firmware finding:** In `quad_smu_m16c_flash_64kb.bin` (`"Andy"` + `"RONH"`), **`P0.7` (`0x1F07`) has `0` hits**, and **`PD0.7` (`0x1F17`) has only `1` hit**:
     - `0xF43D3: 7e 8f 17 1f` = **`bclr PD0.7`** (sets **`P0.7` to INPUT / Hi-Z**, right next to `bclr PD1.5` `POWERFAIL*` and `bclr P3.6` / `bset PD3.6` `DIAG_LED`!).
   - Live `quad_smu_sfr_ram_16kb.bin` confirms **`P0 = 0x20` (`b7 = 0`), `PD0 = 0x70` (`b7 = 0` → `INPUT`)**.
   - **Implication:** Either `SMU_SER_SEL` is **externally pulled/strapped** (read/Hi-Z by SMU rather than driven), or Apple only drove `P0.7` in factory/diagnostic SMU firmware — **do NOT poke `P0.7` live until continuity-checking `QFP-80` pin `60` on an unpowered `820-1628-A`!**
3. **`P8.3` (`0x03F0` bit 3) is `SB_CPU_VDNAP0_OR_QREQ_OR_SPDIF`!**
   - Verbatim schematic note: *"M23/M33 DOESN'T NEED TO MAKE VDNAP0 DO TRIPLE-DUTY."*
   - Firmware uses it strictly as an **input**: `0xF6273: bclr PD8.3`, `0xF6FBB: btst P8.3` (live `P8.3 = 1`, `INPUT`).

---

## 2. Complete `Q63` `M30280F8-LF` (`U2800`) Pin Map (Schematic × Live SFR × Firmware)

**Live Legend:** `O0`/`O1` = Output (`PD=1`, value `0`/`1`) · `i0`/`i1` = Input (`PD=0`, value `0`/`1`) from `quad_smu_sfr_ram_16kb.bin` · `ops` = count of `0x7E 8F/9F/AF/BF xx 1F` direct bit-ops in `Andy + RONH`.

| Port.Bit | `M33` Base Name | **`Q63` Actual Net (`stream 26` Alias)** | Live `Q63` | `ops` | Notes / Discrepancy Check |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **`P0.0`** | `CPU_SENSE_I0` | `NC` *(Q63 uses SAT)* | `i0` | `0` | Unused on Q63 (`SATN` handles CPU sense) |
| **`P0.1`** | `CPU_SENSE_V0` | `NC` *(Q63 uses SAT)* | `i0` | `0` | Unused on Q63 |
| **`P0.2`** | `CPU_TEMP0` | `NC` *(Q63 uses SAT)* | `i0` | `4` | `bclr PD0.2`, `bclr P0.2`, `bset PD0.2`, `btst P0.2` (`0xF2148..0xF215F`, likely `0xEE` helper/legacy) |
| **`P0.3`** | `CPU_BYPASS` | `CPU_BYPASS` | `i0` | `4` | Same pattern (`0xF216C..0xF2183`) |
| **`P0.4`** | `FAN_CNTL0_4` | **`SMU_FAN_RPM3`** | `O0` | `0` | Q63 extra fan PWM (byte-written via `PD0=0x70`) |
| **`P0.5`** | `FAN_CNTL0_5` | **`SMU_FAN_RPM4`** | `O1` | `0` | Q63 extra fan PWM |
| **`P0.6`** | `FAN_CNTL0_6` | **`SMU_FAN_RPM5`** | `O0` | `0` | Q63 extra fan PWM |
| **`P0.7`** | `SMU_SCCL_SEL` | **`SMU_SER_SEL` (`QFP-80` pin `60`)** | **`i0`** | **`1`** | **`SPDIF-SMU-DEBUG`! Only `bclr PD0.7@0xF43D3`; `0` hits on `P0.7`!** |
| `P1.0` | `CPU_SENSE_I1` | `SMU_PWRSEQ_P1_0` | `i1` | `0` | Power sequencer |
| `P1.1..1.3` | `CPU_SENSE_V1` / `TEMP1` / `PS1_3` | `SMU_PWRSEQ_P1_1..3` | `O0 O0 O0` | `0` | Power sequencer (`PD1 = 0x0E`) |
| `P1.4` | `PS1_4` | `SMU_PWRSEQ_P1_4` | `i1` | `0` | Power sequencer |
| `P1.5` | `POWERFAIL*` | `POWERFAIL*` | `i1` | `2` | `btst P1.5@0xF427C`, `bclr PD1.5@0xF43CF` |
| `P1.6` | `CPU_VID_LE0` | **`SMU_FAN_TACH9`** | `i0` | `2` | Q63 tach 9 |
| `P1.7` | `DOOR_AJAR*` | **`SYS_DOOR_AJAR_L`** | `i1` | `2` | Case door interlock |
| `P2.0` | `CPU_VID_LE1` | **`SMU_FAN_TACH6`** | `i1` | `4` | Q63 tach 6 (LCS pump #6!) |
| `P2.1` | `FAN_TACH2_1` | **`SMU_FAN_TACH7`** | `i0` | `4` | Q63 tach 7 |
| `P2.2..2.4` | `FAN_TACH2_2..4` | `FAN_TACH2_2..4` | `i1 i0 i0` | `0` | Fan tachs (`PD2 = 0x00`) |
| `P2.5..2.7` | `FAN_TACH2_5..7` | **`SMU_FAN_TACH3..5`** | `i1 i1 i1` | `0` | Q63 extra fan tachs |
| `P3.0..3.1` | `IIC_A_DAT/CLK` | `I2C_SMU_A_SDA/SCL` | `i1 i1` | `41/63` | Bit-banged I2C A (`PD3.0/1` open-drain toggle) |
| `P3.2..3.3` | `TDI / TCK` | **`I2C_SMU_A_SCL_IN/OUT_L`** | `i1 i1` | `7/25` | Q63 I2C bus A |
| `P3.4..3.5` | `IIC_E_DAT/CLK` | `IIC_E_DAT/CLK` | `i1 i1` | `4/4` | I2C bus E |
| `P3.6` | `DIAG_LED` | `DIAG_LED` | `O0` | `2` | `bclr P3.6@0xF43D7`, `bset PD3.6@0xF43DB` |
| `P3.7` | `OVERTEMP*` | `OVERTEMP*` | `i0` | `1` | `btst P3.7@0xFCD90` |
| `P6.0..6.5` | `CPU_VID[0..5]` | `P6.0/3/4` = `OUT` (`PD6=0x19`) | `O1 i0 i0 O0 O0 i0` | `0` | Note `54_` observed `P6.3`/`P6.4` toggling live (LCS pump PWMs!) |
| **`P6.6`** | `DEBUG_RXD` | **`SMU_BOOT_RXD` (`QFP-80` pin `29`)** | **`i0`** | **`2`** | `UART1` `RXD1` (`btst P6.6@0xFC11B, 0xFC29E`) |
| **`P6.7`** | `DEBUG_TXD` | **`SMU_BOOT_TXD` (`QFP-80` pin `28`)** | **`i1`** | **`0`** | `UART1` `TXD1` (peripheral-muxed, idle HIGH!) |
| `P7.0..7.1` | `IIC_B_DAT/CLK` | `IIC_B_DAT/CLK` | `i1 i1` | `4/4` | I2C bus B |
| `P7.2` | `CPU_TMS` | **`PWM FAN`** *(Q63 note)* | `O0` | `2` | `bclr P7.2@0xF4F65`, `bset PD7.2@0xF4F69` |
| `P7.3..7.5` | `FAN_CNTL7_3..5` | `FAN_CNTL7_3` / `I2C_SMU_CPU_SCL_IN` / `FAN_CNTL7_5` | `O1 i0 O0` | `0` | `PD7 = 0xAC` |
| `P7.6` | `VDNAP2` | `VDNAP2` | `i1` | `0` | `PD7.6 = 0` |
| `P7.7` | `FAN_CNTL7_7` | `FAN_CNTL7_7` | `O1` | `0` | Fan PWM |
| `P8.0` | `SYSTEM_LED` | `SYSTEM_LED` | `O0` | `4` | Front power LED |
| **`P8.1`** | **`NB_RESET*`** | **`SYS_NORTH_RESET_L`** | **`i1`** | **`19`** | **Active-LOW `U4` reset! Triggered `54b_` cold reset!** |
| `P8.2` | `PME*` | `PME*` | `i1` | `2` | Wake event |
| **`P8.3`** | `VDNAP0` | **`SB_CPU_VDNAP0_OR_QREQ_OR_SPDIF`** | **`i1`** | **`2`** | **Triple-duty input (`bclr PD8.3@0xF6273`, `btst P8.3@0xF6FBB`)!** |
| `P8.4` | `SLEWING*` | `SLEWING*` | `i1` | `1` | `btst P8.4@0xFD0AB` |
| `P8.5` | `NB_TMS` | **`I2C_SMU_CPU_SDA_OUT_L`** | `i1` | `2` | `bset/bclr PD8.5@0xFD0E4/EA` |
| `P8.6` | `POWERUP*` | `POWERUP*` | `O0` | `0` | Power rail enable (`PD8.6=1`) |
| `P8.7` | `SLEEP` | `SLEEP` | `O0` | `3` | Sleep control (`PD8.7=1`) |
| `P9.0` | `CLK_RESET*` | `CLOCK_RESET_L` | `O1` | `4` | Clock generator reset |
| `P9.1` | `CPU_HRESET` | **`SMU_FAN_TACH8`** *(Q63 note)* | `i0` | `7` | Q63 tach 8 (PCIe fan!) |
| `P9.2` | `SMU_DOORBELL*` | `SMU_DOORBELL*` | `i0` | `1` | `btst P9.2@0xF4C14` |
| `P9.3` | `STOP_XTAL*` | `STOP_XTAL*` | `O1` | `5` | Crystal stop |
| `P9.5..9.6` | `PS9_5..6` | `SMU_PWRSEQ_P9_5..6` | `O0 i1` | `0` | Power sequencer |
| `P9.7` | `SLOT_TOTAL_PWR` | **`SYS_SLOT_PWR`** | `i0` | `0` | Q63 PCIe slot power sense |
| `P10.0` | `VDNAP1` | `VDNAP1` | `i1` | `0` | CPU B VDNAP |
| `P10.1` | `IO_RESET*` | `SMU_IO_RESET_L` | `i1` | `13` | Shasta/K2 I/O reset |
| `P10.2..10.4` | `SUSPEND_ACK/IO/REQ*` | Suspend handshake | `i1 i1 O1` | `4/3/14` | Power state machine |
| `P10.5..10.6` | `PWR_BUTTON*` / `RST_BUTTON*` | Front panel buttons | `i1 i1` | `4/2` | Active-LOW buttons |
| `P10.7` | `TDO` | **`I2C_SMU_CPU_SCL_OUT_L`** | `i1` | `1` | `btst P10.7@0xFD10A` |

---

## 3. Unaccounted / Interesting Findings & Safe Next Step

1. **Zero mystery left on `P8.1`:** It is unambiguously **`SYS_NORTH_RESET_L` (`NB_RESET*`)**. Never drive `P8.1` LOW.
2. **True `SMU_SER_SEL` pin is `P0.7` (`QFP-80` pin `60`, `0x03E0` bit 7):** Firmware **never drives it** (`bclr PD0.7` only at `0xF43D3`; `0` references to `P0.7` in `"Andy"` + `"RONH"`).
3. **Also note `P8.3` (`SB_CPU_VDNAP0_OR_QREQ_OR_SPDIF`):** Firmware reads it as an input (`btst P8.3@0xF6FBB`, live `= 1`), never drives it.
4. **Safe Next Hardware Check (unpowered `820-1628-A` multimeter continuity):**
   - Locate **`U2800` (`M30280F8-LF`, `QFP-80`)** on the `820-1628-A` board and beep:
     - **Pin `60` (`P0.7` = `SMU_SER_SEL`)** → look for pull-up/pull-down resistors, DNP mux IC, or trace toward the rear **TOSLINK** optical jacks!
     - **Pins `28`/`29` (`P6.7` `TXD1` / `P6.6` `RXD1`)** → trace to `J2904` / test pads / any mux chip near the rear optical jacks.
   - Only after confirming Pin `60` is **not** strapped to a reset/power rail should any live `P0.7` (`0x03E0` bit 7) test even be considered.
