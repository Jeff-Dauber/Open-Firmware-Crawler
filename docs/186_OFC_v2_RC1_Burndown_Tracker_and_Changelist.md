# 186 — `10.8.5 OFC (v2 RC1)` Release Burndown Tracker, Changelist & Technical Decisions

**Date:** `2026-12-25`  
**Release:** `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`) paired with `OFC-BIOS v2.2.0`  
**Goal:** Close RC1 gating items, execute RC1 testing waves, then ship **RC2** (final) with Bug Report backend, Patreon, `LICENSE`/`PRIVACY.md`, and wave bug fixes.  
**Open Decisions (Resolved):** `188_OFC_v2_Open_Decisions_Hold_Sheet.md` (1A, 2+EULA, 3B, 4 all executed live)  
**Search-Party & Live Dogfood Report:** [189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md](189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md)  
**Wave 27 `6 GB` Benchmark, `gdb-967`/`r2`/Mach v2 & Whole-Team Analysis:** [190_OFC_Net_RC1_Automated_Bench_Debugger_Capture_and_Team_Analysis.md](190_OFC_Net_RC1_Automated_Bench_Debugger_Capture_and_Team_Analysis.md) (`w27_rc1_6gb_live.json`)  
**`OFC-Net v2.27.0` + RAM Governor `v2.0.0` + Visual/`>1 min` YT Verification:** [191_OFC_Net_v2_27_0_RAM_Governor_Visual_Load_and_Long_YT_Verification.md](191_OFC_Net_v2_27_0_RAM_Governor_Visual_Load_and_Long_YT_Verification.md) (`w27_v227_6gb_visual.json`)  
**`OFC-Net v2.27.1` + Exclusive Optical S/PDIF Loopback & A/V Sync + True E2E Load + `32.0 min` YouTube Soak:** [192_OFC_Net_v2_27_1_True_Load_Optical_Loopback_and_30Min_YT_Verification.md](192_OFC_Net_v2_27_1_True_Load_Optical_Loopback_and_30Min_YT_Verification.md) (`w28_v2271_suite_a_optical.json`, `w28_opt_mon_long_32m.json`)  
**Visual Proofs:** `captures/ofc_bios_v2_build/live_rc1_f8_readme_fixed.png` (live `[F8] README` zero overlap + `8. [F7] Net/Vault/Log`) · `OFC-Companion v2.0.1` (`OFCStatusView`: untruncated `● OFC 47C | MC` + EULA dialog verified live) · **Recovery & Live Dogfood Report:** [189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md](189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md)

---

## 1. RC1 -> RC2 Release Burndown Tracker

