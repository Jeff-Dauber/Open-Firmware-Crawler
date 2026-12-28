# Power Mac G5 Quad (`PowerMac11,2`) — 64 KB SMU M16C/28 Flash (`"Andy"` `0x0D.A0` + `"SATN"` `10.00.51` + `"RONH"` `0x11.69`), 16 KB Live SRAM Ring & iMac Diff

**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, Dual Dual-Core `PPC970MP` 2.5 GHz, `U4`/`CPC945` + `K2` Shasta, SMU `M30280F8-LF`)  
**Companion Artifacts:**
- Analyzer, Disassembler & `--selftest` Tool: `live_session/of_quad_smu_64kb_analyzer.py` (**5/5 groups PASS 100%**)
- Full `"Andy"` `0x0D.A0` Annotated Disassembly (`12,017` lines): `20a_Quad_SMU_Andy_PMU_0xF0000.asm`
- Full `"RONH"` `0x11.69` Annotated Disassembly + All 290 Decompiled Forth Colon Words (`3,212` lines): `20b_Quad_SMU_RONH_SPU_0xFC000.asm`
- Structured Machine-Readable Summary: `quad_smu_64kb_summary.json`
- Reference Comparison: `decompiled_rom/10_SMU_M16C_Firmware_and_SDB_Anatomy.md` (iMac G5 iSight `PowerMac12,1`, `0x0D.92` / `0x10.56`)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Three-Image 64 KB Flash Architecture — Embedded `"SATN"` `10.00.51` M16C Firmware Discovered at `0xF8000..0xFBFFF`:**  
   Unlike the iMac G5 (`PowerMac12,1`) where `0xF8000..0xFBFFF` is erased `0xFF`, the Power Mac G5 Quad stores a complete, CRC-verified **`16,384 B` `"SATN"` (`ver 10.00.51`, `CRC-16/X.25 = 0x0F2E`) Renesas M16C firmware image** at `0xF8000..0xFBFFF` (with its own M16C `RESET = 0xFBAE5` and `WDT = 0xFBA58` vectors). `"RONH"` (`0x11.69`) uses this embedded image during cold boot to verify (`0x0051`) and sync/reflash **both** `SATN` CPU daughtercard microcontrollers (`sat@b0` CPU A and `sat@b2` CPU B). **OFC leverage:** We now possess the exact canonical firmware for the Quad's dual CPU-card `SATN` controllers directly inside our offline repo — enabling complete thermal/current/voltage telemetry understanding and safe recovery without ever touching live `SATN` Flash blindly.
2. **100% Executable Code Identity in `"Andy"` (`0x0D.A0` vs iMac `0x0D.92`) — Full `0xEE` Backdoor Confirmed Active on Quad:**  
   Across all `31,304 B` (`0xF0000..0xF7A47`), **only 4 bytes differ** between Quad `0x0D.A0` and iMac `0x0D.92` (`0xF0000..0xF0001` CRC `0x3BF8`, `0xF0009` header minor `0xA0`, and `0xF781B` embedded version struct minor `0xA0`). **Not a single instruction changed.** That proves:
   - All **16 doorbell opcodes (`0x3E..0xEE`)**, including **`0xEE 0x02 0x00..0x05` arbitrary 16-bit and 20-bit internal RAM/SFR/MMIO read/write/AND/OR backdoors**, `0xE8`, and `0xEE 0x05` recursive command injection, are **100% live on `PowerMac11,2`**.
   - **OFC leverage:** `OFC-Boot` and custom `10.6.8` / modern `XNU` drivers can inspect or override live SMU fan structs (`0x0850..0x0C87`), `RONH` checkpoint ring (`0x2127..0x2186`), and thermal flags at runtime via standard SMU doorbell commands with zero Flash writes.
