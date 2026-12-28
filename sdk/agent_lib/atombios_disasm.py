#!/usr/bin/env python3
"""ATI/AMD AtomBIOS command-table parser and bytecode disassembler.

Promoted from archived 5870mac.rom AtomBIOS opcode verifier.
Pure Python 3 stdlib.
"""
from __future__ import annotations

import argparse
import json
import struct
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROM = REPO_ROOT / "Reference Material Archive" / "04_BootROM_GPU_OptionROM_and_Flashing_Tools" / "5870mac.rom"

OP_NAMES: Dict[int, Tuple[str, str]] = {
    0x01: ("MOVE_REG", "alu"), 0x02: ("MOVE_PS", "alu"), 0x03: ("MOVE_WS", "alu"),
    0x04: ("MOVE_FB", "alu"), 0x05: ("MOVE_PLL", "alu"), 0x06: ("MOVE_MC", "alu"),
    0x07: ("AND_REG", "alu"), 0x08: ("AND_PS", "alu"), 0x09: ("AND_WS", "alu"),
    0x0A: ("AND_FB", "alu"), 0x0B: ("AND_PLL", "alu"), 0x0C: ("AND_MC", "alu"),
    0x0D: ("OR_REG", "alu"), 0x0E: ("OR_PS", "alu"), 0x0F: ("OR_WS", "alu"),
    0x10: ("OR_FB", "alu"), 0x11: ("OR_PLL", "alu"), 0x12: ("OR_MC", "alu"),
    0x13: ("SHL_REG", "alu"), 0x14: ("SHL_PS", "alu"), 0x15: ("SHL_WS", "alu"),
    0x16: ("SHL_FB", "alu"), 0x17: ("SHL_PLL", "alu"), 0x18: ("SHL_MC", "alu"),
    0x19: ("SHR_REG", "alu"), 0x1A: ("SHR_PS", "alu"), 0x1B: ("SHR_WS", "alu"),
    0x1C: ("SHR_FB", "alu"), 0x1D: ("SHR_PLL", "alu"), 0x1E: ("SHR_MC", "alu"),
    0x1F: ("MUL_REG", "alu"), 0x20: ("MUL_PS", "alu"), 0x21: ("MUL_WS", "alu"),
    0x22: ("MUL_FB", "alu"), 0x23: ("MUL_PLL", "alu"), 0x24: ("MUL_MC", "alu"),
    0x25: ("DIV_REG", "alu"), 0x26: ("DIV_PS", "alu"), 0x27: ("DIV_WS", "alu"),
    0x28: ("DIV_FB", "alu"), 0x29: ("DIV_PLL", "alu"), 0x2A: ("DIV_MC", "alu"),
    0x2B: ("ADD_REG", "alu"), 0x2C: ("ADD_PS", "alu"), 0x2D: ("ADD_WS", "alu"),
    0x2E: ("ADD_FB", "alu"), 0x2F: ("ADD_PLL", "alu"), 0x30: ("ADD_MC", "alu"),
    0x31: ("SUB_REG", "alu"), 0x32: ("SUB_PS", "alu"), 0x33: ("SUB_WS", "alu"),
    0x34: ("SUB_FB", "alu"), 0x35: ("SUB_PLL", "alu"), 0x36: ("SUB_MC", "alu"),
    0x37: ("SET_ATI_PORT", "u16"), 0x38: ("SET_PCI_PORT", "none"), 0x39: ("SET_SYS_IO_PORT", "none"),
    0x3A: ("SET_REG_BLOCK", "u16"), 0x3B: ("SET_FB_BASE", "src1"),
    0x3C: ("COMPARE_REG", "alu"), 0x3D: ("COMPARE_PS", "alu"), 0x3E: ("COMPARE_WS", "alu"),
    0x3F: ("COMPARE_FB", "alu"), 0x40: ("COMPARE_PLL", "alu"), 0x41: ("COMPARE_MC", "alu"),
    0x42: ("SWITCH", "switch"), 0x43: ("JUMP", "u16"), 0x44: ("JUMP_Equal", "u16"),
    0x45: ("JUMP_Below", "u16"), 0x46: ("JUMP_Above", "u16"),
    0x47: ("JUMP_BelowOrEqual", "u16"), 0x48: ("JUMP_AboveOrEqual", "u16"),
    0x49: ("JUMP_NotEqual", "u16"),
    0x4A: ("TEST_REG", "alu"), 0x4B: ("TEST_PS", "alu"), 0x4C: ("TEST_WS", "alu"),
    0x4D: ("TEST_FB", "alu"), 0x4E: ("TEST_PLL", "alu"), 0x4F: ("TEST_MC", "alu"),
    0x50: ("DELAY_MilliSec", "u8"), 0x51: ("DELAY_MicroSec", "u8"),
    0x52: ("CALL_TABLE", "u8"), 0x53: ("REPEAT", "none"),
    0x54: ("CLEAR_REG", "clear_reg"), 0x55: ("CLEAR_PS", "clear_1"),
    0x56: ("CLEAR_WS", "clear_1"), 0x57: ("CLEAR_FB", "clear_1"),
    0x58: ("CLEAR_PLL", "clear_1"), 0x59: ("CLEAR_MC", "clear_1"),
    0x5A: ("NOP", "none"), 0x5B: ("EOT", "eot"),
    0x5C: ("MASK_REG", "mask"), 0x5D: ("MASK_PS", "mask"), 0x5E: ("MASK_WS", "mask"),
    0x5F: ("MASK_FB", "mask"), 0x60: ("MASK_PLL", "mask"), 0x61: ("MASK_MC", "mask"),
    0x62: ("POST_CARD", "u8"), 0x63: ("BEEP", "none"),
    0x64: ("SAVE_REG", "none"), 0x65: ("RESTORE_REG", "none"),
    0x66: ("SET_DATA_BLOCK", "u8"),
    0x67: ("XOR_REG", "alu"), 0x68: ("XOR_PS", "alu"), 0x69: ("XOR_WS", "alu"),
    0x6A: ("XOR_FB", "alu"), 0x6B: ("XOR_PLL", "alu"), 0x6C: ("XOR_MC", "alu"),
    0x6D: ("SHR_UNUSED_6D", "none"), 0x6E: ("SHL_UNUSED_6E", "none"), 0x7B: ("EXT_7B", "none"),
}

