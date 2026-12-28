# 123 — Single-Cable NetBoot to `OFC-BIOS` & `10.8.5-OFC` Installer Flow, Zero-Touch Boot & Optical UART Reality Check

> **Date:** `2026-12-22`  
> **Wrapper Status:** **Implemented offline** — `live_session/ofc_single_cable_installer.py` (pure Python `3.9+` stdlib, `--dry-run` default, `--selftest` PASS).  
> **Scope:** Strictly offline scoping dossier covering Mac/PC host requirements, end-to-end single-cable NetBoot → `OFC-BIOS` → non-destructive `10.8.5-OFC` dual-boot install, zero-touch boot reality check, and two-way optical (TOSLINK) UART feasibility on `PowerMac11,2` (`Q63`, `5.2.7f1`).  
> **Related Docs:** [`54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md`](54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md) · [`99_OFC_Community_Distribution_GitHub_Mirror_DMG_Bundle_Patreon_and_Forum_Strategy.md`](99_OFC_Community_Distribution_GitHub_Mirror_DMG_Bundle_Patreon_and_Forum_Strategy.md) · [`live_session/ofc_headless_netboot.py`](../../mission-control/ofc_headless_netboot.py)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs. Strictly offline (zero SSH, zero edits to `README.md`/`State.md`/`.git`).

---

## Project-Goal Significance & High-Impact Takeaways

- **True Single-Cable Recovery & Install Is 90% Built Today:** `ofc_headless_netboot.py` (BOOTP/DHCP/Apple BSDP `UDP :67` + TFTP `UDP :69` + `OFC-Link` `UDP :4242`) already boots a blank or unbootable `PowerMac11,2` straight into RAM-resident `OFC-Link` (`--ram-only`, zero NVRAM writes) from **macOS, Linux, or Windows** with zero pip dependencies. The only missing glue for a one-command community installer is an orchestrated wrapper chaining RAM-staged `OFC-BIOS` + non-destructive APM/JHFS+ partition split + streamed `OFC-ML-PPC-10.8.5-OFC2.dmg` restore.
- **Zero-Touch Boot Reality Check:** A **bootable** G5 can jump straight to NetBoot/`OFC-Link` with zero keyboard hold (`sudo nvram boot-device=enet:`), and a **completely blank/unbootable disk** falls back to `enet:bootp,,,,,2` automatically (`Phase 3`). On a **stock** G5 with a healthy OS X drive and factory NVRAM, holding **`N`** (NetBoot) or **`Cmd+Opt+O+F`** once at chime is still physically required unless Bank 1 custom ROM or a `JC150` override chip is installed.
- **Hardware `P8.1` (`SMU_SER_SEL`) Optical UART Is a Hard `NO-GO` on Retail `Q63`:** Live proof (`54b_`) proved driving `P8.1 = 0` (`PD8.1 = 1`) triggers an **immediate hardware cold reset** on retail `PowerMac11,2` — never use it! Only the software **`OFC1 BFSK`** optical audio link (`77.0 dB` SNR, `CS8416` locked) works zero-solder *after* audio/DSP init (not pre-RAM POST).

---

## 1. Host Requirements — macOS (Apple Silicon / Intel), Windows & Linux

All core scripts in `host_tools/` and `live_session/ofc_headless_netboot.py` use **pure Python `3.9+` stdlib** (zero pip installs):

| Host OS | Python | Privileges Required | Firewall / Ports | Notes |
| :--- | :---: | :--- | :--- | :--- |
| **macOS (Apple Silicon / Intel)** | `3.9+` | **`sudo`** to bind privileged `UDP :67` (BOOTP/DHCP) & `UDP :69` (TFTP) | Allow inbound/outbound **`UDP 67, 68, 69, 4242`** (and `TCP 23` optional) | Disable built-in `bootpd` / Internet Sharing on the direct Ethernet interface so port `67` doesn't collide; set static `192.168.10.100/24` (no gateway). |
| **Linux** | `3.9+` | **`sudo`** or `CAP_NET_BIND_SERVICE` for `UDP :67/:69` | `ufw`/`nftables` allow `UDP 67, 68, 69, 4242` | Zero extra daemons needed; ensure `NetworkManager`/`dnsmasq` isn't already bound to `:67`. |
| **Windows 10/11** | `3.9+` | **Administrator** recommended (Windows Firewall prompt on first bind; no raw-packet driver needed for standard UDP `67/69/4242`!) | Inbound/outbound rules for **`UDP 67, 68, 69, 4242`** | Standard USB-C/GbE dock (`192.168.10.100/24`, empty gateway) verified working live at `0.7–1.1 ms` RTT. |

---

## 2. End-to-End Single-Cable Flow (Bootable *or* Unbootable G5)

