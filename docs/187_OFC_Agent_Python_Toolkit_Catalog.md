# 187 — OFC Agent Python Toolkit Catalog & Master Library

Unified, machine-indexed catalog of every Python script across the `OFC` repository,
built so agents reuse canonical `tools/agent_lib/` primitives and existing daemons/auditors
instead of writing one-off `_check_*.py` scripts from scratch.

- **Machine-readable index:** `agent_script_index.json`
- **Indexer CLI:** `build_agent_script_library.py`
- **Search CLI:** [query_toolkit.py](../sdk/agent_lib/query_toolkit.py)
- **Workspace discovery rule:** `agent_script_library.md`
- **Total indexed Python scripts:** **`974`**

## Quick Search Commands

```powershell
# Verify all 8 promoted library modules
python -m tools.agent_lib --selftest

# Search canonical & reusable tools (excludes archived scratch by default)
python tools/agent_lib/query_toolkit.py ddr2 spd
python tools/agent_lib/query_toolkit.py --domain mach_kdp_perf_debugging --selftest-only

# Include rescued thread-archive scripts and show superseded_by pointers
python tools/agent_lib/query_toolkit.py ronh satn --include-archived

# Rebuild this catalog and JSON index after adding scripts
python tools/build_agent_script_library.py --write
```

## Coverage Matrix (`Domain × Tier`)

| Domain | `promoted_lib` | `mission_control` | `core_daemon/cli` | `audit/bench` | `one_off/archived` | Total |
|---|---:|---:|---:|---:|---:|---:|
| `of_nvram_bios_netboot` | 2 | 5 | 19 | 9 | 21 | **56** |
| `rom_fcode_smu_disasm` | 4 | 4 | 25 | 7 | 105 | **145** |
| `osx_kernel_kext_provisioning` | 0 | 7 | 10 | 15 | 28 | **60** |
| `mach_kdp_perf_debugging` | 1 | 6 | 6 | 1 | 20 | **34** |
| `ofc_net_browser_tls_video` | 0 | 3 | 7 | 2 | 38 | **50** |
| `onlink_uplink_gaming_port` | 0 | 0 | 10 | 3 | 146 | **159** |
| `local_agent_rlvr_grid` | 0 | 0 | 9 | 28 | 47 | **84** |
| `release_packaging_and_hygiene` | 3 | 3 | 31 | 12 | 337 | **386** |
| **Total** | **10** | **28** | **117** | **77** | **742** | **974** |

## 1. Promoted `tools/agent_lib/` Standard Library (Canonical Modules)

All modules are pure Python 3 stdlib, importable as `tools.agent_lib.<module>`, and support `--selftest`.

| Module | Domain | Key Functions / Classes | CLI Flags | Summary |
|---|---|---|---|---|
| [__main__.py](../sdk/agent_lib/__main__.py) | `release_packaging_and_hygiene` |  |  | Enable `python -m tools.agent_lib --selftest` execution. |
| [atombios_disasm.py](../sdk/agent_lib/atombios_disasm.py) | `rom_fcode_smu_disasm` | `disasm_atom_table`, `parse_atom_rom_tables`, `selftest`, `main` | `--json`, `--rom`, `--selftest`, `--table` | ATI/AMD AtomBIOS command-table parser and bytecode disassembler. |
| [ddr2_spd_decoder.py](../sdk/agent_lib/ddr2_spd_decoder.py) | `of_nvram_bios_netboot` | `decode_spd_block`, `decode_dimm_info_blob`, `parse_ioreg_memory_output`, `format_table`, `selftest`, `main` | `--bin`, `--ioreg-file`, `--json`, `--selftest` | JEDEC DDR2 SPD, PowerMac G5 8-slot dimm-info (1024 B), and ioreg memory decoder. |
| [forth_vm_net_sim.py](../sdk/agent_lib/forth_vm_net_sim.py) | `of_nvram_bios_netboot` | `MiniOFForthVM`, `ipv4_checksum`, `build_arp_request`, `build_udp_ipv4_frame`, `verify_frame_invariants`, `selftest` | `--eval`, `--json`, `--selftest` | IEEE-1275 32-bit Forth VM simulator & raw Ethernet/ARP/IPv4/UDP frame verifier. |
| [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) | `rom_fcode_smu_disasm` | `scan_ronh_headers`, `decompile_ronh`, `scan_satn_headers`, `decompile_satn`, `selftest`, `main` | `--input`, `--json`, `--mode`, `--out`, `--selftest` | Unified Renesas M16C threaded-Forth decompiler for Apple G5 SMU RonH & SATN. |
| [macho_ppc_inspector.py](../sdk/agent_lib/macho_ppc_inspector.py) | `rom_fcode_smu_disasm` | `MachOPPC`, `extract_ppc_slice`, `disasm_ppc_insn`, `parse_xcoff32`, `selftest`, `main` | `--count`, `--disasm-sym`, `--disasm-va`, `--input`, `--json` | Fat/thin PPC32 Mach-O, MH_OBJECT relocation, XCOFF32 BootX, & PPC32 disassembler. |
| [osx_waitchain_triage.py](../sdk/agent_lib/osx_waitchain_triage.py) | `mach_kdp_perf_debugging` | `get_remote_mach_watcher_py26_script`, `summarize_ofc_lag_text`, `summarize_thermal_timeline_text`, `summarize_sample_waitchains`, `summarize_capture_dir`, `selftest` | `--capture-dir`, `--emit-remote-probe`, `--json`, `--selftest` | Offline OS X [OFC_LAG]/thermal/sample waitchain triage & Py2.6 PPC32 Mach watcher. |
| [query_toolkit.py](../sdk/agent_lib/query_toolkit.py) | `release_packaging_and_hygiene` | `load_index`, `search_scripts`, `selftest`, `main` | `--domain`, `--include-archived`, `--json`, `--limit`, `--selftest` | Tier-ranked search CLI & Python API over tools/agent_script_index.json. |
| [schematic_pdf_scanner.py](../sdk/agent_lib/schematic_pdf_scanner.py) | `rom_fcode_smu_disasm` | `parse_pdf_objects`, `decode_flate_stream`, `unescape_pdf_str`, `extract_text_from_content`, `get_page_order`, `extract_pdf_pages` | `--json-out`, `--page`, `--pdf`, `--search`, `--selftest` | Zero-dependency Apple 820-xxxx vector schematic PDF text/netlist/IC scanner. |

## 2. Mission Control Registered Modules (`config/mission_control_modules.json`)

