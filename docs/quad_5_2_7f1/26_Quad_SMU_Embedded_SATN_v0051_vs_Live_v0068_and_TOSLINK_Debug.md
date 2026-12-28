# Power Mac G5 Quad (`PowerMac11,2`) — Quad SMU Embedded `SATN v0051` vs Live CPU-Card `SATN v0068` Instruction Diff & `SMU_SER_SEL` Rear Optical TOSLINK Debug Mux

> [!WARNING]
> **ROOT-CAUSE PIN CORRECTION (2026-12-23, Dossier [179_](../179_Q63_SMU_M30280F8_Complete_Pin_Map_and_P0_7_SMU_SER_SEL_Fix.md)):** Full `U2800` `M30280F8-LF` (`QFP-80`) schematic mapping (`M33 REV 07` `051-6863` `stream 23`/`26`) proves **`P8.1` (`0x03F0` b1, `19` ops) is `NB_RESET*` (`SYS_NORTH_RESET_L`)**, NOT `SMU_SER_SEL`! The real **`SMU_SER_SEL` (`SPDIF-SMU-DEBUG`) is `P0.7` (`QFP-80` pin `60`, `0x03E0` b7 / `PD0.7 = 0` INPUT, `bclr PD0.7@0xF43D3`, `0` hits on `P0.7`)**.
>
> **Live Hardware Correction (2026-12-21, Dossier [54b_](54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md)):** On live retail **`PowerMac11,2` (`Q63`)**, driving **`P8.1` (`0x03F0` bit 1) LOW** with `PD8.1 = 1` (`0xEE 0x02 0x00 0x03F0 0x02`) triggers an **immediate hardware cold-reset** (pulling `U4` `NB_RESET*`!), NOT a rear TOSLINK optical mux switch! **Never drive `P8.1` LOW.**

**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, Dual Dual-Core `PPC970MP` 2.5 GHz, SMU `M30280F8-LF`, Dual CPU-Card `SATN` `M16C/26A` @ `0xB0`/`0xB2`)  
**Verification Tool:** `live_session/of_quad_embedded_satn_0051_diff.py` (`--selftest`: **4/4 groups PASS 100%**)  
**Structured Machine-Readable Summary:** `quad_satn_0051_vs_0068_summary.json`  
**Companion References:**
- [`07_SATN_M16C_Firmware_and_CPUCard_SDB.md`](07_SATN_M16C_Firmware_and_CPUCard_SDB.md) (`SATN v0068` full disassembly `07a`/`07b`)
- [`20_Quad_SMU_64KB_PMU_0DA0_and_RONH_SPU_0x69_Anatomy.md`](20_Quad_SMU_64KB_PMU_0DA0_and_RONH_SPU_0x69_Anatomy.md) (Quad SMU `64 KB` Flash `20a`/`20b`)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Why Live `SATN v0068` Must NEVER Be Downgraded to Embedded `v0051` — Critical `PPC970MP` `VDNAP`/`FVT` Slew-Stability Fix Proven:**  
   Exhaustive instruction-level and Forth-word diffing across all `16,384 B` proves that **zero** thermal cutoff, I2C register (`0x00..0x4B`), JTAG, sequencer (`0x11`), or `WDT` logic changed between the Quad SMU's embedded `SATN v0051` (`0xF8000..0xFBFFF`, `CRC = 0x0F2E`) and the live CPU cards' `SATN v0068` (`CRC = 0xEBB6`/`0x8731`). The **entire functional delta** in `v0068` is a surgical **`PPC970MP` `VDNAP`/`FVT` (`INT2` / `P1_7` `CORE_SLEWING*`) voltage-slewing fix**:
   - `main_check_pd1_7_fvt` (`0xB94A`) inserts a **`4 ms` Vcore PWM/DAC settling delay (`delay_4ms` @ `0x921C`)** before releasing `PD1_7` (`CORE_SLEWING*`) — preventing the CPU from ramping back to `2.50 GHz` before Vcore has physically settled!
   - `main_poll_cycle` (`0xB962`) polls `main_check_pd1_7_fvt` **4× per main loop** (after every sub-task) instead of 1×, cutting worst-case `VDNAP`/frequency-slew latency by **4×**.
   - **OFC leverage:** Directly explains why `PowerMac11,2` CPU cards shipped with `v0068` (`> v0051`) — and why our `OFC-Boot` `1.25 GHz <-> 2.50 GHz` `SCOM` frequency-slewing & thermal-floor hooks (`13_...md`) rely on `v0068`'s `4 ms` Vcore settling window to avoid brownout `CHECKSTOP`s during OS handoff!
2. **All `51` `SATN` I2C Registers & Undocumented Backdoors (`0x44..0x46` RAM/SFR Peek/Poke, `0x40 cmd 0xE0` Native Exec) Confirmed Identical in Both `v0051` and `v0068`:**  
   Every single slot in the `0x00..0x4B` I2C slave dispatch table (`75` slots, shifted uniformly by `+22 B` from `0xB29E` -> `0xB2B4`) is functionally identical, meaning our `OFC` / `Thread C` LCS & CPU-card telemetry tools work seamlessly across both `v0051` and `v0068`.
