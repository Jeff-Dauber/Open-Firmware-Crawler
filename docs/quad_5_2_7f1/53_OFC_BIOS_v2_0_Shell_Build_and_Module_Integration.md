# Task 53: `OFC-BIOS v2.0` 6-Screen Setup Shell Build & Module Integration (`PowerMac11,2 // 5.2.7f1`)

**Status:** 100% offline `--selftest` verified (`exit 0`, `0` compiler/audit errors, strict LF, zero live reboots).  
**Builder:** [`live_session/build_ofc_bios_v2_shell.py`](../../ofc-bios/build_ofc_bios_v2_shell.py)  
**Built Forth Payload:** [`captures/ofc_bios_v2_build/ofc_bios_v2.fth`](../../ofc-bios/ofc_bios_v2.fth) (`566` lines, `6,521` tokens, `max_line = 78 <= 78`, strict LF)  
**Preview PNG:** `captures/ofc_bios_v2_build/ofc_bios_v2_preview_1280x800.png`

---

## 1. Evolution from `OFC-Boot v1.2` to `OFC-BIOS v2.0`

`OFC-BIOS v2.0` promotes the verified live-tested `OFC-Boot v1.2` boot manager (`PCR=0x80035469`, `_v12mb=512 MB`, `depth=0`) into a **6-screen CMOS-style Setup Utility** running on the native `1280×800` GeForce 6600 CLUT framebuffer while preserving every hardware-safety and performance invariant:

| Screen | Tab Label | Contents & Live Integration |
| :--- | :--- | :--- |
| `0` | **`[F1] Main`** | `OFC-BIOS v2.0` (`PowerMac11,2 // 5.2.7f1`) summary: `/memory@0` RAM total (`_v12mb`), `1.25 GHz` SCOM cool-floor check (`0x80035469`), `boot-device`, `boot-command`, boot targets, and cooperative UDP `:4242` status. |
| `1` | **`[F2] Mem`** | `/memory@0` 12-byte (`#address-cells=2, #size-cells=1`) `2..4 GB` PCI-hole-aware sum, actual `/options/ram-size` string display (**annotating `0x2000000` as `5.2.7f1 ROM DEF - OK, NOT OS CAP`** per Task `51_`), and `[M]` hotkey lazy-loader (`_b2_ld_mem`) for `hd:3,\ofc_bios_mem_f2.fth` + `hd:3,\ofc_u4_spd.fth`. |
| `2` | **`[F3] CPU`** | Live 4-core SATN die thermals/Vcore/Idd + read-only Delphi LCS pump & fan telemetry (`_ob_draw_ta`). |
| `3` | **`[F4] PCIe`** | Live U4 + HT2100 PCIe slot fabric, U4 apertures, Broadcom BCM5714 Dual GbE (`_ob_draw_tb`), and `nvme_disk.fth` / `nvme:` boot hook. |
| `4` | **`[F5] Diag`** | `OFC-Link` UDP `:4242` RX/TX counters, `HERE`, uptime `ms`, `AAPL,OSXPanic` NVRAM crash-log display, and `[O]` hotkey Shasta Optical S/PDIF probe (`ofc_spdif_of_live_tx.fth`). |
| `5` | **`[F10] Save`** | Zero-mutation Save & Boot summary (`[1]` `hd:3` `10.5.8` default, `[2]` `hd:5` `10.8.5 ML-PPC`, `[3]` `hd:7` / `nvme:`, `[4]` Dual Display `0x97F00000`, `[6]` `0 >` console). |

---

## 2. Compiler & Safety Invariants Verified by `--selftest`

1. **Whole-File `ForthStateCompilerAuditor` (`0` errors):** Every one of the `6,521` tokens across `566` lines is validated against the live `PowerMac11,2` `5.2.7f1` Open Firmware vocabulary with full `STATE` (`0` / `-1`) and control-flow nesting verification.
2. **Strict Formatting:** Pure flat colon definitions, strict LF (`\n`, zero `\r`), `max_line = 78 <= 78`.
3. **Zero Interpret-Mode `[']`:** Explicitly verified by `_assert_no_interpret_bracket_tick()` so compile-only `[']` never appears at `STATE = 0` (eliminating the Task `51_` trap permanently).
4. **Hardware Safety:** Zero `setfanspeedbyid` calls, zero `close-dev` on `/smu@0`, round-robin 1-fan-per-250ms read-only SMU polling (`_v12_rrfan`), and zero unintended NVRAM writes.

---

## Project-Goal Significance & High-Impact Takeaways

- **Modular BIOS Foundation Without Flash Wear:** Hosting the `OFC-BIOS v2.0` 6-screen shell on `SSD` (`hd:3,\ofc_bios_v2.fth`) with lazy `_v12_eval` module hooks (`ofc_bios_mem_f2.fth`, `ofc_u4_spd.fth`, `nvme_disk.fth`, `ofc_xnu_bridge.fth`, `ofc_spdif_of_live_tx.fth`) lets independent worker modules plug straight into `[F2]`..`[F5]` without touching NOR flash or breaking `OFC-Link` UDP `:4242`.
- **Accurate Memory Reporting Ready for `4.5 GB` DDR2:** Combining the verified 12-byte `/memory@0` parser with explicit `/options/ram-size` `0x2000000` ROM-default recognition prevents false-positive RAM-cap alarms during both `512 MB` and `4,608 MB` bring-up.
