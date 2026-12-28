# `OFC-BIOS v2.1` (`WP-A` / Task `60A`) — Parametric Multi-Mac 3D Wireframe Engine (`ofc_bios_3d.fth`)

**Builder & Software Rasterizer:** `live_session/build_ofc_bios_3d_engine.py` (`--selftest`: **exit `0`**, `0` Forth auditor errors, `14/14` contract & safety gates PASS, `6/6` preview PNGs rendered)  
**Generated Forth Engine:** [`captures/ofc_bios_v2_build/ofc_bios_3d.fth`](../../ofc-bios/ofc_bios_3d.fth) (`7,364 B` / `8,192 B` budget, `219` lines, max `68` chars/line, `1,283` tokens, `Str31` len `15`, strict LF + pure ASCII)  
**Audit Report:** `captures/ofc_bios_v2_build/ofc_bios_3d_audit.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Zero-Mesh, `< 7.4 KB` Pure-Forth 3D Engine Covering 6 Classic PowerPC Macs:**  
   `ofc_bios_3d.fth` packs a complete fixed-point 3D rotation/projection pipeline, clipped `320×192` integer Bresenham line rasterizer, DT auto-detector, and 6 distinct parametric Mac silhouettes (`PM G5 Quad`, `PM G5 Tower`, `iMac G5`, `Xserve G5 1U`, `Mac mini G4`, `PM G4 MDD`) into **`7,364 B`** (`89.9%` of the `8 KB` cap) with **zero external mesh binaries**, **zero hardware writes**, and **`0` `ForthStateCompilerAuditor` errors**.
2. **Live Telemetry-Coupled 3D Visualization Without Hard Shell Coupling:**  
   Using FirmWorks Open Firmware `$find`, `ofc-3d-draw` dynamically reads `_ta0` / `_tb0` (live CPU A & CPU B die temperatures) to color the Quad's internal dual LCS blocks (`< 65°C` emerald `0xE6`, `65..82°C` amber `0xE7`, `>= 83°C` crimson `0xE8`) and reads `_ob_rxn` + `_nm_urx` to illuminate the rear GbE link vector (`0xE6` emerald when active, `0xE5` cyan when idle) — while falling back cleanly when loaded standalone!
3. **Single-Blit `draw-rectangle` Performance & Strict `_3d_*` Namespace Isolation:**  
   All rendering happens inside a single `0xF000`-byte (`61,440 B`) `alloc-mem`'d 8-bpp CLUT backbuffer (`_3d_buf`, freed cleanly by `ofc-3d-free` during `_ob_teardown`) and blits to `stdout @` in **one** `" draw-rectangle"` call (guarded by `stdout @ if`), eliminating flicker on `NVDA,Display-B`. All `55` internal words/values/tables live strictly under `_3d_*` alongside the `5` frozen public API words (`60` total definitions, `0` cross-module collisions).
4. **Pixel-Exact Python Software Rasterizer Shared With `WP-2`:**  
   `build_ofc_bios_3d_engine.py` mirrors the exact 64-entry biased sine LUT, truncating signed division, `22.5°` pitch (`cos=117, sin=49`), perspective divide (`d = max(64, 260 + zp)`, `f = 220`), and Bresenham line algorithm, rendering all 6 `320×192` CLUT preview PNGs (`preview_3d_profile_0..5.png`) and exporting `render_profile_clut()` for `WP-2` shell preview embedding.

---

## 1. Frozen Cross-Module Public Interface & Audit Summary

### Public Contract Words (`ofc_bios_3d.fth`)
| Word | Stack Effect | Behavior |
|---|---|---|
| `ofc-3d-init` | `( -- )` | Allocates `0xF000` (`320×192`) offscreen 8-bpp backbuffer if `0`; auto-detects Mac profile from `/` `" model"`, `/cpus` child count, and `pvr@`; initializes `AUTO` mode (`-1`) and yaw `8` (`45°` 3/4 view). |
| `ofc-3d-step` | `( -- )` | Increments `_3d_yaw` modulo `64` (`0..63`). |
| `ofc-3d-next-mac` | `( -- )` | Cycles `_3d_mode` (`AUTO (-1) -> 0 -> 1 -> 2 -> 3 -> 4 -> 5 -> AUTO`) and updates `_3d_prof`. |
| `ofc-3d-draw` | `( x y -- )` | Clears `_3d_buf` to `0xED`, draws border + ground grid + active parametric 3D wireframe (with live `$find` CPU temp & GbE link colors), and blits in 1 `" draw-rectangle" stdout @ $call-method` call (guarded `stdout @ if`). |
| `ofc-3d-free` | `( -- )` | Frees `0xF000` backbuffer via `free-mem` if non-zero and resets `_3d_buf` to `0`. |

### Delivered Files, Sizes & Hashes
- **`captures/ofc_bios_v2_build/ofc_bios_3d.fth`:** `7,364 B` (`219` lines, max `68` chars/line, `1,283` tokens, `0` errors, `0` unknown/hidden words, `14/14` safety/contract gates PASS)  
  `sha256 = e90539b09c5c16d835810c40139094acdd438b3911aa7381187c5c5b83e9ed20`
- **Preview PNGs (`320×192`, `ofc_boot_stage1.PAL_RGB`):**
  - `preview_3d_profile_0.png` (`PowerMac11,2 G5 Quad`): `2,251 B`
  - `preview_3d_profile_1.png` (`PowerMac7/9 G5 Tower`): `2,051 B`
  - `preview_3d_profile_2.png` (`PowerMac12,1 iMac G5`): `1,627 B`
  - `preview_3d_profile_3.png` (`RackMac3,1 Xserve G5 1U`): `1,738 B`
  - `preview_3d_profile_4.png` (`PowerMac10,1 Mac mini G4`): `1,465 B`
  - `preview_3d_profile_5.png` (`PowerMac3,6 PM G4 MDD`): `1,817 B`

---

## 2. Fixed-Point Math & Auto-Detection Design

1. **64-Entry Biased Sine LUT (`_3d_stbl`):** Stores `round(127 * sin(2*pi*i/64)) + 128` as 64 unsigned bytes (`c,`), avoiding endianness or 16-bit sign-extension overhead (`_3d_sin`: `3f and _3d_stbl + c@ 80 -`; `_3d_cos`: `10 + _3d_sin`).
2. **Projection (`_3d_proj`):** Y-axis yaw rotation by `_3d_yaw`, followed by fixed `22.5°` X-axis pitch (`cos = 0x75 (117)`, `sin = 0x31 (49)`), perspective denominator `d = max(64, 260 + zp)`, focal length `220` (`0xDC`), screen center `(160, 96)`.
3. **Model Auto-Detection (`_3d_detect`):** Matches `/` `" model"` via `search` against `PowerMac11,2` (`0`), `PowerMac12,`/`PowerMac8,` (`2`), `RackMac3,` (`3`), `PowerMac10,` (`4`), `PowerMac3,` (`5`), `PowerMac7,`/`PowerMac9,` (`1`), falling back to `pvr@ 10 rshift` (`0x39/0x3C/0x44/0x45` = PPC970 family + `/cpus` child count `>= 4` -> `0`, else `1`; non-PPC970 -> `5`).
