# 09 — Track 1: `Starminer` MXM 3.0 Carrier, Apple `iMac9,1` `P815` (`GeForce GT 120` / `G96`), `HT2100` Link Diagnostics, VBIOS Anatomy, and Cold-Boot `BootX` Findings

**Target System:** Power Mac G5 Quad (`PowerMac11,2` / `Q63`, `4× PPC970MP @ 2.5 GHz`, BootROM `5.2.7f1`)  
**Primary GPU (`SLOT-1`):** NVIDIA GeForce 6600 (`NV43`, `10de:0141`, `/pci@0,f0000000/NVDA,Parent@0`, `BAR0=0xA1000000`, `BAR1=0x90000000`, active OF console `NVDA,Display-B` @ `0x90020000`, `1280×800×8bpp`, `linebytes=0x600`)  
**Secondary GPU Under Test (`SLOT-2`):** `Starminer GPU HOST VER V2.1` + Apple `iMac9,1` `P815` (`631-0924` GeForce GT 120 / `G96` Tesla) behind Broadcom `HT2100` (`1166:0132`, BDF `0x2800`, Secondary Bus `0x08`, `/ht@0,f2000000/pci@5`)  
**Tooling:** `ofc_g96_gpu_bringup.py`  
**Companion Dossier:** [10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md](10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md)

---

## 1. Hardware Anatomy (`IMG_0385`–`IMG_0391`)

### 1.1 Carrier PCB — `Starminer GPU HOST VER V2.1`
| Subsystem | Hardware / Pin Mapping | Engineering Notes |
| --- | --- | --- |
| **Form Factor** | Bracketless `PCIe x1` edge card → MXM 3.0 | Drops into `SLOT-2` (`/ht@0,f2000000/pci@5`, physical `x4` slot); requires straight vertical seating with AC unplugged |
| **MXM Socket** | Foxconn `117VA` MXM 3.0 | Standard Type A pinout + wide `E1..E4` `PWR_SRC` / `GND` power blades |
| **Power Delivery** | `12V` + `3.3V` from PCIe slot (no aux cable) | Onboard `APW7080` + `SS34` Schottky + `4R7` inductor buck generates `5V`; status LEDs indicate `3.3V`, `5V`, and `12V` rails |
| **Lane 0 & Clocks** | `PET0` (`B14/B15`), `PER0` (`A16/A17`), `REFCLK` (`A13/A14`), `PERST#` (`A11`) | Verified 1:1 via mirror-aligned `IMG_0387.jpg` (front) and `IMG_0388.jpg` (back): lands on standard MXM 3.0 **`Pins 147..156`** |

### 1.2 GPU Module — Apple Early 2009 24" `iMac9,1` `P815` (`GeForce GT 120` / `G96`)
| Property | Value |
| --- | --- |
| **Identity** | `NVIDIA CORP MODEL: P815`, APN `631-0924`, Serial `J590600NE62QA` |
| **Silicon** | `G96` (`NV96` Tesla architecture, `NVDANV50Hal` match `0x064010de&0xffe0ffff`) |
| **VRAM** | `4× Hynix H5RS5223CFR` (`256 MB` 128-bit GDDR3) |
| **VRMs / TDP** | Dual Intersil `ISL6269ACRZ` VRMs (`~38–45 W` TDP) |
| **Thermal** | Horizontal 14-fin heatsink aligned front-to-back with Quad `EXPANSION SLOTS INTAKE` (`fan@8`) |
| **Option ROM (`U11`)** | 8-pin SOIC SPI Flash containing Apple Intel `x86` (`Code Type 0x00`) + `EFI64` (`Code Type 0x03`) VBIOS (no Open Firmware FCode image!) |
| **Big-Endian Support** | Hardware endian switch via **`NV_PMC_BOOT_1` (`BAR0 + 0x000004 = 0x01000001`)** — byte-order palindrome (`01 00 00 01`) works identically before and after switching |

