# Dossier 199 — OS X 10.8.5 PPC (`12F45-OFC2-RC1`) Full Platform Functionality & User-Accounts Audit

- **Date:** `2026-12-26`
- **Target:** `PowerMac11,2` (Quad G5, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2, Darwin `12.5.0` `xnu-ml-ppc-kt`, OS X `10.8.5` Build `12F45-OFC2-RC1`)
- **Mode:** **100% Non-Destructive Read-Only Diagnostic Audit** (zero modifications to system files, `dslocal`, keychains, plists, kexts, or apps)
- **Tool & Structured Output:**
  - [`tools/ofc_osx_platform_audit.py`](../devtools/target/ofc_osx_platform_audit.py) (`v1.0.0`, `--selftest` PASS, `12` domains in `71.0 s`)
  - `captures/osx_10_8_5_platform_audit.json`

---

## 1. Direct Answer: Why There Is No `admin` User & What's Wrong in `Users & Groups`

1. **There is no literal `admin` user on this `10.8.5` install.**
   - `admin` existed only on the separate iMac G5 `10.5.8` disk. On `192.168.10.200`, the **sole human account is `user` (`UID 502`, `GID 20 staff`)**, which owns `/dev/console`, `Dock`, `Finder`, and `loginwindow` (`autoLoginUser = user`).
   - `user` **does** have administrator privileges via `GroupMembership: user root` in `/Groups/admin` (`Admin.framework` reports `isAdministrator: 1`).
   - **Relation to our earlier `Messages 9.2`/`10.0` GUI test:** Our Stage 2B script ran `su -m admin` (non-existent user!) and `/bin/launchctl bsexec` (which fails with `task_for_pid() (os/kern) failure` on this kernel). Those probes should target `user`, not `admin`.
2. **Four real defects found inside `user` / `Accounts.prefPane` (`Users & Groups`):**
   - **Incomplete `dslocal` record (`/var/db/dslocal/nodes/Default/users/user.plist`):** Missing `picture` / `jpegphoto` and missing `_writers_passwd`, `_writers_picture`, and `_writers_realname`.
   - **Missing UUID in `/Groups/admin`:** `groupmembers` contains only `root`'s UUID (`FFFFEEEE-DDDD-CCCC-BBBB-AAAA00000000`) and is **missing `user`'s `generateduid` (`23B2CA18-0C22-4166-8FBD-C31BBEF423DF`)** (membership currently relies on legacy shortname `users: ['user', 'root']`).
   - **Root-owned dotfiles inside `/Users/user`:** `/Users/user/.ssh` and `/Users/user/OFC-Net` are owned by `root:staff`. (Also note `security list-keychains` initially showed `login.keychain` listed 3× before clean lookup.)
   - **CRITICAL — `Accounts.prefPane` itself fails `dlopen(..., RTLD_NOW)`:**
     `Symbol not found: _KxmB0CKvgWt (Referenced from: /System/Library/PrivateFrameworks/AOSKit.framework/Versions/A/AOSKit)`.
     Because `ofc_aos_nac_shim.dylib` was only injected into `com.apple.iCloudHelper`'s LaunchAgent plist (and not globally/into `AOSKit`), **`Accounts.prefPane` breaks when resolving `AOSKit` symbols** — along with **6 other System Preferences panes**!
   - *(Clean check: `LSSharedFileList` `SessionLoginItems` = `0` and `GlobalLoginItems` = `0`, so warning icons in `Users & Groups` are NOT broken Login Items; `AccountsPref.nib` defines warning outlets `mChangePassswordWarningView`, `mFVTMWarningView`, `mGroupNameWarning`, `mGroupNameWarningImage`, and `mUserFullNameWarn`.)*

---

## 2. Executive Scorecard — All 12 OS X `10.8.5` Domains