| Item | Area | Status | Notes / Evidence |
| :--- | :--- | :---: | :--- |
| Remove Qwen / `ofc_diag_verifier` / `layer0` from release manifest & `docs/185_` | Release Hygiene | **Done** | Removed from `config/ofc_release_manifest.json` & `docs/185_` (`§11 -> §10`) |
| Park S/PDIF & Optical Modem (`[O]`, `ofc_spdif_optical_modem.py`) | BIOS / DMG | **Parked** | Removed from active BIOS UI, DMG payload, manifest (awaits hardware RX detector) |
| Park `OFC-Store` (`ofc_catalog.json`/`ofc-pkg`/`ofc_sucatalog_server.py`) | Services | **Parked** | Cleaned `tools/test_apple_native_services.py` (`v2.1.0`) & `docs/185_` (RC2 target) |
| Bug Report & Patreon & Upload ROM backends | Services / UI | **Deferred to RC2** | Stubbed honestly in `OFCCompanion.m`, `mission_control_modules.json`, `README.md` |
| Retire obsolete `tools/check_w17_binary_gate.py` | OFC-Net | **Done** | Deleted; ref removed from `docs/185_` |
| `OFC-Net` `AppleATDecoder.cpp:598-608` BE endianness fix | OFC-Net | **Done** | Added `kLinearPCMFormatFlagIsBigEndian` under `__BIG_ENDIAN__/__ppc__/__POWERPC__` (both `OFC-Net/platform` and `patches/ofc_net/73_`) |
| `73_apple_at_vda_ppc.patch:171-175` `supportsAudio` gate | OFC-Net | **Done** | Changed unconditional `true` -> `sInitialized` (still works without CoreMedia on PPC) |
| Reconcile 6 dirty `OFC-Net/platform` files | OFC-Net | **Done** | Audited & preserved working audio/shield fixes (`AudioStream.cpp`, `CubebUtils.cpp`, `GraphDriver.cpp`, `cubeb_audiounit.cpp`, `nsHttpChannel.cpp`, `toolkit/components/moz.build`); zero pushes |
| Fix `ofc_bios_v2.fth` `_v12_go_nvme` single-backslash `BootX` trap | OFC-BIOS | **Done** | Replaced with dynamic `_b2_fndp` + `\:tbxi` (`$boot`) — zero `BootX` `FailToBoot(2)` traps |
| Fix 16 hardcoded `hd:3,\` refs in `build_ofc_bios_v2_shell.py` | OFC-BIOS | **Done** | Added `_b2_pstr`/`_b2_fndp`/`_b2_ld` dynamic `hd:2..9` discovery for parallel installs (`51,301 B`, `3fa5cdb6...`, `PASS=15 FAIL=0`, `0` stack errors) |
| Clean stale `OFC1`/`.200`/`v2.1`/`F1-F7`/`[G]3D`/`c0a80a64`/`0x2000000` strings | OFC-BIOS | **Done** | Cleaned in shell & preview; `[F5]` OC locked (`oc5-unlocked=0`), `[F6][N]` labeled `[UNTESTED]`, 3D parked |
| Fix `[F8] README` right-pane text overlap (`swap -> rot`) + `_rm_runsrch` + `6px` cursor | OFC-BIOS | **Done** | Fixed `_rm_sec`/`_rm_bl` (`swap`->`rot`), removed dead `_rm_emit`, fixed `_rm_ql 6 * +`, cleared `_rm_exp` in `_rm_runsrch`, parked `[O]`; `29,206 B` (`848fe7bd...`), bounds check `163/163` PASS |
| Sync `PowerMac11,2` `--force-overwrite-nvramrc` guard | OFC-Link | **Done** | Synced into `captures/ml_ppc_ofc1_build/install_ofc_link_local.py` (matching SHA-256) |
| Aftermarket cooling override (CPU complex ONLY) | Thermal / Safety | **Done** | `ofc_aftermarket_cooling_override.sh` + `ofc_thermal_guard.py` read `/etc/ofc_aftermarket_cooling.conf` while preserving NB (`U4`), SB (`Shasta`), and board sensors; `test_ofc_thermal_guard.py` **`9/9` PASS** (incl. `load_aftermarket_conf()` test) |
| Clean `X64_PCACHE_SYNC=1` across all sites | `reroute64` | **Done** | Removed from DMG builder, `apply_community_ofc1.py`, provisioner, `step3_apply_ofc1_fixes.py`, `launchd.conf.ofc1`, READMEs |
| Upgrade DMG builder (`12F45-OFC2-RC1`) & Desktop `OFC Tools` bundle | DMG / Packaging | **Done (selftest)** | **`64`** payload files verified (`223,646 B` CA bundle), zero lab leaks, zero `X64_PCACHE_SYNC`, `80/64/86 C` fallback, native-only <THIRD_PARTY_GAME> gate (no Wine/X11), `OFC_CyberGrid.saver`, wallpaper/boot splash, `UNTESTED/` (`ofc_universal_gpu_pkg.py`, `AGP_G5_UNTESTED.md`) |
| `OFC-Companion` v2.0.0 top-bar CPU temp + MC status + dynamic IP + `docs/161` shortcuts | Companion App | **Done (LIVE on `192.168.10.200`)** | Updated `OFCCompanion.m` -> PPC32 Mach-O (`42,028 B`, `0` `/root/` refs, binary `f22db23d...`) -> `OFC-Companion.app.tar.gz` (`1b9dd235...`, `17,010 B`). Fixed `probe_mc_link()` single-`read()` TCP split bug vs Python `BaseHTTP/0.6` (`FIRST_RECV_HAS_BODY=4 HDR_ONLY=6`) + `refresh_link_state_locked()` (`update_outbound_ts` flag; reset stale `mc_rtt_ms=-1` on `mc-push`). **Live verified on `192.168.10.200`:** deployed to `/Applications/OFC-Companion.app` (`user:staff`, `1.1.1` backup at `/tmp/OFC-Companion.app.bak_111`), reloaded via `org.ofc.companion.plist` (UID 502 Aqua, PID `76833`). `/status` (both `127.0.0.1:4250` & `192.168.10.200:4250`): `"version":"2.0.0"`, `7/7` consecutive `"2-way"` after initial MC discovery (`hb_seq:4->7`, `mc_rtt_ms:3->2`, `cpu_temp_c:62.9..68.5`, `mc_version:"v2.4"`, `ofc_bios_version:"OFC-BIOS v2.2.0"`) |
| `mission_control_modules.json`, `ofc_supervisor.py`, `Launch_OFC_Mission_Control.bat` `v2.4` + module `VERSION` constants | Mission Control | **Done** | Synced to `v2.4.0` / `12F45-OFC2-RC1`; added `VERSION = "2.0.0"` to `ofc_card_affinity_balancer.py`, `ofc_osx_system_accelerator.py`, `ofc_yt_bridge.py` |
| `docs/185_` `5x 190 ms` -> `5x 400 ms` (`0x190`) + AGP G5 `UNTESTED` | Docs | **Done** | Fixed in `docs/185_` & `config/ofc_release_manifest.json` |
| `apple-gdb-1824` -> superseded by Apple Leopard PPC32 `gdb-967` | Toolchain | **Done (LIVE: `gdb-967`, `-gdwarf-2` PASS)** | `gdb_apple1824_ppc32_fixed` (`e95b48ac...`, backup at `/opt/ofc_ports/bin/gdb-1824.bak`) superseded by `captures/gdb_apple967_ppc32` (`3,712,864 B`, `3a89b36d...`, `GNU gdb 6.3.50.20050815-cvs`). **Live audit (`docs/189_`):** **`-gdwarf-2` (`gcc -c` keeping `.o`) PASS** (`break dbg_test.c:4`, `bt 2`, regs, `set variable x = 42`, `RESULT=42`; no `.dSYM` needed!). **`-gstabs` caveat:** GCC 10.5.0 + `ld64`/`ld-97` leaves `N_SLINE` unrelocated (`0x0..0x28`) **only** for the first function at `.o` offset `0x0`; subsequent functions and `break *addr` hit cleanly |
| `radare2 5.9.8` live dogfood | Toolchain | **PASS (`_de` decode-only)** | `rabin2 -I` (`ppc`/`mach0`), `rafind2` (`0x4`), `rasm2 -d` (`nop`/`blr`) live PASS; PPC *assembly* (`-e`) absent without `r2pm -ci vasm` (see `docs/189_`) |
| `2026-12-25` 15-binary truncation & `maxproc` hang recovery | Incident / Live | **Recovered (`15/15` verified; `8/10` dogfood)** | See [189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md](189_RC1_OnTarget_Search_Party_and_Dogfood_Report.md): `15/15` SHA-256 verified, `0` unexpected truncated files, `OFC-Companion` live SHA-256 matches (`f22db23d...`), `/etc/launchd.conf:3` still has inert `setenv X64_PCACHE_SYNC 1` leftover; live `/usr/local/ofc/ofc_thermal_guard.py` (`dd90ae27...`, lines `266`/`324`/`346`) trails local (`1e765b1d...`, lines `322`/`385`/`408`); RC2 task: sync + replace `ioreg` `fork()` with in-process `ctypes` `IOKit` + fail-safe `VAL_REDUCED` |
| Full `12F45-OFC2-RC1` UDZO DMG build on OS X host | Release Build | **Untested** | Requires running `build_ofc_ml_10_8_5_community_dmg.py --build-live` on OS X host w/ `ML-PPC-alpha-r3c.dmg` |
| Live re-test of `OFC-BIOS v2.2.0` (`3fa5cdb6`), `[F8] README` (`848fe7bd`), `OFC-Companion v2.0.0` | Live Testing | **Staged / Companion LIVE** | `OFC-Companion v2.0.0` **LIVE verified** (`/status` `7/7` `"2-way"` after MC push, `mc_rtt_ms:2..3`). `OFC-BIOS v2.2.0` + `[F8] README` **dry-staged & Py2.5 SHA-256 verified** (`--selftest` `15/15 PASS`, `0` collisions; `--run-live --dry-stage-only` `19/19` files verified, `/ofc_dumps.vault` initialized, `0` boot-flips, `0` reboots; built-in housekeeping ran `chown root:admin / /Library`, defensive `nvram -d load-size`/`aapl,debug-mb`, `launchctl load -w ssh.plist`). On-screen boot/visual check still **Untested** (no `--flip-boot` or reboot yet) |
| `AGP G5` (`PowerMac7,2/7,3/9,1`) & `ofc_universal_gpu_pkg.py` | Hardware | **Untested** | Staged under `OFC Tools/UNTESTED/`; community testers wanted |
| `System Preferences -> iCloud` sign-in Stage 1 (`rdar://11283627`) & Stage 2 (`libnac.a` `SIGTRAP`) | OS X Services / DMG | **Done (LIVE Verified)** | `ofc_icloud_pref_fix.py v2.0.1` + `ofc_aos_nac_shim.dylib` (`ppc`, `compat 1.0.0`, `_dyld_register_func_for_add_image`, exports `_KxmB0CKvgWt`/`_nDYmeMqvWb`/`_t1BoNctgaUu66`) injected into `com.apple.iCloudHelper` + `ofc_aos_nac_x64` (`-44006` FairPlay finding). `gdb-967` PASS, `AOSKit` returns `-42001`->`nil` cleanly, `0` new `Trace/BPT trap: 5` crashes, `15_icloud_signin_xpc_gate` **PASS** ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)). |
| `App Store.app` & `storeagent` `CKSoftwareMap` `mdSemaphore` deadlock | OS X Services / DMG | **Done (LIVE Verified)** | `ofc_appstore_fix.py v2.0.1` + `ofc_commerce_mdfix.dylib` (`x86_64`, `compat 1.0.0`, `_dyld_register_func_for_add_image`) injected into **both** `root64` `CommerceKit` (`pad_remaining=1720`) & `storeagent`; `reroute64` probe signals `_mdSemaphore` immediately (`0` new timeouts), `bag_http: 200` ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)). |
| Strictly Additive Modern Root CA Store (`System.keychain` + `/etc/ssl/cert.pem`) | Security / TLS | **Done (LIVE Verified)** | `ofc_keychain_certs.py v2.0.1` (pure-Python ASN.1 DER parser, `1.226s` on Py2.6, zero `fork()` spinlock): `SystemRootCertificates` `258 -> 258`, `System.keychain` `5 -> 38` (**`+33`** added, `removed_count: 0`, `still_missing_count: 0`), `/etc/ssl/cert.pem` `5 -> 118` (**`+113`** appended), `16_appstore_and_keychain_ca` **PASS** ([196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)). |
| OS X `Sharing.prefPane` (`ofc_writeconfigd` + PPC ARD/VNC) | OS X Services | **Done (LIVE Verified)** | `ofc_osx_sharing_fix.py` + `ofc_writeconfigd` + `ab_lockfile_shim.dylib` + `10.5.8` PPC `RemoteDesktop.bundle`/`ARDAgent`/`AppleVNCServer`; `14_sharing_writeconfig` **PASS** ([196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)). |
| Native PPC32 `InternetAccounts` (`Mail`/`AddressBook`/`Notes` `.iaplugin`) + Official iCloud `IMAPS`/`SMTP`/`CardDAV`/`CalDAV` | OS X Services / Sync | **Done (LIVE Verified)** | `ofc_internet_accounts_fix.py v2.0.0` + 3 `-fobjc-gc` (`0x2`) PPC `MH_BUNDLE` plugins; `principal_classes_ok: true` (`5/5`), live `initWithBundle:` PASS, `imaps`/`smtp`/`carddav`/`caldav` native TLS verified, `17_internet_accounts_and_icloud_dav_tls` **PASS** ([197_](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md)). |
| Local Open-Weight LLM 6-Case Blind RC1 Bug Eval | Dev / AI Bench | **Done (Graded & Shared)** | `tools/eval_local_llm_rc1_bugs.py v1.0.0`: `qwen3.5:9b` **`25/60` (`41.7%`)**, `qwen3.5:35b-a3b` **`31/60` (`51.7%`)**; both passed exec-tested Py2.5/3 `pem_sha1_hex`; shared w/ Open Weight thread ([197_](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md)). |
| `LICENSE` & `PRIVACY.md` selection | Legal | **Done (`docs/188_` Dec 1 & 2)** | Root `LICENSE` (MIT for original OFC code), `THIRD_PARTY_NOTICES.md`, `EULA.md`, and `PRIVACY.md` are present and bundled into `/Users/Shared/` & `/Users/Shared/OFC Tools/` by `build_ofc_ml_10_8_5_community_dmg.py` |
| `g++ -gdwarf-2` `collect2` `Bus error: 10` (missing `dsymutil`) | Toolchain | **Done (LIVE per `7cbf21af`)** | `collect2` wrapper strips `-idsym`/`-dsym`; `g++ -std=c++17 -g`, `-gdwarf-2`, `-gstabs` all `RC=0` (`DBG_OK=42`) |
| `cmake 3.31.3` dual-`libstdc++.6.dylib` malloc warnings | Toolchain | **Done (LIVE per `7cbf21af`)** | `captures/cmake_ppc32_static` (`17 MB`) relinked with `-static-libstdc++` + `-Wl,-unexported_symbol` on `std::*`; zero `malloc` warnings even under `MallocErrorAbort=1` (`CM_CLEAN_OK=42`, `CFG_RC=0`, `BLD_RC=0`) |
| `ld` wrapper `-dynamiclib` check & `ld-97` `libLTO.dylib` | Toolchain | **Done (`-dynamiclib` LIVE per `7cbf21af`)** | `ld` wrapper `-dynamiclib` fixed (`gcc -dynamiclib -O2` `RC=0`); `ld-97` `libLTO.dylib` remains RC2/unused by `ld64-253.9` wrapper |
| `OFC-Net v2.27.1` + Exclusive Optical S/PDIF Loopback + `32.0 min` YT Soak | OFC-Net / Audio / Test Bench | **LIVE VERIFIED (`docs/192_`)** | **`WZIoaFx5Kck` (*Apollo 8* `32:03`)** played `0:00 → 1922.68 s` (`ended: true`, `44,643` decoded / `0` dropped, *Earthrise* `yt_long_end.png`, `65/65` optical RX intervals `0` dropouts `47,996.15–47,996.23 Hz`). Exclusive `'spdf'` (`--set-route spdf`, PC speaker silent): `corr_peak: 1.0000`, `148.04 dB` sep, `0.104 ms`; browser A/V sync **`5/5` paired (`-121.24 ± 18.3 ms`)**. `yt_30s.png` blank box fixed; `S32_opaque_D32_filter_DX_PPC` **`22.5% → 10.4%`**; Mach v2.1 `TASK_DYLD_INFO` **`4.6 ms`**, `0` hangs; Reddit true E2E load **`16,189 ms`**; CNN first paint **`39.9 s → 27.3 s`**, hero card fixed; `ofc_ram` **`1.0 GiB`**; `too_much_recursion: 16` pinpointed to YouTube `m=late,app:648,843`. |
| `OFC-Net v2.27.0` + `00-ofc-hardware-tier.js` + `>1 min` YT + `ofc_memgovernor v2.0.0` | OFC-Net / RAM | **LIVE VERIFIED (`docs/191_`)** | `_fiat_secp384r1_*` **`80.3–82.6% → 0.0%`**, `TOTAL_LEAK_FILES=0` (`@loader_path`), `ofc_memgovernor v2.0.0` LIVE (`/` `noatime`, `512 MB` `/private/var/run/ofc_ram`, `maxfiles 2048/10240`, `pageins: 0`), Suite A2 WebAudio **`0.0 → 0.0102–0.0128` RMS**, CNN content RSS **`543.7 → 433.7 MB`**, YT Home hover **`341.5 → 245.5 ms`**, **YT Watch `62.137 s → 150.361 s` (`buffered: [[0, 634.57]]`, `:4255/stream` cold RAM mux, crisp `yt_95s.png`!)**, `0` crashes. Superseded/expanded by `v2.27.1` ([192_](192_OFC_Net_v2_27_1_True_Load_Optical_Loopback_and_30Min_YT_Verification.md)). |
| `ofc_yt_bridge.py v2.1.0` + `ofc-vidplay` + `ofc_safe_reboot.py v2.1.0` + `<THIRD_PARTY_GAME>` | Helpers / Apps | **LIVE / Selftest PASS** | `ofc_yt_bridge v2.1.0` (`yt-dlp 2026.12.12` `visionos` + `ffmpeg 6.1.2` `-movflags +faststart` into RAM disk, `8/8` PASS, live `41 MB` `10m34s` stream verified); `ofc-vidplay` deployed to both `.app` bundles (`libatomic.1.dylib` bundled, `0` `/root/` refs); `ofc_safe_reboot v2.1.0` (`9/9` PASS); `<THIRD_PARTY_GAME>` `libgcc_s.1.1.dylib` `LC_ID_DYLIB` fixed; stale `com.ofc.x11tmpdirs.plist` removed. |

