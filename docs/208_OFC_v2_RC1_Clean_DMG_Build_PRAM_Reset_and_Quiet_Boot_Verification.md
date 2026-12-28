# Dossier 208 — `OFC v2 RC1` Clean DMG Build, Blank-PRAM `Install OFC-BIOS` & Quiet Release Boot Verification

**Date:** 2026-12-27  
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, BootROM `5.2.7f1`, `6,144 MB` DDR2, dual-pump LCS `#6 = 3,487–3,616 RPM`)  
**Release:** `Mac OS X 10.8.5 OFC (v2 RC1)` (`Build 12F45-OFC2-RC1`) + `OFC-BIOS v2.2.0` (`ofc_bios_nvram_helper.py v2.2.1`) + `OFC-Net v2.29.0` + `OFC-Companion v2.1.2`

---

## 1. Release Artifacts & Checksums

| Artifact | Value |
| :--- | :--- |
| **DMG Filename** | `OFC-ML-PPC-10.8.5-OFC2-RC1.dmg` (git-ignored; stale `OFC1.dmg` removed) |
| **Size** | **`5,964,625,047` bytes** (`5.55 GiB`) |
| **MD5** | **`c69e37245cff3ee22819419a1995d63f`** |
| **SHA-256** | **`93ef9d54637860b06ccb4161172344e2e87918012476b375ca51d4f3a7661669`** |
| **Format / Checksums** | `UDZO` (`zlib-level=1`, `29.6 MB/s`, `76.9%` savings), `Apple_HFS` CRC32 `$900F2DEA`, image CRC32 `$77628B19` |
| **Manifest** | `captures/ml_ppc_ofc1_build/community_dmg_manifest.json` |
| **`ofc_bios_v2.fth`** | `51,334 B`, SHA-256 `13b448cbf0e3fb21beb99460b8433b728db0f805b83383cc97d1f7c5e9ac932c` |
| **`Startup/Extensions.mkext`** | `14,314,052 B` (fat G4/G5 + `IO80211Family`, preserved on Darwin 9) |

---

## 2. Quiet Release Boot Defaults & Blank-PRAM-Safe `Install OFC-BIOS`

1. **`OFC-BIOS v2.2.0` (`live_session/build_ofc_bios_v2_shell.py`):**
   - Card `[2]` subtitle updated to **`12F45-OFC2-RC1 Graphical (fn=1)`**.
   - Default `[A]` mode `0` switched from `-v fn=1 wcte=1 debug=0x14e keepsyms=1` to quiet graphical boot **`fn=1 wcte=1`** (`NORMAL (fn=1)`). Verbose (`-v fn=1 wcte=1 debug=0x14e keepsyms=1`), Single-User (`-s fn=1 wcte=1`), and Safe (`-v -x fn=1 wcte=1`) remain selectable via `[A]` in `[F2] Boot`.
   - Re-captured & visually confirmed [05_ofc_bios_f2_boot_targets.png](../assets/screenshots/05_ofc_bios_f2_boot_targets.png) (`13,141 B`).
2. **`tools/ofc_bios_nvram_helper.py` (`v2.2.1`):**
   - Added `build_ofc_boot_nvramrc(model)` generating a self-contained **`589 B`** (`0x24d`) `nvramrc` with dynamic `hd:2..9` discovery (`open-dev` loop using `20 alloc-mem` scratch buffer, zero hardcoded `hd:3`/`hd:4`, fallback `hd:,\ofc_boot.fth`), prepending the `PowerMac11,2` `42-byte` `1.25 GHz` SCOM cure verbatim on both `--install` and `--restore-stock`.
   - Added `_kdp_ipstr` to `POISONED_KEYS`, deletes `ram-size` when set to `0x2000000`/`0x20000000`, and sets `boot-args="fn=1 wcte=1"` when blank or containing `-v` / `debug=`.
   - Unit tests (`tools/test_ofc_bios_installer.py`) **PASS**.