| Script | Domain | Selftest | CLI Flags | Summary |
|---|---|:---:|---|---|
| [audit_ofc_bios_v2_suite.py](../ofc-bios/audit_ofc_bios_v2_suite.py) | `of_nvram_bios_netboot` | PASS | `--out`, `--selftest` | audit_ofc_bios_v2_suite.py |
| `boot_quad_ml_10_8_5_ofc1.py` | `osx_kernel_kext_provisioning` | PASS | `--g5-ip`, `--run-live`, `--selftest`, `--ssh-key` | boot_quad_ml_10_8_5_ofc1.py |
| `build_ofc_developer_bundle.py` | `release_packaging_and_hygiene` | PASS | `--build`, `--selftest` | build_ofc_developer_bundle.py |
| `build_ofc_ml_10_8_5_community_dmg.py` | `osx_kernel_kext_provisioning` | PASS | `--build-live`, `--g5-ip`, `--selftest`, `--ssh-user` | build_ofc_ml_10_8_5_community_dmg.py |
| `g5_live_rip.py` | `rom_fcode_smu_disasm` | — | `--host`, `--no-screen-capture`, `--no-set-fcode-debug`, `--no-wake-screen` | Live Power Mac G4/G5 Open Firmware Connection Tester & Binary ROM/RAM Ripper. |
| `g5_rip_all_nvm.py` | `rom_fcode_smu_disasm` | — | `--host`, `--out`, `--port`, `--sections` | g5_rip_all_nvm.py — Live Read-Only Full-Board NVM, EEPROM & Hardware ID Ripper |
| [of_fcode_tool.py](../devtools/host/of_fcode_tool.py) | `rom_fcode_smu_disasm` | — |  | IEEE 1275-1994 FCode Bytecode Detokenizer & PCI Option ROM Inspector (`of_fcode_tool.py`). |
| [of_romtool.py](../devtools/host/of_romtool.py) | `rom_fcode_smu_disasm` | PASS | `--cave-payload`, `--out`, `--rom`, `--selftest` | OFC Apple PowerPC G5 Dual-Bank 1 MiB BootROM Unpacker, Repacker & Patcher |
| `ofc_bios_host_inspector.py` | `of_nvram_bios_netboot` | PASS | `--host`, `--live`, `--port`, `--selftest` | ofc_bios_host_inspector.py |
| `ofc_bugreport.py` | `mach_kdp_perf_debugging` | PASS |  | ofc_bugreport.py |
| [ofc_coredump_browser.py](../debug-suite/host/ofc_coredump_browser.py) | `mach_kdp_perf_debugging` | PASS | `--live-download`, `--live-host`, `--live-inspect`, `--live-list` | ofc_coredump_browser.py |
| [ofc_fast_mach_hist.py](../debug-suite/target/ofc_fast_mach_hist.py) | `mach_kdp_perf_debugging` | — |  | ofc_fast_mach_hist.py (Python 2.6.1 on-target, PPC32 Darwin) |
| [ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py) | `of_nvram_bios_netboot` | PASS | `--allow-non-apple`, `--bind-ip`, `--bootfile`, `--bootp-port` | OFC Headless NetBoot Server (`ofc_headless_netboot.py`) |
| [ofc_kdp_debugger.py](../debug-suite/host/ofc_kdp_debugger.py) | `mach_kdp_perf_debugging` | PASS | `--backtrace`, `--gdb-bridge`, `--host`, `--port` | ofc_kdp_debugger.py |
| [ofc_link.py](../mission-control/ofc_link.py) | `of_nvram_bios_netboot` | — | `--bind-ip`, `--host`, `--out`, `--target` | OFC-Link (`ofc_link.py`) — Next-Gen Zero-Touch High-Speed UDP/ARP Open Firmware Interface. |
| [ofc_mach_debugger.py](../debug-suite/host/ofc_mach_debugger.py) | `mach_kdp_perf_debugging` | PASS | `--addr`, `--duration`, `--events`, `--gdb-bridge` | ofc_mach_debugger.py |
| [ofc_ml_10_8_5_ofc1_provisioner.py](../installer/ofc_ml_10_8_5_ofc1_provisioner.py) | `osx_kernel_kext_provisioning` | PASS | `--confirm-live`, `--host`, `--plan-only`, `--restore-and-patch` | OFC WP-2 (`ofc_ml_10_8_5_ofc1_provisioner.py`) — |
| `ofc_ml_10_8_5_wifi_and_tls_doctor.py` | `osx_kernel_kext_provisioning` | PASS |  | OFC Package C (`ofc_ml_10_8_5_wifi_and_tls_doctor.py`) |
| [ofc_quad_lcs_health_suite.py](../devtools/target/ofc_quad_lcs_health_suite.py) | `mach_kdp_perf_debugging` | PASS | `--offline-audit`, `--selftest`, `--ssh-host`, `--ssh-user` | OFC Thread C (`ofc_quad_lcs_health_suite.py`) — Community Power Mac G5 Quad |
| `ofc_single_cable_installer.py` | `osx_kernel_kext_provisioning` | PASS | `--allow-erase-spare`, `--boot-choice`, `--dmg`, `--dry-run` | ofc_single_cable_installer.py |
| `ofc_tls_local_ca.py` | `ofc_net_browser_tls_video` | PASS |  | ofc_tls_local_ca.py |
| `ofc_tls_proxy_daemon.py` | `ofc_net_browser_tls_video` | PASS |  | ofc_tls_proxy_daemon.py |
| `restore_quad_osx_boot.py` | `release_packaging_and_hygiene` | PASS | `--host`, `--port`, `--selftest`, `--wait-timeout` | restore_quad_osx_boot.py — Instant, Physical-Flash-Verified OS X Boot Restorer for PowerMac11,2. |
| [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py) | `of_nvram_bios_netboot` | PASS | `--dry-stage-only`, `--flip-boot`, `--host`, `--run-live` | OFC CP-3 Prep (`stage_and_verify_ofc_bios_v2.py`) — Audited Staging & Remote |
| [stage_macports_ppc_binary_pkgs.py](../build-system/target-ppc/stage_macports_ppc_binary_pkgs.py) | `osx_kernel_kext_provisioning` | PASS | `--cache-dir`, `--fetch`, `--max-packages`, `--selftest` | stage_macports_ppc_binary_pkgs.py |
| [stage_ppc_devtools_and_kext_sdk.py](../build-system/target-ppc/stage_ppc_devtools_and_kext_sdk.py) | `osx_kernel_kext_provisioning` | PASS | `--darwin-major`, `--pkg`, `--plan`, `--selftest` | OFC Track 2 (`stage_ppc_devtools_and_kext_sdk.py`) — PPC-Native Devtools & |
| `test_bios_v2_1_multi_mac_dt_sim.py` | `release_packaging_and_hygiene` | PASS | `--selftest` | test_bios_v2_1_multi_mac_dt_sim.py |
| `test_ofc_net_tls_matrix.py` | `ofc_net_browser_tls_video` | PASS | `--json`, `--md`, `--python-client`, `--selftest` | Local mocked TLS/HTTPS ground-truth test matrix for OFC-Net. |

## 3. Canonical & Reusable Scripts by Subsystem Domain

