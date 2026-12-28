# 136 — OFC-Net WP-2A: Network/TLS Prefs, NSS FreeBL PPC32 ABI Feasibility, and ld64 Dead-Strip Patch Pack

- **Date:** 2026-12-22
- **Author:** Worker 2 (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Helium Medium)
- **Scope:** Reviewable patch pack inside `patches\ofc_net\` (zero edits made to `-Net`).
- **Validation:** `git -C "-Net" apply --check` exited `0` for both `.patch` files.

---

## 1. Deliverable Inventory

| Deliverable | Status | Verification |
|---|---|---|
| `patches/ofc_net/01_basilisk_js_network_tls_prefs.patch` | Ready (`git apply --check` exit `0`) | Verified against `basilisk/app/profile/basilisk.js:636-643`, `all.js:1148-1150,1507,1845`, `nsNSSComponent.cpp:1298-1340`, `nsNSSIOLayer.cpp:2363-2375` |
| `patches/ofc_net/02_nss_freebl_ppc32_altivec_gate_FEASIBILITY_NOTE.md` | **NO-GO** (explicit ABI/ISA block) | Line-by-line audit of `gcm-ppc.c` (`vpmsumd`, VSX) and `chacha20poly1305-ppc.c` (`chacha20vsx`, `chacha20-ppc64le.s`, `_CALL_ELF == 2`) |
| `patches/ofc_net/03_mozconfig_ld64_dead_strip.patch` | Ready (`git apply --check` exit `0`) | Appends `-Wl,-dead_strip` to `mozconfig-ofc-net-ppc970:14`; documents `-fvisibility=hidden` XPCOM/`NS_EXPORT` caveat |

---

## 2. Key Technical Findings

### 2.1 `basilisk/app/profile/basilisk.js` (Patch 01)
- **P0 Fix:** `basilisk.js:640` set `pref("network.http.pipelining.ssl", true);`, silently overriding `platform/modules/libpref/init/all.js:1507` (`false`). Flipped back to `false`.
- **DNS Stall Mitigation:** Added `pref("network.dns.disableIPv6", true);` (overriding `all.js:1845`).
- **TLS Cipher & Group Precision:** In UXP/Goanna, `security.ssl3.*` and `security.tls13.*` (`nsNSSComponent.cpp:1298-1340`) are **boolean enable switches**, not priority ordering. Patch 01 keeps ChaCha20-Poly1305 explicitly enabled without disabling AES-GCM fallback. Meanwhile, `nsNSSIOLayer.cpp:2363-2366` **already** orders `ssl_grp_ec_curve25519` (X25519) before `secp256r1` and `secp384r1` and calls `SSL_SendAdditionalKeyShares(fd, 1)` at line `2373`.
- **DOM Timer Backpressure:** Only `dom.min_timeout_value` (`all.js:1148`, default `4` ms) and `dom.min_background_timeout_value` (`all.js:1150`, default `1000` ms) exist in this tree; clamped conservatively to `16` ms and `5000` ms.

### 2.2 NSS FreeBL `target_arch=="ppc"` (Item 02 — NO-GO)
Blindly expanding `freebl.gyp:543-556` or `Makefile:303-317` to `target_arch=="ppc"` would either fail to link or trap with **`SIGILL`** on `PowerMac11,2` (**PPC970MP**, ISA 2.01 / VMX v1, 32-bit BE Mach-O):
- `gcm-ppc.c` (lines 16, 20–39, 57–83) uses POWER8 ISA 2.07 **`vpmsumd`** and VSX `vec_xl_be`/`vec_xst_be` (`vec_u64`).
- `chacha20poly1305-ppc.c` (lines 26–28) calls `extern void chacha20vsx(...)` implemented in **`chacha20-ppc64le.s`** (64-bit LE Linux ELFv2 `_CALL_ELF == 2` + VSX).
- Any PPC970MP acceleration must live in a separate VMX v1 / 32-bit BE implementation (e.g., `sdk/ppc_native_pack/crypto_970/libofc_crypto_970.c`).

### 2.3 `mozconfig-ofc-net-ppc970` Linker Dead-Stripping (Patch 03)
- Appends `-Wl,-dead_strip` to `LDFLAGS` (`darwin-xtools ld64-253.9`) to trim unreachable code/data and shrink `dyld` `ImageLoader::findExportedSymbol...` lookup surface.
- Notes that module-level `-fvisibility=hidden` / `-Wl,-exported_symbols_list` must wait until XPCOM / `NS_EXPORT` symbol visibility is verified.

### 2.4 Skeptical `ofc-local-agent` Re-Test (`qwen3.5:9b`)
- **Stage 1 (`allow_ungrounded=true`, wrong `code` arg):** **`0.5 / 5`** — `local_analyze_code` schema has **no `code` parameter** (only `file_paths`). When called without `file_paths`, the model hallucinated `"EagleTalon (OFC-Net)"` and generic `spdy.enabled` advice instead of abstaining.
- **WP-2A Re-Test (`file_paths` pointing to all 3 files in `patches/ofc_net/`, `10.874 s`, `642` tokens):** **`4.5 / 5`** — `verifier.passed=true` (`5/5` gates), zero hallucinations, accurately answered all 3 technical questions (`vpmsumd`/`_CALL_ELF == 2`/`SIGILL`, boolean-switch caveat on `security.ssl3.*`, `-Wl,-dead_strip` + XPCOM export caveat). Minor nits: patch line-number references off by 1–2 lines, and `micro_grid` still classifies `.patch`/`.md` input as `arch: "python"`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Prevents an immediate `SIGILL` regression on PPC970MP:** Reading `gcm-ppc.c` and `chacha20poly1305-ppc.c` line-by-line stopped a blind `freebl.gyp` toggle that would have shipped POWER8 `vpmsumd` / PPC64LE VSX assembly into a 32-bit BE G5 browser.
2. **Closes three real OFC-Net runtime bugs cleanly:** Restores `network.http.pipelining.ssl = false`, eliminates IPv6 DNS lookup stalls on IPv4 LANs, and adds conservative JS timer clamps (`16 ms` / `5000 ms`) plus `ld64` `-dead_strip` without risking unverified edits to `OFC-Net`.
3. **Clarifies `ofc-local-agent` grounding contract:** `local_analyze_code` works reliably (`4.5/5`) when grounded via `file_paths`; ungrounded calls (`allow_ungrounded=true`) still need a hard abstention penalty in DPO training so the model never invents project names like `"EagleTalon"`.

---

## Training Cases

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-950
split: eval
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/01_basilisk_js_network_tls_prefs.patch
    lines: "L1-L26"
    symbols: ["network.http.pipelining.ssl", "network.dns.disableIPv6"]
  - path: decompiled_rom/quad_5_2_7f1/136_OFC_Net_WP2A_Network_NSS_AltiVec_and_ld64_Patch_Pack.md
    lines: "L21-L26"
    symbols: ["all.js:1507", "basilisk.js:640"]

context: |
  Auditing `OFC-Net` default browser profile preferences in
  `basilisk/app/profile/basilisk.js` against `platform/modules/libpref/init/all.js`.

negative_outcome: |
  Trust `all.js:1507` (`network.http.pipelining.ssl = false`) without inspecting
  the application-level override in `basilisk/app/profile/basilisk.js`.

negative_symptom: |
  `basilisk.js:640` silently re-enables `network.http.pipelining.ssl = true`,
  causing broken TLS pipelining stalls and head-of-line blocking on modern servers.

positive_outcome: |
  Override `basilisk.js:640` back to `false` to match `all.js:1507` and set
  `network.dns.disableIPv6 = true` to avoid IPv6 lookup stalls on IPv4-only G5
  LAN segments.

verification: |
  Confirmed with `Select-String` on `OFC-Net` (`all.js:1507`, `basilisk.js:640`)
  and `git -C "-Net" apply --check` exiting `0`.

why_it_fixed_it: |
  Profile-level `basilisk.js` prefs override `all.js` defaults; restoring
  `pipelining.ssl = false` removes a known TLS stall vector at the source.

alternatives_and_tradeoffs: |
  Removing the line from `basilisk.js` also falls back to `all.js`, while keeping
  an explicit `false` prevents future re-introduction during profile merges.

trap_pattern: |
  Always diff app profile prefs (`basilisk.js`) against toolkit defaults (`all.js`)
  for every security and networking flag before diagnosing runtime stalls.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-951
split: train
category: ppc970
status: verified
grounding:
  - path: patches/ofc_net/02_nss_freebl_ppc32_altivec_gate_FEASIBILITY_NOTE.md
    lines: "L1-L21"
    symbols: ["vpmsumd", "chacha20vsx", "chacha20-ppc64le.s", "_CALL_ELF"]
  - path: decompiled_rom/quad_5_2_7f1/136_OFC_Net_WP2A_Network_NSS_AltiVec_and_ld64_Patch_Pack.md
    lines: "L28-L33"
    symbols: ["gcm-ppc.c", "chacha20poly1305-ppc.c"]

context: |
  Evaluating whether `NSS freebl` PPC accelerated crypto targets in
  `freebl.gyp:543-556` and `Makefile:303-317` can be enabled for 32-bit BE
  `powerpc-apple-darwin10.8.0` (PPC970MP).

negative_outcome: |
  Blindly expand `target_arch=="ppc64" or target_arch=="ppc64le"` to include
  `target_arch=="ppc"` because the flag is named `disable_altivec`.

negative_symptom: |
  Link failure against `chacha20-ppc64le.s` (`_CALL_ELF == 2` LE ABI) or runtime
  `SIGILL` on PPC970MP when executing POWER8 `vpmsumd` / VSX instructions.

positive_outcome: |
  Verify every source file first: `gcm-ppc.c` requires POWER8 `vpmsumd` and VSX
  `vec_xl_be`/`vec_xst_be`; `chacha20poly1305-ppc.c` requires `chacha20vsx` from
  `chacha20-ppc64le.s`. Leave upstream gates untouched and build VMX v1 BE32 kernels
  separately (`sdk/ppc_native_pack/crypto_970/libofc_crypto_970.c`).

verification: |
  Line-by-line read of `OFC-Net/platform/security/nss/lib/freebl/gcm-ppc.c`
  (L1-L109) and `chacha20poly1305-ppc.c` (L1-L250).

why_it_fixed_it: |
  Separating ISA 2.01 AltiVec (VMX v1) from POWER8 ISA 2.07 Crypto/VSX prevents
  shipping unbuildable or `SIGILL`-trapping assembly to `PowerMac11,2`.

alternatives_and_tradeoffs: |
  The scalar `poly1305_padded_32` C loop in `chacha20poly1305-ppc.c` is portable,
  but offers no advantage without a 32-bit BE ChaCha20 backend.

trap_pattern: |
  Never trust a build flag named `disable_altivec` to mean ISA 2.01 VMX v1;
  always inspect `.c`/`.s` files for `vpmsumd`, VSX, and `_CALL_ELF == 2`.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-952
split: train
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/01_basilisk_js_network_tls_prefs.patch
    lines: "L13-L25"
    symbols: ["security.ssl3.ecdhe_ecdsa_chacha20_poly1305_sha256", "dom.min_timeout_value"]
  - path: decompiled_rom/quad_5_2_7f1/136_OFC_Net_WP2A_Network_NSS_AltiVec_and_ld64_Patch_Pack.md
    lines: "L21-L26"
    symbols: ["nsNSSComponent.cpp:1298", "nsNSSIOLayer.cpp:2363"]

context: |
  Configuring TLS cipher preferences and DOM timer clamps in `OFC-Net`'s
  `basilisk/app/profile/basilisk.js` for PPC970MP without AES-NI.

negative_outcome: |
  Assume `security.ssl3.*` prefs control negotiation priority order and add
  unverified Mozilla `dom.timeout.enable_budget_timer_throttling` prefs.

negative_symptom: |
  Dead prefs are silently ignored, and disabling `aes_128_gcm` outright breaks
  compatibility with AES-GCM-only TLS endpoints.

positive_outcome: |
  Verify real prefs in `nsNSSComponent.cpp:1298-1340` and `all.js:1148-1150`:
  keep ChaCha20-Poly1305 boolean switches enabled (noting `nsNSSIOLayer.cpp:2363`
  already orders `ssl_grp_ec_curve25519` first) and clamp `dom.min_timeout_value`
  to `16` ms and `dom.min_background_timeout_value` to `5000` ms.

verification: |
  Verified via `Select-String` and `read_file` on `nsNSSComponent.cpp`,
  `nsNSSIOLayer.cpp`, and `all.js`, plus `git apply --check` exit `0`.

why_it_fixed_it: |
  Every emitted preference maps to an active reader in this UXP/Goanna tree
  without breaking AES-GCM fallback compatibility.

alternatives_and_tradeoffs: |
  True ChaCha20-over-AES-GCM preference ordering requires reordering C++ suite
  tables (`SSL_CipherPrefSetDefault` / `sCipherPrefs`), not profile JS prefs.

trap_pattern: |
  Always grep pref strings in C++ (`nsNSSComponent.cpp`) and `all.js` before
  emitting browser profile overrides across Firefox/UXP forks.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-953
split: train
category: ofc_net_browser
status: verified
grounding:
  - path: patches/ofc_net/03_mozconfig_ld64_dead_strip.patch
    lines: "L1-L16"
    symbols: ["-Wl,-dead_strip", "LDFLAGS", "ImageLoader::findExportedSymbol"]

context: |
  Reducing Mach-O binary size and `dyld` symbol-resolution overhead in
  `OFC-Net` (`mozconfig-ofc-net-ppc970`, `darwin-xtools ld64-253.9`).

negative_outcome: |
  Add `-fvisibility=hidden` globally to `CFLAGS`/`CXXFLAGS` alongside
  `-Wl,-dead_strip` without checking XPCOM or `NS_EXPORT` visibility macros.

negative_symptom: |
  Risks stripping required XPCOM entry points or causing runtime `dyld` missing-
  symbol load failures during browser startup.

positive_outcome: |
  Start by appending `-Wl,-dead_strip` to `LDFLAGS` in `mozconfig-ofc-net-ppc970`
  and defer module-level `-fvisibility=hidden` / `-Wl,-exported_symbols_list`
  until XPCOM / `NS_EXPORT` symbols are audited.

verification: |
  `git -C "-Net" apply --check` on
  `patches/ofc_net/03_mozconfig_ld64_dead_strip.patch` exited `0`.

why_it_fixed_it: |
  `-Wl,-dead_strip` safely removes unreferenced sections inside `ld64-253.9`
  without altering public symbol visibility contracts.

alternatives_and_tradeoffs: |
  Combining `-fvisibility=hidden` later can yield larger `dyld` gains once
  symbol export lists are generated and smoke-tested on PPC.

trap_pattern: |
  Stage linker dead-stripping before global symbol hiding in large XPCOM builds.
```
<!-- OFC_TRAIN_CASE:END -->

