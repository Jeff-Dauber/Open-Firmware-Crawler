# 134 — `reroute64` Opcode Decoder Deep-Dive (`0x16e878`, `0x16e888`, `0x119a2c`, `bctr`, `0x112b88`) & `PPC970MP` Optimizations

**Date:** 2026-12-22  
**Binary Audited (Read-Only):** `captures/ml_ppc_10_8_5_dissection/extracted_bins/usr/libexec/reroute/reroute64` (`1,017,088 B`, `0xFEEDFACF`, stripped `nsyms=0`, `__text` `vm=0x1031a0`, `foff=0x21a0`, `size=0x94210` / `606,736 B`).  
**Cross-Checked Dossiers:** [`98_`](98_reroute64_ZeroSym_Function_and_CPUID_Recovery_Atlas.md), [`113_`](113_Post_PowerFox_OFC2_Freeze_and_Horizon2_reroute64_SSE4_Execution_Plan.md), [`119_`](119_WP4_reroute64_SafetyBrake_Tuning_and_PPC64_AltiVec_SSE4_Cave_Trampolines.md), [`131_`](131_reroute64_DeepDive_Dispatch_CrossCheck_and_CrossCompiler_Discovery.md).  
**Scope:** Strictly offline (`0` SSH, `0` edits to `README.md`/`State.md`/`.git`, `0` timers).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Conclusive Disproof of `0x16e878`/`0x16e888` as `0F 38` `SSE4` Dispatchers:** Full PPC64 disassembly proves **both** candidates from `131_` are **`cmplwi r7, 0xf` 16-entry unsigned range checks** (`0x50..0x5f` and `0xb0..0xbf`) paired with a 64-bit `srd`+`andi. 1` bitmask test (`0x16e8c4: cmplwi r10, 0x38`) and 8-bit `lbzx`/`addi 1`/`stbx` frequency/refcount increments into `r2[]`. **Neither site decodes `0F 38`!**
2. **Confirmed Genuine Opcode Dispatch & `hw.optional.supplementalsse3` Path:** **`0x00119a2c`** **IS** a genuine `x86_64` opcode binary-search dispatch tree (`cmplwi r30, 0xc7/0xc0/0xbe/0xb8`, inside a massive **`19,856 B` (`0x4d90`) stack frame**!). Both bare **`bctr` sites** (`0x135654` and `0x1570b0`) are **tail-call function-pointer dispatches** (not jump tables). **`0x00112b88`** loads **`0x198420` (`"hw.optional.supplementalsse3"`)**, confirming the sysctl/CPUID feature path alongside `__cstring` flags `X64_CPUID_NOSSSE3` (`0x197b10`) and `X64_CPUID_NOSSE3` (`0x197b28`).
3. **High-Leverage `PPC970MP` Optimization Map:** `__text` contains **`56` `icbi`**, **`82` `sync`**, and **`46` `isync`** barriers (`X64_PCACHE_SYNC=1`), plus a `19,856 B` emitter frame at `0x119a58`. Replacing linear/binary-search dispatch for hot opcodes, hoisting/batching `icbi`/`sync`, mapping `128-bit` `SSE` ops to native `AltiVec` (`128-bit` VMX), and emitting branchless `6`-op SWAR `POPCNT` (safe on `PPC970MP` DD1.1 without `0x700` traps) offer the cleanest speedup targets.

---

## 1. Per-Address Disassembly & Verdict Matrix

| Address | Decoded Role | Genuine `x86_64` Opcode Handler? | Comparison vs. Prior Dossiers |
|---|---|---|---|
| **`0x0016e878`** | `addi r7, r8, -80; cmplwi r7, 0xf` (`0x50 <= r10 <= 0x5f`) | **NO (`0F 38` false positive)** — 16-entry range check + `lbzx/addi 1/stbx` counter bump in `r2[]` | Refines `131_`: not an `0F 38` `SSE4` dispatcher |
| **`0x0016e888`** | `addi r7, r10, -176; rlwinm r7, r7, 0, 16, 31; cmplwi r7, 0xf` (`0xb0 <= r10 <= 0xbf`) | **NO (`0F 38` false positive)** — 16-entry range check followed by `0x16e8c4: cmplwi r10, 0x38; srd; andi. 1` | Same `srd`+`andi. 1` bitmask idiom proven false-positive in `113_` for `0x150c7c` |
| **`0x00119a2c`** | `cmplwi r30, 0xc7` → `0xc0` → `0xbe` → `0xb8` binary-search tree (`addi r1, r1, 0x4d90`) | **YES** — genuine `x86_64` opcode binary-search dispatch & emitter epilogue | Confirms `98_` & `131_` verbatim |
| **`0x00135654`** | `bctr` #1 (`0x4e800420`): `r2 = base + idx*0x18`, `mtctr 16(r2)`, `lwz r4, 20(r2)`, restore frame `r1+=80` | **Tail-call table callback** (not a dense opcode jump table) | Matches `131_` count (`2` bare `bctr`; `51` `bctrl` calls in `__text`) |
| **`0x001570b0`** | `bctr` #2 (`0x4e800420`): `mtctr 4(r30)`, `lwz r3, 8(r30)`, restore frame `r1+=96` | **Tail-call object/callback dispatch** (not a dense opcode jump table) | Matches `131_` count (`2` bare `bctr`) |
| **`0x00112b88`** | `stwu r1, -128(r1)` ... `lis r4, 0x1a; addi r4, r4, -31712` (`0x198420`) → `bl 0x106060` | **CPUID / `hw.optional.supplementalsse3` emitter** (`"hw.optional.supplementalsse3"` verified at `foff=0x97420`) | Confirms `98_` & `131_` (`X64_CPUID_NOSSSE3` @ `0x197b10`, `X64_CPUID_NOSSE3` @ `0x197b28`) |

