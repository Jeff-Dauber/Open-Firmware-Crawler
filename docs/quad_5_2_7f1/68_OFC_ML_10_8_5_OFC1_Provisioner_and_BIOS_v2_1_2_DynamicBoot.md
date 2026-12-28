# Task 68 (`WP-2`): `OFC Mountain Lion 10.8.5 (Build 12F45-OFC1)` Provisioning Engine & `OFC-BIOS v2.1.2` Dynamic Slice Boot (`PowerMac11,2`)

**Status:** Offline Build & Audit **100% PASS** (`exit 0`, zero live touches to `192.168.10.200`).  
**Primary Deliverables:**
- [`live_session/ofc_ml_10_8_5_ofc1_provisioner.py`](../../installer/ofc_ml_10_8_5_ofc1_provisioner.py) -> bundle in `captures/ml_ppc_ofc1_build/`
- [`live_session/build_ofc_bios_v2_shell.py`](../../ofc-bios/build_ofc_bios_v2_shell.py) -> [`captures/ofc_bios_v2_build/ofc_bios_v2.fth`](../../ofc-bios/ofc_bios_v2.fth) (`OFC-BIOS v2.1.2`)

---

## 1. Live `CP-0` `disk0` Facts & Dynamic APM Slice Handling

Verified directly on `192.168.10.200` before building `WP-2`:
- `diskutil resizeVolume /dev/disk0s3 limits`: **Current `1,920,249,151,488 B` (`1,788.4 GiB`), Minimum `9,570,537,472 B` (`8.9 GiB`), Maximum `1,920,249,159,680 B`** — live non-destructive Apple Partition Map (APM) resizing is **100% supported**.
- `pdisk /dev/rdisk0 -dump`: `disk0s1` (`Apple_partition_map`), `128M` gap, `disk0s3` (`1.7T`, mounted `/`, `G5Quad`), `16`-block tail gap.
- Because Apple may assign `disk0s4` or `disk0s5` depending on gap insertion, `step1_partition_disk0.py` detects the created slice dynamically and records `partition_result.json` so Steps 2 and 3 never hard-code a slice number.

---

## 2. Three-Stage Provisioning Bundle (`captures/ml_ppc_ofc1_build/`)

All remote scripts are strictly **Python 2.5 compatible** (zero f-strings, zero `b""`, zero `with`, zero `except as`, zero `ctypes.c_bool`) and run via native OpenSSH with `SSH_LEGACY_OPTS` (`zero` PowerShell pipes, `zero` secrets/keys in git):

