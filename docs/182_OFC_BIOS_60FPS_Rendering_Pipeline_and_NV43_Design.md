# 182 — `OFC-BIOS` 60 FPS Wireframe & Rendering Pipeline Overhaul + `NV43` Hardware Design

**Date:** `2026-12-24`  
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `1.25 GHz` safe SCOM / `2.50 GHz` max, GeForce 6600 `NV43` `10DE:0141` rev `0xA4`, `256 MB` VRAM, `1280×800` 8-bpp CLUT, `stride=1536`, `fb_adr=0x90020000`)  
**Files Changed / Created:**
- [ofc_bios_3d.fth](../ofc-bios/ofc_bios_3d.fth) (`11,999 B`, `SHA-256: ca98cd6b...`)
- [build_ofc_bios_v2_shell.py](../ofc-bios/build_ofc_bios_v2_shell.py) → [ofc_bios_v2.fth](../ofc-bios/ofc_bios_v2.fth) (`v2.1.7`, `48,733 B`, `SHA-256: 3b9f7a6e...`)
- [ofc_nv43_probe.fth](../ofc-bios/ofc_nv43_probe.fth) (`2,270 B`, **100% read-only**)
- `verify_ofc_3d_forth_vm.py` (added `lshift`, `l!`, `l@`, `move`, `min`, `<>`, `r@`, `?dup`, `vm_steps` counter)

---

## 1. Root-Cause Bottlenecks Found in Baseline (`v2.1.6`)

Real `ForthVM` profiling of Profile 0 (`PowerMac11,2` G5 Quad, 64-yaw average):

| Bottleneck | Baseline Measurement | Why It Felt Scanline / Polled |
| :--- | :--- | :--- |
| **Hardcoded 3D rate cap** (`ofc_bios_v2.fth`) | `get-msecs _b2_3dms - 80 >` (`128 ms`) | **Hard-capped at `7.8 FPS` max** regardless of CPU speed. |
| **UDP RX lockout** (`ofc_bios_v2.fth`) | `get-msecs _ob_rxms - c8 >` (`200 ms`) | Any UDP packet froze animation for `0.2 s`. |
| **Idle sleep & key throttle** (`ob-main`) | `18` (`24 ms`) key poll + `1 ms` sleep | Added `24 ms+` input jitter on active tabs. |
| **Redundant 3D vertex projection** (`_3d_box`) | **`378.0` projections/frame** (`15 boxes × 12 edges × 2 ends`) | Projected every box corner **3×** instead of once (`138` unique). |
| **Per-pixel interpreted Forth Bresenham** (`_3d_line`) | **`293,120.8` Forth VM ops/frame** (`4,146` px/frame) | Per-pixel bounds checks, `lshift` row math, endpoint equality test, `2*` & double branch every pixel. |
| **Full buffer clear & FCode blit** | `61,440 B` clear + `61,440 B` `" draw-rectangle" $call-method` | Always cleared all `192` rows (avg dirty span is `135.8` rows, `23..163`) and routed every widget/frame through FCode `$call-method`. |

---

## 2. Implemented Optimizations (Tier A — Pure IEEE 1275 Forth, Zero ABI Risk)

### 2.1 `ofc_bios_3d.fth` (v2.2 Fast Engine)
1. **8-Corner Vertex Cache (`_3d_box`):** Projects each box's 8 corners once into `_3d_p0x.._3d_p7y`, then emits all 12 2D edges (**`378 → 138` projections/frame, `2.74×` fewer divides/multiplies**).
2. **Branchless-Clip Fast Bresenham (`_3d_lf`) + Clipped Fallback (`_3d_lc`):** Checks all 4 endpoint bounds once per line (`_3d_ok?` using signed bitwise `or`!). In-bounds edges run:
   - Horizontal edges (`dy == 0`): **1 single native PPC `fill` call** (`13.6` H-edges/frame avg).
   - Vertical edges (`dx == 0`): tight pointer-incrementing loop (`_3d_pt += ±320`).
   - Shallow (`dx > |dy|`) & Steep (`|dy| >= dx`): single-decision integer Bresenham with precomputed `2*` deltas hoisted outside the loop, zero bounds checks, zero `lshift`, zero `unloop` endpoint check.
