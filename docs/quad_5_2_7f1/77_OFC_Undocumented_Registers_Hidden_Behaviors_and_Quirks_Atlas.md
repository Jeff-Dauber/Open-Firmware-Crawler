# 77 — `OFC` Undocumented Registers, Hidden Behaviors & Quirks Atlas (`PowerMac11,2` / `5.2.7f1` / `ML-PPC 10.8.5`)

> **Scope & Hygiene:** Consolidates verified undocumented registers, hidden behaviors, silent ROM traps, and hardware/OS quirks ("secrets" in the hardware/reverse-engineering sense) uncovered across all 3 `OFC` workers. **Zero credentials, SSH keys, tokens, or private SSIDs are included.**

---

## Project-Goal Significance & High-Impact Takeaways

- **Single Canonical Field Manual for All `OFC` Subsystems:** Replaces scattered per-dossier discoveries with one indexed atlas spanning BootROM `5.2.7f1`/`5.2.6f1`, `U4` (`CPC945`) + DDR2, `SMU`/`SATN`/Optical `S/PDIF`, PCIe/`HT2100`/`BCM5714`/`LSI7104EP-LC`, and `XNU`/`BootX`/`ML-PPC 10.8.5`/`reroute`.
- **Prevents High-Cost Repeat Traps Across Hardware & Software Bring-Up:** Directly flags hard-fault ranges (`0xF9000000..0xF93FFFFF`, `SCOM 0x000F00`), silent ROM defaults (`/options/ram-size = 0x2000000`, `usb-hid-class` `F1..F12` drop, `$boot` clearing `bootargs`), `BootX` dual-path argument resolution, `OSKext::unload()` dangling `OSMetaClass`, and `SMU`/`SATN` safety clamps so future sessions operate from verified silicon ground truth.

---

## 1. BootROM `5.2.7f1` / `5.2.6f1` & `"### Dumpster ###"`

| Discovery / Register | Location / Behavior | Practical Impact & Mitigation |
| :--- | :--- | :--- |
| **`0xFFF03F0C & 0x80` SMU vs PMU Branch** | Early BootROM hardware-type mask selecting the **SMU** (`PowerMac11,2` / `12,1`) vs legacy **PMU** init path. | Critical landmark when diffing `5.2.7f1` vs `5.2.6f1` startup code and avoiding PMU assumptions on SMU Macs. |
| **`0xFD` Parcel Header & `aapl,debug-enet`** | BootROM parcel framing uses `0xFD` headers; `aapl,debug-enet` unlocks early Ethernet debug instrumentation. | Enables low-level bring-up tracing before full Open Firmware packages initialize. |
| **`3-Beep` Fault Branches** | Hardcoded RAM-failure beep dispatchers at `0xFFF0B9D4`, `0xFFF0B9E0`, and `0xFFF15518`. | Pinpoints exact early-POST abort conditions when diagnosing non-booting DDR2 DIMM pairs. |
| **`/options/ram-size = 0x2000000` Auto-Repopulation** | Built-in `5.2.7f1` `/options` variable defaulting to `32 MB` OF heap (**not** an OS X RAM cap; OS X `hw.memsize` sees full RAM). | Running `sudo nvram -d ram-size` only removes it temporarily — `5.2.7f1` re-populates `0x2000000` on the next cold boot. `OFC-BIOS v2.1.x` annotates it as benign ROM default. |
| **`usb-hid-class` Drops `F1..F12` (`0x3A..0x45` -> `0x00`)** | Apple `5.2.7f1` `/packages/usb-hid-class` (`key-map-lc` @ `0xFF8C8BE0`) zeroes function keys before they reach the ASCII `key` queue. | Poll the 32-byte big-endian `get-key-map` HID bitmap (`byte[7]` `0x20..0x01` = `F1..F6`, `byte[8]` `0x80` = `F7`) strictly when `key? 0=` with a rising-edge latch (`_b2_lfk`). |
| **Interpret-Mode `[']` Trap** | IEEE-1275 `[']` is compile-only; calling it at `STATE = 0` (e.g., over UDP `OP_EVAL`) aborts silently and leaves `1` stray stack item. | Always call words directly inside `catch` or use `'` / `$find` at `STATE = 0`. Verified via `ForthStateCompilerAuditor`. |
| **`protected-here`** | Internal BootROM dictionary boundary marker protecting core Forth structures from accidental overwrite. | Must be respected when allocating or relocating resident `OFC-BIOS` words in RAM/flash caves. |

---

## 2. `U4` (`CPC945`) & DDR2 Memory

