# Task 61 (`WP-B`): `OFC-BIOS v2.1` Full-Width 7-Tab Shell & Interactive Device-Tree + Host `OFC-Link` Block Diagram (`PowerMac11,2 // 5.2.7f1`)

**Status:** Offline Build & Audit **100% PASS** (`exit 0`, zero live touches to `192.168.10.200`).  
**Owned Builders:**
- Task `61A-1`: `live_session/build_ofc_bios_dtmap.py` -> [`captures/ofc_bios_v2_build/ofc_bios_dtmap.fth`](../../ofc-bios/ofc_bios_dtmap.fth)
- Task `61A-2`: [`live_session/build_ofc_bios_v2_shell.py`](../../ofc-bios/build_ofc_bios_v2_shell.py) -> [`captures/ofc_bios_v2_build/ofc_bios_v2.fth`](../../ofc-bios/ofc_bios_v2.fth) + 7 `1280×800` preview PNGs (`ofc_bios_v2_tab_a.png`..`ofc_bios_v2_tab_g.png`)

---

## 1. Full-Width 7-Tab Architecture (`OFC-BIOS v2.1`)

`OFC-BIOS v2.1` transitions from the split-pane `v2.0` layout to a **full-width (`1200 px`, `_ob_cw = 0x4B0`) 7-tab BIOS Setup UI** (`_ob_tab = 0..6`, `_ob_ox = 0x28`, `_ob_oy = 0x24`, `_ob_by = 0x86`, body height `0x224 = 548 px`) while staying at **`40,191 B`** (`< 52 KB`, well below the Stage-0 `65,536 B` ceiling):

| Tab | Label | Layout & Functionality |
| :--- | :--- | :--- |
| `0` | **`[F1] System`** | **Hybrid Landing Page:** Left Interactive DT Block Diagram (`836×494`, `ofc_bios_dtmap.fth`: `dtm-draw`), Right-Top 3D Hardware Viewport (`334×234` card, `320×192` blit at `card+7, card+0x22` via `ofc-3d-draw`), Right-Bottom Selected DT Node Inspector (`334×252`, `dtm-insp`). |
| `1` | **`[F2] Boot`** | Full-width 2-column Bootpicker (`[1]` `10.5.8 hd:3`, `[2]` `10.8.5 ML-PPC hd:5`, `[3]` `10.6.8 / PCIe NVMe`, `[4]` `Dual-Display IOBootNDRV`, `[5]` `Cycle BIOS Tab`, `[6]` `Open Firmware 0 >`, `[7]` `Stock Apple ROM Telnet`). |
| `2` | **`[F3] Thermal`** | Full-width Thermal & Cooling Guard (`1.25 GHz` SCOM floor, `_b2_maxfans` air fans `#0..#5, #8`, untouched `#6/#7` Delphi LCS pumps, live 4-core SATN + 9-channel SMU RPM). |
| `3` | **`[F4] Mem/SPD`** | Full-width Memory, U4 Rank Map & SPD (`12B` `/memory@0` sum, `/options/ram-size` `0x2000000` benign `5.2.7f1` ROM default note, `[M]` hook for `ofc_bios_mem_f2.fth` + `ofc_u4_spd.fth`). |
| `4` | **`[F5] CPU/OC`** | Full-width PPC970MP SPRs (`PVR`, `PIR`, `MSR`, `SCOM 0x0AA001`) + dimmed red/amber-bordered **`[ ] Might break your computer -- Experimental OC / Vcore / Cooling [UNTESTED - LOCKED]`** (`0` hardware writes, `[C]` hook for `ofc_bios_cpu_f3.fth`). |
| `5` | **`[F6] PCIe/IO`** | Full-width U4/HT2100 PCIe slots, GeForce 6600, `0x97F00000` `IOBootNDRV`, BCM5714 Dual GbE, and `nvme_disk.fth` status. |
| `6` | **`[F7] Net/Diag`** | Full-width Net Mux (`:4242` + `:23` + `:22`), `"OFCV"` vault (`[V]`), `AAPL,OSXPanic`, Optical S/PDIF (`[O]`), with **UDP Mux Counter Fix** (`_ob_rxn + _nm_urx` / `_ob_txn + _nm_utx` resolved via `$find` so live mux traffic displays accurately instead of `0 / 0`). |

---

## 2. Interactive Device-Tree & Host `OFC-Link` Block Diagram (`ofc_bios_dtmap.fth`)

