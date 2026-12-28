# 177 — Power Mac G5 Quad (`PowerMac11,2` / `Q63`): Optical S/PDIF (TOSLINK) Debug Master Dossier

**Date:** `2026-12-23`  
**Status:** **Consolidated Master Reference** *(supersedes scattered notes across `26_`, `33_`, `34_`, `35_`, `40_`, `47_`, `54_`, and `54b_` without removing them)*  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `Q63`, MLB `820-1628-A`, BootROM `5.2.7f1`, `Shasta` `mac-io@7`, `Burr-Brown PCM3052` `codec@8c`, `Cirrus CS8416` `codec@24`, `SMU` `M30280F8-LF` `M16C/28`)  
**Host Bridge Hardware:** **Astro Gaming A50 Base Station** (`OPTICAL IN` + `OPTICAL OUT` passthrough + USB dual-endpoint audio interface)

---

## 1. Executive Summary: What Worked vs. What Was Disproven

This dossier brings together our full optical-debug investigation — both the **zero-solder `OFC1` BFSK optical telemetry link** we got working live at **`75.4–77.0 dB` SNR**, and the **critical hardware correction** on Apple's hidden `Q63` `SPDIF-SMU-DEBUG` (`SMU_SER_SEL`) mux.

| Finding | Verdict | Key Evidence |
| :--- | :---: | :--- |
| **`OFC1` BFSK Audio-Modem TX → Astro A50 → Windows (`1,000 bps`)** | **LIVE PROVEN** | `3/3 L + 3/3 R` bit-exact `CRC-16/X.25 = 0xa858`, **`75.4 dB` SNR**, `peak = -17.11 dBFS` (`spdif_probe_report.json`). |
| **Autonomous Cold-Boot Optical Telemetry (`OFC-Boot v1.2` → `OS X 10.5.8`)** | **LIVE PROVEN** | Unattended `LaunchDaemon` broadcast `OFC1\|BOOT\|OSX10.5.8\|512MB\|OK` at **`77.0 dB` SNR** live (`4/4 L + 4/4 R` replay `CRC = 0x2638`, `76.9 dB`) ([40_](quad_5_2_7f1/40_Live_OFC_Boot_v1_2_Optical_Boot_Telemetry_and_SPD_WP_Report.md)). |
| **Astro A50 Passthrough → G5 Lower Optical IN (`CS8416` `codec@24`)** | **LIVE PROVEN** | `CS8416` rev `7` (`0x7F = 0x27`) **PLL locked** (`0x0C: 0x10 → 0x00`), valid consumer IEC 60958 PCM (`04 01 00 00 02`) ([54_](quad_5_2_7f1/54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md)). |
| **Direct Single-Fiber G5 Loopback (`Top OUT → Lower IN`, no A50)** | **LIVE PROVEN** | `CS8416` locked immediately (`0x0C = 0x00`) ([54b_](quad_5_2_7f1/54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md)). |
| **Apple Really Did Design `Q63` `SMU_SER_SEL` for `SPDIF-SMU-DEBUG`** | **SCHEMATIC PROVEN** | Verbatim line in `M33 REV 07` (`051-6863`, shared SMU sheet with `Q63`): **`Q63 USES SMU_SER_SEL FOR SPDIF-SMU-DEBUG. NOT M23/M33 FEATURE.`** (`NC_SMU_SER_SEL` on `iMac G5`). |
| **SMU `UART1` (`56,818` baud) Always Active on `P6.6`/`P6.7`** | **LIVE PROVEN** | `0x20EC = 0x05`, `U1MR = 0x05` (`8N1`), `U1C1 = 0x03`, `0x20F2 = 0x0001` in live SMU SRAM ([26_](quad_5_2_7f1/26_Quad_SMU_Embedded_SATN_v0051_vs_Live_v0068_and_TOSLINK_Debug.md)). |
| **Driving `P8.1 = 0` (`PD8.1 = 1`) to Mux `UART1` onto Rear TOSLINK** | **HARD `NO-GO`** | **`P8.1` is `NB_RESET*` (`SYS_NORTH_RESET_L`), NOT `SMU_SER_SEL`!** `0xEE 0x02 0x00 0x03F0 0x02` pulled `U4` reset directly over Ethernet (immediate cold reset); `P6.6` saw `0` RX bytes ([179_](179_Q63_SMU_M30280F8_Complete_Pin_Map_and_P0_7_SMU_SER_SEL_Fix.md), [54b_](quad_5_2_7f1/54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md)). |
| **Real `SMU_SER_SEL` Pin Found (`P0.7`, `QFP-80` pin `60`)** | **SCHEMATIC + FLASH PROVEN** | `M33 REV 07` (`051-6863`) maps `SMU_SER_SEL` → **`P0.7`** (`0x03E0` b7). `Andy + RONH` execute `bclr PD0.7@0xF43D3` (`INPUT` / Hi-Z) with **`0` hits on `P0.7`** — **never tested in `54_`/`54b_`**! |
| **Candidate Mux Footprint Spotted on Retail `820-1628-A`** | **PHOTO CANDIDATE *(unprobed)*** | Underside behind `JF300`/`JF301` (`IMG_2477.jpg`, `F7xx` sheet) shows empty 8-pin DNP **`UF701`** + populated **`UF700`** + `RF701..RF708` next to `24.576 MHz` crystal `YD020` (`q63_rear_optical_back_uf701_2477.jpg`). |

### 1.1 Strict Claims vs. Actual Proof Audit (Read This First)

To be completely honest about what is **actually proven** versus what has **not** been tested yet:

