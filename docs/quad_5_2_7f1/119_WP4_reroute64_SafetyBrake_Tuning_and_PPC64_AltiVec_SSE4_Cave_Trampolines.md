# 119 — WP-4: `reroute64` Safety-Brake Tuning & `PPC64`/AltiVec `SSE4`/`POPCNT` Cave Trampolines

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Tool:** `build_reroute64_tuning_and_sse4_cave.py` (`--selftest` `4/4 PASS`, pure Python 3 stdlib, strictly offline)  
**Grounded Source:** [113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md](113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md)  
**Hygiene:** Strictly offline (zero SSH, zero edits to `State.md`/`README.md`, zero git commits, zero personal paths, zero secrets).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Exact Verified Cave Footprint (`112 B` Used / `7,696 B` Available at `0x101390`):**  
   All three `PPC64`/AltiVec trampolines plus both `16 B` constant permute masks fit in just **`112` bytes** (`1.46%` of the `7,696 B` / `0x1e10 B` zero-filled internal `__TEXT` cave at `0x101390` in `reroute64`), leaving **`7,584 B` free** for future `SSE4.1`/`SSE4.2` dispatch glue.
2. **Honest PowerISA 2.01 (`PPC970MP`) Silicon Audit:**  
   - `POPCNT` (`popcntb r3, r3` = `0x7c6300f4`, `r0,r0` = `0x7c0000f4`) + `mulld` + `srdi 56` verifies exact across all 64-bit edge cases *(guard against `PPC970MP` DD1.1 if needed with `PVR`/SWAR)*.
   - `PCMPEQQ` (`vcmpequw` + word-swap `vperm` + `vand`) is **100% native PowerISA 2.01 / `PPC970MP` AltiVec**.
   - **`PMULLD` Upgraded to 100% Native PowerISA 2.01 / `PPC970MP` AltiVec (`32 B`):** Replaces `POWER8+` `vmulouw`/`vmuleuw` with 16-bit partial-product lowering (`vspltisw v0,0; vspltisw v16,-16; vrlw v5,v3,v16; vmulouh v6,v2,v3; vmsumuhm v7,v2,v5,v0; vslw v7,v7,v16; vadduwm v2,v6,v7; blr`) — eliminating the extra `16 B` `pmulld_low32_pack` mask!
3. **Crypto Reality Check:**  
   Even after `POPCNT` and `SSE4.1` cave trampolines, `x86_64` crypto running under `reroute64` still lacks **`AES-NI`, `PCLMULQDQ`, `AVX`, and `BMI2`**, and **cannot replace native `PPC970MP` `AltiVec` + `ppc64` builds for TLS**.

---

## 1. Reversible `/usr/libexec/reroute/environment` Tuning Profiles

| Profile | `REROUTE_CAREFUL` | `X64_PCACHE_SYNC` | Command |
| :--- | :---: | :---: | :--- |
| **Baseline (Default)** | `7` | `1` | `sh tune.sh baseline` (or `rollback`) |
| **Fast (Experimental)** | `0` | `0` | `sh tune.sh fast` |

Safety/rollback protocol (emitted via `--emit-env-scripts`):
1. One-time backup: `cp -p /usr/libexec/reroute/environment /usr/libexec/reroute/environment.orig`.
2. Rewrite to a temporary staging file (`environment.fast`) and swap atomically with `mv -f`.
3. Roll back instantly via `cp -p environment.orig environment.rb && mv -f environment.rb environment`.

---

## 2. Cave Layout at `0x101390` (`112 B` Used / `7,584 B` Free)

| Trampoline | VA Start | Size | Exact Verified Instructions |
| :--- | :---: | :---: | :--- |
| **`popcnt_r64`** | `0x00101390` | `36 B` | `popcntb r3,r3` (`0x7c6300f4`), load `0x0101010101010101` into `r4`, `mulld r3,r3,r4`, `srdi r3,r3,56`, `blr` |
| **`pmulld_sse41`** | `0x001013B4` | `32 B` | `vspltisw v0,0`, `vspltisw v16,-16`, `vrlw v5,v3,v16`, `vmulouh v6,v2,v3`, `vmsumuhm v7,v2,v5,v0`, `vslw v7,v7,v16`, `vadduwm v2,v6,v7`, `blr` *(100% native PowerISA 2.01 PPC970MP)* |
| **`pcmpeqq_sse41`** | `0x001013D4` | `16 B` | `vcmpequw v2,v2,v3`, `vperm v5,v2,v2,v4`, `vand v2,v2,v5`, `blr` *(100% native PPC970MP)* |
| *Alignment pad* | `0x001013E4` | `12 B` | Zero-fill to 16-byte boundary |
| `pcmpeqq_word_swap` | `0x001013F0` | `16 B` | `04 05 06 07 00 01 02 03 0C 0D 0E 0F 08 09 0A 0B` |