3. **Dirty-Row Clear & Blit:** Tracks `[ _3d_miny .. _3d_maxy ]` vs previous frame `[ _3d_pmy .. _3d_pxy ]`, clearing only touched rows (`~136 / 192` avg = **`30%` less memory cleared**) and blitting only the union span.
4. **Direct-VRAM Row `move` Blit (`_3d_blit_dir`):** Resolves `_ob_fbl` / `_ob_fbst` / `_ob_w` / `_ob_h` via `$find` once in `ofc-3d-init`, checks bounds strictly, and blits row-by-row with native PPC `move` (bypasses `" draw-rectangle" $call-method`). Falls back cleanly when standalone or clipped.

### 2.2 Measured `ForthVM` Before vs After (Profile 0 Quad, 64-Yaw Average)

| Metric | Baseline | Upgraded (`v2.2`) | Delta |
| :--- | :---: | :---: | :---: |
| **Forth VM ops / frame** | `293,120.8` | **`93,119.7`** | **`3.15×` faster** |
| **3D projections / frame** | `378.0` | **`138.0`** | **`2.74×` fewer** |
| **Pixel writes (`c!`) / frame** | `4,146.0` | `3,937.2` *(+ `13.6` native `fill` H-edges)* | Fewer interpreted writes |
| **Pixel Hash Parity (64 yaws + 6 profiles)** | baseline | **`0/64` & `0/6` mismatches** | **70/70 bit-exact** |
| **Direct-VRAM Blit (1280×800 `stride=1536`)** | `$call-method` | **`64/64` frames exact, `oob=0`, `drift=0`** | OOB guard PASS |

### 2.3 `OFC-BIOS v2.1.7` Shell Rendering Pipeline (`ofc_bios_v2.fth`)
1. **Direct-VRAM `_rect` & `_ddraw` (`_ob_fp8`):** Queries `frame-buffer-adr`, verifies `" depth" == 8` via `4c@-be`, reads `" linebytes"` (`>= _ob_w`). When valid and inside `[0,_ob_w) × [0,_ob_h)`, `_rect` uses per-row native PPC **`fill`** and `_ddraw` uses per-row native PPC **`move`** — eliminating `$call-method` overhead for **every card, bar, box, text string, and 3D frame**. Cleanly falls back to `_dfill` / `_ddraw0` if `depth != 8` or unmapped.
2. **60 FPS Frame Pacing:** `_b2_3d_tick` interval lowered `0x80` (`128 ms` = `7.8 FPS`) → **`0x10` (`16 ms` = `62.5 Hz` target)**; UDP RX yield tightened `0xC8` (`200 ms`) → **`0x14` (`20 ms`)**.
3. **Low-Latency Tab `[F1]` Polling:** Skips the `1 ms` idle sleep when Tab `[F1]` 3D animation is active (`_ob_tab if 1 ms then`).

---

## 3. GeForce 6600 (`NV43`) Hardware Path & Honest Safety Plan

Both `PowerMac11,2` (`forth_words_quad_all.txt`) and `PowerMac12,1` (`forth_words_all.txt`) expose `frame-buffer-adr`, `screen-width`, `screen-height`, `code`, `c;`, `end-code`, `rl!`, `rl@`, `l!`, `l@`, `do-map`, and `flush-cache`. The Quad's GeForce 6600 (`10DE:0141`, rev `0xA4`, `256 MB` VRAM) can unlock **locked tear-free 60.00 Hz** in two gated stages:

- **Tier C1 — Read-Only Probe (`ofc_nv43_probe.fth`, ready now!) → 2-Register `PCRTC` VSync + Zero-Copy Page Flip:**
  - `ofc_nv43_probe.fth` performs **ZERO MMIO writes** (`rl@` only), validates `NV_PMC_BOOT_0 >> 20 == 0x43`, prints `NV_PMC_ENABLE` (`+0x0200`), `NV_PFIFO_CACHES` (`+0x2000`), `NV_PFIFO_MODE` (`+0x2504`), `PCRTC0/1_START` (`+0x600800/+0x602800`), `CONFIG` (`+0x600804/+0x602804`), and samples `RASTER` (`+0x600808/+0x602808`) twice **`8 ms` apart** to confirm live 60 Hz scanline motion.
  - Because `1280×800×8bpp` (`stride=1536`) is only **`1.17 MB` per page**, **double-buffering uses `2.34 MB` (< 1% of the `256 MB` VRAM!)**. Flipping `NV_PCRTC_START` at vertical blank gives **zero-copy, tear-free, locked 60 Hz** with zero pushbuffer risk.