3. **Live `disk0s4` Polish:**
   - Stamped `SystemVersion.plist` -> `12F45-OFC2-RC1`, `com.apple.Boot.plist` -> `fn=1 wcte=1`.
   - Removed stray `/ofc_boot.fth.bak_*`, `/ofc_boot_v1_2_bak.fth`, `/Library/LaunchDaemons/com.ofc.applepushserviced.plist`, and `/usr/local/ofc/ofc_yt_bridge.py.v220.bak`.
   - Verified `ofc_bios_nvram_helper.py --install --accept-risk` scrubbed `_kdp_ipstr` and `ram-size`.

---

## 3. DMG Builder Fixes & Key Platform Findings

1. **Full Live-Parity `build_ofc_ml_10_8_5_community_dmg.py`:**
   - Writes quiet `fn=1 wcte=1` to `com.apple.Boot.plist`.
   - Stops auto-installing retired `org.ofc.ytbridge.plist` (`:4255`).
   - Scrubs `Users/user/Library/Application Support/OFC-Net` and `Users/user/Library/Caches/OFC-Net`.
   - Syncs all live in-place `10.8.5` fixes (`System Preferences.app`, `CoreGraphics` + `.ofc2_bak`, `System.keychain`, `Mail`/`AddressBook`/`Notes.iaplugin`, `com.apple.iCloudHelper.xpc`, `root64` `CommerceKit` + `storeagent`, `ARDAgent.app`, `AppleVNCServer.bundle`, `SharingPref.prefPane`, `com.apple.systempreferences.writeconfig.plist`, `ofc_writeconfigd`, `ab_lockfile_shim.dylib`, `/ofc_dumps.vault`) with clean `chflags -R nouchg,noschg` + `rm -rf` replacement before `ditto` on the 3 Sharing/ARD bundles (**`30/30` `ditto rc=0`**).
   - Fixed `bless` call (`--folder` + `--file .../BootX` + `--label`, matching fixed `G5Quad` `finderinfo[1]`: previously pointed to Intel `boot.efi`).
2. **Real Platform Finding — `10.8.5` `10A96` `DiskImages.framework` (`10.8v345`) Crash:**
   - On `10.8.5` PPC, `hdiutil convert` segfaulted (`SIGSEGV: 11`) on the full DMG and failed every `32 MB` reproducer (`M1` `-tasks 1`: `image data corrupted`; `M2` `create -srcdevice`: `I/O error`; `M3` `UDRW`/`UDCO`/`UDRO`: `image data corrupted`; shadowless `convert -format UDZO`: `SIGBUS: 10`).
   - Adding Darwin 9 donor-volume support (`/Volumes/OFC-ML-10.8.5` read-only) to `build_ofc_ml_10_8_5_community_dmg.py` allowed retail **`10.5.8` (`9L31a`)** to build, `asr imagescan`, and verify the `5.56 GiB` DMG cleanly with zero errors.
3. **Other Real Findings Caught in End-to-End Test:**
   - `G5Quad` (`10.5.8`) had `finderinfo[1]` pointing to Intel `boot.efi` instead of `<CHRP-BOOT>` `BootX`; fixed via `bless --folder ... --file .../BootX`.
   - `10.8.5`'s `diskmanagementd` returns `-69812` / `-69874` on partition-map resize; partitioning/reclaiming `disk0s5` runs cleanly from `10.5.8`.
   - Stale `/private/var/tmp/ofc_dmg_build.rc` fixed by deleting `.log`/`.rc` synchronously before `nohup`.

---

## 4. End-to-End Clean Install (`asr restore`), Blank-PRAM Install & Reclaim Verification

1. **Partition & Restore (on `10.5.8`):**
   - Resized `disk0s4` (`66.4 GiB -> 34.0 GiB`) and created `disk0s5` (`OFC-RC1-Clean`, `32.4 GiB`).
   - `asr restore --source /private/var/tmp/OFC-ML-PPC-10.8.5-OFC2-RC1.dmg --target /dev/disk0s5 --erase --noprompt` restored and verified `0..100%` (`12 GiB` used, `20 GiB` free).