### Open Firmware, NVRAM, OFC-BIOS & NetBoot (`of_nvram_bios_netboot` — 35 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| [audit_forth_stack_balance.py](../ofc-bios/audit_forth_stack_balance.py) | `audit_or_benchmark` | `py3` | yes | audit_forth_stack_balance.py — Static Stack-Arity & `catch`-Drop Auditor for OFC-BIOS. |
| [audit_ofc_bios_v2_suite.py](../ofc-bios/audit_ofc_bios_v2_suite.py) | `mission_control_module` | `py3` | yes | audit_ofc_bios_v2_suite.py |
| `audit_ofc_boot_v1_2_dt_and_stack.py` | `audit_or_benchmark` | `py3` | yes | audit_ofc_boot_v1_2_dt_and_stack.py |
| `audit_quad_ddr2_upgrade_and_u4_pairing.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_ddr2_upgrade_and_u4_pairing.py |
| `audit_quad_pci_configs_spd_and_ds1338.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_pci_configs_spd_and_ds1338.py |
| `build_ofc_bios_3d_engine.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 60A (`build_ofc_bios_3d_engine.py`) — `OFC-BIOS v2.1` Parametric |
| `build_ofc_bios_dtmap.py` | `core_daemon_or_cli` | `py3` | yes | OFC WP-B / Task 61A-1 (`build_ofc_bios_dtmap.py`) — Interactive Open Firmware |
| `build_ofc_bios_readme.py` | `core_daemon_or_cli` | `py3` | — | build_ofc_bios_readme.py — Interactive, Sectioned, Tree-Topology, Searchable |
| `build_ofc_bios_v2_cpu_oc_module.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 55B (`build_ofc_bios_v2_cpu_oc_module.py`) — OFC-BIOS v2.0 [C/F3] |
| `build_ofc_bios_v2_mem_module.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 52 (`build_ofc_bios_v2_mem_module.py`) — OFC-BIOS v2.0 F2 Memory, |
| `build_ofc_bios_v2_net_mux.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 56B (`build_ofc_bios_v2_net_mux.py`) — Cooperative Single-Cable |
| [build_ofc_bios_v2_shell.py](../ofc-bios/build_ofc_bios_v2_shell.py) | `core_daemon_or_cli` | `py3` | yes | OFC WP-B / Task 61A-2 (`build_ofc_bios_v2_shell.py`) — `OFC-BIOS v2.1` |
| `build_ofc_edge_spd_retagger.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 64A (`build_ofc_edge_spd_retagger.py`) — Guarded Reversible `EDGE` |
| `install_ofc_link_via_osx_ssh.py` | `core_daemon_or_cli` | `py2_py3` | yes | Install Quad/iMac-hardened `OFC-Link` into Open Firmware NVRAM and automatically |
| `live_netboot_wire_test.py` | `core_daemon_or_cli` | `py3` | — | Live Hardware-in-the-Loop NetBoot Wire Test (`live_netboot_wire_test.py`) |
| [live_of_window.py](../mission-control/live_of_window.py) | `core_daemon_or_cli` | `py3` | yes | OFC Mission Control v2.2 (`live_of_window.py`) — Retro Demoscene HUD, Zero-Conflict |
| `ofc_bios_host_inspector.py` | `mission_control_module` | `py3` | yes | ofc_bios_host_inspector.py |
| `ofc_boot_v1_1_unified.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 28 (`ofc_boot_v1_1_unified.py`) — `OFC-Boot v1.1` Unified Virtual |
| `ofc_boot_v1_2_bulletproof.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 36 (`ofc_boot_v1_2_bulletproof.py`) — Recursive 6-Bug Fix, |
| [ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py) | `mission_control_module` | `py3` | yes | OFC Headless NetBoot Server (`ofc_headless_netboot.py`) |
| [ofc_link.py](../mission-control/ofc_link.py) | `mission_control_module` | `py3` | — | OFC-Link (`ofc_link.py`) — Next-Gen Zero-Touch High-Speed UDP/ARP Open Firmware Interface. |
| `ofc_nvme_and_nvram_mini.py` | `core_daemon_or_cli` | `py3` | yes | OFC Community Enabler #3 & Zero-Disk NVRAM Boot (`ofc_nvme_and_nvram_mini.py`): |
| `quad_clean_nvram_and_listen.py` | `core_daemon_or_cli` | `py3` | yes | Long-timer listener for Power Mac G5 Quad (`192.168.10.200:4242`). |
| [stage_and_verify_ofc_bios_v2.py](../ofc-bios/stage_and_verify_ofc_bios_v2.py) | `mission_control_module` | `py2_py3` | yes | OFC CP-3 Prep (`stage_and_verify_ofc_bios_v2.py`) — Audited Staging & Remote |
| `stage_ofc_boot_v1_2_ssh.py` | `core_daemon_or_cli` | `py3` | yes | Clean Python SSH stager for bullet-proof OFC-Boot v1.2 & fixed Forth modules (no reboot). |
| `verify_ofc_3d_forth_vm.py` | `audit_or_benchmark` | `py3` | yes | verify_ofc_3d_forth_vm.py |
| `verify_ofc_bios_v2_live.py` | `audit_or_benchmark` | `py3` | yes | OFC CP-3 (`verify_ofc_bios_v2_live.py`) — Live Cold-Boot Verifier for |
| `verify_ofc_boot_v1_2_and_optical.py` | `audit_or_benchmark` | `py3` | yes | OFC Task 40 (`verify_ofc_boot_v1_2_and_optical.py`) — Live Cold-Boot Verifier |
| `verify_standalone_ssd_ofc_boot.py` | `audit_or_benchmark` | `py3` | — | Standalone SSD Hardware-in-the-Loop Verifier for OFC-Boot v1.0 (`PowerMac11,2`): |
| [ddr2_spd_decoder.py](../sdk/agent_lib/ddr2_spd_decoder.py) | `promoted_lib` | `py3` | yes | JEDEC DDR2 SPD, PowerMac G5 8-slot dimm-info (1024 B), and ioreg memory decoder. |
| [forth_vm_net_sim.py](../sdk/agent_lib/forth_vm_net_sim.py) | `promoted_lib` | `py3` | yes | IEEE-1275 32-bit Forth VM simulator & raw Ethernet/ARP/IPv4/UDP frame verifier. |
| `build_ofc_boot_splash.py` | `core_daemon_or_cli` | `py3` | — | tools/build_ofc_boot_splash.py |
| `ofc_auto_subnet.py` | `core_daemon_or_cli` | `py3` | yes | OFC Non-Colliding Direct-Ethernet Subnet Picker (`tools/ofc_auto_subnet.py`). |
| `test_ofc_bios_v216_features.py` | `audit_or_benchmark` | `py3` | — | test_ofc_bios_v216_features.py — Offline stdlib-only unit tests for OFC-BIOS v2.1.6. |
| `watch_imac_g5_connect.py` | `core_daemon_or_cli` | `py3` | — | tools/watch_imac_g5_connect.py — Non-intrusive live detector for iMac G5 NetBoot / |

### BootROM, FCode, SMU/SATN M16C & Hardware Disassembly (`rom_fcode_smu_disasm` — 40 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `audit_bootrom_parcels_and_docs.py` | `audit_or_benchmark` | `py3` | yes | audit_bootrom_parcels_and_docs.py |
| `audit_dumpster_beep_and_spdif_boot_tx.py` | `audit_or_benchmark` | `py3` | yes | Offline Verifier & Summary Builder for Task 35_: |
| `audit_dumpster_spd_validator.py` | `audit_or_benchmark` | `py3` | yes | audit_dumpster_spd_validator.py |
| `audit_quad_audio_spdif_and_io_kexts.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_audio_spdif_and_io_kexts.py |
| `audit_quad_nvda_geforce6600_vbios.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_nvda_geforce6600_vbios.py |
| `audit_quad_smu_sdb_and_sensors.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_smu_sdb_and_sensors.py |
| `audit_spdif_protocol_snr_and_ber.py` | `audit_or_benchmark` | `py3` | yes | audit_spdif_protocol_snr_and_ber.py |
| `build_ofc_baremetal_spdif_tx.py` | `core_daemon_or_cli` | `py3` | yes | build_ofc_baremetal_spdif_tx.py |
| `detokenize_quad_47_parcels.py` | `core_daemon_or_cli` | `py3` | yes | detokenize_quad_47_parcels.py |
| `disasm_reroute64_full.py` | `core_daemon_or_cli` | `py3` | yes | disasm_reroute64_full.py |
| `g5_live_rip.py` | `mission_control_module` | `py3` | — | Live Power Mac G4/G5 Open Firmware Connection Tester & Binary ROM/RAM Ripper. |
| `g5_quad_final_vbios_and_smu64k.py` | `core_daemon_or_cli` | `py3` | yes | g5_quad_final_vbios_and_smu64k.py — Ultra-safe final 2-item collector for PowerMac11,2: |
| [g5_quad_of_flight_recorder.py](../debug-suite/host/g5_quad_of_flight_recorder.py) | `core_daemon_or_cli` | `py3` | yes | Power Mac G5 Quad (`PowerMac11,2`, 4x PPC970MP, BootROM `5.2.7f1`) |
| `g5_quad_rip_remaining_nvm_and_silicon.py` | `core_daemon_or_cli` | `py3` | — | Steps 2 & 3 — Complete Power Mac G5 Quad (`PowerMac11,2`, BootROM `5.2.7f1`) |
| `g5_rip_all_nvm.py` | `mission_control_module` | `py3` | — | g5_rip_all_nvm.py — Live Read-Only Full-Board NVM, EEPROM & Hardware ID Ripper |
| [of_bootrom_unpacker.py](../devtools/host/of_bootrom_unpacker.py) | `core_daemon_or_cli` | `py3` | — | Apple PowerPC G5 BootROM Unpacker & Partition Extractor (`of_bootrom_unpacker.py`). |
| [of_decompile_subsystems.py](../devtools/host/of_decompile_subsystems.py) | `core_daemon_or_cli` | `py3` | — | High-Precision Offline Decompiler for Apple PowerMac12,1 / Q63 Open Firmware (`of_ram.bin`). |
| `of_dumpster_ddr2_rescue.py` | `core_daemon_or_cli` | `py3` | yes | Power Mac G5 Quad (PowerMac11,2) U4 DDR2 Dumpster Disassembler, SPD Validator Simulator & 4.5 GB Rescue Kit. |
| [of_dumpster_decompiler.py](../devtools/host/of_dumpster_decompiler.py) | `core_daemon_or_cli` | `py3` | — | PowerMac12,1 (Q63) BootROM 5.2.6f1 Full Analyzer & "### Dumpster ###" Decompiler |
| [of_fcode_tool.py](../devtools/host/of_fcode_tool.py) | `mission_control_module` | `py3` | — | IEEE 1275-1994 FCode Bytecode Detokenizer & PCI Option ROM Inspector (`of_fcode_tool.py`). |
| [of_full_symbolicator.py](../devtools/host/of_full_symbolicator.py) | `core_daemon_or_cli` | `py3` | — | Complete 5,471-Word FirmWorks Dictionary Extractor, Subroutine-Threaded Forth Decompiler, |
| [of_offline_sleuth.py](../devtools/host/of_offline_sleuth.py) | `core_daemon_or_cli` | `py3` | — | Offline Binary Archeology, Subroutine-Threaded Forth Decompiler & ELF Symbolicator |
| [of_osx_bootx_and_xnu_analyzer.py](../devtools/host/of_osx_bootx_and_xnu_analyzer.py) | `core_daemon_or_cli` | `py3` | yes | Power Mac G5 Quad (`PowerMac11,2`) OS X `10.5.8` `BootX` (`XCOFF32`), `mach_kernel` |
| `of_osx_sat_smu_kext_analyzer.py` | `core_daemon_or_cli` | `py3` | yes | of_osx_sat_smu_kext_analyzer.py — Offline Mach-O PPC32 Parser, Reloc Resolver, |
| [of_quad_527f1_analyzer.py](../devtools/host/of_quad_527f1_analyzer.py) | `core_daemon_or_cli` | `py3` | — | Power Mac G5 Quad (PowerMac11,2 / Q63) BootROM 5.2.7f1 & Live OF RAM Analyzer |
| `of_quad_embedded_satn_0051_diff.py` | `core_daemon_or_cli` | `py3` | yes | Offline Diff & Disassembly Analyzer: Quad SMU Embedded SATN v0051 vs Live CPU-Card SATN v0068 + SMU_SER_SEL TOSLINK Mux. |
| `of_quad_smu_64kb_analyzer.py` | `core_daemon_or_cli` | `py3` | yes | Offline Renesas M16C/28 Analyzer, Disassembler & iMac Diff Tool for Power Mac G5 Quad SMU. |
| [of_romtool.py](../devtools/host/of_romtool.py) | `mission_control_module` | `py3` | yes | OFC Apple PowerPC G5 Dual-Bank 1 MiB BootROM Unpacker, Repacker & Patcher |
| [of_satn_m16c_analyzer.py](../devtools/host/of_satn_m16c_analyzer.py) | `core_daemon_or_cli` | `py3` | yes | of_satn_m16c_analyzer.py - Complete Renesas M16C/26A "SATN" Firmware & CPU-Card SDB Analyzer |
| [of_smu_m16c_analyzer.py](../devtools/host/of_smu_m16c_analyzer.py) | `core_daemon_or_cli` | `py3` | — | Reusable Renesas M16C/60 & M16C/28 (M30280F8-LF) disassembler and Apple G5 SMU analyzer. |
| [of_smu_ronh_forth_decompiler.py](../devtools/host/of_smu_ronh_forth_decompiler.py) | `core_daemon_or_cli` | `py3` | — | Full offline decompiler for Apple G5 SMU "RONH" Forth-threaded SPU and ASM listing generator. |
| [of_unpack_bootrom_parcels.py](../devtools/host/of_unpack_bootrom_parcels.py) | `core_daemon_or_cli` | `py3` | — | BootROM Entry 2 Parcel Unpacker & Onboard ATI X600 Option ROM Detokenizer |
| `ofc_boot_stage1.py` | `core_daemon_or_cli` | `py3` | yes | OFC-Boot Stage-1 (`ofc_boot_stage1.py`) — Zero-Brick Virtual BootROM, |
| `ofc_g96_gpu_bringup.py` | `core_daemon_or_cli` | `py3` | yes | OFC Track 1 (`ofc_g96_gpu_bringup.py`) — PowerMac11,2 Secondary GPU (GeForce GT 120 / G96) |
| `ofc_spdif_optical_modem.py` | `core_daemon_or_cli` | `py3` | yes | Live Optical S/PDIF -> Astro A50 audio-modem probe & remaining Quad kext puller. |
| `quad_osx_sat_and_smu_ripper.py` | `core_daemon_or_cli` | `py2_py3` | yes | quad_osx_sat_and_smu_ripper.py — Dual-Mode Host Orchestrator + Remote Python 2.5.1 |
| [atombios_disasm.py](../sdk/agent_lib/atombios_disasm.py) | `promoted_lib` | `py3` | yes | ATI/AMD AtomBIOS command-table parser and bytecode disassembler. |
| [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) | `promoted_lib` | `py3` | yes | Unified Renesas M16C threaded-Forth decompiler for Apple G5 SMU RonH & SATN. |
| [macho_ppc_inspector.py](../sdk/agent_lib/macho_ppc_inspector.py) | `promoted_lib` | `py3` | yes | Fat/thin PPC32 Mach-O, MH_OBJECT relocation, XCOFF32 BootX, & PPC32 disassembler. |
| [schematic_pdf_scanner.py](../sdk/agent_lib/schematic_pdf_scanner.py) | `promoted_lib` | `py3` | yes | Zero-dependency Apple 820-xxxx vector schematic PDF text/netlist/IC scanner. |

