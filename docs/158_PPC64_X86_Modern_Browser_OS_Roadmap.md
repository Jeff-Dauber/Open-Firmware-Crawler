# 158 — Native `ppc64`, `reroute`/`reroute64` x86 Bridge, Modern Browser & OS Porting Roadmap

> **Scope:** Expansion of [155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md) covering: (1) native `ppc64` + `reroute`/`reroute64` x86 translator architecture on `Mac OS X 10.8.5-OFC1`, (2) what is required beyond Rust for a *more modern* browser (`ppc32` vs `ppc64` vs `i386`/`x86_64`), and (3) concrete OS porting opportunities enabled by the new toolchain.  
> **Grounded Data:** Read-only WSL2 audit of `/root/ofc_ppc_cross/` + `MacOSX10.5.sdk` (`lipo`/`nm`), plus repo docs [80_](quad_5_2_7f1/80_Max_Feasible_OSX_Port_Roadmap_Kext_Sources_and_Reroute_SSE4_Upgrade.md), [84_](quad_5_2_7f1/84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md), [85_](quad_5_2_7f1/85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md), and [State.md](../State.md).  
> **Constraints:** Zero heavy builds, zero GPU usage, `OFC-Net` untouched.

---

## 1. Moving to Native `ppc64` + Our `x86`/`x86_64` Translator (`reroute` / `reroute64`)

### 1.1 Empirical `MacOSX10.5.sdk` Slice & Export Audit (`ppc7400` vs `ppc64`)
Measured read-only in WSL2 with `powerpc-apple-darwin10-lipo -info` and `powerpc-apple-darwin10-nm -arch <arch> -gU`:

| Library / Framework | Fat Slices (`lipo -info`) | `ppc7400` Exports | `ppc64` Exports | Delta / Takeaway |
| :--- | :--- | ---: | ---: | :--- |
| **`usr/lib/libSystem.B.dylib`** | `ppc7400 ppc64 i386 x86_64` | `4,073` | `3,791` | `−282` legacy 32-bit symbols; core POSIX/Mach intact |
| **`usr/lib/libstdc++.6.dylib`** | `ppc7400 i386 ppc64 x86_64` | — | — | GCC libstdc++ only (legacy C++98/03 ABI) |
| **`usr/lib/libc++.1.dylib`** | **MISSING** | `0` | `0` | **Absent in `10.5.sdk`** (introduced in OS X `10.7`) |
| **`AppKit.framework`** | `ppc7400 ppc64 i386 x86_64` | `4,003` | `6,675` | ObjC 2.0 runtime/metadata adds symbols in `ppc64` |
| **`CoreFoundation.framework`** | `ppc7400 ppc64 i386 x86_64` | `1,939` | `1,600` | `−339` legacy symbols |
| **`OpenGL.framework`** | `ppc7400 ppc64 i386 x86_64` | `65` | `63` | Near-parity C entry points |
| **`Security.framework`** | `i386 ppc7400 ppc64 x86_64` | — | — | Legacy `10.5` TLS (no TLS 1.3; use OpenSSL/NSS/rustls) |
| **`WebKit` / `JavaScriptCore`** | `ppc7400 ppc64 i386 x86_64` | — | — | Vintage `10.5` WebKit only (too old for modern web) |
| **`Carbon.framework`** | `ppc7400 ppc64 i386 x86_64` | `4` | `2` | Umbrella; legacy HIToolbox/QD APIs are 32-bit only |
| **`ApplicationServices.framework`** | `ppc7400 ppc64 i386 x86_64` | **`1,514`** | **`2`** | **Major cliff:** 32-bit legacy re-exports stripped in `ppc64` |
| **`QuickTime.framework`** | **`i386 ppc7400`** | — | **`0` (NO SLICE)** | **Hard 32-bit only** (no `ppc64`, no `x86_64`) |

> **Important nuance:** In `10.8.5-OFC1`, our `extracted_bins/` census ([85_](quad_5_2_7f1/85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md)) proved `0` fat binaries across the `91` sampled Mach-Os: `45` are thin `ppc`, `41` are thin `x86_64`, and `5` are thin `i386` (translated via `reroute`/`reroute64`). The `10.5.sdk` table above governs **native PPC** linking, not what `10.8.5-OFC1`'s `x86_64` userland frameworks already expose.