3. **Zero-Solder Rear Optical S/PDIF TOSLINK Debug Capture Path Unlocked (`SMU_SER_SEL` = `P8.1` + `UART1` Already Active at `56,818` Baud):**  
   Tracing `20a`/`20b` + live `16 KB` SRAM proves a two-layer architecture:
   - **Layer 1 (`UART1` on `P6.6`/`P6.7`):** Quad `"Andy"` (`0xF5DA3`) **unconditionally** passes `0x20EC.b0 = 1` (`0x05` live) to `"RONH"` (`0xFC10D`), so `"RONH"` **always** runs `UART1` at **`56,818 baud` (`U1BRG=0x0A`, 8N1)** and streams every `'A' + checkpoint_byte` (`w_FDBFA`) and binary Forth RPC / ASCII emergency monitor.
   - **Layer 2 (`SMU_SER_SEL` Optical Mux = `P8.1`):** Gated in `"Andy"` (`0xF3FDA..0xF3FF6`) by **`0x0484` bit 4** (directly readable/writable via host SMU Doorbell **`0xEE 0x04 0x09`**!) and **`SDB 0x04` byte `+5` bit 5** (`0x9F` -> bit 5 = `0` on Quad, driving `P8.1` low at boot), and directly overridable at runtime via **`0xEE 0x02 0x00/0x01`** on SFRs `P8 (0x03F0)` / `PD8 (0x03F2)`!
   - **OFC leverage:** Enables zero-solder external optical capture of SMU `"RONH"` boot checkpoints and crash dumps from the rear TOSLINK jack during `OFC-Boot` / custom `XNU` bring-up.

---

## 1. Binary & Integrity Comparison: Embedded `SATN v0051` vs Live `SATN v0068`

| Image | Source Binary | SHA-256 | Version | CRC-16/X.25 | `WDT_OSC_STOP` | `RESET` | `INT2` (`INTB+0x7C`) |
|---|---|---|---|---|---|---|---|
| **Embedded `SATN v0051`** | `quad_smu_m16c_flash_64kb.bin[0x8000:0xC000]` | `94c8b1e142cf1ea1bdf4f852adf49e150958a058cf79926696ffa304502928b9` | `0x0051` | `0x0F2E` (**MATCH**) | `0xFBA58` | `0xFBAE5` | `0xF834C` |
| **Live Update `SATN v0068`** | `sat_b2_flash_0x0f8000_16kb_driver.bin` | `7e4b6b0dbca1ac2dfa468c6ebff0dc57402d011df7a06d98e4c58eda864e05ed` | `0x0068` | `0xEBB6` (**MATCH**) | `0xFBA76` (`+30 B`) | `0xFBB03` (`+30 B`) | `0xF834C` |
| **Live Base `SATN v0068`** | `sat_b0_flash_0x0fc000_16kb_driver.bin` | `5bfd1d1b458546e2363840128e1aba7cdf8bc32ddfe697c02826f985582e392a` | `0x0068` | `0x8731` (**MATCH**) | `0xFFA76` | `0xFFB03` | `0xFC34C` |

---

## 2. Exact Instruction & Forth-Word Diff (`v0051` -> `v0068`)

### 2.1 Native M16C Code (`0xF8010..0xF9205`, `4,598 B`) & Vectors
- **Only 4 bytes differ** across the entire `4,598 B` native M16C engine (`0xF80FB`: `0x02 -> 0x18`; `0xF813A..0xF813B`: `mov.w #0xB9FE, R2 -> mov.w #0xBA1C, R2` (`+30 B` RAM init table shift); `0xF8179`: `0xD7 -> 0xF5`). **Zero native logic changes.**
- **All 12 fast-path trampolines (`0xFBF80..0xFBFAF`)** and **`INT2` ISR (`0xF834C`)** are **100% byte-for-byte identical**.
- **`WDT_OSC_STOP` (`0xFBA58` vs `0xFBA76`) & `RESET` (`0xFBAE5` vs `0xFBB03`)** are functionally identical, shifted `+30 B` solely due to the Forth dictionary growth (`+22 B` + `+2 B` + `+6 B` = `+30 B`).

### 2.2 Forth Dictionary (`167` -> `169` Colon Words) — Every Single Functional Delta

| Location (`v0051` -> `v0068`) | Word Name | Delta | Exact Before / After Behavior |
|---|---|---|---|
| *(new)* -> `0x921C` | **`delay_4ms`** | **`+10 B`** | Added `4 delay_ms EXIT` (called by `main_check_pd1_7_fvt` @ `0xB94A`). |
| *(new)* -> `0x9226` | **`delay_25ms`** | **`+12 B`** | Added `LIT(25) delay_ms EXIT` (shifts all subsequent words & I2C dispatch table `0xB29E -> 0xB2B4` by `+22 B`). |
| `0xB934` (`22 B`) -> `0xB94A` (`24 B`) | **`main_check_pd1_7_fvt`** | **`+2 B`** | **`v0051`:** `fvt_load_vcore_targets` -> immediately releases `PD1_7` (`CORE_SLEWING*`).<br>**`v0068`:** `fvt_load_vcore_targets` -> **`delay_4ms` (`0x921C`)** -> releases `PD1_7` (4 ms Vcore PWM/DAC settling guard!). |
| `0xB94A` (`18 B`) -> `0xB962` (`24 B`) | **`main_poll_cycle`** | **`+6 B`** | **`v0051`:** Calls `main_check_pd1_7_fvt` **1×** at end of loop.<br>**`v0068`:** Calls `main_check_pd1_7_fvt` **4×** (after `i2c_req`, `thermal_overtemp`, `adc_poll_avg`, and `clear_i2c_pause`), slashing worst-case `VDNAP`/`FVT` response latency by **4×**. |