| # | Domain | Status | Headline Finding |
| ---: | --- | --- | --- |
| 01 | Users, OpenDirectory & Keychain | **`DEGRADED`** | No `admin` user (sole user = `user` UID `502`); `/Groups/admin` missing `user` UUID; `user.plist` missing `picture`/`_writers_*`; `opendirectoryd` CPU spiked to `31.5%` earlier (correlated with 10s daemon crash-loops) |
| 02 | `System Preferences` (`33` panes) | **`BROKEN`** | **Native `PPC32` `dlopen(..., RTLD_NOW)`: `22/33 OK`, `11/33 FAIL`!** All `11` failures stem from just **3 missing symbols** (`_KxmB0CKvgWt`, `__ZoomWindowPreferences`, `_Dk7hjUuq`)! |
| 03 | `PPC32` Frameworks (`118` tested) | **`BROKEN`** | `AOSKit` has `3` direct PPC32 framework dependents (`AOSAccounts`, `AOSUI`, `InternetAccounts`); **`KAdminClient` & `KAdminServer`** fail with missing `___KerberosInternal_krb5*` symbols |
| 04 | `/Applications` & `Utilities` (`54` apps) | **`BROKEN`** | `31 ppc`, `21 x86_64`, `1 i386`, `1 script`. **`Mail.app 6.6` (`ppc`)** is missing `CoreMessage.framework` & `IMAP.framework` on `/` (exist only in `root64`); `12/12` probed `x86_64` apps stayed alive `3s` with `0` `dyld` errors; `reroute` `i386` `root/usr/bin/` absent |
| 05 | `LaunchDaemons` & `LaunchAgents` (`263` plists) | **`DEGRADED`** | **2 system daemons crash-looping every 10s:** `com.apple.backupd` (`Error (-1): Failed to set process label`, **`234` repeats**!) & `edu.mit.Kerberos.krb5kdc` (missing `LKDC:SHA1.*` DB). **5 failing `user` agents** (incl. `2` `SIGBUS -10` crashes!). **6 missing-binary plists** (`4` exist in `root64`) |
| 06 | Kernel, Kexts, Sandbox & Power | **`DEGRADED`** | `111` kexts, `4× PPC970MP`, `6 GB` RAM (`0 MB` swap), `pmset` OK; **`sandbox_init()` returns `-1` (`Function not implemented`)** in `xnu-ml-ppc-kt` (explains `backupd` crash-loop and sandboxed daemon failures!) |
| 07 | Graphics, WindowServer & QuickLook | **`PASS`** | GeForce 6600 `256 MB`, `1280×800`, `x64glhelper` present, `qlmanage -t` produced `1,621 B` PNG (`rc=0`) |
| 08 | Audio, Speech TTS & Printing (`CUPS`) | **`PASS`** | `CS84xx` S/PDIF audio detected, `say -o` generated `27,960 B` AIFF (`rc=0`), `cupsd` (`ppc`) running |
| 09 | Storage, `hdiutil`, Spotlight & Time Machine | **`PASS`** *(notes)* | `diskutil` OK, `hdiutil` 1 MB HFS+ create/attach/detach roundtrip OK; Spotlight disabled (`mdutil -s /`), **`tmutil` missing (`[Errno 2]`)** |
| 10 | Networking, Bonjour, Firewall & Sharing | **`DEGRADED`** | DNS/LAN OK, `mDNSResponder` running (`PID 98`), `:22`/`:548`/`:5900`/`:4250`/`:4255` LISTEN, `smbd`/`AppleFileServer`/`ARDAgent`/`sshd` present; legacy `socketfilterfw` lacks `--getglobalstate` |
| 11 | Security, Certs, Cloud & `InternetAccounts` | **`PASS`** *(notes)* | CA store `258` root / `38` sys / `118` PEM, `5/5` `.iaplugin` bundles, `softwareupdate` 3-arch universal, OFC shims installed; **`spctl` missing (`[Errno 2]`)** |
| 12 | Built-in Scripting & X11 Runtimes | **`PASS`** | `osascript`, `python26`, `ruby`, `perl`, `sqlite3`, `tclsh` = **`6/6 PASS`**; `X11.app` & `/opt/X11` present |

---

## 3. Deep-Dive Breakdown of Newly Discovered Breakages

