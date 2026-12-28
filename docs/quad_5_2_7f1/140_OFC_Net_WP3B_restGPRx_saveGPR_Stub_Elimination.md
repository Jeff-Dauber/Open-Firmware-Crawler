# 140 — `OFC-Net` `WP-3B`: `restGPRx` / `saveGPR` Stub Root-Cause & Elimination Options

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline inside `` (**0 edits to `-Net`**, 0 SSH, 0 git push, 0 timers).  
**Patch Deliverable:** [07_mozconfig_no_save_restore_stubs.patch](../../ofc-net/patches/07_mozconfig_no_save_restore_stubs.patch)

---

## Project-Goal Significance & High-Impact Takeaways

1. **`-Os` Is *Not* Causing `restGPRx` / `saveGPR` (`8.0–10.7%` of `th[0]`):**  
   Full repo audit of `-Net` (`mozconfig-ofc-net-ppc970`, `platform/configure.in`, `platform/old-configure.in`, `platform/build/`, and every `platform/**/moz.build`) found **only `1` `-Os` hit** — a comment in `platform/media/libopus/moz.build:L111` (`# -Os is significantly slower...`).
2. **Exact Cause — Darwin PPC ABI `rs6000_savres_strategy` (Out-of-Line `libgcc` Stubs):**  
   Even at `-O2`, `GCC 12.4.0` on `powerpc-apple-darwin*` emits `bl saveGPR` / `b restGPRx` out-of-line prologue/epilogue helpers whenever a function saves many non-volatile GPRs (`r14..r31`). Across live `OFC-Net.app` profiling:
   - Pre-patch: `restGPRx` (`72`) + `saveGPR` (`41`) = **`113` (`10.7%` of `th[0]`)**
   - Leg A: `restGPRx` (`178`) + `saveGPR` (`139`) = **`317` (`9.6%` of steady `th[0]`)**
   - Leg B: `restGPRx` (`125`) + `saveGPR` (`114`) = **`239` (`8.0%` of steady `th[0]`)**
3. **Avoid Hallucinated Flags — `-msave-restore` / `-mno-save-restore` Does *Not* Exist on `rs6000`:**  
   `-msave-restore` is a **RISC-V** GCC option. There are **3 real levers** for `powerpc-apple-darwin`:
   - **Immediate (`07_mozconfig_no_save_restore_stubs.patch`):** Bump `-O2` → `-O3` (`-O3 -mcpu=7450 -mtune=970 -maltivec`) to reduce call-frame frequency via inlining while keeping `-mcpu=7450` safe.
   - **A/B Benchmark Only:** `-mmultiple` (`stmw`/`lmw` — verify live because `PPC970MP` cracks `stmw`/`lmw` in microcode, so it can lose vs inline `stw`/`lwz`).
   - **True 100% Elimination (Compiler Rebuild):** Patch **`rs6000_savres_strategy`** inside GCC's `gcc/config/rs6000/rs6000-logue.cc` to force `SAVE_INLINE_GPRS | REST_INLINE_GPRS` (eliminates every `bl saveGPR` / `b restGPRx` call completely, reclaiming `8–10%` of steady `th[0]`!).

---

## 1. Audited Files & Exact Results

| File / Tree | Result |
| :--- | :--- |
| `mozconfig-ofc-net-ppc970:L27` | `-O2 -mcpu=7450 -mtune=970 -maltivec` (`0` `-Os`) |
| `platform/old-configure.in:L766,L822,L824` | Defaults `-O3` / `-O2` (`-freorder-blocks`) |
| `platform/**/moz.build` (full scan) | **`1` hit total**: comment in `platform/media/libopus/moz.build:L111` |
| `platform/layout/style/moz.build`, `xpcom/string/moz.build` | **`0`** `-Os` / `saveGPR` / `restGPR` hits |