- **Filename & Size:** `ofc_bios_dtmap.fth` (`Str31` len `18`, `160` lines, `1,346` tokens, `7,846 B`, `max_line = 75 <= 78`, strict LF, `0` errors under `ForthStateCompilerAuditor(QUAD_WORDS_TXT)`, `0` hardware writes).
- **Exact Public Interface:** `dtm-sel` (`value`, `0..9`), `dtm-init ( -- )`, `dtm-draw ( -- )`, `dtm-insp ( -- )`, `dtm-nav ( dir -- )`; all internal words strictly prefixed `_dtm_*` (`0` cross-file collisions).
- **10 Live Hardware + Mission Control Nodes:** `[0] CPU Module A`, `[1] CPU Module B`, `[2] U4 Kodiak NB`, `[3] DDR2 Array`, `[4] Primary GPU`, `[5] HT2100+Shasta`, `[6] SATA + S/PDIF`, `[7] SMU M16C LCS`, `[8] GbE NIC .200` (probed via `" enet"` alias with fallback to real Quad `bcom5714` path `/ht@0,f2000000/pci@1/bcom5714@4`), and `[9] Host .100` (`OFC-Link` Mission Control).
- **Live Bus Traces & Dual-Rail GbE Animation:** Draws orthogonal `API0/API1`, `128b DDR2`, `PCIe x16`, `HT x16`, and `I2C/DB` traces plus the dual-rail `[8] ==> [9]` link (`:4242 UDP` + `:23 TELNET`) with animated packet-pulse chevron (`>>>`), while `dtm-insp` queries live `get-package-property` (`name`, `device_type`, `compatible`) and live telemetry (`SATN` temps, RAM MB, connected Host IP `_nm_rip`, and `:4242`/`:23` counters).

---

## 3. Preserved Safety, Lifecycle & Scoped Hotkey Invariants

1. **Sequential Non-Reentrant `_v12_eval` Loads:** `ob-main` loads `ofc_net_mux.fth`, `ofc_bios_3d.fth`, and `ofc_bios_dtmap.fth` sequentially (never nested) and binds all module words via `$find` so the shell degrades gracefully if any module is absent.
2. **Cooling & Teardown Safety:** Preserves `_b2_maxfans` (`: _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;`, air fans `#0..#5, #8` ONLY, never `#6/#7` pumps, never `close-dev` on `/smu@0`), preserves `_b2_net_poll` (`_ob_rxms` refresh), and ALWAYS calls `ofc-3d-free` via `_b2_teardown` before `mac-boot` / `quit`.
3. **Idle-Gated 3D Tick (`_b2_3d_tick`):** Fires `ofc-3d-step` + `ofc-3d-draw` at `128 ms` (`0x80`) cadence on Tab `0` ONLY when `get-msecs _ob_rxms - c8 >` (`> 200 ms` idle since last UDP/TCP packet) so `read_range` VRAM captures never tear or stall.
4. **Strictly Scoped Hotkeys (`_b2_sc_boot`):** Number keys `[1..4, 6, 7]` ONLY trigger `_ob_go` on Tab `1` (`[F2] Boot`); `[Tab]`/`[5]` cycles `0..6`; `[B]` jumps to Tab `1`; `[G]` cycles the 3D Mac on Tab `0`; `[Enter]` jumps Tab `0` -> Tab `1` and boots `_ob_sel` on Tab `1`; Arrows/`j`/`k` navigate DT nodes on Tab `0` and boot cards on Tab `1`.

---

## Project-Goal Significance & High-Impact Takeaways

- **True Interactive Hardware Topology Landing Page Inside Open Firmware:** Combining live Open Firmware Device-Tree inspection (`ofc_bios_dtmap.fth`), the 3D Power Mac G5 viewport (`ofc_bios_3d.fth`), and the dual-rail `192.168.10.200 ==> 192.168.10.100` `OFC-Link` + `Telnet` telemetry link on Tab `0` turns `OFC-BIOS v2.1` into a full-screen workstation firmware console while keeping `ofc_bios_v2.fth` compact at `40,191 B` (`< 52 KB`).
- **Zero Accidental Boots & Zero VRAM Capture Contention:** Scoping `[1..4, 6, 7]` strictly to Tab `1` (`_b2_sc_boot`) eliminates accidental OS boots while navigating the DT map, and gating the 3D animation tick behind `> 200 ms` network idle (`_ob_rxms`) preserves full-speed lossless `UDP :4242` VRAM streaming.
