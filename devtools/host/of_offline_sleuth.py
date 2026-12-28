#!/usr/bin/env python3
"""
Offline Binary Archeology, Subroutine-Threaded Forth Decompiler & ELF Symbolicator
for Apple Power Mac / iMac G5 Open Firmware (`of_ram.bin` + `bootrom.bin`).
"""

from __future__ import annotations

import json
import pathlib
import re
import struct
from typing import Dict, List, Optional, Tuple

CAP_DIR = pathlib.Path(r"captures\g5_rip_20261219_155848")
RAM_BASE = 0xFF800000
ROM_BASE = 0xFFF00000


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from(">I", buf, off)[0]


def s32(buf: bytes, off: int) -> int:
    return struct.unpack_from(">i", buf, off)[0]


def inspect_bootrom(rom: bytes) -> Dict[str, object]:
    """Map every region, Reset vector, Apple header, compressed OF kernel, and VPD in 1MB BootROM."""
    regions = []
    # Scan 4KB blocks for entropy / fill (0xFF erased, code/data, ASCII strings)
    cur_kind = None
    cur_start = 0

    def classify_4k(chunk: bytes) -> str:
        if chunk == b"\xff" * len(chunk):
            return "erased_0xFF"
        if chunk == b"\x00" * len(chunk):
            return "zero_0x00"
        return "active_code_or_data"

    for off in range(0, len(rom), 0x1000):
        k = classify_4k(rom[off : off + 0x1000])
        if k != cur_kind:
            if cur_kind is not None:
                regions.append(
                    {
                        "rom_off_start": f"0x{cur_start:06X}",
                        "rom_off_end": f"0x{off:06X}",
                        "phys_start": f"0x{ROM_BASE + cur_start:08X}",
                        "phys_end": f"0x{ROM_BASE + off:08X}",
                        "size_bytes": off - cur_start,
                        "kind": cur_kind,
                    }
                )
            cur_kind = k
            cur_start = off
    if cur_kind is not None:
        regions.append(
            {
                "rom_off_start": f"0x{cur_start:06X}",
                "rom_off_end": f"0x{len(rom):06X}",
                "phys_start": f"0x{ROM_BASE + cur_start:08X}",
                "phys_end": f"0x{ROM_BASE + len(rom):08X}",
                "size_bytes": len(rom) - cur_start,
                "kind": cur_kind,
            }
        )

    # Scan for Apple BootROM version strings, FCode headers (0xF1 0x08), LZSS/zlib/ELF/PEF markers
    interesting_strings = []
    for m in re.finditer(rb"[ -~]{10,120}", rom):
        off = m.start()
        # Skip NVRAM common env strings (0x4000..0x8000)
        if 0x4000 <= off < 0x8000:
            continue
        s = m.group(0).decode("latin1")
        if any(
            kw in s.lower()
            for kw in (
                "apple", "openfirmware", "open firmware", "bootrom", "copyright",
                "powermac", "imac", "fino", "kodiak", "u4", "shasta", "smu",
                "diagnostics", "lzss", "compress", "version", "4.9", "fcode",
                "flash", "nvram", "vpd", "serial", "override", "edid",
            )
        ):
            interesting_strings.append({"offset": f"0x{off:06X}", "phys": f"0x{ROM_BASE+off:08X}", "text": s})

    # Scan for FCode start1 (0xF1 0x08) headers inside BootROM
    fcode_blobs = []
    for off in range(0, len(rom) - 8):
        if rom[off] in (0xF0, 0xF1, 0xF2, 0xF3) and rom[off + 1] == 0x08:
            cksum, length = struct.unpack_from(">HI", rom, off + 2)
            if 0x20 <= length <= 0x40000 and off + length <= len(rom):
                fcode_blobs.append(
                    {
                        "offset": f"0x{off:06X}",
                        "phys": f"0x{ROM_BASE+off:08X}",
                        "start_byte": f"0x{rom[off]:02X}",
                        "checksum": f"0x{cksum:04X}",
                        "length_bytes": length,
                    }
                )

    # Check Reset vector @ +0x100 (0xFFF00100) and high reset @ +0xFFF00 (0xFFFFFF00)
    vec_100 = [f"0x{u32(rom, 0x100 + i*4):08X}" for i in range(8)]
    vec_fff00 = [f"0x{u32(rom, 0xFFF00 + i*4):08X}" for i in range(8)]

    return {
        "regions": regions,
        "reset_vec_fff00100": vec_100,
        "reset_vec_ffffff00": vec_fff00,
        "fcode_headers_in_rom": fcode_blobs[:40],
        "interesting_strings": interesting_strings[:80],
    }


