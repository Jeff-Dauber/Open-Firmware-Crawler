# 195 — OS X 10.8.5 PPC iCloud (`AOSKit` Missing-Symbol `dyld` Crash Guard) & App Store (`CommerceKit` `mdSemaphore`) Reversing & Fix Dossier

**Date:** `2026-12-26`  
**Release:** `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`) paired with `OFC-BIOS v2.2.0`  
**Target:** `PowerMac11,2` (G5 Quad, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2)  
**Status:** **Local Crashes & Deadlocks Fixed & Live Verified** (`ofc_icloud_pref_fix.py v2.0.1` + `ofc_aos_nac_shim.dylib` + `ofc_appstore_fix.py v2.0.1` + `ofc_commerce_mdfix.dylib`)  
**Related:** [196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md) · [185_10_8_5_OFC_v2_RC1_Release_Rollup_Changelog_and_Plan.md](185_10_8_5_OFC_v2_RC1_Release_Rollup_Changelog_and_Plan.md) · [186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md](186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md)

---

## 1. Executive Summary

Two independent **local** blockers prevented OS X `10.8.5` PowerPC users from getting past sign-in prompts in `System Preferences -> iCloud` and `App Store.app` / `storeagent`:

| Subsystem | Symptom | Root Cause Found | Fix Shipped (`v2.0.1`) | Live Verification |
| :--- | :--- | :--- | :--- | :--- |
| **iCloud Stage 1** | Instant `"Unauthorized client error"` | `rdar://11283627` — unsigned `System Preferences.app` rejected by `+[AOSConfig isClientValidationEnabled]` | `ClientValidationEnabled=false` across AnyUser, ByHost (`IOPlatformUUID`), and user `com.apple.AOSKit` domains + `com.ofc.icloudpref` LaunchDaemon | `aosconfig_validation_disabled: true`, `setup_init_http: 200` |
| **iCloud Stage 2** | Spinner then **silent fail** (no 2FA code, no auth error) | ML-PPC rebuilt `AOSKit.framework` (`ppc`) with `-undefined dynamic_lookup`, missing Apple's closed-source `libnac.a` (`_KxmB0CKvgWt`, `_nDYmeMqvWb`, `_t1BoNctgaUu66`) -> `dyld_fatal_error` `SIGTRAP` (`Trace/BPT trap: 5`) | `ofc_aos_nac_shim.dylib` (`ppc`, `compat 1.0.0`) injected via `LC_LOAD_DYLIB` into `com.apple.iCloudHelper` (`FREE_PAD = 1,368 B`) + optional `ofc_aos_nac_x64` probe helper | `gdb-967` breakpoint hit on `KxmB0CKvgWt`; `AOSKit` returns `NI error, status=-42001` -> `nil` cleanly; `com.apple.iCloudHelper` PID survives (`0` new `Trace/BPT trap: 5`) |
| **App Store / `storeagent`** | `10 s` / infinite stalls in `App Store.app` & `storeagent` | `com.apple.metadata.mds.plist` (Spotlight) is quarantined on `10.8.5-OFC2`. `CKSoftwareMap` (`root64` `CommerceKit` `Pisa-135.34`) waits on `_mdSemaphore` for `kMDQueryDidFinishNotification` which never fires | `ofc_commerce_mdfix.dylib` (`x86_64`, `compat 1.0.0`) with `_dyld_register_func_for_add_image`, injected via `LC_LOAD_DYLIB` into **both** `root64` `CommerceKit` (`FREE_PAD = 1,784 B`) and `root64` `storeagent` | `reroute64` probe logs `[OFC-APPSTORE] hooked -[CKSoftwareMap _startMDQuery]` & `signaling CKSoftwareMap _mdSemaphore ready` immediately; `bag_http: 200`; `0` new `mdSemaphore` timeouts |

---

## 2. iCloud Sign-In Stage 1: `rdar://11283627` XPC Client Validation

