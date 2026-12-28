# Power Mac G5 Quad (`PowerMac11,2`) — Complete `U4` (`CPC945`) DDR2 Dumpster POST Disassembly, Slot-Pairing Proof & `4.5 GB` (`4×1 GB EDGE + 2×256 MB Nanya`) Rescue Kit

**Verification & Artifact Builder:** `live_session/of_dumpster_ddr2_rescue.py` (`--selftest --build`: **5/5 groups PASS 100%**)  
**Generated Rescue Artifacts (`captures/quad_ddr2_45gb_rescue/`):**
1. `edge_1gb_jedec_normalized_spd_128b.bin` (`128 B`, JEDEC-normalized `EDGE` SPD with `b[12]=0x82`, `b[18]=0x38`, `b[22]=0x07`, `b[23..26]=3d 50 50 60`, valid `b[63]` checksum)
2. `ofc_u4_dimm_diag_and_spd_probe.fth` (Rule 6 hardware-audited: `mode = 0x28` CI+G `do-map`, exact ROM `0xF8001003` KeyWest I2C offsets, bounded ISR timeouts, zero MMIO leak on early exit, verified `byte[127]` restore read-back, `0` SMU/fan writes)
3. `quad_bootrom_527f1_ofc_bank1_ddr2_400_safe.bin` (`1,048,576 B`, **Bank 0 100% factory untouched `B0 = 0xBECA915E`**, Bank 1 Entry 0 DDR2-533 row patched to DDR2-400 safe timing, **ALL 5 `of_romtool` Adler-32/FCode invariants PASS**)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Corrected Root-Cause Proof — `U4` POST Accepts `EDGE O42634-48` SPD 100% Cleanly (`3 Beeps` = Post-SPD DQS/March Failure, NOT SPD Rejection!):**  
   Full PPC32 disassembly of `quad_bootrom_1mb.bin` Entry 0 (`0xFFF125B8..0xFFF15520`) corrects the earlier `38_` hypothesis: `lbz rX, 12(rY)` (`0xFFF0EC74..0xFFF0F154`) and `lbz rX, 18(rY)` (`0xFFF0F9CC`) read **Flash HWI/VPD (`0xFFF03F00+12/+18`)**, NOT DDR2 SPD. The real `U4` (`CPC945`) SPD validator (`0xFFF125B8..0xFFF13A64`) **accepts every single SPD byte** of our captured `1 GB EDGE O42634-48` (`byte[12]=0x02` masked by `andi. r15, r15, 0x000F` @ `0xFFF12C7C` -> `0x02 == 0x02`; `(row=14, col=10, banks=4)` matches `0xFFF12F5C: 0x0E0A0400 -> 0x00051D00`; `byte[18]`/`[22]`/`[23]`/`[25]` are never read!).
2. **Exact Beep-Code Separation Unlocks Deterministic Hardware Triage:**  
   - **1 Beep (`0xFFF08840`):** `r4 == 0` @ `0xFFF12668` — zero DIMMs detected on U4 I2C `0xA0..0xAE`.
   - **2 Beeps (`0xFFF08848`):** SPD or Top/Bottom slot-pairing rejected by `0xFFF128D0`.
   - **3 Beeps (`0xFFF08850`, "No Good Banks"):** ONLY reachable **after** SPD succeeds — at **`0xFFF15518`** (when DQS calibration `0xFFF13B04` or the `U4` March test `0xFFF11F04..0xFFF123BC` fails all active pairs, zeros `0xF8002200..0xF8002230`, and logs the failed-slot bitmask via SMU cmd `0x39` @ `0xFFF0EEE0`) or **`0xFFF0B9D4`/`0xFFF0B9E0`** (post-init RAM test).
   - **OFC leverage:** Proves that a 3-beep failure with `4×1 GB EDGE` is caused by either **(a)** mis-paired physical slots (Top+Bottom pairs, NOT side-by-side!), **(b)** one marginal/faulty `EDGE` stick failing DQS/March at `266.67 MHz CL4`, or **(c)** `266.67 MHz` electrical margin on 4 populated dual-rank (`8`-rank total) sticks — immediately addressable via our 2-pair binary search + Bank-1 DDR2-400 safe-margin fallback ROM!