| Question | Honest Answer | Exact Scope |
| :--- | :---: | :--- |
| **Did we stream live Mac console / `kprintf` / OF prompt text over optical?** | **NO** | We only transmitted short canned status strings (`OFC1\|PowerMac11,2\|SPDIF_TO_ASTRO_A50_OK\|2500MHz` and `OFC1\|BOOT\|OSX10.5.8\|512MB\|OK`) as `48 kHz` WAV files played via `/usr/bin/afplay`. |
| **Did the Mac actively decode & respond to an input sent *over optical*?** | **NO** | Zero optical command→response (`PING`→`PONG`) round-trips have been run yet. On the G5's **optical RX** side, we only proved **Layer-1 S/PDIF carrier PLL lock** (`CS8416` `0x0C: 0x10 → 0x00`). All active interactive responses (`0xEA` doorbell reply, `U1TBL` writes, `P8.1` cold reset) were driven over **Gigabit Ethernet**. |
| **Did `quad_coreaudio_select.txt` switch CoreAudio to Digital Out?** | **NO** | The helper script hit a Python `2.5` `AttributeError` (`ctypes.c_bool` missing — quoted verbatim in Section 7.2). Stage 1's `afplay` worked only because Digital Out was already the active default output. |
| **Did Stage 3 (`dual_optical_of_tx_rx.wav`) capture real optical signal?** | **NO** | Direct inspection shows **`1` non-quiet sample (`|x| > 20`) out of `1,536,000` frames (`32.00 s`)** on Left (`max = 814` = `-32.1 dBFS` single click) and **`0`** on Right (`RMS = -90.31 dBFS` both channels). |

> **MAJOR CORRECTION (2026-12-23, Dossier [179_](179_Q63_SMU_M30280F8_Complete_Pin_Map_and_P0_7_SMU_SER_SEL_Fix.md)):** Full pin mapping of Apple's `M33 REV 07` (`051-6863`) `U2800` `M30280F8-LF` (`QFP-80`) schematic × live `quad_smu_sfr_ram_16kb.bin` × `64 KB` Flash **SOLVED the mystery**: **`P8.1` (`0x03F0` b1, `19` ops) is literally `NB_RESET*` (`SYS_NORTH_RESET_L`)**, NOT `SMU_SER_SEL`! The real **`SMU_SER_SEL` (`SPDIF-SMU-DEBUG`) is `P0.7` (`QFP-80` pin `60`, `0x03E0` b7, `PD0.7 = 0` INPUT — only `bclr PD0.7@0xF43D3`, `0` hits on `P0.7`!)** — never tested in `54_`/`54b_`. Also note `P8.3` = `SB_CPU_VDNAP0_OR_QREQ_OR_SPDIF` (input).

> **Open Hardware Mystery (Narrowed!):** Since firmware puts `P0.7` in Hi-Z (`INPUT`) and never drives it, continuity-check `U2800` **pin `60` (`P0.7`)** and **pins `28`/`29` (`P6.7`/`P6.6`)** on an unpowered `820-1628-A` board before ever considering a live `P0.7` test.

---

## 2. Physical Cabling Evolution: 4-Stage Topology Block Diagram

How we progressed from a one-way optical capture into the Astro A50 up through a direct single-fiber loopback bypass:

```mermaid
flowchart TB
    subgraph S1["Stage 1 — Single-Fiber TX Only (2026-12-21T02:22, spdif_probe_report.json)"]
        direction LR
        G1_OUT["G5 Top Optical OUT<br/>(PCM3052 / TOSLINK)"] -->|"Fiber #1<br/>75.4–77.0 dB SNR"| A1["Astro A50 Base Station<br/>OPTICAL IN"]
        A1 -->|"USB Audio<br/>IN[1]: Game"| H1["Windows Host<br/>ofc_spdif_optical_modem.py<br/>CRC=0xa858 / 0x2638"]
    end

    subgraph S2["Stage 2 — Switched / Reversed Order (Bench Probe — no separate archived JSON)"]
        direction LR
        H2["Host / Astro A50<br/>OPTICAL OUT"] -.->|"Swapped OUT↔IN<br/>to probe G5 RX side"| G2_IN["G5 Lower Optical IN<br/>(CS8416 / check P6.6)"]
    end

    subgraph S3["Stage 3 — Parallel / Dual-Fiber via A50 Passthrough (2026-12-21T12:24Z, 54_)"]
        direction LR
        G3_OUT["G5 Top Optical OUT<br/>(Shasta I2S-A)"] -->|"Fiber #1"| A3["Astro A50 Base Station<br/>OPTICAL IN → Internal Split"]
        A3 -->|"USB Sniff<br/>(silence; 1 click sample 814)"| H3["Windows Host<br/>dual_optical_of_tx_rx.wav<br/>RMS = -90.31 dBFS"]
        A3 -->|"Fiber #2 (OPTICAL OUT<br/>IEC 60958 Passthrough)"| G3_IN["G5 Lower Optical IN<br/>CS8416 reg 0x0C = 0x00<br/>(PLL LOCKED)"]
    end

    subgraph S4["Stage 4 — Direct Single-Fiber G5 Self-Loopback (2026-12-21T12:51Z, 54b_)"]
        direction LR
        G4_OUT["G5 Top Optical OUT<br/>(bypassing Astro A50)"] -->|"Single Direct Fiber"| G4_IN["G5 Lower Optical IN<br/>CS8416 LOCKED (0x0C=0x00)<br/>Mode0/1: 0/5 UART1 RX<br/>Mode2 P8.1=0: COLD RESET!"]
    end

    S1 --> S2 --> S3 --> S4
```

