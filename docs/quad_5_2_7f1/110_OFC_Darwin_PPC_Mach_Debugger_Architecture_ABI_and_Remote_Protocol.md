# 110 — OFC Darwin PowerPC Mach Debugger Architecture, ABI & Multi-Transport Remote Protocol

*Authored by Worker 1 (`9ae1bad2-f6bb-460b-a7f6-50d765913977`, Gemini Helium Medium) — Consolidating the OFC Ring-3 Mach Debugger into a standard suite & release tool (`live_session/ofc_mach_debugger.py`, target agent `/usr/local/ofc/ofc_mach_agent.py`, `OFC-Developer-Bundle-v2.1.3/host_tools/`).*

*Primary Grounded References:*
- [live_session/ofc_deep_dependency_debugger.py](../../debug-suite/host/ofc_deep_dependency_debugger.py) (`TARGET_MACH_PROBE_CODE`, lines `76–265`)
- [decompiled_rom/quad_5_2_7f1/106_PowerFox_FullStack_Mach_Debugger_Syscall_MOZLOG_and_Dependency_Trace.md](106_PowerFox_FullStack_Mach_Debugger_Syscall_MOZLOG_and_Dependency_Trace.md)
- [decompiled_rom/quad_5_2_7f1/107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md](107_MLPPC_WindowServer_CoreGraphics_ws_surfprobe_Disassembly_and_Blit_Audit.md)
- [live_session/ofc_kdp_debugger.py](../../debug-suite/host/ofc_kdp_debugger.py)

---

## 1. Release Verdict: Promote to Default Suite Tool (**`YES`**)

Yes — the Darwin PowerPC Mach debugger **should ship by default in every OFC release** (`live_session/ofc_mach_debugger.py` + `OFC-Developer-Bundle-v2.1.3/host_tools/`, target agent `/usr/local/ofc/ofc_mach_agent.py`, wired via `ofc_link.py mach`, Mission Control `127.0.0.1:4249` `/mach/status` + `/mach/snapshot`, and read-only GDB RSP bridge `127.0.0.1:41141`). It completes the **3-Ring OFC PowerPC Debugging Suite**:

| Ring | Layer | Primary OFC Tool | Transport / Endpoint | Use Case |
| :--- | :--- | :--- | :--- | :--- |
| **Ring 0 — Firmware** | Open Firmware `5.2.6f1`/`5.2.7f1` | `ofc_link.py` | `UDP :4242` / OF Telnet `:23` | BootROM, `nvramrc`, `U4`, `SMU`/`SATN`, early bring-up (no XNU/Mach yet) |
| **Ring 0 — Kernel** | XNU `mach_kernel` & kexts | [ofc_kdp_debugger.py](../../debug-suite/host/ofc_kdp_debugger.py) + `ofc_coredump_browser.py` | `KDP UDP :41139` + `GDB RSP :41140` + `"OFCV"` vault | Kernel panics, halted CPU regs, kext backtraces, post-mortem vaults |
| **Ring 3 — Userland & Daemons** | Apps, `WindowServer`, `launchd`, `reroute64` | `ofc_mach_debugger.py` *(evolved from `ofc_deep_dependency_debugger.py`)* | `SSH :22` / `Telnet :23` / `Mission Control :4249` / `GDB RSP :41141` | Live IPC/syscall deltas, `< 5 ms` thread pauses, PPC32/PPC64 backchains, `LC_SYMTAB` symbolication |

---

## 2. OS X `10.4`–`10.13` Target Compatibility Matrix

| OS X / Darwin | Bundled Python | `ctypes` in Stdlib? | Target Install Needed? | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **`10.4` Tiger** (`Darwin 8`) | `2.3.5` | **No** | Tiny C helper binary | Pure-Python `ctypes` unavailable; fall back to minimal static PPC32 helper |
| **`10.5` Leopard** (`Darwin 9`) | `2.5.1` | **Yes** | **Zero installs** | Full `libSystem.B.dylib` Mach API via `ctypes` |
| **`10.6` Snow Leopard** (`Darwin 10`) | `2.6.1` | **Yes** | **Zero installs** | Matches `ofc_deep_dependency_debugger.py` syntax rules (no `with`, no f-strings) |
| **`10.8.5-OFC1`** (`Darwin 12.5.0`) | **`2.6.1`** | **Yes** | **Zero installs** | Verified live on `7/7` processes (`KERN_SUCCESS` on `task_for_pid`) |
| **`10.9`–`10.13`** (`Darwin 13–17`) | `2.7.x` | **Yes** | **Zero installs** | Note `PPC_THREAD_STATE64` needed for `ppc64` / `reroute64` targets |

**Why it is indispensable on `10.8.5-OFC1` (`xnu-ml-ppc-kt`):**
- `dtrace` prints `"DTrace device not available on system"`.
- `gdb`, `lldb`, `nm`, and `otool` are missing on the live beachhead.
- Installing legacy Darwin 9 Xcode 3.1.4 devtools over Darwin 12 carries severe brick-trap risk. Calling `/usr/lib/libSystem.B.dylib` directly from built-in Python `2.6.1` `ctypes` avoids every target install.