---

## 2. Feature Overlap & Inclusion Decisions

### A. `OFC-Vidplay` vs local `ffmpeg 6.1.2`
- **Verdict: Complementary (keep both for RC1, benchmark head-to-head).**
- `ffmpeg 6.1.2` is a CLI transcode/mux/decode tool + shared `libavcodec`/`libavformat`/`libavutil` libraries; it does **not** provide a native Aqua GUI window with low-overhead CoreGraphics YUV420P->BGRA blit and synchronized AudioQueue playback.
- `OFC-Vidplay` (`tools/ofc_vidplay/ofc_vidplay.m`) is a lightweight standalone PPC32 Cocoa GUI player (`Space` pause, `Q`/`Esc` quit) that isolates video playback outside the `OFC-Net` browser process to prevent NV43 GL thrash.

### B. `VideoDecodeAcceleration.{universal,ppc.dylib}` vs `ffmpeg` / `OFC-Vidplay`
- **Verdict: Complementary ABI bridge (keep both).**
- `vda_ppc.c` implements Apple's `VideoDecodeAcceleration.framework` (`TN2267`) C API and `dlopen`s `libavcodec.60.dylib` dynamically inside `VDADecoderCreate`. It does not duplicate `ffmpeg` codecs — it exposes `ffmpeg` decoding to Apple/Mozilla callers expecting VDA (`AppleVDADecoder`, QuickTime/media consumers).