| Stage | Physical Path | Timestamp / Artifact | Measured Result |
| :---: | :--- | :--- | :--- |
| **1** | `G5 Top OUT → A50 IN → USB → Windows` | `2026-12-21T02:22` · `spdif_probe_report.json`<br/>`2026-12-21T11:44Z` · `live_boot_beacon_rx.wav` | **`75.4 dB` SNR** (`3/3 L+R`, `0xa858`); unattended cold-boot **`77.0 dB` SNR** (`4/4 L+R`, `0x2638`). |
| **2** | Switched/reversed cable order to probe G5 RX | Bench step *(no separate JSON captured)* | Motivated full dual-fiber passthrough + `CS8416` `I2C` inspection. |
| **3** | `G5 Top OUT → A50 IN → (USB sniff + A50 OUT) → G5 Lower IN` | `2026-12-21T12:24Z` · `dual_optical_two_way_report.json` | `CS8416` **PLL locked** (`0x0C: 0x10 → 0x00`); `SMU P6.6 = 0` (`24/24` samples, `RE = 0`). **`dual_optical_of_tx_rx.wav` = silence** (`1` click sample `814`, `RMS = -90.31 dBFS`). |
| **4** | `G5 Top OUT → (direct fiber, no A50) → G5 Lower IN` | `2026-12-21T12:51Z` · `direct_smu_optical_loopback_report.json` | `CS8416` locked (`0x0C=0x00`); `Mode0`/`Mode1` `RI = 0/10`; **`Mode2` (`P8.1 = 0`) = immediate cold reset.** |

---

## 3. Recreated Hardware Schematic (Mermaid)

Combines verified `PowerMac11,2` Device Tree addresses ([34_](quad_5_2_7f1/34_Quad_BareMetal_PCM3052_I2S_Optical_SPDIF_Beacon_Design.md)), live `I2C`/`MMIO`/`SMU` register captures ([35_](quad_5_2_7f1/35_Quad_Dumpster_Beep_Disassembly_and_Live_Optical_Boot_Debug.md), [54_](quad_5_2_7f1/54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md), [54b_](quad_5_2_7f1/54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md)), and Apple's shared `M33 REV 07` (`051-6863`) SMU schematic note. Dashed lines indicate **hypothesized / unprobed** retail `Q63` internal wiring.

```mermaid
flowchart LR
    subgraph G5["Power Mac G5 Quad (PowerMac11,2 / Q63 / 820-1628-A)"]
        subgraph SHASTA["Shasta / K2 mac-io@7 (0x80000000)"]
            FCR1["FCR1 (0x8000003C)<br/>live = 0x5B43B71A<br/>RMW I2S0 bits only:<br/>0x400 / 0x1000 / 0x2000"]
            DBDMA_TX["DBDMA TX<br/>0x80008000<br/>OUTPUT_LAST + STOP"]
            DBDMA_RX["DBDMA RX<br/>0x80008100"]
            I2SA["i2s-a@0 (0x80010000)<br/>layout-id 0x44 (AOAbase)<br/>Fmt 0x10 = 0x41190000<br/>Word 0x60 = 0x02000200"]
            I2SC["i2s-c@8 (0x80014000)<br/>layout-id 0x45 (AOAbase3)"]
            I2C["i2c@18000 (0x80018000)<br/>100 kHz KeyWest I2C"]
            GPIO["gpio@50,3b<br/>clock-mux@31<br/>error-irq@32"]
        end

        subgraph CODECS["Audio / S/PDIF Codecs (i2c-bus@0)"]
            PCM["Burr-Brown PCM3052<br/>codec@8c (7-bit 0x46)<br/>AppleOnyxAudio 2.5.8f1<br/>Reg 0x44=0x03 (SPDIF TX)<br/>Reg 0x4D=0x04 / 0x4E=0x01<br/>Reg 0x4F=0x00(44.1)/0x02(48)"]
            CS["Cirrus CS8416 (rev 7)<br/>codec@24 (ID 0x7F=0x27)<br/>AppleTopazAudio<br/>Reg 0x04=0x80 (RUN=1)<br/>Reg 0x0B=0x42 (PCM)<br/>Reg 0x0C=0x00 (LOCKED)"]
        end

        subgraph SMU["SMU M30280F8-LF (U2800, QFP-80)"]
            UART1["UART1 (56,818 baud 8N1)<br/>U1BRG=0x0A (write-only!)<br/>P6.7 pin 28 DEBUG_TXD<br/>P6.6 pin 29 DEBUG_RXD (RE=0 boot)<br/>RONH 0x20EC=0x05 (always on)"]
            PUMP["P6.3 / P6.4<br/>Delphi LCS Pump 1 & 2 PWMs<br/>(observed toggling live)"]
            P07["P0.7 (pin 60, 0x03E0 b7)<br/>REAL SMU_SER_SEL!<br/>bclr PD0.7@0xF43D3 = Hi-Z IN<br/>(0 hits on P0.7; ext pull-down?)"]
            P81["P8.1 (0x03F0 b1, 19 ops)<br/>NB_RESET* (SYS_NORTH_RESET_L)<br/>NOT optical mux! (54b_ reset)"]
            P83["P8.3 (0x03F0 b3, input)<br/>SB_CPU_VDNAP0_OR_QREQ_OR_SPDIF"]
        end

        MUX{{"2:1 Logic Mux<br/>(unprobed candidate:<br/>DNP UF701 / UF700<br/>on F7xx sheet)"}}
        J_OUT["Rear Top TOSLINK<br/>Optical OUT (1-way LED)<br/>(JF300 / JF301)"]
        J_IN["Rear Lower TOSLINK<br/>Optical IN (1-way PD)<br/>(JF300 / JF301)"]
    end

    subgraph ASTRO["Astro Gaming A50 Base Station"]
        A_IN["OPTICAL IN<br/>(TOSLINK RX)"]
        A_SPLIT["Internal Optical Splitter /<br/>IEC 60958 Passthrough"]
        A_OUT["OPTICAL OUT<br/>(TOSLINK TX)"]
        A_USB["USB Audio Interface<br/>• IN[0]: Headset Mic (Voice) = SILENT<br/>• IN[1]: Line (Game) = LIVE S/PDIF!"]
    end

    subgraph WIN["Windows Host"]
        RX["ofc_spdif_optical_modem.py<br/>WinMM waveIn @ 48 kHz 16-bit<br/>Goertzel Pilot + BFSK + CRC-16/X.25"]
    end

    FCR1 -.->|"enables"| I2SA
    DBDMA_TX --> I2SA
    I2SC --> DBDMA_RX
    I2C -->|"0x8C"| PCM
    I2C -->|"0x24"| CS
    GPIO -.-> I2SA
    I2SA -->|"PCM audio / OFC1 BFSK"| PCM
    CS -->|"recovered PCM / clock"| I2SC

    PCM -->|"S/PDIF TX (SEL=0)"| MUX
    MUX -->|"S/PDIF RX (SEL=0)"| CS

    UART1 -.->|"P6.7 TX (SEL=1, unprobed)"| MUX
    MUX -.->|"P6.6 RX (SEL=1, unprobed)"| UART1
    P07 -.->|"SEL (Hi-Z / pull-down)"| MUX
    MUX -->|"dumb TTL logic"| J_OUT
    J_IN -->|"dumb TTL logic"| MUX

    J_OUT ==>|"Fiber #1 (Stages 1 & 3)"| A_IN
    A_IN --> A_SPLIT
    A_SPLIT ==>|"Fiber #2 (Stage 3)"| J_IN
    A_SPLIT --> A_OUT
    A_SPLIT -->|"48 kHz stereo PCM"| A_USB
    A_USB ==>|"USB"| RX

    J_OUT -.->|"Stage 4 direct loopback<br/>(bypass A50)"| J_IN
```

