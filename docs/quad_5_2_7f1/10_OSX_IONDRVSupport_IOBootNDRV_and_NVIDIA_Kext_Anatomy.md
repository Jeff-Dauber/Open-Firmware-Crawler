# 10 — Mac OS X 10.5.8 `IONDRVSupport.kext` (`IOBootNDRV`) & NVIDIA Kext Family Anatomy

**Source Captures:** `captures\quad_osx_live\nvidia_kexts\extracted\` (all 7 kexts pulled from live Power Mac G5 Quad running Mac OS X `10.5.8`)  
**Machine-Readable Summary:** `iondrv_and_nvidia_kext_summary.json`  
**Target Binary Disassembled:** `IONDRVSupport.kext/IONDRVSupport` **PowerPC Mach-O `MH_OBJECT` slice** (`fat offset 0x1C000`, `size 0x331E0`, `1,035` unstripped symbols, `5,718` `__text` relocations; source string `IOGraphics-305.14/IONDRVSupport/IONDRVFramebuffer.cpp`)

---

## 1. Exact `IOBootNDRV` Contract (Driverless Linear Framebuffer Without a PEF NDRV)

`IONDRVSupport.kext` (`v1.7.3`) includes **`IOBootNDRV`** (`sizeof == 0x1C` = 28 bytes), Apple's built-in pseudo-NDRV that wraps a pre-initialized linear framebuffer described purely by Open Firmware Device Tree properties — **zero PEF `driver,AAPL,MacOS,PowerPC` ROM required**.

### 1.1 `IOBootNDRV` Object Layout (`0x1C` bytes)
| Offset | Type | Source Property | Notes |
| --- | --- | --- | --- |
| `+0x00` | `void*` | vtable | `__ZTV10IOBootNDRV` |
| `+0x04` | `uint32_t` | base | `IONDRV` / retain fields |
| `+0x08` | `uint32_t` | `"address"` | Big-endian 4-byte `OSData` (`*(uint32_t*)data->getBytesNoCopy()`) |
| `+0x0C` | `uint32_t` | `"linebytes"` | Stride in bytes |
| `+0x10` | `uint32_t` | `"width"` | Pixels |
| `+0x14` | `uint32_t` | `"height"` | Pixels |
| `+0x18` | `uint32_t` | `"depth"` | Bits per pixel (`8`, `16`, `32`) |

### 1.2 Exact Disassembly Proof of `IOBootNDRV::fromRegistryEntry(IORegistryEntry*)` (`0x054C0..0x05724`)
`IOBootNDRV::getUInt32Property` (`0x0543C..0x054AC`) calls `entry->getProperty(key)` (`vtable+0x188`), `OSMetaClassBase::safeMetaCast(prop, OSData::metaClass)`, and reads `*(uint32_t*)data->getBytesNoCopy()` (`vtable+0x100`). Note it expects **4-byte big-endian `OSData`**, which Open Firmware's `encode-int` produces natively.

1. **`0x054E0..0x05508`**: Allocates `0x1C` bytes, constructs `IOBootNDRV`, calls `init()` (`vtable+0x48`). Note `cr4` stores `cmpwi cr4, this, 0` (`cr4.EQ == 0` when allocation succeeded).
2. **`0x05514..0x0559C`**: Reads in strict order:
   - `"address"` → `this+0x08`
   - `"linebytes"` → `this+0x0C`
   - `"width"` → `this+0x10`
   - `"height"` → `this+0x14`
   - `"depth"` → `this+0x18`
   - If `init()` or *any* of these 5 reads returns `false`, jumps to `0x055FC` (`AAPL,boot-display` rescue path).
3. **`0x055A0..0x055F8` — Critical `"display-type"` Trap (`OSData::isEqualTo`, `vtable+0x10C`!):**
   - Calls `entry->getProperty("display-type")`, casts to `OSData`.
   - **Absent (`0x055D0: beq 0x056B4`):** Returns valid `IOBootNDRV*`.
   - **Present & NOT equal to `"NONE"` (len 4):** `OSData::isEqualTo("NONE", 4)` returns `0` → **`0x055F8: beq cr7, 0x056B4` returns valid `IOBootNDRV*`!**
   - **Present & equal to `"NONE"`:** Falls through to `0x055FC` (`"AAPL,boot-display"` check)! If `"AAPL,boot-display"` is absent, `0x05624: bc 5, 18, 0x05694` (`cr4.EQ == 0`) **frees `IOBootNDRV` and returns `NULL`!**
4. **`0x055FC..0x05690` — `"AAPL,boot-display"` Console Override:**
   - If `"AAPL,boot-display"` IS present, calls `IOService::getPlatform()->getConsoleInfo(&vc)` (`vtable+0x56C`) and **overwrites `+0x08..+0x18` with the active primary boot console** (mapping `depth 15→16`, `24→32`).
   - **Rule for Secondary Test Framebuffer:** **NEVER** set `"AAPL,boot-display"` on `OFC,TestDisplay@0` (otherwise it overwrites `0x97F00000` with `NVDA,Display-B`'s `0x90020000`), and **set `"display-type" = "LCD"` (or omit `"display-type"`)** — never `"NONE"`.

### 1.3 `IOBootNDRV::doDriverIO`, `doControl`, `doStatus` (`0x0588C..0x05A04`, `0x0649C..0x06520`)
- **`driverName()`**: returns `".Display_boot"` (`__cstring 0x15A00`).
- **`doDriverIO(commandID, commandCode, pb)` (`0x0649C`)**:
  - `kOpenCommand (0x80)` → `0` (`kIOReturnSuccess`)
  - `kCloseCommand (0x87)` → `0`
  - `kControlCommand (0x84)` → `0` if `csCode ∈ {3, 4}`, else `0xE00002C7` (`kIOReturnUnsupported`)
  - `kStatusCommand (0x85)` → dispatches to `IOBootNDRV::doStatus(csCode, pb)`
- **`doStatus(csCode, pb)` (`0x058A8`)**:
  - **`csCode == 10` (`cscGetMode`):** `csMode = 0x80`, `csData = 100`, `csPage = 1`, **`csBaseAddr = this->address | 1`** (`0x05904: ori r0, r0, 0x0001`!).
  - **`csCode == 13` (`cscGetModeTiming`):** for `modeID == 100`, returns `timingFormat = 'decl'` (`0x6465636C`), `timingData = 3`.
  - **`csCode == 17` (`cscGetNextResolution`):** for `modeID ∈ {-2, 0}`, returns `modeID = 100`, `maxDepthIndex = 0x80`, `nominalWidth = width`, `nominalHeight = height`, `refreshRate = 0`. For `modeID == 100`, returns `-3` (end of list).
  - **`csCode == 18` (`cscGetVideoParameters`):** for `modeID == 100`, `depthIndex == 0x80`, populates `vpBounds = {0, 0, height, width}`, `vpRowBytes = linebytes`, `vpPixelSize = depth`, `vpBaseOffset = 0`.

---

## 2. `IONDRVFramebuffer::getCurrentConfiguration()` & the `pmap_find_phys` Panic Rule

Disassembly of `0x008188..0x0081EC` in `IONDRVFramebuffer::getCurrentConfiguration()` explains the exact virtual-vs-physical contract:

```asm
008188: lwz    r0, 0x42(r1)       ; base address from doStatus(cscGetMode)
00819c: rlwinm r3, r0, 0, 31, 31  ; test bit 0 (0x00000001)
0081a4: beq    0x81b0             ; bit 0 == 0 -> assume KERNEL VIRTUAL addr!
0081a8: xori   r0, r31, 0x0001    ; bit 0 == 1 -> PHYSICAL addr! Strip bit 0
0081ec: stw    r0, 0x13c(r29)     ; fVRAMAddress = physical_addr
...
0081b0: bl     _pmap_find_phys    ; kernel_pmap lookup -> returns 0 if unmapped!
0081dc: bl     _panic             ; '"pmap_find_phys %qx"@/SourceCache/IOGraphics/IOGraphics-305.14/IONDRVSupport/IONDRVFramebuffer.cpp:1840'
```

Because `IOBootNDRV::doStatus(10)` unconditionally executes `ori r0, r0, 0x0001` (`0x05904`), **you MUST pass an even, real physical address in `"address"` (e.g. `0x97F00000`)** — never an Open Firmware temporary virtual alias like `0xF6200000`!

---

## 3. `IONDRVFramebuffer::findVRAM()`, `getVRAMRange()`, and `getApertureRange()`

### 3.1 `findVRAM()` (`0x03A44..0x03C90`) Lookup Priority
1. **`"AAPL,vram-memory"` (`OSData`, length ≥ 8 bytes):** Reads big-endian `(uint32_t phys_base, uint32_t size)`, rounds base down to 64 KB (`& ~0xFFFF`), rounds size up to the next power-of-two page multiple, and calls `makeSubRange(base, size)`.
2. **`"VRAM,memsize"` (`OSData`, length ≥ 4 bytes):** If `size > 0x7FFFF` (`≥ 512 KB`), uses `fVRAMAddress` (from `"address"`) rounded down to 64 KB + `size`.
3. **`provider->getDeviceMemoryWithIndex(i)` loop:** Searches for any assigned `IODeviceMemory` range enclosing `fVRAMAddress`.
4. **Hardcoded Fallback:** Calls `makeSubRange(fVRAMAddress, 0x01000000)` (`16 MB` — **dangerous** on `0x97F00000` unless constrained by `"AAPL,vram-memory"` or `"VRAM,memsize"` because `0x97F00000 + 16 MB = 0x98F00000`!).

`makeSubRange(base, size)` (`0x0386C..0x0391C`) returns `IODeviceMemory::withSubRange` if enclosed in `provider`'s device memory, or falls back directly to `IODeviceMemory::withRange(base, size)`.

### 3.2 `getApertureRange()` (`0x03950..0x03A30`)
Computes `length = linebytes * height + 0x80` (`1024 * 768 + 0x80 = 0x000C0080` bytes), which fits cleanly inside a `1 MB` (`0x00100000`) `"AAPL,vram-memory"` range at `0x97F00000..0x97FFFFFF`!

### 3.3 `IONDRVFramebuffer::start()` (`0x02264..0x02E08`) & `checkDriver()` (`0x09A70..0x09EB4`)
- Checks `IONameMatched`; if absent, checks **`"device_type" == "display"`** (underscore!).
- Checks **`"AAPL,ndrv-dev"`** (`0x22AC`) — aborts if already true (avoids double-attach), else sets `"AAPL,ndrv-dev" = kOSBooleanTrue`.
- Checks **`"@0,name"`** — if present, spawns `IONDRVDevice` child nubs (`NVidiaRMTwinView` path).
- Copies `"IOFBDependentID"` / `"IOFBDependentIndex"` if present, sets `"AAPL,RegEntryID"`, probes `"IOFBHostAccessFlags"`.
- In `checkDriver()`, opens the NDRV, reads mode/VRAM, and writes `"IOFBGammaWidth" = 8`, `"IOFBGammaCount" = 256`, `"IOFBGammaHeaderSize" = 12`.

### 3.4 `IONDRVSupport.kext/Info.plist` Personalities (`v1.7.3`)
| # | `IOProviderClass` | Match Key | `IOProbeScore` | `IOClass` |
| --- | --- | --- | --- | --- |
| `1` | `IOPCIDevice` | `IONameMatch = "display"` | `20000` | `IONDRVFramebuffer` |
| `2` | `IOPlatformDevice` | `IONameMatch = "display"` | `20000` | `IONDRVFramebuffer` |
| `3` | `IOPCIDevice` | `IOPCIClassMatch = 0x03000000&0xff000000` | `0` | `IONDRVFramebuffer` |

> **Important DT Placement Note (`/` Root vs `/ht@0/pci@5`):** Because `PowerMac11,2`'s root node `/` has `#address-cells = 2` and `#size-cells = 1`, placing `OFC,TestDisplay@0,97f00000` directly under `/` with a **3-cell `reg = <0x00000000 0x97F00000 0x00100000>`** and `"compatible" = "display\0OFC,TestFB\0"` causes `AppleMacRISC4PE` to automatically publish an `IOPlatformDevice` nub with `IODeviceMemory = [0x97F00000, 1 MB]` that matches `IONDRVSupport.kext` Personality #2 (`IOProviderClass = IOPlatformDevice`, `IONameMatch = "display"`)! (For a real link-trained PCIe GPU under `/ht@0/pci@5`, `IOPCIFamily` publishes an `IOPCIDevice` nub that matches Personality #1 once `vendor-id` `0x10DE` is masked to `0x10DF`.)

