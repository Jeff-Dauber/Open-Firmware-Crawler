# 185 — `10.8.5 OFC (v2 RC1)` Release Rollup, Sorted Changelog, Support Matrix & Execution Plan

**Date:** `2026-12-25`  
**Release Name:** **`10.8.5 OFC (v2 RC1)`**  
**Build Tag:** **`12F45-OFC2-RC1`** *(evolves from `12F45-OFC1` / base `ML-PPC-alpha-r3c.dmg`)*  
**Paired Firmware Shell:** **`OFC-BIOS v2.2.0`** (`51,301 B`, `SHA-256: 3fa5cdb6e8a0723268069d6e93888e959f6c3efd55acc1e31cdafa50b4cc74f1`, static stack audit `12/12` `0` errors, `PASS=15 FAIL=0`)  
**Release Manifest:** [config/ofc_release_manifest.json](../sdk/ofc_release_manifest.json)  
**Git Tag:** `v2.0.0-rc1` *(local commit only — no public push)*  
**Live Lab State at RC1 Cut:** `PowerMac11,2` (`192.168.10.200`, `6,144 MB` DDR2) booted in `10.8.5-OFC1`, `SSH :22` online, `ofc_thermal_guard.py` holding `1.25 GHz` fail-safe, RC1 release tracker in [docs/186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md](186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md).

---

## 1. Executive Rollup & Interruption Recovery Check

Following the `2026-12-25T01:03:56Z` server restart, workspace state was verified end-to-end:
- **Recovered intact:** `OFC-BIOS v2.2.0` (`PASS=15 FAIL=0` in `master_audit_report.json`), `docs/181–184`, `config/targets.example.json`, `live_session/ofc_targets.py`, `tools/ofc_safe_reboot.py`, and `live_session/audit_forth_stack_balance.py`.
- **Real bugs caught & fixed during recovery + review:**
  - `live_session/build_ofc_ml_10_8_5_community_dmg.py`, `captures/ml_ppc_ofc1_build/community_payload/apply_community_ofc1.py`, `captures/ml_ppc_ofc1_build/step3_apply_ofc1_fixes.py`, and `live_session/ofc_ml_10_8_5_ofc1_provisioner.py` referenced stale Py3 host scripts (`install_ofc_link_via_osx_ssh.py`, `ofc_link.py`) that are intentionally unlinked from the OS X payload — cleaned up to bundle the standalone Py2.5 `install_ofc_link_local.py` only, and added a `PowerMac11,2` safety guard to the community `install_ofc_link_local.py` so it refuses to overwrite the 42B `1.25 GHz` SCOM cure without `--force-overwrite-nvramrc`.
  - Added explicit `VERSION = "2.n.n"` constants to core RC1 Python modules (`ofc_link.py`, `ofc_targets.py`, `ofc_safe_reboot.py`, `ofc_tls_local_ca.py`, `ofc_tls_proxy_daemon.py`, `ofc_imac_g5_profile_tune.py`) while byte-preserving live-verified `ofc_bios_v2.fth` (`b8fba960...`) and `ofc_thermal_guard.py` (`dd90ae27...`).
- **Added / upgraded for RC1:**
  - Machine-readable **`config/ofc_release_manifest.json`** (`v2.n.n` version map, scope locks, hardware support matrix, NVRAM contract)
  - **`tools/test_apple_native_services.py`** (`v2.1.0`, read-only Apple services probe, `pf` bypass rule emitter, `--ca-file`/`--proxy` support, and OpenSSL `< 1.1` runtime warning)
  - **`tools/audit_gpu_kexts_10_8_5.py`** (`v2.1.0`, PCIe/AGP GPU matrix, `IOPCIMatch` XML snippet generator, read-only `--kext-plist` checker, and verified `PowerMac12,1` `ATY,Aphrodite2` = `1002:3e50` `ATY,RV380` `128 MB` from `devicetree_manifest.jsonl`)
  - **`docs/186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md`** (RC1→RC2 burndown tracker, script taxonomy, licensing options, `X64_PCACHE_SYNC` disassembly findings, MacPorts remote-dev capabilities, and `apple-gdb-1824`/`dsymutil`/`cmake` RCAs)

### Explicit Scope Locks (Honored in RC1)
1. **3D Engine Parked:** `ofc_bios_3d.fth` remains in repo (`v2.2.0-parked`) — **NOT** loaded, drawn, or ticked in `OFC-BIOS v2.2.0`.
2. **Bootable USB Disk Manager:** Explicitly **skipped**.
3. **`[F5]` Overclock:** Locked by default (`oc5-unlocked=0`).
4. **`[F6]` `[N]` Physical M.2 NVMe:** Labeled **`[UNTESTED]`** (no physical M.2 hardware yet).
5. **Repo Safety:** Zero secrets/SSH keys/PATs, zero `.dmg` images, zero `.exe` installers, zero proprietary game `.dat` assets committed; zero pushes to public GitHub or `OFC-Net/platform`.

---

## 2. Bundled OFC Module Versioning (`v2.n.n` Map)

