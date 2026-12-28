# 156 — Blind Review A: Rust PPC32-Darwin Plan, Native `ppc64`/Linker Scope, Modern Browser Blockers & OS Porting Opportunities

> **Reviewer:** Blind Reviewer A (`Toolchain & Browser Blind Reviewer A`)  
> **Review Target:** [155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md)  
> **Mode:** Independent, blind, read-only audit (no heavy builds, no GPU use, no edits to `OFC-Net`, no access to other reviewer outputs).  
> **Date:** 2026-12-23

---

## Executive Summary

[155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md) is fundamentally sound in its toolchain inventory and its three-path strategy (**Path C `w2c2` first, Path A `rustc_codegen_gcc` long-term, Path B `mrustc` fallback**). Every core WSL2 filesystem and SDK fact checked out verbatim.

However, the dossier has **five concrete technical blind spots / risks** that should be fixed before Phase 1 execution:
1. **`-mcpu=970` miscompilation hazard** baked into the target JSON and Step 1C (our working `OFC-Net` GCC `12.4.0` standard is **`-mcpu=7450 -mtune=970 -maltivec`**; see [132_](quad_5_2_7f1/132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md) & [136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md)).
2. **Missing `ld64-253.9` patch awareness** ([ld64_253_9_ppc_branch_island.patch](../build-system/wsl-cross/ld64_253_9_ppc_branch_island.patch)) — and that patch only guards `CPU_TYPE_POWERPC`, **not `CPU_TYPE_POWERPC64`**.
3. **Target JSON & Step 1C CLI errors** (`--target` belongs on the `cargo` CLI for `-Z build-std`, verify GCC accepts `-arch ppc` vs `-m32`, `target-pointer-width` JSON type, and `max-atomic-width: 32` breaks `AtomicU64`-dependent crates unless bridged to `libatomic.a`).
4. **Conflating `reroute64` (x86_64 translator) with native `ppc64`** — a native `ppc64` CLI/IPC helper does **not** run under stripped `reroute64`.
5. **Understating two costs:** (a) merging `rustc_codegen_gcc`'s modern GCC fork with Darwin `cctools`/Mach-O patches in Path A, and (b) `w2c2` big-endian overhead (`2×–5×` is more realistic than `1.2×–2×` for memory-heavy parsers/codecs without SIMD).

---

## 1. Critique of `155_Rust_PPC32_Darwin_Port_Plan.md`

### 1.1 Verified Accurate (Read-Only WSL2 Check)
- `/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc` is **GCC 12.4.0** (`--enable-languages=c,c++,objc,obj-c++ --enable-libatomic --disable-multilib --disable-bootstrap`), with **no `libgccjit`** anywhere in `/root/ofc_ppc_cross/` or `/usr/lib`.
- `cctools-port` commit `c35ae64`, `ld64-253.9` (`configured to support archs: ... i386 x86_64 x86_64h ppc ppc750 ppc7400 ppc7450 ppc970 ppc64`), `cctools-877.8` gas `1.38`, stub `dsymutil` (`#!/bin/sh; exit 0`).
- `MacOSX10.5.sdk` fat slices confirmed **`ppc7400 ppc64 i386 x86_64`** on `libSystem.B.dylib`, `AppKit`, and `Carbon`.
- Default `__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__` is indeed **`1060`** (must pass `MACOSX_DEPLOYMENT_TARGET=10.5`).
- `posix_memalign`, `clock_gettime`, `getentropy`, `arc4random_buf` are **all absent** from `MacOSX10.5.sdk/usr/include/`.
- `libemutls_w.a` exists in `/root/ofc_ppc_cross/lib/gcc/powerpc-apple-darwin10/12.4.0/`.
- No `rustc`/`cargo`/`rustup` installed in WSL2; host GCC is `15.2.0`; `ffmpeg-6.1.2` source tarball is already staged in `/root/ofc_ppc_src/`.
- The **`w2c2` (big-endian safe) vs WABT `wasm2c` (LE-biased)** callout is 100% right and saves real debugging time.

### 1.2 Blind Spots, Inaccuracies & Faster Shortcuts