def scan_forth_headers_in_ram(ram: bytes, cal: Dict[str, object]) -> Tuple[Dict[int, str], List[Dict[str, object]]]:
    """
    Discover ALL named Forth headers AND all headerless colon definitions in `of_ram.bin`!
    Let's first inspect known anchors (`dup`, `:`, `dev`, `see`, `_ofc_probe`) to verify exact header layout!
    """
    anchors = cal["anchors"]
    print("=== Verifying Binary Header Layout of Known Anchors in `of_ram.bin` ===")
    for name, info in list(anchors.items())[:8]:
        xt = int(info["xt"], 16)
        off = xt - RAM_BASE
        pre = ram[off - 32 : off + 16]
        print(f"  {name:<12} XT=0x{xt:08X}: pre[-24..0]={pre[8:32].hex()} | code[0..16]={pre[32:48].hex()}")

    # FirmWorks PowerPC Open Firmware header right before XT:
    # Look at `_ofc_probe` (len=10):
    #   [len_byte (1..31)] [ascii_name (len bytes)] [0x00 padding to 4-byte boundary] [tag_byte / align] -> XT!
    # Wait: let's check the exact bytes before `dup`, `drop`, `dev`, `ls`, `.properties`, `words`, `see`!
    xt_to_name: Dict[int, str] = {}
    all_headers: List[Dict[str, object]] = []

    # Scan every 4-byte aligned candidate XT across the entire 2 MB `of_ram.bin`:
    # Right before XT (at `xt_off - 4` .. `xt_off - 36`), FirmWorks stores either:
    # - A padded name ending just before `xt_off`, preceded by length byte `L` (1 <= L <= 31, or `0x80|L` immediate flag),
    #   where every character in `name` is printable ASCII (`0x21 <= b <= 0x7E`)!
    for xt_off in range(0x20, len(ram) - 8, 4):
        ins0 = u32(ram, xt_off)
        # Check if `xt_off` looks like valid PPC entry point inside FirmWorks Forth:
        # 1) Colon definition: `967efffc 7e6802a6` (`stwu r19,-4(r30); mflr r19`)
        # 2) `bl <do_create / do_value / do_defer / do_constant / do_variable / do_vocab>` (`0x48000001..0x4BFFFFFD` with LK=1!)
        # 3) Native `code` primitive: valid PPC instruction followed shortly by `blr` (`0x4E800020`) or `bctr` (`0x4E800420`)
        is_colon = (ins0 == 0x967EFFFC and u32(ram, xt_off + 4) == 0x7E6802A6)
        is_bl_does = ((ins0 & 0xFC000003) == 0x48000001)

        # Look backwards 1..6 bytes for zero padding, then printable ASCII run, then length byte `L` (`L & 0x3F == len(name)`)!
        # Let's test exact match!
        p = xt_off - 1
        # Skip trailing 0x00 alignment bytes (at most 5)
        zeros = 0
        while p > 0 and ram[p] == 0x00 and zeros < 6:
            p -= 1
            zeros += 1
        if zeros == 0 and not (0x21 <= ram[p] <= 0x7E):
            continue
        end_name = p + 1
        while p > 0 and 0x21 <= ram[p] <= 0x7E and (end_name - p) <= 36:
            p -= 1
        name_bytes = ram[p + 1 : end_name]
        nlen = len(name_bytes)
        if not (1 <= nlen <= 35):
            continue
        len_byte = ram[p]
        # In FirmWorks OF, length byte at `p` has `(len_byte & 0x3F) == nlen` and `(len_byte & 0xC0)` in `(0x00, 0x80, 0x40, 0xC0)`
        # AND `p` is 4-byte aligned (or preceded by `0xFF` flag byte at `(p-1)` where `p-4` is link)!
        if (len_byte & 0x3F) == nlen and p >= 8 and ram[p - 1] in (0xFF, 0xFE, 0x00, 0x80):
            # Validate that `ins0` is plausible PPC code
            op = (ins0 >> 26) & 0x3F
            if is_colon or is_bl_does or op in (14, 15, 16, 18, 19, 20, 21, 24, 31, 32, 33, 34, 35, 36, 37, 38, 40, 44, 46, 47):
                name_str = name_bytes.decode("ascii")
                xt_va = RAM_BASE + xt_off
                kind = "colon" if is_colon else ("does/value/defer" if is_bl_does else "code")
                xt_to_name[xt_va] = name_str
                all_headers.append(
                    {
                        "xt": xt_va,
                        "xt_hex": f"0x{xt_va:08X}",
                        "name": name_str,
                        "kind": kind,
                        "immediate": bool(len_byte & 0x80),
                    }
                )

    # Second pass: find ALL headerless colon definitions (`967efffc 7e6802a6`) not in `xt_to_name`!
    headerless_cnt = 0
    for xt_off in range(0, len(ram) - 8, 4):
        if u32(ram, xt_off) == 0x967EFFFC and u32(ram, xt_off + 4) == 0x7E6802A6:
            xt_va = RAM_BASE + xt_off
            if xt_va not in xt_to_name:
                headerless_cnt += 1
                xt_to_name[xt_va] = f"anon_colon_{xt_va:08x}"

    print(f"  Discovered {len(all_headers)} named Forth/package words + {headerless_cnt} headerless colon routines in `of_ram.bin`!")
    return xt_to_name, all_headers