### 3.1 The `11 / 33` Broken `System Preferences` Panes (Native `PPC32` `dlopen RTLD_NOW`)
*Note: Re-verified explicitly under native `ppc` Python (`ARCHPREFERENCE=ppc`). The automated JSON capture initially hit universal-binary arch selection (`i386` under `reroute`) in the child worker; those `9` false `wrong architecture` entries (`DateAndTime`, `DesktopScreenEffectsPref`, `FibreChannel`, `Notifications`, `Profiles`, `SoftwareUpdate`, `Speech`, `StartupDisk` all **PASS** on native `ppc`!). The **real** native `PPC32` failures are `11/33`, caused by **exactly 3 missing symbols**:*

| Root Missing Symbol | Referencing Framework | Broken Preference Panes |
| --- | --- | --- |
| **`_KxmB0CKvgWt`** *(7 panes; `ofc_aos_nac_shim` immediately fixes 5/7)* | `AOSKit.framework` | `Accounts.prefPane`, `ParentalControls.prefPane`, `Security.prefPane`, `SharingPref.prefPane`, `iCloudPref.prefPane`, plus `PrintAndFax.prefPane` & `PrintAndScan.prefPane` (which then hit `_PMCreatePrinterInfoControllerPrivate`!) |
| **`_PMCreatePrinterInfoControllerPrivate`** *(2 panes, behind `_KxmB0CKvgWt`)* | Print/Scan framework | `PrintAndFax.prefPane`, `PrintAndScan.prefPane` |
| **`__ZoomWindowPreferences`** *(3 panes)* | `UniversalAccess.framework` | `Mouse.prefPane`, `Trackpad.prefPane`, `UniversalAccessPref.prefPane` (Accessibility) |
| **`_Dk7hjUuq`** *(1 pane)* | `MediaControlSender.framework` | `Displays.prefPane` |

### 3.2 Broken `PPC32` Frameworks & `Mail.app 6.6`
- **`AOSKit.framework` PPC32 dependents (`3` frameworks):** `AOSAccounts.framework`, `AOSUI.framework`, `InternetAccounts.framework`.
- **`KAdminClient.framework` (`PPC32`):** missing `___KerberosInternal_krb5int_buf_add`.
- **`KAdminServer.framework` (`PPC32`):** missing `___KerberosInternal_krb5_is_permitted_enctype` (referenced from `KDB5.framework`).
- **`/Applications/Mail.app` (`6.6`, `ppc`):** statically links `/System/Library/PrivateFrameworks/CoreMessage.framework/Versions/A/CoreMessage` and `/System/Library/PrivateFrameworks/IMAP.framework/Versions/A/IMAP` — **neither exists on `/` (`PPC32`)** (both exist only in `/usr/libexec/reroute/root64/` `x86_64`!).
- **Core `x86_64` Apps (`12/12` probed):** `Safari`, `Preview`, `QuickTime Player`, `Calendar`, `Notes`, `Reminders`, `FaceTime`, `Keychain Access`, `Audio MIDI Setup`, `Automator`, `iTunes`, and `App Store` all stayed alive `3 s` under `reroute64` with `0` `dyld` errors and `0` guest signals.

### 3.3 `LaunchDaemons` & `LaunchAgents` Crash-Loops & Missing Wrappers
- **System daemons crash-looping every `10` seconds (continuous CPU + log churn):**
  1. `com.apple.backupd` (`status 1`, **`234` repeats**): `Error (-1): Failed to set process label.` (Direct consequence of `sandbox_init()` returning `-1 ENOSYS` on `xnu-ml-ppc-kt`!)
  2. `edu.mit.Kerberos.krb5kdc` (`status 1`): `No such file or directory - while initializing database for realm LKDC:SHA1.F4BD38D124F8AAE1DA7024F74A939D4F5FE84566`.
