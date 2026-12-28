# Apple 20" iMac G5 iSight (`PowerMac12,1` / `820-1766` Rev H) — Complete Board-Level NVM, ROM & EEPROM Audit

**Scope:** 100% offline/sandboxed audit cross-referencing all **89 sheets** of `820-1766_051-6863_H000.pdf`, `devicetree_manifest.jsonl`, `bootrom_full_1mb.bin`, `of_ram.bin`, and the decompiled Forth files in `decompiled_rom/`.

> [!NOTE]
> **Schematic Revision Note:** Page 1's Table of Contents header reads `IMG5 20" REV G`, while sheet footers across all 89 pages read `051-6863 H` (`LAST_MODIFIED=Fri Apr 28 2006`).

---

## 1. Executive Summary & Key Corrections

1. **System `UC500` BootROM (`1 MB` NOR Flash) is 100% ripped — zero undumped sectors remain.**
   - Earlier `g5_live_rip.py` output `bootrom.bin` only read the post-boot MMU-mapped slice (`0xFFF03000..0xFFF07FFF`, `5,700` nonzero bytes).
   - The subsequent UDP rip `bootrom_full_1mb.bin` (`1,048,576` bytes, `SHA-256: 17c995154fadd57da339d985145072fb47a7890c7493bd25369ae6f411cd8bd0`) captured **every single byte** of `UC500` (`994,240` nonzero bytes). All four checksums in `/rom@0,ff800000/boot-rom@fff00000`'s `info` property match byte-for-byte. Only two erased `0xFF` free-space gaps exist (`0xFFF72000..0xFFF7EFFF` = `52 KB`, `0xFFFEA000..0xFFFF0FFF` = `28 KB`).
2. **Onboard ATI Radeon X600 XT (`U8400`, `RV380 XT A23`) has NO physical VBIOS ROM chip on `820-1766`.**
   - Sheets 51–61 contain **no** flash/EEPROM IC and **no** `ROM_CS#` / `VIP` ROM nets — only resistor-configured `ROMIDCFG` / memory / PCIe TX straps (Sheet 59).
   - Its FCode driver (`ATY,Aphrodite2Parent` v1.95) lives inside the **system `1 MB` BootROM** (compressed Bank 1 `0xFFF80000`, unpacking into `of_ram.bin` at `0xFF9D3178..0xFF9E61D0`) with hardcoded placeholder strings `"113-xxxxx-113"` (`ATY,Rom#`) and `"109-xxxxx-00"` (`ATY,Card#`).
   - It still exposes a `128 KB` PCIe Expansion ROM BAR (`0x30` -> `0x90020000`) on **Bus 4, Dev 0, Func 0** (Section 4.6 provides a safe read-only probe to confirm empirically whether `0x90020000` is unbacked).
