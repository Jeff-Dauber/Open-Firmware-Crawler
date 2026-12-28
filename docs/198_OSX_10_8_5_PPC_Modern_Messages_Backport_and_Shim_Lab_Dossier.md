# Dossier 198 — OS X 10.8.5 PPC: Modern `Messages.app` (`10.11.6` v9.2 & `10.12.6` v10.0) Extraction, RE, and Live Compatibility Shim Lab

- **Date:** `2026-12-26`
- **Target:** `PowerMac11,2` (Quad G5, `4× PPC970MP @ 2.50 GHz`, `6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC2-RC1`, `reroute64`)
- **Clean-room tools (all `--selftest` PASS):**
  - `tools/messages_backport_lab/fetch_apple_pbzx_messages.py` — surgical `xar` + `pbzx` HTTP-Range extractor
  - `tools/messages_backport_lab/analyze_messages_abi.py` — Mach-O 64-bit ABI, ObjC `selref`, and `x86_64` ISA extension (`SSSE3`/`SSE4.1`/`SSE4.2`/`POPCNT`/`AVX`) auditor
  - `tools/messages_backport_lab/build_shim_frameworks.py` — two-level-namespace clean-room stub framework generator (`LC_DYLD_INFO_ONLY` bind attribution)
  - `tools/messages_backport_lab/patch_macho_flat_unresolved.py` — surgical lab-only `BIND_SPECIAL_DYLIB_FLAT_LOOKUP (0x3E)` rewriter for missing `root64` symbol binds
  - `tools/messages_backport_lab/ofc_messages_compat_shim.c` — pure-C `x86_64` compatibility shim (user-mode `SSSE3`/`SSE4.1`/`POPCNT` `SIGILL` emulator, `libSystem` polyfills, deferred `AppKit`/`Foundation` polyfills, `__DATA,__interpose` hooks, `NSObject` selector-miss tracer)
  - `tools/messages_backport_lab/ofc_messages_mach_probe.py` — `PPC_THREAD_STATE64` Mach sampler + `reroute64` launcher + `gdb` probe
- **Structured data:**
  - `captures/messages_backport_abi_audit.json`
  - `captures/messages_backport_live_runs.json`
- **Legal / Safety / Hardware Boundary:**
  - **Zero** proprietary Apple binaries, `.nib`, `.car`, or `.framework` files are committed to git (all extracted/patched artifacts live strictly outside the repository in untracked scratch and target lab `/Volumes/G5Quad/ofc_messages_lab/`).
  - Stock `/Applications/Messages.app` (`7.0.1`, SHA-1 `917a59f6e58bde98a03198ff648859a03f8012ee`) and `/usr/libexec/reroute/root64` were **never modified**.
  - **Zero** Intel `AppleSMC` FairPlay key spoofing (`OSK0`/`OSK1`, `Gq3489ugfi`, `Fyp98tpgj`, `kbjfrfpoJU`), `NACInit`/`validation-data` interception, or `Anisette` bypasses were attempted or built. All stub frameworks are inert local no-ops.

---

## 1. Executive Summary

We surgically extracted official Apple **`Messages.app 9.2` (OS X `10.11.6` El Capitan, Build `5100`)** and **`Messages.app 10.0` (macOS `10.12.6` Sierra, Build `5500`)** from `swcdn.apple.com` Combo Updates (`pbzx` HTTP-Range extraction downloaded `283.46 MB` / `1,331.6 MB` for `10.11.6` and just **`33.32 MB` / `1,616.0 MB` (`2.1%`)** for `10.12.6`), dissected all three generations side-by-side (`7.0.1` vs `9.2` vs `10.0`) with `objdump`, `/usr/local/bin/r2`, `/usr/local/bin/gdb`, `PPC_THREAD_STATE64` Mach sampling, and `reroute64` `X64_LOG=1`, and pushed **both** newer versions live on `PowerMac11,2` (`10.8.5 OFC v2 RC1`):

