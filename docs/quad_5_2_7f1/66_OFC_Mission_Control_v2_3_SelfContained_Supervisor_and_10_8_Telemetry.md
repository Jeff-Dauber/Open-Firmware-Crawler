# 66 — OFC Mission Control v2.3, Self-Contained Supervisor & Dynamic OS X `10.8.5` Telemetry

*Completed: 2026-12-21 | Work Package: `WP-MC` | All `3/3` `--selftest` suites PASS (`100%`) + Live Verified on `PowerMac11,2` (`4,608 MB` DDR2-533)*

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Agent Independence:** Double-clicking `OFC Mission Control.lnk` (or running [Launch_OFC_Mission_Control.bat](../../Launch_OFC_Mission_Control.bat)) now launches the pure-stdlib [ofc_supervisor.py](../../mission-control/ofc_supervisor.py), which owns, monitors, and auto-heals **both** [live_of_window.py](../../mission-control/live_of_window.py) (`v2.3`, `:4249`) and [ofc_headless_netboot.py](../../mission-control/ofc_headless_netboot.py) (`192.168.10.100:67/69`) without needing Gemini or any manual multi-terminal orchestration.
2. **True Stall Detection Without False Positives During Exclusive Captures:** Separating `worker_hb_ts`, `ui_hb_ts`, and `hud_paused` on `:4249/status` plus adding atomic `netboot_heartbeat.json` (`2.0s` cadence) allows `ofc_supervisor.py` to distinguish **`ok`**, **`yielded`** (`hud_pause.lock` fresh `< 35s` — never killed or falsely marked stalled), **`stalled`** (heartbeat age `> 20s`), and **`stopped`**.
3. **Real-World Windows Atomic-Replace Race Eliminated:** Live deployment caught a subtle Win32 race where `os.replace(tmp, netboot_heartbeat.json)` collided with `_read_netboot_hb()`, triggering a spurious duplicate NetBoot spawn (`restarts=2`). Adding `PermissionError` retries (`4×`, `25 ms`), reader retry + last-good cache (`4×`, `30 ms`), a `10s` startup grace guard, and 2-strike failure debounce eliminated duplicate spawns (`restarts=1` steady state, `backoff_s=0.0`).
4. **Seamless `10.5.8` -> `10.8.5-OFC1` Transition Readiness:** Replacing hardcoded `10.5.8` UI strings with live `sw_vers` (`ProductName` / `ProductVersion` / `BuildVersion`) parsing means Mission Control immediately labels either Leopard (`MAC OS X 10.5.8 [9L31a]`) or Mountain Lion PPC (`MAC OS X 10.8.5 [12F45-OFC1]`) alongside `target_model` and `ram_mb` in the window title, marquee, console header, display mirror, and `/status` API.

---

## 1. Architecture & Endpoints

| Component | Script | Endpoint / Heartbeat | Role |
| :--- | :--- | :--- | :--- |
| **Self-Contained Supervisor** | [ofc_supervisor.py](../../mission-control/ofc_supervisor.py) | `http://127.0.0.1:4250/health` (`POST /focus`, `POST /shutdown`) | Single-instance watchdog, adopts healthy daemons, auto-restarts `stopped`/`stalled` with exponential backoff (`2s..30s`), preserves `muted`/`volume_pct`, logs to `ofc_supervisor.log`, fires non-blocking Windows balloon tip + optional `--webhook <url>`. |
| **Mission Control `v2.3`** | [live_of_window.py](../../mission-control/live_of_window.py) | `http://127.0.0.1:4249/status` | Exposes `worker_hb_ts`, `ui_hb_ts`, `hud_paused`, `target_model`, `ram_mb`, `os_version`, `os_build`; dynamic `sw_vers` SSH telemetry (`MAC OS X <ver> [<build>]`). |
| **Headless NetBoot Server** | [ofc_headless_netboot.py](../../mission-control/ofc_headless_netboot.py) | `live_session/netboot_heartbeat.json` (`2.0s` atomic write) | RAM-only BOOTP/DHCP/BSDP (`:67`) + TFTP (`:69`, `--no-probe`); writes `pid`, `server_ip`, `client_ip`, `dhcp_port`, `tftp_port`, `bootp_requests`, `tftp_transfers`, `hb_ts`. |
| **Launchers** | [Launch_OFC_Mission_Control.bat](../../Launch_OFC_Mission_Control.bat) + `build_icon_and_shortcut.py` | `<HOST_USER_PATH> Mission Control.lnk` | Resolves verified `<HOST_USER_PATH>` (never `WindowsApps` stub) and launches `ofc_supervisor.py` (focusing `:4249` if already running). |

---

## 2. Verification Results

### Offline `--selftest` Suites (`3/3` PASS)
- **`live_of_window.py --selftest`**: `14/14` checks PASS (including `v2.3` `worker_hb_ts`/`ui_hb_ts`/`hud_paused` and dynamic `sw_vers` parsing for both `10.5.8 [9L31a]` and `10.8.5 [12F45-OFC1]`, plus zero auto-probes to Telnet `:23`).
- **`ofc_headless_netboot.py --selftest`**: `10/10` checks PASS (including `Heartbeat JSON atomic write PASS (bootp=5, tftp=2)`).
- **`ofc_supervisor.py --selftest`**: `100%` PASS (pure classifiers `ok`/`yielded`/`stalled`/`stopped`, exponential backoff `2..30s`, `/health`, `/focus` handoff, audio state capture, and `4` async webhook events).

### Live Deployment Verification (Steady State, Zero Orphans)
- **`ofc_supervisor.py` (`pid=13796`):** `all_ok=true`, `hud_paused=false`, `last_audio={"muted": false, "volume_pct": 4}`
- **`live_of_window.py` `v2.3` (`pid=20952`, adopted `restarts=0`):** `mode="osx_ssh"`, `online=true`, `os_version="10.5.8"`, `os_build="9L31a"`, `target_model="PowerMac11,2"`, `ram_mb=4608`, `worker_hb_age_s=-0.02`, `ui_hb_age_s=0.01`, `auto_telnet_probes=0`
- **`ofc_headless_netboot.py` (`pid=39204`, `restarts=1`, `backoff_s=0.0`):** `hb_age_s=0.13`, cleanly bound to `192.168.10.100:67`, `0.0.0.0:67`, and `192.168.10.100:69`
- **Desktop Shortcut Updated:** `<HOST_USER_PATH> Mission Control.lnk` -> `<HOST_USER_PATH>` -> `ofc_supervisor.py`

### Usage Notes (No Gemini Required)
- **Launch / Focus:** Double-click `OFC Mission Control.lnk` on the Desktop or run [Launch_OFC_Mission_Control.bat](../../Launch_OFC_Mission_Control.bat).
- **One-shot health check:** `python live_session\ofc_supervisor.py --once` (exits `0` if `all_ok`, `1` otherwise).
- **Optional webhook alerts:** `pythonw live_session\ofc_supervisor.py --webhook http://<host>/hook`.
- **Logs:** `live_session\ofc_supervisor.log`, `live_session\mission_control.log`, `live_session\netboot_daemon.log`.