3. **Thermal & Cooling Safety (`9` Channels, Delphi LCS Pumps, `300 RPM` Intake Clamp, and `WDT` Crash Behavior):**  
   - Every platform-specific cooling policy in `"Andy"` is **100% data-driven from SDB `0x29`** (`9 × 32 B` descriptors -> live RAM `0x0850..0x0C87`, stride `0x78`).
   - Slots `2` & `3` (CPU Intake Front/Rear `id=0x02/0x03`) carry `min=485`, `alt_clamp=300 RPM (0x012C)`, `def=1455`, `max=3200`; Slots `6` & `7` are **Delphi LCS Pump 1 (`3660 RPM` live)** & **Pump 2 (`0 RPM` live)**; Slot `8` (`id=0x08`, `Air-Deflector/Backside`) uses **`P9.1` (`TACH8`) / `P7.2` (`PWM`)**, enabled by `0x0E5D = 1` (`SPU+0x0D > 6`).
   - **Critical safety finding:** Unlike iMac `"RONH"` (`0xFD3BE`), Quad `"RONH"`'s WDT/crash ASCII emergency monitor (`0xFD36D`, reached via `WDT_OSC_STOP = 0xFFE16`) does **NOT** force `P7 |= 0xA8` because `P7.2` is Fan 8 and Pumps 1/2 sit on `P6.3/P6.4`. Therefore, `OFC-Boot` and custom OS kernels **must** keep SMU watchdog/thermal heartbeats (`SATN` + `0x4A` fan loop) alive and never rely on an SMU WDT crash to spin up the Delphi LCS pump!
4. **Dual-`SATN` (`0xB0`/`0xB2`) Synchronized Bring-Up Decoded from Live SRAM Ring (`0x2127..0x2186`):**  
   The live 96-byte `"RONH"` checkpoint ring proves the exact 9-phase (`0x80, 0x00, 0x10..0x70, 0x80`) lockstep handshake between `RONH` (`w_FDC4E`), CPU A (`SATN 0xB0`, Kodiak `U4` `0x2200..0x2205`), CPU B (`SATN 0xB2`, Kodiak `U4` `0x2300..0x2305`), Broadcom `HT2000` (`0x1166:0x0130`), and Shasta `K2` (`0x106B:0x0053`). **OFC leverage:** Any future custom `PPC970MP` sleep/wake or overclocking/bus-slew work in `OFC-Boot` / modern `XNU` now has the exact `U4` SCOM + `SATN` phase contract.

---

## 1. Captured Binaries, SHA-256 Hashes & CRC-16/X.25 Verification

All three Flash regions and the 4 KB SDB Data Flash use reflected **CRC-16/X.25 (`poly = 0x8408`, `init = 0x0000`)**, verified by `of_quad_smu_64kb_analyzer.py --selftest`:

| Region / File | M16C 20-Bit Range | Size | Magic / Version | Stored CRC-16 | Computed CRC-16 | Status |
|---|---|---|---|---|---|---|
| **Quad `"Andy"` PMU** | `0xF0000..0xF7A47` | `31,304 B` (`0x7A48`) | `"Andy"` `fmt=1` `0x0D.00.A0` | `0x3BF8` | `0x3BF8` | **EXACT MATCH** |
| **Quad `"SATN"` Payload** | `0xF8000..0xFBFFF` | `16,384 B` (`0x4000`) | `"SATN"` `fmt=2` `0x10.00.51` | `0x0F2E` | `0x0F2E` | **EXACT MATCH** |
| **Quad `"RONH"` SPU** | `0xFC000..0xFFFFF` | `16,384 B` (`0x4000`) | `"RONH"` `fmt=1` `0x11.00.69` | `0x51C4` | `0x51C4` | **EXACT MATCH** |
| **Quad SDB Bank 0** | `0x0F000..0x0F577` | `1,400 B` (`26` parts) | `header-data` `0x28 0x0B 0x00 0x01` | `0x04AA` | `0x04AA` | **EXACT MATCH** |

- `quad_smu_m16c_flash_64kb.bin` SHA-256: `9b783e9faa928e651c3c9957640de623e93505285edb35964eb0fdff999b0a63`
- `quad_smu_sfr_ram_16kb.bin` SHA-256: `8ebf3f72957cd9bbe5254a287dd360d33b37facbd418e8bab01eccd5cbc0e1ab`
- `quad_smu_sdb_4kb.bin` SHA-256: `d0320cd187d4da0542f852240e26b1f662f0684107c4f7ef596c635537ed388d`

### M16C/28 Fixed Interrupt & Reset Vector Table (`0xFFFDC..0xFFFFF`)