### C. `ofc_xnu_slppc_dualboot_builder.py`
- **What it is:** An offline, non-destructive APM dual/triple-boot planner (`10.5.8` / `10.6.8 SLPPC` / modern open-source XNU) plus `OFC-XNU-Bridge` Forth emitter and 44-kext compatibility matrix. Zero destructive disk commands executed automatically.
- **Decision:** **Included** under `OFC Tools/Target Scripts/` as an optional planner/reference tool.

### D. Native `<THIRD_PARTY_GAME>` / `<THIRD_PARTY_GAME>` (No Wine / No X11)
- Wine and X11 scripts/artifacts are **excluded** from the RC1 DMG payload. Only `tools/onlink_launcher_gate.py` (ownership/risk gate for native PPC32 `<THIRD_PARTY_GAME>`/`<THIRD_PARTY_GAME>`, no proprietary `.dat` game files) is bundled under `OFC Tools/Apps & Visuals/`.

### E. Script Taxonomy (Target vs Host vs UI-Invoked)
| Category | Scripts | Where It Runs |
| :--- | :--- | :--- |
| **Target Scripts** (OS X G5) | `ofc_thermal_guard.py`, `ofc_imac_g5_profile_tune.py`, `install_ofc_link_local.py`, `ofc_aftermarket_cooling_override.sh`, `ofc_10_8_5_housekeeping.sh`, `ofc_xnu_slppc_dualboot_builder.py` (optional planner) | `OFC Tools/Target Scripts/` (and `/usr/local/ofc/`) |
| **UI-Invoked Helpers** | `ofc_card_affinity_balancer.py`, `ofc_osx_system_accelerator.py`, `ofc_yt_bridge.py` | Called by Mission Control / `OFC-Net` / Companion UI (`OFC Tools/UI-Invoked Helpers/`) |
| **Debug & Diagnostics** | `test_apple_native_services.py`, `audit_gpu_kexts_10_8_5.py` | Target or host (`OFC Tools/Debug & Diagnostics/`) |
| **Apps & Visuals** | `OFC_CyberGrid.saver.tar.gz`, `ofc_boot_splash_*`, `ofc_desktop_wallpaper_v1.jpg`, `onlink_launcher_gate.py` | Target (`OFC Tools/Apps & Visuals/`) |
| **UNTESTED** | `ofc_universal_gpu_pkg.py`, `AGP_G5_UNTESTED.md` | Staged under `OFC Tools/UNTESTED/` |
| **Host-Only** (NOT run on target OS X) | `live_session/ofc_supervisor.py`, `live_session/live_of_window.py`, `live_session/ofc_headless_netboot.py`, `live_session/ofc_link.py`, `live_session/build_ofc_ml_10_8_5_community_dmg.py`, `live_session/build_ofc_bios_v2_shell.py`, `tools/cross_ppc_wsl/*` | Windows / WSL2 / macOS host controller |

---

## 3. Audit of Non-Core / Advertised-but-Missing Scripts

| Item | Status on Disk | Core to OFC? | RC1 Action |
| :--- | :--- | :---: | :--- |
| `.agents/local_agent/layer0_det.py` | **Missing on disk** (agent-named internal script) | **No** | Removed all references from release manifest & `docs/185_` |
| `ofc-sysreport` | Not implemented (was a `79feac85` pitch) | No (nice-to-have) | Deferred / removed from RC1 promises |
| `tools/export_public_github.py` | Missing on disk | No (maintainer CI helper) | Excluded from RC1 |
| `00-ofc-hardware-tier.js` | Not yet generated (lives in `OFC-Net` wave `v2.27.0`) | Yes (for `OFC-Net` `v2.27.0`) | Must be placed in `Contents/Resources/browser/defaults/preferences/` (`Z -> A` load order per `Preferences.cpp:1054-1136`) |
| `ofc_memgovernor` | `tools/ofc_memgovernor.py` (`v2.0.0`) | **Yes (LIVE)** | Deployed via `com.ofc.memgovernor.plist` (`6/6` tests PASS; `/` `noatime`, `512 MB` RAM disk, `maxfiles 2048/10240`, Tier 2 active, thermal-gated prewarm — see [191_](191_OFC_Net_v2_27_0_RAM_Governor_Visual_Load_and_Long_YT_Verification.md)) |
| `[F2]` `IONDRVSupport` toggle | Not yet implemented in `OFC-BIOS v2.2.0` | Optional fallback | Tracked for RC1 wave / RC2 (safe boot `-v -x fn=1` already exists on `[F2]`) |

---

## 4. `LICENSE` & `PRIVACY.md` Options (Needs User Decision)

Before public GitHub release / RC2, we need:
1. **`LICENSE` file** — Major options:
   - **MIT / BSD-2-Clause:** Most permissive; allows commercial forks with attribution; weakest patent/source-share protection.
   - **GPLv3 / GPLv2-or-later:** Strong copyleft; matches `gdb`/`gcc`/`ffmpeg` spirit; requires forks to publish source; **note:** cannot relicense Apple proprietary bits or MPL-2.0 `OFC-Net` code under a single incompatible license.
   - **Dual / Component Licensing (Recommended for OFC):** MIT/BSD-2-Clause for original OFC Python/Forth/Objective-C tools (`OFC-BIOS`, `OFC-Link`, `OFC-Companion`, Mission Control), preserving upstream licenses for third-party components (`MPL-2.0` for `OFC-Net`, `GPL` for `gcc`/`gdb`/`ffmpeg`, proprietary BYO requirement for *<THIRD_PARTY_GAME>*/`<THIRD_PARTY_GAME>` `.dat` assets and Apple OS X images).
2. **`PRIVACY.md` requirements:**
   - State clearly that RC1 ships with **zero telemetry phoning home**, zero baked SSH keys/lab IPs, and LAN-only RFC1918 sockets (`:4242`/`:4243`/`:4249`/`:4250`/`:8443`).
   - Document what future RC2 **opt-in** Bug Report / ROM Dump uploaders will collect (hardware model, BootROM version, `ioreg` RAM/PCI, thermal logs — scrubbing Wi-Fi/SSH keys/serials by default; warning that raw ROM dumps contain machine VPD/serial).
   - Clarify local cookie read-only access by `ofc_yt_bridge.py` (`cookies.sqlite` stays local on target).

---

