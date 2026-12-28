# 197 — OS X 10.8.5 PPC `InternetAccounts` (`.iaplugin`), Official iCloud IMAP/SMTP/CardDAV/CalDAV & Local Open-Weight LLM Eval Dossier

**Date:** `2026-12-26`  
**Release:** `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`) paired with `OFC-BIOS v2.2.0`  
**Target:** `PowerMac11,2` (G5 Quad, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2)  
**Status:** **Live Verified & Bundled in RC1** (`ofc_internet_accounts_fix.py v2.0.0`, `15/17` dogfood `0 FAIL`, `68` DMG payload files)  
**Related:** [195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md) · [196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md) · `captures/local_llm_rc1_bug_eval.json`

---

## 1. Native PPC32 `InternetAccounts` Plugins (`Mail`, `AddressBook`, `Notes`)

### 1.1 Forensic Root Cause (`system.log` `03:51:31`)
Every time PPC `System Preferences.app` opened `iCloud` or `Internet Accounts`, it logged:

```text
System Preferences[84531]: *** IAPluginManager couldn't create bundle from path: /System/Library/InternetAccounts/Mail.iaplugin
System Preferences[84531]: *** IAPluginManager couldn't create bundle from path: /System/Library/InternetAccounts/AddressBook.iaplugin
System Preferences[84531]: *** IAPluginManager couldn't create bundle from path: /System/Library/InternetAccounts/Notes.iaplugin
```

Read-only inspection of `192.168.10.200` showed:
- `/System/Library/InternetAccounts/` on `/` contained **only** `Calendar.iaplugin` (`ppc`) and `iCloud.iaplugin` (`ppc`).
- `Mail.iaplugin`, `AddressBook.iaplugin`, and `Notes.iaplugin` existed **only** as `x86_64` bundles under `/usr/libexec/reroute/root64/System/Library/InternetAccounts/`.
- Both `InternetAccounts.framework` (`ppc`) and `Calendar.iaplugin` (`ppc`) carry **`__OBJC,__image_info = 0x00000002`** (`OBJC_IMAGE_SUPPORTS_GC`, compiled with `-fobjc-gc` dual-mode GC+RR).
- Root framework version skew: `Message.framework` on `/` is Leopard `10.5.8` **`3.6 (936)`** (not Mountain Lion `1510` / `CoreMessage.framework`), `AddressBook.framework` is `7.1 (1170)` (`ppc`), and `Notes.framework` is `x86_64`-only (`Notes.app` runs under `reroute64`).

### 1.2 Native PPC32 Fix & Build Artifacts (`tools/internet_accounts_ppc/`)
- **`ia_stub.m`:** Minimal link-time stub dylib (`-fobjc-gc`, `-compatibility_version 1.0.0`) used solely in `/tmp` during WSL2 cross-linking so each bundle records a clean two-level Mach-O reference to `/System/Library/PrivateFrameworks/InternetAccounts.framework/Versions/A/InternetAccounts` (zero `/root/` or `/tmp/` refs).
- **`ofc_iaplugins.m`:** Compiled 3 times (`-DIA_TARGET_MAIL`, `-DIA_TARGET_AB`, `-DIA_TARGET_NOTES`, `-arch ppc -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 -fobjc-gc -bundle`):
  - **`Mail.iaplugin`** (`17,868 B`, `MailIAPlugin : IADataPlugin`, `com.apple.mail.iaplugin`, `1510`) — resolves `kIAProviderMail` (`com.apple.account.mail`) & `kIAServiceIMAP`/`POP`/`ExchangeMail` via `dlsym`, reads local `MailAccounts` read-only.
  - **`AddressBook.iaplugin`** (`13,312 B`, `AddressBookIAPlugin : IADataPlugin`, `com.apple.contacts.iaplugin`, `1170`) — resolves `kCSInternetAccountProviderAddressBook` (`com.apple.account.addressbook`), queries `ABAccountRepository` if loaded.
  - **`Notes.iaplugin`** (`13,240 B`, `NotesIAPlugin : IADataPlugin`, `com.apple.Notes.iaplugin`, `107`) — resolves `kIAProviderNotes` (`com.apple.account.notes`), allowing PPC `IAPluginManager` to load cleanly while `Notes.app` (`x86_64`) continues using `root64` `Notes.iaplugin`.
