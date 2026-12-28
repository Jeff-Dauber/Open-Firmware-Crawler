# 189 — `10.8.5 OFC (v2 RC1)` On-Target Search Party, Incident RCA, Binary Recovery & Live Dogfood Report

**Date:** `2026-12-25`  
**Target:** `PowerMac11,2` (G5 Quad, `192.168.10.200`, `6144 MB` RAM, `OFC-BIOS v2.2.0`)  
**Status:** **RECOVERED — `15/15` Binaries SHA-256 Verified · Dogfood Suite `8/10 PASS` (`2` honest toolchain limitations) · Read-Only Forensic Sweep Complete**  
**Dogfood Report:** `captures/rc1_live_dogfood_report.json` (`v2.0.0`, `0` secret leaks, `cleanup_ok=true`, `thermal_aborted=false`)  
**Staged Recovery Bundle (retained pending sign-off):** `captures/rc1_binary_recovery/restore_15_bins.tar` (`39,966,720 B`, `13` validated binaries + `2` on-target fallbacks; manifest at `captures/rc1_binary_recovery/manifest.json`)  
**Related:** [186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md](186_OFC_v2_RC1_Burndown_Tracker_and_Changelist.md) · `188_OFC_v2_Open_Decisions_Hold_Sheet.md`

---

## 1. Executive Summary

- **Incident recovery complete:** After the hard restart (`AppleSMU -- shutdown cause = 3`, booted `13:08:14 EST` with `/tmp/ofc_lock_125ghz` keeping `CPU A0` cool at `~50–55 °C`), all **`15/15`** truncated binaries were restored atomically via stdin pipe (`tar -C / -xpf -` + two on-target copies), verified `0755` and SHA-256 exact against `manifest.json`, `/var/root/MISSING` was removed, and `find` confirmed **zero** unexpected truncated files remain.
- **Live services healthy:** `OFC-Companion v2.0.0` (`:4250/status`) reports `mc_link_mode: "2-way"`, `mc_rtt_ms: 4` (ranging `2..4 ms`), `ram_mb: 6144`, `ofc_bios_version: "OFC-BIOS v2.2.0"`, `thermal_guard_running: true`, `cpu_temp_c: 49.6` (`PID 118` `ofc_thermal_guard.py` running; `CPU A0=47.45 °C`, `CPU A1=45.77 °C`, `CPU B0=33.34 °C`, `CPU B1=33.72 °C`, `CPU A PUMP=3594 RPM`, `CPU B PUMP=0 RPM` expected single-tach).
- **Automated dogfood suite (`tools/run_rc1_live_dogfood_suite.py`):** First live run post-restore returned `5/10 PASS` due to **5 harness/env bugs** (most critically `/opt/local/bin/ld -> ld-97` shadowing `/usr/local/bin/ld` wrapper!). A sixth harness bug was fixed during review: `01_gdb_967` compiled `-gdwarf-2` single-step (deleting the temp `.o` file Darwin `gdb-967` reads via `N_OSO`); switching to `gcc -c -gdwarf-2` + link (keeping `.o`, matching Make/CMake/Ninja) turned **`dwarf2_ok: true`** with **zero** assertions weakened (`--selftest`: `46 passed, 0 failed`). Live run returned **`8/10 PASS, 2 FAIL`** with **`0` secret leaks** and `cleanup_ok=true`. The two remaining `[FAIL]` checks reflect **real toolchain limitations** documented in §4 (`gdb-967` `-gstabs` offset-`0x0` `N_SLINE` relocation bug in GCC 10.5.0 + `ld64`/`ld-97`, and `radare2 5.9.8` decode-only PPC plugins without `vasm`).
- **Held cleanup items:** Because the unmodified dogfood suite is `8/10` (not `10/10`) and `ofc_thermal_guard.py` still forks `ioreg`, **`/tmp/ofc_lock_125ghz`** and **`captures/rc1_binary_recovery/`** were **retained** pending user decision. All `docs/188_` held items were respected (zero reboots, zero `--flip-boot`, zero edits to `OFC-Net/platform`, `captures/gdb_apple1824_ppc32_fixed` untouched, zero remote pushes).

---

## 2. Incident & `CHECKSTOP` / Hard-Restart RCA

### A. Primary Root Causes (`2026-12-25`)
1. **15-Binary Truncation (`11:44:09 EST`):** A worker passed `echo "$t -> ${p:-MISSING}"` through Windows PowerShell 5.1 to `ssh.exe`. PowerShell stripped the inner quotes, so remote `sh` executed `echo $t - > ${p:-MISSING}`, truncating 15 binaries in `$PATH` and creating `/var/root/MISSING`.
   - **Mandatory rule:** All remote SSH commands from Windows **must** pipe scripts over stdin to `ssh ... root@192.168.10.200 "sh -s"` via `subprocess.run(..., input=script_bytes)` — **never** pass shell metacharacters on a PowerShell 5.1 `ssh.exe` command line.
