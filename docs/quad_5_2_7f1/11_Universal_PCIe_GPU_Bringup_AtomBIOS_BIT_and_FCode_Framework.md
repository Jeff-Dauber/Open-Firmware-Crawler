# 11 — Universal Arbitrary PCIe GPU Bring-Up, `AtomBIOS` / `BIT` Frameworks, Mac OS X `10.5.8` ATI+NVIDIA Kext Matrix, and High-Res `P815` / `Starminer` PCB Forensics

**Target System:** Power Mac G5 Quad (`PowerMac11,2` / `Q63`, `4× PPC970MP @ 2.5 GHz`, BootROM `5.2.7f1`)  
**Primary GPU (`SLOT-1`):** NVIDIA GeForce 6600 (`NV43`, `10de:0141`, `/pci@0,f0000000/NVDA,Parent@0`, `BAR0 = 0xA1000000`, `BAR1 = 0x90000000`, Apple Cinema HD `1280×800@59.91 Hz` EDID `APP:0x9232`, `S/N CY6170QXUG1`)  
**Universal Toolkit:** [ofc_universal_gpu_pkg.py](../../installer/ofc_universal_gpu_pkg.py) (integrates with `ofc_g96_gpu_bringup.py`)  
**Machine-Readable Summary:** `universal_gpu_kext_and_rom_summary.json`  
**Companion Dossiers:** [09_Track1_P815_G96_MXM_HT2100_and_VBIOS_Bringup.md](09_Track1_P815_G96_MXM_HT2100_and_VBIOS_Bringup.md) · [10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md](10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md)

---

## 1. High-Res PCB & Pinout Forensics — `P815` (`U11`) & `Starminer V2.1` (`SLOT-2` `Polling.Compliance` Root Cause)

100%-crop inspection of `Reference Material Archive\06_Apple_Boards_PCIe_and_Hardware_RE\MXM_P815_GT120_and_Starminer_Carrier_Photos\IMG_0387..0391` completely resolves both questions regarding the `P815` (`GeForce GT 120` / `G96`) Option ROM and the live `SLOT-2` link-training stall (`HT2100` `0x2848 = 0x20040000`, `0x2874 = 0x00103484`, secondary bus `0x08` `VID:DID = 0xFFFFFFFF`).

### 1.1 `U11` VBIOS Flash on `P815` (`IMG_0389` / `IMG_0391`) — NOT Pinned to MXM/PCIe
- **Part Identification:** Laser-marked **`MX25L2005`** (**Macronix `MX25L2005MC-12G`**, `2 Mbit` = **`256 KB`** `3.3V` SPI NOR Flash).
- **Physical Location:** Positioned `70 mm` away from the MXM 3.0 edge fingers at the **top-left mounting hole** of `P815` (paired with `Q505` gate on the back side).
- **Electrical Routing:** Its 4 SPI pins (`CS#`, `SO`, `SI`, `SCLK`) connect **exclusively to the `G96` GPU die's internal SPI master** (`BAR0 + 0x300000` `NV_PROM` / `BAR0 + 0x001300` `NV_PMGR_SPI`), **not** to any MXM or PCIe edge pin. Reading it without an active PCIe link requires direct SOIC-8 clip access (e.g., SEGGER J-Link `J-Flash SPI`).

### 1.2 Features That Appeared Edge-Routed
| Board & Location | Component | Actual Function / Routing |
| --- | --- | --- |
| `P815` back-left (`IMG_0390`) | **`U502`** | **Unpopulated** 16-QFN SMBus/thermal IC footprint fanning to MXM `Pins 10..36` |
| `Starminer V2.1` front-left (`IMG_0387`) | **`CN1`** | **Unpopulated** `DP_A` DisplayPort/HDMI footprint (`4` diff pairs + `AUX/HPD` across the top of the MXM socket) |
| `Starminer V2.1` PCIe `x1` tab | **`B5/B6` (`SMCLK/SMDAT`), `A5..A8` (`JTAG`)** | **Completely unrouted bare gold fingers** |

### 1.3 Complete Routed Pin Set on `Starminer GPU HOST VER V2.1`
Only the following signals are routed on `Starminer V2.1`:
- **Power & Presence:** `+12V`, `+3.3V`, `GND`, `PRSNT1# ↔ PRSNT2#` (`A1 ↔ B17`), `WAKE#` (`B11`), plus `R4` pulling MXM `Pin 8` (`PWR_EN`) high.
- **PCIe Lane 0 & Clocks:**
  - `PERST#`: PCIe `A11` → MXM `Pin 156`
  - `REFCLK+/-`: PCIe `A13/A14` → MXM `Pins 155/153`
  - `PET0` (Host → GPU): PCIe `B14/B15` → MXM `Pins 149/147`
  - `PER0` (GPU → Host): PCIe `A16/A17` → MXM `Pins 150/148`

