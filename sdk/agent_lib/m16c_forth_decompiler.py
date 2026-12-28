#!/usr/bin/env python3
"""Unified Renesas M16C threaded-Forth decompiler for Apple G5 SMU RonH & SATN.

Promoted and unified from archived RonH v2 and SATN decompilers.
Supports:
  - mode="ronh": SMU M16C 64 KB flash (`0xF0000` base, `DOCOL=0xFC51F`)
  - mode="satn": CPU-card SATN 16 KB flash (`0xF8000` / `0x8000` base, `DOCOL=0x83C1`)
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RONH_BIN = REPO_ROOT / "captures" / "g5_nvm_inventory" / "smu_m16c_flash_64kb.bin"
DEFAULT_SATN_BIN = REPO_ROOT / "captures" / "quad_osx_live" / "sat_and_smu_rip" / "sat_b2_flash_0x0f8000_16kb_driver.bin"

RONH_PRIMS: Dict[int, Tuple[str, Optional[str]]] = {
    0xFC46D: ("SPU_EXIT_RETURN", None), 0xFC4B4: ("EXIT_TO_86_CELL", None),
    0xFC4B6: ("BASE_ADDR@", None), 0xFC4BD: ("DI", None), 0xFC4C6: ("EI", None),
    0xFC4D8: ("INTB@", None), 0xFC4E1: ("FLG@", None),
    0xFC51F: ("DOCOL", None), 0xFC52F: ("EXIT", None), 0xFC53C: ("DOVAR_DEREF", None),
    0xFC550: ("ABORT_MON", None), 0xFC560: ("CRASH_OT", None), 0xFC588: ("YIELD_B1", None),
    0xFC5AE: ("BRANCH", "branch"), 0xFC5C0: ("0BRANCH", "branch"),
    0xFC5CB: ("(DO)", "branch"), 0xFC5E3: ("(?DO)", "branch"),
    0xFC5F2: ("(+LOOP)", "branch"), 0xFC5F7: ("(LOOP)", "branch"),
    0xFC61A: ("LEAVE", None), 0xFC622: ("I", None), 0xFC62D: ("(OF)", "branch"),
    0xFC642: ("STORE_PTR", "xt"), 0xFC657: ("VAR!", "xt"),
    0xFC671: ("VAR_C!", "xt"), 0xFC68B: ("VAR_X!", "xt"),
    0xFC6BC: ("BOUNDS", None), 0xFC6D1: ("C@", None), 0xFC6DA: ("@", None),
    0xFC6E1: ("2@", None), 0xFC6ED: ("4@", None), 0xFC70B: ("C!", None),
    0xFC714: ("!", None), 0xFC71D: ("2!", None), 0xFC72B: ("4!", None),
    0xFC7AA: ("FAR@", None), 0xFC7B6: ("FARC@", None), 0xFC7C4: ("BODY>", None),
    0xFC7C9: ("LIT", "lit16"), 0xFC7D0: ("2LIT", "lit32"), 0xFC7DD: ("4LIT", "lit64"),
    0xFC7F6: ("(SLIT)", "slit"),
    0xFC84B: ("DEPTH", None), 0xFC858: ("SWAP", None), 0xFC876: ("?DUP", None),
    0xFC881: ("DUP", None), 0xFC888: ("OVER", None), 0xFC8AC: ("DROP", None),
    0xFC8B2: ("2DROP", None), 0xFC8D5: ("2DUP", None), 0xFC8E4: ("NIP", None),
    0xFC912: ("ROT", None), 0xFC998: (">R", None), 0xFC9BF: ("R>", None),
    0xFC9DC: ("R@", None), 0xFCA20: ("+", None), 0xFCA6D: ("+!", None),
    0xFCA76: ("-", None), 0xFCA81: ("*", None), 0xFCAE1: ("AND", None),
    0xFCAF5: ("OR", None), 0xFCB0C: ("XOR", None), 0xFCB15: ("INVERT", None),
    0xFCB1C: ("LSHIFT", None), 0xFCB47: ("RSHIFT", None),
    0xFCBC9: ("=", None), 0xFCC1F: ("<>", None), 0xFCC33: ("U<", None),
    0xFCC41: ("<", None), 0xFCC4C: (">", None), 0xFCC62: ("0=", None),
    0xFCC7E: ("0", None), 0xFCC85: ("1", None), 0xFCCE0: ("-1", None),
    0xFCD3D: ("TICKS@", None), 0xFCD66: ("MS_WAIT", None), 0xFCD6E: ("CMD_ID@", None),
    0xFCD9B: ("UART_POLL_2125", None), 0xFCDD7: ("LOG_EMIT", None),
    0xFCE4C: ("I2C_OPEN", None), 0xFCE7C: ("I2C_CLOSE", None),
    0xFCF98: ("I2C_TX_BYTE", None), 0xFD01C: ("I2C_RX_BYTE", None),
    0xFD0E7: ("JTAG_ENTER", None), 0xFD104: ("JTAG_EXIT", None),
    0xFD10F: ("JTAG_TMS_0", None), 0xFD115: ("JTAG_TMS_1", None),
    0xFD11B: ("JTAG_TDI_0", None), 0xFD121: ("JTAG_TDI_1", None),
    0xFD127: ("JTAG_TCK_0", None), 0xFD12D: ("JTAG_TCK_1", None),
    0xFD133: ("JTAG_TDO@", None), 0xFD183: ("WIPE_RAM_RESET", None),
    0xFD1E3: ("FLASH_UNLOCK", None), 0xFD1FC: ("FLASH_LOCK", None),
    0xFD204: ("FLASH_PROG_16B", None), 0xFD247: ("FLASH_ERASE_BLK", None),
    0xFD25D: ("FLASH_PROG_W", None), 0xFD3BE: ("ASCII_MON", None),
}

SATN_PRIMS: Dict[int, str] = {
    0x829C: "WIPE_RESET", 0x82F2: "PAUSE", 0x8359: "FLG@", 0x835E: "FLG!",
    0x83A2: "EXECUTE", 0x83B5: "CALL_NATIVE", 0x83C1: "DOCOL", 0x83D1: "EXIT",
    0x83DE: "DOVALUE", 0x83F2: "ABORT_MON", 0x8405: "ENTER_MON",
    0x8414: "BRANCH", 0x8426: "0BRANCH", 0x8431: "(DO)", 0x8447: "(?DO)",
    0x8456: "(+LOOP)", 0x845B: "(LOOP)", 0x847E: "I", 0x8489: "(OF)",
    0x849E: "TO_LIT_OFF4", 0x84B3: "TO_VAL!", 0x84CD: "TO_VAL_C!",
    0x8569: "C@", 0x8572: "@", 0x8579: "2@", 0x8585: "4@",
    0x85A3: "C!", 0x85AC: "!", 0x85B5: "2!", 0x85C3: "4!",
    0x86CA: "FLASH_ERASE_BLK", 0x86DB: "FLASH_WRITE_W", 0x871F: "FLASH_WRITE_16B",
    0x8790: "DOFIELD", 0x8795: "LIT1", 0x879C: "LIT2", 0x87A9: "LIT4",
    0x87C2: "SKIP_STR?", 0x881B: "DEPTH", 0x8834: "SWAP", 0x8881: "?DUP",
    0x888C: "DUP", 0x8893: "OVER", 0x88B7: "DROP", 0x88BD: "2DROP",
    0x8919: "ROT", 0x89E1: ">R", 0x8A04: "R>", 0x8A21: "R@",
    0x8A5B: "+", 0x8A7E: "+!", 0x8A87: "-", 0x8A90: "*",
    0x8B12: "AND", 0x8B68: "OR", 0x8BB1: "INVERT", 0x8BB8: "LSHIFT", 0x8C0C: "RSHIFT",
    0x8C74: "CRC16_BYTE", 0x8CF2: "=", 0x8D0E: "<>", 0x8D18: "<", 0x8D2C: ">",
    0x8D42: "0=", 0x8D52: "0", 0x8D59: "1", 0x8D98: "-1",
    0x8E2E: "DELAY_10US", 0x8E47: "DELAY_MS",
    0x8F28: "I2C_DATA@", 0x8F38: "I2C_DATA!", 0x8F41: "I2C_S228@", 0x8F4A: "I2C_S228!",
}


def _u16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


def _s16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<h", buf, off)[0]


def scan_ronh_headers(raw_64k: bytes, start: int = 0xFD49E, end: int = 0xFFD9E) -> Dict[int, Tuple[str, Optional[int]]]:
    """Scan a 64 KB SMU M16C flash image (mapped at 0xF0000) for RonH Forth word headers."""
    if len(raw_64k) < 0x10000:
        raise ValueError(f"Expected 65536-byte RonH flash image, got {len(raw_64k)}")
    entries: Dict[int, Tuple[str, Optional[int]]] = {}
    for a in range(start, min(end, 0x100000 - 12)):
        off = a - 0xF0000
        b = raw_64k[off : off + 12]
        if b[0] == 0xF4:
            tgt = (a + 1 + _s16(raw_64k, off + 1)) & 0xFFFFF
            if tgt == 0xFC51F:
                entries[a] = ("COLON", None)
            elif tgt == 0xFC53C:
                entries[a] = ("DEREF_BODY", None)
        if b[0:2] == b"\x75\x4f" and b[4] == 0xF4:
            tgt = (a + 5 + _s16(raw_64k, off + 5)) & 0xFFFFF
            if tgt == 0xFC512:
                entries[a] = ("WVAR@", _u16(raw_64k, off + 2))
        if b[0:2] == b"\x7d\xe2" and b[4] == 0xF4:
            tgt = (a + 5 + _s16(raw_64k, off + 5)) & 0xFFFFF
            if tgt == 0xFC512:
                entries[a] = ("CONST", _u16(raw_64k, off + 2))
        if b[0:4] in (b"\xd9\x00\x72\xf0", b"\xd8\x01\x72\xf0") and b[6] == 0xF4:
            tgt = (a + 7 + _s16(raw_64k, off + 7)) & 0xFFFFF
            if tgt == 0xFC510:
                entries[a] = ("CVAR@", _u16(raw_64k, off + 4))
    return entries


def decompile_ronh(raw_64k: bytes, start: int = 0xFD49E, end: int = 0xFFD9E) -> Tuple[str, Dict[str, int]]:
    """Decompile RonH threaded-Forth words from a 64 KB SMU flash dump."""
    entries = scan_ronh_headers(raw_64k, start, end)
    xt_to_addr = lambda xt: (0xF0000 | xt) if (xt & 0x8000) else xt

    def fmt_xt(xt: int) -> str:
        addr = xt_to_addr(xt)
        if addr in RONH_PRIMS:
            return RONH_PRIMS[addr][0]
        if addr in entries:
            k, v = entries[addr]
            if k == "COLON":
                return f"w_{addr:05X}"
            if k == "CONST":
                return f"#{v:04X}"
            if k in ("WVAR@", "CVAR@"):
                return f"{k[0]}[{v:04X}]"
            return f"{k}@{addr:05X}"
        return f"XT_{xt:04X}"

    lines: List[str] = []
    sorted_addrs = sorted(entries)
    colons = 0
    for idx, addr in enumerate(sorted_addrs):
        k, v = entries[addr]
        if k != "COLON":
            lines.append(f"; 0x{addr:05X}: {k} {'' if v is None else hex(v)}")
            continue
        colons += 1
        limit = sorted_addrs[idx + 1] if idx + 1 < len(sorted_addrs) else end
        lines.append(f"\n: w_{addr:05X}")
        p = addr + 4
        max_branch = 0
        while p < limit and p - 0xF0000 + 2 <= len(raw_64k):
            xt = _u16(raw_64k, p - 0xF0000)
            target = xt_to_addr(xt)
            if target in RONH_PRIMS:
                nm, ik = RONH_PRIMS[target]
                if ik == "lit16" and p - 0xF0000 + 4 <= len(raw_64k):
                    lines.append(f"  0x{p:05X}: LIT 0x{_u16(raw_64k, p - 0xF0000 + 2):04X}")
                    p += 4
                elif ik == "lit32" and p - 0xF0000 + 6 <= len(raw_64k):
                    lines.append(f"  0x{p:05X}: 2LIT 0x{_u16(raw_64k, p - 0xF0000 + 2):04X} 0x{_u16(raw_64k, p - 0xF0000 + 4):04X}")
                    p += 6
                elif ik == "lit64" and p - 0xF0000 + 10 <= len(raw_64k):
                    vs = [_u16(raw_64k, p - 0xF0000 + 2 + i * 2) for i in range(4)]
                    lines.append(f"  0x{p:05X}: 4LIT " + " ".join(f"0x{x:04X}" for x in vs))
                    p += 10
                elif ik == "branch" and p - 0xF0000 + 4 <= len(raw_64k):
                    rel = _s16(raw_64k, p - 0xF0000 + 2)
                    tgt = (p + 2 + rel) & 0xFFFFF
                    if tgt < limit:
                        max_branch = max(max_branch, tgt)
                    lines.append(f"  0x{p:05X}: {nm} -> 0x{tgt:05X}")
                    p += 4
                elif ik == "slit" and p - 0xF0000 + 4 <= len(raw_64k):
                    ln = _u16(raw_64k, p - 0xF0000 + 2)
                    s_off = p + 4 - 0xF0000
                    lines.append(f"  0x{p:05X}: (SLIT) len={ln} hex={raw_64k[s_off:s_off+ln].hex()}")
                    p += 4 + ln + (ln & 1)
                elif ik == "xt" and p - 0xF0000 + 4 <= len(raw_64k):
                    nxt = _u16(raw_64k, p - 0xF0000 + 2)
                    lines.append(f"  0x{p:05X}: {nm} {fmt_xt(nxt)}")
                    p += 4
                elif nm == "EXIT":
                    lines.append(f"  0x{p:05X}: EXIT")
                    p += 2
                    if p > max_branch:
                        break
                else:
                    lines.append(f"  0x{p:05X}: {nm}")
                    p += 2
            else:
                lines.append(f"  0x{p:05X}: {fmt_xt(xt)}")
                p += 2
    return "\n".join(lines), {"mode": 1, "headers": len(entries), "colons": colons}


def scan_satn_headers(raw_16k: bytes, start: int = 0x9200, end: int = 0xBA1C) -> Dict[int, Tuple[str, Optional[int]]]:
    """Scan a 16 KB SATN M16C flash driver (mapped at 0x8000 / 0xF8000) for word headers."""
    if len(raw_16k) < 0x4000:
        raise ValueError(f"Expected 16384-byte SATN flash image, got {len(raw_16k)}")
    words: Dict[int, Tuple[str, Optional[int]]] = {}
    i = start
    while i < min(end, 0x8000 + len(raw_16k) - 10):
        off = i - 0x8000
        b = raw_16k[off : off + 10]
        if b[0] == 0xF4 and b[3] == 0xFF:
            tgt = (i + 1 + _s16(raw_16k, off + 1)) & 0xFFFF
            if tgt == 0x83C1:
                words[i] = ("COLON", None)
                i += 4
                continue
            if tgt == 0x83DE:
                words[i] = ("VALUE", _u16(raw_16k, off + 4))
                i += 6
                continue
            if tgt == 0x8790:
                words[i] = ("FIELD", i + 4)
                i += 4
                continue
        if b[0:2] == b"\x7d\xe2" and b[4] == 0xF4 and b[7] == 0xFF:
            tgt = (i + 5 + _s16(raw_16k, off + 5)) & 0xFFFF
            if tgt == 0x83A8:
                words[i] = ("CONST", _u16(raw_16k, off + 2))
                i += 8
                continue
        if b[0:2] == b"\x75\x4f" and b[4] == 0xF4 and b[7] == 0xFF:
            tgt = (i + 5 + _s16(raw_16k, off + 5)) & 0xFFFF
            if tgt == 0x83A8:
                words[i] = ("VAR@", _u16(raw_16k, off + 2))
                i += 8
                continue
        if b[0:2] == b"\x72\xf0" and b[4:6] == b"\xd8\x01" and b[6] == 0xF4 and b[9] == 0xFF:
            tgt = (i + 7 + _s16(raw_16k, off + 7)) & 0xFFFF
            if tgt == 0x83A6:
                words[i] = ("CVAR@", _u16(raw_16k, off + 2))
                i += 10
                continue
        i += 1
    return words


def decompile_satn(raw_16k: bytes, start: int = 0x9200, end: int = 0xBA1C) -> Tuple[str, Dict[str, int]]:
    """Decompile SATN threaded-Forth words and I2C FIELD descriptors from a 16 KB flash dump."""
    words = scan_satn_headers(raw_16k, start, end)
    tramps: Dict[int, int] = {}
    for a in range(0xFBF80, 0xFBFB0, 4):
        off = (a & 0xFFFF) - 0x8000
        if 0 <= off and off + 3 <= len(raw_16k):
            disp = _s16(raw_16k, off + 1)
            tramps[a & 0xFFFF] = (a + 1 + disp) & 0xFFFF

    def fmt_xt(xt: int) -> str:
        if xt in SATN_PRIMS:
            return SATN_PRIMS[xt]
        if xt in tramps:
            return f"T:{SATN_PRIMS.get(tramps[xt], hex(tramps[xt]))}"
        if xt in words:
            k, v = words[xt]
            if k == "COLON":
                return f"W_{xt:04X}"
            if k == "CONST":
                return f"C_{xt:04X}(=0x{v:04X})"
            if k == "FIELD":
                off = v - 0x8000
                return f"REG_{xt:04X}(reg=0x{raw_16k[off]:02X},len={raw_16k[off+1]})"
            return f"{k}_{xt:04X}(@0x{v:04X})"
        return f"0x{xt:04X}"

    out: List[str] = []
    haddrs = sorted(words)
    fields = sum(1 for a in haddrs if words[a][0] == "FIELD")
    colons = 0
    for idx, a in enumerate(haddrs):
        k, v = words[a]
        if k == "FIELD":
            off = v - 0x8000
            out.append(f"; FIELD 0x{a:04X}: reg=0x{raw_16k[off]:02X} len={raw_16k[off+1]} ram=0x{_u16(raw_16k, off+2):04X}")
            continue
        if k != "COLON":
            out.append(f"; {k} 0x{a:04X}: 0x{v:04X}")
            continue
        colons += 1
        out.append(f"\nW_{a:04X}:")
        pc = a + 4
        nxt = haddrs[idx + 1] if idx + 1 < len(haddrs) else end
        max_branch = pc
        while pc < nxt and pc - 0x8000 + 2 <= len(raw_16k):
            xt = _u16(raw_16k, pc - 0x8000)
            if xt in (0x8795, 0xBF80) and pc - 0x8000 + 4 <= len(raw_16k):
                out.append(f"  {pc:04X}: LIT1 0x{_u16(raw_16k, pc - 0x8000 + 2):04X}")
                pc += 4
            elif xt in (0x879C, 0xBF84) and pc - 0x8000 + 6 <= len(raw_16k):
                out.append(f"  {pc:04X}: LIT2 0x{_u16(raw_16k, pc - 0x8000 + 2):04X} 0x{_u16(raw_16k, pc - 0x8000 + 4):04X}")
                pc += 6
            elif xt in (0x87A9, 0xBF88) and pc - 0x8000 + 10 <= len(raw_16k):
                vals = " ".join(f"0x{_u16(raw_16k, pc - 0x8000 + 2 + j * 2):04X}" for j in range(4))
                out.append(f"  {pc:04X}: LIT4 {vals}")
                pc += 10
            elif xt in (0x8414, 0x8426, 0x8489, 0x845B, 0x8456, 0x8431, 0x8447) and pc - 0x8000 + 4 <= len(raw_16k):
                rel = _s16(raw_16k, pc - 0x8000 + 2)
                tgt = (pc + 2 + rel) & 0xFFFF
                if pc < tgt < nxt:
                    max_branch = max(max_branch, tgt)
                out.append(f"  {pc:04X}: {fmt_xt(xt)} -> {tgt:04X}")
                pc += 4
            else:
                out.append(f"  {pc:04X}: {fmt_xt(xt)}")
                pc += 2
                if xt == 0x83D1 and pc > max_branch:
                    break
    return "\n".join(out), {"headers": len(haddrs), "colons": colons, "fields": fields}


def selftest() -> Dict[str, Any]:
    # Synthetic RonH 64 KB image: place one COLON word at 0xFD500 containing LIT 0x1234, EXIT
    ronh_buf = bytearray(0x10000)
    a = 0xFD500
    disp = (0xFC51F - (a + 1)) & 0xFFFF
    ronh_buf[a - 0xF0000 : a - 0xF0000 + 10] = struct.pack("<BHBHHH", 0xF4, disp, 0xFF, 0xC7C9, 0x1234, 0xC52F)
    r_txt, r_stats = decompile_ronh(bytes(ronh_buf), start=0xFD4F0, end=0xFD520)
    assert r_stats["colons"] == 1 and "LIT 0x1234" in r_txt and "EXIT" in r_txt, r_txt

    # Synthetic SATN 16 KB image: COLON word at 0x9200 calling LIT1 0x0042, EXIT + FIELD at 0x9220
    satn_buf = bytearray(0x4000)
    s_disp = (0x83C1 - (0x9200 + 1)) & 0xFFFF
    satn_buf[0x1200 : 0x120A] = struct.pack("<BhBHHH", 0xF4, struct.unpack("<h", struct.pack("<H", s_disp))[0], 0xFF, 0x8795, 0x0042, 0x83D1)
    f_disp = (0x8790 - (0x9220 + 1)) & 0xFFFF
    satn_buf[0x1220 : 0x1228] = struct.pack("<BhBBBH", 0xF4, struct.unpack("<h", struct.pack("<H", f_disp))[0], 0xFF, 0x55, 2, 0x0400)
    s_txt, s_stats = decompile_satn(bytes(satn_buf), start=0x9200, end=0x9240)
    assert s_stats["colons"] == 1 and s_stats["fields"] == 1 and "LIT1 0x0042" in s_txt and "reg=0x55" in s_txt, s_txt

    live_checked = {}
    if DEFAULT_RONH_BIN.is_file():
        _, st = decompile_ronh(DEFAULT_RONH_BIN.read_bytes())
        assert st["colons"] > 10, st
        live_checked["ronh"] = st
    if DEFAULT_SATN_BIN.is_file():
        _, st = decompile_satn(DEFAULT_SATN_BIN.read_bytes())
        assert st["colons"] > 10 and st["fields"] > 5, st
        live_checked["satn"] = st
    return {"ok": True, "synthetic_ronh": r_stats, "synthetic_satn": s_stats, "live": live_checked}


def main() -> int:
    ap = argparse.ArgumentParser(description="Renesas M16C threaded-Forth decompiler (SMU RonH & SATN)")
    ap.add_argument("--mode", choices=["ronh", "satn"], default="ronh")
    ap.add_argument("--input", type=Path, help="Input 64 KB RonH or 16 KB SATN flash binary")
    ap.add_argument("--out", type=Path, help="Optional output text file")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] m16c_forth_decompiler: {res}")
        return 0

    src = args.input or (DEFAULT_RONH_BIN if args.mode == "ronh" else DEFAULT_SATN_BIN)
    raw = src.read_bytes()
    txt, stats = decompile_ronh(raw) if args.mode == "ronh" else decompile_satn(raw)
    if args.out:
        args.out.write_text(txt, encoding="utf-8")
        print(f"Wrote {args.out} ({stats})")
    elif args.json:
        print(json.dumps({"stats": stats, "preview": txt.splitlines()[:40]}, indent=2))
    else:
        print(txt[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