- **Installer & Verifier:** [`tools/ofc_internet_accounts_fix.py`](../osx-10.8.5-ofc/ofc_internet_accounts_fix.py) (`v2.0.0`, Py2.5/2.6/3-clean pure ASCII, `--apply`, `--status`, `--rollback`, `--print-icloud-guide`, `--selftest`; unit tests `test_ofc_internet_accounts_fix.py` `2/2` PASS).

### 1.3 Live Verification on `192.168.10.200`
- All 3 PPC bundles passed `otool -hv` (`MH_MAGIC PPC BUNDLE`), `otool -s __OBJC __image_info` (`00 00 00 02`), and zero `/root/`/`/tmp/` dylib refs.
- Live `initWithBundle:` probe:
  ```text
  OK PLUGIN=Mail cls=MailIAPlugin provType=com.apple.account.mail uids=( )
  OK PLUGIN=AddressBook cls=AddressBookIAPlugin provType=com.apple.account.addressbook uids=( )
  OK PLUGIN=Notes cls=NotesIAPlugin provType=com.apple.account.notes uids=( )
  ```
- `ofc_internet_accounts_fix.py --apply` → **`ok: true`**, `principal_classes_ok: true` (`MailIAPlugin`, `AddressBookIAPlugin`, `NotesIAPlugin`, `CalInternetAccountsPlugin`, `CastlePlugin`), `imaps_993_ok: true`, `smtp_587_ok: true`, `carddav_tls_ok: true`, `caldav_tls_ok: true`.
- Dogfood Suite `v2.3.0` check `17_internet_accounts_and_icloud_dav_tls`: **`PASS`** (`15/17 PASS, 2 XFAIL_KNOWN, 0 FAIL, 0 SKIP`).

---

## 2. Official Apple App-Specific Password Sync Setup (`10.8.5` PPC)

Verified natively on `192.168.10.200` using OS X's own `CFStream` / `NSURLConnection` + our `+33` modern Root CAs ([196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)) — **no FairPlay / Intel `AppleSMC` attestation required**:

| App | Protocol | Server / Port | Live Native OS X `10.8.5` PPC Verification |
| :--- | :--- | :--- | :--- |
| **Mail.app** (Incoming) | IMAP SSL | `imap.mail.me.com:993` | `CFStream` `open=1`, `172 B` `* OK [CAPABILITY ... IMAP4rev1 ... AUTH=PLAIN ...]` |
| **Mail.app** (Outgoing) | SMTP TLS | `smtp.mail.me.com:587` | `220 iCloud SMTP - outbound.qs.icloud.com 3.10.5` |
| **Contacts.app** | CardDAV HTTPS | `contacts.icloud.com:443` | `NSURLConnection` TLS verified (`-1012` = HTTP 401 auth challenge) |
| **Calendar.app** | CalDAV HTTPS | `caldav.icloud.com:443` | `NSURLConnection` TLS verified (`HTTP 403` WebDAV endpoint) |

*Steps:* Sign in at `https://account.apple.com` -> *Sign-In and Security* -> *App-Specific Passwords* -> generate `xxxx-xxxx-xxxx-xxxx`, then enter your full Apple ID email + that App-Specific Password directly inside **Mail.app**, **Contacts.app**, and **Calendar.app**. (Run `python /usr/local/ofc/ofc_internet_accounts_fix.py --print-icloud-guide` on target anytime.)

---

## 3. Local Open-Weight LLM 6-Case Blind RC1 Debugging Benchmark

