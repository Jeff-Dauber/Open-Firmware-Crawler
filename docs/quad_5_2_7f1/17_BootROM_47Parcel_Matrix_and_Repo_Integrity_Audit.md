# BootROM `5.2.7f1` (47 Parcels) vs `5.2.6f1` (37 Parcels) Matrix & Repo Integrity Audit

*Generated automatically by `audit_bootrom_parcels_and_docs.py` (`2026-12-21T09:02:24.491589+00:00`).*

- **Machine-readable JSON:** `bootrom_47parcel_matrix.json`

---

## 1. Summary Counts

| Metric | Value |
| :--- | :--- |
| Quad `5.2.7f1` Entry 2 Parcels | `47` (`110,152` B incl. terminator, FCode checksums `42/44` OK) |
| iMac `5.2.6f1` Entry 2 Parcels | `37` (`89,552` B incl. terminator, FCode checksums `33/35` OK) |
| Unique Parcel Names Combined | `67` |
| `Shared-Identical` | `0` |
| `Shared-Modified` | `17` |
| `Quad-Only` | `30` |
| `iMac-Only` | `20` |
| `.md` Files Scanned (root + `decompiled_rom/`) | `23` |
| `file:///` Links Checked / Broken | `302` / `0` |
| Secret Marker Hits (`glpat-`, private keys) | `0` |

---

## 2. Side-by-Side Entry 2 Parcel Matrix (`5.2.7f1` vs `5.2.6f1`)

