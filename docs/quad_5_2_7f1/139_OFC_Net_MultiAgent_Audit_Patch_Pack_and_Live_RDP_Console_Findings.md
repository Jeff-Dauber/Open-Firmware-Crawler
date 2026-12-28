# 139 — `OFC-Net` Multi-Agent Audit, Patch Pack (`WP-2A`/`3A`/`4A`), and Live RDP Console Trace

**Date:** 2026-12-22  
**Target:** `PowerMac11,2` (`4× PPC970MP @ 2.50 GHz`, `4,608 MB` DDR2-533, `NV43`, `Mac OS X 10.8.5-OFC1` / `Darwin 12.5.0`)  
**Audited Repo:** `-Net` (`ofc-net-main @ 3f65925`, `platform @ 37c5d6d9f`) — **0 edits made to `OFC-Net`**  
**Live Browser:** `/Applications/OFC-Net.app/Contents/MacOS/powerfox` (fresh WSL2 `GCC 12.4.0` build)

## Project-Goal Significance & High-Impact Takeaways
- **Live built-in RDP console + network trace works end-to-end on `OFC-Net.app`:** Launching on `about:blank` with `--start-debugger-server 6000`, SSH port-forwarding `127.0.0.1:16000 → 127.0.0.1:6000`, attaching `consoleActor`, and calling `navigateTo` `https://www.cnn.com` captured **`47` network events, `29` ConsoleAPI logs, and `9` media warnings (`0` JS errors)** from byte 0 using `ofc_rdp_console_capture.py`.
- **Direct live validation of Worker 4's CSS/hash hotspot + new `restGPRx`/`saveGPR` catch:** Sampling the `200%` CPU `www.cnn.com` load (`sample 2246`) confirmed `mozilla::CSSVariableResolver::Resolve` (`20`), `nsTHashtable<nsStringHashKey>::s_HashKey` (`16`), `nsCSSRuleUtils::SelectorMatches` (`98`), **and `restGPRx` (`72`) + `saveGPR` (`41`) = `113` samples (`10.7%` of all main-thread time!)**.
- **Five `git apply --check`-clean patches + one critical NO-GO safety gate delivered** strictly inside `patches\ofc_net\` (zero unapproved edits to `OFC-Net`).
- **Skeptical `ofc-local-agent` (`qwen3.5:9b`) testing caught real bugs & generated verified DPO data:** Uncovered a missing `code` parameter schema trap (`0.5/5` ungrounded → `4.5/5` grounded with `file_paths`), G3/G4 `32 B` vs `64 B` cacheline & `vmulouh`/`vmsumuhm` hallucinations (`3.0/5` → `4.0/5`), and `E3` `-ws` vs `ws:6789` syntax failure (`1.5/5`), while hitting `5.0/5` on exact arithmetic (`-63.1%`) and clean abstention.

---

## 1. Stage 2 Patch Pack Inventory (All `git apply --check` PASS)

| WP | Worker | Artifact | Verified Status & Impact |
|---|---|---|---|
| **WP-2A** | Worker 2 (`5bc72262`) | [`01_basilisk_js_network_tls_prefs.patch`](../../ofc-net/patches/01_basilisk_js_network_tls_prefs.patch) | `git apply --check`: **EXIT 0**. Fixes `basilisk.js:640` `network.http.pipelining.ssl = false` (was overriding `all.js:1507`), `network.dns.disableIPv6 = true`, explicit `ChaCha20-Poly1305` enables (`nsNSSIOLayer.cpp:2363-2366` already prefers `X25519`), `dom.min_timeout_value` `4→16 ms`, `dom.min_background_timeout_value` `1000→5000 ms`. |
| **WP-2A** | Worker 2 | `02_nss_freebl_ppc32_altivec_gate_FEASIBILITY_NOTE.md` | **NO-GO** on blind `target_arch=="ppc"` toggle: `gcm-ppc.c` requires POWER8 ISA 2.07 `vpmsumd`/VSX and `chacha20poly1305-ppc.c` calls ELFv2 `chacha20vsx` (`chacha20-ppc64le.s`). Safe path = standalone VMX v1 BE32 kernels. |
| **WP-2A** | Worker 2 | [`03_mozconfig_ld64_dead_strip.patch`](../../ofc-net/patches/03_mozconfig_ld64_dead_strip.patch) | `git apply --check`: **EXIT 0**. Adds `-Wl,-dead_strip` to `LDFLAGS` in `mozconfig-ofc-net-ppc970:14` (notes XPCOM/`NS_EXPORT` caveat before `-fvisibility=hidden`). |
| **WP-3A** | Worker 3 (`e0549a52`) | [`04_mozconfig_perdir_o3_and_ffvpx_audit.patch`](../../ofc-net/patches/04_mozconfig_perdir_o3_and_ffvpx_audit.patch) | `git apply --check`: **EXIT 0**. Keeps global `-O2 -mcpu=7450 -mtune=970 -maltivec`; adds per-file `-O3 -maltivec` to `yuv_convert_ppc.cpp`, `transform-altivec.c`, `hpeldsp_altivec.c`, `vp8dsp_altivec.c`, `vp9dsp_altivec.c`. Leaves `HAVE_ALTIVEC_EXTERNAL=0` & `CONFIG_H264DSP=0` (`0` `.S` files, `0` H.264 PPC files). |
| **WP-3A** | Worker 3 | `verify_filter_processing_altivec.py` | `--selftest`: **3/3 PASS**. Verifies `42` BGRA premultiply-over edge cases, Q8 `ColorMatrix`, and `32 B` (G3/G4) vs `128 B` (PPC970) cacheline stride safety. |
| **WP-4A** | Worker 4 (`ce756a85`) | [`05_nsChildView_dirty_rect_clip.patch`](../../ofc-net/patches/05_nsChildView_dirty_rect_clip.patch) | `git apply --check`: **EXIT 0**. Clips `aContext` to `aRegion` dirty rects via `AutoTArray<CGRect, 8>` + `CGContextClipToRects` before `CGContextDrawImage` (eliminates `7–9 MB/frame` full-window blits to `WindowServer`). |
| **WP-4A** | Worker 4 | [`06_css_variable_hash_reserve_and_leaf_fastpath.patch`](../../ofc-net/patches/06_css_variable_hash_reserve_and_leaf_fastpath.patch) | `git apply --check`: **EXIT 0**. Uses Gecko 52 `nsTHashtable(uint32_t)` + `SwapElements` to pre-size `mVariableIDs`, adds length check in `operator==`, replaces `O(n²)` `PodZero` with generation-stamped `mSeenGen[]` + sparse `AutoTArray`, adds leaf-variable fast-path. |

Supporting dossiers: [`136_OFC_Net_WP2A_...md`](136_OFC_Net_WP2A_Network_NSS_AltiVec_and_ld64_Patch_Pack.md) (`-950..954`), [`137_OFC_Net_WP3A_...md`](137_OFC_Net_WP3A_PPC970_AltiVec_FilterProcessing_ffvpx_and_zlib_Audit.md) (`-955..957`), [`138_OFC_Net_WP4A_...md`](138_OFC_Net_WP4A_WindowServer_Blit_and_CSS_Variables_Patch_Pack.md) (`-970..972`, cleaned to `0` errors).

---

## 2. Live `OFC-Net.app` Built-In Browser Debugger & Console Findings (`www.cnn.com`)

**Capture artifact:** `captures/ofc_net_console_trace/rdp_20261222_130511/summary.json` (`30.01 s`, `user.js` backed up & cleanly restored afterward).

### A. Why Direct Launch Timed Out vs. `about:blank` Attach Success
- Launching straight into `https://www.cnn.com` pinned `PID 2246` at **`200.7%` CPU**, starving the main-thread RDP accept handler (`hello` timed out after `10 s`).
- Launching on `about:blank` started listening on `127.0.0.1:6000` in **`4 s`**, returned the full `756`-byte RDP `hello` packet (`networkMonitor`, `webConsoleCommands`, `profilerDataFilterable`, `documentLoadingMarkers`), attached `PageError`, `ConsoleAPI`, `NetworkActivity`, and `FileActivity`, and navigated cleanly to `https://www.cnn.com`.

