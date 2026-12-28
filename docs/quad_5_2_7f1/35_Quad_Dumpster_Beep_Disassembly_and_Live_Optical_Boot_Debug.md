# Power Mac G5 Quad (`PowerMac11,2`) — `"### Dumpster ###"` `beep` Disassembly, `PCM3052` Bare-Metal Optical S/PDIF Register Sequence & Live OF / `10.8.5` Optical Debug TX/RX Suite

**Verification Tool:** `live_session/audit_dumpster_beep_and_spdif_boot_tx.py` (`--selftest`: **4/4 groups PASS 100%**)  
**Structured Machine-Readable Summary:** `dumpster_beep_and_spdif_summary.json`  
**Companion Live Tools:**
- Windows Live Optical Receiver (`--listen [--duration N]`): `live_session/ofc_spdif_optical_modem.py`
- `5.2.7f1`-Verified Bare-Metal Open Firmware Optical TX: `captures/spdif_astro_a50_probe/ofc_spdif_of_live_tx.fth`
- Early-`rc.server` `ML-PPC 10.8.5` Optical Bootlog Sender: `captures/ml_ppc_quad_port_build/ofc_ml_optical_bootlog.py`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Complete Bare-Metal Optical S/PDIF Bring-Up Sequence Decoded from `5.2.7f1` BootROM & `AppleOnyxAudio.kext`:**  
   Cross-referencing `"### Dumpster ###"` `boot-beep` (`0xFFF18A72`), the Startup Chime (`0xFFFF1B20`, `110,208 B` PCM @ `44.1 kHz`), Entry 1's DBDMA driver (`0x80008000`, `kdmaruncmd=0x80008000`, `kdmakillcmd=0xFFFF0000`, `kstopcmd=0x70000000`), and `AppleOnyxAudio.kext`'s exact `PCM3052` (`codec@8c` = 7-bit I2C `0x46`) register init (`Reg 0x41..0x50`, specifically **`Reg 0x44 = 0x03`** S/PDIF TX enable, **`Reg 0x4D = 0x04`** digital unmute, **`Reg 0x4E = 0x01`** PCM consumer mode, **`Reg 0x4F = 0x00/0x02`** `44.1/48 kHz`, **`Reg 0x50 = 0x2B`** master clock) gives OFC the exact register recipe to transmit optical telemetry even before an OS kernel loads.
2. **Continuous Live Optical Telemetry Receiver (`--listen`) + Early-`10.8.5` `rc.server` Optical Bootlog Ready for Immediate Use:**  
   `ofc_spdif_optical_modem.py --listen --duration 120` continuously captures overlapping `48 kHz` stereo windows from Windows `IN[1]: Line (Astro A50 Game)` and prints timestamped, CRC-16/X.25-verified `OFC1` frames as the G5 Quad boots. Paired with `ofc_ml_optical_bootlog.py` (Python 2.7/3 compatible, verified 100% bit-exact in loopback) and `ofc_spdif_of_live_tx.fth` (`do-map` + `cpeek`-guarded, `<= 78` chars/line, `0` SMU/fan writes), we now have a **zero-solder, zero-kernel-mutation optical boot debugger** for `OFC-Boot`, `10.6.8`, and `ML-PPC 10.8.5`!
3. **Explicit Bare-Metal Safety Guardrails Documented (`FCR1` Read-Modify-Write & `do-map`/`cpeek`):**  
   Never blindly overwrite Shasta `FCR1` (`0x8000003C`) — it shares clock/cell enable bits with `K2` SATA, FireWire, USB, and Ethernet; always read-modify-write only the `I2S0` bits (`0x00000400`/`0x00001000`/`0x00002000`) and guard every MMIO page (`0x80000000`, `0x80008000`, `0x80010000`, `0x80018000`) with `do-map` + `cpeek`.

---

## 1. `"### Dumpster ###"` `boot-beep` (`0xFFF18A72`), Chime (`0xFFFF1B20`) & Entry 1 DBDMA Disassembly

- **`boot-beep` (`0xFFF18A72` in Bank 0 LZSS stream):** Decompresses inside `Entry 1` (`+0x61EE`) as `>dir.boot-beep` (`+0x28`) and `>dir.boot-beep-size` (`+0x2C`), pointing to the ROM Startup Chime slot at `BANK0_OFF (0x8000) + beep_off (0xE9B20)` = **`0xFFFF1B20`** (`beep_len = 0xE4C8` = `58,568 B` compressed IMA4/ADPCM).
- **Chime Header (`0xFFFF1B20`):** `[0x00000010, 0x00000001, 0x0000002C, 0x0001AE80]` -> **`110,208 B`** (`0x1AE80`) uncompressed `44.1 kHz` PCM waveform.
- **Entry 1 DBDMA Engine (`+0x30A16..+0x30CC2`):**
  - `>audio-out` / `ioctrlbaseaddress` = **`0x80008000`** (`>audio-in` = `0x80008100`)
  - Channel registers: `+0x00` `ChannelControl`, `+0x04` `ChannelStatus`, `+0x08` `CommandPtrHi`, `+0x0C` `CommandPtrLo`
  - Command constants: `kdmaruncmd = 0x80008000`, `kdmakillcmd = 0xFFFF0000`, `kstopcmd = 0x70000000`; descriptors written little-endian (`w,-le`, `l,-le`) with `OUTPUT_LAST = 0x1000`.