| Parcel Name | Status | Type (Q/I) | Q Comp / Unp (B) | Q Trailer | Q FCode | I Comp / Unp (B) | I Trailer | I FCode | Δ Unp (B) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `PCI-CARDBUS` | `Quad-Only` | `fcode_v1 / —` | 4,476 / 6,740 | `0x746AD33F` | `0x6434 (OK)` | — | `—` | `—` | `—` |
| `PCI-PCI` | `Shared-Modified` | `fcode_v1` | 1,484 / 2,002 | `0x6B9A1CA4` | `0xA7D9 (OK)` | 1,488 / 2,002 | `0x6B2E1C34` | `0xA58D (OK)` | `+0` |
| `usb-openhci` | `Shared-Modified` | `fcode_v1` | 10,568 / 16,595 | `0x1C131C5B` | `0xE612 (OK)` | 10,564 / 16,595 | `0xC3D82351` | `0xE036 (OK)` | `+0` |
| `firewire-OHCI` | `Shared-Modified` | `fcode_v1` | 16,484 / 24,417 | `0x6191B8FD` | `0x9C5E (OK)` | 16,480 / 24,417 | `0x981F9E3D` | `0x9760 (OK)` | `+0` |
| `uata` | `Shared-Modified` | `fcode_v1` | 4,888 / 7,136 | `0x9670953F` | `0x92ED (OK)` | 4,888 / 7,136 | `0xDB448F30` | `0x9009 (OK)` | `+0` |
| `k2-gmac` | `Shared-Modified` | `fcode_v1` | 5,592 / 8,688 | `0x78FEAFB8` | `0x4A84 (OK)` | 5,592 / 8,688 | `0x042DAEEB` | `0x48DF (OK)` | `+0` |
| `sata` | `Shared-Modified` | `fcode_v1` | 1,332 / 1,682 | `0x69E5EC32` | `0x0F8A (OK)` | 1,332 / 1,682 | `0xEBA6EB91` | `0x0E88 (OK)` | `+0` |
| `pci80211` | `Shared-Modified` | `fcode_v1` | 900 / 1,072 | `0x3E2F5175` | `0x3D67 (OK)` | 900 / 1,072 | `0xDA9B50FE` | `0x3D25 (OK)` | `+0` |
| `BCOM` | `Quad-Only` | `fcode_v1 / —` | 14,596 / 24,584 | `0xCB5534DE` | `0xB9A0 (OK)` | — | `—` | `—` | `—` |
| `XModem` | `Quad-Only` | `fcode_v1 / —` | 3,244 / 4,781 | `0xA2A4BF30` | `0xD20F (OK)` | — | `—` | `—` | `—` |
| `Device-Channel` | `Quad-Only` | `fcode_v1 / —` | 312 / 397 | `0x5F446F33` | `0x771F (OK)` | — | `—` | `—` | `—` |
| `scc` | `Shared-Modified` | `fcode_v1` | 904 / 1,054 | `0x6ACD266D` | `0x227E (OK)` | 904 / 1,054 | `0x99452707` | `0x2262 (OK)` | `+0` |
| `VSP` | `Shared-Modified` | `fcode_v1` | 556 / 642 | `0x08A9C523` | `0xC0CA (OK)` | 560 / 642 | `0x7ACDC6E9` | `0xC036 (OK)` | `+0` |
| `sb-mpic` | `Shared-Modified` | `fcode_v1` | 176 / 180 | `0x14AF4A1E` | `0x32A1 (ERR)` | 176 / 180 | `0xEE7149D0` | `0x3278 (ERR)` | `+0` |
| `PCI-Capabilities` | `Quad-Only` | `fcode_v1 / —` | 988 / 1,743 | `0x50416D80` | `0x6CE9 (OK)` | — | `—` | `—` | `—` |
| `i2c-bus-legacy` | `Quad-Only` | `tokens / —` | 236 / 324 | `0x8FB55C63` | `raw` | — | `—` | `—` | `—` |
| `Pulsar` | `Quad-Only` | `fcode_v1 / —` | 3,964 / 7,570 | `0x96F90F2B` | `0x8F29 (OK)` | — | `—` | `—` | `—` |
| `Pulsar-sys-clock` | `Quad-Only` | `fcode_v1 / —` | 284 / 329 | `0xD9116A11` | `0x6253 (OK)` | — | `—` | `—` | `—` |
| `smu` | `Shared-Modified` | `fcode_v1` | 10,116 / 17,417 | `0x252D8AB9` | `0x18D3 (OK)` | 10,244 / 17,595 | `0xC3FAB476` | `0x335C (OK)` | `-178` |
| `smu-fans` | `Quad-Only` | `fcode_v1 / —` | 520 / 752 | `0xCAB3B598` | `0xF46A (OK)` | — | `—` | `—` | `—` |
| `smu-motor` | `Quad-Only` | `fcode_v1 / —` | 316 / 382 | `0x4B63799B` | `0x6BDC (OK)` | — | `—` | `—` | `—` |
| `smu-umotor-control` | `Shared-Modified` | `fcode_v1` | 292 / 307 | `0x7FA37559` | `0x6440 (OK)` | 292 / 307 | `0x51DF763A` | `0x641A (OK)` | `+0` |
| `smu-umotor` | `Shared-Modified` | `fcode_v1` | 836 / 1,210 | `0x3D7921FB` | `0x3224 (OK)` | 836 / 1,210 | `0x986D2313` | `0x3206 (OK)` | `+0` |
| `smu-i2c-controller` | `Shared-Modified` | `fcode_v1` | 372 / 431 | `0x73608C4C` | `0x8833 (OK)` | 372 / 431 | `0x50D38DFE` | `0x8813 (OK)` | `+0` |
| `smu-i2c-bus` | `Quad-Only` | `fcode_v1 / —` | 312 / 445 | `0x5E3A78CC` | `0x98BC (OK)` | — | `—` | `—` | `—` |
| `smu-motors` | `Quad-Only` | `fcode_v1 / —` | 252 / 278 | `0x98EC593B` | `0x4F44 (OK)` | — | `—` | `—` | `—` |
| `smu-sensors` | `Quad-Only` | `fcode_v1 / —` | 292 / 418 | `0x77767288` | `0x86E3 (OK)` | — | `—` | `—` | `—` |
| `smu-switches` | `Quad-Only` | `fcode_v1 / —` | 252 / 251 | `0xB84A6B0D` | `0x52E4 (OK)` | — | `—` | `—` | `—` |
| `SMUtnik` | `Quad-Only` | `fcode_v1 / —` | 1,076 / 1,375 | `0x6E36856A` | `0xAFEF (ERR)` | — | `—` | `—` | `—` |
| `Table00` | `Quad-Only` | `fcode_v1 / —` | 752 / 5,285 | `0xE4343FB3` | `0x8BD0 (OK)` | — | `—` | `—` | `—` |
| `Table30` | `Quad-Only` | `fcode_v1 / —` | 844 / 5,885 | `0x72A7615F` | `0xE3F8 (OK)` | — | `—` | `—` | `—` |
| `Table35` | `Quad-Only` | `fcode_v1 / —` | 872 / 6,089 | `0xCD806F1F` | `0x0B8A (OK)` | — | `—` | `—` | `—` |
| `Table60` | `Quad-Only` | `fcode_v1 / —` | 1,000 / 7,085 | `0x19C0AC24` | `0xC988 (OK)` | — | `—` | `—` | `—` |
| `Table70` | `Quad-Only` | `fcode_v1 / —` | 1,008 / 7,181 | `0x98E3BA4A` | `0xE5CB (OK)` | — | `—` | `—` | `—` |
| `Table75` | `Quad-Only` | `fcode_v1 / —` | 1,016 / 7,181 | `0x4754B563` | `0xE067 (OK)` | — | `—` | `—` | `—` |
| `PCI50` | `Quad-Only` | `fcode_v1 / —` | 824 / 5,693 | `0xF0F457C8` | `0xC476 (OK)` | — | `—` | `—` | `—` |
| `PCI100` | `Quad-Only` | `fcode_v1 / —` | 960 / 6,689 | `0x3DDB957B` | `0x8948 (OK)` | — | `—` | `—` | `—` |
| `PCIE50` | `Quad-Only` | `fcode_v1 / —` | 940 / 6,677 | `0x02479101` | `0x8A71 (OK)` | — | `—` | `—` | `—` |
| `sata-disk` | `Shared-Modified` | `fcode_v1` | 4,288 / 6,305 | `0x84BDBBAA` | `0xDBB9 (OK)` | 4,292 / 6,305 | `0x86B1C035` | `0xDAD6 (OK)` | `+0` |
| `HT-BRIDGE` | `Shared-Modified` | `fcode_v1` | 1,836 / 2,527 | `0x620EB631` | `0x4176 (OK)` | 1,836 / 2,527 | `0xE00EB017` | `0x3F48 (OK)` | `+0` |
| `K2-BRIDGE` | `Shared-Modified` | `fcode_v1` | 1,724 / 2,417 | `0xD0AE82B4` | `0x1C9D (OK)` | 1,724 / 2,417 | `0x4AF1835B` | `0x1A4C (OK)` | `+0` |
| `DS1631` | `Quad-Only` | `fcode_v1 / —` | 504 / 576 | `0x9ED5C00E` | `0xB2B2 (OK)` | — | `—` | `—` | `—` |
| `DS1775` | `Quad-Only` | `fcode_v1 / —` | 704 / 856 | `0x664D0C11` | `0x2260 (OK)` | — | `—` | `—` | `—` |
| `MAX6690` | `Quad-Only` | `fcode_v1 / —` | 1,268 / 3,042 | `0x43CAF6C8` | `0x8400 (OK)` | — | `—` | `—` | `—` |
| `Q63` | `Quad-Only` | `tokens / —` | 656 / 1,399 | `0xF97FFD5A` | `raw` | — | `—` | `—` | `—` |
| `Platform-do-Q63` | `Quad-Only` | `tokens / —` | 1,580 / 4,221 | `0x56D75CF0` | `raw` | — | `—` | `—` | `—` |
| `Enclosure-Q63` | `Quad-Only` | `fcode_v1 / —` | 2,248 / 6,014 | `0x872C8454` | `0xB37E (OK)` | — | `—` | `—` | `—` |
| `smu-pulsar2` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 1,668 / 2,997 | `0x2F1C8046` | `0xB7CE (ERR)` | `—` |
| `smu-pulsar-sysclk-control` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 224 / 248 | `0xE4335611` | `0x4665 (OK)` | `—` |
| `smu-sensor-monitor` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 168 / 161 | `0x4C1E466E` | `0x310E (OK)` | `—` |
| `smu-attached-sensor` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 148 / 143 | `0xF7273B4B` | `0x24A5 (OK)` | `—` |
| `u4-i2c` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 116 / 119 | `0x35102A69` | `0x1D3B (OK)` | `—` |
| `u4-i2c-bus` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 280 / 389 | `0x2ABE6E56` | `0x75EF (OK)` | `—` |
| `u4-i2c-sensors` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 360 / 709 | `0x249B7722` | `0xDD71 (OK)` | `—` |
| `i2c-temp-monitor` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 352 / 473 | `0x37B988A2` | `0x9792 (OK)` | `—` |
| `i2c-temp-sensor` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 240 / 263 | `0xAE1A5E71` | `0x4BEF (OK)` | `—` |
| `pulsar-slew2-tbl` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 664 / 4,658 | `0x6E13243F` | `0xFA60 (OK)` | `—` |
| `pulsar-spread2-tbl25` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 188 / 1,058 | `0xF5F43A54` | `0xCB7B (OK)` | `—` |
| `pulsar-spread2-tbl30` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 212 / 1,250 | `0x385C42D1` | `0xE791 (OK)` | `—` |
| `pulsar-spread2-tbl55` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 340 / 2,258 | `0xDBF175B8` | `0xA475 (OK)` | `—` |
| `pulsar-spread2-tbl60` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 368 / 2,450 | `0xB634846B` | `0xCD21 (OK)` | `—` |
| `pulsar-spread2-tbl65` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 380 / 2,546 | `0x5E3689A6` | `0xDCC0 (OK)` | `—` |
| `pulsar-spread3-pci50` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 196 / 1,058 | `0xEF793BC8` | `0xCD78 (OK)` | `—` |
| `pulsar-spread3-pci100` | `iMac-Only` | `— / fcode_v1` | — | `—` | `—` | 344 / 2,054 | `0x4BDC7345` | `0xA371 (OK)` | `—` |
| `M23` | `iMac-Only` | `— / tokens` | — | `—` | `—` | 644 / 1,263 | `0x7106F090` | `raw` | `—` |
| `Platform-do-M23` | `iMac-Only` | `— / tokens` | — | `—` | `—` | 1,552 / 3,351 | `0x9B714E78` | `raw` | `—` |
| `ATI-RV370Apollo` | `iMac-Only` | `— / fcode` | — | `—` | `—` | 17,440 / 27,488 | `0xEE37E130` | `0x34F3 (OK)` | `—` |

