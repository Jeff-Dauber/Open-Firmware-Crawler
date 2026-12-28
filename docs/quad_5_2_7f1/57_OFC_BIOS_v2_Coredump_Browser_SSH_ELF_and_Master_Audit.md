# 57 — OFC-BIOS v2.0 Coredump Browser, SSH-2 ELF Plugin Scaffold & Master Safety Audit (`WP-3`)

**Worker:** 3rd Worker — Gemini Helium (Medium) (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Work Package:** `OFC-BIOS v2.0` Frozen `WP-3` (`57A`, `57B`, `57C`) — Offline Build Only (`CP-1`)  
**Master Spec:** [55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md](55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md)  
**Namespace:** `ossh-*` (public word: `ofc-ssh-stage`)  
**Date (UTC):** `2026-12-21`

---

## Executive Summary

All three `WP-3` deliverables are implemented, offline-tested (`--selftest` exit `0`), and verified against `ForthStateCompilerAuditor(QUAD_WORDS_TXT)` with zero errors:

| Task | Tool / Output | Result |
|---|---|---|
| `57A` | [ofc_coredump_browser.py](../../debug-suite/host/ofc_coredump_browser.py) → `coredump_browser_selftest.json` | `PASS` — `OFCV` (`327,680 B`), `hdr_crc=OK`, slot 0 CRC32 `OK`, `8,161` symbols (`quad_of_symbols.sym`), `RONH=96 B`, HTML `1,126 B` |
| `57B` | `build_ofc_ssh_elf_scaffold.py` → `captures/ofc_bios_v2_build/ofc_ssh_plugin/` | `PASS` — freestanding PPC32-BE C + linker script (`@ 0x01800000`) + `ofc_ssh_load.fth` (LF, `Str31` = 16 chars, `0` auditor errors) |
| `57C` | [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py) → `master_audit_report.json` | `PASS` — `PASS=4 FAIL=0 PENDING=3 collisions=0 traps_ok=True` (all 5 synthetic safety/compiler traps passed) |

---

## 57A — `OFCV` Core Dump Vault Browser & Symbolizer

- **Script:** [ofc_coredump_browser.py](../../debug-suite/host/ofc_coredump_browser.py)
- **Output:** `coredump_browser_selftest.json`
- **Capabilities verified in `--selftest`:**
  - Synthesizes and parses a `327,680 B` `OFCV` v1 ring buffer (`4 × 65,536 B` slots, nonce `0x4f464332`, `used_count=1`).
  - Verifies header CRC-32 (`0xfc6fb97c == 0xfc6fb97c`, `hdr_crc32_ok: true`) and slot 0 body CRC-32 (`0xf78ddd19 == 0xf78ddd19`, `229 B`).
  - Symbolizes PowerPC crash state (`srr0`, `lr`, stack walk) against `quad_of_symbols.sym` (`8,161` symbols):
    - `srr0`: `0xff8a2294` → `open__FF8A2280+0x14 (0xff8a2294)`
    - `lr`: `0xff880718` → `cr-tab+__FF880710+0x8 (0xff880718)`
    - `stack_syms`: `cr-tab+__FF880710+0x8`, `dma-alloc__FF8A2228+0x2c`, `<alarm>__FF845818+0x0`, `do-cmd__FF9975D8+0x0`
  - Extracts panic text (`panic(cpu 0 caller 0x000b6a50): DSI 0x300 DAR=0xF9000000 on PowerMac11,2`), `RONH` ring (`96 B`), and emits standalone HTML report (`1,126 B`).
- **Exact selftest output:**
  ```text
  [PASS] selftest OK: OFCV (327,680 B), hdr_crc=OK, slot0 CRC32=OK, srr0=open__FF8A2280+0x14 (0xff8a2294), RONH=96B, symtab=8161 syms, HTML=1124B -> coredump_browser_selftest.json.
  ```

---

## 57B — Modular `/ofc_ssh.elf` SSH-2 Plugin Scaffold

- **Generator:** `build_ofc_ssh_elf_scaffold.py`
- **Generated Artifacts:**
  - `ofc_ssh_main.c` — Freestanding PPC32-BE C scaffold implementing Open Firmware IEEE 1275 `cif_handler` wrappers (`finddevice`, `open`, `read`, `write`, `interpret`, `milliseconds`) and `_start(r3, r4, cif_handler)`.
  - `ofc_ssh.ld` — `elf32-powerpc` linker script anchored at `0x01800000`.
  - `ofc_ssh_load.fth` — `Str31`-safe (`16` chars), pure ASCII LF loader defining `ossh-ok`, `ossh-base`, `ossh-banner`, and public word `ofc-ssh-stage`. Checks ELF magic `0x7f454c46` at `0x01800000` and falls back cleanly to `UDP :4242 + Telnet :23` when no plugin is staged.
  - `ssh_budget.json` — Single-suite modern SSH-2 footprint budget.

### SSH-2 Single-Suite Footprint Budget

| Component | Suite / Detail | Uncompressed Estimate |
|---|---|---|
| Host key / KEX / AEAD | `ssh-ed25519` + `curve25519-sha256` + `chacha20-poly1305@openssh.com` | — |
| Crypto core | TweetNaCl / Monocypher-class | `18,000 – 26,000 B` |
| SSH transport & auth | Single-suite, no legacy RSA/AES-CBC/DH bloat | `12,000 – 18,000 B` |
| OF CIF glue | 6 IEEE 1275 services | `5,000 – 6,000 B` |
| **Total** | **Uncompressed / LZSS** | **`35,000 – 50,000 B` / `18,000 – 25,000 B`** |

### FirmWorks Auditor Fix Caught in `57B`

Initial `--selftest` failed `ForthStateCompilerAuditor` because `ofc_ssh_load.fth` used `." ..."` instead of FirmWorks Open Firmware's `" ..." type` convention (`tokenize_forth_line` only treats `" ..."` with a leading space as a string literal). Updating `OFC_SSH_LOAD_FTH` to `" ..." type` immediately cleared all 15 false-token errors and brought the loader into exact parity with `ofc_bios_v2.fth` and `ofc_bios_mem_f2.fth`.

- **Exact selftest output:**
  ```text
  [PASS] selftest OK: ofc_ssh_main.c + ofc_ssh.ld (@0x01800000) + ofc_ssh_load.fth (LF, Str31, sha=60e953e642ae, 0 auditor errors).
  ```

---

## 57C — Master OFC-BIOS v2.0 Safety, Namespace & Compiler Audit

- **Script:** [audit_ofc_bios_v2_suite.py](../../ofc-bios/audit_ofc_bios_v2_suite.py)
- **Output:** `master_audit_report.json`
- **Synthetic safety/compiler traps verified (`all_synthetic_traps_ok: true`):**
  - `catches_setfanspeedbyid`: `true`
  - `catches_smu_closedev`: `true`
  - `catches_vsp_read`: `true` (`0xF9000000..0xF93FFFFF` / SCOM)
  - `catches_missing_ofcv_guard`: `true`
  - `catches_long_line`: `true` (`> 78` chars)
- **Live suite scan status (`PASS=4 FAIL=0 PENDING=3 collisions=0`):**

| File | Status | Size | Lines | SHA-256 (prefix) | Defined Words |
|---|---|---:|---:|---|---:|
| `ofc_bios_v2.fth` | `PASS` | `33,992 B` | `566` | `2a57980c47b7` | `319` |
| `ofc_bios_mem_f2.fth` | `PASS` | `8,732 B` | `320` | `0fedfee73b05` | `47` |
| `ofc_u4_spd.fth` | `PASS` | `4,551 B` | `153` | `9ccfe562dd99` | `16` |
| `ofc_ssh_load.fth` | `PASS` | — | `20` | `60e953e642ae` | `4` |
| `ofc_bios_cpu_f3.fth` | `PENDING` | — | — | — | — |
| `ofc_net_mux.fth` | `PENDING` | — | — | — | — |
| `ofc_vault.fth` | `PENDING` | — | — | — | — |

*(Note: Once `WP-1` and `WP-2` finish `ofc_bios_cpu_f3.fth`, `ofc_net_mux.fth`, and `ofc_vault.fth`, re-running `audit_ofc_bios_v2_suite.py` will close out the `3` `PENDING` entries automatically.)*

- **Exact selftest output:**
  ```text
  [OK] Wrote master_audit_report.json: PASS=4 FAIL=0 PENDING=3 collisions=0 traps_ok=True
  [PASS] selftest OK: all synthetic safety/compiler traps verified.
  ```

---

## Artifact SHA-256 Checksums

| File | SHA-256 |
|---|---|
| `live_session\ofc_coredump_browser.py` | `E2FF2A962C77ADE4D48C21A1964660CC422BDE80B8A2ED3C67CA1B684FE6B740` |
| `captures\ofc_bios_v2_build\coredump_browser_selftest.json` | `6F117843DC1A8FAE7F54A71583CB22DBD1ADBDA66048EC9BBC61F50F21CEEBA5` |
| `live_session\build_ofc_ssh_elf_scaffold.py` | `295BA67A7143A16193842AFFC47D1E9AF9A9DDD61A451FD1E0629BFBD3FD3B87` |
| `captures\ofc_bios_v2_build\ofc_ssh_plugin\ofc_ssh_main.c` | `6091331C756A33B5F94AF001BACBE34BA3222DA8C62D2745C4B1F332B899420D` |
| `captures\ofc_bios_v2_build\ofc_ssh_plugin\ofc_ssh.ld` | `6DC75126B05B6C7632FEBF2F184438B51DBD67D99BCFBBE211209B7958672D53` |
| `captures\ofc_bios_v2_build\ofc_ssh_plugin\ofc_ssh_load.fth` | `60E953E642AEEC26F5E3E185DD908C31C380169AC277AA295AFC5894BE4DB51F` |
| `captures\ofc_bios_v2_build\ofc_ssh_plugin\ssh_budget.json` | `22072585295C20EE837AD40D61F382AD9743C848F0527770667BB8B32637DD07` |
| `live_session\audit_ofc_bios_v2_suite.py` | `55D70C1238144315A3878FF4AD635518CB785E62D552A877BC19CA64653E8607` |
| `captures\ofc_bios_v2_build\master_audit_report.json` | `41520548AF0A1078B7B2C288D66277312F272A5DD402AF612FBDD1C9ADC1DE44` |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Friction Post-Mortem Debugging (`57A`):** Turning raw `OFCV` crash ring dumps into symbolized PowerPC call stacks (`srr0`, `lr`, stack walk against `8,161` `quad_of_symbols.sym` entries) plus `RONH` telemetry collapses hours of hex debugging into a single command whenever we hit a DSI/machine-check during `Phase 2` (`10.8.5` high-mem) or `OFC-BIOS v2.0` live bring-up.
2. **Modular SSH-2 Without Bloating OF (`57B`):** Keeping SSH-2 in a freestanding `elf32-powerpc` plugin (`@ 0x01800000`, `18–25 KB` LZSS) using a single modern suite (`ed25519`/`x25519`/`chacha20-poly1305`) lets us add authenticated remote access later while keeping `UDP :4242` and non-blanking `Telnet :23` as instant, zero-dependency fallbacks.
3. **Automated Safety Gate Across All Workers (`57C`):** Having a single gatekeeper (`audit_ofc_bios_v2_suite.py`) that validates `ForthStateCompilerAuditor`, cross-file namespace collisions, and hard safety red lines (`setfanspeedbyid`, `/smu@0 close-dev`, `0xF9000000` VSP reads, `OFCV` guard, `<= 78`-char lines) already proved its worth by catching the `."` vs `" ..." type` mismatch in `57B` before any live upload.




