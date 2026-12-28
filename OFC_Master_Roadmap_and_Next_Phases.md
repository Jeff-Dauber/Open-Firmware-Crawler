# OFC (`of-toolkit`) — Master Engineering Roadmap & Next-Phase Architecture

*Synthesized from our original architecture plans ([OpenFirmware_Crawler_and_PowerMac_Custom_ROM_Architecture.md](./OpenFirmware_Crawler_and_PowerMac_Custom_ROM_Architecture.md), [OF_Binary_Image_Extraction_and_ELF_Symbolication_Spec.md](./OF_Binary_Image_Extraction_and_ELF_Symbolication_Spec.md), [OF_Console_Beachhead_and_Archive_Review.md](./OF_Console_Beachhead_and_Archive_Review.md), [G5_Schematics_Breakthroughs_and_Modern_POWER_Retrofit.md](./G5_Schematics_Breakthroughs_and_Modern_POWER_Retrofit.md), [G5_Deep_Subsystem_and_OFCLink_Manual.md](./G5_Deep_Subsystem_and_OFCLink_Manual.md)) and all live hardware breakthroughs achieved on both the **20" iMac G5 (`PowerMac12,1`)** and **Power Mac G5 Quad (`PowerMac11,2`)**.*

---

## 1. Where We Stand Today: Phase 0–2 Foundation is **100% COMPLETE** (and Exceeded!)

Every single foundational capability envisioned in our initial roadmap — plus deep microcontroller reverse-engineering never previously published for any Power Mac G5 — is now complete, verified on live hardware, and archived in this repository:

| Foundation Pillar | 20" iMac G5 iSight (`PowerMac12,1` / `M33`, `5.2.6f1`) | Power Mac G5 Quad (`PowerMac11,2` / `Q63`, `5.2.7f1`) |
| :--- | :--- | :--- |
| **Bit-Exact `1 MB` Physical `BootROM` Rip & Adler-32 Verify** | **DONE** (`sharp-B0ED`, `994,240` non-zero B, `37` parcels unpacked) | **DONE** (`amd-0137`, `990,678` non-zero B, Bank 0/1 Adler-32 `100%` match, `47` parcels unpacked) |
| **Live Relocated Open Firmware RAM + ELF/Ghidra Suite** | **DONE** (`2.01 MB`, `6,221` Ghidra symbols + MMIO map) | **DONE** (`2.36 MB` @ **`887.7 KB/s`**, `8,182` Ghidra symbols, `13,054` named headers, `0` missed) |
| **Lossless In-RAM Device Tree + Hidden Hooks Audit** | **DONE** (`135` nodes, `38` `get-config` & `14` `$find` hooks, `222` boot-log entries, `256 KB` `HTAB`) | **DONE** (`193` nodes, `1,961` raw binary props, `8,599` pkg words, `777` Quad-only words, `XModem`, `/ipc`, `aapl,debug-<vid>,<did>`) |
| **GPU Option ROM, `IOBootNDRV` & `AtomVM` Suite** | **DONE** (Onboard Radeon X600 `ATI-RV370Apollo` `934` words + `FireGL X3` `932` words) | **DONE** (`128 KB` GeForce 6600 VBIOS, `14/14` OS X `10.5.8` kexts audited, **live OS X `IOBootNDRV` 2nd desktop proven**, `AtomVM` `58/58` `5870mac.rom` -> `EOT`, `3`-image hybrid ROM builder, & `Starminer` missing `0.1 uF` TX AC-cap root cause!) |
| **Board Microcontrollers (`SMU` & Dual `SATN`) + Calibration `SDB`s** | **WORLD FIRST:** Full `64 KB` Renesas M16C/28 SMU Flash (`"Andy"` PMU + `"RONH"` 276-word Forth SPU + JTAG engine) + `33` SDB partitions (`100%` CRC-16 verified) | **WORLD FIRST:** Full `64 KB` Quad SMU (`"Andy"` `0x0D.A0` `0x3BF8`, **embedded `16 KB` `"SATN"` `10.00.51` `0x0F2E`**, `"RONH"` `0x11.69` `0x51C4`, `290` Forth words + `16 KB` SRAM ring, [`20_`](docs/quad_5_2_7f1/20_Quad_SMU_64KB_PMU_0DA0_and_RONH_SPU_0x69_Anatomy.md)) + both `16 KB` `SATN v0x0068` banks (`0x8731`/`0xEBB6`, `169` Forth words, `51` I2C regs) + CPU A/B `"Cy9a"` SDBs + `26`-part SMU SDB diff ([`22_`](docs/quad_5_2_7f1/22_Quad_26Part_SMU_SDB_vs_iMac_33Part_and_Thermal_Zones.md)) + `44` OS X kexts audited! |
| **High-Speed Transport, Boot Tooling & Multi-Transport HUD** | **DONE** (`OFC-Link` UDP `:4242` @ `254–561 KB/s`, `0.5s` RLE VRAM stream, `970FX` synth) | **DONE** (`OFC-Boot v1.0` `362 B` SSD [`12_`], **`2,008 B` zero-disk NVRAM `OFC-Boot-Mini`** [`14_`], `of_romtool.py` zero-diff `1 MB` repacker [`13_`], `nvme_disk.fc` [`14_`], `OFC-XNU-Bridge` [`25_`], `OFC Mission Control v2.2` `:4249`, & `42B` OF `CHECKSTOP` cure!) |