### B. Console, Error, and Network Findings (`rdp_20261222_130511`)
- **Counts:** `js_errors=0`, `css_warnings=0`, `js_warnings=9` (all `category: "media"`), `console_api_total=29` (`info=26`, `log=3`), `network_events=47` (`200`: `26`, `304`: `20`, `1` in-flight).
- **Duplicate bundled polyfill injection (`24/29` console messages):** All `12` `[internal userscripts] Loaded polyfill script:` entries (`Intl.DisplayNames`, `Intl.ListFormat`, `Intl.RelativeTimeFormat.formatToParts`, `Intl.Segmenter`, `Document.elementFromPoint`, `getAnimations`, `HTMLImageElement.decode`, `TransformStream`, `TextEncoderStream`, `TextDecoderStream`, `ReadableStream.pipeTo`, `ReadableStream.pipeThrough`) ran **twice** during the single CNN load (likely main document + iframe).
- **Media warnings (`9/9`):** `4×` `"Specified 'type' attribute of 'video/mp4' is not supported"` + `4×` `"All candidate resources failed to load"` + `1×` `"Cannot play media. No decoders for requested formats: video/mp4..."` (expected under `fast_sw` with `media.ffmpeg.enabled=false`, `media.mediasource.mp4.enabled=false`).
- **Top domains & slowest requests:** `media.cnn.com` (`24`), `www.cnn.com` (`13`), `ix.cnn.io` (`5`), `registry.api.cnn.io` (`1`, stalled), `cdn.cnn.com` (`1`), `experience.piano.io` (`1`), `js.stripe.com` (`1`, `403 ms`), `cdn.tinypass.com` (`1`). Even `304 Not Modified` image revalidations took **`1,411 ms`** and **`1,141 ms`** (root document `200`: `1,058 ms`; `count.json` XHR `304`: `476 ms`).
- **3 `stdout`/`stderr` startup bugs captured independently of RDP:**
  1. `13×` `malloc: *** error for object 0x24...: pointer being freed was not allocated` (occurs even under `--help`!).
  2. `chrome://browser/content/nsContextMenu.js, line 7: NS_ERROR_FILE_NOT_FOUND` (missing `.jsm` import in packaged `omni.ja`).
  3. `3–4×` `SyntaxError: missing ] after element list` in `data:,(function() { [sourceless code] })(this, "resource://gre/modules/commonjs/");`.