2. **Process-Table (`maxproc` / `fork()`) Exhaustion + SSH `:22` Flood (`11:40`–`11:45 EST`):**
   - `/var/log/system.log` confirms **`Dec 25 11:44:06 localhost kernel[0]: proc: table is full`** repeating **`11` times** through `11:45:20`, followed by **`16`** `vmmap` errors (`task_malloc_get_all_zones`) through `11:45:22`.
   - Between `11:40` and `11:44`, `sshd` logged **`22–35` `Accepted publickey` and `21–24` `Did not receive identification string` entries per minute** from `192.168.10.100` (local Mission Control `_probe_ssh_banner()` and `_refresh_ops_deck_async()` bugs in `live_session/live_of_window.py`, both patched prior to this run; `--selftest` passes).
   - After two `KernelEventAgent[106]: tid 00000000 received event(s) VQ_FLAG0400 (1024)` entries at `11:45:51`, `system.log` recorded no entries until reboot at `13:08:14`, and `ofc_thermal_guard.log` recorded no CPU temp transitions after `11:45:25` — matching complete `fork()` exhaustion across `sshd`, Apple-menu warm Restart, `OFCCompanion`'s `popen()` probes (`tools/ofc_companion/OFCCompanion.m:162,171`), and `ofc_thermal_guard.py`.
3. **Why `ofc_thermal_guard.py` Was Blinded (RC2 Design Fix Required):**
   - In `ofc_thermal_guard.py`, `set_air_fan_targets()` and `IOPMSetAggressiveness()` already use **in-process `ctypes` `IOKit`/`CoreFoundation`** — which is why `ofc_thermal_guard.log` kept emitting `AIR_FANS frac=1.00 applied=2` every ~65s right through `13:06:09` even while the process table was wedged!
   - **However**, `read_max_cpu_c()` (live target `/usr/local/ofc/ofc_thermal_guard.py:266`, SHA-256 `dd90ae27...`, `16,804 B`; local repo `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py:322`, SHA-256 `1e765b1d...`) still calls `subprocess.Popen(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"])` (**`fork()`!**). When `fork()` fails and `temp_c` is `None`, the fan loop boosts air fans to `100%` (target line `324` / local line `385`), **but `elif temp_c is not None:` (target line `346` / local line `408`) does NOT assert `VAL_REDUCED` (`1.25 GHz`)!**
   - **Note:** Live `/usr/local/ofc/ofc_thermal_guard.py` (`Dec 24 17:55`, `dd90ae27...`) is also **older** than local `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py` (`1e765b1d...`, which adds aftermarket cooling override).
   - **RC2 Recommendation:** Replace `read_max_cpu_c()` with an in-process `ctypes` `IOKit` `IOServiceMatching("IOHWSensor")` reader (zero `fork()`/`exec()`), sync the updated local guard to target, AND fail-safe to `VAL_REDUCED` (`1.25 GHz`) after consecutive `temp_c is None` samples so a `maxproc` / `fork()` exhaustion can never blind thermal throttling or allow a `CHECKSTOP` during a wedged shutdown.

