# OS X 10.8.5 PPC (`12F45-OFC2-RC1`) Platform Remediation Dossier — PrefPanes, `launchd`, `Mail.app`, and `user` Account Repair

**Date:** `2026-12-26`  
**Target:** `PowerMac11,2` (G5 Quad, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC2-RC1`)  
**Predecessor Audit:** [199_OSX_10_8_5_PPC_Full_Platform_Functionality_and_Accounts_Audit_Dossier.md](199_OSX_10_8_5_PPC_Full_Platform_Functionality_and_Accounts_Audit_Dossier.md)  
**Remediation Artifacts:**
- Pure-C PPC32 Compatibility Dylib: [ofc_ppc_sysfix.c](../osx-10.8.5-ofc/shims/ofc_ppc_sysfix.c), [build_wsl.sh](../build-system/wsl-cross/recipes/ppc_sysfix_build_wsl.sh) (installed to `/usr/local/ofc/ofc_ppc_sysfix.dylib`, SHA-1 `8170b07f4bb6f041f07edc80e863c2dd463b9081`)
- Idempotent Remediation Tool: `ofc_osx_platform_fixes.py` (`v1.0.0`) & unit tests `test_ofc_osx_platform_fixes.py` (`5/5 PASS`)
- Platform Audit Tool Update: [ofc_osx_platform_audit.py](../devtools/target/ofc_osx_platform_audit.py) (`v1.1.0`)
- Reports: `osx_10_8_5_platform_fixes_report.json` (`A=PASS B=PASS C=PASS D=PASS`) and `osx_10_8_5_platform_audit.json` (`10 PASS / 2 DEGRADED / 0 BROKEN`)

---

## 1. Before vs. After 12-Domain Platform Scorecard

| Domain | Before (`docs/199_`, `v1.0.0`) | After (`docs/200_`, `v1.1.0`) | Key Verified Delta |
| :--- | :---: | :---: | :--- |
| `01_users_opendirectory` | `DEGRADED` | `DEGRADED`* | `user` (`UID 502`) UUID added to `/Groups/admin`, `Picture` & `_writers_*` populated, `/Users/user/.ssh` & `OFC-Net` chowned `user:staff`, `login.keychain` deduplicated, `opendirectoryd` CPU `31.5% -> 4.3%` idle (`8.8%` during `dscl`/`id` burst) |
| `02_system_preferences` | `BROKEN` (`22/33`) | **`PASS` (`33/33`)** | All `33/33` panes load natively in big-endian `PPC32` `dlopen(..., RTLD_NOW)` with **zero** `DYLD_INSERT_LIBRARIES` |
| `03_ppc32_frameworks` | `BROKEN` | **`PASS` (`118/118`)** | `0` framework load failures (`AOSKit`, `UniversalAccess`, `MediaControlSender`, `AOSAccounts`, `AOSUI`, `InternetAccounts`, `KAdminClient`, `KAdminServer` all `OK`) |
| `04_applications_translators` | `BROKEN` | **`PASS` (`54/54`)** | Initially swapped to `Mail 3.6`, **reversed immediately per user up-rev mandate**: streamed genuine `10.8.5` `x86_64` `Mail.app 6.6` (`43` files, `37.7 MB`) from Apple `OSXUpd10.8.5.pkg` via `osx_mail66_uprev.py` (`ALIVE_2_5S`, `0` `dyld_errors`, backed by `root64` `CoreMessage`/`IMAP`/`Message` frameworks) + restored `TISwitcher.app` symlink to `root64` |
| `05_launchd_daemons_agents` | `DEGRADED` | **`PASS`** | `263` plists scanned; `0` failing system daemons, `0` failing user LaunchAgents, `0` missing-binary plists |
| `06_kernel_sandbox_power` | `DEGRADED` | `DEGRADED`** | Unchanged by design (`xnu-ml-ppc-kt` returns `-1 ENOSYS` for `sandbox_init()`) |
| `07_graphics_quicklook` | `PASS` | **`PASS`** | `GeForce 6600` (`256 MB`), `x64glhelper`, QuickLook thumbnailing `OK` |
| `08_audio_speech_cups` | `PASS` | **`PASS`** | `CS84xx` S/PDIF, `say` TTS (`27,960 B`), `cupsd` (`ppc`) scheduler running |
| `09_storage_spotlight_tm` | `PASS` | **`PASS`** | `hdiutil` HFS+ round-trip `OK`, `diskutil` `OK` |
| `10_network_sharing` | `DEGRADED` | **`PASS`** | Fixed Darwin 12 `pgrep -x` quirk in audit tool; `mDNSResponder` PID `98` verified live (`:22`, `:548`, `:4250`, `:4255`, `:5900` listening) |
| `11_security_cloud` | `PASS` | **`PASS`** | CA store untouched (`258` Root / `38` System / `118` PEM), `ofc_aos_nac_shim.dylib` & `ofc_commerce_mdfix.dylib` intact |
| `12_scripting_runtimes` | `PASS` | **`PASS`** | `osascript`, `python26`, `ruby`, `perl`, `sqlite3`, `tclsh` all `PASS` |
| **Total** | **`5 PASS / 4 DEGRADED / 3 BROKEN`** | **`10 PASS / 2 DEGRADED / 0 BROKEN`** | **Zero `BROKEN` domains; `33/33` PrefPanes & `118/118` PPC32 frameworks `PASS`** |

*\* `01_users_opendirectory` remains `DEGRADED` solely for the informational finding that no literal account named `admin` exists (the sole human account is `user`, `UID 502`, who is now fully verified as an `admin` group member by both shortname and `GeneratedUID` `23B2CA18-0C22-4166-8FBD-C31BBEF423DF`).*  
*\*\* `06_kernel_sandbox_power` reflects the expected `xnu-ml-ppc-kt` kernel capability (`sandbox_init() == -1 ENOSYS`).*

---

## 2. Root Causes & Remediation Details

### Workstream A (`P0` #1) — Crash-Looping System Daemons Eliminated
- Disabled and unloaded via `launchctl unload -w`:
  - `com.apple.backupd.plist` (plus `-auto`, `-wake`, `-attach`) — previously respawned every 10s with `Error (-1): Failed to set process label.` due to `sandbox_init() == -1 ENOSYS`, spiking `opendirectoryd` CPU to `31.5%`.
  - `edu.mit.Kerberos.krb5kdc.plist` & `edu.mit.Kerberos.kadmind.plist` — previously respawned every 10s due to missing LKDC realm database.
- Verification: `remaining_jobs: []`, `system_nonzero_jobs: []`, zero new `backupd`/`krb5kdc` log entries over 5 minutes (`14:33:49` -> `14:38:36 EST`), and live `opendirectoryd` CPU dropped from **`31.5%` to `4.3%`**.

## 2.5 RC1 Live Dogfood Regression Gate (`tools/run_rc1_live_dogfood_suite.py`)

- **Result:** **`15/17 PASS, 0 FAIL, 0 SKIP`** (`2` pre-existing `XFAIL_KNOWN`: `01_gdb_967`, `03_radare2`), `cleanup_ok=True`, `thermal_aborted=False` (`max_cpu_a=72.16 °C`, `pump_a=3492 rpm`).
- Highlights: `14_sharing_writeconfig=PASS`, `15_icloud_signin_xpc_gate=PASS`, `16_appstore_and_keychain_ca=PASS` (`roots=258, sys_kc=38, missing=0`), `17_internet_accounts_and_icloud_dav_tls=PASS`.
- Offline checks: `test_ofc_osx_platform_fixes.py` (`5/5 PASS`), `ofc_osx_platform_fixes.py --selftest` (`PASS`), `ofc_osx_platform_audit.py --selftest` (`PASS`), `run_rc1_live_dogfood_suite.py --selftest` (`55/55 PASS`), `build_ofc_ml_10_8_5_community_dmg.py --selftest` (`68` payload files, `ALL GATES PASS`).

### Workstream B (`P0` #2) — System-Wide Fix for `11/33` Broken `System Preferences` Panes & PPC Frameworks
- Built pure-C (no `__OBJC` segment / no `__OBJC,__image_info`, making it universally compatible with ObjC GC and non-GC processes alike) PPC32 dynamic library `/usr/local/ofc/ofc_ppc_sysfix.dylib` (`8,764 B`, `-mcpu=7450 -mtune=970 -mmacosx-version-min=10.5`, `-install_name /usr/local/ofc/ofc_ppc_sysfix.dylib`) exporting strictly inert error/null stubs for the **16** unlinked `-undefined dynamic_lookup` symbols left by ML-PPC framework rebuilds:
  - `AOSKit.framework` (`3`): `_KxmB0CKvgWt` (`-42001`), `_nDYmeMqvWb` (`-42001`), `_t1BoNctgaUu66` (`0`). Zero FairPlay spoofing or synthetic attestation tokens.
  - `UniversalAccess.framework` (`1`): `__ZoomWindowPreferences` (C `_ZoomWindowPreferences` returning `NULL`; disassembly at `0x2f04` verified `bl` followed by `cmplwi r3, 0`).
  - `MediaControlSender.framework` (`12`): `_Dk7hjUuq`, `_IPaI1oem5iL`, `_Mib5yocT`, `_U4HBs`, `_VBAEFt`, `_XoN3GgjZNCvkN1T8I3`, `_aMoe8v8GNE9T`, `_cp2g1b9ro`, `_gQblcfSzZBQsYCCV`, `_h4BvW7X`, `_jEHf8Xzsv8K`, `_xOvZekdnwD6` (all returning `-42001`).
- Injected `LC_LOAD_DYLIB` (`0x0C`) cleanly into existing Mach-O header zero-slack (atomic same-FS temp write + `os.rename`, originals permanently backed up):
  - `AOSKit` (`2,888 B` slack) -> `/usr/local/ofc/ofc_ppc_sysfix.dylib` (new SHA-1 `bd1393c9f46d1c4beba9c59fb86c89d94d6e21c3`)
  - `UniversalAccess` (`1,032 B` slack) -> `/usr/local/ofc/ofc_ppc_sysfix.dylib` (new SHA-1 `1d8c2c742d014f83dea2df32060178391b4ece76`)
  - `MediaControlSender` (`1,912 B` slack) -> `/usr/local/ofc/ofc_ppc_sysfix.dylib` (new SHA-1 `60513bc927d72e1031a26819d1803311002eb7d5`)
  - `PrintAndScan` (`932 B` slack; `PrintAndFax.prefPane` is a symlink) -> genuine native Apple PPC32 frameworks `/System/Library/PrivateFrameworks/Admin.framework/Versions/A/Admin` + `/System/Library/PrivateFrameworks/PrintingPrivate.framework/Versions/A/PrintingPrivate` (new SHA-1 `38d281e22fb999bf070443b8889f5e25ec47c036`)
- **Tooling Finding:** Apple's `/usr/bin/python` trampoline wrapper drops `-ppc` and lets `reroute` launch the inner `Python.app` as `i386` (`little`). Invoking `/usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python` guarantees true native big-endian `Power Macintosh` (`ppc`) execution.

### Workstream C (`P1` #3) — `user` (`UID 502`) `dslocal` & Permissions Repair
- Backed up `user.plist` and `admin.plist` strictly outside `/var/db/dslocal/` (to `/var/backups/ofc_platform_fixes_bak/dslocal/`).
- Appended `23B2CA18-0C22-4166-8FBD-C31BBEF423DF` to `/Groups/admin` `GroupMembers` (`dsmemberutil checkmembership -U user -G admin` -> `user is a member of the group`).
- Populated `Picture` (`/Library/User Pictures/Animals/Cat.tif`) and `_writers_passwd`, `_writers_picture`, `_writers_hint`, `_writers_realname` (`user`). `ShadowHashData` and login password were **never touched**.
- `chown -R user:staff /Users/user/.ssh /Users/user/OFC-Net` (`chmod 700 ~/.ssh`).
- Deduplicated `user`'s keychain search list to `login.keychain` + `System.keychain`.

### Workstream D (`P1` #4) — `Mail.app 6.6` (`10.8.5`) Up-Rev, `TISwitcher.app` Restoration & `launchd` Plist Cleanup
- **Update (reversing initial `Mail 3.6` rollback per project up-rev mandate):** Built `osx_mail66_uprev.py` to stream `./Applications/Mail.app` (`43` files, `37,748,736 B`, `Mach-O 64-bit executable x86_64`, version `6.6`) directly from Apple's official `OSXUpd10.8.5.pkg` (`swcdn.apple.com`, zero Apple binaries committed to git) into `/Applications/Mail.app`, backed by `/usr/libexec/reroute/root64`'s genuine `10.8.5` `CoreMessage.framework`, `IMAP.framework`, and `Message.framework`. Verified in `osx_mail66_uprev_report.json`: **`mail=PASS (6.6)` (`ALIVE_2_5S`, `0` `signal_lines`, `0` `dyld_errors`)**.
- Resolved `6` missing-binary plists:
  - Symlinked to `/usr/libexec/reroute/root64/...` (`4`): `FontValidator`, `FontValidatorConduit`, `helpd`, and `TextInput.menu/Contents/SharedSupport/TISwitcher.app` (restored `com.apple.tiswitcher.plist`; **`tiswitcher=PASS`**).
  - Unloaded & set `Disabled=true` (`2`): `com.apple.smbfs_load_kext.plist`, `com.apple.DictionaryPanelHelper.plist`.
- Unloaded, removed from active `user` session, and set `Disabled=true` for all `5` failing `user` LaunchAgents: `com.apple.datadetectors.compiler` (`MachServices` permission denied + `libdispatch` invalid right `0x11`), `com.apple.mrt.uiagent` (Intel-only `MRTAgent`), `com.apple.Kerberos.renew.plist` (`kinit -B` with no realm), `com.apple.ServerScanner` (`SIGTRAP`), and `com.apple.ServiceManagement.LoginItems` (`SIGBUS`).

---

## 3. Backups & Rollback Procedure

All original pre-fix files and SHA-1 digests live under `/var/backups/ofc_platform_fixes_bak/` with `manifest.json`:
- `macho/`: original `AOSKit`, `UniversalAccess`, `MediaControlSender`, `PrintAndScan`.
- `dslocal/`: original `user.plist`, `admin.plist`.
- `launchd_plists/` & `launchd_overrides/`: original plists and `overrides.plist`.
- `Mail_6.6_broken_ppc.app/`: original `Mail.app 6.6`.

To restore any single Mach-O or plist from the manifest:
```sh
python -c "import json, shutil; m=json.load(open('/var/backups/ofc_platform_fixes_bak/manifest.json')); [shutil.copy2(v['backup'], k) for k,v in m['backups'].items() if 'AOSKit' in k]"
```

To fully roll back `Mail.app`:
```sh
rm -rf /Applications/Mail.app && mv /var/backups/ofc_platform_fixes_bak/Mail_6.6_broken_ppc.app /Applications/Mail.app
```