---

## 2. Exact `PCM3052` (`codec@8c` = 7-Bit `0x46`) Register Init Sequence (`AppleOnyxAudio.kext` `0x00002270..0x00002480`)

| I2C Reg | Value | Verified Purpose in `AppleOnyxAudio.kext` |
|---|---|---|
| `0x41` | `0x00` | `DAC_ATTEN_L` — Left DAC attenuation `0 dB` (full scale) |
| `0x42` | `0x00` | `DAC_ATTEN_R` — Right DAC attenuation `0 dB` (full scale) |
| `0x43` | RMW (`& 0xCF`) | `DAC_CONTROL` — Clear bits 4 & 5 (`andi. 0xCF`) to unmute L/R analog DAC |
| **`0x44`** | **`0x03`** | **`DAC_DEEMPH_AND_SPDIF_CTRL` — Enables DAC + Optical S/PDIF TX output** |
| `0x45` | `0x00` | `DAC_FILTER` — Default sharp roll-off |
| `0x46` | `0x04` | `OUT_PHASE` / I2S serial format |
| `0x47` | `0x01` | `ADC_CONTROL` |
| `0x48` | `0x07` | `ADC_HPF_BYPASS` / input gain |
| `0x4B` | `0x04` | `INFO_1` |
| `0x4C` | `0x00` | `INFO_2` |
| **`0x4D`** | **`0x04`** | **`INFO_3` — Digital mute control (clear bit 1 via `andi. 0xFD` to unmute S/PDIF)** |
| **`0x4E`** | **`0x01`** | **`INFO_4` — S/PDIF Channel Status (`0x01` = linear PCM consumer; `0x19` = non-PCM/AC3)** |
| **`0x4F`** | **`0x00` / `0x02`** | **`SPDIF_SR` — `0x00` = `44.1 kHz`, `0x02` = `48.0 kHz`, `0x03` = `32 kHz`, `0x04` = `88.2 kHz`, `0x06` = `96 kHz`, `0x08` = `176.4 kHz`, `0x0A` = `192 kHz`** |
| **`0x50`** | **`0x2B`** | **`PCM3052_CTRL` — Master clock & I2S slave/master framing** |

---

## 3. Exact Bare-Metal Register Sequence & Hardware Safety Boundaries

1. **Map & Guard (`do-map` + `cpeek`):** Map `0x80000000` (`mac-io`), `0x80008000` (`DBDMA TX`), `0x80010000` (`I2S-A`), and `0x80018000` (`mac-io I2C`). Abort immediately if any `cpeek` returns `false`.
2. **Shasta `FCR1` (`0x8000003C` — READ-MODIFY-WRITE ONLY):** Set `I2S0_CELL_EN` (`0x00000400`), `I2S0_CLK_EN` (`0x00001000`), `I2S0_ENABLE` (`0x00002000`), leaving all non-I2S bits untouched. *(Unsafe to overwrite blindly — shares register with `K2` I/O clocks!)*
3. **`PCM3052` over `mac-io i2c@18000` (`0x80018000`, 8-bit `0x8C` / 7-bit `0x46`):** Write `0x44=0x03`, `0x4D=0x04`, `0x4E=0x01`, `0x4F=0x00` (`44.1 kHz`), `0x50=0x2B`. *(Note: `codec-clock-mux@31` GPIO at `mac-io` `gpio@50,3b` must remain on internal clock; do not alter SMU/fan GPIOs.)*
4. **`I2S-A` (`0x80010000`):** `+0x10 SerialFormat = 0x41100000` (`44.1 kHz` I2S) or `0x41300000` (`48 kHz`), `+0x60 DataWordSizes = 0x02000200` (16-bit stereo).
5. **`DBDMA TX` (`0x80008000`):** Write `0xFFFF0000` (`kdmakillcmd`) to `+0x00`, stage 16-byte-aligned little-endian `OUTPUT_LAST` (`0x10000000 | len`) + `STOP` (`0x70000000`) descriptors, write `desc-pa` to `+0x0C`, and kick `0x80008000` (`kdmaruncmd`) to `+0x00`.

---

## 4. Live TX/RX Usage Commands

- **Windows Receiver (Astro A50 Game `IN[1]`):**
  ```powershell
  python live_session\ofc_spdif_optical_modem.py --listen --duration 120
  ```
- **ML-PPC `10.8.5` Early `rc.server` Bootlog Sender (on Mac):**
  ```bash
  python /usr/libexec/ofc_ml_optical_bootlog.py --stage RC_SERVER
  ```
- **Open Firmware `5.2.7f1` Read-Only MMIO Probe / Beacon (`ofc_spdif_of_live_tx.fth`):**
  ```forth
  ofc-audio-probe
  ```
