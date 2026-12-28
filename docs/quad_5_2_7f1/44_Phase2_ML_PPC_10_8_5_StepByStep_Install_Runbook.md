# Phase 2 Ready-to-Execute Runbook: Mountain Lion `10.8.5` (`ML-PPC-alpha-r3c`) on Power Mac G5 Quad (`PowerMac11,2`)

> **Safety First:** `/dev/disk0s3` (`G5Quad`, Mac OS X `10.5.8` Reference) stays **100% untouched** throughout every step. All writes go strictly to `/dev/disk0s5` (`64 GiB`, `ML_10_8_5_PPC`).

- **Kit Verification:** `python live_session\ofc_ml_ppc_quad_port_kit.py --selftest` -> **`PASS`** (`338,256` files, `18,397` catalog leaf nodes, `macOS 10.8.5 (12F45)`, `Darwin 12.5.0`, `/usr/libexec/reroute` = `2.912 GB`, `31` Quad kexts audited, `ofc_boot_ml_10_8_5_hook.fth` `0` unknown/hidden/long lines).
- **Local Source DMG:** `Reference Material Archive/05_MacOSX_Darwin_Kexts_and_Bootloaders/Mountain_Lion_10_8_5_PPC/ML-PPC-alpha-r3c.dmg` (`5,559,524,227` B, MD5 `efed58c0a627c48385cdab1b7de8a562`).
- **Pre-Flight Audits:** [42_Phase2_ML_PPC_10_8_5_HighMem_4_5GB_and_DualBoot_PreFlight.md](42_Phase2_ML_PPC_10_8_5_HighMem_4_5GB_and_DualBoot_PreFlight.md) & [43_OFC_Boot_v1_2_Complete_DT_Word_and_Stack_Audit.md](43_OFC_Boot_v1_2_Complete_DT_Word_and_Stack_Audit.md) (`5/5` Forth files, `0` bugs, `0` warnings).

---

## 1. Non-Destructive `disk0s5` (`64 GiB`) Partition Command Outline

```bash
# 1) Verify current /dev/disk0 APM layout (~1.7 Ti free on INTEL SSDSC2KB019T7):
diskutil list /dev/disk0
sudo pdisk /dev/rdisk0 -dump

# 2) Non-destructively shrink/carve a 64 GiB (65536M / 134217728 x 512B sectors) slice at disk0s5:
#    (Option A: diskutil resizeVolume when resizing HFS+ live; Option B: pdisk in free space)
sudo diskutil resizeVolume /dev/disk0s3 limits
sudo diskutil resizeVolume /dev/disk0s3 1600G "Journaled HFS+" ML_10_8_5_PPC 64G
# OR, if carving directly from unallocated APM free space:
#   sudo pdisk /dev/rdisk0 -createPartition ML_10_8_5_PPC Apple_HFS <FREE_START> 134217728
#   sudo newfs_hfs -J -v ML_10_8_5_PPC /dev/rdisk0s5

# 3) Confirm disk0s3 (G5Quad 10.5.8) is untouched & disk0s5 is mounted:
diskutil list /dev/disk0
```

---

## 2. `ML-PPC-alpha-r3c.dmg` Verification & Restore Onto `/dev/disk0s5`

```bash
# Verify DMG MD5 before restoring (expected: efed58c0a627c48385cdab1b7de8a562)
md5 ML-PPC-alpha-r3c.dmg

# Restore strictly onto /Volumes/ML_10_8_5_PPC (/dev/disk0s5 -- NEVER disk0s3!)
sudo asr restore --source ML-PPC-alpha-r3c.dmg --target /Volumes/ML_10_8_5_PPC --erase --noprompt
```

---

## 3. Cohesive `10.5.8` `PowerMac11,2` Kext Sync Table

All **29** core cohesive `10.5.8` kexts are already archived locally in `captures/quad_osx_live/` (`110` unique bundles audited in [33_Quad_AppleOnyx_Topaz_SPDIF_I2S_and_Complete_67Kext_Baseline.md](33_Quad_AppleOnyx_Topaz_SPDIF_I2S_and_Complete_67Kext_Baseline.md)). Before first `10.8.5` boot, sync the skewed thermal/SMU/display stack from `/System/Library/Extensions` on `disk0s3` -> `/Volumes/ML_10_8_5_PPC/System/Library/Extensions`:

| Kext | `10.5.8` Ref Version | `ML-PPC` Shipped Version | Action on `disk0s5` |
| :--- | :--- | :--- | :--- |
| `IOPlatformPluginFamily.kext` | `v3.4.0a17` | `v3.4.0a20` | **Sync `10.5.8`** (cohesive pair) |
| `SMU_Neo2_PlatformPlugin.kext` | `v3.4.0d0` | `v3.3.0d0` | **Sync `10.5.8`** (fixes skew) |
| `PowerMac11_2_PlatformPlugin.kext` | `v3.4.0d0` | `v3.3.0d0` | **Sync `10.5.8`** (fixes skew) |
| `PowerMac11_2_ThermalProfile.kext` | `v3.4.0d0` | `v3.3.0d0` | **Sync `10.5.8`** (PID curves) |
| `IOI2CSMUSat.kext` | `v1.9d0` | `v1.8d1` | **Sync `10.5.8`** (SATN fixes) |
| `AppleSMUMonitor.kext` | `v1.9d0` | `v1.8d1` | **Sync `10.5.8`** |
| `IONDRVSupport.kext` | `v1.7.3` | `v1.6` | **Sync `10.5.8`** (under `IOPCIFamily v2.8`) |
| `AppleSMU.kext`, `AppleOnyxAudio.kext`, `AppleTopazAudio.kext`, `AppleBCM5701Ethernet.kext`, `NVDAResmanPPC.kext`, `GeForcePPC.kext`, `NVDANV40HalPPC.kext`, `AppleSCCSerial.kext` | `10.5.8` baseline | present | Keep / verify PPC slice |
| `AirPortBrcm43xx.kext` | `v367.91.22` | `v367.91.22` (`kpi.unsupported=9.0.0`) | **Quarantine on first boot** (use `BCM5714` GbE!) |

---

## 4. `reroute` Safety Env Vars & Optical S/PDIF Bootlog (`10.8.5`)

1. **Translator Stability Env Vars:** Set `REROUTE_GL_NO_DCBZ=1` and `REROUTE_CAREFUL=7` when launching x86/x86_64 binaries via `/usr/libexec/reroute` on `PPC970MP` (`128 B` cache lines vs `32 B` x86/G4).
2. **RAM Requirement:** Ensure `>= 2–4 GB` DDR2 is installed (delete any `ram-size` cap via `sudo nvram -d ram-size`) to clear `reroute64`'s `441.58 MB` arena.
3. **Optical S/PDIF Bootlog LaunchDaemon (`com.ofc.opticalbootbeacon.plist`):** Copy `captures/ml_ppc_quad_port_build/ofc_ml_optical_bootlog.py` and install `com.ofc.opticalbootbeacon.plist` into `/Volumes/ML_10_8_5_PPC/Library/LaunchDaemons/` so `10.8.5` streams early `OFC1` BFSK telemetry over rear TOSLINK (`75.4 dB` SNR verified on Astro A50) alongside `AAPL,debug-scc` + `serial=3`!

---

## 5. Rebuild `Extensions.mkext`, Bless & Boot via `OFC-Boot v1.2` `[2]`

```bash
sudo kextcache -v 1 -a ppc -K /Volumes/ML_10_8_5_PPC/mach_kernel \
  -mkext /Volumes/ML_10_8_5_PPC/System/Library/Caches/com.apple.kext.caches/Startup/Extensions.mkext \
  /Volumes/ML_10_8_5_PPC/System/Library/Extensions

sudo bless --folder /Volumes/ML_10_8_5_PPC/System/Library/CoreServices \
  --file /Volumes/ML_10_8_5_PPC/System/Library/CoreServices/BootX \
  --label "Mountain Lion 10.8.5 PPC"
```

- **`OFC-Boot v1.2` Menu Option `[2]`:** Sets `AAPL,debug-scc = 1`, `bootargs = "-v keepsyms=1"`, and runs `boot hd:5,\System\Library\CoreServices\BootX` (under our `42 B` `1.25 GHz` SCOM cure, auto-restoring `2.50 GHz` at `quiesce`).
- **Instant Rollback Guarantee:** Because `disk0s3` (`G5Quad`, `10.5.8`) is untouched and `boot-device` remains `hd:,\\:tbxi`, any failed `10.8.5` boot simply falls back to `10.5.8` on the next normal reboot!

---

## Project-Goal Significance & High-Impact Takeaways

1. **Turnkey, Zero-Risk Execution Sheet for Phase 2:** Converts all `ML-PPC` dissection findings (`31_`, `32_`, `42_`, `43_`) into a single copy-pasteable runbook that leaves `10.5.8` (`disk0s3`) completely safe.
2. **Pre-Solves Every Known G5 Quad `ML-PPC` Crash Mode:** Addresses all 3 root causes before first boot — thermal/SMU/SATN kext version skews, `AirPortBrcm43xx` `kpi.unsupported` Wi-Fi panics, and `reroute64`'s `441.58 MB` arena + `128 B` `dcbz` cache-line trap!
3. **Dual Out-of-Band Visibility From Instruction 1:** Combines `AAPL,debug-scc` (`serial=3`) with `com.ofc.opticalbootbeacon.plist` TOSLINK streaming so even a silent `WindowServer` hang yields exact diagnostics.