- **Failing `user` Aqua LaunchAgents (`5`):**
  - `com.apple.ServiceManagement.LoginItems` (`status -10` / **`SIGBUS`**)
  - `com.apple.datadetectors.compiler` (`status -10` / **`SIGBUS`**)
  - `com.apple.ServerScanner` (`status -5` / `SIGTRAP`)
  - `com.apple.mrt.uiagent` (`status 255`)
  - `com.apple.Kerberos.renew.plist` (`status 1`)
- **Enabled plists pointing to missing `/` binaries (`6`):**
  - `com.apple.smbfs_load_kext.plist` (`/System/Library/Extensions/smbfs.kext/Contents/Resources/load_smbfs` — absent on both `/` & `root64`)
  - `com.apple.DictionaryPanelHelper.plist` (absent on both `/` & `root64`)
  - **4 `root64`-only agents lacking `/` `reroute64` wrappers:** `com.apple.ATS.FontValidator`, `com.apple.ATS.FontValidatorConduit`, `com.apple.helpd`, `com.apple.tiswitcher`.
- **Recurring `coreservicesd` noise:** `/dev/fsevents clone failed! (Invalid argument)` and `failed to fetch IOKit properties` for `/`, `/Volumes/G5Quad`, `/Volumes/burn`, `/private/var/run/ofc_ram`.

---

## 4. Prioritized Remediation Roadmap (For Review Before Changing Target)

- **`P0` — Stop the Two 10-Second Crash-Loops (Immediate CPU & Log Win):**
  - Disable `com.apple.backupd` (Time Machine is unsupported with `sandbox_init() == ENOSYS` & missing `tmutil`) and `edu.mit.Kerberos.krb5kdc` (missing `LKDC` DB) via `launchctl unload -w`.
- **`P0` — Unbreak `11 / 33` `System Preferences` Panes with 3 Minimal Shims:**
  1. Inject/bind `ofc_aos_nac_shim.dylib` (`_KxmB0CKvgWt`, `_nDYmeMqvWb`, `_t1BoNctgaUu66`) system-wide for PPC `AOSKit` consumers (live-verified to immediately fix **5 panes**: `Accounts`, `ParentalControls`, `Security`, `SharingPref`, `iCloudPref`, and unblock `PrintAndFax`/`PrintAndScan` to their second missing symbol).
  2. Provide stubs for `__ZoomWindowPreferences` (`UniversalAccess.framework` -> **3 panes**: `Mouse`, `Trackpad`, `UniversalAccessPref`), `_Dk7hjUuq` (`MediaControlSender.framework` -> **1 pane**: `Displays`), and `_PMCreatePrinterInfoControllerPrivate` (**2 panes**: `PrintAndFax`, `PrintAndScan`).
- **`P1` — Repair `user` `dslocal` Record & Home Ownership:**
  - Add `user`'s `generateduid` (`23B2CA18-0C22-4166-8FBD-C31BBEF423DF`) to `/Groups/admin` `GroupMembers`, set a valid `/Library/User Pictures/...` `Picture`, add `_writers_passwd` / `_writers_picture` / `_writers_realname`, `chown -R user:staff /Users/user/.ssh`, and deduplicate `security list-keychains`.
- **`P1` — Fix `Mail.app 6.6` Missing PPC Frameworks & Failing `user` Agents:**
  - Audit `Mail.app 6.6` (`CoreMessage` / `IMAP` missing on `/` — either replace `Mail.app` with `root64` `x86_64` `Mail.app` via `reroute64` or port missing `PPC` frameworks).
  - Triage the two `SIGBUS` (`-10`) agents (`com.apple.ServiceManagement.LoginItems`, `com.apple.datadetectors.compiler`) and disable/wrap the `4` missing `root64`-only LaunchAgents (`FontValidator`, `FontValidatorConduit`, `helpd`, `TISwitcher`).
- **`P2` — Kernel / Platform Backlog:**
  - Document `sandbox_init()` (`ENOSYS`), `/dev/fsevents`, `tmutil`/`spctl` absences, `KAdminClient`/`KAdminServer` Kerberos internal symbols, and `task_for_pid()` (`launchctl bsexec`) in RC1/RC2 release notes.
