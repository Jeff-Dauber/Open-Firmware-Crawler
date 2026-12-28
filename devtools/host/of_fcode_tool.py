#!/usr/bin/env python3
r"""
IEEE 1275-1994 FCode Bytecode Detokenizer & PCI Option ROM Inspector (`of_fcode_tool.py`).
Uses the exact 5,312-entry FCode token table extracted from the live G5 `of_ram.bin`
(`all_5471_named_words.json`) + IEEE 1275 standard control/defining token parsers to
detokenize PowerPC Mac PCI/AGP/PCIe Option ROMs (such as `FireGL_X3_mac.rom`).
"""

from __future__ import annotations

import json
import pathlib
import struct
import zipfile
from typing import Dict, List, Optional, Tuple

CAP_DIR = pathlib.Path(r"captures\g5_rip_20261219_155848")
OUT_DIR = pathlib.Path(r"decompiled_rom")
FIREGL_ZIP = pathlib.Path(
    r"Reference Material Archive\04_BootROM_GPU_OptionROM_and_Flashing_Tools\FireGL_X3_mac.rom.zip"
)

# Standard IEEE 1275-1994 FCode 1-byte & 2-byte base table (supplemented by G5's live RAM headers)
STD_FCODE_NAMES: Dict[int, str] = {
    0x000: "end0",
    0x010: "b(lit)",
    0x011: "b(')",
    0x012: 'b(")',
    0x013: "bbranch",
    0x014: "b?branch",
    0x015: "b(loop)",
    0x016: "b(+loop)",
    0x017: "b(do)",
    0x018: "b(?do)",
    0x019: "i",
    0x01A: "j",
    0x01B: "b(leave)",
    0x01C: "b(of)",
    0x01D: "execute",
    0x01E: "+",
    0x01F: "-",
    0x020: "*",
    0x021: "/",
    0x022: "mod",
    0x023: "and",
    0x024: "or",
    0x025: "xor",
    0x026: "invert",
    0x027: "lshift",
    0x028: "rshift",
    0x029: ">>a",
    0x02A: "/mod",
    0x02B: "u/mod",
    0x02C: "negate",
    0x02D: "abs",
    0x02E: "min",
    0x02F: "max",
    0x030: ">r",
    0x031: "r>",
    0x032: "r@",
    0x033: "exit",
    0x034: "0=",
    0x035: "0<>",
    0x036: "0<",
    0x037: "0<=",
    0x038: "0>",
    0x039: "0>=",
    0x03A: "<",
    0x03B: ">",
    0x03C: "=",
    0x03D: "<>",
    0x03E: "u>",
    0x03F: "u<=",
    0x040: "u<",
    0x041: "u>=",
    0x042: ">=",
    0x043: "<=",
    0x044: "between",
    0x045: "within",
    0x046: "drop",
    0x047: "dup",
    0x048: "over",
    0x049: "swap",
    0x04A: "rot",
    0x04B: "-rot",
    0x04C: "tuck",
    0x04D: "nip",
    0x04E: "pick",
    0x04F: "roll",
    0x050: "?dup",
    0x051: "depth",
    0x052: "2drop",
    0x053: "2dup",
    0x054: "2over",
    0x055: "2swap",
    0x056: "2rot",
    0x057: "2/",
    0x058: "u2/",
    0x059: "2*",
    0x05A: "/c",
    0x05B: "/w",
    0x05C: "/l",
    0x05D: "/n",
    0x05E: "ca+",
    0x05F: "wa+",
    0x060: "la+",
    0x061: "na+",
    0x062: "char+",
    0x063: "wa1+",
    0x064: "la1+",
    0x065: "cell+",
    0x06D: "@",
    0x06E: "l@",
    0x06F: "w@",
    0x070: "<w@",
    0x071: "c@",
    0x072: "!",
    0x073: "l!",
    0x074: "w!",
    0x075: "c!",
    0x076: "2@",
    0x077: "2!",
    0x078: "move",
    0x079: "fill",
    0x09F: ".s",
    0x0B1: "b(<mark)",
    0x0B2: "b(>resolve)",
    0x0B5: "new-token",
    0x0B6: "named-token",
    0x0B7: "b(:)",
    0x0B8: "b(value)",
    0x0B9: "b(variable)",
    0x0BA: "b(constant)",
    0x0BB: "b(create)",
    0x0BC: "b(does>)",
    0x0BD: "b(buffer:)",
    0x0BE: "b(field)",
    0x0BF: "b(code)",
    0x0C0: "instance",
    0x0C2: "b(;)",
    0x0C3: "b(to)",
    0x0C4: "b(case)",
    0x0C5: "b(endcase)",
    0x0C6: "b(endof)",
    0x0CA: "external-token",
    0x0CC: "offset16",
    0x0F0: "start0",
    0x0F1: "start1",
    0x0F2: "start2",
    0x0F3: "start4",
    0x0FC: "ferror",
    0x0FD: "version1",
    0x0FF: "end1",
}