### 3.5 Complete Required Property Checklist for Stage-1 Test Framebuffer (`0x97F00000`)
| Property | Value | Why Required |
| --- | --- | --- |
| `name` | `"OFC,TestDisplay"` | Node identity in `IODeviceTree` |
| `device_type` | `"display"` | `IONDRVFramebuffer::start` fallback check |
| `compatible` | `"display\0OFC,TestFB\0"` | Matches `IONameMatch = "display"` on `IOPlatformDevice` |
| `reg` | `<0x00000000 0x97F00000 0x00100000>` (12B BE) | Root `/` `#address-cells=2, #size-cells=1` -> populates `IODeviceMemory` (`1 MB` @ `0x97F00000`) |
| `address` | `0x97F00000` (4B BE) | Physical VRAM address (even; `IOBootNDRV` ORs bit 0 to bypass `pmap_find_phys`) |
| `linebytes` | `0x00000400` (`1024`) | `IOBootNDRV` stride |
| `width` | `0x00000400` (`1024`) | `IOBootNDRV` width |
| `height` | `0x00000300` (`768`) | `IOBootNDRV` height |
| `depth` | `0x00000008` (`8`) | `IOBootNDRV` depth |
| `display-type` | `"LCD"` | **Must NOT be `"NONE"`** (otherwise `IOBootNDRV::fromRegistryEntry` returns `NULL`!) |
| `AAPL,vram-memory` | `<0x97F00000 0x00100000>` (8B BE) | `findVRAM()` fast path #1; prevents `16 MB` overrun (`0x97F00000+0x01000000`) |
| `VRAM,memsize` | `0x00100000` (4B BE) | `findVRAM()` fast path #2 (`> 0x7FFFF`) |
| `AAPL,boot-display` | **OMITTED!** | Prevents `getConsoleInfo()` from clobbering `0x97F00000` with `NVDA,Display-B` |
| `ofc,magic` / `ofc,slot2-*` | `"OFCFB1"` + live regs | Diagnostic telemetry preserved in `IODeviceTree` |