| Module / App | Legacy Version | **RC1 Version** | Path | Honest Verification Status |
| :--- | :--- | :---: | :--- | :--- |
| **`OFC-BIOS`** | `v2.1.3`–`v2.1.7` | **`v2.2.0`** | `captures/ofc_bios_v2_build/ofc_bios_v2.fth` | **Audited (`51,301 B`, `3fa5cdb6...`, `PASS=15 FAIL=0`, `0` stack errors)**; live re-test pending after flexible `hd:2..9` & `BootX` fixes |
| **`OFC-BIOS DT Map`** | `v2.1` | **`v2.2.0`** | `captures/ofc_bios_v2_build/ofc_bios_dtmap.fth` | **Live verified on Quad** (`11,475 B`, `3881510f...`) |
| **`OFC-BIOS README [F8]`** | new | **`v2.2.0`** | `captures/ofc_bios_v2_build/ofc_bios_readme.fth` | **Fixed (`29,206 B`, `848fe7bd...`, `swap→rot` right-pane overlap fixed, bounds-checked `163/163`)**; live re-test pending |
| **`OFC-BIOS 3D Engine`** | `v2.2` fast | **`v2.2.0-parked`** | `captures/ofc_bios_v2_build/ofc_bios_3d.fth` | **Parked / repo-only** per user scope lock |
| **`OFC-NV43 Probe`** | new | **`v2.0.0`** | `captures/ofc_bios_v2_build/ofc_nv43_probe.fth` | **Live verified read-only** (`l@` fix on OF `5.2.7f1`) |
| **`NVMe Disk FCode/Forth`** | `v1.0` | **`v2.0.0-untested`** | `captures/nvme_and_nvram_mini_build/nvme_disk.fth` | **`[UNTESTED]`** — awaits M.2 hardware |
| **`OFC-Link`** | `v1.x` | **`v2.2.0`** | `live_session/ofc_link.py` | Multi-target CLI (`--target`, `--bind-ip`) + UDP `:4242/:4243` |
| **`OFC-Companion`** | `v1.1.2` | **`v2.0.0-rc1`** | `tools/ofc_companion/OFCCompanion.m` | **Cross-compiled PPC32 Mach-O (`41,936 B`, `0` `/root/` refs)** — CPU temp + MC status in top menu bar; live visual test pending |
| **`OFC-Net`** | `W26.2` (patches `01–74`) | **`v2.26.2`** *(next: `v2.27.0`)* | `patches/ofc_net/` | Fixed `AppleATDecoder.cpp` BE flag + `73_` `supportsAudio` `sInitialized` gate; ready for clean `6.0 GB` rebench |
| **`ofc_thermal_guard`** | `v1.x` | **`v2.2.0`** | `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py` | **Selftest `8/8` PASS** (`1e765b1d...`, fail-safe `1.25 GHz`, CPU-only `/etc/ofc_aftermarket_cooling.conf`) |
| **`ofc_safe_reboot`** | new | **`v2.0.0`** | `tools/ofc_safe_reboot.py` | **Live verified** (`8/8` clean warm reboots `<= 62.0 °C`) |
| **`ofc_targets`** | new | **`v2.0.0`** | `live_session/ofc_targets.py` | **Selftest PASS** (`8/8`, ambiguous-target refusal) |
| **`ofc_headless_netboot`** | `v1.x` | **`v2.0.0`** | `live_session/ofc_headless_netboot.py` | **Selftest PASS** (Apple-OUI / `AAPLBSDPC` LAN filter) |
| **`ofc_card_affinity_balancer`** | `W26.2 / v2.0.0` | **`v2.1.0`** | `tools/ofc_card_affinity_balancer.py` | Wired via `tools/com.ofc.cardaffinity.plist` (pending `w30` live check) |
| **`ofc_osx_system_accelerator`** | `W26` | **`v2.0.0`** | `tools/ofc_osx_system_accelerator.py` | Verified on Quad (VDA/thermal health checks) |
| **`ofc_imac_g5_profile_tune`** | `v1.0` | **`v2.0.0`** | `captures/ml_ppc_ofc1_build/ofc_imac_g5_profile_tune.py` | Bundled; pending live `PowerMac12,1` `10.8.5` boot |
| **`ofc_yt_bridge`** | `W26.2` | **`v2.0.0`** | `tools/ofc_vidplay/ofc_yt_bridge.py` | Verified `:4255/stream` `100 s` seamless playback |
| **`ofc_tls_local_ca` & `ofc_tls_proxy_daemon`** | `v1.x` | **`v2.0.0`** | `live_session/ofc_tls_*.py` | Verified TLS 1.3 matrix; dry-run default |
| **`ofc_apple_services_probe`** | new | **`v2.1.0`** | `tools/test_apple_native_services.py` | **Selftest PASS** (`6` endpoints, `5` pinned bypass hosts, `pf` rules + `--ca-file`/`--proxy`) |
| **`ofc_gpu_driver_audit`** | new | **`v2.1.0`** | `tools/audit_gpu_kexts_10_8_5.py` | **Selftest PASS** (`11` GPUs indexed, `IOPCIMatch` XML + `--kext-plist` checker) |
| **`ofc_memgovernor`** | `docs/184` | **`v2.0.0-spec`** | `docs/184_OFC_SystemWide_RAM_Governor_and_VFS_Acceleration_Proposal.md` | `4/4` Architecture Team approved w/ changes (design locked; impl phased) |

---

## 3. Detailed Sorted Changelog (`ML-PPC-alpha-r3c` → `10.8.5-OFC1` → `10.8.5 OFC (v2 RC1)`)

