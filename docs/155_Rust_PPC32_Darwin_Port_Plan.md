# 155 — Rust → PPC32-Darwin (`powerpc-apple-darwin10`) Port Plan

> **Target:** Power Mac G5 Quad (`PowerMac11,2`, `PPC970MP`, big-endian PowerISA 2.01, AltiVec) running **`Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`**  
> **ABI Constraint:** GUI apps **MUST** be **32-bit `powerpc-apple-darwin10` Mach-O (`ILP32`, big-endian)**.  
> **Audit Date:** 2026-12-23 (read-only audit only; no heavy builds or GPU work performed)  
> **Status:** Blueprint ready for Phase 1 execution after Open Weight GRPO/RLVR job finishes.

---

## 1. Current Cross-Toolchain Audit (`/root/ofc_ppc_cross/`)

All checks below were run read-only in WSL2 against `/root/ofc_ppc_cross/`, `/root/ofc_ppc_src/`, and `/root/ofc_ppc_sysroot/`.

| Component | Version / Value | Notes |
| --- | --- | --- |
| **Target triple** | `powerpc-apple-darwin10` | Matches 32-bit PPC Mach-O (`ILP32`, big-endian); defaults to `10.6` (`1060`) while SDK is `10.5.sdk` (`1050`) and runtime is `10.8.5-OFC1` (`darwin12`) |
| **GCC cross-compiler** | `powerpc-apple-darwin10-gcc` **12.4.0** | Source at `/root/ofc_ppc_src/gcc-12.4.0` |
| **GCC `--enable-languages`** | `c,c++,objc,obj-c++` | **`jit` NOT enabled** |
| **GCC multilib** | `--disable-multilib` (`-print-multi-lib` → `.;`) | **32-bit `ppc` only**; no `ppc64` target libs built |
| **Other GCC flags** | `--enable-libatomic --disable-nls --disable-werror --disable-bootstrap --enable-checking=release` | Uses `cctools` `as`/`ld`/`ar`/`ranlib`/`nm`/`strip`/`lipo`/`otool` |
| **`libgccjit` (cross & host)** | **ABSENT** | Neither `/root/ofc_ppc_cross/**/*gccjit*` nor `/usr/lib/x86_64-linux-gnu/libgccjit*` exists |
| **Target runtime libs** | `libatomic.{a,dylib}`, `libgcc_s.1{.1,}.dylib`, `libgcc_ehs.1.1.dylib`, `libstdc++.6.dylib`, `libstdc++.a` | Located in `/root/ofc_ppc_cross/powerpc-apple-darwin10/lib/` |
| **`cctools-port` commit** | `c35ae64` (`ld64: Avoid out-of-range vector subscripts when forming iterators`) | Source at `/root/ofc_ppc_src/cctools-port` |
| **Linker (`powerpc-apple-darwin10-ld`)** | **`ld64-253.9` (PATCHED)** | Includes `tools/cross_ppc_wsl/ld64_253_9_ppc_branch_island.patch` (`136_`: `__text_cold`/`__text_hot` merge, `kindAddAddend=0`, `_finalTarget.offset`). Note: line 65 only guards `CPU_TYPE_POWERPC`, **not `CPU_TYPE_POWERPC64`** |
| **Assembler (`powerpc-apple-darwin10-as`)** | **`cctools-877.8`**, GNU assembler **1.38** | Classic Darwin Mach-O gas frontend |
| **`dsymutil`** | Stub (`#!/bin/sh; exit 0`) | Rust debuginfo splitting will be a no-op |
| **Sysroot SDK** | **`MacOSX10.5.sdk`** (`10.5`, build `9M2809`) | At `/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk` |
| **SDK fat slices (`lipo -info`)** | `ppc7400 ppc64 i386 x86_64` | Verified on `libSystem.B.dylib`, `AppKit`, and `Carbon` |
| **Default min macOS macro** | `__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ = 1060` | Always pass `MACOSX_DEPLOYMENT_TARGET=10.5` when targeting `10.5.sdk` |
| **PPC970 / AltiVec macros (`-mcpu=970 -maltivec`)** | `_ARCH_PPC`, `_ARCH_PPC64`, `_ARCH_PPCGR`, `_ARCH_PPCSQ`, `__BIG_ENDIAN__`, `__ALTIVEC__`, `__APPLE_ALTIVEC__`, `__APPLE__`, `__MACH__` | No `__LP64__` (32-bit ABI with 64-bit integer instructions available) |
| **Host WSL2 tools** | `gcc 15.2.0`, `g++`, `cmake`, `make`, `python3`, `git` | **No `rustc`/`cargo`/`rustup`** installed yet in WSL2 or Windows |

