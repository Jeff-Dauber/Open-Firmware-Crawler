# 157 — Blind Review B: Darwin ABI, `ppc64` & OS Porting Assessment of `155_Rust_PPC32_Darwin_Port_Plan.md`

> **Reviewer:** Blind Reviewer B (`Darwin ABI & OS Blind Reviewer B`)  
> **Target Dossier Reviewed:** [155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md)  
> **Review Mode:** Independent, blind, read-only (no heavy builds, no GPU use, no `OFC-Net` edits)  
> **Date:** 2026-12-23  
> **Overall Verdict:** **APPROVE WITH REQUIRED CORRECTIONS** — `155_` has the right strategic sequencing (Path C → Path A, defer `ppc64`), but misses **3 verified repo-specific toolchain traps** (`-mcpu=970`, unpatched `ld64-253.9` branch islands, and `10.5.sdk` vs `10.8.5-OFC1` / `darwin10` triple mismatch) and overstates `reroute64`'s opacity.

---

## 1. Constructive Critique of `155_Rust_PPC32_Darwin_Port_Plan.md`

### 1.1 High-Priority Bugs / Omissions Caught (Must Fix Before Phase 1)

| # | Location in `155_` | Issue | Verified Evidence in Repo | Fix Required |
| :--- | :--- | :--- | :--- | :--- |
| **1** | §1 (L30), §2 target JSON (L90), §4 Step 1C (L216) | **Uses `-mcpu=970 -maltivec` unconditionally.** | [132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md](quad_5_2_7f1/132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md) proved GCC 10.5.0 `-mcpu=970` at `-O2`/`-O3` enables a broken `TARGET_POWERPC64` path that clobbers `r30` and emits `li r4, 0` / `li r3, 0` for stack pointers. Both [03_build_cctools_and_gcc.sh](../build-system/wsl-cross/03_build_cctools_and_gcc.sh#L7-L11) and [mozconfig-ofc-net-wsl-cross](../build-system/wsl-cross/mozconfig-ofc-net-wsl-cross#L53-L56) standardize on **`-O2 -mcpu=7450 -mtune=970 -maltivec`**. | Default `pre-link-args` and Step 1C to **`-mcpu=7450 -mtune=970 -maltivec`**. Only enable `-mcpu=970` on a GCC fork *after* passing the `descriptor_database.cc` regression test. |
| **2** | §2 Path A (L55), §2 Path B (L109) | **Does not mention our custom `ld64-253.9` PPC32 branch-island patch.** | [ld64_253_9_ppc_branch_island.patch](../build-system/wsl-cross/ld64_253_9_ppc_branch_island.patch) & [136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md#L11-L30) proved stock `ld64-253.9` fails on any >16 MB PPC32 binary with: (a) cross-section GCC 12 `__text_cold`/`__text_hot` branches, (b) unzeroed caller `kindAddAddend` (silently redirecting `saveGPR+0x2c` to neighboring islands!), and (c) dropped `_finalTarget.offset` in `PPCBranchIslandAtom::copyRawContent()`. | Explicitly require Path A's separate `/root/ofc_ppc_gccjit/` prefix to configure `--with-ld=/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-ld` (our **patched** `ld64-253.9`), never stock `cctools-port`. |
| **3** | §1 (L16, L27, L29), §2 Path A (L66) | **Triple / SDK / Runtime version mismatch (`darwin10` vs `10.5.sdk` vs `10.8.5`).** | Target triple `powerpc-apple-darwin10` defaults to Snow Leopard (`10.6`, macro `1060`), SDK is `MacOSX10.5.sdk` (`10.5`, macro `1050`), and runtime is `10.8.5-OFC1` (`Darwin 12.5.0`, `dyld-210.2.3`, `launchd-442.26.2`). Modern Rust `std` crates gate on `target_os = "macos"` + deployment target assumptions (`posix_memalign`, `clock_gettime`, `getentropy`, `stat64` inode64, `libdispatch`). | Document explicitly that `-mmacosx-version-min=10.5` + `MACOSX_DEPLOYMENT_TARGET=10.5` must be enforced in *both* `rustc`/LLVM target metadata and C `cc`-crate builds, and audit `libc` crate constants against `10.5.sdk` (`stat` vs `stat64`, `posix_memalign` absence). |
| **4** | §2 Target JSON (L89) | **`-arch ppc` passed to a GCC cross-driver.** | [mozconfig-ofc-net-wsl-cross](../build-system/wsl-cross/mozconfig-ofc-net-wsl-cross#L16-L17) intentionally omits `-arch ppc` when invoking `powerpc-apple-darwin10-gcc` (non-Apple GCC cross-drivers do not behave like Apple's fat-slice `gcc` wrapper; `-arch` is a `cctools` `ld64` flag passed via `-Wl,-arch,ppc` if needed). | Verify Step 1C compiles cleanly without `-arch ppc` or pass `-Wl,-arch,ppc` explicitly. |

### 1.2 Mach-O, `dSYM`, `dyld`, `emutls`, and `LC_UNIXTHREAD` Quirks Underestimated

- **`LC_UNIXTHREAD` stack reservation hazard:** [132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md](quad_5_2_7f1/132_OFC_Net_PPC_SIGILL_and_GCC10_mcpu970_Codegen_Bug.md#L22-L39) proved that `-Wl,-stack_size,0x40000000,-stack_addr,0xfe000000` sets `LC_UNIXTHREAD` `r1 = 0xfe000000`, causing an immediate **pre-`dyld` `SIGILL` (exit `132`)** with zero `DYLD_PRINT_LIBRARIES=1` output. `155_` should explicitly warn not to copy large-stack linker flags into Rust target specs or test harnesses.
- **`emutls` (`libemutls_w.a`) cross-dylib TLS caveat:** `155_` correctly sets `has-thread-local: false` for Phase 1. However, once `std` is attempted with `emutls`, linking `libemutls_w.a` statically into multiple dylibs causes **split TLS instances** across dylib boundaries (`-static-libgcc` vs shared `libgcc_s`). Document whether `std` will link `libgcc` statically into a single monolithic exe/dylib (matching `OFC-Net.app`'s `-static-libstdc++ -static-libgcc` pattern in [136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md#L4)) or ship shared `libgcc_s.1.dylib`.
- **`libatomic.1.dylib` packaging:** If `AtomicU64` is later bridged via `libatomic`, prefer static `libatomic.a` for standalone binaries or explicitly rewrite `install_name` to `@executable_path/libatomic.1.dylib` (as done in `OFC-Net.app`, [136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md#L39)).
- **`dsymutil` stub:** Acceptable for release `panic = "abort"` binaries, **but** means `RUST_BACKTRACE=1` and symbolicated crash logs will require `nm`/`otool`/`atos`-equivalent offline symbolication against unstripped binaries rather than `.dSYM` bundles.
- **Target JSON schema drift:** On modern nightly `rustc`, numeric fields such as `"target-pointer-width"` and `"target-c-int-width"` have tightened across versions (`32` vs `"32"`). Note this is already flagged in `155_` L104 — good catch.
- **Unnecessary host `nightly` dependency for Path C:** Step 1A installs `nightly` globally. Path C (`wasm32-unknown-unknown` → `w2c2`) only needs **stable** `rustc`; keep `nightly` scoped as an explicit toolchain override (`+nightly`) for Path A so Path C isn't broken by nightly churn.

### 1.3 Paths A / B / C Critique

- **Path C (`wasm32-unknown-unknown` → `w2c2` → GCC 12.4.0):** Right first move, **but** the stated `1.2×–2×` overhead is optimistic for two real workloads:
  1. **SIMD-bound crypto/media:** Wasm→C89 with byte-swapped linear memory cannot emit AltiVec crypto loops. For reference, native `OpenSSL 3.6.5` AltiVec `ChaCha20-Poly1305` hits **`191.0 MB/s`** vs `76.6 MB/s` scalar (`2.49×`) and `21.7 MB/s` `AES-128-GCM` (`8.8×`) on this exact G5 Quad ([136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md#L54)). **Do not** use `w2c2` for hot TLS/crypto primitives when native C/AltiVec exists.
  2. **Fine-grained FFI:** Repeatedly copying buffers across the C↔Wasm linear-memory boundary erases wins on streaming HTML/CSS tokenizers. Reserve Path C for **coarse-grained** pure-compute calls (whole image decode, whole archive decompress, single-shot JSON/TOML parse).
- **Path B (`mrustc`):** Useful strictly as a **bootstrap/audit cross-check**, not a daily library toolchain. `minicargo` lags Cargo on workspaces, feature unification, and cross-compiled `build.rs` scripts for Darwin.
- **Path A (`rustc_codegen_gcc`):** Best long-term native compiler, provided it (a) links through our patched `ld64-253.9`, (b) verifies `i128`/`u128` soft-libcalls and `core::arch::powerpc` AltiVec support, and (c) passes the `-mcpu=970` miscompilation check before turning on `-mcpu=970`.

### 1.4 Outdated Claim About `reroute64` Stripping

In §3 (L131), `155_` argues against `ppc64` partly because `reroute64` is stripped (`0` symbols). That citation (`State.md:90`, dossier `84_`) is **outdated**:
- [131_reroute64_DeepDive_Dispatch_CrossCheck_and_CrossCompiler_Discovery.md](quad_5_2_7f1/131_reroute64_DeepDive_Dispatch_CrossCheck_and_CrossCompiler_Discovery.md) confirmed **`DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib`** (`0x00198038`) and mapped `0x0F`+`0x38` dispatchers.
- [132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md](quad_5_2_7f1/132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md#L15-L20) achieved **`99.807%` full-binary disassembly** (`151,391 / 151,684` instructions, **`270` carved functions**, **`585` `__cstring` xrefs**, **`69` `X64_`/`REROUTE_` toggles**, `409` `sc` stubs, `56` `dcbst`+`icbi` pairs).

The **real** reason to defer `ppc64` is **not** that `reroute64` is an opaque black box — it is the **missing `ppc64` multilib runtime libs and 32-bit-only GUI framework boundary** detailed in §2.

---

## 2. Native `ppc64` & `10.8.5-OFC1` Translator (`reroute`/`reroute64`) OS/ABI Scope

### 2.1 64-Bit GUI Framework Gaps

| Framework / Layer | `ppc64` Status on `10.8.5-OFC1` | Architectural Consequence |
| :--- | :--- | :--- |
| **Carbon (`HIToolbox`/`HIView`/`QuickDraw`)** | Effectively **32-bit `ppc` only** for legacy GUI APIs | Classic Carbon apps and Carbon-backed browser widget code cannot link as `ppc64`. |
| **QuickTime (legacy C APIs)** | **32-bit `ppc` only** | Media decode/playback pipelines using legacy QuickTime stay `ppc32`. |
| **Cocoa / `AppKit`** | `ppc64` slice exists in `MacOSX10.5.sdk`, **but** `10.8.5-OFC1` GUI stack (`CoreGraphics`/`WindowServer`, `10.84 MB`, [31_](quad_5_2_7f1/31_MountainLion_10_8_5_PPC_Kernel_BootX_and_Reroute_Translator_Anatomy.md#L32)) is **32-bit `ppc`** | Even a `ppc64` Cocoa binary hits 32-bit `WindowServer` / graphics driver boundaries. |
| **OpenGL / `CGL` / GPU Kexts** | `GeForcePPC`/`NVDAResmanPPC 5.4.8` & `OpenGL.framework` paths are **32-bit `ppc`** | **`reroute64` itself proves this constraint:** it is a static `ppc64` executable with **zero dylibs** (`441.58 MB` `__DATA` arena) and spawns **`x64glhelper` (`ppc` 32-bit, `460 KB`)** over shared memory (`shm fd`) just to call `OpenGL.framework`! |

### 2.2 Kernel / Userspace Boundary & `kern.reroute.prefer64`

- **Kernel (`xnu-ml-ppc-kt`, `Darwin 12.5.0`):** Single-arch **32-bit `ppc`** (`0xFEEDFACE`, `7,401,144 B`, `76,288` symbols) supporting 64-bit `ppc64` userland tasks via `osfmk/ppc/vmachmon.c` (`HTAB`/`SLB`). As noted in [31_](quad_5_2_7f1/31_MountainLion_10_8_5_PPC_Kernel_BootX_and_Reroute_Translator_Anatomy.md#L96-L97), heavy `ppc64` arenas (like `reroute64`'s `441.6 MB` BSS/JIT) increase `SLB`/`HTAB` pressure on `PPC970MP`.
- **`kern.reroute.prefer64`:** Governs kernel `execve` routing (`_exec_fat_imgact` → `_exec_reroute_redirect_to`) for **fat Intel `i386`/`x86_64` binaries** only. It does **not** steer native `ppc` vs `ppc64` Mach-O slices; native `ppc`/`ppc64` selection is handled directly by XNU based on CPU capability.

### 2.3 Do `ppc64` CLI/IPC Helpers or Universal Fat Binaries Pay Off?

- **Universal `ppc`+`ppc64` fat binaries:** **No.** They require rebuilding GCC with `--enable-multilib` (doubling target runtime maintenance across `libgcc`, `libatomic`, `libstdc++`, `libgcc_s`), inflate disk/RAM footprint, and lose `ppc32`'s tighter L1/L2 pointer cache density.
- **Standalone `ppc64` CLI/IPC helpers:** **Conditionally YES** — only for three narrow cases:
  1. Single-process working sets genuinely exceeding **`~2.5–3.5 GB` VA** (rare on a ~5 GB RAM G5 Quad).
  2. **Static, zero-dylib** compute/crypto daemons (`mulld` / 64-bit limb arithmetic without `dyld` overhead, mirroring `reroute64`'s static layout).
  3. Future native **`ppc64` translator/shim work** directly complementing or replacing components of `reroute64`.

---

## 3. Beyond Rust: Porting a Modern Browser (`ppc32` vs `ppc64` vs `i386`/`x86_64` on `10.8.5-OFC1`)

| Capability / Bottleneck | Native `ppc32` (`-mcpu=7450 -mtune=970 -maltivec`) | Native `ppc64` (`LP64`) | Translated `i386` (`reroute`) | Translated `x86_64` (`reroute64`) |
| :--- | :--- | :--- | :--- | :--- |
| **GUI / Compositor** | **Full native** (`AppKit`, `Carbon`, `OpenGL`, `CoreGraphics`) | Broken/awkward (`x64glhelper`-style IPC needed for GL) | Thunked (`_gl_x_*`, `REROUTE_GL_NO_DCBZ`) | SHM IPC to `x64glhelper` (`ppc32`) |
| **Modern TLS / `Security.framework`** | OS ships `Security 7.0` / `OpenSSL 0.9.8y` (pre-TLS 1.3), **but** native `/opt/local` `openssl3-3.6.5` AltiVec hits **`191 MB/s`** (`371.3 MB/s` Quad `-multi 4`) | Same OS gap; no multilib `openssl3` built yet | Slow scalar translation | Injects `libreroute_tls.dylib` (`0x198038`), **but** `0.9.8y x86_64` is **`4.1×–12.6×` slower** than native `ppc` (`State.md:3`) |
| **`pthread` / `libdispatch` (GCD)** | `10.8.5` has open-source `libdispatch` (`84_`), **but `MacOSX10.5.sdk` lacks GCD headers/ABI** (shipped in `10.6`!) | Same `10.5.sdk` gap | Guest `10.8` libs + translation overhead | Guest `10.8` libs + `lock_dropped` / barrier overhead (`sync=82, lwsync=255`) |
| **`AppKit` / `CoreText` / `Metal`** | Missing modern `AppKit`/`CoreText` APIs (esp. against `10.5.sdk`). **Metal permanently unavailable** (`10.14+` hard-blocked: `metal_only_windowserver`). Use **`fast_sw` software + GL 2.1**. | Same + 32-bit GL barrier | No Metal; OpenGL 2.1 thunked | No Metal; `CI_DEFAULT_OPENCL_USAGE=0` |
| **Sandbox / Mach Ports** | **Native** BSD/Mach (`-95%` Mach syscalls in WSL2 `OFC-Net.app` vs stock `PowerFox`, [136_](quad_5_2_7f1/136_ld64_PPCBranchIslandAtom_Addend_and_WSL2_OFC_Net_CrossBuild.md#L46)) | Native Mach, extra `SLB`/`HTAB` pressure | Intercepted & byte-swapped | Intercepts `mac_syscall("Sandbox")` + MIG byte-swap (`40003` OOL) |
| **JS / Wasm JIT** | **Native `PPC IonJIT` + `BaselineJIT`** (zero double-translation tax, [108_](quad_5_2_7f1/108_Bundled_Safari_WebKit_x86_64_JIT_vs_PowerFox_PPC_and_OSX_Upgrade_Verdict.md#L53-L58)) | No existing PPC64 browser JIT | Double-compilation tax | **Worst case:** `X64_PCACHE_SYNC=1`, `CAREFUL=7`, `SSE4=0`, `POPCNT=0`, `AVX=0` |
| **Memory (`~5 GB` usable RAM vs VA)** | **Net win** for single- (`333 MB` RSS on `cnn.com`) & multi-process browsers: smaller 32-bit pointers save precious RAM | Wastes RAM/cache on 64-bit pointers; multi-process browser exhausts 5 GB total RAM before 1 process needs >3.5 GB | `4 GB` guest cap + translator RAM | `441.6 MB` static `__DATA` arena **per translated process** eats ~9% of 5 GB RAM immediately! |

**Strategic Takeaway for Browsers:** For a modern web browser on `PowerMac11,2` / `10.8.5-OFC1`, **native `ppc32` (`OFC-Net` / `PowerFox` + `OpenSSL 3.6.5` AltiVec TLS proxy + `Browservice` offload for heavy SPAs over `1 Gbps` `en0`)** decisively dominates both `ppc64` and `x86_64`/`i386` emulation. Missing **`libdispatch`/GCD in `10.5.sdk`**, modern **`CoreText`/`AppKit`**, and **`Security.framework` TLS 1.3** are far bigger blockers than Rust itself.

---

## 4. OS Porting Opportunities Unlocked by the New Toolchain

1. **Upgrade `10.8.5-OFC1` Core System Libraries & Daemons (Native `ppc32`):**
   - Replace aging `OpenSSL 0.9.8y` / `curl 7.24.0` / legacy TLS daemons with modern cross-compiled **`ppc32` AltiVec-enabled** equivalents (`OpenSSL 3.6.5`, `stunnel`, `OpenSSH`, `zlib`/compression, DNS-over-HTTPS proxy), cutting build times from **3–4+ hr thermally-throttled on Quad** to **~15 min on 32-core WSL2**.
2. **Backport Key `10.6`–`10.9.5` Open-Source Components:**
   - Dossier [84_](quad_5_2_7f1/84_Axis2_OSX_Post10_8_Source_Availability_Closed_Binaries_and_Reversibility.md#L22-L27) and [86_](quad_5_2_7f1/86_Master_Post10_8_OSX_Feature_Roadmap_Candidate_Verdict_and_Execution_Plan.md) highlight open-source **`libdispatch`**, **`Libc`**, **`Security`**, and **`launchd-842.92.1`** (`10.9.5`). A fast WSL2 cross-toolchain (including Rust for safe parsers/daemons) makes incremental backporting of `libdispatch` headers/runtime — unlocking modern C/C++/Rust async code — realistic.
3. **Rust-in-Userspace Helpers (Low-Risk First):**
   - Use **Path C (`w2c2`)** immediately for coarse-grained pure-compute codecs/parsers (`webp`/`png`/`avif` decoders, JSON/TOML/HTML sanitizers) embedded into `OFC-Net` or CLI tools.
   - Use **Path A (`rustc_codegen_gcc` + patched `ld64-253.9`)** for memory-safe standalone native daemons (HTTP/2–3 proxy, package/store verifier, telemetry/crash parser).
4. **Reduce Rosetta / `reroute` / `reroute64` Overhead:**
   - Progressively replace the hottest `x86_64`-only CLI utilities and helper daemons with native `ppc32` binaries (avoiding `reroute64`'s `441.6 MB` per-process static arena and `4.1×–12.6×` slowdown).
   - For remaining `x86_64` apps that *cannot* be ported, apply the `PPC970MP` translator optimizations already identified in [132_](quad_5_2_7f1/132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md#L54-L59): batched `128 B` `dcbst`+`icbi`, `dcbt`/`dcbz`, AltiVec SIMD lowering (`142` ops today → huge headroom), and a 256-entry `bctr` primary-opcode jump table.
5. **Selective `ppc64` Services Only Where Earned:**
   - Build `--enable-multilib` `ppc64` *later* only if a concrete server/index/crypto helper needs >`3 GB` VA or measurably benefits from static `LP64` zero-dylib execution.

---

## 5. Recommended Amendments to `155_` Before Phase 1

1. Change `-mcpu=970 -maltivec` → **`-mcpu=7450 -mtune=970 -maltivec`** in target JSON and Step 1C until the `rustc_codegen_gcc` GCC fork passes the `132_` `descriptor_database.cc` test.
2. Explicitly bind Path A's `libgccjit` cross-GCC to our **patched `ld64-253.9`** (`ld64_253_9_ppc_branch_island.patch`) so >16 MB Rust binaries don't hit `__text_cold`/`kindAddAddend` corruption.
3. Add a note warning against **`-stack_addr 0xfe000000` / `-stack_size 0x40000000`** (`LC_UNIXTHREAD` pre-`dyld` `SIGILL`) and documenting **`emutls` static-vs-shared** rules for `std`.
4. Update the `reroute64` paragraph to cite `131_`/`132_` (`99.807%` disassembled, `libreroute_tls.dylib` found) and frame the real `ppc64` blocker as **32-bit GUI frameworks (`WindowServer`/`OpenGL`/`Carbon`/`QuickTime`) + missing `ppc64` multilib**.
5. Keep `w2c2` scoped to coarse-grained pure-compute crates (not hot crypto/TLS where native `OpenSSL 3.6.5` AltiVec already wins by `2.5×–8.8×`) and use **stable** `rustc` for Path C (`+nightly` only for Path A).