- **Tier B — Native PPC32 `code`-Word Rasterizer (~300 B, future after live ABI check):**
  - At `1.25 GHz`, native PPC32 Bresenham (`~8 insns/px`) draws `4,146 px` in **`~0.03 ms`** (`> 20,000 FPS` CPU ceiling!).
  - **Safety gate:** We did **NOT** emit blind PPC32 opcodes yet because FirmWorks `5.2.7f1`'s exact `code`-word TOS/SP register ABI must be verified live first (via `see` on a trivial primitive + a 2-instruction `end-code` probe); guessing wrong causes an instant `DSI` crash.
- **Tier C2 — `NV40` `PFIFO`/`PGRAPH` 2D Hardware Line/Rect Acceleration (future, gated on live `ofc_nv43_probe.fth`):**
  - `NV40_GDI_RECTANGLE_TEXT` (`0x004A`), `NV40_LINE` (`0x005C`), and `NV40_IMAGE_BLIT` (`0x009F`) can accelerate lines, rects, and 1-bpp text on the GPU — **but** writing `PFIFO`/`PGRAPH` without first confirming `NV_PMC_ENABLE` and existing `RAMIN`/`RAMHT` setup in OF risks hanging PCIe. Gate strictly on live `BAR0` capture.

---

## 4. Offline Verification Summary
- `live_session/build_ofc_bios_v2_shell.py --selftest` → **PASS** (`v2.1.7`, `884` lines, `48,733 B < 52,000 B`, `0` errors, `0` collisions, 7/7 PNGs)
- `live_session/audit_ofc_bios_v2_suite.py --selftest` → **PASS** (`PASS=14 FAIL=0 PENDING=0 collisions=0 traps_ok=True`, includes `ofc_bios_3d.fth`, `ofc_bios_v2.fth` drift guard, and `ofc_nv43_probe.fth`)
- `live_session/audit_forth_stack_balance.py --selftest` → **PASS** (`12/12` modules, `0` errors; caught both `4374cef` bugs)
- `live_session/stage_and_verify_ofc_bios_v2.py --selftest` → **PASS** (`12/12` Forth modules, Py2.5 `True`, `dry_stage_only=True`)
- `live_session/test_bios_v2_1_multi_mac_dt_sim.py` → **PASS** (`8/8` Mac profiles exact)
- `tools/test_ofc_bios_v216_features.py` → **PASS** (`4/4` invariants & packet checks)
- `ForthVM` 3D parity & direct-VRAM benchmark → **PASS** (`0/64` yaw mismatches, `0/6` profile mismatches, **`3.15×`** op reduction, `64/64` direct-VRAM frames exact, `oob=0`, `stack_drift=0`)
- `ofc_nv43_probe.fth` read-only check → **PASS** (`0` write words)

**Unverified (next live run):** Live `_ob_fp8` integration inside `OFC-BIOS v2.1.7` on disk, actual `60 Hz` `PCRTC0_START` double-buffer page flipping, and FirmWorks `code`-word register ABI.

---

## 5. Live `PowerMac11,2` Hardware Verification (`2026-12-24`, `1.25 GHz` `0x80035469`)