| Discovery / Register | Location / Behavior | Practical Impact & Mitigation |
| :--- | :--- | :--- |
| **`8 × 12-Byte (0x0C)` `/memory@0` `reg` Tuples** | Root `/` uses `#address-cells = 2, #size-cells = 1` -> `96 B` `reg` property is `8 × 12 B`, **not** `16 B`. | Parsing 4 `decode-int` cells per tuple corrupts the Forth stack and miscounts RAM across the `2..4 GB` PCI hole. Fixed in `_v12_ram`. |
| **SPD `byte[9]`-Only Speed Selection** | `5.2.7f1` DDR2 training inspects only SPD `byte[9]` (min cycle time) for frequency selection. | Critical when diagnosing mismatched/third-party DDR2 DIMMs (`EDGE` / `PC2-5300` vs `PC2-4200`). |
| **SPD `byte[12] & 0x0F` Refresh/Density Mask** | Refresh-rate / self-refresh bitfield parsed with `& 0x0F`. | Ensures accurate SPD validation and safe `ofc_u4_spd.fth` diagnostics. |
| **`PRAM[12]` Failed-DIMM Bitmask via SMU `0x8E`** | SMU command `0x8E` exposes `PRAM[12]`, recording POST-failed DIMM slot bits persistently. | Lets `OFC-BIOS` `[F4] Mem/SPD` report which physical pair failed training even after reboot. |
| **`IOCopyMapper::invalidateDART` Stub** | Unimplemented/stubbed DART TLB invalidation path in `IOCopyMapper`. | Relevant when analyzing DMA/IOMMU coherency traps on `CPC945` under `10.8.5` / modern PCIe drivers. |
| **Hard-Fault Ranges (RED LINE)** | Reads to `0xF9000000..0xF93FFFFF` or `SCOM 0x000F00` trigger immediate machine-check / hang. | Strictly blacklisted across all `OFC-BIOS` Forth modules and auditors. |

---

## 3. `SMU` / `SATN` / Optical `S/PDIF`

| Discovery / Register | Location / Behavior | Practical Impact & Mitigation |
| :--- | :--- | :--- |
| **`SATN` I2C `0x44..0x46` Peek/Poke & `0x40 = 0xE0` Exec** | Undocumented `SATN` (`0xB0`/`0xB2`) debug mailbox registers allowing register peek/poke and command execution. | Documented for read-only analysis; `OFC-BIOS v2.1.x` keeps **0 writes** to `SATN reg 0x30/0x31` (Vcore). |
| **`SMU_SER_SEL` (`P8.1` `0xEE 0x02`)** | SMU M16C GPIO pin mux selecting serial routing via `0xEE 0x02`. | Relevant for low-level SMU UART / debug channel tracing. |
| **`SDB 0x29` `300 RPM` Air-Deflector Clamp** | SMU safety rule clamping fans down to `300 RPM` when the air-deflector switch indicates open. | Explains unexpected low-RPM / thermal behavior if the internal clear plastic air deflector is unseated. |
| **Q6 Fixed-Point SATN Temperatures (`temp_C << 6`)** | `_ta0`/`_tb0` values are **Q6 fixed-point** (`0x1040` = `65.0 C`, `0x14C0` = `83.0 C`), not raw integer Celsius. | Fixed `_3d_tcol` in `ofc_bios_3d.fth` (`64B`) so healthy `76 C` (`0x1300`) renders amber (`0xE7`) instead of crimson (`0xE8`). |
| **`OFC1` Optical Modem (`75.4 dB` SNR) & `'spdo'` Speaker-Leak Guard** | Shasta TOSLINK -> Astro A50 demod achieves `75.4 dB` SNR (`-14.1 dBFS` peak vs `-84.3 dBFS` floor, handles `44100/48000` rate scaling). | CoreAudio Python `2.5` selector uses `c_uint32` (never `c_bool`) and enforces **`'spdo'`-only** (`refused_ispk_speaker_leak`) so modem tones never play aloud on `'ispk'`. |

---

## 4. PCIe / `HT2100` / `BCM5714` / `LSI7104EP-LC`

