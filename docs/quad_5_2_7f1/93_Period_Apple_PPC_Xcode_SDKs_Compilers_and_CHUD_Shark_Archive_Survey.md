# 93 — Period Apple PowerPC `Xcode` SDKs, Compilers, Language Runtimes & `CHUD 4.6.2` (`Shark`) Archive Survey

**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP` @ `2.50 GHz`, `4,608 MB` RAM)  
**Dual-Boot Layout:** `Mac OS X 10.5.8` (`Darwin 9.8.0` on `/Volumes/G5Quad`) & `Mac OS X 10.8.5-OFC1` (`Darwin 12.5.0` on `/`)  
**Live Baseline:** `/Developer` and `/Volumes/G5Quad/Developer` absent; `/Volumes/burn` (Leopard DVD) contains `Optional Installs.mpkg` only (`NO_XCODE`). Only `curl`, `python 2.6.1`, `perl`, `ruby`, and `openssl102` are present.

---

## Project-Goal Significance & High-Impact Takeaways

1. **`Xcode 3.1.4` (`xcode314_2809_developerdvd.dmg`) Is the Pinnacle Native PowerPC Apple Toolchain:**  
   It is the final Apple release that runs natively on PowerPC (`PowerMac11,2`), shipping **`gcc-4.0` (build `5493`)**, **`gcc-4.2` (build `5577`)**, **`llvm-gcc-4.2`**, `MacOSX10.3.9` / `10.4u` / `10.5` SDKs, **`CHUD 4.6.2` (`Shark`, `Reggie SE`, `Amber`)**, `CoreAudioSDK`, and `FireWireSDK` in clean modular `.pkg` archives inside `Packages/`.
2. **CRITICAL Brick Trap Identified — Never Install `DevSDK.pkg` Onto `/` of `10.8.5-OFC1`:**  
   Running a full `Xcode 3.1.4` install or `DevSDK.pkg` / `DeveloperToolsSystem` directly onto `/` of **`10.8.5-OFC1` (`Darwin 12.5.0`)** overwrites `/usr/include` and `/usr/lib/*.dylib` symlinks with **`Darwin 9` (`10.5`) `libSystem.B.dylib` stubs**, instantly **bricking `10.8.5` userland**! Safe pattern: install full `Xcode 3.1.4` **only** onto `/Volumes/G5Quad` (`10.5.8`), or selectively extract relocatable CLI/SDK payloads into **`/Developer_PPC`** on `10.8.5-OFC1` using `pkgutil --expand` / `pax`.
3. **`CHUD 4.6.2` (`Shark` + `Reggie SE`) Unlocks Deep `PPC970MP` Hardware Profiling on `10.5.8`:**  
   `Shark` directly programs `PPC970MP` Performance Monitor Counters (**`MMCR0`**, **`MMCR1`**, **`MMCRA`**, **`PMC1..PMC8`**) to pinpoint L1/L2 cache misses, `128-byte` `dcbz` alignment stalls, and AltiVec/VMX load-store unit stalls — ideal for profiling `reroute`/`reroute64`, `Quartz Extreme`, and audio DSP. Its kexts (`CHUDProf.kext` / `AppleProfileFamily.kext`) load natively on `10.5.8`, whereas on `10.8.5-OFC1` they hit the same `xnu-ml-ppc-kt` `_RESERVEDIOService5` ABI break documented in [67_](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md).

---

## 1. Catalog of Period Apple PowerPC Developer Releases

### 1.1 Major Era Releases
| Release | Host OS | Role for `PowerMac11,2` | Notes |
| :--- | :--- | :--- | :--- |
| **`Xcode 2.5`** | Mac OS X `10.4` Tiger | Legacy `10.3.9` / `10.4u` PPC builds | Last Tiger-compatible Xcode (`gcc-4.0` primary); coexists under `/Xcode2.5`. |
| **`Xcode 3.1.4`** (`xcode314_2809_developerdvd.dmg`) | **Mac OS X `10.5.8` Leopard (Native PPC)** | **Primary native PPC & kext toolchain** | Final Apple release supporting native PowerPC hosts; full `CHUD 4.6.2` + `gcc-4.2`. |
| **`Xcode 3.2.6`** | Mac OS X `10.6` Snow Leopard (Intel) | Intel-host PPC cross-SDKs | Drops native PPC host support; useful only as an Intel-hosted cross-build reference (`10.4u`/`10.5` SDKs). |

### 1.2 Exact Sub-Packages Inside `xcode314_2809_developerdvd.dmg` (`Packages/`)
| Package | Contents / Purpose | Safe on `10.5.8` (`/Volumes/G5Quad`) | Safe on `10.8.5-OFC1` (`/`) |
| :--- | :--- | :---: | :---: |
| **`DeveloperToolsCLI.pkg`** | `make`, `ld`, `as`, `otool`, `nm`, `lipo`, `gdb`, `cctools` | YES (native) | Extract to `/Developer_PPC` only |
| **`gcc4.0.pkg`** (build `5493`) | Apple GCC `4.0.1` (`ppc`/`ppc64`/`i386`/`x86_64`) | YES | Extract to `/Developer_PPC` only |
| **`gcc4.2.pkg`** (build `5577`) | Apple GCC `4.2.1` (best PPC970MP/ObjC 2.0 support) | YES | Extract to `/Developer_PPC` only |
| **`llvm-gcc4.2.pkg`** | Early Apple LLVM-GCC `4.2` frontend | YES | Extract to `/Developer_PPC` only |
| **`MacOSX10.5.sdk.pkg`** | Complete `10.5` Universal sysroot & headers | YES | Extract to `/Developer_PPC/SDKs/` |
| **`MacOSX10.4.Universal.sdk.pkg`** | Complete `10.4u` Tiger Universal sysroot | YES | Extract to `/Developer_PPC/SDKs/` |
| **`MacOSX10.3.9.sdk.pkg`** | Legacy Panther `10.3.9` PPC sysroot | YES | Extract to `/Developer_PPC/SDKs/` |
| **`CHUD.pkg`** (`4.6.2`) | `Shark`, `Saturn`, `Amber`, `Reggie SE`, `Hardware Prefs`, `CHUDProf.kext` | **YES (best host)** | Avoid kext load on `12.5.0` |
| **`CoreAudioSDK.pkg`** | AudioUnit / CoreAudio / HAL headers & examples | YES | Safe (docs/headers in `/Developer_PPC`) |
| **`OpenGLApps.pkg`** | OpenGL Profiler, Shader Builder, samples | YES | Safe (isolated dir) |
| **`FireWireSDK`** | OHCI / FireWire `kprintf` & isochronous samples | YES | Safe (isolated dir) |
| **`SystemScript`** / `DevSDK.pkg` | Installs **`/usr/include`** & **`/usr/lib/*.dylib`** | YES (`10.5.8` only!) | **NEVER install onto `/` (`BRICKS 10.8.5`!)** |

---

## 2. `CHUD 4.6.2` (`Shark`, `Saturn`, `Amber`, `Reggie SE`, `Hardware Prefs`)

### 2.1 `PPC970MP` Hardware Performance Monitoring (`MMCR0/1/A`, `PMC1..PMC8`)
- **`Shark`:** Programs the `PPC970MP` Performance Monitor Unit (`MMCR0`, `MMCR1`, `MMCRA`, and eight 32-bit counters **`PMC1..PMC8`**) to sample hardware events with low overhead:
  - **L1 I/D-cache & L2 misses** (critical for diagnosing `reroute64` `X64_PCACHE_SYNC=1` icache thrashing).
  - **`dcbz` `128-byte` alignment & store-forwarding stalls** (critical on `PPC970MP` vs `32-byte` G4/x86 assumptions).
  - **AltiVec/VMX LSU stalls** and branch mispredictions.
- **`Saturn`:** Function-level call-graph & time profiler.
- **`Amber`:** Instruction-stream tracer (`TT6` format) for offline pipeline simulation.
- **`Reggie SE`:** Live GUI inspector for `PPC970MP` SPRs (`HID0/1/4/5`, `PVR`, `SDR1`), PCIe config space, and SCOM registers.
- **`Hardware Prefs`:** System Preferences pane toggling CPU core online count, NAP mode, and L2 prefetch settings dynamically.

### 2.2 Kext Compatibility: `10.5.8` vs. `10.8.5-OFC1`
- **On `10.5.8` (`/Volumes/G5Quad`):** `CHUDProf.kext` and `AppleProfileFamily.kext` load cleanly with full PMC/sampling support — run `Shark` and `Reggie SE` here!
- **On `10.8.5-OFC1` (`/`):** Like raw `10.5.8` thermal/SMU kexts ([67_](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md)), `CHUDProf.kext` targets `Darwin 9` KPIs and references removed `IOService` reserved vtable slots (`_RESERVEDIOService5`) — **do not install `CHUD` kexts into `10.8.5-OFC1` `/System/Library/Extensions/`**.

---

## 3. Period Language Runtimes & `PPC970MP` Compiler Flags

### Key G5 (`PPC970MP`) Compiler Flags
```sh
-mcpu=970 -mtune=970 -faltivec -maltivec -mpowerpc64 -mlong-branch
```
- **`-mcpu=970 -mtune=970`:** Schedules instructions for `PPC970MP` dual-issue dispatch groups, `128-byte` cache lines, and `64-bit` GPRs.
- **`-faltivec -maltivec`:** Enables AltiVec/VMX vector intrinsics (`hw.optional.altivec = 1`).
- **`-mpowerpc64`:** Emits native 64-bit integer instructions (`hw.cpu64bit_capable = 1`, ideal for `ppc64` daemons and `reroute64` helpers).
- **`-mlong-branch`:** Prevents `±32 MB` relative `bl` relocation overflow in large kernels/frameworks/kexts.

### Companion Period Runtimes & Firmware Tools
- **`commpage` (`0xffff8000..0xffff9fff`):** Kernel-mapped read-only fast-path routines (`bcopy`/`memcpy`/`bzero`, `pthread` atomics, `gettimeofday`) tuned for `PPC970MP` `128 B` lines and AltiVec.
- **Objective-C `1.0` / `2.0` (`objc4`):** Classic fragile-ABI (`ppc`) and modern `objc_msgSend` runtime foundations.
- **`libstdc++.6` (`4.0.0` ABI):** Standard C++ runtime shared across `gcc-4.0` / `gcc-4.2` binaries.
- **`Java 1.5` PPC:** Legacy Apple J2SE `5.0` PowerPC runtime.
- **Open Firmware `toke` / `detok`:** OpenBIOS/FirmWorks FCode tokenizer & detokenizer for compiling Option ROMs (`code_type = 0x01`).
- **`PackageMaker`, `Rez`, `DeRez`:** Installer bundle builder and classic Resource Fork compilers.

---

## 4. Headless SSH Install Recipe & Critical `10.8.5-OFC1` Brick Trap

### A. Safe Full Install Onto `/Volumes/G5Quad` (`10.5.8` Leopard)
```sh
# 1. Attach the DMG headless over SSH (no Finder automount)
hdiutil attach -nobrowse /path/to/xcode314_2809_developerdvd.dmg

# 2. Install modular CLI, GCC 4.2, SDKs, and CHUD onto 10.5.8 volume ONLY
sudo installer -pkg "/Volumes/Xcode Tools/Packages/DeveloperToolsCLI.pkg" -target /Volumes/G5Quad
sudo installer -pkg "/Volumes/Xcode Tools/Packages/gcc4.2.pkg" -target /Volumes/G5Quad
sudo installer -pkg "/Volumes/Xcode Tools/Packages/MacOSX10.5.sdk.pkg" -target /Volumes/G5Quad
sudo installer -pkg "/Volumes/Xcode Tools/Packages/CHUD.pkg" -target /Volumes/G5Quad

# 3. Detach cleanly
hdiutil detach "/Volumes/Xcode Tools"
```

### B. Safe Relocatable Extraction Into `/Developer_PPC` on `10.8.5-OFC1`
> **WARNING — CRITICAL BRICK TRAP:** **NEVER** run `DeveloperToolsSystem`, `DevSDK.pkg`, or a full `XcodeTools.mpkg` install directly against **`-target /`** on `10.8.5-OFC1`! Leopard's `DevSDK.pkg` overwrites **`/usr/include`** and **`/usr/lib/*.dylib`** symlinks with **`Darwin 9` `libSystem.B.dylib` stubs**, breaking `dyld` and **instantly bricking `10.8.5`!**

Instead, expand and unpack selectively into an **isolated `/Developer_PPC` tree** (leaving `/usr/lib`, `/usr/include`, and `/System/Library/Extensions` 100% untouched):
```sh
sudo mkdir -p /Developer_PPC
pkgutil --expand "/Volumes/Xcode Tools/Packages/DeveloperToolsCLI.pkg" /tmp/xc_cli
(cd /Developer_PPC && pax -rz -f /tmp/xc_cli/Payload)
# Repeat selectively for gcc4.2.pkg and MacOSX10.5.sdk.pkg; invoke with -isysroot /Developer_PPC/SDKs/MacOSX10.5.sdk
```

---


