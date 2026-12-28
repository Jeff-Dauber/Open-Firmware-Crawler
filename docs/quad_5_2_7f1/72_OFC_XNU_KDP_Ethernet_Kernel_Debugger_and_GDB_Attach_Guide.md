# 72 — Pure-Python XNU PowerPC `KDP` Ethernet Kernel Debugger (`UDP :41139`) & `GDB RSP` Attach Guide (`WP-KDP-GDB`)

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Tool:** [ofc_kdp_debugger.py](../../debug-suite/host/ofc_kdp_debugger.py) (pure Python 3 stdlib, zero pip deps)  
**Targets:** `PowerMac11,2` G5 Quad — Mac OS X `10.5.8` (`Darwin 9.8.0`) & ML-PPC `10.8.5-OFC1` (`xnu-ml-ppc-kt`, `Darwin 12.5.0`)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

[ofc_kdp_debugger.py](../../debug-suite/host/ofc_kdp_debugger.py) implements a complete, dependency-free XNU PowerPC `KDP` Ethernet kernel debugger (`UDP :41139`), Mach-O `LC_SYMTAB` + `kextstat` stack unwinder/symbolizer, and `GDB Remote Serial Protocol (RSP)` TCP bridge (`127.0.0.1:41140`) ready for `gdb-multiarch` and `lldb`.

- **Exact `--selftest` output (exit `0`):**
  ```text
  [PASS] ofc_kdp_debugger selftest OK: lc_symtab=76,288 (defined=36,361), kexts=108, frames=3, GDB_RSP=7/7 OK, KDP=OK.
    #0 sp=0x10001000 pc=0x003b5e7c -> _sogetaddr_locked+0x8 (0x003b5e7c)
    #1 sp=0x10001000 pc=0x0025a0c0 -> _nfs_buf_map+0x10 (0x0025a0c0)
    #2 sp=0x10001040 pc=0x5ef70100 -> 0x5ef70100 (com.apple.iokit.AppleBCM5701Ethernet+0x100)
  ```

---

## XNU `KDP` Protocol & `debug=0x14e` Bitmask (`10.5.8` & `10.8.5-OFC1`)

XNU's `osfmk/kdp/kdp_protocol.h` runs over Ethernet `UDP :41139` with an 8-byte big-endian header: `request` (`1 B`, bit 7 = reply), `seq` (`1 B`), `len` (`2 B` BE), `key` (`4 B` BE). Both `10.5.8` (`Darwin 9.8.0`) and `10.8.5-OFC1` (`xnu-ml-ppc-kt`, `Darwin 12.5.0`) accept the standard `debug=` kernel boot-arg:

| Bit | Value | Constant | Meaning |
|---:|---:|---|---|
| 0 | `0x0001` | `DB_HALT` | Halt at boot until KDP debugger attaches (`0x14f` = halt immediately) |
| 1 | `0x0002` | `DB_PRT` | Print debug/exception diagnostics to screen |
| 2 | `0x0004` | `DB_NMI` | Allow `Command+Power` / NMI drop into KDP |
| 3 | `0x0008` | `DB_KPRT` | Enable `kprintf` output over serial / FireWire |
| 5 | `0x0020` | `DB_SLOG` | Output system log debug info |
| 6 | `0x0040` | `DB_ARP` | Answer ARP requests inside polled KDP Ethernet loop |
| 8 | `0x0100` | `DB_LOG_PI_SCRN` | Log panic backtrace/info directly to framebuffer |

**Sum check:** `0x0100 + 0x0040 + 0x0008 + 0x0004 + 0x0002 = 0x014e` (`debug=0x14e`). Add `DB_HALT` (`0x0001`) → `debug=0x14f` when debugging early boot before `BSD` init.

### Implemented KDP Commands & Register Support
- **Commands:** `KDP_CONNECT (0)`, `KDP_DISCONNECT (1)`, `KDP_HOSTINFO (2)`, `KDP_VERSION (3)`, `KDP_MAXBYTES (4)`, `KDP_READMEM (5)`, `KDP_WRITEMEM (6)`, `KDP_READREGS (7)`, `KDP_WRITEREGS (8)`, `KDP_RESUMECPUS (14)`, `KDP_BREAKPOINT_SET (16)`, `KDP_BREAKPOINT_REMOVE (17)`, `KDP_KERNELVERSION (18)`, `KDP_READPHYSMEM64 (21)` (plus PPC `trap` opcode `0x7FE00008`).
- **Registers:** PPC32 `ppc_thread_state_t` (`srr0, srr1, r0..r31, cr, xer, lr, ctr, mq, vrsave`, `160 B`) and PPC64 pack/unpack (`304 B`).
- **Symbol Sources:**
  - `mach_kernel` (`0xfeedface`, `7,401,144 B`, `76,288` `LC_SYMTAB` entries / `36,361` defined symbols)
  - `live_10_8_5_ofc1_boot_report.json` (`108` live kext base/size ranges from `===KEXTSTAT===`)

---

## Quick-Start Commands (Windows / WSL)

1. **Offline selftest (no network required):**
   ```powershell
   python live_session\ofc_kdp_debugger.py --selftest
   ```
2. **Dump live registers or symbolized backtrace after `Command+Power` NMI (with `debug=0x14e`):**
   ```powershell
   python live_session\ofc_kdp_debugger.py --regs --host 192.168.10.200
   python live_session\ofc_kdp_debugger.py --backtrace --host 192.168.10.200
   ```
3. **Start the `GDB RSP` TCP bridge on `127.0.0.1:41140`:**
   ```powershell
   python live_session\ofc_kdp_debugger.py --gdb-bridge 127.0.0.1:41140 --host 192.168.10.200
   ```
4. **Attach `gdb-multiarch` or `lldb` (from WSL / Linux host):**
   ```sh
   gdb-multiarch captures/ml_ppc_10_8_5_dissection/extracted_bins/mach_kernel \
     -ex "set architecture powerpc:common" \
     -ex "target remote 127.0.0.1:41140"
   ```
   ```sh
   lldb captures/ml_ppc_10_8_5_dissection/extracted_bins/mach_kernel \
     -o "gdb-remote 127.0.0.1:41140"
   ```

*(Supported GDB RSP packets: `?`, `g`, `G`, `m`, `M`, `c`, `s`, `Z0`, `z0`, `qSupported`, `qAttached`, `Hg`/`Hc`, `D`, `k` with `$data#cc` framing and `+`/`-` ACK.)*

---

## Project-Goal Significance & High-Impact Takeaways

1. **Live Source-Free Kernel Debugging Across Both OSes:** Because `10.5.8` and `10.8.5-OFC1` run on the exact same `PowerMac11,2` Ethernet link without FireWire serial hardware, a pure-Python `KDP` + `GDB RSP` bridge gives instant register dumps, breakpoints, and symbolized kernel+kext backtraces over the existing cable.
2. **Real `mach_kernel` + Live `108`-Kext Symbol Resolution:** Pairing `LC_SYMTAB` (`36,361` defined symbols out of `76,288` entries) with live `kextstat` ranges from `live_10_8_5_ofc1_boot_report.json` resolves both kernel and kext frames (e.g. `AppleBCM5701Ethernet+0x100`) automatically with zero external tools.
3. **Standard `gdb-multiarch` / `lldb` Workflow:** Exposing `UDP :41139` through a localhost `GDB RSP` bridge unlocks modern interactive debugging for `xnu-ml-ppc-kt` panics, `reroute` transitions, and kext bring-up.

---




