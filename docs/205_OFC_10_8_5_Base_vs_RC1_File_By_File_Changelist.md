# Dossier 205 — Complete File-by-File Changelist: Base `ML-PPC-alpha-r3c.dmg` (`10.8.5`) vs `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`)

**Base Image (mounted read-only):** `/Volumes/G5Quad/private/var/tmp/ML-PPC-alpha-r3c.dmg` (`5,559,524,227` B / `5301.98 MB`)
**Target Release:** `Mac OS X 10.8.5 OFC (v2 RC1)` (`Build 12F45-OFC2-RC1`) + `OFC-Net v2.29.0` + `OFC-Companion v2.1.2` + `Install OFC-BIOS.app v2.2.0` (`ofc_bios_nvram_helper.py v2.2.1`) + quiet `fn=1 wcte=1` default (retired `:4255` `ofc_yt_bridge` LaunchAgent removed)
**Verified Release DMG:** `OFC-ML-PPC-10.8.5-OFC2-RC1.dmg` (`5,965,657,324` B, MD5 `6232b1c55f828a2bc4e6a9d6d9d3f248`, SHA-256 `da4dd72ef30c80184c639264e806ccad60f0a4065b6f5b4f4a4ff85f99d88ec4`, see [Dossier 208](./208_OFC_v2_RC1_Clean_DMG_Build_PRAM_Reset_and_Quiet_Boot_Verification.md))
**DMG Hygiene Notes:** Lab-only files (`/etc/ssh_host_*`, lab `authorized_keys`, `com.ofc.netssh.plist`, `com.ofc.opticalbootbeacon.plist`, `com.ofc.applepushserviced.plist`, `org.ofc.ytbridge.plist`, `Users/user/Library/Application Support/OFC-Net`, `Users/user/Library/Caches/OFC-Net`, proprietary `<THIRD_PARTY_GAME>` `*.dat`, and `/opt/local/var/macports/distfiles`) are automatically excluded/scrubbed by `live_session/build_ofc_ml_10_8_5_community_dmg.py`.

---

## 1. Application, Framework & Toolchain Bundles Summary

| Path | Status | Base Files / Size | RC1 Files / Size |
| :--- | :---: | :---: | :---: |
| `/Applications/OFC-Net.app` | **`ADDED`** | — | 102 / 198.42 MB |
| `/Applications/OFC-Companion.app` | **`ADDED`** | — | 2 / 83.5 KB |
| `/Applications/Install OFC-BIOS.app` | **`ADDED`** | — | 2 / 22.5 KB |
| `/Applications/OFC-Vidplay.app` | **`ADDED`** | — | 6 / 4.66 MB |
| `/Applications/<THIRD_PARTY_GAME>` | **`ADDED`** | — | 570 / 19.73 MB |
| `/Applications/Mail.app` | **`MODIFIED`** | 3804 / 51.37 MB | 3804 / 52.39 MB |
| `/System/Library/CoreServices/TISwitcher.app` | **`UNCHANGED`** | — | — |
| `/System/Library/PrivateFrameworks/VideoDecodeAcceleration.framework` | **`UNCHANGED`** | — | — |
| `/System/Library/Extensions/IO80211Family.kext` | **`UNCHANGED`** | 21 / 2.72 MB | 21 / 2.72 MB |
| `/opt/ofc_ports` | **`ADDED`** | — | 1657 / 96.21 MB |
| `/opt/local` | **`ADDED`** | — | 22036 / 642.88 MB |

---

## 2. File-by-File Diff by Directory