### B. Boot, Shutdown, Diagnostic & OFC Log Nuggets
| Log / Path | Finding |
| :--- | :--- |
| `/var/log/system.log` | Previous boot `BOOT_TIME 1798205202` (`08:26:42`). Hard restart boot `BOOT_TIME 1798222094` (`13:08:14`), **`AppleSMU -- shutdown cause = 3`** (forced power-off/restart). `jnl: replay_journal` replayed `4326400..5350400`; `hfs: Removed 4 orphaned / unlinked files and 880 directories`. |
| `/var/log/system.log` (`13:08:29`) | One-time `sshd[167]: Invalid user admin from 192.168.10.100` immediately after boot; subsequent logins cleanly `Accepted publickey for root`. |
| `/Library/Logs/DiagnosticReports/` | **Empty** (`0` crash/panic reports); `/Library/Logs/PanicReporter/`, `/Users/*/Library/Logs/DiagnosticReports/`, `/var/root/Library/Logs/DiagnosticReports/` absent. |
| `/var/log/ofc_thermal_guard.log` | `11:22–11:45`: active throttling worked (`80.05–89.61 °C` -> `1.25 GHz` -> cooled `61.12–63.92 °C`). After `11:45:25`, only `AIR_FANS frac=1.00 applied=2` logged until reboot (`13:08:24 STARTUP hold 1.25GHz fail-safe`). Note `IOHWControl` `current-value` RPMs remained identical per boot (`#5:3201`, `#1:3008`, etc. on boot 1; `#5:3197`, `#1:2997`, etc. on boot 2 — classic PowerMac11,2 cached tach behavior). |
| `/var/log/ofc_amp_accel.log` | Historical `error: [Errno 32] Broken pipe` sending `502 Bad Gateway` in `ofc_amp_browser_accel.py:321`. |
| `/var/log/ofc_firstboot.log` | Repeated across boots: `delete net default: gateway 192.168.10.100`, `bind(): Address already in use`, `com.openssh.sshd: Already loaded`. |
| `/var/log/ofc_card_affinity.log` | `0 B` (empty). |
| `/usr/libexec/reroute/environment` | **CLEAN** (`115 B`, `REROUTE_CSD=1`, `REROUTE_CAREFUL=7`, `REROUTE_GL_NO_DCBZ=1`, `CI_DEFAULT_OPENCL_USAGE=0`, `0` `X64_PCACHE_SYNC`). `.bak_rc1` (`133 B`, contains `X64_PCACHE_SYNC=1`) and `.ofc_bak` (`68 B`) intact. `/var/db/reroute64.conf` absent. |
| `/etc/launchd.conf` | **Leftover found:** line `3` still has `setenv X64_PCACHE_SYNC 1` (inert for `reroute64`, which reads `/var/db/reroute64.conf`, but scrub in RC2). |

---

## 3. `15/15` Verified Binary Restoration Table

Restored from `captures/rc1_binary_recovery/restore_15_bins.tar` (`13` USTAR entries) plus `2` on-target copies (`/usr/bin/lipo` -> `/opt/local/bin/lipo`, `/opt/local/bin/otool-classic` -> `/opt/local/bin/llvm-otool`). All verified via target Python 2.6 `hashlib.sha256`, `0755` permissions, and Mach-O/script headers. `/var/root/MISSING` deleted.

| # | Target Path | Size (B) | Mode | Header / Kind | SHA-256 (Verified Live) | Match |
| :---: | :--- | ---: | :---: | :--- | :--- | :---: |
| 1 | `/opt/ofc_ports/bin/cmake` | `17,823,048` | `0755` | `macho32_be(cpu=0x12)` | `9220661bf35dec0096d72f1922ac70231409aec16884da80525ab4793d7070d2` | EXACT |
| 2 | `/opt/ofc_ports/bin/gdb` | `3,712,864` | `0755` | `macho32_be(cpu=0x12)` | `3a89b36d131a5b09451d7aedebac5a873c15c3d865486b67b8e340b8972e3093` | EXACT |
| 3 | `/opt/local/bin/ld-97` | `3,134,560` | `0755` | `macho32_be(cpu=0x12)` | `5f32303c7f538579ecbec12a6dea922e4fef8988b988bd437da0d94e6b156034` | EXACT |
| 4 | `/opt/ofc_ports/bin/curl` | `860,140` | `0755` | `macho32_be(cpu=0x12)` | `bed951c1ac629f82b45664818836afd096a0d646ec233d58376cea8fffa64d7d` | EXACT |
| 5 | `/opt/ofc_ports/bin/ffmpeg` | `12,769,068` | `0755` | `macho32_be(cpu=0x12)` | `2cb042cd637abec3c931f2336ba89daf37d3a3cba2f48c0f388b5f27283f7e21` | EXACT |
| 6 | `/opt/ofc_ports/bin/rabin2` | `8,640` | `0755` | `macho32_be(cpu=0x12)` | `2fabc8c4ec4a0b2c13053e83cf04cf494b525582e5e168a957e35098ccab261a` | EXACT |
| 7 | `/opt/ofc_ports/bin/radare2` | `9,004` | `0755` | `macho32_be(cpu=0x12)` | `fd9ca470edc2b97eeae202d5f53c298f1217859206992e80b5b02a1d8584d34d` | EXACT |
| 8 | `/opt/ofc_ports/bin/rafind2` | `8,516` | `0755` | `macho32_be(cpu=0x12)` | `d93cebbd6031f58dff89b3d96cb0603561ed38434d5ced758fe180ade833b1c7` | EXACT |
| 9 | `/usr/bin/defaults` | `106,848` | `0755` | `fat(narch=3)` | `99a282565e436854939b92d8092c664441c06681299fa8d613178cfeb148f516` | EXACT |
| 10 | `/usr/bin/file` | `154,560` | `0755` | `macho32_be(cpu=0x12)` | `884c7bfc23ddf0de07a3361c20fc94ced65c2a83459602f0e1c090b376773a0c` | EXACT |
| 11 | `/usr/bin/openssl` | `1,289,712` | `0755` | `fat(narch=3)` | `ba8473dc1fcadb9f84147144a513d7c728dc8eebd8aa7328c95053e791f4af98` | EXACT |
| 12 | `/usr/bin/plutil` | `71,648` | `0755` | `fat(narch=3)` | `8ab819467954eaea855e12e4d94d24443d1b38a713417b729484619e29b8a568` | EXACT |
| 13 | `/usr/bin/shasum` | `807` | `0755` | `script(#!/usr/bin/perl)` | `690e462f1caed1b2ccd07f0ecd4aeb554d5f04fd57afc6f0b984a605d3c32e29` | EXACT |
| 14 | `/opt/local/bin/lipo` | `72,320` | `0755` | `macho32_be(cpu=0x12)` | `33361510bdf1fe837bef93caeeb8f1e5b176146edb19a148c4af579efcbff9ee` | EXACT (copy of `/usr/bin/lipo`) |
| 15 | `/opt/local/bin/llvm-otool` | `764,436` | `0755` | `macho32_be(cpu=0x12)` | `fb46968ba5e70d8fa143df44e52ba71505922fb038a6cc5c6cd82fb5019e6b9b` | EXACT (copy of `/opt/local/bin/otool-classic`) |