| Area | Issue in `155` | Fix / Recommendation |
| --- | --- | --- |
| **CPU flags (`-mcpu=970`)** | Target JSON & Step 1C hardcode `-mcpu=970 -maltivec`. In [132_](quad_5_2_7f1/132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md), `GCC 10.5.0` silently clobbered `r30` with `li r4, 0` / `li r3, 0` at `-O2`/`-O3 -mcpu=970`; [136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md) builds `OFC-Net` with **`-mcpu=7450 -mtune=970 -maltivec`** on GCC `12.4.0`. | Default the Rust target JSON and Step 1C harness to **`-mcpu=7450 -mtune=970 -maltivec`** until `-mcpu=970` is regression-tested on the exact `libgccjit` GCC fork. |
| **`ld64-253.9` patches** | Treats `ld64-253.9` (`c35ae64`) as plain stock, omitting our 3 critical `PPCBranchIslandAtom` fixes in [ld64_253_9_ppc_branch_island.patch](../build-system/wsl-cross/ld64_253_9_ppc_branch_island.patch) (`__text_cold`/`__text_hot` merge, `kindAddAddend = 0`, `_finalTarget.offset`). | Explicitly require the patched `ld64-253.9` for any Rust crate/app `>16 MB` (including linking `lib*.a` into `XUL`). Note that `doPass()` currently checks only `CPU_TYPE_POWERPC` (line 65), not `CPU_TYPE_POWERPC64`. |
| **Path A (`rustc_codegen_gcc`) fork tax** | Presents building `rustc_codegen_gcc`'s patched GCC fork with `--target=powerpc-apple-darwin10` as a straightforward configure step. | In practice, `rustc_codegen_gcc` pins a newer GCC fork (GCC 14/15-era `libgccjit`), which must **also** carry Darwin PPC32 Mach-O/`cctools` support (`iains/gcc-darwin-branch` lineage). **Shortcut:** Validate a 20-line standalone `libgccjit` C smoke test emitting a Mach-O `.o` with `_` symbol prefix and `emutls` *before* spending hours building `rustc_codegen_gcc` + `std`. |
| **Why not LLVM?** | Doesn't explicitly explain why there is no Path D (native LLVM). | Add 1 line noting LLVM dropped `powerpc-apple-darwin` (PPC32 Mach-O) years ago; maintaining an out-of-tree LLVM backend is strictly worse than `rustc_codegen_gcc`. |
| **Target JSON details** | Uses `"target-pointer-width": "32"`, `"linker-flavor": "gcc"`, `pre-link-args: ["-arch", "ppc", ...]`, `"max-atomic-width": 32`. | (1) Verify `-arch ppc` vs `-m32` on `powerpc-apple-darwin10-gcc` (plain GNU cross drivers often reject `-arch`). (2) Modern nightlies expect integer `target-pointer-width: 32` and `is-like-darwin`. (3) Never pass `-stack_size,0x40000000,-stack_addr,0xfe000000` (causes pre-`dyld` `SIGILL` per [132_](quad_5_2_7f1/132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md)). (4) `max-atomic-width: 32` breaks `AtomicU64`-using crates (`tokio`, `tracing`, `parking_lot`); plan `libatomic.a` or `portable-atomic` explicitly. |
| **Step 1C Cargo invocation** | Passes `--target=/root/ofc_rust_poc/powerpc-apple-darwin10.json` inside `RUSTFLAGS` instead of on the `cargo` CLI. | Move `--target /root/ofc_rust_poc/powerpc-apple-darwin10.json` to `cargo build --release --target ... -Z build-std=core` so `build-std` and `target/powerpc-apple-darwin10/release/` resolve properly. |
| **Step 1B test coverage** | Only tests `u32` add/swap. Won't catch `i128`, `u64`, ABI struct-spill, or float/AltiVec bugs. | Expand `hello_ppc` to cover: (a) `u64`/`i64` mul/div/shifts, (b) `i128`/`u128` (`__divti3`/`__multi3` libcalls), (c) `AtomicU32` (+ link check for `AtomicU64`), (d) >8-arg struct pass + C callback, (e) `f32`/`f64` + 16-byte Darwin stack alignment. |
| **Path B (`mrustc`) role** | Calls `mrustc` a ~1.90/1.91 fallback. | Accurate for bootstrap lineage, **but** `mrustc` skips borrow-checking and has weaker `cargo`/proc-macro UX. Position it strictly as a **bootstrap / audit / single-crate transpiler**, not a daily-driver workflow. |
| **Path C (`w2c2`) perf estimate** | Estimates `~1.2×–2×` overhead. | On big-endian PPC32, linear-memory bounds checks + endian byte-swaps in memory-heavy parsers/codecs more realistically run **`2×–5×`** slower than native C unless hot loops reduce to `lwbrx`/`stwbrx`. Still the unbeatable Phase 0/1 win for non-hot-path crates (ASN.1, JSON, TOML, crypto framing, cert parsing). |
| **`ppc64` vs `reroute64` framing** | Section 3 argues `ppc64` interop is harder because `reroute64` is stripped (`0` symbols). | **Clarification:** `reroute` (`ppc32`) and `reroute64` (`ppc64`) are the **`i386`/`x86_64` binary translators**, *not* the native PPC64 ABI. A native `ppc64` CLI/IPC helper does **not** run under `reroute64` at all! Native `ppc64` is deferred mainly because (a) GCC is `--disable-multilib`, and (b) GUI/Carbon frameworks stay 32-bit `ppc` on `10.8.5-OFC1`. |

