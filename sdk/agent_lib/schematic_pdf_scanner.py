#!/usr/bin/env python3
"""Zero-dependency Apple 820-xxxx vector schematic PDF text/netlist/IC scanner.

Promoted from archived 820-1766 schematic scanner. Pure Python 3 stdlib.
"""
from __future__ import annotations

import argparse
import json
import re
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_IC_REGEX = (
    r"(LH28F|24C\w*|24LC\w*|24AA\w*|24FC\w*|93C\w*|93LC\w*|25L\w*|25P\w*|25F\w*|"
    r"AT24\w*|AT25\w*|EEPROM|SEEPROM|SPROM|BOOT.?ROM|VBIOS|FLASH|H8S|2116|SMU|"
    r"RADEON|BCM43\w*|BCM57\w*|TAS3004|PCM3052|SPD|EDID|SDB|SPI|I2C|ROM_CS\w*|"
    r"U4_KODIAK|KODIAK|M30280\w*|SATN|S29\w*|338S\w*|341S\w*|343S\w*)"
)


def parse_pdf_objects(data: bytes) -> Dict[int, Tuple[bytes, Optional[bytes]]]:
    """Parse numbered PDF indirect objects into `{obj_num: (dict_bytes, stream_bytes_or_None)}`."""
    objs: Dict[int, Tuple[bytes, Optional[bytes]]] = {}
    obj_re = re.compile(rb"(?:^|[\r\n])(\d+)\s+(\d+)\s+obj\b")
    for m in obj_re.finditer(data):
        obj_num = int(m.group(1))
        start = m.end()
        end_m = re.search(rb"\bendobj\b", data[start:])
        if not end_m:
            continue
        body = data[start : start + end_m.start()]
        sm = re.search(rb"\bstream\r?\n", body)
        if sm:
            dpart = body[: sm.start()]
            s_start = sm.end()
            em = body.rfind(b"endstream")
            spart = body[s_start:em].rstrip(b"\r\n") if em != -1 else body[s_start:]
            objs[obj_num] = (dpart, spart)
        else:
            objs[obj_num] = (body, None)
    return objs


def decode_flate_stream(dpart: bytes, spart: Optional[bytes]) -> bytes:
    """Inflate a PDF `/FlateDecode` stream or return raw stream bytes."""
    if spart is None:
        return b""
    if b"/FlateDecode" in dpart:
        for cand in (spart, spart.rstrip(b"\r\n")):
            try:
                return zlib.decompress(cand)
            except zlib.error:
                continue
        return b""
    return spart


def unescape_pdf_str(s: bytes) -> str:
    """Decode PDF literal string backslash escapes and octal sequences."""
    out = bytearray()
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == 0x5C and i + 1 < n:
            nxt = s[i + 1]
            if nxt in b"01234567":
                oct_d = bytes([nxt])
                i += 2
                for _ in range(2):
                    if i < n and s[i] in b"01234567":
                        oct_d += bytes([s[i]])
                        i += 1
                    else:
                        break
                out.append(int(oct_d, 8) & 0xFF)
                continue
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if nxt in mapping:
                out.append(mapping[nxt])
            elif nxt in (ord("\r"), ord("\n")):
                if nxt == ord("\r") and i + 2 < n and s[i + 2] == ord("\n"):
                    i += 1
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(c)
            i += 1
    return out.decode("latin1", "replace")


def extract_text_from_content(content: bytes) -> List[str]:
    """Extract PDF literal `(...)` and ASCII hex `<...>` text tokens from a content stream."""
    tokens: List[str] = []
    i = 0
    n = len(content)
    while i < n:
        c = content[i]
        if c == ord("("):
            depth = 1
            j = i + 1
            buf = bytearray()
            while j < n and depth > 0:
                ch = content[j]
                if ch == 0x5C and j + 1 < n:
                    buf.append(ch)
                    buf.append(content[j + 1])
                    j += 2
                    continue
                if ch == ord("("):
                    depth += 1
                elif ch == ord(")"):
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                buf.append(ch)
                j += 1
            s = unescape_pdf_str(bytes(buf))
            if s.strip():
                tokens.append(s)
            i = j
        elif c == ord("<") and i + 1 < n and content[i + 1] != ord("<"):
            j = content.find(b">", i + 1)
            if j != -1:
                hx = re.sub(rb"\s+", b"", content[i + 1 : j])
                if len(hx) % 2 == 1:
                    hx += b"0"
                if len(hx) >= 2 and re.fullmatch(rb"[0-9A-Fa-f]+", hx):
                    s = bytes.fromhex(hx.decode("ascii")).decode("latin1", "replace")
                    if all(32 <= ord(ch) < 127 or ch in "\t\r\n" for ch in s) and s.strip():
                        tokens.append(s)
                i = j + 1
            else:
                i += 1
        else:
            i += 1
    return tokens