- **Path:** `System Preferences.app` (unsigned on `ML-PPC`) connects via XPC to `com.apple.iCloudHelper.xpc`.
- **Gate:** `+[AOSConfig isClientValidationEnabled]` checks `ClientValidationEnabled` in `com.apple.AOSKit` (defaults to `true`).
- **Fix ([`tools/ofc_icloud_pref_fix.py`](../osx-10.8.5-ofc/ofc_icloud_pref_fix.py) `v2.0.1`):**
  - Dynamically reads `IOPlatformUUID` from `ioreg -rd1 -c IOPlatformExpertDevice` (never hardcoded).
  - Writes `ClientValidationEnabled = false` atomically into:
    - `/Library/Preferences/com.apple.AOSKit.plist`
    - `/Library/Preferences/ByHost/com.apple.AOSKit.<IOPlatformUUID>.plist`
    - `~/Library/Preferences/com.apple.AOSKit.plist`
    - `~/Library/Preferences/ByHost/com.apple.AOSKit.<IOPlatformUUID>.plist`
  - Persists via `LaunchDaemon` `/Library/LaunchDaemons/com.ofc.icloudpref.plist` and saves original values to `/var/db/ofc_icloud_pref_backup.json` for `--rollback`.
- **Verbose Debug Logging:** `ofc_icloud_pref_fix.py --enable-debug-log` toggles `com.apple.AOSKit.LogLevel = 4` (read in `+[AOSConfig initialize]` @ `0x0000aea0`). `AOSKit` automatically scrubs `Authorization: Basic ...` and `password=...` via regex at `0x0002d449`. Always run `--disable-debug-log` after triage.

---

## 3. iCloud Sign-In Stage 2: Missing FairPlay `libnac.a` Symbols (`SIGTRAP`)

### 3.1 Forensic Crash Evidence
After Stage 1 passed, submitting credentials in `System Preferences -> iCloud` produced a spinner followed by a **silent failure** with no 2FA prompt sent to trusted devices. `/var/log/system.log` recorded:

```text
Dec 26 02:39:35 localhost com.apple.iCloudHelper[65871]: AOSKit ERROR: CFMessagePortCreateRemote failed (AOSPushRelay)
Dec 26 02:39:35 localhost com.apple.launchd[1] (com.apple.iCloudHelper[65871]): Job appears to have crashed: Trace/BPT trap: 5
Dec 26 02:39:35 localhost System Preferences[65848]: AOSKit ERROR: XPC CLIENT: ... Description: [Connection interrupted]
```

*(Note: `CFMessagePortCreateRemote failed (AOSPushRelay)` and `ApplePushService: Unable to bootstrap_look_up(com.apple.apsd)` are non-fatal warnings because `apsd` is `x86_64`-only in `root64` and is not loaded on `/`.)*

### 3.2 Disassembly of `AOSKit.framework/Versions/A/AOSKit` (`ppc`)
`AOSKit` was rebuilt in `ML-PPC` with `-undefined dynamic_lookup` without Apple's proprietary `libnac.a` client library, leaving three unresolved stubs:

| Symbol | Call Site | Role |
| :--- | :---: | :--- |
| `_KxmB0CKvgWt` | `0x0001a88c` | FairPlay `NACInit` (parses cert from `qualify/cert?ver=P3.13.0`) |
| `_nDYmeMqvWb` | `0x0001adcc` | FairPlay `NACKeyEstablishment` |
| `_t1BoNctgaUu66` | `0x0001ae6c` | FairPlay `NACSign` / finalize |

Trace through `-[AOSThreadManager runBuddyLoginThreadWithContext:]` (`0x0001712c`) and `-[AOSThreadManager _generateSignUpSessionInfoForClient:]` (`0x0001a4fc`):
1. `0x0001a794`: GETs `https://setup.icloud.com/setup/qualify/cert?ver=P3.13.0` (`HTTP 200` / `0xc8`).
2. `0x0001a88c`: Calls `bl sym.imp.KxmB0CKvgWt` → lazy binding fails in `dyld_fatal_error` → **`SIGTRAP` (`Trace/BPT trap: 5`)**, killing `com.apple.iCloudHelper` **before** any login POST leaves the Mac.
3. `0x0001a890`: `cmplwi r3, 0; beq 0x1a9f8; ... b 0x1a934` — **non-zero return (`-42001`) exits gracefully returning `nil`!**
4. `0x000174c4`: `lwz r5, 0x354(r31); cmplwi r5, 0; beq 0x174ec` — when session info is `nil`, `runBuddyLoginThreadWithContext:` skips attaching `X-Mme-Nas-Session` and proceeds directly to `[request setUsername:andPassword:]` (`0x00017500`) and `[request sendSynchronously]` (`0x00017510`).

