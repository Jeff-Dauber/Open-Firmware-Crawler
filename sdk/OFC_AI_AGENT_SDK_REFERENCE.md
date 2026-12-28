# OFC Platform & Hardware SDK (`v2.4`) — AI Agent Reference

> **Can we call OFC an SDK?** **Yes.** OFC ships documented wire protocols (`:4242`, `:4249`, `:4250`, `:4255`, `:4256`, `:41140`), a versioned plugin schema (`mission_control_modules.json` v2.4), Forth/FCode BIOS APIs, dual reproducible build systems (WSL2 GCC `12.4.0` cross-compiler + on-target native PPC32 `gcc 10.5.0` / `cmake` / `Kext SDK`), canonical Python libraries (`tools/agent_lib`), and automated verification harnesses.

---

## 1. Network Endpoints & Contracts

### 1.1 `OFC-Link` (`OFC1`) — `UDP :4242` / `:4243` (Open Firmware / `OFC-BIOS`)
Fixed 16-byte big-endian header: `struct.pack(">4sBBHII", b"OFC1", opcode, flags, seq, arg0, arg1)` (minimum 60-byte Ethernet TX frame).

| Opcode | Name | Response | Args / Payload |
| :---: | :--- | :--- | :--- |
| `0x01` | `OP_PING` | `0x81` `OP_PONG` | Returns `(HERE, stack_depth)` |
| `0x02` | `OP_READ_MEM` | `0x82` `OP_READ_MEM_RESP` | Fault-safe `cpeek` read (`arg0=addr`, `arg1=len <= 1024`) |
| `0x03` | `OP_EVAL` | `0x83` `OP_EVAL_RESP` | Forth source payload (`flags=1` silent, `0` LCD echo); returns `(catch_rc, output)` |
| `0x05` | `OP_REBOOT` | `0x85` `OP_REBOOT_ACK` | Triggers `reset-all` after ~20 ms |

Python client: `live_session/ofc_link.py` (`OFCLinkClient`). **Always lock `live_session/hud_pause.lock` around scripted UDP calls.**

### 1.2 `OFC Mission Control` & Supervisor — Host `HTTP :4249` / `:4250`
- `live_session/ofc_supervisor.py` binds `127.0.0.1:4250`: `GET /status` returns supervisor/child health.
- `live_session/live_of_window.py` binds `127.0.0.1:4249`: hosts the Mission Control control plane & receives `OFC-Companion` 2-way heartbeats.

### 1.3 `OFC-Companion` — Target `HTTP :4250`
- `GET http://<target_ip>:4250/status` (optional `?mc_host=<host_ip>` registers Mission Control host).
- Returns JSON with version (`2.1.2`), CPU temps, RAM, BIOS version, `link_mode`, thermal guard state, and widget/`NET :4256` health.

### 1.4 `ofc_yt_bridge` — Target `HTTP 127.0.0.1:4255` *(Retired / Legacy as of `OFC-Net v2.29.0`)*
Superseded by native in-browser YouTube playback in `OFC-Net v2.29.0` (`org.ofc.ytbridge.plist` is no longer auto-started). Legacy endpoints retained for reference only:
- `GET /health` — liveness probe.
- `GET /status` — `yt-dlp` version, active prepare jobs, bridge state.
- `GET /prepare?url=...` (or video ID) — cookie-less `yt-dlp` primary (`android_vr,tv,web_safari`) + InnerTube fallback -> local stream URL.
- `GET /stop` — cancels active ffmpeg/relay task.

### 1.5 `OFC-Net` Automation Server — Target `HTTP 127.0.0.1:4256`
Implemented in `patches/ofc_net/54_internaluserscripts.js`:
- `GET /status` — browser version, URL, readiness, tab state.
- `GET /media_stats` (alias `/stats`) — media playback counters & `performance.timing`.
- `POST /navigate` — deterministic navigation for automated regression suites.

### 1.6 XNU Kernel Debugger Bridge (`ofc_kdp_debugger.py`) — Host `TCP :41140`
- Speaks **GDB Remote Serial Protocol (RSP)** to `gdb` / Python clients, translating to XNU KDP packets against `mach_kernel`.

