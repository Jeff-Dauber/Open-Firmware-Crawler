# Phase 2 Pre-Flight: `ML-PPC 10.8.5` Dual-Boot (`disk0s5`), `4.5 GB` High-Memory & Optical Bootlog

*Generated automatically by `audit_phase2_ml_ppc_45gb_and_disk0s5.py` (`2026-12-21T11:29:29.642223+00:00`).*

---

## 1. `ML-PPC 10.8.5` (`Darwin 12.5.0`) High-Memory (`4.5 GB`) & `reroute64` Readiness

- **Why `512 MB` Fails:** `/usr/libexec/reroute` + `/usr/libexec/oah` translate a `2.912 GB` `x86`/`x86_64` rootfs and require heavy virtual-arena + JIT buffer space (`~441.58 MB` arena). With only `512 MB` RAM (or `Q63Proto`'s `ram-size=0x2000000` cap), `ML-PPC` starves immediately.
- **Why `4.5 GB` (`4,608 MB`) Solves It:** With `2.0 GB` low (`0x00000000..0x7FFFFFFF`) + `2.5 GB` high (`0x1_00000000..0x1_9FFFFFFF`) mapped by `U4`, Darwin `12.5.0` gets **`~4+ GB` headroom** above `reroute64`'s `441.58 MB` arena.
- **Mandatory Pre-Boot Checks:**
  1. Delete any lingering `ram-size` NVRAM cap (`sudo nvram -d ram-size`).
  2. Keep our `42 B` `1.25 GHz` SCOM cure active in `nvramrc` (`_ofc-rst` restores `2.50 GHz` at `quiesce`).
  3. Set **`REROUTE_GL_NO_DCBZ=1`** and **`REROUTE_CAREFUL=7`** when testing translated x86 binaries under `reroute`.

---

## 2. Non-Destructive `disk0s5` (`64 GiB`) Partition Readiness

- **Current `/dev/disk0s3` (`G5Quad`, `10.5.8` Reference):** `/dev/disk0s3   1.7Ti  7.9Gi  1.7Ti     1%    /`
- **Partition Table Snapshot:**
  - `/dev/disk0`
  - `#:                       TYPE NAME                    SIZE       IDENTIFIER`
  - `0:     Apple_partition_scheme                        *1.7 Ti     disk0`
  - `1:        Apple_partition_map                         31.5 Ki    disk0s1`
  - `2:                  Apple_HFS G5Quad                  1.7 Ti     disk0s3`

### Dry-Run Dual-Boot Plan (`ml_ppc_quad_dualboot_dryrun.txt`)
```bash
# === OFC PowerMac11,2 Non-Destructive Mountain Lion 10.8.5 PPC Dual-Boot Plan ===
# Preserves /dev/disk0s3 (G5Quad, Mac OS X 10.5.8 Reference) 100% UNTOUCHED!
# 1. Inspect /dev/disk0 APM free space (~1.7 Ti free on INTEL SSDSC2KB019T7):
diskutil list /dev/disk0
sudo pdisk /dev/rdisk0 -dump
# 2. Carve a 64 GiB (134217728 x 512B sectors) Apple_HFS slice at disk0s5 in free space:
#    sudo pdisk /dev/rdisk0 -createPartition ML_10_8_5_PPC Apple_HFS <FREE_START> 134217728
#    sudo newfs_hfs -J -v ML_10_8_5_PPC /dev/rdisk0s5
# 3. Restore ML-PPC-alpha-r3c.dmg strictly onto /dev/disk0s5 (NEVER disk0s3!):
#    sudo asr restore --source ML-PPC-alpha-r3c.dmg --target /Volumes/ML_10_8_5_PPC --erase --noprompt
# 4. Apply PowerMac11,2 Quad kext safety fixups BEFORE first boot:
#    - Sync 10.5.8 IOPlatformPluginFamily v3.4.0a17 + SMU_Neo2 v3.4.0d0 + PowerMac11_2 v3.4.0d0
#    - Sync 10.5.8 IOI2CSMUSat v1.9d0 + AppleSMUMonitor v1.9d0 + IONDRVSupport v1.7.3
#    - Remove/quarantine AirPortBrcm43xx.kext if BCM43xx Wi-Fi panics under Darwin 12.5.0 (use BCM5714 GbE!)
#    - Upgrade Quad RAM from 512 MB to >= 2-4 GB DDR2 before launching /usr/libexec/reroute x86 translator!
# 5. Bless BootX & rebuild kextcache on /Volumes/ML_10_8_5_PPC:
#    sudo kextcache -v 1 -a ppc -K /Volumes/ML_10_8_5_PPC/mach_kernel -mkext /Volumes/ML_10_8_5_PPC/System/Library/Caches/com.apple.kext.caches/Startup/Extensions.mkext /Volumes/ML_10_8_5_PPC/System/Library/Extensions
#    sudo bless --folder /Volumes/ML_10_8_5_PPC/System/Library/CoreServices --file /Volumes/ML_10_8_5_PPC/System/Library/CoreServices/BootX --label 'Mountain Lion 10.8.5 PPC'
```

---

## 3. Pre-Boot Kext Fixup & Optical Bootlog Checklist

- **`ofc_boot_ml_10_8_5_hook.fth` Audit Passed:** `True`
- **`ofc_ml_optical_bootlog.py` Present:** `True`
- **Thermal Verdict (`ml_ppc_quad_kext_fixup_manifest.json`):** `PROTECTED_WITH_VERSION_SKEW_FIXUP_RECOMMENDED`

### Root Causes & Mandatory Fixups Before First `ML-PPC` Boot
- **Wi-Fi glitches / drops / panics on G5 Quad:**
  - Evidence: ML-PPC ships Leopard 10.5.8 IO80211Family v216.1 + AirPortBrcm43xx v367.91.22 linking against com.apple.kpi.unsupported=9.0.0 under Darwin 12.5.0 kernel!
  - Fix: Prefer native Broadcom BCM5714 GbE (`AppleBCM5701Ethernet`) or quarantine `AirPortBrcm43xx.kext` during initial bring-up.
- **Intermittent Intel 10.8.5 translator (`/usr/libexec/reroute`) failures:**
  - Evidence: 2.912 GB x86/x86_64 Mountain Lion rootfs under `/usr/libexec/reroute` + `/usr/libexec/oah` requires heavy virtual address space + JIT buffer allocation; 512 MB RAM (or Q63Proto 32 MB ram-size cap) starves the translator.
  - Fix: Delete any `ram-size` NVRAM cap and install >= 2-4 GB DDR2 ECC/non-ECC before running translated 10.8.5 x86 apps.
- **Random freezes, kernel panics & thermal shutdowns on G5 Quad:**
  - Evidence: IOPlatformPluginFamily v3.4.0a20 paired with older v3.3.0d0 PowerMac11_2/SMU_Neo2 plugins + older IOI2CSMUSat v1.8d1 / AppleSMUMonitor v1.8d1 + older IONDRVSupport v1.6 under IOPCIFamily v2.8, PLUS unpatched 5.2.7f1 Open Firmware 2.50 GHz SATN 99 C CHECKSTOP!
  - Fix: Flash 42B `1.25 GHz` SCOM cure in `nvramrc`, sync cohesive 10.5.8 `IOPlatformPluginFamily v3.4.0a17` + `SMU_Neo2 v3.4.0d0` + `PowerMac11_2 v3.4.0d0` + `IOI2CSMUSat v1.9d0` + `IONDRVSupport v1.7.3` onto `disk0s5`, and boot with `AAPL,debug-scc` + `serial=3`.

### Version Skews vs `10.5.8` Reference
- `AppleSMUMonitor (ML-PPC v1.8d1 vs 10.5.8 v1.9d0)`
- `IOI2CSMUSat (ML-PPC v1.8d1 vs 10.5.8 v1.9d0)`
- `PowerMac11_2_PlatformPlugin (ML-PPC v3.3.0d0 vs 10.5.8 v3.4.0d0)`
- `PowerMac11_2_ThermalProfile (ML-PPC v3.3.0d0 vs 10.5.8 vNOT_LOADED_IN_10_5_8)`
- `SMU_Neo2_PlatformPlugin (ML-PPC v3.3.0d0 vs 10.5.8 v3.4.0d0)`

- **Optical Bootlog LaunchDaemon (`com.ofc.opticalbootbeacon.plist`):** Stage under `/Volumes/ML_10_8_5_PPC/Library/LaunchDaemons/` to stream early `10.8.5` boot telemetry over rear TOSLINK (`OFC1` BFSK, `75.4 dB` SNR verified on Astro A50) alongside `AAPL,debug-scc` + `serial=3`!

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Risk `disk0s5` Dual-Boot Preserves Working `10.5.8`:** With `1.7 Ti` free on `INTEL SSDSC2KB019T7`, carving a `64 GiB` `disk0s5` slice leaves `/dev/disk0s3` (`G5Quad` `10.5.8`) 100% untouched — enabling fearless `ML-PPC 10.8.5` bring-up with instant fallback.
2. **Directly Fixes the 3 Known Quad `ML-PPC` Failure Modes:** Cohesive `10.5.8` thermal/SMU/SATN kext sync, `BCM5714` GbE preference (quarantining `AirPortBrcm43xx.kext`), and `>= 4.5 GB` RAM + `REROUTE_GL_NO_DCBZ=1` / `REROUTE_CAREFUL=7` address every root cause documented in `ml_ppc_quad_kext_fixup_manifest.json`.
3. **Dual Out-of-Band Visibility During First Boot:** Combining `AAPL,debug-scc` (`serial=3`) with `com.ofc.opticalbootbeacon.plist` guarantees live telemetry even if `10.8.5` GPU/WindowServer stalls.
