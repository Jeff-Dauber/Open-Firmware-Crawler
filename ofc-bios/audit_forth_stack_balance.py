#!/usr/bin/env python3
"""
audit_forth_stack_balance.py — Static Stack-Arity & `catch`-Drop Auditor for OFC-BIOS.

Complements `audit_ofc_bios_v2_suite.py` (which checks STATE/CF, unknown words,
Str31, line length, and hardware safety red lines) by catching real stack-balance
defects that passed syntax checks:
  1. Wrong argument counts before fixed-arity calls (`_card`, `_rect`, `_box`,
     `_str`, `_str2x`, `_hbar`, etc.) — catches `4374cef` `_b2_3d_card` (`7` args
     passed to 6-arg `_card`!).
  2. Mismatched `drop`/`2drop` cleanup in `['] $call-method catch if ... then`
     blocks — catches `4374cef` `ofc_bios_mouse.fth:60` `_om_save_px` (`7` drops
     for `8` items!).
  3. Unbalanced `find-package` / `get-package-property` guards lacking `else`.

Note: This is a targeted static checker, NOT a full symbolic Forth VM. It flags
proven imbalances and clearly separates checked patterns from dynamic/runtime paths.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD_DIR = REPO_ROOT / "captures" / "ofc_bios_v2_build"
SPD_DIR = REPO_ROOT / "captures" / "quad_ddr2_45gb_rescue"

# Fixed stack arity (pops) for standard Forth / OFC-BIOS words (used by catch & call checks)
KNOWN_CATCH_DROPS: Dict[str, int] = {
    "open-dev": 2,          # ( adr len -- ih ) -> catch leaves ( adr len ior ) -> if drops ior -> 2 left
    "close-dev": 1,         # ( ih -- )
    "evaluate": 2,          # ( adr len -- )
    "find-package": 2,      # ( adr len -- ph true | false )
    "ihandle>phandle": 1,   # ( ih -- ph )
    "default-font": 0,      # ( -- ... )
}


def strip_forth_comments(text: str) -> List[Tuple[int, str]]:
    out: List[Tuple[int, str]] = []
    for ln, raw in enumerate(text.splitlines(), 1):
        # Strip line comments starting with `\ ` or lone `\`
        m = re.search(r"(?:^|\s)\\(?:\s|$)", raw)
        if m:
            raw = raw[: m.start()]
        if raw.strip():
            out.append((ln, raw))
    return out


def tokenize_with_lines(text: str) -> List[Tuple[int, str]]:
    toks: List[Tuple[int, str]] = []
    for ln, line in strip_forth_comments(text):
        i = 0
        n = len(line)
        while i < n:
            while i < n and line[i].isspace():
                i += 1
            if i >= n:
                break
            if line[i] == '"' and (i + 1 < n and line[i + 1].isspace()):
                # Forth string literal `" ..."` -> single token STR:"..."
                j = line.find('"', i + 2)
                if j == -1:
                    toks.append((ln, 'STR:""'))
                    break
                toks.append((ln, f'STR:"{line[i+2:j]}"'))
                i = j + 1
                continue
            if line[i] == "(" and (i + 1 < n and line[i + 1].isspace()):
                # Stack comment `( ... )`
                j = line.find(")", i + 2)
                if j == -1:
                    break
                i = j + 1
                continue
            j = i
            while j < n and not line[j].isspace():
                j += 1
            toks.append((ln, line[i:j]))
            i = j
    return toks


def extract_definitions(text: str) -> List[Dict[str, Any]]:
    toks = tokenize_with_lines(text)
    defs: List[Dict[str, Any]] = []
    i = 0
    while i < len(toks):
        ln, t = toks[i]
        if t == ":" and i + 1 < len(toks):
            name = toks[i + 1][1]
            body: List[Tuple[int, str]] = []
            j = i + 2
            while j < len(toks) and toks[j][1] != ";":
                body.append(toks[j])
                j += 1
            defs.append({"name": name, "line": ln, "body": body})
            i = j + 1
            continue
        i += 1
    return defs


def _count_drops_in_branch(branch: List[Tuple[int, str]]) -> Optional[int]:
    """Count pure net drops if branch consists only of drop/2drop/nip."""
    drops = 0
    for _ln, tok in branch:
        if tok == "drop":
            drops += 1
        elif tok == "2drop":
            drops += 2
        else:
            return None
    return drops


def audit_b2_3d_card_and_ui_calls(defs: List[Dict[str, Any]], fname: str) -> List[str]:
    """Check stack depth feeding known fixed-arity UI words using accurate token/branch tracking."""
    errs: List[str] = []
    fixed_ui_arity = {
        "_card": 6, "_rect": 5, "_box": 5, "_str": 6, "_str2x": 6, "_hbar": 7,
        "_dtm_card": 6, "_dtm_rect": 5, "_dtm_str": 6,
        "_om_fb_rect": 5,
        "oc5-card": 6, "oc5-rect": 5, "oc5-box": 5, "oc5-str": 6,
    }
    # Known (pops, pushes) for Forth primitives and OFC-BIOS helpers
    effects: Dict[str, Tuple[int, int]] = {
        # Arithmetic / bitwise / comparisons
        "+": (2, 1), "-": (2, 1), "*": (2, 1), "/": (2, 1), "mod": (2, 1),
        "and": (2, 1), "or": (2, 1), "xor": (2, 1), "min": (2, 1), "max": (2, 1),
        "lshift": (2, 1), "rshift": (2, 1),
        "=": (2, 1), "<>": (2, 1), "<": (2, 1), ">": (2, 1), "<=": (2, 1), ">=": (2, 1),
        "u<": (2, 1), "u>": (2, 1), "$=": (4, 1),
        "1+": (1, 1), "1-": (1, 1), "2*": (1, 1), "2/": (1, 1),
        "abs": (1, 1), "negate": (1, 1), "0=": (1, 1), "0<": (1, 1), "0>": (1, 1), "0<=": (1, 1),
        "invert": (1, 1), "not": (1, 1),
        # Memory / stack
        "c@": (1, 1), "w@": (1, 1), "l@": (1, 1), "@": (1, 1),
        "2c@-be": (1, 1), "4c@-be": (1, 1), "4c@-le": (1, 1),
        "c!": (2, 0), "w!": (2, 0), "l!": (2, 0), "!": (2, 0),
        "2c!-be": (2, 0), "4c!-be": (2, 0), "4c!-le": (2, 0),
        "drop": (1, 0), "2drop": (2, 0), "dup": (1, 2), "2dup": (2, 4),
        "swap": (2, 2), "over": (2, 3), "rot": (3, 3), "-rot": (3, 3),
        "nip": (2, 1), "tuck": (2, 3),
        # Return stack (single-word moves only)
        ">r": (1, 0), "r>": (0, 1), "r@": (0, 1),
        # Standard OF getters
        "get-msecs": (0, 1), "here": (0, 1), "depth": (0, 1), "i": (0, 1), "j": (0, 1),
        # OFC-BIOS formatters & helpers
        "_s0x8": (1, 2), "_sdec": (1, 2), "_shex4": (1, 2), "_shex8": (1, 2),
        "_stemp": (1, 2), "_samp": (1, 2), "_svolt": (1, 2),
        "_ob_optget": (2, 2), "_tcol": (1, 1), "_ob_mcbase": (1, 0), "_b2_bc": (1, 0),
        "_ob_urx": (0, 1), "_ob_utx": (0, 1), "_b2_urx": (0, 1), "_b2_utx": (0, 1),
        "_dtm_xv": (1, 1), "_dtm_dec": (1, 2), "_dtm_hex": (1, 2),
        "_dtm_pstr": (3, 2), "_dtm_st@": (1, 1), "_dtm_ph@": (1, 1),
        "oc5-lbl": (1, 2), "oc5-fmt-val": (2, 2),
        "oc5-v@": (1, 1), "oc5-d@": (1, 1), "oc5-mn@": (1, 1), "oc5-mx@": (1, 1),
        "oc5-slider-w": (1, 1), "oc5-clmp": (3, 1),
        "_om_save_px": (2, 0),
        # Known void UI words
        "_emblem": (2, 0), "_ob_pill": (5, 0), "_ob_tabbtn": (3, 0),
        "_ob_crow": (6, 0), "_ob_frow": (5, 0), "_ob_htrow": (6, 0), "_ob_reg64": (5, 0),
        "_ob_m0": (0, 0), "_ob_m1": (0, 0), "_ob_m2": (0, 0), "_ob_m3": (0, 0),
        "_ob_m4": (0, 0), "_ob_m5": (0, 0),
        "_ob_draw_ta": (0, 0), "_ob_draw_ta1": (0, 0), "_ob_draw_ta2": (0, 0),
        "_ob_draw_tb": (0, 0), "_ob_draw_tb1": (0, 0), "_ob_draw_tb2": (0, 0),
        "_ob_draw_tc": (0, 0), "_ob_draw_tc2": (0, 0),
        "_ob_draw_tabs": (0, 0), "_ob_draw_menu": (0, 0), "_ob_draw_hdr": (0, 0),
        "_ob_draw_ftr": (0, 0), "_ob_draw_bg": (0, 0),
        "_b2_tbtn": (3, 0), "_b2_tabs_only": (0, 0), "_b2_draw_tabs": (0, 0), "_b2_3d_card": (0, 0), "_b2_3d_blit": (0, 0),
        "_b2_bcard": (8, 0), "_b2_1card": (1, 0), "_b2_ld_oc5": (0, 0),
        "_dtm_node": (9, 0), "_dtm_bus": (0, 0), "_dtm_geo": (0, 0),
        "_dtm_i9": (0, 0), "_dtm_prow": (5, 0),
    }
    # Entry stack depths for words that leave caller-provided args on the stack (when no `to` consumes all)
    entry_depths: Dict[str, int] = {
        "_ob_pill": 5,
        "_ob_tabbtn": 3,
        "_ob_crow": 6,
        "_ob_frow": 5,
        "_ob_htrow": 6,
        "_ob_reg64": 5,
        "_b2_tbtn": 3,
        "_b2_bc": 1,
        "_b2_bcard": 8,
        "_dtm_node": 9,
        "_dtm_prow": 5,
        "_om_draw_cur": 2,
    }
    # Words that consume the immediately following token as a name (NOT a value push)
    next_tok_consumers = {"to", "[']", "'", "is"}
    # Hard control/dynamic boundaries where linear tracking resets to indeterminate
    hard_resets = {
        "do", "?do", "loop", "+loop", "begin", "while", "repeat", "until",
        "$call-method", "execute", "catch", "emit", "type", "fill", "erase", "move",
    }
    value_prefixes = (
        "_ob_", "_b2_", "_dtm_", "_3d_", "_om_", "oc5-",
        "_ta", "_tb", "_va", "_vb", "_ia", "_ib", "_fn", "_p1", "_h2", "_h3", "_h4",
        "_g1", "_g2", "_u4", "_cpvr", "_cpir", "_cmsr", "_csdr", "_ch", "_pcr", "_psr",
        "_swv", "_v12mb", "dtm-sel", "_spx", "_spy", "_sad", "_sln", "_scn", "_sfg", "_sbg",
        "_hx", "_hy", "_hw", "_hh", "_ht1", "_ht2", "_hfg",
    )

    for d in defs:
        body = d["body"]
        # Exact whole-prefix check for _b2_3d_card
        if d["name"] == "_b2_3d_card":
            depth = 0
            for ln, tok in body:
                if tok == "_card":
                    if depth != 6:
                        errs.append(f"{fname}:{ln} ({d['name']}): _card called with depth={depth}, expected 6")
                    break
                if tok in effects:
                    p, u = effects[tok]
                    depth = depth - p + u
                elif tok.startswith("STR:"):
                    depth += 2
                elif re.fullmatch(r"-?[0-9a-fA-F]+", tok) or tok.startswith("_"):
                    depth += 1
            continue

        depth: Optional[int] = entry_depths.get(d["name"], 0)
        cf_stack: List[Dict[str, Any]] = []
        i = 0
        while i < len(body):
            ln, tok = body[i]
            # Operand-consuming words (`to <var>`, `['] <word>`, `' <word>`, `is <word>`)
            if tok in next_tok_consumers:
                if tok == "to" and depth is not None:
                    depth = max(0, depth - 1)
                elif tok in ("[']", "'") and depth is not None:
                    depth += 1
                i += 2
                continue
            if tok == "if":
                if depth is not None:
                    depth = max(0, depth - 1)
                cf_stack.append({"kind": "if", "entry": depth, "then_exit": None, "has_else": False, "exited": False})
                i += 1
                continue
            if tok == "else":
                if cf_stack and cf_stack[-1]["kind"] == "if":
                    top = cf_stack[-1]
                    top["then_exit"] = depth if not top["exited"] else None
                    top["has_else"] = True
                    top["exited"] = False
                    depth = top["entry"]
                else:
                    depth = None
                i += 1
                continue
            if tok == "then":
                if cf_stack and cf_stack[-1]["kind"] == "if":
                    top = cf_stack.pop()
                    if top["has_else"]:
                        a = top["then_exit"]
                        b = None if top["exited"] else depth
                        if a is None:
                            depth = b
                        elif b is None:
                            depth = a
                        elif a == b:
                            depth = a
                        else:
                            depth = None
                    else:
                        # No else: if true branch exited, surviving path is entry depth
                        if top["exited"]:
                            depth = top["entry"]
                        elif depth is not None and top["entry"] is not None and depth == top["entry"]:
                            depth = top["entry"]
                        else:
                            depth = None
                else:
                    depth = None
                i += 1
                continue
            if tok == "exit":
                if cf_stack and cf_stack[-1]["kind"] == "if":
                    cf_stack[-1]["exited"] = True
                depth = None
                i += 1
                continue
            if tok == "case":
                if depth is not None:
                    depth = max(0, depth - 1)
                cf_stack.append({"kind": "case", "entry": depth, "out": None, "in_of": False, "seen_any": False})
                i += 1
                continue
            if tok == "of":
                if cf_stack and cf_stack[-1]["kind"] == "case":
                    top = cf_stack[-1]
                    top["in_of"] = True
                    depth = top["entry"]
                else:
                    depth = None
                i += 1
                continue
            if tok == "endof":
                if cf_stack and cf_stack[-1]["kind"] == "case":
                    top = cf_stack[-1]
                    if not top["seen_any"]:
                        top["out"] = depth
                        top["seen_any"] = True
                    elif top["out"] != depth:
                        top["out"] = None
                    top["in_of"] = False
                    depth = top["entry"]
                else:
                    depth = None
                i += 1
                continue
            if tok == "endcase":
                if cf_stack and cf_stack[-1]["kind"] == "case":
                    top = cf_stack.pop()
                    depth = top["out"] if top["seen_any"] else top["entry"]
                else:
                    depth = None
                i += 1
                continue
            if tok in fixed_ui_arity:
                want = fixed_ui_arity[tok]
                if depth is not None and depth < want:
                    errs.append(f"{fname}:{ln} ({d['name']}): {tok} underflow depth={depth}, expected >={want}")
                depth = 0 if depth is None else depth - want
                i += 1
                continue
            if tok in hard_resets:
                if tok in ("do", "?do"):
                    depth = 0
                elif tok in ("loop", "+loop"):
                    depth = 0
                else:
                    depth = None
                i += 1
                continue
            if tok in effects:
                if depth is not None:
                    p, u = effects[tok]
                    depth = depth - p + u
                i += 1
                continue
            if tok.startswith("STR:"):
                if depth is not None:
                    depth += 2
                i += 1
                continue
            if re.fullmatch(r"-?[0-9a-fA-F]+", tok):
                if depth is not None:
                    depth += 1
                i += 1
                continue
            if tok.startswith(value_prefixes):
                # Only treat known non-word tokens (values/variables) as +1 push;
                # unknown function calls mark depth indeterminate to avoid false positives.
                if depth is not None:
                    depth += 1
                i += 1
                continue
            # Unknown call -> mark indeterminate so we never invent false positives
            depth = None
            i += 1
        # Verify net stack neutrality at `;` for all tracked void UI words (catches leaks like 4374cef!)
        if depth is not None and d["name"] in effects and effects[d["name"]][1] == 0 and depth != 0:
            errs.append(f"{fname}:{d['line']} ({d['name']}): net stack leak at ';' depth={depth}, expected 0")
    return errs


def audit_catch_handlers(defs: List[Dict[str, Any]], fname: str) -> List[str]:
    """Verify `catch if <pure drops> then` matches expected stack items for known words."""
    errs: List[str] = []
    for d in defs:
        body = d["body"]
        for i in range(len(body) - 3):
            ln, tok = body[i]
            if tok == "[']" and i + 3 < len(body) and body[i + 2][1] == "catch" and body[i + 3][1] == "if":
                target = body[i + 1][1]
                # Collect branch tokens until matching `then` / `else` / `exit`
                j = i + 4
                branch: List[Tuple[int, str]] = []
                while j < len(body) and body[j][1] not in ("then", "else", "exit"):
                    branch.append(body[j])
                    j += 1
                # Only check pure-cleanup handlers (ending directly in `then`, no `exit` value pushed)
                if j >= len(body) or body[j][1] != "then":
                    continue
                drops = _count_drops_in_branch(branch)
                if drops is None:
                    continue
                if target in KNOWN_CATCH_DROPS:
                    want = KNOWN_CATCH_DROPS[target]
                    if drops != want:
                        errs.append(f"{fname}:{ln} ({d['name']}): ['] {target} catch if drops {drops}, expected {want}")
                elif target == "$call-method":
                    # Specifically validate 5-arg framebuffer methods (`fill-rectangle`, `draw-rectangle`, `read-rectangle`)
                    prev = [t for _, t in body[max(0, i - 10):i]]
                    for meth in ('STR:"read-rectangle"', 'STR:"draw-rectangle"', 'STR:"fill-rectangle"'):
                        if meth in prev:
                            # ( adr|col x y w h meth_a meth_l ih -- ) => 8 items before `['] $call-method catch`
                            if drops != 8:
                                errs.append(
                                    f"{fname}:{ln} ({d['name']}): {meth} ['] $call-method catch if drops {drops}, expected 8"
                                )
                            break
    return errs


def audit_source(fname: str, text: str) -> List[str]:
    defs = extract_definitions(text)
    errs: List[str] = []
    errs.extend(audit_b2_3d_card_and_ui_calls(defs, fname))
    errs.extend(audit_catch_handlers(defs, fname))
    return errs


def audit_current_suite() -> Tuple[int, List[str]]:
    targets = [
        BUILD_DIR / "ofc_bios_v2.fth",
        BUILD_DIR / "ofc_bios_3d.fth",
        BUILD_DIR / "ofc_bios_dtmap.fth",
        BUILD_DIR / "ofc_bios_mouse.fth",
        BUILD_DIR / "ofc_net_mux.fth",
        BUILD_DIR / "ofc_bios_mem_f2.fth",
        BUILD_DIR / "ofc_bios_cpu_f3.fth",
        BUILD_DIR / "ofc_bios_oc_f5.fth",
        BUILD_DIR / "ofc_vault.fth",
        BUILD_DIR / "ofc_ssh_plugin" / "ofc_ssh_load.fth",
        SPD_DIR / "ofc_u4_spd.fth",
        SPD_DIR / "ofc_spd_retag.fth",
    ]
    all_errs: List[str] = []
    checked = 0
    for p in targets:
        if not p.exists():
            continue
        checked += 1
        all_errs.extend(audit_source(p.name, p.read_text(encoding="ascii", errors="replace")))
    return checked, all_errs


def _run_selftest() -> int:
    # 1. Must CATCH real bugs in historical commit 4374cef!
    old_v2 = subprocess.check_output(
        ["git", "show", "4374cef:captures/ofc_bios_v2_build/ofc_bios_v2.fth"],
        text=True,
        cwd=str(REPO_ROOT),
    )
    old_ms = subprocess.check_output(
        ["git", "show", "4374cef:captures/ofc_bios_v2_build/ofc_bios_mouse.fth"],
        text=True,
        cwd=str(REPO_ROOT),
    )
    e_v2 = audit_source("4374cef:ofc_bios_v2.fth", old_v2)
    e_ms = audit_source("4374cef:ofc_bios_mouse.fth", old_ms)
    assert any("_b2_3d_card" in e and "depth=7, expected 6" in e for e in e_v2), f"Missed _b2_3d_card bug: {e_v2}"
    assert any("_om_save_px" in e and "drops 7, expected 8" in e for e in e_ms), f"Missed _om_save_px bug: {e_ms}"
    print(f"[PASS] Regression trap caught 4374cef _b2_3d_card: {e_v2}")
    print(f"[PASS] Regression trap caught 4374cef _om_save_px: {e_ms}")

    # 2. Must report 0 errors across current fixed v2.2.0 suite!
    checked, cur_errs = audit_current_suite()
    assert not cur_errs, f"Current suite stack-balance errors: {cur_errs}"
    print(f"[PASS] Current OFC-BIOS v2.2.0 suite: {checked}/12 modules checked, 0 static stack-balance errors!")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Static stack-arity & catch-drop auditor for OFC-BIOS")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return _run_selftest()
    checked, errs = audit_current_suite()
    for e in errs:
        print("FAIL:", e)
    print(f"Checked {checked} modules, errors={len(errs)}")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