### A. Bundled OFC Modules
- **`OFC-BIOS` (`v2.1.3` → `v2.2.0`):**
  - Rebuilt from single canonical generator (`live_session/build_ofc_bios_v2_shell.py`) with byte-exact generator-drift guard in `audit_ofc_bios_v2_suite.py` (`PASS=15 FAIL=0`).
  - Expanded to **8 tabs** (`[F1]`–`[F8]`), adding lazy-loaded searchable **`[F8] README`** (`ofc_bios_readme.fth`).
  - Fixed `_b2_3d_card` 7-arg→6-arg stack leak (`depth=-4 → -161`), `_om_save_px` `catch` drop count (`7 → 8`), Tab `[F2]` cursor redraw nesting, and `Shasta gpio@50 → SMU` handling (`54/54` live nav PASS, `depth=0`).
  - Added dynamic `_b2_tstr` / `_b2_go_tel` IPv4 formatting (zero hardcoded `192.168.10.200`), `[F2]` boot-args toggle (`[A]`: Verbose / Normal / `-s` / Safe `-v -x fn=1`), timeout toggle (`[T]`: `12s`/`30s`/`OFF`), and zero-stall `[F3]`-only SMU/SATN polling.
  - Added cooperative `UDP :4243` (`OFC1 op=0x8600`) telemetry emitter and `enet:telnet,<lip>` support.
  - Parked `ofc_bios_3d.fth` (`v2.2.0-parked`, repo-only), kept `[F5]` OC locked (`oc5-unlocked=0`), labeled `[F6][N]` M.2 NVMe `[UNTESTED]`.
  - Added static Forth stack-arity & `catch`-drop auditor (`live_session/audit_forth_stack_balance.py`).
- **`OFC-Thermal & Reboot Safety` (`v1.x` → `v2.2.0` / `v2.0.0`):**
  - Fixed `ofc_thermal_guard.py` startup `temp=None` bug that restored `2.50 GHz` before `IOI2CSMUSat` published sensors (spiking `CPU A` to `90.92 °C` in 15s); now fails safe to **`1.25 GHz`** unless `t0 is not None and t0 < LOW_C` (`64.0 °C`).
  - Added `tools/ofc_safe_reboot.py` (`8/8` clean warm reboots gated on 2 consecutive `<= 62.0 °C` diode reads).
  - Scoped `PUMP_CONTROL_IDS = (6, 7)` strictly to `("PowerMac11,2", "PowerMac7,3")` and added `("temp", "temperature")` sensor support for iMac G5 `PowerMac12,1`.
- **`OFC-Link` / Multi-Target / NetBoot (`v1.x` → `v2.2.0` / `v2.0.0`):**
  - Added `config/targets.example.json` + `live_session/ofc_targets.py` (schema v1, Apple OUI matcher, `assert_live_model()`, ambiguous-target refusal for mutating ops).
  - Updated `live_session/ofc_link.py` with `--target`, `--targets-config`, and `--bind-ip`.
  - Hardened `live_session/ofc_headless_netboot.py` with default Apple-OUI / `AAPLBSDPC` / `--client-mac` filtering so non-Apple LAN devices never receive `DHCPOFFER`s.
  - Fixed `install_ofc_link_local.py` bundle filename mismatch in DMG builder and both apply scripts.
- **`OFC-Net` (`W21` → `W26.2` / `v2.26.2`):**
  - AltiVec `libwebp`, `libyuv`/Skia video loops, `e10s` `docObj` `WeakSet` fix, `cubeb_audiounit` tick/latency fix, PPC32 BE WebAudio `Float32Array` swap fix, `AppleATDecoder` + VDA PPC port, `Card B` affinity balancer, `:4255/stream` `100 s` verified playback.
  - Ready for final polish wave (`v2.27.0`) + clean `6.0 GB` rebenchmark (Section 6).
- **`OFC-Companion` (`v1.1.0` → `v1.1.2` binary, `v2.0.0-rc1` target):**
  - Two-way `:4249 <-> :4250` JSON heartbeat, dynamic multi-Mac `OFC-BIOS` version detector; source/binary synced at `v1.1.2` pending PPC rebuild for `2.0.0`.
- **`Crypto, Apple Services & GPU Audit` (`new` → `v2.1.0`):**
  - Bundled `OpenSSL 3.6.5` AltiVec TLS 1.3 plan + `ofc_tls_local_ca.py` / `ofc_tls_proxy_daemon.py` (`v2.0.0`) + modern Root CAs (`ISRG Root X1`, `USERTrust RSA`, `DigiCert Global Root G2/G3`, `GTS Root R1`).
  - Added read-only `tools/test_apple_native_services.py` (`v2.1.0`) and `tools/audit_gpu_kexts_10_8_5.py` (`v2.1.0`).

### B. OS X (`10.8.5` / `Darwin 12.5.0` / `xnu-ml-ppc-kt`)
- **Inherited from `OFC1` (`12F45-OFC1`):**
  - `mach_kernel` panic cure (`sAutounloadEnabled=0` @ `0x546BFC`, `sUnloadEnabled=0` @ `0x546CA8`; backup at `/mach_kernel.ofc_orig`).
  - `4` first-boot CPU-storm LaunchDaemons quarantined to `/Library/OFC_Quarantine_10_8_5_Daemons/` + `/.metadata_never_index`.
  - Native `IO80211Family.kext` (`216.1`) + `AppleAirPortBrcm4311.kext` retained for Broadcom Wi-Fi.
  - Native PPC GPU kexts confirmed active live on `PowerMac11,2`: `NVDAResmanPPC`, `NVDANV40HAL`, `GeForcePPC`.
  - Clean DHCP + `ssh.plist` enabled (`Disabled=false`), zero baked lab IPs or SSH keys.
  - `reroute64` safe env (`REROUTE_GL_NO_DCBZ=1`, `REROUTE_CAREFUL=7`, `CI_DEFAULT_OPENCL_USAGE=0`).
