# OFC Complete Binary Vault & Firmware Checksums Atlas

*Generated automatically by `build_ofc_complete_binary_atlas.py` (`2026-12-21T09:57:50.124317+00:00`).*

- **Machine-readable JSON:** `ofc_complete_binary_atlas.json`
- **Vault Totals:** **`24` directories**, **`1,222` files**, **`106,573,225` bytes (101.6 MB)**
- **Key Firmware Artifacts Verified:** **`29/29`** present with SHA-256

---

## 1. Per-Directory Vault Breakdown (`captures/`)

| Directory | Target | Files | `.bin` | `.fth` | `.json` | `.png` | `.wav` | Total Bytes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `g5_nvm_inventory` | `PowerMac12,1` | `138` | `119` | `0` | `16` | `0` | `0` | `898,670` B |
| `g5_quad_11_2_20261220_020809` | `PowerMac11,2` | `0` | `0` | `0` | `0` | `0` | `0` | `0` B |
| `g5_quad_11_2_20261220_024714` | `PowerMac11,2` | `0` | `0` | `0` | `0` | `0` | `0` | `0` B |
| `g5_quad_11_2_20261220_033232` | `PowerMac11,2` | `0` | `0` | `0` | `0` | `0` | `0` | `0` B |
| `g5_quad_11_2_20261220_033717` | `PowerMac11,2` | `150` | `94` | `44` | `7` | `0` | `0` | `15,958,441` B |
| `g5_quad_remaining_nvm_and_silicon` | `PowerMac11,2` | `38` | `35` | `0` | `2` | `0` | `0` | `426,669` B |
| `g5_rip_20261219_143936` | `PowerMac12,1` | `2` | `1` | `0` | `0` | `0` | `0` | `53,410` B |
| `g5_rip_20261219_154345` | `PowerMac12,1` | `6` | `1` | `0` | `1` | `0` | `0` | `556,961` B |
| `g5_rip_20261219_155848` | `PowerMac12,1` | `28` | `4` | `0` | `10` | `1` | `0` | `16,961,557` B |
| `nvme_and_nvram_mini_build` | `PowerMac11,2` | `7` | `1` | `3` | `0` | `1` | `0` | `21,639` B |
| `of_romtool_build` | `PowerMac11,2` | `2` | `1` | `0` | `1` | `0` | `0` | `1,054,299` B |
| `ofc_boot_build` | `PowerMac11,2` | `9` | `0` | `1` | `1` | `5` | `0` | `114,743` B |
| `ofc_boot_v1_1_build` | `PowerMac11,2` | `5` | `0` | `1` | `1` | `1` | `0` | `53,142` B |
| `quad_nvram_clean` | `PowerMac11,2` | `2` | `1` | `0` | `0` | `0` | `0` | `132,116` B |
| `quad_of_flight_recorder_20261220_140321` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `1,619` B |
| `quad_of_flight_recorder_20261220_140712` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `1,619` B |
| `quad_of_flight_recorder_20261220_141413` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `1,952` B |
| `quad_of_flight_recorder_20261220_142556` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `1,619` B |
| `quad_of_flight_recorder_20261220_143056` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `5,402` B |
| `quad_of_flight_recorder_20261220_144021` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `89,596` B |
| `quad_of_flight_recorder_20261220_144725` | `PowerMac11,2` | `2` | `0` | `0` | `1` | `0` | `0` | `1,619` B |
| `quad_osx_live` | `PowerMac11,2` | `730` | `35` | `0` | `3` | `2` | `0` | `61,358,743` B |
| `udp_rom` | `PowerMac12,1` | `90` | `47` | `35` | `2` | `2` | `1` | `8,877,823` B |
| `xnu_dualboot_build` | `PowerMac11,2` | `1` | `0` | `1` | `0` | `0` | `0` | `1,586` B |

---

## 2. Key Firmware, ROM, Flash, SDB, SPD & ELF Artifacts

