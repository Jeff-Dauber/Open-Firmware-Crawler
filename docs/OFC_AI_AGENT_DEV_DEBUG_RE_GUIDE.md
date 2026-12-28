# AI Agent Guide: Development, Debugging & Reverse Engineering on the OFC PowerPC Platform

This guide explains how autonomous AI coding and debugging agents use the **OFC Platform & Hardware SDK (`v2.4`)** to build, deploy, profile, debug, and reverse-engineer firmware, kernels, drivers, and modern applications on **New World PowerPC Macs** (`PowerMac11,2` G5 Quad, `PowerMac12,1` iMac G5, and compatible G5 hardware).

---

## 1. Why OFC Works as a Hardware-in-the-Loop SDK

Unlike a loose collection of scripts, OFC exposes a deterministic, scriptable control plane at **every layer of the boot and runtime stack**:

1. **Open Firmware / Bare Metal (`OFC-Link UDP :4242`):** Fault-safe `cpeek` physical/virtual memory reads (`254–561 KB/s`), arbitrary Forth evaluation with LCD echo control, live VRAM captures, and remote `reset-all` — zero manual typing at the Mac keyboard.
2. **Kernel Layer (`ofc_kdp_debugger.py` -> `TCP :41140`):** Translates XNU KDP packets into standard GDB Remote Serial Protocol (RSP) backed by symbolicated `mach_kernel` symbols.
3. **OS X Userspace (`SSH :22`, `OFC-Companion :4250`, `Mission Control :4249`):** Live silicon temperatures/Vcore/current, fan/pump RPMs, `launchd` state, zero-fork Mach thread sampling (`200 Hz`), `gdb-967`, and `radare2 5.9.8`.
4. **Browser & Media Layer (`ofc_yt_bridge :4255`, `OFC-Net :4256`):** Deterministic `/navigate`, `/status`, `/media_stats`, `/prepare`, plus optical S/PDIF loopback verification (`ofc_optical_loopback`).

---

## 2. Dual Build Systems: When to Use Each

### A. WSL2 Cross-Build System (`build-system/wsl-cross/`) — Use for Large C/C++/Cocoa Builds
- Compiling `OFC-Net`, `ffmpeg`, or Cocoa apps natively on a G5 Quad drives LCS temps to **89–91°C**.
- Use the 32-core WSL2 `powerpc-apple-darwin10-gcc 12.4.0` cross-toolchain (`01_setup_wsl_prereqs.sh`, `02_pull_target_sysroot.sh`, `03_build_cctools_and_gcc.sh`).
- **Key flags:** `-mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -static-libgcc -static-libstdc++`.
- Always verify outputs before deploying:
  ```bash
  powerpc-apple-darwin10-otool -h <binary>   # confirm cputype 18 (PPC32)
  powerpc-apple-darwin10-otool -L <binary>   # confirm 0 /root/ dylib paths
  ```
- Existing templates: `tools/cross_ppc_wsl/mozconfig-ofc-net-wsl-cross`, `tools/ofc_companion/build_wsl.sh`, `tools/ofc_bios_installer/build_wsl.sh`, `tools/ofc_vidplay/build_wsl.sh`, `tools/ppc_sysfix/build_wsl.sh`.

### B. On-Target Native PPC32 Build System (`build-system/target-ppc/`) — Use for Quick Probes, Kexts & Iteration
- Pre-installed on `10.8.5 OFC v2 RC1` via `/etc/paths.d/ofc_devtools` (`/usr/local/bin`, `/opt/ofc_ports/bin`, `/opt/local/bin`).
- Includes `gcc`/`g++ 10.5.0`, `ld64-253.9`, `cmake 3.31.3` static, `ninja`, `git`, `python3.12`, `ffmpeg 6.1.2`, `curl 8.11.1`, `gdb-967`, `radare2 5.9.8`.
- **Safe native flags:** `-arch ppc -mcpu=7450 -mtune=970 -maltivec -gdwarf-2`.
- Verify health: `sh verify_target_toolchain.sh`.

---

## 3. Live Debugging & Profiling Playbook

