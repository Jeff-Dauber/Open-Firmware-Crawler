# `OFC-BIOS v2.0` — Architecture Sketch, `1280×800` UI Wireframe & Feature Shortlist

> **Evolution:** `OFC-Boot v1.x` -> **`OFC-BIOS v2.0`** — transforming our standalone Stage-1 Open Firmware loader into a genuine Power Mac G5 **BIOS / Setup Utility** with live hardware diagnostics, RAM/SPD rescue controls, dual-boot orchestration, and zero-wire optical S/PDIF telemetry.

---

## 1. Rename & Residency Roadmap (`OFC-Boot` -> `OFC-BIOS v2.0`)

| Tier | Location / Artifact | Capacity / Budget | Role |
| :--- | :--- | :--- | :--- |
| **Stage-0 Trampoline** | CHRP `nvramrc` (`~362 B`) | `~2 KB` free | `42 B` `1.25 GHz` SCOM cure + `disable-sata-spreading` + loads `OFC-BIOS` from SSD (or falls back to Bank-1 cave / NetBoot!) |
| **Optional Zero-Drive ROM Core** | Bank-1 `0xFF` Flash Cave (`of_romtool.py`, mapped in `46_`) | `14,360 B` (`~35–40 KB` LZSS unpacked) | Compact emergency `OFC-BIOS Mini` (thermal guard + `[F2]` RAM/SPD reader + `OFC-Link :4242` + optical beacon) working even with **ZERO drives attached!** |
| **Full Graphical BIOS** | SSD `hd:3,\ofc_bios.fth` (alias `ofc_bios_v2.fth`) | `40–120 KB` (unlimited) | Complete `1280×800` 8-bpp CLUT multi-screen BIOS Setup UI, RAM diagnostics, PCIe/GPU/NVMe bring-up, dual-boot picker, and `4,000–8,000 bps` optical panic streamer! |

---

## 2. Multi-Screen `1280×800` 8-bpp CLUT BIOS Setup UI Wireframe

```text
+-----------------------------------------------------------------------------+
|  OFC-BIOS v2.0  |  PowerMac11,2 (5.2.7f1)  |  1.25G Safe / 2.50G Quiesce   |
+-----------------------------------------------------------------------------+
| [F1] Main & Boot | [F2] Memory & SPD | [F3] CPU/LCS | [F4] PCIe | [F5] Diag |
+-----------------------------------------------------------------------------+
|                                                                             |
|  (Active tab panel: live telemetry, interactive controls, color status)     |
|                                                                             |
|  • [F1] Main & Boot:   OS X 10.5.8 (hd:3), ML-PPC 10.8.5 (hd:5), NVMe, Net  |
|  • [F2] Memory & SPD:  8-slot J6700..J7400 matrix, U4 map, March C-, SPD    |
|  • [F3] CPU & LCS:     4x PPC970MP SPR/SCOM, SATN temps/Vcore/Idd, 9 fans   |
|  • [F4] PCIe & GPU:    U4/HT2100 slots, AtomVM/BIT, MPS/ExtTag, NVMe queue  |
|  • [F5] Diag & Optical: 4000-8000 bps TOSLINK beacon, J800 SCC, OFC-Link    |
|                                                                             |
+-----------------------------------------------------------------------------+
|  Arrows: Move   Enter: Select   +/-: Adjust   Esc: OF Prompt   [F10] Save&Boot |
+-----------------------------------------------------------------------------+
```

---

## 3. Detailed Specification — `[F2] Memory, SPD & RAM Diagnostics`

### 3.1 Live 8-Slot Symmetric Pair Matrix (`J6700..J7400` / `0xA0..0xAE`)
- Displays **Pair 0..3** (`DIMM0/J6700 + DIMM1/J6800` .. `DIMM6/J7300 + DIMM7/J7400`):
  - Per-slot capacity (using verified **JEDEC `byte[31]` + geometry formula** from `37_`), rank org (`1Rx16`, `2Rx8`, etc.), speed (`DDR2-400/533/667`), `CAS` mask (`byte[18]`), refresh (`byte[12]`), checksum status (`byte[63]`), and hardware/software **`WP` lock state**.
- Live **`U4` `0xF8002200..0xF8002240` rank-enable status** alongside the **64-bit `/memory@0` physical map** using the **verified 12-byte (`#address-cells=2, #size-cells=1`) `reg` parser** fixed in `41b_`/`43_`:
  - `0x00000000_00000000..0x7FFFFFFF` (`2,048 MB` low memory)
  - `0x00000000_80000000..0xFFFFFFFF` (`2,048 MB` PCIe/HT/U4 MMIO hole)
  - `0x00000001_00000000..0x1_9FFFFFFF` (`2,560 MB` high memory -> **`4,608 MB` total**)

### 3.2 Non-Destructive Live Memory Diagnostic Suite
- **Fast `U4` Pair/Rank March C- / Walking-Ones Test:** Operates strictly inside `alloc-mem`'d / unallocated physical RAM slices (never touching OF kernel or framebuffer!) to verify byte lanes and catch flaky sticks before OS X boots.
- **`SMU 0x39` Last-POST Failed-DIMM Bitmask Reader:** Displays the exact latched failed-slot bitmask from the last `Dumpster` POST cycle so a `3-beep` stick is pinpointed in 1 second!

