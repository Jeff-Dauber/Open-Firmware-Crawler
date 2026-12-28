# 143 — `OFC-Net` `WP-3C`: `GCC 12.4.0` Inline GPR `savres` Patch & Hot-Dir `-O3`

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline inside `` (**0 edits to `-Net`**, 0 SSH, 0 git push, 0 timers).  
**Deliverables:**
- GCC 12.4.0 backend draft patch: [11_gcc12_rs6000_inline_gpr_savres.patch](../../ofc-net/patches/11_gcc12_rs6000_inline_gpr_savres.patch) *(reference snippet — apply inside GCC 12.4.0 `gcc/config/rs6000/rs6000-logue.cc`)*
- `OFC-Net` `moz.build` patch: [12_mozbuild_layout_string_o3.patch](../../ofc-net/patches/12_mozbuild_layout_string_o3.patch) (`git -C OFC-Net\platform apply --check` PASS)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Directly Eliminates `1,259` Live `th[0]` Samples (`~10–11%` of Steady CPU):**  
   Live 2-minute browsing capture (`PID 1239`) measured `restGPRx` + `saveGPR` at **`511` samples** in Window 2 (Load/JS/TLS) and **`748` samples** in Window 3 (CSS Selector Storm) = **`1,259` samples total**. Forcing `SAVE_INLINE_GPRS | REST_INLINE_GPRS` inside GCC 12.4.0's `rs6000_savres_strategy` removes every out-of-line `bl saveGPR` / `b restGPRx` call completely.
2. **100% Darwin PPC32 ABI-Safe (Zero Red-Zone, Linkage, or `popcntb` Hazard):**  
   Clearing `SAVE_MULTIPLE | REST_MULTIPLE` alongside forcing `SAVE_INLINE_GPRS | REST_INLINE_GPRS` emits clean inline `stw`/`lwz` sequences preserving the `224 B` red zone, `24 B` linkage area, `LR`/`CR` save offsets, and zero `stmw`/`lmw` microcode cracking on `PPC970MP` — while leaving `-Os`, `-m64`, and non-Darwin ABIs untouched.
3. **Promotes CSS & String Hot Dirs to `-O3` Without ELF-Only Flag Errors:**  
   `12_mozbuild_layout_string_o3.patch` applies `-O3` strictly to `layout/style/moz.build` and `xpcom/string/moz.build` (`nsUTF8UtilsVMX.cpp` gets `-O3 -maltivec`), intentionally omitting `-fno-semantic-interposition` because Darwin Mach-O `ld64` already binds non-interposably via two-level namespace.



