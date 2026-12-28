# Power Mac G5 Quad (`PowerMac11,2`) — Mac OS X 10.5.8 SAT & SMU Kext Anatomy

**Analyzer:** `of_osx_sat_smu_kext_analyzer.py`  
**Machine-Readable Summary:** `quad_sat_smu_kext_summary.json`  
**Live Ripper:** `quad_osx_sat_and_smu_ripper.py`

All 6 pulled Mach-O PPC32 (`MH_OBJECT`) kernel extensions from `/System/Library/Extensions/` on Mac OS X 10.5.8 (`Darwin 9.8.0`) were parsed with full `LC_SYMTAB` and PPC relocation resolution and disassembled offline.

---

## 1. Executive Summary & Embedded Firmware Scan

| Kext | Version | Size (B) | Sections | Funcs | `__DATA,__data` | Embedded Firmware? |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `IOI2CSMUSat` | `1.9` (`1.9d0`) | `55,336` | `7` | `59` | `184` B | **No** (largest `__const` symbols are C++ vtables) |
| `IOI2CFamily` | `1.1.1` (`1.1.1d2`) | `123,444` | `7` | `181` | `180` B | **No** |
| `IOI2CControllerSMU` | `1.1.1` (`1.1.1d2`) | `34,072` | `7` | `23` | `180` B | **No** |
| `AppleSMU` | `1.2.1` (`1.2.1d1`) | `181,812` | `8` | `210` | `184` B | **No** (no `"Andy"` or `"RONH"` payload) |
| `AppleSMUMonitor` | `1.9` (`1.9d0`) | `30,776` | `7` | `18` | `180` B | **No** (no `IOUserClient`) |
| `SMU_Neo2_PlatformPlugin` | `3.4.0` (`3.4.0d0`) | `151,860` | `8` | `248` | `180` B | **No** |

**Key Discoveries:**
1. **`0x4E02` SAT MCUs (`sat@b0` & `sat@b2`) DO support native raw Flash READ over I2C — AND `IOI2CSMUSat.kext` exposes `IOI2CSMUSatClient` directly to user-space!**
   - Command opcode **`0x10`** written to SAT register **`0x40`** latches a 24-bit flash address (`[0x10, addr2, addr1, addr0]`), then register **`0x42`** returns **`16` bytes** of raw flash data per chunk (with register **`0x41`** polled for 2-byte status!).
   - **`IOI2CSMUSat::flash`** explicitly exposes **`0x00F000` (`2 KB`)**, **`0x00F800` (`2 KB`)**, **`0x0F8000` (`16 KB`)**, and **`0x0FC000` (`16 KB`)** (**`32 KB` main flash + `4 KB` data blocks**!).
   - **`IOI2CSMUSatClient::readDataBlock`** (Selector `4`) is **hardcoded read-only** (`len = -0x800`) for `0x0F000` and `0x0F800`.
2. **`IOI2CUserClient` (`IOI2CFamily.kext`) is open to `root` (`type = 0x0001012C`)** — allowing safe read-only version (`0x00/0x02/0x03`), sensor-cache (`0x3F`), partition (`0x08/0x09/0x0A`), and targeted `0x10`-opcode flash-address probes across both `sat@b0` and `sat@b2`!
   - **Critical reverse-engineered struct quirk:** `IOI2CUserClient::writeI2CBus` reads `subAddress` with **`lbz r2, 0x10(r31)`** (byte `0` of the 4-byte slot at `+0x10`), whereas `readI2CBus` reads `subAddress` with **`lwz r2, 0x10(r31)`** (all 4 bytes BE)!
3. **`AppleSMUUserClient` (`AppleSMU.kext`) is open to `root` (`type = 0x0101BEEF`) — BUT ONLY reads the `4 KB` SMU SDB data block (`0x0000F000..0x0000FFFF`)!**
   - `AppleSMUparent::readSMUdataBlock` strictly enforces `offset >= 0xF000 && (offset + length) <= 0x10000`, sending `[0xEE, 0x07, 0x02, 0x04, 0x00, 0x00, hi, lo, len]` (`len <= 0x1E = 30 B`).
   - It does **NOT** allow reading the `64 KB` M16C Flash (`0x000F0000..0x000FFFFF`), and `AppleSMUUserClient::setProperties` exposes only power/wake/server properties (no raw `sendMiscCommand` / `diagDispatch`).

---

## 2. `IOI2CSMUSat` Complete Protocol & `IOI2CSMUSatClient` ABI