### Step 1: Start Non-Intrusive with the 200 Hz Mach Profiler (`ofc_fast_mach_hist.py`)
Prefer `ofc_fast_mach_hist.py` over `ptrace`/`gdb` for performance bugs — it reads `SRR0`/`LR` and wait-chain states via Mach `thread_get_state` at 200 Hz with minimal perturbation:
```sh
/usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python \
  /usr/local/ofc/ofc_fast_mach_hist.py --pid <PID> --duration 15
```
Use `tools/agent_lib/osx_waitchain_triage.py` to summarize hot symbols, lock waits, and thermal spikes.

### Step 2: Deep Native Debugging (`gdb-967`, `ofc_mach_debugger.py`, `ofc_deep_dependency_debugger.py`)
- Compile test targets with **`-gdwarf-2`** (GCC 10's default DWARF-4 breaks Apple `gdb-967`).
- For crashes in hybrid `ppc32` / `reroute64` apps, check `dyld` symbol resolution and `ofc_deep_dependency_debugger.py` first.
- For kernel panics or hangs, run `live_session/ofc_kdp_debugger.py` on the host and attach GDB to `target remote 127.0.0.1:41140`.

### Step 3: Automated Browser & Media Verification (`:4255` & `:4256`)
1. Check `GET http://127.0.0.1:4255/status` (`ofc_yt_bridge`) and `GET http://127.0.0.1:4256/status` (`OFC-Net`).
2. Drive deterministic navigation via `POST http://127.0.0.1:4256/navigate` and read `GET /media_stats`.
3. Cross-check visual output with screenshots (do NOT trust browser `load` events alone — verify hero images and centered video frames).
4. Run `tools/ofc_browser_standard_bench.py` for apples-to-apples comparisons against `PowerFox 26.4.1`.
5. For audio end-to-end validation with S/PDIF optical loopback cable connected, run `/usr/local/ofc/ofc_optical_loopback`.

### Step 4: Firmware & Silicon Telemetry (`OFC-Link` & `ofc_pump_b_sweep.py`)
- While in Open Firmware: pause Mission Control via `live_session/hud_pause.lock`, run `OFCLinkClient` commands (`ping`, `eval_forth`, `read_range`, `screenshot`), and remove the lock in `finally:`.
- For G5 Quad pump diagnostics: **never** touch `IOHWControl` `#6` (`CPU A PUMP`). Use `tools/ofc_pump_b_sweep.py --status` or `--live-sweep` (strictly guarded to `#7` only, aborting if `#6 < 2500 RPM`).

---

## 4. Reverse Engineering Workflows

### 4.1 BootROM, FCode & Forth (`devtools/host/`)
- Unpack/repack `1 MB` PowerPC BootROMs: `of_romtool.py`, `of_bootrom_unpacker.py`, `of_unpack_bootrom_parcels.py`.
- Detokenize IEEE 1275 FCode Option ROMs: `of_fcode_tool.py`.
- Test Forth words and ARP/UDP framing offline before flashing or staging: `python -m tools.agent_lib.forth_vm_net_sim`.
- Audit stack balance across `ofc_bios_v2` modules: `live_session/audit_ofc_bios_v2_suite.py` and `audit_forth_stack_balance.py`.

### 4.2 Renesas M16C SMU (`"Andy"` / `"RONH"`) & CPU-Card `SATN`
- Disassemble `64 KB` SMU Flash and `16 KB` `SATN` banks: `of_smu_m16c_analyzer.py`, `of_smu_ronh_forth_decompiler.py`, `of_satn_m16c_analyzer.py`, or `tools/agent_lib/m16c_forth_decompiler.py`.
- Always check the live SMU state machine before issuing raw `IOHWControl` or I2C writes.

### 4.3 Mach-O PPC32, `reroute64` & `AtomBIOS`
- On-target binary inspection: `radare2` (`r2`), `rabin2`, `rasm2`, `rafind2`.
- Host inspection: `tools/agent_lib/macho_ppc_inspector.py`, `of_osx_bootx_and_xnu_analyzer.py`, `recover_reroute64_symbols.py`, `tools/agent_lib/atombios_disasm.py`.

### 4.4 Safe Deployment & Hygiene Loop
1. Write unit/selftests first (`--selftest` pure stdlib where possible).
2. Back up any modified binary/config on target (`/var/backups/` or `.ofc_orig`).
3. Verify zero regressions against live telemetry (temps, pump `#6` RPM, `0` respawn loops).
4. Before any public export, run `python tools/export_public_github.py --dry-run` (`0` violations required).