### 1.3 `PowerMac11,2` Host PCIe Fabric & Clock Audit
| Slot / Device | DT Path | Bridge BDF | Sec Bus | Notes |
| --- | --- | --- | --- | --- |
| **`SLOT-1`** (`x16`, U4 Rev `0x42`) | `/pci@0,f0000000` | direct root | `0x0A` | `GeForce 6600` (`NV43`, `10de:0141`); `uni-n-revision = 0x42 >= 0x34` natively skips `"Applying ATI hack"` (`0xFF982674`) |
| **`SLOT-3`** (`x8`, `HT2100`) | `/ht@0,f2000000/pci@3` | `0x1800` | `0x06` | Empty |
| **`BRIDGE-E4`** (`HT2100`) | `/ht@0,f2000000/pci@4` | `0x2000` | `0x07` | Empty |
| **`SLOT-2`** (`x4`, `HT2100`) | `/ht@0,f2000000/pci@5` | `0x2800` | `0x08` | **`Starminer + P815 G96` installed here** |
| **`SLOT-4`** (`x4`, `HT2100`) | `/ht@0,f2000000/pci@6` | `0x3000` | `0x09` | Empty |

- **32-bit Dynamic Allocation Space:** `0xB0000000..0xEFFFFFFF` (`256 MB` `alloc-base` windows) + `16 MB` at `0xFA000000`.
- **Planned Secondary GPU Window:** `BAR0 = 0xB0000000` (`16 MB` MMIO), `BAR1 = 0xC0000000` (`256 MB` VRAM, 64-bit upper dword `BAR1+4` and bridge `0x28`/`0x2C` explicitly zeroed).
- **Live `Pulsar2` (`system-clock@d4`) Reference Clock Proof:** Live read of regs `0x28..0x3F` confirmed **`0x36 = 0xFF`** and **`0x37 = 0x0F`** — **all 4 PCIe `100 MHz` `REFCLK` outputs are 100% enabled**.

---

## 2. Live Broadcom `HT2100` (`0x1166:0x0132`) Vendor Register Findings

| Register | Empty Slots (`0x1800`, `0x2000`, `0x3000`) | `SLOT-2` (`0x2800`, `Starminer + P815`) | Interpretation |
| --- | --- | --- | --- |
| **`0x48` (`RxDetect`)** | `0x20000000` | **`0x20040000`** | Bit `18` (`0x00040000`) = **`50 Ω` RX termination detected on Lane 0** |
| **`0x74` (`LTSSM`)** | `0x00003484` | **`0x00103484`** | **Bit `20` (`0x00100000`) = `Polling.Compliance`** (note low 5 bits equal `0x04` on *both* empty and populated ports!) |
| **`0xBC` (`LCap`)** | Link Cap register | Link Cap register | Max speed (`[3:0]`), max width (`[9:4]`) |
| **`0xC0` (`LCtl`/`LSts`)** | Idle | `0x00410018 → 0x00410028` during recovery test | `LCtl` low 16 bits, `LSts` high 16 bits (`DLActive` bit 13, `Training` bit 11) |
| **Sec Bus `0x08` `0x00`** | `0xFFFFFFFF` | **`0xFFFFFFFF`** | No PCIe Configuration TLP response |

> **Important Decoder Lesson:** Because `reg74 & 0x1F == 0x04` on *both* empty `SLOT-3` (`0x00003484`) and populated `SLOT-2` (`0x00103484`), `decode_ht2100_regs()` in `ofc_g96_gpu_bringup.py` keys `Polling.Compliance` specifically off **bit 20 (`0x00100000`)** combined with `sec_vid_did == 0xFFFFFFFF` (and reports empty ports with `rx_detect == False` and `compliance_bit20 == False` as `Detect.Quiet`).

### 2.1 Software Link-Recovery Stages Implemented & Tested
| Stage | Register Operations | Result on Live `SLOT-2` |
| --- | --- | --- |
| **(a)** | `0xC0` `LCtl |= 0xE0` (`CommonClk 0x40 \| ExtSynch 0x80 \| Retrain 0x20`), wait `150 ms` | Stayed `0x20040000` / `0x00103484`, `VID=0xFFFFFFFF` |
| **(b)** | `Link Disable` (`0x10`) `100 ms` → write `0x00C8` (`ExtSynch+CommonClk+ASPM0+RCB128`) → `0x00E8` (`Retrain`), wait `150 ms` | Re-entered `Polling.Compliance` (`0x00103484`), `VID=0xFFFFFFFF` |
| **(c)** | Toggle `HT2100` `0x74` bit 20 (`^ 0x00100000`) + `Secondary Bus Reset` (`0x3E |= 0x40` for `20 ms`, clear, wait `200 ms`, retrain) | `0x2848` remained `0x20040000`, `0x2874` stayed `0x00103484`, `VID=0xFFFFFFFF` |