- **`shasum` check:** Both `/usr/bin/shasum5.10.0` (`7,686 B`) **and** the restored `/usr/bin/shasum` dispatcher (`807 B`) executed cleanly and returned `99a28256...` for `/usr/bin/defaults`.
- **Truncated-file sweep (`find /bin /sbin /usr/bin /usr/sbin /usr/libexec /usr/local /opt -type f -size -100c -mtime -1`):** **Zero** unexpected truncated files remain. Only `/usr/local/bin/as` (`49 B` wrapper), `/usr/local/bin/yt-dlp` (`68 B` wrapper), and CMake 3.31 module/template files under `/opt/ofc_ports/share/cmake-3.31/` matched.

---

## 4. Live Dogfood Suite Results (`tools/run_rc1_live_dogfood_suite.py`)

### Harness Fixes Applied (No Assertions Weakened)
Initial live run scored `5/10 PASS` because `v2.0.0` had never completed a live run before the outage. Six genuine harness/environment bugs were fixed in `tools/run_rc1_live_dogfood_suite.py` (`--selftest`: **`46 passed, 0 failed`**):
1. **`REMOTE_PATH_EXPORT`:** Moved `/usr/local/bin` **before** `/opt/local/bin` so `gcc`/`g++`/`cmake` invoke the fixed `/usr/local/bin/ld` (`darwin-xtools` Python wrapper) instead of bare `/opt/local/bin/ld -> ld-97` (which segfaults with `Undefined symbols: start`).
2. **`01_gdb_967`:** Added `< /dev/null` on both `gdb` calls (preventing `gdb` from consuming the `sh -s` stdin pipe), matched `6.3.50.20050815-cvs` in `is_gdb_967`, and compiled `-gdwarf-2` via `gcc -c -gdwarf-2 -O0` + link so the `.o` file (which Darwin `gdb-967` reads via `N_OSO` when no `.dSYM` exists) is retained — **turning `dwarf2_ok: true` with all 6 strict assertions intact**.
3. **`02_gcc_cxx_cmake_ninja`:** Filtered out `enabling abort() on bad malloc or free` startup banners when capturing `--version` line 1 (still running all builds under `MallocErrorAbort=1` and scanning for real malloc corruption warnings).
4. **`04_tls_toolchain_stack`:** Exported `CURL_CA_BUNDLE=/opt/local/share/curl/curl-ca-bundle.crt` (`185,838 B`; default `/etc/ssl/cert.pem` is `8,198 B` and `/opt/ofc_ports/share/curl/curl-ca-bundle.crt` does not exist).
5. **`05_media_codec_roundtrip`:** Moved `-fflags +bitexact -flags:a +bitexact -map_metadata -1` **after** `-i` (required by `ffmpeg 6.1.2`; previously failed with `RC=234`).

### Live Run Summary (`captures/rc1_live_dogfood_report.json` — `8/10 PASS, 2 FAIL, 0 SKIP`, `0` secret leaks)

