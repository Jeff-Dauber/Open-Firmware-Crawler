# Power Mac G5 Quad (`PowerMac11,2`) OS X `10.5.8` `BootX`, `mach_kernel` & Platform Kext Catalog

*Generated automatically by `audit_quad_osx_boot_and_kexts.py` from `captures/quad_osx_live/osx_boot_and_platform/` (`391` extracted files, `37` `.kext` bundles including nested `PlugIns`).*

- **Machine-readable JSON:** `quad_osx_boot_and_kext_catalog.json`
- **OS / Kernel:** `Mac OS X 10.5.8` (`9L31a`) — `Darwin admins-power-mac-g5.local 9.8.0 Darwin Kernel Version 9.8.0: Wed Jul 15 16:57:01 PDT 2009; root:xnu-1228.15.4~1/RELEASE_PPC Power Macintosh`
- **Generated (UTC):** `2026-12-21T08:56:40.481644+00:00`

---

## 1. `BootX` (`<CHRP-BOOT>` + `XCOFF32`) Anatomy

> BootX itself is a combined <CHRP-BOOT> XML + XCOFF32 bootinfo file; no separate BootX.bootinfo file was present in the extracted directory.

| Field | Value |
| :--- | :--- |
| File Size | `174,276` B |
| Full SHA-256 | `1bc1c82ec7b7e1cad0e454ae9f787c4faee087a73a9b7e6d284b73ed0cadbe03` |
| Full Adler-32 | `0x86b8074c` |
| `<CHRP-BOOT>` XML Size | `2030` B (gap bytes: `0x0a04`) |
| `<COMPATIBLE>` | `MacRISC MacRISC3 MacRISC4` |
| `<DESCRIPTION>` | `Boot Loader for Mac OS X.` |
| Embedded Payload Offset / Len | `0x7f0` (`2032`) / `172,244` B |
| Embedded Payload Format | `XCOFF32 (PowerPC)` (magic `0x01df`, flags `0x0000`) |
| Embedded Payload Adler-32 | `0xb0b12739` |
| Embedded Payload SHA-256 | `d496e01297a4e6d71adeeef1ff06eebedcfc660bd79bdb447e99dc646bd90b01` |
| XCOFF Entry / Text / Data / TOC | Entry `0x06612708`, Text `0x00000000` (`163,840` B), Data `0x00000000` (`8,192` B), BSS `241,664` B, TOC `0x00000000` |
| `0xFEEDFACE` refs inside payload | `0x8c4` |

### `<BOOT-SCRIPT>`
```forth
load-base
begin
 dup 6 " &lt;/CHRP" $= if
  6 + dup 6 " -BOOT&gt;" $= if
   8 + true
  else
   false
  then
 else
  1+ false
 then
until
( xcoff-base )
load-size over load-base - -
( xcoff-base xcoff-size )
load-base swap move
init-program go
```

### XCOFF32 Sections

| # | Name | VAddr | PAddr | Size | File Offset | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `.text` | `0x06600000` | `0x06600000` | `163,840` (`0x28000`) | `0xd4` | `0x00000000` |
| 2 | `.data` | `0x06628000` | `0x06628000` | `8,192` (`0x2000`) | `0x280d4` | `0x00000000` |
| 3 | `.bss` | `0x0662a000` | `0x0662a000` | `241,664` (`0x3b000`) | `0x0` | `0x00000000` |

**Open Firmware Client-Interface Calls Found (26):** `boot`, `call-method`, `child`, `claim`, `close`, `enter`, `exit`, `finddevice`, `getprop`, `getproplen`, `instance-to-package`, `instance-to-path`, `interpret`, `map`, `nextprop`, `open`, `package-to-path`, `parent`, `peer`, `quiesce`, `read`, `release`, `seek`, `setprop`, `unmap`, `write`

**NVRAM Keys Referenced (4):** `boot-args`, `boot-command`, `boot-device`, `security-mode`

**Key Embedded Strings (Paths / Boot Args / DeviceTree):**
- ` setenv boot-image`
- ` setenv boot-image-key`
- `%d,%s%s\mach_kernel`
- `%sExtensions.mkext`
- `,\\com.apple.Boot.plist`
- `DeviceTree`
- `Extensions.mkext`
- `\Library\Preferences\SystemConfiguration\com.apple.Boot.plist`
- `boot-args`
- `boot-device`
- `boot-image`
- `boot-image-key`
- `boot-uuid`
- `com.apple.Boot.plist`
- `raid: boot-device didn't lead to a RAID device`
- `setting boot-uuid to: %s`

---

## 2. `mach_kernel` (`xnu-1228.15.4~1/RELEASE_PPC`) Header, Segments & Entry Point

| Field | Value |
| :--- | :--- |
| File Size | `10,367,028` B |
| Full SHA-256 | `09e762ede1f8f99e724420d0238553149e066f7cc312ed26c77b999ca8dceb80` |
| Universal (`fat`) Binary | `True` (2 slice(s)) |

### Universal Slices

| Arch | Detail | Slice Offset | Slice Size | Entry `SRR0` | `SRR1`/`MSR` | Symbols |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `i386` | `i386` | `0x1000` | `5,072,564` B | `N/A` | `N/A` | `14,008` |
| `ppc` | `ppc (ALL)` | `0x4d8000` | `5,287,988` B | `0x00099120` | `0x00000000` | `14,002` |