## 5. `X64_PCACHE_SYNC` Disassembly Findings (`132a_reroute64_Full_PPC64_Disassembly.asm`)

- **`L5223` (`0x001082b8`):** `reroute64` reads `/var/db/reroute64.conf` (NOT `/usr/libexec/reroute/environment` or `/etc/launchd.conf`).
- **`L5937` (`0x00108de0`):** Matches the exact 17-byte literal `'X64_PCACHE_SYNC=1'` and writes `1` to `**(uint32_t**)(0x001c1070)` (`lwz r2, 4208(r2); stw r9, 0(r2)`). `X64_PCACHE_SYNC=0` is **silently ignored**.
- **`4208(r2)` (`0x001c1070`) appears nowhere else** in `132a_reroute64_Full_PPC64_Disassembly.asm` (152,230 lines), indicating no second GOT load in the disassembled image.
- **`L61601` (`0x0013f118`):** `X64_CGS_CACHE` only checks for `"of"` (`"off"`); setting `X64_CGS_CACHE=1` is a no-op (enabled by default).
- **Action taken:** Removed `X64_PCACHE_SYNC=1` across all RC1 builders/configs (`build_ofc_ml_10_8_5_community_dmg.py`, `apply_community_ofc1.py`, `ofc_ml_10_8_5_ofc1_provisioner.py`, `step3_apply_ofc1_fixes.py`, `launchd.conf.ofc1`, READMEs) while keeping `REROUTE_GL_NO_DCBZ=1`, `REROUTE_CAREFUL=7`, and `CI_DEFAULT_OPENCL_USAGE=0`.

---

## 6. On-Target Remote-Development Capabilities & Toolchain RCAs

With the new MacPorts PPC32 packages installed in `/opt/ofc_ports/bin/` (plus `/usr/local/bin/`), the G5 Quad can now perform **self-hosted native PPC32 development, reverse engineering, debugging, and media/network testing** directly on `10.8.5`:
- **Build & Compile:** `gcc`/`g++ 10.5.0` (C17/C++17) + `ld64-253.9` non-LTO wrapper + `cmake 3.31.3` + `ninja 1.12.1` + `pkg-config` + `git` (native builds without needing WSL2 cross-compilation for small/medium tools).
- **Reverse Engineering & Debugging:** `radare2 5.9.8` (BE-fixed `libr_util.dylib` for `cwisstable.h` Darwin `<endian.h>` bug — `r2`, `rabin2`, `radiff2`, `rasm2`, `rafind2`, `ragg2`, `rahash2`, `rarun2`, `rax2`) + Apple Leopard PPC32 `gdb-967` (`GNU gdb 6.3.50.20050815-cvs`, live 5/5 PASS per `7cbf21af`; use `-gstabs` for C++17).
- **Modern TLS / Networking / Automation:** `curl 8.11.1` (TLS 1.3 via `openssl3` + `CURL_CA_BUNDLE`), `python3`, `sqlite3`, `iperf3`, `socat`, `ssh`/`scp`/`sftp`.
- **Media & Compression:** `ffmpeg 6.1.2`, `ffprobe`, `yt-dlp`, `flac`, `zstd`, `unrar`.

### Live Verification Results (`2026-12-25`, Zero-Reboot)
1. **Live Test 1 — `gdb_apple1824_ppc32_fixed` (`e95b48ac...`, `/tmp/gdb-dc-fixed`, cleaned up):**
   - Compiled `/tmp/gt_dc.c` (`add_one(41)`) with `/usr/local/bin/gcc -gstabs -O0` (`GCC_RC=0`, `8,868 B`; `rabin2 -s`: `_add_one` = `0x1ec0`, `_main` = `0x1ee8`).
   - Flag gap: `apple-gdb-1824` lacks `-ex` (only `-x`/`--command=FILE`). Passing `-ex "file /tmp/gt_dc" ... -ex "continue"` caused `File 'continue' does not exist`.
   - With `-nx -batch -x /tmp/gt_dc.cmd`: **zero debug spam**, `GDB_RC=0`, resolved `Breakpoint 1 at 0x1ee4: file /tmp/gt_dc.c, line 5.` (which is `blr` at end of `_add_one`, not prologue `0x1ec0`), `disas add_one` printed `No function contains specified address.`, and `set debug infrun 1` / `target 1` showed `dyld_is_objfile_loaded ("/tmp/gt_dc") == 0` right before `target_resume` -> ran straight through (`RES=42`, `Program exited normally.`), stderr `No stack.` / `The program has no registers now.`.
   - Cleaned up `/tmp/gt_dc*` and `/tmp/gdb-dc-fixed`. **Superseded** by official Apple Leopard PPC32 `gdb-967` (`7cbf21af` live 5/5 PASS; `/opt/ofc_ports/bin/gdb` confirmed `3,712,864 B`).
2. **Live Test 2 — `OFC-Companion v2.0.0` (`OFC-Companion.app.tar.gz`, `1b9dd235...`, `17,010 B`; rebuilt after live TCP bug fix):**
   - Prior tarball (`8211cdce...`, `16,990 B`, PID `74252`) flapped between `"mc-push"` and `"2-way"` (e.g. `1/5` polls `"2-way"`, reverting to `"mc-push"` immediately when `probe_mc_link()` ran). Root cause proven live against `192.168.10.100:4249`: Python `BaseHTTP/0.6` splits HTTP headers and JSON body into two TCP segments (`FIRST_RECV_HAS_BODY=4 HDR_ONLY=6` across 10 probes; header-only len = `145 B`), so `OFCCompanion.m`'s single `read()` missed `"ofc_mission_control"`.
   - Fixed `OFCCompanion.m`: looped `read()` until EOF / buffer full (with `EINTR` retry) in `probe_mc_link()`, added `update_outbound_ts` so inbound `/heartbeat` doesn't falsely extend `g_last_mc_outbound_ts`, and reset `g_mc_rtt_ms = -1` on `mc-push`. Rebuilt PPC32 Mach-O via WSL2 `build_wsl.sh` (`42,028 B`, `0` `/root/` refs, binary SHA-256 `f22db23d...`; all 3 repo tarball copies synced, `ofc1_provisioner_summary.json` updated).
   - Deployed to `/Applications/OFC-Companion.app` (`user:staff`; prior `1.1.1` backup retained at `/tmp/OFC-Companion.app.bak_111`), restarted cleanly via `launchctl bsexec` in UID 502 Aqua session (`org.ofc.companion`, PID `76833`).
   - Live `/status` (`127.0.0.1:4250` on cold start `hb_seq:3` -> `offline` until MC push with dynamic `mc_host`, then 8 host polls 2.5s apart on `192.168.10.200:4250`):
     - Poll 1 (`hb_seq:3`, pre-discovery): `mc_host:""`, `mc_link_mode:"offline"`, `mc_rtt_ms:-1`, `cpu_temp_c:68.5`
     - Polls 2-8 (`hb_seq:4->7`, **7/7 `"2-way"`**, 0 flaps): `mc_host:"192.168.10.100"`, `mc_connected:true`, `mc_link_mode:"2-way"`, `mc_rtt_ms:3` (polls 2-6) -> `2` (polls 7-8), `mc_version:"v2.4"`, `cpu_temp_c:62.9..68.0`, `ofc_bios_version:"OFC-BIOS v2.2.0"`.