### IORegistry Binding on `PowerMac11,2`
From `quad_iodevicetree_lw0.txt` and `quad_ioreg_lw0.txt`:
- Controller: `/smu@0/smu-i2c-control@0` (`max-i2c-data-length = 0x14` = **`20` B**)
- Bus: `i2c-bus@b` (`bus = 0x0B`)
- Targets:
  - `sat@b0` (`reg = 0x000000B0`, published resource `"IOSMUSAT-b0"`, `mpu-id = 0x4E02`, `sat-version = 0x0068`, `base-crc = 0x8731`, `update-crc = 0xEBB6`)
  - `sat@b2` (`reg = 0x000000B2`, published resource `"IOSMUSAT-b2"`, identical versions/CRCs; `sdb-partition-C4` and `sdb-partition-C5` present in DT!)

### Complete SAT I2C Register Map (Combining OF `SMUtnik` + OS X `IOI2CSMUSat`)
| Reg | R/W | Len | Mode | Method / Source | Semantics |
| :---: | :---: | :---: | :---: | :--- | :--- |
| `0x00` | R | `8` B | `3` (combined) | OF `extract-versions` | Running bank header (`crc`, `mpu-id`, `sat-version`) |
| `0x02` | R | `8` B | `3` (combined) | OF `extract-versions` | Base bank header (`base-crc`, `sat-base-version`) |
| `0x03` | R | `8` B | `3` (combined) | OF `extract-versions` | Update bank header (`update-crc`, `sat-update-version`) |
| `0x08` | W | `2` B | `2` (subaddr) | `getPartition` (`0x11c4`) | BE16 `(type << 8) \| part_id`; driver requires `type <= 2` |
| `0x09` | R | `2` B | `3` (combined) | `getPartition` (`0x1238`) | Signed BE16 byte length of selected partition |
| `0x0A` | R | `4` B | `3` (combined) | `getPartition` (`0x129c`) | Partition payload, 4 B/read; swaps each 16-bit half-word (`lhbrx`/`sth`) |
| `0x30`–`0x37` | R | `2` B | cached | `readI2CCached` (`0xbfc`) | Served from `0x3F` cache (`this + 0x44 + 2 * reg`) |
| `0x38` / `0x39` | W/R | `1`/`2` B | — | OF `sat-read-ad` | Synchronous single ADC read |
| `0x3F` | R | `16` B | `3` (combined) | `updateSensorCache` (`0xa74`) | Bulk read of 8× 16-bit sensor words (`0x30..0x37`) into cache every `1000 ms` |
| **`0x40`** | **W** | `4` B | `2` (subaddr) | `flashDownload` (`0x1ee4`) | **Flash cmd BE32:** `(cmd << 24) \| (addr & 0x00FFFFFF)`. **`0x10` = READ (SAFE)**, `0x20` = ERASE (**FORBIDDEN**), `0x40` = WRITE (**FORBIDDEN**) |
| **`0x41`** | R | `2` B | `3` (combined) | `flashReadWithStatus` (`0xedc`) | Flash status register read after every `0x40` write or `0x42` read |
| **`0x42`** | R/W | `16` B | `3` (combined) | `flashDownload` (`0x1fb8`) | 16-byte Flash data window; `flashDownload` swaps every 16-bit half-word after reading |
| `0x47`/`0x48`/`0x4B` | W/R | `1`/`1`/`2` B | — | OF `sat-delay-read-ad` | Delayed ADC batch read |

### `IOI2CSMUSat::newUserClient` (`0x1804`) & `IOI2CSMUSatClient::sMethods` (`0x3270`)
- **`type = 0x0101BEEF`**: requires `clientHasPrivilege(securityID, "root")`, returns `IOI2CSMUSatClient` with `fIsRoot = 1` (`+0x84`).
- **`type = 0x0101BEED`**: skips root check, returns `IOI2CSMUSatClient` with `fIsRoot = 0` (`+0x84`), which only allows `open`/`close`/`reportProgress` and rejects `flash`/`readDataBlock` with `kIOReturnNotPrivileged (0xE00002C1)`!
- **Any other `type`**: delegates to `IOI2CDevice::newUserClient` (which creates `IOI2CUserClient` for `0x0001012C`).