### OS X 10.5/10.8 Kernel, Kexts, Bridges & Provisioning (`osx_kernel_kext_provisioning` — 32 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| [audit_gpu_kexts_10_8_5.py](../devtools/target/audit_gpu_kexts_10_8_5.py) | `audit_or_benchmark` | `py2_py3` | yes | tools/audit_gpu_kexts_10_8_5.py -- OFC v2.0.0 |
| [test_apple_native_services.py](../devtools/target/test_apple_native_services.py) | `audit_or_benchmark` | `py2_py3` | yes | tools/test_apple_native_services.py -- OFC v2.0.0 |
| `audit_darwin12_to_darwin13_stepping_stone.py` | `audit_or_benchmark` | `py3` | yes | audit_darwin12_to_darwin13_stepping_stone.py |
| `audit_ml_10_8_5_ofc1_suite.py` | `audit_or_benchmark` | `py2_py3` | yes | audit_ml_10_8_5_ofc1_suite.py |
| `audit_ml_ppc_kernel_and_reroute.py` | `audit_or_benchmark` | `py3` | yes | Offline Deep Analyzer for ML-PPC-alpha-r3c.dmg (Mountain Lion 10.8.5 PPC): |
| `audit_ml_ppc_kxld_abi_and_boot_blockers.py` | `audit_or_benchmark` | `py3` | yes | OFC Task 67 / WP-1 (`audit_ml_ppc_kxld_abi_and_boot_blockers.py`) — |
| `audit_ml_ppc_reroute64_and_970mp_traps.py` | `audit_or_benchmark` | `py3` | yes | audit_ml_ppc_reroute64_and_970mp_traps.py |
| `audit_phase2_ml_ppc_45gb_and_disk0s5.py` | `audit_or_benchmark` | `py3` | yes | audit_phase2_ml_ppc_45gb_and_disk0s5.py |
| `audit_phase2_ml_ppc_vs_bios_v2.py` | `audit_or_benchmark` | `py3` | yes | audit_phase2_ml_ppc_vs_bios_v2.py |
| `audit_quad_osx_boot_and_kexts.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_osx_boot_and_kexts.py |
| `audit_reroute64_patch_sites.py` | `audit_or_benchmark` | `py3` | yes | audit_reroute64_patch_sites.py |
| `boot_quad_ml_10_8_5_ofc1.py` | `mission_control_module` | `py3` | yes | boot_quad_ml_10_8_5_ofc1.py |
| `build_ofc_ml_10_8_5_community_dmg.py` | `mission_control_module` | `py3` | yes | build_ofc_ml_10_8_5_community_dmg.py |
| `build_reroute64_tuning_and_sse4_cave.py` | `core_daemon_or_cli` | `py3` | yes | build_reroute64_tuning_and_sse4_cave.py |
| `deepdive_reroute64_dispatch.py` | `core_daemon_or_cli` | `py3` | yes | deepdive_reroute64_dispatch.py |
| `extract_ml_ppc_dmg_core.py` | `core_daemon_or_cli` | `py3` | yes | Surgical UDIF (koly/blkx) + APM + HFS+/HFSX + decmpfs extractor for ML-PPC-alpha-r3c.dmg. |
| [ofc_ml_10_8_5_ofc1_provisioner.py](../installer/ofc_ml_10_8_5_ofc1_provisioner.py) | `mission_control_module` | `py3` | yes | OFC WP-2 (`ofc_ml_10_8_5_ofc1_provisioner.py`) — |
| `ofc_ml_10_8_5_wifi_and_tls_doctor.py` | `mission_control_module` | `py2_py3` | yes | OFC Package C (`ofc_ml_10_8_5_wifi_and_tls_doctor.py`) |
| `ofc_ml_ppc_quad_port_kit.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 32 (`ofc_ml_ppc_quad_port_kit.py`) — Strictly Read-Only |
| `ofc_phase2_ml_ppc_installer.py` | `core_daemon_or_cli` | `py3` | yes | OFC Task 48 (`ofc_phase2_ml_ppc_installer.py`) — Phase 2 Ready-to-Run |
| `ofc_single_cable_installer.py` | `mission_control_module` | `py3` | yes | ofc_single_cable_installer.py |
| [ofc_xnu_slppc_dualboot_builder.py](../installer/ofc_xnu_slppc_dualboot_builder.py) | `core_daemon_or_cli` | `py3` | yes | OFC Engineering Task 25 (`ofc_xnu_slppc_dualboot_builder.py`) — Non-Destructive |
| [recover_reroute64_symbols.py](../devtools/host/recover_reroute64_symbols.py) | `core_daemon_or_cli` | `py3` | yes | recover_reroute64_symbols.py |
| [stage_macports_ppc_binary_pkgs.py](../build-system/target-ppc/stage_macports_ppc_binary_pkgs.py) | `mission_control_module` | `py3` | yes | stage_macports_ppc_binary_pkgs.py |
| [stage_ppc_devtools_and_kext_sdk.py](../build-system/target-ppc/stage_ppc_devtools_and_kext_sdk.py) | `mission_control_module` | `py3` | yes | OFC Track 2 (`stage_ppc_devtools_and_kext_sdk.py`) — PPC-Native Devtools & |
| `verify_altivec_string_gfx_kernels.py` | `audit_or_benchmark` | `py3` | yes | verify_altivec_string_gfx_kernels.py |
| `verify_crypto_970_kernels.py` | `audit_or_benchmark` | `py3` | yes | verify_crypto_970_kernels.py |
| [audit_gpu_kexts_10_8_5.py](../devtools/target/audit_gpu_kexts_10_8_5.py) | `audit_or_benchmark` | `py2_py3` | yes | tools/audit_gpu_kexts_10_8_5.py -- OFC v2.0.0 |
| `imac_console_bridge.py` | `core_daemon_or_cli` | `py3` | yes | imac_console_bridge.py |
| [ofc_osx_system_accelerator.py](../osx-10.8.5-ofc/ofc_osx_system_accelerator.py) | `core_daemon_or_cli` | `py2_py3` | yes | ofc_osx_system_accelerator.py -- Portable OS X 10.8.5-OFC1 system-level |
| `serve_imac_10_8_5_http_installer.py` | `core_daemon_or_cli` | `py3` | yes | serve_imac_10_8_5_http_installer.py |
| [test_apple_native_services.py](../devtools/target/test_apple_native_services.py) | `audit_or_benchmark` | `py2_py3` | yes | tools/test_apple_native_services.py -- OFC v2.0.0 |