ARG_SIZE = {0: 4, 1: 2, 2: 2, 3: 1, 4: 1, 5: 1, 6: 1}


def _arg_len(arg_type: int, align: int) -> int:
    if arg_type in (0, 4):
        return 2
    if arg_type == 5:
        return ARG_SIZE.get(align, 1)
    return 1


def disasm_atom_table(buf: bytes) -> Dict[str, Any]:
    """Disassemble a single AtomBIOS command table starting with its 6-byte header."""
    if len(buf) < 6:
        return {"ok": False, "end_off": 0, "limit": len(buf), "ops": [], "error": "buffer < 6 bytes"}
    size = struct.unpack_from("<H", buf, 0)[0]
    p = 6
    end = min(size, len(buf))
    ops: List[Dict[str, Any]] = []
    counts: Counter = Counter()
    ok = True
    while p < end:
        start = p
        op = buf[p]
        if op not in OP_NAMES:
            ops.append({"off": start, "op": f"0x{op:02x}", "name": f"UNKNOWN_{op:02x}", "raw": buf[p : min(p + 8, end)].hex()})
            ok = False
            break
        name, kind = OP_NAMES[op]
        counts[name] += 1
        if kind == "eot":
            ops.append({"off": start, "op": f"0x{op:02x}", "name": name})
            p += 1
            break
        if kind == "none":
            p += 1
        elif kind == "u8":
            p += 2
        elif kind == "u16":
            p += 3
        elif kind == "src1":
            attr = buf[p + 1]
            p += 2 + _arg_len(attr & 7, (attr >> 3) & 7)
        elif kind == "clear_reg":
            p += 4
        elif kind == "clear_1":
            p += 3
        elif kind == "alu":
            attr = buf[p + 1]
            dst_t = (op - (0x67 if op >= 0x67 else 0x4A if op >= 0x4A else 0x3C if op >= 0x3C else 1)) % 6
            dst_len = 2 if dst_t == 0 else 1
            src_t, src_align = attr & 7, (attr >> 3) & 7
            s_len = 1 if (0x13 <= op <= 0x1E and src_t == 5) else _arg_len(src_t, src_align)
            p += 2 + dst_len + s_len
        elif kind == "mask":
            attr = buf[p + 1]
            dst_t = (op - 0x5C) % 6
            dst_len = 2 if dst_t == 0 else 1
            src_t, src_align = attr & 7, (attr >> 3) & 7
            p += 2 + dst_len + ARG_SIZE.get(src_align, 1) + _arg_len(src_t, src_align)
        elif kind == "switch":
            attr = buf[p + 1]
            src_t, src_align = attr & 7, (attr >> 3) & 7
            p += 2 + _arg_len(src_t, src_align)
            case_sz = ARG_SIZE.get(src_align, 1)
            while p < end:
                tag = buf[p]
                if tag == 0x63:  # 'c'
                    p += 1 + case_sz + 2
                elif tag == 0x5A:  # 'Z'
                    p += 1
                    break
                else:
                    ops.append({"off": p, "op": f"0x{tag:02x}", "name": f"BAD_SWITCH_TAG_{tag:02x}"})
                    ok = False
                    break
            if not ok:
                break
        ops.append({"off": start, "op": f"0x{op:02x}", "name": name, "len": p - start})
    reached_eot = bool(ops and ops[-1]["name"] == "EOT")
    return {
        "ok": ok and (p == end or reached_eot),
        "reached_eof": p == end,
        "reached_eot": reached_eot,
        "end_off": p,
        "limit": end,
        "ops": ops,
        "counts": dict(counts),
    }