---

## 2. Master Next-Phase Roadmap (4 Prioritized Engineering Tracks)

```mermaid
flowchart TD
    Base["Completed OFC Foundation\n(5.2.6f1 + 5.2.7f1 ROMs/ELFs, SMU + SATN Disassembly,\nOFC-Link 887 KB/s UDP, Mission Control v2.2, 42B Quad OF Fix)"]

    Base --> T1["Track 1: Zero-Brick 'OpenCore-PPC' Stage-1 Loader\n& Unflashed Modern PCIe GPUs on G5 Quad"]
    Base --> T2["Track 2: Modern Bootable PCIe I/O\n(NVMe FCode Driver & SATA-III Spread Fix)"]
    Base --> T3["Track 3: Custom BootROM & Hardware Override\n(of_romtool Zero-Diff Packer + $15 JC150 AirPort ROM Module)"]
    Base --> T4["Track 4: OS X 10.5/10.6 PPC & Community Diagnostics\n(AltiVec/GPU TLS 1.3, Foundation Shims, LCS/SATN Health App)"]
```

---

### Track 1 — Zero-Brick `"OpenCore-PPC"` / `OFC-Boot` Virtual BootROM, Light Graphical UI & Unflashed Modern PCIe/MXM GPUs *(ACTIVE TRACK!)*

Now that the Power Mac G5 Quad (`PowerMac11,2`) is 100% stable in both Open Firmware and Mac OS X 10.5.8 — and has **four full-size PCI Express slots** — it is the ultimate hardware testbed for bringing modern PCIe & MXM-carrier GPUs to PowerPC without desoldering motherboard Flash!

#### 1.1 Exact `PowerMac11,2` PCIe Slot Topology & Pre-Flight Audit for MXM ATI Card
1. **Exact Slot Routing (`U4` Root Complex + Broadcom `HT2100` `0x1166:0x0132` Switch):**
   - **`SLOT-1` (`x16`, bottom graphics slot — GeForce 6600):** `/pci@0` (`u4-pcie`, Bus `0x0A`, `0x90000000` `256 MB` VRAM + `0xA0000000` `256 MB` MMIO/ROM), wired directly to `U4` (`IBM CPC945` Rev `4.2`, `uni-n-revision = 0x42`).
   - **`SLOT-2` (`x4`, immediately above `SLOT-1` — Target MXM ATI Carrier Slot):** `/ht@0/pci@5` (`0x1166:0x0132`, Bus `0x08`).
   - **`SLOT-3` (`x8`, third slot from bottom):** `/ht@0/pci@3` (`0x1166:0x0132`, Bus `0x06`).
   - **`SLOT-4` (`x4`, top slot):** `/ht@0/pci@6` (`0x1166:0x0132`, Bus `0x07`).
2. **`"Applying ATI hack"` (`0xFF982674` Quad / `0xFF979CC0` iMac) & `256 MB` BAR Window Verification:**
   - On `PowerMac11,2`, `0xFF982674` checks `uni-n-revision (0x42) < 0x34`, so `"Applying ATI hack"` (`BAR2 + 0x174` clobber on `Vendor 0x1002`) is **automatically skipped in hardware on our Quad** (and only exists on `/pci@0`, not on `/ht@0/pci@3,5,6`; on `U4 < 0x34` boards a 1-line `brpatch` skips it).
   - `/ht@0` `alloc-base` (`0xFF983B38`) dynamically claims **`256 MB` (`0x10000000`) physical BAR apertures** (`0xB0000000..0xEFFFFFFF`) + `16 MB` at `0xFA000000`, keeping the GeForce 6600 in `SLOT-1` as primary `/chosen` `screen` while powering and mapping the secondary MXM ATI card in `SLOT-2` (`/ht@0/pci@5`) for live dual-GPU probing!
3. **Host-Side GPU Bring-Up via Portable `AtomBIOS` Interpreter (`~40 KB` PPC/Forth Payload):**
   - Dump the MXM ATI card's unmodified x86/`AtomBIOS` Option ROM over `BAR 0x30` or ATI MMIO `ROM_INDEX`/`ROM_DATA`, sanitize 64-bit BAR upper dwords if needed, execute `ASIC_Init` + MXM connector/encoder/CRTC tables, register a live IEEE 1275 `display` node, and chain-load `BootX`!

#### 1.2 Exact Non-Volatile Storage Budget & `"OFC-Boot"` Virtual BootROM + Light UI Thread
Byte-exact audit of `quad_bootrom_1mb.bin` (`Am29LV008B` `amd-0137`) reveals **4 distinct storage tiers** for hosting our own custom BootROM environment, graphical UI, and built-in sleuthing/modernization tools:

| Tier | Location | Raw Capacity / Free Now | Effective Unpacked Capacity & Role |
| :--- | :--- | :--- | :--- |
| **Tier 1: CHRP `nvram`** | `0xFFF04000` / `0xFFF06000` (`8,192 B` mirrored sectors) | **`2,053 B` free** in `common` (`3,072 B` total; `2,011 B` free after `42B` thermal fix), plus `2,048 B` in `APL,OSXPanic` + `688 B` in `wwwwwwwwwwww` (`~4.79 KB` reclaimable) | **DONE (`14_`):** Hosts **`2,008 B` zero-disk NVRAM `OFC-Boot-Mini`** (Base-85 + LZSS + `1280×800` UI + `1.25 GHz` SCOM cure + `OFC-Link :4242`, `0` disk files!) **OR** a `362 B` Stage-0 trampoline to Tiers 2–4! |
| **Tier 2: Onboard `1 MB` Flash Caves & Dual-Bank `Am29LV008B`** | `SA10` (`0xFFF76188..0xFFF7FFFB`) & `SA17/18` (`0xFFFEE188..0xFFFF1B1F`) | **`40,564 B` (`39.6 KB`)** contiguous `0xFF` at tail of Bank 0 + **`14,744 B` (`14.4 KB`)** in Bank 1 (`54.0 KB` empty `0xFF` caves; or full `512 KB` Bank 1 with 5s power-button Bank 0 failover!) | Using Apple's ROM-resident C-speed **`(lzss-decode)`**, `40 KB` in `SA10` decompresses to **`~100–120 KB`** of self-contained Forth/FCode + UI assets (requires updating 4B bank `Adler-32` via `of_romtool.py`). |
| **Tier 3: GPU / Carrier Option-ROM SPI Flash** | Removable MXM / PCIe card `128–256 KB` SPI Flash | **`64 KB – 192 KB` free** after standard `~48–64 KB` x86/`AtomBIOS` VBIOS | Zero-motherboard-touch PCI `Code Type = 0x01` Open Firmware FCode parcel (chained after x86 `Code Type = 0x00`) or LZSS toolkit stored on the PCIe adapter itself! |
| **Tier 4: `"OFC-Boot"` Virtual BootROM (`<CHRP-BOOT>` on Disk / NetBoot)** | `150 B` `nvramrc` hook -> `hd:\...\ofc_boot.chrp` (`1.92 TB` SATA SSD) or TFTP | **Unlimited (`512 KB – 16+ MB`)**, `0%` brick risk, `< 50 ms` load time | **Full Custom BootROM + Light Graphical UI (`1280×800` framebuffer + USB mouse/keyboard)**: visual OS boot picker, live `SATN`/SMU 4-core thermal & pump HUD, interactive PCIe/MXM/I2C/SCOM inspector, built-in `OFC-Link` + VBIOS ripper, and `AtomBIOS` + NVMe Stage-1 drivers! |

**Completed & Turnkey-Parked GPU Milestones (Ready Whenever Next Desktop PCIe GPU Arrives):**
- [x] **M1.1 (DONE):** Inspected all 7 `MXM_P815_GT120_and_Starminer_Carrier_Photos` PCB photos (`P815` `iMac9,1` `GeForce GT 120` `G96` + `Starminer V2.1`), identified `U11 = Macronix MX25L2005MC-12G` (`256 KB` SPI NOR on `G96` `NV_PROM`), and proved `Starminer V2.1` entered `HT2100` `Polling.Compliance` (`0x2848=0x20040000`, `0x2874=0x00103484`) because the passive carrier omitted the two mandatory PCIe CEM **`0.1 uF` (`100 nF`) TX AC-coupling caps on `A16/A17` (`PER0`)** (whereas standard desktop PCIe GPUs have onboard `0.1 uF` caps — or `Starminer` can be bodged with `2× 0402 0.1 uF` MLCCs!).
- [x] **M1.3 (DONE — Turnkey Package Built & Verified Offline + Live `IOBootNDRV` Proven):** Proved driverless Stage-1 Open Firmware -> Mac OS X `10.5.8` `IOBootNDRV` / `IONDRVFramebuffer` second desktop live on hardware (`ofc_testdisplay_1024x768_live_osx.png`), audited **`14/14` (`100%`)** OS X `10.5.8` graphics kexts (`ATIRadeonX1000` + `ATIRNDRV` native PPC 3D; `0` ATI wildcards vs `GeForcePPC` `0x10DE->0x10DF`), and built [ofc_universal_gpu_pkg.py](installer/ofc_universal_gpu_pkg.py) + [11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md](docs/quad_5_2_7f1/11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md) (`AtomVM` `58/58` `5870mac.rom` tables, `U4` `0x80`/`0xF80903F0`/`0xF8070200` `256 MB` sub-decoders + `"ranges"`, `0x861F` `Extended Tag = 0` PCIe Cap clamp, `adjust-rainier-pci-e-eye`, `aapl,debug-<did4><vid4>,00030000`, and `107.5 KB` `0x00+0x03+0x01` hybrid Option-ROM builder).
- [x] **M1.2 (DONE — PROVEN LIVE ON G5 QUAD SILICON!):** Built & cold-booted **`OFC-Boot v1.0` (`hd:3,\ofc_boot.fth` / `ofc_boot.chrp`) Stage-1 Virtual BootROM + Live `1280×800` 3-Tab Graphical UI & Built-In Toolkit** (`ofc_boot_stage1.py`, [12_OFC_Boot_Stage1_Virtual_BootROM_and_Graphical_UI.md](docs/quad_5_2_7f1/12_OFC_Boot_Stage1_Virtual_BootROM_and_Graphical_UI.md), `live_quad_ofc_boot_tab_a.png`, `live_quad_ofc_boot_tab_b.png`, `live_quad_ofc_boot_tab_c.png`) via a `362 B` Stage-0 `nvramrc` (`42B` `1.25 GHz` SCOM cure + `disable-sata-spreading` + `/chosen` `bootpath` preserved, live 4-core `SATN`+`SMU` HUD, `HT2100`/`U4` PCIe fabric inspector, `PPC970MP` SPR/SCOM inspector, cooperative `~460 KB/s` `OFC-Link :4242`, and hands-free visual countdown boot into Mac OS X `10.5.8`!).

