# OFC Suite — Features & Highlights (`10.8.5 OFC v2 RC1`)

**Open Firmware Crawler (`OFC`)** is a full-stack hardware modernization, custom firmware, live telemetry, and development SDK platform for **New World PowerPC Macs** — taking legacy **Power Mac G5** and **iMac G5** systems from bare-metal Open Firmware all the way to a modern, debuggable **Mac OS X `10.8.5 OFC (v2 RC1)`** (`Build 12F45-OFC2-RC1`) desktop and developer workstation.

> **Project & Community Links:** Source, SDK & Dossiers: <https://github.com/Jeff-Dauber/Open-Firmware-Crawler> · Interactive Landing Page: <https://jeff-dauber.github.io/Open-Firmware-Crawler/> · Community DMG (Internet Archive): <https://archive.org/details/ofc-ml-ppc-10.8.5-ofc-2-rc-1> · Optional Hardware-Lab Support (100% free software, zero paywalls): <https://www.patreon.com/c/OpenFirmwareCrawler>

---

## Core Highlights

### 1. `Mac OS X 10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`)
- **Kernel Stability Cure:** Patches `mach_kernel` `sAutounloadEnabled=0` (`0x546BFC`) and `sUnloadEnabled=0` (`0x546CA8`), eliminating the `PC=0x003CF63C` `ioreg`/`IOKitDiagnostics` crash (original preserved at `/mach_kernel.ofc_orig`).
- **Adaptive IOKit Thermal Guard (`v2.2.0`) & Safe Shutdown Cooldown:** Direct `IOPMSetAggressiveness` + zero-fork `IOHWSensor` polling (`80°C` -> `1.25 GHz`, `86°C` panic, `64°C` after `20s` -> `2.50 GHz` DPS), fail-safe `1.25 GHz` on sensor fault, `SIGTERM` cooldown hold (`<= 62°C` ×2) before `AppleSMU::restart()`, and optional CPU-complex-only aftermarket cooling config (`/etc/ofc_aftermarket_cooling.conf` — NB/SB monitoring always preserved).
- **6 GB RAM Governor & Card B Affinity Balancer:** `ofc_memgovernor.py` tunes caches and swap pressure for upgraded 4.5–6 GB G5 systems; `com.ofc.cardaffinity` (`ofc_card_affinity_balancer.py`) persists across reboots to offload heavy browser/media work onto the cooler CPU Card B.
- **OS X Platform & Apple Native Services Modernization:**
  - `Mail.app 6.6` (`x86_64` via `reroute64`), `TISwitcher`, `33/33` working System Preferences panes (`ofc_ppc_sysfix.dylib`).
  - **Sharing & Remote Management:** `ofc_osx_sharing_fix.py` + `ofc_writeconfigd` + `ab_lockfile_shim.dylib`.
  - **iCloud, App Store & InternetAccounts:** `ofc_icloud_pref_fix.py v2.0.1` (`ofc_aos_nac_shim.dylib` Stage-2 `AOSKit` missing-symbol `dyld` crash guard returning `-42001`), `ofc_appstore_fix.py v2.0.1` (`ofc_commerce_mdfix.dylib` Spotlight deadlock cure), native PPC32 `-fobjc-gc` `Mail`/`AddressBook`/`Notes` `.iaplugin` bundles for official App-Specific Password IMAPS/SMTP/CardDAV/CalDAV sync.
  - **Strictly Additive Modern Root CAs:** `118` modern non-expired Root CAs (`ISRG Root X1/X2`, `DigiCert`, `USERTrust`, `GTS`, etc.) added to `/etc/ssl/cert.pem` and `System.keychain` (`removed_count == 0`).
- **First-Boot Storm Elimination:** Quarantines 4 noisy background daemons (`mds`, `usernoted`, `notificationcenterui`, `talagent`) + `/.metadata_never_index`; disables respawn-looping `com.ofc.applepushserviced` (`apsd`).

### 2. `OFC-Net v2.29.0` — PPC970 `-O3` AltiVec `e10s` Modern Browser
- **Full-Tree G5 `-O3` Cross-Build (WSL2 GCC `12.4.0`):** `-mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -falign-functions=32 -static-libgcc -static-libstdc++`.
  - **Opcode Parity+:** `XUL` `lvx=43,594`, `mfocrf=2,397`, `fsqrt=373`, `saveGPR/restGPRx=0`, `0` `/root/` refs, `0` startup `malloc_error_break` errors.