| Stage | Action | Existing Script / Asset | Missing Glue |
| :---: | :--- | :--- | :--- |
| **1. Cable** | Direct Ethernet (`192.168.10.100/24` ↔ `192.168.10.200`) | `docs/01_Quickstart_and_Installation_Guide.md` | Auto-NIC detector / pre-flight firewall check |
| **2. NetBoot** | Answer `BOOTP`/`DHCP` (opt `230=0x00000000`) / `BSDP` (`0x03000001`) + TFTP `<CHRP-BOOT>` | **`live_session/ofc_headless_netboot.py`** | One-command UX wrapper |
| **3. `OFC-Link` (RAM)** | Eval `<CHRP-BOOT>` in RAM (`--ram-only`, 0 NVRAM writes), blink sleep LED `3×`, start `UDP :4242` | **`ofc_headless_netboot.py` + `ofc_link.py`** | — (already live-proven!) |
| **4. `OFC-BIOS` (RAM)** | Stream `ofc_bios_v2.fth` + modules over `:4242` (or stage to `/` via OS X SSH) | `ofc_link.py`, `stage_and_verify_ofc_bios_v2.py` | TFTP-bundled `OFC-BIOS` RAM loader (no OS X needed) |
| **5. Partition & Image** | **Dynamic** target selection (`--target-disk auto\|<diskNsM>\|<diskN>`, `--min-free-gb`, `--allow-erase-spare`): prefers blank/spare drive, or non-destructively resizes actual `JHFS+` slice (never hardcodes `disk0s3`/`disk0s5`, never overwrites active boot slice) + stream `OFC-ML-PPC-10.8.5-OFC2.dmg` | `ofc_single_cable_installer.py`, `ofc_phase2_ml_ppc_installer.py`, `ofc_ml_10_8_5_ofc1_provisioner.py` | Live remote `diskutil list` streaming hook + `asr` progress UI |
| **6. Dual-Boot** | Reboot cleanly into original OS X **or** new `10.8.5-OFC2` slice via `OFC-BIOS [F2]` | `ofc_bios_v2.fth` (`[F2] Boot`) | Default `mac-boot` untouched opt-in toggle |

---

## 3. Zero-Touch / Hands-Free Boot Reality Check

| Scenario | Zero Keyboard Hold? | How It Works / Honest Limit |
| :--- | :---: | :--- |
| **(a) Blank or unbootable disk** | **YES** | `5.2.7f1` `Phase 3` automatically falls back to `enet:bootp,,,,,2` with zero keys pressed. |
| **(b) Bootable OS X (software opt-in)** | **YES** | Run `sudo nvram boot-device=enet:` (or install `OFC-Link` `nvramrc` via `install_ofc_link_via_osx_ssh.py`). |
| **(c) Bank 1 custom ROM / `JC150` override** | **YES** | Hardware-level firmware takes control on power-on even with healthy OS X drives (`JC150` is brick-proof). |
| **(d) `"### Dumpster ###"` `scca` `J800`** | **Pre-RAM Serial Only** | Retail ROM patches out the 5-second CR poll (`0xFFF0994C`), so stock `J800` requires Bank 1 NOP patch + serial cable. |
| **(e) Stock G5 w/ healthy OS X + factory NVRAM** | **NO — Hold `N` once** | Must hold **`N`** (NetBoot) or **`Cmd+Opt+O+F`** once at chime to break out of `hd:,\\:tbxi`. |

---

## 4. Two-Way Optical (TOSLINK) UART Reality Check

1. **Hardware `P8.1` (`SMU_SER_SEL`) — HARD `NO-GO` on Retail `PowerMac11,2` (`Q63`):**
   - Per `54b_` (`Mode2_P8_1_LOW`), clearing `P8.1 = 0` (`PD8.1 = 1`) executes an **immediate hardware cold reset** back through POST — it is **NOT** a safe optical mux on retail `Q63`. Neither default nor `P8.1 = 1` looped `UART1` (`56,818` baud) across the rear TOSLINK jacks (`RI = 0/10`, `U1RB = 0x01FF`).
2. **Software `OFC1 BFSK` Optical Audio Modem — Viable *Post-Audio-Init* Only:**
   - Proven zero-solder over rear TOSLINK (`CS8416` PLL lock `0x0C = 0x00`, `77.0 dB` SNR RX), **but** requires audio/DSP (`PCM3052`/`I2S`/`CS8416`) init — it **cannot** capture pre-RAM POST or replace `J800` serial.
3. **UI Recommendation (`OFC-BIOS [F7]` / Mission Control):**
   - Keep **optical telemetry as a compact read-only status indicator** (link lock + optional post-init BFSK beacon toggle), **not** a primary console — Ethernet (`OFC-Link` `:4242` / `Telnet :23`) and `J800` serial are vastly faster and safer for debugging.