---

## 4. Role of the Astro Gaming A50 Base Station

Using an off-the-shelf **Astro Gaming A50 Base Station** turned a consumer gaming headset dock into a **galvanically isolated, dual-role optical debug tap**:

1. **Zero Ground Loop / Complete Electrical Isolation:** Optical TOSLINK breaks any ground potential or ESD path between the G5 Quad and the Windows workstation — safe even when the Mac is mid-cold-boot, crashing, or swapping power states.
2. **Exact Windows Capture Endpoints Observed (`spdif_probe_report.json`):**

| WinMM `waveIn` ID | Device Name | Peak / RMS | Signal Role |
| :---: | :--- | :---: | :--- |
| **`IN[0]`** | `Headset Microphone (Astro A50 Voice)` | `-90.31 dBFS` (`peak = 1`) | **Silent** — wireless mic channel, does **not** carry TOSLINK optical audio. |
| **`IN[1]`** | **`Line (Astro A50 Game)`** | **`-17.11` to `-14.05 dBFS`** | **Active S/PDIF capture** — delivers bit-clean `48 kHz` 16-bit stereo PCM (`noise_floor_rms = 0.54–0.55`, **`75.4–77.0 dB` SNR**). |

3. **Transparent Optical Passthrough (`OPTICAL OUT`):** In Stage 3 ([54_](quad_5_2_7f1/54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md)), the base station's `OPTICAL OUT` fed a valid consumer **IEC 60958 PCM stream** (`chan_status = 04 01 00 00 02`, `PCM=1`, `DGTL_SIL=1`) into the G5's lower `Optical IN` port, cleanly locking the **`CS8416`** hardware PLL (`0x0C: 0x10 → 0x00`) with zero parity, bi-phase, or validity errors!
4. **Why Raw `SMU UART1` (`56,818` baud) Cannot Use `PCM3052`, `CS8416`, or the Astro A50:**
   - **SMU cannot speak S/PDIF:** `48 kHz` IEC 60958 S/PDIF requires a **`3.072 MHz` bit clock (`6.144 MHz` bi-phase-mark edge rate)** plus `X`/`Y`/`Z` preambles and parity. `M30280F8-LF` (`10–20 MHz`) has zero S/PDIF peripheral (`1.6–3.2` cycles/edge) and configures `UART1` as plain **`8N1` async serial** (`U1MR = 0x05`, `U1BRG = 0x0A`).
   - **Protocol mismatch + Nyquist:** The Astro A50 expects valid IEC 60958 audio frames (raw `8N1` `UART` drops to `UNLOCK` silence at *any* baud rate, plus `48 kHz < 56,818` baud). `PCM3052` only accepts `I2S`.
   - **Where a mux actually sits:** **Between** `PCM3052`/`CS8416` and the dumb **unidirectional** TOSLINK optical modules (red LED emitter = `OUT` only; photodiode receiver = `IN` only — you cannot flip `OUT` into an input). On the far end, Apple's bench fixture would use a raw `TOTX`/`TORX` pair wired to USB-UART @ `56,818` baud, *not* an audio dock.
   - **Why `OFC1` BFSK works through the A50:** `PCM3052` wraps zero-DC `1,500`/`3,000 Hz` sine tones inside valid `48 kHz` IEC 60958 S/PDIF frames.

### 4.1 Direct PCB Photo Comparison (`Q63` `820-1628-A` vs. `Q37` `820-1475-06` DVT)

- **`Q63` `820-1628-A` (Your Live Quad):**
  - Front side behind `+12V`/GND harness: `q63_rear_optical_front_2461.jpg` (`JF300`, `JF301` gray TOSLINK housings, `JF302` analog, `QF300`).
  - Back side directly behind audio/optical (`F7xx` sheet, next to `24.576 MHz` crystal `YD020`): `q63_rear_optical_back_uf701_2477.jpg` — shows **`UF701`** (empty/DNP `4+4` 8-pin SMD footprint) beside populated **`UF700`** (5/6-pin SMD) and `RF701..RF708`/`CF701..CF704`. **Prime unprobed candidate** for the `SPDIF-SMU-DEBUG` mux (needs close-up marking read + unpowered DMM beep).