### 3.3 Two-Layer Cure & Cross-Compiled Shims
1. **[`tools/icloud_ppc/ofc_aos_nac_shim.m`](../osx-10.8.5-ofc/shims/ofc_aos_nac_shim.m) → `ofc_aos_nac_shim.dylib` (`ppc`, `18,208 B`):**
   - Built via [`tools/icloud_ppc/build_wsl.sh`](../build-system/wsl-cross/recipes/icloud_ppc_build_wsl.sh) with **`-compatibility_version 1.0.0 -current_version 1.0.0`** (critical: `LC_LOAD_DYLIB` requests `1.0.0`; omitting this caused an immediate `dyld` version-mismatch abort caught during live testing!).
   - Zero `/root/` dylib references (`Foundation`, `libgcc_s.1.dylib`, `libSystem.B.dylib` only).
   - Exports `_KxmB0CKvgWt` (returns `-42001`), `_nDYmeMqvWb` (returns `-42001`), and `_t1BoNctgaUu66` (returns `0`).
   - Registers `_dyld_register_func_for_add_image` to swizzle `-[AOSThreadManager _generateSignUpSessionInfoForClient:]` regardless of dylib init order.
   - Supports optional opt-in `OFC_ENABLE_X64_NAC=1` delegation to `ofc_aos_nac_x64` (`15 s` watchdog, zero user credentials passed).
2. **[`tools/icloud_ppc/ofc_aos_nac_x64.c`](../osx-10.8.5-ofc/shims/ofc_aos_nac_x64.c) → `ofc_aos_nac_x64` (`x86_64`, `8,760 B`):**
   - Pure Darwin ABI binary that loads `root64` `AOSKit` under `reroute64`, downloads `qualifyCert` (`HTTP 200`, `2,385 B`), and invokes genuine `x86_64` `_KxmB0CKvgWt`.
   - **Honest FairPlay finding:** On PowerMac11,2 under `reroute64`, genuine `x86_64` `libnac.a` executes without crashing and returns `AOSKit ERROR: NI error, status=-44006` (device FairPlay provisioning mismatch in `root64` translation), so `OFC_ENABLE_X64_NAC` stays **off by default** to avoid a `2 s` wasted probe per login.
3. **Mach-O Injection (`ofc_icloud_pref_fix.py v2.0.1`):**
   - `com.apple.iCloudHelper` (`ppc`) has **`1,368 B` free header pad** (`hdr=28, ncmds=22, szcmds=2712, min_sect=4108`).
   - Atomically injects `LC_LOAD_DYLIB /usr/local/ofc/ofc_aos_nac_shim.dylib` (preserving original at `/var/db/ofc_icloud_backup/com.apple.iCloudHelper.orig` for `--rollback`).
   - Uses Py2.5-safe pure byte slicing (no `bytearray`) and wraps `subprocess.Popen` in `gc.disable()`/`finally` for Darwin 12 Python 2.6 `fork()` safety.

### 3.4 Live Verification Proof (`192.168.10.200`)
- **`rabin2 -l com.apple.iCloudHelper`:** `/usr/local/ofc/ofc_aos_nac_shim.dylib` present.
- **`gdb-967` live run (`-gdwarf-2` PPC32 probe):**
  ```text
  Breakpoint 1 at 0x543960
  Pending breakpoint 1 - "KxmB0CKvgWt" resolved
  Breakpoint 1, 0x00543960 in KxmB0CKvgWt ()
  #0  0x00543960 in KxmB0CKvgWt ()
  #1  0x00001a14 in main ()
  pc = 0x543960, lr = 0x1a14, r3 = 0x1f0c
  [OFC-NAC] swizzled -[AOSThreadManager _generateSignUpSessionInfoForClient:]
  GDB_RC=0
  ```