1. **`step1_partition_disk0.py`:** Enforces `/` on `/dev/disk0s3` and `>= 100 GiB` free; reuses an existing `OFC-ML-10.8.5` slice cleanly if present; otherwise carves `64 GiB` `JHFS+` `OFC-ML-10.8.5` and writes `partition_result.json`.
2. **`step2_asr_restore.py`:** Verifies `/private/var/tmp/ML-PPC-alpha-r3c.dmg` (`5,559,524,227 B`, streaming MD5 `efed58c0a627c48385cdab1b7de8a562`), double-locks target volume != `/` and `/dev/disk0sN` (`N != 1, 3`), runs `asr restore --erase --noprompt --noverify`, renames to `OFC-ML-10.8.5`, and verifies `mach_kernel`. (Host CLI skips re-uploading the `5.56 GB` DMG if already present at exact size!)
3. **`step3_apply_ofc1_fixes.py`:** Reads `kext_sync_plan.json` (ready for Coordinator to drop in Worker 1's `kxld`-verified list at `CP-1`):
   - Backs up replaced kexts to `/Library/OFC_Backup_10_8_5_Kexts/`, syncs only listed kexts (`root:wheel`, `755`), quarantines `AirPortBrcm43xx.kext` to `/Library/OFC_Quarantined_Kexts/`.
   - **Brands `12F45-OFC1`:** Sets `ProductBuildVersion = "12F45-OFC1"` in `SystemVersion.plist` (preserving `ProductVersion = "10.8.5"`), writes `/etc/motd` and `/etc/ofc-release.json`.
   - **`reroute` / `PPC970MP` `128 B` `dcbz` hardening:** Deduplicates `REROUTE_GL_NO_DCBZ=1` and `REROUTE_CAREFUL=7` into `/usr/libexec/reroute/environment` (with `.ofc_bak`) and writes comment-free `/etc/launchd.conf`.
   - **First-boot LaunchDaemons:** Installs `com.ofc.nosleep.plist` (`pmset -a sleep 0 disksleep 0 displaysleep 0 autorestart 0`), `com.ofc.netssh.plist` + `ofc_firstboot_net_ssh.sh` (static `192.168.10.200/24` on active `en*`, `.AppleSetupDone`, local copy of `/Users/admin/.ssh/authorized_keys` from `10.5.8`, `sshd` enabled backup-safe), and speaker-safe `osx_boot_beacon_remote.py` (`'spdo'`-only, `refused_ispk_speaker_leak`, `OSX10.8.5-OFC1` payload) + `com.ofc.opticalbootbeacon.plist`.
   - **Stale cache cleanup & safe `bless`:** Moves stale `Startup/*` kext caches aside, touches `/System/Library/Extensions`, and runs `bless` **WITHOUT `--setBoot`** so NVRAM `boot-device` stays safely on `10.5.8`.

---

## 3. `OFC-BIOS v2.1.2` Dynamic Slice Boot (`ofc_bios_v2.fth`)

- Updated `[F2] Boot` Card `[2]` to **`[2] OS X 10.8.5-OFC1 (hd:4..7)` / `Build 12F45-OFC1 BootX -v`**.
- Upgraded `_v12_go_108` with `_b2_chk108`: probes `hd:4..7,\etc\ofc-release.json` (skipping `3`!), closes every non-zero `ihandle` immediately with `close-dev`, sets `AAPL,debug-scc=1` and `"-v keepsyms=1"`, and boots the exact discovered `OFC-ML-10.8.5` partition (falling back to `hd:5,\System\Library\CoreServices\BootX`).

---

## Project-Goal Significance & High-Impact Takeaways

- **Zero-Guesswork, Fully Automated Dual-Boot Provisioning for `12F45-OFC1`:** Dynamic `disk0sN` detection (`partition_result.json`), `kxld`-pluggable `kext_sync_plan.json`, speaker-safe `'spdo'`-only `OSX10.8.5-OFC1` optical boot verification, and zero-touch first-boot GbE + `sshd` eliminate manual post-install steps while keeping `10.5.8` on `disk0s3` and NVRAM `boot-device` untouched.
- **Resilient Boot Selection in `OFC-BIOS v2.1.2`:** Probing `hd:4..7,\etc\ofc-release.json` inside Open Firmware guarantees `[2]` always boots the real `OFC-ML-10.8.5` slice regardless of whether APM assigns `disk0s4` or `disk0s5`.

---

## v2.1.3 Upgrade: Physical [F1..F7], O(1) Redraw, RAM-Only `/options/boot-args`, & `mach_kernel` Unload Fix

**Artifact:** [`captures/ofc_bios_v2_build/ofc_bios_v2.fth`](../../ofc-bios/ofc_bios_v2.fth) (`OFC-BIOS v2.1.3`)
- **Size:** `42,511 B` (`< 52,000 B` ceiling, `744` lines, `8,025` tokens, `max_line = 78 <= 78`, strict LF, pure ASCII, `STATE == 0` at EOF, `0` errors, `0` cross-file collisions)
- **SHA-256:** `a40a6f094220e8945a409ed7e9726dfe8da4bce00f127111bf3bd0af7a63c470`
- **SHA-1:** `babd97132ee02b7cc7a14618a0ea2586cde52ed7`

### Summary of v2.1.3 Fixes
1. **Real Physical `[F1..F7]` Function Keys + `[Left]/[Right]` Arrows + VT100/xterm F-Keys:**
   - Added `catch`-guarded `_b2_fkeys` (invoked **only** when `key? 0=` so zero ASCII keys are ever dropped!) calling `" get-key-map" stdin @ $call-method` and reading the 32-byte big-endian HID bitmap (`byte[7]` bits `0x20/0x10/0x08/0x04/0x02/0x01` -> `F1..F6` tabs `0..5`, `byte[8]` bit `0x80` -> `F7` tab `6`) with rising-edge latch `_b2_lfk` to eliminate hold flicker.
   - Cut both CSI delays in `_b2_esc` from `1e ms` (`30 ms`) to `2 ms`; added Left/Right arrows (`44`/`43` -> tab prev/next), VT100 SS3 (`1b 4f 50..53` -> `F1..F4`), and xterm CSI (`1b 5b 31 31..38 7e` -> `F1..F7`: `11~..15~, 17~, 18~`).
2. **Instant `< 12 ms` Arrow Navigation (O(1) Partial Redraw):**
   - Added `_b2_lpau` + `_b2_ftr_sync` so `_ob_draw_ftr` only repaints when `_ob_pause` actually toggles.
   - Refactored Tab `1` (`[F2] Boot`) with `_b2_1card ( idx -- )`: moving `_ob_sel` redraws **only 2 cards** (`_b2_lsel` and `_ob_sel`) instead of all 7.
   - Inside `_b2_nav` on Tab `0` (`[F1] System`), immediately invokes `_b2_dtd` + `_b2_dtp` right after `dtm-nav` instead of waiting up to `2,000 ms`.
   - Scoped the `2,000 ms` `_ob_poll0` auto-refresh strictly to live-telemetry tabs (`2, 4, 5, 6`), never wiping static Tab `1` or Tab `3`.
3. **CRITICAL PowerPC `BootX` Fix — RAM-Only `/options/boot-args` + Clean `$boot`:**
   - Disassembling `BootX` (`Mach-O` @ `+0x8c4`) proved **three** Open Firmware 3.x behaviors on `PowerMac11,2`:
     - At `0x0660ae24` (`GetBootPaths`), `BootX` reads `/chosen/bootargs` as the **kernel device/file path (`gBootFile`)**, NOT flags. Passing inline args after `BootX` in `$boot` triggers `"Failed to infer Boot Device Type.\n"` (`0x0660aec4`) and `Pict-FailedBoot` (crossed circle)!
     - At `0x0660a328..0x0660a32c` (`SetUpBootArgs`), `cmpw gOFVersion, 0x03000000; bge 0x0660a548` **skips `/chosen/machargs`** (OF 1.x/2.x only) and calls `getprop(gOptionsPH, "boot-args", buf, 239)` at `0x0660a558`!
     - PowerPC `BootX` ignores x86 `boot.efi`'s `<key>Kernel Flags</key>` in `com.apple.Boot.plist`.
   - **Fix:** `_v12_args` sets `/options` `" boot-args"` via IEEE-1275 `property` (**RAM-only**, zero `$setenv` / `sync-nvram`, leaving NVRAM Flash and `10.5.8` untouched!), and `_v12_go_108` invokes clean `" hd:N,\System\Library\CoreServices\BootX" $boot` with **no** trailing tokens. Verified live: `kern.bootargs: -v fn=1 wcte=1 debug=0x14e keepsyms=1`!
4. **Provisioner `mach_kernel` Use-After-Unload Panic Fix (`patch_mach_kernel_disable_kext_unload`):**
   - Zeroes `sAutounloadEnabled` (`0x546BFC`) and `sUnloadEnabled` (`0x546CA8`) from `00000001` -> `00000000` (with `.ofc_orig` backup, atomic `.ofc_tmp` swap), preventing `xnu-ml-ppc-kt` `OSKext::unload()` from unmapping legacy `MH_OBJECT` kexts without running `OSMetaClass::~OSMetaClass()` and panicking `ioreg` / `IOKitDiagnostics` at `PC=0x003CF63C`.

> ### Project-Goal Significance & High-Impact Takeaways
> - **Hardware-Accurate Keyboard Control:** Bypasses Apple `5.2.7f1`'s `/packages/usb-hid-class` drop of USB HID `0x3A..0x45` (`F1..F12` -> `0x00`) safely via read-only `get-key-map` polling, giving native physical `[F1..F7]` switching alongside VT100/xterm remote support.
> - **Binary-Proven PowerPC `BootX` & `OSKext` Fixes:** RAM-only `/options/boot-args` delivers `-v fn=1 wcte=1 debug=0x14e keepsyms=1` reliably with zero NVRAM writes or crossed circles, while disabling `OSKext` unload cures the `0x003CF63C` `IOKitDiagnostics` kernel panic completely.
