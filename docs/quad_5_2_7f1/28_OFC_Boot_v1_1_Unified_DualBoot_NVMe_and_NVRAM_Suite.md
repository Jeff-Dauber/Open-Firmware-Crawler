# 28 — `OFC-Boot v1.1` Unified Virtual BootROM, Triple-Boot (`10.5.8` / `10.6.8 SLPPC` / `NVMe & XNU Lab`), & Dual-Mode NVRAM/SSD Installer Suite

*Authored by 2nd Worker (`5bc72262-3fe7-4de5-a139-c2d8d2c630c5`, Gemini Neon Medium) — Offline-built & `100%` `--selftest`-verified against `PowerMac11,2` (`5.2.7f1`) visible Forth dictionary, `protected-here` RW-heap rules, and real `quad_of_ram.bin` `default-font`.*

*Tooling & Artifacts:*
- **Unified v1.1 Generator, Auditor & Dual-Mode Installer:** `ofc_boot_v1_1_unified.py` (`--selftest` exit code `0`)
- **Build Outputs (`captures\ofc_boot_v1_1_build\`):**
  - Unified Stage-1 Virtual BootROM Forth: `ofc_boot_v1_1.fth` (`461` lines, `5,743` tokens, `max_line=78 <= 78`, `0` faults)
  - Stage-0 SSD Mode Dry-Run (`362 B`): `installer_stage0_ssd_dryrun.txt`
  - Zero-Disk NVRAM Mini Mode Dry-Run (`2,008 B`): `installer_nvram_mini_dryrun.txt`
  - `1280×800` ROM-Font Preview PNG: `ofc_boot_v1_1_preview_1280x800.png` (`16,093 B`)
  - Machine-Readable Summary JSON: `ofc_boot_v1_1_summary.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Single Unified Bootloader Brings Together All 4 Core OFC Pillars Without Touching Motherboard Flash:** `OFC-Boot v1.1` merges `OFC-Boot v1.0`'s live-proven `1280×800` 3-tab silicon HUD (`SATN`+`SMU`+`HT2100`+`PPC970MP` + cooperative `OFC-Link :4242`), Task `14_`'s bootable PCIe M.2 NVMe 1.4 driver (`nvme_disk.fth`), Task `25_`'s `OFC-XNU-Bridge` (`ofc_xnu_bridge.fth` with `AAPL,debug-scc` + `IOBootNDRV` + triple-boot), and zero-disk `OFC-Boot-Mini` (`2,008 B`) into **one cohesive, zero-brick OpenCore-style PPC boot suite**.
2. **`protected-here`-Safe Dynamic Module Loading (`_v11_eval`) Makes `OFC-Boot` Extensible on Live G5 Hardware:** Every external `.fth` module (`nvme_disk.fth`, `ofc_xnu_bridge.fth`) is loaded strictly into a dedicated `10000 alloc-mem` (`64 KB`) RW heap buffer, evaluated inside `catch`, and freed via `10000 free-mem` — completely avoiding the `protected-here` (`0xFF84D3E0`) RO-page `0x300` DSI trap we uncovered during `OFC-Boot v1.0` bring-up, while built-in inline fallbacks (`_v11_scc`, `_v11_args`, `_v11_nv_al`) guarantee `[2]` (`10.6.8 SLPPC`) and `[3]` (`NVMe / XNU Lab`) never break even if optional `.fth` modules are absent!
3. **Dual-Mode Installer (`--mode stage0-ssd` vs `--mode nvram-mini`) Covers Both Daily-Driver and Zero-Drive Recovery:** Operators can choose between **`stage0-ssd` (`362 B` `nvramrc`)** for the full `1280×800` 3-tab silicon UI + NVMe + triple-boot on `INTEL SSDSC2KB019T7`, OR **`nvram-mini` (`2,008 B <= 2,010 B` in stock `2,052 B` CHRP `common` NVRAM)** for 100% zero-disk boot picking, `1.25 GHz` thermal safety, and `OFC-Link :4242` recovery even with no drives installed.

---

## 1. Unified `OFC-Boot v1.1` Interactive Boot Menu & Dispatch

| Key | Menu Option | Action & Hook Path | Fallback Safety |
| :-: | :--- | :--- | :--- |
| **`[1]`** | **Mac OS X `10.5.8` Leopard** *(AUTO)* | `_ob_teardown mac-boot` (`hd:3,\\:tbxi`, stock reference) | Restores CLUT `0xE0..0xEF`, closes `enet`, frees heap |
| **`[2]`** | **Mac OS X `10.6.8` SLPPC (`XNU-Bridge`)** | `_v11_ld_xnu` (`hd:3,\ofc_xnu_bridge.fth` via `alloc-mem`) -> `AAPL,debug-scc` + `-v` -> `hd:5,\System\Library\CoreServices\BootX` | Wrapped in `catch` -> falls back to `mac-boot` on missing `disk0s5` |
| **`[3]`** | **PCIe NVMe / Custom `XNU` Lab** | `_v11_ld_nvme` (`hd:3,\nvme_disk.fth`) + `_v11_ld_xnu` + `/aliases` `"nvme"` + `-v debug=0x14e serial=3` -> `hd:7` / `nvme` | Wrapped in `catch` -> falls back to `mac-boot` cleanly |
| **`[4]`** | **Mac OS X + Stage-1 Dual Display** | `_ob_dual` (`1024×768` `IOBootNDRV` @ `0x97F00000`) -> `_ob_teardown mac-boot` | Proven live in Quartz `WindowServer` on `PowerMac11,2` |
| **`[5]`** | **Cycle Silicon Inspector Tab** | Cycles `THERMAL/LCS` / `PCIe/HT` / `PPC970MP` right-hand live HUD (`TAB` or `5`) | Pauses countdown timer |
| **`[6]`** | **Open Firmware `0 >` Console** | `_ob_teardown` -> prints `[OFC-Boot v1.1] 0 > ready.` -> `quit` | Cleanly skips trailing `mac-boot` |

---

## 2. Verification & `--selftest` Audit Results

| Verification Check | Result | Measured Metrics |
| :--- | :---: | :--- |
| **Quad `5.2.7f1` Visible Dictionary Audit** | **PASS** | `461` lines, `5,743` tokens, `max_line=78 <= 78`, **`0` unknown**, **`0` hidden-only**, **`0` fan/SMU violations** |
| **`protected-here` & Stack-Neutrality Proof** | **PASS** | `10000 alloc-mem` / `10000 free-mem` balanced (`heap_leaked=0`), **`5/5` `_v11_eval` scenarios** (`missing_file`, `load_zero`, `load_neg`, `eval_throw`, `eval_ok`) exit at `ds=[]`, `rs=[]` |
| **Dual-Mode Installer Dry-Runs** | **PASS** | `stage0-ssd`: `362 B <= 400 B` (`1,690 B` free margin); `nvram-mini`: `2,008 B <= 2,010 B` (`44 B` free margin in stock `common`) |
| **Integrated Module Cross-Check** | **PASS** | `nvme_disk.fth` (`6,076 B`) & `ofc_xnu_bridge.fth` (`1,586 B`) verified on disk |
| **ROM-Font `1280×800` Preview PNG** | **PASS** | `ofc_boot_v1_1_preview_1280x800.png` (`16,093 B`) |
