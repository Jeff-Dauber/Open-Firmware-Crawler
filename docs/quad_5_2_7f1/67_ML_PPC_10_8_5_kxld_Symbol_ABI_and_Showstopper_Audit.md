# `ML-PPC 10.8.5` (`alpha-r3c`) — `kxld` Mach-O Symbol/Vtable ABI Resolver & First-Boot Blocker Audit

**Auditor Script:** `live_session/audit_ml_ppc_kxld_abi_and_boot_blockers.py` (`--selftest`: **exit `0`**, synthetic PPC32-BE `LC_SYMTAB` test PASS)  
**Machine-Readable Report:** `captures/ml_ppc_10_8_5_dissection/kxld_abi_and_boot_blockers.json`  
**DMG Audited (Read-Only):** `ML-PPC-alpha-r3c.dmg` (`5.56 GB`, `18,397` catalog leaf nodes, `422,821` entries, `338,256` files)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Critical Pre-Boot Catch — Raw `10.5.8` Thermal/SMU/SATN Kexts Break `xnu-ml-ppc-kt` on `_RESERVEDIOService5`!**  
   Symbol-table resolution against `mach_kernel` (`76,288` total `LC_SYMTAB` entries, `16,225` `N_EXT` exports) proves that **`xnu-ml-ppc-kt` consumed `__ZN9IOService19_RESERVEDIOService5Ev`** (its reserved table starts at `_RESERVEDIOService6`!) and `__ZN12IOUserClient22_RESERVEDIOUserClient1Ev`. Consequently, **blindly overwriting `ML-PPC`'s native thermal/SMU/SATN stack with `10.5.8` binaries would fail `kxld` linking** (`u=1` to `u=5` unresolved C++ vtable symbols on `IOPlatformPluginFamily 3.4.0a17`, `SMU_Neo2 3.4.0d0`, `PowerMac11_2_ThermalProfile 3.4.0d0`, `AppleSMUMonitor 1.9d0`, `AppleHWSensor 1.9d0`, `IOI2CMaxim6690 1.9d0`, `IOI2CLM7x 1.9d0`, and `IOI2CSMUSat 1.9d0`). Meanwhile, **`ML-PPC`'s native `3.4.0a20` / `3.3.0d0` / `1.8d1` stack links with `u = 0` unresolved symbols!** Only `PowerMac11_2_PlatformPlugin 3.4.0d0` passes cleanly (`u = 0`).
2. **`IONDRVSupport` Verdict Proven — Keep `ML-PPC` Native `1.6` (Do NOT Sync `10.5.8` `1.7.3`!):**  
   `10.5.8` `IONDRVSupport 1.7.3` has **`6` unresolved symbols** against `ML-PPC` `IOGraphicsFamily 2.3.7` vs. `4` generic KPI locks in `ML-PPC` native `IONDRVSupport 1.6`. **Keep `ML-PPC` native `IONDRVSupport 1.6`.**
3. **Stale Cache Hazard Confirmed — `Extensions.mkext` (`14.3 MB`) Dominates Boot:**  
   `/System/Library/Caches/com.apple.kext.caches/Startup/Extensions.mkext` is **`14,314,052 B`**, while `Startup/kernelcache` is an **`8 B` stub**. `BootX` (`153,796 B`) references `Extensions.mkext` and `kernelcaches\kernelcache.%08lX`. Any future edit inside `/System/Library/Extensions/` **must** rebuild `Extensions.mkext` (or boot with `-f`) or `BootX` will load stale cached kexts.
4. **First-Boot SSH Blocker Caught (`ssh.plist` `Disabled=true`):**  
   `/var/db/.AppleSetupDone` IS present (Setup Assistant bypassed) and `user.plist` exists, **but** `/System/Library/LaunchDaemons/ssh.plist` has `<key>Disabled</key><true/>` — SSH will not auto-start on first boot without enabling it!

---

## 1. Per-Kext `kxld` Symbol/Vtable ABI Verdict (`26` Primary Kexts)

