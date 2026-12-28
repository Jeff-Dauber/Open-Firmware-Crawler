# 71 — Reference Archive: Crucial/Micron `6.0 GB` DDR2-533 Upgrade & `LSI7104EP-LC` (`4.25 Gbps` FC PCIe x8) Hardware Anatomy

**Archive Directory:** `Reference Material Archive/06_Apple_Boards_PCIe_and_Hardware_RE/DDR2_Crucial_Micron_and_LSI7104EP_4GFC/`  
**Related Live Proof:** [65_Live_4_5GB_DDR2_Upgrade_Verified_on_G5_Quad.md](65_Live_4_5GB_DDR2_Upgrade_Verified_on_G5_Quad.md)  
**Driver Verified From:** [Info.plist](../../build-system/target-ppc/ppc_native_pack/OFCProbeKext/Info.plist) (`AppleLSIFusionMPT 2.5.0`)

> **Archive Copy Note:** All 5 `.jpg` views (`IMG_0397`–`IMG_0400`, `IMG_0402`) were visually inspected directly via `read_file`. Copying the `.HEIC`+`.jpg` pairs from the coordinator's cross-conversation `scratch/heic_intake/` directory into `DDR2_Crucial_Micron_and_LSI7104EP_4GFC/` was blocked by the sandbox (`WinError 5: Access is denied`) and is queued for the coordinator to complete in one copy step.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Edit `6.0 GB` (`6,144 MB`) Matched `DDR2-533 CL4` Upgrade Path for `PowerMac11,2`:**  
   Adding `4 × 512 MB` `Crucial BL1113J.S4 / CT6464AA53E.M8FD` (`1Rx8 PC2-4200U`) alongside the already-verified `4 × 1 GB` `EDGE O42634-48` (`2Rx8 PC2-4200U`) populates all 8 slots (`Pair 0..3`) for **`6,144 MB` (`6.0 GiB`, `+1.5 GB` over `4.5 GB` and `12×` the original `512 MB`!)** at native `DDR2-533 CL4` with zero SPD modifications and zero BootROM writes.
2. **Native Mac OS X Driver Match Confirmed (`AppleLSIFusionMPT 2.5.0` → `pci1000,646`):**  
   Direct inspection of `AppleLSIFusionMPT.kext/Contents/Info.plist` confirms `AppleLSIFusionFC` **natively matches `pci1000,646`** (`LSIFC949E` `4.25 Gbps` Fibre Channel controller) alongside `pci1000,626` and `pci1000,622` — enabling immediate cable-free PCIe x8 / Option ROM / MPT register experiments in `PowerMac11,2` **Slot 3 (`x8`)**.
3. **Accurate ZBT SRAM Math (`2 × 512 KB`, NOT `36 MB`!):**  
   Both `U10` (front, `740`) and `U82` (back, `840`) are **`Samsung K7A403609B-PC25`** `4 Mbit` (`128K × 36-bit`) ZBT synchronous SRAM chips — **`512 KB` data (`576 KB` w/ 4 parity bits) per chip**, or **`1,024 KB` (`1 MB`) data (`1,152 KB` w/ parity) total** for the card's MPT packet/descriptor buffer, paired with a **`2 MB` (`16 Mbit`) Spansion `S29AL016D90TF102` NOR Flash** (`U11`) for Option ROM / firmware.

---

## 1. DDR2-533 RAM Inventory & `6.0 GB` (`6,144 MB`) `PowerMac11,2` Matrix

### Newly Archived `512 MB` Modules (`IMG_0397`)
| Qty | Brand / Label | Organization / Speed | Date / Lot Marking | `PowerMac11,2` Compatibility |
| :---: | :--- | :--- | :--- | :--- |
| **4** | **Crucial** `BL1113J.S4` / `CT6464AA53E.M8FD` (`63836`) | `512 MB 1Rx8 PC2-4200U DDR2-533 CL4` | `LI 200607` / `1H66483` | **100% native (`0` SPD edits)** |
| **2** | **Micron** `MT8HTF6464AY-53EB3` (`D9DCN` ICs) | `512 MB 1Rx8 PC2-4200U-444-12-D0 DDR2-533 CL4` | `200545` / `CBNC1XE002` (Singapore) | **100% native (`0` SPD edits)** |