### 2.2 Physical Root-Cause Matrix (`RxDetect = 1` + Silent `PEX_TX0`)
With `Pulsar2` `100 MHz` `REFCLK` verified ON and all software reset/retrain sequences exhausted, `HT2100` definitely sees `50 Ω` differential receiver termination from `G96` (`PET0` = `B14/B15`), yet receives **zero `TS1` training ordered sets** back on `PER0` (`A16/A17`):

| Candidate Cause | Electrical Mechanism | Fast Physical Check |
| --- | --- | --- |
| **1. `NVVDD` Core VRM Off (`PWR_EN` / `Q501..Q505`)** | `G96`'s passive/standby `50 Ω` RX termination biases on `3.3V`/aux, while `ISL6269ACRZ` never asserts `NVVDD` so the LTSSM transmitter stays dead | Check `3.3V` / `5V` / `12V` carrier LEDs and feel whether the `P815` heatsink warms slightly |
| **2. Bracketless `x1` Rear-Edge Tilt** | Slight mechanical tilt in the open-back `x4` slot lifts `A16/A17` (`PER0` GPU→Host) while `B14/B15` (`PET0` Host→GPU) still contacts | Gently level/reseat `Starminer` vertically (AC unplugged!) and inspect gold finger wear marks |
| **3. `HT2100` Lane Reversal / Polarity** | Less likely (mirror alignment of `IMG_0387`/`0388` matched standard MXM 3.0 `Pins 147..156`), but PCIe receivers detect polarity only if TS1 arrives | Re-test after verifying `NVVDD` warmth and level seating; confirm `0x2848` / `0x2874` / `0x28C0` |

---

## 3. Critical SMU & Fan-Control Rule (Prior `0x300` DSI Root Cause)

Decompiling `PowerMac11,2` `5.2.7f1` (`03_quad_smu_pumps_and_4way_smp.fth` @ `0xFF998010` / `0xFF998080`) proved two non-negotiable rules:
1. **Case-sensitive lowercase method names:** `/smu@0`'s `$call-method` dictionary uses strictly lowercase:
   - `setfanspeedbyid` `( rpm fan_id -- ok_flag )`
   - `getfanspeedbyid` `( fan_id -- rpm ok_flag )`
   - Verified ranges: `fan@8` (`EXPANSION SLOTS INTAKE`, `1560..4500 RPM`), `fan@4`/`fan@5` (`CPU A/B EXHAUST`, `1000..3200 RPM`), `fan@6`/`fan@7` (`CPU A/B PUMP`, `1250..3600 RPM`). Note `fan@4`, `fan@5`, and `fan@6` ignore the side-door Air Deflector switch.
2. **NEVER call `close-dev` on `/smu@0` (`_smi`):** Closing `/smu@0` zeroes its shared `doorbell` handle (`^0xff997140`), triggering an immediate `0x300` DSI on the next SMU transaction. Always reuse persistent `_smi`.
3. **Policy update:** Fans stay completely untouched unless `--boost-fans` is explicitly passed on the CLI (live verification already proved `fan@8 = 2,991 RPM`, `fan@4/#5 = 2,299 / 2,297 RPM` with `0` throws).

---

## 4. VBIOS & NVIDIA `BIT` / `INIT_*` Findings Verified on Real Captures

| Capture File | Size | Format & Key Discoveries |
| --- | --- | --- |
| `quad_pcie_gpu_vbios.bin` | `131,072 B` | `0x55AA` **Open Firmware FCode** Option ROM (`Code Type = 0x01`, `F1 08` FCode header at `0x40`, `67,584 B`). **Quirk:** PCI Data Structure signature at `0x20` reads **`PCIS`** (`0x50 0x43 0x49 0x53`, single-bit flip of `PCIR` from `NV_PROM` read quirk); parser flags a warning cleanly without aborting. |
| `quad_geforce6600_nvda_bmp_6447b.bin` | `6,447 B` | Headerless `0x55AA` `NVDA,BMP` blob extracted from live IORegistry. Contains valid **`BIT\0`** header at `0x74` (`id=ffb8`, `hdr_start=0x72`, `ver=0x0100`, `16` tokens, 8-bit sum checksum = `0x00` **OK**), **`DCB v0x30`** at `0x180B` (`5` active entries, sig `0x4EDCBDCB`), and **5 init scripts / 212 opcodes** terminating cleanly on `INIT_DONE` (`0x71`). |