After cold power-cycle cleared the Reboot #2 `CHECKSTOP` + `OVERTEMP` LEDs, `OFC-BIOS v2.1.5` came up on `UDP :4242` at `+31.7s` with **`depth=0`, `_ob_fbok=1`, `1280×800`, `6,144 MB` (`0x1800`), `fb_adr=0x90020000`, `linebytes=0x600` (`1536`), `depth=8`**:
- **Stack probes:** `_b2_fkeys` (`0 → 0`), `_b2_gkm` (`0 → 0`).
- **Live 64-frame `ofc-3d-draw` A/B benchmark (Profile 0 Quad, `1.25 GHz`):**
  - Baseline `v2.1.5` (`$call-method` + 378 projections): `0x2F2` = **`754 ms`** = **`11.78 ms/frame` (`84.9 FPS`)** *(proving the old `7.8 FPS` feel was caused by the hardcoded `0x80` = `128 ms` tick cap + `200 ms` UDP lockout!)*
  - Turbo `v2.2` + Direct-VRAM `move` (`fbv=0x90020000`, `fbst=0x600`, dirty rows `0x18..0xA3`): `0x1E4` / `0x1DF` = **`484` / `479 ms`** = **`7.48 ms/frame` (`133.6 FPS`!!)** (**`1.56×` real wall-clock speedup**, `depth=0`, **>55% idle headroom at `60 Hz`**!)
- **Live Read-Only `NV43` GeForce 6600 Register Dump (`/pci@0,f0000000/NVDA,Parent@0`, `0xFFA0A538`):**
  - `BAR0` (MMIO, `16 MB`): **`0xA1000000`** | `BAR1` (VRAM, `256 MB`): **`0x90000000`** (`fb_adr = BAR1 + 0x20000`) | `BAR2/3` (`16 MB`): `0xA0000000` | `ROM` (`128 KB`): `0xA2000000`.
  - **Endianness discovery:** FirmWorks PowerPC OF `5.2.7f1` reads PCIe `BAR0` **already LE32-swapped via `l@`** (`rl@` double-swaps!). Fixed `ofc_nv43_probe.fth` (`rl@` → `l@`, re-audited `PASS=14 FAIL=0`).
  - `NV_PMC_BOOT_0` (`+0x000000`): **`0x043100A4`** (`NV43` rev `A4`)
  - `NV_PMC_ENABLE` (`+0x000200`): **`0x07111111`** (`PFIFO`, `PGRAPH`, `PCRTC`/`PDISPLAY`, `PVIDEO` all enabled!)
  - `NV_PFIFO_CACHES` (`+0x002000`): `0x0` | `NV_PFIFO_MODE` (`+0x002504`): `0x0` (clean idle FIFO)
  - `PCRTC0_START` (`+0x600800`): **`0x00020000`** (`BAR1 + 0x20000 = 0x90020000` = exact `frame-buffer-adr`!)
  - `PCRTC0_CONFIG` (`+0x600804`): `0x80000002`
  - `PCRTC0_RASTER` (`+0x600808`, `8 ms` apart): `0x16D` → `0x066` (`365 → 102`, live `60 Hz` scanout confirmed!)
  - `PCRTC1_START` (`+0x602800`): `0x00020000` | `PCRTC1_RASTER`: `0x027` → `0x1C2` (`39 → 450` in `8 ms` = `~51.4 kHz` line rate = **`~60.0 Hz`**!)
- **Note on VSync spin test:** Naive polling for `RASTER >= 0x320` (`800`) without edge-detect missed the brief vblank window (~`0.4 ms`) and hit the `20 ms` safety timeout (`0xDF0` = `3,568 ms` / 120 frames = `29.7 ms/f`). Real `60.00 Hz` tear-free pacing should flip **`PCRTC0_START` (`+0x600800`)** between two `1.17 MB` VRAM pages (double-buffering) so the GPU hardware latches on next vertical blank with zero busy-wait!

## 6. Live `OFC-BIOS v2.1.7` Verification & `1,333 ms` Stall Root Cause (`2026-12-24`)