- **`Q37` `820-1475-06` (`2003` `PowerMac7,2` `DVT MATRIX "G"` eBay Sample):**
  - Unobstructed view of the 3-pin TTL white-shuttered TOSLINK modules, **but** web `.webp` photos (`1600×1200`) are too low-res to read laser markings, and the underside directly behind the optical pins shows **no obvious DNP 8-pin `UF701` match**. (`Q37` is `PMU`-based, two generations before `Q63`'s `M30280F8-LF` `SMU`.)

---

## 5. Complete `OFC1` Signaling & Software Stack

### 5.1 End-to-End Stack Architecture (Mermaid)

```mermaid
flowchart TB
    subgraph L1["TX Layer A — Bare-Metal Open Firmware 5.2.7f1 (Pre-OS)"]
        FTH["ofc_spdif_of_live_tx.fth<br/>do-map + cpeek guard • RMW FCR1 (0x3C)<br/>I2S-A + DBDMA TX (0x80008000)<br/>Square-wave BFSK (~1470 / 3150 Hz @ 44.1 kHz)"]
    end

    subgraph L2["TX Layer B — Mac OS X 10.5.8 / 10.8.5 Autonomous Boot Beacon"]
        PLIST["com.ofc.opticalbootbeacon.plist<br/>(LaunchDaemon, RunAtLoad=true, Nice=5)"]
        PY_TX["osx_boot_beacon_remote.py (Py 2.5 / 2.7 / 3)<br/>ofc_ml_optical_bootlog.py (10.8.5 rc.server)<br/>sw_vers + sysctl hw.memsize → 48 kHz WAV"]
        AFPLAY["/usr/bin/afplay<br/>→ AppleOnyxAudio (PCM3052)<br/>→ Rear TOSLINK Optical OUT"]
        PLIST --> PY_TX --> AFPLAY
    end

    subgraph WIRE["Physical / Wire Layer — OFC1 BFSK Framing"]
        WAVE["0.2s quiet → 0.4s 1,000 Hz pilot → 0.1s quiet<br/>→ 3×–4× repeated frames (0.15s gap)<br/>1,000 bps (48 samp/bit @ 48 kHz) • F0=1500 Hz, F1=3000 Hz<br/>[AA AA 55 D3 91] [BE16 len] [payload] [BE16 CRC-16/X.25]"]
    end

    subgraph L3["RX Layer — Windows Host DSP Demodulator"]
        WINMM["WinMM waveIn API (ctypes)<br/>IN[1]: Line (Astro A50 Game)<br/>48 kHz, 16-bit stereo • --listen loop"]
        DEMOD["demodulate_mono() in ofc_spdif_optical_modem.py<br/>1) 20 ms Goertzel pilot & noise-floor estimator<br/>2) Burst edge detector (|x| > 200 .. ≤ 20 × 200)<br/>3) 4× (bl_scale, f_scale) SRC matrix<br/>4) ±6 sample onset sweep (0, ±2, ±4, ±6)<br/>5) Goertzel F1 vs F0 bit slicer + CRC-16/X.25 check"]
        WINMM --> DEMOD
    end

    L1 --> WIRE
    L2 --> WIRE
    WIRE --> L3
```

### 5.2 Exact `OFC1` Wire Frame Format

```text
+--------------------+----------+-------------+-------------------------+
|  PREAMBLE (5 B)    | LEN (2B) | PAYLOAD (N) |   CRC-16/X.25 (2 B)     |
|  AA AA 55 D3 91    |  BE u16  | ASCII bytes |   BE u16 (over PAYLOAD) |
+--------------------+----------+-------------+-------------------------+
```

- **Modulation:** Phase-continuous sine BFSK, `-3.1 dBFS` (`0.70 × 32767`), MSB-first per byte.
  - **`'0'` (Space):** `1,500 Hz` (`F0`)
  - **`'1'` (Mark):** `3,000 Hz` (`F1`)
  - **Pilot Tone:** `1,000 Hz` continuous sine (`0.4 s` in probe modem, `0.12 s` in compact `1.644 s` boot beacon).
  - **Bit Duration:** `48` samples/bit @ `48 kHz` = **`1,000 bps`**.
- **CRC-16/X.25 Parameters *(correction to stale note in `34_` line 94!)*:**
  - `init = 0xFFFF`, reflected polynomial `0x8408`, **`xorout = 0xFFFF`** — verified identical across `ofc_spdif_optical_modem.py:L56-L65`, `osx_boot_beacon_remote.py:L34-L44`, and `ofc_spdif_of_live_tx.fth:L18-L34`. *(Note: `34_` line 94 and its C sketch accidentally listed `init = 0x0000` with no final XOR; always use `init = 0xFFFF, xorout = 0xFFFF`.)*
- **Verified Live Payloads:**
  - Probe: `OFC1|PowerMac11,2|SPDIF_TO_ASTRO_A50_OK|2500MHz` → **`CRC = 0xa858`** (`75.4 dB` SNR, `3/3 L + 3/3 R`).
  - Cold-boot LaunchDaemon: `OFC1|BOOT|OSX10.5.8|512MB|OK` → **`CRC = 0x2638`** (`77.0 dB` SNR live / `76.9 dB` WAV replay, `4/4 L + 4/4 R`).

### 5.3 The `AppleOnyxAudio` CoreAudio SRC Quirk We Caught & Fixed
When OS X `10.5.8` played our `48 kHz` WAV through `AppleOnyxAudio` (`PCM3052`), we discovered it **time-scaled the bit length by `44100 / 48000 = 0.91875×` while keeping the `1,500 Hz` and `3,000 Hz` tone pitches unshifted** (`freq_scale = 1.0`). Adding that exact fourth tuple to `demodulate_mono()` in `ofc_spdif_optical_modem.py:L180-L185` locked 100% of frames:

```python
rate_candidates = [
    (1.0, 1.0),
    (44100.0 / 48000.0, 44100.0 / 48000.0),
    (48000.0 / 44100.0, 48000.0 / 44100.0),
    (44100.0 / 48000.0, 1.0),  # CoreAudio SRC: time-scaled 44.1/48 with pitch-preserved F0/F1
]
```

### 5.4 Bare-Metal `PCM3052` (`codec@8c`, 7-bit `0x46`) Init Recipe (`AppleOnyxAudio.kext`)
Decoded from `AppleOnyxAudio.kext` (`0x00002270..0x00002480`) and BootROM `5.2.7f1` `"### Dumpster ###"` `boot-beep` (`0xFFF18A72`) ([35_](quad_5_2_7f1/35_Quad_Dumpster_Beep_Disassembly_and_Live_Optical_Boot_Debug.md)):

| I2C Reg | Value | Purpose |
| :---: | :---: | :--- |
| `0x41` / `0x42` | `0x00` / `0x00` | `DAC_ATTEN_L` / `R` — `0 dB` full scale |
| `0x43` | `RMW & 0xCF` | `DAC_CONTROL` — unmute analog L/R DAC |
| **`0x44`** | **`0x03`** | **`DAC_DEEMPH_AND_SPDIF_CTRL` — enable DAC + Optical S/PDIF TX** |
| **`0x4D`** | **`0x04`** | **`INFO_3` — digital mute control (clear bit 1 to unmute S/PDIF)** |
| **`0x4E`** | **`0x01`** | **`INFO_4` — IEC 60958 Channel Status (`0x01` = consumer PCM; `0x19` = AC3)** |
| **`0x4F`** | **`0x00` / `0x02`** | **`SPDIF_SR` — `0x00` = `44.1 kHz`, `0x02` = `48.0 kHz`** |
| **`0x50`** | **`0x2B`** | **`PCM3052_CTRL` — master clock & I2S framing** |

### 5.5 Noise Margin, Throughput & Scaling Headroom ([47_](quad_5_2_7f1/47_OFC1_Optical_SPDIF_Noise_Margin_BER_and_Throughput_Limits.md))
- **Minimum `100%` lock SNR (AWGN sweep, `10/10` trials):** **`0 dB`**
- **Live Astro A50 measured SNR:** **`75.4–77.0 dB`** (**`+75.4 dB` link margin!**)
- **Current `1,000 bps` throughput (`96 B` payload + `9 B` overhead):** `914.3 bps` effective (`114.3 B/s`) → **`4 KB` panic log in `35.8 s`**
- **Scaling headroom:** That `+75.4 dB` margin leaves huge room to step up to **`4,000–8,000 bps`** (`~4–9 s` per `4 KB` panic dump).

### 5.6 Complete Software & Artifact Inventory

| Component | File | Role |
| :--- | :--- | :--- |
| **Windows RX / Modem** | `ofc_spdif_optical_modem.py` | WinMM `waveIn` continuous listener (`--listen`), Goertzel demodulator, WAV synthesizer |
| **OS X `10.5.8` Boot Beacon** | `osx_boot_beacon_remote.py` | Python `2.5`/`2.7`/`3.x` autonomous `OFC1` TX via `/usr/bin/afplay` |
| **LaunchDaemon Plist** | `com.ofc.opticalbootbeacon.plist` | Runs boot beacon automatically at `RunAtLoad=true` (`Nice=5`) |
| **OS X `10.8.5` Bootlog TX** | `ofc_ml_optical_bootlog.py` | Early `rc.server` optical bootlog sender for `10.8.5-OFC1` |
| **Bare-Metal OF `5.2.7f1` TX** | `ofc_spdif_of_live_tx.fth` | `do-map`/`cpeek`-guarded `Shasta` `I2S-A`/`DBDMA`/`I2C` probe + square-wave BFSK beacon |
| **Dual-Fiber Probe Harness** | `probe_dual_optical_two_way.py` | Stage 3 `CS8416` (`codec@24`) I2C reader + read-only SMU `P6.6`/`P8.1` monitor |
| **Direct Loopback Harness** | `probe_direct_smu_optical_loopback.py` | Stage 4 dynamic `/smu@0` doorbell (`0x1FF69000`) + 3-mode `P8.1`/`UART1` loopback test |
| **SNR / BER Auditor** | `audit_spdif_protocol_snr_and_ber.py` | Offline AWGN (`0..60 dB`), clock-scale (`0.9x..1.05x`), and panic-log timing sweep |
| **ROM / Chime Auditor** | `audit_dumpster_beep_and_spdif_boot_tx.py` | Cross-checks `"### Dumpster ###"` `boot-beep`, `DBDMA`, and `PCM3052` registers |

### 5.7 Test Environment & Out-of-Band Control Plane (How Data Was Collected)

During Stages 3 and 4, **optical TOSLINK was NOT the channel used to control the Mac or read back registers** — a separate **Gigabit Ethernet control plane** ran in parallel the whole time:

```mermaid
flowchart LR
    subgraph WIN["Windows Host"]
        HARN["Python Harnesses<br/>(ofc_spdif_optical_modem.py<br/>probe_dual_optical_two_way.py<br/>probe_direct_smu_optical_loopback.py)"]
        WAVEIN["WinMM waveIn<br/>IN[1]: Astro A50 Game"]
    end

    subgraph G5["Power Mac G5 Quad (192.168.10.200)"]
        OSX["OS X 10.5.8 (Darwin 9.8.0)<br/>• Stage A: SSH reads CS8416 I2C<br/>• Stage 1: SSH triggers afplay<br/>• Cold-boot (40_): LaunchDaemon only"]
        OFC["OFC-Boot v1.2 (Open Firmware)<br/>• OFC-Link UDP :4242<br/>• /smu@0 doorbells (0xEA / 0xEE)<br/>• Shasta FCR1 / I2S-A / DBDMA peeks"]
        OPT["TOSLINK Optical OUT / IN<br/>(PCM3052 / CS8416)"]
    end

    HARN <-->|"Out-of-Band Control Plane:<br/>Gigabit Ethernet (SSH + UDP :4242)"| OSX
    HARN <-->|"Out-of-Band Control Plane:<br/>OFC-Link UDP :4242"| OFC
    OPT <-->|"Data / Optical Plane:<br/>TOSLINK Fiber (± Astro A50)"| WAVEIN
```

| Test Run | Control / Trigger Plane | Telemetry Readback Plane | Optical Plane |
| :--- | :--- | :--- | :--- |
| **Stage 1 (`spdif_probe_report.json`)** | SSH triggered `/usr/bin/afplay` | Local Windows `waveIn` | `OFC1` BFSK WAV → A50 → Windows (`75.4 dB`) |
| **Cold-Boot Beacon (`40_`, `live_boot_beacon_rx.wav`)** | **None** (`RunAtLoad=true` `LaunchDaemon` fired autonomously) | Local Windows `waveIn` (`--listen`) | `OFC1` BFSK WAV → A50 → Windows (`77.0 dB` live / `76.9 dB` replay) |
| **Stage 3 (`54_`, `dual_optical_two_way_report.json`)** | SSH (Stage A) + `OFC-Link` UDP `:4242` (Stage B) | SSH (`CS8416` I2C) + UDP `:4242` (`SMU` SFRs) | Carrier-only passthrough lock (`0x0C: 0x10 → 0x00`); `32 s` WAV capture was silence |
| **Stage 4 (`54b_`, `direct_smu_optical_loopback_report.json`)** | SSH (Stage A) + `OFC-Link` UDP `:4242` (`0xEA`/`0xEE`) | SSH (`CS8416` I2C) + UDP `:4242` (`U1RB`/`P6`/`P8`) | Direct fiber carrier lock (`0x0C = 0x00`); `UART1` `0/10` RX; `P8.1 = 0` reset |

---

## 6. Guardrails, Lessons Learned & Post-G5 Context

1. **Never drive SMU `P8.1` (`0x03F0` bit 1) LOW** via `0xEE 0x02` on retail `PowerMac11,2` — it is **`NB_RESET*` (`SYS_NORTH_RESET_L`)**, an active-LOW `U4` Northbridge reset (`179_`, `54b_`), **not** `SMU_SER_SEL` (`P0.7`, pin `60`).
2. **`U1BRG` (`0x03A9`) is write-only** on `M30280F8-LF` (`54_`) — varying readback bytes are floating bus noise, not baud drift.
3. **Always read-modify-write `Shasta FCR1` (`0x8000003C`)** — it shares clock bits with `K2` SATA/FW/USB/Ethernet (`35_`).
4. **Classic Mac OS `Str31` (`<= 31` char) HFS+ filename limit** applies to Forth probes loaded by Open Firmware (`40_`).
5. **Post-G5 Apple outlook (`~5–15%`):** `M33 REV 07` (`051-6863`) proves Apple already dropped `SPDIF-SMU-DEBUG` on the sibling `iMac G5` (`NC_SMU_SER_SEL`). Post-G5 Intel Macs moved to `SMC` + `LPC`/`XDP` pads and 3.5 mm combo jacks (only `Mac Pro 1,1–5,1` and early `Apple TV` kept dedicated TOSLINK), while Apple shifted muxed consumer-port debugging to **electrical** interfaces (30-pin `UART`, Lightning, and Apple Silicon USB-C `SBU`/PD VDM serial). No indexed public production schematics outside our archived `M23`/`M33` PDFs document a TOSLINK ↔ UART debug mux.

---

## 7. Verbatim Captured Outputs (Reproduced Directly from Raw Repo Artifacts)

### 7.1 Windows Offline Replay of Archived Optical WAVs (`ofc_spdif_optical_modem.demodulate_mono()`)
Re-executed directly against the saved `.wav` files in `captures/spdif_astro_a50_probe/` on `2026-12-23`:
```text
=== rx_in1_Line__Astro_A50_Game_.wav (216000 frames @ 48000 Hz, 4.50s) ===
  L: {"ok": true, "frames_ok": 3, "bursts_detected": 4, "payload": "OFC1|PowerMac11,2|SPDIF_TO_ASTRO_A50_OK|2500MHz", "crc_rx": "0xa858", "rate_scale": 0.91875, "snr_db": 75.4, "noise_floor_rms": 0.55, "signal_rms": 3214.9, "peak_dbfs": -17.11, "rms_dbfs": -24.8}
  R: {"ok": true, "frames_ok": 3, "bursts_detected": 4, "payload": "OFC1|PowerMac11,2|SPDIF_TO_ASTRO_A50_OK|2500MHz", "crc_rx": "0xa858", "rate_scale": 0.91875, "snr_db": 75.4, "noise_floor_rms": 0.54, "signal_rms": 3214.9, "peak_dbfs": -17.11, "rms_dbfs": -24.8}
=== live_boot_beacon_rx.wav (216000 frames @ 48000 Hz, 4.50s) ===
  L: {"ok": true, "frames_ok": 4, "bursts_detected": 4, "payload": "OFC1|BOOT|OSX10.5.8|512MB|OK", "crc_rx": "0x2638", "rate_scale": 0.91875, "snr_db": 76.9, "noise_floor_rms": 0.55, "signal_rms": 3875.9, "peak_dbfs": -14.05, "rms_dbfs": -24.49}
  R: {"ok": true, "frames_ok": 4, "bursts_detected": 4, "payload": "OFC1|BOOT|OSX10.5.8|512MB|OK", "crc_rx": "0x2638", "rate_scale": 0.91875, "snr_db": 76.9, "noise_floor_rms": 0.55, "signal_rms": 3875.9, "peak_dbfs": -14.05, "rms_dbfs": -24.49}
=== dual_optical_of_tx_rx.wav (1536000 frames @ 48000 Hz, 32.00s) ===
  L max=814 non-quiet(|x|>20)=1 | R max=3 non-quiet=0
```

### 7.2 Verbatim Mac OS X Outputs (`quad_audio_info.txt` & `quad_coreaudio_select.txt`)
```text
Burr Brown PCM3052: ... S/PDIF Digital Output (PluginID: Onyx)
Crystal Semiconductor CS84xx: ... S/PDIF Digital Input (PluginID: Topaz)
---VOL---
output volume:44, input volume:13, alert volume:100, output muted:false
---TOPAZ---
"AOAAttributes" = {"SoftwareInputGain"=No,"PluginID"="Topaz","OutputLatency"=4,"InputLatency"=60}
```
And the real error from `quad_coreaudio_select.txt` (proving the selector script failed on Python `2.5`):
```text
Traceback (most recent call last):
  File "/tmp/ofc_ca_sel.py", line 10, in <module>
    cf.CFStringGetCString.restype = ctypes.c_bool
AttributeError: 'module' object has no attribute 'c_bool'
```

### 7.3 Verbatim Open Firmware `5.2.7f1` & OS X `10.5.8` Outputs (`live_v1_2_verification_report.json`)
```text
[OFC1] Shasta FCR1(0x3C)=5b43b71a
[OFC1] I2S-A  Fmt (0x10)=41190000
[OFC1] I2S-A  Word(0x60)=2000200
[OFC1] DBDMA  Stat(0x04)=8000
[OFC1] I2C@18k Ctrl(0x0)=c
0 4
```
```text
Darwin admins-power-mac-g5.local 9.8.0 Darwin Kernel Version 9.8.0: Wed Jul 15 16:57:01 PDT 2009; root:xnu-1228.15.4~1/RELEASE_PPC Power Macintosh
hw.memsize: 536870912
```

### 7.4 Verbatim Stage 3 `CS8416` & Stage 4 `SMU` Doorbell Excerpts (`dual_optical_two_way_report.json` / `direct_smu_optical_loopback_report.json`)
```text
Stage 3 CoreAudio: dIn=260(st=0) dOut=260(st=0)
  id=260 in_stm=1 out_stm=1 nm_in='Built-in Audio'   ssrc='line'('Line In')    nsrt=44100.0
  id=258 in_stm=1 out_stm=0 nm_in='Built-in Audio 2' ssrc='spdf'('Digital In') nsrt=44100.0
CS8416_PASS0: id=0x27 (rev 7) ctrl4=0x80 fmt=0x42 rx_err=0x10 (UNLOCK=1 sticky cleared) chan=04 01 00 00 02
CS8416_PASS1: id=0x27 (rev 7) ctrl4=0x80 fmt=0x42 rx_err=0x00 (UNLOCK=0, PLL LOCKED)   chan=04 01 00 00 02

Stage 4 /smu@0 0xEA sanity: "ffffffff d 1ff69000 d00a03b 0" (cbuf=0x1FF69000, Andy 0x0D.00.A0)
Mode0_DefaultBootMux: tx=[55,A5,4F,46,43] ok=true | p6_b6=0 | u1c1=0x07 | u1rb=0x01FF | ri_hits=0/5
Mode1_P8_1_HIGH:      tx=[55,A5,4F,46,43] ok=true | p6_b6=0 | u1c1=0x07 | u1rb=0x01FF | ri_hits=0/5
Mode2_P8_1_LOW:       IMMEDIATE_HARDWARE_COLD_RESET_TO_OFC_BOOT_V1_2 (here=0xFFA44D94, depth=0)
```

---

## 8. Two Clean Next Tests (Closing Every Remaining Gap)

### Test A — Audio-Layer Active Two-Way Optical Proof (`OFC1` BFSK, Near-Zero Risk)
1. **Fix `c_bool` (`ctypes.c_ubyte`)** in the OS X CoreAudio helper so it explicitly selects `Built-in Audio 2` (`ssrc='spdf'`, `Digital In`) and `S/PDIF Digital Output` instead of relying on defaults.
2. **True optical `PING` → `PONG` round-trip (zero Ethernet in the data path!):**
   - Windows sends `OFC1|PING|<nonce>` out `Astro A50 OPTICAL OUT` → G5 `Lower Optical IN` (`Digital In`, `CS8416`).
   - A small Mac listener records `Digital In`, runs `demodulate_mono()`, verifies `CRC-16/X.25`, executes a safe read-only query (uptime/temp/RAM), and transmits `OFC1|PONG|<nonce>|<reply>` back out G5 `Top Optical OUT` → `Astro A50 OPTICAL IN` → Windows!
3. **Optional live console stream:** Feed a ring-buffered tail of `/var/log/system.log` or `dmesg` into `OFC1` frames at `4,000 bps` (well within our `+75.4 dB` SNR margin) while keeping `OFC-Link` Ethernet unplugged.

### Test B — Hardware `SMU UART1` (`56,818` Baud) & `P0.7` (`SMU_SER_SEL`) Verification
1. **Unpowered first (zero risk):** On an open, unplugged `820-1628-A`, take a close-up photo of **`UF700`/`UF701`/`RF701..RF708`** (underside) and behind `JF300`/`JF301` (`+12V`/GND harness moved aside). Beep **`U2800` pin `60` (`P0.7` = `SMU_SER_SEL`)** and **pins `28`/`29` (`P6.7`/`P6.6`)** to `UF701`, `UF700`, `RF701..RF708`, and `JF300`/`JF301`.
2. **Never toggle `P8.1` (`NB_RESET*`)!** Only consider probing `P0.7` live after confirming pin `60` is not strapped to a reset/power rail.
3. **Use the right optical receiver:** Point a **raw `TORX`/photodiode → logic analyzer or USB-UART (`56,818` baud `8N1`)** at Top `Optical OUT` (or probe `P6.7` directly at cold boot) — never an audio S/PDIF dock like the Astro A50.