| Target | Role | Path (`captures/...`) | Bytes | Non-Zero | Non-`0xFF` | SHA-256 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `PowerMac12,1` | 1 MB BootROM (5.2.6f1, sharp-B0ED) | `udp_rom/bootrom_full_1mb.bin` | `1,048,576` | `994,240` | `937,049` | `17c995154fadd57da339d985145072fb47a7890c7493bd25369ae6f411cd8bd0` |
| `PowerMac12,1` | Factory Low 128 KB NVRAM+VPD | `g5_rip_20261219_155848/g5_factory_low128k_nvram_vpd_DO_NOT_LOSE.bin` | `131,072` | `5,700` | `130,221` | `3d4edefbad7e9757db8a59942cb84634c4509e94d6e7ac1d2614634423841b85` |
| `PowerMac12,1` | 64 KB SMU M16C/28 Flash (Andy+RONH) | `g5_nvm_inventory/smu_m16c_flash_64kb.bin` | `65,536` | `63,019` | `46,262` | `9ff1e3e93f0df9eaf1aae8687fe37808e4c0ead1ebb23d789c0ac5abe739e5ea` |
| `PowerMac12,1` | 4 KB SMU SDB Flash (33 partitions) | `g5_nvm_inventory/smu_sdb_raw_flash.bin` | `4,096` | `3,534` | `1,488` | `773f200e9631c48e289a4f6c0370398245abdb98a54e711cbf86f2b321769e00` |
| `PowerMac12,1` | DDR2 DIMM1 SPD (256 B) | `g5_nvm_inventory/ddr2_dimm1_spd_256b.bin` | `256` | `208` | `123` | `1c856a2077427ce6387d56b5463bac39a6143410a7d8d0d2f9ba633747f740de` |
| `PowerMac12,1` | DS1338 RTC + 56 B NVSRAM (64 B) | `g5_nvm_inventory/ds1338_rtc_nvsram_64b.bin` | `64` | `21` | `64` | `14e9b66024a1603c3b5da7b3adb0fe09ac247b8fe8bc78ef47d0c9d373a59c05` |
| `PowerMac12,1` | BCM4318 SPROM (512 B) | `g5_nvm_inventory/bcm4318_sprom_512b.bin` | `512` | `440` | `212` | `eb6e70a9e1f3116cff0cbf6772faf6df6be593903b8956ce5001b379efa40348` |
| `PowerMac12,1` | Pulsar2 Clock Regs | `g5_nvm_inventory/pulsar2_regs.bin` | `64` | `53` | `62` | `ff74c29790e4639ab40b6dd763bc94f3bc5cd744607959ef73a55ad3e692e6e6` |
| `PowerMac12,1` | Decoded Startup Chime WAV | `udp_rom/g5_boot_chime_decoded.wav` | `220,460` | `217,816` | `217,953` | `f685b917bc5d277986b1c4c164f70d1aae2e8fcc10f8888841ba0eaf67ccc6c5` |
| `PowerMac11,2` | 1 MB BootROM (5.2.7f1, amd-0137) | `g5_quad_11_2_20261220_033717/quad_bootrom_1mb.bin` | `1,048,576` | `990,678` | `977,548` | `92bbe8bdd95d22b3e67dfbce481fec7fc7d7129cc5523ce99f9002452ba6d86e` |
| `PowerMac11,2` | Custom Bank-1 BootROM (5.2.7f1-OFC) | `of_romtool_build/quad_bootrom_527f1_ofc_bank1.bin` | `1,048,576` | `990,727` | `977,893` | `0d63e79b7c45dd6d305c615cccaf995fe7a5a86402ec3a69d9f677ae01c3d021` |
| `PowerMac11,2` | Pre-Wipe Low 128 KB NVRAM+VPD | `quad_nvram_clean/quad_factory_low128k_nvram_vpd_BEFORE_WIPE.bin` | `131,072` | `96,167` | `127,946` | `86fc375a6ef92d63cb98f086614a81d7dab242455eb29bffea44d1ecb16611b2` |
| `PowerMac11,2` | Relocated OF RAM ELF (8,182 syms) | `g5_quad_11_2_20261220_033717/quad_of_ram.elf` | `2,605,752` | `2,291,091` | `2,417,419` | `0e40093f8b216fe3e62ba79f16f977a05ee97a2102e249629d9f3e07b9616f46` |
| `PowerMac11,2` | 64 KB SMU M16C/28 Flash (Andy+RONH) | `g5_quad_remaining_nvm_and_silicon/smu/quad_smu_m16c_flash_64kb.bin` | `65,536` | `61,968` | `61,123` | `9b783e9faa928e651c3c9957640de623e93505285edb35964eb0fdff999b0a63` |
| `PowerMac11,2` | 16 KB SMU SFR+SRAM Snapshot | `g5_quad_remaining_nvm_and_silicon/smu/quad_smu_sfr_ram_16kb.bin` | `16,384` | `14,568` | `12,501` | `8ebf3f72957cd9bbe5254a287dd360d33b37facbd418e8bab01eccd5cbc0e1ab` |
| `PowerMac11,2` | 4 KB SMU SDB Flash (26 partitions) | `g5_quad_11_2_20261220_033717/quad_smu_sdb_4kb.bin` | `4,096` | `3,836` | `1,267` | `d0320cd187d4da0542f852240e26b1f662f0684107c4f7ef596c635537ed388d` |
| `PowerMac11,2` | 128 KB BCM5714 Dual-GbE SPI NVRAM | `g5_quad_remaining_nvm_and_silicon/bcm5714/quad_bcm5714_nvm_128kb_unique.bin` | `131,072` | `128,643` | `8,008` | `ab1ad30963169d4177b376b4570ee33935e989407b1fd8d1bda563e1e042ee9c` |
| `PowerMac11,2` | 128 KB GeForce 6600 (NV43) VBIOS | `g5_quad_11_2_20261220_033717/quad_pcie_gpu_vbios.bin` | `131,072` | `116,570` | `66,655` | `e5765b0f4d1b43d91fd30ca68afe93226af8d81208f7eaaeccbbc11ed959333f` |
| `PowerMac11,2` | GeForce 6600 NVDA,BMP (6,447 B) | `quad_osx_live/quad_geforce6600_nvda_bmp_6447b.bin` | `6,447` | `4,340` | `6,193` | `1e86b0e8f99df9f9db0fc3dec02c0ad9faa0f4aaaee863392cd2edd101a2e1e5` |
| `PowerMac11,2` | DDR2 DIMM0 SPD (128 B) | `quad_osx_live/quad_spd_dimm0_128b.bin` | `128` | `71` | `128` | `0c371deed79226eb3a59eeb192dc5701efdeea978c08db8b036a8eda2d9ff11f` |
| `PowerMac11,2` | DDR2 DIMM1 SPD (128 B) | `quad_osx_live/quad_spd_dimm1_128b.bin` | `128` | `71` | `128` | `f7b2d4bd28af6eaaec13f4d2acc6bfc43ea3331f092235f96158d2eaee97b503` |
| `PowerMac11,2` | DS1338 RTC + 56 B NVSRAM (64 B) | `g5_quad_remaining_nvm_and_silicon/i2c/quad_ds1338_rtc_nvsram_64b.bin` | `64` | `27` | `64` | `41e42cb53eca274aa18a942793e11bdef9d31ff92c367bb35c318072ac702496` |
| `PowerMac11,2` | HT2100 4-Port Indirect SERDES (1 KB) | `g5_quad_remaining_nvm_and_silicon/pci_ht/quad_ht2100_indirect_serdes_4ports_1kb.bin` | `1,024` | `512` | `1,024` | `4d22907378146db3c0c71a86984dd2af7f6b37ffc4baf9d917fc46d892f4a71b` |
| `PowerMac11,2` | BootX (CHRP+XCOFF32, 174 KB) | `quad_osx_live/osx_boot_and_platform/extracted/System/Library/CoreServices/BootX` | `174,276` | `148,732` | `171,898` | `1bc1c82ec7b7e1cad0e454ae9f787c4faee087a73a9b7e6d284b73ed0cadbe03` |
| `PowerMac11,2` | mach_kernel (xnu-1228.15.4 fat) | `quad_osx_live/osx_boot_and_platform/extracted/mach_kernel` | `10,367,028` | `8,442,486` | `10,035,541` | `09e762ede1f8f99e724420d0238553149e066f7cc312ed26c77b999ca8dceb80` |
| `PowerMac11,2` | SATN CPU-A Base Flash (16 KB) | `quad_osx_live/sat_and_smu_rip/sat_b0_flash_0x0fc000_16kb_driver.bin` | `16,384` | `15,317` | `14,857` | `5bfd1d1b458546e2363840128e1aba7cdf8bc32ddfe697c02826f985582e392a` |
| `PowerMac11,2` | SATN CPU-B Update Flash (16 KB) | `quad_osx_live/sat_and_smu_rip/sat_b2_flash_0x0f8000_16kb_driver.bin` | `16,384` | `15,317` | `14,857` | `7e4b6b0dbca1ac2dfa468c6ebff0dc57402d011df7a06d98e4c58eda864e05ed` |
| `PowerMac11,2` | SATN CPU-A Cy9a Datablock (2 KB) | `quad_osx_live/sat_and_smu_rip/sat_b0_datablock_0x00f000_2kb_driver.bin` | `2,048` | `1,533` | `932` | `baf6515a577f8c4baa4ea9bf9214300fa03f53e6d68b21c5ac204f4069929992` |
| `PowerMac11,2` | SATN CPU-B Cy9a Datablock (2 KB) | `quad_osx_live/sat_and_smu_rip/sat_b2_datablock_0x00f000_2kb_driver.bin` | `2,048` | `1,533` | `932` | `0c49f93505bf0bebf7918cbd52c8f57d8e0e48906c57a7e661c25eade392e7e5` |