### `ppc` Slice `LC_SEGMENT` Layout

| Segment | VM Address | VM Size | File Offset | File Size | Max/Init Prot | Sections |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `__TEXT` | `0x0000e000` | `4,300,800` (`0x41a000`) | `0x0` | `4,300,800` (`0x41a000`) | `0x7/0x5` | `8` |
| `__DATA` | `0x00428000` | `430,080` (`0x69000`) | `0x41a000` | `167,936` (`0x29000`) | `0x7/0x3` | `4` |
| `__VECTORS` | `0x00000000` | `28,672` (`0x7000`) | `0x443000` | `28,672` (`0x7000`) | `0x7/0x3` | `1` |
| `__HIB` | `0x00007000` | `28,672` (`0x7000`) | `0x44a000` | `24,576` (`0x6000`) | `0x7/0x3` | `5` |
| `__KLD` | `0x00491000` | `245,760` (`0x3c000`) | `0x450000` | `245,760` (`0x3c000`) | `0x7/0x3` | `7` |
| `__PRELINK` | `0x004cd000` | `0` (`0x0`) | `0x48c000` | `0` (`0x0`) | `0x7/0x1` | `3` |
| `__LINKEDIT` | `0x004cd000` | `520,244` (`0x7f034`) | `0x48c000` | `520,244` (`0x7f034`) | `0x7/0x1` | `0` |

### Key `LC_SYMTAB` Kernel Symbol Counts (PPC Slice)

| Category | Total Matches | Sample Symbols (up to 8) |
| :--- | :--- | :--- |
| `boot_args` | `2` | `_PE_boot_args` (`0x00390ce8`), `_boot_args_buf` (`0x00429a54`) |
| `pe_init` | `7` | `_PE_init_iokit` (`0x00390684`), `_PE_init_kprintf` (`0x003911c8`), `_PE_init_platform` (`0x003907c0`), `_PE_init_printf` (`0x00390584`), `_PE_init_taproot` (`0x0039111c`), `_PE_initialize_console` (`0x003905d8`), `_pe_init_debug` (`0x00390528`) |
| `start_cpu` | `3` | `_PE_cpu_start` (`0x003740ac`), `__start_cpu` (`0x000990e0`), `_cpu_start` (`0x0009a204`) |
| `ppc64` | `14` | `_IS_64BIT_PROCESS` (`0x0029ef4c`), `__ZNK8OSNumber18unsigned64BitValueEv` (`0x00320d70`), `___set___sysctl_set_sym_sysctl__hw_cpu64bit_capable` (`0x00450854`), `___set___sysctl_set_sym_sysctl__hw_optional_64bitops` (`0x004507b0`), `_proc_is64bit` (`0x0029ef6c`), `_sysctl__hw_cpu64bit_capable` (`0x00449748`), `_sysctl__hw_optional_64bitops` (`0x00449164`), `_task_set_64bit` (`0x0003a9c0`) |
| `htab` | `0` |  |
| `pmap` | `58` | `_pmap_activate` (`0x000a0b34`), `_pmap_add_physical_memory` (`0x0009ff74`), `_pmap_attribute` (`0x000a0a24`), `_pmap_attribute_cache_sync` (`0x000a0a8c`), `_pmap_boot_map` (`0x000a10fc`), `_pmap_bootstrap` (`0x000a16ac`), `_pmap_cache_attributes` (`0x000a0a2c`), `_pmap_change_wiring` (`0x000a0b40`) |
| `dart` | `1` | `__ZN12IOCopyMapper14invalidateDARTEjm` (`0x0036605c`) |
| `scom` | `7` | `_OSCompareAndSwap` (`0x000ac260`), `_chudxnu_scom_read` (`0x000c7778`), `_chudxnu_scom_write` (`0x000c779c`), `_ffs_oldfscompat` (`0x002391ec`), `_fwSCOM` (`0x000c2f60`), `_ml_scom_read` (`0x000b8b40`), `_ml_scom_write` (`0x000b8b00`) |
| `nap` | `1` | `_ml_enable_nap` (`0x000b7498`) |
| `ml_` | `71` | `_ml_at_interrupt_context` (`0x000b7244`), `_ml_cause_interrupt` (`0x000b6724`), `_ml_cpu_down` (`0x000b6a10`), `_ml_cpu_get_info` (`0x000b6a50`), `_ml_cpu_up` (`0x000b69d0`), `_ml_enable_cache_level` (`0x000b6af4`), `_ml_enable_nap` (`0x000b7498`), `_ml_get_bouncepool_info` (`0x000b6480`) |

---

## 3. Complete Platform & Bus Kext Matrix (`21` Top-Level + `16` `PlugIns` = `37` Total)