| Check | Status | Time | Key Evidence / Notes |
| :--- | :---: | ---: | :--- |
| `01_gdb_967` | **FAIL** *(partial: DWARF-2 PASS, STABS offset-`0x0` bug)* | `6.79s` | `GNU gdb 6.3.50.20050815-cvs` (`is_gdb_967=True`). **`-gdwarf-2` (`gcc -c` keeping `.o`): PASS** (`Breakpoint 1, add_vals (a=3, b=4) at dbg_test.c:4`, `bt 2`, `pc`/`lr`/`r1`/`r3=3`, `set variable x = 42`, `RESULT=42` — no `.dSYM` / `dsymutil` needed! Default `gcc -c -g` also PASS). **`-gstabs`: FAIL on first function at `.o` offset `0x0`** — both `ld64-253.9` and `ld-97` leave `N_SLINE` entries unrelocated (`0x0..0x28`) **only** for the first function placed at offset `0x0` when GCC 10.5.0 emits `N_SLINE` before `N_FUN`. Subsequent functions (`main` line 7 at `0x1efc`, or `add_vals` when preceded by a dummy function -> `Breakpoint 1 at 0x1ecc`, `RESULT=42`) relocate and hit cleanly, as does `break *<symtab_addr>`. |
| `02_gcc_cxx_cmake_ninja` | **PASS** | `16.05s` | `gcc 10.5.0`, `g++ 10.5.0`, `cmake 3.31.3`, `ninja 1.12.1`. All 5 builds (`-gdwarf-2`, `-gstabs`, `-dynamiclib`, C++11, CMake+Ninja) passed under `MallocErrorAbort=1` with **`malloc_warnings=0`**. |
| `03_radare2` | **FAIL** *(real limit)* | `2.34s` | `radare2 5.9.8 @ darwin-ppc-32`, `rabin2 -I` (`ppc`/`mach0`), `rafind2` (`0x4`), and `rasm2 -a ppc -b 32 -e -d` disassembly (`nop`, `blr`) all **PASS**. `rasm2` PPC *assembly* fails (`Cannot assemble`) because `rasm2 -L` shows both `ppc` (Capstone) and `ppc.gnu` are **`_de`** (decode/emulate only; install `vasm` via `r2pm -ci vasm` for assembly). |
| `04_tls_toolchain_stack` | **PASS** | `6.12s` | `curl 8.11.1` `HTTP=200 VERIFY=0` (`TLSv1.3 / TLS_AES_128_GCM_SHA256 / x25519 / id-ecPublicKey`), `OpenSSL 3.6.5` AES-256-CBC roundtrip, `Python 3.12.16` stdlib, `sqlite3 3.55.0`, `git 2.47.1`. |
| `05_media_codec_roundtrip` | **PASS** | `7.16s` | `ffmpeg 6.1.2` + `ffprobe 6.1.2` encode/probe/decode, `flac 1.4.3` bit-exact WAV **and** PCM SHA-256 match, `zstd 1.5.6` SHA-256 match. |
| `06_ofc_companion` | **PASS** | `0.02s` | `v2.0.0`, `mc_link_mode="2-way"`, `mc_rtt_ms=4`, `ram_mb=6144`, `OFC-BIOS v2.2.0`, `thermal_guard_running=true`, `cpu_temp_c=49.6`, `hb_seq=186`. |
| `07_thermal_guard_and_sensors` | **PASS** | `0.88s` | `guard_pids=[118]`, `CPU A0=47.45 °C`, `CPU A1=45.77 °C`, `CPU B0=33.34 °C`, `CPU B1=33.72 °C`, `CPU A PUMP=3594 RPM`, `CPU B PUMP=0 RPM` (`single_tach_expected_0rpm_cpu_b_cool`), all 7 air fans ~`3000–4500 RPM`. |
| `08_vault_and_forth_parity` | **PASS** | `1.55s` | `/ofc_dumps.vault` `OFCV v1`, `16,777,216 B`, `8` slots, `nonce=0xB41F3DEC`, `crc32=0x7A3B1167` valid; **`19/19`** Forth SHA-256 parity. |
| `09_reroute_environment` | **PASS** | `0.71s` | `x64_pcache_sync=0`, required keys match, `.bak_rc1` intact. |
| `10_uplink_native_bundle` | **PASS** | `1.39s` | `2` PPC32 Mach-O binaries, `wine=0`, `x11=0`, `unbundled=0`, `missing_rel=0`. |

*(Also note UX trap for RC2: `/opt/local/bin/ld` still points to `ld-97`, so any interactive shell with `/opt/local/bin` ahead of `/usr/local/bin` hits `ld` segfault on `gcc` links; and `CURL_CA_BUNDLE=/opt/local/share/curl/curl-ca-bundle.crt` should be set globally in target `/etc/profile` or symlinked to `/opt/ofc_ports/share/curl/curl-ca-bundle.crt`.)*