---

## 4. Cross-Kext Comparison — All 7 Extracted Mac OS X `10.5.8` Graphics Kexts

| Kext | Arch Slice(s) | Version | Defined / Undef Syms | Personalities & Primary Match |
| --- | --- | --- | --- | --- |
| **`IONDRVSupport.kext`** | `ppc` (`0x1C000`) + `i386` (`0x1000`) | `1.7.3` | `473 / 560` (`ppc`), `354 / 482` (`i386`) | `IONDRVFramebuffer` (`display` on `IOPCIDevice`/`IOPlatformDevice`, class `0x03000000`) |
| **`GeForcePPC.kext`** | `ppc` only | `5.4.8` (`1.5.48.6`) | `1,893 / 520` | `NVKernel` — **HAZARD:** `IOPCIMatch = "0x000010de&0x0000ffff"` (wildcard matches ALL `0x10DE`!) |
| **`NVDAResmanPPC.kext`** | `ppc` only | `5.4.8` (`1.5.48.6`) | `349 / 625` | `NVDA` (`NVidiaRM`, `NVidiaRMPCIMatch`, `NVidiaRMTwinView`) |
| **`NVDAResman.kext`** | `i386` only | `5.4.8` (`1.5.48.6`) | `435 / 611` | `NVDA` (same 3 personalities, `i386` build; includes ACPI helper symbols absent on PPC) |
| **`NVDANV40HalPPC.kext`** | `ppc` only | `5.4.8` (`1.5.48.6`) | `57 / 578` | `NVDANV40HAL` (`0x0040..0x0390` incl. `0x014010de` = GeForce 6600) |
| **`NVDANV40Hal.kext`** | `i386` only | `5.4.8` (`1.5.48.6`) | `58 / 542` | `NVDANV40HAL` (identical PCI match table) |
| **`NVDANV50Hal.kext`** | **`i386` only (NO `ppc`!)** | `5.4.8` (`1.5.48.6`) | `52 / 558` | `NVDANV50HAL` — **includes `0x064010de&0xffe0ffff` (exact `G96` / `GT 120` match!)** |