- **`AOSKit` runtime probe (synthetic dummy test account `ofc-probe-invalid@example.invalid` — zero real credentials):**
  - `AOSKit ERROR: NI error, status=-42001` → `AOS_TM_SESS=0x0` (returns `nil` cleanly, **zero `SIGTRAP`**).
  - `curl` POST to `https://setup.icloud.com/setup/prefpane/login` with OS X `10.8.5` `AOSKit/152.4` headers → **`HTTP=401`** (Apple server reachable and responds over native TLS!).
- **`com.apple.iCloudHelper` survival check:**
  - Before `1.0.0` `compatibility_version` fix: crashed every `10 s` (`PRE_CRASH=128`).
  - After deploying `ofc_aos_nac_shim.dylib` (`compat 1.0.0`): **`POST_CRASH=128` (`0` new `Trace/BPT trap: 5`)**; `PID 79664` stayed alive (`0.0%` idle CPU, `23 MB` RSS).

### 3.5 Practical 2026 Apple ID / 2FA Sign-In Notes & Honest Caveats
1. **Two-Factor Authentication (2FA):** On legacy OS X `10.8.5`, there is no modern `AuthKit` popup for the 6-digit code. Starting with **iOS 18+**, Apple hides `"Get Verification Code"` while the iPhone is online — turn **Airplane Mode ON (Wi-Fi OFF)**, open *Settings -> [Name] -> Sign-In & Security -> Two-Factor Authentication -> Get Verification Code*, then enter **`<Password><6DigitCode>`** (no space) into the password field.
2. **Legacy Mail / Contacts / Calendar (Working Path):** Generate an **App-Specific Password** at `https://account.apple.com` (*Sign-In and Security -> App-Specific Passwords*) rather than using your main Apple ID password, and configure `Mail.app` (`imap.mail.me.com:993` / `smtp.mail.me.com:587`), `Contacts.app` (`contacts.icloud.com`), and `Calendar.app` (`caldav.icloud.com`). See [197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md).
3. **Not Supported on `10.8.5` PPC:** Creating brand-new Apple IDs, Apple's `apsd` push notifications (`x86_64`-only `root64` daemon), iCloud Drive / Photos (modern APIs), and any server-side check requiring genuine Apple FairPlay/Anisette (`X-Mme-Nas-Session` / `SRP-6a` `gsa.apple.com`). **Transport & local crashes are 100% solved; upstream Apple policy/2FA remains Apple's side.**

### 3.6 Stage-3 Live Forensic Finding (`AOSErrorDomain Code=5002`, `IOPower:/` Intel `AppleSMC` & `Messages.app` / `FTServices`)
After fixing Stages 1 & 2, live sign-in tests in `System Preferences -> iCloud` (both bare password at `03:38:32`/`03:39:16` and `<Password><6DigitCode>` from iOS 18+ offline Airplane Mode TOTP at `03:51:48`) reached Apple's production servers in ~`14 ms` with **zero crash** and logged:

```text
Dec 26 03:51:48 localhost com.apple.iCloudHelper[84544]: AOSKit ERROR: Setup request failed,
  appleID=<REDACTED_EMAIL>,
  url=https://setup.icloud.com/setup/login_or_create_account,
  requestHeaders={
    "Accept-Language" = "en-us";
    Authorization = "Basic ...";
    "X-Aos-Accept-Tos" = false;
    "X-Mme-Client-Info" = "<PowerMac11,2> <Mac OS X;10.8.5;12F45-OFC1> <com.apple.AOSKit/152.4 (com.apple.systempreferences/12.0)>";
    "X-Mme-Country" = GB;
    "X-Mme-Timezone" = EST;
  },
  error=Error Domain=AOSErrorDomain Code=5002 ...
  UserInfo={HttpStatusCode=401, DialogInfo={ DialogType = Unknown; }},
  httpStatusCode=401, responseBody=(null)
```

