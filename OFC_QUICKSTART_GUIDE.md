# OFC Suite — Quick Start Guide (`10.8.5 OFC v2 RC1`)

**OFC (`Open Firmware Crawler`)** modernizes **New World PowerPC Macs** (Power Mac G5 Quad `PowerMac11,2`, iMac G5 `PowerMac12,1`, and compatible G4/G5 systems) from bare-metal Open Firmware all the way through **Mac OS X `10.8.5 OFC v2 RC1`** (`Build 12F45-OFC2-RC1`).

> **Official Repository & Community Links:** GitHub Repo & SDK: <https://github.com/Jeff-Dauber/Open-Firmware-Crawler> · Interactive Landing Page: <https://jeff-dauber.github.io/Open-Firmware-Crawler/> · Community DMG (Internet Archive): <https://archive.org/details/ofc-ml-ppc-10.8.5-ofc-2-rc-1> · Optional Hardware-Lab Support (zero paywalls, zero gated builds): <https://www.patreon.com/c/OpenFirmwareCrawler>

> **Where are all the dossiers?** Zero dossiers were lost — see the complete unified index in [docs/000_MASTER_DOSSIER_INDEX.md](./docs/000_MASTER_DOSSIER_INDEX.md):
> - Dossiers **`001`–`154`** (`175` `.md` + `3` `.fth` decompilations): [decompiled_rom/quad_5_2_7f1/](docs/quad_5_2_7f1)
> - Dossiers **`155`–`200+`** (`47+` `.md`): [docs/](./docs/)

---

## 1. Major Elements of the OFC Suite (Boot-to-Desktop Stack)

| Layer | Component | Version | Where It Lives | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Firmware Trampoline** | `Stage-0 nvramrc` | `v2.2` | CHRP NVRAM (`nvramrc`, `< 400 B`) | PVR-guarded `PPC970MP` `0xAA001` PowerTune (`1.25 GHz` safe boot), loads `/ofc_boot.fth` from HFS+ `/`, falls back cleanly to `mac-boot`. |
| **Bare-Metal Link** | `OFC-Link` (`OFC1`) | `v2.1+` | NVRAM or NetBoot `ofc_netboot.chrp` (`RAM`) or embedded `ofc_net_mux.fth` | Gigabit ARP + `UDP :4242` binary RPC daemon (`PING`, `READ_MEM`, `EVAL`, `REBOOT`) + VRAM screenshots. Keeps local LCD/keyboard alive. |
| **Virtual BootROM** | `OFC-BIOS` | `v2.2.0` | HFS+ `/` (`/ofc_boot.fth`, `/ofc_bios_v2.fth`, `*.fth`) | 8-tab (`[F1]`–`[F8]`) graphical firmware UI with 3D chassis view, DT map, live SMU/SAT sensors, RAM/SPD, CPU/OC gate, `16 MB` `OFCV` crash vault, mouse & embedded `:4242`/`:23` mux. |
| **Operating System** | `OS X 10.8.5 OFC v2 RC1` | `12F45-OFC2-RC1` | Target SSD (`disk0s5` / `/`) | Hybrid Mountain Lion `10.8.5`: native `PPC32` + `reroute64` `x86_64` translator (`Safari`, `Mail 6.6`, `Calendar`, `Notes`, `Messages`, `App Store`), `ofc_ppc_sysfix.dylib` (`33/33` PrefPanes), `ofc_aos_nac_shim`, `ofc_commerce_mdfix`, additive modern Root CAs. |
| **OS X Agent** | `OFC-Companion` | `v2.1.2` | `/Applications/OFC-Companion.app` | Native Cocoa menu bar status (`temps`, `OFC-Link`/MC state) + desktop widget (`NET :4256 UP/STBY`); runs HTTP/JSON 2-way link on **`:4250 <-> :4249`**. |
| **Host Control Plane** | `OFC Mission Control` | `v2.4` | Host PC (`Launch_OFC_Mission_Control.bat`) | Self-healing supervisor: silicon telemetry, SMU fan/pump bars, OF stdout/VRAM mirror, Mach/KDP debuggers, `OFC-Net` ops, NetBoot `:67/:69`. |
| **Modern Web & Media** | `OFC-Net` + `OFC-Vidplay` | `v2.29.0` | `/Applications/` + `/usr/local/ofc/` | AltiVec/TLS 1.3 browser (`PowerFox` base, native in-browser YouTube — legacy `:4255` `ofc_yt_bridge` retired), and `ffmpeg 6.1.2` (`LGPL-2.1-or-later`) video playback. |
| **Remote Dev / RE** | `ofc_ports` + `MacPorts` | `RC1` | `/opt/ofc_ports` & `/opt/local` | Native PPC `gcc`/`g++`, `cmake`, `ninja`, `gdb-967`, `radare2 5.9.8`, `ffmpeg 6.1.2`, `openssl 3.6`, `python3.12`. |

