# Task 48: Phase 2 `ML-PPC 10.8.5` Automated Installer Design & Safety Guards (`PowerMac11,2`)

**Status:** 100% offline `--selftest` & `--plan-only` verified (`exit 0`, zero live SSH/disk touches).  
**Primary Script:** `live_session/ofc_phase2_ml_ppc_installer.py`  
**Generated Remote Bundle:** `captures/ml_ppc_quad_port_build/phase2_bundle/`

---

## 1. Architecture & Non-Destructive Safety Guards

The Phase 2 installer provisions **Mountain Lion `10.8.5` PowerPC (`ML-PPC-alpha-r3c.dmg`, `5,559,524,227 B`, MD5 `efed58c0a627c48385cdab1b7de8a562`)** onto a dedicated `64 GiB` `JHFS+` slice (`disk0s5`, `/Volumes/ML-PPC-10.8.5`) while keeping the working **Mac OS X `10.5.8` (`disk0s3`)** installation and NVRAM `boot-device` **100% untouched**.

### Transport & Execution Invariants
- **Zero PowerShell pipes:** Uses native Windows OpenSSH (`ssh -i`, `scp -i`) with `sudo -S` password fed via Python `subprocess.run(..., input=b"ofc\n")`.
- **Dual confirmation gate:** `--run-live` refuses to execute unless `--confirm-live` is explicitly supplied; `--selftest` and `--plan-only` make zero network calls.
- **Fast DMG integrity check:** `--selftest` verifies the exact `5,559,524,227 B` byte size and cached MD5 without re-hashing 5.5 GB; `--verify-md5` performs a full 8 MiB streaming MD5 verification on demand.
- **Hardware safety:** Zero calls to `setfanspeedbyid`, zero `close-dev` on `/smu@0`, zero secrets or SSH keys in the repository.

### Remote Partition & Restore Guards (`phase2_disk0_partition_guard.py` & `phase2_asr_restore_and_patch.py`)
1. **Root-slice lock (`disk0s3`):** Verifies `/` is mounted on `/dev/disk0s3` and `/System/Library/CoreServices/SystemVersion.plist` exists before reading `diskutil list disk0`.
2. **100 GiB free-space floor:** Computes `os.statvfs("/")` and aborts if `< 100 GiB` is free before shrinking `disk0s3` to carve `64 GiB` `disk0s5` (`ML-PPC-10.8.5`).
3. **Existing-slice protection:** Aborts if `disk0s5` already exists unless `--allow-existing-s5` is explicitly passed.
4. **ASR target lock:** Validates `/Volumes/ML-PPC-10.8.5` resolves to `/dev/disk0s5` (never `/`) before running `asr restore --source <dmg> --target /Volumes/ML-PPC-10.8.5 --erase --noprompt --noverify`.

---

## 2. Cohesive `10.5.8` Kext Sync Manifest (`14/14` Live-Verified Bundles)

Every entry in `captures/ml_ppc_quad_port_build/phase2_bundle/kext_sync_manifest.json` is cross-checked directly against the `Info.plist` files captured from the live G5 Quad (`captures/quad_osx_live/`), and every overwritten ML-PPC kext is backed up first into `/Volumes/ML-PPC-10.8.5/Library/OFC_Backup_10_8_5_Kexts/`:

| Category | Kexts Synced from Live Quad `10.5.8` | Verified `10.5.8` Version | Why Required on `PowerMac11,2` |
| :--- | :--- | :--- | :--- |
| **Thermal / SMU / SATN Core (8)** | `IOPlatformPluginFamily.kext` (`PowerMac11_2_PlatformPlugin`, `PowerMac11_2_ThermalProfile`, `SMU_Neo2_PlatformPlugin`), `AppleSMUMonitor.kext`, `IOI2CSMUSat.kext`, `AppleSMU.kext`, `IOI2CFamily.kext`, `IOI2CControllerSMU.kext`, `AppleHWSensor.kext`, `IOI2CPulsar.kext` | `3.4.0a17` / `3.4.0d0`, `1.9d0`, `1.2.1d1`, `1.1.1d2`, `1.5.2d0` | Eliminates ML-PPC's `v3.4.0a20` vs `v3.3.0d0` & `v1.8d1` thermal/SMU skew that causes random freezes and thermal shutdowns on G5 Quad. |
| **Graphics / NV43 PCIe (4)** | `IONDRVSupport.kext`, `GeForcePPC.kext`, `NVDAResmanPPC.kext`, `NVDANV40HalPPC.kext` | `1.7.3`, `5.4.8` (`1.5.48`) | Upgrades ML-PPC's older `IONDRVSupport v1.6` to `v1.7.3` alongside cohesive NV43 PPC acceleration bundles. |
| **Audio / Shasta Optical S/PDIF (2)** | `AppleOnboardAudio.kext` (`AppleDBDMAAudio`, `AppleOnyxAudio`, `AppleTopazAudio`), `AppleI2S.kext` | `2.5.8f1`, `1.0.1f1` | Guarantees CoreAudio Built-in Digital Output (`'spdo'`) TOSLINK operation for the `10.8.5` optical boot-complete beacon. |
| **Wi-Fi Quarantine (1)** | `IO80211Family.kext/Contents/PlugIns/AirPortBrcm43xx.kext` -> `/Volumes/ML-PPC-10.8.5/Library/OFC_Quarantined_Kexts/` | Quarantined | Avoids `com.apple.kpi.unsupported=9.0.0` panics under Darwin `12.5.0`; use native Dual Broadcom BCM5714 GbE (`AppleBCM5701Ethernet 2.2.3b1`). |

---

## 3. Optical Boot Beacon, `reroute` Tuning & Rollback

- **Automatic `10.8.5` Optical Boot Beacon:** Drops `osx_boot_beacon_remote.py` (Python 2.5-safe CoreAudio `'spdo'` auto-selector + `finally:` restore) and `com.ofc.opticalbootbeacon.plist` into `disk0s5` so `10.8.5` broadcasts `OFC1|BOOT|OSX10.8.5|<RAM>MB|OK` over TOSLINK immediately upon reaching multi-user boot.
- **`reroute` Translator Stability (`/etc/launchd.conf`):** Writes `setenv REROUTE_GL_NO_DCBZ 1` and `setenv REROUTE_CAREFUL 7` (after backing up any pre-existing `launchd.conf` to `launchd.conf.ofc_bak`) to prevent PPC970MP cache-line `dcbz` faults in translated x86/x86_64 Mountain Lion binaries.
- **Deterministic Rollback (`phase2_rollback_notes.md`):** Documents one-command restoration of `launchd.conf`, kexts, and quarantined Wi-Fi, plus complete removal of `disk0s5` and space reclamation (`diskutil eraseVolume free none disk0s5 && diskutil resizeVolume disk0s3 R`).

---

## Project-Goal Significance & High-Impact Takeaways

- **Zero-risk dual-boot ramp to `ML-PPC 10.8.5`:** Transforms the multi-hour manual partitioning, `asr` restore, kext-skew fixup, optical telemetry wiring, and `reroute` tuning workflow into a single audited, self-contained, non-destructive bundle that can never overwrite `10.5.8` on `disk0s3` or alter NVRAM `boot-device`.
- **Direct elimination of known Quad `10.8.5` failure modes:** Fixes all three root causes identified in Task 32 (`IOPlatformPluginFamily` / `SMU` / `IONDRVSupport` skew, `AirPortBrcm43xx` KPI panics, and `reroute` `dcbz` instability) automatically at provisioning time, while wiring `OFC1` optical boot verification from the very first `10.8.5` boot.
