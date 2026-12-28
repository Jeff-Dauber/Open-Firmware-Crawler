# 141 — `OFC-Net` `WP-4B`: String Copy, `s_HashKey` & `:has(> compound)` Hotpath Patch

**Date:** 2026-12-22  
**Author:** 4th Worker (`ce756a85`) — strictly offline inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` timers).  
**Patch Ready for Coordinator (`git apply --check`: `EXIT=0`):** [`patches/ofc_net/08_css_string_and_selector_hotpath.patch`](../../ofc-net/patches/08_css_string_and_selector_hotpath.patch) (`4,912 B`, `134` lines).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Cuts `s_HashKey` Calls in Half (`50%`) via Gecko 52 `GetOrInsert()`:** Both `CSSVariableValues::Put()` and `CSSVariableResolver::Put()` previously called `mVariableIDs.Get(aName, &id)` and then `mVariableIDs.Put(aName, id)` on every new variable — double-hashing every UTF-16 custom property name. Replacing the pair with single-lookup `mVariableIDs.GetOrInsert(aName)` (`prevCount` check) halves `s_HashKey` samples (`81` in Leg B) directly.
2. **Eliminates Redundant `nsAString_internal::Assign` / `Finalize` Churn:** Both `Put()` methods and both `Variable()` constructors previously accepted `nsString aValue` **by value**, forcing extra refcount/copy pairs per variable on every restyle (`203`/`193` samples in Leg A). Changing to `const nsString& aValue` removes those redundant copies across `.h` + `.cpp` with zero ABI break inside `layout/style/`.
3. **Turns `:has(> compound)` From `O(subtree)` Into `O(direct children)`:** In `nsCSSRuleUtils::RelativeSelectorListMatches`, simple direct-child `:has(> .foo)` rules (`leftmost == relative->mSelectors`) previously called `node->GetNextNode(aAnchor)`, walking every descendant node instead of only `GetFirstElementChild()` → `GetNextElementSibling()`.

---

## 1. Patch Changes Summary (`08_css_string_and_selector_hotpath.patch`, `L1-L134`)

| Target File | Change | Expected Hotspot Impact |
|---|---|---|
| `CSSVariableValues.h` / `.cpp` | `nsString aValue` → `const nsString& aValue` (`Put`, `Variable`); `Get()` + `Put()` → single `GetOrInsert()` | Cuts `Assign`/`Finalize` & `s_HashKey` (`50%`) on inherited copies |
| `CSSVariableResolver.h` / `.cpp` | `nsString aValue` → `const nsString& aValue` (`Put`, `Variable`); `Get()` + `Put()` → single `GetOrInsert()` | Cuts `Assign`/`Finalize` & `s_HashKey` (`50%`) on resolver inserts |
| `nsCSSRuleUtils.cpp` | Direct-child fast path (`GetFirstElementChild` / `GetNextElementSibling`) for `case '>':` when `leftmost == relative->mSelectors` | Eliminates full-subtree walks on simple `:has(> ...)` rules |

*(Verified `nsBaseHashtable::GetOrInsert` in `nsBaseHashtable.h:123` and `GetFirstElementChild`/`GetNextElementSibling` in `nsINode.h:1901,1913` — `LookupForAdd` does not exist on Gecko 52 `nsBaseHashtable`!)*