def load_g5_fcode_table() -> Dict[int, str]:
    tbl = dict(STD_FCODE_NAMES)
    words_json = CAP_DIR / "all_5471_named_words.json"
    if words_json.exists():
        headers = json.loads(words_json.read_text("utf-8"))
        for h in headers:
            ft = h.get("fcode_token")
            if ft:
                tok = int(ft, 16)
                # Standard IEEE 1275 tokens sit in 0x0010..0x07FF; don't overwrite core b(...) tokens
                if tok not in tbl and tok < 0x1000:
                    tbl[tok] = str(h["name"])
    return tbl


class FCodeDetokenizer:
    def __init__(self, base_tokens: Dict[int, str]) -> None:
        self.tokens: Dict[int, str] = dict(base_tokens)
        self.offset16: bool = True  # `start1` defaults to 16-bit branch offsets (`version1` sets 8-bit until `offset16`)
        self.defined_words: List[Dict[str, object]] = []
        self.strings_found: List[str] = []

    def read_token(self, buf: bytes, pos: int) -> Tuple[int, int]:
        b0 = buf[pos]
        if 0x01 <= b0 <= 0x0F:
            if pos + 1 >= len(buf):
                return b0, pos + 1
            return (b0 << 8) | buf[pos + 1], pos + 2
        return b0, pos + 1

    def read_offset(self, buf: bytes, pos: int) -> Tuple[int, int]:
        if self.offset16:
            val = struct.unpack_from(">h", buf, pos)[0]
            return val, pos + 2
        val = struct.unpack_from(">b", buf, pos)[0]
        return val, pos + 1

    def detokenize(self, fcode_img: bytes, max_tokens: int = 40000) -> str:
        lines: List[str] = []
        pos = 0
        if fcode_img[0] in (0xF0, 0xF1, 0xF2, 0xF3):
            fmt = fcode_img[1]
            cksum, flen = struct.unpack_from(">HI", fcode_img, 2)
            # Compute actual IEEE 1275 16-bit byte-sum checksum of body (`pos=8..flen`)
            body_end = min(flen, len(fcode_img))
            calc_cksum = sum(fcode_img[8:body_end]) & 0xFFFF
            lines.append(
                f"\\ FCode Header: {STD_FCODE_NAMES.get(fcode_img[0], hex(fcode_img[0]))} "
                f"format=0x{fmt:02X} checksum=0x{cksum:04X} (calc=0x{calc_cksum:04X}) length={flen} (0x{flen:X}) bytes"
            )
            self.offset16 = fcode_img[0] != 0xFD
            pos = 8
            limit = body_end
        else:
            limit = len(fcode_img)

        cur_line: List[str] = []
        indent = 0
        pending_def_name: Optional[str] = None
        pending_def_tok: Optional[int] = None

        def flush() -> None:
            if cur_line:
                lines.append(("  " * max(indent, 0)) + " ".join(cur_line))
                cur_line.clear()

        steps = 0
        while pos < limit and steps < max_tokens:
            steps += 1
            tok_pos = pos
            tok, pos = self.read_token(fcode_img, pos)
            tname = self.tokens.get(tok, f"fcode_{tok:03x}")

            if tok in (0x000, 0x0FF):  # end0 / end1
                cur_line.append(tname)
                flush()
                lines.append(f"\\ --- {tname} at offset 0x{tok_pos:05X} ---")
                break

            if tok == 0x0FD:  # version1 (8-bit offsets initially)
                self.offset16 = False
                cur_line.append("version1")
                flush()
                continue

            if tok == 0x0CC:  # offset16
                self.offset16 = True
                cur_line.append("offset16")
                flush()
                continue

            if tok == 0x010:  # b(lit) + 32-bit big-endian literal
                val = struct.unpack_from(">I", fcode_img, pos)[0]
                pos += 4
                cur_line.append(f"0x{val:x}")
                continue

            if tok == 0x011 or tok == 0x0C3:  # b(') or b(to) + token
                arg_tok, pos = self.read_token(fcode_img, pos)
                aname = self.tokens.get(arg_tok, f"tok_{arg_tok:03x}")
                cur_line.append(("[']" if tok == 0x011 else "to") + f" {aname}")
                continue

            if tok == 0x012:  # b(") + len_byte + chars
                slen = fcode_img[pos]
                sb = fcode_img[pos + 1 : pos + 1 + slen]
                pos += 1 + slen
                stxt = "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in sb)
                if len(stxt) >= 3:
                    self.strings_found.append(stxt)
                cur_line.append(f'"{stxt}"')
                continue

            if tok in (0x013, 0x014, 0x015, 0x016, 0x017, 0x018, 0x01C):  # branch / ?branch / loop / do / of + offset
                off_pos = pos
                rel, pos = self.read_offset(fcode_img, pos)
                dest = off_pos + rel
                cur_line.append(f"{tname}->0x{dest:04x}({rel:+d})")
                if tok in (0x013, 0x014, 0x017, 0x018):
                    flush()
                continue

            if tok in (0x0B5, 0x0B6, 0x0CA):  # new-token / named-token / external-token
                flush()
                if tok in (0x0B6, 0x0CA):  # has counted string name!
                    slen = fcode_img[pos]
                    nm_b = fcode_img[pos + 1 : pos + 1 + slen]
                    pos += 1 + slen
                    nm = nm_b.decode("latin1", "replace")
                else:
                    nm = ""
                new_tok, pos = self.read_token(fcode_img, pos)
                final_nm = nm if nm else f"priv_{new_tok:03x}"
                self.tokens[new_tok] = final_nm
                pending_def_name = final_nm
                pending_def_tok = new_tok
                kind_tag = "external" if tok == 0x0CA else ("named" if tok == 0x0B6 else "private")
                self.defined_words.append({"token": f"0x{new_tok:03X}", "name": final_nm, "visibility": kind_tag, "offset": f"0x{tok_pos:05X}"})
                continue

            if tok in (0x0B7, 0x0B8, 0x0B9, 0x0BA, 0x0BB, 0x0BD, 0x0BE):  # b(:) b(value) b(variable) b(constant) b(create) b(buffer:) b(field)
                def_kind = {
                    0x0B7: ":", 0x0B8: "value", 0x0B9: "variable",
                    0x0BA: "constant", 0x0BB: "create", 0x0BD: "buffer:", 0x0BE: "field",
                }[tok]
                nm = pending_def_name or f"unnamed_{tok_pos:04x}"
                tk_note = f" [tok=0x{pending_def_tok:03X}]" if pending_def_tok is not None else ""
                pending_def_name = None
                pending_def_tok = None
                if tok == 0x0B7:
                    flush()
                    lines.append(f"\n: {nm}  \\ @0x{tok_pos:05X}{tk_note}")
                    indent = 1
                else:
                    cur_line.append(f"{def_kind} {nm}{tk_note}")
                    flush()
                continue

            if tok == 0x0C2:  # b(;)
                cur_line.append(";")
                flush()
                indent = 0
                continue

            cur_line.append(tname)
            if tname in ("property", "finish-device", "new-device") or len(" ".join(cur_line)) > 88:
                flush()

        flush()
        return "\n".join(lines)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tbl = load_g5_fcode_table()
    print(f"[+] Loaded {len(tbl)} FCode base tokens (IEEE 1275 + G5 live RAM header table)")

    with zipfile.ZipFile(FIREGL_ZIP) as zf:
        rom_bytes = zf.read("FireGL_X3_mac.rom")

    pcir_off = struct.unpack_from("<H", rom_bytes, 0x18)[0]
    vid, did = struct.unpack_from("<HH", rom_bytes, pcir_off + 4)
    fcode_off = struct.unpack_from("<H", rom_bytes, 0x02)[0]  # Pointer to FCode image in PCI ROM header @ +0x02!
    print(f"[*] FireGL_X3_mac.rom: {len(rom_bytes):,} bytes, VID=0x{vid:04X} DID=0x{did:04X}, FCode @ 0x{fcode_off:04X}")

    detok = FCodeDetokenizer(tbl)
    fth_src = detok.detokenize(rom_bytes[fcode_off:])
    out_fth = OUT_DIR / "07_FireGL_X3_OptionROM_detokenized.fth"
    out_fth.write_text(fth_src, encoding="utf-8")

    summary = {
        "rom_file": "FireGL_X3_mac.rom",
        "pci_id": f"{vid:04x}:{did:04x}",
        "fcode_offset": f"0x{fcode_off:04X}",
        "defined_fcode_words_count": len(detok.defined_words),
        "external_or_named_words": [w for w in detok.defined_words if w["visibility"] != "private"],
        "sample_strings": detok.strings_found[:50],
    }
    (OUT_DIR / "07_FireGL_X3_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[+] Detokenized FireGL_X3_mac.rom -> {out_fth.name} ({out_fth.stat().st_size:,} bytes, {len(detok.defined_words)} FCode words!)")
    print("  External/Named GPU FCode methods:", [w["name"] for w in summary["external_or_named_words"][:35]])
    print("  Sample ROM strings:", summary["sample_strings"][:20])


if __name__ == "__main__":
    main()
