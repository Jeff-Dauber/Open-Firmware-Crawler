# 137 — `OFC-Net` `WP-3A`: `PPC970MP` AltiVec, `FilterProcessing`, `ffvpx` & `zlib` Audit

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Scope:** Strictly offline inside `` (zero edits to `-Net`, zero SSH, zero git push, zero timers).  
**Deliverables:**
- `git apply`-ready patch: [04_mozconfig_perdir_o3_and_ffvpx_audit.patch](../../ofc-net/patches/04_mozconfig_perdir_o3_and_ffvpx_audit.patch)
- Verifier: `verify_filter_processing_altivec.py` (`--selftest` `3/3 PASS`)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Explains `ffvpx` Config Truth (Zero `.S` Files, Zero H.264 AltiVec):**  
   `platform/media/ffvpx/libavcodec/ppc/` contains **7 files**: `hpeldsp_altivec.c`, `hpeldsp_altivec.h`, `mathops.h`, `moz.build`, `videodsp.c`, `vp8dsp_altivec.c`, and `vp9dsp_altivec.c` — **zero `.S` assembly files** and **zero H.264 AltiVec sources**. That is why `HAVE_ALTIVEC_EXTERNAL=0`, `HAVE_ALTIVEC_INLINE=0`, and `CONFIG_H264CHROMA/DSP/PARSE/QPEL=0` are intentional; VP8/VP9/Hpel already compile via `HAVE_ALTIVEC=1` C intrinsics.
2. **Safe Per-Directory `-O3` Patch Ready (`04_mozconfig_perdir_o3_and_ffvpx_audit.patch`):**  
   Leaves `mozconfig-ofc-net-ppc970` safely at global `-O2 -mcpu=7450 -mtune=970 -maltivec` (dodging GCC 10.5.0 `-mcpu=970` `TARGET_POWERPC64` `li r4,0` miscompilation), while promoting `-O3 -maltivec` strictly on verified hot AltiVec `.c`/`.cpp` files in `gfx/ycbcr`, `gfx/qcms`, and `ffvpx/libavcodec/ppc`.
3. **Caught `qwen3.5:9b` Hallucinations Despite `5/5` Verifier Pass (`3.0 / 5.0` → `4.0 / 5.0`):**  
   On Test 1 (`build_ppc970_altivec_opt_pack.py`), `qwen3.5:9b` hallucinated **`64 B`** G3/G4 cache lines (actually **`32 B`**!) and misnamed `vmulouh`/`vmsumuhm` as `"Multiply High"` (actually **Multiply Odd Unsigned Halfword** / **Multiply-Sum Unsigned Halfword Modulo**). On Test 2 (narrow `135_` slice), it scored **`4.0/5.0`** and cleanly abstained on out-of-context G3/G4 stride.

---

## 1. Subsystem Verification Table (`-Net`)

| Subsystem | Status | Finding |
| :--- | :---: | :--- |
| **`gfx/ycbcr/`** | Wired | `yuv_convert_ppc.cpp` (`-maltivec`, `FilterRows_VMX`); patch adds `-O3`. |
| **`gfx/qcms/`** | Wired | `transform-altivec.c` (`-maltivec`); patch adds `-O3`. |
| **`media/libjpeg/`** | Wired | `11` `simd/powerpc/*-altivec.c` files (`-maltivec`); `jsimd.c` cleanly omits `-maltivec`. |
| **`media/ffvpx/libavcodec/ppc/`** | Wired (VP8/VP9/Hpel only) | `HAVE_ALTIVEC=1`; **no `.S` files** & **no H.264 AltiVec** (`CONFIG_H264*=0`). Patch adds `-O3 -maltivec`. |
| **`gfx/2d/`** | **Scalar fallback** | `FilterProcessingScalar.cpp` only on PPC (`Scalaru8x16_t`/`i32x4_t`/`f32x4_t`); spec verified in `verify_filter_processing_altivec.py`. |
| **`modules/zlib/`** | **Scalar fallback** | `MOZ_Z_inflate_fast` (`43` live samples); `inffast.c:L310` still notes G3 `750CXe` heuristics (`32 B` line). |
| **`js/src/jit/osxppc/`** | Clean | `#if _PPC970_` branch-hint `at`-bits, `mfocrf`, `mcrxr` trap avoidance, **`0` `popcntb`**. |