### `/` (25 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `.metadata_never_index` | **`ADDED`** | — | 0 B (`e3b0c44298fc`) |
| `mach_kernel` | **`MODIFIED`** | 7.06 MB (`6b70aa3c863b`) | 7.06 MB (`825efc6176e7`) |
| `mach_kernel.ofc_orig` | **`ADDED`** | — | 7.06 MB (`6b70aa3c863b`) |
| `ofc_bios.fth` | **`ADDED`** | — | 50.1 KB (`3fa5cdb6e8a0`) |
| `ofc_bios_3d.fth` | **`ADDED`** | — | 17.2 KB (`109a6c077b53`) |
| `ofc_bios_cpu_f3.fth` | **`ADDED`** | — | 4.3 KB (`d5a267ef79d3`) |
| `ofc_bios_dtmap.fth` | **`ADDED`** | — | 11.2 KB (`3881510f2e0e`) |
| `ofc_bios_mem_f2.fth` | **`ADDED`** | — | 8.8 KB (`d094f5efa2dc`) |
| `ofc_bios_mouse.fth` | **`ADDED`** | — | 3.5 KB (`be8136f28804`) |
| `ofc_bios_oc_f5.fth` | **`ADDED`** | — | 16.1 KB (`0c3154cfc7e0`) |
| `ofc_bios_readme.fth` | **`ADDED`** | — | 28.5 KB (`848fe7bd938a`) |
| `ofc_bios_v2.fth` | **`ADDED`** | — | 50.1 KB (`3fa5cdb6e8a0`) |
| `ofc_boot.fth` | **`ADDED`** | — | 50.1 KB (`3fa5cdb6e8a0`) |
| `ofc_boot.fth.bak_pre_mouse` | **`ADDED`** | — | 41.7 KB (`e3aa1947152b`) |
| `ofc_boot.fth.bak_pre_ui` | **`ADDED`** | — | 41.5 KB (`006ac365606d`) |
| `ofc_boot.fth.bak_pre_v22` | **`ADDED`** | — | 41.7 KB (`db816ebdedc7`) |
| `ofc_boot.fth.bak_v213` | **`ADDED`** | — | 43.3 KB (`de3a3d50da18`) |
| `ofc_boot_v1_2_bak.fth` | **`ADDED`** | — | 50.2 KB (`b8fba960cdaa`) |
| `ofc_dumps.vault` | **`ADDED`** | — | 16.00 MB (`200e195cfe95`) |
| `ofc_net_mux.fth` | **`ADDED`** | — | 5.1 KB (`f5b52c61ad59`) |
| `ofc_nv43_probe.fth` | **`ADDED`** | — | 2.2 KB (`42891b015064`) |
| `ofc_spd_retag.fth` | **`ADDED`** | — | 4.1 KB (`f92118f9d9db`) |
| `ofc_ssh_load.fth` | **`ADDED`** | — | 556 B (`60e953e642ae`) |
| `ofc_u4_spd.fth` | **`ADDED`** | — | 4.4 KB (`8e91dcd2ac69`) |
| `ofc_vault.fth` | **`ADDED`** | — | 7.3 KB (`88c8305086ff`) |

### `/System/Library/CoreServices` (2 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `SystemVersion.plist` | **`MODIFIED`** | 478 B (`8a1ddfd0bb83`) | 492 B (`b25dde5d00fc`) |
| `SystemVersion.plist.ofc_bak` | **`ADDED`** | — | 478 B (`8a1ddfd0bb83`) |

### `/System/Library/LaunchDaemons` (5 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.apple.metadata.mds.plist` | **`REMOVED`** | 828 B (`5918bf7f5d18`) | — |
| `com.apple.smbfs_load_kext.plist` | **`MODIFIED`** | 485 B (`805ca630ab05`) | 515 B (`0ef046510ae6`) |
| `com.apple.systempreferences.writeconfig.plist` | **`ADDED`** | — | 763 B (`35cf3012c3c0`) |
| `ssh.plist` | **`MODIFIED`** | 884 B (`978e74619e9f`) | 894 B (`80114da8f136`) |
| `ssh.plist.ofc_bak` | **`ADDED`** | — | 884 B (`978e74619e9f`) |

### `/System/Library/LaunchAgents` (9 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.apple.DictionaryPanelHelper.plist` | **`MODIFIED`** | 567 B (`63877b02ae4c`) | 606 B (`781d0a4929a4`) |
| `com.apple.Kerberos.renew.plist` | **`MODIFIED`** | 552 B (`5f738a53d83b`) | 560 B (`d7a938886388`) |
| `com.apple.ServerScanner.plist` | **`MODIFIED`** | 518 B (`ae4220d9d052`) | 534 B (`6775d8482352`) |
| `com.apple.ServiceManagement.LoginItems.plist` | **`MODIFIED`** | 514 B (`848b520b40a4`) | 553 B (`4a00008ae2e4`) |
| `com.apple.datadetectors.compiler.plist` | **`MODIFIED`** | 617 B (`b5092b03d723`) | 656 B (`df6d3f9a55e1`) |
| `com.apple.mrt.uiagent.plist` | **`MODIFIED`** | 565 B (`73e5b5492731`) | 604 B (`a4577ee43ca2`) |
| `com.apple.notificationcenterui.plist` | **`REMOVED`** | 568 B (`f84520546ac5`) | — |
| `com.apple.talagent.plist` | **`REMOVED`** | 803 B (`f4df316e7ff1`) | — |
| `com.apple.usernoted.plist` | **`REMOVED`** | 770 B (`6938e7954a38`) | — |

### `/Library/LaunchDaemons` (8 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.ofc.applepushserviced.plist` | **`ADDED`** | — | 781 B (`ee5823fa8035`) |
| `com.ofc.cardaffinity.plist` | **`ADDED`** | — | 923 B (`360af79eaaef`) |
| `com.ofc.icloudpref.plist` | **`ADDED`** | — | 690 B (`50f74af0cb46`) |
| `com.ofc.memgovernor.plist` | **`ADDED`** | — | 877 B (`a4e43e29eed2`) |
| `com.ofc.netssh.plist` | **`ADDED`** | — | 552 B (`d49e3b8dad3a`) |
| `com.ofc.nosleep.plist` | **`ADDED`** | — | 576 B (`2388bd1dd769`) |
| `com.ofc.thermalguard.plist` | **`ADDED`** | — | 648 B (`f7b6176a7050`) |
| `com.ppcport.itunes-firstboot.plist` | **`REMOVED`** | 545 B (`8db89fb04bf0`) | — |