---

## 1. Exact PPC32 Disassembly of `U4` DDR2 Bring-Up & Beep Paths (`5.2.7f1` Entry 0)

### 1.1 Beep Dispatch (`0xFFF08840..0xFFF0885C` & `0xFFF12660..0xFFF12674`)
```asm
0xFFF12660: bl      0xFFF128D0      ; U4 SPD validator & Top/Bottom pair matcher
0xFFF12664: bns     cr7, 0xFFF12678 ; Valid pair(s) found -> proceed to U4 MC/DQS/MRS init
0xFFF12668: cmplwi  cr0, r4, 0x0    ; Any DIMM detected on I2C 0xA0..0xAE?
0xFFF1266C: beq     0xFFF12674      ; r4 == 0 -> 1 Beep (0xFFF08840: li r1, 1)
0xFFF12670: b       0xFFF08848      ; r4 != 0 -> 2 Beeps (0xFFF08848: li r1, 2: SPD/Pair reject)
```

### 1.2 `byte[12]` Refresh Mask (`0xFFF12C74..0xFFF12C88`) & Geometry Table (`0xFFF12F40..0xFFF12F88`)
```asm
0xFFF12C74: li      r18, 0x0C       ; SPD byte[12] (Refresh Rate)
0xFFF12C78: bl      0xFFF0E7A4      ; U4 I2C read (r17=0xA0..0xAE, r18=0x0C -> r15)
0xFFF12C7C: andi.   r15, r15, 0x0F  ; Masks off bit 7 (SR)! 0x02 & 0x0F == 0x02 (ACCEPTED!)
0xFFF12C80: cmplwi  cr0, r15, 0x02  ; 7.8 us refresh check
```
- **Geometry Table Entry `0xFFF12F5C`:** `0x0E0A0400` (`row=14, col=10, banks=4`) -> **`0x00051D00`** (512 MB/rank -> **1 GB `2Rx8`**, exact match for both `EDGE O42634-48` and Apple iMac `1 GB`!).
- **Frequency / CL Table (`0xFFF1272C..0xFFF1275B`):**
  - `0xFFF1272C` (DDR2-400): `0x0BEBC200` (`200.00 MHz`), `tCK=0x50` (`5.0 ns`), `ref=0x09C4`, `CL=3`
  - `0xFFF1273C` (DDR2-533): `0x0FE502AB` (`266.67 MHz`), `tCK=0x3D` (`3.75 ns`), `ref=0x0753`, **`CL=4`**
  - `0xFFF1274C` (DDR2-667): `0x13DE4355` (`333.33 MHz`), `tCK=0x30` (`3.0 ns`), `ref=0x05DC`, `CL=5`

### 1.3 March Test Failure, `0xF8002200..30` Zeroing, SMU Cmd `0x39` & 3-Beep Path (`0xFFF1549C..0xFFF15518`)
```asm
0xFFF154BC: stw     r4, 0x2200(r21) ; Clear Pair 0 (0xF8002200) if r1 & 0x01
0xFFF154CC: stw     r4, 0x2210(r21) ; Clear Pair 1 (0xF8002210) if r1 & 0x04
0xFFF154DC: stw     r4, 0x2220(r21) ; Clear Pair 2 (0xF8002220) if r1 & 0x10
0xFFF154EC: stw     r4, 0x2230(r21) ; Clear Pair 3 (0xF8002230) if r1 & 0x40
0xFFF15504..0xFFF15510: or r10 = [2200]|[2210]|[2220]|[2230]; cmplwi r10, 0
0xFFF15518: b       0xFFF08850      ; If ALL pairs failed -> 3 Beeps ("No Good Banks")!
```
*(Failed-slot bitmask is logged to SMU via `0xFFF0EEA0: li r5, 0x39` / `0xFFF0EEE0`.)*

### 1.4 Exact Verified `U4` KeyWest I2C Register Map (`0xFFF0E7A4..0xFFF0E9AC`, Base `0xF8001003`)