---

**Completed Phase 1 Milestones (Live Verified 2026-12-21):**
- [x] **Phase 1 Option 2 (`39_`):** Corrected `38_` HWI/VPD heuristic -> disassembled true `U4` `DDR2` SPD validator (`0xFFF125B8..0xFFF13A64`, `EDGE O42634-48` 100% accepted!) & `0xF8001003` KeyWest I2C; built normalized `128 B` SPD, Bank-1 `DDR2-400` safe ROM (`0x51EE8198`), and `Str31`-safe `/ofc_u4_spd.fth` (`14` chars, LF, staged live).
- [x] **Phase 1 Option 1 (`40_`, `41b_`, `43_`, `50_`, `51_`):** Fixed `_v12_ram` `12 B` `/memory@0` tuple parser (`5/5` Forth suite = `0` bugs!), cold-booted `OFC-Boot v1.2` cleanly twice (`58s`/`66s`, `PCR=0x80035469`, `512 MB` exact, `3×` `1280×800` VRAM PNGs, live Shasta S/PDIF regs), and captured **world-first unattended `77.0 dB` SNR `CRC-16/X.25 = 0x2638` optical S/PDIF boot telemetry** (`OFC1|BOOT|OSX10.5.8|512MB|OK`)!
- [x] **`OFC-BIOS v2.0` Sketch & Initial Modules (`49_`, `52_`, `53_`):** Polled & tiered 17 features across all 3 workers; built & audited `[F2]` memory/SPD/SMU `0x8E` `PRAM[12]` module (`ofc_bios_mem_f2.fth`, `21/21` checks) and 6-screen CMOS-style shell (`ofc_bios_v2.fth`, `0` errors, `Str31`-clean!).
- [x] **Phase 2 `ML-PPC 10.8.5` Pre-Flight & Automated Installer (`42_`, `44_`, `45_`, `48_`):** `ofc_phase2_ml_ppc_installer.py` + `phase2_bundle/` (`14/14` live `10.5.8` kexts, `disk0s5` `64 GiB` guard, `REROUTE_GL_NO_DCBZ=1`, optical boot beacon) **ready to run**!

---

### Track 2 — Modern Bootable Storage & High-Speed Connectivity (`NVMe`, `SATA-III`, `USB-C / xHCI`, `Wi-Fi 6`)

