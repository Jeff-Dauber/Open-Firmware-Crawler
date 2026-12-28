#!/usr/bin/env python3
"""tools.agent_lib — Canonical reusable Python toolkit for OFC agents.

Pure Python 3 standard-library modules promoted and deduplicated from the
highest-value reverse-engineering, simulation, parsing, and triage scripts
across the OFC repository and archived session collateral.

Quick CLI check:
    python -m tools.agent_lib --selftest
"""
from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any, Dict

VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[2]

MODULES: Dict[str, Dict[str, str]] = {
    "forth_vm_net_sim": {
        "domain": "of_nvram_bios_netboot",
        "summary": "IEEE-1275 Forth VM simulator & RFC-791/ARP/UDP raw frame verifier.",
    },
    "m16c_forth_decompiler": {
        "domain": "rom_fcode_smu_disasm",
        "summary": "Unified Renesas M16C threaded-Forth decompiler for SMU RonH (64 KB) & SATN (16 KB).",
    },
    "macho_ppc_inspector": {
        "domain": "rom_fcode_smu_disasm",
        "summary": "Fat/thin PPC32 Mach-O, MH_OBJECT relocation, XCOFF32 BootX, & PPC32 instruction decoder.",
    },
    "atombios_disasm": {
        "domain": "rom_fcode_smu_disasm",
        "summary": "ATI/AMD AtomBIOS command-table parser and bytecode disassembler.",
    },
    "schematic_pdf_scanner": {
        "domain": "rom_fcode_smu_disasm",
        "summary": "Zero-dependency Apple 820-xxxx vector schematic PDF text/IC/netlist scanner.",
    },
    "ddr2_spd_decoder": {
        "domain": "of_nvram_bios_netboot",
        "summary": "JEDEC DDR2 SPD, G5 8-slot dimm-info (1024 B), and ioreg memory decoder.",
    },
    "osx_waitchain_triage": {
        "domain": "mach_kdp_perf_debugging",
        "summary": "Offline [OFC_LAG]/thermal/sample waitchain triage & Py2.6 PPC32 Mach watcher generator.",
    },
    "query_toolkit": {
        "domain": "release_packaging_and_hygiene",
        "summary": "Tier-ranked search CLI & API over tools/agent_script_index.json.",
    },
}


def run_all_selftests() -> Dict[str, Any]:
    """Import and execute selftest() across all 8 canonical modules."""
    results: Dict[str, Any] = {}
    all_ok = True
    for name in MODULES:
        fqn = f"tools.agent_lib.{name}"
        try:
            mod = importlib.import_module(fqn)
            res = mod.selftest()
            ok = bool(res.get("ok", True)) if isinstance(res, dict) else bool(res)
            results[name] = {"ok": ok, "detail": res}
            if not ok:
                all_ok = False
        except Exception as exc:
            all_ok = False
            results[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"version": VERSION, "ok": all_ok, "passed": sum(1 for v in results.values() if v["ok"]), "total": len(MODULES), "modules": results}


def main() -> int:
    ap = argparse.ArgumentParser(description="OFC canonical agent Python library")
    ap.add_argument("--selftest", action="store_true", help="Run all 8 submodule selftests")
    ap.add_argument("--list", action="store_true", help="List promoted modules")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.selftest:
        report = run_all_selftests()
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            for k, v in report["modules"].items():
                status = "PASS" if v["ok"] else "FAIL"
                print(f"[{status}] {k}: {v.get('error', 'ok')}")
            print(f"Summary: {report['passed']}/{report['total']} PASS")
        return 0 if report["ok"] else 1

    if args.json:
        print(json.dumps({"version": VERSION, "modules": MODULES}, indent=2))
    else:
        print(f"tools.agent_lib v{VERSION} ({len(MODULES)} modules)")
        for name, meta in MODULES.items():
            print(f"  - {name:24s} [{meta['domain']}] {meta['summary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
