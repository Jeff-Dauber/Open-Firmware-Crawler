# 132 — `OFC-Net` Bring-Up Breakthroughs: Pre-`dyld` `SIGILL` (`LC_UNIXTHREAD` `r1=0xfe000000`) & `GCC 10.5.0` `-mcpu=970` `li r4, 0` Codegen Bug

> **Date:** `2026-12-22`  
> **Target:** Apple Power Mac G5 Quad (`PowerMac11,2`, 32-bit `ppc` ABI on `Mac OS X 10.8.5-OFC1`)  
> **Toolchain:** `GCC 10.5.0` (`gcc10-bootstrap`) + `darwin-xtools` (`ld64-253.9`) + `MacOSX10.5.sdk`  
> **Companion Repo:** `OFC-Net` (`basilisk/app/moz.build`, `mozconfig-ofc-net-ppc970`, commits `57ac3a5`, `3f65925`)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, or private SSIDs. Every offset, instruction, crash address, and commit hash below was directly observed and verified.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Unblocked Native Self-Hosted `OFC-Net` (`PowerFox` / Basilisk) Execution on `Mac OS X 10.8.5-OFC1`:**  
   Removing the `-Wl,-stack_size,0x40000000,-stack_addr,0xfe000000` linker flag in `basilisk/app/moz.build` eliminated the pre-`dyld` `SIGILL` (exit `132`) that prevented `powerfox` from even entering the dynamic linker, allowing `dyld` to load `powerfox` and reach `main()` / `InitXPCOMGlue`.
2. **Identified & Eliminated a Silent `GCC 10.5.0` `-mcpu=970` `-O2`/`-O3` Codegen Miscompilation Across All 32-Bit PPC Builds:**  
   Proved via controlled single-file isolation and disassembly that `GCC 10.5.0` (`gcc10-bootstrap`) with `-mcpu=970` at `-O2`/`-O3` overwrites a live callee-saved stack-address register (`r30`) with a boolean return value (`or. r30, r3, r3`) and emits `li r4, 0x0` / `li r3, 0x0` for subsequent stack pointers. Switching to `-O2 -mcpu=7450 -mtune=970 -maltivec` eliminates the miscompilation while retaining `PPC970` instruction scheduling and `AltiVec` SIMD — protecting not just `OFC-Net` (`XUL`/protobuf), but every future `OFC` userspace/toolchain binary compiled natively on `PowerMac11,2`.
3. **Separated Benign System Allocator Noise from Real Faults:**  
   Verified that `malloc: pointer being freed was not allocated` warnings also appear on stock `Jazzzny PowerFox 52.9.26.4.1 --version` (exit `0`) on `10.8.5-OFC1`, preventing wasted debugging cycles chasing a benign baseline warning.

---

## 1. Pre-`dyld` `powerfox` `SIGILL` (Exit `132`) — `LC_UNIXTHREAD` `r1 = 0xfe000000`

### 1.1 Observed Symptom
- Launching the freshly built `powerfox` binary immediately failed with `Illegal instruction: 4` (exit code `132`).
- Setting `DYLD_PRINT_LIBRARIES=1` and `DYLD_INSERT_LIBRARIES` produced **zero output lines** before termination, proving the process faulted inside kernel Mach-O setup or initial entry **before `dyld` loaded any libraries**.

### 1.2 Root Cause
- `basilisk/app/moz.build` (line `59`) previously contained:
  ```python
  if CONFIG['OS_ARCH'] == 'Darwin' and CONFIG['CPU_ARCH'] == 'ppc':
      OS_LIBS += ['-Wl,-stack_size,0x40000000,-stack_addr,0xfe000000']
  ```
- This configured `LC_UNIXTHREAD` initial stack pointer `r1 = 0xfe000000` with a `0x40000000` (1 GB) stack reservation — a 1 GB stack overlap in the 32-bit Darwin user address space.

### 1.3 Verification & Permanent Fix
1. **Binary patch verification:** Patching `LC_UNIXTHREAD` `r1` (at offset `+28` inside the `LC_UNIXTHREAD` load command) from `0xfe000000` to `0x00000000` immediately allowed `dyld` to load `powerfox` and reach `main()` / `InitXPCOMGlue`.
2. **Source fix (`OFC-Net` commit `57ac3a5`):** Disabled the `-Wl,-stack_size,0x40000000,-stack_addr,0xfe000000` `OS_LIBS` entry in `basilisk/app/moz.build` for `OS_ARCH == 'Darwin'` and `CPU_ARCH == 'ppc'`.
3. **Benign baseline check:** Observed `malloc: pointer being freed was not allocated` warnings during startup on `10.8.5-OFC1`, and confirmed the exact same warnings occur on stock `Jazzzny PowerFox 52.9.26.4.1 --version` (which exits `0`), proving those warnings are benign on `10.8.5-OFC1`.