---

## 3. Exact XNU PowerPC Mach Constants & `ctypes` Struct Layouts

Verified directly against [ofc_deep_dependency_debugger.py](../../debug-suite/host/ofc_deep_dependency_debugger.py#L88-L178) and [ofc_kdp_debugger.py](../../debug-suite/host/ofc_kdp_debugger.py#L61-L74):

| Flavor / Constant | Value | Count / Size | Exact Field Layout |
| :--- | :---: | :---: | :--- |
| `KERN_SUCCESS` | `0` | — | Success return code for all Mach traps |
| `TASK_EVENTS_INFO` | `2` | `8 × u32 = 32 B` | `faults`, `pageins`, `cow_faults`, `messages_sent`, `messages_received`, `syscalls_mach`, `syscalls_unix`, `csw` |
| `THREAD_BASIC_INFO` | `3` | `10 × u32 = 40 B` | `user_time` (`s, us`), `system_time` (`s, us`), `cpu_usage`, `policy`, `run_state`, `flags`, `suspend_count`, `sleep_time` |
| `PPC_THREAD_STATE` | `1` | `40 × u32 = 160 B` | `srr0`, `srr1`, `r0..r31`, `cr`, `xer`, `lr`, `ctr`, `mq`, `vrsave` |
| `PPC_THREAD_STATE64` | `5` | **`304 B`** | `srr0`, `srr1`, `r0..r31` (`u64`), `cr` (`u32`), `xer` (`u64`), `lr` (`u64`), `ctr` (`u64`), `vrsave` (`u32`) |

### `mach_vm_read_overwrite` vs. `vm_read_overwrite` (Critical 32-Bit Trap!)
Even inside **32-bit PPC32 Python `2.6.1`**, `mach_vm_read_overwrite` takes **`uint64`** arguments for `address`, `size`, `data` (`out_buf`), and `POINTER(c_uint64)` for `out_size`:
- Prefer `mach_vm_read_overwrite(task, c_uint64(addr), c_uint64(4), c_uint64(buf_addr), byref(out_sz64))` when exported by `libSystem.B.dylib`.
- Fall back to `vm_read_overwrite(task, c_uint32(addr), c_uint32(4), c_uint32(buf_addr), byref(out_sz32))` only if `mach_vm_read_overwrite` is absent.
- Passing `c_uint32` to `mach_vm_read_overwrite` misaligns the PowerPC register/stack ABI and fails or crashes immediately.

### Mandatory Leak Prevention
- Always free the `task_threads()` thread-port array with `vm_deallocate(self_task, act_list, n_th * 4)`.
- Always release every obtained thread port and task port via `mach_port_deallocate(self_task, port)` inside `finally:` blocks so repeated polling never exhausts the kernel IPC port namespace.

---

## 4. PowerPC Mach-O Stack Unwinding ABI & Zero-Toolchain Symbolication

- **16-Byte Aligned `r1` Backchain Walk:**
  - Read `sp = state.r[1]`. Stop if `sp == 0`, `(sp & 0xF) != 0` (misaligned), `sp <= prev_sp` (non-increasing), or `sp - prev_sp > max_frame_span`.
  - **PPC32 saved `LR`:** `*(u32*)(next_sp + 8)` (`sp = *(u32*)sp`).
  - **PPC64 saved `LR` (`ppc64` / `reroute64`):** `*(u64*)(next_sp + 16)` (`sp = *(u64*)sp`).
- **Leaf / Prologue `LR` Deduplication Rule:**
  - Frame `0` is always `srr0` (PC).
  - Frame `1` is the live `lr` register **only if** it does not equal the first saved `*(next_sp + 8)` (`+16` on PPC64); when a function has already stored `LR` into its caller's linkage area, emit it once instead of duplicating the frame.
- **Direct Big-Endian Mach-O Symbolication (No `nm` / `atos`):**
  - Parse `vmmap` base addresses on target, seek directly to `LC_SEGMENT` (`0x1`) / `LC_SEGMENT_64` (`0x19`) (`__TEXT` vmaddr/slide) and `LC_SYMTAB` (`0x2`) (`symoff`, `nsyms`, `stroff`, `strsize`).
  - Resolve `addr - slide` with `bisect` against sorted `__TEXT` `nlist` entries — proven live on `PowerFox` (`XUL`, `libfreebl3.dylib` `_fiat_secp384r1_mul`, `libsoftokn3.dylib`) and `WindowServer` (`CoreGraphics`, `QuartzCore`).

---

## 5. Proven Operational Safety & Pitfalls on `PowerMac11,2`

| Pitfall / Operational Rule | Proven Evidence (`106_` / `deep_dep_debug_20261221_190047`) |
| :--- | :--- |
| **`< 5 ms` `thread_suspend` inside `try ... finally`** | `7/7` processes passed `task_for_pid`: `powerfox` (`43` threads) max `2.090 ms`, `WindowServer` (`5` threads) max `0.542 ms`, `fontd` `0.805 ms`, `configd` `0.758 ms`, `coreaudiod` `0.663 ms`, `mDNSResponder` `0.573 ms`, `securityd` `0.469 ms` (`0` stalls, `0` signals). |
| **Aqua session injection & log perms** | Use `launchctl bsexec <WindowServer_PID>` to relaunch GUI apps inside the user's Aqua Mach bootstrap. `chmod 0777` work dir + `chown user:staff` `0666` log files before `su -l user` (prevents `Permission denied`). |
| **`vmmap -resident`** | Do **not** pass `-summary` on Darwin 12 PPC `vmmap`; use `vmmap -resident`. |
| **`sc_usage -E <pid>`** | Do **not** pass `-c <pid>` (expects a codes file); use `sc_usage -E <pid>`. |
| **`sample <pid> 2 -file <path>`** | Write to a real file, not `/dev/stdout` (`5s` `/dev/stdout` triggers `Bus error: 10`). |
| **Automatic `hud_pause.lock`** | Mission Control SSH polling generated **`9,462 / 12,831` (`73.7%`)** of `fs_usage -w` events (`sshd`, `ioreg`, `sh`, `nvram`, `sw_vers`, `uptime`). Hold `hud_pause.lock` automatically during active captures. |
| **Release `PowerFox` `MOZ_LOG` / `NSPR_LOG`** | Both `moz.log` and `nspr.log` stayed **`0 B`** on `PowerFox 52.9.26.4.1` release builds (`PR_LOG`/`MOZ_LOG` compiled out or disabled). |

---

## 6. Multi-Transport Remote Hosting Architecture (`ofc_link.py mach`)

```mermaid
flowchart LR
    subgraph Host["Host PC (OFC-Developer-Bundle / Python 3.13+)"]
        CLI["ofc_link.py mach / ofc_mach_debugger.py"]
        MC["Mission Control (127.0.0.1:4249)\n/mach/status + /mach/snapshot"]
        GDB["GDB Client -> RSP Bridge\n(127.0.0.1:41141, read-only)"]
    end
    subgraph Transports["--transport auto"]
        OF["Open Firmware (No XNU/Mach)\nOFC-Link UDP :4242 / OF Telnet :23"]
        SSH["OS X Active: SSH :22\n(stdin stream or JSON-RPC)"]
        TEL["OS X Fallback: RFC-854 Telnet :23\n(__OFC_MACH_BEGIN__..__OFC_MACH_END__)"]
    end
    subgraph Target["PowerMac11,2 Target"]
        Agent["/usr/local/ofc/ofc_mach_agent.py\n(Py 2.6.1 ctypes -> libSystem.B.dylib)"]
        Tasks["powerfox / WindowServer / daemons\n+ hud_pause.lock"]
    end
    CLI --> MC
    CLI --> GDB
    CLI --> OF
    CLI --> SSH --> Agent --> Tasks
    CLI --> TEL --> Agent
```

- **Boot-State Boundary:** While the target is inside **Open Firmware** (`OFC-Link` `UDP :4242` or OF Telnet `:23`), **XNU/Mach does not exist**. `--transport auto` detects OF via `ofc_link.py` and cleanly reports `"target is in Open Firmware — boot OS X to attach Mach debugger"` instead of hanging on SSH/Telnet.
- **Primary OS X Transport (`SSH :22`):** Streams `ofc_mach_agent.py` over stdin (or persistent JSON-RPC session when staged at `/usr/local/ofc/ofc_mach_agent.py`).
- **RFC-854 Telnet Fallback (`Telnet :23`):** Pure-socket implementation (safe on **Python `3.13+`** where stdlib `telnetlib` is removed!), framing JSON payloads between `__OFC_MACH_BEGIN__` and `__OFC_MACH_END__`, reading credentials strictly from `OFC_TARGET_USER` / `OFC_TARGET_PASS` environment variables (never hardcoded!).
- **Mission Control & GDB RSP Integration:** Exposes `/mach/status` and `/mach/snapshot` on `127.0.0.1:4249` and a read-only `GDB RSP` bridge on `127.0.0.1:41141` (parallel to kernel KDP's `127.0.0.1:41140`).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Completes the 3-Ring OFC Debugging Suite With Zero Target Installs:** Promoting `ofc_mach_debugger.py` into the standard release bundle gives OFC users end-to-end observability from BootROM/Open Firmware (`:4242`) → XNU kernel (`KDP :41139` / `RSP :41140`) → live userland & daemons (`SSH :22` / `Telnet :23` / `:4249` / `RSP :41141`) on every `10.5`–`10.13` PowerPC OS.
2. **Eliminates the `dtrace`/`gdb`/`lldb` Void on Darwin 12 PPC:** Direct `ctypes` bindings to `libSystem.B.dylib` plus `LC_SYMTAB` symbolication deliver `< 2.1 ms` thread pauses and exact symbolized backchains without risking brittle Darwin 9 devtools installs.
3. **Host-Driven Multi-Transport Design Protects Future OS Bring-Up:** Pure-socket RFC-854 Telnet framing (Python `3.13+` safe), `hud_pause.lock` noise suppression (`-73.7%` `fs_usage` clutter), and clean OF-vs-OS X state detection make the debugger immediately usable for `10.8.5-OFC2`, `reroute64`, and `10.13.6` `chroot` debugging.