**Key takeaway:** We already have a clean, working GCC `12.4.0` + **patched** `ld64-253.9` + `cctools-877.8` + `MacOSX10.5.sdk` cross-toolchain for `powerpc-apple-darwin10`, but we do **not** yet have `libgccjit` or `rustup`/`rustc` installed. *(Why no "Path D: LLVM"? Upstream LLVM dropped `powerpc-apple-darwin` codegen years ago, leaving `rustc_codegen_gcc`, `mrustc`, and `w2c2` as the only practical routes.)*

> **Critical Compiler Safety Baseline (`132_`, `136_`):** Always use **`-O2 -mcpu=7450 -mtune=970 -maltivec`**, **NOT** `-mcpu=970`, until a GCC fork explicitly passes the `descriptor_database.cc` regression test. `-mcpu=970` triggers a GCC `TARGET_POWERPC64` `li r4,0` / `li r3,0` stack-pointer clobber bug at `-O2`/`-O3`. Also **never** link with `-stack_size 0x40000000 -stack_addr 0xfe000000` (`LC_UNIXTHREAD` pre-`dyld` `SIGILL`, `132_`).

---

## 2. Comparison of 3 Paths: Rust → PPC32 Big-Endian Mach-O

| Criterion | Path A: `rustc_codegen_gcc` | Path B: `mrustc` | Path C: `wasm32` → `w2c2` (NOT `wasm2c`) |
| --- | --- | --- | --- |
| **Codegen mechanism** | `rustc` → `libgccjit` → GCC `12.4.0` PPC BE → `cctools` `as`/`ld` | Rust → C transpiler → `powerpc-apple-darwin10-gcc` | `rustc --target wasm32-unknown-unknown` → `w2c2` (C89) → `powerpc-apple-darwin10-gcc` |
| **Rust version ceiling** | Modern nightly `rustc` (full Rust 2021/2024 edition) | Up to Rust ~**1.90/1.91** bootstrap (depends on `mrustc` release/commit) | Modern stable `rustc` (whatever targets `wasm32-unknown-unknown`) |
| **Big-endian correctness** | Native GCC BE backend, **but** `rustc_codegen_gcc` + `libgccjit` still hit BE/128-bit edge cases | Good — emits portable C compiled by our BE GCC | **`w2c2` explicitly supports big-endian** (byte-swaps LE Wasm linear memory); **WABT `wasm2c` is LE-biased and unsafe on PPC32** |
| **Effort to first `no_std` binary** | **High** (separate `gcc` fork + `--enable-languages=jit --enable-host-shared` + custom target JSON + `rustc_codegen_gcc` build) | **Medium** (build `mrustc` once, patch target table/sysroot C flags) | **Low** (smallest lift; pure C89 drop-in `.c` + `.h` compiled into existing C/C++/ObjC apps) |
| **Full `std` / GUI integration** | Best long-term path for full native Rust crates | Usable for bootstrap/self-contained binaries, weaker IDE/Cargo UX | **Library-only** (no native threads, sockets, Mach, or Cocoa/Carbon directly; host C provides I/O) |
| **License note** | `libgccjit` is GPLv3+ (OK for internal/build-host use; note if redistributing toolchain) | MIT | MIT |
| **Recommended role** | **Long-term native compiler** (Phase 2/3) | **Fallback / audit cross-check** if `libgccjit` Darwin patches stall | **Fastest Phase 0/1 win** for self-contained codecs, parsers, crypto, compression |

