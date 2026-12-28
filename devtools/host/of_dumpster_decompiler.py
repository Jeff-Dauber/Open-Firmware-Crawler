#!/usr/bin/env python3
r"""
PowerMac12,1 (Q63) BootROM 5.2.6f1 Full Analyzer & "### Dumpster ###" Decompiler
(`of_dumpster_decompiler.py`).

Reuses `disasm_ppc_insn` from `of_full_symbolicator.py` and extends it with full
PowerPC 970 (32/64-bit) decoding (also correcting SPR bit-field order in
`mfspr`/`mtspr`), analyzes the dual-bank BootROM layout, low reset vectors,
bare-metal POST & "### Dumpster ###" serial monitor, U4 (CPC945) DDR2/SCOM init,
bounded Entry 1 decompression, all 37 LZSS-compressed Entry 2 FCode/table parcels,
and the shared high region (0xFFFF1B20..0xFFFFFFE8).
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import struct
import sys
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = pathlib.Path(r"live_session")
sys.path.insert(0, str(SCRIPT_DIR))

from of_bootrom_unpacker import apple_of_lzss_decode
from of_full_symbolicator import SPR_NAMES as BASE_SPR_NAMES, disasm_ppc_insn as base_disasm_ppc

ROM_PATH = pathlib.Path(r"captures\udp_rom\bootrom_full_1mb.bin")
SCRATCH_OUT = pathlib.Path(
    r"<HOST_USER_PATH>"
)

PPC970_SPR_NAMES: Dict[int, str] = dict(BASE_SPR_NAMES)
PPC970_SPR_NAMES.update({
    0: "MQ", 1: "XER", 8: "LR", 9: "CTR", 18: "DSISR", 19: "DAR", 22: "DEC",
    25: "SDR1", 26: "SRR0", 27: "SRR1",
    256: "VRSAVE", 259: "SPRG3_R",
    268: "TBL", 269: "TBU",
    272: "SPRG0", 273: "SPRG1", 274: "SPRG2", 275: "SPRG3",
    276: "SCOMC", 277: "SCOMD", 280: "ASR", 282: "EAR", 284: "TBL_W", 285: "TBU_W",
    287: "PVR", 288: "HSPRG0", 304: "HSPRG0_ALT", 305: "HSPRG1",
    310: "HDEC", 312: "HIOR", 314: "HSRR0", 315: "HSRR1", 318: "LPCR",
    319: "LPIDR",
    528: "IBAT0U", 529: "IBAT0L", 530: "IBAT1U", 531: "IBAT1L",
    532: "IBAT2U", 533: "IBAT2L", 534: "IBAT3U", 535: "IBAT3L",
    536: "DBAT0U", 537: "DBAT0L", 538: "DBAT1U", 539: "DBAT1L",
    540: "DBAT2U", 541: "DBAT2L", 542: "DBAT3U", 543: "DBAT3L",
    786: "MMCR0", 787: "PMC1", 788: "PMC2", 795: "MMCR0_S", 798: "MMCR1",
    952: "MMCR0_970", 1008: "HID0", 1009: "HID1", 1012: "HID4",
    1013: "DABR", 1014: "HID5", 1015: "DABRX", 1023: "PIR",
    276: "SCOMC", 277: "SCOMD",
})
# Note: in PPC970, SCOMC=276, SCOMD=277, HIOR=311? Wait verify IBM PPC970FX UM:
# Check SPR 311 vs 312; keep numeric fallback when uncertain.
PPC970_SPR_NAMES[311] = "HIOR"
PPC970_SPR_NAMES[312] = "SPR_312"
PPC970_SPR_NAMES[276] = "SPR_276(SCOMC?)"
PPC970_SPR_NAMES[277] = "SPR_277(SCOMD?)"
# Actually in IBM PPC970FX User's Manual:
#   SCOMC = 276 (0x114), SCOMD = 277 (0x115), HIOR = 311 (0x137), HSPRG0 = 304, HSPRG1 = 305.
#   HID0 = 1008, HID1 = 1009, HID4 = 1012, HID5 = 1014, DABR = 1013, DABRX = 1015.
#   SPRG0..3 = 272..275, VRSAVE = 256, TBL/TBU = 268/269, PVR = 287, PIR = 1023.
PPC970_SPR_NAMES[276] = "SCOMC"
PPC970_SPR_NAMES[277] = "SCOMD"
PPC970_SPR_NAMES[304] = "HSPRG0"
PPC970_SPR_NAMES[305] = "HSPRG1"
PPC970_SPR_NAMES[310] = "HDEC"
PPC970_SPR_NAMES[311] = "HIOR"
PPC970_SPR_NAMES[314] = "HSRR0"
PPC970_SPR_NAMES[315] = "HSRR1"
PPC970_SPR_NAMES[536] = "DBAT0U"
PPC970_SPR_NAMES[537] = "DBAT0L"
PPC970_SPR_NAMES[528] = "IBAT0U"
PPC970_SPR_NAMES[529] = "IBAT0L"
PPC970_SPR_NAMES[560] = "IBAT4U"
PPC970_SPR_NAMES[561] = "IBAT4L"
PPC970_SPR_NAMES[568] = "DBAT4U"
PPC970_SPR_NAMES[569] = "DBAT4L"


def _mask32(mb: int, me: int) -> int:
    if mb <= me:
        return ((1 << (32 - mb)) - 1) ^ ((1 << (31 - me)) - 1)
    return (((1 << (32 - mb)) - 1) | (0xFFFFFFFF ^ ((1 << (31 - me)) - 1))) & 0xFFFFFFFF


def _mask64(mb: int, me: int) -> int:
    if mb <= me:
        return ((1 << (64 - mb)) - 1) ^ ((1 << (63 - me)) - 1)
    return (((1 << (64 - mb)) - 1) | (((1 << 64) - 1) ^ ((1 << (63 - me)) - 1))) & ((1 << 64) - 1)


def _cr_cond(bo: int, bi: int) -> str:
    cr_field = bi >> 2
    cr_bit = bi & 3
    bit_names = ("lt", "gt", "eq", "so")
    inv_names = ("ge", "le", "ne", "ns")
    cf = f"cr{cr_field}" if cr_field else ""
    if (bo & 0x14) == 0x14:
        return ""
    if (bo & 0x1C) == 0x04:  # branch if bit == 0
        m = inv_names[cr_bit]
        return f"{m} {cf}".strip()
    if (bo & 0x1C) == 0x0C:  # branch if bit == 1
        m = bit_names[cr_bit]
        return f"{m} {cf}".strip()
    if (bo & 0x10) == 0x00:
        dnz = "dnz" if (bo & 0x02) else "dz"
        if bo & 0x04:
            return dnz
        cond = bit_names[cr_bit] if (bo & 0x08) else inv_names[cr_bit]
        return f"bo={bo},bi={bi}({dnz},{cond}{cf})"
    return f"bo={bo},bi={bi}"


def disasm_ppc970(ins: int, pc: int) -> str:
    """Extended PowerPC 970 (32/64-bit) disassembler wrapping `base_disasm_ppc`."""
    op = (ins >> 26) & 0x3F
    rd = (ins >> 21) & 0x1F  # rs/rd/bo
    ra = (ins >> 16) & 0x1F  # ra/bi
    rb = (ins >> 11) & 0x1F
    rc = ins & 1
    imm_s = struct.unpack(">h", struct.pack(">H", ins & 0xFFFF))[0]
    imm_u = ins & 0xFFFF

    # Fixed exact opcodes first
    if ins == 0x4C000024:
        return "rfid"
    if ins == 0x4C000064:
        return "rfi"
    if ins == 0x4C000224:
        return "hrfid"
    if ins == 0x7C0003E4:
        return "slbia"
    if ins == 0x7C00046C:
        return "tlbsync"
    if ins == 0x7C0004AC:
        return "sync"
    if ins == 0x7C2004AC:
        return "lwsync"
    if ins == 0x7C4004AC:
        return "ptesync"
    if ins == 0x4C00012C:
        return "isync"
    if ins == 0x7C0006AC:
        return "eieio"
    if ins == 0x4E800020:
        return "blr"
    if ins == 0x4E800021:
        return "blrl"
    if ins == 0x4E800420:
        return "bctr"
    if ins == 0x4E800421:
        return "bctrl"

    # Primary opcode 31: fix SPR bit ordering! (base_disasm_ppc had halves swapped)
    if op == 31:
        xo = (ins >> 1) & 0x3FF
        xo9 = (ins >> 1) & 0x1FF
        spr = ((ins >> 11) & 0x1F) << 5 | ((ins >> 16) & 0x1F)
        spr_str = PPC970_SPR_NAMES.get(spr, f"SPR_{spr}")
        if xo == 339:
            if spr == 8:
                return f"mflr r{rd}"
            if spr == 9:
                return f"mfctr r{rd}"
            return f"mfspr r{rd}, {spr_str}"
        if xo == 467:
            if spr == 8:
                return f"mtlr r{rd}"
            if spr == 9:
                return f"mtctr r{rd}"
            return f"mtspr {spr_str}, r{rd}"
        if xo == 371:
            tbr = spr
            tb_nm = {268: "TBL", 269: "TBU"}.get(tbr, f"TBR_{tbr}")
            return f"mftb r{rd}, {tb_nm}"
        if xo == 19:
            return f"mfcr r{rd}"
        if xo == 144:
            fxm = (ins >> 12) & 0xFF
            if fxm == 0xFF:
                return f"mtcr r{rd}"
            return f"mtcrf 0x{fxm:02X}, r{rd}"
        if xo == 26:
            return f"cntlzw{'.' if rc else ''} r{ra}, r{rd}"
        if xo == 58:
            return f"cntlzd{'.' if rc else ''} r{ra}, r{rd}"
        if xo == 28:
            return f"and{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 60:
            return f"andc{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 124:
            if rd == rb:
                return f"not{'.' if rc else ''} r{ra}, r{rd}"
            return f"nor{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 316:
            return f"xor{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 412:
            return f"orc{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 444:
            if rd == rb:
                return f"mr{'.' if rc else ''} r{ra}, r{rd}"
            return f"or{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 24:
            return f"slw{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 536:
            return f"srw{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 27:
            return f"sld{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 539:
            return f"srd{'.' if rc else ''} r{ra}, r{rd}, r{rb}"
        if xo == 824:
            return f"srawi{'.' if rc else ''} r{ra}, r{rd}, {rb}"
        if xo == 922:
            return f"extsh{'.' if rc else ''} r{ra}, r{rd}"
        if xo == 954:
            return f"extsb{'.' if rc else ''} r{ra}, r{rd}"
        if xo == 986:
            return f"extsw{'.' if rc else ''} r{ra}, r{rd}"
        if xo == 0:
            crf = rd >> 2
            l = rd & 1
            return f"cmp{'d' if l else 'w'} cr{crf}, r{ra}, r{rb}"
        if xo == 32:
            crf = rd >> 2
            l = rd & 1
            return f"cmpl{'d' if l else 'w'} cr{crf}, r{ra}, r{rb}"
        if xo9 == 266:
            oe = "o" if (ins & 0x400) else ""
            return f"add{oe}{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 10:
            return f"addc{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 138:
            return f"adde{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 40:
            return f"subf{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 8:
            return f"subfc{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 136:
            return f"subfe{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 104:
            return f"neg{'.' if rc else ''} r{rd}, r{ra}"
        if xo9 == 235:
            return f"mullw{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 233:
            return f"mulld{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 11:
            return f"mulhwu{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 459:
            return f"divwu{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo9 == 491:
            return f"divw{'.' if rc else ''} r{rd}, r{ra}, r{rb}"
        if xo == 21:
            return f"ldx r{rd}, r{ra}, r{rb}"
        if xo == 23:
            return f"lwzx r{rd}, r{ra}, r{rb}"
        if xo == 55:
            return f"lwzux r{rd}, r{ra}, r{rb}"
        if xo == 87:
            return f"lbzx r{rd}, r{ra}, r{rb}"
        if xo == 119:
            return f"lbzux r{rd}, r{ra}, r{rb}"
        if xo == 279:
            return f"lhzx r{rd}, r{ra}, r{rb}"
        if xo == 149:
            return f"stdx r{rd}, r{ra}, r{rb}"
        if xo == 151:
            return f"stwx r{rd}, r{ra}, r{rb}"
        if xo == 215:
            return f"stbx r{rd}, r{ra}, r{rb}"
        if xo == 407:
            return f"sthx r{rd}, r{ra}, r{rb}"
        if xo == 534:
            return f"lwbrx r{rd}, r{ra}, r{rb}"
        if xo == 662:
            return f"stwbrx r{rd}, r{ra}, r{rb}"
        if xo == 790:
            return f"lhbrx r{rd}, r{ra}, r{rb}"
        if xo == 918:
            return f"sthbrx r{rd}, r{ra}, r{rb}"
        if xo == 54:
            return f"dcbst r{ra}, r{rb}"
        if xo == 86:
            return f"dcbf r{ra}, r{rb}"
        if xo == 246:
            return f"dcbtst r{ra}, r{rb}"
        if xo == 278:
            return f"dcbt r{ra}, r{rb}"
        if xo == 470:
            return f"dcbi r{ra}, r{rb}"
        if xo == 982:
            return f"icbi r{ra}, r{rb}"
        if xo == 1014:
            return f"dcbz r{ra}, r{rb}"
        if xo == 434:
            return f"slbie r{rb}"
        if xo == 306:
            return f"tlbie r{rb}"
        if xo == 915:
            return f"slbmfee r{rd}, r{rb}"
        if xo == 851:
            return f"slbmfev r{rd}, r{rb}"
        if xo == 402:
            return f"slbmte r{rd}, r{rb}"
        if xo == 83:
            return f"mfmsr r{rd}"
        if xo == 146:
            return f"mtmsr r{rd}"
        if xo == 178:
            l = (ins >> 16) & 1
            return f"mtmsrd r{rd}" + (f", {l}" if l else "")
        if xo == 533:
            return f"lswx r{rd}, r{ra}, r{rb}"
        if xo == 661:
            return f"stswx r{rd}, r{ra}, r{rb}"
        if xo == 597:
            return f"lswi r{rd}, r{ra}, {rb}"
        if xo == 725:
            return f"stswi r{rd}, r{ra}, {rb}"

    # Immediate/compare/rotate/branch ops
    if op == 10:
        crf = rd >> 2
        l = rd & 1
        return f"cmpl{'d' if l else 'w'}i cr{crf}, r{ra}, 0x{imm_u:X}"
    if op == 11:
        crf = rd >> 2
        l = rd & 1
        return f"cmp{'d' if l else 'w'}i cr{crf}, r{ra}, {imm_s}"
    if op == 12:
        return f"addic r{rd}, r{ra}, {imm_s}"
    if op == 13:
        return f"addic. r{rd}, r{ra}, {imm_s}"
    if op == 8:
        return f"subfic r{rd}, r{ra}, {imm_s}"
    if op == 7:
        return f"mulli r{rd}, r{ra}, {imm_s}"
    if op == 25:
        return f"oris r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 26:
        return f"xori r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 27:
        return f"xoris r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 28:
        return f"andi. r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 29:
        return f"andis. r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 20:
        sh = rb
        mb = (ins >> 6) & 0x1F
        me = (ins >> 1) & 0x1F
        return f"rlwimi{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}, {me} /*mask=0x{_mask32(mb,me):08X}*/"
    if op == 21:
        sh = rb
        mb = (ins >> 6) & 0x1F
        me = (ins >> 1) & 0x1F
        if mb == 0 and me == 31 - sh:
            return f"slwi{'.' if rc else ''} r{ra}, r{rd}, {sh}"
        if me == 31 and sh != 0 and mb == 32 - sh:
            return f"srwi{'.' if rc else ''} r{ra}, r{rd}, {32 - sh}"
        if sh == 0:
            return f"clrlwi/rlwinm r{ra}, r{rd}, 0, {mb}, {me} /*mask=0x{_mask32(mb,me):08X}*/"
        return f"rlwinm{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}, {me} /*mask=0x{_mask32(mb,me):08X}*/"
    if op == 23:
        mb = (ins >> 6) & 0x1F
        me = (ins >> 1) & 0x1F
        return f"rlwnm{'.' if rc else ''} r{ra}, r{rd}, r{rb}, {mb}, {me}"
    if op == 30:
        xo3 = (ins >> 2) & 0x7
        sh = ((ins >> 11) & 0x1F) | (((ins >> 1) & 1) << 5)
        mb = ((ins >> 6) & 0x1F) | (((ins >> 5) & 1) << 5)
        if xo3 == 0:
            return f"rldicl{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}"
        if xo3 == 1:
            return f"rldicr{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}"
        if xo3 == 2:
            return f"rldic{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}"
        if xo3 == 3:
            return f"rldimi{'.' if rc else ''} r{ra}, r{rd}, {sh}, {mb}"
        if xo3 == 8 >> 1:
            return f"rldcl{'.' if rc else ''} r{ra}, r{rd}, r{rb}, {mb}"
        if xo3 == 9 >> 1:
            return f"rldcr{'.' if rc else ''} r{ra}, r{rd}, r{rb}, {mb}"
    if op == 16:  # bc
        bd = imm_s & ~3
        aa = (ins >> 1) & 1
        lk = ins & 1
        tgt = (bd if aa else pc + bd) & 0xFFFFFFFF
        c = _cr_cond(rd, ra)
        sfx = ("l" if lk else "") + ("a" if aa else "")
        if c == "dnz":
            return f"bdnz{sfx} 0x{tgt:08X}"
        if c == "dz":
            return f"bdz{sfx} 0x{tgt:08X}"
        if c:
            return f"b{sfx} ({c}) 0x{tgt:08X}"
        return f"bc{sfx} {rd}, {ra}, 0x{tgt:08X}"
    if op == 19:
        xo = (ins >> 1) & 0x3FF
        if xo == 16:
            c = _cr_cond(rd, ra)
            return f"b{'l' if rc else ''}r ({c})" if c else ("blrl" if rc else "blr")
        if xo == 528:
            c = _cr_cond(rd, ra)
            return f"b{'l' if rc else ''}ctr ({c})" if c else ("bctrl" if rc else "bctr")
        if xo == 0:
            return f"mcrf cr{rd>>2}, cr{ra>>2}"
        if xo == 193:
            return f"crxor {rd}, {ra}, {rb}" if not (rd == ra == rb) else f"crclr {rd}"
        if xo == 289:
            return f"creqv {rd}, {ra}, {rb}" if not (rd == ra == rb) else f"crset {rd}"
        if xo == 449:
            return f"cror {rd}, {ra}, {rb}"
        if xo == 417:
            return f"crorc {rd}, {ra}, {rb}"
        if xo == 257:
            return f"crand {rd}, {ra}, {rb}"
        if xo == 129:
            return f"crandc {rd}, {ra}, {rb}"
        if xo == 225:
            return f"crnand {rd}, {ra}, {rb}"
        if xo == 33:
            return f"crnor {rd}, {ra}, {rb}"
    if op == 35:
        return f"lbzu r{rd}, {imm_s}(r{ra})"
    if op == 39:
        return f"stbu r{rd}, {imm_s}(r{ra})"
    if op == 40:
        return f"lhz r{rd}, {imm_s}(r{ra})"
    if op == 42:
        return f"lha r{rd}, {imm_s}(r{ra})"
    if op == 44:
        return f"sth r{rd}, {imm_s}(r{ra})"
    if op == 45:
        return f"sthu r{rd}, {imm_s}(r{ra})"
    if op == 46:
        return f"lmw r{rd}, {imm_s}(r{ra})"
    if op == 47:
        return f"stmw r{rd}, {imm_s}(r{ra})"
    if op == 58:
        ds = imm_s & ~3
        if (ins & 3) == 1:
            return f"ldu r{rd}, {ds}(r{ra})"
        if (ins & 3) == 2:
            return f"lwa r{rd}, {ds}(r{ra})"
    if op == 62 and (ins & 3) == 1:
        return f"stdu r{rd}, {imm_s & ~3}(r{ra})"

    return base_disasm_ppc(ins, pc)


def disasm_range(buf: bytes, base_va: int, start_off: int, end_off: int) -> List[str]:
    lines = []
    for off in range(start_off, min(end_off, len(buf)), 4):
        w = struct.unpack_from(">I", buf, off)[0]
        va = base_va + off
        lines.append(f"  0x{va:08X}: {w:08X}  {disasm_ppc970(w, va)}")
    return lines


def fcode_scan(buf: bytes, label: str) -> List[Dict[str, object]]:
    hits = []
    for pat_b, pat_nm in [
        (b"\xf1\x08", "start1_fmt08"),
        (b"\xfd\x08", "version1_fmt08"),
        (b"\xf0\x08", "start0_fmt08"),
        (b"\xf2\x08", "start2_fmt08"),
        (b"\xf3\x08", "start4_fmt08"),
    ]:
        pos = 0
        while True:
            idx = buf.find(pat_b, pos)
            if idx < 0:
                break
            pos = idx + 1
            if idx + 8 <= len(buf):
                cksum, flen = struct.unpack_from(">HI", buf, idx + 2)
                if 16 <= flen <= 0x100000 and idx + flen <= len(buf) + 16:
                    end = min(idx + flen, len(buf))
                    calc = sum(buf[idx + 8 : end]) & 0xFFFF
                    if calc == cksum:
                        hits.append({
                            "label": label,
                            "offset": f"0x{idx:06X}",
                            "kind": pat_nm,
                            "length": flen,
                            "checksum": f"0x{cksum:04X}",
                            "verified": True,
                        })
    return hits


def keyword_scan(buf: bytes, label: str) -> Dict[str, List[str]]:
    kws = [
        b"Aphrodite", b"ATY,", b"RV370", b"RV380", b"fcode", b"Dumpster",
        b"scomc", b"scom", b"chime", b"startup", b"boot-beep", b"sound",
        b"POST:", b"password", b"security", b"debug", b"Apollo", b"M23",
        b"CPC945", b"Kodiak", b"U4", b"U3", b"Shasta", b"SMU", b"Pulsar",
        b"Apple Computer", b"FirmWorks", b"Open Firmware", b"PowerMac12,1",
        b"Q63", b"5.2.6f1", b"2005",
    ]
    out: Dict[str, List[str]] = {}
    for kw in kws:
        found = []
        for m in re.finditer(re.escape(kw), buf, re.IGNORECASE):
            s = max(0, m.start() - 12)
            e = min(len(buf), m.end() + 20)
            ctx = "".join(chr(b) if 32 <= b < 127 else "." for b in buf[s:e])
            found.append(f"0x{m.start():06X}: {ctx}")
            if len(found) >= 12:
                break
        if found:
            out[kw.decode("ascii")] = found
    return out


def extract_dumpster_table(rom: bytes) -> List[Dict[str, object]]:
    entries = []
    pos = 0xB668
    while pos + 8 <= len(rom):
        name_b = rom[pos : pos + 4]
        insn = struct.unpack_from(">I", rom, pos + 4)[0]
        if name_b == b"\x00\x00\x00\x00" and insn == 0:
            break
        name = name_b.lstrip(b"\x00").decode("ascii", "replace")
        op = (insn >> 26) & 0x3F
        if op == 18:
            li = insn & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            tgt = (0xFFF00000 + pos + 4 + li) & 0xFFFFFFFF
        else:
            tgt = 0
        entries.append({
            "cmd": name,
            "table_addr": f"0x{0xFFF00000 + pos:08X}",
            "branch_insn": f"0x{insn:08X}",
            "handler_va": f"0x{tgt:08X}",
            "bank1_va": f"0x{tgt + 0x78000:08X}",
            "entry0_off": f"0x{tgt - 0xFFF08000:04X}",
        })
        pos += 8
    return entries


def unpack_entry2_parcels(rom: bytes) -> Tuple[List[Dict[str, object]], Dict[str, bytes]]:
    e2_base = 0x80000 + 0x53300
    e2_end = 0x80000 + 0x69100
    e2 = rom[e2_base:e2_end]
    parcels: List[Dict[str, object]] = []
    decoded_map: Dict[str, bytes] = {}
    pos = 0
    idx = 0
    while pos + 0x20 <= len(e2):
        sz = struct.unpack_from(">I", e2, pos)[0]
        if sz == 0 or pos + sz > len(e2):
            break
        nm = e2[pos + 4 : pos + 0x20].split(b"\x00", 1)[0].decode("ascii", "replace")
        comp = e2[pos + 0x20 : pos + sz]
        dec = apple_of_lzss_decode(comp, max_out=0x200000)
        # Inspect 16-byte parcel header + inner FCode header
        hdr_words = [f"0x{x:08X}" for x in struct.unpack_from(">IIII", dec, 0)] if len(dec) >= 16 else []
        fcode_info: Optional[Dict[str, object]] = None
        if len(dec) >= 24 and dec[16] in (0xF0, 0xF1, 0xF2, 0xF3, 0xFD):
            start_tok = dec[16]
            fmt = dec[17]
            ck, flen = struct.unpack_from(">HI", dec, 18)
            calc = sum(dec[24 : min(len(dec), 16 + flen)]) & 0xFFFF
            fcode_info = {
                "start": f"0x{start_tok:02X}",
                "format": f"0x{fmt:02X}",
                "checksum": f"0x{ck:04X}",
                "calc_checksum": f"0x{calc:04X}",
                "checksum_ok": (ck == calc),
                "fcode_len": flen,
            }
        # Extract notable ASCII strings inside decompressed parcel
        p_strs = [m.group().decode("ascii") for m in re.finditer(rb"[\x20-\x7e]{6,}", dec)]
        parcels.append({
            "index": idx,
            "name": nm,
            "bank1_va": f"0x{0xFFF00000 + e2_base + pos:08X}",
            "bank0_va": f"0x{0xFFF00000 + e2_base - 0x78000 + pos:08X}",
            "comp_bytes": sz - 0x20,
            "total_rec_bytes": sz,
            "decomp_bytes": len(dec),
            "header_words": hdr_words,
            "fcode": fcode_info,
            "sample_strings": p_strs[:10],
            "sha256": hashlib.sha256(dec).hexdigest()[:16],
        })
        decoded_map[nm] = dec
        pos += sz
        idx += 1
    return parcels, decoded_map


def main() -> None:
    SCRATCH_OUT.mkdir(parents=True, exist_ok=True)
    rom = ROM_PATH.read_bytes()
    assert len(rom) == 0x100000

    # 1. Check Bank 0 vs Bank 1 diffs + Checksum hypothesis
    b0 = rom[0x08000:0x79B20]
    b1 = rom[0x80000:0xF1B20]
    diffs = [
        {"rel_off": f"0x{i:06X}", "b0_va": f"0x{0xFFF08000+i:08X}", "b0": f"0x{b0[i]:02X}",
         "b1_va": f"0x{0xFFF80000+i:08X}", "b1": f"0x{b1[i]:02X}"}
        for i in range(len(b0)) if b0[i] != b1[i]
    ]

    # Test Adler32 / CRC32 / 32-bit word sum on Bank 0 and Bank 1 trailers
    import zlib
    ck_tests = {
        "b0_trailer": f"0x{struct.unpack_from('>I', rom, 0x7FFFC)[0]:08X}",
        "b1_trailer": f"0x{struct.unpack_from('>I', rom, 0xFFFFC)[0]:08X}",
        "b0_e0_end_word": f"0x{struct.unpack_from('>I', rom, 0x08000+0xD6E4)[0]:08X}",
        "b1_e0_end_word": f"0x{struct.unpack_from('>I', rom, 0x80000+0xD6E4)[0]:08X}",
        "b0_adler_08_7FFFC": f"0x{zlib.adler32(rom[0x08000:0x7FFFC]) & 0xFFFFFFFF:08X}",
        "b0_crc32_08_7FFFC": f"0x{zlib.crc32(rom[0x08000:0x7FFFC]) & 0xFFFFFFFF:08X}",
        "b1_adler_80_FFFFC": f"0x{zlib.adler32(rom[0x80000:0xFFFFC]) & 0xFFFFFFFF:08X}",
        "b1_crc32_80_FFFFC": f"0x{zlib.crc32(rom[0x80000:0xFFFFC]) & 0xFFFFFFFF:08X}",
        "b0_sum32_08_7FFFC": f"0x{sum(struct.unpack(f'>{0x77FFC//4}I', rom[0x08000:0x7FFFC])) & 0xFFFFFFFF:08X}",
        "b1_sum32_80_FFFFC": f"0x{sum(struct.unpack(f'>{0x7FFFC//4}I', rom[0x80000:0xFFFFC])) & 0xFFFFFFFF:08X}",
    }

    # 2. Properly bounded Entry 1 decompression
    e1_comp = rom[0x80000 + 0xD700 : 0x80000 + 0xD700 + 0x45BE4]
    e1_dec = apple_of_lzss_decode(e1_comp, max_out=0x200000)
    (SCRATCH_OUT / "entry1_bounded_unpacked.bin").write_bytes(e1_dec)

    # 3. Unpack all 37 Entry 2 parcels
    parcels, parcel_bytes = unpack_entry2_parcels(rom)
    # Save combined Entry 2 unpacked JSON summary
    print(f"[+] Bank 0 vs Bank 1 diffs: {len(diffs)} bytes")
    print(f"[+] Entry 1 bounded LZSS: {len(e1_comp):,} -> {len(e1_dec):,} B (0x{len(e1_dec):X})")
    print(f"[+] Entry 2 parcels unpacked: {len(parcels)} (all FCode checksums ok? {sum(1 for p in parcels if p['fcode'] and p['fcode']['checksum_ok'])}/{sum(1 for p in parcels if p['fcode'])})")

    # 4. Dumpster command table
    dumpster_cmds = extract_dumpster_table(rom)
    print(f"[+] Dumpster command table entries: {len(dumpster_cmds)}")

    # 5. Keyword & FCode scans across ALL sections
    scans = {
        "low_0xFFF00000": keyword_scan(rom[0x00000:0x04000], "low_0xFFF00000"),
        "entry0_0xFFF08000": keyword_scan(rom[0x08000:0x08000 + 0xD6E8], "entry0"),
        "entry1_unpacked": keyword_scan(e1_dec, "entry1_unpacked"),
        "shared_high_0xFFFF1B20": keyword_scan(rom[0xF1B20:0xFFFF0], "shared_high"),
    }
    fcode_hits = []
    fcode_hits.extend(fcode_scan(rom[0x00000:0x04000], "low_0xFFF00000"))
    fcode_hits.extend(fcode_scan(rom[0x08000:0x08000 + 0xD6E8], "entry0"))
    fcode_hits.extend(fcode_scan(e1_dec, "entry1_unpacked"))
    for nm, pb in parcel_bytes.items():
        fcode_hits.extend(fcode_scan(pb, f"entry2:{nm}"))

    # 6. Check Entry 2 keywords across all parcels
    e2_kw_hits = {}
    for nm, pb in parcel_bytes.items():
        kw = keyword_scan(pb, nm)
        interesting = {k: v for k, v in kw.items() if k in ("Aphrodite", "ATY,", "RV370", "RV380", "Apollo", "M23", "fcode", "chime", "sound", "password", "Dumpster", "scomc", "scom", "Pulsar", "SMU", "CPC945", "Kodiak", "Shasta")}
        if interesting:
            e2_kw_hits[nm] = interesting

    # 7. Save full disassemblies to scratch for deep inspection
    disasm_low = disasm_range(rom, 0xFFF00000, 0x0100, 0x0100 + 0x0180)
    disasm_low += ["", "=== 0xFFF00300..0xFFF003D4 ==="]
    disasm_low += disasm_range(rom, 0xFFF00000, 0x0300, 0x03D4)
    disasm_low += ["", "=== 0xFFF00400..0xFFF00640 ==="]
    disasm_low += disasm_range(rom, 0xFFF00000, 0x0400, 0x0640)
    (SCRATCH_OUT / "disasm_low_reset.txt").write_text("\n".join(disasm_low), encoding="utf-8")

    # Save full Entry 0 disassembly (skipping ASCII string area 0x3084..0x38F0)
    e0 = rom[0x08000 : 0x08000 + 0xD6E8]
    e0_lines = ["=== Entry 0 Code (0xFFF08030..0xFFF0B084) ==="]
    e0_lines += disasm_range(e0, 0xFFF08000, 0x0030, 0x3084)
    e0_lines += ["", "=== Entry 0 Code (0xFFF0B8E0..0xFFF156E4) ==="]
    e0_lines += disasm_range(e0, 0xFFF08000, 0x38E0, 0xD6E4)
    (SCRATCH_OUT / "disasm_entry0.txt").write_text("\n".join(e0_lines), encoding="utf-8")

    # Save low ROM rest (0xFFF00600..0xFFF03F00)
    low_rest = []
    for vec in (0x0600, 0x0700, 0x0800, 0x0A00, 0x0C00, 0x2800, 0x2900, 0x2A00, 0x2B00):
        low_rest.append(f"=== 0x{0xFFF00000+vec:08X} ===")
        end_v = vec + 0x100
        # trim trailing zeros
        while end_v > vec + 0x10 and struct.unpack_from(">I", rom, end_v - 4)[0] == 0:
            end_v -= 4
        low_rest += disasm_range(rom, 0xFFF00000, vec, end_v)
    low_rest.append("=== 0xFFF03000..0xFFF03D00 ===")
    low_rest += disasm_range(rom, 0xFFF00000, 0x3000, 0x3D00)
    (SCRATCH_OUT / "disasm_low_helpers.txt").write_text("\n".join(low_rest), encoding="utf-8")

    # Also write parcel summary + full JSON report
    summary = {
        "rom_bytes": len(rom),
        "rom_sha256": hashlib.sha256(rom).hexdigest(),
        "bank_diffs": diffs,
        "checksum_tests": ck_tests,
        "entry1_comp_bytes": len(e1_comp),
        "entry1_decomp_bytes": len(e1_dec),
        "entry1_sha256": hashlib.sha256(e1_dec).hexdigest(),
        "dumpster_commands": dumpster_cmds,
        "entry2_parcels": parcels,
        "fcode_hits_count": len(fcode_hits),
        "fcode_hits": fcode_hits,
        "keyword_scans": scans,
        "entry2_keyword_hits": e2_kw_hits,
    }
    (SCRATCH_OUT / "bootrom_analysis.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[+] Wrote analysis JSON and disassemblies to {SCRATCH_OUT}")


if __name__ == "__main__":
    main()