1. **Major ISA Cliff Discovery:** **`10.11.6` `Messages 9.2` AND its real extracted `AuthKit`, `AuthKitUI`, `SocialAppsCore`, and `SocialUI` frameworks contain `0` `SSSE3`, `0` `SSE4.1`, `0` `SSE4.2`, `0` `POPCNT`, and `0` `AVX` instructions.** **`10.12.6` `Messages 10.0` crosses the Penryn `SSE4.1` cliff with `221` `SSE4.1` instructions** (`roundsd` = `106`, `pinsrd` = `39`, `insertps` = `15`, `pinsrb` = `15`, `roundss` = `12`, `roundpd` = `10`, `extractps` = `6`, `blendvpd` = `5`, `pextrd` = `4`, `pmovzxbd` = `4`, `pcmpeqq` = `2`, `pextrq` = `2`).
2. **Stage 1A (`-quitAtMain` Link & Init Gate): `PASS` (`rc == 0`) on BOTH `9.2` and `10.0`!**
   - `Messages 9.2` (`10.11.6`): **`dyld_images = 227`**, `1.261 s`, **`rc = 0`**, `0` crashes, `0` `SIGILL`, `0` stderr.
   - `Messages 10.0` (`10.12.6`): **`dyld_images = 232`**, `1.267 s`, **`rc = 0`**, `0` crashes, `0` `SIGILL`, `0` stderr.
3. **Stage 2B (`NSApplicationMain` Entry): `PASS` on BOTH `9.2` and `10.0`!**
   - Disassembly of `_main` in `r2` exposed the exact pre-UI deadlock: both `9.2` (`0x1000026b0`) and `10.0` (`0x100002ac9..0x100002b01`) call `IMDSMSRecordStoreGetSchemaVersion()` and block forever inside `CFUserNotificationReceiveResponse` waiting for `com.apple.MessagesHistoryImporter` when the returned schema version is `<= 0x1f3f` (`7999`).
   - Interposing `IMDSMSRecordStoreGetSchemaVersion() -> 9000` via `__DATA,__interpose` unlocked **`NSApplicationMain(argc=1, ...)`** on **both** `Messages 9.2` (`445.6M` translated `x86_64` insns, `6` threads, `>131.8 s` alive, `0` crashes) and `Messages 10.0` (`446.4M` translated `x86_64` insns, `4` threads, `14.57 s` watchdog, `0` crashes)!
   - The next exact live blocker in both `9.2` and `10.0` is `+[NSApplication sharedApplication]` -> `HIToolbox` -> `HIServices` -> `LaunchServices` -> `CarbonCore` -> `liblaunch.dylib` -> `mach_msg_trap` waiting on `WindowServer` / `coreservicesd` (`com.apple.reroute.csd.0.<pid>` bootstrap lookup `1102` when run via `bsexec` / `REROUTE_CSD=0`).
4. **Stage 2C (Real Extracted `10.11.6` `AuthKit` + `SocialAppsCore` Test):** Executed **`88,271,047`** `x86_64` instructions before hitting a single missing `10.9+` Foundation constant string (`dyld: Symbol not found: _NSKeyedArchiveRootObjectKey` in `AuthKit.framework`).

---

## 2. Surgical `xar` + `pbzx` Extraction Results

| Release | Official `swcdn.apple.com` Package | Full Pkg | Downloaded | % Downloaded | Extracted |
| --- | --- | ---: | ---: | ---: | --- |
| `10.11.6` | `OSXUpdCombo10.11.6Auto.pkg` | `1,331.6 MB` | `283.46 MB` | `21.3%` | `Messages.app 9.2` + `10` PrivateFrameworks (`1,031` files, `273` dirs, `4` symlinks) |
| `10.12.6` | `macOSUpdCombo10.12.6Auto.pkg` | `1,616.0 MB` | `33.32 MB` | `2.1%` | `Messages.app 10.0` (`305` files, `83` dirs, `4` symlinks) |

Note: Combo Updates store `Payload` as `pbzx` streams of 16 MB `xz`-compressed `cpio odc` chunks (`070707` ASCII headers). `fetch_apple_pbzx_messages.py` indexes chunk boundaries via 16 KB HTTP `Range` peeks and fetches contiguous spans covering cross-chunk entries.

---

## 3. Static Mach-O ABI, Framework & ISA Comparison (`7.0.1` vs `9.2` vs `10.0`)

