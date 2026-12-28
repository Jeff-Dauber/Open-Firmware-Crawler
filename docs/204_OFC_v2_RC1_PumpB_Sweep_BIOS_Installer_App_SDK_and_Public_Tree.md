# Dossier 204 — `10.8.5 OFC (v2 RC1)`: Pump `#7` PWM Sweep, `Install OFC-BIOS.app`, Turnkey DMG Bake-In, AI-Agent SDK Guides & Public Export Tree (`v2.1.0`)

**Date:** `2026-12-26`  
**Branch / Base Commit:** `main` (following `ac8075d`)  
**Target:** Power Mac G5 Quad (`PowerMac11,2`, `192.168.10.200`, `Mac OS X 10.8.5 OFC v2 RC1` / `12F45-OFC2-RC1`)  
**Remote Policy:** Local commit only (**NO `git push`** pending final QA & DMG cut).

---

## 1. Safe Pump `#7`-Only (`CPU B PUMP`) PWM Sweep (`tools/ofc_pump_b_sweep.py`)

- **Tool:** `tools/ofc_pump_b_sweep.py v1.0.0` (Python 2.6 + Python 3 compatible), installed at `/usr/local/ofc/ofc_pump_b_sweep.py` and `/Users/Shared/OFC Tools/Debug & Diagnostics/ofc_pump_b_sweep.py`.
- **Safety Guard (`--selftest` PASS):** Refuses `control-id == 6` (`CPU A PUMP`), refuses any `control-id != 7` or `location != "CPU B PUMP"`, checks `#6 >= 3000 RPM` at baseline, aborts if `#6 < 2500 RPM`, restores `#7` target to `3600 RPM` in `finally`.
- **Live Result (`--live-sweep --cycles 2`, `50` samples over `26.7s`):**
  - Every `IORegistryEntrySetCFProperties` write on **`#7` (`CPU B PUMP`)** succeeded (`kr=0x0`, `kr_errors=0`).
  - **Key Finding:** OS X's `SMU_Neo2` / `AppleSMUMonitor` thermal loop overwrote `#7` `target-value` back to `3600 RPM` within **`< 1.0 s`** after each `1250` / `1400` / `2400 RPM` step.
  - **`#6` (`CPU A PUMP`):** Rock-solid **`3,575 RPM`** throughout (`min_pump6_rpm=3575`).
  - **`#7` (`CPU B PUMP`):** Remained **`0 RPM`** across all `50` samples (`max_pump7_rpm=0`, `pump7_responded=false`).
  - **Temps:** Baseline `A0=68.69°C`, `A1=64.17°C`, `B0=34.52°C`, `B1=34.86°C`; peak `A0=81.20°C` / `B0=43.08°C`; final `A0=70.17°C` / `B0=34.36°C`.
  - User can re-run live while physically tapping the pump housing:
    ```sh
    sudo /usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python /usr/local/ofc/ofc_pump_b_sweep.py --live-sweep --cycles 3
    ```

---

## 2. Native `Install OFC-BIOS.app` (`v2.2.0`)