- **Why the UI showed `"You can't sign in at this time"` (faster than before):**
  - `ofc_aos_nac_shim.dylib` skipped the ~`2 s` `qualify/cert` roundtrip and sent `POST https://setup.icloud.com/setup/login_or_create_account` directly.
  - Verified locally that PPC `-[AOSRequest addBasicAuth]` encodes `Authorization: Basic ...` bit-accurately against Python `base64.b64encode`.
  - Apple's `AppleHttpServer` returned `HTTP/1.1 401 Unauthorized` with **`Content-Length: 0`** (`responseBody = (null)`) instead of a 2012-era XML error plist. `AOSKit` maps an empty `401` body to `AOSErrorDomain Code=5002` (`DialogType = Unknown`), which `iCloudPref.prefPane` renders as `"You can't sign in at this time"`.
- **Disassembly of `root64` `AOSKit` `_KxmB0CKvgWt` (`0x00098230` -> `0x00021a40`, helpers `0x0001f750..0x0001fd2c`):**
  - Reads `IOPrimaryInterface` / `IOMACAddress` (`en0` is `IOPrimaryInterface = Yes`, `IOBuiltin = Yes` on `PowerMac11,2`), `IOPlatformSerialNumber`, and `IOPlatformUUID` (`0x0001f8ce..0x0001f92e`).
  - Queries **`IOPower:/`** (`0x0001fb3f..0x0001fbbf`) for Intel **`AppleSMC` keys**: **`Gq3489ugfi`**, **`Fyp98tpgj`**, and **`kbjfrfpoJU`**. Those hardware keys do not exist on PowerPC `AppleSMU`, causing genuine `x86_64` `libnac.a` to return **`-44006` (`0xffff541a`)**.
  - **Architectural boundary:** OFC does **not** spoof Intel `AppleSMC` attestation keys or emulate Apple's closed FairPlay/Anisette provisioning (`X-Mme-Nas-Session` / `SRP-6a`).
- **`Messages.app` (`iMessage` / `IDS`) Read-Only Recon:**
  - `/Applications/Messages.app/Contents/MacOS/Messages`: `x86_64` (`reroute64`).
  - `IMCore.framework`, `FTServices.framework`, and `ApplePushService.framework` have `ppc` slices on `/`, **but** `apsd` and `imagent` exist only as `x86_64` binaries under `/usr/libexec/reroute/root64/` with no `LaunchDaemon`/`LaunchAgent` plists installed.
  - `root64` `FTServices` (`0x0003316b`) requires `pushCertificate` (`apsd`), `IDCertificate`, and FairPlay **`validation-data`** (same Intel-SMC `NAC` attestation gate as `AOSKit`).
- **Additional `system.log` bug noticed at `03:51:31` -> FIXED in [197_](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md):**
  - `IAPluginManager couldn't create bundle from path: /System/Library/InternetAccounts/{Mail,AddressBook,Notes}.iaplugin` -> resolved by shipping native PPC32 dual-mode GC (`-fobjc-gc`, `0x00000002`) `.iaplugin` bundles!

---

## 4. App Store & `storeagent`: `CKSoftwareMap` `mdSemaphore` Deadlock

### 4.1 Forensic Root Cause
`App Store.app` (`1.2.2`, `x86_64`) and `storeagent` (`x86_64`) execute on PowerPC via `reroute64`, which maps `/System/Library/...` to `/usr/libexec/reroute/root64/System/Library/...`.

- `/Users/user/Library/Logs/appstore.log` recorded **`9` occurrences** of `timed out waiting for mdSemaphore`.
- Disassembly of `root64` `CommerceKit.framework/Versions/A/CommerceKit` (`Pisa-135.34`):
  - `-[CKSoftwareMap _startMDQuery]` (`0x0002f4f8`) and `-[CKSoftwareMap _queryDidFinish:]` (`0x0002f694`) create `_mdSemaphore = dispatch_semaphore_create(0)` and wait on `MDQueryExecute` (`kMDItemAppStoreHasReceipt == 1`).
  - Because `com.apple.metadata.mds.plist` (Spotlight) is quarantined in `/Library/OFC_Quarantine_10_8_5_Daemons/` to prevent first-boot CPU/thermal storms on G5 LCS hardware, `kMDQueryDidFinishNotification` **never fires**, stalling every `CKSoftwareMap` caller (`storeagent` **and** `App Store.app` in-process!) for `10 s` or deadlocking permanently.

