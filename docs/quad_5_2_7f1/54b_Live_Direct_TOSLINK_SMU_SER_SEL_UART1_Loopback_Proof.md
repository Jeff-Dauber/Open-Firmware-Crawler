# Power Mac G5 Quad (`PowerMac11,2`, `Q63`) — Direct Single-Cable Optical Loopback & `P8.1` Hardware-Reset Discovery

- **Captured:** `2026-12-21T12:51:24Z` (`task-5949`)
- **Topology:** `G5 Top Optical OUT` ---(single direct TOSLINK fiber, bypassing Astro A50)---> `G5 Lower Optical IN`
- **Machine-Readable Report:** `direct_smu_optical_loopback_report.json`
- **Live Harness:** `probe_direct_smu_optical_loopback.py` (`--selftest` PASS; dynamic `_sm_cb` + `0xFF9975D8`/`0xFF997618` XT doorbell fix)
- **Companion Baseline:** [54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md](54_Live_Dual_Optical_TOSLINK_CS8416_and_SMU_DEBUG_RXD_Proof.md)

---

## 1. Stage A — Direct Fiber Verified Live (`CS8416` `codec@24`)
- `Stage A` achieved **immediate PLL lock on attempt 1**: `reg 0x7F = 0x27` (`CS8416` rev `7`), `Pass 0` `0x0C = 0x10` (sticky cleared) -> **`Pass 1` `0x0C = 0x00` (`UNLOCK=0`, zero errors!)**.
- **Shasta `FCR1` (`0x8000003C`):** `0x5B43B71A`.

## 2. Dynamic `/smu@0` Doorbell Discovery (`5.2.7f1`)
- On `PowerMac11,2` `5.2.7f1`, `cmd`, `cmd-length`, and `cmd-data` are headerless inside `/smu@0`, and `do-cmd` / `cmd-ack?` are private package words (`find-method` returns `0`).
- Calling `3a8 4 " get-smu-data-block-record" _ob_smu $call-method drop 2 -` dynamically recovers **`cbuf = 0x1FF69000`**.
- Verified ROM XTs from `03_quad_smu_pumps_and_4way_smp.fth`: `get-smu-data-block-record = 0xFF99B478`, **`do-cmd = 0xFF9975D8`**, **`cmd-ack? = 0xFF997618`**.
- Read-only `0xEA` sanity check returned **`ack = 0xFFFFFFFF` (`TRUE`), `reply_len = 13`, `0x0D00A03B` (`"Andy"` `0x0D.00.A0`), `depth = 0`**.

---

## 3. Stage B — 3-Mode `P8.1` + `UART1` (`56,818` Baud) Optical Loopback Proof

- **SMU Baseline:** `U1MR=0x05`, `U1C0=0x18`, `U1C1=0x03`, `U1RB=0x01FF`, `P6=0x81` (`b6=0`), `PD6=0x19`, `P8=0x3E`, `PD8=0xC1`, `RAM_0484=0x0000`, `RONH_20EC=0x05`, `RONH_20F2=0x01`, `RONH_211D=0x00`.
- **Test Bytes Written to `U1TBL` (`0x03AA`):** `[0x55, 0xA5, 0x4F, 0x46, 0x43]`

| Mode | `P8.1` / `PD8.1` | `P6` (`DEBUG_RXD` `b6`) | `U1C1` | `RI` Hits | `U1RB` | Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`Mode0_DefaultBootMux`** | keep (`0x3E`/`0xC1`) | `0x81/0x89` (`b6=0`) | `0x07` (`RE=1`) | `0/5` | `0x01FF` | `ok=True` all 5 TX; **no loopback on `P6.6`** |
| **`Mode1_P8_1_HIGH`** | `_ee_set` / `_ee_set` | `0x81/0x89/0x99` (`b6=0`) | `0x07` (`RE=1`) | `0/5` | `0x01FF` | `ok=True` all 5 TX; **no loopback on `P6.6`** |
| **`Mode2_P8_1_LOW`** | **`_ee_clr` / `_ee_set`** | *(cold reset!)* | *(cold reset!)* | — | — | **Immediate hardware cold-reset straight back to `OFC-Boot v1.2` (`HERE=0xFFA44D94`, `depth=0`)!** |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Major Silicon Correction to `26_` — `P8.1 = 0` (`PD8.1 = 1`) Is an Active-LOW Hardware Reset on `PowerMac11,2` (`Q63`), NOT a Harmless Optical Mux!**
   - Clearing `P8.1` (`0xEE 0x02 0x00 0x03F0 0x02`) while `PD8.1 = 1` triggered an **instantaneous hardware cold-reset** straight back through POST into `OFC-Boot v1.2` (`HERE=0xFFA44D94`, `depth=0`), matching `"RONH"` `w_FF678` (`cmd_83_power_poll_loop`) and `"Andy"` `0xF377F` (sleep/power release of `PD8.1`). Added a `[!WARNING]` banner to [26_Quad_SMU_Embedded_SATN_v0051_vs_Live_v0068_and_TOSLINK_Debug.md](26_Quad_SMU_Embedded_SATN_v0051_vs_Live_v0068_and_TOSLINK_Debug.md) so future tools never drive `P8.1` low expecting an optical mux.
2. **Definitive Retail `Q63` Optical UART Conclusion:** With `G5 Top Optical OUT` physically looped directly into `G5 Lower Optical IN` (`CS8416` PLL locked `0x0C = 0x00`) and `U1C1.RE = 1`, neither `default` nor `P8.1 = 1` produced any `P6.6` (`DEBUG_RXD`) toggle or `UART1` RX byte (`RI = 0/10`, `U1RB = 0x01FF`). **Therefore, on retail `Q63` hardware, our proven `CoreAudio`/`PCM3052` `OFC1` BFSK optical audio link (`77.0 dB` SNR RX + `CS8416` locked two-way!) is the real zero-solder optical transport**, whereas raw `56,818`-baud SMU `UART1` does not loop across the rear audio TOSLINK jacks via `P8.1`.
3. **Bonus Tooling Discovery:** Calling private `/smu@0` XTs (`0xFF9975D8` `do-cmd`, `0xFF997618` `cmd-ack?`) with the dynamically discovered `cbuf` (`0x1FF69000`) gives `OFC-BIOS v2.x` clean, full access to all 16 `"Andy"` SMU doorbells (`0x3E..0xEE`) with zero hardcoded buffer addresses!