| Kext | Scope | `CFBundleIdentifier` | Version | `OSBundleRequired` | Slices | Binary Size |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `AppleFlashNVRAM` | Top-Level | `com.apple.driver.AppleFlashNVRAM` | `1.0.5` | `Root` | `ppc` | `48,096` B |
| `AppleGPIO` | Top-Level | `com.apple.driver.AppleGPIO` | `1.3.0d0` | `Root` | `ppc` | `44,152` B |
| `AppleHWSensor` | Top-Level | `com.apple.driver.AppleHWSensor` | `1.9d0` | `Safe Boot` | `i386,ppc` | `123,076` B |
| `AppleK2` | Top-Level | `com.apple.driver.AppleK2` | `1.7.2f1` | `Root` | `ppc` | `64,788` B |
| `AppleK2Driver` | Top-Level | `com.apple.driver.AppleK2Driver` | `1.7.2f1` | `Safe Boot` | `ppc` | `28,992` B |
| `AppleK2SATA` | Top-Level | `com.apple.driver.AppleK2SATA` | `1.0.4f2` | `Local-Root` | `ppc` | `53,532` B |
| `AppleK2SATARoot` | Top-Level | `com.apple.driver.AppleK2SATARoot` | `1.0.5b1` | `Local-Root` | `ppc` | `52,336` B |
| `AppleKauaiATA` | Top-Level | `com.apple.driver.AppleKauaiATA` | `1.2.1f4` | `Root` | `ppc` | `54,360` B |
| `AppleMPIC` | Top-Level | `com.apple.driver.AppleMPIC` | `1.5.3` | `Root` | `ppc` | `39,832` B |
| `AppleMacRISC4PE` | Top-Level | `com.apple.driver.AppleMacRISC4PE` | `2.0.4d9` | `Root` | `ppc` | `137,384` B |
| `AppleMacRiscPCI` | Top-Level | `com.apple.driver.AppleMacRiscPCI` | `3.4.0` | `Root` | `ppc` | `108,056` B |
| `AppleVIA` | Top-Level | `com.apple.driver.AppleVIA` | `1.5.1d1` | `Root` | `ppc` | `51,852` B |
| `IOI2CLM7x` | Top-Level | `com.apple.driver.IOI2CLM7x` | `1.9d0` | `Safe Boot` | `ppc` | `38,992` B |
| `IOI2CMaxim1631` | Top-Level | `com.apple.driver.IOI2CMaxim1631` | `1.9d0` | `Safe Boot` | `ppc` | `33,580` B |
| `IOI2CMaxim6690` | Top-Level | `com.apple.driver.IOI2CMaxim6690` | `1.9d0` | `Safe Boot` | `ppc` | `36,880` B |
| `IOI2CPulsar` | Top-Level | `com.apple.driver.IOI2CPulsar` | `1.5.2d0` | `Root` | `i386,ppc` | `141,316` B |
| `IOKeyLargo` | Top-Level | `com.apple.iokit.IOKeyLargo` | `1.7.2f1` | `Root` | `ppc` | `58,764` B |
| `IONetworkingFamily` | PlugIns Container | *(parent not extracted)* | `` | `` | `*(container)*` | — |
| `AppleBCM5701Ethernet` | PlugIn | `com.apple.iokit.AppleBCM5701Ethernet` | `2.2.3b1` | `Network-Root` | `i386,ppc` | `335,468` B |
| `IOPCIFamily` | Top-Level (flat) | `com.apple.iokit.IOPCIFamily` | `2.6` | `Root` | `i386,ppc` | `315,732` B |
| `IOPlatformPluginFamily` | Top-Level | `com.apple.driver.IOPlatformPluginFamily` | `3.4.0a17` | `Safe Boot` | `i386,ppc` | `312,676` B |
| `ACPI_SMC_PlatformPlugin` | PlugIn | `com.apple.driver.ACPI_SMC_PlatformPlugin` | `3.4.0a17` | `Safe Boot` | `i386` | `127,424` B |
| `PBG4_PlatformPlugin` | PlugIn | `com.apple.driver.PBG4_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `88,672` B |
| `PBG4_ThermalProfile` | PlugIn | `com.apple.driver.PBG4_ThermalProfile` | `3.4.0d0` | `Safe Boot` | `ppc` | `30,720` B |
| `PowerMac11_2_PlatformPlugin` | PlugIn | `com.apple.driver.PowerMac11_2_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `72,588` B |
| `PowerMac11_2_ThermalProfile` | PlugIn | `com.apple.driver.PowerMac11_2_ThermalProfile` | `3.4.0d0` | `Safe Boot` | `ppc` | `31,868` B |
| `PowerMac12_1_PlatformPlugin` | PlugIn | `com.apple.driver.PowerMac12_1_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `40,168` B |
| `PowerMac12_1_ThermalProfile` | PlugIn | `com.apple.driver.PowerMac12_1_ThermalProfile` | `3.4.0d0` | `Safe Boot` | `ppc` | `29,928` B |
| `PowerMac7_2_PlatformPlugin` | PlugIn | `com.apple.driver.PowerMac7_2_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `151,544` B |
| `PowerMac8_1_ThermalProfile` | PlugIn | `com.apple.driver.PowerMac8_1_ThermalProfile` | `3.4.0d0` | `Safe Boot` | `ppc` | `29,908` B |
| `PowerMac9_1_ThermalProfile` | PlugIn | `com.apple.driver.PowerMac9_1_ThermalProfile` | `3.4.0d0` | `Safe Boot` | `ppc` | `29,460` B |
| `RackMac3_1_PlatformPlugin` | PlugIn | `com.apple.driver.RackMac3_1_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `154,356` B |
| `SMU_Neo2_PlatformPlugin` | PlugIn | `com.apple.driver.SMU_Neo2_PlatformPlugin` | `3.4.0d0` | `Safe Boot` | `ppc` | `151,860` B |
| `Simple_PlatformPlugin` | PlugIn | `com.apple.driver.Simple_PlatformPlugin` | `3.4.0d0` | `` | `i386,ppc` | `65,064` B |
| `IOUSBFamily` | PlugIns Container | *(parent not extracted)* | `` | `` | `*(container)*` | — |
| `AppleUSBEHCI` | PlugIn | `com.apple.driver.AppleUSBEHCI` | `3.4.6` | `Root` | `ppc,i386` | `345,512` B |
| `AppleUSBOHCI` | PlugIn | `com.apple.driver.AppleUSBOHCI` | `3.4.6` | `Root` | `ppc,i386` | `224,028` B |

### 3.1 `IOKitPersonalities` Hardware Match Matrix

| Kext | Personality | `IOProviderClass` | `IONameMatch` | `IOPCIMatch` / `Primary` | `model` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `AppleFlashNVRAM` | `AMD` | `IOPlatformDevice` | `amd-0137` | `` | `` |
| `AppleFlashNVRAM` | `MicronSharp` | `IOPlatformDevice` | `micron-8999, micron-899D, sharp-B04B, sharp-B0ED, sharp-B0B0` | `` | `` |
| `AppleGPIO` | `AppleGPIO-IOI2C` | `IOI2CService` | `gpio` | `` | `` |
| `AppleGPIO` | `AppleI2CGPIO` | `I2CGPIODevice` | `gpio` | `` | `` |
| `AppleGPIO` | `AppleMacIOGPIO` | `MacIOGPIODevice` | `gpio` | `` | `` |
| `AppleHWSensor` | `ControlGPURange` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `ControlTypeALS` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `ControlTypeFanPWM` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `ControlTypeFanRPM` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `ControlTypeSlew` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeADC` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeALS` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeCurrent` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeDevicePower` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeFanSpeed` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeGPU` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypePower` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeTemp` | `IOService` | `` | `` | `` |
| `AppleHWSensor` | `SensorTypeVoltage` | `IOService` | `` | `` | `` |
| `AppleK2` | `AppleK2` | `IOPCIDevice` | `K2-KeyLargo, K2-Keylargo` | `` | `` |
| `AppleK2Driver` | `AppleK2Driver` | `AppleK2Device` | `i2s-a, i2s-b, i2s-c, fans, escc, escc-legacy` | `` | `` |
| `AppleK2SATA` | `AppleK2SATA` | `AppleK2SATADevice` | `` | `` | `` |
| `AppleK2SATARoot` | `AppleK2SATARoot` | `IOPCIDevice` | `k2-s-ata` | `` | `` |
| `AppleKauaiATA` | `AppleKauaiATA` | `IOPCIDevice` | `kauai-ata, K2-UATA, shasta-ata` | `` | `` |
| `AppleMPIC` | `Personality1` | `AppleMacIODevice` | `chrp,open-pic, open-pic` | `` | `` |
| `AppleMPIC` | `Personality2` | `IOPlatformDevice` | `chrp,open-pic, open-pic` | `` | `` |
| `AppleMacRISC4PE` | `MacRISC4CPU` | `IOPlatformDevice` | `` | `` | `` |
| `AppleMacRISC4PE` | `MacRISC4PE` | `IOPlatformExpertDevice` | `MacRISC4` | `` | `` |
| `AppleMacRISC4PE` | `U3` | `IOPlatformDevice` | `u3` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacDART` | `IOPlatformDevice` | `dart` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacRiscAGP` | `IOPlatformDevice` | `uni-north, u3-agp` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacRiscHT` | `IOPlatformDevice` | `u3-ht` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacRiscPCI` | `IOPlatformDevice` | `bandit, uni-north, u3` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacRiscPCIE` | `IOPlatformDevice` | `u4-pcie` | `` | `` |
| `AppleMacRiscPCI` | `AppleMacRiscVCI` | `IOPlatformDevice` | `chaos` | `` | `` |
| `AppleVIA` | `AppleVIA` | `AppleMacIODevice` | `via-pmu, via-cuda` | `` | `` |
| `IOI2CLM7x` | `IOI2CLM7x` | `IOI2CService` | `lm75, ds1775` | `` | `` |
| `IOI2CMaxim1631` | `IOI2CMaxim1631` | `IOI2CService` | `ds1631` | `` | `` |
| `IOI2CMaxim6690` | `IOI2CMaxim6690` | `IOI2CService` | `max6690` | `` | `` |
| `IOI2CPulsar` | `IOI2CPulsar` | `IOI2CService` | `smu-pulsar` | `` | `` |
| `AppleBCM5701Ethernet` | `PCI Matching` | `IOPCIDevice` | `pci106b,8, pci106b,9, pci106b,85, pci14e4,16a6, pci14e4,1648, pci14e4,165d, pci14e4,1696, pci14e4,165e, pci14e4,1659` | `` | `` |
| `IOPCIFamily` | `IOPCI2PCIBridge-Name` | `IOPCIDevice` | `pci-bridge` | `` | `` |
| `IOPCIFamily` | `IOPCI2PCIBridge-PCI` | `IOPCIDevice` | `` | `0x00261011` | `` |
| `IOPCIFamily` | `IOPCI2PCIBridge-i386` | `IOPCIDevice` | `` | `` | `` |
| `ACPI_SMC_PlatformPlugin` | `ACPI_SMC_PlatformPlugin` | `AppleACPICPU` | `` | `` | `` |
| `ACPI_SMC_PlatformPlugin` | `AppleSMCPDRC` | `IOPCIDevice` | `pci8086,27a0, pci8086,2a00` | `` | `` |
| `PBG4_PlatformPlugin` | `PBG4_PlatformPlugin` | `IOPlatformDevice` | `PBG4_PlatformPlugin` | `` | `` |
| `PBG4_ThermalProfile` | `PowerBook5_6_ThermalProfile` | `IOService` | `ThermalProfile_PowerBook5,6` | `` | `` |
| `PBG4_ThermalProfile` | `PowerBook5_7_ThermalProfile` | `IOService` | `ThermalProfile_PowerBook5,7` | `` | `` |
| `PBG4_ThermalProfile` | `PowerBook5_8_ThermalProfile` | `IOService` | `ThermalProfile_PowerBook5,8` | `` | `` |
| `PBG4_ThermalProfile` | `PowerBook5_9_ThermalProfile` | `IOService` | `ThermalProfile_PowerBook5,9` | `` | `` |
| `PowerMac11_2_PlatformPlugin` | `PowerMac11_2_PlatformPlugin` | `IOPlatformDevice` | `PowerMac11_2_PlatformPlugin` | `` | `` |
| `PowerMac11_2_ThermalProfile` | `PowerMac11_2_ThermalProfile` | `IOService` | `ThermalProfile_PowerMac11,2` | `` | `` |
| `PowerMac12_1_PlatformPlugin` | `PowerMac12_1_PlatformPlugin` | `IOPlatformDevice` | `PowerMac12_1_PlatformPlugin` | `` | `` |
| `PowerMac12_1_ThermalProfile` | `PowerMac12_1_ThermalProfile` | `IOService` | `ThermalProfile_PowerMac12,1` | `` | `` |
| `PowerMac7_2_PlatformPlugin` | `PowerMac7_2_PlatformPlugin` | `IOPlatformDevice` | `PowerMac7_2_PlatformPlugin` | `` | `` |
| `PowerMac8_1_ThermalProfile` | `PowerMac8_1_ThermalProfile` | `IOService` | `ThermalProfile_PowerMac8,1, ThermalProfile_PowerMac8,2` | `` | `` |
| `PowerMac9_1_ThermalProfile` | `PowerMac9_1_ThermalProfile` | `IOService` | `ThermalProfile_PowerMac9,1` | `` | `` |
| `RackMac3_1_PlatformPlugin` | `RackMac3_1_PlatformPlugin` | `IOPlatformDevice` | `RackMac3_1_PlatformPlugin` | `` | `` |
| `SMU_Neo2_PlatformPlugin` | `SMU_Neo2_PlatformPlugin` | `IOPlatformDevice` | `SMU_Neo2_PlatformPlugin` | `` | `` |
| `Simple_PlatformPlugin` | `Simple_PlatformPlugin` | `IOPlatformDevice` | `Simple_PlatformPlugin` | `` | `` |
| `AppleUSBEHCI` | `AppleUSBEHCI` | `IOPCIDevice` | `` | `` | `` |
| `AppleUSBEHCI` | `AppleUSBEHCI_OMI` | `IOPCIDevice` | `` | `` | `` |
| `AppleUSBOHCI` | `AppleUSBOHCI` | `IOPCIDevice` | `` | `` | `` |