---

## 2. Scoping Native `ppc64` + `10.8.5-OFC1` x86 Linker/Translator (Toolchain & Linker View)

| Layer | Current Status | What's Needed for Native `ppc64` | What's Needed for `i386`/`x86_64` (`reroute`/`reroute64`) |
| --- | --- | --- | --- |
| **`ld64-253.9`** | Supports `ppc`, `ppc970`, `ppc64`, `i386`, `x86_64`, `x86_64h`. Patched for `CPU_TYPE_POWERPC` branch islands ([136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md)). | Extend `branch_island.cpp` `doPass()` line 65 from `CPU_TYPE_POWERPC` to `CPU_TYPE_POWERPC || CPU_TYPE_POWERPC64`, and verify `ppc64` branch-island addends for binaries `>16 MB`. | Already links `i386`/`x86_64` Mach-O cleanly; no PPC island patch needed for x86 slices. |
| **`cctools-877.8`** | `as`, `ar`, `ranlib`, `lipo`, `otool`, `install_name_tool` work across PPC/PPC64/x86/x86_64. | None for basic `ppc64` assembly/archiving; verify `-arch ppc64` gas directive handling. | `lipo` already bundles `ppc` + `ppc64` + `i386` + `x86_64` into fat Mach-O binaries. |
| **GCC `12.4.0` multilib** | `--disable-multilib` (`ppc` only). | Build a **separate** prefix (e.g., `/root/ofc_ppc64_cross/` or multilib rebuild) targeting `powerpc64-apple-darwin10` with `libgcc`, `libatomic`, `libstdc++`. `MacOSX10.5.sdk` already ships `ppc64` slices for `libSystem.B.dylib`, `AppKit`, and `Carbon`. | Separate x86_64 Darwin cross-compiler (`clang`/osxcross) is only needed if deliberately targeting `reroute64` — **avoid** for anything we have source for. |
| **`10.8.5-OFC1` runtime bridge** | `xnu-ml-ppc-kt` (`kern_exec.c`) routes `i386` → `reroute`, `x86_64` → `reroute64` (static `ppc64`, `441.58 MB` `__DATA` JIT arena, `0` `popcntb`/`dcbz`/`dcbt`/`dcbf`, only `142` AltiVec ops per [132_reroute64](quad_5_2_7f1/132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md)). | Native `ppc64` **bypasses `reroute64` completely**. Best suited for **headless CLI/IPC workers** needing `>3–3.5 GB` virtual address space or heavy 64-bit integer arithmetic (`mulld`). | Reserve `reroute`/`reroute64` strictly for closed-source `10.8.5` userland binaries. For source builds, native `ppc` (`-mcpu=7450 -mtune=970 -maltivec`) beats `reroute64` by a wide margin (`4.1×–12.6×` faster in TLS benchmarks). |

**Bottom line for `ppc64`:** Don't rebuild `/root/ofc_ppc_cross/` in place. Adding a *separate* `powerpc64-apple-darwin10` GCC `12.4.0` C/C++ cross-compiler + the 1-line `CPU_TYPE_POWERPC64` `ld64` check is **low effort** whenever we want a headless `ppc64` daemon, worker, or build/transcode tool that breaks the 4 GB VA ceiling.

---

## 3. Beyond Rust: What Else Blocks Modern Browsers on `10.8.5-OFC1`

Even if we had a flawless native nightly `rustc` tomorrow, Rust is **not** the only—or even the largest—blocker to modern browsers on `PowerMac11,2`:

| Blocker | `OFC-Net` (UXP / Goanna) | Ladybird | WebKit (modern) | Firefox (modern ESR) | Chromium / Blink |
| --- | --- | --- | --- | --- | --- |
| **Rust requirement** | None (C++) | None (C++20/23) | Minimal / optional | **Hard blocker** (Stylo, `neqo`, `webrender`, `rlbox`) | Growing (moderate-high) |
| **C++ standard / stdlib** | C++11/14 (`libstdc++` static OK) | **C++20/23** (GCC 12.4 covers most C++20; Darwin 10.5 SDK syscalls need shims) | **C++20** + Darwin `10.15+` SDK APIs | **C++20** + heavy Rust FFI | **C++20/23** + `libc++` hard assumptions |
| **JS JIT on PPC32 BE** | Working PPC32 JIT heritage | Interpreter / evolving JIT | No PPC32 BE JSC JIT (interpreter fallback) | SpiderMonkey dropped PPC32 | **No PPC32 BE V8** (LE-focused `ppc64le`) |
| **Graphics / Skia / GPU** | Cairo / legacy GL 2.1 (works on `10.8.5-OFC1`) | Skia (LE + modern GL/Vulkan assumptions) | CoreGraphics / GLES / Metal-leaning | WebRender (needs GL3+/Rust/GPU) | Skia + ANGLE + **Metal/Vulkan/GLES3** |
| **IPC & Sandbox** | Single-process friendly | Simple multi-process (POSIX) | XPC / modern Seatbelt | Sandbox expects newer XNU/macOS | **Mojo + modern Seatbelt/Mach** |
| **Media codecs (`AV1`/`VP9`/`HEVC`)** | `ffvpx` C + AltiVec | `ffmpeg` / `libaom` C fallback | Apple `VideoToolbox` (absent on `10.5/10.8 PPC`) | `dav1d` C fallback | `dav1d`/HW decode expected |
| **4 GB VA limit (`ppc32`)** | Fits comfortably today | OK with multi-process | Tight on heavy sites | **Severe** (`XUL` + WebRender + JS heap) | **Severe** (V8 + Skia + GPU) |
| **Big-endian assumptions** | Mostly paid down | Low-medium (young codebase, fixable) | Medium (typed arrays, codecs) | High (`webrender`, `gfx`, `js`) | **Very high** (Skia, V8, IPC, WASM) |
| **Running `x86_64` via `reroute64`** | N/A (native `ppc`) | Unusable perf (missing SSE4/AVX) | Double-JIT (`X64_JSC_JIT`) + `dcbst`/`icbi` storms | Unusable perf | **Blocked** (missing `SSE4.1`/`SSE4.2`/`POPCNT`/`AVX`) |

**Strategic verdict:**
1. **Keep `OFC-Net` (UXP) as the #1 daily-driver browser.** Every `10.8.5-OFC1` perf win (GCC `12.4.0` + patched `ld64-253.9` + AltiVec + `OpenSSL 3.6.5` TLS proxy + `w2c2` Rust decoders where useful) compounds directly here.
2. **If exploring a *second*, modern engine:** **Ladybird** (pure C++20, no Rust blocker, clean POSIX-style IPC) is the highest-learning-value greenfield port to test GCC `12.4.0` C++20 + optional `ppc64` content worker — **not** Chromium or modern Firefox.
3. **Where `ppc64` actually matters for browsers:** A **32-bit `ppc` Cocoa UI shell + headless `ppc64` content/JS/media IPC worker** is the clean hybrid architecture if a future browser port hits the `~2.5–3.0 GB` `ppc32` process wall.

---

## 4. OS Porting Opportunities Unlocked by the Upgraded Toolchain

With `GCC 12.4.0` (C++20, `libatomic`, `-static-libstdc++`, patched `ld64-253.9`) on 32-core WSL2, plus `w2c2` / future `rustc_codegen_gcc` and optional `ppc64` multilib:

- **Modern TLS & Networking Stack (`10.8.5-OFC1` & `10.5.8`):** Native `OpenSSL 3.6.5` / `LibreSSL`, `curl`, `nghttp2` (`HTTP/2`), `stunnel`, and targeted Rust TLS/ASN.1/HTTP parsers (via `w2c2` first, native Rust later) without relying on slow `reroute64` `x86_64` binaries.
- **Media & Compression:** `ffmpeg 6.1.2` (already staged in `/root/ofc_ppc_src/`), `libwebp`, `dav1d` (C + optional AltiVec), `zstd`, `brotli`, `libjxl` — giving both `OFC-Net` and standalone G5 media players modern formats.
- **Modern CLI & Developer Ecosystem (`OFC-Store`):** Cross-compiled in minutes on 32-core WSL2 instead of hours at 90 °C on the Quad: `git`, `python 3.12+`, `sqlite3`, `openssh`, `tmux`, `jq`, and (once Rust lands) `ripgrep`, `fd`, `bat`.
- **Headless `ppc64` Workers:** Databases, media transcoders, local build/indexers, and future browser content/decode workers that legitimately need `>3.5 GB` RAM or native 64-bit integer throughput while leaving GUI apps safely in `ppc32`.