### 4.2 Fix & Architecture ([`tools/appstore_ppc/ofc_commerce_mdfix.c`](../osx-10.8.5-ofc/shims/ofc_commerce_mdfix.c) + [`tools/ofc_appstore_fix.py`](../osx-10.8.5-ofc/ofc_appstore_fix.py) `v2.0.1`)
- **`ofc_commerce_mdfix.dylib` (`x86_64`, `9,752 B`, `compatibility_version 1.0.0`, pure Darwin ABI):**
  - Probes `bootstrap_look_up(bootstrap_port, "com.apple.metadata.mds")`. **If Spotlight IS running**, delegates straight to the original `_startMDQuery` untouched.
  - **If Spotlight is offline**, swizzles `-[CKSoftwareMap _startMDQuery]` and `-[ISSoftwareMap _startMDQuery]` (registered via `_dyld_register_func_for_add_image` so load order never matters) to initialize `_applications`, set `_isLoaded = 1`, and immediately call `dispatch_semaphore_signal(_mdSemaphore / _loadSemaphore)`.
- **Dual-Target Mach-O Injection (`ofc_appstore_fix.py v2.0.1`):**
  - Injects `LC_LOAD_DYLIB /usr/local/ofc/ofc_commerce_mdfix.dylib` into **both**:
    - `/usr/libexec/reroute/root64/System/Library/PrivateFrameworks/CommerceKit.framework/Versions/A/CommerceKit` (`FREE_PAD = 1,784 B`, `cmdsz = 64`, `pad_remaining = 1,720 B` — covers `App Store.app`, `storeagent`, and all `x86_64` `CommerceKit` clients!)
    - `/usr/libexec/reroute/root64/System/Library/PrivateFrameworks/CommerceKit.framework/Versions/A/Resources/storeagent`
  - Original backups saved at `/var/db/ofc_appstore_backup/{CommerceKit,storeagent}.r64.orig` for `--rollback`.

### 4.3 Live Verification Proof (`192.168.10.200`)
- **`ofc_appstore_fix.py --apply`:** `ok: true`, `commercekit_patched: true`, `storeagent_patched: true`, `bag_http: 200` (`https://init.itunes.apple.com/bag.xml?ix=6`).
- **`reroute64` live probe (`+[CKSoftwareMap currentMap]`):**
  ```text
  PRE_TO=9
  [OFC-APPSTORE] hooked -[CKSoftwareMap _startMDQuery]
  [OFC-APPSTORE] mds offline; signaling CKSoftwareMap _mdSemaphore ready
  [OFC-APPSTORE] mds offline; signaling CKSoftwareMap _mdSemaphore ready
  POST_TO=9
  ```
  Completed immediately (`< 100 ms`, zero `10.0 s` hang, **`0` new `timed out waiting for mdSemaphore` entries**).
- **Honest App Store Boundary:** Local `CommerceKit` deadlocks and TLS root trust ([196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)) are fixed; upstream `buy.itunes.apple.com` purchase/download endpoints still enforce Apple's server-side Anisette (`X-Apple-I-MD*`), FairPlay/SAP, and modern 2FA policies.

---

## 5. Offline & CI Regression Coverage
- `tools/test_ofc_icloud_pref_fix.py`: `4/4` PASS (Py2.6+ AST clean, zero `bytearray`, rollback verified)
- `tools/test_ofc_appstore_fix.py`: `3/3` PASS (dual `CommerceKit` + `storeagent` patch/idempotency/rollback, PPC BE + x86_64 pad refusal)
- `tools/run_rc1_live_dogfood_suite.py` (`v2.2.0`): `15_icloud_signin_xpc_gate` (requires `nac_shim_present` + `helper_nac_patched` + `aosconfig_validation_disabled` + `HTTP 200`) and `16_appstore_and_keychain_ca` (requires `commercekit_patched` + `storeagent_patched` + `bag_http == 200` + `sys_root_count >= 258` + `missing_count == 0`).
