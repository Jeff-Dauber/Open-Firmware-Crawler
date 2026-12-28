#!/usr/bin/env python3
"""
recover_reroute64_symbols.py

TRACK 3: Cross-architecture symbol recovery from unstripped PPC32 `reroute`
(0xFEEDFACE, 7,054 LC_SYMTAB syms) onto stripped PPC64 `reroute64` (0xFEEDFACF,
0 LC_SYMTAB syms). Pure Python 3 stdlib, 100% offline.

Outputs:
  captures/ml_ppc_10_8_5_dissection/reroute64_symbol_recovery.json
"""

from __future__ import annotations

import argparse
import bisect
import json
import pathlib
import re
import struct
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
REROUTE_DIR = REPO_ROOT / "captures" / "ml_ppc_10_8_5_dissection" / "extracted_bins" / "usr" / "libexec" / "reroute"
REROUTE32 = REROUTE_DIR / "reroute"
REROUTE64 = REROUTE_DIR / "reroute64"
X64GL = REROUTE_DIR / "x64glhelper"
OUT_JSON = REPO_ROOT / "captures" / "ml_ppc_10_8_5_dissection" / "reroute64_symbol_recovery.json"

LC_SEGMENT = 0x1
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2

# Notable 32-bit constants (GenuineIntel CPUID chunks + opcode tags)
NOTABLE_CONSTS = {
    0x47656E75: "CPUID_Genu",
    0x696E6549: "CPUID_ineI",
    0x6E74656C: "CPUID_ntel",
    0x00000F38: "SSE4_0F38",
    0x00000F3A: "SSE4_0F3A",
    0x00F30FB8: "POPCNT_F30FB8",
}

INTERESTING_STRINGS = (
    b"GenuineIntel", b"CPUID", b"REROUTE_CAREFUL", b"X64_PCACHE_SYNC",
    b"REROUTE_GL_NO_DCBZ", b"SSE3", b"SSSE3", b"SSE4", b"POPCNT", b"AVX", b"AES",
    b"syscall", b"mach_trap", b"x86_64",
)