### 3.2 Critical OS-Porting Kext Exported C++ Class & Method Symbols (`LC_SYMTAB`)

#### `AppleFlashNVRAM.kext` (`com.apple.driver.AppleFlashNVRAM` `1.0.5`)
- **Slices:** `ppc` | **Total Symbols:** `436` | **Defined External:** `65`
- **Exported C++ Classes:** `AppleFlashNVRAM` (`20`), `AppleFlashNVRAMAMD` (`16`), `AppleFlashNVRAMMicronSharp` (`16`)
  - `AppleFlashNVRAM` sample: `__ZN15AppleFlashNVRAM10gMetaClassE`, `__ZN15AppleFlashNVRAM10superClassE`, `__ZN15AppleFlashNVRAM12chrpCheckSumEPh`, `__ZN15AppleFlashNVRAM12readInternalEmPhm`, `__ZN15AppleFlashNVRAM12syncInternalEv`, `__ZN15AppleFlashNVRAM13writeInternalEmPhm`
  - `AppleFlashNVRAMAMD` sample: `__ZN18AppleFlashNVRAMAMD10eraseBlockEv`, `__ZN18AppleFlashNVRAMAMD10gMetaClassE`, `__ZN18AppleFlashNVRAMAMD10superClassE`, `__ZN18AppleFlashNVRAMAMD10writeBlockEPh`, `__ZN18AppleFlashNVRAMAMD16verifyEraseBlockEv`, `__ZN18AppleFlashNVRAMAMD16verifyWriteBlockEPh`
  - `AppleFlashNVRAMMicronSharp` sample: `__ZN26AppleFlashNVRAMMicronSharp10eraseBlockEv`, `__ZN26AppleFlashNVRAMMicronSharp10gMetaClassE`, `__ZN26AppleFlashNVRAMMicronSharp10superClassE`, `__ZN26AppleFlashNVRAMMicronSharp10writeBlockEPh`, `__ZN26AppleFlashNVRAMMicronSharp16verifyEraseBlockEv`, `__ZN26AppleFlashNVRAMMicronSharp16verifyWriteBlockEPh`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `AppleK2.kext` (`com.apple.driver.AppleK2` `1.7.2f1`)
