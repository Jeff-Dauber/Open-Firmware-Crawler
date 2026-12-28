# 144 — `OFC-Net` `WP-4C` (Wave 3): `:has()`, `CSSVariableResolver` Early-Exit & String Fast-Reject Patch

**Date:** 2026-12-22  
**Author:** 4th Worker (`ce756a85`) — strictly offline inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` timers).  
**Patch Ready for Coordinator (`git -C platform apply --check`: `EXIT=0`):** [`patches/ofc_net/10_css_selector_and_string_wave3.patch`](../../ofc-net/patches/10_css_selector_and_string_wave3.patch) (`3,562 B`, `84` lines).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Skips Entire `CSSVariableResolver` Pipeline When `aSpecified->Count() == 0`:** Live `PID 1239` Window 2 showed `Finalize (712) + Assign (689) = 1,401` and `s_HashKey (243) + SearchTable<1> (178) + Add (65) = 486`. Most DOM elements inherit `:root`'s custom properties without declaring any new ones — returning early when `aSpecified->Count() == 0` (`CSSVariableDeclarations.h:134`) bypasses `mVariableIDs` allocation, `mSeenGen` heap allocation, `AddVariablesToResolver()`, `EnumerateVariableReferences`, Tarjan `RemoveCycles()`, and `ResolveVariable()` completely.
2. **Eliminates Redundant `:has()` `SetProperty` Churn & Leaf Subtree Walks (`629` Samples):** In `nsCSSRuleUtils::RelativeSelectorListMatches`, guarding `SetProperty(nsGkAtoms::hasSelectorDependency, ...)` with `!GetProperty(...)` stops hammering the DOM property table on every `:has()` test, and `if (!aAnchor->GetFirstElementChild()) break;` skips text-only/leaf elements immediately on descendant `:has(...)` rules.
3. **Cheap Integer/Length Fast-Rejects in `CSSVariableValues::operator==`:** Checks `mVariableName.Length()`, `mFirstToken`, `mLastToken`, and `mValue.Length()` on both same-index and hash-fallback paths before invoking UTF-16 `Equals()`. *(Note on `nsIAtom*` migration: converting variable names to atoms would further shrink `s_HashKey`, but requires cross-tree edits to `CSSVariableDeclarations`, `nsRuleNode`, and DOM APIs; this Wave-3 patch stays minimal and localized.)*

---

## 1. Patch Changes Summary (`10_css_selector_and_string_wave3.patch`, `L1-L84`)

| Target File | Change | Expected Impact |
|---|---|---|
| `layout/style/CSSVariableResolver.cpp` | Early exit when `aSpecified->Count() == 0` (`*mOutput = *aInherited; return;`) | Eliminates resolver hash/alloc/Tarjan work on non-declaring elements |
| `layout/style/CSSVariableValues.cpp` | Check name length, `mFirstToken`/`mLastToken`, and value length before `Equals()` | Fast-rejects mismatches without scanning UTF-16 buffers |
| `layout/style/nsCSSRuleUtils.cpp` | Guard `SetProperty(nsGkAtoms::hasSelectorDependency)` w/ `!GetProperty(...)`; skip `case ' ':` if `!aAnchor->GetFirstElementChild()` | Cuts property-table churn & leaf walks inside `:has()` (`629` samples) |