### Mach, KDP, CoreDump, Thermal & Waitchain Debugging (`mach_kdp_perf_debugging` — 14 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `build_ofc_bios_v2_coredump_vault.py` | `core_daemon_or_cli` | `py2_py3` | yes | OFC Task 55C (`build_ofc_bios_v2_coredump_vault.py`) — Zero-HFS+-Corruption |
| `ofc_bugreport.py` | `mission_control_module` | `py2_py3` | yes | ofc_bugreport.py |
| [ofc_coredump_browser.py](../debug-suite/host/ofc_coredump_browser.py) | `mission_control_module` | `py3` | yes | ofc_coredump_browser.py |
| [ofc_fast_mach_hist.py](../debug-suite/target/ofc_fast_mach_hist.py) | `mission_control_module` | `py2_py3` | — | ofc_fast_mach_hist.py (Python 2.6.1 on-target, PPC32 Darwin) |
| [ofc_kdp_debugger.py](../debug-suite/host/ofc_kdp_debugger.py) | `mission_control_module` | `py3` | yes | ofc_kdp_debugger.py |
| [ofc_mach_debugger.py](../debug-suite/host/ofc_mach_debugger.py) | `mission_control_module` | `py2_py3` | yes | ofc_mach_debugger.py |
| [ofc_quad_lcs_health_suite.py](../devtools/target/ofc_quad_lcs_health_suite.py) | `mission_control_module` | `py3` | yes | OFC Thread C (`ofc_quad_lcs_health_suite.py`) — Community Power Mac G5 Quad |
| [run_mach_histogram.py](../debug-suite/host/run_mach_histogram.py) | `core_daemon_or_cli` | `py3` | — | run_mach_histogram.py |
| [osx_waitchain_triage.py](../sdk/agent_lib/osx_waitchain_triage.py) | `promoted_lib` | `py2_py3` | yes | Offline OS X [OFC_LAG]/thermal/sample waitchain triage & Py2.6 PPC32 Mach watcher. |
| [ofc_card_affinity_balancer.py](../osx-10.8.5-ofc/ofc_card_affinity_balancer.py) | `core_daemon_or_cli` | `py2_py3` | — | ofc_card_affinity_balancer.py |
| [ofc_coreaudio_health.py](../debug-suite/target/ofc_coreaudio_health.py) | `core_daemon_or_cli` | `py3` | — | ofc_coreaudio_health.py — System-wide CoreAudio & AppleOnyxAudio health inspector |
| [ofc_fast_mach_hist.py](../debug-suite/target/ofc_fast_mach_hist.py) | `core_daemon_or_cli` | `py2_py3` | — | ofc_fast_mach_hist.py v2 (Python 2.6.1 + 3.x safe, PPC32 Darwin) |
| [ofc_safe_reboot.py](../mission-control/ofc_safe_reboot.py) | `core_daemon_or_cli` | `py3` | yes | ofc_safe_reboot.py — Thermal-Safe Warm-Reboot Gate for PowerMac11,2 (G5 Quad). |
| `test_ofc_thermal_guard.py` | `audit_or_benchmark` | `py3` | — | test_ofc_thermal_guard.py — Offline Unit Tests for `ofc_thermal_guard.py`. |

