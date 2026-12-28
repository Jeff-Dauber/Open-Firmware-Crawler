# 106 — PowerFox Full-Stack Mach Debugger, Syscall, `MOZ_LOG`, and Dependency Trace (`www.cnn.com`)

- **Date:** 2026-12-21
- **Target:** `PowerMac11,2` (`4× PPC970MP` @ `2.50 GHz`, `4,608 MB` DDR2-533, `NV43`), `Mac OS X 10.8.5-OFC1` (`Darwin 12.5.0 RELEASE_PPC`)
- **Live Browser:** `PowerFox.app` `52.9.26.4.1` (`PID 25319` pre-relaunch → `PID 32426` relaunched, `fast_sw` preset, `ublock0.sqlite` `52,396,032 B` active)
- **Harness:** [ofc_deep_dependency_debugger.py](../../debug-suite/host/ofc_deep_dependency_debugger.py) (`--selftest` PASS; pure Python 2.6.1 `ctypes` Mach debugger staged at `/usr/local/ofc/ofc_mach_dep_probe.py`)
- **Captures:**
  - Idle/pre-relaunch snapshot: `captures/powerfox_cnn_trace/deep_dep_debug_20261221_185937/`
  - Full live `www.cnn.com` trace: `captures/powerfox_cnn_trace/deep_dep_debug_20261221_190047/`
- **Companion Dossiers:** [107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md](107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md) · [108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md](108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md) · [109_Where_We_Are_and_Master_Strategic_Decision_Roadmap.md](109_Where_We_Are_and_Master_Strategic_Decision_Roadmap.md)

---

## 1. Live Debugger Architecture (Replacing Missing `dtrace` / `gdb` / `lldb`)

Darwin 12 `xnu-ml-ppc-kt` omits DTrace (`DTrace device not available on system`) and ships without `gdb` or `lldb`. However, `/usr/lib/libSystem.B.dylib` exposes the full XNU Mach debugging surface directly to the built-in PPC32 Python `2.6.1` interpreter via `ctypes`:

- `task_for_pid()` — returned **`KERN_SUCCESS (0)` on all `7/7` target processes** (`powerfox`, `WindowServer`, `mDNSResponder`, `configd`, `securityd`, `fontd`, `coreaudiod`).
- `task_info(TASK_EVENTS_INFO)` — exact before/after deltas for `faults`, `pageins`, `cow_faults`, `messages_sent`, `messages_received`, `syscalls_mach`, `syscalls_unix`, and `csw`.
- `task_threads()` + `thread_info(THREAD_BASIC_INFO)` — ranks threads by `cpu_usage` and CPU time before pausing any thread.
- `thread_suspend()` → `thread_get_state(PPC_THREAD_STATE)` → `mach_vm_read_overwrite()` (`r1` Mach-O ABI stack backchain) → `thread_resume()` inside `try ... finally`.
- **Measured suspension safety:** Every single thread pause stayed well under the `5 ms` ceiling:
  - `powerfox` (`PID 32426`, `43` threads): max `hold_ms = 2.090 ms`
  - `WindowServer` (`PID 142`, `5` threads): max `hold_ms = 0.542 ms` (zero signals sent, `/private/var/tmp/ws-surfprobe` untouched)
  - `fontd` (`921`): `0.805 ms` · `configd` (`77`): `0.758 ms` · `coreaudiod` (`23621`): `0.663 ms` · `mDNSResponder` (`96`): `0.573 ms` · `securityd` (`95`): `0.469 ms`.

### First-Run Bug Fixed in Harness
- **Run 1 (`185937`)**: Relaunching `powerfox` under `su -l user` failed with `-bash: /private/var/tmp/ofc_deep_debug/pf_stdout.log: Permission denied` because the staging directory was `root`-owned `0755`. Fixed with `chmod 777` + pre-created `chown user:staff` `0666` log files, and added Gecko 52 `NSPR_LOG_MODULES` / `NSPR_LOG_FILE` alongside modern `MOZ_LOG` / `MOZ_LOG_FILE`.
- **Run 2 (`190047`)**: Relaunched `powerfox` `PID 32426` cleanly inside the Aqua Mach bootstrap session (`launchctl bsexec <WindowServer_PID>`), ran synchronized `fs_usage -w` (`8 s`), `sc_usage -E` (`4 s`), `tcpdump` (`en2` + `en0`), `sample 2s`, `vmmap -resident`, and `TASK_EVENTS_INFO` + `PPC_THREAD_STATE` capture with exit code `0`.