- **New / Staged in `10.8.5 OFC (v2 RC1)` (`12F45-OFC2-RC1`):**
  - `6.000 GB` DDR2 verified (`hw.memsize=6,442,450,944`, golden `dimm-info` + `U4` `0xF8002290=0xA5000000` archived in `captures/quad_ddr2_6gb_golden/`).
  - `com.ofc.memgovernor` (`v2.0.0-spec`) design locked (`docs/184_`): `mount -u -o noatime /`, delete/unset literal `'X64_PCACHE_SYNC=1'` across all **4** sites after runtime `*(0x001c1070)` check, `512–640 MB` non-journaled `ram://` (`hdid` + `newfs_hfs`), `kern.maxvnodes ~49,152` gated on `zprint`, pure sequential `128 KB` UBC `read()` pre-warmer (zero `mlock()`), primary config in `/etc/ofc_mem_profile`.
  - Bundled `install_ofc_link_local.py` (standalone Py2.5, guarded against clobbering `PowerMac11,2` `1.25 GHz` `nvramrc`), `ofc_imac_g5_profile_tune.py` (`v2.0.0`), and `OFC-Companion.app.tar.gz` into `/usr/local/ofc/` and `/Applications/`. (Host-side Py3.7+ `ofc_link.py` is intentionally omitted from the OS X payload.)
  - `pf` bypass rule required for pinned Apple auth/push domains (`gsa.apple.com`, `setup.icloud.com`, `buy.itunes.apple.com`, `courier.push.apple.com`, `init.itunes.apple.com`).

### C. NVRAM / PRAM Settings
| Key | Safe Value / State | Known Trap & Verified Rule |
| :--- | :--- | :--- |
| **`boot-device`** | `hd:N,\\:tbxi` | **Critical:** Explicit single-backslash `BootX` path triggers `strstr(",\\")` fail → `FailToBoot(2)` infinite `b .` hang with no `enet` fallback. |
| **`boot-args`** | `-v fn=1` *(or `[F2]` toggle)* | OF `3.x` `BootX` ignores `com.apple.Boot.plist` for boot flags. **`-f` trap:** `ReadOptionsBootArgs` runs *after* `LoadKernelCache` (`0x066035d8`), so put `-f` in `com.apple.Boot.plist` when bypassing a stale cache. |
| **`load-size`** | **ABSENT** *(delete!)* | **Critical:** Any value creates FirmWorks `: load-size "load-size" bytes-var ;` shadowing ROM `value load-size` and breaking `BootX`. Delete with `device-end " load-size" $delenv sync-nvram reset-all` or `sudo nvram -d load-size` + reboot. |
| **`aapl,debug-mb`** | **ABSENT** *(delete!)* | `"show"` skips `AAPL,boot-display` in `(mac-boot)` → silent `BootX Exit()` with no broken-folder icon. |
| **`use-nvramrc?` + `nvramrc`** | `true` + PVR-guarded Stage-0 | Holds `42 B` `PPC970MP` `1.25 GHz` SCOM cure (wrapped in `pvr@ 10 rshift 44 =` so safe on `PPC970FX`/G4) + `5× 400 ms` (`0x190` hex!) cold-SATA `_w` retry (`450 B`). **PRAM reset clears this!** |
| **`oc5-unlocked`** | `0` (locked) | RC1 scope lock: keep `[F5]` overclock locked by default. |
| **`ofc-mem-profile`** | optional rescue override | Primary config lives in `/etc/ofc_mem_profile`; NVRAM supports `auto` \| `stock-disk` \| `turbo-ram`. |
| **`ram-size`** | board-dependent | On `Q63Proto` (`0x22C2`), PRAM reset injects `0x2000000` (`32 MB` cap) — delete via `nvram -d ram-size`. On retail `PowerMac12,1`, `0x6000000` is Apple's normal `1.5 GB >> 4` tracker. |
| **`disable-sata-spreading`** | optional Forth word | Define `: disable-sata-spreading ;` in `nvramrc` if using SATA-III SSDs on Shasta `k2-sata` experiencing link drops. |

---

## 4. Detailed Hardware Support Matrix