2. **Untouched Restored-Image Audit (`disk0s5`, BEFORE any lab SSH staging):**
   - **PASS:** `12F45-OFC2-RC1`, `fn=1 wcte=1`, `bless -> BootX`, `OFC-Companion 2.1.2`, `OFC-Net 2.29.0` (`processCount=2`, `webgl.disabled=true`, iPad Safari UA), `Install OFC-BIOS.app`, `System.keychain` (`99,604 B`), `Extensions.mkext` (`14,314,052 B`), `Mail`/`AddressBook`/`Notes.iaplugin`, `root64 CommerceKit` (`3,738,048 B`), `ofc_bios_v2.fth`/`ofc_boot.fth` (`51,334 B`), `ofc_dumps.vault` (`16 MB`), `/usr/local/bin/gcc` (`10.5.0`), `/opt/ofc_ports/bin/gdb`, `/opt/ofc_ports/bin/r2`.
   - **HYGIENE PASS (6/6 absent):** `var/root/.ssh/authorized_keys`, `Users/user/.ssh/authorized_keys`, `com.ofc.netssh.plist`, `org.ofc.ytbridge.plist`, `com.ofc.applepushserviced.plist`, `Users/user/Library/Application Support/OFC-Net`.
3. **Clean Boot (`disk0s5`):**
   - Booted `/dev/disk0s5` as `/` in **`60.7s`** (keeping only the `PowerMac11,2` `42B` SCOM cure for POST thermal safety per `AGENTS.md` Invariant #2).
   - Verified `ofc_ram` (`1.0 GiB`), `Pump #6 = 3,616 RPM`, `ofc_thermal_guard.py` (fail-safe `1.25 GHz` + `100%` air fans on 7 non-pump channels, `#6/#7` untouched), `ofc_card_affinity_balancer.py` running, `gcc 10.5.0`, `gdb`, `radare2 5.9.8`, `cmake 3.31.3`, and fresh-profile `OFC-Net :4256/status` (`ok: true` in `~8s`).
   - *Honest first-boot observations:* CPU diode sensors read `0` momentarily right after headless `mac-boot` (which `ofc_thermal_guard` safely treated as `temp=None` -> `1.25 GHz` + `100%` fans); `OFC-Companion` (`org.ofc.companion.plist`) waits for GUI user login; fresh `OFC-Net` profile reported `multiProcess: false` on `:4256/status` on its very first unlogged-in SSH launch before `ofc_memgovernor` / GUI session init.
4. **Blank-PRAM `Install OFC-BIOS` & Auto-Boot Proof:**
   - Cleared IODTNVRAM inside booted `disk0s5` (`nvramrc` missing, `boot-args` missing, `boot-command=mac-boot`, `use-nvramrc?=false`).
   - Ran `/usr/bin/python /usr/local/ofc/ofc_bios_nvram_helper.py --install --accept-risk` -> `OK: Installed OFC-BIOS v2.2.1 persistent boot-command=ofc-boot on PowerMac11,2 (staged=0 files, nvramrc=589B, SCOM_guard=True).`
   - Rebooted -> **`OFC-BIOS v2.2.0` auto-started on UDP `:4242`** (`boot-command=ofc-boot`, `use-nvramrc?=true`, `boot-args=fn=1 wcte=1`, `nvramrc=0x24d / 589 B`), verified, and booted back into primary `disk0s4`.
5. **Reclaim & Cleanup:**
   - Erased `disk0s5` to `Apple_Free` (`67,887,728` blocks) and regrew `disk0s4` from `10.5.8` back to exact **`71,265,738,752 B` (`66.4 GiB`, `17 GiB` used, `49 GiB` free)**.
   - Restored `boot-device=first-boot/@0:4,\\:tbxi`, `boot-args=fn=1 wcte=1`, `boot-command=ofc-boot`, `use-nvramrc?=true`.
   - Removed temporary lab SSH files (`com.ofc.netssh.plist`, `ofc_firstboot_net_ssh.sh`, `/private/var/root/.ssh`) from `10.5.8` `G5Quad`.

---

## 5. Final Compliance, `LICENSES/`, `<THIRD_PARTY_GAME>` Gate & `_vc_blit_rect` 8bpp Spinner Fix Addendum (`2026-12-27`)

- **Boot Logo Spinner Regression (`IMG_0436.HEIC`) — 12-Byte `mach_kernel` Cure:**
  - Root cause: `_vc_blit_rect` 8bpp branch shifted pixel offset by `2` (`rlwinm r3,r3,2,0,29`), wrote 16-bit halfwords (`sth r2,0(r4)`), and stepped by `2` bytes (`addi r4,r4,2`), producing a white-striped rectangle shifted right to ~75%.
  - Fixed in both live `disk0s4` `/mach_kernel` and `build_ofc_ml_10_8_5_community_dmg.py` (`patch_mach_kernel()` + pre-detach audit):
    - `0x000D7950`: `5463103a` -> `60000000` (`nop`)
    - `0x000D79A0`: `b0440000` -> `98440000` (`stb r2,0(r4)`)
    - `0x000D79A4`: `38840002` -> `38840001` (`addi r4,r4,1`)
  - Dropped unused `assets/ofc_boot_splash_*` from DMG payload and release manifest.
- **Reconciled Licensing & Public Hygiene (`OFC-Public` vs Community DMG):**
  - Bundled all 10 verbatim upstream license texts in `LICENSES/` (and `/Users/Shared/OFC Tools/LICENSES/` in DMG). Verified `/opt/ofc_ports/bin/ffmpeg` (`6.1.2`) has zero `--enable-gpl` / `--enable-version3` flags -> pure `LGPL-2.1-or-later`.
  - Updated root `EULA.md`, `PRIVACY.md`, `THIRD_PARTY_NOTICES.md`, `README.md`, `FEATURES_AND_HIGHLIGHTS.md`, `OFC_QUICKSTART_GUIDE.md`, and `sdk/OFC_AI_AGENT_SDK_REFERENCE.md` (`DMCA@epicyclelabs.com`, genuine Apple hardware/OS X affirmation, nominative trademarks, Patreon separation firewall, accurate `AOSKit` missing-symbol `dyld` crash guard framing, `OFC-Companion v2.1.2`, `:4255` retired/legacy).
  - Installed native PPC32 Cocoa `NSAlert` ownership gate wrapper (`tools/uplink_gate_wrapper/UplinkGate.m`) at `/Applications/<THIRD_PARTY_GAME>/Contents/MacOS/<THIRD_PARTY_GAME>` -> `<THIRD_PARTY_GAME>.bin` (persists `~/.ofc_onlink_acceptance.json`).
  - Upgraded `tools/export_public_github.py` to `v2.2.0` (`462` files, `7,797,805 B`, **`0` violations**; preserves `docs/205_`, keeps `"FairPlay"` allowed per Option 2B, exempts `DMCA@epicyclelabs.com`, blocks private GitLab URLs, personal emails, and raw `<THIRD_PARTY_GAME>`/`<THIRD_PARTY_GAME>`/`<THIRD_PARTY_GAME>`).
  - Rebuilt single final `OFC-ML-PPC-10.8.5-OFC2-RC1.dmg` on retail `10.5.8` (`21m07s`, `5,964,625,047 B`, MD5 `c69e37245cff3ee22819419a1995d63f`, SHA-256 `93ef9d54637860b06ccb4161172344e2e87918012476b375ca51d4f3a7661669`), pulled and hash-verified bit-exact in `266.4s`, then cleaned remote DMG/temp files and restored release NVRAM (`hd:4,\\:tbxi`, `fn=1 wcte=1`, `ofc-boot`, `use-nvramrc?=true`, `ram-size` deleted).
  - Rebooted `10.5.8` -> `OFC-BIOS v2.2.0` (verified auto-boot in `68.5s`, `nvramrc = 0x24d / 589 B`) -> primary `disk0s4` (`12F45-OFC2-RC1`, online in `14.5s`): verified `hw.memsize = 6,442,450,944` (`6,144 MB` uncapped), `boot-args = fn=1 wcte=1`, live `/mach_kernel` 12B `_vc_blit_rect` bytes (`60000000`, `98440000 38840001`), `Pump #6 = 3,732 RPM`, `CPU A0 = 72.97°C` / `A1 = 65.14°C` / `B0 = 42.41°C` / `B1 = 42.27°C`, `ofc_thermal_guard.py` + `ofc_card_affinity_balancer.py` active, and zero panics.
  - All `9/9` release gates PASS (`TOTAL_FAILED=0`).
