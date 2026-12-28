# 113 — Post-PowerFox `10.8.5-OFC2` Freeze & Horizon-2 `reroute64` `SSE4.1`/`SSE4.2`/`POPCNT` Patch-Site Audit + Execution Plan

*Authored by Worker 1 (`9ae1bad2-f6bb-460b-a7f6-50d765913977`, Gemini Helium Medium) — **100% OFFLINE** (`0` SSH connections, `0` edits to `State.md`/`README.md`, `0` git commits).*

*Tool & Machine-Readable Output:*
- **Auditor Script:** `live_session/audit_reroute64_patch_sites.py` (`--selftest`: `decoder 15/15`, `branch_reach 3/3`, `cave_finder 2/2` PASS)
- **JSON Report:** `captures/ml_ppc_10_8_5_dissection/reroute64_patch_site_audit.json`
- **Target Binary:** `captures/ml_ppc_10_8_5_dissection/extracted_bins/usr/libexec/reroute/reroute64` (`1,017,088 B`, PPC64 BE `0xFEEDFACF`, stripped `nsyms=0`)

---

## 1. Executive Breakthroughs (Offline Audit)

1. **CRITICAL FALSE-POSITIVE CAUGHT (`0x150c7c` / `0x150c88`):**
   Earlier string/immediate scanning in [98_](98_reroute64_ZeroSym_Function_and_CPUID_Recovery_Atlas.md) flagged `0x150c7c` (`cmplwi r2, 0x38`) and `0x150c88` (`cmplwi r2, 0x3a`) as the prime `0F 38`/`0F 3A` (`SSE4.1`/`SSE4.2`) opcode dispatcher. **Decoding the surrounding PPC64 instructions disproves that assumption**: it is a **range + 64-bit bitmask test** (`r2 <= 0x38`, else `(r2 - 70) <= 0x3a` shifted via `0x7c821436` `srd` + `andi. 0x1`) — characteristic of an ASCII/token membership check, *not* a two-byte `0F 38`/`0F 3A` x86 SIMD decoder! **Do NOT hook `0x150c7c`/`0x150c88` blindly.**
2. **Exact `__TEXT` Code Cave & Branch Reach Measured:**
   - `__TEXT` spans `0x101000..0x1c1000` (`vmsize == filesize == 0xc0000`): `__text` (`0x1031a0`, `size=0x94210`), `__cstring` (`0x1973b0`, `size=0x1b5eb`), `__const` (`0x1b29a0`, `size=0xe64b`).
   - Trailing cave at end of `__TEXT` is only **`20 B` (`@ 0x1c0fec`)** — too small for a trampoline.
   - However, there are **`123` internal zero/`nop` caves `>= 16 B`**, led by **`7,696 B` of executable-mapped header padding at `0x101390`** (between Mach-O load commands and `__text` @ `0x1031a0`), plus post-`__const` caves at `0x1bc740` (`200 B`), `0x1c0b4c` (`192 B`), `0x1be358` (`172 B`), `0x1be4bc` (`140 B`), and `0x1be26c` (`120 B`).
   - Every single site sits `< 720 KB` from both `0x101390` and `0x1c0fec` — well inside PPC64's **`±32 MB` (`-0x02000000..+0x01FFFFFC`) single `b`/`bl` branch reach**.

---

## 2. Exact Decoded Instruction Windows (All 4 Sites from `98_`)

### A. `CPUID_feature_emitter` (`0x112b88`, `foff=0x11b88`, `reach_to_trailing=713,828 B`, `b/bl=True`)
```text
0x112b70 (0x11b70): 0x7c0802a6  mflr r0
0x112b74 (0x11b74): 0x7c2b0b78  mr r11, r1
0x112b7c (0x11b7c): 0x3c40001c  lis r2, 0x1c
0x112b80 (0x11b80): 0x90010008  stw r0, 8(r1)
0x112b84 (0x11b84): 0x48084645  bl 0x1971c8
0x112b88 (0x11b88): 0x9421ff80  stwu r1, -128(r1)   <--- TARGET (frame setup / feature packing)
0x112b8c (0x11b8c): 0x79080020  rldicl r8, r8, 0, 32
0x112b90 (0x11b90): 0x78e707c6  rldicr r7, r7, 32, 31
0x112b94 (0x11b94): 0x384211a4  addi r2, r2, 4516
0x112b98 (0x11b98): 0x78a507c6  rldicr r5, r5, 32, 31
0x112b9c (0x11b9c): 0x7d0a3b78  or r10, r8, r7
0x112ba0 (0x11ba0): 0x78c60020  rldicl r6, r6, 0, 32
```
*Note:* Notice `stwu r1, -128(r1)` right after `bl 0x1971c8` — this is a **PPC32-style prologue (`stw r0, 8(r1)` + `stwu`)** combined with 64-bit `rldicl`/`rldicr` packing of two 32-bit registers (`r7:r8` -> `r10`, consistent with 64-bit `CPUID` feature masks). Confirm `0x112b88` dynamically before flipping `ECX[19/20/23]`!