| Target / Profile | BootROM / CPU | RAM Tier (`docs/184`) | Thermal / SMU / GPU | `10.8.5 OFC (v2 RC1)` Status |
| :--- | :--- | :--- | :--- | :--- |
| **Power Mac G5 Quad (`PowerMac11,2`)** | `5.2.7f1`, `4c` (`2× PPC970MP`) | **`6,144 MB`** live (`Tier 2 >= 4.5 GB`); `8 GB` target | `SATN` + `LCS` (`PUMP_CONTROL_IDS=(6,7)`), `NV43` GeForce 6600 (`10de:0141`) live QE/CI | **Tier 1 — Primary Verified** |
| **G5 Quad as Dual-Core (`PowerMac11,2`, Card B disabled)** | `5.2.7f1`, `2c` (`Card A` only) | `Tier 1/2` dynamic via `hw.memsize` | Guard `sat@b2` absence (`SATN` Card B absent); LCS still active (`0,1,2..5,8`); keep `1.25 GHz` fail-safe; `ofc_card_affinity_balancer` adapts to `hw.ncpu=2` | **Tier 2 — Planned / Unverified** *(verify cold boot, SMU sensor enumeration, `hw.ncpu=2`, and `OFC-Net` `processCount=2`)* |
| **G5 Quad / DC as Single-Core Profile** | `5.2.7f1`, `1c` (inherited software profile) | Dynamic via `hw.memsize` | Inherits `PowerMac12,1` single-core tuning (`ofc_imac_g5_profile_tune.py`: `dom.ipc.processCount=1`, `browser.tabs.remote.autostart=false`) + guards `sat@b0`/`sat@b2` absence | **Tier 2 — Profile Inheritance / Unverified** *(use to cross-validate `PowerMac12,1` behavior before/alongside live iMac G5 10.8.5 test)* |
| **iMac G5 20" iSight (`PowerMac12,1`, `M33`)** | `5.2.6f1`, `1c` (`PPC970FX`) | `1.5–2.0 GB` (`Tier 0 < 2.5 GB`) | Air-cooled (`0=ODD,1=CPU,2=HDD`), **NO `SATN`**, I2C `"temperature"` key, onboard **`ATY,Aphrodite2` Radeon X600 XT (`RV380`)** | **Tier 2 — `10.5.8` live (`hd:3`); `10.8.5` sanity pending** *(guard `sat@b0`/`sat@b2` & Quad fan IDs!)* |
| **iMac G5 AGP (`PowerMac8,1`/`8,2`, `Q45`)** | `5.2.2f2`/`5.2.5f1`, `1c` (`PPC970FX`) | `Tier 0` | Schematics only, no `SATN` | **Tier 3 — Experimental / Untested** |
| **Power Mac G5 AGP (`PowerMac7,2`/`7,3`/`9,1`)** | `1–2c` (`PPC970`/`970FX`, AGP `8x`) | `Tier 1/2` dynamic | No `SATN`; `PowerMac7,3` LCS pumps (`#6/#7`) guarded in `ofc_thermal_guard.py`; AGP GPU kexts unverified | **Tier 3 — `UNTESTED`** *(staged in `OFC Tools/UNTESTED/`)* |
| **iMac G4 20" (`PowerMac6,3`)** | `PPC7447`/`7455` (`32-bit` only) | `<= 2 GB` | No `MSR[SF]`, `SLB`, `HTAB64`, or `DART` | **Toolkit Only — NO `10.8.5`** (`OFC-BIOS`/`OFC-Link`/`10.5.8`/ROM ripper) |

---

## 5. Whole-Team Feature Inclusion Concepts & Scope Votes

| Team Member | Top Pitches | RC1 Decision |
| :--- | :--- | :--- |
| **`7cbf21af`** (`OFC-BIOS v2.2.0` / Live Quad) | (1) 8-tab `OFC-BIOS v2.2.0` + `[F8] README` + `Shasta gpio@50→SMU` (`54/54` PASS); (2) fail-safe `ofc_thermal_guard.py` + `ofc_safe_reboot.py` (`8/8`); (3) `[F3]`-only poll + `UDP :4243` + `enet:telnet,<lip>`; (4) staged `nvme_disk` + `ofc_nv43_probe`; (5) post-RC1 automated `OFC-BIOS` installer | **(1)–(4) IN RC1** (w/ 3D parked, USB Disk Mgr skipped, `[F5]` locked, `[F6][N]` `[UNTESTED]`); **(5) post-RC1** |
| **`79feac85`** (Rust PPC32 / Cross-OS / Toolchain) | (1) Bundled TLS 1.3 + CLI pack (`/usr/local/ofc/`: `OpenSSL 3.6.5` AltiVec, `curl`, `nghttp2`, `git`, `OpenSSH`, `sqlite3`, `zstd`/`brotli`, `ffmpeg 6.1.2`); (2) C `com.ofc.memgovernor` (UBC `read()` only); (3) shared GCC `12.4.0` runtime + `w2c2` plugin slot | **Spec/bundle IN RC1 roadmap** (`OFC-Store` parked for RC2); defer `ppc64` multilib, `rustc_codegen_gcc`, Polaris/Kepler Metal, `mach_kernel` `F_FULLFSYNC` patch |
| **`f2dfba30`** (`OFC-Net` / `reroute64` / Local Crypto) | (1) `OFC-Net` final polish wave (`00-ofc-hardware-tier.js` in `browser/defaults/preferences/`, branding scrub, `AppleATDecoder.cpp` BE fix, clean 6 GB bench); (2) safe `reroute64` env (`X64_PCACHE_SYNC=1` removed across all sites, keep `REROUTE_CAREFUL=7`); (3) `ofc_tls_proxy_daemon.py` + 1-click Apple Services Endpoint Test | **(1)–(3) IN RC1 / `v2.27.0`** (`OFC-Store` parked for RC2); defer `reroute64` `SSE4`/`POPCNT`, `AuthKit`/Anisette, `rustc_codegen_gcc` to `v2.1`/`10.9.5+` |
| **`b68b9b41`** (Darwin ABI / `xnu-ml-ppc-kt` / GPU / Apple Services) | (1) Universal `PowerMac` auto-detect (`1c/2c/4c`, `sat@b0/b2` guards); (2) safe GPU kext matrix + `IONDRVSupport` fallback toggle in `[F2]`; (3) scoped TLS 1.3 proxy w/ pinned-domain bypass (`apsd`, `storeagent`, `gsa.apple.com`); (4) `OFC-Net` SQLite `PRAGMA synchronous=NORMAL` (avoid global `DYLD_INSERT_LIBRARIES`); (5) `[F2]` safe-boot diagnostic profile (`-v keepsyms=1`) | **(1)–(5) IN RC1 / `v2.27.0`**; defer `ATIRadeonX2000` port post-RC1 |