### 1.2 Exact Toolchain Changes Required for Native `ppc64`
1. **GCC target libraries (`--disable-multilib` is the blocker):**
   - Current `/root/ofc_ppc_cross/` GCC `12.4.0` has `-print-multi-lib` = `.;` — zero `ppc64` `libgcc`, `libatomic`, or `libstdc++`.
   - **Option 1 (cleaner, lower risk):** Build a separate `powerpc64-apple-darwin10` GCC `12.4.0` into `/root/ofc_ppc64_cross/` reusing the exact same `cctools-port` `ld64-253.9` (which **already** supports `ppc64`!) and `as` (`cctools-877.8`).
   - **Option 2:** Rebuild with `--enable-multilib` (adds `ppc64/` subdir inside `powerpc-apple-darwin10/lib/`), allowing `-arch ppc -arch ppc64` universal builds via `lipo`.
2. **`ld64-253.9` & `lipo` flags (PATCH WARNING):**
   - Our `ld64-253.9` includes `tools/cross_ppc_wsl/ld64_253_9_ppc_branch_island.patch` (`136_`), **but line 65 only guards `CPU_TYPE_POWERPC`, NOT `CPU_TYPE_POWERPC64`**. Extend that 1-line check to include `CPU_TYPE_POWERPC64` before linking >16 MB `ppc64` binaries!
   - Thin `ppc64`: `-mcpu=7450 -mtune=970` (safe PPC32) vs `-arch ppc64 -mmacosx-version-min=10.5 -isysroot .../MacOSX10.5.sdk` (test `-mcpu=970` regression suite on any `ppc64` GCC build).
   - Fat universal (`ppc` + `ppc64`): compile each slice separately and merge with `powerpc-apple-darwin10-lipo -create out_ppc out_ppc64 -output out_fat`.
3. **C++ Standard Library (`libc++` gap):**
   - For modern C++17/20/23, GCC `12.4.0`'s own `libstdc++.6.dylib` / static `libstdc++.a` is far newer than `10.5.sdk`'s system `libstdc++.6.dylib`. Ship/bundle GCC's `libstdc++.6.dylib` (with `@executable_path` / `@rpath`) or link statically where licensing/ABI permits — do **not** rely on `10.5.sdk`'s `libstdc++`.

### 1.3 `reroute` vs `reroute64` (Reversibility & Purpose)
From our empirical Mach-O audit ([84_](quad_5_2_7f1/84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md), [85_](quad_5_2_7f1/85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md)):

| Binary | Size | Mach-O Arch | `LC_SYMTAB` Symbols | Role & Current ISA Ceiling |
| :--- | ---: | :--- | ---: | :--- |
| **`usr/libexec/reroute/reroute`** | `1.65 MB` | `0xFEEDFACE` (`PPC32 BE`) | **`7,054`** (`98 KB` strtab) | Translates `i386` (32-bit x86) binaries; **high reversibility** |
| **`usr/libexec/reroute/reroute64`** | `1.02 MB` | `0xFEEDFACF` (`PPC64 BE`) | `0` in header (`LC_SYMTAB`), **but `99.807%` already disassembled (`131_`/`132_`: `151,391/151,684` insns, `270` funcs, `69` toggles, `libreroute_tls.dylib`)** | Translates `x86_64` binaries (`10.8.5-OFC1` userland); **note:** native `ppc64` CLI/IPC workers bypass `reroute64` completely! |

- **Current `usr/libexec/reroute/` capability census (`49` binaries, `206` env toggles):**
  - Present: `dyld=1,489`, `shared cache=49`, `syscall=46`, `mmap=42`, `AES=23`, `SSE3=21`, `mach_trap=5`, `SSSE3=3`, `CPUID=2`, `DCBZ=1`.
  - **Missing:** **`SSE4=0`, `POPCNT=0`, `AVX=0`**.