- **Slices:** `ppc` | **Total Symbols:** `500` | **Defined External:** `67`
- **Exported C++ Classes:** `AppleK2` (`44`), `AppleK2Device` (`12`)
  - `AppleK2` sample: `__ZN7AppleK210PowerModemEb`, `__ZN7AppleK210gMetaClassE`, `__ZN7AppleK210processNubEP9IOService`, `__ZN7AppleK210superClassE`, `__ZN7AppleK211enableCellsEv`, `__ZN7AppleK211saveK2StateEv`
  - `AppleK2Device` sample: `__ZN13AppleK2Device10gMetaClassE`, `__ZN13AppleK2Device10superClassE`, `__ZN13AppleK2Device12getResourcesEv`, `__ZN13AppleK2Device9MetaClassC1Ev`, `__ZN13AppleK2Device9MetaClassC2Ev`, `__ZN13AppleK2Device9metaClassE`
- **Non-C++ Exports (sample):** `_gHostK2`, `_kmod_info`

#### `AppleK2SATA.kext` (`com.apple.driver.AppleK2SATA` `1.0.4f2`)
- **Slices:** `ppc` | **Total Symbols:** `521` | **Defined External:** `59`
- **Exported C++ Classes:** `AppleK2SATA` (`53`)
  - `AppleK2SATA` sample: `__ZN11AppleK2SATA10cleanUpBusEv`, `__ZN11AppleK2SATA10createNubsEv`, `__ZN11AppleK2SATA10gMetaClassE`, `__ZN11AppleK2SATA10superClassE`, `__ZN11AppleK2SATA11writePacketEv`, `__ZN11AppleK2SATA12checkTimeoutEv`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `AppleMPIC.kext` (`com.apple.driver.AppleMPIC` `1.5.3`)
