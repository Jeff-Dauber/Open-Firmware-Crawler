# 131 — `reroute64` Deep-Dive Dispatch RE, Cross-Check & Darwin Cross-Compiler Discovery

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Tool & JSON:** `deepdive_reroute64_dispatch.py` (`--selftest` `2/2 PASS`, `--analyze` exit `0`) → `reroute64_deepdive_dispatch.json`  
**Scope:** Strictly offline from G5 Quad (zero SSH, zero edits to `README.md`/`State.md`/`.git`, zero personal paths, zero secrets).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Major Discovery — `reroute64` *Already* Uses `DYLD_INSERT_LIBRARIES` for TLS (`0x00198038`):**  
   Static `__cstring` audit uncovered **`DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib`** (`0x00198038`) right alongside `DYLD_INSERT_LIBRARIES=` (`0x00197ff8`). This directly **updates our `128_` caveat**: `reroute64` already implements `DYLD_INSERT_LIBRARIES` interposition for translated `x86_64` processes — making a future `x86_64` TLS shim far more grounded than previously assumed!
2. **Confirms `113_` False-Positive Catch & Pinpoints Two Strong `0x0F`+`0x38` Candidates (`0x16e878` / `0x16e888`):**  
   Across `reroute64`'s entire `606,736 B` `__text` section (`0x1031a0`, `nsyms=0`), there are only **`2` `bctr` instructions** (confirming `reroute64` uses binary-search `if/else` trees rather than jump tables), **`1` `0x38`/`0x3A` pair** (`0x150c7c`, confirmed **`range_bitmask_false_positive`**), and **`2` strong `0x0F`+`lbz`+`0x38` candidates**: **`0x0016e878`** and **`0x0016e888`** (`r7`).
3. **Clear Host Cross-Compiler Path Found (Windows/WSL2/Linux):**  
   Combining **`tpoechtrager/cctools-port`** + **`tpoechtrager/osxcross`** gives a proven host-side `x86_64-apple-darwin12` (`10.8` SDK) toolchain, while **`tpoechtrager/cctools-port`** (`--target=powerpc-apple-darwin`) paired with **Darwin GCC** / **`llvm-darwin8-ppc`** covers `powerpc-apple-darwin`.

---

## 1. Static PPC64 Deep-Dive Findings (`reroute64`, `1,017,088 B`, `0xFEEDFACF`)

| Metric / Discovery | Exact Measured Value | Interpretation |
| :--- | :--- | :--- |
| `__text` section | `vm=0x1031a0`, `size=0x94210` (`606,736 B`), `foff=0x21a0` | Stripped (`nsyms=0`) |
| `bctr` count | **`2`** across entire binary | Dispatch uses binary-search `cmplwi` trees, not giant `bctr` tables |
| `cmplwi rX, 0x0f` | `61` total (`2` strong near `lbz` + `0x38`) | **`0x0016e878`** (`r7`) & **`0x0016e888`** (`r7`) warrant dynamic check |
| `0x38`/`0x3A` pairs | **`1`** (`0x00150c7c`, `r2`) | **`range_bitmask_false_positive`** (matches `113_` 100%) |
| `DYLD_INSERT_LIBRARIES` | **`2` hits** (`0x197ff8`, `0x198038`) | Includes **`DYLD_INSERT_LIBRARIES=/usr/lib/reroute/libreroute_tls.dylib`** |
| `CPUID` strings | **`2` hits** (`0x197b10`, `0x197b28`) | `X64_CPUID_NOSSSE3=1`, `X64_CPUID_NOSSE3=1` |
| `X64_PCACHE_SYNC` | `1` hit (`0x197b70`) | `X64_PCACHE_SYNC=1` (`SSE4=0, POPCNT=0, AES=0, AVX=0`) |

---

## 2. Cross-Check Against Existing Dossiers & Scripts

| Source | Prior Claim | Deep-Dive Result |
| :--- | :--- | :--- |
| **`85_` (`audit_post_10_8_candidates.py`)** | `SSE4=0, POPCNT=0, AVX=0` across `reroute/` | **Confirmed** inside `reroute64` `__cstring` (`0` hits for `SSE4`/`POPCNT`/`AES`/`AVX`). |
| **`89_` / `98_` (`recover_reroute64_symbols.py`)** | `0x112b88` CPUID emitter; `0x119a2c` (`cmplwi r30, 0xb8`) | **Words confirmed verbatim** (`0x112b88: 9421ff80 ...`, `0x119a2c: 281e00b8 ...`). |
| **`98_` vs `113_` (`audit_reroute64_patch_sites.py`)** | `98_` flagged `0x150c7c`/`0x150c88` as `0F 38`/`0F 3A`; `113_` disproved it | **`113_` confirmed 100%** — only `0x38`/`0x3A` pair in binary, and it is a `srd`+`andi. 1` bitmask test. |
| **`119_` (`build_reroute64_tuning_and_sse4_cave.py`)** | `112 / 7,696 B` cave at `0x101390`, native PowerISA 2.01 `PMULLD` | **Consistent** — cave sits cleanly below `__text` (`0x1031a0`), no contradiction. |
| **`128_` (TLS Shim Audit)** | "`reroute64` `DYLD_INSERT_LIBRARIES` unverified" | **Updated (breakthrough):** `0x198038` proves `reroute64` already injects `libreroute_tls.dylib`! |

---

## 3. Cross-Compiler Discovery (`powerpc-apple-darwin` & `x86_64-apple-darwin12`)

| Toolchain / Repo | Target(s) | Host OS | SDK / Prereq & Key Caveats |
| :--- | :--- | :--- | :--- |
| **`tpoechtrager/osxcross`**<br>https://github.com/tpoechtrager/osxcross | **`x86_64-apple-darwin12`** (`10.8` SDK) & newer | Linux / **WSL2** / BSD / macOS | Needs user-supplied legal Apple macOS SDK tarball (`MacOSX10.8.sdk.tar.xz`). Uses Clang + `cctools-port` + `ld64`. Ideal for building `x86_64` `libreroute_tls.dylib` / `SSE4` test binaries! |
| **`tpoechtrager/cctools-port`**<br>https://github.com/tpoechtrager/cctools-port | **`powerpc-apple-darwin`** & `x86_64-apple-darwin*` | Linux / **WSL2** / BSD | Provides Mach-O `ld`/`as`/`ar`/`lipo`/`otool`/`nm` for Linux/WSL2 (`--target=powerpc-apple-darwin`). Pair with GCC or Clang. |
| **`darlinghq/cctools-port`**<br>https://github.com/darlinghq/darling-port | `powerpc-apple-darwin` / `x86_64` | Linux / **WSL2** | Darling ecosystem fork; historical `ppc` guest cross-toolchain support. |
| **Darwin GCC branches** (Iain Sandoe / GNU GCC) | `powerpc-apple-darwin` (GCC 14/15/16) | Linux / macOS / PPC | Modern C/C++ support for older Darwin targets; pair with `cctools-port` + target SDK (`10.5` / `10.8` headers). |
| **`llvm-darwin8-ppc`** (e.g., `cellularmitosis`) | `powerpc-apple-darwin8` (`10.4` Tiger) | PPC / cross | Community Clang/LLVM toolchain for older Darwin PPC (`10.4`); check ABI tag before targeting `10.8.5` (`darwin12`). |

*(Legal note: Never redistribute Apple SDK tarballs; users extract `MacOSX10.8.sdk` / `MacOSX10.5.sdk` from their own legally obtained Xcode downloads.)*