### B. `POPCNT_cand_0xB8` (`0x119a2c`, `foff=0x18a2c`, `reach_to_trailing=685,504 B`, `b/bl=True`)
```text
0x119a1c (0x18a1c): 0x281e00c0  cmplwi r30, 0xc0
0x119a20 (0x18a20): 0x41810ba0  bc 12, 1, 0x11a5c0  ; bgt 0x11a5c0
0x119a24 (0x18a24): 0x281e00be  cmplwi r30, 0xbe
0x119a28 (0x18a28): 0x41816284  bc 12, 1, 0x11fcac  ; bgt 0x11fcac
0x119a2c (0x18a2c): 0x281e00b8  cmplwi r30, 0xb8    <--- TARGET
0x119a30 (0x18a30): 0x4182610c  bc 12, 2, 0x11fb3c  ; beq 0x11fb3c
0x119a34 (0x18a34): 0x41810008  bc 12, 1, 0x119a3c  ; bgt 0x119a3c
0x119a38 (0x18a38): 0x48009398  b 0x122dd0
0x119a3c (0x18a3c): 0x385eff44  addi r2, r30, -188  ; r2 = r30 - 0xBC
```
*Assessment:* Clean **binary-search dispatch tree** on `r30` (`0xB8`, `0xBE`, `0xC0`, then `r30 - 0xBC`). **Much stronger real opcode-dispatch candidate** than `0x150c7c`/`0x150c88` — verify with a targeted Mach breakpoint or synthetic `F3 0F B8` test inside `/Volumes/HS1013_Lab` before patching!

### C. `SSE4_escape_0F38` (`0x150c7c`) & `SSE4_escape_0F3A` (`0x150c88`) — **DISPROVED AS `0F 38`/`0F 3A`!**
```text
0x150c74 (0x4fc74): 0x90480004  stw r2, 4(r8)
0x150c78 (0x4fc78): 0x41821940  bc 12, 2, 0x1525b8  ; beq 0x1525b8
0x150c7c (0x4fc7c): 0x28020038  cmplwi r2, 0x38     <--- TARGET (FALSE POSITIVE)
0x150c80 (0x4fc80): 0x4081ff70  bc 4, 1, 0x150bf0   ; ble 0x150bf0
0x150c84 (0x4fc84): 0x3842ffba  addi r2, r2, -70    ; r2 -= 0x46
0x150c88 (0x4fc88): 0x2802003a  cmplwi r2, 0x3a     <--- TARGET (FALSE POSITIVE)
0x150c8c (0x4fc8c): 0x41810014  bc 12, 1, 0x150ca0  ; bgt 0x150ca0
0x150c90 (0x4fc90): 0x7c821436  .long 0x7c821436    ; srd r2, r4, r2 (bitmask test)
0x150c94 (0x4fc94): 0x70420001  andi. r2, r2, 0x1
0x150c98 (0x4fc98): 0x4082ff6c  bc 4, 2, 0x150c04   ; bne 0x150c04
```
*Assessment:* `0x150c7c` and `0x150c88` test whether `r2 <= 0x38` OR `r2` falls in `[70, 128]` matching a 64-bit bitmask in `r4`. **Do NOT patch these addresses.** To find the real `0F 38`/`0F 3A` decoder in stripped `reroute64`, search instead for `cmplwi rX, 0x0f` followed by a secondary-opcode jump table (`lwzx`/`add`/`mtctr`/`bctr`) or trap a real `SSE4.1` instruction (`pmulld`/`pblendvb`) inside `/Volumes/HS1013_Lab` using `ofc_mach_debugger.py`.

---

## 3. Safe Trampoline & `PPC970MP DD1.1` Strategy