| Selector | Method | Dispatch Type | Scalar In / Out | Notes |
| :---: | :--- | :--- | :---: | :--- |
| `0` | `open()` | `ScalarIScalarO` | `0 / 0` | Calls `provider->open(this, 0, 0)` (virtual slot `0x16a`) |
| `1` | `close()` | `ScalarIScalarO` | `0 / 0` | Calls `provider->close(this, 0)` (virtual slot `0x16b`) |
| `2` | `flash(userBuf, signedLen, addr)` | `ScalarIScalarO` | `3 / 0` | **`signedLen < 0` (`-0x4000` or `-0x800`) = READ (`cmd 0x10`)**; `0` = ERASE (`0x20`, **FORBIDDEN**); `> 0` = WRITE (`0x40`, **FORBIDDEN**) |
| `3` | `getPartition(...)` | `ScalarIScalarO` | `4 / 0` | Stub returning `0` |
| `4` | `readDataBlock(userBuf, addr)` | `ScalarIScalarO` | `2 / 0` | **100% READ-ONLY** (`len` hardcoded to `-0x800`); `addr` ∈ `{0x0F000, 0x0F800}` |
| `5` | `reportProgress(&done, &total, &addr)` | `ScalarIScalarO` | `0 / 3` | Reads `this+0x148`, `0x14c`, `0x144` when active (`0x140 != 0`) |

**Valid `(addr, abs_len)` pairs in `IOI2CSMUSat::flash` (`0x21a8..0x2200`):**
- `addr = 0x00F000`, `abs_len = 0x0800` (`2 KB`)
- `addr = 0x00F800`, `abs_len = 0x0800` (`2 KB`)
- `addr = 0x0F8000`, `abs_len = 0x4000` (`16 KB`)
- `addr = 0x0FC000`, `abs_len = 0x4000` (`16 KB`) — *(Note: during `ERASE` `0x20` only, `0xFC000` also erases `0xFE000` — confirming `0xFC000..0xFDFFF` and `0xFE000..0xFFFFF` are 8 KB sectors.)*

During `IOI2CSMUSat::flash`, the driver increments `_gSATSensorReadDisableCount`, calls `exclusiveI2Cmode(true)` on its provider (pausing sensor polling), uses `IOMemoryDescriptor::withAddress(..., kIODirectionIn=1, task)` for reads, calls `flashDownload(..., cmd=0x10)`, copies the 16-bit half-word swapped bytes back to `userBuf`, frees memory, decrements `_gSATSensorReadDisableCount`, and calls `exclusiveI2Cmode(false)`.

### Dynamic `sdb-partition-XX` Property & Sensor Scaling
- `IOI2CSMUSat::getProperty` (`0x1040`): intercepts any key starting with `"sdb-partition-"`, parses hex ID via `strtol(p, 0, 16)`, calls `getPartition(id, 0)`, and caches the `OSData` on the service!
- `IOI2CSMUSat::getSensor` (`0xce0`): shifts raw 16-bit cached word left by `10` for `temp-sensor` (`type 1`), `4` for `voltage-sensor` (`type 3`), and `8` for `current-sensor` (`type 4`).
- `IOI2CSMUSat::setProperty` (`0x13ac`): accepts boolean `"lock-sensors"` to lock/unlock the sensor cache `IOLock`.

---

## 3. `IOI2CUserClient` (`IOI2CFamily`) & `IOI2CControllerSMU`

### Open Type & `sMethods` (`0x9980`)
- **`type = 0x0001012C`** (`65836`), requires `root` (`clientHasPrivilege(securityID, "root")`).

| Selector | Method | Type | `inSize` | `outSize` |
| :---: | :--- | :--- | ---: | ---: |
| `0` | `lockI2CBus(bus, &key)` | `ScalarIScalarO` | `1` scalar | `1` scalar |
| `1` | `unlockI2CBus(key)` | `ScalarIScalarO` | `1` scalar | `0` scalar |
| `2` | `readI2CBus` | `StructIStructO` | **`28` B (`0x1C`)** | **`36` B (`0x24`)** |
| `3` | `writeI2CBus` | `StructIStructO` | **`60` B (`0x3C`)** | **`4` B (`0x04`)** |
| `4` | `readModifyWriteI2CBus` | `StructIStructO` | `92` B (`0x5C`) | `0` B (unsupported stub) |