- **Uncompressed Store-Mode `omni.ja` & `e10s` Multi-Process Isolation:** Root `omni.ja` (`2,818` entries) + `browser/omni.ja` (`1,139` entries), `multiProcess: true` (`dom.ipc.processCount=2`), `RLIMIT_NOFILE = 4096` parent & child, eager RAM-backed XDR bytecode cache (`/private/var/run/ofc_ram/ofc_net_cache`), offloading content onto cooler CPU Card B via `ofc_card_affinity_balancer`.
- **Native In-Browser YouTube (Zero `:4255` Bridge, Zero Popout):** `SourceBuffer.prototype.changeType`, `H264Converter` `gotInput` fix, zero-STLF AltiVec `I422ToRGBARow_AltiVec`, `AV_CODEC_FLAG2_FAST`, narrowed `/pagead/` C++ filter, YouTube `viewport-first-shield` bypass, and PowerFox iPad Safari UA -> `MWEB` progressive `itag=18` H.264+AAC MP4 (`youtube-video-first.user.js v3.1.0`). Retired `ofc_yt_bridge` (`:4255`) and popout button completely.
- **Measured Performance:** `std_bench` geomean **`70.84 ms`** (`wall=30.2s`, `0` errors) — **`25.4%` faster than Stock PowerFox `26.4.1` (`95.01 ms`)** and **`1.71×` faster than `v2.28.3` (`121.02 ms`)**; **`aqz-KE-bpKQ` `136.73s` (`4,102` decoded / `0` dropped frames, `63.05°C`, full `634.6s` buffered in `25s`)** and **`UBVlL0FNbSE` `180s` (`4,975` decoded / `0` dropped frames, `63.2°C`)**. See [`docs/205_`](docs/205_OFC_10_8_5_Base_vs_RC1_File_By_File_Changelist.md), [`docs/206_`](docs/206_OFC_Net_v2_28_3_Interactive_Hang_Cure_Instant_YT_and_Popout_Dossier.md), and [`docs/207_`](docs/207_OFC_Net_v2_29_0_Native_InBrowser_MSE_LCS_Pump_Topology_and_Release_Screenshots.md).

### 3. `OFC-Companion v2.1.2` (+ Desktop Widget) & `Install OFC-BIOS.app v2.2.0`
- **OFC-Companion (`v2.1.2`, PPC32 Cocoa):** Menu-bar live CPU temperatures + `OFC-Link`/Mission Control status, **cyber-telemetry Desktop Widget HUD** (draggable, collapsible, pinnable, persisted in `NSUserDefaults`, `NET :4256 UP/STBY` pill), and 2-way `:4250 <-> :4249` JSON link with Mission Control.
- **Install OFC-BIOS.app (`v2.2.0`, PPC32 Cocoa):** One-click persistent `OFC-BIOS` installer behind a **strict `hw.model` hardware check** (ONLY Power Mac G5 desktops & iMac G5s), a **mandatory zero-warranty hardware-damage disclaimer popup** (`Cancel` default), standard macOS admin authorization (`Security.framework`), `"Restore Stock Apple Boot"` recovery, and automatic preservation of `PowerMac11,2`'s `42-byte` `1.25 GHz` SCOM cure in `nvramrc`.

### 4. `OFC-BIOS v2.2.0`, `OFC-Link v2.2.0` & `OFC Mission Control v2.4.0`
- **OFC-BIOS (`v2.2.0`):** 8-tab (`[F1]`–`[F8]`) graphical Open Firmware environment with Device Tree map, lazy `[F8]` README viewer, flexible `hd:2..9` partition discovery, RAM/SPD diagnostics, locked CPU/OC gate, `16 MB` `"OFCV"` crash vault, USB mouse support, and embedded `:4242`/`:23` dual-transport mux.
- **OFC-Link (`v2.2.0`):** Zero-touch Gigabit `ARP` + `UDP :4242` (`OFC1`) firmware daemon keeping local LCD/keyboard live (`254–561 KB/s` reads, live VRAM screenshots).
- **OFC Mission Control (`v2.4.0`):** Host control plane (`Launch_OFC_Mission_Control.bat`) with per-core silicon telemetry, SMU fan/pump monitoring, live `Target Services Matrix`, `OFC-Net` status controls (legacy `:4255` YT bridge retired in `v2.29.0`), `1.25 GHz` lock & safe reboot button, NetBoot `:67/:69` server, and remote debugger launchers.

### 5. Turnkey Dual Build Systems, Dev Tools & Debugging Suite (`OFC Platform & Hardware SDK v2.4`)
- **Pre-Installed On-Target Toolchain (`.dmg` baked, on `PATH` via `/etc/paths.d/ofc_devtools`):**
  - Compilers & Build: `gcc`/`g++ 10.5.0`, `ld64-253.9`, `cmake 3.31.3` static, `ninja`, `git`, `pkg-config`, `python3.12`, `openssl-3`, `sqlite3`, `ffmpeg 6.1.2`, `curl 8.11.1`, `iperf3`, `socat`, `zstd`.
  - Debug & RE: `gdb-967` (`-gdwarf-2`), `radare2 5.9.8` suite (`rabin2`, `rasm2`, `radiff2`, `rafind2`), `ofc_fast_mach_hist.py` (200 Hz zero-ptrace Mach sampler), `ofc_optical_loopback`, `ofc_pump_b_sweep.py`.