**Tool:** `tools/eval_local_llm_rc1_bugs.py` (`v1.0.0`, loopback-only `http://127.0.0.1:11434`, `temp=0.0`, `think=False`, `num_predict=1024`, `num_ctx=8192`)  
**Raw Report:** `captures/local_llm_rc1_bug_eval.json`  
**Shared With:** Open Weight thread (`b540f444-e8f9-4e83-b788-eb86d803c86f`) — both models cleanly unloaded (`keep_alive: 0`) afterward.

| Case | Topic (From Real Solved RC1 Bugs) | `qwen3.5:9b` | `qwen3.5:35b-a3b` | Key Finding / Blind Spot |
| :--- | :--- | :---: | :---: | :--- |
| `RC1-EVAL-01` | `dyld` `compatibility_version 1.0.0` & `_dyld_register_func_for_add_image` | **`0/10`** (`61.4s`) | **`0/10`** (`54.3s`) | `9b` hallucinated `dyld_register_func_for_add_dependency`; `35b` used hex `0x00010000` & guessed `_objc_init()` |
| `RC1-EVAL-02` | `CommerceKit` `_mdSemaphore` Spotlight quarantine | **`3/10`** (`12.7s`) | **`6/10`** (`3.6s`) | `9b` hallucinated `bootstrap_check_alive` + `storeagent.dylib`; `35b` nailed `bootstrap_look_up` & `dispatch_semaphore_signal` |
| `RC1-EVAL-03` | Darwin Py2.6 `fork()`+GC spinlock & **exec-tested** Py2.5/3 `pem_sha1_hex` | **`8/10`** (`6.9s`) | **`8/10`** (`8.9s`) | **Both passed live code execution (`exec_exact_sha1_match`, Py2.5-clean)!** Neither suggested `gc.disable()` or pure-Python DER |
| `RC1-EVAL-04` | `Admin-553.3` `writeconfig` Mach DO vs `Admin-478.7` | **`6/10`** (`2.0s`) | **`6/10`** (`3.8s`) | Both nailed `LaunchDaemon` + arch mismatch; missed exact name `com.apple.systempreferences.writeconfig` |
| `RC1-EVAL-05` | `.iaplugin` `-fobjc-gc` (`0x2`) & `Message.framework` `936` vs `1510` | **`6/10`** (`3.4s`) | **`6/10`** (`5.8s`) | Both nailed `MH_BUNDLE` + ABI skew; neither mapped `0x00000002` to `-fobjc-gc`; `35b` confused `936` with `10.8` |
| `RC1-EVAL-06` | `AOSErrorDomain 5002` empty `401` + iOS 18 TOTP + `IMAPS`/`DAV` | **`2/10`** (`5.0s`) | **`5/10`** (`9.6s`) | `9b` hallucinated `*.mail.icloud.com`; `35b` nailed `imap.mail.me.com:993` & `smtp.mail.me.com:587`; neither knew iOS 18+ Airplane Mode TOTP |
| **TOTAL** | **60 points across 6 blind RC1 cases** | **`25/60` (`41.7%`)** | **`31/60` (`51.7%`)** | **`+10.0%` for `35b-a3b`**, strong Python coding, clear Darwin/Mach-O SFT gaps |

### Recommended Next Steps for Local Open-Weight Fine-Tuning
1. Ingest `docs/195_`, `docs/196_`, and `docs/197_` as grounded SFT/RLVR training cases targeting exact Darwin/Mach-O/Mach-IPC API names (`-compatibility_version 1.0.0`, `_dyld_register_func_for_add_image`, `-fobjc-gc`, `bootstrap_look_up`, `com.apple.systempreferences.writeconfig`, `gc.disable()`, `imap.mail.me.com:993`).
2. Re-run `eval_local_llm_rc1_bugs.py` with `think=True` to measure whether reasoning traces recover `RC1-EVAL-01` and `RC1-EVAL-05`.