def get_page_order(objs: Dict[int, Tuple[bytes, Optional[bytes]]]) -> List[int]:
    """Walk the `/Pages` tree to recover logical page object order."""
    pages_objs: Dict[int, List[int]] = {}
    root_pages: Optional[int] = None
    for num, (dpart, _) in objs.items():
        if re.search(rb"/Type\s*/Pages\b", dpart):
            kids_m = re.search(rb"/Kids\s*\[([^\]]*)\]", dpart, re.S)
            kids = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", kids_m.group(1))] if kids_m else []
            pages_objs[num] = kids
            if not re.search(rb"/Parent\b", dpart):
                root_pages = num
    ordered: List[int] = []

    def walk(num: int) -> None:
        if num in pages_objs:
            for k in pages_objs[num]:
                walk(k)
        else:
            ordered.append(num)

    if root_pages is not None:
        walk(root_pages)
    else:
        for num, (dpart, _) in sorted(objs.items()):
            if re.search(rb"/Type\s*/Page\b", dpart) and not re.search(rb"/Type\s*/Pages\b", dpart):
                ordered.append(num)
    return ordered


def extract_pdf_pages(pdf_bytes: bytes) -> List[Dict[str, Any]]:
    """Extract ordered per-page text tokens from a PDF byte buffer."""
    objs = parse_pdf_objects(pdf_bytes)
    pages: List[Dict[str, Any]] = []
    for idx, pnum in enumerate(get_page_order(objs), 1):
        dpart, _ = objs.get(pnum, (b"", None))
        arr_m = re.search(rb"/Contents\s*\[([^\]]*)\]", dpart, re.S)
        if arr_m:
            c_refs = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", arr_m.group(1))]
        else:
            s_m = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", dpart)
            c_refs = [int(s_m.group(1))] if s_m else []
        tokens: List[str] = []
        for cref in c_refs:
            cd, cs = objs.get(cref, (b"", None))
            dec = decode_flate_stream(cd, cs)
            if dec:
                tokens.extend(extract_text_from_content(dec))
        pages.append({"page": idx, "obj": pnum, "tokens": tokens})
    return pages


def search_pdf_keywords(pdf_path: Path, pattern: str = DEFAULT_IC_REGEX) -> Dict[str, Any]:
    """Search every page of a vector PDF for regex matches."""
    rx = re.compile(pattern, re.IGNORECASE)
    pages = extract_pdf_pages(pdf_path.read_bytes())
    hits: Dict[int, List[str]] = {}
    for p in pages:
        found = sorted({m.group(0) for tok in p["tokens"] for m in rx.finditer(tok)})
        if found:
            hits[p["page"]] = found
    return {"pdf": str(pdf_path), "page_count": len(pages), "pattern": pattern, "hits_by_page": hits}


def selftest() -> Dict[str, Any]:
    stream_plain = b"BT (U4_KODIAK) Tj <534D55> Tj ET"
    z = zlib.compress(stream_plain)
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>\nendobj\n"
        b"4 0 obj\n<< /Filter /FlateDecode /Length " + str(len(z)).encode() + b" >>\nstream\n"
        + z + b"\nendstream\nendobj\n%%EOF\n"
    )
    pages = extract_pdf_pages(pdf)
    assert len(pages) == 1, pages
    assert pages[0]["tokens"] == ["U4_KODIAK", "SMU"], pages[0]["tokens"]
    return {"ok": True, "pages": len(pages), "tokens": pages[0]["tokens"]}


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency vector schematic PDF scanner")
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--search", type=str, default=None, help="Regex pattern to match across pages")
    ap.add_argument("--page", type=int, default=None, help="Print tokens for a 1-based page number")
    ap.add_argument("--json-out", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        print(f"[PASS] schematic_pdf_scanner: {selftest()}")
        return 0
    if not args.pdf:
        ap.print_help()
        return 1
    if args.search is not None:
        res = search_pdf_keywords(args.pdf, args.search or DEFAULT_IC_REGEX)
    else:
        pages = extract_pdf_pages(args.pdf.read_bytes())
        if args.page is not None:
            sel = [p for p in pages if p["page"] == args.page]
            res = {"pdf": str(args.pdf), "page": sel[0] if sel else None}
        else:
            res = {"pdf": str(args.pdf), "page_count": len(pages), "pages": pages}
    txt = json.dumps(res, indent=2)
    if args.json_out:
        args.json_out.write_text(txt, encoding="utf-8")
        print(f"Wrote {args.json_out}")
    else:
        print(txt[:8000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