3. **Live Test 3 — `OFC-BIOS v2.2.0` + `[F8] README` Dry-Stage (`--dry-stage-only`, 0 boot-flips, 0 reboots):**
   - `python live_session/stage_and_verify_ofc_bios_v2.py --selftest`: `forth_modules=15 PASS=15 FAIL=0 collisions=0`, 19 manifest entries, Py2.5 checks `passed=True`, `dry_stage_only=True flip_boot=False safe=True`.
   - `python live_session/stage_and_verify_ofc_bios_v2.py --run-live --host root@192.168.10.200 --dry-stage-only`: staged & remotely Python 2.5 SHA-256 verified all 19 files (independently re-verified live: `COMPARED 19 MISMATCHES 0`). Note: script also ran its built-in housekeeping (`chown root:admin / /Library && chmod 0755 / /Library`, defensive `nvram -d load-size` / `nvram -d aapl,debug-mb`, and `launchctl load -w ssh.plist`); `nvram -p` still shows `use-nvramrc?=true`, `boot-command=ofc-boot`, neither scrubbed key present.
     - `/ofc_boot.fth`, `/ofc_bios.fth`, `/ofc_bios_v2.fth`: `51,301 B`, `3fa5cdb6e8a07232...`
     - `/ofc_bios_readme.fth`: `29,206 B`, `848fe7bd938a1bd8...`
     - `/ofc_bios_3d.fth` (`109a6c077b53c7b2...`), `/ofc_bios_dtmap.fth` (`3881510f2e0eb71d...`), `/ofc_bios_mouse.fth` (`0bd8ef61d1a25919...`), `/ofc_net_mux.fth` (`f5b52c61ad597c7d...`), `/ofc_bios_mem_f2.fth` (`d094f5efa2dc18f1...`), `/ofc_bios_cpu_f3.fth` (`d5a267ef79d3750f...`), `/ofc_bios_oc_f5.fth` (`0c3154cfc7e04f9a...`), `/ofc_nv43_probe.fth` (`42891b0150644265...`), `/nvme_disk.fth` (`d93db6fb1bed7ffd...`), `/nvme_disk.fc` (`e6c0998796fabc21...`), `/ofc_vault.fth` (`88c8305086ffa63a...`), `/ofc_u4_spd.fth` (`8e91dcd2ac698507...`), `/ofc_spd_retag.fth` (`f92118f9d9db5ad8...`), `/ofc_ssh_load.fth` (`60e953e642aeec26...`), `/osx_init_ofc_vault.py` (`9648f4d36f3f2886...`).
     - Vault initialized: `/ofc_dumps.vault` (`16,777,216 B`, `slots=8`, `slot_sz=2088960`, `nonce=0xB41F3DEC`, `crc32=0x7A3B1167`, `contig=True`).
4. **Live Toolchain Fixes (`7cbf21af`, reported 2026-12-25):**
   - `gdb` downgraded to `gdb-967` (`captures/gdb_apple967_ppc32`, `3,712,864 B` live at `/opt/ofc_ports/bin/gdb` -> `/usr/local/bin/gdb`, `gdb-1824.bak` saved) — 5/5 PASS (C `-gstabs`, C `-gdwarf-2`, C++17 `-gstabs`, `cmake`, live `attach` + `set variable` + inferior call).
   - `cmake 3.31.3` (`captures/cmake_ppc32_static`, `17 MB`) relinked with `-static-libstdc++` + `-Wl,-unexported_symbol` on `std::*` — zero `malloc` warnings under `MallocErrorAbort=1` (`CM_CLEAN_OK=42`, `CFG_RC=0`, `BLD_RC=0`).
   - `collect2` wrapper strips `-idsym`/`-dsym` — `g++ -std=c++17 -g`, `-gdwarf-2`, `-gstabs` all `RC=0` (`DBG_OK=42`).
   - `ld` wrapper `-dynamiclib` fixed — `gcc -dynamiclib -O2` `RC=0`.

### Known Toolchain Root Causes (from `7cbf21af` + live `/tmp` repro)
1. **`g++ -g` / `-gdwarf-2` `collect2` `Bus error: 10` (FIXED live per `7cbf21af`):** Direct `ld.real` links passed (`RC=0`); `collect2` crashed only when passed `-idsym -dsym` because `dsymutil` is missing on `10.8.5`. Wrapper now strips `-idsym`/`-dsym`.
2. **`cmake 3.31.3` `malloc: pointer being freed was not allocated` (FIXED live per `7cbf21af`):** Dual-`libstdc++.6.dylib` collision (`_GLOBAL__sub_I_cmakemain.cxx` -> `/opt/ofc_ports/lib/libstdc++.6.dylib` -> `/usr/lib/libstdc++.6.dylib` `locale::_Impl::_M_install_facet`). Relinked static (`captures/cmake_ppc32_static`).
3. **`/opt/local/libexec/darwin-xtools/bin/ld` & `ld-97` (`-dynamiclib` FIXED live per `7cbf21af`):** `ld` wrapper now handles `-dynamiclib`; `ld-97` `libLTO.dylib` remains unused.
4. **`apple-gdb-1824` (`cooljeanius` fork, SUPERSEDED by Apple `gdb-967`):**
   - `symfile.c:2111`: `(bfd *)objfile` cast passed `struct objfile *` to `get_debug_link_info(bfd *)` -> crashed in `_bfd_hash_lookup` (`DAR=0x5162a758`). Fixed to `objfile->obfd`.
   - `minsyms.c:867`: `if (msym_bunch_index == BUNCH_SIZE)` missed `msym_bunch == NULL` -> NULL deref (`R3=0x34`, `DAR=0x44`) in `symbol_init_language_specific`. Fixed to `if (msym_bunch == NULL || msym_bunch_index == BUNCH_SIZE)`.
   - `symfile.c:4614`: `free_named_symtabs()` called `cashier_psymtab(NULL)` -> `internal_error`. Guarded with `if (ps != NULL)`.
   - `macosx-nat-inferior.c:3930`: `macosx_child_ops.to_async_mask_value = 1` made `-batch -x` `run` return while running (`Cannot execute this command while the target is running`). Fixed to `0` (`file /tmp/gt2; break add_one; run` -> `RES=42`, `Program exited normally.`, `RC=0`).
   - Noise/fd0 bugs: `macosx-nat-dyld-process.c:129` (`defined(stderr)` always true on Darwin), default-ON debug flags (`mutils_debugflag=1`, `inferior_debug_flag=6`, `darwin_kernel_debug_level=1`, `debug_handcall_setup=1`, `debug_infrun=1`), `mi/mi-cmds.c` `build_table`, `minsyms.c`/`machoread.c` (`setting table to empty`)/`bfd/opncls.c` (`Opening bfd`) debug `printf`s, and `event-loop.c:814` fd `0` EOF message.
   - **Verified live in `/tmp/gdb-fixed` (historical, superseded by `gdb-967`):** `TEST1` (`file /bin/ls`) **`RC=0`**, `TEST2` (`file /tmp/gt2` `-gstabs` -> `Breakpoint 1 at 0x1ee4: file /tmp/gt2.c, line 3.`) **`RC=0`** (see Live Test 1 above: `dyld_is_objfile_loaded == 0` prevented BP hit; superseded by `gdb-967`), `TEST3` (`echo quit`) **`RC=0`**, `TEST4` (`< /dev/null`) **`RC=0`**. Remaining noise: `machoread.c` `In loop iteration` minsym prints & `bfd/opncls.c` `Closing bfd`.