---

## 2. Multi-Process `TASK_EVENTS_INFO` Deltas (`deep_dep_debug_20261221_190047`)

Window: `~42.6 s` during cold relaunch of `PowerFox 26.4.1` loading `https://www.cnn.com` (`fast_sw` preset).

| Process | PID | Threads | `syscalls_mach` | `syscalls_unix` | `msg_sent` | `msg_recv` | `faults` | `pageins` | `csw` | `csw/s` | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `powerfox` | `32426` | `43` | (new PID) | — | — | — | — | — | — | — | Main + crypto cores saturated |
| `WindowServer` | `142` | `5→5` | `2,250` | `157` | `3,133` | `1,348` | `7,204` | `0` | `664` | `15.6` | Heavy software blit/faults (`34.5%–57.7%` CPU) |
| `fontd` | `921` | `2→2` | `882` | `1,016` | `165` | `141` | `272` | `0` | `445` | `10.4` | Launch-time font lookup spike (`TwemojiMozilla.ttf -2`) |
| `mDNSResponder` | `96` | `3→3` | `9` | `1,129` | `12` | `6` | `2` | `0` | `172` | `4.0` | Normal DNS servicing |
| `configd` | `77` | `7→7` | `468` | `130` | `347` | `160` | `63` | `0` | `103` | `2.4` | Normal network config checks |
| `coreaudiod` | `23621` | `3→3` | `6` | `8` | `6` | `3` | `2` | `0` | `6` | `0.1` | **Clean** — proves `HALDefaultDevice=0` fix holds |
| `securityd` | `95` | `2→2` | `0` | `0` | `0` | `0` | `0` | `0` | `0` | `0.0` | **Unused** — NSS runs in-process via `libfreebl3` |

*Compare pre-relaunch Run 1 (`185937`, `powerfox` idle at `60.3%` CPU, `WindowServer` at `57.7%` CPU):* `WindowServer` logged **`22,193` faults, `5,074` `msg_sent`, `2,294` `msg_recv`, `3,100` `syscalls_mach`, `754` `csw` (`27.2/s`)** — **3× higher fault pressure** once `www.cnn.com` finished rendering under `fast_sw`.

---

## 3. Live Symbolized PPC32 Mach Backchains (`LC_SYMTAB` Resolved)

Both hottest threads in `powerfox` (`PID 32426`) were caught red-handed at `~100%` core utilization using `thread_get_state(PPC_THREAD_STATE)` + `mach_vm_read_overwrite()` backchain walk, then resolved against on-target Mach-O `LC_SYMTAB`:

### A. `th[0]` — Main Thread (`cpu=1000`, `user=35.716s`, `sys=1.933s`, `hold=2.090ms`)
| Frame | Library + Offset | Resolved Symbol |
|---|---|---|
| PC (`srr0`) | `XUL +0x2afa280` | `nsStyleSides::operator==(nsStyleSides const&) const (+0x20)` |
| `#1` | `XUL +0x2afb184` | `nsStylePosition::CalcDifference(...) (+0x384)` |
| `#2` | `XUL +0x2b3a8d4` | `nsStyleContext::CalcStyleDifferenceInternal(...) (+0x3754)` |
| `#3` | `XUL +0x2ba3d38` | `mozilla::ElementRestyler::CaptureChange(...) (+0x38)` |
| `#4` | `XUL +0x2bd65a4` | `mozilla::ElementRestyler::RestyleSelf(...) (+0x804)` |

### B. `th[3]` — NSS / Crypto Thread (`cpu=982`, `user=16.469s`, `sys=0.195s`, `hold=1.973ms`)
| Frame | Library + Offset | Resolved Symbol |
|---|---|---|
| PC (`srr0`) | `libfreebl3.dylib +0x2f83c` | **`_fiat_secp384r1_mul (+0x167c)`** |
| `#1` | `libfreebl3.dylib +0x3a910` | `_var_smul_wnaf_two (+0x410)` |
| `#2` | `libfreebl3.dylib +0x3ac10` | `_point_mul_two_secp384r1_wrap.part.0 (+0x230)` |
| `#3` | `libfreebl3.dylib +0x24694` | `_ECPoints_mul (+0xb4)` |
| `#4` | `libfreebl3.dylib +0x1b008` | `_ec_points_mul (+0x1e8)` |
| `#5` | `libfreebl3.dylib +0x1cb6c` | `_ECDSA_VerifyDigest (+0x48c)` |
| `#6` | `libsoftokn3.dylib +0x1e410` | `_nsc_ECDSAVerifyStub (+0x30)` |