| Metric | `Messages 7.0.1` (`10.8.5` stock) | `Messages 9.2` (`10.11.6`) | `Messages 10.0` (`10.12.6`) |
| --- | ---: | ---: | ---: |
| Build / SDK | `3322` / `12F1` | `5100` / `15F24` | `5500` / `16F48` |
| Binary size | `3,572,192 B` | `3,024,464 B` | `3,278,496 B` |
| `LC_VERSION_MIN_MACOSX` | `10.8.0` | `10.11.0` | `10.12.0` |
| `NSPrincipalClass` | `FezApplication` | `NSApplication` | `NSApplication` |
| `LC_MAIN` / `PIE` / `CodeSig` | Yes / Yes / Yes | Yes / Yes / Yes | Yes / Yes / Yes |
| `LC_LOAD_DYLIB` count | `59` | `47` | `53` |
| Missing vs full `2,009`-path `root64` | `0` | `7` external (+bundled `AVCore`, `10.8.5` `CoreImage`) | `14` external |
| Undefined symbols | `1,469` | `1,335` | `1,350` |
| Missing binds vs `142,223` `root64` exports | `0` | `107` | `+16` (`123` combined) |
| `.nib` count / `Assets.car` | (stock bundle) | `451` / none (`0 B`) | `135` / `61,551 B` (`BOMS`) |
| `SSSE3` / `SSE4.2` / `POPCNT` / `AVX` | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` |
| **`SSE4.1` instructions** | **`0`** | **`0`** | **`221`** |
| `r2` `_main` (`entry0`) | — | `0x10000251c` (`-quitAtMain` supported) | `0x10000292c` (`-quitAtMain` supported) |

### Key Framework Observations
- **`Messages 9.2` (`10.11.6`)** links only **7** frameworks absent from `10.8.5` `root64` (`AuthKit`, `AuthKitUI`, `ContactsAutocomplete`, `MessagesKit`, `SocialAppsCore`, `ToneKit`, `ToneLibrary`), because `AVCore.framework` (`369,088 B`) ships inside `Messages.app/Contents/Frameworks/` and `CoreImage.framework` (`3,680,944 B`) exists on `10.8.5` inside `QuartzCore.framework/Versions/A/Frameworks/CoreImage.framework` (and **must** be used instead of a stub because `ScalableUserInterface` requires `_OBJC_CLASS_$_CIBitmapContext`).
- **`10.11.6` PrivateFrameworks ISA check:** `AuthKit` (`2.72 MB`, `0` missing dylibs vs `10.8.5` `root64`!), `AuthKitUI` (`521 KB`), `SocialAppsCore` (`271 KB`), and `SocialUI` (`1.38 MB`) all have **`0` `SSSE3` / `0` `SSE4.1` / `0` `SSE4.2` / `0` `POPCNT` / `0` `AVX`**.
- **`Messages 10.0` (`10.12.6`)** adds `IMSharedUtilities`, `ContactsUI`, `IMSharedUI`, `Intents`, `TelephonyUtilities`, `Assets.car` (`BOMS` v2+), and **`221` `SSE4.1` instructions** (`roundsd`: 106, `pinsrd`: 39, `insertps`: 15, `pinsrb`: 15, `roundss`: 12, `roundpd`: 10, `extractps`: 6, `blendvpd`: 5, `pextrd`: 4, `pmovzxbd`: 4, `pcmpeqq`: 2, `pextrq`: 2).

---

## 4. Multi-Tool Debugging Evidence (`r2`, `gdb`, Mach `PPC_THREAD_STATE64`, `reroute64`)

1. **`/usr/local/bin/gdb` (`ppc32`):** Attaching/loading `x86_64` Mach-O reports:
   `unable to read unknown load command 0x24 / 0x2a / 0x80000028 / 0x26 / 0x29` -> `Architecture of file not recognized.` (Expected because `gdb` is 32-bit `ppc` targeting host Mach-O, whereas `reroute64` is 64-bit `ppc64` translating `x86_64` guest code.)
2. **Mach `PPC_THREAD_STATE64` (`ofc_messages_mach_probe.py`):** Successfully attached to live `ppc64` `reroute64` (`flavor=5, count=76`, `ppc64_state_ok: true`), capturing `srr0`, `srr1`, `r1`, thread count (`7` PPC64 Mach threads on `9.2`), `faults` (`38,058`), `cow_faults` (`3,889`), `messages_sent` (`416`), `messages_received` (`141`), `syscalls_mach` (`1,543`), `syscalls_unix` (`12,678`), `csw` (`585`).
3. **`/usr/local/bin/r2 -a x86 -b 64` on target:** Disassembled `_main` of both `9.2` and `10.0`, uncovering:
   - The hidden `-quitAtMain` smoke-test CLI flag (`0x10000253f` in `9.2`, `0x10000294e` in `10.0`)
   - The `IMDSMSRecordStoreGetSchemaVersion()` <= `0x1f3f` (`7999`) check that triggers an infinite `CFUserNotificationCreate` / `CFUserNotificationReceiveResponse` wait for `com.apple.MessagesHistoryImporter`.
4. **Three Subtle `dyld-210.2.3` / `reroute64` Invariants Proven Live:**
   - **`LC_VERSION_MIN_MACOSX`:** `10.8.5`'s `dyld-210.2.3` **accepts** both `10.11.0` and `10.12.0` unmodified (no Mach-O version patch required!).
   - **`LC_DYLD_INFO_ONLY` patching:** Rewriting `weak_bind` aborts (`bad weak bind opcode 64`); rewriting `lazy_bind` shifts byte offsets hardcoded inside `__TEXT,__stub_helper` `push imm32` (`bad lazy bind opcode 110`). Only `bind` should be rewritten to `BIND_SPECIAL_DYLIB_FLAT_LOOKUP (0x3E)`, and `__LINKEDIT` updates must write `vmsize` at `off+32` and `filesize` at `off+48` (preserving `fileoff` at `off+40`).
   - **Deferred `DYLD_INSERT_LIBRARIES` constructors:** Calling `class_getInstanceMethod(NSView, ...)` inside an early `__attribute__((constructor))` triggers `+[NSView initialize]` -> `+[NSUserDefaults standardUserDefaults]` -> `malloc_zone_malloc(NULL)` `SIGSEGV` before `libSystem`/`CoreFoundation` finish initializing. Deferring via `__DATA,__interpose` on `IMDSMSRecordStoreGetSchemaVersion` and `NSApplicationMain` eliminates the crash cleanly.

---

## 5. Live Stage-by-Stage Progression (`192.168.10.200`)

| Stage | Target | Result | `dyld` Images | `x86_64` `icount` | Key Finding / Blocker |
| --- | --- | --- | ---: | ---: | --- |
| `stage0_9_2` | `9.2` unshimmed | `rc=133` (`SIGTRAP`) | `5` | `106,588` | `Library not loaded: AuthKit.framework` |
| `stage0_10_0` | `10.0` unshimmed | `rc=133` (`SIGTRAP`) | `5` | `106,588` | `Library not loaded: AuthKit.framework` |
| `stage1a_9_2_unpatched` | `9.2` + stubs only | `rc=133` (`SIGTRAP`) | `227` | `122,402,464` | `Symbol not found: _kAccountDataclassMessages` (`Accounts.framework`) |
| `stage1a_9_2_quit` (pre-CoreImage fix) | `9.2` + stubs + flat-bind | `rc=133` (`SIGTRAP`) | ~`200` | `60,471,334` | `CoreImage` stub lacked `_OBJC_CLASS_$_CIBitmapContext` for `ScalableUserInterface` |
| **`stage1a_9_2_quit`** | **`9.2` `-quitAtMain`** | **`rc=0` PASS (`1.261s`)** | **`227`** | — | **All 47 dylibs + ctors + `_main` clean exit (`0` crashes, `0` `SIGILL`)** |
| **`stage1a_10_0_quit`** | **`10.0` `-quitAtMain`** | **`rc=0` PASS (`1.267s`)** | **`232`** | — | **All 53 dylibs + ctors + `_main` clean exit (`0` crashes, `0` `SIGILL`)** |
| `stage1b_9_2_gui` | `9.2` (pre-schema hook) | `14.703s` alive (`SIGTERM`) | `227` | `440,894,197` | Blocked in `CFUserNotificationReceiveResponse` (`MessagesHistoryImporter`) |
| `stage1b_10_0_gui` | `10.0` (pre-schema hook) | `14.215s` alive (`SIGTERM`) | `232` | `440,210,584` | Blocked in `CFUserNotificationReceiveResponse` (`MessagesHistoryImporter`) |
| **`stage2b_9_2_aqua`** | **`9.2` `NSApplicationMain`** | **`>131.8s` alive (`0` crash)** | **`227`** | **`445,633,528`** | **`[HOOK] IMDSMSRecordStoreGetSchemaVersion()->9000` & `[HOOK] NSApplicationMain()` fired! Waiting in `LaunchServices`/`csd` (`1102`)** |
| **`stage2b_10_0_direct`** | **`10.0` `NSApplicationMain`** | **`14.573s` alive (`SIGTERM`)** | **`232`** | **`446,431,992`** | **`[HOOK] IMDSMSRecordStoreGetSchemaVersion()->9000` & `[HOOK] NSApplicationMain()` fired! Waiting in `liblaunch`/`CarbonCore` `mach_msg_trap`** |
| `stage2c_9_2_realfw` | `9.2` + real `10.11.6` `AuthKit`+`SocialAppsCore` | `rc=133` (`SIGTRAP`) | — | `88,271,047` | `Symbol not found: _NSKeyedArchiveRootObjectKey` (`Foundation.framework`) |

---

## 6. Scaffolding Matrix — What It Takes to Finish a Backport

| Layer | `Messages 9.2` (`10.11.6`) Effort | `Messages 10.0` (`10.12.6`) Effort | Engineering Details |
| --- | --- | --- | --- |
| **1. `x86_64` ISA (`SSE4.1`)** | **Done (`0` insns!)** | Medium | `10.12.6` needs `221` `SSE4.1` opcodes (`roundsd`/`pinsrd`/`insertps`/etc.) — either via our `SIGILL` emulator (`ofc_messages_compat_shim.c`) or native `reroute64` JIT lowering. |
| **2. `dyld` / Missing Frameworks** | **Proven (`rc=0`!)** | **Proven (`rc=0`!)** | `16` clean-room stub frameworks + `10.8.5` `CoreImage` + `AVCore` + flat-lookup `bind` patching (`107`/`123` symbols) already pass `-quitAtMain`. Next cleanup: exclude `IMCore`/`IMFoundation` classes (`IMAccount`, `IMChat`, etc.) from `SocialAppsCore` stub so ObjC uses real `10.8.5` `IMCore` instead of duplicate empty stubs. |
| **3. `_main` Pre-UI Gate** | **Done (`-> 9000`)** | **Done (`-> 9000`)** | `__DATA,__interpose` on `IMDSMSRecordStoreGetSchemaVersion()` bypasses the `MessagesHistoryImporter` deadlock. |
| **4. `LaunchServices` / `csd` / `WindowServer` Registration** | Next live target | Next live target | Thread 0 enters `NSApplicationMain` -> `HIToolbox` -> `LaunchServices` -> `CarbonCore` -> `liblaunch.dylib` waiting on `com.apple.reroute.csd.0.<pid>` (`1102`). Needs a clean Aqua launch harness with working `reroute64` `csd` bootstrap port. |
| **5. `AppKit` `10.10+` & `CoreUI` UI Layer** | Medium (`451` `.nib`, `0` `.car`) | Hard (`Assets.car` `BOMS` v2+) | `9.2` still uses `.nib` files and **no** `Assets.car`; requires implementing real `NSVisualEffectView`, `NSSplitViewController`, `NSTabViewController`, `NSLayoutAnchor` layout behavior. `10.0` additionally requires a `CoreUI` `BOMS` v2+ asset-catalog shim. |
| **6. Local Messaging Backend (`Bonjour` / `XMPP`)** | Medium-High | High | Implement a real `SocialAppsCore` <-> `10.8.5` `IMCore 800` bridge (forwarding `SOAccountInfoHelper`, `SOChatDisplayController`, `SOMessageHelper` to stock `IMAccountController` / `IMChatRegistry`) and wire `10.8.5`'s `imagent` daemon. |
| **7. Apple `iMessage` (`IDS` / `AuthKit`)** | **Blocked upstream** | **Blocked upstream** | Even with real `10.11.6+` `AuthKit` / `identityservicesd`, Apple's `IDS` servers enforce FairPlay `validation-data` (`IOPower:/` Intel `AppleSMC` keys `-44006` on PowerPC `AppleSMU`, see [Dossier 195](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)) and `Anisette`. This cannot be solved by app backporting without bypassing hardware attestation, which is strictly out of scope. |

---

## 7. Target Steady-State Verification (Post-Lab Cleanup)
- `/Applications/Messages.app/Contents/MacOS/Messages` SHA-1: **`917a59f6e58bde98a03198ff648859a03f8012ee`** (identical to pre-lab baseline)
- `/tmp/ofc_messages_*`: removed
- Active services: `sshd` (`:22`), `ofc_yt_bridge.py` (`:4255`), `ofc_thermal_guard.py` all running cleanly; zero modifications to `root64` or certificate stores.