---

## 2. Plugin & Configuration Schemas

### 2.1 `config/mission_control_modules.json` (`schema_version: 2`, `bundle_version: "2.4.0"`)
Each module entry defines:
```json
{
  "id": "unique_module_id",
  "name": "Display Name",
  "description": "One-line purpose",
  "scripts": ["path/to/script.py"],
  "items": [
    {
      "path": "path/to/script.py",
      "title": "Human Title",
      "version": "v2.x",
      "summary": "What it does",
      "role": "primary | advanced"
    }
  ]
}
```

### 2.2 `config/targets.example.json`
Multi-target registry consumed by `live_session/ofc_targets.py`, `ofc_link.py --target`, and Mission Control.

### 2.3 `config/ofc_release_manifest.json`
Single source of truth for OS build tag (`12F45-OFC2-RC1`), BIOS SHA-256, bundled app versions, and scope locks.

---

## 3. Compiler & ABI Rules

| Build Target | Compiler | Required Flags | Critical Pitfall |
| :--- | :--- | :--- | :--- |
| **WSL2 Cross (`OFC-Net`, `OFC-Companion`, `Install OFC-BIOS`)** | `powerpc-apple-darwin10-gcc 12.4.0` | `-mcpu=G5 -mtune=G5 -mno-powerpc64 -maltivec -m32 -mmfcrf -mpowerpc-gpopt -mpowerpc-gfxopt -static-libgcc -static-libstdc++` | Always pass `-mno-powerpc64` (prevents 64-bit GPR Darwin context switch faults). Use `-mlongcall` for oversized TU branches. |
| **On-Target Native (`gcc 10.5.0`)** | `/usr/local/bin/gcc` (`gcc10-bootstrap`) | `-arch ppc -mcpu=7450 -mtune=970 -maltivec -gdwarf-2` | Never use `-mcpu=970` at `-O2/-O3` on GCC 10.5.0 (`li r4,0` codegen bug). Always pass `-gdwarf-2` for `gdb-967`. |
| **Target Cocoa/ObjC** | Cross or native | `-mmacosx-version-min=10.5 -framework Cocoa ...` | Rewrite any `/root/ofc_ppc_cross/...libgcc_s` via `install_name_tool` to `/usr/lib/libgcc_s.1.dylib`. |
| **InternetAccounts `.iaplugin`** | Cross GCC | `-fobjc-gc` (dual-mode GC) | Required for 10.8.5 `InternetAccounts.framework`. |
| **OS X 10.8.5 Runtime** | `reroute64` awareness | `128 B` G5 cache line (`REROUTE_GL_NO_DCBZ=1`) | Invoke Apple Python 2.6 explicitly with `/usr/bin/arch -ppc`. |

---

## 4. Canonical Agent Python Library (`tools/agent_lib`)

Import directly or run selftests with `python -m tools.agent_lib --selftest`:
- `forth_vm_net_sim.py` — `MiniOFForthVM`, IPv4/ARP/UDP frame builder & invariant checker.
- `m16c_forth_decompiler.py` — Renesas M16C/26A/28 (`RONH` & `SATN`) disassembler + Forth decompiler.
- `macho_ppc_inspector.py` — PPC32 Mach-O / `XCOFF32` parser & PowerPC instruction disassembler.
- `atombios_disasm.py` — AMD `AtomBIOS` ROM table parser & bytecode disassembler.
- `ddr2_spd_decoder.py` — JEDEC DDR2 SPD & `ioreg` memory topology decoder.
- `osx_waitchain_triage.py` — Hang/wait-chain & thermal timeline summarizer.
- `schematic_pdf_scanner.py` — PDF schematic keyword & page extractor.
- `query_toolkit.py` — Search index across all ~960 OFC Python scripts.

---

## 5. Verification Gates (Must Pass Before Release)

```powershell
python "tools/ofc_pump_b_sweep.py" --selftest
python "tools/test_ofc_bios_installer.py"
python "live_session/build_ofc_ml_10_8_5_community_dmg.py" --selftest
python "tools/test_export_public_github.py"
python "tools/export_public_github.py" --dry-run
```