- **What this means:** `reroute64` stops right at `SSSE3`. Any modern `x86_64` macOS app or browser compiled with `-msse4.1`/`-msse4.2`/`-mpopcnt` (or AVX) will hit illegal-instruction traps until those handlers + `CPUID.01H` bits (`ECX` 19/20/23) are added to `reroute64`.

### 1.4 What Breaks on `10.8.5-OFC1` If You Push `ppc64` Too Hard
- **GUI frameworks:** `QuickTime` has no `ppc64` slice; `ApplicationServices` loses `1,512` of `1,514` legacy re-exports; Carbon UI/HIToolbox/QuickDraw are 32-bit only. Even when native `10.5.sdk` `AppKit` has `ppc64`, `10.8.5-OFC1`'s live `WindowServer`/frameworks are built around the **`ppc32` + `reroute64` (`x86_64`)** hybrid.
- **Kernel/ABI boundary:** `mach_kernel` is `0xFEEDFACE` (**`PPC32 BE`, sub `11` PPC970**, `76,288` symbols). All kexts (`GeForcePPC`, `AppleSMU`, etc.) are **`PPC32` `MH_OBJECT`**. Only **userspace** processes can be `ppc64` — kexts remain strictly `ppc32`.
- **Universal fat binaries:** Fine on disk (`lipo`), **except** `10.8.5-OFC1` only benefits from `ppc64` when an executable explicitly needs `>3–3.5 GB` VA space and sticks to POSIX/`libSystem`/headless compute APIs.

---

## 2. Beyond Rust — What Else Is Needed for a *More Modern* Browser?

Comparing the three execution lanes on `10.8.5-OFC1` (`PowerMac11,2`, `4× PPC970MP @ 2.50 GHz`, `GeForce 6600` OpenGL / non-Metal):

