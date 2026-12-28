# `tools/agent_lib` — Canonical OFC Agent Python Library

Pure Python 3 standard-library primitives promoted and deduplicated from the highest-value scripts across the OFC repository and `captures/thread_collateral_archive_20261224/`. Every module supports both Python imports and standalone CLI (`--selftest`).

Run all module selftests:
```powershell
python -m tools.agent_lib --selftest
```

Search all ~960 indexed Python scripts across the repo:
```powershell
python tools/agent_lib/query_toolkit.py ddr2 spd
python tools/agent_lib/query_toolkit.py ronh satn --include-archived
python tools/agent_lib/query_toolkit.py --domain mach_kdp_perf_debugging --selftest-only
```

Rebuild the index and master catalog (`docs/187_OFC_Agent_Python_Toolkit_Catalog.md`):
```powershell
python tools/build_agent_script_library.py --write
```

## Canonical Modules (`v1.0.0`)

| Module | Domain | Key API / CLI |
|---|---|---|
| `forth_vm_net_sim.py` | `of_nvram_bios_netboot` | `MiniOFForthVM`, `ipv4_checksum`, `build_arp_request`, `build_udp_ipv4_frame`, `verify_frame_invariants` / `--eval` |
| `m16c_forth_decompiler.py` | `rom_fcode_smu_disasm` | `decompile_ronh`, `scan_ronh_headers`, `decompile_satn`, `scan_satn_headers` / `--mode {ronh,satn} --input <bin>` |
| `macho_ppc_inspector.py` | `rom_fcode_smu_disasm` | `extract_ppc_slice`, `MachOPPC`, `parse_xcoff32`, `disasm_ppc_insn` / `--input <bin> [--symbols|--disasm-sym]` |
| `atombios_disasm.py` | `rom_fcode_smu_disasm` | `OP_NAMES`, `disasm_atom_table`, `parse_atom_rom_tables` / `--rom <path> [--table <idx>]` |
| `schematic_pdf_scanner.py` | `rom_fcode_smu_disasm` | `parse_pdf_objects`, `extract_pdf_pages`, `search_pdf_keywords` / `--pdf <path> [--search <rx>] [--page <n>]` |
| `ddr2_spd_decoder.py` | `of_nvram_bios_netboot` | `decode_spd_block`, `decode_dimm_info_blob`, `parse_ioreg_memory_output` / `--bin <bin>` or `--ioreg-file <txt>` |
| `osx_waitchain_triage.py` | `mach_kdp_perf_debugging` | `summarize_ofc_lag_text`, `summarize_thermal_timeline_text`, `summarize_sample_waitchains`, `get_remote_mach_watcher_py26_script` |
| `query_toolkit.py` | `release_packaging_and_hygiene` | `search_scripts`, `load_index` / `<keywords...> [--domain] [--tier] [--include-archived]` |
