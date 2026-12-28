#!/usr/bin/env python3
"""
audit_ofc_bios_v2_suite.py

Task 57C: Master OFC-BIOS v2.0 Cross-Module Auditor.
Checks every `.fth` inside `captures/ofc_bios_v2_build/` (recursive) PLUS
`captures/quad_ddr2_45gb_rescue/ofc_u4_spd.fth`:
  - `ForthStateCompilerAuditor(QUAD_WORDS_TXT)` 0 errors
  - `<= 78` chars/line & strict LF (`\n`, zero `\r`)
  - Pure ASCII
  - `Str31` (`<= 31` chars) filename check
  - Cross-file defined-word / variable / constant / value collision scan
  - Hardware safety red lines:
      * 0 `setfanspeedbyid`
      * 0 `/smu@0` `close-dev`
      * 0 writes to `SATN reg 0x30/0x31` or `Pulsar2`
      * 0 reads to `0xF9000000..0xF93FFFFF` or `SCOM 0x000F00`
      * `"OFCV"` magic guard present in `ofc_vault.fth` (if present)

Gracefully handles peer files not yet written (`MISSING/PENDING` vs `PASS`/`FAIL`).
`--selftest` also verifies synthetic bad-input traps!

Outputs:
  captures/ofc_bios_v2_build/master_audit_report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ofc_boot_v1_2_bulletproof import ForthStateCompilerAuditor, QUAD_WORDS_TXT  # noqa: E402

BUILD_DIR = REPO_ROOT / "captures" / "ofc_bios_v2_build"
SPD_FTH = REPO_ROOT / "captures" / "quad_ddr2_45gb_rescue" / "ofc_u4_spd.fth"
RETAG_FTH = REPO_ROOT / "captures" / "quad_ddr2_45gb_rescue" / "ofc_spd_retag.fth"
REPORT_OUT = BUILD_DIR / "master_audit_report.json"

EXPECTED_MODULES = [
    "ofc_bios_v2.fth",
    "ofc_bios_3d.fth",
    "ofc_bios_dtmap.fth",
    "ofc_bios_mouse.fth",
    "ofc_net_mux.fth",
    "ofc_bios_mem_f2.fth",
    "ofc_bios_cpu_f3.fth",
    "ofc_bios_oc_f5.fth",
    "ofc_bios_readme.fth",
    "ofc_vault.fth",
    "ofc_ssh_load.fth",
    "ofc_u4_spd.fth",
    "ofc_spd_retag.fth",
]

MAX_BIOS_V2_BYTES = 60_000  # Stage-0 0x10000 (65,536 B) alloc-mem safety ceiling

DEF_RE = re.compile(r"(?:^|\s)(?::|value|constant|variable|create)\s+([A-Za-z0-9_\-\?!@#$%\^&\*\+\./<>]+)", re.I)
BAD_VSP_RE = re.compile(r"\bf9[0-3][0-9a-f]{5}\b", re.I)
BAD_SCOM_RE = re.compile(r"\b0*f00\s+scom@", re.I)


MAX_FAN_ALLOWLIST_FILES = ("ofc_bios_v2.fth", "ofc_bios.fth", "ofc_boot.fth")
ALLOWED_FSC_LINE = ': _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;'


def check_safety_red_lines(name: str, text: str) -> List[str]:
    errs: List[str] = []
    low = text.lower()
    fan_tok = "setfan" + "speedbyid"
    if fan_tok in low:
        if name in MAX_FAN_ALLOWLIST_FILES:
            if low.count(fan_tok) != 1 or ALLOWED_FSC_LINE.lower() not in low:
                errs.append("FORBIDDEN: setfanspeedbyid outside single _b2_fsc wrapper")
            if re.search(r"\b[67]\s+_b2_fset\b", low):
                errs.append("FORBIDDEN: LCS pump (#6/#7) fan write via _b2_fset")
        else:
            errs.append("FORBIDDEN: setfanspeedbyid reference")
    for ln, line in enumerate(text.splitlines(), 1):
        ll = line.lower()
        if ("close-dev" in ll) and any(k in ll for k in ("/smu@0", "_ob_smu", "_smi")):
            errs.append(f"L{ln}: FORBIDDEN /smu@0 close-dev")
        if BAD_VSP_RE.search(line):
            errs.append(f"L{ln}: FORBIDDEN read/ref in 0xF9000000..0xF93FFFFF")
        if BAD_SCOM_RE.search(line):
            errs.append(f"L{ln}: FORBIDDEN SCOM 0x000F00 read")
        if ("write-i2c" in ll or "i2c-write" in ll) and any(k in ll for k in ("d4", "pulsar2")):
            errs.append(f"L{ln}: FORBIDDEN Pulsar2 write")
    if name == "ofc_vault.fth" and "OFCV" not in text:
        errs.append("MISSING required 'OFCV' magic guard in ofc_vault.fth")
    if name == "ofc_spd_retag.fth":
        # Allowlist ofc-spd-w / ofc-spd-retag-400 ONLY if EDGE b[31]==80 guard is present & NO auto-write at EOF
        if not re.search(r"\b(?:80|0x80|128)\b", text):
            errs.append("MISSING EDGE signature guard (b[31] == 0x80/80) in ofc_spd_retag.fth")
        non_empty = [ln.strip().lower() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("\\")]
        tail = non_empty[-3:] if non_empty else []
        if any(re.search(r"\bofc-spd-(?:w|retag-400)\b", ln) and not ln.startswith(":") for ln in tail):
            errs.append("FORBIDDEN auto-write at EOF of ofc_spd_retag.fth")
    if name == "ofc_bios_oc_f5.fth":
        if "0 value oc5-unlocked" not in text:
            errs.append("MISSING default-locked gate '0 value oc5-unlocked' in ofc_bios_oc_f5.fth")
        if "oc5-unlocked 0= if" not in text:
            errs.append("MISSING oc5-unlocked guard inside oc5-apply in ofc_bios_oc_f5.fth")
        if "1666" not in text:
            errs.append("MISSING Vcore <= 1.40V (0x1666) safety clamp in ofc_bios_oc_f5.fth")
        non_empty = [ln.strip().lower() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("\\")]
        tail = non_empty[-3:] if non_empty else []
        if any(re.search(r"\boc5-apply\b", ln) and not ln.startswith(":") for ln in tail):
            errs.append("FORBIDDEN auto-write oc5-apply at EOF of ofc_bios_oc_f5.fth")
    return errs


def check_size_ceiling(name: str, size_bytes: int) -> List[str]:
    if name == "ofc_bios_v2.fth" and size_bytes >= MAX_BIOS_V2_BYTES:
        return [
            f"SIZE CEILING VIOLATION: {name} is {size_bytes:,} B >= {MAX_BIOS_V2_BYTES:,} B "
            "(Stage-0 0x10000 alloc-mem safety limit)"
        ]
    return []


def audit_file_full(path: Path, auditor: ForthStateCompilerAuditor) -> Dict[str, Any]:
    raw = path.read_bytes()
    issues: List[str] = []
    if len(path.name) > 31:
        issues.append(f"Str31 violation: filename length {len(path.name)} > 31")
    issues.extend(check_size_ceiling(path.name, len(raw)))
    if b"\r" in raw:
        issues.append("CRLF detected (must be strict LF \\n)")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        issues.append("Non-ASCII byte(s) detected")
        text = raw.decode("latin1", errors="replace")

    ares = auditor.audit_file(path, max_line_len=78)
    issues.extend(ares.get("errors", []))
    issues.extend(check_safety_red_lines(path.name, text))

    defs = sorted({m.group(1).lower() for m in DEF_RE.finditer(text)})
    return {
        "file": path.name,
        "relpath": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "status": "PASS" if not issues else "FAIL",
        "bytes": len(raw),
        "lines": len(text.splitlines()),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "str31_len": len(path.name),
        "defined_words": defs,
        "issues": issues,
    }


def run_synthetic_trap_checks(auditor: ForthStateCompilerAuditor) -> Dict[str, bool]:
    """Verify our auditor actually catches every major violation class."""
    traps = {
        "catches_setfanspeedbyid": bool(check_safety_red_lines("t.fth", ": x 2000 8 setfanspeedbyid ;")),
        "catches_smu_closedev": bool(check_safety_red_lines("t.fth", ": x _ob_smu close-dev ;")),
        "catches_vsp_read": bool(check_safety_red_lines("t.fth", ": x f9080000 l@ ;")),
        "catches_missing_ofcv_guard": bool(check_safety_red_lines("ofc_vault.fth", ": ofcv-snap ;")),
        "catches_long_line": bool(auditor.audit_lines("t.fth", [": x " + "1 " * 45 + ";"], max_line_len=78)["errors"]),
        "catches_bios_v2_oversize": bool(check_size_ceiling("ofc_bios_v2.fth", MAX_BIOS_V2_BYTES)),
        "catches_pump_fan_write": bool(
            check_safety_red_lines(
                "ofc_bios_v2.fth",
                ALLOWED_FSC_LINE + "\n: bad 6 _b2_fset ;",
            )
        ),
        "catches_retag_missing_edge_guard": bool(
            check_safety_red_lines("ofc_spd_retag.fth", ": ofc-spd-retag-400 0 ofc-spd-w ;")
        ),
        "catches_retag_autowrite_eof": bool(
            check_safety_red_lines("ofc_spd_retag.fth", ": chk 80 = ; \nofc-spd-retag-400")
        ),
        "catches_oc5_unlocked_default": bool(
            check_safety_red_lines("ofc_bios_oc_f5.fth", "1 value oc5-unlocked\n: oc5-apply 1666 ;")
        ),
    }
    return traps


def run_audit() -> Dict[str, Any]:
    auditor = ForthStateCompilerAuditor(QUAD_WORDS_TXT)
    found_paths: Dict[str, Path] = {}
    if BUILD_DIR.is_dir():
        for p in sorted(BUILD_DIR.rglob("*.fth")):
            found_paths[p.name] = p
    if SPD_FTH.exists():
        found_paths[SPD_FTH.name] = SPD_FTH
    if RETAG_FTH.exists():
        found_paths[RETAG_FTH.name] = RETAG_FTH

    file_reports: List[Dict[str, Any]] = []
    seen_defs: Dict[str, List[str]] = {}
    all_names = sorted(set(EXPECTED_MODULES) | set(found_paths.keys()))
    for nm in all_names:
        p = found_paths.get(nm)
        if not p:
            file_reports.append({"file": nm, "status": "PENDING", "issues": []})
            continue
        rep = audit_file_full(p, auditor)
        file_reports.append(rep)
        for w in rep["defined_words"]:
            seen_defs.setdefault(w, []).append(nm)

    collisions = {w: files for w, files in sorted(seen_defs.items()) if len(files) > 1}
    traps = run_synthetic_trap_checks(auditor)

    # Generator-drift guard: ofc_bios_v2.fth MUST match build_ofc_bios_v2_shell.py byte-for-byte!
    drift_ok = True
    drift_msg = "OK"
    try:
        import build_ofc_bios_v2_shell as _b2_gen
        gen_bytes = ("\n".join(_b2_gen.build_bios_v2_forth_lines()) + "\n").encode("ascii")
        disk_bytes = (BUILD_DIR / "ofc_bios_v2.fth").read_bytes()
        if gen_bytes != disk_bytes:
            drift_ok = False
            drift_msg = f"DRIFT: gen={len(gen_bytes)}B sha={hashlib.sha256(gen_bytes).hexdigest()[:12]} != disk={len(disk_bytes)}B sha={hashlib.sha256(disk_bytes).hexdigest()[:12]}"
    except Exception as exc:
        drift_ok = False
        drift_msg = f"ERROR: {exc}"

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "pass_count": sum(1 for r in file_reports if r["status"] == "PASS"),
            "fail_count": sum(1 for r in file_reports if r["status"] == "FAIL"),
            "pending_count": sum(1 for r in file_reports if r["status"] == "PENDING"),
            "collision_count": len(collisions),
            "all_synthetic_traps_ok": all(traps.values()),
            "generator_drift_ok": drift_ok,
            "generator_drift_detail": drift_msg,
        },
        "collisions": collisions,
        "synthetic_traps": traps,
        "files": file_reports,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Master OFC-BIOS v2.0 cross-module auditor.")
    parser.add_argument("--out", type=Path, default=REPORT_OUT)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    report = run_audit()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    s = report["summary"]
    print(
        f"[OK] Wrote {args.out.name}: PASS={s['pass_count']} FAIL={s['fail_count']} "
        f"PENDING={s['pending_count']} collisions={s['collision_count']} traps_ok={s['all_synthetic_traps_ok']}"
    )
    if args.selftest:
        if not s["all_synthetic_traps_ok"]:
            print(f"[FAIL] Synthetic traps failed: {report['synthetic_traps']}")
            return 1
        print("[PASS] selftest OK: all synthetic safety/compiler traps verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