### Recommended Full 8-Slot **`6.0 GB` (`6,144 MB`)** Top+Bottom Paired Configuration
Matching `U4` (`CPC945`) symmetric Top/Bottom pairing verified in [65_Live_4_5GB_DDR2_Upgrade_Verified_on_G5_Quad.md](65_Live_4_5GB_DDR2_Upgrade_Verified_on_G5_Quad.md):

| `U4` Pair | Physical Slots (I2C) | `U4` Reg | Recommended Modules | Pair Total |
| :---: | :--- | :---: | :--- | :---: |
| **Pair 0** | `J6700` (`0xA0`) A1 + `J6800` (`0xA2`) B1 | `0xF8002200` | `2 × 1 GB EDGE O42634-48` (`2Rx8 DDR2-533 CL4`) | `2,048 MB` |
| **Pair 1** | `J6900` (`0xA4`) A2 + `J7000` (`0xA6`) B2 | `0xF8002210` | `2 × 1 GB EDGE O42634-48` (`2Rx8 DDR2-533 CL4`) | `2,048 MB` |
| **Pair 2** | `J7100` (`0xA8`) A3 + `J7200` (`0xAA`) B3 | `0xF8002220` | `2 × 512 MB Crucial CT6464AA53E.M8FD` (`1Rx8`) | `1,024 MB` |
| **Pair 3** | `J7300` (`0xAC`) A4 + `J7400` (`0xAE`) B4 | `0xF8002230` | `2 × 512 MB Crucial CT6464AA53E.M8FD` (`1Rx8`) | `1,024 MB` |
| **Total** | **All 8 Slots Populated** (`pop-mask = 0xFF`) | — | **12 ranks total (`DDR2-533 CL4`)** | **`6,144 MB` (`6.0 GiB`)** |

*(The `2 × 512 MB Micron MT8HTF6464AY-53EB3` serve as matched hot spares or a clean `1.0 GB` diagnostic Pair 0.)*

---

## 2. IC-by-IC `LSI7104EP-LC` (`4.25 Gbps` FC PCIe x8) Hardware Anatomy

- **Board Markings:** `LSI7104EP-LC` / `L3-00113-03J` (top sticker), `MIC LSI-7204EP(A)` (shared dual-port PCB), `L1-01120-03 A` (back silkscreen), `ASSEMBLED IN THAILAND`, `GSEP M02 94V-0 48 08` (date code week 48, 2008).
- **WWN / Serial:** **`00-06-2B-18-05-E0`** (LSI IEEE OUI `00:06:2B`), **`SN: P093750809`**.