- **Host WSL2 Cross-Build System (`build-system/wsl-cross/`):** Reproducible GCC `12.4.0` + `cctools-port` `powerpc-apple-darwin10` toolchain, `mozconfig-ofc-net-wsl-cross`, and all `build_wsl.sh` recipes.
- **Host Debugging & RE Suite (`debug-suite/host/`, `devtools/host/`):** `ofc_kdp_debugger.py` (`:41140` GDB RSP kernel debugger), `ofc_mach_debugger.py`, `ofc_deep_dependency_debugger.py`, `ofc_coredump_browser.py`, ROM/FCode/SMU/SATN/BootX analyzers, and `sdk/agent_lib` canonical Python library.
- **AI-Agent Ready:** Ships with `AGENTS.md`, `sdk/OFC_AI_AGENT_SDK_REFERENCE.md`, and `docs/OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md`.

### 6. Native Media
- **`OFC-Vidplay.app` + `VideoDecodeAcceleration.framework`:** Local `ffmpeg 6.1.2` (`LGPL-2.1-or-later`) / VDA bridge complementing `OFC-Net`.

### 7. Clean-Room ROM/SMU/SATN Decompiler Suite, Community Unlocks & BootROM `: kudos`
- **Clean-Room Decompiler Model:** Public GitHub distributes `200+` clean-room technical dossiers plus the automated live extraction & ELF/Ghidra/Forth/M16C decompiler toolchain (`devtools/host/`), hosting **zero** copyrighted Apple `BootROM`/`SMU`/`SATN` `.bin`/`.asm` binaries.
- **What Full Symbolication + `OFC SDK v2.4` Unlock:** Maps the G5 `U4` (`CPC945`) `DART`, `HT2100`, `SMU` (`"Andy"`/`"RONH"`), `SATN`, and `reroute64` SSE4 code caves (`0x101390`) for next-wave OS/HAL ports (`10.6.8`, `10.9+`, G5 `ARC`/NT, BSD/Haiku, x86 translation layers), cycle-accurate QEMU `PowerMac11,2` emulation, un-flashed PCIe GPUs/NVMe, ASD-free CPU-swap fan cure (**`setenv ignore-calibration-check true`** `@ 0xFF9A08E8`), and AI-agent hardware-in-the-loop debugging. See [`docs/209_OFC_Community_Impact_ROM_Symbolication_AI_SDK_and_BootROM_Kudos.md`](docs/209_OFC_Community_Impact_ROM_Symbolication_AI_SDK_and_BootROM_Kudos.md).
- **Hidden Apple G5 BootROM Credits (`: kudos` @ `0xFF9BC4E8`):** Preserves the 14-engineer credits block (`Hardware Init: Derrick Carty, Al Kossow, Cameron Esfahani` · `Open Firmware: Dave Carlton, Martin Gross, John Hall, Ron Hochsprung, Jim Huffman, Fiona Jensen, Dennis Ruffer` · `Diagnostics: Larry Lam, Todd Rudin, David Zheng, Bill Weigel`), connecting **Ron Hochsprung** directly to the `"RONH"` `0xFC000` SMU Forth VM and **Al Kossow** (Computer History Museum / Bitsavers).
- **Upstream Acknowledgments:** Built on the shoulders of the **`ML-PPC-alpha-r3c`** author(s) (`Darwin 12.5.0` + `reroute`/`reroute64`), **`wicknix`** (`PowerFox`), **`Moonchild Productions`** (`UXP`), and MacRumors Open Firmware/PCIe contributors (`joevt` and peers).

---

## Hardware Support Matrix

| Model | Class | Status | Notes |
| :--- | :--- | :--- | :--- |
| `PowerMac11,2` | Power Mac G5 Quad / Dual-Core (PCIe) | **Verified** | Full `10.8.5 OFC v2 RC1`, `OFC-BIOS v2.2.0`, `42B` SCOM guard, LCS pump guard (`#6`/`#7`), `4.5–6 GB` DDR2 |
| `PowerMac12,1` | iMac G5 (iSight, PCIe) | **Verified** | `OFC-Link`, `OFC-BIOS v2.2.0`, thermal profile tuning |
| `PowerMac8,1` / `8,2` | iMac G5 (ALS / Rev A–B) | Supported (verify locally) | Air-cooled fan policy (`PUMP` location check) |
| `PowerMac7,2` / `7,3` / `9,1` | AGP Power Mac G5 | **`UNTESTED/`** | Staged; community testing welcome (`PowerMac7,3` LCS guard active) |
| PCIe Third-Party GPUs | Universal GPU (`ofc_universal_gpu_pkg.py`) | **`UNTESTED/`** | Staged pending target hardware |

## Parked / Out of Scope for RC1
- S/PDIF optical boot beacon/modem (no RX detector hardware).
- `OFC-Store` (parked for RC2).
- Automated Bug Report & ROM-Upload cloud backend endpoints (stubbed for RC2; local bundles only — optional Patreon page is live separately at <https://www.patreon.com/c/OpenFirmwareCrawler>).
- Wine/X11 artifacts, proprietary game `.dat` assets, and local LLM scripts.