### 2.3 Unchanged Subsystems (Verified 100% Identical After `+22 B` Shift)
- **Thermal Cutoff (`main_thermal_overtemp`, `reg 0x3E` = `99 °C` slew / `103 °C` crit):** Identical.
- **All `51` I2C Slave Registers (`0x00..0x4B`, `75` table slots):** Uniform `+22 B` shift (`0xB29E -> 0xB2B4`); zero added/removed registers; `0x44..0x46` arbitrary RAM/SFR peek/poke and `0x40 cmd 0xE0` native code exec are identical.
- **JTAG/SCOM (`0x20..0x2B`) & Sequencer (`reg 0x11` `0x00..0x80`):** Identical.

---

## 3. `SMU_SER_SEL` Rear Optical S/PDIF TOSLINK Debug Mux Trace (`20a`/`20b` + Live SRAM)

### 3.1 Layer 1 — `"RONH"` `UART1` Engine (`P6.6` RXD / `P6.7` TXD)
1. **Unconditional Enable in `"Andy"` (`0xF5DA0..0xF5DC4`):**
   - `0xF5DA3: mov.b:s #0x01, R0L` (upgraded to `0x05` when `0x06F8 & 0x0040` WDT-feed is active).
   - Calls `spu_call_dispatch(5, R2=0x05)` -> `"RONH"` `cmd 0x86` (`0xFC080`), which writes `0x20EC = 0x05`.
2. **`"RONH"` `UART1` Setup (`0xFC108..0xFC12D`):**
   - Tests `0x20EC` bit 0 (`btst 0, R1`); initializes `U1BRG = 0x0A` (**56,818 baud** at `10 MHz`), `U1C0 = 0x10`, `U1C1 = 0x01` (`| 0x04` if `P6.6` high), `U1MR = 0x05` (8N1), and sets `0x20F2 = 0x0041`.
   - **Live Quad SRAM proof (`quad_smu_sfr_ram_16kb.bin`):** `0x20EC = 0x05`, `U1MR (0x03A8) = 0x05`, `U1C1 (0x03AD) = 0x03`, `0x20F2 = 0x0001` — **`UART1` is permanently live on `P6.6`/`P6.7`**.

### 3.2 Layer 2 — `SMU_SER_SEL` (`P8.1`) Optical S/PDIF Mux Control
1. **Boot-Time Gating in `"Andy"` (`0xF3FDA..0xF3FF6`):**
   ```asm
   0xF3FDA: tst.w   #0x0010, 0x0484      ; Check host-overridable flag 0x0484 bit 4 (Doorbell 0xEE 04 09)
   0xF3FE0: jne     0xF3FEE              ; If set -> force P8.1 LOW
   0xF3FE2: mov.w   0x0DD0, A0           ; A0 -> SDB partition 0x04
   0xF3FE6: mov.b   5[A0], R0L           ; Quad SDB 0x04[5] = 0x9F (bit 5 = 0!)
   0xF3FE9: btst    5, R0                ; If SDB 0x04[5].b5 == 1 -> skip driving P8.1 low
   0xF3FEC: jne     0xF3FF6
   0xF3FEE: bclr    1, 0x03F0(P8)        ; Drive P8.1 = 0 (SMU_SER_SEL low -> normal audio S/PDIF)
   0xF3FF2: bset    1, 0x03F2(PD8)       ; Set P8.1 direction = output
   ```
2. **Live Quad SRAM State:** `0x0484 = 0x0000`, `P8 (0x03F0) = 0x3E` (bit 1 = `1`), `PD8 (0x03F2) = 0xC1` (bit 1 = `0`, released/input after boot).
3. **Host Runtime Control Mechanisms (Zero Flash Writes Required):**
   - **Doorbell `0xEE 0x04 0x09`** (`0xF1EDC`/`0xF1EF1`): Reads/writes RAM `0x0484` bit 4 (`0x0010`) to control the `0xF3FDA` boot/init gate.
   - **Doorbell `0xEE 0x02 0x00` / `0x01`** (`0xF1D2E`): Directly AND-clears or OR-sets bit 1 (`0x02`) of M16C SFR `P8 (0x03F0)` and `PD8 (0x03F2)` at runtime to switch `SMU_SER_SEL` on the rear optical TOSLINK port between standard Mac audio S/PDIF and SMU `UART1` (`56,818` baud) debug output!


---









