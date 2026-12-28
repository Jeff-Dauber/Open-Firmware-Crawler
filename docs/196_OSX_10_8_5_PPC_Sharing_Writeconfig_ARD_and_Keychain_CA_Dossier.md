# 196 — OS X 10.8.5 PPC Sharing (`ofc_writeconfigd` / ARD) & Strictly Additive Keychain Root CA Dossier

**Date:** `2026-12-26`  
**Release:** `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`) paired with `OFC-BIOS v2.2.0`  
**Target:** `PowerMac11,2` (G5 Quad, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2)  
**Status:** **Live Verified & Bundled in RC1** (`ofc_osx_sharing_fix.py` + `ofc_writeconfigd` + `ab_lockfile_shim.dylib` + `ofc_keychain_certs.py v2.0.1`)  
**Related:** [195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md) · `194_RC1_Final_Execution_Plan_and_Agent_Tracker.md` · [185_10_8_5_OFC_v2_RC1_Release_Rollup_Changelog_and_Plan.md](185_10_8_5_OFC_v2_RC1_Release_Rollup_Changelog_and_Plan.md)

---

## 1. OS X `Sharing.prefPane` Restoration (`ofc_writeconfigd` + PPC ARD/VNC)

### 1.1 Forensic Root Causes Found on `10.8.5-OFC2`
Clicking checkboxes in `System Preferences -> Sharing` (Screen Sharing, Remote Management, Remote Login, File Sharing) did nothing due to **three** distinct `ML-PPC` hybrid defects:

1. **Missing `com.apple.systempreferences.writeconfig` Mach DO LaunchDaemon + ABI Mismatch:**
   - `Admin.framework` `12.2` (`Admin-553.3`, pure `ppc`) connects to Mach Distributed Objects service `com.apple.systempreferences.writeconfig` (`0x00031fcb`, waiting on notification `admin.writeconfig.started`).
   - `/System/Library/LaunchDaemons/com.apple.systempreferences.writeconfig.plist` was absent, and the installed `Admin.framework/Versions/A/Resources/writeconfig` binary was Snow Leopard `Admin-478.7` (legacy `NSTask` pipe protocol).
   - As a result, `self->_isAuthenticated` remained `0`, and every checkbox logged `...without first being authenticated`.
2. **`x86_64`/`i386`-Only `RemoteManagement` / `RemoteDesktop.bundle` on `/` (`disk0s4`):**
   - `RemoteDesktop.bundle`, `ARDAgent.app`, `AppleVNCServer.bundle`, `VNCPrivilegeProxy`, and `screensharingd.bundle` lacked a `ppc` slice (`dlopen ... no matching architecture`).
   - Native universal PPC donors exist on `10.5.8` (`9L31a`) for `RemoteDesktop.bundle`, `ARDAgent.app`, `AppleVNCServer.bundle`, and `VNCPrivilegeProxy`.
3. **`-[ABUserDefaults addressBookLockFile]: unrecognized selector`:**
   - Hit inside `-[AppleSharing_SharingService addIdentities:]` when clicking `[+]` under `"Only these users"`.

### 1.2 Architecture & Implementation
- **Native PPC Mach DO Daemon:** `tools/osx_sharing_ppc/ofc_writeconfigd.m` + `tools/osx_sharing_ppc/com.apple.systempreferences.writeconfig.plist` (implements `com.apple.systempreferences.writeconfig` + `admin.writeconfig.started` notification).
- **Compatibility Shim:** `tools/osx_sharing_ppc/ab_lockfile_shim.m` -> `ab_lockfile_shim.dylib` (supplies `-[ABUserDefaults addressBookLockFile]` selector).
- **Installer / Verifier:** `tools/ofc_osx_sharing_fix.py` (`--status`, `--apply`, `--selftest`; `10/10` unit tests PASS; live dogfood check `14_sharing_writeconfig` PASS).
- **Agent Screenshot Decision:** Keep lightweight one-shot `launchctl bsexec <login_pid> su - user -c "/usr/sbin/screencapture -x"` (`~0.2 s`, `0%` idle overhead) for automated benchmarks; keep interactive Screen Sharing (`TCP :5900`) **OFF** at steady state (verified ON -> `RFB 003.889` banner -> toggled OFF cleanly).

---

## 2. OS X Dual-Stack TLS / Certificate Store Architecture (`ofc_keychain_certs.py v2.0.1`)

### 2.1 Dual-Stack Trust Store Split
On OS X `10.8.5` PPC, two completely separate certificate stores govern TLS verification:

| TLS Stack / Callers | Certificate Store Path | Baseline Count | Post-RC1 Count |
| :--- | :--- | ---: | ---: |
| **Native Cocoa / `Security.framework` / `CFNetwork`** (`System Preferences`, `iCloud`, `App Store`, `Safari`, `Mail`) | `/System/Library/Keychains/SystemRootCertificates.keychain` + `/Library/Keychains/System.keychain` | `258` + `5` | **`258` + `38` (`291` unique)** |
| **CLI / OpenSSL / `curl` / Python** | `/etc/ssl/cert.pem` (and `/opt/local/share/curl/curl-ca-bundle.crt`) | `5` (`8,198 B`) | **`118` (`+113` appended)** |

> **Safety Constraint (Strictly Additive):** **ZERO** certificates are ever removed, modified, or distrusted from `SystemRootCertificates.keychain`, `System.keychain`, or `/etc/ssl/cert.pem`. `ofc_keychain_certs.py` enforces a hard post-check asserting `removed_count == 0` and automatically backs up `/Library/Keychains/System.keychain` to `/var/db/ofc_keychain_backup/System.keychain.bak` (and `/etc/ssl/cert.pem` to `/etc/ssl/cert.pem.ofc_pre_additive_bak`) prior to any change.

### 2.2 Critical Engineering Discovery: Python 2.6 Darwin 12 Post-`fork()` Spinlock
- `v2.0.0` of `ofc_keychain_certs.py` spawned `openssl x509` via `subprocess.Popen` once per PEM certificate across both bundles (`113 + 118 + 5 = ~236` `fork()`s). On Darwin 12 PPC `Python 2.6` framework builds, repeated `fork()`s entered a **99.7% CPU post-`fork()` malloc/GC spinlock** (`> 5m40s` hang!).
- **Fix (`v2.0.1`):**
  1. Replaced subprocess fingerprinting with a **pure-Python stdlib ASN.1 DER X.509 parser** (`_inspect_pem_der()`: `base64.b64decode` + `hashlib.sha1` + TLV walker for `tbsCertificate.validity` `UTCTime`/`GeneralizedTime` and `subject` RDNs `CN`/`C`/`O`/`OU`, Py2.5-safe with zero `bytearray` and Unicode-safe UTF-8 subject decoding).
  2. Wrapped `_run_cmd()` with `gc.disable()` / restore in `finally`.
  3. Result on live G5 Quad `Python 2.6`: **`--audit` dropped from `> 5m40s` hang to `1.226 s` total** (`0` hangs, `0` subprocess forks for fingerprinting)!
  4. `INSTALL_MODERN_ROOTS_SH` in `build_ofc_ml_10_8_5_community_dmg.py` prefers `/opt/local/bin/python3.12` (when present) before falling back to `/usr/bin/python`.

### 2.3 Live Audit & Apply Summary (`192.168.10.200`)
Sources merged and deduplicated by DER SHA-1 (`118` valid non-expired roots, `0` invalid, `0` expired skipped):
- `/usr/local/ofc/ofc_modern_roots.pem` (`113` certs, `223,646 B`)
- `/opt/local/share/curl/curl-ca-bundle.crt` (`118` certs, `185,838 B`)

```json
{
  "ok": true,
  "version": "2.0.1",
  "pre_sys_root_count": 258,
  "post_sys_root_count": 258,
  "pre_sys_kc_count": 5,
  "post_sys_kc_count": 38,
  "added_count": 33,
  "add_failed_count": 0,
  "removed_count": 0,
  "still_missing_count": 0,
  "etc_ssl_cert": { "existing_count": 5, "added": 113, "updated": true },
  "backup_kc_exists": true
}
```

### 2.4 Complete `/Library/Keychains/System.keychain` Inventory (`5` Pre-Existing + `33` Added)

**Pre-Existing `5` Roots (Untouched):**
- `DigiCert Global Root G2` (`DF3C24F9BFD666761B268073FE06D1CC8D4F82A4`)
- `DigiCert Global Root G3` (`7E04DE896A3E666D00E687D33FFAD93BE83D349E`)
- `GTS Root R1` (`E58C1CC4913B38634BE9106EE3AD8E6B9DD9814A`)
- `ISRG Root X1` (`CABD2A79A1076A31F21D253635CB039D4329A5E8`)
- `USERTrust RSA Certification Authority` (`2B8F1B57330DBBA2D07A6C51F70EE90DDAB9AD8E`)

**`33` Newly Added Modern Roots (`security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain`):**

