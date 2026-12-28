# 180 — OFC Troubleshooting Playbook & `OFC-Link` vs. `OFC-BIOS` Architecture

This document captures (1) how **`OFC-Link`**, **`Stage-0 nvramrc`**, **`OFC-BIOS v2.1.4`**, and **`OFC-Companion v1.1.2`** differ in purpose, code artifacts, storage, and installation, (2) how permissions, NVRAM poison scrubbing, and Remote Login (`ssh.plist`) are automated across our installers (and the single OS X-side boundary that remains on untouched installs), and (3) every verified Open Firmware / `BootX` / NVRAM / SMU / multi-Mac troubleshooting lesson learned through live Power Mac G5 Quad (`PowerMac11,2`) and iMac G5 iSight (`PowerMac12,1`) bring-up.

---

## Part I — `OFC-Link` vs. `Stage-0 nvramrc` vs. `OFC-BIOS v2.1.4` vs. `OFC-Companion v1.1.2`

These four components form a layered stack from bare Open Firmware up to running Mac OS X. A common point of confusion is that **standalone `OFC-Link`** and the **`OFC-Link` mux inside `OFC-BIOS v2.1.4`** speak the same `OFC1` UDP `:4242` protocol to Mission Control, so they look identical from the host PC even though they are completely different artifacts.

```mermaid
flowchart LR
    PWR["Power-On / Chime"] --> ROM["Apple BootROM\n(5.2.6f1 / 5.2.7f1)"]
    ROM -->|"Mode A: Headless NetBoot\n(no disk needed)"| NB["ofc_netboot.chrp (3,116 B)\nRAM-only standalone OFC-Link :4242"]
    ROM -->|"Mode B: NVRAM-resident\nOFC-Link"| NVLINK["nvramrc (~1.3 KB)\nboot-command = ofc-serve"]
    ROM -->|"Mode C: Production\nOFC-BIOS"| S0["Stage-0 nvramrc (< 400 B)\nboot-command = ofc-boot"]
    S0 -->|"loads HFS+ /ofc_bios.fth\n(fallback: mac-boot)"| BIOS["OFC-BIOS v2.1.4 (7-Tab GUI)\n~42.7 KB + modules in HFS+ /"]
    BIOS -.->|"embeds ofc_net_mux.fth\nUDP :4242 live inside UI"| MC["Host Mission Control v2.4\n(:4249 ctrl / :4242 UDP)"]
    NB -.->|"OFC1 UDP :4242"| MC
    NVLINK -.->|"OFC1 UDP :4242"| MC
    BIOS -->|"closes enet, restores CLUT"| BX["Apple BootX\n(hd:3,\\\\:tbxi)"]
    BX --> OSX["Mac OS X 10.5.8 / 10.8.5-OFC1\n+ OFC-Companion v1.1.2 (:4250)"]
    OSX -.->|"HTTP/JSON heartbeat :4250 <-> :4249"| MC
```

### Side-by-Side Comparison

