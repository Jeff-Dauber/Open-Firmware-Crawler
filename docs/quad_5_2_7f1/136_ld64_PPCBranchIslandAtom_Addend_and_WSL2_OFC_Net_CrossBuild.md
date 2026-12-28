# Dossier 136: `ld64-253.9` `PPCBranchIslandAtom` Addend/Offset Bugs & WSL2 32-Core `OFC-Net.app` Bring-Up

- **Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP` @ `2.50 GHz`, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)
- **Host Cross-Toolchain:** Ubuntu WSL2 (`32` logical CPUs, `15 GiB` RAM), `GCC 12.4.0` (`powerpc-apple-darwin10-{gcc,g++}`), `tpoechtrager/cctools-port` `877.8-ld64-253.9-ppc`, `MacOSX10.5.sdk`, `-O2 -mcpu=7450 -mtune=970 -maltivec`, `-static-libstdc++ -static-libgcc`, bundled `@executable_path/libatomic.1.dylib`.
- **Patch Artifact:** [ld64_253_9_ppc_branch_island.patch](../../build-system/wsl-cross/ld64_253_9_ppc_branch_island.patch)

---

## 1. Root Causes Found & Fixed in `ld64-253.9` (`branch_island.cpp`)

Linking the 95 MB `XUL` Mach-O PPC32 dylib built by `GCC 12.4.0` exposed **three** real bugs in `ld64-253.9`'s `cctools/ld64/src/ld/passes/branch_island.cpp`:

1. **Cross-section `±16 MB` branches between `__TEXT/__text` and `__TEXT/__text_cold`/`__text_hot`:**
   - Symptom: `ld: bl PPC branch out of range (65220436 max is +/-16MB): from ...EnsureCapacity... (0x000078C0) to __Z12NS_ABORT_OOMm (0x03E3A918)`.
   - Cause: GCC 12 places cold/hot code in `__text_cold` / `__text_hot`, which `ld64` lays out after `__text` (`65 MB` away). `makeIslandsForSection()` only inserts `PPCBranchIslandAtom` chains within a single code section.
   - Fix: In `doPass()`, for `CPU_TYPE_POWERPC`, move all atoms from `__TEXT/__text_cold` and `__TEXT/__text_hot` into `__TEXT/__text` before `makeIslandsForSection()` runs (preserving relative PIC-safe island chains).

2. **Caller `kindAddAddend` NOT zeroed when redirecting a branch to a branch island:**
   - Symptom: Both `powerfox --version` and `xpcshell -e 'print(1+1)'` crashed with `SIGBUS` (`si_addr = 0x14`) inside `stagefright::VectorImpl::VectorImpl` called from `stagefright::AAtomizer::AAtomizer()` during `dyld::doModInitFunctions`.
   - Forensic proof:
     - In `Unified_cpp_media_libstagefright1.o`: `000027a4 bl saveGPR+0x2c`
     - In linked `XUL`: `00024244 bl _strncmp.island` → `_strncmp.island.2` → `_strncmp.island.3` → `_strncmp.island.4` → libc `_strncmp` stub!
     - Symbol table proof: `0x00e01300` = `saveGPR_plus_44.island.0`, `0x00e0132c` = `_strncmp.island` (`0x00e01300 + 0x2c == 0x00e0132c`!).
   - Cause: `branch_island.cpp` rewrote `fixupWithTarget->u.target` to point to the island atom (which already targets `finalTarget.atom + finalTarget.offset`), but left the caller's `ld::Fixup::kindAddAddend` (`+0x2c`) intact — jumping `0x2c` bytes past the island into a completely unrelated island!
   - Fix: Track `ld::Fixup* fixupWithAddend` for `ld::Fixup::kindAddAddend` and zero `fixupWithAddend->u.addend = 0` at all three island-redirect sites.

3. **`PPCBranchIslandAtom::copyRawContent()` dropped `_finalTarget.offset`:**
   - Cause: Line 80 computed `displacement = _target->finalAddress() - this->finalAddress()`, ignoring `_finalTarget.offset` when jumping straight to the final atom (`_target->contentType() != ld::Atom::typeBranchIsland`).
   - Fix: Add `((_target->contentType() == ld::Atom::typeBranchIsland) ? 0 : _finalTarget.offset)` to `displacement`.

---

## 2. Live Verification on `PowerMac11,2` (`Mac OS X 10.8.5-OFC1`)

- **Build time:** ~`15 min` full compile on 32-core WSL2 (vs. `3–4+ hr` on the thermally-throttled Quad hitting `89–91°C` at `-j2`).
- **Smoke tests (exit `0`, zero `SIGILL` / `SIGBUS` / `SIGSEGV`):**
  - `xpcshell -e "print(1+1)"` → **`2`**
  - `powerfox --version` → **`Jazzzny PowerFox 52.9.0`**
- **Standalone bundle:** Dereferenced symlinks (`67 MB` `.tar.gz`), bundled `libatomic.1.dylib` rewritten to `@executable_path/libatomic.1.dylib`, zero `libstdc++` / `libgcc_s` dependencies.
- **Live `35 s` `fast_sw` `www.cnn.com` benchmark** (`captures/powerfox_cnn_trace/fast_sw_20261222_205905/summary.json`, `ofc_mach_debugger.py` `ok=true`, `0` crashes / `0` `SIGILL` / `0` `HAL` / `0` `malloc` errors):

| Metric | Stock `PowerFox` (`98857`) | WSL2 `OFC-Net.app` (`1820`) | Delta |
|---|---:|---:|---:|
| **`th[0]` `user_s`** | `74.197 s` | **`26.957 s`** | **`-64%`** |
| **`th[0]` `hold_ms`** | `4.992 ms [TRUNC]` | **`2.973 ms`** | **`-40%`** |
| **`syscalls_mach`** | `183,296` | **`9,578`** | **`-95%`** |
| **`pageins`** | `16,149` | **`956`** | **`-94%`** |
| **`messages_sent`** | `17,320` | **`3,460`** | **`-80%`** |
| **`csw`** | `64,155` | **`26,208`** | **`-59%`** |
| **`syscalls_unix`** | `125,718` | **`62,829`** | **`-50%`** |
| **`mutex_wait_samples`** | `33` | **`27`** | **`-18%`** |

### Companion Live TLS Benchmark (`OpenSSL 3.6.5` / `stunnel 5.78`, `1` core, Worker 1)
- `ChaCha20-Poly1305` AltiVec (`OPENSSL_ppccap=0xb`): **`191.0 MB/s`** on `16 KB` records (**`2.49×`** scalar `76.6 MB/s`, **`8.8×`** faster than `AES-128-GCM` `21.7 MB/s`).
- `X25519` ECDH: **`546.0 op/s`** (`1.8 ms`/op, **`4.28×`** faster than `P-384` `127.5 op/s`).

---

## Project-Goal Significance & High-Impact Takeaways

- **Unblocks rapid `OFC-Net` & PPC Darwin development:** Cuts full clean browser builds from **3–4+ hours (thermal throttling at 89–91°C)** down to **~15 minutes** on the 32-core host while keeping the G5 Quad cool and free for live hardware/driver testing.
- **Fixes a severe silent linker corruption class in `ld64-253.9`:** Any PPC32 binary over `16 MB` linked with `ld64-253.9` (including Gecko/XUL, LLVM, or large modern C++ ports) that branches to `symbol+offset` (especially `saveGPR+N` / `restGPR+N`) gets silently redirected into neighboring branch islands unless `kindAddAddend` is cleared and `_finalTarget.offset` is applied.
- **Immediate measured win on real hardware:** First working WSL2-built `OFC-Net.app` achieves **`-64%` main-thread CPU time, `-95%` Mach syscalls, and `-94%` pageins** on `www.cnn.com` even *before* wiring the `OpenSSL 3.6.5` `ChaCha20-Poly1305` TLS proxy or investigating `ImageLoader::findExportedSymbolInDependentImagesExcept` (`212` samples).

---