### 4.1 Symbol Diff Highlights (Why `NVDANV50Hal.kext` Is Our `G96` Rosetta Stone)
- **`NVDANV40Hal` (`i386`) vs `NVDANV40HalPPC` (`ppc`):** `57 / 57` exact symbol parity! The *only* extra symbol in `i386` is the compiler-generated complete destructor `__ZN11NVDANV40HALD1Ev` — proving the NVIDIA HAL interface is **100% architecture-neutral** and calls straight into `NVDAResman`.
- **`NVDANV50Hal` (`i386`) vs `NVDANV40Hal` (`i386`):** Only `3` shared symbols (`_kmod_info` + C++ runtime hooks); **`49` NV50-specific symbols**, including:
  - `NVDANV50HAL::probe(IOService*, long*)`
  - `_dacConstruct_NV50`, `_dacInitCapabilities_NV50`, `_dacInitHw_NV50`, `_dacInitHw_G84`
  - `_dacConstructDisplayEncoders_NV41`, `_dacGetEncoderIdBusIdFromDCBDisplay_NV41` (reuses `DCB` encoder lineage!)
  - `_dacDetectAC_NV50`/`_G84`, `_dacDetectDC_NV50`/`_G84`, `_dacReadConnectStatus_NV50`/`_G84`
  - `_dacReadConfig_NV50`/`_G84`, `_dacWriteConfig_NV50`/`_G84`, `_dacReadPower_NV50`, `_dacWritePower_NV50`, `_dacFixAmpinValues_iGT209`