| Vector Address | Vector Name | Quad (`11.00.69`) | iMac (`10.00.56`) | Notes |
|---|---|---|---|---|
| `0xFFFDC..0xFFFEC` | `UND_INSN`..`SINGLE_STEP` | `0xFFFFF` | `0xFFFFF` | Unpopulated |
| **`0xFFFF0`** | **`WDT_OSC_STOP`** | **`0xFFE16`** | `0xFFDEC` | Watchdog / Osc-Stop crash dump handler (shifted `+0x2A` B on Quad) |
| `0xFFFF4..0xFFFF8` | `DBC`, `NMI` | `0xFFFFF` | `0xFFFFF` | Unpopulated |
| **`0xFFFFC`** | **`RESET`** | **`0xFFFC0`** | **`0xFFFC0`** | Loads `*(u16*)0xF000E` (`0x046F`) + `WDC` bank `0xF` -> jumps to `0xF046F` (`andy_cold_entry`) |

*(Additionally, the embedded `"SATN"` M16C image at `0xF8000..0xFBFFF` carries its own internal fixed vector table at `0xFBFF0`: `WDT_OSC_STOP = 0xFBA58`, `RESET = 0xFBAE5`.)*

---

## 2. Side-by-Side Diff: Quad (`PMU 0x0D.A0` / `SPU 0x11.69`) vs iMac (`PMU 0x0D.92` / `SPU 0x10.56`)

### 2.1 `"Andy"` PMU Runtime (`0xF0000..0xF7A47`) — Exact 4-Byte Diff

| M16C VA | Quad (`0x0D.A0`) | iMac (`0x0D.92`) | Meaning |
|---|---|---|---|
| `0xF0000` | `0xF8` | `0x0C` | Header CRC-16/X.25 low byte (`0x3BF8` vs `0xB20C`) |
| `0xF0001` | `0x3B` | `0xB2` | Header CRC-16/X.25 high byte |
| `0xF0009` | `0xA0` | `0x92` | Header version minor byte (`0D.00.A0` vs `0D.00.92`) |
| `0xF781B` | `0xA0` | `0x92` | Embedded running version struct byte (`a0 0d 01` vs `92 0d 01`) |

- **Zero code differences across all `31,300` remaining bytes.**
- **All 16 Doorbell Opcodes (`0xF17B8`, `0x3E..0xEE`):** `0x3E` (SDB lookup), `0x4A` (fan control + `fan_apply_target` @ `0xF6AFA`), `0x70`, `0x78` (fast poll), `0x8E` (RTC/PRAM), `0x8F` (power flags), `0x9A` (SMU I2C proxy via `0xF0014` table), `0xAA` (`RESTART`/`SLEEP`/`SHUTDOWN`/`VSLEW`), `0xD8` (ADC), `0xDC` (switches), `0xDF` (system/debug + `"ANDY"` mailbox cache), `0xE0` (noop), `0xE1` (FW update), `0xE8` (16-bit internal read), `0xEA` (version query), and **`0xEE` (`0x02 0x00..0x05` arbitrary 16/20-bit RAM/SFR/MMIO peek/poke, `0x05 0x01` recursive inject)** are **100% identical** and confirmed active on Quad.
- **Why `"Andy"` ignores `"SATN"` at `0xF8000`:** `init_select_spu_base` (`0xF5DCA`) validates `0xF8000` specifically against magic `"RONH"`. Because `0xF8000` holds `"SATN"` (`fmt=2`), `"Andy"` keeps `0x083E:0x0840 = 0x000FC000`, `0x0846 = 0x0069`, `0x0E5D = 1` (`P9.1` = `TACH8`), and `0x0E5E = 1`.

### 2.2 `"RONH"` SPU (`0xFC000..0xFFFFF`) — Architectural Diff

