#!/usr/bin/env python3
"""Fat/thin PPC32 Mach-O, MH_OBJECT relocation, XCOFF32 BootX, & PPC32 disassembler.

Promoted and unified from archived BootX/XNU and IONDRVSupport analyzers.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _sext16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def _sext26(v: int) -> int:
    return v - 0x4000000 if v & 0x2000000 else v


def extract_ppc_slice(data: bytes) -> bytes:
    """Return the big-endian PPC32 Mach-O slice from a thin or fat universal binary."""
    if len(data) < 28:
        raise ValueError("Input too small for Mach-O header")
    magic = struct.unpack_from(">I", data, 0)[0]
    if magic == 0xFEEDFACE:
        return data
    if magic == 0xCAFEBABE:
        nfat = struct.unpack_from(">I", data, 4)[0]
        for i in range(nfat):
            cputype, _cpusub, off, sz, _align = struct.unpack_from(">IIIII", data, 8 + i * 20)
            if cputype == 18:  # CPU_TYPE_POWERPC
                return data[off : off + sz]
        raise ValueError("Universal binary contains no PPC32 slice (cputype=18)")
    raise ValueError(f"Unsupported Mach-O magic: 0x{magic:08X}")


def disasm_ppc_insn(word: int, pc: int = 0) -> str:
    """Standalone big-endian PowerPC 32/970 decoder for common prolog/branch/ALU instructions."""
    if word == 0x60000000:
        return "nop"
    if word == 0x4E800020:
        return "blr"
    if word == 0x4E800420:
        return "bctr"
    if word == 0x4E800421:
        return "bctrl"
    if word == 0x44000002:
        return "sc"

    op = (word >> 26) & 0x3F
    rd = (word >> 21) & 0x1F
    ra = (word >> 16) & 0x1F
    rb = (word >> 11) & 0x1F
    imm16 = word & 0xFFFF
    simm = _sext16(imm16)

    if op == 18:  # b / bl
        li = _sext26(word & 0x03FFFFFC)
        aa = (word >> 1) & 1
        lk = word & 1
        tgt = li if aa else (pc + li) & 0xFFFFFFFF
        mnem = ("bl" if lk else "b") + ("a" if aa else "")
        return f"{mnem} 0x{tgt:08x}"
    if op == 16:  # bc
        bd = _sext16(word & 0xFFFC)
        aa = (word >> 1) & 1
        lk = word & 1
        tgt = bd if aa else (pc + bd) & 0xFFFFFFFF
        return f"bc{'l' if lk else ''}{'a' if aa else ''} {rd},{ra},0x{tgt:08x}"
    if op == 14:
        return f"li r{rd},{simm}" if ra == 0 else f"addi r{rd},r{ra},{simm}"
    if op == 15:
        return f"lis r{rd},0x{imm16:04x}" if ra == 0 else f"addis r{rd},r{ra},0x{imm16:04x}"
    if op == 24:
        return f"ori r{ra},r{rd},0x{imm16:04x}"
    if op == 11:
        return f"cmpwi cr{rd>>2},r{ra},{simm}"
    if op == 32:
        return f"lwz r{rd},{simm}(r{ra})"
    if op == 36:
        return f"stw r{rd},{simm}(r{ra})"
    if op == 37:
        return f"stwu r{rd},{simm}(r{ra})"
    if op == 31:
        xo = (word >> 1) & 0x3FF
        if xo == 339:  # mfspr
            spr = ((word >> 16) & 0x1F) | (((word >> 11) & 0x1F) << 5)
            return f"mflr r{rd}" if spr == 8 else f"mfctr r{rd}" if spr == 9 else f"mfspr r{rd},{spr}"
        if xo == 467:  # mtspr
            spr = ((word >> 16) & 0x1F) | (((word >> 11) & 0x1F) << 5)
            return f"mtlr r{rd}" if spr == 8 else f"mtctr r{rd}" if spr == 9 else f"mtspr {spr},r{rd}"
        if xo == 444 and rd == rb:
            return f"mr r{ra},r{rd}"
        if xo == 266:
            return f"add r{rd},r{ra},r{rb}"
    return f".long 0x{word:08x}"


class MachOPPC:
    """Parser for PPC32 Mach-O executables, dylibs, kexts, and MH_OBJECT relocatables."""

    def __init__(self, data: bytes) -> None:
        self.raw = extract_ppc_slice(data)
        magic, _cpu, _sub, filetype, ncmds, _sizeofcmds, _flags = struct.unpack_from(">7I", self.raw, 0)
        assert magic == 0xFEEDFACE
        self.filetype = filetype
        self.segments: List[Tuple[str, int, int, int, int]] = []
        self.sections: List[Dict[str, Any]] = []
        self.syms_by_addr: Dict[int, str] = {}
        self.syms_by_name: Dict[str, int] = {}
        self.sym_list: List[Dict[str, Any]] = []

        off = 28
        for _ in range(ncmds):
            cmd, cmdsize = struct.unpack_from(">II", self.raw, off)
            if cmd == 1:  # LC_SEGMENT
                segname = self.raw[off + 8 : off + 24].split(b"\x00", 1)[0].decode("ascii", "replace")
                vmaddr, vmsize, fileoff, filesize, _mp, _ip, nsects, _fl = struct.unpack_from(">8I", self.raw, off + 24)
                self.segments.append((segname, vmaddr, vmsize, fileoff, filesize))
                soff = off + 56
                for _s in range(nsects):
                    sn = self.raw[soff : soff + 16].split(b"\x00", 1)[0].decode("ascii", "replace")
                    sgn = self.raw[soff + 16 : soff + 32].split(b"\x00", 1)[0].decode("ascii", "replace")
                    addr, sz, fo, align, reloff, nreloc, flags = struct.unpack_from(">7I", self.raw, soff + 32)
                    self.sections.append({
                        "seg": sgn, "sect": sn, "addr": addr, "size": sz,
                        "fileoff": fo, "align": align, "reloff": reloff, "nreloc": nreloc, "flags": flags,
                    })
                    soff += 68
            elif cmd == 2:  # LC_SYMTAB
                symoff, nsyms, stroff, strsize = struct.unpack_from(">4I", self.raw, off + 8)
                strtab = self.raw[stroff : stroff + strsize]
                for i in range(nsyms):
                    n_strx, n_type, n_sect, n_desc, n_value = struct.unpack_from(">IBBHI", self.raw, symoff + i * 12)
                    nm = strtab[n_strx:].split(b"\x00", 1)[0].decode("ascii", "replace") if n_strx < strsize else ""
                    self.sym_list.append({"name": nm, "type": n_type, "sect": n_sect, "desc": n_desc, "value": n_value})
                    if nm and (n_type & 0x0E) == 0x0E:
                        self.syms_by_name[nm] = n_value
                        if n_value not in self.syms_by_addr or not nm.startswith("L"):
                            self.syms_by_addr[n_value] = nm
            off += cmdsize

    @classmethod
    def from_path(cls, path: Path) -> "MachOPPC":
        return cls(path.read_bytes())

    def va_to_off(self, va: int) -> Optional[int]:
        for _nm, vmaddr, _vmsize, fileoff, filesize in self.segments:
            if vmaddr <= va < vmaddr + filesize:
                return fileoff + (va - vmaddr)
        return None

    def read_va(self, va: int, size: int) -> bytes:
        fo = self.va_to_off(va)
        if fo is None:
            raise ValueError(f"VA 0x{va:08X} not mapped")
        return self.raw[fo : fo + size]

    def parse_ppc_relocs(self, sect: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Parse PPC Mach-O relocation entries for an MH_OBJECT section."""
        relocs: List[Dict[str, Any]] = []
        off = sect["reloff"]
        for i in range(sect["nreloc"]):
            w0, w1 = struct.unpack_from(">II", self.raw, off + i * 8)
            scattered = bool(w0 & 0x80000000)
            if scattered:
                relocs.append({"scattered": True, "r_address": w0 & 0x00FFFFFF, "r_type": (w0 >> 24) & 0xF, "r_value": w1})
            else:
                relocs.append({
                    "scattered": False, "r_address": w0, "r_symbolnum": w1 >> 8,
                    "r_pcrel": bool((w1 >> 7) & 1), "r_length": (w1 >> 5) & 3,
                    "r_extern": bool((w1 >> 4) & 1), "r_type": w1 & 0xF,
                })
        return relocs

    def disasm_range(self, va: int, count: int = 16) -> List[str]:
        raw = self.read_va(va, count * 4)
        out = []
        for i in range(len(raw) // 4):
            w = struct.unpack_from(">I", raw, i * 4)[0]
            cur = va + i * 4
            sym = self.syms_by_addr.get(cur)
            prefix = f"{sym}:\n" if sym else ""
            out.append(f"{prefix}  0x{cur:08x}: {w:08x}  {disasm_ppc_insn(w, cur)}")
        return out


def parse_xcoff32(data: bytes) -> Dict[str, Any]:
    """Parse an XCOFF32 header (used by classic Apple BootX payloads)."""
    if len(data) < 20:
        raise ValueError("Input too small for XCOFF32 header")
    f_magic, f_nscns, f_timdat, f_symptr, f_nsyms, f_opthdr, f_flags = struct.unpack_from(">HHIIIHH", data, 0)
    if f_magic != 0x01DF:
        raise ValueError(f"Not XCOFF32 (magic=0x{f_magic:04X})")
    opt_entry = struct.unpack_from(">I", data, 20 + 16)[0] if f_opthdr >= 20 else None
    scns = []
    soff = 20 + f_opthdr
    for _ in range(f_nscns):
        if soff + 40 > len(data):
            break
        s_name = data[soff : soff + 8].split(b"\x00", 1)[0].decode("ascii", "replace")
        s_paddr, s_vaddr, s_size, s_scnptr = struct.unpack_from(">4I", data, soff + 8)
        scns.append({"name": s_name, "paddr": f"0x{s_paddr:08x}", "vaddr": f"0x{s_vaddr:08x}", "size": s_size, "scnptr": s_scnptr})
        soff += 40
    return {"magic": f"0x{f_magic:04x}", "nscns": f_nscns, "entry": None if opt_entry is None else f"0x{opt_entry:08x}", "sections": scns}


def selftest() -> Dict[str, Any]:
    # Build synthetic universal (0xCAFEBABE) -> thin PPC32 Mach-O (0xFEEDFACE) with _test_fn: mflr r0; blr
    code = struct.pack(">II", 0x7C0802A6, 0x4E800020)
    strtab = b"\x00_test_fn\x00"
    seg_cmdsize = 56 + 68
    sym_cmdsize = 24
    sizeofcmds = seg_cmdsize + sym_cmdsize
    code_off = 28 + sizeofcmds
    sym_off = code_off + len(code)
    str_off = sym_off + 12

    mach_hdr = struct.pack(">7I", 0xFEEDFACE, 18, 0, 2, 2, sizeofcmds, 0)
    seg_cmd = struct.pack(">II16s8I", 1, seg_cmdsize, b"__TEXT", 0x1000, 0x1000, code_off, len(code), 5, 5, 1, 0)
    sect_cmd = struct.pack(">16s16s9I", b"__text", b"__TEXT", 0x1000, len(code), code_off, 2, 0, 0, 0, 0, 0)
    sym_cmd = struct.pack(">6I", 2, sym_cmdsize, sym_off, 1, str_off, len(strtab))
    nlist = struct.pack(">IBBHI", 1, 0x0E, 1, 0, 0x1000)
    thin = mach_hdr + seg_cmd + sect_cmd + sym_cmd + code + nlist + strtab

    fat_hdr = struct.pack(">II", 0xCAFEBABE, 1) + struct.pack(">5I", 18, 0, 28, len(thin), 0)
    fat = fat_hdr + thin

    m = MachOPPC(fat)
    assert m.syms_by_name["_test_fn"] == 0x1000
    assert m.va_to_off(0x1000) == code_off
    lines = m.disasm_range(0x1000, 2)
    assert "mflr r0" in lines[0] and "blr" in lines[1], lines
    return {"ok": True, "symbols": list(m.syms_by_name), "disasm": lines}


def main() -> int:
    ap = argparse.ArgumentParser(description="PPC32 Mach-O & XCOFF32 BootX inspector")
    ap.add_argument("--input", type=Path)
    ap.add_argument("--symbols", action="store_true")
    ap.add_argument("--disasm-sym", type=str)
    ap.add_argument("--disasm-va", type=str)
    ap.add_argument("--count", type=int, default=16)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] macho_ppc_inspector: {res}")
        return 0
    if not args.input:
        ap.print_help()
        return 1
    raw = args.input.read_bytes()
    if raw[:2] == b"\x01\xdf":
        print(json.dumps(parse_xcoff32(raw), indent=2))
        return 0
    m = MachOPPC(raw)
    if args.disasm_sym:
        va = m.syms_by_name[args.disasm_sym]
        print("\n".join(m.disasm_range(va, args.count)))
    elif args.disasm_va:
        print("\n".join(m.disasm_range(int(args.disasm_va, 16), args.count)))
    elif args.symbols:
        for nm, va in sorted(m.syms_by_name.items(), key=lambda kv: kv[1]):
            print(f"0x{va:08x} {nm}")
    else:
        print(json.dumps({"filetype": m.filetype, "segments": len(m.segments), "sections": len(m.sections), "symbols": len(m.syms_by_name)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