| Dimension | Standalone `OFC-Link` | `Stage-0 nvramrc` Trampoline | `OFC-BIOS v2.1.4` | `OFC-Companion v1.1.2` |
| :--- | :--- | :--- | :--- | :--- |
| **Primary Role** | Minimal, zero-UI binary RPC daemon (`OFC1`: `PING`, `READ_MEM`, `EVAL`, `REBOOT`) + ARP responder. Keeps Mac LCD/keyboard alive (`Esc` exits to `0 >`). Used for BootROM ripping, recovery, and headless bring-up before OS X boots. | Tiny NVRAM loader & safety gate. Applies PVR-guarded `PPC970MP` `0xAA001` PowerTune (`1.25 GHz`), stubs `disable-sata-spreading`, loads `hd:3,\ofc_boot.fth` (fallback `hd:,\ofc_boot.fth`) into RW heap via `alloc-mem`, evaluates it, and always falls through to `mac-boot` if missing/corrupt. | Full-width 7-tab graphical Virtual BootROM (`[F1] System`, `[F2] Boot`, `[F3] Thermal`, `[F4] Mem/SPD`, `[F5] CPU/OC`, `[F6] PCIe/IO`, `[F7] Net/Diag`) with DT block diagram, 3D wireframe, sensor/fan dashboard, vault browser, and **embedded** `OFC-Link` UDP `:4242` mux (`ofc_net_mux.fth`). | Native Cocoa (`ppc7450`/AltiVec) macOS background/menu companion app running *inside* booted Mac OS X (`10.5.8` & `10.8.5-OFC1`). Scans local BIOS files, reports thermal guard status, and maintains the `:4249 <-> :4250` link to Mission Control. |
| **Generator / Source** | [ofc_link.py](../mission-control/ofc_link.py) (`OFC_NVRAMRC_LINES`) and [ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py) (`HEADLESS_OFC_SERVE_LINES`) | `ofc_boot_stage1.py` (`STAGE0_NVRAMRC_LINES`) | [build_ofc_bios_v2_shell.py](../ofc-bios/build_ofc_bios_v2_shell.py) + DT map (`build_ofc_bios_dtmap.py`), 3D engine (`build_ofc_bios_3d_engine.py`), net mux (`build_ofc_bios_v2_net_mux.py`), mem/CPU/vault modules | [OFCCompanion.m](../osx-10.8.5-ofc/OFCCompanion.m) (cross-compiled via `powerpc-apple-darwin10-gcc`) |
| **Emitted Artifacts & Sizes** | `nvramrc` blob (`~1.3 KB` ASCII, CR-separated) OR `ofc_netboot.chrp` (`3,116 B` `<CHRP-BOOT>` XML served via TFTP) | `captures/ofc_boot_v1_2_build/` / `captures/ofc_boot_build/stage0_nvramrc.txt` (`< 400 B`, <= 74 chars/line) | `captures/ofc_bios_v2_build/ofc_bios_v2.fth` (`~42.7 KB`, installed as `/ofc_boot.fth`, `/ofc_bios.fth`, `/ofc_bios_v2.fth`) + companion `.fth` modules (`ofc_bios_3d.fth`, `ofc_bios_dtmap.fth`, `ofc_net_mux.fth`, `ofc_bios_mem_f2.fth`, `ofc_bios_cpu_f3.fth`, `ofc_vault.fth`, `ofc_u4_spd.fth`, `ofc_spd_retag.fth`, `ofc_ssh_load.fth`) + `osx_init_ofc_vault.py` | `OFC-Companion.app.tar.gz` (`36,952 B` `MH_MAGIC` PPC binary; links only `Cocoa`, `Foundation`, `AppKit`, `libSystem.B.dylib`) |
| **Where It Lives on the Mac** | **RAM-only** (NetBoot `ofc_netboot.chrp`) **or** **CHRP NVRAM** (`nvramrc` in Sharp Q47 NOR flash, zero disk writes) | **CHRP NVRAM** (`nvramrc` in Sharp Q47 NOR flash, `boot-command=ofc-boot`, `use-nvramrc?=true`) | **Root of HFS+ volume `/`** (e.g., `/ofc_boot.fth`, `/ofc_bios.fth`, `/ofc_bios_v2.fth` + modules, `/ofc_dumps.vault`). Loaded into OF RAM at boot by `Stage-0`! | Inside OS X (`/Applications/OFC-Companion.app` + user LaunchAgent) |
| **Transport / Ports** | Direct BCM5714/K2-GMAC DMA, **ARP + UDP `:4242`** (`OFC1`). No OS TCP/IP stack needed. | None (executes locally in Open Firmware) | Same **ARP + UDP `:4242`** mux embedded via `ofc_net_mux.fth`, cleanly closed (`enet` teardown) before `BootX` handoff. | macOS TCP/IP **HTTP/JSON `:4250 <-> :4249`** (honors `?mc_host=`) |
| **How It Is Installed** | 1) NetBoot: auto-served on boot by [ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py) (`:67/:69`).<br>2) Telnet: `ofc_link.py install-via-telnet`.<br>3) OS X: `install_ofc_link_via_osx_ssh.py` (SSH or `--local-osx`). | Committed automatically by `ofc_boot_stage1.py --stage-via-ssh` or [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py) `--run-live --flip-boot` via `/usr/sbin/nvram` `argv` (preserving `0x0D` CR separators). | Staged over SSH via [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py) (`--dry-stage-only` default, `--flip-boot` opt-in). | Installed inside booted OS X (`10.5.8` or `10.8.5-OFC1`) via SSH / release installer. |