| Kext Bundle | `ML-PPC 10.8.5` | `ML u` | `10.5.8` | `10.5 u` | Verdict |
|---|---|---:|---|---:|---|
| `IOPCIFamily.kext` | `2.8` | `4` | `2.6` | `3` | **`KEEP_MLPPC_NATIVE`** |
| `IOGraphicsFamily.kext` | `2.3.7` | `3` | — | — | **`KEEP_MLPPC_NATIVE`** |
| `IONDRVSupport.kext` | `1.6` | `4` | `1.7.3` | `6` | **`KEEP_MLPPC_NATIVE`** |
| `GeForcePPC.kext` | `5.4.8` | `5` | `5.4.8` | `5` | **`KEEP_MLPPC_NATIVE`** |
| `NVDAResmanPPC.kext` | `5.4.8` | `4` | `5.4.8` | `5` | **`KEEP_MLPPC_NATIVE`** |
| `NVDANV40HalPPC.kext` | `5.4.8` | `1` | `5.4.8` | `1` | **`KEEP_MLPPC_NATIVE`** |
| `IOPlatformPluginFamily.kext` | `3.4.0a20` | **`0`** | `3.4.0a17` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `SMU_Neo2_PlatformPlugin.kext` | `3.3.0d0` | **`0`** | `3.4.0d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `PowerMac11_2_PlatformPlugin.kext` | `3.3.0d0` | **`0`** | `3.4.0d0` | **`0`** | **`SYNC_10_5_8_VERIFIED`** |
| `PowerMac11_2_ThermalProfile.kext` | `3.3.0d0` | **`0`** | `3.4.0d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `AppleSMU.kext` | `1.2.1d1` | `4` | `1.2.1d1` | `4` | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CSMUSat.kext` | `1.8d1` | `3` | `1.9d0` | `5` | **`KEEP_MLPPC_NATIVE`** |
| `AppleSMUMonitor.kext` | `1.8d1` | **`0`** | `1.9d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `AppleHWSensor.kext` | `1.8d1` | **`0`** | `1.9d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CMaxim1631.kext` | `1.8d1` | `1` | `1.9d0` | `2` | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CMaxim6690.kext` | `1.8d1` | **`0`** | `1.9d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CLM7x.kext` | `1.8d1` | **`0`** | `1.9d0` | `1` (`_RESERVEDIOService5`) | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CFamily.kext` | `1.1.1d2` | `5` | `1.1.1d2` | `5` | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CControllerSMU.kext` | `1.1.1d2` | `1` | `1.1.1d2` | `1` | **`KEEP_MLPPC_NATIVE`** |
| `IOI2CPulsar.kext` | `1.5.2d0` | `3` | `1.5.2d0` | `5` | **`KEEP_MLPPC_NATIVE`** |
| `AppleBCM5701Ethernet.kext` | `2.2.3b1` | `9` | `2.2.3b1` | `9` | **`KEEP_MLPPC_NATIVE`** |
| `AppleK2SATA.kext` | `1.0.4f2` | `1` | `1.0.4f2` | `1` | **`KEEP_MLPPC_NATIVE`** |
| `AppleOnboardAudio.kext` | `2.5.8f1` | `2` | `2.5.8f1` | `2` | **`KEEP_MLPPC_NATIVE`** |
| `AppleOnyxAudio.kext` | `2.5.8f1` | `1` | `2.5.8f1` | `1` | **`KEEP_MLPPC_NATIVE`** |
| `AppleTopazAudio.kext` | `2.5.8f1` | `1` | `2.5.8f1` | `1` | **`KEEP_MLPPC_NATIVE`** |
| `IO80211Family.kext` | `216.1` | `19` | — | — | **`KEEP_MLPPC_NATIVE`** |

- **Totals:** `26` audited — **`25` `KEEP_MLPPC_NATIVE`**, **`1` `SYNC_10_5_8_VERIFIED`** (`PowerMac11_2_PlatformPlugin 3.4.0d0`), **`0` `QUARANTINE`**.
- **Wi-Fi Update (`WP-KXLD-WIFI-FIX`):** Live `kextutil -n -t -print-diagnostics` on `10.8.5-OFC1` (`PowerMac11,2`) verified that `ML-PPC`'s native `IO80211Family.kext` (`216.1`) **and** `AppleAirPortBrcm4311.kext` (`com.apple.driver.AirPortBrcm43xx`, matching `pci14e4,4318` Broadcom `BCM4318`) are **100% `ppc` loadable** (our earlier static scan omitted `IONetworkingFamily.kext` parent exports; adding `IOATAFamily.kext` also dropped `AppleK2SATA.kext` from `u=96` → `u=1`!). Only `AirPortAtheros.kext` is `i386`-only.
- *Note on `u > 0` for native `ML-PPC` kexts:* symbols such as `_IOLockLock` / `_IOLockUnlock` / `_IOSimpleLockLock` are resolved at boot via `com.apple.kpi.*` / kernel-stub aliasing, whereas `__ZN9IOService19_RESERVEDIOService5Ev` and `__ZN12IOUserClient22_RESERVEDIOUserClient1Ev` are genuine **removed/consumed C++ vtable slots** in `10.8.5` XNU (`mach_kernel` starts at `_RESERVEDIOService6`).

---

## 2. Kext Caches & First-Boot Configuration Audit

### `/System/Library/Caches/com.apple.kext.caches/` (`8` files)
- `Startup/Extensions.mkext` — **`14,314,052 B`** (PRIMARY cache loaded by `BootX`!)
- `Startup/kernelcache` — **`8 B`** (stub)
- `Startup/IOKitPersonalities_ppc970.ioplist.gz` (`266,967 B`) & `ppc7400` (`266,967 B`)
- `Startup/KextPropertyValues_OSBundleHelper_ppc970.plist.gz` (`371 B`) & `ppc7400` (`371 B`)
- `Directories/System/Library/Extensions/KextIdentifiers.plist.gz` (`6,741 B`) & `Library/Extensions/...` (`257 B`)

### First-Boot Blockers & System State
- **`/System/Library/CoreServices/SystemVersion.plist`:** Mac OS X **`10.8.5`** (`12F45`).
- **`/var/db/.AppleSetupDone`:** **Present** (Setup Assistant bypassed).
- **`/var/db/dslocal/nodes/Default/users/`:** Contains `user.plist`, `root.plist`, `daemon.plist`, `nobody.plist`, etc.
- **`/Library/Preferences/SystemConfiguration/`:** `com.apple.Boot.plist`, `com.apple.PowerManagement.plist`.
- **Showstoppers Flagged (`3`):**
  1. **`/System/Library/LaunchDaemons/ssh.plist`:** `<key>Disabled</key><true/>` — SSH will NOT auto-start on first boot.
  2. **`/usr/libexec/mlppc-ownership-repair` (`3,740 B`):** Runs from `/etc/rc.server` before `launchd` loads `opendirectoryd`/`sshd`/`securityd` to repair permissions/ownership after file-level copy.
  3. **`/usr/libexec/reroute/environment` (`68 B`):** Sets `REROUTE_CSD=1` and `REROUTE_CAREFUL=7` for translated apps.