3. **What we have NOT ripped yet (reachable live over `OFC-Link` `:4242`):**
   - **SMU (`U2800` Renesas `M30280F8-LF`)** 2 KB raw `SDB` data block + any uncached/undocumented SDB partitions (`0x1C`, `0x22`, `0x23`, `0x26`, `0x50`, `0x51`, or unknown IDs `0x00..0xFE`) + `20 B` `PRAM` + version structs. *(Its 64 KB internal program Flash itself is **not** exposed via an Open Firmware read command — only its firmware-mediated SDB/PRAM/RTC/ADC/I2C commands, or physically via `J2904`/`J3108` serial boot header.)*
   - **`DS1338U-33` (`U2801`) RTC + 56-byte battery-backed NV SRAM** (`0x00..0x3F` @ `0xD0` on SMU I2C bus `0x0E`).
   - **DDR2 DIMM1 (`J6700`, `1 GB`) `SPD` EEPROM** (`256 B` over Kodiak `U4` I2C, typically `0xA0..0xAE`).
   - **Broadcom `BCM4318` AirPort Extreme card `SPROM`** (`pci106b,4318@1` on `JC150`, `BAR0 = 0x80084000`, `SPROM` at `BAR0 + 0x1000 = 0x80085000`, typically `128 B` on rev 2).
   - **SATA HDD (`JC900`) `IDENTIFY DEVICE` (`0xEC`, `512 B`)** & **UATA ODD (`JC901`) `IDENTIFY PACKET DEVICE` (`0xA1`, `512 B`)** + **USB descriptors** (`IR 05ac:8240`, `iSight 05ac:8300`, `Keyboard/Mouse/Hub`).
   - *(Already captured in `devicetree_manifest.jsonl`: the internal 20" `LM201W01-STB2` LCD panel `128 B` `EDID`, though re-readable live over DDC2 if an external monitor is plugged into mini-VGA `J9603`.)*

### Corrections to Earlier Docs / Assumptions
| Item | Earlier Assumption / Doc | Verified Ground Truth |
| :--- | :--- | :--- |
| **`U2800` SMU MCU** | Renesas `H8S/2116` | **Renesas M16C/28 `M30280F8-LF`** (`QFP-80`, `10 MHz` `Y2800`, 64 KB Flash, 4 KB SRAM) — Sheet 22 (`SYNC_MASTER=Q63`) |
| **`U8400` GPU IC** | `RV370 XT` | Shared schematic lists `RV370 XT` (`338S0239`, 17" `M23`) and **`RV380 XT A23` (`338S0265`, 20" `M33` / `820-1766`)** — Sheets 2 & 51; live OF reports `model = ATY,RV380` (`1002:3e50`) |
| **GPU PCIe BDF** | Bus 1 Dev 0 | **Bus 4, Dev 0, Func 0** (`reg = 00040000`, `bus-range = 4..4` on `/pci@0,f0000000`) |
| **`micronas-get-mem`** | Built-in iSight camera | Lives in **`/packages/usb-audio-class`** (`0xFF936E48`), sends USB vendor request `bmRequestType=0xC0, bRequest=0x05` — **not** for built-in iSight (`05ac:8300`) |
| **`UE401` (`USB2503`)** | Prototype/unstuffed | **`UE401` IS stuffed** and active on `usb@b/hub@3` (`0424:2503`, hosts IR `05ac:8240` + iSight `05ac:8300`). Only `UE400` (`USB2227`, `OMIT`), `UE402` (`93LC56A`, `NOSTUFF`), and `JE500` (`OMIT`) are unstuffed. |
| **`BootROM` dump** | `bootrom.bin` mostly zero | `captures/udp_rom/bootrom_full_1mb.bin` has **100%** of `UC500` (`1,048,576` B) |

---

## 2. Complete Schematic IC & Non-Volatile Memory Inventory (`820-1766` Rev H)

Every `U*` IC and `J*` peripheral connector across all 89 sheets was scanned.

### A. On-Board (Soldered) Non-Volatile Memories & Programmable ICs
| Ref Des | Sheet | Part / Function | NVM Capacity | Reachable via OF? | Rip Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`UC500`** | 70 | BootROM NOR Flash (`1Mx8` TSOP40, `sharp-B0ED` / `LH28F008SCT`, `SYNC_MASTER=Q63`) | **1 MB** (`0xFFF00000..0xFFFFFFFF`) | **Yes** (`do-map` `fff00000`) | **DONE** — `bootrom_full_1mb.bin` |
| **`U2800`** | 22 | SMU MCU: **Renesas `M30280F8-LF`** (`QFP-80`, M16C/28, `10 MHz` `Y2800`) | **64 KB** internal Flash (code + `SDB`) + 4 KB SRAM | **Partial:** `SDB` (`2 KB` window), `20 B` PRAM, version structs via `/smu@0,0` *(raw 64 KB code Flash NOT readable via OF; header `J2904`/`J3108` in hardware)* | **NOT YET** — DT has 6 SDB partitions only (`01,12,14,1d,25,fe`) |
| **`U2801`** | 22 | RTC: **`DS1338U-33`** (`MSOP`, `32.768 kHz` `Y2801`, coin-cell backed) | **56 B** battery-backed NV SRAM (`0x08..0x3F`) + 8 B RTC/ctrl | **Yes** (`SMU I2C bus 0x0E`, 8-bit addr `0xD0`) | **NOT YET** |
| **`UE402`** | 82 | Microwire EEPROM: **`93LC56A`** (`SOI`) for `UE400` card reader | 256 B (2 Kbit) | **No — `NOSTUFF` on production MLB** | N/A |
| **`UE400`** | 82 | SMSC `USB2227` (`338S0257`, `USX2006-NU-01 CUSTOM MASK`) | Mask ROM (internal) | **No — `OMIT` / `CARD_READER` on production MLB** | N/A |

### B. Other Notable On-Board ICs (Confirmed Volatile / No User-Readable NVM)
| Ref Des | Sheet | Part / Function | NVM? |
| :--- | :--- | :--- | :--- |
| `U1900` | 15–16, 29–32, 41–42, 50, 63 | `Kodiak` (`U4` / `CPC945`, rev `0x42`) Northbridge | No (efuse/straps only) |
| `U2300` | 17–18, 65–66, 71, 74, 77, 80 | `Shasta` v1.1 Southbridge (`mac-io`, `gmac`, `ata-6`, `k2-sata`, `firewire`) | No |
| `U2500` | 19–20 | `Pulsar2` Clock Generator (`SMU I2C B @ 0xD4`) | No (volatile I2C regs) |
| `U8400` | 51, 53–54, 59–60 | **ATI `RV380 XT A23` (`338S0265`)** (`1002:3e50`) | **No external VBIOS ROM** (straps on Sheet 59; FCode in `UC500`) |
| `U9380` | 60 | `CY25811` GPU 27 MHz Spread-Spectrum Clock | No (pin-strapped `S0`/`S1`) |
| `U9390` | 60 | `MAX6690MEE` GPU Temp Sensor (`0x9C` in OF) | No (volatile regs) |
| `U2080` | 16 | `MAX6690MEE` Kodiak Temp Sensor (`0x98` in OF) | No (volatile regs) |
| `U1701` | 14, 75, 78 | `Vesta` v1.3 (`BCM5462A3`-footprint dual GbE + FW PHY) | **No** (`NC_I2C_VESTA_SCL/SDA` left unconnected on Sheet 78!) |
| `UC200` | 69, 80 | NEC `uPD720101` USB 2.0 EHCI/OHCI Controller (`1033:0035/00e0`) | No (PCIe/PCI internal mask) |
| `UE401` | 82 | SMSC `USB2503` 3-Port USB 2.0 Hub (`0424:2503`, **stuffed**) | No (pin-strapped internal defaults) |
| `UE700` | 84 | TI `PCM3052A` Audio Codec (`353S0933`, `mac-io I2C @ 0x8C`) | No (volatile I2C regs) |
| `U6200` | 44 | `CDCU877` DDR2 Clock Buffer | No |
| `U6900..U7070` | 48–49 | 8× `HY5PS12821BPF-C4` `64Mx8` on-board DDR2 (512 MB `DIMM0/BUILT-IN`) | No |
| `U8900..U9001` | 56–57 | 4× GPU GDDR SDRAM (`128 MB` total) | No |

### C. Off-Board / Daughterboard & Connector-Attached NVMs
| Connector | Sheet | Attached Device (Live DT Node) | NVM / Readable Table | Rip Status |
| :--- | :--- | :--- | :--- | :--- |
| **`JC150`** (80-pin) | 68 | **AirPort Extreme `BCM4318`** (`/ht@0,f2000000/pci@2/pci106b,4318@1`, `14e4:4318` rev `2`, `subsys 106b:4318`) | **`SPROM` EEPROM** (`128 B` typical on rev 2, mapped at `BAR0 + 0x1000 = 0x80085000`); note Bluetooth (`USB_BT_P/N`) is **not** enumerated in `devicetree_manifest.jsonl` | **NOT YET** |
| **`J6700`** (240-pin) | 46 | **DDR2 DIMM1 (`1 GB`)** (`I2C_NB_RAM_SCL/SDA`, `RAM_DIMM_A_SA0`) | **`SPD` EEPROM** (`256 B`, standard `24C02`, addr `0xA0..0xAE`) | **NOT YET** |
| **`J9602`** (30-pin) | 61 | **20" LCD Panel** (`LM201W01-STB2`, `I2C_TMDS_SCL/SDA`) | **`EDID` EEPROM** (`128 B`) | **DONE** (in DT `ATY,Aphrodite2_A@0/EDID`) |
| **`J9603`** | 61 | External mini-VGA (`I2C_MON_SCL/SDA`) | External monitor `EDID` (only if attached) | `NONE` attached at rip |
| **`JC900`** | 72 | **SATA HDD** (`/ht@0,f2000000/pci@3/k2-sata-root@c/k2-sata@0/disk@0`) | Drive PCB Flash (closed) + **`512 B` `IDENTIFY DEVICE` (`0xEC`)** | **NOT YET** |
| **`JC901`** | 72 | **UATA Optical Drive** (`/ht@0,f2000000/pci@3/ata-6@d/disk`) | Drive Flash (closed) + **`512 B` `IDENTIFY PACKET` (`0xA1`)** | **NOT YET** |
| **`JE350`** (14-pin) | 81 | **IR Receiver** (`05ac:8240`, `hub@3/device@2`) & **Built-in iSight** (`05ac:8300`, `hub@3/device@3`) | USB descriptors (and internal FX2/camera EEPROM if vendor-readable; no OF word exists for it) | Descriptors **NOT YET** |
| **`J2901`** | 23, 28 | Ambient Light Sensor header (if populated on M33) | Note discrepancy: Sheet 23 says `I2C ADDR:72(1001000)` (typo; `1001000` is `0x48`/`0x90`), Sheet 28 says `0x52` | Probe on `SMU I2C E` |
| **`J3301`/`J3302`** | 27, 28 | HD (`0x92`) & ODD (`0x90`) `LM75` Temp Sensors | No NVM (volatile regs) | Enumerated in DT on `u4/i2c-bus@1` |

### D. Complete `UC500` `1 MB` BootROM Partition Verification (`bootrom_full_1mb.bin`)
| Phys Range | Size | Type | Checksum (`boot-rom/info` vs file) | Contents |
| :--- | :--- | :--- | :--- | :--- |
| `0xFFF00000..0xFFF03EFF` | `0x3F00` | `0x00` | `dcf2fc01` == `dcf2fc01` | BootROM header, PPC reset vector (`0xFFF00100`), Apple copyright |
| `0xFFF03F00..0xFFF03F7F` | `0x0080` | `0x83` | `31774fb2` == `31774fb2` | HWI config & bus/timebase clocks |
| `0xFFF03F80..0xFFF03FFF` | `0x0080` | `0x84` | *(uncovered in table)* | MAC `00:14:51:XX:XX:0C`, MLB serial `<REDACTED_IMAC_SERIAL>`, ID `M33R1.2` |
| `0xFFF04000..0xFFF05FFF` | `0x2000` | `0x05` | CHRP partition checksums | Active NVRAM Bank A |
| `0xFFF06000..0xFFF07FFF` | `0x2000` | `0x05` | CHRP partition checksums | Backup NVRAM Bank B |
| `0xFFF08000..0xFFF1FFFF` | `0x18000` | `0x01` | *(covered in `0x08f3bc4e`)* | 96 KB Bare-Metal PPC970 SCOM/DDR2 POST Monitor |
| `0xFFF20000..0xFFF71FFF` | `0x52000` | `0x01` | *(covered in `0x08f3bc4e`)* | Bank 0 payload — **byte-for-byte identical mirror** of `0xFFF98000..0xFFFE9FFF` |
| `0xFFF72000..0xFFF7EFFF` | `0xD000` | `0x01` | *(all `0xFF` erased)* | 52 KB unused free flash space |
| `0xFFF7F000..0xFFF7FFFF` | `0x1000` | `0x01` | `08f3bc4e` == `08f3bc4e` | Bank 0 trailer checksum (`0xFFF7FFFC`) |
| `0xFFF80000..0xFFFE9FFF` | `0x6A000` | `0x02` | *(covered in `0x4642ad43`)* | Bank 1 header + compressed Open Firmware `5.2.6f1` (incl. `ATY,Aphrodite2` FCode v1.95!) |
| `0xFFFEA000..0xFFFF0FFF` | `0x7000` | `0x02` | *(all `0xFF` erased)* | 28 KB unused free flash space |
| `0xFFFF1000..0xFFFFFFFF` | `0xF000` | `0x02` | `4642ad43` == `4642ad43` | 60 KB boot chime audio + Bank 1 trailer checksum (`0xFFFFFFFC`) |

**Total:** `0x100000` (`1,048,576` bytes) — **100% verified, 0 bytes missed.**

---

## 3. Deep Check: Does the Onboard ATI X600 XT (`RV380 XT`) Have an Onboard BIOS Chip?

**No.** Three independent proofs converge:
1. **Schematic Proof (`820-1766` Sheets 51–61):**
   - `U8400` (`RV380 XT A23`, `338S0265`) has no companion Flash/SPI/parallel EEPROM anywhere on Pages 51–61, and no `ROM_CS#`, `ROM_OE#`, `ROM_WE#`, or `VIP` nets exist.
   - Sheet 59 (`GPU Straps`) configures `ROMIDCFG`, memory density (`GPIO<14>`), memory vendor (`GPIO<10>`), die rev (`GPIO<7>`), core/mem clock (`DVPDATA<3,4>`), and PCIe TX tuning purely via 10 K pull-up/pull-down resistors.
2. **Decompiled Firmware Proof (`04_gpu_aphrodite2_and_edid.fth`):**
   - The live driver code at `0xFF9E0E38..0xFF9E0E48` writes:
     ```forth
     "ATY,RV380" model
     "113-xxxxx-113" ... "ATY,Rom#" property
     "109-xxxxx-00"  ... "ATY,Card#" property
     ```
   - Those `xxxxx` placeholders are literally compiled into the BootROM's compressed Open Firmware payload (`06_bank1_entry0_lzss_unpacked.bin` / `entry1` / `entry2` all contain `1.95` and `Aphrodite`/`RV380`).
3. **Why PCIe Config `0x30` Still Appears in the Device Tree:**
   - `/pci@0,f0000000/ATY,Aphrodite2Parent@0` (`reg = 00040000`, **Bus 4 Dev 0 Fn 0**) reports `02040030 ... 00020000` in `reg` and `82040030 ... 90020000 00020000` in `assigned-addresses` because the `RV380` PCIe silicon block always advertises a `128 KB` Expansion ROM BAR aperture. With no external chip wired, reading `0x90020000` after enabling BAR `0x30` bit 0 should return `0xFFFFFFFF` / unbacked bus data — Section 4.6 lets you verify this empirically in 1 second without risk.
4. **Note on `07_FireGL_X3_summary.json`:** That file in `decompiled_rom/` is from a separate add-in `FireGL_X3_mac.rom` (`1002:4a4d`, `ATY,TracerParent`), **not** the iMac G5's onboard `RV380 XT` (`1002:3e50`).

---

## 4. Verified, Stack-Safe, Read-Only Forth Commands for `OFC-Link` (`:4242`)

All stack signatures below were traced directly from `03_u4_kodiak_pcie_and_dart.fth`, `05_smu_thermal_and_clocks.fth`, and `of_ram.bin`. All commands are **strictly read-only** (except temporary `0x30` bit-0 enable/restore in 4.6 and temporary `do-map`/`do-unmap` virtual mappings).

> [!TIP]
> Execute snippets one block at a time in `hex` mode. Always check `depth` returns to `0` after each snippet, and close opened `ihandle`s with `close-dev`. Notice `OFC-Link`'s `do-map` idiom (`<phys> <va> <size> 28 do-map`) from [ofc_link.py](mission-control/ofc_link.py) avoids guessing `mmu` call wrappers.

### 4.1 SMU Firmware Versions & `20 B` PRAM (`/smu@0,0`)
Verified signatures on `/smu@0,0`:
- `get-smu-version-info` (`0xFF98B110`): `( -- addr len )` (cmd `0xEA 0x00`)
- `get-smu-running-version-info` (`0xFF98B168`): `( -- addr len )` (cmd `0xEA 0x01 0x00`)
- `get-smu-base-version-info` (`0xFF98B230`): `( -- addr len )` (cmd `0xEA 0x01 0x01`)
- `get-smu-update-version-info` (`0xFF98B2F8`): `( -- addr len )` (cmd `0xEA 0x01 0x02`)
- `smu-read-pram` (`0xFF989B30`): `( dst-buf len offset -- actual-len )` — hard limit `len + offset <= 0x14` (`20` bytes; sends `0x8E 0x01 0x29` + `0x8E 0x01 0x2A`).
- `get-time` (`0xFF989900`): `( -- sec min hr day mon yr )` (from `0x8E 0x81` RTC command).

```forth
hex
" /smu@0,0" open-dev value _smu
." ver: " " get-smu-version-info" _smu $call-method dump
." run: " " get-smu-running-version-info" _smu $call-method dump
." bas: " " get-smu-base-version-info" _smu $call-method dump
." upd: " " get-smu-update-version-info" _smu $call-method dump
14 alloc-mem value _pb
_pb 14 0 " smu-read-pram" _smu $call-method ." pram-len=" . cr
_pb 14 dump
_pb 14 free-mem
_smu close-dev
```

### 4.2 SMU Raw `2 KB` `SDB` Flash Dump & Partition Sweep (Zero Cache Overflow!)
> [!WARNING]
> Do **not** blindly call `smu-get-partition` for all 255 IDs! Every uncached hit calls `move-smu-data-block` (`0xFF98A438`), which appends into the fixed `0x800`-byte `smu-data-block` (`0xFFB68800`) via `smu-nxt-db-ptr` (`0xFF989EA8`) **without bounds checking**! Instead, call `get-smu-data-block-record` directly (read-only, zero pointer advance!) AND/OR inspect the cached `0xFFB68800` buffer directly.

Verified signatures & partition IDs from `of_ram.bin` (`0xFF989F20..0xFF98A338`):
- `get-smu-data-block-record` (`0xFF98A3E0`): **`( offset len -- addr actual-len | 0 )`** (cmd `0xEE 0x07 0x02 0x04 <off:u32> <len:u8>`, max `len = 0x0E` = 14 B/call; **variable stack depth**: 2 cells on success, 1 cell `0` on failure — always guard with `?dup if ... else ... then`!).
- Known partition IDs:
  - Already in DT: `0x01` (`'header-data`), `0x12` (`'cpu-fvt-data`), `0x14` (`'api-baseline-data`), `0x1D` (`'pref-oper-point-data`), `0x25` (`'sensor-tree-data`), `0xFE` (`'crc-data`).
  - **NOT yet in DT (uncached = `0`):** `0x1C` (`'max-sysclk-freq-data`), `0x22` (`'rpm-data`), `0x23` (`'pwm-data`), `0x26` (`'lmu-data`), `0x50` (`'single-led-data`), `0x51` (`'rgb-led-data`), plus any undocumented IDs `0x00..0xFE`.
- `get-smu-partition` (`0xFF98A7A8`): `( part-id -- addr | 0 )` (returns cached ptr if present, else calls `smu-get-partition`).
- `get-smu-base-part-info-cmd` (`0xFF98A5E8`): `( part-id -- )` (cmd `0x3E 0x02 0x02 <part#>`).

```forth
hex
" /smu@0,0" open-dev value _smu
\ 1) Dump entire 2048-byte (0x800) raw SDB straight from SMU Flash in 14-byte (0x0e) chunks
\    (stack-safe even if any offset returns 0!)
800 0 ?do
  i 0e 800 i - min " get-smu-data-block-record" _smu $call-method
  ?dup if
    cr i 4 u.r ." : "
    over + swap ?do i c@ 2 u.r loop
  else
    cr i 4 u.r ." : ERR" leave
  then
0e +loop
\ 2) Probe whether SDB extends past 0x800 (reads 1 byte at 0x800)
800 1 " get-smu-data-block-record" _smu $call-method
?dup if cr ." >800: " dump else cr ." >800: NONE" then
\ 3) Inspect already-cached OF SDB RAM block (0xFFB68800, safe, no SMU cmd)
ffb68800 100 dump
\ 4) Safe partition directory check (uses cached table; only calls get-smu-partition for known missing IDs)
\    (Safe as long as smu-nxt-db-ptr stays < 0xFFB69000)
: _chkpart ( id -- )
  dup 2 u.r ." : "
  " get-smu-partition" _smu $call-method
  ?dup if dup 1+ c@ 4 * dump else ." none" cr then ;
1c _chkpart  22 _chkpart  23 _chkpart  26 _chkpart  50 _chkpart  51 _chkpart
_smu close-dev
```
*(Wait: to check **all** 255 IDs `0x00..0xFE` with zero risk to `smu-nxt-db-ptr`, read the raw `0x800`-byte SDB output from Step 1 — every partition header `[id, len_dwords, ver, flags, ...]` sits contiguously right inside the raw SDB stream!)*

### 4.3 `SMU` I2C Bus Scan (`bus 0x0B` & `bus 0x0E`) + `DS1338U-33` (`U2801`) 56-Byte NV SRAM
Verified signatures:
- `/smu@0,0/smu-i2c-control@0` `probe-i2c` (`0xFF991168`): **`( len subaddr mode dev-addr bus -- ok? )`**
  - `mode = 0`: simple read (no subaddr); `mode = 2`: combined write-subaddr + read.
- `/smu@0,0/smu-i2c-control@0/i2c-bus@b` & `i2c-bus@e`:
  - `read-i2c-at` (`0xFF9915B0` / `0xFF9939A8`): **`( buf len dev-addr subaddr -- actual-len )`**
  - `read-i2c-at+` (`0xFF991560` / `0xFF993958`): **`( buf len dev-addr subaddr -- buf actual-len smu-status )`**
  - `read-i2c-at2` (`0xFF9915E0` / `0xFF9939D8`): **`( buf len dev-addr subaddr16 -- actual-len )`**
  - *(Avoid `read-i2c` here — it expects `buf[0]` to be pre-populated with `subaddr` and only reads `len - 1` bytes into `buf + 1`!)*

```forth
hex
\ A) Scan SMU I2C buses 0x0A, 0x0B, 0x0E (8-bit even addresses 0x00..0xFE, mode 0 simple 1-byte read)
" /smu@0,0/smu-i2c-control@0" open-dev value _sic
: _smuscan ( bus -- )
  dup cr ." SMU I2C bus " . ." : "
  100 0 do
    1 0 0 i 4 pick " probe-i2c" _sic $call-method
    if i 2 u.r space then
  2 +loop drop ;
0a _smuscan  0b _smuscan  0e _smuscan
_sic close-dev

\ B) Read DS1338U-33 (U2801) RTC (0x00..0x07) + 56-byte battery-backed NV SRAM (0x08..0x3F) on bus E
40 alloc-mem value _rtc
" /smu@0,0/smu-i2c-control@0/i2c-bus@e" open-dev value _se
_rtc 40 d0 0 " read-i2c-at+" _se $call-method
." DS1338 status=" . ." len=" . drop cr
_rtc 40 dump
_se close-dev
_rtc 40 free-mem
```
*(If `DS1338` responds with `actual-len < 0x40` due to chunking, read `0x08`..`0x3F` in `0x10`-byte slices using `subaddr = 0, 10, 20, 30`.)*

### 4.4 `U4` (`Kodiak`) I2C Bus Scan (`bus 0` & `bus 1`) + DDR2 DIMM1 (`J6700`) `SPD` EEPROM
Verified signatures from `03_u4_kodiak_pcie_and_dart.fth` and `0xFF9762A8..0xFF9764D8`:
- `/u4@0,f8000000/i2c@f8001000`:
  - `read-i2c` (`0xFF975D60`): **`( buf len bus<<8|addr -- actual-len )`**
  - `read-i2c-at` (`0xFF975DA8`): **`( buf len bus<<8|addr subaddr -- actual-len )`**
  - `read-i2c-at2` (`0xFF975FB8`): **`( buf len bus<<8|addr subaddr16 -- actual-len )`**
- `/u4@0,f8000000/i2c@f8001000/i2c-bus@1`:
  - Automatically ORs `reg<<8` (`0x100`) via `>legacy-i2c-addr` (`0xFF9762A8`).
  - `read-i2c-at` (`0xFF976388`): **`( buf len addr subaddr -- actual-len )`**
  - `probe-i2c` (`0xFF9764A0`): **`( addr subaddr -- actual-len )`** (`1` = ACK, `0` = NAK)

```forth
hex
100 alloc-mem value _i2b
" /u4@0,f8000000/i2c@f8001000" open-dev value _u4i
\ A) Scan BOTH Kodiak I2C bus 0 (0x0000..0x00FE) and bus 1 (0x0100..0x01FE)
: _u4scan ( bus-hi -- )
  dup cr ." U4 I2C bus " 8 rshift . ." : "
  100 0 do
    _i2b 1 2 pick i or 0 " read-i2c-at" _u4i $call-method
    if i 2 u.r space then
  2 +loop drop ;
000 _u4scan  100 _u4scan

\ B) Try reading 256-byte DDR2 DIMM SPD EEPROM at 0xA0..0xAE on BOTH bus 0 and bus 1
: _tryspd ( bus<<8|addr -- )
  _i2b 100 0 fill
  dup _i2b 100 rot 0 " read-i2c-at" _u4i $call-method
  ?dup if cr ." SPD@" swap 3 u.r ."  len=" . cr _i2b 100 dump else drop then ;
0a0 _tryspd  0a2 _tryspd  0a4 _tryspd  0a6 _tryspd
1a0 _tryspd  1a2 _tryspd  1a4 _tryspd  1a6 _tryspd
_u4i close-dev
_i2b 100 free-mem
```
*(Note: Some `Keywest`/`U4` controllers cap single transfers below 256 B; if `len` stops at e.g. `0x20` or `0x10`, loop `subaddr` from `0` to `0xF0` step `0x10` reading `0x10` bytes at a time.)*

### 4.5 Broadcom `BCM4318` AirPort Extreme `SPROM` (`BAR0 + 0x1000 = 0x80085000`)
From `devicetree_manifest.jsonl`:
- Node: `/ht@0,f2000000/pci@2/pci106b,4318@1` (`14e4:4318` rev `2`, `subsys 106b:4318`, `reg = 00010800`).
- `assigned-addresses`: `BAR0 = 0x80084000`, size `0x2000` (**not** currently in CPU `translations`).
- Classic Broadcom SSB/43xx `SPROM` window sits at **`BAR0 + 0x1000` (`0x80085000`)** — `128 B` (`0x80`) on `BCM4318` rev 2 (read up to `0x200` to catch larger SPROM revisions; **note: 16-bit little-endian words**!).

```forth
hex
" /ht@0,f2000000/pci@2" open-dev value _ht2
." 4318 id=" 010800 " config-l@" _ht2 $call-method 8 u.r
."  cmd=" 010804 " config-w@" _ht2 $call-method 4 u.r
."  bar0=" 010810 " config-l@" _ht2 $call-method 8 u.r cr
_ht2 close-dev
\ Map physical 0x80084000 (8 KB) -> fresh VA 0xF6000000 (WIMG=0x28), cpeek-check, dump SPROM @ +0x1000
80084000 f6000000 2000 28 do-map
f6001000 cpeek if drop f6001000 200 dump else ." SPROM fault!" cr then
f6000000 2000 do-unmap
```
*(If `cmd` bit 1 Memory Space Enable is `0`, `0x80085000` may read `0xFFFFFFFF` — check `cmd` output first! Do **not** leave unknown PCI BARs un-restored.)*

### 4.6 ATI Radeon `RV380 XT` (`Bus 4 Dev 0 Fn 0`) Expansion ROM BAR `0x30` Empirical Probe
From `devicetree_manifest.jsonl`:
- Node: `/pci@0,f0000000/ATY,Aphrodite2Parent@0` (`1002:3e50`, `reg = 00040000`, `bus-range = 4..4`).
- `assigned-addresses`:
  - `BAR0` (VRAM): `0x98000000` (len `0x08000000`, **mapped**)
  - `BAR2` (MMIO): `0x90000000` (len `0x00010000`, **mapped**)
  - `BAR 0x30` (Exp ROM): `0x90020000` (len `0x00020000`, **NOT mapped**)

```forth
hex
" /pci@0,f0000000" open-dev value _pe
." gpu-id=" 040000 " config-l@" _pe $call-method 8 u.r
."  cmd=" 040004 " config-w@" _pe $call-method 4 u.r
."  rombar=" 040030 " config-l@" _pe $call-method dup value _origrom 8 u.r cr
\ Temporarily set Expansion ROM Enable bit (bit 0 = 1) while preserving upper address bits
_origrom 1 or 040030 " config-l!" _pe $call-method
90020000 f6100000 20000 28 do-map
f6100000 cpeek if drop f6100000 100 dump else ." ROMBAR fault!" cr then
f6100000 20000 do-unmap
\ Restore original ROM BAR value (bit 0 disabled)
_origrom 040030 " config-l!" _pe $call-method
_pe close-dev
```
*(Expect `0xFFFFFFFF` / `0x00000000` / unbacked bus data because `820-1766` has no external VBIOS IC on Sheets 51–61; if anything starts with `55 AA`, you just found an unexpected internal/hidden ROM and can stream all `0x20000` bytes!)*

### 4.7 Storage `IDENTIFY` (`512 B`), USB Descriptors & Audio Codec
- **ATA/SATA `IDENTIFY` cached buffers (zero bus I/O, already populated if opened):**
  - `ata-disk` (`/packages/ata-disk`) `IDENTIFY DEVICE` (`0xEC`) `512 B` buffer: `0xFFB79400` (`0xff938480` pointer in `of_ram.bin`).
  - `atapi-disk` (`/packages/atapi-disk`) `IDENTIFY PACKET DEVICE` (`0xA1`) `512 B` buffer: `0xFFB79200` (`0xff93aa70` pointer in `of_ram.bin`).
  ```forth
  hex
  \ Opening triggers identify if not yet run; then dump the 512-byte buffer safely
  " hd:" open-dev ?dup if close-dev then
  ffb79400 200 dump
  " cd:" open-dev ?dup if close-dev then
  ffb79200 200 dump
  ```
- **Panel `EDID` (`128 B`):** Already captured in `devicetree_manifest.jsonl` under `/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_A@0` (`EDID`, LG `LM201W01-STB2`, checksum `0x6C`).
- **`mac-io` `PCM3052A` Audio Codec (`@0x8C`):** Volatile register chip (`UE700`, Sheet 84), no NVM.
- **USB `device@2` (`05ac:8240` IR) & `device@3` (`05ac:8300` iSight):** Standard descriptors are readable via `/ht@0,f2000000/pci@2/usb@b` methods `get-device-descr` / `get-config-descr` / `get-string-descr`; note `micronas-get-mem` (`0xFF936E48`) is strictly for `/packages/usb-audio-class` Micronas audio devices and is **not** applicable to the built-in iSight camera.
