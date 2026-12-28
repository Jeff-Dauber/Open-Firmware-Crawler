# 135 — Cross-Compiler (`osxcross` + `cctools-port`) Setup & `PPC970MP` AltiVec Optimization Pack

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Deliverables:**
- Host setup recipe: [setup_ofc_osxcross.sh](../../build-system/wsl-cross/setup_ofc_osxcross.sh) (`--check` / `--dry-run` safe, zero Apple SDKs bundled)
- Optimization pack builder: `build_ppc970_altivec_opt_pack.py` (`--selftest` `4/4 PASS`, pure Python 3 stdlib)
**Grounded Sources:** [131_reroute64_DeepDive_Dispatch_CrossCheck_and_CrossCompiler_Discovery.md](131_reroute64_DeepDive_Dispatch_CrossCheck_and_CrossCompiler_Discovery.md), [132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md](132_reroute64_Full_Architecture_Bugs_and_LeftOnTable_Optimizations.md)  
**Hygiene:** Strictly offline (zero SSH, zero edits to `README.md`/`State.md`/`.git`, zero personal paths, zero secrets).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Heat Host Cross-Compile Setup (`x86_64-apple-darwin12` + `powerpc-apple-darwin`):**  
   `setup_ofc_osxcross.sh` provides a reproducible, legal WSL2/Linux recipe using `tpoechtrager/osxcross` (`10.8` SDK) for **`x86_64-apple-darwin12`** — keeping heavy C/C++ builds off the aging liquid-cooled G5 Quad. *(For full **`powerpc-apple-darwin`** sysroot + GCC cross-builds, use existing [`tools/cross_ppc_wsl/`](../../build-system/wsl-cross/README.md) `01_`–`03_` to avoid duplicating the PPC setup.)*
2. **Directly Targets `reroute64`'s Measured `PPC970MP` Headroom (`132_`):**  
   `build_ppc970_altivec_opt_pack.py` packs **4 reusable, verified `PowerISA 2.01` kernels (`104 B` total)** targeting the exact gaps measured in `132_`: `0` `dcbz`/`dcbt`/`dcbtst`, `56` `dcbst`+`icbi` flush pairs, only `142` AltiVec ops, and missing `SSE4.1` `PMULLD`.
3. **Recommended Compiler Flags for `osxcross` / GCC / Clang:**  
   `-O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -Wall -Wextra`

---

## 1. Optimization Pack Kernel Summary (`104 B` Total, PowerISA 2.01 Native)

| Kernel | Size | Verified Purpose | Gap Closed (`132_`) |
| :--- | :---: | :--- | :--- |
| **`batched_icache_flush_128b`** | `32 B` | Loops `dcbst`/`icbi` by **`128 B`** stride with **1 trailing `sync; isync`** | Cuts `sync`/`isync` overhead up to `8x` per `1 KB` JIT block (`56` pairs) |
| **`dcbz_dcbt_prefetch_128b`** | `24 B` | `dcbt` + `dcbtst` stream prefetch + **`128 B` `dcbz`** zero-fill | `reroute64` currently emits **`0`** `dcbz`/`dcbt`/`dcbtst` |
| **`pmulld_powerisa_2_01`** | `32 B` | `vspltisw`/`vrlw`/`vmulouh`/`vmsumuhm`/`vslw`/`vadduwm` (`4x u32` mod `2^32`) | Zero `POWER8+` opcodes; 100% native `PPC970MP` |
| **`vxor_vrlw_vperm_mix`** | `16 B` | `128-bit` ARX quarter-mix (`vxor` + `vrlw` + `vperm`) | Building block for crypto/memcpy/string shuffling |

---

## 2. Quick Usage (Strictly Offline / Safe)

```bash
# 1. Check WSL2/Linux host tools (zero writes, zero network):
bash live_session/setup_ofc_osxcross.sh --check

# 2. Print full build plan with your legal SDK tarball:
bash live_session/setup_ofc_osxcross.sh --dry-run --sdk /path/to/MacOSX10.8.sdk.tar.xz

# 3. Verify all 4 PowerISA 2.01 kernels offline:
python3 live_session/build_ppc970_altivec_opt_pack.py --selftest
```