| Discovery / Register | Location / Behavior | Practical Impact & Mitigation |
| :--- | :--- | :--- |
| **`bcom5714` DT Node Name** | Apple named the dual onboard GbE nodes **`bcom5714`** (`/ht@0,f2000000/pci@1/bcom5714@4`), not `bcm5714` or `ethernet`. | `ofc_bios_dtmap.fth` probes `" enet"` alias with explicit `bcom5714` fallback so Node `[8]` always resolves. |
| **`BCM5714` SPI MAC Offsets `0x07E` / `0x0CE`** | Exact offsets storing the two permanent GbE MAC addresses inside the `BCM5714` SPI flash image. | Essential reference for NIC recovery or bare-metal Ethernet bring-up. |
| **`LSI7104EP-LC` (`pci1000,646`) Native Match & `J2` Header** | `AppleLSIFusionMPT.kext` (`AppleLSIFusionFC`) in `10.8.5` natively matches `pci1000,646`, `626`, and `622`; `J2` provides card-level debug/header access. | `ofc_lsi_7104ep_probe.fth` (`74_`) performs cable-free `0x55AA`/`PCIR` FCode (`0x01`) inspection and Fusion-MPT `BAR0/BAR1` reg reads (`+0x00/+0x04/+0x08/+0x30/+0x34`). |
| **`Starminer V2.1` Missing `A16/A17` AC-Coupling Caps** | Hardware riser defect on `Starminer V2.1` omitting PCIe `A16/A17` AC-coupling capacitors. | Explains link-training failures on PCIe x1/x4/x16 riser bring-up before suspecting firmware. |
| **`U4` `0x80` Windowing & `"Applying ATI hack"`** | `U4` HT config `0x80` controls Aperture/MMIO windowing; Open Firmware/BootROM explicitly runs an `"Applying ATI hack"` quirk path during GPU init. | Must be preserved when staging alternate PCIe GPUs or injecting `IOBootNDRV` display nodes. |

---

## 5. `XNU` / `BootX` / `ML-PPC 10.8.5` / `reroute`

| Discovery / Register | Location / Behavior | Practical Impact & Mitigation |
| :--- | :--- | :--- |
| **`BootX` Dual-Path Boot Args (`0x0660ae24` vs `0x0660a32c -> 0x0660a548`)** | `0x0660ae24` maps `/chosen/bootargs` from `gBootFile` (trailing `$boot` string), while `0x0660a32c -> 0x0660a548` reads `/options/boot-args`. | OF `$boot` wipes `/chosen/bootargs` to `""` without inline args — `OFC-BIOS v2.1.3` passes `-v fn=1 wcte=1 debug=0x14e` **inline** inside every `$boot` string. |
| **`OSKext::unload()` `0x003CF63C` Dangling `OSMetaClass`** | Kernel bug leaving a dangling `OSMetaClass` pointer on kext unload, cured via patches at `0x546BFC` / `0x546CA8`. | Explains unload-triggered panics in `ML-PPC` / `XNU` kext development cycles. |
| **`pmset` Drops PPC `dps`/`reduce`** | `pmset` omits PPC-specific `dps`/`reduce` power knobs; real control path is `IOPMSetAggressiveness(fb, 5, val)`. | Use `com.ofc.nosleep.plist` (`pmset -a sleep 0 ...`) for sleep-lock plus direct IOKit calls when PPC aggressiveness tuning is needed. |
| **`fn=1` vs `pmsx=1` Panic & `_RESERVEDIOService5` Consumed** | `pmsx=1` triggers a panic path where `fn=1` is safe; `xnu-ml-ppc-kt` consumes the `_RESERVEDIOService5` vtable slot. | Use `fn=1 wcte=1` on `12F45-OFC1` boots; account for the consumed vtable slot when building ABI-sensitive kexts. |
| **`GeForcePPC` Typoed `_TZN18...` Symbol** | Shipping Apple `GeForcePPC` contains a misspelled thermal-zone symbol (`_TZN18...`). | Useful landmark when symbol-matching or auditing `GeForcePPC` `5.4.8` compatibility under `10.8.5`. |
| **`reroute` (`206` `REROUTE_*`/`X64_*` Env Vars, `AVX=0`/`SSE4=0`)** | The `2.912 GB` `/usr/libexec/reroute` x86/x86_64 Mountain Lion translator exposes `206` tuning env vars and reports `AVX=0`/`SSE4=0`. | `12F45-OFC1` sets `REROUTE_GL_NO_DCBZ=1` and `REROUTE_CAREFUL=7` in both `/usr/libexec/reroute/environment` and comment-free `/etc/launchd.conf` to avoid `128 B` `PPC970MP` `dcbz` faults. |
| **`8 B` `kernelcache` Stub vs `Extensions.mkext`** | `ML-PPC 10.8.5` ships an `8-byte` `kernelcache` stub rather than a populated `kernelcache`, relying on `Extensions.mkext` / fresh kext sync. | `step3_apply_ofc1_fixes.py` moves stale `Startup/*` caches aside and touches `/System/Library/Extensions` after syncing kexts. |
| **`IO80211Family 216.1` + `AppleAirPortBrcm4311` vs `AirPortAtheros`** | `AppleAirPortBrcm4311` (`ppc`) is loadable under `IO80211Family 216.1`, whereas `AirPortAtheros` is **`i386`-only**. | Quarantine `AirPortBrcm43xx.kext` during initial bring-up (linking `com.apple.kpi.unsupported=9.0.0` under Darwin `12.5.0`) and use native `BCM5714` Dual GbE (`AppleBCM5701Ethernet 2.2.3b1`). |