### OFC-Net Browser, TLS Proxy, Video Bridge & Waves (`ofc_net_browser_tls_video` — 12 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `ofc_powerfox_fix_loop.py` | `core_daemon_or_cli` | `py3` | yes | ofc_powerfox_fix_loop.py |
| `ofc_powerfox_profiler.py` | `core_daemon_or_cli` | `py2_py3` | yes | ofc_powerfox_profiler.py |
| `ofc_tls_local_ca.py` | `mission_control_module` | `py2_py3` | yes | ofc_tls_local_ca.py |
| `ofc_tls_proxy_daemon.py` | `mission_control_module` | `py2_py3` | yes | ofc_tls_proxy_daemon.py |
| `audit_w16_live_build.py` | `audit_or_benchmark` | `py3` | — | Forensic W17 Audit: |
| `audit_w17_exact.py` | `audit_or_benchmark` | `py3` | — |  |
| `build_ofc_net_icons.py` | `core_daemon_or_cli` | `py3` | yes | Pure-stdlib icon pack generator for OFC-Net (`basilisk/branding/ofc-net/`). |
| `deploy_synced_vidplay_and_bridge.py` | `core_daemon_or_cli` | `py3` | — | Rebuild A/V-synced ofc-vidplay, deploy vidplay + universal bridge + video-offload.user.js, and verify. |
| [ofc_imac_g5_profile_tune.py](../osx-10.8.5-ofc/ofc_imac_g5_profile_tune.py) | `core_daemon_or_cli` | `py2_py3` | yes | tools/ofc_imac_g5_profile_tune.py -- Hardware-aware OFC-Net single-core PPC970FX |
| [ofc_net_regression_bench.py](../ofc-net/ofc_net_regression_bench.py) | `core_daemon_or_cli` | `py2_py3` | — | ofc_net_regression_bench.py v2.1 — Standardized, hygiene-enforced OFC-Net |
| [ofc_yt_bridge.py](../ofc-net/vidplay/ofc_yt_bridge.py) | `core_daemon_or_cli` | `py3` | — | ofc_yt_bridge.py — Universal External Video Bridge for OFC-Net (Wave 16/17). |
| `test_ofc_net_tls_matrix.py` | `mission_control_module` | `py3` | yes | Local mocked TLS/HTTPS ground-truth test matrix for OFC-Net. |

### <THIRD_PARTY_GAME> / <THIRD_PARTY_GAME> PPC & Wine/X11 Gaming Port (`onlink_uplink_gaming_port` — 13 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `audit_uplink_native_assets_and_paths.py` | `audit_or_benchmark` | `py3` | — |  |
| `build_and_deploy_onlink_app.py` | `core_daemon_or_cli` | `py3` | — | Generate multi-size macOS .icns from assets/onlink_uplink_icon.png and deploy /Applications/<THIRD_PARTY_GAME>.app + Dock pin. |
| `build_and_deploy_x11_onlink_launcher.py` | `core_daemon_or_cli` | `py3` | — |  |
| `build_and_test_appledri_swap.py` | `core_daemon_or_cli` | `py3` | — |  |
| `build_libmikmod_audioqueue_ppc.py` | `core_daemon_or_cli` | `py3` | — |  |
| `deploy_and_test_uplink_native.py` | `core_daemon_or_cli` | `py3` | — |  |
| `deploy_and_test_x11_263.py` | `core_daemon_or_cli` | `py3` | — |  |
| `deploy_and_verify_final_onlink.py` | `core_daemon_or_cli` | `py3` | — |  |
| `deploy_native_onlink_launcher.py` | `core_daemon_or_cli` | `py3` | — | Compile native Cocoa <THIRD_PARTY_GAME>-launcher in WSL2, deploy to /Applications/<THIRD_PARTY_GAME>.app, and kill Wine zombies. |
| `deploy_onlink_backingstore_gl.py` | `core_daemon_or_cli` | `py3` | — |  |
| `deploy_x11_263_libs_and_test.py` | `core_daemon_or_cli` | `py3` | — |  |
| `verify_onlink_30fps_gw.py` | `audit_or_benchmark` | `py3` | — |  |
| `verify_uplink_native_opts.py` | `audit_or_benchmark` | `py3` | — |  |

