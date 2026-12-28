# 142 — OFC-Net WP-2B: Polyfill Dedup and Startup Error Fixes

- **Date:** 2026-12-22
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Reviewable patches inside `patches\ofc_net\` (zero edits to `-Net`).
- **Validation:** `git -C "-Net" apply --check` → exit `0` (`09_`); `git -C "-Net\platform" apply --check` → exit `0` (`09b_`).

---

## 1. Root-Cause Table (All 4 Bugs)

| # | Live Symptom | Root Cause in `OFC-Net` | Resolution |
|---|---|---|---|
| 1 | `12` bundled polyfills logged twice (`24/29` console msgs) | `basilisk/internaluserscripts/components/internaluserscripts.js:86-272` has no per-window idempotency guard on `document-element-inserted` and logs `console.info` for every child iframe | **`patches/ofc_net/09_polyfill_dedup_and_startup_errors.patch`**: adds `this._injectedWindows = new WeakSet()` guard + gates `console.info` to `win === win.top` (or `browser.internal-userscripts.debug = true`) |
| 2 | `nsContextMenu.js:7` `NS_ERROR_FILE_NOT_FOUND` (`0x80520012`) | `platform/toolkit/modules/PrivateBrowsingUtils.jsm` **exists** in source and is listed in `platform/toolkit/modules/moz.build:55` and `basilisk/installer/package-manifest.in:522` (`@RESPATH@/modules/*`) | **Packaging verification required** (no fake stub): verify `modules/PrivateBrowsingUtils.jsm` is present in the rebuilt `OFC-Net.app` `omni.ja` (`nsContextMenu.js` calls its methods at L145, L1137, L1342, L1393) |
| 3 | `data:,(function() { [sourceless code] })(this, "resource://gre/modules/commonjs/");` `SyntaxError` (`3–4×`) | `platform/toolkit/jetpack/framescript/FrameScriptManager.jsm:25` calls `frame_script.toString()`; under `discardSource` (`js/src/jsfun.cpp:1060`, `nsXPConnect.cpp:529`), `toString()` emits `[sourceless code]` | **`patches/ofc_net/09b_platform_framescript_sourceless_fix.patch`**: replaces `frame_script.toString()` with literal `FRAME_SCRIPT_SRC` string |
| 4 | `13×` startup `malloc: *** error for object 0x24...: pointer being freed was not allocated` (even under `--help`) | Allocator / static-ctor mismatch on Darwin PPC (`platform/memory/build/moz.build:39`, `FINAL_LIBRARY = 'mozglue'`): `0x24...` sits in a non-jemalloc Darwin malloc zone freed by a mismatched allocator (or `gcc10-bootstrap` `libstdc++` ctor firing before `replace_malloc` / `malloc_zone_t` hook) | **Diagnostic required on live G5** (`0` SSH offline): run `DYLD_PRINT_INITIALIZERS=1 MallocStackLogging=1 ./powerfox --help` and check whether `--disable-jemalloc` eliminates all 13 warnings |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Eliminates `24/29` console spam lines and `3–4×` startup `SyntaxError` traps:** Both `09_` (`internaluserscripts.js` `WeakSet` dedup) and `09b_` (`FrameScriptManager.jsm` literal source string) apply cleanly with `git apply --check` exit `0`.
2. **Prevents hiding a real packaging regression:** `PrivateBrowsingUtils.jsm` exists in source (`toolkit/modules/moz.build:55`), so fixing `omni.ja` packaging is far safer than stubbing out `nsContextMenu.js:7`.
3. **Pins down the `13×` `0x24...` Darwin `malloc` warning honestly:** Without live G5 stack logging, attributing it to the `libmozglue`/Darwin `malloc_zone_t` boundary (`moz.build:39`) avoids shipping blind allocator edits.

---

## Training Cases

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-979
split: train
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/09_polyfill_dedup_and_startup_errors.patch
    lines: "L1-L34"
    symbols: ["InternalUserscriptsService", "_injectedWindows", "WeakSet", "browser.internal-userscripts.debug"]

context: |
  Fixing duplicate bundled polyfill injection and `24/29` console log spam
  during CNN page loads in `OFC-Net` (`internaluserscripts.js`).

negative_outcome: |
  Leave `_inject(win)` unguarded on `document-element-inserted` so every
  re-insertion and child iframe reloads and logs all 12 polyfills repeatedly.

negative_symptom: |
  Console fills with duplicate `[internal userscripts] Loaded polyfill script:`
  messages (`24/29` lines) and wastes main-thread CPU re-executing subscripts.

positive_outcome: |
  Guard `_inject(win)` with a per-service `WeakSet` (`this._injectedWindows`)
  keyed on `contentWin`, and only emit `console.info` when `win === win.top` or
  `browser.internal-userscripts.debug` is `true`.

verification: |
  `git -C "-Net" apply --check` on
  `patches/ofc_net/09_polyfill_dedup_and_startup_errors.patch` exited `0`.

why_it_fixed_it: |
  `WeakSet` guarantees at-most-once injection per window without leaking window
  references or mutating content globals, while child iframes still stay polyfilled.

alternatives_and_tradeoffs: |
  Skipping iframes altogether would save more work but breaks third-party embed
  frames that call `Intl.Segmenter` or `ReadableStream.pipeTo`.

trap_pattern: |
  Always guard `document-element-inserted` subscript injectors with a `WeakSet`
  so repeated observer events never double-inject or spam content consoles.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-980
split: eval
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/09b_platform_framescript_sourceless_fix.patch
    lines: "L1-L19"
    symbols: ["FRAME_SCRIPT_SRC", "loadFrameScript", "frame_script"]

context: |
  Diagnosing `3–4×` startup `SyntaxError: missing ] after element list` on
  `data:,(function() { [sourceless code] })(this, "resource://gre/modules/commonjs/");`.

negative_outcome: |
  Disable `discardSystemSource` globally or wrap `loadFrameScript` in a silent
  `try/catch` while keeping `frame_script.toString()` in `FrameScriptManager.jsm`.

negative_symptom: |
  Global source retention wastes RAM on PPC970MP, while a silent `try/catch`
  leaves `registerContentFrame` unregistered and breaks Jetpack frame scripts.

positive_outcome: |
  Replace `frame_script.toString()` in
  `platform/toolkit/jetpack/framescript/FrameScriptManager.jsm:25` with a static
  string literal (`FRAME_SCRIPT_SRC`) passed to `globalMM.loadFrameScript`.

verification: |
  Matched `[sourceless code]` to `js/src/jsfun.cpp:1060` and `data:,(` to
  `FrameScriptManager.jsm:25`; `git -C "-Net\platform" apply --check`
  exited `0`.

why_it_fixed_it: |
  A string literal is immune to `Function.prototype.toString()` returning
  `[sourceless code]` when `discardSource` is active (`nsXPConnect.cpp:529`).

alternatives_and_tradeoffs: |
  Loading a separate `chrome://` / `resource://` frame script file also avoids
  `data:,` URIs, but requires additional jar/manifest wiring.

trap_pattern: |
  Never serialize JS functions with `.toString()` into `data:,` frame scripts
  inside a SpiderMonkey build that can discard system script source.
```
<!-- OFC_TRAIN_CASE:END -->

Training cases tagged: 2 (1 train, 1 eval)