### 4.1 Opcode Encodings Verified Directly Against `NV43` `NVDA,BMP` Bytes
- **`0x32` (`INIT_IO_RESTRICT_PROG`):** `<HBBBBI` header (`11 B` + `cnt × 4` dwords) — verified in `scr3@0x1195`.
- **`0x4A` (`INIT_IO_RESTRICT_PLL`):** `<HBBBBBI` header (`12 B` + `cnt × 4` kHz freqs) — verified at `0x1274` (`300 MHz`) & `0x12A0` (`400 MHz`).
- **`0x51` (`INIT_CR_INDEX_ADR_LATCHED`):** `<BBBB` (`ctrl_idx, data_idx, start_val, cnt`, total `5 + cnt` bytes) — verified twice in `scr2@0x10B7` (`cnt=7` and `cnt=3`).
- **`0x58` (`INIT_ZM_REG_SEQUENCE`):** `reg:u32, cnt:u8, vals[cnt]:u32` — verified at `0x17D1`.
- **`0x65` (`INIT_RESET`), `0x6E` (`INIT_NV_REG`), `0x78` (`INIT_CR`), `0x7A` (`INIT_ZM_REG`), `0x71` (`INIT_DONE`).**
- **G96 Big-Endian Bring-Up Sequence (when link trains):** Map `BAR0` (`0xB0000000`), write `0x01000001` → `NV_PMC_BOOT_1` (`+0x000004`), read `NV_PMC_BOOT_0` (`+0x000000`) & straps (`+0x101000`), clear `NV_PBUS_PCI_NV_20` bit 0 (`+0x088050` and PCI `0x50`), rip `128 KB` `NV_PROM` (`+0x300000`).

---

## 5. Open Firmware Vocabulary & `BootX` `🚫` Root Cause

### 5.1 Vocabulary Findings (`forth_words_quad_all.txt`)
- **`getenv` does not exist** in `PowerMac11,2` `5.2.7f1` dictionary; read `/options` variables via `" /options" find-package if " boot-device" rot get-package-property 0= if type then then`.
- **`boot-device` literal backslashes:** Verified verbatim in `system_profiler_and_nvram.txt` as **`hd:,\\:tbxi`** (two literal backslashes!).
- **Stack-leak-proof `catch` idiom:** Always wrap `$call-method` calls inside 0-arg colon words (`_ofcsf`, `_ofcgf`, `_ofcri`) using interpret-mode `'` tick + `catch`, avoiding variable-depth leftovers on throw.

### 5.2 Why `boot hd:,\\:tbxi` From Inside `<CHRP-BOOT>` Showed Apple's `🚫`
- When `ofc_netboot.chrp` was netbooted via BOOTP/TFTP, `/chosen` `"bootpath"` remained bound to `/ht@0,f2000000/pci@2/bcom5714@4:bootp,...` (and chaining `boot hd:,\\:tbxi` inside an active `<CHRP-BOOT>` script left `BootX` unable to resolve its local root volume → prohibited circle `🚫`).
- After pressing the power button with `boot-device=hd:,\\:tbxi` already synced in Flash, Mac OS X 10.5.8 booted cleanly into `osx_ssh`.
- **Clean Architecture Going Forward:** Stage the `IOBootNDRV`-compliant Test Framebuffer Device Tree node during a **normal cold disk boot** via **`nvramrc` + `boot-command="ofc-boot mac-boot"`** (coexisting with the 42-byte `1.25 GHz` PowerTune slew fix inside the `2,053 B` free `common` NVRAM partition). See `ofc_g96_gpu_bringup.py` `--emit-nvramrc-testfb` and [10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md](10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md) for the exact byte-for-byte `IOBootNDRV` property contract.
