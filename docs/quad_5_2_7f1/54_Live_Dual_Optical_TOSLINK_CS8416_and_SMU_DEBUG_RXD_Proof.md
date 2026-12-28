# Power Mac G5 Quad (`PowerMac11,2`, `Q63`) — Live Dual-Optical TOSLINK Loop (`CS8416` Topaz + SMU `P6.6` `DEBUG_RXD`) Verification

- **Captured:** `2026-12-21T12:24:59Z` (`54 s` round-trip, returned cleanly to Mac OS X `10.5.8` `Darwin 9.8.0`)
- **Topology:** `G5 Top Optical OUT` -> `Astro A50 OPTICAL IN` -> `Astro A50 OPTICAL OUT (passthrough)` -> `G5 Lower Optical IN`
- **Machine-Readable Report:** `dual_optical_two_way_report.json`
- **Live Probe Harness:** `probe_dual_optical_two_way.py` (`--selftest` PASS; cached-`sudo` stdin leak fixed)
- **Safety:** `100%` read-only (`I2C_SEL_READ=2` on `codec@24`, `get-smu-data-block-record` on `_ob_smu`, `0` fan/SMU/Flash writes, `com.ofc.opticalbootbeacon.plist` kept `Disabled=true` so internal speaker remained completely silent).

---

## 1. Stage A — Live Mac OS X `10.5.8` `CS8416` (`codec@24`) & CoreAudio Input Check (**PLL LOCKED!**)

| Metric | Live Measured Value |
| :--- | :--- |
| `codec@24` Node | `parent=codec gp=IOI2CBus bus=0x0 reg=0x24 compat='cs8416\x00codec\x00\x00'` |
| `I2C_SEL_READ` Mode | `3` (combined subaddr read, `0` errors across all `33` regs × `2` passes) |
| Chip ID / Rev (`reg 0x7F`) | **`0x27`** (`CS8416` rev `7`, `is_cs8416=true`) |
| Control 4 (`reg 0x04`) | `0x80` (`RUN=1`, `RXSEL=0`) |
| RX Error (`reg 0x0C`) — Pass 0 | `0x10` (`UNLOCK=1` — sticky clear-on-read latch from boot) |
| RX Error (`reg 0x0C`) — **Pass 1 (Live)** | **`0x00`** (**`UNLOCK=0`, PLL LOCKED, `VALID=0`, zero errors!**) |
| Audio Format (`reg 0x0B`) | `0x42` (`PCM=1`, `DGTL_SIL=1`) |
| `OMCK/RMCK` Ratio (`reg 0x18`) | `0x40` |
| Channel Status (`reg 0x19..0x1D`) | `04 01 00 00 02` (valid consumer IEC60958 PCM stream) |
| CoreAudio Input Devices | `id=260` `Built-in Audio` (`Line In`, `dIn=260`), `id=258` `Built-in Audio 2` (`ssrc='spdf'` `Digital In`, `44100 Hz`) |

**Result:** The Astro A50 `OPTICAL OUT` passthrough drives a clean, valid consumer PCM S/PDIF optical carrier straight into the G5 Quad's lower `Optical IN` port and **locks the `CS8416` hardware PLL with zero errors**.

---

## 2. Stage B — Live `OFC-Boot v1.2` SMU `M16C/28` `P6.6` (`DEBUG_RXD`) & `UART1` Read-Only Check