### 3.3 RAM Settings & Rescue Controls
- **NVRAM `ram-size` Cap Toggle / Preset:** `Uncapped Full RAM (Default)` (deletes `ram-size`), `2 GB Safe Cap`, `512 MB Test Cap`.
- **Guarded JEDEC `SPD` Normalizer (`WP=0` ONLY!):** Requires automatic full `256 B` backup to RAM/UDP + double user confirmation before touching any byte; refuses write if `WP=1` (read-only lock).
- **Bank-1 `DDR2-533` vs `DDR2-400` Safe-Margin Profile Status:** Read-only indicator showing whether active Bank 1 carries the standard `5.2.7f1` timing table or a custom `of_romtool.py` relaxed profile (Bank 0 factory failover always protected!).

---

## 4. Worker-Polled Feature Shortlist (All 3 Workers Merged & Tiered)

| Tier | Feature | Proposed By | Impact (1–5) | Safety | Size (KB) | Residency | Value / Risks |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **T1 Core** | **Multi-Tab CMOS-Style BIOS Setup Shell (`[F1]–[F5]`, `[F10] Save & Boot`)** | Worker 2 (Neon) | **5** | High | `~18–22 KB` | SSD `/ofc_bios.fth` | Replaces 3-tab HUD with true keyboard/UDP BIOS Setup utility; guarded by `ForthStateCompilerAuditor` (`0` errors). |
| **T1 Core** | **`[F2]` Verified 12-Byte 64-Bit `/memory@0` Map + `ram-size` Cap Presets** | Worker 3 + Worker 2 | **5** | High (RO/NVRAM) | `~1.5 KB` | SSD / Bank-1 Cave | Accurate `512 MB`–`4,608 MB` sum across `2..4 GB` hole (`41b_`/`43_`); 1-key `Full/Clear`, `2G`, `512M` cap toggle. |
| **T1 Core** | **`[F2]` Live `0xF8001003` KeyWest I2C SPD Inspector & `U4` `0xF8002200` Rank Map** | Worker 1 + Worker 2 | **5** | High (RO) | `~4.5 KB` | SSD / Bank-1 Cave (`~1.5 KB`) | ROM-verified (`0xFFF0E7A4`) 8-slot inspector (`row/col/bank/rank/tCK/b[12]/b[63]/WP`) + live pair enable map. |
| **T1 Core** | **`[F2]` Per-Pair Walking-1/0 RAM Test & `SMU 0x39` POST Fail-History Reader** | Worker 1 (Neon) | **5** | High (RO/unalloc) | `~3.5 KB` | SSD / Bank-1 Cave | Pinpoints exact flaky stick/byte-lane & decodes last `3-beep` bitmask from `SMU 0x39` (`0xFFF0EEE0`). |
| **T1 Core** | **`[F1]` OS Boot Profiles & Kernel-Arg Preset Editor (`10.5.8`, `10.8.5`, `10.6.8`, `NVMe`)** | Worker 2 + Worker 3 | **5** | High | `~5–6 KB` | SSD `/ofc_bios.fth` | Toggle `-v`, `keepsyms=1`, `serial=3`, `cpus=2/4`, `AAPL,debug-scc=1`; `[1]` always keeps clean `10.5.8` fallback. |
| **T1 Core** | **`[F3]` Read-Only `SMU`/`SATN`/Delphi LCS Health & `RONH` Ring Viewer** | Worker 1 + Worker 2 | **5** | High (RO) | `~4.0 KB` | SSD `/ofc_bios.fth` | Live pump RPM (`0x0B20`/`0x0B98`), CPU diodes, `SATN < v0068` warning, `96 B` `RONH` ring (`0` fan writes!). |
| **T1 Core** | **Built-In `ForthStateCompilerAuditor` Pre-Flight Gate** | Worker 3 (Helium) | **4** | High (RO) | `~2.0 KB` | Host build | Enforces `43_` invariants (`mode=0x28`, balanced stack, `<=78` chars, zero `/smu@0` close) on every plugin. |
| **T2 Tune** | **`[F2]` Guarded JEDEC `SPD` Normalizer (`WP=0` Only, Backup + Read-Back)** | Worker 1 (Neon) | **5** | Careful (Opt-In) | `+1.5 KB` | SSD `/ofc_bios.fth` | Signature-locked (`b[0..5]`), automatic backup + `b[63]` checksum + post-write read-back; refuses `WP=1`. |
| **T2 Tune** | **`[F2]` U4 `DDR2-533` vs `DDR2-400` Safe-Margin Profile Switcher** | Worker 1 (Neon) | **5** | High (B0 safe) | `~0.5 KB` | Bank-1 Entry 0 + NVRAM | Boots marginal 8-rank DDR2 kits at `200 MHz CL4` (`0x51EE8198`) with untouched factory Bank 0 failover. |
| **T2 Tune** | **`[F3]` CMOS NVRAM & `nvramrc` Viewer / Backup / `fmax-override` Toggle** | Worker 2 (Neon) | **5** | Careful | `~5–7 KB` | SSD + `NVRAM` | Auto-backups `nvramrc` to `hd:3,\nvramrc.bak` before edits; requires `[F10]` explicit confirm. |
| **T2 Tune** | **`[F4]` PCIe Slot/BAR/Link-Speed & `IOBootNDRV`/`nvme_disk.fc` Screen** | Worker 2 (Neon) | **4** | Med | `~8–10 KB` | SSD + `nvme_disk.fc` Cave | Config-space-only by default (`cpeek`-guarded BAR probes); pre-boot NVMe namespace browser. |
| **T2 Tune** | **`[F5]` `AAPL,OSXPanic` Decoder & Remote BIOS-over-UDP `:4242`** | Worker 2 (Neon) | **4** | High | `~5–6 KB` | SSD / Bank-1 Cave | Reads last kernel panic from NVRAM `+0x1530`; full headless remote control of `[F1]–[F5]` over Gigabit UDP. |
| **T2 Tune** | **`[F5]` High-Speed `4,000–8,000 bps` Optical S/PDIF Panic/Log Streamer** | Worker 3 (Helium) | **5** | High (TX-only) | `~2.5 KB` | SSD / Bank-1 Cave | Uses `+75.4 dB` SNR margin (`47_`) to cut `4 KB` panic dump from `36s` to **`4–9s`**. |
| **T3 Stretch** | **Bank-1 Flash-Cave `OFC-BIOS Mini` (Zero-Drive Emergency Core)** | Worker 3 + Worker 1 | **5** | Med (B0 safe) | `~10–14 KB` LZSS | Bank-1 `0xFF` Cave | Diskless boot, `1.25 GHz` floor, minimal `U4`/SPD reader, Bank-0/1 integrity check & switcher (`46_`). |
| **T3 Stretch** | **Bank-0 / Bank-1 Dual-ROM Integrity Manager & Switcher** | Worker 1 (Neon) | **4** | Careful | `~3.0 KB` | Bank-1 Flash Cave | Live Adler-32 check of all 5 `of_romtool` invariants; Bank 0 write sectors stay locked. |
| **T3 Stretch** | **Optical `SMU_SER_SEL` (`P8.1`) `56,818` Baud `RONH` UART1 Mux Toggle** | Worker 1 (Neon) | **4** | Med | `~3.0 KB` | SSD `/ofc_bios.fth` | Read-modify-write `FCR1` (`0x8000003C`) for zero-solder post-`quiesce` hardware checkpoints over TOSLINK. |
| **T3 Stretch** | **`10.5.8` vs `10.8.5` Kext-Version Skew Warning Banner** | Worker 3 (Helium) | **4** | High (RO) | `~1.0 KB` | SSD `/ofc_bios.fth` | Pre-boot sanity banner flagging thermal/display kext skews before launching `hd:5` (`44_`). |