| RefDes | Part / Marking | Function & Exact Capacity / Spec |
| :---: | :--- | :--- |
| **Main ASIC** | Heatsinked **`LSIFC949E`** | Fusion-MPT `4.25 Gbps` Fibre Channel PCIe x8 controller (`1000:0646`). |
| **`U10` (Top)** | `SAMSUNG 740` **`K7A403609B-PC25`** | `4 Mbit` (`128K × 36-bit`) ZBT Sync SRAM = **`512 KB` data (`576 KB` w/ parity)**. |
| **`U82` (Back)** | `SAMSUNG 840` **`K7A403609B-PC25`** | `4 Mbit` (`128K × 36-bit`) ZBT Sync SRAM = **`512 KB` data (`576 KB` w/ parity)**. Combined: **`1 MB` data (`1,152 KB` w/ parity)**. |
| **`U11` (Top)** | `SPANSION` **`S29AL016D90TF102`** | `16 Mbit` (**`2 MB`**) parallel NOR Flash (Option ROM / firmware / possible FCode). |
| **`U8` (Top)** | **`PLE SM77 106.25M 8LKFR`** | `106.25 MHz` Fibre Channel reference clock (`4.25 Gbps / 40b`). |
| **`UB1` (Back)** | `106.25M` oscillator | Secondary / companion `106.25 MHz` clock source. |
| **`SFP0` / `SFP1`** | Optical cage (`SFP0` pop, `SFP1` unpop) | Single-port `4GFC` LC optical cage; shares dual-port `LSI-7204EP(A)` PCB. |
| **`U1` / `U4`** | Dual `L324N` | Quad operational amplifiers (power/sense conditioning). |
| **`U6` / `LT6`** | PWM controller + `NCP0703` `3R3` inductors | Multi-rail DC/DC core/IO buck regulator (`CT1/CT2/CT4/CT5` `227 4K` tant caps). |
| **`U12`** | 8-pin SOIC (`2NC6WP` / ST) | Serial EEPROM / I2C support near `SFP0`. |
| **`J2`** | 10-pad gold edge header | Factory/debug header along upper PCB edge. |
| **`TP1`–`TP7`** | Testpoints (`12V/3.3V/1.2V` + `GND`) | `TP1=12V`, `TP2=GND`, `TP3=3.3V`, `TP4=GND`, `TP6=1.2V`, `TP7=GND` (`CR1`/`CR4` LEDs). |
| **Edge** | PCIe **`x8` (`A1..A49` / `B1..B49`)** | Fits `PowerMac11,2` **Slot 3 (`x8`)** directly. |

---

## 3. `AppleLSIFusionMPT.kext` (`2.5.0`) Native Match Verification

From `captures/ml_ppc_10_8_5_dissection/extracted_bins/System/Library/Extensions/AppleLSIFusionMPT.kext/Contents/Info.plist`:
- **`AppleLSIFusionFC`** `IONameMatch`: `IntraServer,fc`, `pci1000,626`, `pci1000,622`, **`pci1000,646`** (`LSIFC949E` **exact match!**)
- **`AppleLSIFusionSAS`** `IONameMatch`: `LSILogic,sas`, `pci1000,50`, `pci1000,56`, `pci1000,58`
- **`AppleLSIFusionSCSI`** `IONameMatch`: `LSILogic,scsi`, `pci1000,30`
- **Dependencies:** `com.apple.iokit.IOPCIFamily (1.0.0)`, `com.apple.iokit.IOSCSIParallelFamily (1.3.7)`, KPIs (`bsd`/`iokit`/`libkern`/`mach` `8.0.0`). `OSBundleRequired = Local-Root`.

---

## 4. Four Cable-Free Experiments in `PowerMac11,2` Slot 3 (`x8`)

1. **PCIe Config / BAR / LTSSM Probe (Open Firmware):** Enumerate Slot 3 via `config-l@`, confirm `vendor=0x1000`, `device=0x0646`, negotiated link width/speed (`x8` / `2.5 GT/s` Gen1), and assigned BAR0–BAR5 apertures.
2. **Non-Destructive `S29AL016D` (`2 MB`) Option ROM Dump:** Temporarily enable PCI Expansion ROM BAR `0x30`, read `PCIR` headers across the `2 MB` Flash (checking for `code_type=0` x86 BIOS vs `code_type=1` Open Firmware FCode!), restore BAR `0x30` & command reg cleanly.
3. **`AppleLSIFusionMPT` Driver Attach Probe (OS X `10.5.8`):** Boot without any FC cable and inspect `ioreg -l` / `kextstat` to verify `AppleLSIFusionFC` binds to `pci1000,646` and publishes its WWN (`00-06-2B-18-05-E0`) cleanly without hang or panic.
4. **Read-Only MPT Doorbell / ZBT SRAM Inspection:** Using `do-map mode=0x28` + `cpeek` in Open Firmware, read the Fusion-MPT `SystemInterface` BAR registers (`Doorbell` `+0x00`, `WriteSequence` `+0x04`, `HostDiagnostic` `+0x08`) to confirm ASIC reset/ready state and `2 × K7A403609B` (`1 MB`) operational status.

---