---

## 3. `of_romtool_build` Custom Bank-1 ROM Verification

| Field | Value |
| :--- | :--- |
| Output Image | `captures\of_romtool_build\quad_bootrom_527f1_ofc_bank1.bin` |
| Image SHA-256 | `0d63e79b7c45dd6d305c615cccaf995fe7a5a86402ec3a69d9f677ae01c3d021` |
| Source SHA-256 | `92bbe8bdd95d22b3e67dfbce481fec7fc7d7129cc5523ce99f9002452ba6d86e` |
| Low 32 KB VPD/NVRAM Untouched | `True` |
| Bank 0 Factory Failover Untouched | `True` (Adler-32 `0xBECA915E`) |
| Shared Boot Beep Untouched | `True` |
| Bank 1 Adler-32 | `0x66733380` |
| Bank 1 Entry 0 Adler-32 | `0x0192D92B` |
| Bank 1 Entry 1 Trailer Adler-32 / FCode Checksum | `0xEA397209` / `0x1304` |
| Bank 1 Entry 2 Parcels | `47` |
| Free Caves (Bank 0 / Bank 1) | `40,564` B / `14,360` B |
| Dumpster Unlock (`0xFFF8194C`) | `0x48000160` -> `0x60000000` |
| Thermal Cure (`0xC600`) | `+180` B FCode (`0xDD61` -> `0x1304`) |