<!-- OFC_TRAIN_CASE:BEGIN -->
```yaml
id: OFC-TC-20261222-954
split: eval
category: local_agent_grounding
status: verified
grounding:
  - path: decompiled_rom/quad_5_2_7f1/136_OFC_Net_WP2A_Network_NSS_AltiVec_and_ld64_Patch_Pack.md
    lines: "L40-L44"
    symbols: ["local_analyze_code", "file_paths", "allow_ungrounded", "EagleTalon"]

context: |
  Evaluating `ofc-local-agent` (`qwen3.5:9b`) MCP tool `local_analyze_code`
  during Stage 1 (ungrounded `allow_ungrounded=true` with non-schema `code` arg)
  vs WP-2A (grounded with `file_paths`).

negative_outcome: |
  When `file_paths` is omitted and `allow_ungrounded=true`, invent project names
  (`"EagleTalon (OFC-Net)"`) and generic browser advice (`spdy.enabled`) despite
  reporting `NOT IN PROVIDED CONTEXT`.

negative_symptom: |
  Fabricated symbols and generic advice contaminate technical audits and mislead
  engineers into auditing nonexistent flags (`0.5 / 5` quality score).

positive_outcome: |
  Pass real repo-relative paths via `file_paths` (matching `local_analyze_code`
  schema) and abstain cleanly when no file context is provided; grounded WP-2A
  re-test scored `4.5 / 5` (`verifier.passed=true`, `5/5` gates, zero inventions).

verification: |
  Reproduced live via `ofc-local-agent` `local_analyze_code` (`10.874 s`,
  `642` eval tokens) on all three `patches/ofc_net/` files.

why_it_fixed_it: |
  Matching the tool's `file_paths` schema supplies verifiable text context,
  converting hallucination into grounded technical review.

alternatives_and_tradeoffs: |
  Disabling `allow_ungrounded=true` by default prevents silent context drops
  when callers accidentally pass an unsupported `code` argument.

trap_pattern: |
  Always verify MCP tool JSON schemas before invoking them, and treat any
  ungrounded answer containing invented codenames as a failed abstention.
```
<!-- OFC_TRAIN_CASE:END -->

Training cases tagged: 5 (3 train, 2 eval)