### C. Live `sample 2246` Main-Thread Stack (`www.cnn.com`, `200%` CPU, `1,055` samples)
| Symbol | Samples | Action |
|---|---:|---|
| `nsCSSRuleUtils::SelectorMatches` | `98` | Expected CSS cost on CNN DOM |
| `nsAString_internal::Finalize` | `79` | String churn during style/attr matching |
| **`restGPRx` + `saveGPR`** | **`72 + 41 = 113`** | **`10.7%` of `th[0]`!** Investigate GCC `-Os` vs `-O2` / out-of-line save/restore stubs |
| `ContentEnumFunc` | `61` | RuleHash enumeration |
| `nsStringBuffer::ToString` | `41` | String copy churn |
| `RuleHash::EnumerateAllRules` | `35` | RuleHash enumeration |
| **`CSSVariableResolver::Resolve`** | **`20`** | Directly targeted by `06_css_variable_hash_reserve_and_leaf_fastpath.patch` |
| **`nsTHashtable<nsStringHashKey>::s_HashKey`** | **`16`** | Directly targeted by `06_css_variable_hash_reserve_and_leaf_fastpath.patch` |

---

## 3. Recommended Next Steps (Priority Order)
1. **Apply `01_`, `03_`, `04_`, `05_`, `06_` on WSL2 `/root/ofc_net_build_src`** and rebuild (`OFC-Net` `GCC 12.4.0`), then re-run both `ofc_powerfox_profiler.py` and `ofc_rdp_console_capture.py`.
2. **Investigate the `13×` startup `malloc` error**, `nsContextMenu.js:7` `NS_ERROR_FILE_NOT_FOUND`, and `commonjs` `SyntaxError` in `omni.ja`.
3. **Gate or cache the `12` bundled polyfill userscripts** so they do not re-eval inside non-target iframes.
4. **Investigate why `restGPRx`+`saveGPR` is `10.7%` of `th[0]`** (check if GCC `-O2` is emitting `-msave-toc-indirect` / out-of-line GPR save/restore stubs in `layout/style/`).
5. **Note on corpus numbering:** `136_OFC_Net_WP2A_...md` shares filename prefix `136_` with `136_ld64_...md` (rename only if Coordinator prefers unique numeric prefixes).