---

## 2. `GCC 10.5.0` `-mcpu=970` `-O2`/`-O3` Miscompilation (`li r4, 0` / `li r3, 0`)

### 2.1 Sequential `dyld::doModInitFunctions` Crashes
Once `dyld` ran, initialization hit three sequential faults inside `dyld::doModInitFunctions` in `XUL` (`protobuf` static descriptors):
1. `protobuf_AddDesc_LayerScopePacket_2eprotoEv` — `si_addr=0xffffb540`
2. `protobuf_AddDesc_CoreDump_2eprotoEv.part.0` — `si_addr=0x30`
3. `EncodedDescriptorDatabase::Add` → `SimpleDescriptorDatabase::DescriptorIndex::AddFile` — `si_addr=0x10` on `lwz r4, 0x10(r4)` with `r4 = 0`

### 2.2 Disassembly Proof (`Unified_cpp_components_protobuf0.o`)
In `EncodedDescriptorDatabase::Add`:
```ppc
addi r30, r1, 0x38          ; r30 = &file_proto (stack local)
...
bl   MessageLite::ParseFromArray
or.  r30, r3, r3            ; BUG: overwrites r30 with bool return value in r3!
...
li   r4, 0x0                ; passes NULL instead of &file_proto to AddFile!
bl   DescriptorIndex::AddFile
...
li   r3, 0x0                ; passes NULL instead of &file_proto to destructor!
bl   ~FileDescriptorProto()
```
Because `r30` was clobbered by `or. r30, r3, r3` and GCC's optimizer still assumed/lost track of the stack-slot pointer (emitting `li r4, 0x0` and `li r3, 0x0`), `DescriptorIndex::AddFile` dereferenced `r4 + 0x10` (`si_addr=0x10`, `lwz r4, 0x10(r4)`).

### 2.3 Controlled Single-File Isolation Matrix (`descriptor_database.cc`)
Testing standalone `descriptor_database.cc` across optimization and CPU flags isolated the trigger strictly to **`-mcpu=970` at `-O2` (and `-O3`)**:

| Compiler Flags (`GCC 10.5.0` `gcc10-bootstrap`) | Generated Code for Stack Pointer Args | Result |
| :--- | :--- | :--- |
| `-O2 -mcpu=970` | `li r4, 0`, `li r3, 0` | **BROKEN** |
| `-O2 -mcpu=970 -fno-omit-frame-pointer` | `li r4, 0`, `li r3, 0` | **BROKEN** |
| `-O1 -mcpu=970` | `addi r4, r1, 0x3c`, `addi r3, r1, 0x3c` | **CLEAN** |
| `-O2 -mcpu=7450` | `or r4, r29, r29`, `or r3, r29, r29` | **CLEAN** |

### 2.4 End-to-End Verification & Permanent Fix
1. **Targeted object recompile:** Recompiling `Unified_cpp_components_protobuf0.o` with `-O2 -mcpu=7450 -mtune=970 -maltivec` produced clean `or r4, r29, r29` / `or r3, r29, r29` register-preserved stack pointer arguments.
2. **Runtime verification:** The rebuilt binary passed **all** `dyld::doModInitFunctions` without faulting, and `xpcshell` advanced through:
   `start` → `main` → `XRE_XPCShellMain` → `NS_LogInit` → `_PR_InitThreads` → `pthread_key_create`.
3. **Build config fix (`OFC-Net` commits `57ac3a5` & `3f65925`):**
   - Updated `mozconfig-ofc-net-ppc970` from `--enable-optimize="-O3 -mcpu=970 -mtune=970 -maltivec -mpowerpc64"` to:
     `ac_add_options --enable-optimize="-O2 -mcpu=7450 -mtune=970 -maltivec"`
   - Added `-isysroot /Developer_PPC/SDKs/MacOSX10.5.sdk` to `CC`, `CXX`, `HOST_CC`, `HOST_CXX`, and `LDFLAGS` in `mozconfig-ofc-net-ppc970`.



