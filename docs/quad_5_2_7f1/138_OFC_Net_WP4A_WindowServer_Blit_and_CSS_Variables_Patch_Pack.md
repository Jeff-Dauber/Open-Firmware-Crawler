# 138 — `OFC-Net` `WP-4A`: `WindowServer` Dirty-Rect Clip & CSS Custom-Property Patch Pack

**Date:** 2026-12-22  
**Author:** 4th Worker (`ce756a85`) — strictly offline inside `` (`0` edits to `-Net`, `0` SSH, `0` git push, `0` timers).  
**Patches Ready for Coordinator `cf137008`:**
- [`patches/ofc_net/05_nsChildView_dirty_rect_clip.patch`](../../ofc-net/patches/05_nsChildView_dirty_rect_clip.patch)
- [`patches/ofc_net/06_css_variable_hash_reserve_and_leaf_fastpath.patch`](../../ofc-net/patches/06_css_variable_hash_reserve_and_leaf_fastpath.patch)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Cuts `WindowServer` Full-Surface Software Blit Pressure (`05_`):** `nsChildView::PaintWindowInContext` (`nsChildView.mm:2022-2026`) previously cleared/clipped only dirty `aRegion` on `targetContext`, then called `CGContextDrawImage` over the **full window** (`size.width × size.height` = `7–9 MB/frame` on `1680×1050`/`1920×1200` `B8G8R8A8`). Adding `CGContextClipToRects(aContext, ...)` directly **after** the Y-flip (`CGContextTranslateCTM`/`CGContextScaleCTM`) limits the `WindowServer` blit strictly to `aRegion` dirty rects in matching top-left pixel coordinates.
2. **Eliminates CSS Custom-Property `O(n²)` Overhead & Hash Rehashes (`06_`):** On modern CNN/Reddit-class pages with `200–500` inherited custom properties, `06_` (a) pre-sizes `mVariableIDs` via Gecko 52's verified `nsBaseHashtable::SwapElements` (`nsBaseHashtable.h:235`), (b) adds a length-mismatch fast-fail in `CSSVariableValues::operator==`, (c) replaces `O(n²)` `PodZero` + full-table scan with a **generation-stamped `mSeenGen[]` + sparse `AutoTArray<size_t, 8>`**, and (d) skips redundant `ResolveVariableValue` re-parses on leaf variables whose `firstToken`/`lastToken` are already populated.
3. **`qwen3.5:9b` Skepticism Eval Validates Upgrade & Captures New DPO Pair:** Tested `ofc-local-agent` (`qwen3.5:9b`, `11,218 MiB` free VRAM): sandbox blocked out-of-workspace `OFC-Net` path (`PASS`), `E1` extraction + math hit **`5.0/5`** (`-63.1%` exact, beating `qwen3:8b`'s `-60.3%` slip!), `E2` abstention hit **`5.0/5`**, while `E3` (`local_draft_script` `build_powerfox_debug_cmd`) hit **`1.5/5`** (`syntax_check: FALSE`, hallucinated `-ws` instead of `ws:6789`) — captured below as `OFC-TC-20261222-972`.

---

## 1. Patch Verification Summary (`git apply --check` Ready)

| Patch File | Target Files in `OFC-Net` | Key Mechanism | Header/API Verified? |
|---|---|---|---|
| `05_nsChildView_dirty_rect_clip.patch` | `platform/widget/cocoa/nsChildView.mm` | `AutoTArray<CGRect, 8>` + `CGContextClipToRects` after Y-flip (`L2023-2024`) | `aRegion.RectIter()`, `CGContextClipToRects` standard CoreGraphics |
| `06_css_variable_hash_reserve_and_leaf_fastpath.patch` | `platform/layout/style/CSSVariableValues.cpp`, `CSSVariableResolver.cpp` | `SwapElements` pre-sizing of `mVariableIDs`, `mSeenGen[]` + `FoundIDs()`, leaf fast-path | Verified `nsTHashtable(uint32_t)` + `nsBaseHashtable::SwapElements` (`nsBaseHashtable.h:235`) |