| Root CA Label | SHA-1 Fingerprint |
| :--- | :--- |
| `AC RAIZ FNMT-RCM SERVIDORES SEGUROS` | `62FFD99EC0650D03CE7593D2ED3F2D32C9E3E54A` |
| `ANF Secure Server Root CA` | `5B6E68D0CC15B6A05F1EC15FAE02FC6B2F5D6F74` |
| `Autoridad de Certificacion Firmaprofesional CIF A62634068` | `0BBEC2272249CB39AADB355C53E38CAE78FFB6FE` |
| `BJCA Global Root CA1` | `D5EC8D7B4CBA79F4E7E8CB9D6BAE77831003216A` |
| `BJCA Global Root CA2` | `F42786EB6EB86D88316702FBBA66A45300AA7AA6` |
| `Certigna Root CA` | `2D0D5214FF9EAD9924017420476E6C852727F543` |
| `D-TRUST BR Root CA 1 2020` | `1F5B98F0E3B5F7743CEDE6B0367D32CDF4094167` |
| `D-TRUST BR Root CA 2 2023` | `2DB070EE7194AF696817DB79CE589FA06B96F787` |
| `D-TRUST EV Root CA 1 2020` | `61DB8C2159690390D87C9C128654CF9D3DF4DD07` |
| `D-TRUST EV Root CA 2 2023` | `A55BD8476C8F19F74CF46D6BB6C2798222DF548B` |
| `e-Szigno Root CA 2017` | `89D483034F9E9A48805F7237D4A9A6EFCB7C1FD1` |
| `e-Szigno TLS Root CA 2023` | `6F9AD5D5DFE82CEBBE3707EE4F4F52582941D1FE` |
| `emSign Root CA - G1` | `8AC7AD8F73AC4EC1B5754DA540F4FCCF7CB58E8C` |
| `OISTE Server Root ECC G1` | `3BF68B09AE2A927BBAE38D3F1195D9E6440C45E2` |
| `OISTE Server Root RSA G1` | `F700342594886831E434873F70FE86B3869FF06E` |
| `SecureSign Root CA14` | `DD50C0F779B3642E74A2B89D9FD340DDBBF0F24F` |
| `SecureSign Root CA15` | `CBBA83C8C15A5DF1F9736FCAD7EF2813064A077D` |
| `SwissSign RSA TLS Root CA 2022 - 1` | `81340ABE4CCDCECCE77DCC8AD457E245A0775DCE` |
| `SZAFIR ROOT CA2` | `E252FA953FEDDB2460BD6E28F39CCCCF5EB33FDE` |
| `Telekom Security TLS ECC Root 2020` | `C0F896C5A93B01062107DA184248BCE99D88D5EC` |
| `Telekom Security TLS RSA Root 2023` | `54D3ACB3BD5756F6859DCEE5C321E2D4AD83D093` |
| `Telia EC TLS Root CA v3` | `B4D607C2A595BC5BF4674DC9DC6F6F0A007AA535` |
| `Telia RSA TLS Root CA v3` | `B52E884E40C111FB50C7E24FAC182BBD6815D234` |
| `TrustAsia Global Root CA G3` | `63CFB6C1272B56E4888E1C239AB62E814724C3C7` |
| `TrustAsia Global Root CA G4` | `5773A5615D80B2E6AC3882FC680731AC9FB5925A` |
| `TrustAsia TLS ECC Root CA` | `B5EC39F3A16637AEC3059457E2BE11BEB7A17F36` |
| `TrustAsia TLS RSA Root CA` | `A54650C562EA959A1AA7046F1758C729533D03FA` |
| `TunTrust Root CA` | `CFE970840FE0730F9DF60C7F2C4BEE2046349CBB` |
| `TWCA CYBER Root CA` | `F6B11C1A8338E97BDBB3A8C83324E02D9C7F2666` |
| `UCA Extended Validation Root` | `A3A1B06F2461234AE336A5C237FCA6FFDDF0D73A` |
| `UCA Global G2 Root` | `28F97816197AFF182518AA44FEC1A0CE5CB64C8A` |
| `vTrus ECC Root CA` | `F69CDBB0FCF60213B65232A6A3913F1670DAC3E1` |
| `vTrus Root CA` | `841A69FBF5CD1A2534133DE3F8FCB899D0C914B7` |

*(The remaining `85` roots from the `118`-cert candidate set — including `ISRG Root X2`, `GTS Root R2–R4`, `Apple Root CA G2/G3`, `GlobalSign R3/R6/E46/R46`, `Microsoft RSA/ECC 2017`, `Amazon Root CA 1–4`, `Sectigo`, and `Certum` — were already present in `SystemRootCertificates.keychain` [`258` certs], left 100% untouched.)*

---

## 3. Verification & Safety Checks
- `tools/test_ofc_keychain_certs.py`: **`4/4` PASS** (strictly-additive AST guard forbidding `delete-certificate`/`remove-trusted-cert`, removed-cert gate fails properly, `notAfter` parser, pure-Python DER X.509 parser zero-fork test).
- `live_session/build_ofc_ml_10_8_5_community_dmg.py --selftest`: **PASS (`64` payload files, `223,646 B` CA bundle, zero lab leaks)**.
- `tools/run_rc1_live_dogfood_suite.py` (`v2.2.0`): check `14_sharing_writeconfig` and check `16_appstore_and_keychain_ca` verify both subsystems end-to-end.
