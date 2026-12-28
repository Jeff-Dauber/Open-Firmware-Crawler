# 152 — `OFC-Net` Waves 4–6: `ResolveRevertLayerValues`, Shadow-Tree `IsInShadowTree()`, & Hover Hotpath Cases

**Date:** 2026-12-22  
**Author:** 4th Worker (`ce756a85`) — strictly offline (`0` edits to `-Net`, `0` SSH, `0` git push, `0` timers).  
**Live Results Verified on `PowerMac11,2` (`192.168.10.200`, `5.0 GB` RAM):**
- `15_` (`ResolveRevertLayerValues`): live `srr0` → **`0`**
- `23_` (`GetContainingShadowHost` → inline `IsInShadowTree()`): **`94 → 0`**, `hold_ms` **`2.251 ms`** (all-time low!)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Wave 4–6 Fixes Completely Eliminated Three Live Top-12 Hotspots:** `ResolveRevertLayerValues` (`XUL+0x2596668`) dropped to `0` via `mHasRevertLayer` gating (`15_`), `GetContainingShadowHost` dropped `94 → 0` via inline `IsInShadowTree()` (`23_`), and `hold_ms` hit an all-time low of **`2.251 ms`** on `PowerMac11,2`.
2. **Next Two Instant Wave 7 Wins (`16.6%` Combined Histogram Share):** Twelve by-value `for (nsCOMPtr<nsIStyleRuleProcessor> processor : group->mItems)` loops in `nsCSSRuleProcessor.cpp` (`L153,163,173,183,201,233,250,358,377,396,415,433`) drive `AddRef`/`Release` (`8.3%`), and unreserved `AncestorFilter::mHashes` in `nsCSSRuleUtils.cpp:1848-1923` drives `EnsureCapacity` (`8.3%`).
3. **Preserves Every Real Failure-to-Fix Lesson as Balanced Training Data:** Captures 4 verified 17-field `OFC_TRAIN_CASE` blocks (`OFC-TC-20261222-1209..1212`, `3 train / 1 eval`) covering `mHasRevertLayer` gating, `GetContainingShadowHost` → `IsInShadowTree`, `HasStateDependentStyle` hoisting with shadow-tree safety, and the Wave 7 `nsCOMPtr` by-value `AddRef` trap.







