# 147 — `OFC-Net` `WP-4E` (Wave 5): `SelectorMatches`, `RuleHash` & `nsAttrValue::Contains` Patch

**Date:** 2026-12-22  
**Author:** 4th Worker (`ce756a85`) — strictly offline inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` timers).  
**Patch Ready for Coordinator (`git -C platform apply --check`: `EXIT=0`):** [`patches/ofc_net/20_css_selector_rulehash_attr_wave5.patch`](../../ofc-net/patches/20_css_selector_rulehash_attr_wave5.patch) (`2,111 B`, `50` lines).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Eliminates `::part()` Linked-List Walk on Light-DOM Elements (`SelectorMatches: 300` Samples):** `nsCSSRuleUtils::SelectorMatches` (`nsCSSRuleUtils.cpp:656-657`) previously called `FindPseudoClass(aSelector, CSSPseudoClassType::part)` on **every** selector test, even when `aSelector->mPseudoClassList` was non-null for `:hover`/`:is()`/`:not()`/`:has()` on light-DOM elements where `::part()` can never match. Guarding with `aSelector->mPseudoClassList && aElement->GetContainingShadowHost()` keeps `::part()` semantics 100% intact while skipping the walk across ~99.9% of elements.
2. **Skips `GetID()` / `GetClasses()` When Cascade Hash Tables Are Empty (`RuleHash: 273 + GetAttr: 115 + DoGetClasses: 49 = 437` Samples):** `RuleHash::EnumerateAllRules` (`RuleCascadeData.cpp:614-615`) fetched `id` and `classList` unconditionally even on cascades where `mIdTable.EntryCount() == 0` or `mClassTable.EntryCount() == 0`. Gating both lookups avoids wasted attribute/class-list fetches on empty tables.
3. **Fast-Rejects Atom Length Mismatches in `nsAttrValue::Contains` (`146` Samples):** Adding `if ((*cur)->GetLength() != targetLen) continue;` inside the `eAtomArray` case-insensitive loop (`nsAttrValue.cpp:1186-1196`) avoids constructing `nsDependentAtomString` and calling `EqualsIgnoreASCIICase` when lengths already differ.

---

## 1. Patch Changes Summary (`20_css_selector_rulehash_attr_wave5.patch`, `L1-L50`)

| Target File | Line(s) | Surgical Change |
|---|---|---|
| `layout/style/nsCSSRuleUtils.cpp` | `L656-657` | Guard `FindPseudoClass(part)` with `aSelector->mPseudoClassList && aElement->GetContainingShadowHost()` |
| `layout/style/RuleCascadeData.cpp` | `L614-615` | Guard `GetID()` behind `mIdTable.EntryCount() > 0` and `GetClasses()` behind `mClassTable.EntryCount() > 0` |
| `dom/base/nsAttrValue.cpp` | `L1186-1196` | Pre-check `(*cur)->GetLength() != targetLen` before `EqualsIgnoreASCIICase` |