---

## 6. `OFC-Net` Final Wave (`v2.26.2` → `v2.27.0`) & Clean `6.0 GB` Rebenchmark Plan

1. **Fix benchmark harness noise FIRST (`tools/ofc_net_regression_bench.py`):**
   - Remove unconditional `-purgecaches` (line 252); add explicit `--cold-purge` A/B flag.
   - Scope `export MOZ_DUMP_AUDIO=1` (line 250) strictly to Suite A (preventing `.wav` storms across CNN/Reddit/YT).
   - Upgrade `get_procs()`, `len(contents)`, and `97R` thread aggregation for multi-content `e10s` processes.
2. **Capture clean `6.0 GB` baseline on existing `OFC-Net v2.26.2` (`W26.2`)** before applying `v2.27.0`.
3. **Final polish wave (`v2.27.0`):**
   - Generate **`Contents/Resources/browser/defaults/preferences/00-ofc-hardware-tier.js`** (`Z → A` load order per `Preferences.cpp:1054-1136` — NOT `99-` and NOT `defaults/pref/`!; obsolete `check_w17_binary_gate.py` retired).
   - Strip conflicting `user_pref()` overrides from `tools/ofc_net_prepare_clean_profile.sh`.
   - Set `browser.cache.disk.enable = false` on Tiers 1–2; pair Tier 0 `dom.ipc.processCount = 1` with `browser.tabs.remote.autostart = false`.
   - Add app-level SQLite `PRAGMA synchronous=NORMAL` + `PRAGMA temp_store=MEMORY` (attacks the measured `indexedDB 445` + `DOMStorage 156` `F_FULLFSYNC` stalls with zero kernel risk).
   - Complete branding scrub (`CFBundleExecutable` → `ofc-net`, remove stale `powerfox` binaries) and double-check `AppleATDecoder.cpp` BE endianness fix.
4. **Rebenchmark `v2.27.0` vs `v2.26.2` on `6.0 GB` Quad** (Suites A–E, `pageins`, `syscalls_unix`, RSS, `:4255/stream` 100s).

---

## 7. Apple Native Services Initial Pass (`iCloud`, `App Store`, `Apple ID`, `APNS`)

**Tool added:** [tools/test_apple_native_services.py](../devtools/target/test_apple_native_services.py) (`v2.0.0`, pure stdlib, `--dry-run` default, `--selftest` PASS).

| Service / Host | Port | `pf` Proxy Policy | Real Blocker Beyond Local TLS 1.3 | RC1 Status |
| :--- | :---: | :---: | :--- | :--- |
| **Software Update** (`swscan.apple.com`) | `443` | Allow TLS 1.3 proxy | None (public catalog) | **Candidate** (TLS 1.3 proxy or `ofc_sucatalog_server.py`) |
| **App Store Bag** (`init.itunes.apple.com`) | `443` | **Bypass** (pinned) | Local `CommerceKit` `mdSemaphore` deadlock **FIXED** (`ofc_appstore_fix v2.0.1` + `ofc_commerce_mdfix.dylib` in `root64` `CommerceKit` & `storeagent`); `System.keychain` `+33` modern roots | **Bag `HTTP 200` + deadlock fixed** ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)) |
| **App Store Auth/Buy** (`buy.itunes.apple.com`) | `443` | **Bypass** (pinned) | Upstream `Anisette` (`X-Apple-I-MD*`) + SAP/FairPlay + 2FA | **Blocked upstream** (local deadlock & TLS trust fixed) |
| **Apple ID GSA** (`gsa.apple.com`) | `443` | **Bypass** (pinned) | `SRP-6a` + `Anisette` + `AuthKit` (`10.12+`) | **Blocked upstream** (transport & root trust solved) |
| **iCloud Setup** (`setup.icloud.com`) | `443` | **Bypass** (pinned) | Stage-1 `rdar://11283627` **FIXED** + Stage-2 `AOSKit` missing `libnac.a` `SIGTRAP` **FIXED** (`ofc_icloud_pref_fix v2.0.1` + `ofc_aos_nac_shim.dylib`); use `<Password><6DigitCode>` / App-Specific Passwords | **Local crash fixed (`HTTP 200/401`)** ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)) |
| **APNS / Push** (`courier.push.apple.com`) | `5223` | **Bypass** (pinned) | Mutual client cert + pinned Apple Root | **Bypass `pf` required** |

> **Honest takeaway:** Our `OpenSSL 3.6.5` AltiVec TLS 1.3 proxy + `ofc_tls_local_ca.py` solves the **transport handshake** (not `AuthKit`/`Anisette`/`SRP-6a`/cert pinning). Never redirect pinned Apple auth/push domains through `pf :8443`. RC1 ships **`OFC-Store` Lite** (`ofc_catalog.json`) as the working native store and reserves `test_apple_native_services.py --live` for honest diagnostic logging.

---

## 8. GPU Driver Survey & Patch/Port Prep for `10.8.5 OFC (v2 RC1)`