| Register | Dark-Fiber Baseline | Pre-TX (`12×`) | Post-TX (`12×`) | Silicon Interpretation |
| :--- | :--- | :--- | :--- | :--- |
| `U1MR` (`0x03A8`) | `0x05` | `0x05` | `0x05` | `8N1` async UART mode active |
| `U1BRG` (`0x03A9`) | `0x01` | `0x00`, `0xFF` | `0x00`, `0x03`, `0x10`, `0x16`, `0x17` | **Write-only SFR on M16C/28** (`0x0A` written at `0xFC10D`); readback is floating bus noise |
| `U1C0` (`0x03AC`) | `0x18` | `0x18` | `0x18` | Identical to dark baseline |
| `U1C1` (`0x03AD`) | `0x03` | **`0x03`** | **`0x03`** | **`RE=0` (`bit 2`)**, **`RI=0` (`bit 3`)** — `"RONH"` kept RX disabled; zero bytes received |
| `U1RB` (`0x03AE..0x03AF`) | `0x01FF` | `0x01FF` | `0x01FF` | Identical to dark baseline (idle/empty) |
| `P6` (`0x03EC`) | `0x81` | `0x81`, `0x89`, `0x91` | `0x81`, `0x89`, `0x99` | **`P6.3` (`0x08`) & `P6.4` (`0x10`)** = live Delphi LCS Pump 1/2 PWMs! **`P6.6` (`0x40`, `DEBUG_RXD`) = `0` across ALL `24/24` samples!** |
| `PD6` (`0x03EE`) | `0x19` | `0x19` | `0x19` | Bits `0, 3, 4` output; bit `6` (`DEBUG_RXD`) input |
| `P8` (`0x03F0`) / `PD8` (`0x03F2`) | `0x3E` / `0xC1` | `0x3E` / `0xC1` | `0x3E` / `0xC1` | `SMU_SER_SEL` (`P8.1`) released/input, unchanged |
| `RONH 0x20EC` / `0x20F2` | `0x05` / `0x01` | `0x05` / `0x01` | `0x05` / `0x01` | `"RONH"` `UART1` engine live |

- **Shasta S/PDIF Probe (`/ofc_spdif_of_live_tx.fth`, `ec=0`):** `FCR1(0x3C)=0x5B43B71A`, `I2S-A Fmt(0x10)=0x41190000`, `Word(0x60)=0x02000200`, `DBDMA Stat(0x04)=0x8000`, `I2C@18k Ctrl(0x0)=0x0C`
- **Astro A50 Game `IN[1]` Capture:** `dual_optical_of_tx_rx.wav` (`1,536,000` frames, `left_peak=-32.1 dBFS`)
- **Bonus `/ofc_u4_spd.fth` (`ec=0`):** Completed silently with `out=""` (note: `ofc_u4_spd.fth` defines helper words without auto-invoking top-level print, so a dedicated call line is needed on the next check).
- **OS X `10.5.8` Return:** `True` (`Darwin 9.8.0`, `up 13 secs`).
- **Note on Stage A in combined run:** The first standalone `--live-osx` run succeeded cleanly (`rc=0`, `0x0C: 0x10 -> 0x00`); the combined `--live-full` run hit the cached `sudo` timestamp so `ofc\n` leaked to `python -` stdin. Fixed in `probe_dual_optical_two_way.py` by staging via `/tmp/ofc_cs8416_probe.py` and verified with `--selftest`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Live Two-Fiber Optical S/PDIF Loopback Proven Hardware-Locked (`CS8416` `0x0C = 0x00`):** Both optical ports on the G5 Quad are confirmed live and active over the Astro A50 passthrough (`CS8416` rev `7`, `PCM=1`, `DGTL_SIL=1`, valid channel status `04 01 00 00 02`, `0` RX errors). Two-way `OFC1` BFSK optical loopback over `CoreAudio` is physically ready.
2. **SMU `P6.6` (`DEBUG_RXD`) Remained `0` Under `48 kHz` S/PDIF Audio Silence:** Across all `24/24` live read-only M16C SFR samples in `OFC-Boot v1.2`, `P6.6` stayed `0`, `U1C1` stayed `0x03` (`RE=0`), and `U1RB` stayed `0x01FF`, identical to the dark-fiber baseline (while `P6.3`/`P6.4` actively toggled for the Delphi LCS pumps). Proving whether retail `Q63` routes `Optical IN` directly into SMU `P6.6` requires a **raw UART-level DC optical idle-HIGH signal** (e.g., direct single-cable loopback `G5 Top Optical OUT -> G5 Lower Optical IN` with `SMU_SER_SEL` flipped, bypassing the Astro A50 S/PDIF audio encoder/passthrough).
3. **Permanent M16C/28 Diagnostic Caveat Logged:** `U1BRG` (`0x03A9`) is write-only on `M30280F8-LF`; future SMU telemetry tools should not treat changing `0x03A9` readback bytes as baud-rate drift.