| Feature | iMac `"RONH"` (`10.00.56`) | Quad `"RONH"` (`11.00.69`) |
|---|---|---|
| **Forth Dictionary** | `276` colon words, `44` consts, `13` wvars (`0xFD49E..0xFFD9D`) | **`290` colon words, `45` consts, `18` cvars** (`0xFD448..0xFFDB7`) |
| **10-Entry Forth Dispatch (`0x81..0x8A`)** | `0xFFDD6..0xFFDE9` | **`0xFFE02..0xFFE15`** (`0x82 -> 0xFF738`, `0x88 -> 0xFFAAA`, `0x89 -> 0xFF912`) |
| **JTAG Pin Drive (`0xFD0B4..0xFD118`)** | Push-pull `P8.5`/`P3.2`/`P3.3`; **`P7.2` toggled** for `SMU_CPU_NB_SEL` | **Open-drain `PD8.5`/`PD3.2`/`PD3.3`** with release delay; **NO `P7.2` toggle** (`P7.2` = Fan 8 PWM!) |
| **ASCII Emergency Monitor** | `0xFD3BE` — **forces `P7 \|= 0xA8`** (fans 100%) | **`0xFD36D`** — **does NOT assert `P7 \|= 0xA8`** (`W@`, `B@`, `W!`, `B!`, `.`, `DW`, `MA`, `RS`) |
| **CPU Bring-Up & Calibration** | Single `PPC970FX` (`0x2200..0x220E` only) + SDB `0x16`/`0xC2` JTAG scan | **Dual `PPC970MP` sockets (`0x2200..0x2205` CPU A + `0x2300..0x2305` CPU B)** + **Dual-`SATN` (`0xB0`/`0xB2`)** lockstep phases `0x00..0x80` via `w_FDC4E` + `HT2000` (`0x1166:0x0130`) & `Shasta` (`0x106B:0x0053`) link init (`w_FED22`) |

---

## 3. Quad 9-Channel Cooling, Delphi LCS Pump & `300 RPM` Clamp (`SDB 0x29` + Live SRAM `0x0850`)

Parsed directly from `quad_smu_sdb_4kb.bin` (`SDB 0x29`, `9 × 32 B`) and verified against live running SRAM (`0x0850..0x0C87`, stride `0x78`):

| Slot | RAM Addr | ID | Tach / PWM Pin | Kind (`(type>>1)&7`) | Min RPM | Alt / Clamp RPM | Default RPM | Live Target | Live Tach | Role |
|---|---|---|---|---|---|---|---|---|---|---|
| `0` | `0x0850` | `0x00` | `P2.2` / `P7.3` | `7` (`0x1F`) | `1000` | `16383` (`0xFFFF`) | `1000` | `1000` | `1001` | Drive Bay / Front Intake |
| `1` | `0x08C8` | `0x01` | `P2.3` / `P7.5` | `7` (`0x1F`) | `1100` | `16383` (`0xFFFF`) | `1100` | `1100` | `1100` | PCI / Rear Exhaust |
| **`2`** | `0x0940` | `0x02` | `P2.4` / `P7.7` | `7` (`0x1F`) | `485` | **`300`** (`0x012C`) | `1455` | `1455` | `1454` | **CPU Intake Front (`300 RPM` clamp)** |
| **`3`** | `0x09B8` | `0x03` | `P2.5` / `P0.4` | `7` (`0x1F`) | `485` | **`300`** (`0x012C`) | `1455` | `1455` | `1452` | **CPU Intake Rear (`300 RPM` clamp)** |
| `4` | `0x0A30` | `0x04` | `P2.6` / `P0.5` | `7` (`0x1F`) | `500` | `3200` (`0x0C80`) | `1500` | `1500` | `1500` | CPU Exhaust Front |
| `5` | `0x0AA8` | `0x05` | `P2.7` / `P0.6` | `7` (`0x1F`) | `500` | `3200` (`0x0C80`) | `1500` | `1500` | `1498` | CPU Exhaust Rear |
| **`6`** | `0x0B20` | `0x06` | `P2.0` / `P6.3` | **`0`** (`0x11`) | `1250` | `16383` | `3600` | **`3600`** | **`3660`** | **Delphi LCS Pump 1 (Active)** |
| **`7`** | `0x0B98` | `0x07` | `P2.1` / `P6.4` | **`1`** (`0x13`) | `1250` | `16383` | `3600` | **`3600`** | `0` | **Delphi LCS Pump 2 (Backup/Unpop)** |
| **`8`** | `0x0C10` | `0x08` | **`P9.1`** / **`P7.2`** | `7` (`0x1F`) | `1560` | `1000` (`0x03E8`) | `1560` | `1560` | `1554` | **Backside / Air-Deflector (`TACH8`)** |