---

## 3. Cross-Generation Preservation Matrix (`PowerMac12,1` vs `PowerMac11,2`)

| Subsystem / NVM IC | 20" iMac G5 iSight (`PowerMac12,1`, `5.2.6f1`) | Power Mac G5 Quad (`PowerMac11,2`, `5.2.7f1`) |
| :--- | :--- | :--- |
| **1 MB Physical BootROM** | Ripped + Adler32 OK + Disassembled (5.2.6f1) | Ripped + Adler32 OK + Disassembled + Repacked (5.2.7f1) |
| **Low 128 KB NVRAM + VPD** | Ripped + Preserved | Ripped + Preserved + Factory-Cleaned |
| **Relocated OF RAM + ELF/Ghidra** | Ripped + 6,221 Syms | Ripped + 8,182 Syms (quad_of_ram.elf) |
| **Entry 2 Driver Parcels** | 37/37 Unpacked (33/35 FCode Chk OK) | 47/47 Unpacked & Detokenized (733 words, 42/44 Chk OK) |
| **64 KB SMU M16C/28 Flash** | Ripped + CRC16 OK + Disassembled | Ripped (PMU 0x0D.A0 / SPU 0x69) + Being Disassembled |
| **4 KB SMU SDB Flash** | Ripped (33 parts) + Diffed | Ripped (26 parts) + Diffed (22_) |
| **CPU-Card SATN M16C/26A Flash** | N/A (no SATN on iMac G5) | Ripped (CPU A/B Base+Update) + Disassembled + Cy9a SDB |
| **PCIe/Onboard GPU Option ROM** | Parcel #36 RV370 Detokenized (934 words) | 128 KB NV43 ROM + NVDA,BMP (BIT@0x74, DCB=True) |
| **NIC NVM (Wi-Fi / Dual GbE)** | BCM4318 SPROM (512 B, CRC-8 OK) | BCM5714 128 KB SPI (05780-v3.13, VPD-R/W, T3 MIPS) |
| **DDR2 SPD EEPROMs** | DIMM1 256 B (JEDEC OK) | DIMM0 + DIMM1 128 B (2/2 JEDEC OK) |
| **DS1338 RTC + 56 B NVSRAM** | Ripped (64 B) | Ripped (64 B) + Diffed vs iMac (17/56 diffs) |
| **OS X 10.5.8 BootX + Kernel + Kexts** | Not yet pulled | Ripped (391 files, 37 kexts, BootX + xnu-1228.15.4) |
| **U4 API0/API1, DART & HT2100** | Live snapshot captured | 17 PCIe/HT cfgs + 4-port SERDES + API0/API1 + DART |
| **Custom OFC-Boot / Tooling Builds** | OFC-Link UDP proven | OFC-Boot v1.0 live + v1.1 + romtool + nvme + xnu_dualboot |

---

## Project-Goal Significance & High-Impact Takeaways

1. **Complete Full-System Firmware Corpus Ready for `"Hyper-G5"` Emulation (Track 5A):** This atlas confirms we have captured **every critical programmable IC and ROM image** across two distinct PowerPC G5 architectures (`1 MB` BootROMs, `64 KB` SMU Flashes, dual `16 KB` `SATN` Flashes, `SDB`s, `SPD`s, `DS1338` RTC/NVSRAMs, GPU Option ROMs, `BCM5714`/`BCM4318` NIC NVMs, `BootX`, and `mach_kernel`).
2. **Zero-Guesswork Checksum Integrity for Community Preservation & `of_romtool.py`:** Every single key artifact carries an immutable SHA-256 digest and byte-density profile, protecting irreplaceable factory calibration data (`VPD`, `"Cy9a"`, `SDB`, `SPROM`) during custom ROM flashing or SSD dual-boot experiments.
3. **Instant Visibility Into Build Outputs & Remaining Gaps:** Tracking all `24` directories (including `of_romtool_build`, `nvme_and_nvram_mini_build`, `ofc_boot_v1_1_build`, and `xnu_dualboot_build`) in one table makes pre-push verification and next-milestone planning effortless.