**Key takeaway:** You can run `OFC-Link` with *zero* disk files (pure NetBoot RAM or `nvramrc`), whereas `OFC-BIOS v2.1.4` is **too large (`~42.7 KB`) for the `2,053 B` free CHRP `common` NVRAM partition**, so it lives on the HFS+ root `/` and relies on the tiny `< 400 B` `Stage-0` trampoline in `nvramrc` to load it. Inside the BIOS UI, `ofc_net_mux.fth` provides the same `:4242` `OFC1` interface seamlessly.

---

## Part II — Automating Permissions, NVRAM Scrubbing & Remote Login

### Why a One-Time OS X Trigger Is Still Required on Untouched Disks
Open Firmware's built-in `/packages/hfs-plus-files` filesystem driver is **strictly read-only** — it cannot replay HFS+ journals, modify catalog B-tree POSIX ownership (`uid`/`gid`), edit `ssh.plist`, or create LaunchDaemons. Therefore:

- **Before our installers ever run inside OS X** (e.g., bringing up a stock, untouched `10.5.8` volume for the first time): you must either toggle **System Preferences → Sharing → Remote Login** ON once, **or** run our standalone script locally on the Mac:
  ```sh
  sudo /usr/bin/python install_ofc_link_via_osx_ssh.py --local-osx
  ```
- **What our installers now automate automatically (zero manual steps thereafter):**
  - `install_ofc_link_via_osx_ssh.py` (both SSH and `--local-osx` modes): repairs `chown 0:80 / /Library`, `chmod 0755 / /Library`, `chown 0:0 /mach_kernel /System/Library/CoreServices/BootX` (if present), deletes poisoned NVRAM keys (`load-size`, `aapl,debug-mb`), sets `Disabled=False` in `/System/Library/LaunchDaemons/ssh.plist` via Python 2.5 `plistlib`, runs `/bin/launchctl load -w /System/Library/LaunchDaemons/ssh.plist`, and commits + verifies `OFC-Link` `nvramrc`.
  - [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py): automatically runs `chown root:admin / /Library && chmod 0755 / /Library`, scrubs `load-size` and `aapl,debug-mb`, ensures `ssh.plist` is loaded, and when `--flip-boot` is passed, writes **both** the PVR-guarded `Stage-0` `nvramrc` (`: ofc-boot`) and `boot-command=ofc-boot use-nvramrc?=true` via `/usr/sbin/nvram` `argv` (verified byte-for-byte in `nvram -p`).
  - `ofc_boot_stage1.py` (`--stage-via-ssh`): scrubs `load-size` and `aapl,debug-mb` and fixes `chown 0:80 / /Library` + `chmod 755 / /Library`.
  - [ofc_link.py](../mission-control/ofc_link.py) (`install-via-telnet`): deletes `load-size` and `aapl,debug-mb` via `$delenv` before `sync-nvram`.
  - [ofc_ml_10_8_5_ofc1_provisioner.py](../installer/ofc_ml_10_8_5_ofc1_provisioner.py) & `build_ofc_ml_10_8_5_community_dmg.py`: enforce `0:80` / `0755` on target root `/` and `/Library`, keep `ssh.plist` enabled, scrub `load-size` & `aapl,debug-mb` on first boot, and preserve the upgraded multi-Mac `ofc_thermal_guard.py`.

---

## Part III — Master Troubleshooting Playbook (11 Verified Lessons Learned)

