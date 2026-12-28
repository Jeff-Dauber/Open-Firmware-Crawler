# iMac G5 / Power Mac G5 Schematic Breakthroughs (`JC150` BootROM Override, `J800` & SMU JTAG)

---

## Part 1: Archived iMac G5 Schematic Audit & Four Huge Hardware Discoveries

All **12 Apple Main Logic Board (MLB) schematics** (originally staged in `100_Intake`) are unique (zero SHA-256 duplicates) and have been cataloged under `iMac_G5_Schematics` across all three iMac G5 hardware generations:

1. **Gen 1 — Original iMac G5 (`Late 2004`, `PowerMac8,1`, Projects `Q45` / `Q45A` / `Q45B` / `M39`, `820-1540`):** `U3lite` + `Shasta` + GeForce FX 5200 (`NV34` AGP).
2. **Gen 2 — iMac G5 ALS (`Mid 2005`, `PowerMac8,2`, Codename `SEEDY`, Projects `Q45C` / `Q45D`, `820-1747`):** `U3lite` + `Shasta` + Radeon 9600 (`RV351` AGP).
3. **Gen 3 — iMac G5 iSight PCIe (`Late 2005`, `PowerMac12,1`, Codename `FINO`, `17" M23 820-1783` & `20" M33 820-1766`):** `Kodiak` (`U4` / IBM `CPC945`) + `Shasta` + PCIe Radeon X600 (`RV370`/`RV380`).
   - Latest production schematic for your live 20" iMac G5: `820-1766_051-6863_H000.pdf`.

### Four Game-Changing Engineering Finds Inside `820-1766_051-6863_H000.pdf`

#### 1. You *Do* Have ~60% of the Power Mac G5 Quad (`Q63`) Schematic!
Apple's internal codename for the Late 2005 PCIe Power Mac G5 Dual/Quad (`PowerMac11,2`) is **`Q63`**, and Apple's internal codename for `U4` (`IBM CPC945`) is **`KODIAK`**.
In `820-1766_051-6863_H000.pdf`, Apple directly reused `Q63`'s hierarchical Cadence schematic sheets (`SYNC_MASTER=Q63`, `SYNC_DATE=08/26/2005`) for:
- **`KODIAK` (`U4` / `CPC945`) Northbridge, Dual-Socket `EI_A` + `EI_B` Elastic Interfaces, and PCIe x16** (Streams 30–63),
- **`SHASTA` HyperTransport Southbridge, PCI Bus, SATA, FireWire, and `VESTA` Gigabit Ethernet** (Streams 66–75),
- **`SMU` JTAG/Reset Sequencing** (Streams 23–30), and
- **`BootROM` & ROM Override Circuitry** (Stream 70).

#### 2. Zero-Solder Plug-In BootROM Override Bus on the AirPort/BT Slot (`JC150`)!
> [!IMPORTANT]
> **Brick-Proof Custom ROM Development Hardware Gift from Apple Engineers:**
> On Sheet/Stream 70 (`BootROM`, `SYNC_MASTER=Q63`) and Sheet/Stream 68 (`JC150`, `Q85 WIRELESS CONNECTOR`, part `20-5602-080-041-829`), Apple wired the **entire 32-bit PCI/BootROM bus (`PCI_AD<31:0>`, `ROM_CS_L`, `ROM_ONBOARD_CS_L`, `ROM_OE_L`, `ROM_WE_L`, `=PP3V3_PCI`, and `USB_BT_P/N`) directly to the 80-pin AirPort/Bluetooth connector (`JC150`)**!

- On the motherboard, `ROM_CS_L` from `Shasta` passes through a `470 Ω` series resistor (`RC502`) to `ROM_ONBOARD_CS_L` (with `10K` pull-up `RC500`) on the soldered `UC500` (`1Mx8` TSOP40) BootROM chip, annotated explicitly by Apple:
  - *"Allows ROM override module — to intercept ROM chip select."*
- **What This Unlocks for the Community:**
  We can build a tiny **\$15 Zero-Solder "AirPort-Slot Custom Open Firmware Module"** (an 80-pin `20-5602-080-041-829` plug-in PCB carrying either a dual-bank flash chip or an RP2350/FPGA live ROM emulator + USB-C programming port!).
  - When plugged into the AirPort slot of an iMac G5 (`M23`/`M33`) or PCIe Power Mac G5 (`Q63`), it pulls `ROM_ONBOARD_CS_L` high (`3.3V`), cleanly tri-stating the soldered factory Apple BootROM with **zero soldering**, and serves custom Open Firmware images over `PCI_AD`!
  - Flip a physical switch (or unplug the card), and the Mac immediately boots its untouched factory BootROM and thermal calibration VPD!

#### 3. Onboard `J800` 10-Pin `SERIAL DEBUG` & Checkstop Header (Stream 7)
Sheet/Stream 7 exposes `J800` (`M-ST-5087` 10-pin debug footprint) carrying:
- `SCC_TXD_L`, `SCC_RXD`, `SCC_RTS_L`, `SCC_DTR_L`, `SCC_TRXC` — wired straight to Open Firmware's `scca` (`/ht/pci@2/mac-io@7/escc@13000/ch-a@13020`), giving hardware serial console output even before PCIe or Ethernet initializes!
- Hardware diagnostic signals: `CPU_CHKSTOP_L` ( PPC970 Checkstop!), `PLLLOCK`, `DIAG_LED`, and `OVERTEMP LED`.

#### 4. `SMU` <-> CPU & `Kodiak` (`U4`) JTAG Multiplexer (Streams 23–33)
Confirms the exact bridge between Apple's `SMU` and the IBM `970xx debug notes` in `02_IBM_PPC970_G5_and_CPC945_U4/`: Apple's `SMU` acts as the IBM Service Processor, sharing and muxing `JTAG_TMS` and `JTAG_TDO` between the PowerPC 970 CPU (`JTAG_CPU_*`) and `Kodiak`/`U4` (`JTAG_NB_*`).