### 1.4 Exact Electromechanical Root Cause of `SLOT-2` `Polling.Compliance` (`0x2848 = 0x20040000`, `0x2874 = 0x00103484`)
This is a textbook **MXM 3.0 vs. PCIe CEM AC-coupling capacitor mismatch**:
1. **MXM 3.0 Spec:** MXM GPU modules (`P815`) omit series AC-coupling capacitors on `PEX_TX0` (`MXM Pins 148/150`), expecting the **host/carrier board** to place `0.1 µF` (`75..200 nF`) caps in series.
2. **PCIe CEM Spec:** Desktop motherboards (`PowerMac11,2` G5 Quad) place `0.1 µF` TX caps on `PET0` (`B14/B15`) — **which is why `HT2100` `RxDetect` succeeded (`0x2848 = 0x20040000`, bit 18 = `50 Ω` RX termination seen!)** — and expect the **add-in card** to place `0.1 µF` TX caps on `PER0` (`A16/A17`).
3. **`Starminer V2.1` Defect:** `Starminer V2.1` has **0 components on the back** and routes `MXM Pins 148/150` **DC-shorted** directly to PCIe `A16/A17` with **zero `0.1 µF` series AC-coupling capacitors**. That DC short defeats both `G96`'s RC `RxDetect` ramp and `HT2100`'s DC-coupled CML receiver, leaving `SLOT-2` permanently trapped in `Polling.Compliance` (`0x2874` bit 20 = `0x00100000`).

> [!IMPORTANT]
> **Two Immediate Paths Forward:**
> 1. **Any standard desktop PCIe GPU** has compliant onboard `0.1 µF` TX AC-coupling caps on `A16/A17` and will link-train to `L0` immediately inside `SLOT-1`, `SLOT-2`, `SLOT-3`, or `SLOT-4`.
> 2. **`Starminer V2.1` Hardware Fix:** Slice traces `A16` and `A17` on the back of the carrier and solder two **`0402` `100 nF` (`0.1 µF`)** series AC-coupling capacitors (or read `U11` `MX25L2005` directly offline via J-Link `J-Flash SPI`).

---

## 2. Complete Mac OS X `10.5.8` PowerPC Graphics Kext Matrix