---

## 2. Target Services Matrix — What Every Pill Means

The **Target Services Matrix** in Mission Control changes automatically depending on whether the Mac is sitting in **Open Firmware (`OFC-BIOS`)** or booted into **OS X Desktop**:

| Pill | In Open Firmware / `OFC-BIOS` | In OS X Desktop (Normal!) | Why |
| :--- | :---: | :---: | :--- |
| `SSH :22` | `DOWN` | **`UP` (Green)** | OpenSSH server running inside OS X for remote commands & telemetry. |
| `OFC-Link :4242` | **`UP` (Green)** | **`STANDBY (in OS X)` (Cyan)** | **Normal!** `OFC-BIOS` must close Open Firmware's `enet` handle before `BootX` hands the `BCM5714` NIC DMA rings to OS X's `AppleBCM5701Ethernet.kext`. It stays armed in NVRAM/`OFC-BIOS` for the next reboot. |
| `Telnet :23` | `STANDBY (on-demand)` | `STANDBY (on-demand)` | Apple OF `/packages/telnet` allows strictly **one** session, so MC never auto-probes `:23`. Click `Attach Telnet :23` only when needed. |
| `Companion :4250` | `DOWN` | **`UP (v2.1.2 · v2.2.0 · 2-way)` (Green)** | Replaces `:4242` while in OS X with live 2-way telemetry, thermal guard, and BIOS status. |
| `Host NetBoot :67/:69` | `UP` / `STANDBY` | `STANDBY (listening · req=0)` | Host PC's BOOTP/TFTP server stays ready to netboot `ofc_netboot.chrp` if the Mac asks for NetBoot. |
| `TLS 1.3 Proxy :8443` | `DOWN` | `DOWN` (Red) | Optional legacy `:8443` MITM proxy (`ofc_tls_proxy_daemon.py`), intentionally off because `OFC-Net` uses native NSS TLS 1.3 and OS X has native OpenSSL 3.6 + additive Root CAs. |

---

## 3. Tools Directory — How to Access & Use Everything

### A. On the Host PC (``)
- **Launch Mission Control (GUI + NetBoot supervisor):**
  Double-click [Launch_OFC_Mission_Control.bat](./Launch_OFC_Mission_Control.bat) (or run `python live_session\ofc_supervisor.py`).
- **Use `OFC-Link` CLI (when Mac is in Open Firmware / `OFC-BIOS`):**
  ```powershell
  python live_session\ofc_link.py ping
  python live_session\ofc_link.py eval "pvr@ u."
  python live_session\ofc_link.py shell
  python live_session\ofc_link.py rip-rom
  python live_session\ofc_link.py screenshot
  python live_session\ofc_link.py reboot
  ```
- **Install / Stage `OFC-BIOS v2.2.0`:**
  ```powershell
  python live_session\stage_and_verify_ofc_bios_v2.py --dry-stage-only
  # Pass --run-live --flip-boot to commit Stage-0 nvramrc + /ofc_boot.fth
  ```
- **Run Live Platform Audit & RC1 Regression Gate:**
  ```powershell
  python tools\ofc_osx_platform_audit.py --run-live --host root@192.168.10.200 --ssh-key <key>
  python tools\run_rc1_live_dogfood_suite.py --run-live --host root@192.168.10.200 --ssh-key <key>
  ```
- **Up-Rev `Mail.app` to `6.6` (`10.8.5` `x86_64`) & Restore `TISwitcher`:**
  ```powershell
  python tools\osx_mail66_uprev.py --apply-live --host root@192.168.10.200 --ssh-key <key>
  ```
- **Platform Fixes (PrefPanes `33/33`, `launchd`, `user` account repair):**
  ```powershell
  python tools\ofc_osx_platform_fixes.py --apply-live --host root@192.168.10.200 --ssh-key <key>
  ```
- **Build Community DMG Installer (offline selftest):**
  ```powershell
  python live_session\build_ofc_ml_10_8_5_community_dmg.py --selftest
  ```