def parse_atom_rom_tables(rom_bytes: bytes) -> Dict[str, Any]:
    """Locate the AtomBIOS Master Command Table via header pointer at 0x48 and disassemble all populated slots."""
    if len(rom_bytes) < 0x4A:
        raise ValueError("ROM image too small for AtomBIOS header pointer")
    rom_hdr = struct.unpack_from("<H", rom_bytes, 0x48)[0]
    sig = rom_bytes[rom_hdr + 4 : rom_hdr + 8]
    if sig != b"ATOM":
        raise ValueError(f"Missing ATOM signature at 0x{rom_hdr+4:x}: {sig!r}")
    mct_off = struct.unpack_from("<H", rom_bytes, rom_hdr + 0x1E)[0]
    mct_sz = struct.unpack_from("<H", rom_bytes, mct_off)[0]
    nslots = (mct_sz - 4) // 2
    tables = []
    passed = 0
    failed = 0
    for idx in range(nslots):
        ptr = struct.unpack_from("<H", rom_bytes, mct_off + 4 + idx * 2)[0]
        if not ptr:
            continue
        tsz = struct.unpack_from("<H", rom_bytes, ptr)[0]
        res = disasm_atom_table(rom_bytes[ptr : ptr + tsz])
        if res["ok"]:
            passed += 1
        else:
            failed += 1
        tables.append({"slot": idx, "offset": f"0x{ptr:04x}", "size": tsz, "ok": res["ok"], "op_count": len(res["ops"])})
    return {"rom_header": f"0x{rom_hdr:04x}", "mct_offset": f"0x{mct_off:04x}", "passed": passed, "failed": failed, "tables": tables}


def selftest() -> Dict[str, Any]:
    # Synthetic table: MOVE_REG(ps->reg), MASK_REG(imm8->reg), DELAY_MicroSec(5), SWITCH(ps case 'c' + 'Z'), EOT
    body = bytearray()
    body += bytes([0x01, (3 << 3) | 1, 0x10, 0x00, 0x01])         # MOVE_REG (5B)
    body += bytes([0x5C, (3 << 3) | 5, 0x10, 0x00, 0x0F, 0x05])   # MASK_REG (6B)
    body += bytes([0x51, 0x05])                                    # DELAY_MicroSec (2B)
    body += bytes([0x42, (3 << 3) | 1, 0x00, 0x63, 0x01, 0x08, 0x00, 0x5A])  # SWITCH (8B)
    body += bytes([0x5B])                                          # EOT (1B)
    tbl = struct.pack("<HBBBB", 6 + len(body), 1, 0, 0, 0) + bytes(body)
    res = disasm_atom_table(tbl)
    assert res["ok"] and len(res["ops"]) == 5, res

    live = None
    if DEFAULT_ROM.is_file():
        rom_res = parse_atom_rom_tables(DEFAULT_ROM.read_bytes())
        # Matches verified 57/58 clean-EOT baseline of archived verify_atom_ops.py (slot 24 hits unmapped 0x75).
        assert rom_res["passed"] >= 57 and rom_res["failed"] <= 1, rom_res
        live = {"passed": rom_res["passed"], "failed": rom_res["failed"]}
    return {"ok": True, "synthetic_ops": [o["name"] for o in res["ops"]], "live_5870mac": live}


def main() -> int:
    ap = argparse.ArgumentParser(description="ATI/AMD AtomBIOS command-table disassembler")
    ap.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    ap.add_argument("--table", type=int, help="Disassemble one slot index in detail")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] atombios_disasm: {res}")
        return 0
    raw = args.rom.read_bytes()
    summary = parse_atom_rom_tables(raw)
    if args.table is not None:
        mct_off = int(summary["mct_offset"], 16)
        ptr = struct.unpack_from("<H", raw, mct_off + 4 + args.table * 2)[0]
        tsz = struct.unpack_from("<H", raw, ptr)[0]
        detail = disasm_atom_table(raw[ptr : ptr + tsz])
        print(json.dumps(detail, indent=2))
        return 0
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
