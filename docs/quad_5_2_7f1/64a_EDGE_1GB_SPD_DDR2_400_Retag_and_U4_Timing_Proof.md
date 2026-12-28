# Power Mac G5 Quad (`PowerMac11,2`) — Guarded Reversible `EDGE` `DDR2-400` SPD Re-Tagger (`ofc_spd_retag.fth`) & `U4` Timing Proof

**Builder & Auditor:** `live_session/build_ofc_edge_spd_retagger.py` (`--selftest`: **exit `0`**, `0` Forth auditor errors, `15/15` safety/contract gates PASS)  
**Generated Artifacts (`captures/quad_ddr2_45gb_rescue/`):**
1. `edge_1gb_ddr2_400_safe_spd_128b.bin` (`128 B`, `sha256 = 8a1460f4aa7225f6896c8df0511a4a27e852a50014c1a5bd3a83f6970a20e8e0`)
2. `ofc_spd_retag.fth` (`4,151 B` / `6,144 B` budget, `134` lines, max `71` chars/line, `Str31` len `17`, strict LF + pure ASCII, `sha256 = bada2ff0688d4cef7e9ae4c9265bd38a0562c0adffcdadb5e02d7dc5cd8391b8`)
3. `ofc_spd_retag_audit.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Minimal 4-Byte Reversible SPD Patch Forces Safe `U4` `DDR2-400 (200.00 MHz, CL3)` Bring-Up Without Flashing BootROM:**  
   In `5.2.7f1` (`0xFFF12BF0`), `U4` (`CPC945`) selects speed solely from SPD `byte[9]` (`tCK`): `0x3D` selects `DDR2-533 (266.67 MHz, CL4)` while `0x50` selects **`DDR2-400 (200.00 MHz, CL3)`**. Changing just **4 bytes** (`b[9]: 0x3D -> 0x50`, `b[12]: 0x02 -> 0x82` self-refresh, `b[22]: 0x01 -> 0x05` weak driver + 50-ohm ODT, and `b[63]: 0x84 -> 0x1B` checksum) drops the `EDGE` pair to high-margin `200 MHz CL3` while remaining **100% software-reversible** via `ofc-spd-restore-533`.
2. **Hard `EDGE`-Only Signature Gate Protects Factory `Nanya` DIMMs From Accidental Modification:**  
   Before writing a single byte, `_sr_is_edge?` verifies all 7 fingerprint bytes (`b[0..5] == 80 08 08 0E 0A 61` AND `b[31] == 0x80`). Verified in Python: factory `Nanya` (`0xA0`/`0xA2`: `b[3]=0x0D`, `b[31]=0x40`) is **immediately rejected**, while `EDGE O42634-48` (`0xA4`) is **accepted**.
3. **Zero Auto-Execution & Guaranteed MMIO Cleanup (`0` Brick / `0` Leak Risk):**  
   `ofc_spd_retag.fth` is **strictly manual** (ends with `;`, zero commands executed on load!), self-contained under `_sr_*` (`0` cross-file word collisions), uses `do-map mode=0x28` + `cpeek` + bounded `0x4000` KeyWest `0xF8001003` ISR waits, waits `10 ms` and readback-verifies **every written byte**, and unconditionally calls `1000 unmap` on all exit paths.

---

## 1. Exact 4-Byte SPD Diff & `U4` Simulation Proof

Source dump: `captures/quad_osx_live/quad_dimm_info_with_edge_1024b.bin[256:384]` (`1 GB EDGE O42634-48`, `J6900` / `0xA4`).

| Offset | Field | Factory `EDGE` | `DDR2-400` Safe | Rationale |
|---|---|---:|---:|---|
| `0x09` (`b[9]`) | `tCK` (min cycle @ max CL) | `0x3D` (`3.75 ns`) | **`0x50`** (`5.00 ns`) | Forces `U4` (`0xFFF12BF0`) to select **`DDR2-400 (200.00 MHz, CL3)`** |
| `0x0C` (`b[12]`) | Refresh Rate / SR | `0x02` | **`0x82`** | Preserves `7.8 us` (`& 0x0F == 0x02`) + sets JEDEC self-refresh bit 7 |
| `0x16` (`b[22]`) | General Device Attrs | `0x01` | **`0x05`** | Weak driver + 50-ohm ODT (`0x04`) for multi-rank electrical margin |
| `0x3F` (`b[63]`) | Checksum `sum(b[0..62]) & 0xFF` | `0x84` | **`0x1B`** | Recomputed valid JEDEC checksum (`+0x13 + 0x80 + 0x04 = +0x97`) |

*(Unchanged: `b[0..5] = 80 08 08 0E 0A 61`, `b[18] = 0x18` CL3/CL4 only, `b[23] = 0x50`, `b[31] = 0x80`.)*

### `of_dumpster_ddr2_rescue.simulate_u4_spd()` Verification
- **Factory `EDGE`:** `accepted_by_u4_post = True`, `selected_freq = "DDR2-533 (266.67 MHz, CL4)"`, `spd_checksum_ok = True`
- **Safe `DDR2-400`:** `accepted_by_u4_post = True`, `selected_freq = "DDR2-400 (200.00 MHz, CL3)"`, `spd_checksum_ok = True`
- **Signature Gate Check:** `Nanya 0xA0 -> REJECTED`, `Nanya 0xA2 -> REJECTED`, `EDGE 0xA4 -> ACCEPTED`.

---

## 2. Public Forth API (`ofc_spd_retag.fth`, Explicit Manual Use Only)

| Command | Stack Effect | Behavior |
|---|---|---|
| `ofc-spd-backup-hex` | `( slot_i2c -- )` | Read-only 128-byte hex dump (`0x00..0x7F`) for backup/logging before any write. |
| `ofc-spd-retag-400` | `( slot_i2c -- )` | Checks `EDGE` signature (`b[0..5]`, `b[31]`); writes `b[22]=0x05`, `b[12]=0x82`, `b[9]=0x50`, recomputed `b[63]`; `10 ms` + readback-verifies every byte; unconditionally unmaps `0xF8001000`. |
| `ofc-spd-restore-533` | `( slot_i2c -- )` | Same `EDGE` gate; restores factory `b[22]=0x01`, `b[12]=0x02`, `b[9]=0x3D`, recomputed `b[63]`; `10 ms` + readback-verifies every byte; unconditionally unmaps `0xF8001000`. |

*(Example interactive workflow when ready on live hardware: `a4 ofc-spd-backup-hex` -> `a4 ofc-spd-retag-400`; revert anytime with `a4 ofc-spd-restore-533`.)*

---

## 3. Audit Results
- **`ForthStateCompilerAuditor(QUAD_WORDS_TXT)`:** `passed = True`, `lines = 134`, `max_len = 71` (`<= 78`), `tokens = 546`, **`errors = 0`**, `unknown = 0`, `hidden = 0`.
- **Safety & Contract Gates:** **`15/15` PASS** (`< 6 KB`, `Str31` len `17`, pure ASCII, strict LF, `_sr_*` namespace isolated, zero auto-exec at EOF, zero `setfanspeedbyid`, zero `close-dev` on `/smu@0`, zero interpret-mode `[']`, `mode=0x28` + `cpeek` + unconditional `unmap`, `10 ms` write-verify).