### Local Agent (ofc-local-agent), RLVR, QLoRA & Hybrid Grid (`local_agent_rlvr_grid` — 37 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `bench_blind_llamacpp.py` | `audit_or_benchmark` | `py3` | — | Blind 319-case corpus benchmark runner against llama-server (OpenAI /v1/chat/completions). |
| `bench_boundaries_live.py` | `audit_or_benchmark` | `py3` | — | Visible two-way console boundary test for Qwen3 8B on real OFC questions. |
| `bench_compare_models.py` | `audit_or_benchmark` | `py3` | — | Head-to-head A/B benchmark: qwen3:8b (think=False + Forth 1-shot) vs qwen2.5-coder:14b (8K ctx). |
| `bench_cp3.py` | `audit_or_benchmark` | `py3` | — | CP3 speed, accuracy, grounding, and VRAM benchmark for ofc-local-agent (Qwen3 8B). |
| `bench_eval_clean_116.py` | `audit_or_benchmark` | `py3` | — | bench_eval_clean_116.py — High-resolution leak-free holdout benchmark (`OFC-EvalClean-116` + 3 hard buckets). |
| `bench_fsm_ablation.py` | `audit_or_benchmark` | `py3` | — | 4-Config Apples-to-Apples FSM & Recursive Pipeline Ablation on W1-W10. |
| `bench_grid_scaling_4_8_16.py` | `audit_or_benchmark` | `py3` | — | Scientific Scaling Experiment: 4 vs 8 vs 16 micro-classifiers in front of qwen3:8b (temp=0.0). |
| `bench_grid_sweep.py` | `audit_or_benchmark` | `py3` | — | Train 2 extra tiny micro-models (#4 output_kind, #5 complexity_gate) and run a |
| `bench_hardsuite_v3.py` | `audit_or_benchmark` | `py3` | — | HardSuite-v3: 8 high-signal differentiating blind tests (H1-H8) with exact Python oracles. |
| `bench_pre_ft_blind.py` | `audit_or_benchmark` | `py3` | — | Blind Pre-Fine-Tuning Low-Water-Mark Benchmark (all exported OFC_TRAIN_CASE rows). |
| `bench_proposal_b_llamacpp.py` | `audit_or_benchmark` | `py3` | — | Proposal B benchmark: GRID_10_SURGICAL + deterministic pre-facts + 1 targeted loopback. |
| `bench_proposal_b_ollama.py` | `audit_or_benchmark` | `py3` | — | Proposal B benchmark for Ollama models: GRID_10_SURGICAL + deterministic pre-facts + 1 targeted loopback. |
| `bench_shootout.py` | `audit_or_benchmark` | `py3` | — | Apples-to-apples series shootout runner reusing bench_wide_ab.py TESTS & auto_score. |
| `bench_staged_coder14b.py` | `audit_or_benchmark` | `py3` | — | Benchmark: Micro-Grid (105.5 KB, 0 MB VRAM) + Deterministic Verifier Gate in front of qwen2.5-coder:14b. |
| `bench_t1_6_llama_cpp.py` | `audit_or_benchmark` | `py3` | — | T1-T6 benchmark runner for llama-server (OpenAI /v1/chat/completions). |
| `bench_t1_6_model.py` | `audit_or_benchmark` | `py3` | — | Reusable T1-T6 boundary test runner for any Ollama model. |
| `bench_v2_20tests.py` | `audit_or_benchmark` | `py3` | — | Expanded 20-test deterministic v2 benchmark (W1-W20) across 6 micro-grid configs. |
| `bench_w1_20_llamacpp.py` | `audit_or_benchmark` | `py3` | — | Apples-to-apples W1-W20 benchmark runner against llama-server (GRID_10_SURGICAL). |
| `bench_w1_20_ollama.py` | `audit_or_benchmark` | `py3` | — | Apples-to-apples W1-W20 benchmark runner for any Ollama model (GRID_10_SURGICAL). |
| `bench_wide_ab.py` | `audit_or_benchmark` | `py2_py3` | — | Wide 10-test A/B benchmark: qwen3:8b (16K, think=False) vs qwen2.5-coder:14b (8K). |
| `bench_yarn_2x2.py` | `audit_or_benchmark` | `py3` | — | 2x2 YaRN benchmark on qwen3.5:9b (llama-server.exe): |
| `deterministic_verifier.py` | `core_daemon_or_cli` | `py2_py3` | yes | Pure-stdlib deterministic pre-facts & post-output verifier (0 MB VRAM, <2 ms). |
| `escalation_context.py` | `core_daemon_or_cli` | `py3` | yes | escalation_context.py — Configurable context compaction & forwarding packet builder for 35B/team escalation. |
| `eval_qwen35_9b_grpo.py` | `audit_or_benchmark` | `py3` | — | Direct PEFT evaluation of Qwen/Qwen3.5-9B + GRPO LoRA adapter in WSL2. |
| `bench_v4_routed.py` | `audit_or_benchmark` | `py3` | — | bench_v4_routed.py — Full end-to-end Hybrid Grid v4 Routed Architecture benchmark! |
| `bench_v5_routed.py` | `audit_or_benchmark` | `py3` | — | bench_v5_routed.py — Apples-to-apples Hybrid Grid v5 Routed Benchmark (R3 fast + compacted 35B escalate). |
| `bench_v6_cascade.py` | `audit_or_benchmark` | `py3` | — | bench_v6_cascade.py — Live benchmark of the V6 verifier-triggered cascade (R3 fast -> 35B compacted ONLY on fail). |
| `grid_batch_scan.py` | `core_daemon_or_cli` | `py3` | — | grid_batch_scan.py — Mode B Standby Full-GPU Batch Orchestrator for OFC Hybrid Grid v3. |
| `layer0_det.py` | `core_daemon_or_cli` | `py3` | yes | layer0_det.py — Layer 0 Deterministic CPU Core for OFC Hybrid Grid v3 (0 MB VRAM, 100% exact). |
| `neural_tiles.py` | `core_daemon_or_cli` | `py3` | — | neural_tiles.py — Single-process Co-Resident Neural Grid (Mode A) for OFC Hybrid Grid v3. |
| `query_grid.py` | `core_daemon_or_cli` | `py3` | — | query_grid.py — Hybrid semantic (BAAI/bge-small-en-v1.5 d=384) + lexical/hex RAG + Layer 0 checks. |
| `train_and_bench_router.py` | `audit_or_benchmark` | `py3` | — | train_and_bench_router.py — Merge 1,134 fuzzy router cases, benchmark Stage-0 baseline, |
| `micro_grid.py` | `core_daemon_or_cli` | `py3` | — | Reusable OFC Micro-Grid pre-stage pipeline (GRID_10_SURGICAL, ~131 KB, 0 MB VRAM). |
| `qwen_agent_bridge.py` | `core_daemon_or_cli` | `py3` | yes | qwen_agent_bridge.py — Sandboxed Tool-Calling & Team-Escalation Bridge for Qwen3.5-9B+GRPO-R2. |
| `server.py` | `core_daemon_or_cli` | `py3` | yes | ofc-local-agent: Pure-stdlib Python stdio MCP server for OFC (WP2/WP3). |
| `shootout_r3_vs_r2.py` | `audit_or_benchmark` | `py3` | — | shootout_r3_vs_r2.py — Apples-to-apples held-out eval shootout (m16c + u4_cpc945 + strict_json). |
| `eval_qwen_champion_recent_bugs.py` | `audit_or_benchmark` | `py3` | yes | Blind debugging benchmark for local Qwen champion (`ofc_qwen35_9b_grpo_lora_r3.gguf`). |

### Release Packaging, Auditing, Tooling & Hygiene (`release_packaging_and_hygiene` — 49 reusable)

| Script | Tier | Compat | Selftest | Summary |
|---|---|---|:---:|---|
| `audit_526f1_vs_527f1_diff_atlas.py` | `audit_or_benchmark` | `py3` | yes | audit_526f1_vs_527f1_diff_atlas.py |
| `audit_of_entry1_memory_and_highmem_45gb.py` | `audit_or_benchmark` | `py3` | yes | audit_of_entry1_memory_and_highmem_45gb.py |
| `audit_post_10_8_candidates.py` | `audit_or_benchmark` | `py3` | yes | audit_post_10_8_candidates.py |
| `audit_quad_bcm5714_and_u4_captures.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_bcm5714_and_u4_captures.py |
| `audit_quad_thermal_profile_and_bcm_dir.py` | `audit_or_benchmark` | `py3` | yes | audit_quad_thermal_profile_and_bcm_dir.py |
| `audit_training_corpus_accuracy.py` | `audit_or_benchmark` | `py3` | yes | audit_training_corpus_accuracy.py |
| `build_icon_and_shortcut.py` | `core_daemon_or_cli` | `py3` | — | Generates the retro-neon `ofc_icon.ico` (64x64 PNG-in-ICO) for OFC Mission Control v2.2 |
| `build_master_breakthroughs_index.py` | `core_daemon_or_cli` | `py3` | yes | build_master_breakthroughs_index.py |
| `build_ofc_complete_binary_atlas.py` | `core_daemon_or_cli` | `py3` | yes | build_ofc_complete_binary_atlas.py |
| `build_ofc_developer_bundle.py` | `mission_control_module` | `py3` | yes | build_ofc_developer_bundle.py |
| `build_ofc_lsi_7104ep_probe.py` | `core_daemon_or_cli` | `py3` | yes | OFC WP-LSI-FPROBE (`build_ofc_lsi_7104ep_probe.py`) — |
| `build_ofc_ssh_elf_scaffold.py` | `core_daemon_or_cli` | `py3` | yes | build_ofc_ssh_elf_scaffold.py |
| `build_ppc970_altivec_opt_pack.py` | `core_daemon_or_cli` | `py3` | yes | build_ppc970_altivec_opt_pack.py |
| `build_quad_capture_checksum_index.py` | `core_daemon_or_cli` | `py3` | yes | build_quad_capture_checksum_index.py |
| `g5_fishing_sweep.py` | `core_daemon_or_cli` | `py3` | — | g5_fishing_sweep.py — Safe Read-Only Extended Silicon & Open Firmware Sweep |
| `g5_quad_blitz_rip.py` | `core_daemon_or_cli` | `py3` | yes | g5_quad_blitz_rip.py — Thermal-Safe <20s One-Shot Cold-Boot Blitz Ripper & Auto-Shutdown |
| `g5_quad_finish_rip_and_boot_osx.py` | `core_daemon_or_cli` | `py3` | yes | g5_quad_finish_rip_and_boot_osx.py — Watchdog-Safe (<38s hard cap) Stage 4 + Stage 5 + |
| `gitlab_sync.py` | `core_daemon_or_cli` | `py3` | — | Standalone GitLab repository helper for OFC using Windows Credential Manager. |
| `of_quad_ram_dt_and_nooks_crawler.py` | `core_daemon_or_cli` | `py3` | — | Power Mac G5 Quad (PowerMac11,2 / Q63) Complete In-RAM Device Tree, Vocabulary, |
| `ofc_amp_browser_accel.py` | `core_daemon_or_cli` | `py2_py3` | yes | ofc_amp_browser_accel.py |
| [ofc_chiptune_synth.py](../mission-control/ofc_chiptune_synth.py) | `core_daemon_or_cli` | `py3` | — | OFC Retro Chiptune & Demoscene Audio Synthesizer (`ofc_chiptune_synth.py`). |
| [ofc_deep_dependency_debugger.py](../debug-suite/host/ofc_deep_dependency_debugger.py) | `core_daemon_or_cli` | `py2_py3` | yes | ofc_deep_dependency_debugger.py |
| `ofc_js_tracker_shield_and_jit_lab.py` | `core_daemon_or_cli` | `py3` | yes | ofc_js_tracker_shield_and_jit_lab.py |
| `ofc_osx_optical_boot_beacon.py` | `core_daemon_or_cli` | `py2_py3` | yes | OFC Task 40 (`ofc_osx_optical_boot_beacon.py`) — Mac OS X 10.5.8 / 10.8.5 |
| [ofc_ppc_cross_os_bench.py](../devtools/target/ofc_ppc_cross_os_bench.py) | `core_daemon_or_cli` | `py2_py3` | yes | ofc_ppc_cross_os_bench.py |
| `ofc_rdp_console_capture.py` | `core_daemon_or_cli` | `py3` | yes | ofc_rdp_console_capture.py |
| [ofc_supervisor.py](../mission-control/ofc_supervisor.py) | `core_daemon_or_cli` | `py3` | yes | OFC Self-Contained Supervisor & Heartbeat Watchdog (`ofc_supervisor.py`) |
| [ofc_targets.py](../mission-control/ofc_targets.py) | `core_daemon_or_cli` | `py3` | yes | ofc_targets.py — Multi-Target Registry, Resolver & Cross-Model Safety Guard. |
| `ofc_tls_ab_proxy.py` | `core_daemon_or_cli` | `py2_py3` | yes | ofc_tls_ab_proxy.py |
| `ofc_tracker_defense_pack.py` | `core_daemon_or_cli` | `py2_py3` | yes | ofc_tracker_defense_pack.py |
| `ofc_train_case_harvester.py` | `core_daemon_or_cli` | `py3` | yes | OFC Round-2 (`ofc_train_case_harvester.py`) — Pure-Stdlib `OFC_TRAIN_CASE` |
| [ofc_universal_gpu_pkg.py](../installer/ofc_universal_gpu_pkg.py) | `core_daemon_or_cli` | `py3` | yes | OFC Track 1 (`ofc_universal_gpu_pkg.py`) — Universal Arbitrary PCIe GPU Support, |
| `patch_coregraphics_aa_cubeto_nan.py` | `core_daemon_or_cli` | `py2_py3` | yes | patch_coregraphics_aa_cubeto_nan.py |
| `patch_coregraphics_ws_sprobe.py` | `core_daemon_or_cli` | `py3` | yes | patch_coregraphics_ws_sprobe.py |
| `patch_xul_shashkey.py` | `core_daemon_or_cli` | `py2_py3` | yes | patch_xul_shashkey.py |
| `pull_quad_osx_boot_and_platform.py` | `core_daemon_or_cli` | `py3` | — | Step 1 (Mac OS X 10.5.8 Live SSH Extraction): |
| `restore_quad_osx_boot.py` | `mission_control_module` | `py3` | yes | restore_quad_osx_boot.py — Instant, Physical-Flash-Verified OS X Boot Restorer for PowerMac11,2. |
| `test_bios_v2_1_multi_mac_dt_sim.py` | `mission_control_module` | `py3` | yes | test_bios_v2_1_multi_mac_dt_sim.py |
| `verify_filter_processing_altivec.py` | `audit_or_benchmark` | `py3` | yes | verify_filter_processing_altivec.py |
| `verify_quad_45gb_live.py` | `audit_or_benchmark` | `py3` | yes | verify_quad_45gb_live.py |
| [__init__.py](../sdk/agent_lib/__init__.py) | `promoted_lib` | `py3` | yes | tools.agent_lib — Canonical reusable Python toolkit for OFC agents. |
| [__main__.py](../sdk/agent_lib/__main__.py) | `promoted_lib` | `py3` | yes | Enable `python -m tools.agent_lib --selftest` execution. |
| [query_toolkit.py](../sdk/agent_lib/query_toolkit.py) | `promoted_lib` | `py3` | yes | Tier-ranked search CLI & Python API over tools/agent_script_index.json. |
| `build_agent_script_library.py` | `core_daemon_or_cli` | `py2_py3` | yes | Deterministic auto-indexer for all Python scripts in the OFC repository. |
| `compare_sat_cards_ab.py` | `audit_or_benchmark` | `py3` | — |  |
| `deploy_xkb_and_start_x11.py` | `core_daemon_or_cli` | `py3` | — |  |
| `verify_gl_exact_diff.py` | `audit_or_benchmark` | `py3` | — |  |
| `verify_gl_patch_and_xwin.py` | `audit_or_benchmark` | `py3` | — |  |
| `verify_un_v6_gfx_opts.py` | `audit_or_benchmark` | `py3` | — |  |

## 4. Archived & One-Off Scratch Rollup

All one-off probes and rescued session scratch scripts remain searchable via `query_toolkit.py --include-archived`
and are fully enumerated in `agent_script_index.json`.

| Bucket | Archived / One-Off `.py` Count |
|---|---:|
| `captures/thread_collateral_archive_20261224` | 381 |
| `tools` | 278 |
| `.agents` | 35 |
| `captures/ml_ppc_ofc1_build` | 17 |
| `dist` | 15 |
| `live_session` | 10 |
| `captures/ml_ppc_quad_port_build` | 4 |
| `captures/ofc_bios_v2_build` | 1 |
| `captures/spdif_astro_a50_probe` | 1 |

### `superseded_by` Crosswalk (Promoted Replacements)

| Archived / Original Script | Canonical Replacement |
|---|---|
| `captures/thread_collateral_archive_20261224/main_thread_cf137008/scripts_and_configs/decode_live_spd.py` | [ddr2_spd_decoder.py](../sdk/agent_lib/ddr2_spd_decoder.py) |
| `captures/thread_collateral_archive_20261224/main_thread_cf137008/scripts_and_configs/ofc_live_mach_watcher.py` | [osx_waitchain_triage.py](../sdk/agent_lib/osx_waitchain_triage.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/0b5900b3/scratch/analyze_waitchain.py` | [osx_waitchain_triage.py](../sdk/agent_lib/osx_waitchain_triage.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/15808f03/scratch/verify_forth_packets.py` | [forth_vm_net_sim.py](../sdk/agent_lib/forth_vm_net_sim.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/1c60a4ba/scratch/scan_schematic.py` | [schematic_pdf_scanner.py](../sdk/agent_lib/schematic_pdf_scanner.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/373d4bf0/scratch/verify_atom_ops.py` | [atombios_disasm.py](../sdk/agent_lib/atombios_disasm.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/6d67819d/scratch/analyze_iondrv_and_nv.py` | [macho_ppc_inspector.py](../sdk/agent_lib/macho_ppc_inspector.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/85025bd5/scratch/decompile_all_satn.py` | [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/85025bd5/scratch/decompile_satn_forth.py` | [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/9ae1bad2/scratch/analyze_bootx_and_xnu.py` | [macho_ppc_inspector.py](../sdk/agent_lib/macho_ppc_inspector.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/feabb4c7/scratch/decompile_ronh_forth.py` | [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) |
| `captures/thread_collateral_archive_20261224/subagents_and_earlier_threads/feabb4c7/scratch/decompile_ronh_v2.py` | [m16c_forth_decompiler.py](../sdk/agent_lib/m16c_forth_decompiler.py) |