def parse_macho_sections_and_syms(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    magic = struct.unpack_from(">I", data, 0)[0]
    is64 = (magic == 0xFEEDFACF)
    if magic not in (0xFEEDFACE, 0xFEEDFACF):
        raise ValueError(f"{path.name}: unexpected magic {magic:#x}")
    hdr_sz = 32 if is64 else 28
    _ct, _cs, _ft, ncmds, _scmds, _flags = struct.unpack_from(">IIIIII", data, 4)

    off = hdr_sz
    sections: List[Dict[str, Any]] = []
    symoff = nsyms = stroff = strsize = 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from(">II", data, off)
        if cmd == LC_SEGMENT and not is64:
            nsects = struct.unpack_from(">I", data, off + 48)[0]
            soff = off + 56
            for _ in range(nsects):
                sname = data[soff:soff + 16].split(b"\x00", 1)[0].decode("latin1")
                segname = data[soff + 16:soff + 32].split(b"\x00", 1)[0].decode("latin1")
                addr, size, foff = struct.unpack_from(">III", data, soff + 32)
                sections.append({"seg": segname, "name": sname, "addr": addr, "size": size, "offset": foff})
                soff += 68
        elif cmd == LC_SEGMENT_64 and is64:
            nsects = struct.unpack_from(">I", data, off + 64)[0]
            soff = off + 72
            for _ in range(nsects):
                sname = data[soff:soff + 16].split(b"\x00", 1)[0].decode("latin1")
                segname = data[soff + 16:soff + 32].split(b"\x00", 1)[0].decode("latin1")
                addr, size = struct.unpack_from(">QQ", data, soff + 32)
                foff = struct.unpack_from(">I", data, soff + 48)[0]
                sections.append({"seg": segname, "name": sname, "addr": addr, "size": size, "offset": foff})
                soff += 80
        elif cmd == LC_SYMTAB:
            symoff, nsyms, stroff, strsize = struct.unpack_from(">IIII", data, off + 8)
        off += cmdsize

    funcs: List[Tuple[int, str]] = []
    if nsyms and symoff and stroff:
        strtab = data[stroff:stroff + strsize]
        ent_sz = 16 if is64 else 12
        for i in range(nsyms):
            eoff = symoff + i * ent_sz
            n_strx, n_type, n_sect, _n_desc = struct.unpack_from(">IBBH", data, eoff)
            n_value = struct.unpack_from(">Q" if is64 else ">I", data, eoff + 8)[0]
            if (n_type & 0xE0) != 0 or n_value == 0 or n_sect != 1:
                continue
            if n_strx >= len(strtab):
                continue
            end = strtab.find(b"\x00", n_strx)
            nm = strtab[n_strx:end if end != -1 else len(strtab)].decode("latin1", errors="replace")
            if nm and not nm.startswith("L"):
                funcs.append((n_value, nm))
        funcs.sort(key=lambda x: x[0])

    return {
        "name": path.name,
        "bytes": len(data),
        "is64": is64,
        "magic": f"0x{magic:08x}",
        "nsyms": nsyms,
        "sections": sections,
        "named_funcs": funcs,
        "data": data,
    }


def extract_cstrings(info: Dict[str, Any]) -> Dict[int, str]:
    cstr: Dict[int, str] = {}
    data: bytes = info["data"]
    for s in info["sections"]:
        if s["name"] == "__cstring":
            start = s["offset"]
            end = start + s["size"]
            base_va = s["addr"]
            pos = start
            while pos < end:
                z = data.find(b"\x00", pos, end)
                if z == -1:
                    break
                if z - pos >= 4:
                    txt = data[pos:z].decode("ascii", errors="ignore")
                    if len(txt) >= 4 and all(32 <= ord(c) < 127 for c in txt):
                        cstr[base_va + (pos - start)] = txt
                pos = z + 1
    return cstr


def get_text_section(info: Dict[str, Any]) -> Dict[str, Any]:
    for s in info["sections"]:
        if s["seg"] == "__TEXT" and s["name"] == "__text":
            return s
    raise ValueError(f"{info['name']}: no __TEXT,__text section")


def carve_ppc_functions(info: Dict[str, Any]) -> List[Tuple[int, int]]:
    """Carve function boundaries from mflr r0 (0x7c0802a6) or stwu/stdu r1 prologues."""
    txt = get_text_section(info)
    data = info["data"]
    base_va = txt["addr"]
    foff = txt["offset"]
    sz = txt["size"]
    if info["named_funcs"]:
        starts = sorted({va for va, _ in info["named_funcs"] if base_va <= va < base_va + sz})
    else:
        starts_set: Set[int] = set()
        for off in range(0, sz - 4, 4):
            w = struct.unpack_from(">I", data, foff + off)[0]
            # mflr r0 (0x7c0802a6)
            if w == 0x7C0802A6:
                starts_set.add(base_va + off)
            # stdu r1, -N(r1) (0xf821xxxx) or stwu r1, -N(r1) (0x9421xxxx)
            elif (w & 0xFFFF8000) in (0xF8218000, 0x94218000):
                # Avoid duplicating if mflr r0 just preceded it
                if (base_va + off - 4) not in starts_set and (base_va + off - 8) not in starts_set:
                    starts_set.add(base_va + off)
        starts = sorted(starts_set)
    funcs: List[Tuple[int, int]] = []
    for i, st in enumerate(starts):
        en = starts[i + 1] if i + 1 < len(starts) else (base_va + sz)
        funcs.append((st, en))
    return funcs


def s16(x: int) -> int:
    return x - 0x10000 if x >= 0x8000 else x


def analyze_functions(
    info: Dict[str, Any],
    funcs: List[Tuple[int, int]],
    cstrings: Dict[int, str],
) -> Tuple[Dict[int, Dict[str, Any]], Dict[str, List[int]]]:
    txt = get_text_section(info)
    data = info["data"]
    base_va = txt["addr"]
    foff = txt["offset"]
    sz = txt["size"]
    cstr_vas = set(cstrings.keys())
    str_to_funcs: Dict[str, List[int]] = defaultdict(list)
    fstats: Dict[int, Dict[str, Any]] = {}

    starts = [f[0] for f in funcs]

    for st, en in funcs:
        reg_hi: Dict[int, int] = {}
        lr_val: Optional[int] = None
        refs: Set[str] = set()
        consts: Set[int] = set()
        calls: Set[int] = set()
        for va in range(st, min(en, base_va + sz), 4):
            w = struct.unpack_from(">I", data, foff + (va - base_va))[0]
            op = w >> 26
            if w == 0x429F0005:  # bcl 20, 31, .+4 (PIC base)
                lr_val = va + 4
            elif op == 31 and ((w >> 1) & 0x3FF) == 339 and (((w >> 11) & 0x3FF) == 0x100):  # mflr rD
                rd = (w >> 21) & 0x1F
                if lr_val is not None:
                    reg_hi[rd] = lr_val
            elif op == 18 and (w & 1):  # bl
                li = w & 0x03FFFFFC
                if li & 0x02000000:
                    li -= 0x04000000
                tgt = va + li
                if base_va <= tgt < base_va + sz:
                    calls.add(tgt)
            elif op == 15:  # addis / lis
                rt = (w >> 21) & 0x1F
                ra = (w >> 16) & 0x1F
                imm = s16(w & 0xFFFF)
                if ra == 0:
                    reg_hi[rt] = (imm << 16) & 0xFFFFFFFF
                elif ra in reg_hi:
                    reg_hi[rt] = (reg_hi[ra] + (imm << 16)) & 0xFFFFFFFF
            elif op == 14:  # addi
                rt = (w >> 21) & 0x1F
                ra = (w >> 16) & 0x1F
                imm = s16(w & 0xFFFF)
                if ra in reg_hi:
                    val = (reg_hi[ra] + imm) & 0xFFFFFFFF
                    if val in cstr_vas:
                        refs.add(cstrings[val])
                    if val in NOTABLE_CONSTS:
                        consts.add(val)
            elif op == 24:  # ori
                ra = (w >> 16) & 0x1F
                rs = (w >> 21) & 0x1F
                imm = w & 0xFFFF
                if rs in reg_hi:
                    val = (reg_hi[rs] | imm) & 0xFFFFFFFF
                    if val in cstr_vas:
                        refs.add(cstrings[val])
                    if val in NOTABLE_CONSTS:
                        consts.add(val)
            elif op == 10:  # cmplwi rA, imm
                imm = w & 0xFFFF
                if imm in (0x38, 0x3A, 0xB8):
                    consts.add(imm)
        for rs in refs:
            str_to_funcs[rs].append(st)
        fstats[st] = {
            "va": st,
            "file_off": foff + (st - base_va),
            "size": en - st,
            "strings": refs,
            "consts": consts,
            "out_deg": len(calls),
            "in_deg": 0,
            "calls": calls,
        }

    # Compute in-degree via bisect onto carved function starts
    for st, fs in fstats.items():
        for tgt in fs["calls"]:
            idx = bisect.bisect_right(starts, tgt) - 1
            if 0 <= idx < len(starts):
                fstats[starts[idx]]["in_deg"] += 1

    return fstats, str_to_funcs


def match_functions(
    name32_by_va: Dict[int, str],
    fs32: Dict[int, Dict[str, Any]],
    s2f32: Dict[str, List[int]],
    fs64: Dict[int, Dict[str, Any]],
    s2f64: Dict[str, List[int]],
) -> List[Dict[str, Any]]:
    matches: List[Dict[str, Any]] = []
    matched64: Set[int] = set()
    matched32: Set[int] = set()

    # Pass 1: HIGH_STRING_EXACT (unique string in both binaries)
    for s, vas32 in s2f32.items():
        vas64 = s2f64.get(s)
        if vas64 and len(vas32) == 1 and len(vas64) == 1:
            v32, v64 = vas32[0], vas64[0]
            if v64 in matched64 or v32 in matched32:
                continue
            nm = name32_by_va.get(v32, f"sub_{v32:08x}")
            matched64.add(v64)
            matched32.add(v32)
            matches.append({
                "va64": f"0x{v64:016x}",
                "file_off64": f"0x{fs64[v64]['file_off']:x}",
                "size64": fs64[v64]["size"],
                "va32": f"0x{v32:08x}",
                "name": nm,
                "tier": "HIGH_STRING_EXACT",
                "evidence": s[:64],
            })

    # Pass 2: MED_CONST_CFG (shared notable constant + close degree)
    for v64, st64 in fs64.items():
        if v64 in matched64 or not (st64["consts"] & set(NOTABLE_CONSTS.keys())):
            continue
        best: Optional[Tuple[int, int]] = None
        for v32, st32 in fs32.items():
            if v32 in matched32:
                continue
            shared = st64["consts"] & st32["consts"] & set(NOTABLE_CONSTS.keys())
            if shared:
                score = len(shared) * 10 - abs(st64["out_deg"] - st32["out_deg"])
                if best is None or score > best[0]:
                    best = (score, v32)
        if best is not None:
            v32 = best[1]
            matched64.add(v64)
            matched32.add(v32)
            ev = [NOTABLE_CONSTS[c] for c in (st64["consts"] & fs32[v32]["consts"] & set(NOTABLE_CONSTS.keys()))]
            matches.append({
                "va64": f"0x{v64:016x}",
                "file_off64": f"0x{st64['file_off']:x}",
                "size64": st64["size"],
                "va32": f"0x{v32:08x}",
                "name": name32_by_va.get(v32, f"sub_{v32:08x}"),
                "tier": "MED_CONST_CFG",
                "evidence": ",".join(sorted(ev)),
            })

    # Pass 3: LOW_HEURISTIC (shared 2+ strings non-unique)
    for v64, st64 in fs64.items():
        if v64 in matched64 or len(st64["strings"]) < 2:
            continue
        best_j = 0.0
        best_v32: Optional[int] = None
        for v32, st32 in fs32.items():
            if v32 in matched32 or not st32["strings"]:
                continue
            inter = len(st64["strings"] & st32["strings"])
            if inter >= 2:
                j = inter / float(len(st64["strings"] | st32["strings"]))
                if j > best_j:
                    best_j = j
                    best_v32 = v32
        if best_v32 is not None and best_j >= 0.4:
            matched64.add(v64)
            matched32.add(best_v32)
            matches.append({
                "va64": f"0x{v64:016x}",
                "file_off64": f"0x{st64['file_off']:x}",
                "size64": st64["size"],
                "va32": f"0x{best_v32:08x}",
                "name": name32_by_va.get(best_v32, f"sub_{best_v32:08x}"),
                "tier": "LOW_HEURISTIC",
                "evidence": f"jaccard={best_j:.2f}",
            })

    return matches


def scan_opcode_targets(info: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    """Scan __text for CPUID ASCII chunks and cmplwi 0x38 / 0x3A / 0xB8 dispatchers."""
    txt = get_text_section(info)
    data = info["data"]
    base_va = txt["addr"]
    foff = txt["offset"]
    sz = txt["size"]
    hits: Dict[str, List[Dict[str, str]]] = {
        "cpuid_chunks": [],
        "cmplwi_0x38": [],
        "cmplwi_0x3a": [],
        "cmplwi_0xb8": [],
    }
    for off in range(0, sz - 4, 4):
        w = struct.unpack_from(">I", data, foff + off)[0]
        va = base_va + off
        if w in (0x47656E75, 0x696E6549, 0x6E74656C):
            hits["cpuid_chunks"].append({"va": hex(va), "file_off": hex(foff + off), "tag": NOTABLE_CONSTS[w]})
        # cmplwi rA, imm -> opcode 10 (0x28..0x2B)
        if (w >> 26) == 10:
            imm = w & 0xFFFF
            if imm == 0x38 and len(hits["cmplwi_0x38"]) < 20:
                hits["cmplwi_0x38"].append({"va": hex(va), "file_off": hex(foff + off), "ins": f"0x{w:08x}"})
            elif imm == 0x3A and len(hits["cmplwi_0x3a"]) < 20:
                hits["cmplwi_0x3a"].append({"va": hex(va), "file_off": hex(foff + off), "ins": f"0x{w:08x}"})
            elif imm == 0xB8 and len(hits["cmplwi_0xb8"]) < 20:
                hits["cmplwi_0xb8"].append({"va": hex(va), "file_off": hex(foff + off), "ins": f"0x{w:08x}"})

    # Also check raw data section for GenuineIntel literal
    raw_idx = data.find(b"GenuineIntel")
    if raw_idx >= 0:
        hits["cpuid_chunks"].append({"va": "cstring", "file_off": hex(raw_idx), "tag": "GenuineIntel"})
    return hits


def run_analyze() -> Dict[str, Any]:
    i32 = parse_macho_sections_and_syms(REROUTE32)
    i64 = parse_macho_sections_and_syms(REROUTE64)
    c32 = extract_cstrings(i32)
    c64 = extract_cstrings(i64)
    f32 = carve_ppc_functions(i32)
    f64 = carve_ppc_functions(i64)
    name32 = {va: nm for va, nm in i32["named_funcs"]}

    fs32, s2f32 = analyze_functions(i32, f32, c32)
    fs64, s2f64 = analyze_functions(i64, f64, c64)
    matches = match_functions(name32, fs32, s2f32, fs64, s2f64)
    tier_counts = Counter(m["tier"] for m in matches)

    op32 = scan_opcode_targets(i32)
    op64 = scan_opcode_targets(i64)

    # Keyword presence in reroute64 vs reroute
    kw_cmp = {
        kw.decode("ascii"): {"reroute": i32["data"].count(kw), "reroute64": i64["data"].count(kw)}
        for kw in INTERESTING_STRINGS
    }

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "reroute32": {
            "bytes": i32["bytes"], "magic": i32["magic"], "nsyms": i32["nsyms"],
            "cstrings": len(c32), "functions": len(f32),
        },
        "reroute64": {
            "bytes": i64["bytes"], "magic": i64["magic"], "nsyms": i64["nsyms"],
            "cstrings": len(c64), "carved_functions": len(f64),
        },
        "recovery_summary": {
            "total_matched": len(matches),
            "HIGH_STRING_EXACT": tier_counts["HIGH_STRING_EXACT"],
            "MED_CONST_CFG": tier_counts["MED_CONST_CFG"],
            "LOW_HEURISTIC": tier_counts["LOW_HEURISTIC"],
        },
        "keyword_comparison": kw_cmp,
        "opcode_targets_reroute32": op32,
        "opcode_targets_reroute64": op64,
        "top_matches": matches[:80],
    }
    OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report


def run_selftest() -> int:
    assert s16(0xFFFF) == -1
    assert s16(0x0010) == 16
    assert REROUTE32.exists() and REROUTE64.exists()
    print("[PASS] recover_reroute64_symbols selftest OK.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Recover stripped PPC64 reroute64 symbols from PPC32 reroute.")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    args = ap.parse_args()
    rc = 0
    if args.selftest:
        rc = run_selftest()
    if args.analyze:
        rep = run_analyze()
        rs = rep["recovery_summary"]
        op64 = rep["opcode_targets_reroute64"]
        print(
            f"[OK] Wrote {OUT_JSON.name}: r32_funcs={rep['reroute32']['functions']}, "
            f"r64_carved={rep['reroute64']['carved_functions']}, "
            f"matched={rs['total_matched']} (HIGH={rs['HIGH_STRING_EXACT']}, "
            f"MED={rs['MED_CONST_CFG']}, LOW={rs['LOW_HEURISTIC']}), "
            f"r64_cpuid={len(op64['cpuid_chunks'])}, "
            f"r64_0x38={len(op64['cmplwi_0x38'])}, r64_0x3a={len(op64['cmplwi_0x3a'])}, "
            f"r64_0xb8={len(op64['cmplwi_0xb8'])}."
        )
    if not args.selftest and not args.analyze:
        rc = run_selftest()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