### `/Library/LaunchAgents` (1 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.ofc.imagent.plist` | **`ADDED`** | — | 874 B (`1a8384ae27db`) |

### `/Library/OFC_Quarantine_10_8_5_Daemons` (4 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.apple.metadata.mds.plist` | **`ADDED`** | — | 828 B (`5918bf7f5d18`) |
| `com.apple.notificationcenterui.plist` | **`ADDED`** | — | 568 B (`f84520546ac5`) |
| `com.apple.talagent.plist` | **`ADDED`** | — | 803 B (`f4df316e7ff1`) |
| `com.apple.usernoted.plist` | **`ADDED`** | — | 770 B (`6938e7954a38`) |

### `/Library/Preferences` (2 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `com.apple.AOSKit.plist` | **`ADDED`** | — | 243 B (`6d2867758d95`) |
| `com.apple.ScreenSharing.launchd` | **`ADDED`** | — | 0 B (`e3b0c44298fc`) |

### `/Library/Preferences/SystemConfiguration` (8 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `NetworkInterfaces.plist` | **`ADDED`** | — | 2.9 KB (`4bee5f80cba0`) |
| `com.apple.Boot.plist` | **`MODIFIED`** | 290 B (`b8ff4e770878`) | 318 B (`312248be61a0`) |
| `com.apple.Boot.plist.ofc_bak` | **`ADDED`** | — | 290 B (`b8ff4e770878`) |
| `com.apple.PowerManagement.plist` | **`MODIFIED`** | 2.1 KB (`df709c44ed59`) | 1.2 KB (`6ff99a2108ff`) |
| `com.apple.airport.preferences.plist` | **`ADDED`** | — | 1.1 KB (`63b917521051`) |
| `com.apple.smb.server.plist` | **`ADDED`** | — | 348 B (`c15a017dfefd`) |
| `preferences.plist` | **`ADDED`** | — | 6.2 KB (`79200b87fe11`) |
| `preferences.plist.old` | **`ADDED`** | — | 6.2 KB (`79200b87fe11`) |

### `/Library/Keychains` (1 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `System.keychain` | **`ADDED`** | — | 97.3 KB (`2b08e2ae33be`) |

### `/private/etc` (4 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `hosts` | **`MODIFIED`** | 236 B (`e4fe83dc9834`) | 6.3 KB (`d80c3feacacd`) |
| `launchd.conf` | **`ADDED`** | — | 86 B (`987703c05b59`) |
| `motd` | **`ADDED`** | — | 68 B (`989bfe0d7d27`) |
| `ofc-release.json` | **`ADDED`** | — | 192 B (`3c36c103c41a`) |

### `/private/etc/paths.d` (1 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `ofc_devtools` | **`ADDED`** | — | 49 B (`3172382a5faa`) |

### `/private/etc/ssl` (2 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `cert.pem` | **`ADDED`** | — | 174.7 KB (`d1668f7bdc6a`) |
| `cert.pem.ofc_pre_additive_bak` | **`ADDED`** | — | 8.0 KB (`6d8bc1cd5a8d`) |

### `/usr/libexec/reroute` (3 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `environment` | **`MODIFIED`** | 68 B (`9cd333303938`) | 115 B (`dfe949df48ff`) |
| `environment.bak_rc1` | **`ADDED`** | — | 133 B (`6c3253cb8858`) |
| `environment.ofc_bak` | **`ADDED`** | — | 68 B (`9cd333303938`) |