### Update `2026-12-26` — Dogfood Suite `v2.2.0` (`14/16 PASS, 2 XFAIL_KNOWN, 0 FAIL, 0 SKIP`)
Extended `tools/run_rc1_live_dogfood_suite.py` to `v2.2.0` (`--selftest`: **`53 passed, 0 failed`**; live report `captures/rc1_live_dogfood_report.json`, `cleanup_ok=True`, `thermal_aborted=False`):
- **`11_yt_bridge_health` (`PASS`, `0.51s`):** `ytdlp_ok=True`, `ver=2026.12.12`, `fallback=0`.
- **`12_companion_doctor` (`PASS`, `0.78s`):** `OFC-Companion v2.1.1`, `temp=79.2C` vs `ioreg=79.19C`.
- **`13_onlink_gate_py27_py3` (`PASS`, `0.88s`):** `py27=True`, `py312=True`.
- **`14_sharing_writeconfig` (`PASS`, `0.73s`):** `loaded=True`, `mach=True`, `ppc_rd=True`, `ssh=True` ([196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)).
- **`15_icloud_signin_xpc_gate` (`PASS`, `1.05s`):** `ok=True`, `val_disabled=True`, `nac_shim=True`, `helper_nac=True`, `http=200` ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md)).
- **`16_appstore_and_keychain_ca` (`PASS`, `2.37s`):** `appstore_ok=True`, `ck=True`, `sa=True`, `bag_http=200`, `roots=258`, `sys_kc=38`, `missing=0` ([195_](195_OSX_10_8_5_PPC_iCloud_AOSKit_NAC_and_AppStore_CommerceKit_Dossier.md), [196_](196_OSX_10_8_5_PPC_Sharing_Writeconfig_ARD_and_Keychain_CA_Dossier.md)).
- **`17_internet_accounts_and_icloud_dav_tls` (`PASS`, `11.53s`, `v2.3.0` -> `15/17 PASS, 0 FAIL`):** `ok=True`, `pcls=True` (`5/5`), `imaps=True`, `smtp=True`, `carddav=True`, `caldav=True` ([197_](197_OSX_10_8_5_PPC_InternetAccounts_IMAP_CalDAV_CardDAV_and_Local_LLM_Eval_Dossier.md)).
- `01_gdb_967` and `03_radare2` are classified `XFAIL_KNOWN` (`-gdwarf-2` PASS; `rabin2`/`rafind2`/`rasm2 -d` PASS).

---

## 5. Complete Target Read-Only Forensic Inventory