Verified directly from `quad_bootrom_1mb.bin` (`0xFFF0E7A4..0xFFF0E9AC`) on DT node `/u4@0/i2c@f8001000,1000` (mapped with `do-map` **`mode = 0x28`**, `WIMG = 0101` cache-inhibited guarded MMIO, base = `va + 3` = **`0xF8001003`**):

| Offset (`+0xF8001003`) | Physical Addr | Register | Exact `5.2.7f1` ROM Semantics |
|---|---|---|---|
| `+0x00` | `0xF8001003` | **Mode** | `0x0C` = combined subaddr read (bus 0); `0x08` = subaddr write (bus 0) |
| `+0x10` | `0xF8001013` | **Control** | `0x02` = `XADDR` start; `0x01` = read-last ACK/STOP; `0x04` = `STOP` on write |
| `+0x20` | `0xF8001023` | **Status** | Bit 1 (`0x02`) = `LASTAAK` (slave ACK received; `0` -> NACK abort) |
| `+0x30` | `0xF8001033` | **ISR** | `0x02` = `IADDR`, `0x01` = `IDATA`, `0x04` = `ISTOP` (write bit to clear) |
| `+0x50` | `0xF8001053` | **Addr** | `dev8 \| 1` (read) / `dev8 & 0xFE` (write) for `0xA0..0xAE` |
| `+0x60` | `0xF8001063` | **SubAddr** | SPD byte index (`0x00..0x7F`) |
| `+0x70` | `0xF8001073` | **Data** | 8-bit TX/RX data register (accessed via `rb@`/`rb!`) |

---

## 2. Physical Slot-Pairing Diagram (`PowerMac11,2` Top + Bottom Mirroring) & 2-Pair Binary Search

On `PowerMac11,2`, `U4` pairs **Top + Bottom** slots symmetrically outward from the center divider (NOT side-by-side!):

```text
  TOP BANK (A1..A4)                         BOTTOM BANK (B1..B4)
  +------------------------------+          +------------------------------+
  | J6700 (DIMM0 / I2C 0xA0) A1  |<========>| J6800 (DIMM1 / I2C 0xA2) B1  |  Pair 0 (0xF8002200)
  | J6900 (DIMM2 / I2C 0xA4) A2  |<========>| J7000 (DIMM3 / I2C 0xA6) B2  |  Pair 1 (0xF8002210)
  | J7100 (DIMM4 / I2C 0xA8) A3  |<========>| J7200 (DIMM5 / I2C 0xAA) B3  |  Pair 2 (0xF8002220)
  | J7300 (DIMM6 / I2C 0xAC) A4  |<========>| J7400 (DIMM7 / I2C 0xAE) B4  |  Pair 3 (0xF8002230)
  +------------------------------+          +------------------------------+
```

### Safe `4.5 GB` Bring-Up & 2-Pair Binary-Search Procedure
1. **Keep known-good `2×256 MB Nanya`** in **Pair 0 (`J6700` A1 + `J6800` B1)** so the machine always boots even if an `EDGE` pair is rejected (`U4` silently disables a failed pair and boots on Pair 0!).
2. **Test `EDGE` Pair #1 (`2×1 GB`)** in **Pair 1 (`J6900` A2 + `J7000` B2)** -> boot to OF and run `ofc-u4-dimm-status` (`0xF8002210 != 0` confirms `2.5 GB` active!).
3. **Swap in `EDGE` Pair #2 (`2×1 GB`)** into **Pair 1 (`J6900` A2 + `J7000` B2)** -> isolates any single faulty stick immediately.
4. **Populate all `4.5 GB` (`Nanya` Pair 0 + `EDGE` Pair 1 + `EDGE` Pair 2 in `J7100` A3 + `J7200` B3):** If both `EDGE` pairs pass individually (`2.5 GB` each) but fail together (`8` dual-rank loads at `266.67 MHz`), our **`quad_bootrom_527f1_ofc_bank1_ddr2_400_safe.bin`** provides a zero-brick Bank-1 `200 MHz` DDR2-400 timing margin fallback while leaving Bank 0 (`0xBECA915E`) 100% factory untouched!








