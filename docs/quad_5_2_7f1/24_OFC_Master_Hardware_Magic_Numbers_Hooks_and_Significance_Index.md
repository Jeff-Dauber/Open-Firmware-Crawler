# OFC Master Hardware Magic Numbers, Hooks & Project-Goal Significance Index

*Generated automatically by `build_master_breakthroughs_index.py` (`2026-12-21T11:50:36.178855+00:00`).*

- **Machine-readable JSON:** `master_breakthroughs_index.json`
- **Indexed Breakthrough Entries:** `24` across `6` subsystems
- **Repo `.md` Audit:** `59` files scanned, `513` `file:///` links (`0` broken), **`0` secret hits**

---

## 1. Master Hardware Magic Numbers, Hooks & Checksums

| Category | Item | Value / Address / Opcode | Source Dossier | Project-Goal Significance |
| :--- | :--- | :--- | :--- | :--- |
| `BootROM & Flash` | **Dumpster Retail Disable Branch** | `0xFFF0994C / 0xFFF8194C: 0x48000160 -> 0x60000000 (nop)` | `08_Dumpster_POST_and_BootROM_Anatomy.md / 13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md` | Unlocks interactive 57,600 8N2 pre-RAM bare-metal serial monitor on Bank 1 via 1-instruction patch. |
| `BootROM & Flash` | **Quad 5.2.7f1 Bank 0 / Bank 1 Adler-32** | `Factory B0=0xBECA915E / B1=0xEEEC8109; OFC B1=0x66733380` | `captures/of_romtool_build/manifest.json` | Required integrity seals for zero-brick Bank-1 custom BootROM flashing with 5s power-button Bank-0 failover. |
| `BootROM & Flash` | **BootROM Flash Caves (Bank 0 / Bank 1)** | `SA10=40,564 B (0xFFF76188..0xFFF7FFFC) / Bank1=14,360 B` | `OFC_Master_Roadmap_and_Next_Phases.md / of_romtool_build/manifest.json` | Contiguous 0xFF Flash caves hosting LZSS-compressed custom Forth/FCode modules (~100-120 KB unpacked). |
| `BootROM & Flash` | **JC150 JEDEC NOR Flash Support** | `amd-0137 (Am29LV008B), sharp-B0ED/B04B/B0B0, micron-8999/899D` | `G5_Deep_Subsystem_and_OFCLink_Manual.md / 15_Quad_OSX_BootX_XNU_and_Platform_Kext_Catalog.md` | Matched identically by both OF and OS X AppleFlashNVRAM.kext — enables $15 zero-solder AirPort-slot BootROM override PCB. |
| `PPC970MP & SCOM` | **42-Byte Quad OF Thermal Cure (Step 2, 1.25 GHz)** | `hex 0 0 aa001 scom! 80035469 0 aa001 scom!` | `08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md` | Cures 35-45s bare Open Firmware CHECKSTOP hang by dropping CPU A from ~52W (2.50 GHz) to ~11.5W (1.25 GHz) at t=0.001s. |
| `PPC970MP & SCOM` | **Restore Full 2.50 GHz (Step 1) SCOM Value** | `0x8001566B -> SCOM 0xAA001 (set-quiesce)` | `captures/of_romtool_build/manifest.json / 05_Quad_Full_DevTree_Words_and_Hidden_Nooks.md` | Restores full 2.50 GHz clock right before OS X handoff so macOS runs at 100% performance with PID cooling active. |
| `PPC970MP & SCOM` | **Orphaned Apple smu-reduce-power Routine** | `0xFF99DFF8 (5.2.7f1)` | `08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md` | Proves Apple intended OF to slew to Step 2 but stranded it behind an unimplemented control-sensor stub. |
| `NVRAM & $find Hooks` | **AAPL,debug-scc** | `get-config hook @ (scc-quiesce) 0xFF99AB28` | `G5_Deep_Subsystem_and_OFCLink_Manual.md` | Keeps Zilog ESCC (J800) alive across quiesce for instruction-1 XNU/10.6.8 early kernel serial debugging. |
| `NVRAM & $find Hooks` | **disable-sata-spreading** | `$find hook @ k2-sata-root@c:open (0xFF9B7FE0 / 0xFF98F148)` | `G5_Deep_Subsystem_and_OFCLink_Manual.md` | Disables Shasta SATA spread-spectrum modulation to eliminate SATA-III SSD link drops/retries. |
| `NVRAM & $find Hooks` | **aapl,debug-<did4><vid4>,<class8>** | `byte-load-file @ 0xFF863DC0 (e.g. aapl,debug-68981002,00030000)` | `11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md` | Auto-loads custom FCode drivers over TFTP/disk during probe-all for arbitrary PCIe GPUs and NVMe SSDs. |
| `NVRAM & $find Hooks` | **aapl,debug-enet** | `$find hook @ init-enet-base (05_k2-gmac.fth)` | `18_Quad_47_Parcels_Detokenized_Index.md` | Undocumented Apple debug hook enabling .enet-debug tracing on K2/Shasta Sungem (PowerMac12,1 iMac G5). |
| `NVRAM & $find Hooks` | **pci-probe-mask** | `$find hook @ probe-slots` | `G5_Deep_Subsystem_and_OFCLink_Manual.md` | Masks broken Option ROMs prior to probe-all so unflashed modern PCIe GPUs never hang early boot. |
| `U4 / HT2100 / PCIe` | **U4 /ht@0 Outbound 256 MB Sub-Decode** | `BDF 0x0000 Config 0x80 (0xB0000000->0x10..0xE0000000->0x02)` | `11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md` | Mandatory for routing 256 MB BAR0 apertures to modern GPUs/NVMe placed in Quad SLOT-2/3/4. |
| `U4 / HT2100 / PCIe` | **U4 /pci@0 Sub-Decode & TLBIE Mask** | `0xF80903F0 + bit-reversed inverse -> 0xF8070200` | `11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md` | Required for mapping modern SLOT-1 PCIe x16 BARs directly off IBM CPC945 (U4). |
| `U4 / HT2100 / PCIe` | **U4 API0 vs API1 Single-Bit Socket Diff** | `0xF8022050/58 = 0x20002100 vs 0xF8023050/58 = 0x00002100` | `19_Quad_BCM5714_SPI_ROM_HT2100_SERDES_and_U4_API_Anatomy.md` | Isolates Socket A vs Socket B Elastic-Bus config bit on dual-socket PowerMac11,2 for Hyper-G5 emulation. |
| `U4 / HT2100 / PCIe` | **HT2100 RxDetect / LTSSM Diagnostics** | `0x48=0x20040000 (50Ω RX), 0x74=0x00103484 (Polling.Compliance)` | `09_Track1_P815_G96_MXM_HT2100_and_VBIOS_Bringup.md / 19_...md` | Pinpointed missing 0.1 uF TX AC-coupling caps on Starminer V2.1 A16/A17 vs healthy empty slots (0x20000000/0x00003484). |
| `U4 / HT2100 / PCIe` | **PCIe Device Control Clamp (Gen2-4 Safe)** | `Cap 0x10+0x08: MPS=128B, Extended Tag=0 (bit 8=0)` | `11_Universal_PCIe_GPU_Bringup_AtomBIOS_BIT_and_FCode_Framework.md` | Prevents modern Gen3/Gen4 NVMe & GPU 8-bit TLP tags from overflowing 2005 HT2100 5-bit completion tables. |
| `SMU & SATN` | **SMU M16C/28 Backdoor Opcodes (Andy)** | `0xEE 02 03/05 (RAM/SFR R/W), 0xEE 05 (cmd inject), 0xE1 (SPU flash)` | `10_SMU_M16C_Firmware_and_SDB_Anatomy.md` | Enables live non-invasive SMU firmware extraction, telemetry, and SPU diagnostics without soldering. |
| `SMU & SATN` | **Quad SMU Optical S/PDIF Debug Mux** | `SMU_SER_SEL (Q63 Sheets 22-28) -> rear TOSLINK` | `G5_Firmware_Schematic_CrossReference_and_Hidden_Secrets.md` | Allows external zero-solder capture of SMU M16C serial debug stream via rear optical audio port. |
| `SMU & SATN` | **SATN M16C/26A Thermal Cutoff & I2C Backdoor** | `reg 0x3E[0]=99°C -> power_off_cpu_rails (0xA5CE); reg 0x44..0x46 R/W` | `07_SATN_M16C_Firmware_and_CPUCard_SDB.md` | Proves autonomous CPU-card overtemp cutoff causes instant CHECKSTOP in OF; powers Thread C LCS diagnostics. |
| `BCM5714 & OS X Handoff` | **BCM5714 SPI NVRAM Header & Dual MACs** | `0x669955AA, 05780-v3.13, 00:14:51:XX:XX:f2 / f3 (0x07E/0x0CE)` | `19_Quad_BCM5714_SPI_ROM_HT2100_SERDES_and_U4_API_Anatomy.md` | Preserves complete dual-GbE bootcode & VPD-R/W identity (BCM95780, 14E4:166A / 106B:0085). |
| `BCM5714 & OS X Handoff` | **IOBootNDRV::fromRegistryEntry** | `IONDRVSupport.kext ppc 0x054C0` | `10_OSX_IONDRVSupport_IOBootNDRV_and_NVIDIA_Kext_Anatomy.md` | Enables driverless OS X 10.5.8 linear framebuffers & extended desktops from OF with zero custom kexts. |
| `BCM5714 & OS X Handoff` | **BootX XCOFF32 & mach_kernel Entry** | `BootX @ 0x7F0 (entry 0x06612708, 26 OF calls); XNU SRR0=0x00099120` | `15_Quad_OSX_BootX_XNU_and_Platform_Kext_Catalog.md` | Compact handoff contract enabling OFC-Boot to replace BootX for 10.6.8 PPC / modern XNU porting. |
| `BCM5714 & OS X Handoff` | **IOCopyMapper::invalidateDART (in-kernel)** | `__ZN12IOCopyMapper14invalidateDARTEjm @ 0x0036605c` | `15_Quad_OSX_BootX_XNU_and_Platform_Kext_Catalog.md` | Direct in-kernel DART invalidation path in xnu-1228.15.4 — key reference for 10.6.8/modern XNU IOMMU porting. |

---

## 2. Repository `.md` Link & Secret-Hygiene Audit

- **Files Scanned:** `59` (root + `decompiled_rom/`)
- **`file:///` Links Checked:** `513` (**`0` broken**)
- **Secret Marker Hits:** **`0`**

---

## Project-Goal Significance & High-Impact Takeaways

1. **Single-Lookup Engineering Cockpit:** Consolidating all `24` highest-leverage addresses, opcodes, hooks, and checksums into one indexed table eliminates cross-dossier hunting when building `OFC-Boot`, `of_romtool.py`, `nvme-disk.fc`, or `10.6.8`/modern `XNU` ports.
2. **Zero-Friction Link & Security Gate Before GitLab Push:** Continuously verifying every `file:///` link and enforcing `0` secret markers (`glpat-`, private keys) across all root and `decompiled_rom/` dossiers keeps the private GitLab repository clean and self-consistent.
3. **Direct Bridge From Silicon Reverse-Engineering to Deliverables:** Every entry explicitly links a raw hardware constant back to its concrete milestone — tying our `5.2.6f1`/`5.2.7f1` discoveries directly to custom BootROM, universal PCIe GPU/NVMe, LCS health diagnostics, and `"Hyper-G5"` emulation.