Profiling `v2.1.5` live uncovered the true cause of the input lag, missed/double F-keys, and stuttery 3D model:
- **`_ob_poll_sat` blocked the single-threaded BIOS for `1,333 ms` (`0x535`) every `2.0 s`:** `SATN A 0x3F` = `236 ms`, `SATN B 0x3F` = `238 ms`, `SATN A/B 0x05` = `~132 ms` each, `8× _ob_fan` = `496 ms`, `_ob_sw` = `62 ms`. `_v12_rrfan` added another `62 ms` every `250 ms` on every tab. (`_b2_net_poll` ×100 = `1 ms`; `_ob_poll_pci` = `0 ms`; `_ob_poll_cpu` = `0 ms`.)
- **F-keys:** `_b2_key_v2` skipped `_b2_fkeys` when `key?` was true, and `_b2_esc`/`_b2_csi2` waited only `2 ms` (shorter than USB HID's `~8 ms` poll).

**Fixes staged (`e61c3153...`) & verified live after thermal-safe warm reboot (`56.67 °C` via `/tmp/ofc_lock_125ghz` + `ofc_safe_reboot.py` → `OFC-BIOS v2.1.7` live at `+53.5s`, `depth=0`):**
- **10× `_v12_rrfan` on Tab `[F1]`:** **`0 ms`** (was `1,333 ms` every `2.0 s`!). Round-robin 1-item-per-`250 ms` runs strictly on Tab `[F3]` Thermal.
- **64-frame TURBO `ofc-3d-draw`:** `0x1DB` = **`475 ms` = `7.42 ms/frame` (`134.7 FPS`!)**, `_ob_fbl=0x90020000`, `_ob_fbst=0x600`, dirty rows `0x1D..0xA2`.
- **Tab redraws (`v2.1.5` → `v2.1.7`):** Tab 0: `60→58 ms`, Tab 1: `39→38 ms`, Tab 2: `49→48 ms`, Tab 3: `43→43 ms`, **Tab 5 (`[F6]`): `103→46 ms` (`2.24×`!)**, Tab 6: `43→43 ms`. *(Remaining ~38–58 ms is the interpreted Forth glyph loop inside `_str1c`/`_str2c`, next candidate if we want `< 10 ms` tab switches.)*
- **Live `UDP :4243` `OFC1 op=0x8600` broadcast RX verified on Windows host:** `('192.168.10.200', 4243) 25 B b'OFC1' (0x8600, 0, seq=1, len=9) b'TEST_4243'` (`_b2_lb` holds `BOOT_V217`).
- **Dynamic `_b2_tstr`:** `enet:telnet,192.168.10.200`.
- **Fail-safe `ofc_thermal_guard.py` (`DD90AE27...`) live on `10.8.5-OFC1`:** `STARTUP hold 1.25GHz fail-safe (model=PowerMac11,2, lock=False, temp=72.48°C, rc=0)`.

## 7. Live Alignment Discovery & `OFC-BIOS v2.1.8` (`703.3 FPS` Pure Forth!)

After user feedback on remaining keyboard/tab lag and 3D stutter in `v2.1.7`, live micro-profiling isolated **three exact causes**:
1. **1-byte VRAM misalignment (`151 -` → `mx=0x387` odd!):** Unaligned `move` into uncached PCIe `BAR1` forced byte-by-byte writes (`3.94 ms`/blit vs **`1.00 ms` aligned** = **`3.94×` slower**).
   - **Live 64-frame FULL `ofc-3d-draw` A/B (`PowerMac11,2`, `1.25 GHz`, pure Forth):**
     - `151 -` (`mx=0x387`, odd): `0x154` = **`340 ms`** (`5.31 ms/frame` = **`188.2 FPS`**)
     - **`150 -` (`mx=0x388`, 8-byte aligned): `0x05B` = `91 ms` (`1.42 ms/frame` = `703.3 FPS`!!)** — **`8.3×` faster than `v2.1.5` (`754 ms`, `84.9 FPS`)** and **`90×` faster than the original `7.8 FPS` cap**, using only **`8.5%`** of a `60 Hz` frame!
   - Also discovered: `100×` `_b2_fkeys` = **`2 ms`** (`20 µs`), `100×` `key?` = **`2 ms`** (`20 µs`), `10× 30-char _str` = **`4 ms`** (`0.4 ms`), `10× 100×50 _dfill` = **`2 ms`** (faster than Forth per-row `fill` **`3 ms`**!), `1× 1232×548 _card` fill = **`20 ms`** (`0x14`).
2. **Remaining `24 ms` key-poll throttle + `30 ms` blind escape sleep:** `ob-main` still had `get-msecs _ob_kms - 18 >` (`24 ms`), and `_b2_esc`/`_b2_csi2` blindly slept `a ms` (`10 ms`) per byte even when bytes were already queued.
3. **Single-buffer beat / occasional `0x3D` (`61 ms`) spike:** `10 >` (`>= 17 ms`, `58.8 Hz`) beats against `60.0 Hz` scanout. Tightened to `f >` (`>= 16 ms`) in `v2.1.8` (long-term: `PCRTC0_START` double-buffer page flip).

**Staged-ready `OFC-BIOS v2.1.8` (`48,919 B`, `SHA-256: af40c140...`, ALL 5 offline verifiers PASS):**
- `151 -` → **`150 -`** (`mx=0x388`, 8-byte aligned VRAM blit, **`703.3 FPS`!**)
- Removed `18 >` (`24 ms`) key-poll cap in `ob-main` (`_b2_key_v2` runs every pass — `0.04 ms` cost!)
- Added poll-first `_b2_wk` (`0 ms` when queued, up to `10 ms` for slow USB HID) replacing blind `a ms` sleeps in `_b2_esc`/`_b2_csi2`
- Restored `_rect` to Apple's faster built-in `_dfill` (`0.2 ms` vs `0.3 ms`)
- Tightened `_b2_3d_tick` from `10 >` (`17 ms`) to `f >` (`16 ms`).

---

## 8. `OFC-BIOS v2.2.0` Status: 3D Parked, `NVMe` Staged, & `[F1]` Navigation Fixes (`2026-12-24`)

- **3D feature parked (user decision):** Per operator feedback, the 3D engine (`ofc_bios_3d.fth`, `17,595 B`, `SHA-256: 109a6c07...`) is **not** loaded, drawn, or ticked in `OFC-BIOS v2.2.0`, and remains preserved in the repo for future work (Modes 0–5 Mac CAD, Mode 6 solid SGI crystal, Mode 7 thermal terrain; Matrix effect removed).
- **Empty-loop `2.5–3 s` hiccup root cause proven:** An empty `4.0 s` `begin get-msecs ... repeat` loop on `PowerMac11,2` (zero net, 3D, or SMU calls) still produced **`max = 70 ms` (`0x46`), `5` spikes `> 30 ms`**, proving the periodic hitch originates inside Apple Open Firmware `5.2.7f1`'s background interrupt/USB/alarm handler.
- **`[F1]` Device Tree viewer overhaul (`ofc_bios_dtmap.fth`, `11,133 B`, `SHA-256: d4ea2015...`):**
  - Full-height `DT NODE INSPECTOR` (`0x1EE`), partial 2-node `_dtm_1n` redraw (**`6 ms`**), 2D spatial `_dtm_up`/`dn`/`lt`/`rt`, `[7] SMU M16C/62 System Mgr` inspector (`_dtm_i7`), and `[9] Host .100 (MC)` / `Mission Ctrl / OFC-Link` label fix.
- **`NVMe` loader staged:** `nvme_disk.fth` (`6,164 B`, LF-normalized, `d93db6fb...`) + `nvme_disk.fc` (`348 B`, `e6c09987...`) wired to `[N]` on Tab `[F6]`. (Bootable USB disk manager skipped per operator decision.)
- **Navigation bugs fixed (`ofc_bios_v2.fth`, `49,848 B`, `SHA-256: 504422617bbbec2b3d631c9b4cfea938de0b4f26aa5a4fdf1198cb6d29a25281`):**
  1. `_b2_dtl?` / `_b2_dtr?`: FirmWorks `endcase` always drops TOS, so `0 endcase` became `0 swap endcase` (verified live on `94336f84`: `1 0 1 0 1 0 0 1 0 0` / `0 1 0 1 0 0 1 0 0 1`).
  2. `_b2_lr`: Fixed `+1` stack leak on non-edge DT nodes (`dup if ... drop ...` → `if ...`, consuming `is_right` on all 4 paths). Proven live before fix (`lr(1)@4: depth=1`, `lr(0)@5: depth=1`) and caught by the new Forth-token unit test `5/5` in `test_ofc_bios_v216_features.py`.
  3. [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py): Fixed `--selftest` exit code `1` after adding `nvme_disk.fth`/`ofc_nv43_probe.fth` (now requires all `EXPECTED_MODULES` present AND `suite_pass == len(suite_results)`).