### C. `WindowServer` (`PID 142`, `max_hold_ms=0.542ms`)
- `th[0]` (`user=186.808s, sys=205.999s`): `libsystem_kernel.dylib+0xef08` ← `CoreGraphics+0x30c9b0` ← `CoreGraphics+0x30d270` ← `WindowServer+0xdf4` ← `libdyld.dylib+0x684`
- `th[4]` (`user=1.544s, sys=5.077s`): `libsystem_kernel.dylib+0xef08` ← `QuartzCore+0x132310` ← `QuartzCore+0x16ba30` ← `libsystem_c.dylib+0x15614`
- `th[2]`: `CoreFoundation+0xaa300` ← `CoreGraphics+0x375824` · `th[3]`: `libGLProgrammability.dylib+0x25b6c` · `th[1]`: `libdispatch.dylib+0x50b8`.

---

## 4. `sample` (2 s), `pf_stdout.txt`, `fs_usage`, `tcpdump`, `MOZ_LOG`, and Thermal Guard

### A. `/usr/bin/sample 32426 2` (`968` Main-Thread Samples)
- **`~65%+` of Main Thread is pre-Stylo single-threaded CSS & string churn** (`0` `avcodec` storm threads — `fast_sw` completely eliminated `libavcodec.61.dylib` contention):
  - `nsAString_internal::Assign`: **`109`** (`11.3%`)
  - `nsAString_internal::Finalize`: **`104`** (`10.7%`)
  - `mozilla::CSSVariableResolver::Resolve`: **`90`** (`9.3%`)
  - `nsCSSRuleUtils::SelectorMatches`: **`67`** (`6.9%`)
  - `nsTHashtable<nsStringHashKey>::s_HashKey`: **`55`** (`5.7%`)
  - `RuleHash::EnumerateAllRules`: **`50`** (`5.2%`)
  - `nsAttrValue::Contains`: **`40`** (`4.1%`)
  - `restGPRx` (`37`) + `saveGPR` (`27`): **`64`** (`6.6%` PPC32 callee-save register spill overhead)
  - `nsAttrAndChildArray::GetAttr`: **`30`** (`3.1%`)
  - `nsCSSRuleUtils::SelectorMatchesTree`: **`29`** (`3.0%`).

### B. `malloc` Zone Mismatch & Launch Logs
- **`pf_stdout.txt`:** `13` consecutive `powerfox(32426,0x8de1e4) malloc: *** error for object 0x28xxxx: pointer being freed was not allocated` errors + `GfxInfo::GetDeviceInfo: IOGLBundleName: GeForceFXGLDriverPPC` + `TwemojiMozilla.ttf` error `-2`.
- **`system.log` delta:** `vmmap` emitted `task_malloc_get_all_zones: error reading num_zones at 0` / `Can't get malloc zones` — independently corroborating the missing zone/jemalloc shim in `libmozglue.dylib`.
- **`/var/tmp/ws.err`:** Only `1` line (`96 B`): `Connection with distnoted server was invalidated`.

### C. `fs_usage -w` (`12,831` lines / `8 s`) & `tcpdump` & `MOZ_LOG`
- **`fs_usage -w`:** `sshd` (`4,679`) + `ioreg` (`1,950`) + `sh` (`1,171`) + `nvram` (`852`) + `sw_vers` (`486`) + `uptime` (`324`) = **`9,462 / 12,831` (`73.7%`) background SSH telemetry noise** from Mission Control polling! `powerfox` accounted for `1,919` events (top syscall: `powerfox:fcntl = 405`).
- **`tcpdump -ni en2`:** `251` packets (`197` TLS/443 packets all to Fastly `151.101.3.5`, `4` DNS, `0` HTTP/80, `0` RSTs). `en2` (`BCM4318`) linked at `54 Mbps` (`802.11g`, `MCS: -1`, `RSSI -47`, `noise -98`, `ch 7`).
- **`uBlock0`:** Confirmed installed and populated (`uBlock0@raymondhill.net.xpi` `4,205,089 B`, `ublock0.sqlite` `52,396,032 B`).
- **`MOZ_LOG` / `NSPR_LOG`:** Both `moz.log` and `nspr.log` remained `0` bytes during the release-build capture (only `3` header lines from `head`), indicating `PR_LOG` / `MOZ_LOG` HTTP tracing is compiled out or disabled in this release binary of `PowerFox 52.9.26.4.1`.