### Exact 32-bit PowerPC Big-Endian Structs
**`I2CUserReadInput` (`28` B, `struct.pack(">7I", ...)`):**
| Offset | Field | Notes |
| :---: | :--- | :--- |
| `+0x00` | `options` | `cmd+0x38` (pass `0`) |
| `+0x04` | `mode` | `cmd+0x28`: `1` = standard (no subaddr), `2` = subaddr, `3` = combined (`addr \| 1`) |
| `+0x08` | `bus` | `cmd+0x14` (`0x0B` for `i2c-bus@b`) |
| `+0x0C` | `address` | `cmd+0x18` (overwritten by `IOI2CDevice::fI2CAddress`, e.g. `0xB0`/`0xB2`) |
| `+0x10` | `subAddress` | `cmd+0x1C` (`lwz`! Pass `0x000000XX` for 1-byte subaddr) |
| `+0x14` | `count` | `cmd+0x24` (UserClient caps at `0x20 = 32 B`; **`IOI2CControllerSMU` caps at `max-i2c-data-length = 0x14 = 20 B`!**) |
| `+0x18` | `lockKey` | Passed to `IOI2CDevice::readI2C(cmd, key)`; passing `0` auto-locks & unlocks per call! |

**`I2CUserReadOutput` (`36` B, `struct.unpack(">I32s", ...)`):** `+0x00` `bytesRead` (`uint32`), `+0x04` `data[32]`.

**`I2CUserWriteInput` (`60` B, `struct.pack(">IIIII3x32s", ...)`):**
- Same header offsets, **EXCEPT** `+0x10` is read via **`lbz r2, 0x10(r31)`** (`UInt8 subAddress` + 3 padding bytes!), so a 1-byte subaddr `reg` MUST be packed as **`reg << 24`** (byte `+0x10`)!
- `+0x1C..+0x3B`: `data[32]`.

**`I2CUserWriteOutput` (`4` B, `struct.unpack(">I", ...)`):** `+0x00` `bytesWritten`.

### `IOI2CControllerSMU` Translation (`0x75c` / `0xa98`)
Translates `IOI2CCommand` into a 9-byte SMU I2C command header:
`[bus, smu_submode, addr8, sublen, sub0, sub1, sub2, addr_rw, count]`
where `smu_submode` is `0` (`mode <= 1`), `1` (`mode == 2`), or `2` (`mode == 3`, with `addr_rw = addr8 | 1`). Calls `AppleSMU` via `openSMUI2CCommand`, `sendSMUI2CCommand`, and `closeSMUI2CCommand` with 1 ms `IOSleep` polling up to `30` retries.

---

## 4. `AppleSMU`, `AppleSMUUserClient` & `AppleSMUMonitor`

- **`AppleSMUMonitor`**: Kernel-only helper (`18` functions, no `IOUserClient`). Translates `getSensorValue`, `getCurrentValue`, `getTargetValue`, and `setTargetValue` into `callPlatformFunction` calls (`getSensor`/`getControl`/`setControl`) against `AppleSMUDevice`.
- **`AppleSMU::newUserClient` (`0x1754`)**:
  - `type = 0x0101BEEF` + `root` → `mReadOnly = 0` (`+0x80`) — enables selectors `0` and `1`.
  - `type = 0x0101FACE` (any user) → `mReadOnly = 1` — blocks selectors `0` and `1`.
- **`AppleSMUUserClient::sMethods` (`0xF268`):**
  - **Selector `0` — `readDataBlock` (`StructIStructO`, `in = 4 B`, `out = 4096 B`):** Input must be `>I` = `0x00001000`. Hardcodes `AppleSMUparent::readSMUdataBlock(buf, 0x1000, 0xF000)`.
  - **Selector `1` — `flashDataToDownload` (`StructIStructO`, `in = 8 B`, `out = 4 B`):** **FORBIDDEN** (flashes SMU firmware!).
- **`AppleSMUparent::readSMUdataBlock` (`0x48f0`)** sends:
  `[0xEE, 0x07, 0x02, 0x04, 0x00, 0x00, (off >> 8) & 0xFF, off & 0xFF, chunk_len]` (`chunk_len <= 0x1E = 30 B`), reading payload from `buf + 2`.
  Bounds check strictly enforces `0xF000 <= off` and `off + length <= 0x10000` — **so only the `4 KB` SMU SDB data block (`0x0000F000..0x0000FFFF`) is readable via OS X user-space, NOT the `64 KB` M16C Flash (`0x000F0000..0x000FFFFF`).**
- **`AppleSMUUserClient::setProperties` (`0xbc30`)**: Handles only `WakeOnRing`, `WakeOnACchange`, `WakeOnLid`, `FileServer`, `ServerID`, `TimeZoneOffsetSeconds`, `AutoWake`, `AutoPower`, `AutoWakePriv`, `AutoPowerPriv`, `AutoWakeDebug`, `AutoPowerDebug`.
- **`AppleSMUparent::diagDispatch` (`0x7a7c`)**: Only accepts `0x8E` and `0xEA` (kernel-only).