1. **Bootable PCIe M.2 NVMe Open Firmware Package (`nvme-disk.fc`) — *Upgraded With Our New PCIe Gen3/Gen4 Silicon Rules!*:**
   - Directly apply our newly harvested G5 PCIe rules (**`U4` `/ht@0` `BDF 0x0000` `Config 0x80` `256 MB` sub-decode + 8-cell bridge `"ranges"`**, **`0x861F` PCIe `Device Control` clamp clearing `Extended Tag` bit 8 + `128 B` MPS** so Gen3/Gen4 NVMe SSDs never overflow `HT2100`'s 5-bit completion tags, 64-bit `BAR0` upper-dword zeroing, and **`aapl,debug-<did4><vid4>,00010802` auto-loader**!).
   - Write a compact (~400-line) IEEE 1275 FCode/Forth NVMe Admin + I/O Submission/Completion Queue block driver (`open`, `close`, `read-blocks`, `write-blocks`, `block-size`, `max-transfer`) delegating partitioning/HFS+ to ROM `/packages/deblocker`, `/packages/mac-parts`, and `/packages/hfs-plus-files`, paired with a lightweight PowerPC `IONVMeFamily.kext` port for OS X!
2. **SATA-III (`6 Gbps`) SSD Compatibility & Live `INTEL SSDSC2KB019T7` (`1.92 TB`) Audit (`disable-sata-spreading`):**
   - Benchmark and verify our discovered `disable-sata-spreading` (`0xFF98F148`) hook directly on the G5 Quad's installed **`1.92 TB` `INTEL SSDSC2KB019T7` SATA SSD** (`k2-sata@0`) so modern SATA-III SSDs run with zero spread-spectrum link retries.
3. **USB 3.x (`xHCI` USB-C PCIe Card) & Modern WPA3 Wi-Fi 6:**
   - Port/adapt open-source `GenericUSBXHCI` to PowerPC IOKit (`OSReadLittleInt32` endian-clean MMIO/TRB rings) for `5–10 Gbps` USB-C expansion, and bridge modern USB/PCIe Wi-Fi 6 (`rtl88x2bu` / `mt76` or tiny ESP32-S3/Linux-on-PCIe `IOEthernetController` transparent WPA3 bridge) so OS X sees native plug-and-play Gigabit Ethernet!

---

### Track 3 — Zero-Diff Custom `BootROM` Repacker (`of_romtool.py`) & `$15` `JC150` AirPort-Slot ROM Override Hardware

1. **Zero-Diff `BootROM` Repacker (`live_session\of_romtool.py`):**
   - We already built the complete unpackers ([of_bootrom_unpacker.py](devtools/host/of_bootrom_unpacker.py), [of_unpack_bootrom_parcels.py](devtools/host/of_unpack_bootrom_parcels.py), [of_quad_527f1_analyzer.py](devtools/host/of_quad_527f1_analyzer.py)) and verified Bank 0/1 Adler-32 (`0xBECA915E` / `0xEEEC8109`) + FCode CRC16 + VPD donor isolation.
   - Build the symmetric **packer** passing strict `repack(unpack(bootrom.bin)) == bootrom.bin`, enabling custom ROM images with:
     - Built-in `5.2.7f1` **`smu-reduce-power` boot fix** (fixing Apple's orphaned `1.25 GHz` Open Firmware thermal bug in ROM!),
     - Single-instruction **`"### Dumpster ###"` `57,600 8N2` pre-RAM serial monitor unlock** (`0xFFF0994C`: `b +0x160` -> `nop`),
     - Built-in `nvme-disk` & `OFC-Link` Entry 2 parcels, and custom IMA4 startup chimes!
2. **Zero-Solder `JC150` AirPort-Slot Custom BootROM PCB (`80-pin 20-5602-080-041-829`):**
   - Design a KiCad 4-layer plug-in carrier for the AirPort/BT slot (`JC150`, verified on Sheet 68/70 of `820-1766` / `Q63`) that pulls `ROM_ONBOARD_CS_L` high (`3.3 V`) to tri-state the soldered factory BootROM and serves custom `1 MB` ROM images from standard JEDEC **`Am29LV008B` (`0x0137`)** Flash (or an RP2350 PIO bus emulator with USB-C live reload + physical A/B factory bypass switch)!

---

### Track 4 — Mac OS X `10.5.8` / `10.6 PPC` Modernization & Community G5 Health Suite

1. **Community **"G5 LCS & SATN/SMU Diagnostics"** Utility (Immediate Community Gift!):**
   - Package our `IOI2CSMUSatClient` (`0x0101BEEF`) + `AppleSMU` findings into a standalone native PowerPC Mac OS X utility (and remote SSH mode in `OFC Mission Control`) that:
     - Measures **5-second per-core `dT/dt` thermal impedance** (`°C/Watt` across `CPU A0/A1` vs `CPU B0/B1`) to diagnose Delphi LCS coldplate air pockets / micro-fin clogs *before* leaks or `99 °C` Vcore shutoffs occur,
     - Audits `SATN` (`v0x0068`) & SMU (`"Andy"`/`"RONH"`) Flash CRCs and backs up irreplaceable per-board `"Cy9a"` / SMU `SDB` calibration partitions,
     - Applies the **1-click `42-byte` Open Firmware `1.25 GHz` Thermal Cure** (`nvramrc`) + `disable-sata-spreading` + cleans `Q63Proto` `ram-size` caps!
2. **AltiVec + GPU-Accelerated Modern Crypto & Networking (`TLS 1.3` / `ChaCha20-Poly1305` / `AES-GCM`):**
   - Leverage `PPC970`'s 128-bit **AltiVec `vperm`** (1-cycle arbitrary 32-to-16 byte table lookup / byte-shuffle — blazingly fast for `ChaCha20` quarter-rounds and bitsliced `AES`!) + modern PCIe GPU compute shaders to provide a system-wide TLS 1.3 / HTTP/2 / modern Root CA framework and `Foundation` compatibility shims on OS X `10.5.8` / `10.6 PPC`.

---

## 3. Offline Software Threads (100% Built & `--selftest` PASS) & Live Hardware Execution Queue

All four zero-extra-hardware engineering threads — plus the `10.6.8 SLPPC` / modern `XNU` dual-boot kit, unified `OFC-Boot v1.1`, `SATN v0051` vs `v0068` diff, `SMU_SER_SEL` optical debug trace, and `29/29` SHA-256 vault atlas — are now **100% built, documented (`12_`–`30_`), and `--selftest` verified (`0` failures)**:
1. **Thread A (`Track 1.2` — DONE & LIVE ON SILICON [`12_`]):** **`"OFC-Boot v1.0"` Stage-1 Virtual BootROM + Live `1280×800` 3-Tab Graphical UI** cold-booting standalone from `hd:3,\ofc_boot.fth` (`362 B` Stage-0 `nvramrc`, `~463 KB/s` cooperative `OFC-Link :4242`, visual countdown into Mac OS X `10.5.8`).
2. **Thread B (`Track 3.1` — DONE & `5/5` `--selftest` PASS [`13_`]):** **`of_romtool.py` Zero-Diff `1 MB` BootROM Repacker + `5.2.7f1-OFC` Custom Bank-1 ROM** (bit-exact `1 MiB` round-trip on `5.2.6f1` & `5.2.7f1`, `"### Dumpster ###"` unlocked @ `0xFFF8194C`, `(cold-init)` `1.25 GHz` SCOM cure, Bank 0/VPD untouched).
3. **Thread C (`Track 4.1` + `Track 2.2` — DONE & `--selftest` PASS [`21_`]):** **G5 Quad LCS, `SATN` & `1.92 TB` SATA-III Health + Fix Suite** (`ofc_quad_lcs_health_suite.py`: real `5.0 s` step-response upper-loop impedance check, `12/12` factory NVM vault checks, `42B`/NVRAM/SATA-III remediation profiles).
4. **Thread D (`Track 2.1` + `Tier 1` — DONE & `--selftest` PASS [`14_`]):** **Bootable PCIe NVMe `nvme_disk.fth`/`nvme_disk.fc` Driver + `2,008 B` Zero-Disk NVRAM `OFC-Boot-Mini`** (atomic `rl@`/`rl!` MMIO, `512 B`/`4096 B` NVMe 1.4 sim, `44 B` margin inside stock CHRP `common` NVRAM).
5. **OS Porting Prep (`Track 4` / Section 4 — DONE & `--selftest` PASS [`15_`, `16_`, `25_`]):** **`BootX` + `mach_kernel` (`xnu-1228.15.4`) + `44`-Kext Audit & `OFC-XNU-Bridge` Triple-Boot Kit** (`disk0s3` `10.5.8` untouched, `disk0s5` `256 GB` `SLPPC 10.6.8`, `disk0s7` `128 GB` `XNU` Lab, **only `5` Quad-relevant kexts touch `kpi.unsupported`!**).
6. **Unified `OFC-Boot v1.1`, `SATN v0051` Diff, Optical Debug & Vault Atlas (DONE & `--selftest` PASS [`26_`–`30_`]):** Unified `OFC-Boot v1.1` ([`28_`](docs/quad_5_2_7f1/28_OFC_Boot_v1_1_Unified_DualBoot_NVMe_and_NVRAM_Suite.md): `362 B` SSD / `2,008 B` NVRAM-Mini), `SATN v0051` vs `v0068` (`4 ms` Vcore slew guard) & `SMU_SER_SEL` optical TOSLINK mux ([`26_`](docs/quad_5_2_7f1/26_Quad_SMU_Embedded_SATN_v0051_vs_Live_v0068_and_TOSLINK_Debug.md) + **Astro A50 `OPTICAL IN` -> `IN[1]: Line (Astro A50 Game)` S/PDIF PCM audio-modem** vs `\$1.50` `TORX` raw `56,818`-baud receiver), `ThermalProfile`/`BCM5714` dir map ([`27_`](docs/quad_5_2_7f1/27_Quad_ThermalProfile_PID_Curves_and_BCM5714_Directory_Map.md)), `17` PCIe/HT + SPD + `DS1338` ([`29_`](docs/quad_5_2_7f1/29_Quad_17_PCIe_HT_Configs_DDR2_SPD_and_DS1338_Diff.md)), & **`29/29` SHA-256 Vault Atlas** ([`30_`](docs/quad_5_2_7f1/30_OFC_Complete_Binary_Vault_and_Firmware_Checksums_Atlas.md)).

**Live Hardware Execution & Expansion Queue (Ready Whenever the Quad Is Power-Cycled):**
- **Live Milestone L1:** Cold-boot test bullet-proof **`OFC-Boot v1.2`** (`36_`, **already SHA-256-staged live @ `/ofc_boot.fth`!** `ram-size` cleared!) alongside `ofc_spdif_optical_modem.py --listen` (`35_`).
- **Live Milestone L1b (DONE — PROVEN LIVE!):** **`PowerMac11,2` `PCM3052` Optical OUT → Astro A50 `OPTICAL IN` → `IN[1]: Line (Astro A50 Game)`** verified at **`75.4 dB` SNR (`3/3` L+R CRC-16 `0xa858`, `rate_scale=0.91875`)**! Bare-metal `ofc_spdif_beacon.fth` (`34_`) and `ofc_spdif_of_live_tx.fth` / `--listen` (`35_`) ready for post-`quiesce` `BootX`/`XNU` panic logging.
- **Live Milestone L1c (PLANNED — Bidirectional Optical Debug & `SMU_SER_SEL` Capture):** (1) Capture the debug port over optical TOSLINK (`SMU_SER_SEL` `P8.1` via `0xEE 0x04 0x09` / `0xEE 0x02` + `"RONH"` `UART1` `56,818` baud from `26_`; note Astro A50 requires IEC-60958 BMC so use a ~\$1.50 `TORX147PL`/`PLT133` photodiode -> J-Link VCOM/USB-Serial `RX` for raw NRZ `UART1`, or `OFC1` PCM via `ofc_spdif_optical_modem.py --listen` into Astro A50!). (2) User can also **reverse the optical cable** (Host → Quad bottom Optical IN `CS8416` `codec@24` / `i2s-c` or `SMU_SER_SEL` RX) for bidirectional optical control/telemetry!
- **Live Milestone L2b (NEW — Ready for Quad RAM Upgrade + Dual-Boot!):** Restore **`ML-PPC-alpha-r3c.dmg` (`10.8.5` `Darwin 12.5.0` + `reroute`/`reroute64`)** non-destructively onto `disk0s5` (`64 GiB`) using `ofc_ml_ppc_quad_port_kit.py` (`32_`), syncing our cohesive `10.5.8` thermal/NDRV kext set (`v3.4.0a17`/`v3.4.0d0`/`v1.9d0`/`v1.7.3`) and enabling `REROUTE_GL_NO_DCBZ` + `ofc_boot_ml_10_8_5_hook.fth` (`31_`/`32_`). *Recommend upgrading Quad DDR2 from `512 MB` to `>= 2–4 GB` before running `reroute64` (`441.58 MB` static arena)!*
- **Live Milestone L2:** Non-destructive **`Mac OS X 10.6.8 SLPPC` (`disk0s5`) + Custom `XNU` Lab (`disk0s7`)** dual/triple-boot bring-up on `/dev/disk0`'s `1.7 Ti` free space via `OFC-XNU-Bridge` (`25_`).
- **Live Milestone L3:** Live **`PowerMac11,2` LCS, `SATN` & `1.92 TB` SATA-III `disable-sata-spreading` Benchmark** (`21_`).
- **Hardware Expansion Milestone H1 / H2:** Drop-in **Desktop PCIe GPU** (`ofc_universal_gpu_pkg.py`) & **PCIe M.2 NVMe SSD** (`nvme_disk.fc`) / **`\$15` `JC150` AirPort-Slot ROM Override or Bank-1 `5.2.7f1-OFC` Custom BootROM** (`of_romtool.py`).


---

## 4. Direct OS Porting Architecture — Newer Mac OS X (`10.6.8` PPC) & Modern Open-Source `XNU` (`ppc64`)

With `OFC-Boot` controlling early CPU/PCIe/MMU state, `IOBootNDRV` + `AtomVM` handling video, and `BootROM` + `SMU` + `SATN` fully decoded, porting newer Apple OS releases splits cleanly along the **Open-Source Darwin/XNU boundary** vs **Closed-Source Aqua/Quartz GUI**:

| Target Layer | Source / Binary Availability | Key Engineering Work on `PowerMac11,2` (`4× PPC970MP` Big-Endian) |
| :--- | :--- | :--- |
| **Stage-1/2 Bootloader (`BootX` Replacement)** | **100% Owned (`OFC-Boot` + `/packages/macho-loader`)** | Rip & disassemble `/System/Library/CoreServices/BootX` (`10.5.8`) to emit both `Revision 1` (`Boot_Args` OF) and `Revision 2` (`boot_args` EFI/Snow Leopard+) + flattened `DeviceTreeEntry` + pre-mapped `HTAB` directly from `OFC-Boot`. |
| **Tier-1 Target: Mac OS X `10.6.8` Snow Leopard PPC** | **Darwin `10.8` (`xnu-1504`, `Libc`, `libdispatch`, `dyld`, `objc4`) Open Source** + Apple `10A96`–`10A190` PPC Aqua/AppKit/WindowServer slices | Restore `osfmk/ppc` (`pmap` `HTAB`, `0x100..0xF00` vectors, `AltiVec`/`ppc64` context switch, `SCOM`/`MPIC` IPIs) in `xnu-1504`, implement PowerPC `lwarx`/`stwcx.`/`ldarx`/`stdcx.` atomics in `libdispatch` (GCD) + Blocks runtime, and bridge `10.5.8` `AppleMacRISC4PE` / `AppleSMU` / `IOI2CSMUSat` kext ABIs. |
| **Tier-2 Target: Post-`10.7` Modern `XNU` (`xnu-2050`..`xnu-11215+`) + Open Darwin Userland** | **100% Open Source (`XNU`, `launchd`, `libSystem`, `libdispatch`, `Foundation`)**; Apple `WindowServer`/`Metal` is closed `x86_64`/`arm64e`-only | True Big-Endian `ppc64` port of modern `osfmk` + `bsd` + `iokit` (`PPC970MP`'s hardware `MSR[LE]` is XOR-7 lane-swizzled, not true LE, so native Big-Endian `ppc64` via modern Clang/LLVM `powerpc64` + `cctools`/`ld64` Mach-O backend is mandatory), paired with native C++ `IOKit` drivers from our OFC specs (`U4` `DART`/`MPIC`/`PCIe`, `SMU`, `SATN`, `K2` SATA, `BCM5714`, NVMe) and either `10A190` Quartz or open-source `RavynOS`/`GNUstep`/Wayland + `Mesa` `r600g`/`radeonsi`. |

---

## 5. Former "Remaining Quad Surfaces" — Now 100% Ripped, Unpacked & Disassembled (`13_`–`25_`)

All **6** previously unripped `PowerMac11,2` firmware/silicon targets have now been **captured (`36/36` binaries, `0` SHA-256 mismatches), unpacked, and documented** (`QUAD_REMAINING_INVENTORY.md`, `925+` total vault files):
1. **Quad Motherboard `64 KB` SMU Program Flash (`PMU 0x0D.A0` / `SPU 0x11.69`, `0xF0000..0xFFFFF`) + `16 KB` Live SRAM Ring — DONE ([`20_`](docs/quad_5_2_7f1/20_Quad_SMU_64KB_PMU_0DA0_and_RONH_SPU_0x69_Anatomy.md)):** Full disassembly (`20a`/`20b`, `290` Forth words, `5/5` PASS) + **MAJOR DISCOVERY: embedded `16 KB` `"SATN"` `10.00.51` (`CRC=0x0F2E`) firmware at `0xF8000..0xFBFFF`!**
2. **Broadcom `BCM5714` Dual GbE `128 KB` SPI NVRAM (`0x669955AA`, `BCM95780` `05780-v3.13`, dual MACs `00:14:51:XX:XX:f2`/`f3`) — DONE ([`19_`](docs/quad_5_2_7f1/19_Quad_BCM5714_SPI_ROM_HT2100_SERDES_and_U4_API_Anatomy.md)).**
3. **Broadcom `HT2100` (`0x1166:0x0132` "Rainier") 4-Port Indirect SERDES (`0x880`/`0x884`, `1 KB`) & `17` PCIe/HT Config Spaces — DONE ([`19_`](docs/quad_5_2_7f1/19_Quad_BCM5714_SPI_ROM_HT2100_SERDES_and_U4_API_Anatomy.md)).**
4. **IBM `CPC945` (`U4` Rev `4.2`) `API0`/`API1`/`DART`/`MPIC`/`DDR2`/`Shasta`/`DS1338` Register Dumps (`11` `U4` bins) — DONE ([`19_`](docs/quad_5_2_7f1/19_Quad_BCM5714_SPI_ROM_HT2100_SERDES_and_U4_API_Anatomy.md)).** *(Note: `0xF9000000` `VSP`/`VEO` & `0x000F00` `PPC970FX` SCOM are unsafe on `PPC970MP` and excluded.)*
5. **Quad `5.2.7f1` `"### Dumpster ###"` (`0xFFF08000`) Diff, All `47` BootROM Parcels Detokenized & `of_romtool.py` Zero-Diff Repacker — DONE ([`13_`](docs/quad_5_2_7f1/13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md), [`17_`](docs/quad_5_2_7f1/17_BootROM_47Parcel_Matrix_and_Repo_Integrity_Audit.md), [`18_`](docs/quad_5_2_7f1/18_Quad_47_Parcels_Detokenized_Index.md)).**
6. **OS X `10.5.8` `BootX` (`XCOFF32`), `mach_kernel` (`xnu-1228.15.4`), `44` Kexts, `26`-Part SMU SDB Diff, `GeForce 6600` OptionROM/`BIT`/`DCB`, Master Index & `10.6.8 SLPPC` Triple-Boot Kit — DONE ([`15_`](docs/quad_5_2_7f1/15_Quad_OSX_BootX_XNU_and_Platform_Kext_Catalog.md), [`16_`](docs/quad_5_2_7f1/16_BootX_XCOFF_XNU_DART_SMP_and_Modern_OSX_Port_Architecture.md), [`22_`](docs/quad_5_2_7f1/22_Quad_26Part_SMU_SDB_vs_iMac_33Part_and_Thermal_Zones.md), [`23_`](docs/quad_5_2_7f1/23_Quad_GeForce6600_NV43_OptionROM_and_BMP_Anatomy.md), [`24_`](docs/quad_5_2_7f1/24_OFC_Master_Hardware_Magic_Numbers_Hooks_and_Significance_Index.md), [`25_`](docs/quad_5_2_7f1/25_SnowLeopard_10_6_8_PPC_and_Modern_XNU_DualBoot_Kit.md)).**

> **No further Flash/NVM ripping is required in `OFC-Boot`!** Every non-volatile ROM and Flash IC on `PowerMac11,2` is already safely archived and verified. Only 3 purely optional ephemeral runtime RAM reads (`Pulsar2 0xD4`, live `HTAB`, and `of_logger_ring.bin`) remain available via `g5_quad_rip_remaining_nvm_and_silicon.py --tail-only` whenever you next power-cycle the Quad.