### Key PPC64 Evidence Excerpts

#### A. `0x0016e870..0x0016e8d4` (Range Check + Bitmask, *NOT* `0F 38`)
```text
0x16e870: 5548043e  rlwinm r8, r10, 0, 16, 31      ; r8 = (uint16_t)r10
0x16e874: 38e8ffb0  addi   r7, r8, -80 (0xffb0)    ; r7 = r8 - 0x50
0x16e878: 2807000f  cmplwi cr0, r7, 0xf            ; 0x50..0x5f check (NOT 0x0f prefix!)
0x16e87c: 4081ff44  bngt   cr0, 0x16e7c0
0x16e880: 38eaff50  addi   r7, r10, -176 (0xff50)  ; r7 = r10 - 0xb0
0x16e884: 54e7043e  rlwinm r7, r7, 0, 16, 31
0x16e888: 2807000f  cmplwi cr0, r7, 0xf            ; 0xb0..0xbf check
0x16e88c: 41810084  bgt    cr0, 0x16e910
0x16e89c: 7d2238ae  lbzx   r9, r2, r7              ; per-slot 8-bit counter++
0x16e8a0: 39290001  addi   r9, r9, 1
0x16e8a4: 7d2239ae  stbx   r9, r2, r7
...
0x16e8c4: 280a0038  cmplwi cr0, r10, 0x38          ; bitmask upper bound (0x38)
0x16e8c8: 4181ff28  bgt    cr0, 0x16e7f0
0x16e8cc: 7ca84436  srd    r8, r5, r8
0x16e8d0: 71080001  andi.  r8, r8, 0x0001          ; 1-bit membership test
```

#### B. `0x00119a10..0x00119a58` (Genuine Opcode Binary-Search Dispatch)
```text
0x119a10: 281e00c7  cmplwi cr0, r30, 0xc7
0x119a14: 41824d7c  beq    cr0, 0x11e790
0x119a18: 418118e8  bgt    cr0, 0x11b300
0x119a1c: 281e00c0  cmplwi cr0, r30, 0xc0
0x119a20: 41810ba0  bgt    cr0, 0x11a5c0
0x119a24: 281e00be  cmplwi cr0, r30, 0xbe
0x119a28: 41816284  bgt    cr0, 0x11fcac
0x119a2c: 281e00b8  cmplwi cr0, r30, 0xb8
0x119a30: 4182610c  beq    cr0, 0x11fb3c
0x119a34: 41810008  bgt    cr0, 0x119a3c
0x119a38: 48009398  b      0x122dd0
...
0x119a58: 38214d90  addi   r1, r1, 19856 (0x4d90)  ; 19,856 B stack frame epilogue
```

#### C. Verified `__cstring` & Barrier Counts
- `X64_CPUID_NOSSSE3`: `foff=0x96b10` (`~0x197b10`)
- `X64_CPUID_NOSSE3`: `foff=0x96b28` (`~0x197b28`)
- `X64_PCACHE_SYNC`: `foff=0x96b70` (`~0x197b70`)
- `libreroute_tls`: `foff=0x96f79` (`~0x197f79`)
- `0x198420` (`foff=0x97420`): **`"hw.optional.supplementalsse3"`**
- `__text` barrier instructions: **`icbi = 56`**, **`sync = 82`**, **`isync = 46`**

---

## 2. Concrete `PPC970MP` Optimization Opportunities

1. **Batch `icbi` / `sync` / `isync` Cache Maintenance (`X64_PCACHE_SYNC=1`):** With `56` `icbi`, `82` `sync`, and `46` `isync` sites in `__text`, batching translated basic-block writes per page/region and issuing a single `sync` + `isync` tail instead of per-instruction flushing cuts `PPC970MP` pipeline-stall overhead during JIT storms (`WebKit`/JS).
2. **Replace Hot Binary-Search Branches (`0x119a2c`) with Compact 256-Entry Dispatch or Hot-First Layout:** `0x119a2c` chains `cmplwi`+`beq`/`bgt` tests across a `19,856 B` (`0x4d90`) frame; flattening hot `x86_64` opcodes (`0x50..0x5f`, `0x88..0x8b`, `0xb8..0xbf`) into a compact table or branch-predicted top-level checks trims mispredict penalties on `PPC970MP`'s deep 16-stage integer pipeline.
3. **Reduce Register Spilling in the `19,856 B` (`0x4d90`) Frame:** `0x119a5c..0x119a80` saves/restores non-volatile `r13..r31` and `VRSAVE` (`mtspr 256, r12`) on emitter exit; splitting cold opcode paths (`0x11e790`, `0x11fb3c`, `0x122dd0`) out of the hot function avoids unnecessary full-frame spills.
4. **Native `AltiVec` (`128-bit` VMX) Mapping for `SSE`/`SSSE3`/`SSE4`:** Use `PPC970MP`'s hardware `128-bit` vector unit directly (e.g., `vperm` for `PSHUFB`, `vaddsws`/`vaddubs` for packed adds, PowerISA 2.01 cave trampolines from `119_` for `PMULLD`) while guarding `hw.optional.supplementalsse3` (`0x112b88`/`0x198420`).
5. **Branchless `6`-Op SWAR `POPCNT` Fallback (Safe on `PPC970MP` DD1.1):** Emit branchless shift-mask-multiply SWAR `popcnt` rather than bare `popcntb` if targeting DD1.1 silicon where `popcntb` can fault with `0x700` (per [`80_`](80_Max_Feasible_OSX_Port_Roadmap_Kext_Sources_and_Reroute_SSE4_Upgrade.md)).

---