- **String Scan Confirmation:** `GeForcePPC`, `NVDAResmanPPC`, and `NVDANV40HalPPC` contain **zero** `NV50`/`nv50`/`G96`/`0649` strings — confirming Mac OS X `10.5.8` on PowerPC has zero native `G96` acceleration, so masking `vendor-id` (`0x10DE → 0x10DF`) is mandatory to block `GeForcePPC.kext`'s wildcard match while using `IOBootNDRV` (Stage 1) and later a custom Open Firmware / PPC driver modeled on `NVDANV50Hal` + `Nouveau` (Stage 2).

---

## 5. Live Hardware Verification on `PowerMac11,2` (`Mac OS X 10.5.8`)

Using `build_nvramrc_testfb_lines(include_slew_low=True)` in `live_session/ofc_g96_gpu_bringup.py` (`1,071 bytes` in `nvramrc`, `use-nvramrc?=true`, `boot-command=ofc-boot mac-boot`, `boot-device=hd:,\\:tbxi`), the Power Mac G5 Quad cold-booted cleanly into **Mac OS X `10.5.8` (`Darwin 9.8.0`)** with **zero custom kexts and zero PEF `driver,AAPL,MacOS,PowerPC` binaries**:

1. **Live `IOService` Attachment (`captures/quad_osx_live/ofc_testdisplay_ioreg.txt`):**
   - `OFC,TestDisplay@0,97f00000` (`<class IOPlatformDevice, registered, matched, active>`, `"AAPL,ndrv-dev" = Yes`, `"AAPL,iokit-ndrv" = <1b32ca98>`, `"IODeviceMemory" = [0x97F00000, 1048576]`)
   - `+-o .Display_boot` (`<class IONDRVFramebuffer, registered, matched, active>`, `CFBundleIdentifier = "com.apple.iokit.IONDRVSupport"`, `IOProbeScore = 20000`, `IOFBMemorySize = 1048576`, `IOFramebufferOpenGLIndex = 2`, `IOFBModes = 1024×768×8bpp`)
   - `+-o display0` (`<class IODisplayConnect>`) -> `AppleDisplay` (`<class AppleDisplay, registered, matched, active>`, `IODisplayPrefsKey = "IOService:/MacRISC4PE/OFC,TestDisplay@0,97f00000/.Display_boot/display0/AppleDisplay-756e6b6e-717"`)
   - `+-o IOFramebufferUserClient` (`<class IOFramebufferUserClient, active>` — attached live to Mac OS X `WindowServer`!)
2. **Live Quartz `WindowServer` Second-Desktop Capture (`captures/quad_osx_live/ofc_testdisplay_1024x768_live_osx.png`):**
   - `screencapture` inside `Finder`'s Mach bootstrap namespace emitted both `ofc_primary_1280x800_live_osx.png` (`898 KB`, `SLOT-1` GeForce 6600 Cinema HD) and **`ofc_testdisplay_1024x768_live_osx.png` (`405 KB`, `1024×768` extended Mac OS X Leopard desktop rendered directly into our Stage-1 `0x97F00000` framebuffer!)**.
   - **BootX Lesson Learned:** Never chain `boot hd:,\\:tbxi` from inside an active BOOTP `<CHRP-BOOT>` script (`ofc_netboot.chrp`), because `/chosen` `"bootpath"` remains set to `enet:bootp` and `BootX` halts with a prohibited symbol (`🚫`). Running `: ofc-boot` from cold-boot `nvramrc` (`boot-command=ofc-boot mac-boot`) keeps `/chosen` `"bootpath"` untouched and boots OS X `100%` cleanly!
