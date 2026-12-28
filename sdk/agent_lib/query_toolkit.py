#!/usr/bin/env python3
"""Tier-ranked search CLI & Python API over tools/agent_script_index.json.

Helps agents reuse canonical tools and promoted `tools.agent_lib` modules
before writing new one-off scripts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
INDEX_PATH = REPO_ROOT / "tools" / "agent_script_index.json"

TIER_BOOST = {
    "promoted_lib": 50,
    "mission_control_module": 35,
    "core_daemon_or_cli": 25,
    "audit_or_benchmark": 15,
    "one_off_or_archived": 0,
}


def load_index(index_path: Path = INDEX_PATH) -> Dict[str, Any]:
    if not index_path.is_file():
        raise FileNotFoundError(
            f"Missing script index: {index_path}. Run `python tools/build_agent_script_library.py --write`."
        )
    return json.loads(index_path.read_text(encoding="utf-8"))


def search_scripts(
    query_terms: List[str],
    domain: Optional[str] = None,
    tier: Optional[str] = None,
    selftest_only: bool = False,
    include_archived: bool = False,
    limit: int = 15,
    index_path: Path = INDEX_PATH,
) -> List[Dict[str, Any]]:
    """Search indexed Python scripts with tier-weighted relevance scoring."""
    idx = load_index(index_path)
    terms = [t.lower().strip() for t in query_terms if t.strip()]
    results: List[Tuple[int, Dict[str, Any]]] = []  # type: ignore[name-defined]

    for rec in idx.get("scripts", []):
        rec_tier = rec.get("tier", "one_off_or_archived")
        if tier and rec_tier != tier:
            continue
        if not include_archived and not tier and rec_tier == "one_off_or_archived":
            continue
        if domain and rec.get("domain") != domain:
            continue
        if selftest_only and not rec.get("has_selftest"):
            continue

        score = TIER_BOOST.get(rec_tier, 0)
        if terms:
            name_l = rec.get("name", "").lower()
            path_l = rec.get("path", "").lower()
            sum_l = rec.get("summary", "").lower()
            funcs_l = " ".join(rec.get("public_functions", []) + rec.get("classes", [])).lower()
            flags_l = " ".join(rec.get("cli_flags", [])).lower()
            dom_l = rec.get("domain", "").lower()
            matched = 0
            for t in terms:
                hit = 0
                if t in name_l:
                    hit += 20
                if t in path_l:
                    hit += 8
                if t in sum_l:
                    hit += 12
                if t in funcs_l:
                    hit += 8
                if t in flags_l or t in dom_l:
                    hit += 5
                if hit > 0:
                    matched += 1
                    score += hit
            if matched == 0:
                continue
            if matched == len(terms):
                score += 18
        results.append((score, rec))

    results.sort(key=lambda kv: (-kv[0], kv[1]["path"]))
    return [{**rec, "_score": sc} for sc, rec in results[:limit]]


def selftest() -> Dict[str, Any]:
    if not INDEX_PATH.is_file():
        return {"ok": True, "note": "index not built yet; build_agent_script_library.py --selftest verifies queries"}
    checks = {
        "forth packet": "tools/agent_lib/forth_vm_net_sim.py",
        "ronh satn": "tools/agent_lib/m16c_forth_decompiler.py",
        "macho ppc": "tools/agent_lib/macho_ppc_inspector.py",
        "atombios": "tools/agent_lib/atombios_disasm.py",
        "schematic pdf": "tools/agent_lib/schematic_pdf_scanner.py",
        "ddr2 spd": "tools/agent_lib/ddr2_spd_decoder.py",
        "waitchain": "tools/agent_lib/osx_waitchain_triage.py",
    }
    matched = {}
    for q, expected in checks.items():
        hits = search_scripts(q.split(), limit=5)
        paths = [h["path"] for h in hits]
        assert expected in paths, f"Query {q!r} missed {expected}: got {paths}"
        matched[q] = paths[0]
    return {"ok": True, "verified_queries": len(checks), "top_hits": matched}


def main() -> int:
    ap = argparse.ArgumentParser(description="Search the OFC Agent Python Script Library")
    ap.add_argument("keywords", nargs="*", help="Search keywords")
    ap.add_argument("--domain", type=str, default=None, help="Filter by subsystem domain")
    ap.add_argument("--tier", type=str, default=None, help="Filter by tier")
    ap.add_argument("--selftest-only", action="store_true", help="Only scripts with --selftest")
    ap.add_argument("--include-archived", action="store_true", help="Include archived/one-off scratch scripts")
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] query_toolkit: {res}")
        return 0

    hits = search_scripts(
        args.keywords,
        domain=args.domain,
        tier=args.tier,
        selftest_only=args.selftest_only,
        include_archived=args.include_archived,
        limit=args.limit,
    )
    if args.json:
        print(json.dumps(hits, indent=2))
        return 0
    if not hits:
        print("No matching scripts. Try --include-archived or broader keywords.")
        return 0
    for h in hits:
        st = " [selftest]" if h.get("has_selftest") else ""
        sup = f" -> SUPERSEDED BY {h['superseded_by']}" if h.get("superseded_by") else ""
        print(f"[{h['tier']:22s}] {h['path']}{st}{sup}")
        if h.get("summary"):
            print(f"    {h['summary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