### 1. Stray `/options/load-size` Key Shadows Open Firmware's Built-In `value load-size`
- **Symptom:** Every `<CHRP-BOOT>` Mac OS X `BootX` (`hd:3` `10.5.8` AND `hd:5` `10.5.4`) prints `"boot failed, try next device:"` and falls straight through to `enet` NetBoot in ~20–26s, even though `load hd:3,\\:tbxi` reports valid `load-size=2a8c4 adler32=86b8074c` and `ofc_netboot.chrp` works perfectly.
- **Root Cause:** `/options` NVRAM contained a stray empty custom property named `load-size` (`len=0`). At cold boot, FirmWorks dynamically generates a `bytes-var` word for every unknown `/options` key — `: load-size "load-size" bytes-var ;` (`0xFF9A6150` in `5.2.6f1`). Pre-compiled ROM words (`boot|load`, `(init-program)`) stay bound to the original `value load-size`, **but** `/packages/bootinfo-loader` text-evaluates `BootX`'s `<BOOT-SCRIPT>` (`load-size over load-base - - load-base swap move init-program go`), which resolves `load-size` to `( -> ff9a5378 0 )`, computes a negative move length, and throws `ABORT"` (`-2`) back to `try-$boot`.
- **Fix:**
  - From Open Firmware: `device-end " load-size" $delenv` followed by `sync-nvram` and `reset-all` (note: the shadowed RAM dictionary word persists until `reset-all` rebuilds the dictionary from ROM!).
  - From Mac OS X: `sudo /usr/sbin/nvram -d load-size`.
  - **Prevention:** Built into `ofc_link.py`, `install_ofc_link_via_osx_ssh.py`, `ofc_boot_stage1.py`, `stage_and_verify_ofc_bios_v2.py`, and `ofc_ml_10_8_5_ofc1_provisioner.py`.

### 2. `aapl,debug-mb` Skips `AAPL,boot-display`, Causing `BootX` `InitDisplays()` to Exit
- **Symptom:** Setting `aapl,debug-mb = "show"` to see `BootX` errors causes `BootX` to immediately exit back to Open Firmware (`$boot failed` -> `enet`).
- **Root Cause:** In `5.2.6f1` `(mac-boot)` (`decompiled_rom/06_client_services_multiboot_tdm_sata_usb.fth` L4475), `aapl,debug-mb` bypasses normal `AAPL,boot-display` setup. `BootX` `main()` (`0x06603420`) calls `InitDisplays()`, fails, and calls `Exit()` (`0x06603464`) returning control to Open Firmware.
- **Fix:** Delete `aapl,debug-mb` (`device-end " aapl,debug-mb" $delenv` + `sync-nvram`, or `sudo nvram -d aapl,debug-mb`).