5. **Live Test 5 — `<THIRD_PARTY_GAME> v1.31-ofc2` Backspace (`0x7F`) & Server Password Login Crash Fix (2026-12-25):**
   - **Root causes fixed via `tools/fix_uplink_native_input_and_login.py` (8 shims in WSL2 `/root/uplink_ppc_build/shims/`):**
     - `textbutton_keypress` (`opengl_interface_mac.cpp`): handled macOS `GLUT` Backspace **`0x7F` (`DEL`)** alongside `0x08` (`BS`) instead of appending `*`; cancelled active caption animations before edits; blocked non-printable control chars and non-ASCII bytes; prevented `'\n'` injection on single-line inputs (`height < 30`); capped length (`120` single-line / `4096` multi-line); guarded `wordwraptext` `linewidth >= 1`.
     - `opengl_mac.cpp`: normalized Keypad Enter (`3`) / LF (`10`) to `13`; null-guarded `GetInterfaceScreen()` / `GetMenuScreen()` before `ReturnKeyPressed()`; retained click-focus (`s_focused_editable`) across minor mouse drift and synced on Tab; routed special-key `1000+127`/`1000+8` to Backspace.
     - `recordbank_mac.cpp`: eliminated `char query[64]` `sprintf` stack overflow in `GetRecordFromName` / `GetRecordFromNamePassword` / `GetRecordFromAccountNumber` (direct NULL-guarded record iteration; saved handle `"Fill this in "` left only `29` bytes for password before smashing PPC stack frame); hardened `GetRecords()` to match spaced separators/operators without `UplinkAssert`/`UplinkAbort` on `;` or `=`.
     - `useridscreen_mac.cpp`, `passwordscreen_mac.cpp`, `keyboardinterface_mac.cpp`, `login_mac.cpp`, `<THIRD_PARTY_GAME>.cpp`: null-guarded buttons/`strchr('\'')`, `snprintf` for `logdetails[256]` and `username[256]`, `PasswordScreenInterface::ReturnKeyPressed()` calls `Update(); return true;`, fixed `KeyboardInterface::Keypress` (`if (tbutton && tbutton->caption)`, empty-string guard, dynamic buffer), and teed `ofc_crash_handler` backtraces to `/tmp/ofc_uplink_crash.log`.
   - **Build & deploy:** Compiled with `-O2 -mcpu=7450 -mtune=970 -maltivec`, rewrote `libgcc_s.1.1.dylib` to `@executable_path/libgcc_s.1.1.dylib`, `0` `/root/` or `/opt/local/` refs (`otool -L`). Binary `4,579,540 B`, SHA-256 `730852c949a96d623236aabb8db20babab96b2757a8e77b732e26eb9bb004d14`; WSL2 `uplink_native_bundle.tar.gz` synced (`1.9M`). Deployed atomically to `/Applications/<THIRD_PARTY_GAME>/Contents/MacOS/<THIRD_PARTY_GAME>` (prior binary backed up at `/private/var/tmp/<THIRD_PARTY_GAME>.pre_v131_ofc2.bak`).
   - **Live verification on `192.168.10.200` (`<THIRD_PARTY_GAME> Internal Services System`, `128.185.0.8`, saved account `"Fill this in "`):**
     - `398–442 fps` (`lowpower=0`), MikMod CoreAudio active (`peak -5.2 dBFS`, `rms -19.6 dBFS`).
     - Backspace (`key code 51`, `0x7F`) deleted characters cleanly (`-6` exact `*` drop, then `15x` past empty -> **`0` `*`**, zero crash).
     - `45`-char password containing `;` and `=` (`"abcde;=fg" * 5`) submitted via Return (`key code 36`) -> displayed **`Invalid Name or Code`** cleanly, `PID 64486` alive, no `/tmp/ofc_uplink_crash.log`.
     - Valid login via `Known Access Codes` + Return transitioned cleanly to **`Internal Services Main Menu`**.
     - Save file `/Users/user/.<THIRD_PARTY_GAME>/Fill this in .usr` restored byte-for-byte (`1,298,793 B`, SHA-256 `06c6e6b00229d10c867485606407f423d2a9dc4f95dbc525e98de5541a200a86`); temp test files cleaned. Note: `Built-in Audio` (`id=39`) remains routed to `'spdf'` (digital optical loopback).

6. **Live Test 6 — `OFC-Companion v2.1.0` Native Desktop Widget GUI (`OFC-Link` + `Companion` HUD, 2026-12-25):**
   - **Host ACK upgrade ([`live_session/live_of_window.py`](../mission-control/live_of_window.py)):** Enriched `/companion/ping` and `/companion/heartbeat` ACKs with `ofc_link_port`, `ofc_link_state` (`of_live` / `osx_standby`), `netboot_up`, and `tls_proxy_up` (backward-compatible; `--selftest` **100% PASS**).
   - **Target build ([`tools/ofc_companion/OFCCompanion.m`](../osx-10.8.5-ofc/OFCCompanion.m) + [`build_wsl.sh`](../build-system/wsl-cross/recipes/companion_build_wsl.sh)):**
     - Zero-fork PPC32 Mach-O (`80,312 B`, `0` compiler warnings, `0` `/root/` refs, SHA-256 `e121527989688f85636ba610975f76e434aa21eb9202456dbb5ed58af4d4a6eb`; tarball `37,599 B` synced to all 3 repo copies; `build_ofc_ml_10_8_5_community_dmg.py --selftest` **PASS**, `30` files).
     - Added borderless translucent `OFCDesktopWidgetWindow` + `OFCDesktopWidgetView` (`340×346 px` expanded / `340×80 px` compact, draggable, desktop-pinned at `kCGDesktopIconWindowLevel + 1` or floating toggle, persisted in `NSUserDefaults`, Show/Hide `⌘W`, Compact, Pin Above Windows menu items).
     - **Dual-source data:** `OFC-Companion` local zero-fork `IOHWSensor` (per-core `temp/V/A/W`, `U4`, `GPU`, `Amb`, `60`-sample rolling sparkline), `IOHWControl` (LCS pumps + air fan avg/count), `statfs()` `ofc_ram` (`1024 MB`), `127.0.0.1:4255` `ofc_yt_bridge`, clock mode + **`OFC-Link`** `IODeviceTree:/options` (`boot-command`, `use-nvramrc?`), `/ofc_dumps.vault` (`OFCV` header), and Mission Control `:4249/:4242` heartbeat ACK (`ofc_link_state`, `netboot_up`, `tls_proxy_up`, RTT).
   - **Live verification (`192.168.10.200`, `captures/ofc_companion_widget_v210_live.png`):** `version: "2.1.0"`, `mc_link_mode: "2-way"`, `mc_rtt_ms: 4`, `ofc_link_state: "osx_standby"`, `nvram_boot_cmd: "ofc-boot"`, `nvramrc_armed: true`, `vault_ready: true` (`16 MB`), `ramdisk_total_mb: 1024`, `yt_bridge_up: true`, `cores` `A0/A1/B0/B1` live temps/watts, `pump_a_rpm: 3549`, `air_fan_avg_rpm: 3482 (7)`. Untruncated menu bar `● OFC 65C | MC` + crisp cyber-telemetry widget verified visually.