- **Recommended Cave:** **`0x101390` (`7,696 B`, header padding inside `__TEXT`)** — confirm no Mach-O loader header overlaps before writing (alternatively use `0x1bc740`..`0x1c0b4c` post-`__const` padding, `200 B` + `192 B`, or append a new `LC_SEGMENT_64` `__OFC` executable segment). Every site is `< 720 KB` away (vs `±32 MB` `b`/`bl` limit).
- **`POPCNT` Caution (`PPC970MP DD1.1`, `80_` / `98_`):** Never emit raw `popcntb` without verifying no `0x700` Illegal Instruction trap on live DD1.1 silicon — default to a branchless 6-op SWAR bit-count sequence inside the trampoline.
- **Gate Order:** Never flip `CPUID.01H` `ECX` bits `19/20/23` (`SSE4.1`/`SSE4.2`/`POPCNT`) at `0x112b88` until every lowered opcode passes unit tests inside `/Volumes/HS1013_Lab` (`REROUTE_GL_NO_DCBZ=1 REROUTE_CAREFUL=7`).

---

## 4. Turnkey Post-PowerFox Execution Checklist

### Phase A — `10.8.5-OFC2` Freeze (Immediate After PowerFox Sign-Off)
1. Apply winning `PowerFox 52.9.26.4.1` `user.js` defaults (`fast_sw`, `uBlock0`, `X25519` TLS pref, optional `Browservice` bookmark).
2. Confirm `CoreAudio` `com.apple.audio.SystemSettings.plist` (`HALDefaultDevice=0`) and `ofc_thermal_guard.py` (`1 s` loop) are enabled.
3. Apply atomic `_ws_sprobe` `blr` patch to `WindowServer` / `CoreGraphics` (`107_`) with instant backup & rollback tested.
4. Snapshot golden `10.8.5-OFC2` manifest + verify `ofc_mach_debugger.py` / `ofc_kdp_debugger.py` / `ofc_link.py` checks pass.

### Phase B — `OFC-Public` Clean Repo Push (`Model 3 Hybrid`)
1. Run `audit_training_corpus_accuracy.py --strict` (verify `0` errors, `0` secrets/paths).
2. Strip private captures, credentials, and personal paths; verify public release bundle `dist/OFC-Developer-Bundle-v2.1.3/`.
3. Tag and push clean public release only after user sign-off.

### Phase C — Horizon-2 `reroute64` `SSE4.1`/`SSE4.2`/`POPCNT` + `10.9.5` / `10.13.6` `chroot` Lab
1. Mount isolated `JHFS+` `/Volumes/HS1013_Lab` under live `10.8.5-OFC2` (keeping `PID 1` untouched).
2. Locate the **real** `0F 38`/`0F 3A` x86 escape handler dynamically (trapping a tiny `SSE4.1`/`SSE4.2`/`POPCNT` test binary with `ofc_mach_debugger.py` instead of touching false-positive `0x150c7c`/`0x150c88`).
3. Verify `0x119a2c` (`cmplwi r30, 0xb8`) and `0x112b88` (`CPUID`) dynamically; install SWAR `POPCNT` + `SSE4` lowering trampoline in `__TEXT` cave (or new `__OFC` segment).
4. Climb `89_` Gates `0 -> 1 -> 2` (`sh`, `OpenSSH 7.6p1`, `LibreSSL` TLS 1.2/1.3) while keeping `10.9.5` (`launchd-842.92.1` open `PID 1`) ready as fallback.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Prevented a Live `reroute64` Crash Before Touching a Byte:** Decoding the actual PPC64 instruction windows at `0x150c7c`/`0x150c88` proved they are a **range + 64-bit bitmask test** (`<= 0x38` or `[70, 128]`), not an `x86_64` `0F 38`/`0F 3A` SIMD opcode decoder.
2. **Quantified Exact Trampoline Space & Reach Offline:** Trailing `__TEXT` padding is only **`20 B` (`0x1c0fec`)**, whereas `7,696 B` of executable header padding sits at `0x101390` (plus `122` post-`__const` caves up to `200 B`), all within `< 720 KB` (`<< ±32 MB` `b`/`bl` limit).
3. **Turnkey Post-PowerFox Roadmap Ready:** Phases A–C cleanly sequence `10.8.5-OFC2` freeze → `OFC-Public` push → Horizon-2 `reroute64` & `/Volumes/HS1013_Lab` bring-up with zero risk to the live G5 Quad.

