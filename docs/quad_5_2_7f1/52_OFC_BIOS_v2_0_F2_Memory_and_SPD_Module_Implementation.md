# OFC-BIOS v2.0 — `[F2]` Memory, U4 MC, KeyWest I2C SPD, SMU POST-PRAM & Non-Destructive RAM Test Module

**Builder & Auditor:** `live_session/build_ofc_bios_v2_mem_module.py` (`--selftest`: **exit `0`**, `ForthStateCompilerAuditor` **`passed: True`, `0` errors**, `21/21` hardware/safety invariants PASS)  
**Generated Forth Module:** [`captures/ofc_bios_v2_build/ofc_bios_mem_f2.fth`](../../ofc-bios/ofc_bios_mem_f2.fth) (`8,732 B`, `320` lines, max `69` chars/line, `891` tokens, `0` unknown/hidden words)  
**Audit Report:** `captures/ofc_bios_v2_build/ofc_bios_mem_f2_audit.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **First Production-Ready `OFC-BIOS v2.0` Diagnostics Slice (`0` Auditor Errors, `21/21` Safety Invariants):**  
   `ofc_bios_mem_f2.fth` turns our ROM-reverse-engineered `PowerMac11,2` (`5.2.7f1`) memory subsystem knowledge into a single loadable, pure flat-colon-definition Open Firmware module (`ofc-bios-f2`) that passes `ForthStateCompilerAuditor` with **`0` errors**, **`0` unknown/hidden words**, and max line length **`69`** (`<= 78`).
2. **ROM Proof of SMU vs. PMU Failed-DIMM POST Bitmask (`PRAM[12]` via `0xFFF0EE84` -> `0xFFF0F270`):**  
   Disassembling `quad_bootrom_1mb.bin` at `0xFFF0EE84..0xFFF0F380` and `0xFFF12710..0xFFF12724` revealed an important dual-architecture detail: while PMU Macs use PMU cmd `0x39`/`0x31` at `0xFFF0EEA0`/`0xFFF0EF08`, **SMU Macs (`PowerMac11,2`, where `[0xFFF03F0C] & 0x80 != 0`) branch at `0xFFF0EE98` to `0xFFF0F270`**, issuing **SMU cmd `0x8E` (`len=1`, subcmds `0x29` & `0x2A`)** to read the same 20-byte PRAM block (`r1..r5`). Both `0xFFF12714` (`rlwimi r4, r23, 24, 0, 7`) and `0xFFF0F844` (`rlwinm r11, r4, 8, 24, 31`) store the **8-bit last-POST failed-DIMM slot mask in PRAM byte `[12]` (`0x0C`)** (verified `0x00` in our live `quad_smu_telemetry.json` capture!). `ofc-f2-smu39` reads this safely via `/smu@0` `" smu-read-pram"` with **zero fan writes** and **never calling `close-dev` on `/smu@0`**.
3. **Complete End-to-End DIMM Triage in One Keystroke (`ofc-bios-f2`):**  
   Combines `(1)` 64-bit `12-byte` `/memory@0` map decoding across the `2..4 GB` PCI/MMIO hole + `/options/ram-size` benign-default (`0x2000000`) annotation, `(2)` read-only `U4 MC 0xF8002200..0xF8002240` Pair 0..3 status, `(3)` SMU POST PRAM byte `[12]` failed-slot mask, `(4)` read-only `0xF8001003` KeyWest I2C 8-slot SPD scanner (`0xA0..0xAE`) with full `b[0..62] -> b[63]` checksum validation, and `(5)` a non-destructive `64 KB` walking-1/0 byte-lane RAM test (`18` patterns, guaranteed `free-mem`). This gives instant, non-destructive ground truth during `4.5 GB` (`4×1 GB EDGE + 2×256 MB Nanya`) or `16 GB` bring-up.

---

## 1. Architecture & Sub-Module Breakdown (`ofc_bios_mem_f2.fth`)

| Entry Word | Purpose | Verified Hardware / OF Interface | Safety / Leak-Free Guarantee |
|---|---|---|---|
| `ofc-f2-memmap` | 64-bit `/memory@0` region table + total MB + `/options/ram-size` | `12-byte` (`#address-cells=2, #size-cells=1`) `decode-int` tuples; `decode-string` on `/options` | Read-only DT queries; notes `0x2000000` is benign `5.2.7f1` ROM default |
| `ofc-f2-u4mc` | `U4` (`CPC945`) Pair 0..3 & MC config register dump | `0xF8002200`, `2210`, `2220`, `2230`, `2240` (`rl@`) | `do-map` **`mode=0x28`** (CI+G MMIO), `cpeek` guard, outer wrapper unconditional `1000 unmap` |
| `ofc-f2-smu39` | Last-POST failed-DIMM bitmask (`PRAM[12]`) + 20 B PRAM hex | `/smu@0` `" smu-read-pram"` (`0x8E 0x01 0x29/0x2A`, SMU path of `0xFFF0EEA0`) | Cached `f2-smu-ih` (never `close-dev`), `0` fan/PRAM writes, outer wrapper unconditional `14 free-mem` |
| `ofc-f2-spd` | 8-slot (`0xA0..0xAE`, Pair 0..3) read-only DDR2 SPD scanner | KeyWest I2C @ `0xF8001003` (`+00/+10/+20/+30/+50/+60/+70` via `rb@`/`rb!`) | Read-only (no write word emitted), `0x4000` bounded ISR wait, `f2-kw-abort`, `mode=0x28`, unconditional `unmap` |
| `ofc-f2-ramtest` | Non-destructive walking-1/0 byte-lane RAM test (`64 KB`) | `10000 alloc-mem` -> 8 walking-1 + 8 walking-0 + `0x55` + `0xAA` (`18` passes) | Outer wrapper unconditionally calls `10000 free-mem` regardless of pass/fail |
| `ofc-bios-f2` | Unified `[F2]` Memory & SPD diagnostics runner | Calls all 5 sub-modules sequentially | Pure flat colon defs, `0` stack residue |