**Tool added:** [tools/audit_gpu_kexts_10_8_5.py](../devtools/target/audit_gpu_kexts_10_8_5.py) (`v2.0.0`, pure stdlib, `--selftest` PASS, 11 cards indexed).  
**Key Architectural Fact (proven in live `post_reboot_10_8_5_diag.txt`):** `xnu-ml-ppc-kt` runs **native PowerPC kexts ONLY** (`NVDAResmanPPC`, `NVDANV40HAL`, `GeForcePPC`). It **cannot** load Intel `x86_64` Mountain Lion or Metal kexts via `reroute64`. Online research confirms no official/community Mountain Lion PPC GPU drivers exist — our real driver sources are **`10.5.8` Leopard PPC kexts** and early **`10.6` DP (`10A96` / `10A190`) PPC slices** (experimental only!).

| Card / Chipset | PCI ID | Bus | Native PPC Kext Stack | OF Boot ROM? | Acceleration Tier / Buy Advice |
| :--- | :---: | :---: | :--- | :---: | :--- |
| **NVIDIA GeForce 6600 (`NV43`)** | `10de:0141` | PCIe | `NVDAResmanPPC` + `NVDANV40HAL` + `GeForcePPC` | Yes (factory) | **Tier A — LIVE VERIFIED** (current baseline) |
| **ATI Radeon X600 XT (`RV380`, `Aphrodite2`)** | `1002:3e50` | PCIe (onboard) | `ATIRadeon9700` + `ATINDRV` | Yes (`PowerMac12,1`) | **Tier A — `10.5.8` live; `10.8.5` sanity pending** |
| **NVIDIA GeForce 7800 GT (`G70`)** | `10de:0091` | PCIe | `NVDAResmanPPC` + `NVDANV40HAL` + `GeForcePPC` | Mac/flashed FCode | **Tier A — Best low-risk NVIDIA upgrade** |
| **NVIDIA Quadro FX 4500 (`G70GL`, 512 MB)** | `10de:009d` | PCIe | `NVDAResmanPPC` + `NVDANV40HAL` + `GeForcePPC` | Mac/flashed FCode | **Tier A — Best NVIDIA VRAM upgrade (dual-slot + aux power!)** |
| **ATI Radeon X1900 G5 / XT (`R580`)** | `1002:7249` | PCIe | `ATIRadeonX1000` + `ATINDRV` + `ATIFramebuffer` | G5 Edition / flashed | **Tier A — TOP PICK for G5 Quad on native PPC kexts** *(verify `IOPCIMatch` `0x72491002` / `0x724b1002`)* |
| **ATI Radeon X1950 XTX (`R580+`)** | `1002:7240` | PCIe | `ATIRadeonX1000` (plist patch) | Flash or blind boot | **Tier B — Experimental `IOPCIMatch` patch** |
| **ATI Radeon HD 2600 XT (`RV630`)** | `1002:9588` | PCIe | `ATIRadeonX2000` (`10A96`/`10A190` PPC slice?) | **NO** (EFI only) | **Tier B/Exp — Post-RC1 research only** (KPI mismatch risk) |
| **NVIDIA GeForce 7300 GT (`G73`)** | `10de:0393` | PCIe | `NVDANV40HAL` (verify `IOPCIMatch`) | Flash/blind boot | **Tier B — Experimental** *(prefer FX 4500 / 7800 GT)* |
| **NVIDIA GeForce 8800 GT (`G92`/`NV50`)** | `10de:0611` | PCIe | `NVDANV50HAL` (`10A96`/`10A190` PPC slice?) | **NO** (EFI only) | **Tier B/Exp — Post-RC1** *(prefer 7800 GT / FX 4500)* |
| **AMD/ATI Radeon HD 4870 (`RV770`)** | `1002:9440` | PCIe | None proven for PPC | **NO** (EFI64 Mac Pro) | **Tier C — AVOID** |
| **AMD Radeon RX 480/580 (Polaris)** | `1002:67df` | PCIe | None (`x86_64` Metal only) | **NO** (UEFI only) | **Tier C — AVOID** (cannot break `10.14` Metal wall) |

### Safe Patch/Port Workflow (Once Card Arrives)
1. Generate prep checklist: `python tools/audit_gpu_kexts_10_8_5.py --pci-id 1002:7249`
2. Verify native `ppc` slice inside candidate `10.5.8`/`10A96` kext (`file` / `lipo -info`) and KPI library match against `xnu-ml-ppc-kt` (`Darwin 12.5.0`).
3. Back up original kexts to `/Library/OFC_Kext_Backups/` **before** touching any `Info.plist`.
4. Add `IOPCIMatch` token (`0xddddvvvv`), test with `[F2]` Safe Mode (`-v -x fn=1 keepsyms=1`) ready for instant `IONDRVSupport` fallback.

---

## 9. Build, Deploy & Test Plan

### Build
1. **Audit `OFC-BIOS v2.2.0` (must stay byte-exact `b8fba960...`):**
   - `python live_session/build_ofc_bios_v2_shell.py --selftest`
   - `python live_session/audit_ofc_bios_v2_suite.py --selftest`
   - `python live_session/audit_forth_stack_balance.py --selftest`
2. **Build clean community DMG (on OS X host with `ML-PPC-alpha-r3c.dmg`):**
   - Run `live_session/build_ofc_ml_10_8_5_community_dmg.py` (now correctly includes `install_ofc_link_local.py`!).
   - Verify SHA-256/MD5, zero hardcoded `192.168.10.*`, zero SSH keys, and `asr imagescan`.
   - *(Follow-up: recompile `tools/ofc_companion/OFCCompanion.m` natively on PPC Mac when bumping `CFBundleShortVersionString` from `1.1.2` → `2.0.0`.)*

