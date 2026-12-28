# 148 — `OFC-Net` `WP-3E` (Wave 5): `mozjemalloc` `128 B` Cache Line & `PPC970` JIT Red-Zone Patch

- **Date:** 2026-12-22
- **Author:** Worker 3 (`e0549a52-6365-49ab-8bc5-659599394dbf`, Gemini Helium)
- **Scope:** Strictly inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` active timers).
- **Patch:** [`patches/ofc_net/21_mozjemalloc_128b_and_jit_wave5.patch`](../../ofc-net/patches/21_mozjemalloc_128b_and_jit_wave5.patch) (`git -C "-Net\platform" apply --check` → `EXIT=0`).

---

## Project-Goal Significance & High-Impact Takeaways
1. **Eliminates cross-core `mozjemalloc` false sharing on `PowerMac11,2`:** Raising `CACHELINE_2POW` from `6` (`64 B`) to `7` (`128 B`) on PowerPC aligns every arena `OSSpinLock` (`malloc_spinlock_t`) and `MALLOC_RTREE_NODESIZE` node to the PPC970MP's real `128 B` L1/L2 cache line, reducing multi-core lock bouncing across the Quad's 4 cores.
2. **Removes cracked `stwu` + frame teardown from Baseline/Ion `convertUInt32ToDouble`:** Using the Darwin PPC32 ABI's guaranteed `224`-byte red zone (`-8(r1)` / `-4(r1)`) removes both the cracked `stwu rT,-8(r1)` and matching `addi r1,r1,8` while keeping `stw -> lfd` doubleword pairs in separate G5 dispatch groups.
3. **Avoids a subtle signed-vs-unsigned `fcfid` miscompilation:** Leaves `convertUInt64ToDouble` (`MacroAssembler-ppc.cpp:294`) on its exact safe decomposition because PowerISA 2.01 `fcfid` converts **signed** `int64_t`, not unsigned `uint64_t`.

---

## 1. Change Summary

| Target File | Lines | Change | Risk / ABI |
|---|---|---|---|
| `memory/mozjemalloc/jemalloc.c` | `420-421` (`L609` consumer) | `#if defined(__ppc__) \|\| defined(__POWERPC__)` → `#define CACHELINE_2POW 7` (`128 B`), else `6` (`64 B`) | Low; comment explicitly notes over-estimates are safe |
| `js/src/jit/osxppc/MacroAssembler-ppc.cpp` | `175-215` (`convertUInt32ToDouble`) | Under `#ifdef _PPC970_`, replace `stwu(temp, r1, -8)` / `addi(r1, r1, 8)` with red-zone `stw(temp, r1, -8)`, `stw(src, r1, -4)`, `lfd(..., r1, -8)` | Low; `r1` is 16-byte aligned and Darwin PPC32 guarantees a `224 B` red zone |
| `js/src/jit/osxppc/MacroAssembler-ppc.cpp` | `294` (`convertUInt64ToDouble`) | Document why `fcfid` is NOT wired directly (signed `int64_t -> double`) | Zero; no codegen change |

---

## Training Cases

```yaml
id: OFC-TC-20261222-989
task_type: perf_diagnosis
source_refs:
  - path: decompiled_rom/quad_5_2_7f1/148_OFC_Net_WP3E_Wave5_mozjemalloc_128B_and_JIT.md
    symbols: ["CACHELINE_2POW", "MALLOC_RTREE_NODESIZE", "malloc_spinlock_t"]
prompt: >
  On PowerMac11,2 (4x PPC970MP @ 2.50 GHz), memory/mozjemalloc/jemalloc.c:420
  sets `#define CACHELINE_2POW 6`. Is this optimal for PPC970MP, and what is
  the minimal safe fix?
incorrect_reasoning: >
  64 bytes matches all modern 64-bit CPUs including PowerPC G5, and
  jemalloc.c already documents that CACHELINE_2POW is only for L1 aliasing.
  Keep CACHELINE_2POW at 6 and switch OSSpinLock to pthread_mutex_t instead
  to avoid cross-core contention across the four PPC970MP cores.
correct_reasoning: >
  PPC970/970FX/970MP use 128-byte L1/L2 cache lines, not 64-byte lines.
  Setting CACHELINE_2POW to 6 under-pads malloc_spinlock_t (OSSpinLock) and
  MALLOC_RTREE_NODESIZE, allowing two independent arena locks or rtree nodes
  to share a single 128-byte line and bounce across the Quad's 4 cores. Guard
  `#define CACHELINE_2POW 7` under `#if defined(__ppc__) || defined(__POWERPC__)`.
verification:
  - git -C OFC-Net/platform apply --check patches/ofc_net/21_mozjemalloc_128b_and_jit_wave5.patch -> EXIT 0
```

```yaml
id: OFC-TC-20261222-990
task_type: isa_codegen_safety
source_refs:
  - path: decompiled_rom/quad_5_2_7f1/148_OFC_Net_WP3E_Wave5_mozjemalloc_128B_and_JIT.md
    symbols: ["convertUInt32ToDouble", "convertUInt64ToDouble", "fcfid"]
prompt: >
  In js/src/jit/osxppc/MacroAssembler-ppc.cpp, convertUInt32ToDouble uses
  `stwu(temp, r1, -8)` and convertUInt64ToDouble has an XXX comment mentioning
  `fcfid`. Which optimization is safe directly on PPC970 under Darwin PPC32?
incorrect_reasoning: >
  Replace convertUInt64ToDouble directly with `fcfid` since PPC970 implements
  fcfid in hardware and the XXX comment already recommends pushing the
  register pair, loading into an FPR, and issuing fcfid. Keep `stwu` in
  convertUInt32ToDouble because Darwin PPC32 forbids writing below r1 before
  explicitly decrementing the stack pointer.
correct_reasoning: >
  In convertUInt32ToDouble, Darwin PPC32 guarantees a 224-byte red zone below
  r1 (which stays 16-byte aligned), so replacing cracked `stwu rT,-8(r1)` plus
  `addi r1,r1,8` with plain `stw -8(r1)`/`stw -4(r1)`/`lfd -8(r1)` is safe and
  removes a cracked G5 instruction and teardown while keeping store-to-load
  pairs separated across dispatch groups. In convertUInt64ToDouble, `fcfid` is
  signed int64->double in PowerISA 2.01, so wiring it directly for unsigned
  uint64 without a bit-63 fixup silently produces wrong negative doubles.
verification:
  - git -C OFC-Net/platform apply --check patches/ofc_net/21_mozjemalloc_128b_and_jit_wave5.patch -> EXIT 0
```