---

## 2. ROM-Verified Technical Details

### 2.1 `12-Byte` `/memory@0` `reg` Tuples & `/options/ram-size = 0x2000000`
- On `PowerMac11,2`, `/memory@0` uses `#address-cells = 2` (64-bit physical base: `base_hi`, `base_lo`) and `#size-cells = 1` (32-bit region size), making each entry **`12` (`0x0C`) bytes**.
- Above `2 GB`, `U4` reserves `0x80000000..0xFFFFFFFF` as the 2 GB PCI/MMIO/HT hole and maps remaining RAM starting at `0x1_0000_0000` (`base_hi = 1`). `f2-memmap-regs` loops `begin dup c >= while`, decodes `(base_hi, base_lo, size_bytes)` for every non-zero region, and sums `size_bytes >> 20` into `f2-tot-mb` (`512 MB` through `4,608 MB` / `16,384 MB`).
- `f2-options-ramsize` prints `/options/ram-size` via `decode-string` and explicitly notes that `0x2000000` (`32 MB`) is the benign `5.2.7f1` Open Firmware ROM default, **not** an active RAM cap.

### 2.2 SMU POST PRAM (`0xFFF0EE84` -> `0xFFF0F270`) & Failed-DIMM Mask (`PRAM[12]`)
Disassembly of `quad_bootrom_1mb.bin` (`5.2.7f1` Entry 0):
```asm
; 0xFFF0EE84 (PRAM Read) -> checks [0xFFF03F0C] & 0x80 (SMU vs PMU)
0xFFF0EE90: lbz     r8, 0x0C(r8)      ; HWI/VPD byte 12 (bit 7 = SMU present)
0xFFF0EE94: andi.   r8, r8, 0x80
0xFFF0EE98: bne     0xFFF0F270        ; PowerMac11,2 Quad -> SMU PRAM read!
0xFFF0EEA0: li      r5, 0x39          ; Legacy PMU path: PMU cmd 0x39 (read PRAM)

; 0xFFF0F270 (SMU PRAM Read via 0x80015000 command buffer + 0x80000058+gpio doorbell)
0xFFF0F2BC: lis     r0, 0x8E01
0xFFF0F2C0: ori     r0, r0, 0x2900    ; SMU cmd 0x8E, len=1, subcmd 0x29 (PRAM part 1)
...
0xFFF0F304: lis     r0, 0x8E01
0xFFF0F308: ori     r0, r0, 0x2A00    ; SMU cmd 0x8E, len=1, subcmd 0x2A (PRAM part 2)

; 0xFFF12710..0xFFF12720 (U4 POST logging failed-slot bitmask into PRAM[12])
0xFFF12710: bl      0xFFF0EE84        ; Read 20-byte PRAM into r1..r5
0xFFF12714: rlwimi  r4, r23, 24, 0, 7 ; Store 8-bit failed-DIMM mask into r4[0..7] = PRAM[12]
0xFFF12718: li      r23, 0
0xFFF1271C: rlwimi  r4, r23, 16, 8,15 ; Clear PRAM[13]
0xFFF12720: bl      0xFFF0EEE0        ; Write 20-byte PRAM back
```
- **Bit Mapping (`PRAM[12]`):** bit `0` = `0xA0` (`J6700`, Pair 0A) .. bit `7` = `0xAE` (`J7400`, Pair 3B).
- **Live Capture Cross-Check:** In `captures/g5_quad_11_2_20261220_033717/quad_smu_telemetry.json`, `pram = d8d9a876 76f8890e 248f0000 00008698 7030152b` -> `PRAM[12] = 0x00` (zero failed slots).