7. **Live Test 7 — `OFC-MC v2.4` Restart/Reboot, `2/2` Warm-Reboot Fix, `ofc_memgovernor v2.1.1`, `uBlock0` Filter-Poisoning Fix & `w29b_rc1_verified` Non-Regression Suite (2026-12-26):**
   - **`OFC-MC v2.4` (`live_session/live_of_window.py`, `--selftest` 100% PASS):** Fixed Windows `SO_REUSEADDR` dual-bind, added `_resolve_pythonw_exe()` / `_build_restart_argv()`, added `Reboot Mac (Safe)` button dispatching `tools/ofc_safe_reboot.py --execute` on `osx_ssh` (restarted cleanly as single PID `41688`).
   - **G5 Quad warm-reboot fix (`2/2` consecutive 1-shot PASS, `0` hangs, `0` button presses):**
     - `ofc_thermal_guard.py v2.2.0` (`840d1c2f...`, `14/14` PASS, 3-way parity) + `ExitTimeOut=25`: `SIGTERM` `run_shutdown_cooldown()` asserts `1.25 GHz` + `100%` air fans (LCS pumps `#6/#7` untouched), scrubs poisoned NVRAM, unmounts `ofc_ram`, and gates exit on `2× <= 62.0 °C`.
     - `ofc_safe_reboot.py v2.2.0` (`9/9` PASS): fixed Windows `text=True` `\r\n` bug in `_ssh_exec()`, added `ram-size` scrub & `ofc_ram` unmount.
     - Verified live: unassisted `/sbin/shutdown -r now` (`61.78 °C`, `4.0 s`, SSH back `t+125.8 s`) + `ofc_safe_reboot.py --execute` (`74.12 -> 59.80 °C`, `11.6 s`, SSH back `t+140.1 s`), `OFC-Companion v2.1.0` `"2-way"` auto-restored.
   - **Three real `OFC-Net` regressions found & fixed live:**
     1. **`ofc_memgovernor.py v2.1.1` (`e7a3977d...`, `6/6` Py2.6+ AST PASS):** `scrub_pref_file()` now preserves & self-heals non-root `(uid, gid)` (`502:20`) instead of leaving `root:staff 0600` `prefs.js` (`EACCES` + `0`-byte `Invalidprefs.js`).
     2. **Disabled broken big-endian Brotli (`br`):** set `network.http.accept-encoding(.secure) = "gzip, deflate"` in `ofc_memgovernor.py v2.1.1`, `goanna.js`, `00-ofc-hardware-tier.js`, and `OFC-Net` `all.js`.
     3. **`uBlock0 1.16.6.1` upstream filter poisoning + legacy `privelem@adoxa.xpi`:** `autoUpdate: true` pulled 2026 filter lists (`145.3 MB` `ublock0.sqlite`) with uBO `1.50+` syntax that false-positived all 9 `youtube.com/s/desktop/10f48ce7/*` `.js`/`.css` assets (`ShadyDOM.patch is not a function`, `domNodes: 581`). Patched `js/background.js` inside `uBlock0@raymondhill.net.xpi` (`autoUpdate: false`) on target + `OFC-Net` repo, reset `ublock0.sqlite` (`12 KB` clean DB w/ Wave 15 YouTube filters), parked non-e10s `privelem@adoxa.xpi`, and added `syncSkeletonPlayerStacking()` to `youtube-video-first.user.js` (`6f347bb8...`).
   - **Persistent Suite A test media:** staged `/usr/local/ofc/test_media/{ofc_test_sample,ofc_avsync_flash_chirp}.mp4` (`2,848,208 B` / `609,316 B`, `ffmpeg -v error` exit `0`) + embedded `ensure_test_media()` & Suite A1/A2 timing polish in `tools/ofc_net_regression_bench.py`.
   - **Live dogfood (`captures/rc1_live_dogfood_report.json`):** **`8/10 PASS, 2 FAIL, 0 SKIP`** (`06_ofc_companion` **`PASS`** `v2.1.0, mode=2-way, ram_mb=6144, bios=OFC-BIOS v2.2.0`; only the 2 documented PPC `gdb-967` `stabs` / `radare2 5.9.8` `nop` caveats remain).
   - **`w29b_rc1_verified` vs `w28` (`docs/192_`) & `w27` (`captures/benchmarks/w29b_rc1_verified.json`):**

| Metric | Prior (`w27` / `docs/192_`) | Verified (`w29b_rc1_verified`) | Status |
| :--- | ---: | ---: | :---: |
| Hygiene: all checkpoints OK | `True` | **`True`** | **PASS** |
| Suite A1: direct MP4 `currentTime` / optical RX | `null` | **`3.344 s` / `4/4` active, `0` dropouts, `pk 0.8939`** | **IMPROVED** |
| Suite A2: WebAudio max RMS / optical RX | `0.010204` | **`0.048276` (`4.7×`) / `6/6` active, `0` dropouts, `0` NaN** | **IMPROVED** |
| Suite A3: Optical loopback / L-R sep | `True / 148.04 dB` | **`True / 155.16 dB` (`corr_peak: 1.0`, `0.227 ms`, `0` drop)** | **PASS** |
| Suite A3: Browser A/V sync (`5/5` paired) | `-121.24 ± 18.3 ms` | **`-70.1 ± 18.15 ms` (`5/5` flash, `5/5` pip, `5/5` paired)** | **IMPROVED** |
| Suite B: CNN visual first paint | `27,308 ms` | **`13,885 ms` (timed out at `81.5 s`, RSS `901.6 MB`, `129.5 s` clamp)** | **HOLD (`w30` fix)** |
| Suite E: Reddit `domNodes` / visual | `1,441` | **`1,449` (crisp `reddit.png`, timed out at `56.6 s`, `49.0 s` clamp)** | **HOLD (`w30` fix)** |
| Suite C: YT Home load / `domNodes` / hover | `40,175 ms` / `4,552` / `245.5 ms` | **`17,881 ms` (grey skeleton `yt_home.png`, `visImgs="0/0"`, `91.75 °C` panic)** | **HOLD (`w30` fix)** |
| Suite D: YT Watch max `ct` / `domNodes` / optical RX | `150.36 s` / `4,902` / `22` (`0` drop) | **`150.891 s` (`ump.spsrejectfailure`, `tmr=16`, `yt_30s.png` blank, `144.4 s` clamp)** | **HOLD (`w30` fix)** |
| Suite D: `yt_95s.png` / userscripts | Full color / `3/0` | **Full-color Big Buck Bunny / `3/0` (`0` err)** | **PASS** |

   - **Historical `w29b` note (superseded by `docs/193_` audit & `w30` remediation):** `w29b` also ran optical loopback at `44.1 kHz` instead of `48 kHz` (`-340.06 ms/min` A/V drift) and failed `ofc_fast_mach_hist.py` (`rc=2`, missing in `/tmp`). All P0/P1 fixes are now wired into `build_ofc_ml_10_8_5_community_dmg.py` pending Gate 3 `w30_rc1_final.json`.
   - **Offline selftests (2026-12-26):** `live_of_window.py --selftest` **PASS**, `test_ofc_thermal_guard.py` **`14/14` PASS**, `ofc_safe_reboot.py --selftest` **`9/9` PASS**, `test_ofc_memgovernor.py` **`6/6` PASS**, `build_ofc_ml_10_8_5_community_dmg.py --selftest` **PASS (`30` payload files, `0` leaks, `0` `X64_PCACHE_SYNC`)**.
