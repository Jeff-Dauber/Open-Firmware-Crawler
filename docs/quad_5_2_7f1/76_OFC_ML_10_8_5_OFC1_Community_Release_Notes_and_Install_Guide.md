# 76 — `OFC-ML-PPC-10.8.5-OFC1` (`Build 12F45-OFC1`) Community Release Notes, Packaging Checklist & Install Guide

**Community README:** `captures/ml_ppc_ofc1_build/COMMUNITY_README_OFC_ML_10_8_5_OFC1.md`  
**Image:** `OFC-ML-PPC-10.8.5-OFC1.dmg` (local repo root, **git-ignored** via `*.dmg`; base: `ML-PPC-alpha-r3c.dmg`, `UDZO` `asr imagescan` `$9418CABF`)  
**Size:** `5,578,031,185` bytes (`5.19 GiB`) | **MD5:** `17e5459347af0f279976105fe547c13b` | **SHA-256:** `9dc1052fea5f8d70b58cec132f4bafcf9137755a7a436f3fd725572339a8c9e0`  
**Manifest:** `captures/ml_ppc_ofc1_build/community_dmg_manifest.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Turns Internal `PowerMac11,2` Fixes Into a Clean, Distributable Community Image (`12F45-OFC1`):**  
   Packages every verified `OFC` stability fix — the `mach_kernel` `sAutounloadEnabled=0` / `sUnloadEnabled=0` panic cure (`PC=0x003CF63C`), adaptive `IOPMSetAggressiveness(fb, 5, val)` thermal guard (`78 °C -> 1.25 GHz`, `63 °C -> 2.50 GHz`), `4` quarantined first-boot CPU-storm LaunchDaemons, and `reroute` `128 B` cache-line hardening — into a **DHCP-clean image** with zero lab IPs, zero baked SSH keys, and zero optical beacon scripts.
2. **Documents the Critical Open Firmware `3.x` `BootX` `boot-args` Gotcha:**  
   Because Apple's Open Firmware `3.x` `BootX` reads **`/options/boot-args`** from NVRAM and **ignores** `Kernel Flags` inside `com.apple.Boot.plist`, the community release explicitly instructs G5 Quad/Dual-Core users to run `sudo nvram boot-args="-v fn=1"` (or `setenv boot-args -v fn=1` at `0 >`).

---

## 1. Complete Changelog Summary (`alpha-r3c` → `12F45-OFC1`)

| Area | Change in `12F45-OFC1` | Backup / Override |
| :--- | :--- | :--- |
| **`mach_kernel`** | `sAutounloadEnabled = 0` (`0x546BFC`) + `sUnloadEnabled = 0` (`0x546CA8`), curing `PC=0x003CF63C` `IOKitDiagnostics`/`ioreg` panic | `/mach_kernel.ofc_orig` |
| **Thermal Guard** | Adaptive `IOKit` `IOPMSetAggressiveness(fb, 5, val)` (`78 °C -> 1.25 GHz`, `63 °C -> 2.50 GHz`) | `/etc/ofc_lock_125ghz` (optional lock) |
| **First-Boot Daemons** | `4` CPU-storm LaunchDaemons moved aside + `/.metadata_never_index` | `/Library/OFC_Quarantine_10_8_5_Daemons/` |
| **`reroute` (`PPC970MP`)** | `REROUTE_GL_NO_DCBZ=1`, `REROUTE_CAREFUL=7`, `X64_PCACHE_SYNC=1`, `CI_DEFAULT_OPENCL_USAGE=0` | `/usr/libexec/reroute/environment` |
| **Wi-Fi (`BCM43xx`)** | Preserves native `IO80211Family.kext` (`216.1`), `AppleAirPortBrcm4311.kext`, `AirPort.menu` (`AirPortAtheros.kext` noted `i386`-only) | Native `/S/L/E` |
| **Networking / SSH** | `ssh.plist` enabled on clean DHCP (`0` lab IPs, `0` baked SSH keys, `0` optical beacon) | Standard DHCP |
| **Boot Args** | `com.apple.Boot.plist`: `-v fn=1 wcte=1 keepsyms=1` + explicit `nvram boot-args="-v fn=1"` for OF `3.x` `BootX` | `/options/boot-args` |

---

## 2. Reusable Packaging Training Case (`SFT` / `DPO`)