### 2.3 KeyWest I2C (`0xF8001003`) Read-Only SPD Scanner & `b[63]` Checksum
- Maps `0xF8001000` (`4 KB`) with `do-map` **`mode = 0x28`** (`WIMG = 0101`), verifies `cpeek`, and addresses KeyWest registers at `va + 3` (`0xF8001003` + `+00` Mode `0x0C`, `+10` Ctrl `0x02`/`0x01`, `+20` Status `0x02`, `+30` ISR `0x02`/`0x01`/`0x04`, `+50` Addr `dev8 | 1`, `+60` SubAddr, `+70` Data).
- For each populated slot in `0xA0, 0xA2, ..., 0xAE` (`Pair 0..3`), decodes:
  - `b[2]` type (`0x08` = DDR2), `b[3]` rows, `b[4]` cols, `b[17]` (`0x11`) banks, `b[5]` ranks `((b[5] & 7) + 1)`
  - `b[9]` speed (`0x50` = `DDR2-400`, `0x3D` = `DDR2-533`, `0x30` = `DDR2-667`)
  - `b[12]` (`0x0C`) refresh/self-refresh
  - `f2-spd-cksum`: sums `b[0..62]` `& 0xFF` and compares against `b[63]` (`0x3F`), printing `(OK)` or `(BAD exp=0x..)`.

### 2.4 Non-Destructive Walking-1/0 Byte-Lane RAM Test (`ofc-f2-ramtest`)
- Allocates `0x10000` (`64 KB`) via `alloc-mem` (`f2-rt-buf`), runs `18` full-buffer fill-and-verify passes (`0x01, 0xFE, 0x02, 0xFD, ..., 0x80, 0x7F, 0x55, 0xAA`), reports exact failing pattern and byte offset on any mismatch, and **unconditionally** frees `f2-rt-buf` via `10000 free-mem` in the outer wrapper `ofc-f2-ramtest`.

---

## 3. Automated Audit & Verification Results

Command:
```powershell
python "live_session\build_ofc_bios_v2_mem_module.py" --selftest
```
Result (`exit 0`):
- **Output:** `captures/ofc_bios_v2_build/ofc_bios_mem_f2.fth` (`8,732 B`, `sha256 = 0fedfee73b055cd5...`)
- **`ForthStateCompilerAuditor`:** `passed = True`, `lines = 320`, `max_len = 69`, `tokens = 891`, **`errors = 0`**, `unknown = 0`, `hidden = 0`, `long_line_count = 0`
- **Hardware & Safety Invariants:** **`21/21` PASS** (`mode = 0x28`, `cpeek` guard, leak-free `unmap` & `free-mem` wrappers, read-only SPD/SMU/U4, `0` fan writes, `0` `close-dev` on `/smu@0`, `0` forbidden `0xF900xxxx` / SCOM `0x000F00` accesses).
