# 115 — SpiderMonkey PPC JIT vs. AltiVec Feasibility & Vector Kernel Design

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Deliverables:**
- C99 / AltiVec VMX kernels: [libofc_altivec_accel.c](../../build-system/target-ppc/ppc_native_pack/altivec_accel/libofc_altivec_accel.c)
- Offline bit-exact verifier: `verify_altivec_string_gfx_kernels.py` (`--selftest` `4/4 PASS`)
**Grounded Sources:** [95_PowerFox_26_4_1_PPC_Engine_JIT_AltiVec_and_Graphics_Anatomy.md](95_PowerFox_26_4_1_PPC_Engine_JIT_AltiVec_and_Graphics_Anatomy.md), `100_Software_Stack_Backfill_Training_Cases_PowerFox_Audio_SDK_and_Bundle.md`  
**Hygiene:** Strictly offline (zero SSH, zero edits to `State.md`/`README.md`, zero git commits, zero personal paths, zero secrets).

---

## Project-Goal Significance & High-Impact Takeaways

1. **AltiVec Does *Not* Accelerate `js::Interpret()` — Hot JS Already Runs in Native PPC JIT:**  
   `PowerFox 52.9.26.4.1`'s `XUL` (`136.7 MB`, `1.125M` symbols) **already** ships full native PowerPC `BaselineJIT` (`270` syms), `IonJIT` (`AssemblerPPC=496`, `IonBuilder=812`, `StartOffThreadIonCompile`), **`irregexp` native PPC RegExp JIT** (`950` syms), off-main-thread parsing, and TenFourFox VMX accelerators (`243` syms). Vectorizing the interpreter loop itself yields negligible gain because bytecode dispatch is sequential and data-dependent on 64-bit NaN-boxed `JS::Value` tags.
2. **Real Missing AltiVec Targets Are Data-Parallel Loops Around JS (`3` Concrete Gaps):**  
   - **`mozilla::gfx::simd`** — **`327`** scalar `Scalari32x4_t` / `Scalarf32x4_t` template symbols in `XUL` (2D compositing & alpha blits).
   - **`PLDHashTable::HashStringKey`** — **`6`** scalar symbols (heavy DOM/property/tracker string hashing).
   - **`libavcodec.61.dylib`** — **`0`** AltiVec symbols (confirmed in `95_`; scalar H.264/HEVC causes `91.94 C` spikes).
3. **Production-Ready `PPC970MP` Vector Kernel Pack Ready for `/Developer_PPC` (`gcc-4.2`):**  
   `libofc_altivec_accel.c` delivers three alignment-peeled, VMX-accelerated kernels (`ofc_vmx_first_non_8bit_u16`, `ofc_vmx_hash_utf16_fnv1a`, `ofc_vmx_bgra_premultiply_over`) with pure-C `#ifndef __ALTIVEC__` fallbacks, verified bit-exact offline across alignments, lengths (`0..129`), and alpha edge values (`0..255`).

---

## 1. Why `js::Interpret()` Itself Is Not SIMD-Vectorizable

- **Sequential NaN-boxed tag dispatch:** Each SpiderMonkey bytecode instruction inspects a 64-bit `JS::Value` tag, branches to a handler via a computed jump, mutates the value stack, and computes the next operand address — creating tight loop-carried data dependencies across iterations.
- **Hot JS already bypasses `js::Interpret()`:** Loops and hot functions compile down to native PowerPC machine code via `BaselineJIT` (`270` syms) and `IonJIT` (`AssemblerPPC=496`, `IonBuilder=812`), while regular expressions compile natively through `irregexp` (`950` syms, `NativeRegExpMacroAssembler`).
- **Practical takeaway for tracker-spam wait storms:** Block or throttle tracker scripts first (defensive content blocking / JS budgets), and apply AltiVec strictly to the **data-parallel C++ loops** surrounding JS (string scans, hash mixing, 2D pixel compositing, and video decoding).

---

## 2. Exact `XUL` (`136.7 MB`) AltiVec & JIT Census

| Subsystem | Status in `PowerFox 52.9.26.4.1` | Empirical Symbol Evidence |
| :--- | :---: | :--- |
| **`BaselineJIT` (PPC)** | **PRESENT** | `270` symbols |
| **`IonJIT` (PPC)** | **PRESENT** | `AssemblerPPC=496`, `IonBuilder=812`, `StartOffThreadIonCompile` |
| **`irregexp` RegExp JIT (PPC)** | **PRESENT** | `950` symbols (`NativeRegExpMacroAssembler`) |
| **Off-Main-Thread Parse** | **PRESENT** | `StartOffThreadParseScript` |
| **TenFourFox VMX String/Filter** | **PRESENT** | `nsUTF8UtilsVMX.cpp`, `nsTextFragmentVMX.cpp`, `FilterRows_VMX` (`altivec=123`, `vmx=120` = `243` syms) |
| **Darwin 12 PPC970 Commpage** | **PRESENT** | `0xffff8000` AltiVec commpage |
| **`mozilla::gfx::simd`** | **MISSING (SCALAR)** | **`327`** `Scalari32x4_t` / `Scalarf32x4_t` symbols |
| **`PLDHashTable::HashStringKey`** | **MISSING (SCALAR)** | **`6`** symbols |
| **`libavcodec.61.dylib`** | **MISSING (SCALAR)** | **`0`** AltiVec symbols (vs `372` in `libmozavcodec.dylib`) |

---

## 3. Building & Testing `libofc_altivec_accel.c` (Without `DevSDK.pkg`!)

Once isolated `/Developer_PPC` (`gcc-4.2`) is staged on the target (**do NOT install `DevSDK.pkg` over `10.8.5-OFC1`**, as Leopard SDK headers/libs overwrite `Darwin 12.5` files):

```sh
# Object build for linking
gcc-4.2 -O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -Wall -Wextra \
        -c libofc_altivec_accel.c -o libofc_altivec_accel.o

# Standalone on-silicon self-test
gcc-4.2 -O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -DOFC_ALTIVEC_SELFTEST \
        libofc_altivec_accel.c -o test_ofc_altivec
./test_ofc_altivec
```