- **Slices:** `ppc` | **Total Symbols:** `425` | **Defined External:** `33`
- **Exported C++ Classes:** `AppleMPICInterruptController` (`28`)
  - `AppleMPICInterruptController` sample: `__ZN28AppleMPICInterruptController10gMetaClassE`, `__ZN28AppleMPICInterruptController10initVectorElP17IOInterruptVector`, `__ZN28AppleMPICInterruptController10superClassE`, `__ZN28AppleMPICInterruptController11dispatchIPIEll`, `__ZN28AppleMPICInterruptController12enableVectorElP17IOInterruptVector`, `__ZN28AppleMPICInterruptController12getIPIVectorEl`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `AppleMacRISC4PE.kext` (`com.apple.driver.AppleMacRISC4PE` `2.0.4d9`)
- **Slices:** `ppc` | **Total Symbols:** `709` | **Defined External:** `131`
- **Exported C++ Classes:** `AppleU3` (`34`), `IOPMSlotsMacRISC4` (`16`), `IOPMUSBMacRISC4` (`16`), `MacRISC4CPU` (`22`), `MacRISC4PE` (`18`)
  - `AppleU3` sample: `__ZN7AppleU310gMetaClassE`, `__ZN7AppleU310superClassE`, `__ZN7AppleU311eccNotifierEPv`, `__ZN7AppleU311readUniNRegEm`, `__ZN7AppleU312writeUniNRegEmm`, `__ZN7AppleU313setupDARTExcpEv`
  - `IOPMSlotsMacRISC4` sample: `__ZN17IOPMSlotsMacRISC410gMetaClassE`, `__ZN17IOPMSlotsMacRISC410getD3powerEP11IOPCIDeviceh`, `__ZN17IOPMSlotsMacRISC410superClassE`, `__ZN17IOPMSlotsMacRISC416probePCIhardwareEP11IOPCIDevicePbPm`, `__ZN17IOPMSlotsMacRISC419dataRegisterPresentEP11IOPCIDeviceh`, `__ZN17IOPMSlotsMacRISC421determineSleepSupportEv`
  - `IOPMUSBMacRISC4` sample: `__ZN15IOPMUSBMacRISC410gMetaClassE`, `__ZN15IOPMUSBMacRISC410superClassE`, `__ZN15IOPMUSBMacRISC413setPowerStateElP9IOService`, `__ZN15IOPMUSBMacRISC424powerStateForDomainStateEm`, `__ZN15IOPMUSBMacRISC427maxCapabilityForDomainStateEm`, `__ZN15IOPMUSBMacRISC431initialPowerStateForDomainStateEm`
  - `MacRISC4CPU` sample: `__ZN11MacRISC4CPU10gMetaClassE`, `__ZN11MacRISC4CPU10getCPUNameEv`, `__ZN11MacRISC4CPU10ipiHandlerEPvS0_i`, `__ZN11MacRISC4CPU10quiesceCPUEv`, `__ZN11MacRISC4CPU10superClassE`, `__ZN11MacRISC4CPU11sIPIHandlerEP8OSObjectPvP9IOServicei`