### Path A: `rustc_codegen_gcc` (Native PPC32-Darwin Backend)
- **What changes are required:**
  1. Do **not** overwrite `/root/ofc_ppc_cross/`. Build a **separate** `libgccjit`-enabled cross GCC (using `rustc_codegen_gcc`'s patched GCC fork, pinned to the commit expected by its `y.sh` / `patches/`), configured with:
     - `--target=powerpc-apple-darwin10`
     - `--enable-languages=c,jit` (plus `--enable-host-shared`)
     - `--with-sysroot=/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk`
     - `--with-as=/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-as --with-ld=/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-ld` **(CRITICAL: must use our *patched* `ld64-253.9` from `136_`, or >16 MB Rust binaries will corrupt branches!)**
     - `--disable-multilib --disable-bootstrap`
  2. **Gate 0 smoke test:** Before building all of `rustc_codegen_gcc`, run a 20-line standalone C program against the new `libgccjit.so` emitting a `powerpc-apple-darwin10` Mach-O `.o` verifying leading `_` symbol prefixing and `emutls` behavior (`libemutls_w.a` split-TLS hazard across dylibs!).
  3. Install nightly `rustc` + `rust-src` via `rustup` in WSL2 (`+nightly` only for Path A; use **stable** for Path C) and build `rustc_codegen_gcc` (`CG_GCCJIT_LIBRARY_PATH` pointing to the new `libgccjit.so` directory).
  4. Supply a custom target spec `powerpc-apple-darwin10.json` and build `core` (then `alloc`, then `std`) via `cargo build --target=/root/ofc_rust_poc/powerpc-apple-darwin10.json -Z build-std=core,alloc`.
- **Exact blockers to expect:**
  1. **Missing `libgccjit` in current toolchain:** `/root/ofc_ppc_cross/` lacks `libgccjit.so`; upstream `rustc_codegen_gcc` requires its patched GCC fork for entry points not present in stock GCC `12.4.0`.
  2. **Darwin Mach-O / `cctools` quirks:** `rustc_codegen_gcc` is primarily tested on ELF Linux targets. Expect to inspect symbol prefixing (`_` leading underscore on Mach-O), section attributes (`.text`/`.data`/`.const`), TLS lowering (`emutls` — notice `libemutls_w.a` is present in our GCC install!), and `ld64-253.9` flag compatibility (`-dynamiclib`, `-arch ppc`, `-macosx_version_min 10.5`).
  3. **128-bit integers & endianness:** `i128`/`u128` (`__int128` is not natively supported on 32-bit `powerpc` in GCC without soft-libcall lowering) and `bswap`/SIMD intrinsic mapping must be verified explicitly in a test crate. Also verify `core::arch::powerpc` / AltiVec intrinsics aren't assumed present.
  4. **`core`/`alloc`/`std` gaps:**
     - `core`: should build first once target JSON + `panic = "abort"` + `libgcc` soft-float/64-bit math helpers (`__divdi3`, `__moddi3`, `__mulodi4`) resolve.
     - `alloc`: requires a C-allocator bridge (`malloc`/`free`/`realloc`/`posix_memalign` from `libSystem.B.dylib`; note `posix_memalign` availability differs on `10.5` vs `10.6+`, so wrap with `memalign`/aligned fallback if targeting `10.5.sdk`).
     - `std`: `MacOSX10.5.sdk` lacks newer Darwin APIs expected by modern Rust `std` (e.g., `clock_gettime`, `arc4random_buf`, `getentropy`, newer `dispatch`/`os_unfair_lock`, `stat64` ABI differences). Requires `cfg` gating or shims in `std::sys::pal::unix`.

#### Custom Target JSON Skeleton (`powerpc-apple-darwin10.json`)
```json
{
  "arch": "powerpc",
  "data-layout": "E-m:o-p:32:32-Fn32-i64:64-n32",
  "dynamic-linking": true,
  "env": "",
  "executables": true,
  "families": ["unix"],
  "has-rpath": true,
  "has-thread-local": false,
  "is-like-darwin": true,
  "linker": "/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc",
  "linker-flavor": "gcc",
  "llvm-target": "powerpc-apple-darwin10",
  "max-atomic-width": 32,
  "os": "macos",
  "panic-strategy": "abort",
  "position-independent-executables": false,
  "pre-link-args": {
    "gcc": [
      "-mcpu=7450",
      "-mtune=970",
      "-maltivec",
      "-mmacosx-version-min=10.5",
      "-isysroot", "/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
    ]
  },
  "relocation-model": "pic",
  "target-c-int-width": "32",
  "target-endian": "big",
  "target-family": ["unix"],
  "target-pointer-width": 32,
  "vendor": "apple"
}
```
> **Notes on the skeleton (reconciled with Blind Reviews A & B, `156_` / `157_`):**
> - **Safe CPU flags:** Uses `-mcpu=7450 -mtune=970 -maltivec` (omits `-arch ppc` to match `mozconfig-ofc-net-wsl-cross`; avoids `-mcpu=970` stack-pointer clobber bug `132_`).
> - **`max-atomic-width: 32` is a real crate blocker:** Crates using `AtomicU64` (`tokio`, `tracing`, `parking_lot`) will fail to compile unless bridged to `libatomic.a` (already built!) or `portable-atomic`.
> - **Deployment target mismatch:** Enforce `MACOSX_DEPLOYMENT_TARGET=10.5` across both `rustc` and `cc`-crate builds (`10.6` triple default vs `10.5.sdk` vs `10.8.5-OFC1` runtime), and audit `libc` crate struct/symbol assumptions (`stat64`, `posix_memalign`).
> - Verify `target-pointer-width: 32` (int) and `is-like-darwin` against the exact nightly `rustc` used in Phase 1.

### Path B: `mrustc` (Rust → C → GCC `12.4.0`)
- **How it works:** `mrustc` compiles Rust crates directly to portable C source files (`output.c`), then invokes our existing `powerpc-apple-darwin10-gcc` (`-O2 -mcpu=970 -maltivec`) to emit native PPC32 Mach-O objects.
- **Version ceiling & ecosystem fit:** Recent `mrustc` tracks up to Rust **~1.90/1.91** bootstrap targets, and its CI has exercised 32-bit big-endian PowerPC (Linux).
- **Pros:** Reuses our **existing** `/root/ofc_ppc_cross/` GCC `12.4.0` unchanged — zero `libgccjit` rebuild, zero Mach-O codegen bugs inside Rust.
- **Cons:** Not a drop-in `cargo` workflow for arbitrary crates with complex proc-macros or bleeding-edge nightly features; slower iteration for large apps; Darwin target-spec/sysroot wiring in `minicargo` takes manual config.
- **Best use:** Fallback if `rustc_codegen_gcc` hits deep Mach-O/Darwin `libgccjit` blockers during Phase 1/2.

### Path C: `wasm32-unknown-unknown` → `w2c2` → GCC `12.4.0` (Fastest Library Bridge)
- **Critical choice — `w2c2`, NOT `wasm2c`:**
  - WebAssembly is strictly **little-endian**.
  - WABT's `wasm2c` optimizes for little-endian hosts and will corrupt multi-byte loads/stores on big-endian PPC32 without heavy patching.
  - **`w2c2`** generates strict, portable **C89** and **explicitly handles big-endian hosts** (including vintage PowerPC macOS; used by retro-Darwin projects like TigerSwift).
- **Best crates to target first:** Pure-compute, `no_std` or minimal-alloc crates with clean, coarse-grained C FFI boundaries:
  - Image/media metadata & secondary parsers (e.g., `image-webp` / PNG / JSON / TOML / regex / CSS parsers like `html5ever`, `serde_json`, `nom`)
  - **Avoid `w2c2` on hot TLS/crypto or fine-grained FFI loops:** Native `OpenSSL 3.6.5` AltiVec hits `191 MB/s` vs `76.6 MB/s` scalar (`157_`); keep hot crypto native C/AltiVec.
- **Trade-off:** Expect **`2×–5×`** overhead (not `1.2×–2×`) on scalar memory-heavy BE parsers/codecs due to Wasm bounds checks and LE→BE byte-swapping on multi-byte accesses, plus no direct Cocoa/Carbon/Mach calls from inside Wasm. Still unbeatable for shipping individual Rust libraries into `OFC-Net` or C/ObjC apps quickly.

---

## 3. `ppc64` Darwin Feasibility Note (`10.8.5-OFC1` / `kern.reroute.prefer64`)

- **Important distinction (`reroute64` ≠ native `ppc64`):** Native `ppc64` CLI/IPC workers execute **directly on the `PPC970MP` CPU** and bypass `reroute64` completely (`reroute64` is the `x86_64` binary translator — which happens to be a `ppc64` Mach-O executable itself). Per `131_`/`132_`, `reroute64` is **already `99.807%` disassembled** (`151,391/151,684` insns, `270` funcs, `69` toggles, `libreroute_tls.dylib`); `State.md:90` ("stripped") is outdated regarding reversibility.
- **Why `ppc64` is deferred for now:**
  - Our current `/root/ofc_ppc_cross/` GCC was built with `--disable-multilib` (no `ppc64` `libgcc`, `libatomic`, or `libstdc++`), and our `ld64-253.9` branch-island patch (`136_`) only guards `CPU_TYPE_POWERPC`, not `CPU_TYPE_POWERPC64`.
  - On **`10.8.5-OFC1` / `Darwin 12.5.0`**, **GUI apps MUST remain 32-bit `powerpc-apple-darwin10` Mach-O** because `WindowServer`/OpenGL/Carbon/`QuickTime` remain 32-bit (forcing `x64glhelper` SHM IPC for 64-bit GUI helpers).
- **Hardware (`PPC970MP`):** True 64-bit PowerISA 2.01 CPU. Running `-mcpu=7450 -mtune=970 -maltivec` stays 32-bit safe while avoiding GCC's `-mcpu=970` `TARGET_POWERPC64` stack-pointer clobber bug (`132_`).
- **When to enable native `ppc64`:** Only for a headless CLI/IPC worker that genuinely needs **> ~3–3.5 GB VA space** (detailed in [158_PPC64_X86_Modern_Browser_OS_Roadmap.md](158_PPC64_X86_Modern_Browser_OS_Roadmap.md)).

---

## 4. Minimal Phase 1 Proof-of-Concept Plan

> **Precondition:** Wait until Open Weight (`b540f444`) finishes its GRPO/RLVR job in WSL2 before running these commands.

Two-step validation strategy — prove **Path C (`w2c2`)** first in ~10 minutes to validate the `Rust → C → PPC32 Mach-O → G5 Quad` pipeline end-to-end, then stand up **Path A (`rustc_codegen_gcc`)** `no_std` staticlib (`libhello_ppc.a`).

### Step 1A: Install `rustup` + `wasm32` target (WSL2, light)
```bash
# Default to stable for Path C (w2c2); install nightly only when starting Path A
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable
source "$HOME/.cargo/env"
rustup target add wasm32-unknown-unknown
rustup toolchain install nightly --component rust-src
```

### Step 1B: `no_std` Rust crate (`hello_ppc`)
```bash
mkdir -p /root/ofc_rust_poc/hello_ppc/src
cat > /root/ofc_rust_poc/hello_ppc/Cargo.toml <<'EOF'
[package]
name = "hello_ppc"
version = "0.1.0"
edition = "2021"

[lib]
crate-type = ["staticlib"]

[profile.release]
panic = "abort"
opt-level = 2
lto = false
EOF

cat > /root/ofc_rust_poc/hello_ppc/src/lib.rs <<'EOF'
#![no_std]
use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    loop {}
}

#[no_mangle]
pub extern "C" fn ppc_rust_add_swap(a: u32, b: u32) -> u32 {
    let sum = a.wrapping_add(b);
    sum.to_be() // On big-endian PPC32 this is a no-op; verifies target endianness!
}

#[no_mangle]
pub extern "C" fn ppc_rust_endian_magic() -> u32 {
    u32::from_be_bytes([0xDE, 0xAD, 0xBE, 0xEF])
}
EOF
```

### Step 1C: Link staticlib into PPC32 Mach-O (WSL2)
Once `powerpc-apple-darwin10.json` is saved and `rustc_codegen_gcc` (with its dedicated `libgccjit` prefix, e.g. `/root/ofc_ppc_gccjit/`) is built:
```bash
# 1. Build libhello_ppc.a with rustc_codegen_gcc (NOTE: --target on cargo CLI, NOT RUSTFLAGS)
MACOSX_DEPLOYMENT_TARGET=10.5 \
CARGO_TARGET_POWERPC_APPLE_DARWIN10_LINKER=/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc \
RUSTFLAGS="-Zcodegen-backend=/root/ofc_ppc_gccjit/librustc_codegen_gcc.so" \
cargo +nightly build --release -Z build-std=core \
  --target=/root/ofc_rust_poc/powerpc-apple-darwin10.json \
  --manifest-path /root/ofc_rust_poc/hello_ppc/Cargo.toml

# 2. Write tiny C harness (expand beyond u32 before shipping real crates: test u64, i128/u128,
#    atomics via libatomic.a, >8-arg stack spill/callback, f32/f64, and 16B stack alignment!)
cat > /root/ofc_rust_poc/main.c <<'EOF'
#include <stdio.h>
#include <stdint.h>
extern uint32_t ppc_rust_add_swap(uint32_t a, uint32_t b);
extern uint32_t ppc_rust_endian_magic(void);
int main(void) {
    printf("add=%u magic=0x%08X\n", ppc_rust_add_swap(40, 2), ppc_rust_endian_magic());
    return 0;
}
EOF

# 3. Link PPC32 Mach-O using existing cross-toolchain (SAFE flags: -mcpu=7450 -mtune=970 -maltivec)
MACOSX_DEPLOYMENT_TARGET=10.5 \
/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc \
  -O2 -mcpu=7450 -mtune=970 -maltivec \
  -mmacosx-version-min=10.5 \
  -isysroot /root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk \
  /root/ofc_rust_poc/main.c \
  /root/ofc_rust_poc/hello_ppc/target/powerpc-apple-darwin10/release/libhello_ppc.a \
  -o /root/ofc_rust_poc/hello_ppc_bin

# 4. Inspect Mach-O header & symbols on WSL2
/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-lipo -info /root/ofc_rust_poc/hello_ppc_bin
/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-nm /root/ofc_rust_poc/hello_ppc_bin | grep ppc_rust
```

### Step 1D: Verify on Power Mac G5 Quad (`192.168.10.200`)
```bash
scp /root/ofc_rust_poc/hello_ppc_bin user@192.168.10.200:/tmp/
ssh user@192.168.10.200 'chmod +x /tmp/hello_ppc_bin && file /tmp/hello_ppc_bin && /tmp/hello_ppc_bin'
# Expected output:
#   /tmp/hello_ppc_bin: Mach-O executable ppc
#   add=42 magic=0xDEADBEEF
```

---

## 5. Recommended Next Step

1. **Immediate (once Open Weight finishes):** Install `rustup` in WSL2 and validate **Path C (`wasm32-unknown-unknown` → `w2c2` → existing `powerpc-apple-darwin10-gcc`)** on a single parser/codec crate. This ships real Rust code to the G5 Quad in minutes with **zero** GCC rebuild risk.
2. **Parallel / Phase 2:** Build a dedicated `/root/ofc_ppc_gccjit/` (leaving `/root/ofc_ppc_cross/` untouched) using `rustc_codegen_gcc`'s patched GCC fork (`--enable-languages=c,jit --enable-host-shared`) and execute **Step 1C–1D** (`libhello_ppc.a` → `add=42 magic=0xDEADBEEF` on `192.168.10.200`).
3. **Keep `ppc64` deferred** unless a concrete crate exceeds the 32-bit process address space.