### Recommended Residency Split (Unanimous 3/3 Worker Consensus)
- **CHRP `nvramrc` (`<= 1–2 KB`):** Strictly `1.25 GHz` SCOM thermal cure + tiny loader stub (instant boot, zero risk).
- **Bank-1 `0xFF` Flash Cave (`14,360 B` LZSS -> `~35–40 KB` unpacked, Bank 0 untouched):** Emergency `OFC-BIOS Mini` (`DDR2-400` option, `U4`/SPD reader, `nvme_disk.fc`, UDP `:4242` rescue, Bank-0/1 Adler-32 verifier) for **zero-drive / NVRAM-wiped** resilience.
- **SSD `hd:3,\ofc_bios.fth` (`~45–55 KB` modular Forth):** Full 6-tab `1280×800` **`OFC-BIOS v2.0`** Setup UI, SPD normalizer, `SATN`/LCS dashboard, OS profiles (`10.5.8`/`10.8.5`/`10.6.8`/`NVMe`), `AAPL,OSXPanic` decoder, and `4–8 kbps` optical streamer (zero Flash wear, instant iteration).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Unifies Every OFC Tool Into One Cohesive BIOS Experience:** Renaming `OFC-Boot` -> **`OFC-BIOS v2.0`** turns separate scripts into a true Power Mac G5 firmware cockpit covering boot selection, `4.5 GB` memory diagnostics, thermal protection, PCIe/GPU/NVMe bring-up, and optical telemetry.
2. **Zero-Drive Emergency Resilience via Bank-1 `0xFF` Caves (`46_`):** Fitting `OFC-BIOS Mini` into Bank 1's `14.3 KB` LZSS cave (with Bank 0 factory failover untouched) means the G5 Quad remains diagnosable even with all drives removed!
3. **High-Leverage Cross-Link to Phase 2 (`ML-PPC 10.8.5`):** Combining `[F2]` `4.5 GB` verification, `[F1]` one-key `ML-PPC` boot args, and `[F5]` `4–8 kbps` optical S/PDIF streaming directly accelerates `disk0s5` bring-up!