### `/usr/local/bin` (45 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `ar` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/ar`) |
| `as` | **`ADDED`** | — | 49 B (`12b4cc0babec`) |
| `c++` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/c++`) |
| `cmake` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/cmake`) |
| `cpp` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/cpp`) |
| `curl` | **`ADDED`** | — | 128 B (`dd733233bda7`) |
| `ffmpeg` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ffmpeg`) |
| `ffprobe` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ffprobe`) |
| `flac` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/flac`) |
| `g++` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/g++`) |
| `gcc` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/gcc`) |
| `gcc-ar` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/gcc-ar`) |
| `gcc-nm` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/gcc-nm`) |
| `gcc-ranlib` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/gcc-ranlib`) |
| `gcov` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/gcc10-bootstrap/bin/gcov`) |
| `gdb` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/gdb`) |
| `git` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/git`) |
| `iperf3` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/iperf3`) |
| `ld` | **`ADDED`** | — | 0 B (`symlink:/opt/local/libexec/darwin-xtools/bin/ld`) |
| `ninja` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ninja`) |
| `nm` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/nm`) |
| `openssl3` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/openssl-3`) |
| `pkg-config` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/pkg-config`) |
| `python3` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/python3.12`) |
| `r2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/r2`) |
| `rabin2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rabin2`) |
| `radare2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/radare2`) |
| `radiff2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/radiff2`) |
| `rafind2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rafind2`) |
| `ragg2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ragg2`) |
| `rahash2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rahash2`) |
| `ranlib` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/ranlib`) |
| `rarun2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rarun2`) |
| `rasm2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rasm2`) |
| `rax2` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/rax2`) |
| `scp` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/scp`) |
| `sftp` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/sftp`) |
| `socat` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/socat`) |
| `sqlite3` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/sqlite3`) |
| `ssh` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ssh`) |
| `ssh-keygen` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/ssh-keygen`) |
| `strip` | **`ADDED`** | — | 0 B (`symlink:/opt/local/bin/strip`) |
| `unrar` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/unrar`) |
| `yt-dlp` | **`ADDED`** | — | 68 B (`7d9fe3949b26`) |
| `zstd` | **`ADDED`** | — | 0 B (`symlink:/opt/ofc_ports/bin/zstd`) |

### `/usr/local/ofc` (53 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `CoreGraphics.ofc3.sha256.json` | **`ADDED`** | — | 907 B (`54bd5111786a`) |
| `XUL.ofc_hash.sha256.json` | **`ADDED`** | — | 326 B (`a8f94510d1d6`) |
| `__pycache__` | **`ADDED`** | — | 0 B (`dir`) |
| `ab_lockfile_shim.dylib` | **`ADDED`** | — | 13.0 KB (`0bbf33696926`) |
| `iaplugins_ppc` | **`ADDED`** | — | 0 B (`dir`) |
| `lib` | **`ADDED`** | — | 0 B (`dir`) |
| `libofc_altivec_accel.dylib` | **`ADDED`** | — | 4.1 KB (`50db34572e6e`) |
| `libofc_crypto_970.dylib` | **`ADDED`** | — | 16.3 KB (`3b7b1706086f`) |
| `libofc_mozglue_shim.dylib` | **`ADDED`** | — | 8.3 KB (`b9c20aa967ea`) |
| `ofc_10_8_5_housekeeping.sh` | **`ADDED`** | — | 2.3 KB (`518e4814a5d6`) |
| `ofc_aftermarket_cooling_override.sh` | **`ADDED`** | — | 3.8 KB (`ec857336fd7b`) |
| `ofc_amp_browser_accel.py` | **`ADDED`** | — | 57.5 KB (`615fc98a30d3`) |
| `ofc_amp_browser_accel.pyc` | **`ADDED`** | — | 52.4 KB (`0c108455a2dc`) |
| `ofc_aos_nac_shim.dylib` | **`ADDED`** | — | 17.8 KB (`bfb783753288`) |
| `ofc_aos_nac_x64` | **`ADDED`** | — | 8.6 KB (`95deed1f6d8a`) |
| `ofc_appstore_fix.py` | **`ADDED`** | — | 15.2 KB (`aca43549bcef`) |
| `ofc_bios_mouse.fth` | **`ADDED`** | — | 3.5 KB (`be8136f28804`) |
| `ofc_bios_nvram_helper.py` | **`ADDED`** | — | 6.1 KB (`ddf19f920264`) |
| `ofc_card_affinity_balancer.py` | **`ADDED`** | — | 25.7 KB (`1b807a4306aa`) |
| `ofc_commerce_mdfix.dylib` | **`ADDED`** | — | 9.5 KB (`96c20110ccd8`) |
| `ofc_coreaudio_health.py` | **`ADDED`** | — | 4.7 KB (`38869a6697ee`) |
| `ofc_fast_mach_hist.py` | **`ADDED`** | — | 37.8 KB (`79cc22651a7a`) |
| `ofc_fast_mach_hist.pyc` | **`ADDED`** | — | 30.8 KB (`e0146d59b1a6`) |
| `ofc_firstboot_net_ssh.sh` | **`ADDED`** | — | 1.4 KB (`cfe28b19f3a7`) |
| `ofc_icloud_pref_fix.py` | **`ADDED`** | — | 28.0 KB (`c708ec0dc4f3`) |
| `ofc_internet_accounts_fix.py` | **`ADDED`** | — | 20.9 KB (`ba995ed43b15`) |
| `ofc_keychain_certs.py` | **`ADDED`** | — | 21.6 KB (`cc3c4d9836af`) |
| `ofc_live_mach_watcher.py` | **`ADDED`** | — | 16.5 KB (`450c1d6f06c2`) |
| `ofc_mach_agent.py` | **`ADDED`** | — | 28.0 KB (`bedf0ca1e128`) |
| `ofc_mach_agent.pyc` | **`ADDED`** | — | 21.9 KB (`b8c916f414fa`) |
| `ofc_mach_dep_probe.py` | **`ADDED`** | — | 14.5 KB (`89c6a65eac8a`) |
| `ofc_memgovernor.py` | **`ADDED`** | — | 48.3 KB (`1c181315d823`) |
| `ofc_memgovernor.pyc` | **`ADDED`** | — | 34.6 KB (`46ad32157b38`) |
| `ofc_modern_roots.pem` | **`ADDED`** | — | 218.4 KB (`bb92c6ac31c9`) |
| `ofc_optical_loopback` | **`ADDED`** | — | 80.5 KB (`8867571208bc`) |
| `ofc_osx_sharing_fix.py` | **`ADDED`** | — | 22.7 KB (`64611308c11b`) |
| `ofc_osx_system_accelerator.py` | **`ADDED`** | — | 7.2 KB (`b5d6593fe1fa`) |
| `ofc_pf_target_probe.py` | **`ADDED`** | — | 3.5 KB (`b112af0543e1`) |
| `ofc_powerfox_prewarm.sh.disabled` | **`ADDED`** | — | 433 B (`5d4292bb6f41`) |
| `ofc_ppc_sysfix.dylib` | **`ADDED`** | — | 8.6 KB (`0e4468e510b0`) |
| `ofc_pump_b_sweep.py` | **`ADDED`** | — | 15.4 KB (`f5f4cff98a49`) |
| `ofc_thermal_guard.py` | **`ADDED`** | — | 28.3 KB (`840d1c2fc7e5`) |
| `ofc_writeconfigd` | **`ADDED`** | — | 43.4 KB (`2e444dfc02e3`) |
| `ofc_yt_bridge.py` | **`ADDED`** | — | 97.0 KB (`658511c86328`) |
| `ofc_yt_bridge.py.v220.bak` | **`ADDED`** | — | 88.0 KB (`801341c5e62e`) |
| `onlink_launcher_gate.py` | **`ADDED`** | — | 4.9 KB (`660c344bbfc7`) |
| `osx_boot_beacon_remote.py` | **`ADDED`** | — | 5.7 KB (`55c7c522ed75`) |
| `patch_coregraphics_aa_cubeto_nan.py` | **`ADDED`** | — | 13.7 KB (`eb4a98a2bda7`) |
| `patch_xul_shashkey.py` | **`ADDED`** | — | 8.2 KB (`86168b191244`) |
| `test_media` | **`ADDED`** | — | 0 B (`dir`) |
| `ublock0_youtube_video_first_filters.txt` | **`ADDED`** | — | 759 B (`12a3485eba75`) |
| `xul_v2271.syms` | **`ADDED`** | — | 17.13 MB (`65af62ce0b8e`) |
| `yt-dlp` | **`ADDED`** | — | 2.94 MB (`64dc23fcd183`) |

### `/usr/local/ofc/lib` (4 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `VideoDecodeAcceleration.ppc.dylib` | **`ADDED`** | — | 39.1 KB (`093421f76c18`) |
| `libatomic.1.dylib` | **`ADDED`** | — | 41.5 KB (`ba865f365e9f`) |
| `libavcodec.60.dylib` | **`ADDED`** | — | 3.23 MB (`dc1dcebf9282`) |
| `libavutil.58.dylib` | **`ADDED`** | — | 800.4 KB (`19e091358a20`) |

### `/usr/local/ofc/iaplugins_ppc` (3 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `AddressBook` | **`ADDED`** | — | 13.0 KB (`6c2f21acd855`) |
| `Mail` | **`ADDED`** | — | 17.4 KB (`9e957e517c0d`) |
| `Notes` | **`ADDED`** | — | 12.9 KB (`91c2a531a021`) |

### `/opt/ofc_ports/bin` (27 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `cmake` | **`ADDED`** | — | 17.00 MB (`9220661bf35d`) |
| `curl` | **`ADDED`** | — | 840.0 KB (`bed951c1ac62`) |
| `ffmpeg` | **`ADDED`** | — | 12.18 MB (`2cb042cd637a`) |
| `ffprobe` | **`ADDED`** | — | 12.08 MB (`331417547539`) |
| `flac` | **`ADDED`** | — | 511.8 KB (`8a6d9c3530fb`) |
| `gdb` | **`ADDED`** | — | 3.54 MB (`3a89b36d131a`) |
| `gdb-1824.bak` | **`ADDED`** | — | 3.88 MB (`e95b48ac9953`) |
| `git` | **`ADDED`** | — | 3.69 MB (`78c32f41773a`) |
| `iperf3` | **`ADDED`** | — | 148.6 KB (`f02daa25e574`) |
| `ninja` | **`ADDED`** | — | 366.0 KB (`bc78bd16ea33`) |
| `r2` | **`ADDED`** | — | 0 B (`symlink:radare2`) |
| `rabin2` | **`ADDED`** | — | 8.4 KB (`2fabc8c4ec4a`) |
| `radare2` | **`ADDED`** | — | 8.8 KB (`fd9ca470edc2`) |
| `radiff2` | **`ADDED`** | — | 8.3 KB (`787f2db29371`) |
| `rafind2` | **`ADDED`** | — | 8.3 KB (`d93cebbd6031`) |
| `ragg2` | **`ADDED`** | — | 8.3 KB (`7a9525ca14ec`) |
| `rahash2` | **`ADDED`** | — | 8.3 KB (`0e23eb3c80a6`) |
| `rarun2` | **`ADDED`** | — | 8.4 KB (`3eff9c461ae1`) |
| `rasm2` | **`ADDED`** | — | 8.3 KB (`0554db8912d3`) |
| `rax2` | **`ADDED`** | — | 8.3 KB (`a6c69743cc21`) |
| `scp` | **`ADDED`** | — | 215.2 KB (`111ec7916710`) |
| `sftp` | **`ADDED`** | — | 219.9 KB (`7676aac95d97`) |
| `socat` | **`ADDED`** | — | 282.2 KB (`8dcad5a1f38c`) |
| `ssh` | **`ADDED`** | — | 938.4 KB (`b3f9d78d9252`) |
| `ssh-keygen` | **`ADDED`** | — | 517.5 KB (`e5851347b45e`) |
| `unrar` | **`ADDED`** | — | 459.2 KB (`e097ece4c9cf`) |
| `zstd` | **`ADDED`** | — | 936.6 KB (`f871dcd88cdd`) |

### `/Users/Shared/OFC Tools` (18 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `205_OFC_10_8_5_Base_vs_RC1_File_By_File_Changelist.md` | **`ADDED`** | — | 26.7 KB (`a52522eb4ffe`) |
| `Apps & Visuals` | **`ADDED`** | — | 0 B (`dir`) |
| `BIOS` | **`ADDED`** | — | 0 B (`dir`) |
| `Debug & Diagnostics` | **`ADDED`** | — | 0 B (`dir`) |
| `EULA.md` | **`ADDED`** | — | 1.4 KB (`886cf0f69e3a`) |
| `FEATURES_AND_HIGHLIGHTS.md` | **`ADDED`** | — | 8.6 KB (`54b05127c063`) |
| `Install OFC-BIOS.app` | **`ADDED`** | — | 0 B (`symlink:/Applications/Install OFC-BIOS.app`) |
| `LICENSE` | **`ADDED`** | — | 2.0 KB (`bc1ad44c990b`) |
| `Mission Control` | **`ADDED`** | — | 0 B (`dir`) |
| `OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md` | **`ADDED`** | — | 6.6 KB (`11d8091a8148`) |
| `OFC_AI_AGENT_SDK_REFERENCE.md` | **`ADDED`** | — | 6.0 KB (`1fafb1a07621`) |
| `OFC_QUICKSTART_GUIDE.md` | **`ADDED`** | — | 10.1 KB (`11feb437b3c7`) |
| `PRIVACY.md` | **`ADDED`** | — | 1.5 KB (`53230a2c3a42`) |
| `README_OFC_TOOLS.md` | **`ADDED`** | — | 2.9 KB (`dd3296d167ad`) |
| `THIRD_PARTY_NOTICES.md` | **`ADDED`** | — | 1.4 KB (`e89e1eeb55bf`) |
| `Target Scripts` | **`ADDED`** | — | 0 B (`dir`) |
| `UI-Invoked Helpers` | **`ADDED`** | — | 0 B (`dir`) |
| `UNTESTED` | **`ADDED`** | — | 0 B (`dir`) |

### `/Users/Shared` (6 changes)

| File | Status | Base Size / SHA12 | RC1 Size / SHA12 |
| :--- | :---: | :--- | :--- |
| `205_OFC_10_8_5_Base_vs_RC1_File_By_File_Changelist.md` | **`ADDED`** | — | 26.7 KB (`a52522eb4ffe`) |
| `FEATURES_AND_HIGHLIGHTS.md` | **`ADDED`** | — | 7.9 KB (`fc8c304d3a42`) |
| `OFC Tools` | **`ADDED`** | — | 0 B (`dir`) |
| `OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md` | **`ADDED`** | — | 6.6 KB (`11d8091a8148`) |
| `OFC_AI_AGENT_SDK_REFERENCE.md` | **`ADDED`** | — | 6.0 KB (`1fafb1a07621`) |
| `OFC_QUICKSTART_GUIDE.md` | **`ADDED`** | — | 10.1 KB (`11feb437b3c7`) |

---

## 3. `/Users/Shared/OFC Tools/` (`~/Desktop/OFC Tools`) Layout

### `/Users/Shared/OFC Tools/`
- `205_OFC_10_8_5_Base_vs_RC1_File_By_File_Changelist.md` (26.7 KB)
- `EULA.md` (1.4 KB)
- `FEATURES_AND_HIGHLIGHTS.md` (8.6 KB)
- `LICENSE` (2.0 KB)
- `OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md` (6.6 KB)
- `OFC_AI_AGENT_SDK_REFERENCE.md` (6.0 KB)
- `OFC_QUICKSTART_GUIDE.md` (10.1 KB)
- `PRIVACY.md` (1.5 KB)
- `README_OFC_TOOLS.md` (2.9 KB)
- `THIRD_PARTY_NOTICES.md` (1.4 KB)

### `/Users/Shared/OFC Tools/Apps & Visuals/`
- `OFC_CyberGrid.saver.tar.gz` (8.5 KB)
- `ofc_boot_splash_bg_v1.jpg` (360.7 KB)
- `ofc_boot_splash_static.png` (775.8 KB)
- `ofc_desktop_wallpaper_v1.jpg` (574.6 KB)
- `onlink_launcher_gate.py` (4.9 KB)

### `/Users/Shared/OFC Tools/BIOS/`
- `ofc_bios_3d.fth` (17.2 KB)
- `ofc_bios_cpu_f3.fth` (4.3 KB)
- `ofc_bios_dtmap.fth` (11.2 KB)
- `ofc_bios_mem_f2.fth` (8.8 KB)
- `ofc_bios_mouse.fth` (3.5 KB)
- `ofc_bios_oc_f5.fth` (16.1 KB)
- `ofc_bios_readme.fth` (28.5 KB)
- `ofc_bios_v2.fth` (50.1 KB)
- `ofc_lsi_7104ep_probe.fth` (5.0 KB)
- `ofc_net_mux.fth` (5.1 KB)
- `ofc_nv43_probe.fth` (2.2 KB)
- `ofc_vault.fth` (7.3 KB)

### `/Users/Shared/OFC Tools/Debug & Diagnostics/`
- `audit_gpu_kexts_10_8_5.py` (15.0 KB)
- `mission_control_modules.json` (12.9 KB)
- `ofc_fast_mach_hist.py` (37.8 KB)
- `ofc_pump_b_sweep.py` (15.4 KB)
- `test_apple_native_services.py` (13.8 KB)

### `/Users/Shared/OFC Tools/Mission Control/`
- `OFC-Host-Mission-Control-v2.4.zip` (135.3 KB)
- `mission_control_modules.json` (13.7 KB)

### `/Users/Shared/OFC Tools/Target Scripts/`
- `install_ofc_link_local.py` (5.9 KB)
- `ofc_10_8_5_housekeeping.sh` (2.3 KB)
- `ofc_aftermarket_cooling_override.sh` (4.6 KB)
- `ofc_appstore_fix.py` (15.2 KB)
- `ofc_icloud_pref_fix.py` (28.0 KB)
- `ofc_imac_g5_profile_tune.py` (4.2 KB)
- `ofc_internet_accounts_fix.py` (20.9 KB)
- `ofc_keychain_certs.py` (21.6 KB)
- `ofc_memgovernor.py` (46.9 KB)
- `ofc_osx_sharing_fix.py` (22.7 KB)
- `ofc_thermal_guard.py` (28.3 KB)
- `ofc_xnu_slppc_dualboot_builder.py` (27.4 KB)

### `/Users/Shared/OFC Tools/UI-Invoked Helpers/`
- `ofc_card_affinity_balancer.py` (25.7 KB)
- `ofc_osx_system_accelerator.py` (7.2 KB)
- `ofc_yt_bridge.py` (97.0 KB)
- `ublock0_youtube_video_first_filters.txt` (1.4 KB)

### `/Users/Shared/OFC Tools/UNTESTED/`
- `AGP_G5_UNTESTED.md` (382 B)
- `ofc_universal_gpu_pkg.py` (115.5 KB)

---

## 4. Bundled `/opt/local` Active MacPorts (87 shown)

- `/opt/ofc_ports/bin/cmake`
- `/opt/ofc_ports/bin/curl`
- `/opt/ofc_ports/bin/ffmpeg`
- `/opt/ofc_ports/bin/ffprobe`
- `/opt/ofc_ports/bin/flac`
- `/opt/ofc_ports/bin/gdb`
- `/opt/ofc_ports/bin/gdb-1824.bak`
- `/opt/ofc_ports/bin/git`
- `/opt/ofc_ports/bin/iperf3`
- `/opt/ofc_ports/bin/ninja`
- `/opt/ofc_ports/bin/r2`
- `/opt/ofc_ports/bin/rabin2`
- `/opt/ofc_ports/bin/radare2`
- `/opt/ofc_ports/bin/radiff2`
- `/opt/ofc_ports/bin/rafind2`
- `/opt/ofc_ports/bin/ragg2`
- `/opt/ofc_ports/bin/rahash2`
- `/opt/ofc_ports/bin/rarun2`
- `/opt/ofc_ports/bin/rasm2`
- `/opt/ofc_ports/bin/rax2`
- `/opt/ofc_ports/bin/scp`
- `/opt/ofc_ports/bin/sftp`
- `/opt/ofc_ports/bin/socat`
- `/opt/ofc_ports/bin/ssh`
- `/opt/ofc_ports/bin/ssh-keygen`
- `/opt/ofc_ports/bin/unrar`
- `/opt/ofc_ports/bin/zstd`
- `/opt/local/bin/2to3-2.7`
- `/opt/local/bin/2to3-3.12`
- `/opt/local/bin/ObjectDump`
- `/opt/local/bin/ObjectDump-97`
- `/opt/local/bin/addbuiltin`
- `/opt/local/bin/ar`
- `/opt/local/bin/as`
- `/opt/local/bin/atob`
- `/opt/local/bin/autoconf213`
- `/opt/local/bin/autoheader213`
- `/opt/local/bin/autoreconf213`
- `/opt/local/bin/autoscan213`
- `/opt/local/bin/autoupdate213`
- `/opt/local/bin/baddbdir`
- `/opt/local/bin/bitcode_strip`
- `/opt/local/bin/bltest`
- `/opt/local/bin/btoa`
- `/opt/local/bin/bunzip2`
- `/opt/local/bin/bzcat`
- `/opt/local/bin/bzcmp`
- `/opt/local/bin/bzdiff`
- `/opt/local/bin/bzegrep`
- `/opt/local/bin/bzfgrep`
- `/opt/local/bin/bzgrep`
- `/opt/local/bin/bzip2`
- `/opt/local/bin/bzip2recover`
- `/opt/local/bin/bzless`
- `/opt/local/bin/bzmore`
- `/opt/local/bin/c_rehash-1.1`
- `/opt/local/bin/c_rehash-3`
- `/opt/local/bin/captoinfo`
- `/opt/local/bin/certutil`
- `/opt/local/bin/check_dylib`
- `/opt/local/bin/checksyms`
- `/opt/local/bin/chktest`
- `/opt/local/bin/clear`
- `/opt/local/bin/cmpdylib`
- `/opt/local/bin/cmsutil`
- `/opt/local/bin/codesign_allocate`
- `/opt/local/bin/codesign_allocate-p`
- `/opt/local/bin/compile-et.pl`
- `/opt/local/bin/crlutil`
- `/opt/local/bin/ctf_insert`
- `/opt/local/bin/dbtest`
- `/opt/local/bin/dbtool`
- `/opt/local/bin/derdump`
- `/opt/local/bin/dertimetest`
- `/opt/local/bin/digest`
- `/opt/local/bin/dsymutil`
- `/opt/local/bin/dyldinfo`
- `/opt/local/bin/dyldinfo-97`
- `/opt/local/bin/ecperf`
- `/opt/local/bin/encodeinttest`
- `/opt/local/bin/envsubst`
- `/opt/local/bin/fbectest`
- `/opt/local/bin/fipstest`
- `/opt/local/bin/gawk`
- `/opt/local/bin/gawk-5.4.2`
- `/opt/local/bin/gawkbug`
- `/opt/local/bin/gettext`

---

## 5. Community DMG-Only Transformations (Applied at `build_ofc_ml_10_8_5_community_dmg.py --build-live`)
- Sets `com.apple.Boot.plist` to `-v fn=1 wcte=1 keepsyms=1` and `SystemVersion.plist` `ProductBuildVersion=12F45-OFC2-RC1`.
- Enables `/System/Library/LaunchDaemons/ssh.plist` on clean DHCP (zero hardcoded lab IPs, zero baked SSH keys).
- Adds `/Users/user/Desktop/OFC Tools` symlink -> `/Users/Shared/OFC Tools` and `/etc/paths.d/ofc_devtools`.
- Pre-seeds `/Library/Preferences/com.apple.AOSKit.plist` (`ClientValidationEnabled=false`) and appends `118` modern Root CAs to `/etc/ssl/cert.pem`.
- Scrubs any `*.dat` files inside `/Applications/<THIRD_PARTY_GAME>/Contents/Resources/game_data/` and trims `/opt/local/var/macports/distfiles`.
- Removes respawn-looping `/Library/LaunchDaemons/com.ofc.applepushserviced.plist`.
- Preserves original kernel at `/mach_kernel.ofc_orig` and `IO80211Family.kext` + `AppleAirPortBrcm4311.kext` for Broadcom Wi-Fi.