### Deploy
1. **Partition & Restore:** `sudo asr restore --source OFC-ML-PPC-10.8.5-OFC2-RC1.dmg --target /Volumes/OFC-ML-10.8.5 --erase --noprompt` (keep `10.5.8` on `disk0s3` intact!).
2. **Stage `OFC-BIOS v2.2.0`:** via `live_session/stage_and_verify_ofc_bios_v2.py` (verify `8/8` SHA-256 hashes!).
3. **Thermal & NVRAM check:** ensure `/usr/local/ofc/ofc_thermal_guard.py` (`dd90ae27...`) is active; optional `sudo touch /tmp/ofc_lock_125ghz` during burn-in; confirm `boot-device = hd:N,\\:tbxi`, `load-size` & `aapl,debug-mb` absent, `use-nvramrc? = true`.
4. **Warm reboot safely:** `python tools/ofc_safe_reboot.py --target quad-g5 --execute` (waits for 2× `CPU <= 62.0 °C`).

### Test Matrix
1. **Quad `6.0 GB` (`PowerMac11,2`):** Boot `OFC-BIOS v2.2.0` (`depth=0`), verify physical USB HID feel + `[F1]` trace + `[F8]` README visual, boot `10.8.5`, run `test_apple_native_services.py --live`, run clean `OFC-Net v2.26.2` → `v2.27.0` rebenchmark, run `ofc_memgovernor` Phase 0–2 A/B (`zprint`, `vm_stat`, `*(0x001c1070)`).
2. **Quad Dual-Core (Card B disabled):** Verify `hw.ncpu=2`, `sat@b2` guard, thermal guard hysteresis, and `OFC-Net` `processCount=2`.
3. **Single-Core Profile + iMac G5 20" (`PowerMac12,1`):** Validate `ofc_imac_g5_profile_tune.py` (`processCount=1`, `remote.autostart=false`), `sat@b0/b2` guards, `ATY,Aphrodite2` (`ATIRadeon9700`), and I2C `"temperature"` sensor reads.
4. **Rollback:** Hold Option (or `[1]`) → `disk0s3` `10.5.8`; original kernel kept at `/mach_kernel.ofc_orig`; backup BIOS `*.bak_v213`.

---

## 10. Honest Known Issues & Unverified Items

- `OFC-BIOS v2.2.0` (`3fa5cdb6`): live re-test pending for flexible `hd:2..9` partition discovery, `BootX` fix, and `[F8] README` `swap→rot` right-pane overlap fix (`848fe7bd`). Physical USB HID feel and OF `5.2.7f1` `~60–70 ms` empty-loop IRQ quirk remain open for RC1 wave testing.
- Untested hardware/features: `[F5]` OC (locked), `[F6][N]` M.2 NVMe (`[UNTESTED]`), `[P]` USB mouse, `[V]`, live `:23`/`:22` handoffs, Dual-Core (Card B disabled), Single-Core G5 profile, `AGP G5` (`PowerMac7,2/7,3/9,1`, `[UNTESTED]`), and `PowerMac12,1` / `PowerMac8,1/8,2` on `10.8.5`.
- Parked / RC2 items: S/PDIF optical modem (`[O]`, parked), `OFC-Store` (parked for RC2), Bug Report & Patreon backends (stubbed for RC2). Legal docs (`LICENSE` MIT, `THIRD_PARTY_NOTICES.md`, `EULA.md`, `PRIVACY.md`) resolved per `docs/188_` and bundled in DMG payload.
- `OFC-Companion v2.0.0`: cross-compiled PPC32 tarball updated (`41,936 B`); live visual verification pending.
- `10.8.5 OFC (v2 RC1)` DMG (`12F45-OFC2-RC1`) builder + Desktop `OFC Tools` payload updated to **68 files** (all scripts/plists/legal docs/BIOS Forth modules + `223,646 B` Mozilla CA bundle + **`ofc_icloud_pref_fix.py v2.0.1`** / **`ofc_aos_nac_shim.dylib`** + **`ofc_appstore_fix.py v2.0.1`** / **`ofc_commerce_mdfix.dylib`** + **`ofc_keychain_certs.py v2.0.1`** strictly additive `+33` modern Root CAs -> `291` unique roots & `/etc/ssl/cert.pem` `118` certs + **`ofc_internet_accounts_fix.py v2.0.0`** native PPC32 `-fobjc-gc` `Mail`/`AddressBook`/`Notes` `.iaplugin` bundles for official App-Specific Password IMAPS/SMTP/CardDAV/CalDAV sync + `ofc_osx_sharing_fix.py` / `ofc_writeconfigd`, `0` lab IP leaks including hex `c0a80ac8`, `0` `X64_PCACHE_SYNC`). **Dossiers:** [195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md), [196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md), [197_](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md). **iCloud caveats:** Stage-3 `setup.icloud.com` returns empty `HTTP 401` (`AOSErrorDomain 5002`) without Intel `AppleSMC` `IOPower:/` attestation (`-44006`); use **Mail/Contacts/Calendar** via App-Specific Password (`account.apple.com`) on `10.8.5` PPC.
- Toolchain issues tracked in `docs/186_`: `g++ -gdwarf-2` `collect2` `Bus error: 10` (missing `dsymutil`), `cmake 3.31.3` dual-`libstdc++.6.dylib` malloc warnings, `ld` wrapper `-dynamiclib` check, `ld-97` `libLTO.dylib`.