class PPCSubroutineForthDecompiler:
    """
    Offline decompiler for Apple/FirmWorks PowerPC Subroutine-Threaded Forth (`of_ram.bin`).
    Calibrates exact helper XTs (`(lit)`, `(")`, `?branch`, `branch`, `(;)` exit) directly from `_ofc_probe`!
    """

    def __init__(self, ram: bytes, xt_to_name: Dict[int, str], probe_xt: int) -> None:
        self.ram = ram
        self.xt_to_name = dict(xt_to_name)
        # Calibrate special compiler XTs from `_ofc_probe`:
        # `: _ofc_probe 12345678 dup if drop " hello" type then ;`
        # Offsets from `probe_xt`:
        # +0x00: 967efffc (`stwu r19,-4(r30)`)
        # +0x04: 7e6802a6 (`mflr r19`)
        # +0x08: bl <lit_xt>
        # +0x0C: 12345678
        # +0x10: bl <dup>
        # +0x14: bl <?branch_xt>
        # +0x18: 48000018 (relative branch over if-body!)
        # +0x1C: bl <drop>
        # +0x20: bl <bquote_xt>
        # +0x24: 05 "hello" 00 00 (aligned C-counted string!)
        # +0x2C: bl <type>
        # +0x30: b  <exit_xt> (`4be5c078` -> LK=0 tail branch to unnest `(;)`!)
        poff = probe_xt - RAM_BASE
        self.xt_lit = self._bl_target(poff + 0x08)
        self.xt_qbranch = self._bl_target(poff + 0x14)
        self.xt_bquote = self._bl_target(poff + 0x20)
        self.xt_exit = self._b_target(poff + 0x30)

        self.xt_to_name[self.xt_lit] = "(lit)"
        self.xt_to_name[self.xt_qbranch] = "(?branch)"
        self.xt_to_name[self.xt_bquote] = '("(str)")'
        self.xt_to_name[self.xt_exit] = "(;exit)"
        print(
            f"  Calibrated Forth VM XTs: (lit)=0x{self.xt_lit:08X}, (?branch)=0x{self.xt_qbranch:08X}, "
            f'(")=0x{self.xt_bquote:08X}, (;exit)=0x{self.xt_exit:08X}'
        )

    def _bl_target(self, off: int) -> int:
        ins = u32(self.ram, off)
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return (RAM_BASE + off + li) & 0xFFFFFFFF

    def _b_target(self, off: int) -> int:
        return self._bl_target(off)

    def decompile_xt(self, xt: int, max_insns: int = 160) -> str:
        off = xt - RAM_BASE
        if off < 0 or off + 8 > len(self.ram):
            return f"<out of range 0x{xt:08X}>"
        name = self.xt_to_name.get(xt, f"sub_{xt:08x}")
        ins0 = u32(self.ram, off)
        ins1 = u32(self.ram, off + 4)

        # Check if `does/value/defer/constant/variable`: single `bl <handler>` followed by data cell(s)!
        if (ins0 & 0xFC000003) == 0x48000001 and ins0 != 0x967EFFFC:
            handler = self._bl_target(off)
            hname = self.xt_to_name.get(handler, f"does_{handler:08x}")
            param0 = u32(self.ram, off + 4)
            p_sym = self.xt_to_name.get(param0, "")
            extra = f" (-> {p_sym})" if p_sym else ""
            return f"[{hname}] {name} @ 0x{xt:08X} : data0=0x{param0:08X}{extra}"

        if not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            # Native PPC `code` primitive: dump hex words up to `blr` (`0x4E800020`)
            words = []
            for k in range(min(24, (len(self.ram) - off) // 4)):
                w = u32(self.ram, off + k * 4)
                words.append(f"{w:08x}")
                if w in (0x4E800020, 0x4E800420):
                    break
            return f"code {name} (0x{xt:08X}): {' '.join(words)}"

        # Subroutine-threaded colon definition!
        tokens: List[str] = [f": {name}  ( 0x{xt:08X} )"]
        cur = off + 8
        steps = 0
        while cur + 4 <= len(self.ram) and steps < max_insns:
            steps += 1
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F

            # Unconditional tail branch `b <target>` (op=18, LK=0)
            if op == 18 and (ins & 3) == 0:
                tgt = self._b_target(cur)
                if tgt == self.xt_exit:
                    tokens.append(";")
                    break
                # Intra-word forward/backward branch (`else` / `repeat` / `again`)
                rel = tgt - (RAM_BASE + cur)
                tokens.append(f"branch->{tgt:08x}({rel:+d})")
                cur += 4
                continue

            # Subroutine call `bl <target>` (op=18, LK=1)
            if op == 18 and (ins & 3) == 1:
                tgt = self._bl_target(cur)
                tname = self.xt_to_name.get(tgt, f"^ff{tgt & 0xFFFFFF:06x}")
                if tgt == self.xt_lit and cur + 8 <= len(self.ram):
                    lit_val = u32(self.ram, cur + 4)
                    lit_sym = self.xt_to_name.get(lit_val)
                    tokens.append(f"0x{lit_val:x}" + (f"['{lit_sym}]" if lit_sym else ""))
                    cur += 8
                    continue
                if tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    sbytes = self.ram[cur + 5 : cur + 5 + slen]
                    stxt = "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in sbytes)
                    tokens.append(f'"{stxt}"')
                    # Advance `cur + 4` + `1 + slen` rounded up to 4-byte boundary!
                    adv = ((1 + slen + 3) & ~3)
                    cur += 4 + adv
                    continue
                if tgt == self.xt_qbranch and cur + 8 <= len(self.ram):
                    br_ins = u32(self.ram, cur + 4)
                    br_tgt = self._b_target(cur + 4)
                    tokens.append(f"?branch->{br_tgt:08x}")
                    cur += 8
                    continue
                # Some inline words (like `(to)` or `('')` or `(loop)`) may carry 1 inline cell
                tokens.append(tname)
                cur += 4
                continue

            # Inline literal/offset word after special runtime helpers (`(to)`, `(do)`, `(loop)`, `('')`)
            tokens.append(f"[0x{ins:08x}]")
            cur += 4

        return " ".join(tokens)


def write_elf32_ppc_be(
    elf_path: pathlib.Path,
    load_vaddr: int,
    payload: bytes,
    symbols: List[Tuple[int, str, int]],
) -> None:
    """
    Emit a valid, standard 32-bit Big-Endian PowerPC (`EM_PPC = 20`) ELF binary
    with `.text` PT_LOAD segment + `.symtab` + `.strtab` + `.shstrtab` so Ghidra,
    IDA, radare2, or `llvm-objdump` loads all Open Firmware symbols immediately!
    """
    shstrtab = b"\x00.text\x00.symtab\x00.strtab\x00.shstrtab\x00"
    sh_name_text = 1
    sh_name_symtab = 7
    sh_name_strtab = 15
    sh_name_shstr = 23

    # Build .strtab and .symtab (Elf32_Sym = 16 bytes: st_name, st_value, st_size, st_info, st_other, st_shndx)
    strtab = bytearray(b"\x00")
    symtab = bytearray(16)  # STN_UNDEF null entry
    # Sort symbols by address; local symbols first? Mark all as STB_GLOBAL (1<<4) | STT_FUNC (2) = 0x12, shndx = 1 (.text)
    for addr, name, size in sorted(symbols, key=lambda x: x[0]):
        if not (load_vaddr <= addr < load_vaddr + len(payload)):
            continue
        name_off = len(strtab)
        strtab.extend(name.encode("ascii", "replace") + b"\x00")
        st_info = (1 << 4) | 2  # STB_GLOBAL | STT_FUNC
        symtab.extend(struct.pack(">IIIBBH", name_off, addr, max(size, 4), st_info, 0, 1))

    # Layout:
    # 0x0000: Elf32_Ehdr (52 bytes)
    # 0x0034: 1x Elf32_Phdr (32 bytes) -> 0x0054, pad to 0x1000
    text_file_off = 0x1000
    after_text = (text_file_off + len(payload) + 15) & ~15
    symtab_off = after_text
    strtab_off = symtab_off + len(symtab)
    shstr_off = strtab_off + len(strtab)
    shdr_off = (shstr_off + len(shstrtab) + 15) & ~15

    e_ident = struct.pack(">4sBBBBB7s", b"\x7fELF", 1, 2, 1, 0, 0, b"\x00" * 7)  # ELFCLASS32, ELFDATA2MSB
    ehdr = e_ident + struct.pack(
        ">HHIIIIIHHHHHH",
        2,              # ET_EXEC
        20,             # EM_PPC
        1,              # EV_CURRENT
        load_vaddr,     # e_entry
        52,             # e_phoff
        shdr_off,       # e_shoff
        0,              # e_flags
        52,             # e_ehsize
        32,             # e_phentsize
        1,              # e_phnum
        40,             # e_shentsize
        5,              # e_shnum (NULL, .text, .symtab, .strtab, .shstrtab)
        4,              # e_shstrndx
    )
    phdr = struct.pack(
        ">IIIIIIII",
        1,              # PT_LOAD
        text_file_off,
        load_vaddr,
        load_vaddr,
        len(payload),
        len(payload),
        7,              # PF_R | PF_W | PF_X
        0x1000,
    )

    def shdr(name_idx, sh_type, flags, addr, offset, size, link, info, align, entsize):
        return struct.pack(">10I", name_idx, sh_type, flags, addr, offset, size, link, info, align, entsize)

    shdrs = b"".join(
        [
            shdr(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            shdr(sh_name_text, 1, 6, load_vaddr, text_file_off, len(payload), 0, 0, 16, 0),       # SHT_PROGBITS, SHF_ALLOC|SHF_EXECINSTR
            shdr(sh_name_symtab, 2, 0, 0, symtab_off, len(symtab), 3, 1, 4, 16),                  # SHT_SYMTAB (link=3 .strtab, info=1 first global)
            shdr(sh_name_strtab, 3, 0, 0, strtab_off, len(strtab), 0, 0, 1, 0),                   # SHT_STRTAB
            shdr(sh_name_shstr, 3, 0, 0, shstr_off, len(shstrtab), 0, 0, 1, 0),                   # SHT_STRTAB
        ]
    )

    out = bytearray(shdr_off + len(shdrs))
    out[0 : len(ehdr)] = ehdr
    out[52 : 52 + len(phdr)] = phdr
    out[text_file_off : text_file_off + len(payload)] = payload
    out[symtab_off : symtab_off + len(symtab)] = symtab
    out[strtab_off : strtab_off + len(strtab)] = strtab
    out[shstr_off : shstr_off + len(shstrtab)] = shstrtab
    out[shdr_off : shdr_off + len(shdrs)] = shdrs
    elf_path.write_bytes(bytes(out))


def main() -> None:
    rom = (CAP_DIR / "bootrom.bin").read_bytes()
    ram = (CAP_DIR / "of_ram.bin").read_bytes()
    cal = json.loads((CAP_DIR / "calibration.json").read_text("utf-8"))
    dt_nodes = [
        json.loads(ln)
        for ln in (CAP_DIR / "devicetree_manifest.jsonl").read_text("utf-8").splitlines()
        if ln.strip()
    ]

    # 1. BootROM Map
    rom_map = inspect_bootrom(rom)
    (CAP_DIR / "bootrom_structure.json").write_text(json.dumps(rom_map, indent=2), encoding="utf-8")
    print("=== 1MB BootROM Regions ===")
    for r in rom_map["regions"]:
        print(f"  {r['phys_start']}..{r['phys_end']} ({r['size_bytes']:>7,} B): {r['kind']}")
    print("  Reset @ 0xFFF00100:", rom_map["reset_vec_fff00100"][:4])
    print("  Reset @ 0xFFFFFF00:", rom_map["reset_vec_ffffff00"][:4])
    print(f"  FCode headers in raw BootROM: {len(rom_map['fcode_headers_in_rom'])}")
    for s in rom_map["interesting_strings"][:20]:
        print(f"  [ROM String @ {s['phys']}]: {s['text']}")

    # 2. Scan All Named + Headerless Forth Words in `of_ram.bin`
    xt_to_name, all_headers = scan_forth_headers_in_ram(ram, cal)
    probe_xt = int(cal["ofc_probe_xt_hex"], 16)
    dec = PPCSubroutineForthDecompiler(ram, xt_to_name, probe_xt)

    # 3. Decompile Lurking Secret / Edge Words!
    name_to_xts: Dict[str, List[int]] = {}
    for h in all_headers:
        name_to_xts.setdefault(str(h["name"]), []).append(int(h["xt"]))

    # Find words NOT in global `forth_words_all.txt` (private package words, hidden vocabularies!)
    global_words_set = set((CAP_DIR / "forth_words_all.txt").read_text("utf-8").split())
    hidden_named = [h for h in all_headers if h["name"] not in global_words_set]
    print(f"\n=== Hidden / Package-Scoped Named Words in RAM NOT in root `words` ({len(hidden_named)} total!) ===")
    interesting_hidden = [
        h for h in hidden_named
        if any(
            k in h["name"].lower()
            for k in (
                "rom", "flash", "fcode", "edid", "override", "debug", "scom", "jtag",
                "i2c", "smu", "u4", "kodiak", "shasta", "dart", "pci", "vsp", "veo",
                "ipc", "telnet", "tftp", "enet", "boot", "key", "serial", "scc", "usb", "sd", "card",
            )
        )
    ]
    for h in interesting_hidden[:60]:
        print(f"  {h['xt_hex']} [{h['kind']:<16}] {h['name']}")

    # Decompile high-value target words + mysterious headerless XTs seen in `install-console`!
    targets_by_name = [
        "blpatch", "brpatch", "scom@", "scom!", "xl@",
        "scan-displays", "scan-for-display-overrides", "scan-for-rack-displays",
        "digital-no-connect-edid", "override-no-connect-edid?",
        "probe-pci", "pci-probe-mask", "aapl,pci", "print-aapl,pci",
        "sync-nvram", "don't-save-nvram?", "nvram-debug?",
        "use-serial?", "case-closed?", "monarch?",
    ]
    decompiled_secrets: Dict[str, str] = {}
    for nm in targets_by_name:
        for xt in name_to_xts.get(nm, [])[:2]:
            key = f"{nm}@{xt:08X}"
            decompiled_secrets[key] = dec.decompile_xt(xt)

    # Also decompile the headerless XTs we spotted inside `install-console` and `AAPL,add-fcode-file`!
    mystery_xts = [
        0xFF863FE8,  # AAPL,add-fcode-file
        0xFF860A48,  # Secret 5-byte "(e0e3e21209)" USB keyboard chord checker in install-console!
        0xFF85A9F0,  # Verbose console debug flag checker in install-console!
        0xFF853A98,  # Mask applied to `f8000070 xl@` (`U4` register!) in install-console!
        0xFF868258,  # Checked alongside `case-closed?` in install-console!
        0xFF877E78,  # Checked on output-device in install-console!
    ]
    for mxt in mystery_xts:
        decompiled_secrets[f"mystery_{mxt:08X}"] = dec.decompile_xt(mxt)

    (CAP_DIR / "decompiled_secrets.json").write_text(json.dumps(decompiled_secrets, indent=2), encoding="utf-8")
    print("\n=== Decompiled Secret & Mystery Words ===")
    for k, v in decompiled_secrets.items():
        print(f"  [{k}]:\n    {v[:340]}\n")

    # 4. Audit all 135 Device Tree Nodes for Hidden Hardware, Addresses, GPIOs & Package Words
    print("=== Device Tree Edge Audit (Unusual Nodes, GPIOs, I2C Slaves, VSP/IPC/SMU) ===")
    edge_nodes = []
    for rec in dt_nodes:
        p = rec["path"]
        w = rec["words"]
        pt = rec["properties_text"]
        if any(seg in p for seg in ("/vsp", "/ipc", "/multiboot", "/diagnostics", "/firewire-disk-mode", "/u4", "/smu", "pci106b", "backlight", "escc", "gpio")):
            edge_nodes.append({"path": p, "phandle": rec["phandle_hex"], "words": w, "props_head": " | ".join(pt.splitlines()[:10])})
            print(f"  {rec['phandle_hex']} {p:<52} words={w[:10]}")

    (CAP_DIR / "edge_nodes_summary.json").write_text(json.dumps(edge_nodes, indent=2), encoding="utf-8")

    # 5. Emit Symbolicated 32-bit PowerPC ELFs (`of_ram.elf` & `bootrom.elf`)!
    ram_syms = [(xt, nm, 4) for xt, nm in xt_to_name.items()]
    rom_syms = [
        (ROM_BASE + 0x000100, "reset_vector_low_fff00100", 0x100),
        (ROM_BASE + 0x004000, "nvram_bank_a_fff04000", 0x2000),
        (ROM_BASE + 0x006000, "nvram_bank_b_fff06000", 0x2000),
        (ROM_BASE + 0x0FFF00, "reset_vector_high_ffffff00", 0x100),
    ]
    write_elf32_ppc_be(CAP_DIR / "of_ram.elf", RAM_BASE, ram, ram_syms)
    write_elf32_ppc_be(CAP_DIR / "bootrom.elf", ROM_BASE, rom, rom_syms)
    print(f"\n[+] WROTE symbolicated ELFs:")
    print(f"    of_ram.elf  ({(CAP_DIR / 'of_ram.elf').stat().st_size:,} bytes, {len(ram_syms):,} symbols!)")
    print(f"    bootrom.elf ({(CAP_DIR / 'bootrom.elf').stat().st_size:,} bytes, {len(rom_syms):,} symbols!)")


if __name__ == "__main__":
    main()