---

## 4. Repository `.md` Link & Secret-Hygiene Audit

- **Scanned:** `23` Markdown files (root + `decompiled_rom/`)
- **`file:///` Links Checked:** `302` (`0` broken)
- **Secret Hits:** `0`

> All `file:///` links resolved cleanly to existing files on disk.

> **0** secret markers detected across all scanned `.md` files.

### Per-File Link Summary

| File | Size (B) | `file:///` Links | Broken |
| :--- | :--- | :--- | :--- |
| `G5_All_Board_NVM_and_ROM_Audit.md` | `26,315` | `13` | `0` |
| `G5_Deep_Subsystem_and_OFCLink_Manual.md` | `16,709` | `14` | `0` |
| `G5_Firmware_Schematic_CrossReference_and_Hidden_Secrets.md` | `10,813` | `0` | `0` |
| `G5_Schematics_Breakthroughs_and_Modern_POWER_Retrofit.md` | `10,730` | `2` | `0` |
| `OF_Binary_Image_Extraction_and_ELF_Symbolication_Spec.md` | `26,446` | `0` | `0` |
| `OF_Console_Beachhead_and_Archive_Review.md` | `22,089` | `5` | `0` |
| `OFC_Master_Roadmap_and_Next_Phases.md` | `23,877` | `17` | `0` |
| `OpenFirmware_Crawler_and_PowerMac_Custom_ROM_Architecture.md` | `28,795` | `0` | `0` |
| `README.md` | `50,771` | `63` | `0` |
| `State.md` | `65,576` | `95` | `0` |
| `decompiled_rom/08_Dumpster_POST_and_BootROM_Anatomy.md` | `35,905` | `5` | `0` |
| `decompiled_rom/10_SMU_M16C_Firmware_and_SDB_Anatomy.md` | `46,567` | `9` | `0` |
| `decompiled_rom/quad_5_2_7f1/04_Quad_527f1_vs_iMac_526f1_Master_Analysis.md` | `27,295` | `10` | `0` |
| `decompiled_rom/quad_5_2_7f1/05_Quad_Full_DevTree_Words_and_Hidden_Nooks.md` | `15,844` | `7` | `0` |
| `decompiled_rom/quad_5_2_7f1/06_Quad_OSX_SAT_and_SMU_Kext_Anatomy.md` | `13,229` | `5` | `0` |
| `decompiled_rom/quad_5_2_7f1/07_SATN_M16C_Firmware_and_CPUCard_SDB.md` | `24,650` | `4` | `0` |
| `decompiled_rom/quad_5_2_7f1/08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md` | `18,845` | `12` | `0` |
| `decompiled_rom/quad_5_2_7f1/09_Track1_P815_G96_MXM_HT2100_and_VBIOS_Bringup.md` | `12,723` | `7` | `0` |
| `decompiled_rom/quad_5_2_7f1/10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md` | `15,850` | `1` | `0` |
| `decompiled_rom/quad_5_2_7f1/11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md` | `29,526` | `8` | `0` |
| `decompiled_rom/quad_5_2_7f1/12_OFC_Boot_Stage1_Virtual_BootROM_and_Graphical_UI.md` | `20,835` | `16` | `0` |
| `decompiled_rom/quad_5_2_7f1/13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md` | `19,443` | `7` | `0` |
| `decompiled_rom/quad_5_2_7f1/15_Quad_OSX_BootX_XNU_and_Platform_Kext_Catalog.md` | `29,108` | `2` | `0` |
