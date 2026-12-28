# `66_00` — `OFC Mountain Lion 10.8.5 (Build 12F45-OFC1)` Master Plan, Work Packages & Checkpoints

- **Date:** `2026-12-21`
- **Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, **`4.5 GB` / `4,608 MB` `DDR2-533`**, `GeForce 6600 PCIe`, `BCM5714 Dual GbE`, `1.92 TB` SATA SSD)
- **Custom Build Identity:** **`Mac OS X 10.8.5 (Build 12F45-OFC1)`** — Volume **`OFC-ML-10.8.5`** (`ProductVersion = "10.8.5"`, `ProductBuildVersion = "12F45-OFC1"` so `About This Mac`, `sw_vers`, CrashReporter, `/etc/motd`, `/etc/ofc-release.json`, `OFC-BIOS v2.1.2`, and **OFC Mission Control v2.3** clearly identify our build without breaking `10.8.5` version checks!)
- **Upstream Base:** `ML-PPC-alpha-r3c.dmg` (`5,559,524,227 B`, MD5 `efed58c0a627c48385cdab1b7de8a562`)
- **Rollback Guarantee:** `/dev/disk0s3` (`G5Quad`, Mac OS X `10.5.8` `9L31a`) and NVRAM `boot-device` remain **100% untouched**.

---

## 1. RAM Performance Analysis: Should We Remove the `2 × 256 MB Nanya` Sticks?

| Factor | `4.5 GB` (`2×256 MB Nanya` + `4×1 GB EDGE`) | `4.0 GB` (`4×1 GB EDGE` only) | Impact |
| :--- | :--- | :--- | :--- |
| **Bus Clock & Timings** | `PC2-4200U-444` (`266.67 MHz`, `CL4-4-4-12`) | `PC2-4200U-444` (`266.67 MHz`, `CL4-4-4-12`) | **`0%`** — all 10 `U4`-read timing SPD bytes match `0xFFF1273C` bit-for-bit |
| **Dual-Channel Width** | `128-bit` per pair (`Pair 0/1/2`) | `128-bit` per pair (`Pair 0/1`) | **`0%`** — `U4` (`CPC945`) pairs Top+Bottom into `128b` independently (`8.53 GB/s` peak) |
| **Rank / Interleaving / Load** | `Pair 0` = `1Rx16` (`4` banks, holds `mach_kernel`/`HTAB`); `6` DIMMs / `10` ranks | Uniform `2Rx8` (`8` bank sets/pair, cross-pair interleave); `4` DIMMs / `8` ranks | **`~2–5%`** possible edge in low-RAM random page-hit latency |
| **`reroute64` Headroom** | **`+4,166 MB`** above `441.58 MB` arena | `+3,654 MB` above `441.58 MB` arena | **`+512 MB`** extra headroom right now |

**Decision:** Keep **`4.5 GB`** installed for `10.8.5-OFC1` bring-up (`0` downtime, `+512 MB` headroom). Benchmark empirically later using `ofc_ppc_cross_os_bench.py`'s `U4` `STREAM` (`64 MB`) + random pointer-chase latency tests (`WP-3`)!

---

## 2. Eight Showstoppers & Bugs Caught Before First `10.8.5-OFC1` Boot

1. **Unverified `kxld` C++ Vtable/Symbol ABI on Kext Syncs:** Previous Phase 2 manifest (`48_`) planned to blindly copy `IONDRVSupport 1.7.3` over `ML-PPC` `IONDRVSupport 1.6` beneath `IOGraphicsFamily 2.3.7` and `IOPlatformPluginFamily 3.4.0a17` over `3.4.0a20` — `WP-1` resolves **every** `N_UNDF` symbol against `xnu-ml-ppc-kt` (`Darwin 12.5.0`) + parent families before copying a single kext!
2. **Stale Prebuilt Kext Cache:** `BootX` loads `Startup/Extensions.mkext` / `kernelcache` if present, silently ignoring patched `/System/Library/Extensions` — `step3_apply_ofc1_fixes.py` moves stale `Startup/*` caches aside so `10.8.5` builds a clean native `Darwin 12` cache.
3. **`AirPortBrcm43xx.kext` `kpi.unsupported=9.0.0` Panic:** Quarantined to `/Library/OFC_Quarantined_Kexts/` (native `BCM5714` Dual GbE `2.2.3b1` used instead).
4. **`reroute` `PPC970MP` `128 B` `dcbz` Cache-Line Trap & `CAREFUL` Mode:** Written to **both** `/usr/libexec/reroute/environment` (`.ofc_bak`) and comment-free `/etc/launchd.conf` (`REROUTE_GL_NO_DCBZ=1`, `REROUTE_CAREFUL=7`).
5. **G5 Sleep/Wake Freeze:** `com.ofc.nosleep.plist` enforces `pmset -a sleep 0 disksleep 0 displaysleep 0 autorestart 0` on boot.
6. **Zero-Touch First-Boot Networking & SSH:** `com.ofc.netssh.plist` configures `BCM5714` (`192.168.10.200/24`), ensures `/var/db/.AppleSetupDone`, enables `sshd` + `PermitRootLogin yes`, and copies `authorized_keys` **locally** from `disk0s3` (`10.5.8`) — zero keys ever committed to git.
7. **Speaker-Leak Optical Beacon:** Uses `'spdo'`-only `osx_boot_beacon_remote.py` (`refused_ispk_speaker_leak` guard, tag `OSX10.8.5-OFC1`).
8. **Hardcoded `hd:5` in `OFC-BIOS v2.1.1` & `admin`/`ofc` Default Mismatch:** `OFC-BIOS v2.1.2` (`WP-2`) dynamically probes `hd:4..7,\etc\ofc-release.json` to boot the exact `OFC-ML-10.8.5` slice, and `ofc_ml_10_8_5_ofc1_provisioner.py` defaults to `admin@192.168.10.200` + `SSH_LEGACY_OPTS` and verifies `/dev/disk0sN` dynamically (never hardcoding `s5` blindly).