### 3. `boot-device` Missing `,\\` Causes Broken OS 9 Folder Icon (`Pict-FailedBoot`)
- **Symptom:** Gray screen with the OS 9 torn/broken folder icon and permanent hang (no fallback to NetBoot).
- **Root Cause:** `/options/boot-device` pointed directly to an explicit path like `hd:3,\System\Library\CoreServices\BootX` (single `\`, no blessed shorthand). `BootX` `GetBootPaths()` (`0x06602498..0x0660252c`) expects `,\\` (`hd:3,\\:tbxi`) to infer the root directory; otherwise it calls `FailToBoot(2)`, draws `Pict-FailedBoot`, and executes an infinite branch-to-self (`0x06601afc: b .`).
- **Fix:** Set `boot-device` to `hd:3,\\:tbxi` (or `hd:,\\:tbxi`), never a direct single-backslash `BootX` file path. Reserve single `\` strictly for explicit HFS+ file reads (like `hd:3,\ofc_boot.fth`).

### 4. Leopard `BootX` `uid == 0` Check & `boot-args` Parse Order
- **Symptom:** `BootX` logs `non-root file owner detected: %d` and sets `kPermNotRoot` (`0x0200`) when `/` (`CNID 2`) or `/Library` (`CNID 28`) is owned by `uid=501` (common if an OS X volume was touched with "Ignore ownership on this volume"). Also, setting `/options/boot-args = "-v -f"` does **not** always prevent `BootX` from loading a stale `kernelcache`.
- **Root Cause:** `BootX` checks BSD UID at `0x0660d570` / `0x0660ef04`. Additionally, `BootX` loads `kernelcache.<CRC>` and `Extensions.mkext` (`0x066035d8..0x06603660`) **before** parsing `/options/boot-args` (`0x066039d0`).
- **Fix:** Enforce `chown 0:80 / /Library && chmod 0755 / /Library` (automated in our installers). Always verify a `complzss` `kernelcache` decompresses to PPC `0xFEEDFACE` (`cputype=0x12`) before booting, and set `Kernel Flags` in `com.apple.Boot.plist` when `BootX` itself must honor `-f`.

### 5. FirmWorks / `OFC-Link` `OP_EVAL` Quirks & Traps
- **Undefined word (`-13`) or `constant` inside `if`:** Drops `HERE` to `~0xff802cec` and causes `0x300` DSI on subsequent `OP_EVAL` commands until `OP_REBOOT` (`reset-all`). Never send unverified words (`$getenv`, `ihandle>devname`) or `constant` inside `if ... then`.
- **`find-package` stack effect:** Returns `( phandle true | false )` — **not** `( phandle )`. Passing the extra `true` (`-1`) into `get-package-property` triggers a `0x300` DSI. Always guard with `if ... then`.
- **Boolean vs. string `get-config`:** Boolean keys (`use-nvramrc?`, `skip-netboot?`, `auto-boot?`) return `( flag true )`; passing the boolean flag (`0`/`-1`) to `type` triggers a `0x300` DSI. Use `.` for booleans and `type` only for strings (`boot-device`, `boot-command`, `boot-args`).
- **`$setenv` order & empty string:** FirmWorks `$setenv` takes `( val-addr val-len name-addr name-len -- )` (value first, name second — reversed from `setenv`!). Empty string is `0 0`, never `""`.
- **`seek` order:** Open Firmware `seek` takes `( pos.lo pos.hi -- status )`. Putting `offset` in `pos.hi` seeks to `offset * 4 GiB` and reads 0 bytes.
- **Avoid `load` before `$boot` & pause MC:** Use `alloc-mem` / `open-dev` / `" read" $call-method` / `close-dev` / `free-mem` for read-only inspection without corrupting `load-base`. Touch `live_session/hud_pause.lock` during scripted `OFCLinkClient` sessions so Mission Control pauses competing UDP polls (always unlink in `finally:`).

### 6. Apple OF `/packages/telnet` (`:23`) Single-Session Teardown
- **Symptom:** Connecting to TCP `:23` kills an active Telnet session or leaves `/packages/telnet` dead until reboot.
- **Root Cause:** Apple's `/packages/telnet` accepts strictly one client session and closes immediately on disconnect.
- **Fix:** Never run automated port probes (`connect()` + `close()`) against TCP `:23`. Attach strictly on-demand via Mission Control (`POST http://127.0.0.1:4249/telnet` with `{"action":"attach"}`).

### 7. `Q63Proto` `ram-size` Cap vs. Retail `ram-size` & Quad Air Deflector Clamp
- **Symptom:** `32 MB` RAM shown after `Cmd+Opt+P+R` on `Q63Proto` (`0x22C2`) `PowerMac11,2` boards, or `300 RPM` intake fans. On retail `PowerMac12,1`, `ram-size=0x6000000` (`96 MB` raw string) looks alarming but is actually Apple's normal `1.5 GB >> 4` tracker.
- **Root Cause:** `Q63Proto` `config-vars` injects `ram-size=0x2000000` on `set-defaults`; removing the Quad clear plastic Air Deflector clears `gpi@0` and clamps intakes to `300 RPM`.
- **Fix:** Always verify `/memory` `reg` and `available` before assuming bad DIMMs. Run `sudo nvram -d ram-size` after PRAM resets on `Q63Proto` boards, and reinstall the Air Deflector to restore `1,455 RPM` intakes.

### 8. `/smu@0` `close-dev` Crash & Multi-Mac Thermal Guards
- **Symptom:** `0x300` DSI on subsequent SMU calls after closing `/smu@0`, wrong fan targets on iMac G5s, or missing iMac G5 temps in `ofc_thermal_guard.py`.
- **Root Cause:** Closing `/smu@0` zeroes the global doorbell handle (`^0xff997140`). Quad 7-channel fan writes (`#0..#5, #8`) and pump-skip IDs `(6, 7)` do not apply to single-CPU air-cooled iMac G5s (`PowerMac12,1` `M33`: `0=ODD, 1=CPU, 2=HDD`). I2C sensors report `"type" = "temperature"` rather than SMU's `"temp"`.
- **Fix:** Never call `close-dev` on `/smu@0` (reuse `_smi`). Guard Quad fan writes behind `_b2_isq` (`PowerMac11,2`), scope `PUMP_CONTROL_IDS = (6, 7)` to `("PowerMac11,2", "PowerMac7,3")`, and accept `("temp", "temperature")` in `ofc_thermal_guard.py`.

### 9. Multi-Mac `Stage-0 nvramrc` Guard for `PPC970MP` `0xAA001` PowerTune
- **Symptom:** Running bare `hex 0 0 aa001 scom! 80035469 0 aa001 scom!` in `nvramrc` fails on non-`970MP` Macs (e.g., G4 `74xx` lacking `scom!` or `PPC970FX` iMac G5s where `0xAA001` is inapplicable).
- **Fix:** Wrap the SCOM write in a PVR guard using string `evaluate` inside `STAGE0_NVRAMRC_LINES`:
  ```forth
  hex : _s0 pvr@ 10 rshift 44 = if
  " 0 0 aa001 scom! 80035469 0 aa001 scom!" evaluate then ; _s0
  ```
  On `PPC970MP` (`PVR >> 16 == 0x0044`) it applies the `1.25 GHz` cure; on `PPC970FX` (`0x003C`) and G4 (`74xx`) it is a safe no-op and never parses `scom!` unless executing on `970MP`.

### 10. Reboots Bypassing `OFC-BIOS`, Non-Reentrant `$boot`, & Red LED Hang
- **Symptom:** Reboot goes straight into OS X skipping `OFC-BIOS`, second `$boot` after an aborted attempt throws `Invalid memory access at %SRR0`, or hard resets leave a black screen with a red chassis LED.
- **Root Cause:** OS X Startup Disk / `bless --setBoot` overwrites `boot-command` or `use-nvramrc?`; alternatively, `--flip-boot` previously updated `boot-command=ofc-boot` without ensuring `Stage-0` `nvramrc` defined `: ofc-boot`. FirmWorks `$boot` is not re-entrant after a failed `BootX` run in the same boot cycle.
- **Fix:** `stage_and_verify_ofc_bios_v2.py --flip-boot` now writes **both** `Stage-0` `nvramrc` and `boot-command=ofc-boot use-nvramrc?=true` via `/usr/sbin/nvram` `argv`. Always issue `reset-all` after an aborted `$boot`. For red-LED checkstop hangs on Quad, power-cycle cleanly to clear the latched SMU state.

### 11. `10.8.5-OFC1` Cross-OS Kextcache & Broadcom Wi-Fi Preservation
- **Symptom:** Unbootable `10.8.5-OFC1` volume or dead AirPort Wi-Fi on iMac G5 / Quad.
- **Root Cause:** Running Leopard (`10.5.8`, Darwin 9) `kextcache` against a `10.8.5` (Darwin 12) volume corrupts `Startup/Extensions.mkext`. Quarantining `AppleAirPortBrcm4311.kext` breaks Broadcom `BCM4318`/`BCM4311` (`14e4:4318`) wireless cards.
- **Fix:** Gate `kextcache -update-volume` strictly on `darwin_maj == "12"` (otherwise preserve and `touch` the native fat `Extensions.mkext`), and preserve `IO80211Family.kext` + `AppleAirPortBrcm4311.kext`.