- **Non-C++ Exports (sample):** `_SyndromeTable`, `_U3H_CorrectedECCBitSyndromes`, `_kmod_info`

#### `AppleMacRiscPCI.kext` (`com.apple.driver.AppleMacRiscPCI` `3.4.0`)
- **Slices:** `ppc` | **Total Symbols:** `665` | **Defined External:** `157`
- **Exported C++ Classes:** `AppleDART` (`24`), `AppleMacRiscAGP` (`24`), `AppleMacRiscHT` (`22`), `AppleMacRiscPCI` (`24`), `AppleMacRiscPCIE` (`25`), `AppleMacRiscVCI` (`13`)
  - `AppleDART` sample: `__ZN9AppleDART10gMetaClassE`, `__ZN9AppleDART10iovmInsertEjmP13upl_page_infom`, `__ZN9AppleDART10iovmInsertEjmPjm`, `__ZN9AppleDART10iovmInsertEjmj`, `__ZN9AppleDART10superClassE`, `__ZN9AppleDART12initHardwareEP9IOService`
  - `AppleMacRiscAGP` sample: `__ZN15AppleMacRiscAGP10gMetaClassE`, `__ZN15AppleMacRiscAGP10superClassE`, `__ZN15AppleMacRiscAGP11getAGPSpaceEP11IOAGPDevicePmS2_`, `__ZN15AppleMacRiscAGP12getAGPStatusEP11IOAGPDevicem`, `__ZN15AppleMacRiscAGP12setAGPEnableEP11IOAGPDevicebm`, `__ZN15AppleMacRiscAGP14createAGPSpaceEP11IOAGPDevicemPmS2_`
  - `AppleMacRiscHT` sample: `__ZN14AppleMacRiscHT10gMetaClassE`, `__ZN14AppleMacRiscHT10superClassE`, `__ZN14AppleMacRiscHT11configRead8E17IOPCIAddressSpaceh`, `__ZN14AppleMacRiscHT12configRead16E17IOPCIAddressSpaceh`, `__ZN14AppleMacRiscHT12configRead32E17IOPCIAddressSpaceh`, `__ZN14AppleMacRiscHT12configWrite8E17IOPCIAddressSpacehh`
  - `AppleMacRiscPCI` sample: `__ZN15AppleMacRiscPCI10gMetaClassE`, `__ZN15AppleMacRiscPCI10lastBusNumEv`, `__ZN15AppleMacRiscPCI10superClassE`, `__ZN15AppleMacRiscPCI11configRead8E17IOPCIAddressSpaceh`, `__ZN15AppleMacRiscPCI11firstBusNumEv`, `__ZN15AppleMacRiscPCI12configRead16E17IOPCIAddressSpaceh`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `IOI2CPulsar.kext` (`com.apple.driver.IOI2CPulsar` `1.5.2d0`)
- **Slices:** `i386, ppc` | **Total Symbols:** `534` | **Defined External:** `69`
- **Exported C++ Classes:** `IOI2CPulsar` (`41`), `IOI2CPulsarClient` (`19`)
  - `IOI2CPulsar` sample: `__ZN11IOI2CPulsar10accessSRAMEbh`, `__ZN11IOI2CPulsar10gMetaClassE`, `__ZN11IOI2CPulsar10getKprintfEP9regStructPm`, `__ZN11IOI2CPulsar10getVersionEP9regStructPm`, `__ZN11IOI2CPulsar10loadTablesEv`, `__ZN11IOI2CPulsar10setKprintfEh`
  - `IOI2CPulsarClient` sample: `__ZN17IOI2CPulsarClient10clientDiedEv`, `__ZN17IOI2CPulsarClient10gMetaClassE`, `__ZN17IOI2CPulsarClient10superClassE`, `__ZN17IOI2CPulsarClient11clientCloseEv`, `__ZN17IOI2CPulsarClient12initWithTaskEP4taskPvm`, `__ZN17IOI2CPulsarClient26getTargetAndMethodForIndexEPP9IOServicem`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `AppleBCM5701Ethernet.kext` (`com.apple.iokit.AppleBCM5701Ethernet` `2.2.3b1`)
- **Slices:** `i386, ppc` | **Total Symbols:** `778` | **Defined External:** `88`
- **Exported C++ Classes:** `BCM5701Enet` (`54`), `BCM5701UserClient` (`18`)
  - `BCM5701Enet` sample: `__ZN11BCM5701Enet10fOnOffLockE`, `__ZN11BCM5701Enet10gMetaClassE`, `__ZN11BCM5701Enet10superClassE`, `__ZN11BCM5701Enet12selectMediumEPK15IONetworkMedium`, `__ZN11BCM5701Enet13GetStatisticsEP19Combined_StatisticsPm`, `__ZN11BCM5701Enet13newUserClientEP4taskPvmPP12IOUserClient`
  - `BCM5701UserClient` sample: `__ZN17BCM5701UserClient10clientDiedEv`, `__ZN17BCM5701UserClient10gMetaClassE`, `__ZN17BCM5701UserClient10superClassE`, `__ZN17BCM5701UserClient11clientCloseEv`, `__ZN17BCM5701UserClient13connectClientEP12IOUserClient`, `__ZN17BCM5701UserClient25getExternalMethodForIndexEm`