| Item | Live State on `192.168.10.200` | RC2 / Notes |
| :--- | :--- | :--- |
| **`OFC-Companion.app`** | `/Applications/OFC-Companion.app/Contents/MacOS/OFCCompanion`: `42,028 B`, SHA-256 **`f22db23d780dfb084d28b38ce8808be1000e7fa65f086e85741a605765db9878`** (**EXACT match** vs local `tools/ofc_companion/OFC-Companion.app.tar.gz`). `/tmp/OFC-Companion.app.bak_111` no longer exists (cleared from `/tmp` on reboot). | Verified live. |
| **`<THIRD_PARTY_GAME>`** | `1.31` (`org.ofc.<THIRD_PARTY_GAME>.native.ppc32`, `LSMinimumSystemVersion=10.5`, `4,579,452 B`). **0 Wine, 0 X11, 0 `/opt/` deps**; links system frameworks + `@executable_path/libgcc_s.1.1.dylib`. **Build-path leaks:** **`168` unique `/root/` source-path strings** inside `<THIRD_PARTY_GAME>` (e.g. `/root/uplink_ppc_build/shims/bungle_be.cpp`, `/root/uplink_devcd/source/app/app.cpp`) **plus** `libgcc_s.1.1.dylib` install-name `/root/ofc_ppc_cross/powerpc-apple-darwin10/lib/libgcc_s.1.1.dylib`. | Cosmetic `install_name_tool -id` + clean path rebuild for RC2. |
| **`/usr/local/ofc/`** | **`39` entries** (excluding `.`/`..`); `/usr/local/ofc/lib/` has `VideoDecodeAcceleration.ppc.dylib` (`40,032 B`), `libatomic.1.dylib` (`42,480 B`), `libavcodec.60.dylib` (`3,392,044 B`), `libavutil.58.dylib` (`819,600 B`). Live `ofc_thermal_guard.py` (`16,804 B`, `Dec 24 17:55`, SHA-256 `dd90ae27...`) is **older** than local `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py` (`1e765b1d...`). Also contains leftover `ofc_powerfox_prewarm.sh`, **`7` `ofc_thermal_guard.py.*` backup/staging files** (`.bak`, `.bak_pre_failsafe`, `.newc`, `.pre_debounce_bak`, `.pre_w17_bak`, `.pre_w26_bak`, `.stagec`), `.pyc`, and `yt-dlp`. | Sync updated guard, prune old backups & Powerfox script before golden image. |
| **`VDA` & `OFC-Vidplay.app`** | Neither `/Library/Frameworks/VideoDecodeAcceleration.framework/` nor `/Applications/OFC-Vidplay.app/` is installed on target. (`ofc-vidplay` binary `66,252 B` **is** bundled inside `/Applications/OFC-Net.app/Contents/MacOS/ofc-vidplay`.) | Held per `docs/188_`. |
| **Desktop / Wine / X11 / PowerFox** | `/Users/user/Desktop/` has only `.localized` (no `OFC Tools/`). **Leftovers on dev Quad:** `/Applications/PowerFox.app` (`52.9.26.4.1`, `com.jazzzny.powerfox`, `Nov 2 02:05`), `/Applications/Wine Stable.app` (`Dec 23 02:36`), `/opt/X11/lib` (**`266`** files), `/usr/X11/bin` (modified `Dec 23 03:39`). No X11 / XQuartz `.app` in `/Applications/`. | Excluded from RC1 DMG payload; clean on dev Quad if desired. |
| **`OFC-Net.app/Contents/MacOS/*`** | `22` files + `plugin-container.app`. `XUL` (`106,034,108 B`, `Dec 23 23:02`) links **`/opt/local/lib/libffi.8.dylib`** (unbundled external MacPorts path). All other binaries/dylibs link only `@executable_path/*`, `@loader_path/libatomic.1.dylib`, and system frameworks/libs. `00-ofc-hardware-tier.js` **absent** from `Contents/Resources/browser/defaults/preferences/`. `basilisk-branding.js:47` has `pref("app.update.enabled", true);` (overrides `basilisk.js:106,1287` `false` under `Z -> A` pref load order). | Tracked under `docs/188_` Decision 3 (`OFC-Net` `v2.27.0`). |
| **`/opt/local/bin` broken symlinks** | `3` broken symlinks: `dsymutil -> dsymutil-mp-powerpc`, `nm -> llvm-nm-mp-powerpc`, `size -> llvm-size-mp-powerpc`. | Document/clean for RC2. |
| **`/usr/local/bin/{as,yt-dlp}`** | `as` (`49 B`): `exec /opt/local/libexec/as/ppc/as "$@"`. `yt-dlp` (`68 B`): `exec /opt/local/bin/python3.12 /usr/local/ofc/yt-dlp "$@"`. | Legitimate wrappers (not truncated). |
| **`gdb-1824.bak`** | `/opt/ofc_ports/bin/gdb-1824.bak`: `4,064,604 B`, SHA-256 `e95b48ac995348001e65fc11a0e57660c80834439fa5dde0f61bea38b2e0a162`. | Superseded backup retained. |
| **Secret scan** | `0` hits for SSH key filenames, private-key PEM headers, or local scratch paths across `captures/rc1_live_dogfood_report.json`, `docs/189_`, and `docs/186_`. | Clean. |

---

## 6. Recommended Next Steps (User Decisions Needed)
1. **Thermal guard RC2 upgrade:** Convert `read_max_cpu_c()` in `ofc_thermal_guard.py` from `subprocess.Popen("ioreg")` to in-process `ctypes` `IOKit` + fail-safe `VAL_REDUCED` on sensor read failure, **then** remove `/tmp/ofc_lock_125ghz`.
2. **Cleanup note:** Temporary `captures/rc1_binary_recovery/` was removed (all 15 binaries SHA-256 verified on target); `/etc/launchd.conf` verified clean live (no `X64_PCACHE_SYNC`).
3. **Toolchain polish:** Add `CURL_CA_BUNDLE=/opt/local/share/curl/curl-ca-bundle.crt` (or symlink) and note `/usr/local/bin` precedence over `/opt/local/bin` for `ld` wrapper; decide whether to install `vasm` for `rasm2` PPC assembly.
4. **Proceed with `docs/188_` Decisions 1–4** when ready.

---

## Final RC1 Deployment & Visual Verification Addendum (`2026-12-25`)

All four user decisions from `188_OFC_v2_Open_Decisions_Hold_Sheet.md` (`1A`, `2 + EULA`, `3B`, `4`) are executed and verified:

- **Visual Proof 1 — Live `[F8] README` Fixed (`captures/ofc_bios_v2_build/live_rc1_f8_readme_fixed.png`):**
  - Updated `live_session/stage_and_verify_ofc_bios_v2.py` to skip read-only volumes (`/Volumes/burn`) and sync/SHA-256-verify all **19/19** `.fth`/`.fc`/`.py` files across **both `/` (`hd:4`) and `/Volumes/G5Quad` (`hd:3`)**.
  - Thermal-safe warm reboot (`tools/ofc_safe_reboot.py --max-temp-c 62.0 --execute`, `CPU A0 = 59.47 °C` after touching `/tmp/ofc_lock_125ghz`) booted straight into `OFC-BIOS v2.2.0` (`HERE=0xFFA4FAEC`, `depth=0`).
  - Live VRAM capture proved **`[+] 8. [F7] Net/Vault/Log`** and crisp, aligned right-pane body text with **zero overlap** into `SECTIONS / TREE`.
- **Visual Proof 2 — `OFC-Companion v2.0.1` (`OFCStatusView`):**
  - Fixed menu-bar clipping with custom explicit-width `OFCStatusView : NSView` (`sizeWithAttributes:` + `28px` padding, `118px` floor).
  - Replaced `ioreg` `popen()` with zero-`fork()` in-process `IOKit` `IOHWSensor` reading, added `sysctl KERN_PROCARGS2` + PID/`ps` guard detection (`thermal_guard_running: true`), and added deferred first-launch plain-English EULA popup (`OFCEulaAcceptedV2`).
  - Visually verified live Aqua desktop capture: **`● OFC 47C | MC`** renders untruncated next to Spotlight alongside the crisp EULA dialog.
- **RC1 Upgrades & Housekeeping Complete:**
  - `ofc_thermal_guard.py v2.1.0` zero-`fork()` `ctypes` `IOKit` reader + `temp_c is None -> 1.25 GHz` fail-safe (`test_ofc_thermal_guard.py` **`13/13 PASS`**), live as `PID 1633`, 7 stale backups removed.
  - Legal docs: root `LICENSE`, `THIRD_PARTY_NOTICES.md`, `EULA.md`, updated `PRIVACY.md` (zero guarantees, use at own risk, best-effort PII scrubbing, stubbed RC2 endpoints).
  - Housekeeping: deleted `captures/rc1_binary_recovery/` & `captures/gdb_apple1824_ppc32_fixed`; scrubbed `/etc/launchd.conf`; fixed `/opt/local/bin/{nm,size->size-classic,dsymutil,ld}`; removed `/Applications/PowerFox.app` & `/Applications/Wine Stable.app`.
  - Target RC1 apps: installed `/Library/Frameworks/VideoDecodeAcceleration.framework/`, self-contained `/Applications/OFC-Vidplay.app`, and `/Users/Shared/OFC Tools/` (`+ ~/Desktop/OFC Tools` symlink + legal docs).
  - `OFC-Net` (Decision 3 Option B): baseline `6 GB` benchmark captured in `captures/rc1_ofc_net_6gb_baseline_vs_v227.json` (`cold_launch_to_load_done_ms: 17,945.6 ms`, `bounded_page_reload_ms: 255.1 ms`, `peak_total_rss_mb: 290.6 MB`, `pageouts: 0`); applied remaining `73_apple_at_vda_ppc.patch` hunks (`AppleDecoderModule.cpp` & `AppleVDADecoder.cpp`); fixed `app.update.enabled=false` in patch `51_` + live `basilisk-branding.js`; installed `00-ofc-hardware-tier.js` (`6 GB` tier); bundled `@executable_path/libffi.8.dylib` (`XUL.bak_pre_ffi` saved).
- **Build Readiness:**
  - **UDZO `.dmg`:** `/Volumes/G5Quad/private/var/tmp/ML-PPC-alpha-r3c.dmg` (`5.56 GB`) is present on the Quad; `build_ofc_ml_10_8_5_community_dmg.py --selftest` now bundles all RC1 scripts/plists/legal docs/BIOS Forth files, `ofc_icloud_pref_fix.py` + `com.ofc.icloudpref.plist` (`ClientValidationEnabled=false` pre-seed for `rdar://11283627`; 2FA `<Password><6DigitCode>`, App-Specific Passwords, no new Apple ID creation), and a full `223,646 B` Mozilla CA bundle (`0` lab IP leaks including hex `c0a80ac8`, `0` `X64_PCACHE_SYNC`). Ready for `--build-live` after Gate 3 `w30` sign-off.
  - **`OFC-Net v2.27.0` incremental `XUL`:** WSL2 `/root/ofc_net_build_src/obj-ofc-net-ppc-cross/` (`toolkit/library/XUL` + `dom/media/platforms/Unified_cpp_dom_media_platforms0.o`) is intact and ready to rebuild incrementally with the patched `73_` sources, then re-benchmark against `baseline_dec23`.