*(Note: `cmd_0x4A_30` at `0xF5424` clamps requested RPM `>= struct+50` (`min_rpm`) whenever `(struct+30 >> 1) & 7 != 7` — which directly protects **Delphi LCS Pumps 1 & 2 (`kind=0, 1`)** from ever being commanded below `1250 RPM`, while allowing `kind=7` chassis/CPU fans to follow host PID targets down to their `300 RPM` / `500 RPM` / `1000 RPM` floors via `fan_apply_target` @ `0xF6AFA`.)*

---

## 4. Complete Decode of Live Cold-Boot `"RONH"` Checkpoint Ring (`0x2127..0x2186`)

In `quad_smu_sfr_ram_16kb.bin`, the 96-byte circular checkpoint buffer (`0x2127..0x2186`, write pointer `0x2126 = 0x07`) preserves the exact chronological cold-boot trace emitted by `checkpoint_emit` (`w_FDBFA`) and `satn_dual_i2c_phase` (`w_FDC4E`):

| Seq | Chronological Ring Bytes | Emitting Quad `"RONH"` Word | Decoded Hardware Bring-Up Stage |
|---|---|---|---|
| `1` | `b3 bf b4 b5 bf b6 b7 b8 b9 ba` | `w_FED22`, `w_FEC70` (`0xBF`) | Kodiak `U4` + `HT2000` (`0x1166:0x0130`) + `Shasta` (`0x106B:0x0053`) link/SCOM init |
| `2` | `a2 a4 b0 80 b2 80 a6` | `w_FF17A`, `w_FDC4E(0x80)`, `w_FF6AC` | Pre-boot `U4` `0x3002` unlock + Dual-`SATN` (`0xB0`/`0xB2`) Phase `0x80` standby |
| `3` | **`b0 00 b2 00 00 51 b0 00 b2 00`** | `w_FDC4E(0x00)`, `w_FEA92` (`0x51`) | **Dual-`SATN` Phase `0x00` & Version Verification (`0x0051` == embedded `SATN 10.00.51` @ `0xF8000`!)** |
| `4` | `b0 10 b2 10` | `w_FDC4E(0x10)` | Dual-`SATN` Phase `0x10` (CPU A & CPU B power/clock prep) |
| `5` | `83 90 60 91 70` | `w_FF61E`, `w_FF5DA`, `w_FF2E6`, `w_FF3F2`, `w_FE7C8` | Quad 4-core bring-up entry -> Kodiak `U4` bus SCOM `0x60` -> `0x2200/0x2201` (CPU A) & `0x2300/0x2301` (CPU B) EI/PLL init |
| `6` | `b0 20 b2 20 73 74` | `w_FDC4E(0x20)`, `w_FE7C8` | Dual-`SATN` Phase `0x20` + `U4` EI timing (`0x0332_7B04` / `0x073A_7B06`) |
| `7` | `b0 30 b2 30 76 92` | `w_FDC4E(0x30)`, `w_FE7C8`, `w_FF3F2` | Dual-`SATN` Phase `0x30` + CPU A/B EI ready |
| `8` | `b0 40 b2 40 93 61 62` | `w_FDC4E(0x40)`, `w_FF3F2`, `w_FE8BE` | Dual-`SATN` Phase `0x40` + write `0x0217_0000_0002` to `0x2203` (CPU A) & `0x2303` (CPU B) |
| `9` | `b0 50 b2 50 63 64` | `w_FDC4E(0x50)`, `w_FE8BE` | Dual-`SATN` Phase `0x50` + pulse `0x0217_0000_0003` + check `0x2205`/`0x2305` (no `0xE4`/`0xE5` fault!) |
| `10` | `b0 60 b2 60 65 66` | `w_FDC4E(0x60)`, `w_FE8BE` | Dual-`SATN` Phase `0x60` + clear `0x0217_0000_0000` on both sockets |
| `11` | `b0 70 b2 70 67 94 95 96 97` | `w_FDC4E(0x70)`, `w_FE8BE`, `w_FF4A6` | Dual-`SATN` Phase `0x70` + post-calibration release & SCOM `0x250` lock |
| `12` | `a1 b1 b2 b3 bf b4 b5 bf b6 b7 b8 b9 ba a2 a4 b0 80 b2 80 a6` | `w_FF17A`, `w_FED22`, `w_FDC4E(0x80)`, `w_FF6AC` | Final `U4`/`HT2000`/`Shasta` link lock + Dual-`SATN` Phase `0x80` run-mode handoff to Open Firmware |


---