| Dimension | Native `ppc32` (`-mcpu=970 -maltivec`) | Native `ppc64` (`LP64`) | Translated `x86_64` (`reroute64`) |
| :--- | :--- | :--- | :--- |
| **Address space (VA)** | ~3–3.5 GB ceiling (OK with multiprocess tabs) | Full 64-bit VA (**big win** for single-process JS heaps / WASM) | Full 64-bit VA (**already runs** on `10.8.5-OFC1`) |
| **Compiler / C++20/23** | **GCC `12.4.0` ready now** (+ bundled `libstdc++`) | Needs `ppc64` GCC build (easy) | Any Intel macOS `clang` build (`SSE3`/`SSSE3` ceiling!) |
| **Rust support** | `w2c2` now; `rustc_codegen_gcc` next (`155_`) | Same as `ppc32` once `ppc64` GCC built | Standard `x86_64-apple-darwin` `rustc` (if `SSE4=0` respected!) |
| **JS JIT codegen** | Needs PowerPC-32 JIT backend (rare upstream) or interpreter | Needs PowerPC-64 **BE** JIT (also rare; SpiderMonkey/V8 dropped PPC-BE) | **Existing x86_64 JITs work**, *modulo* translator overhead + `SSE4`/`POPCNT` + W^X/ICACHE flush |
| **Sandboxing / IPC** | POSIX pipes/shm/Mach ports (`10.5`/Darwin 12 ABI); **`libdispatch`/GCD missing from `10.5.sdk`** | Same | `reroute64` intercepts syscalls/mmap/Mach traps (`441.6 MB` per-process arena vs ~5 GB usable RAM, `157_`) |
| **Modern TLS / Crypto** | Bundle **OpenSSL 3 / NSS / BoringSSL / rustls** (bypass `10.5` `Security.framework`) | Same (faster 64-bit bigint ops!) | Same, or `x86_64` crypto compiled without `AES-NI`/`AVX` |
| **GPU / Compositing** | **OpenGL only** (no Metal, no WebGPU native); **Software WebRender** or Skia GL/CPU | Same (`NV43` OpenGL ceiling) | OpenGL via `REROUTE_GL_NO_DCBZ=1` safety flag |
| **Best Browser Targets** | **`OFC-Net` (UXP, #1 priority)** + **Ladybird** (greenfield #2: C++20, no Rust, simple POSIX IPC) | **Headless worker processes** (WASM/JS/image decode/TLS) if >3 GB VA needed | Older pre-`SSE4.1` Intel builds, *after* `SSE4.1`/`4.2`/`POPCNT` + weighing `reroute64` double-translation tax vs native `IonJIT` |

### Key Bottlenecks Beyond Rust (Ranked by Impact)
1. **JS Engine JIT (Bigger than Rust!):** Neither `V8`, `SpiderMonkey`, nor `JavaScriptCore` maintains a Tier-1 `PPC32`/`PPC64` **big-endian** JIT. Practically:
   - Either keep a **forked/ported PPC32/PPC64 JIT** (like TenFourFox/OFC-Net's Ion/Baseline lineage), **or**
   - Unlock **`reroute64` `SSE4.1`/`SSE4.2`/`POPCNT`** so stock `x86_64` JITs execute under translation (with `MAP_JIT` / cache-coherency validation).
2. **Modern TLS 1.3 + Root CAs + HTTP/2–3:** Never depend on `MacOSX10.5.sdk`'s `Security.framework`. Statically/locally bundle modern `NSS`, `OpenSSL 3`, or `rustls` (via `w2c2` or native `rustc_codegen_gcc`).
3. **Graphics / Compositor (No Metal):** `GeForce 6600` (`NV43`) limits us to legacy OpenGL + CPU rasterization. `Skia` CPU/GL2, `Cairo`, or **WebRender software** (`swgl`) is mandatory; `Metal`-only compositors (`10.14+`) are a hard architectural wall.
4. **C++20/23 + `libc++`:** Modern `Ladybird`, `Chromium`, and `Firefox` expect C++20 and `std::filesystem`/`<atomic>`/`<chrono>`. Our GCC `12.4.0` already solves C++20 — we just need to ship GCC's `libstdc++.6.dylib` cleanly alongside binaries rather than targeting `10.5.sdk`'s ancient runtime.
5. **Multiprocess Sandboxing & IPC:** On `10.8.5-OFC1`, full macOS `Seatbelt` profiles won't match `10.13+`. Use lightweight POSIX/Unix-socket/Mach-port worker separation first to gain stability and **per-tab 32-bit VA isolation** (which sidesteps the `3–3.5 GB` `ppc32` ceiling!).

---

## 3. OS Porting Opportunities Enabled by This Toolchain

1. **Modernizing `10.8.5-OFC1` Daemons & CLI Tools (`ppc32` / `ppc64`):**
   - Immediate wins already staged in WSL2: native **`OpenSSL 3.6.5` AltiVec (`191 MB/s` vs `76.6 MB/s` scalar)**, `nghttp2`, `curl`, **`ffmpeg 6.1.2` (already staged in `/root/ofc_ppc_src/`)**, `dav1d`/`libwebp`/`zstd`/`brotli`, and fast 32-core WSL2 builds for `OFC-Store` (`git`, `python 3.12+`, `sqlite3`, `openssh`).
   - Optionally add `ppc64` binaries for memory-heavy headless CLI/IPC utilities (after adding `CPU_TYPE_POWERPC64` to the `ld64-253.9` branch-island patch).
2. **Bridging `x86_64` Binaries via `reroute64` Upgrades:**
   - Adding **`SSE4.1` (`ECX` 19)**, **`SSE4.2` (`ECX` 20)**, **`POPCNT` (`ECX` 23, SWAR fallback if `popcntb` traps on `PPC970MP` DD1.1)**, and finishing **`AES-NI`** unlocks **both** `10.12`/`10.13` userland frameworks *and* mainstream Intel macOS CLI/GUI apps (e.g., `Firefox 115 ESR`-class browsers) without rebuilding them from scratch.
   - Because `reroute64` is stripped (`0` syms), instrumenting/extending it should start from **`reroute` (`7,054` syms)** patterns + `ofc_kdp_debugger.py` fault traps.
3. **Rust Userspace Utilities & Library Crates (Zero Kernel Risk):**
   - Ship memory-safe Rust parsers/codecs (`webp`, `avif`, `zstd`, `html5ever`, `rustls`, JSON/TOML configs) directly into **`OFC-Net`** and system tools via **Path C (`w2c2`)** immediately, graduating to **Path A (`rustc_codegen_gcc`)** once `libgccjit` is built.
4. **Rust for `mach_kernel` Kexts? (Not Recommended Yet):**
   - All `PowerMac11,2` kexts are `PPC32` `MH_OBJECT` linked against `IOKit` C++ `OSMetaClass` vtables (`58` free `_RESERVEDIOService*` slots). C/C++ with GCC `12.4.0` remains far safer and cleaner for kexts; Rust is best reserved for **userspace** helpers and libraries that talk to kexts over `IOUserClient`!
5. **Alignment with Post-`10.8.5` OS Roadmap ([80_](quad_5_2_7f1/80_Max_Feasible_OSX_Port_Roadmap_Kext_Sources_and_Reroute_SSE4_Upgrade.md), [85_](quad_5_2_7f1/85_Axis3_10_8_5_Beachhead_Compatibility_Census_and_Candidate_Scoring.md)):**
   - **Track 0 (`10.8.5-OFC2`):** Land Rust `w2c2` codecs + GCC `12.4.0` `libstdc++` bundling + modern TLS stack.
   - **Track 1A (`10.9.5` Mavericks):** Lowest-risk Darwin bump (still pre-`SkyLight`, open-source `launchd-842.92.1`).
   - **Track 1B (`10.11.6` El Capitan):** Milestone #1 (`JHFS+`, OpenGL `CoreGraphics`, strong TLS 1.2).
   - **Track 2 (`10.13.6` High Sierra):** Hard non-Metal PPC ceiling (requires `reroute64` `SSE4.1`/`4.2`/`POPCNT`).

---

## 4. Reconciled Recommendation (`155_` + `156_` + `157_` + `158_`)

Both independent blind reviews (**[156_Blind_Review_A_Rust_PPC64_OS.md](156_Blind_Review_A_Rust_PPC64_OS.md)** and **[157_Blind_Review_B_Rust_PPC64_OS.md](157_Blind_Review_B_Rust_PPC64_OS.md)**) converged on **Approve with Required Corrections** — all critical fixes have now been applied to [155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md) and this document:

1. **Immediate (post-Open Weight):** Use **existing `/root/ofc_ppc_cross/` GCC `12.4.0` (`-O2 -mcpu=7450 -mtune=970 -maltivec`, patched `ld64-253.9`)** for high-ROI native C/C++ upgrades (`OpenSSL 3.6.5`, `ffmpeg 6.1.2`, `OFC-Store` CLI tools) and **stable Rust → `wasm32-unknown-unknown` → `w2c2`** for non-hot BE parsers/codecs (expect `2×–5×` overhead; keep hot TLS/crypto native).
2. **Phase 2 (Native Rust on PPC32-Darwin):** Build isolated `/root/ofc_ppc_gccjit/` wired to `--with-ld=/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-ld`, pass **Gate 0** (20-line C `libgccjit` Mach-O `.o` test for `_` prefix + `emutls`), then run expanded `hello_ppc` (`u64`, `i128`, atomics, >8-arg spill, `f32`/`f64`, 16B stack align) via `cargo +nightly build --target=... -Z build-std=core`. Keep `mrustc` as fallback.
3. **Browser Priority:** **`OFC-Net` (UXP)** stays #1; **Ladybird** (C++20, no Rust, simple POSIX IPC) is the cleanest greenfield #2. Chromium / modern Firefox remain poor ROI on PPC32 BE (`10.8.5-OFC1`) due to missing PPC BE JITs, Skia/Metal/Vulkan, `libdispatch`, and 4 GB VA limits.
4. **`ppc64` & `reroute64`:** Native `ppc64` bypasses `reroute64` completely (and `reroute64` is already `99.807%` disassembled in `131_`/`132_`). Defer `ppc64` until a concrete headless worker exceeds 3–3.5 GB VA; when enabling it, build a separate `powerpc64-apple-darwin10` GCC `12.4.0` and add `CPU_TYPE_POWERPC64` to `ld64_253_9_ppc_branch_island.patch`.