- **Sources:** `tools/ofc_bios_installer/OFCBiosInstaller.m`, `tools/ofc_bios_installer/build_wsl.sh`, `tools/ofc_bios_nvram_helper.py`, `tools/test_ofc_bios_installer.py` (`PASS`).
- **WSL2 Cross-Build Output:** PPC32 Mach-O (`cputype 18`, `cpusubtype 10`, `22,364 B`, tarball `6,057 B` at git-ignored `captures/ml_ppc_ofc1_build/Install-OFC-BIOS.app.tar.gz`), **zero warnings**, **zero `/root/` refs** (links only `Cocoa.framework`, `Security.framework`, `libSystem.B.dylib`).
- **Safety Features:**
  - Strict `sysctlbyname("hw.model")` allowlist: Power Mac G5 desktops (`PowerMac7,2`, `7,3`, `9,1`, `11,2`) and iMac G5s (`PowerMac8,1`, `8,2`, `12,1`) ONLY; rejects all other models cleanly.
  - Mandatory `NSCriticalAlertStyle` warning popup disclaiming all liability for hardware damage, thermal/LCS faults, data loss, or non-booting states (`Cancel` is default button #1).
  - Standard macOS admin auth via `Security.framework` `AuthorizationExecuteWithPrivileges`.
  - Preserves `PowerMac11,2`'s `42-byte` `1.25 GHz` SCOM cure in `nvramrc` on **BOTH** `--install --accept-risk` and `--restore-stock`.
- **Live Deploy Check (`--check-json`):** `supported=true`, `model="PowerMac11,2"`, `bios_files_present=true`, `boot_command="ofc-boot"`, `use_nvramrc="true"`, `has_quad_scom_cure=false` (live `nvramrc` should be checked/merged next time the user chooses to run the installer). Installed at `/Applications/Install OFC-BIOS.app` + symlinks in `/Users/Shared/OFC Tools/`.

---

## 3. Turnkey `.dmg` Bake-In (`live_session/build_ofc_ml_10_8_5_community_dmg.py`)

- Added `Install-OFC-BIOS.app.tar.gz`, `ofc_bios_nvram_helper.py`, `ofc_pump_b_sweep.py`, `FEATURES_AND_HIGHLIGHTS.md`, `AGENTS.md`, `OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md`, and `OFC_AI_AGENT_SDK_REFERENCE.md`.
- Darwin 12 live bake-in now copies **ready-to-use** apps & toolchain directly into the image:
  - `/Applications/OFC-Net.app` (`v2.28.2` + `uBlock0`), `/Applications/OFC-Companion.app` (`v2.1.1` + Desktop Widget), `/Applications/Install OFC-BIOS.app` (`v2.2.0`), `/Applications/OFC-Vidplay.app`, `/Applications/<THIRD_PARTY_GAME>` (**proprietary `*.dat` scrubbed**), `/Applications/Mail.app` (`6.6`), `VideoDecodeAcceleration.framework`, `TISwitcher.app`.
  - `/usr/local/ofc/lib`, `/usr/local/ofc/ofc_ppc_sysfix.dylib`, `/usr/local/ofc/yt-dlp`.
  - Full pre-installed PPC32 dev & debug suite: `/opt/ofc_ports`, `/usr/local/bin`, `/opt/local` (MacPorts distfiles trimmed) + `/etc/paths.d/ofc_devtools` (also installed live on `192.168.10.200`).
- Verification: `build_ofc_ml_10_8_5_community_dmg.py --selftest` -> **`77` community payload files verified, `0` lab leaks, `0` `X64_PCACHE_SYNC`, CA bundle `223,646 B`**.

---

## 4. `OFC Platform & Hardware SDK v2.4`, Highlights & Public GitHub Export (`v2.1.0`)

- **New / Updated Docs:**
  - `FEATURES_AND_HIGHLIGHTS.md` (synced to `/Users/Shared/` & `OFC Tools/` on `192.168.10.200`).
  - `AGENTS.md` (root AI-agent rules, endpoints, and safety invariants).
  - `sdk/OFC_AI_AGENT_SDK_REFERENCE.md` (machine-consumable SDK v2.4 reference — HTTP/UDP/RSP schemas, flags, `tools/agent_lib`, gates).
  - `docs/OFC_AI_AGENT_DEV_DEBUG_RE_GUIDE.md` (AI-agent playbook for WSL2/native dev, Mach 200 Hz/`gdb-967`/KDP `:41140` debugging, and BootROM/M16C/Mach-O RE).
  - `tools/cross_ppc_wsl/mozconfig-ofc-net-wsl-cross` + `README.md` (updated to exact `OFC-Net v2.28.2` G5 `-O3` flags).
  - `tools/target_ppc_devtools/README_TARGET_PPC_TOOLCHAIN.md` + `verify_target_toolchain.sh`.
  - Updated `README.md` and `captures/ml_ppc_ofc1_build/COMMUNITY_README_OFC_ML_10_8_5_OFC1.md`.
- **Expanded Clean No-History Public Export (`tools/export_public_github.py v2.1.0`):**
  - Pillars: `ofc-bios/`, `mission-control/`, `build-system/{wsl-cross,target-ppc}/`, `devtools/{host,target}/`, `debug-suite/{host,target}/`, `ofc-net/`, `osx-10.8.5-ofc/`, `installer/`, `sdk/`, `docs/`.
  - `tools/test_export_public_github.py` -> **`PASS`**.
  - `tools/export_public_github.py --dry-run` -> **`453` files, `7,751,322` B (`7.39 MB`), `violations=0`, `ok=True`**.
- **Remote Credentials Audit:**
  - GitLab (`origin`): Authenticated & verified live (`git ls-remote origin HEAD` succeeded).
  - GitHub (`Jeff-Dauber/Open-Firmware-Crawler`): Not yet logged in (`gh auth status` not authenticated; no `GH_TOKEN`/`GITHUB_TOKEN`/`OFC_GITHUB_PAT` env vars).