### D. Smoking-Gun Hardware Amplifier: **37-Second Thermal Sawtooth**
`/var/log/ofc_thermal_guard.log` (`21:49:24` → `22:01:33`, **40 transitions = 20 full throttle cycles in 12 minutes!**):
- **`22:00:56`:** `CPU high 83.34C >= 78.0C -> 1.25GHz (rc=0)` (during `www.cnn.com` launch)
- **`22:01:11`:** `CPU cooled 62.44C <= 63.0C -> 2.50GHz DPS (rc=0)`
- **`22:01:18`:** **`CPU high 89.03C >= 78.0C -> 1.25GHz (rc=0)`** (**+26.6 °C spike in `7` seconds!**)
- **Impact:** Continuous `PowerFox` (`60.3%`) + `WindowServer` (`57.7%`) = `118%` CPU triggers `ofc_thermal_guard.py` to slam **all 4 PPC970MP cores to `1.25 GHz` (50% clock)** roughly half of every minute — cutting single-threaded CSS, JS, and `_fiat_secp384r1_mul` throughput in half!

---

## 5. Why `www.cnn.com` Runs Poorly — Complete 6-Layer Root-Cause Ranking

| Rank | Bottleneck | Live Evidence | Fixability on `10.8.5` |
|---|---|---|---|
| **1** | **Thermal sawtooth (`2.50 ↔ 1.25 GHz`)** | `20` throttle cycles / `12 min`, peak `89.03 °C` (`+26.6 °C` in `7 s`) | **Hardware:** CPU A LCS pump/paste service |
| **2** | **Pre-Stylo single-threaded CSS + strings** | `~65%+` of `968` Main Thread samples (`CSSVariableResolver`, `ElementRestyler`, `nsAString`) | **Architectural:** Gecko 52 ceiling (`lite.cnn.com` / `Browservice`) |
| **3** | **Software `P-384` TLS ECDSA crypto** | `th[3]` pegged at `98.2%` (`16.469 s`) in `_fiat_secp384r1_mul` | **Moderate:** `libfreebl3` P-384 / TLS tuning or host proxy |
| **4** | **`fast_sw` → `WindowServer` software blit** | `WindowServer` `34.5%–57.7%` CPU, `22,193` faults / `27 s` | **Partial:** `10.8.5-OFC2` `_ws_sprobe` `blr` patch ([107_](107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md)) |
| **5** | **`libmozglue` missing zone/jemalloc shim** | `13` startup `pointer being freed was not allocated` + `vmmap num_zones=0` | **Horizon 3:** `sdk/ppc_native_pack/mozglue_shim` |
| **6** | **Mission Control SSH telemetry + `54 Mbps` Wi-Fi** | `73.7%` of `fs_usage` events (`9,462/12,831`), `en2` `802.11g` | **Easy:** Pause polling during benchmarks; route via `en0` |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Reusable Zero-`dtrace` Debugger Unlocked for All `10.8.5`–`10.13.6` PPC Work:** `ofc_deep_dependency_debugger.py` proves we can attach to **every live Mach task including `WindowServer`**, read `TASK_EVENTS_INFO` IPC/syscall/fault deltas, pause threads for **`< 2.1 ms`**, pull PPC32 register state + `r1` backchains, and symbolize frames via `LC_SYMTAB` using only built-in Python `2.6.1` `ctypes`.
2. **Closed the `PowerFox` Performance Investigation With Hard Proof:** `CoreAudio` (`0.1 csw/s`), `securityd` (`0.0 csw/s`), `mDNSResponder`, `configd`, and `libavcodec.61` are **NOT** the problem under `fast_sw`. The real culprits are **hardware thermal throttling (`2.50 ↔ 1.25 GHz`, `89.03 °C`)**, **Gecko 52 pre-Stylo CSS + string churn (`~65%+` Main Thread)**, **`_fiat_secp384r1_mul` software P-384 ECDSA (`98.2%` of a second core)**, and **`WindowServer` software blit pressure**.
3. **Confirms Strategic Pivot (`108_` & `109_`):** Do not waste weeks micro-tuning Gecko 52 for ad-heavy portals; freeze `10.8.5-OFC2`, consider `Browservice` over `1 Gbps` `en0` for modern JS-heavy sites, service CPU A LCS cooling, and advance to Horizon 2 (`reroute64` `SSE4`/`POPCNT`, `10.9.5`, `10.13.6` `chroot`).

---