### 2.1 Clean Extraction — `14 / 14` (`100%`) Graphics Kext Coverage
All three ATI archives under `captures\quad_osx_live\ati_kexts\` were unpacked cleanly into `extracted\` **regular files only** (zero broken symlinks; **`142` regular files extracted, `68` code-signature symlinks skipped**):
- `ofc_ati_core_kexts.tgz` (`91` regular files, `44` syms): `ATINDRV.kext` (`9` `ATY_*` PlugIns), `ATIRadeonX1000.kext`, `ATIRadeonX2000.kext`.
- `ofc_atirndrv.tgz` (`35` regular files, `16` syms): `ATIRNDRV.kext` (`3` `ATY_*` PlugIns), `ATIRadeon9700.kext`.
- `ofc_ati_legacy_r100_r200.tgz` (`16` regular files, `8` syms): **`ATIRadeon.kext`** (`R100`/`RV100`) and **`ATIRadeon8500.kext`** (`R200`/`RV250`/`RV280`).
- **Complete Parity (`0` gaps):** Every single one of the **`7` ATI + `7` NVIDIA/IONDRV = `14 / 14` (`100%`)** graphics kext bundles on the live G5 Quad OS X `10.5.8` disk is unpacked and audited in `universal_gpu_kext_and_rom_summary.json`.

### 2.2 All `14` Mac OS X `10.5.8` Graphics Kexts (`ppc` vs `i386` & Wildcard Audit)
| Kext Bundle | Version | Arch Slice(s) | Def / Undef Syms | Vendor Wildcard? | Role / Exact Match Scope |
| --- | --- | --- | --- | --- | --- |
| **`IONDRVSupport.kext`** | `1.7.3` | `ppc`, `i386` | `473/558` (`ppc`), `354/480` (`i386`) | No | `IONDRVFramebuffer` + **`IOBootNDRV`** (driverless linear FB!) |
| **`ATIRadeon9700.kext`** | `5.4.8` | **`ppc`, `i386`** | `854/466` (`ppc`), `867/437` (`i386`) | **No** | **Native PPC 3D** — `21` explicit `R300..R480` IDs (incl. `0x4A4D` FireGL X3) |
| **`ATIRadeonX1000.kext`** | `5.4.8` | **`ppc`, `i386`** | `880/473` (`ppc`), `904/444` (`i386`) | **No** | **Native PPC 3D for `R5xx` `AtomBIOS` GPUs!** (`11` explicit IDs) |
| **`ATIRadeonX2000.kext`** | `5.4.8` | `i386` only | `2334/446` (`i386`) | **No** | `34` explicit `R6xx`/`RV6xx`/`RV7xx` IDs (NO `ppc` slice) |
| **`ATIRNDRV.kext`** | `4.1.9` | wrapper (`3` PlugIns) | — | **No** | Hosts `ATY_Prionace`/`PrionaceB` (**`ppc+i386`**!) & `ATY_Megalodon` (`i386`) |
| **`ATINDRV.kext`** | `5.4.8` | wrapper (`9` PlugIns) | — | **No** | Hosts `i386`-only `ATY_*` `R5xx`/`R6xx`/`RV7xx` AtomBIOS framebuffers |
| **`ATIRadeon.kext`** | `5.4.8` | **`ppc` only** | `763/463` (`ppc`) | **No** | **Native PPC 3D** — `7` explicit `R100`/`RV100` IDs (`0x5144`, `0x5159`, `0x4C59`, `0x4C5A`, `0x4C57`, `0x5157`, `0x515A`) |
| **`ATIRadeon8500.kext`** | `5.4.8` | **`ppc` only** | `765/462` (`ppc`) | **No** | **Native PPC 3D** — `10` explicit `R200`/`RV250`/`RV280` IDs (`0x514C`, `0x516C`, `0x4C66`, `0x4966`, `0x5960..0x5963`, `0x5C63`, `0x4967`) |
| **`GeForcePPC.kext`** | `5.4.8` | `ppc` only | `1893/518` (`ppc`) | **YES (`0x10DE`)** | **HAZARD:** `IOPCIMatch = "0x000010de&0x0000ffff"` matches ALL NVIDIA IDs! |
| **`NVDAResmanPPC.kext`** | `5.4.8` | `ppc` only | `349/625` (`ppc`) | No | NVIDIA RM core (`NV11..G7x`) |
| **`NVDAResman.kext`** | `5.4.8` | `i386` only | `435/611` (`i386`) | No | NVIDIA RM core (`i386`) |
| **`NVDANV40HalPPC.kext`** | `5.4.8` | `ppc` only | `57/578` (`ppc`) | No | **Native PPC 3D** — `NV4x`/`G7x` (incl. `0x0141` GeForce 6600) |
| **`NVDANV40Hal.kext`** | `5.4.8` | `i386` only | `58/542` (`i386`) | No | `i386` parity with `NVDANV40HalPPC` |
| **`NVDANV50Hal.kext`** | `5.4.8` | `i386` only | `52/558` (`i386`) | No | `NV50`/`G8x`/`G9x` Tesla (incl. `0x064010de&0xffe0ffff` GT 120; NO `ppc` slice) |

### 2.3 Key ATI Discoveries & Apple's `AtomBIOS` Rosetta Stone (`ATINDRV` / `ATIRNDRV` PlugIns)
| PlugIn | Parent | Version | Arch | Def / Undef | Atom Rosetta Syms | Notable Symbols / Era |
| --- | --- | --- | --- | --- | --- | --- |
| **`ATY_Prionace.kext`** | `ATIRNDRV` | `4.1.9` | **`ppc`, `i386`** | `679/536` (`ppc`) | `0` | **Native PPC `IONDRV` for `R5xx` (`X1900`/`X1600`)!** |
| **`ATY_PrionaceB.kext`** | `ATIRNDRV` | `4.1.9` | **`ppc`, `i386`** | `665/538` (`ppc`) | `0` | **Native PPC `IONDRV` variant (`R5xx`!)** |
| **`ATY_Megalodon.kext`** | `ATIRNDRV` | `1.5.66` | `i386` | `2288/578` | **`69`** | `R6xx`/`RV7xx` (`_CallTable`, `_MCIL_ExecBiosTable`, `_PP_AtomCtrl_*`) |
| `ATY_Alopias` / `Caretta` / `Sphyrna` / `Wormy` | `ATINDRV` | `5.4.8` | `i386` | `693..739 / 571` | `0` | `R5xx` (`X1000`) — direct register HAL, no AtomVM parser |
| **`ATY_Hypoprion` / `Iago` / `Lamna`** | `ATINDRV` | `5.4.8` | `i386` | `920..936 / 578..586` | **`43`** | `R6xx` — `_ParseTable`, `_CallTable`, `_atom_ASIC_Init`, **`_ProcessShl`/`_ProcessShr`/`_ProcessXor`/`_ProcessDS`/`_ProcessDebug`!** |
| **`ATY_Motmot` / `Quail`** | `ATINDRV` | `5.4.8` | `i386` | `2985..2986 / 584` | **`79`** | `RV7xx` (HD 4000) — full `_Get1stATOMObject`, `_GetATOMObj`, `_CoreGetObject_InfoTable`, `_DPLinkClockTable`, `_DPVSwingPreemphasisTable`, `_PP_AtomCtrl_*` |

- **Major Architectural Win (`ATIRadeonX1000.kext`):** Because Apple shipped `ppc` slices in **both** `ATIRadeonX1000.kext` (`11` IDs: `0x7109`, `0x7142`, `0x7146`, `0x7187`, `0x71C0`, `0x71C5`, `0x71DE`, `0x7210`, `0x7240`, `0x7249`, `0x7291`) **and** `ATIRNDRV.kext` (`ATY_Prionace` / `ATY_PrionaceB`), an inexpensive PC `Radeon X1300/X1600/X1800/X1900/X1950` (`R5xx` `AtomBIOS`!) gets **Tier-A native PowerPC Quartz Extreme 3D acceleration** — no Mac FCode flash required once initialized by `AtomVM` + DT properties!
- **Exact Wildcard Proof (`0` ATI Wildcards):** Every `ATIRadeon*.kext` lists explicit `0xXXXX1002` PCI IDs (`has_vendor_wildcard = false`). Therefore:
  - **ATI/AMD (`0x1002`):** **NEVER** mask `vendor-id` — leave `0x1002` intact for both Tier-A and Tier-B.
  - **NVIDIA (`0x10DE`):** Mask `vendor-id` `0x10DE → 0x10DF` **only** when routing an unsupported post-G7x card (`G80`/`G96`/Tesla/Fermi/Kepler+) to Tier-B `IOBootNDRV`, blocking `GeForcePPC.kext`'s wildcard (`0x000010de&0x0000ffff`).

---

## 3. Universal PCIe Bridge Programmer & Live Option-ROM Extraction (`3` Hardware Paths)

Implemented in [ofc_universal_gpu_pkg.py](../../installer/ofc_universal_gpu_pkg.py) Components A & B (all Forth lines `<= 200` chars, **100%** verified against `2,646` visible `flags & 0x0400` words in `forth_words_quad_all.txt`):

### 3.1 `U4` / `HT2100` Bridge Programming & 64-Bit BAR Sanitization
- Scans `SLOT-1` (`/pci@0,f0000000`, `U4` Rev `0x42`, Bus `0x0A`) and `HT2100` slots `SLOT-3` (`0x1800` → `0x06`), `SLOT-2` (`0x2800` → `0x08`), `SLOT-4` (`0x3000` → `0x09`).
- Programs upstream bridge `Memory Base/Limit` (`0x20`), `Prefetchable Base/Limit` (`0x24`), **explicitly zeroes `Prefetchable Base/Limit Upper 32 Bits` (`0x28`/`0x2C`)**, sets `0x04 = 0x0007`.
- Sizes `BAR0..BAR5` (writing `0xFFFFFFFF`, restoring original value, skipping I/O BARs), allocates `U4`-safe 32-bit windows (`BAR0`/MMIO @ `0xB0000000`, 64-bit prefetchable VRAM @ `0xC0000000..0xEFFFFFFF` with **upper 64-bit BAR dwords explicitly zeroed**), sets `PCI 0x04 |= 0x06`.
- Includes optional `brpatch` helper (`0xFF979CC0 → 0xFF982674`) for legacy `U4 < 0x34` `"Applying ATI hack"` (note `PowerMac11,2`'s `uni-n-revision = 0x42 >= 0x34` already branches past it natively!).

### 3.2 Three Live Option-ROM Rip Paths
| Path | Vendor Scope | Exact Hardware Sequence |
| --- | --- | --- |
| **1. PCIe Expansion ROM BAR (`PCI 0x30`)** | Universal (AMD/NVIDIA/Intel/Other) | Write `0xB1000001` → `PCI 0x30`, set `PCI 0x04 |= 0x02`, map `0xB1000000` (`do-map`), walk chained `0x55AA` `PCIR`/`PCIS` images (`0x00` x86, `0x01` FCode, `0x03` EFI), verify 8-bit checksums, unmap, **write `0x00000000` → `PCI 0x30` afterward**. |
| **2. Direct `NV_PROM` (`BAR0 + 0x300000`)** | NVIDIA (`NV4x..Kepler+`) | Clear bit 0 of `PCI 0x50` & `BAR0 + 0x88050`, write palindrome **`0x01000001` → `NV_PMC_BOOT_1` (`BAR0 + 0x04`)** to switch to hardware Big-Endian mode on `NV50+`, read `NV_PMC_BOOT_0` (`+0x00`) & straps (`+0x101000`), stream up to **`256 KB`** (`MX25L2005` full chip!). |
| **3. ATI Shadow Unlock + `ROM_INDEX`/`ROM_DATA`** | AMD/ATI (`R5xx..GCN`) | Set `PCI 0x40 |= 0x01` & `PCI 0x54 |= 0x80` to unlock shadowed ROM decode; if `PCI 0x30` stays masked, fall back to Little-Endian indirect MMIO aperture `ROM_INDEX` (`BAR0 + 0x00A8`) / `ROM_DATA` (`BAR0 + 0x00AC`). |

---

## 4. Dual-Vendor Cold-POST & Physical Video Scanout Architecture (`AtomVM` + `BIT` + `EDID` + `fb8-install` + `IOBootNDRV`)

### 4.1 Verified `AtomBIOS` Anatomy & `AtomVM` Execution on Real `5870mac.rom` (`131,072 B`)
`parse_atombios_rom()` and `AtomVM` were verified against the real Apple Mac Pro `Radeon HD 5870` (`1002:6898`, Cypress XT) ROM:
- **Multi-Image PCI Option-ROM Chain:**
  - **Image 0 (`@ 0x0000`, `64,000 B`, `csum = 0x00` OK):** `Code Type = 0x00` x86 **`AtomBIOS`** (`ATOM` header @ `0x01B2`, `subsys = 1002:0b00`, boot msg `'CYPRESS XT GDDR5 32Mx32 MARVIN BIOS UCODEv:120'`).
  - **Image 1 (`@ 0xFA00`, `43,008 B`, `csum = 0x00` OK, last):** `Code Type = 0x03` **`EFI`** (`sig = 0x0EF1`, `subsys = 0x000B`, machine = **`EBC`** (`0x0EBC`), compressed `42,408 B → 111,104 B`).
- **Master Tables & Decoded Data Structures:**
  - `MasterCommandTable` @ `0xA764` (`80` slots, **`58` populated**).
  - `MasterDataTable` @ `0xA808` (`34` slots, `19` populated).
  - **`FirmwareInfo v2.1`** @ `0xAA4C` (`92 B`): `def_eclk = 850.00 MHz`, `def_mclk = 1200.00 MHz`, `max = 2500/2500 MHz`, `ref_clk = 27.00 MHz`, `ppll/mpll_ref = 100.00 MHz` (note raw `+0x2E = 0x047E = 1150` and `+0x32 = 1200` reflect `v2.1` boot/VDDC fields).
  - **`GPIO_I2C_Info`** @ `0xAADE` (`220 B`, **`27`-byte stride**): **`8` active DDC/I2C channels** (`i2c_id = 0x90..0x96`, `hw_capable = True` on `7` lines + `0x00`).
  - **`Object_Header v1.3`** @ `0xAE64` (`413 B`): **`6` connectors** (`0x3113 DISPLAYPORT`, `0x310C HDMI_TYPE_A`, `0x3102`/`0x3202 DUAL_LINK_DVI_I`, `0x3111`/`0x3211 CONNECTOR_ID_0x11`), **`7` encoders** (`0x2121`/`0x2221 INTERNAL_UNIPHY2`, `0x2120 INTERNAL_UNIPHY1`, `0x211E INTERNAL_UNIPHY`, `0x2116 INTERNAL_KLDSKP_DAC2`, `0x2115 INTERNAL_KLDSKP_DAC1`, `0x2114 INTERNAL_LVTM1`), and **`6` display paths**.
- **Exact Opcode Verification (`58 / 58` = `100%`!) Cross-Checked With `ATY_Hypoprion`:**
  - Verified exact `attr` bitfield: `src_type = attr & 7`, `src_align = (attr >> 3) & 7` (`0=4B, 1..3=2B, 4..7=1B`), `dst_align = (attr >> 6) & 3`.
  - Verified **1-byte shift immediate** for `SHL`/`SHR` (`0x13..0x1E`), `27`-byte `GPIO_I2C_Info` stride, and `0x6D..0x78` variable shifts (`SHL_VAR`/`SHR_VAR`) + `0x79 DEBUG` + `0x7A PROCESS_DS` matching `ATY_Hypoprion.kext`'s `_ProcessShl`/`_ProcessShr`/`_ProcessXor`/`_ProcessDS`/`_ProcessDebug` symbols!
  - Fixed `WS[0x42]` (`WS_DATAPTR` added to every `ID` indirect ROM read and cleared on `SET_DATA_BLOCK`) and `CALL_TABLE` (`0x52`) parameter frame slicing (`ps[caller_ps_dwords:]`).
  - **Result:** All **`58 / 58`** populated command tables disassemble cleanly to `EOT` (`0x5B`) with **`0` unknown opcodes**. Dry-run `AtomVM.execute_table(ASIC_Init, [85000, 120000])` executes **`23,364` steps** across **`26` nested command tables** (`2,150` register writes, `4,464` register reads, `2,285` delays) and exits cleanly at **`EOT`** (using automatic dry-run poll-loop bypass `sim_poll_limit = 32`, automatically disabled whenever live `mmio_read` callbacks are attached!).
  - **`AtomVM → Forth / OFC-Link` Transpiler:** Converts any recorded register/delay trace into `4c!-le` Open Firmware Forth (`<= 200` chars/line) or structured `OFC-Link` UDP write batches.

### 4.2 Additional Verified ROMs & Real EDID Captures
| Artifact | Verification Result |
| --- | --- |
| `FireGL_X3_mac.rom.zip` (`65,536 B`) | `1002:4a4d`, `Code Type 0x01` Open Firmware FCode (`f10851320001dfeb`), matches **Tier-A `ATIRadeon9700.kext`** (`truncated=True` flagged cleanly because `ilen=241` = `123,392 B`). |
| `quad_pcie_gpu_vbios.bin` (`131,072 B`) | FCode (`PCIS` single-bit flip quirk detected & warned cleanly by both `parse_option_rom_chain` and `ofc_g96_gpu_bringup`). |
| `quad_geforce6600_nvda_bmp_6447b.bin` (`6,447 B`) | Valid NVIDIA **`BIT v0x0100`** (`checksum_ok = True`), **`DCB v0x30`** (`5` entries), **`5` init scripts** delegated cleanly to `ofc_g96_gpu_bringup.parse_nvidia_vbios()`. |
| `ioreg_blob_AppleDisplay_IODisplayEDID.bin` (`256 B`) | `APP` **`'Cinema HD'`** (`0x9232`, `S/N CY6170QXUG1`, `2006 W17`, EDID `1.3`, `csum = 0`), DTD #1 **`1280×800@59.91 Hz` (`pclk = 71,000 kHz`, `H:1280+160 [fp=48, sync=32]`, `V:800+23 [fp=3, sync=6]`)**. |
| `ioreg_blob_NVDA_Display-B_1_EDID.bin` (`256 B`) | Identical `APP 'Cinema HD'` EDID (`checksum_ok = True`). |

### 4.3 Unified Video-Output Stack (`fb8-install` + `IOBootNDRV` / Tier-A)
1. **Open Firmware Console (`build_of_fb8_driver_lines`):** Wraps any linear scanout buffer (`BAR1 + offset`) via `do-map`, **`fb8-install`**, **`is-install`**, and **`is-remove`** (all verified `flags & 0x0400` visible in `5.2.7f1`!), optionally drawing SMPTE 8-bar test stripes + `OFCF` `B1` header stamp.
2. **Mac OS X `10.5.8` Device-Tree Emitter (`build_osx_dt_node_lines`):**
   - **Tier A (`ATIRadeon9700`, `ATIRadeonX1000`, `GeForcePPC NV4x/G7x`):** Preserves native `VID:DID` and hints `ATY,bin_image` / `NVDA,BMP` for full Quartz Extreme 3D.
   - **Tier B (arbitrary AMD/ATI or newer NVIDIA):** Emits the hardware-proven `IOBootNDRV` contract (`address`, `linebytes`, `width`, `height`, `depth` [`8` or `32`], `display-type = "LCD"` — never `"NONE"`, `AAPL,vram-memory`, `VRAM,memsize`, optional `AAPL,boot-display`), automatically appending `"vendor-id" = 0x10DF` **only** for unsupported `0x10DE` NVIDIA cards.

### 4.4 Offline Self-Test Verification Summary (`ofc_universal_gpu_pkg.py --selftest`)
- **`2,646`** visible (`flags & 0x0400`) `PowerMac11,2` `5.2.7f1` Forth words loaded.
- **`18` Forth groups / `2,526` lines:** **`0` unknown tokens, `0` lines `> 200` chars, `0` SMU/fan calls, `0` `getenv`, `0` `close-dev` on `_smi`.**
- **`58 / 58`** `5870mac.rom` command tables disassembled (`0` unknown opcodes); `ASIC_Init` simulated to clean `EOT`.
- **Hybrid 3-image Option ROM (`107,520 B`):** `AtomBIOS` (`64,000 B`) + `EFI EBC` (`43,008 B`) + compiled IEEE 1275 FCode (`512 B`, `Code Type 0x01`, `255 B` body, `16-bit` checksum **`0x3826`**), `3×` 8-bit PCI checksums = **`0x00`**, detokenized cleanly by `of_fcode_tool.FCodeDetokenizer`.
- **`14 / 14` (`100%`)** graphics kext bundles audited on disk (`7` ATI + `7` NVIDIA/IONDRV); **`ATI wildcard = False`, `NVIDIA wildcard = True`.**

---

## 5. Turnkey Playbook for Dropping the Next Desktop PCIe GPU Into `SLOT-2` / `SLOT-3` / `SLOT-4`

1. **Power down & seat cleanly:** Unplug AC; drop any standard desktop PCIe GPU (with onboard `0.1 µF` TX caps on `A16/A17`!) into `SLOT-3` (`x8`, best bandwidth), `SLOT-2` (`x4`), or `SLOT-4` (`x4`), leaving `GeForce 6600` in `SLOT-1` for safe parallel bring-up. Connect an external monitor (and optional aux PCIe power if >75 W).
2. **Verify link training (`L0`):** Run `python ofc_universal_gpu_pkg.py --live-probe-and-rip` (fans remain untouched unless `--boost-fans` is explicitly passed!). Confirm `HT2100` `0x48` shows `RxDetect`, `0x74` exits `Polling.Compliance`, and secondary bus `0x00` returns a real `VID:DID` (no longer `0xFFFFFFFF`).
3. **Classify OS X `10.5.8` Tier:**
   ```bash
   python live_session\ofc_universal_gpu_pkg.py --classify-pci <vid>:<did>
   ```
   - `R300..R480` → **Tier A** (`ATIRadeon9700.kext`), `R5xx` (`X1300..X1950`) → **Tier A** (`ATIRadeonX1000.kext` + `ATIRNDRV/ATY_Prionace`), `NV4x/G7x` → **Tier A** (`GeForcePPC + NVDANV40HalPPC`).
   - `HD 2000..RX 500/RDNA` → **Tier B** `IOBootNDRV` (`0x1002` unmasked!).
   - `G80..Kepler+` → **Tier B** `IOBootNDRV` (`0x10DE → 0x10DF` masked!).
4. **Rip & Analyze VBIOS Offline:** Extract over `PCI 0x30`, `NV_PROM` (`BAR0 + 0x300000`), or ATI `ROM_INDEX`/`ROM_DATA` (`0xA8`/`0xAC`); then inspect:
   ```bash
   python ofc_universal_gpu_pkg.py --inspect-rom <ripped.rom>
   python ofc_universal_gpu_pkg.py --simulate-atombios <ripped.rom>   # for AMD/ATI
   ```
5. **Cold-POST + Enable Physical Video Output:**
   - **AMD/ATI:** Run `AtomVM` (with live `OFCTransport` `mmio_read`/`mmio_write` callbacks or transpiled Forth) on `ASIC_Init` → read EDID over `GPIO_I2C_Info` → execute `SetPixelClock`, `SetCRTC_Timing`, `SelectCRTC_Source`, `EnableCRTCMemReq`, encoder/transmitter control, `BlankCRTC(0)`, `EnableCRTC(1)`.
   - **NVIDIA:** Flip `NV_PMC_BOOT_1 = 0x01000001`, run `BIT` init scripts via `ofc_g96_gpu_bringup.py`, program `PDISPLAY`/CRTC/SOR for EDID preferred timing.
6. **Bind Open Firmware Console & Mac OS X Desktop:** Run `build_of_fb8_driver_lines()` for live `fb8-install` console + SMPTE bars, then stage `build_osx_dt_node_lines()` via cold-boot `nvramrc` (`boot-device = hd:,\\:tbxi`, `boot-command = ofc-boot mac-boot`; **never** chain `boot hd:,\\:tbxi` from inside BOOTP `<CHRP-BOOT>`!).

---

## 6. Project-Wide Nooks, Crannies & Silicon Breakthroughs Harvested Across All 24 Dossiers

All 7 high-impact hardware and BootROM mechanisms uncovered across the full repository sweep are now implemented in [ofc_universal_gpu_pkg.py](../../installer/ofc_universal_gpu_pkg.py) and verified offline in `--selftest`:

### 6.1 `U4` (`Kodiak` / `CPC945`) Outbound `256 MB` Sub-Decode Registers & Bridge `"ranges"`
Programming `HT2100` PCI-PCI bridge registers `0x20`/`0x24` alone is **not sufficient** — `U4` gates outbound CPU MMIO/VRAM transactions per `256 MB` slice (`0x80000000..0xEFFFFFFF`) in silicon:

| Fabric | BootROM Source & Address | Hardware Register / Property | Exact Formula (Verified in `quad_of_ram.bin`) |
| --- | --- | --- | --- |
| **`/ht@0,f2000000`** (`SLOT-2`, `SLOT-3`, `SLOT-4`) | `01_quad_bcom5714_and_ht_pcix.fth:4482` (`map-range` @ `0xFF9835E8`) | Host Bridge `BDF 0x0000` (`106b:0074`) **Config `0x80`** | `addr < 0xF0000000`: **`0x80000000 >> ((addr >> 28) + 0x10)`** → `0xB0000000 = 0x10`, `0xC0000000 = 0x08`, `0xD0000000 = 0x04`, `0xE0000000 = 0x02`. `addr >= 0xF0000000`: **`0x80000000 >> ((addr >> 24) & 0xF)`** → `0xFA000000 = 0x00200000` (`^0xff84d5f0=0x18`, `^0xff84d6f0=0x0F`, `^0xff84d710=0x10`, `^0xff853c58=0x80000000`, `^0xff884818=0x1C`). |
| **`/ht@0/pci@3,5,6`** (Mac OS X `IOPCIFamily`) | `quad_devicetree_tree.txt:836` (`/ht@0/pci@2`) | Bridge DT **`"ranges"`** (`8` cells / `32 B`) | `<0x82000000 0x00000000 base  0x82000000 0x00000000 base  0x00000000 size>` — required for `IOPCIFamily` to accept `assigned-addresses`. |
| **`/pci@0,f0000000`** (`SLOT-1`, direct `U4` PCIe `x16`) | `02_quad_nvda_geforce6600_and_pcie.fth:7509` (`map-range` @ `0xFF981D68`) | **`0xF80903F0`** (`4c@-le`/`4c!-le` LE32) | **`1 << ((addr >> 28) + 0x10)`** (note `alloc-base` @ `0xFF982100` skips `0xA0000000` and `0xC0000000` on `/pci@0`; `rl@-flip`/`rl!-flip` are `0x80b7` hidden words so Forth uses visible `4c@-le`/`4c!-le`). |
| **`U4` TLBIE Sync** | `finish-fix-tlbie-masks` (`0xFF9B8418`) | **`0xF8070200 xl!`** | Bit-reverse the 16-bit high half of `0xF80903F0`, invert, mask **`0xFFFF00FF`**, write `0xF8070200 xl!` so PCIe and HT never double-claim a slice (e.g., `0xB0000000` → `0xFFFF00EF`). |

*Note on `0xFA000000`:* The initial hand-estimate `0x00800000` corresponds to `0xF8000000` (`shift = 8`); reading the actual FirmWorks constant bodies directly from `quad_of_ram.bin` (`0xFF84D5F0 = 0x18`, `0xFF84D6F0 = 0x0F`, `0xFF84D710 = 0x10`, `0xFF853C58 = 0x80000000`) proves `0xFA000000` shifts by `0xA` (`10`) to yield **`0x00200000`**.

### 6.2 PCIe Capability Sanitizer (`MPS=128B`, `ExtTag=0`, `NoSnoop=0`, `MSI 0xF8005000`) & `adjust-rainier-pci-e-eye`
- **PCIe Capability (`Cap ID 0x10`, `Device Control` @ `cap + 0x08`):** `build_pcie_cap_sanitizer_lines()` walks `PCI 0x34` and applies **`(devctl & 0x861F) | (mrrs_code << 12)`** — extending Apple's `limit-device-payload` (`0xFF97A810`, mask `0x8F1F`) by additionally clearing **`Extended Tag Field Enable` (`bit 8 = 0x0100`)** and **`No Snoop` (`bit 11 = 0x0800`)**, clamping `MPS = 128 B` and `MRRS = 256/512 B` so Gen2/Gen3/Gen4 GPUs never overflow 2005 `U4`/`HT2100` 5-bit completion tables (`0x295F → 0x101F`).
- **MSI Capability (`Cap ID 0x05`):** Reports offset + target address **`0xF8005000`** (`(enable-msi-interrupt)` @ `0xFF97A700`).
- **Broadcom `HT2100` SERDES PHY Eye Tuning (`adjust-rainier-pci-e-eye` @ `0xFF984040`):** Implemented verbatim in `build_adjust_rainier_pcie_eye_lines()` targeting `BDF 0x0800` indirect registers `0x880`/`0x884` (`{0x1001F, 0x1F, 0x2001F} -> 0x800080E0`, `{0x10017, 0x17, 0x20017} -> 0x80004830`, `1 ms` per step, trailing `0x800 config-l@ drop`).

### 6.3 Apple's 4 Built-In `probe-all` Driver Hooks (`--emit-probe-hooks`)
| Hook | BootROM Address | Usage |
| --- | --- | --- |
| **`aapl,debug-<did4><vid4>,<class8>`** | `byte-load-file` @ `0xFF863DC0`, `id>config` @ `0xFF863D08` | Auto-loads per-PCI-ID FCode from TFTP/disk during `create-new-pci-device` (verified live in `of_logger_ring.bin` as `aapl,debug-3e501002,00030000`; e.g. `aapl,debug-68981002,00030000`). |
| **`: pci-probe-mask <hex> ;`** | `0xFF9C13D8` (visible `0x84b7`) | Overrides `$find` lookup in `nvramrc` before `probe-all` to skip a slot with a hung/corrupt Option ROM. |
| **`add-fcode-file`** | `0xFF8640D8` (internal) | Links an FCode parcel in RAM into `@startvec + 0x18` Entry 2 driver list before `probe-all`. |
| **`fcode-debug?=true`** | NVRAM env var | Preserves private `named-token` FCode method names when inspecting Mac Option ROMs. |

### 6.4 Multi-Image Hybrid PC + Open Firmware Option-ROM Builder (`--build-hybrid-rom`)
- `compile_minimal_of_fb_fcode_image()` emits a deterministic IEEE 1275-1994 **`Code Type 0x01`** FCode ROM (`0x55AA`, `0x02..0x03 = 0x0040`, `PCIR` @ `0x1C`, `0xF1 0x08` `start1` header, exact 16-bit FCode byte-sum checksum, `512 B` padding, 8-bit PCI checksum = `0x00`) carrying `OFC,UniversalFB` + `IOBootNDRV` properties (`display-type = "LCD"`, `AAPL,vram-memory`, `VRAM,memsize`).
- `build_hybrid_option_rom()` chains `[Image 0..K-1: original x86 AtomBIOS/BIT + EFI GOP]` (clearing `ind` bit 7 and compensating **`PCIR` reserved byte `+0x16`** so zero code or `ATOM` offsets change!) + `[Image K: OF FCode, ind=0x80]`.
- Verified on `5870mac.rom`: produces a valid **`107,520 B` 3-image hybrid ROM** (fits inside `128 KB` flash with `23,552 B` free!), all 3 PCI checksums = `0x00`, FCode 16-bit checksum = **`0x3826`**, detokenized cleanly by `of_fcode_tool.FCodeDetokenizer`.

### 6.5 Headless `display-overrides`, Solo Primary GPU, `428 KB` Post-Chime Scratch RAM & Debug Safety Nets
- **Headless / No-EDID Fallback:** `build_headless_edid_override_lines()` uses Apple's built-in **`digital-no-connect-edid`** (`0xFF9B2A98`, visible `0x84b7`, `128 B` embedded EDID blob) + `scan-for-display-overrides` (`0xFF9B44C0`, NVRAM `display-overrides`) for monitor-less GPU bring-up.
- **Solo Primary GPU Mode & FireWire DMA Safety Net:** `build_solo_primary_gpu_lines()` sets `AAPL,boot-display` on the promoted GPU, runs `delete-property` on the demoted node, notes optional **`AAPL,debug-scc=true`** early XNU `J800` serial console, and provides the 3-line FireWire OHCI `PhysicalUpperBound` (`0xFA400000`) DMA unlock for solo `SLOT-1` debugging.
- **Pre-Mapped Post-Chime Scratch RAM & 4-Tier Non-Volatile Storage Budget:**

| Tier | Medium / Region | Free / Available Budget | Best Use |
| --- | --- | ---: | --- |
| **Scratch RAM** | **`0xFF8CF000..0xFF93A000`** (`/packages/usb-audio-class play-sound` @ `0xFF93A8D8`) | **`~428 KB`** (`438,272 B`) | Runtime FCode / `AtomVM` staging after startup chime |
| **Tier 1** | CHRP `common` NVRAM | **`2,053 B`** | `nvramrc`, `boot-command`, `display-overrides`, PowerTune fix |
| **Tier 2** | Onboard `1 MB` `Am29LV008B` caves (`SA10` + `SA17/18`) | **`~54 KB`** (`55,296 B`) | Persistent tiny FCode/Forth loaders (`0xFFF76188..0xFFF7FFFB`, `0xFFFEE188..0xFFFF1B1F`) |
| **Tier 3** | GPU SPI Hybrid Option ROM | **`128 KB`** (`131,072 B`) | PC `AtomBIOS`/`BIT` + EFI + appended `Code Type 0x01` OF FCode |
| **Tier 4** | `<CHRP-BOOT>` `"OFC-Boot"` / **`$15 JC150`** AirPort ROM Override | **`1 MB+`** (`1,048,576 B`) | Full `OFC` firmware / JEDEC `0x555/0x2AA` NOR Flash override card |