---

## 3. Parallel Work Packages & Strict File Ownership (Zero Collisions)

| WP | Subagent | Exclusive Ownership | Deliverable Dossier |
| :--- | :--- | :--- | :--- |
| **`WP-MC`** | Mission Control Engineer (`4f539ad5`) | `live_session/live_of_window.py`, `live_session/ofc_headless_netboot.py`, `live_session/ofc_supervisor.py`, `Launch_OFC_Mission_Control.bat`, Desktop `.lnk` | `66_OFC_Mission_Control_v2_3_SelfContained_Supervisor_and_10_8_Telemetry.md` |
| **`WP-1`** | Worker 1 (`9ae1bad2`, Helium) | `live_session/audit_ml_ppc_kxld_abi_and_boot_blockers.py`, `captures/ml_ppc_10_8_5_dissection/*` | `67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md` |
| **`WP-2`** | Worker 2 (`5bc72262`, Helium) | `live_session/ofc_ml_10_8_5_ofc1_provisioner.py`, `captures/ml_ppc_ofc1_build/*`, `live_session/build_ofc_bios_v2_shell.py` | `68_OFC_ML_10_8_5_OFC1_Provisioner_and_BIOS_v2_1_2_DynamicBoot.md` |
| **`WP-3`** | Worker 3 (`e0549a52`, Helium) | `live_session/ofc_ppc_cross_os_bench.py`, `live_session/audit_ml_10_8_5_ofc1_suite.py`, `captures/benchmarks/*` | `69_OFC_CrossOS_PPC970MP_Benchmark_Suite_and_10_8_5_Audit.md` |

---

## 4. Checkpoints (`CP-0..CP-5`)

- **`CP-0`:** Live `disk0` pre-flight probe (`resizeVolume limits`, `pdisk -dump`, `gcc` check), frozen plan `66_00_`, parallel launch of all 4 agents.
- **`CP-1`:** Review all 4 deliverables, hold workers, plug Worker 1's exact `kxld`-verified kext list into Worker 2's `kext_sync_plan.json`, pass `100%` `--selftest` gates across all suites.
- **`CP-2`:** Run live `10.5.8` (`4.5 GB`) baseline benchmark (`bench_osx_10_5_8_45gb_baseline.json`) and stage `OFC-BIOS v2.1.2` (`13/13` SHA-256 on `/`).
- **`CP-3`:** Provision `64 GiB` `OFC-ML-10.8.5` (`Build 12F45-OFC1`) non-destructively while verifying `disk0s3` (`10.5.8`) & NVRAM `boot-device` remain untouched.
- **`CP-4`:** Boot **`12F45-OFC1`** via `OFC-BIOS v2.1.2` key `[2]`, capture `[F2] Boot` VRAM screenshot, confirm `SSH :22`, `sw_vers`, `Darwin 12.5.0`, `hw.memsize=4831838208`, `pmset`, and **Mission Control v2.3** dynamic `10.8.5 [12F45-OFC1]` detection!
- **`CP-5`:** Run live `10.8.5-OFC1` benchmark (exact same `ppc` Mach-O binary + `reroute`/`reroute64`), emit comparison dossier `70_`, update `State.md` & `README.md`, verify `0` secrets, and push to GitLab `origin/main`.