### B. On the Target Mac (`192.168.10.200`)
Open **`~/Desktop/OFC Tools`** (symlink/copy of `/Users/Shared/OFC Tools`):
- `Target Scripts/` — Thermal guard (`ofc_thermal_guard.py`), memory governor (`ofc_memgovernor.py`), Sharing/ARD fix, iCloud/App Store/Keychain CA/InternetAccounts helpers, aftermarket cooling override (CPU complex only), `install_ofc_link_local.py`.
- `UI-Invoked Helpers/` — Card affinity balancer, system accelerator, YouTube video-first filter list (legacy `:4255` `ofc_yt_bridge.py` retired in `v2.29.0`).
- `Debug & Diagnostics/` — `ofc_fast_mach_hist.py`, `ofc_optical_loopback`, `audit_gpu_kexts_10_8_5.py`, `test_apple_native_services.py`.
- `Apps & Visuals/` — Screensaver (`OFC_CyberGrid.saver.tar.gz`) and desktop wallpaper.
- `UNTESTED/` — Universal GPU package & AGP G5 notes (pending hardware validation).
- `/usr/local/ofc/` — Live installed daemons, `ofc_ppc_sysfix.dylib`, `ofc_aos_nac_shim.dylib`, `ofc_commerce_mdfix.dylib`, `yt-dlp`.

---

## 4. `OFC-Link` & `OFC-Companion` APIs

### Source Specs & Client Modules
- **Python Client:** [live_session/ofc_link.py](mission-control/ofc_link.py) (`OFCLinkClient`)
- **Full Wire Protocol Spec:** `02_OFCLink_UDP_Protocol_and_Host_API_Spec.md`
- **Forth Mux Server (`OFC-BIOS`):** [ofc_net_mux.fth](ofc-bios/ofc_net_mux.fth) (`nm-init`, `nm-poll`)
- **OS X Companion Server:** [OFCCompanion.m](osx-10.8.5-ofc/OFCCompanion.m) (`HTTP :4250`)
- **Troubleshooting & Architecture:** [180_OFC_Troubleshooting_Playbook_and_OFCLink_vs_BIOS_Architecture.md](./docs/180_OFC_Troubleshooting_Playbook_and_OFCLink_vs_BIOS_Architecture.md)

### `OFC1` Binary UDP `:4242` Wire Format (Active in Open Firmware / `OFC-BIOS`)
Fixed **16-byte big-endian header** (`struct.pack(">4sBBHII", b"OFC1", opcode, flags, seq, arg0, arg1)`) + payload (minimum `60`-byte Ethernet TX frame rule):

| Req Opcode | Name | Resp Opcode | Purpose |
| :---: | :--- | :---: | :--- |
| `0x01` | `OP_PING` | `0x81` (`OP_PONG`) | Returns `(HERE, stack_depth)`. |
| `0x02` | `OP_READ_MEM` | `0x82` (`OP_READ_MEM_RESP`) | Fault-safe (`cpeek`) binary read, up to `1,024 B` per packet. |
| `0x03` | `OP_EVAL` | `0x83` (`OP_EVAL_RESP`) | Evaluates Forth (`silent=0` echoes to LCD, `1` UDP-only); returns `(catch_code, output)`. |
| `0x05` | `OP_REBOOT` | `0x85` (`OP_REBOOT_ACK`) | Triggers `reset-all` after `20 ms`. |

> **Security Note:** `UDP :4242` and `TCP :23` are unauthenticated bare-metal Open Firmware protocols — use **only** on an isolated direct Ethernet link or trusted lab VLAN.

### Python `OFCLinkClient` Example (with `hud_pause.lock` Coordination)
```python
from pathlib import Path
from live_session.ofc_link import OFCLinkClient

lock = Path("live_session/hud_pause.lock")
lock.write_text("script", encoding="utf-8")
cli = OFCLinkClient(host="192.168.10.200", port=4242, timeout=1.5)
try:
    here, depth = cli.ping()
    catch_rc, out = cli.eval_forth("pvr@ u.", silent=False)
    rom_head = cli.read_range(0xFFF00000, 4096, label="ROM_HEAD")
    print(f"HERE=0x{here:08X} depth={depth} PVR={out.strip()} (rc={catch_rc}) head={rom_head[:4].hex()}")
finally:
    cli.close()
    if lock.exists():
        lock.unlink()
```

### HTTP/JSON APIs (Active in OS X Desktop & Host Supervisor)
- **Target `OFC-Companion` (`:4250`):** `GET http://192.168.10.200:4250/status` (returns version, RAM, temps, BIOS version, `link_mode`), supports `?mc_host=<host_ip>`.
- **Target `OFC-Net` (`:4256`, localhost):** `GET http://127.0.0.1:4256/status` (returns browser version, URL, readiness; legacy `:4255` `ofc_yt_bridge` retired in `v2.29.0`).
- **Host Mission Control (`:4249`, localhost):** `GET http://127.0.0.1:4249/status`, `POST http://127.0.0.1:4249/telnet` (`{"action":"attach"}`).