- **Non-C++ Exports (sample):** `_kmod_info`

#### `PowerMac11_2_PlatformPlugin.kext` (`com.apple.driver.PowerMac11_2_PlatformPlugin` `3.4.0d0`)
- **Slices:** `ppc` | **Total Symbols:** `338` | **Defined External:** `127`
- **Exported C++ Classes:** `IOGroupVirtualControl` (`28`), `PowerMac11_2_CPUPowerSensor` (`18`), `PowerMac11_2_CPUsCtrlLoop` (`32`), `PowerMac11_2_SlewCtrlLoop` (`27`)
  - `IOGroupVirtualControl` sample: `__ZN21IOGroupVirtualControl10gMetaClassE`, `__ZN21IOGroupVirtualControl10superClassE`, `__ZN21IOGroupVirtualControl12addExaustFanEP17IOPlatformControl`, `__ZN21IOGroupVirtualControl12addIntakeFanEP17IOPlatformControl`, `__ZN21IOGroupVirtualControl14getTargetValueEPP18IOPlatformCtrlLoop`, `__ZN21IOGroupVirtualControl14isGroupManagedEv`
  - `PowerMac11_2_CPUPowerSensor` sample: `__ZN27PowerMac11_2_CPUPowerSensor10gMetaClassE`, `__ZN27PowerMac11_2_CPUPowerSensor10superClassE`, `__ZN27PowerMac11_2_CPUPowerSensor12isRegisteredEv`, `__ZN27PowerMac11_2_CPUPowerSensor14registerDriverEP9IOServicePK12OSDictionaryb`, `__ZN27PowerMac11_2_CPUPowerSensor17fetchCurrentValueEv`, `__ZN27PowerMac11_2_CPUPowerSensor17sendPollingPeriodEP8OSNumber`
  - `PowerMac11_2_CPUsCtrlLoop` sample: `__ZN25PowerMac11_2_CPUsCtrlLoop10gMetaClassE`, `__ZN25PowerMac11_2_CPUsCtrlLoop10getSubDataEP6OSDatamm`, `__ZN25PowerMac11_2_CPUsCtrlLoop10superClassE`, `__ZN25PowerMac11_2_CPUsCtrlLoop13getPIDDatasetEPK12OSDictionaryhh`, `__ZN25PowerMac11_2_CPUsCtrlLoop13numberOfCoresEv`, `__ZN25PowerMac11_2_CPUsCtrlLoop13sendNewTargetEm`
  - `PowerMac11_2_SlewCtrlLoop` sample: `__ZN25PowerMac11_2_SlewCtrlLoop10gMetaClassE`, `__ZN25PowerMac11_2_SlewCtrlLoop10superClassE`, `__ZN25PowerMac11_2_SlewCtrlLoop12setupSlewingEv`, `__ZN25PowerMac11_2_SlewCtrlLoop14adjustControlsEv`, `__ZN25PowerMac11_2_SlewCtrlLoop15setInitialStateEv`, `__ZN25PowerMac11_2_SlewCtrlLoop15updateMetaStateEv`
- **Non-C++ Exports (sample):** `_gCore0AlternateDataOnlyForTesting`, `_gCore1AlternateDataOnlyForTesting`, `_kmod_info`

---

## 4. Dual-Boot Disk & Runtime Readiness (`quad_osx_disk_and_kextstat.txt`)

| Property | Value |
| :--- | :--- |
| `hw.model` | `PowerMac11,2` |
| `hw.ncpu` | `4` |
| `hw.memsize` | `536870912` |
| `hw.cpufrequency` | `2500000000` |
| `hw.busfrequency` | `1250000000` |
| Loaded Kexts (`kextstat`) | `97` |

### Partition Layout (`diskutil list`)

- **`/dev/disk0`:**
  - `0:     Apple_partition_scheme                        *1.7 Ti     disk0`
  - `1:        Apple_partition_map                         31.5 Ki    disk0s1`
  - `2:                  Apple_HFS G5Quad                  1.7 Ti     disk0s3`
- **`/dev/disk1`:**
  - `0:     Apple_partition_scheme                        *4.4 Gi     disk1`
  - `1:        Apple_partition_map                         7.5 Ki     disk1s1`
  - `2:                  Apple_HFS burn                    4.4 Gi     disk1s2`

### Mounted Space (`df -h`)

| Filesystem | Size | Used | Avail | Capacity | Mounted On |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/dev/disk0s3` | `1.7Ti` | `7.9Gi` | `1.7Ti` | `1%` | `/` |
| `/dev/disk1s2` | `4.4Gi` | `4.2Gi` | `150Mi` | `97%` | `/Volumes/burn` |
