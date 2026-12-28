#!/usr/bin/env python3
r"""
Power Mac G5 Quad (PowerMac11,2 / Q63) BootROM 5.2.7f1 & Live OF RAM Analyzer
(`of_quad_527f1_analyzer.py`).

Generates:
  1. `captures/g5_quad_11_2_20261220_033717/quad_of_ram.elf` (ELF32 BE PPC, all symbols)
  2. `captures/g5_quad_11_2_20261220_033717/quad_of_symbols.sym` (Ghidra .sym + DT phandles)
  3. `captures/g5_quad_11_2_20261220_033717/unpacked_parcels/*` + `parcels_manifest.json`
     (all 47 Entry 2 LZSS parcels, detokenized `.fth`, diffed vs PowerMac12,1 5.2.6f1)
  4. `decompiled_rom/quad_5_2_7f1/01_quad_bcom5714_and_ht_pcix.fth`
  5. `decompiled_rom/quad_5_2_7f1/02_quad_nvda_geforce6600_and_pcie.fth`
  6. `decompiled_rom/quad_5_2_7f1/03_quad_smu_pumps_and_4way_smp.fth`
  7. `decompiled_rom/quad_5_2_7f1/quad_analysis_summary.json`

Read-only on existing capture payloads (`*.bin`, `*.jsonl`, `*.json`, `unpacked_bootrom/`).
Reuses `apple_of_lzss_decode`, `write_elf32_ppc_be`, `disasm_ppc970`,
`FCodeDetokenizer`, and parcel helpers from existing `live_session` modules.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import struct
import sys
import zlib
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from of_bootrom_unpacker import apple_of_lzss_decode
from of_dumpster_decompiler import disasm_ppc970
from of_fcode_tool import STD_FCODE_NAMES
from of_offline_sleuth import write_elf32_ppc_be
from of_unpack_bootrom_parcels import (
    detokenize_fcode_image,
    parse_extra_pci_matches,
    sanitize_filename,
    scan_binary_signatures,
)

# Paths
QUAD_CAP_DIR = REPO_ROOT / "captures" / "g5_quad_11_2_20261220_033717"
IMAC_CAP_DIR = REPO_ROOT / "captures" / "g5_rip_20261219_155848"
IMAC_ROM_PATH = REPO_ROOT / "captures" / "udp_rom" / "bootrom_full_1mb.bin"
IMAC_PARCELS_MANIFEST = REPO_ROOT / "captures" / "udp_rom" / "unpacked_parcels" / "parcels_manifest.json"
IMAC_SDB_INDEX = REPO_ROOT / "captures" / "g5_nvm_inventory" / "smu_sdb_partitions" / "sdb_partitions_index.json"

QUAD_RAM_PATH = QUAD_CAP_DIR / "quad_of_ram.bin"
QUAD_ROM_PATH = QUAD_CAP_DIR / "quad_bootrom_1mb.bin"
QUAD_DT_PATH = QUAD_CAP_DIR / "quad_devicetree.jsonl"
QUAD_SDB_PATH = QUAD_CAP_DIR / "quad_smu_sdb_4kb.bin"
QUAD_SDB_INDEX = QUAD_CAP_DIR / "sdb_partitions" / "index.json"
QUAD_PARCELS_DIR = QUAD_CAP_DIR / "unpacked_parcels"
QUAD_DETOK_DIR = QUAD_PARCELS_DIR / "detokenized"
OUT_DIR = REPO_ROOT / "decompiled_rom" / "quad_5_2_7f1"

RAM_BASE = 0xFF800000
ROM_BASE = 0xFFF00000
VALID_B5_FLAGS = (0xBF, 0xB7, 0xAF, 0x9F, 0xFF, 0xBB, 0xDB)


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from(">I", buf, off)[0]


def extract_firmworks_words(ram: bytes) -> Tuple[Dict[int, str], List[Dict[str, Any]]]:
    """Extract all 8-byte-aligned FirmWorks headers (incl. 0xBB/0xDB) + anonymous colon routines."""
    xt_to_name: Dict[int, str] = {}
    headers: List[Dict[str, Any]] = []

    for hdr_off in range(0, len(ram) - 24, 8):
        b4 = ram[hdr_off + 4]
        b5 = ram[hdr_off + 5]
        if (b4 & 0x60) != 0x00 or (b4 & 0x80) == 0:
            continue
        if b5 not in VALID_B5_FLAGS:
            continue
        nlen = ram[hdr_off + 8]
        if not (1 <= nlen <= 48):
            continue
        name_bytes = ram[hdr_off + 9 : hdr_off + 9 + nlen]
        if not all(0x21 <= b <= 0x7E for b in name_bytes):
            continue
        end_name = hdr_off + 9 + nlen
        xt_off = (end_name + 7) & ~7
        if xt_off + 8 > len(ram):
            continue
        if any(b != 0 for b in ram[end_name:xt_off]):
            continue

        fcode_tok = struct.unpack_from(">H", ram, hdr_off + 6)[0]
        link_rel = struct.unpack_from(">i", ram, hdr_off)[0]
        ins0 = u32(ram, xt_off)
        ins1 = u32(ram, xt_off + 4)
        is_colon = (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6)
        is_does = ((ins0 & 0xFC000003) == 0x48000001 and not is_colon)
        kind = "colon" if is_colon else ("does/val/defer" if is_does else "code")

        name = name_bytes.decode("ascii")
        xt_va = RAM_BASE + xt_off
        xt_to_name[xt_va] = name
        headers.append({
            "xt": xt_va,
            "xt_hex": f"0x{xt_va:08X}",
            "hdr_hex": f"0x{RAM_BASE + hdr_off:08X}",
            "name": name,
            "kind": kind,
            "fcode_token": f"0x{fcode_tok:04X}" if fcode_tok != 0xFFFF else None,
            "flags_hex": f"0x{b4:02X}{b5:02X}",
            "link_rel": link_rel,
        })

    anon_cnt = 0
    for xt_off in range(0, len(ram) - 8, 4):
        if u32(ram, xt_off) == 0x967EFFFC and u32(ram, xt_off + 4) == 0x7E6802A6:
            xt_va = RAM_BASE + xt_off
            if xt_va not in xt_to_name:
                anon_cnt += 1
                xt_to_name[xt_va] = f"anon_{xt_va:08x}"

    print(
        f"[+] Extracted {len(headers)} named FirmWorks words + {anon_cnt} headerless colon words "
        f"= {len(xt_to_name)} total symbols!"
    )
    return xt_to_name, headers


def build_fcode_table_from_headers(headers: List[Dict[str, Any]]) -> Dict[int, str]:
    """Build FCode token -> name table from Quad's own live dictionary + IEEE 1275 base table."""
    tbl: Dict[int, str] = dict(STD_FCODE_NAMES)
    for h in headers:
        tok_hex = h.get("fcode_token")
        if tok_hex:
            tok = int(tok_hex, 16)
            if 0x000 < tok < 0x1000 and tok not in tbl:
                tbl[tok] = str(h["name"])
    return tbl


def sanitize_ghidra_sym(name: str) -> str:
    """Make symbol safe for whitespace-delimited Ghidra `.sym` import."""
    return re.sub(r"[^A-Za-z0-9_@$.<>?!'\"+\-*/=:%#&^~|]", "_", name)


def export_elf_and_ghidra_sym(
    ram: bytes,
    xt_to_name: Dict[int, str],
    dt_nodes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Write `quad_of_ram.elf` and `quad_of_symbols.sym`."""
    seen_names: Dict[str, int] = {}
    elf_syms: List[Tuple[int, str, int]] = []
    sym_lines: List[str] = []

    for xt, nm in sorted(xt_to_name.items()):
        cnt = seen_names.get(nm, 0)
        seen_names[nm] = cnt + 1
        disamb = nm if cnt == 0 else f"{nm}_{xt:08x}"
        elf_syms.append((xt, disamb, 4))
        sym_lines.append(f"{sanitize_ghidra_sym(nm)}__{xt:08X} 0x{xt:08X} f")

    # Append unique DT phandle labels
    dt_seen: Dict[str, int] = {}
    for node in dt_nodes:
        ph = int(node["phandle"], 16)
        raw_path = node["path"].strip("/") or "root"
        slug = re.sub(r"[^A-Za-z0-9_]+", "_", raw_path).strip("_")
        cnt = dt_seen.get(slug, 0)
        dt_seen[slug] = cnt + 1
        lbl = f"DT_{slug}" if cnt == 0 else f"DT_{slug}_{cnt}"
        sym_lines.append(f"{lbl}__{ph:08X} 0x{ph:08X} l")

    elf_path = QUAD_CAP_DIR / "quad_of_ram.elf"
    sym_path = QUAD_CAP_DIR / "quad_of_symbols.sym"
    write_elf32_ppc_be(elf_path, RAM_BASE, ram, elf_syms)
    sym_path.write_text("\n".join(sym_lines) + "\n", encoding="utf-8")
    print(f"[+] Wrote {elf_path.name} ({elf_path.stat().st_size:,} B, {len(elf_syms):,} symbols)")
    print(f"[+] Wrote {sym_path.name} ({sym_path.stat().st_size:,} B, {len(sym_lines):,} lines)")
    return {
        "elf_bytes": elf_path.stat().st_size,
        "elf_symbols": len(elf_syms),
        "sym_lines": len(sym_lines),
        "dt_phandles": len(dt_nodes),
    }


class QuadForthDecompiler:
    """Structured subroutine-threaded Forth + PPC970 decompiler for Quad 5.2.7f1 RAM."""

    def __init__(self, ram: bytes, xt_to_name: Dict[int, str], headers: List[Dict[str, Any]]) -> None:
        self.ram = ram
        self.xt_to_name = dict(xt_to_name)
        self.headers = headers
        self.by_name: Dict[str, List[int]] = {}
        for h in headers:
            self.by_name.setdefault(str(h["name"]), []).append(int(h["xt"]))

        def req_one(nm: str) -> int:
            xs = self.by_name.get(nm, [])
            if not xs:
                raise RuntimeError(f"Runtime word '{nm}' not found in quad_of_ram.bin")
            return xs[0]

        self.xt_lit = req_one("b<lit>")
        self.xt_bquote = req_one('b<">')
        self.xt_qbranch = req_one("(b?branch)")
        self.xt_exit = req_one("exit")

        self.inline_xt_arg: Set[int] = set()
        for nm in ("b<to>", "b<to>1", "b<'>", "{'}"):
            for x in self.by_name.get(nm, []):
                self.inline_xt_arg.add(x)

        self.inline_branch_arg: Set[int] = {self.xt_qbranch}
        for nm in ("b<do>", "b<?do>", "b<loop>", "b<+loop>", "b<of>"):
            for x in self.by_name.get(nm, []):
                self.inline_branch_arg.add(x)

        # Build reverse caller index for colon words
        self.callers: Dict[int, List[int]] = {}
        self._index_callers()

    def _target(self, off: int) -> int:
        ins = u32(self.ram, off)
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return (RAM_BASE + off + li) & 0xFFFFFFFF

    def _index_callers(self) -> None:
        for xt in sorted(self.xt_to_name):
            off = xt - RAM_BASE
            if off < 0 or off + 8 > len(self.ram):
                continue
            if not (u32(self.ram, off) == 0x967EFFFC and u32(self.ram, off + 4) == 0x7E6802A6):
                continue
            cur = off + 8
            for _ in range(400):
                if cur + 4 > len(self.ram):
                    break
                ins = u32(self.ram, cur)
                op = (ins >> 26) & 0x3F
                if op == 18 and (ins & 3) == 0:
                    tgt = self._target(cur)
                    if tgt == self.xt_exit:
                        break
                    cur += 4
                elif op == 18 and (ins & 3) == 1:
                    tgt = self._target(cur)
                    if tgt == self.xt_lit:
                        if cur + 8 <= len(self.ram):
                            val = u32(self.ram, cur + 4)
                            if val in self.xt_to_name:
                                self.callers.setdefault(val, []).append(xt)
                        cur += 8
                    elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                        slen = self.ram[cur + 4]
                        cur += 4 + ((1 + slen + 3) & ~3)
                    elif tgt in self.inline_branch_arg and cur + 8 <= len(self.ram):
                        cur += 8
                    elif tgt in self.inline_xt_arg and cur + 8 <= len(self.ram):
                        arg_xt = u32(self.ram, cur + 4)
                        self.callers.setdefault(arg_xt, []).append(xt)
                        cur += 8
                    else:
                        self.callers.setdefault(tgt, []).append(xt)
                        cur += 4
                else:
                    cur += 4

    def get_callers(self, xt: int) -> List[Tuple[int, str]]:
        seen: Set[int] = set()
        out: List[Tuple[int, str]] = []
        for c in self.callers.get(xt, []):
            if c not in seen:
                seen.add(c)
                out.append((c, self.xt_to_name.get(c, f"anon_{c:08x}")))
        return out

    def describe_data_word(self, xt: int) -> str:
        off = xt - RAM_BASE
        handler = self._target(off)
        hname = self.xt_to_name.get(handler, f"does_{handler:08x}")
        p0 = u32(self.ram, off + 4) if off + 8 <= len(self.ram) else 0
        p1 = u32(self.ram, off + 8) if off + 12 <= len(self.ram) else 0
        nm = self.xt_to_name.get(xt, f"dat_{xt:08x}")
        p0_sym = self.xt_to_name.get(p0)
        sym_note = f" -> {p0_sym}" if p0_sym else ""
        return f"\\ 0x{xt:08X} [{hname}] {nm} : cell0=0x{p0:08X}{sym_note}, cell1=0x{p1:08X}"

    def decompile_pretty(self, xt: int, max_steps: int = 800, max_code_insns: int = 96) -> str:
        off = xt - RAM_BASE
        if off < 0 or off + 8 > len(self.ram):
            return f"\\ <OOB 0x{xt:08X}>"
        nm = self.xt_to_name.get(xt, f"anon_{xt:08x}")
        ins0 = u32(self.ram, off)
        ins1 = u32(self.ram, off + 4)

        if (ins0 & 0xFC000003) == 0x48000001 and not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            return self.describe_data_word(xt)

        if not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            lines = [f"code {nm}  \\ 0x{xt:08X}"]
            for k in range(min(max_code_insns, (len(self.ram) - off) // 4)):
                pc = xt + k * 4
                w = u32(self.ram, off + k * 4)
                mn = disasm_ppc970(w, pc)
                lines.append(f"  /* {pc:08X}: {w:08X} */  {mn}")
                if mn in ("blr", "bctr", "rfi", "rfid"):
                    break
            lines.append("end-code")
            return "\n".join(lines)

        labels: Set[int] = set()
        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F
            if op == 18 and (ins & 3) == 0:
                tgt = self._target(cur)
                if tgt == self.xt_exit:
                    break
                labels.add(tgt)
                cur += 4
            elif op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                if tgt == self.xt_lit:
                    cur += 8
                elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    cur += 4 + ((1 + slen + 3) & ~3)
                elif tgt in self.inline_branch_arg and cur + 8 <= len(self.ram):
                    labels.add(self._target(cur + 4))
                    cur += 8
                elif tgt in self.inline_xt_arg and cur + 8 <= len(self.ram):
                    cur += 8
                else:
                    cur += 4
            else:
                cur += 4

        lines = [f": {nm}  ( \\ 0x{xt:08X} )"]
        cur_tokens: List[str] = []

        def flush_line() -> None:
            if cur_tokens:
                lines.append("  " + " ".join(cur_tokens))
                cur_tokens.clear()

        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            va = RAM_BASE + cur
            if va in labels:
                flush_line()
                lines.append(f"L_{va:08X}:")
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F
            if op == 18 and (ins & 3) == 0:
                tgt = self._target(cur)
                if tgt == self.xt_exit:
                    cur_tokens.append(";")
                    flush_line()
                    break
                cur_tokens.append(f"branch->L_{tgt:08X}")
                flush_line()
                cur += 4
            elif op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                tname = self.xt_to_name.get(tgt, f"^0x{tgt:08x}")
                if tgt == self.xt_lit and cur + 8 <= len(self.ram):
                    val = u32(self.ram, cur + 4)
                    vsym = self.xt_to_name.get(val)
                    cur_tokens.append(f"0x{val:x}" + (f"['{vsym}]" if vsym else ""))
                    cur += 8
                elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    sb = self.ram[cur + 5 : cur + 5 + slen]
                    stxt = "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in sb)
                    cur_tokens.append(f'"{stxt}"')
                    if len(" ".join(cur_tokens)) > 96:
                        flush_line()
                    cur += 4 + ((1 + slen + 3) & ~3)
                elif tgt in self.inline_branch_arg and cur + 8 <= len(self.ram):
                    btgt = self._target(cur + 4)
                    op_lbl = "?branch" if tgt == self.xt_qbranch else tname
                    cur_tokens.append(f"{op_lbl}->L_{btgt:08X}")
                    flush_line()
                    cur += 8
                elif tgt in self.inline_xt_arg and cur + 8 <= len(self.ram):
                    arg_xt = u32(self.ram, cur + 4)
                    arg_nm = self.xt_to_name.get(arg_xt, f"0x{arg_xt:08x}")
                    prefix = "to" if tname in ("b<to>", "b<to>1") else "[']"
                    cur_tokens.append(f"{prefix} {arg_nm}")
                    cur += 8
                else:
                    cur_tokens.append(tname)
                    if len(" ".join(cur_tokens)) > 92:
                        flush_line()
                    cur += 4
            else:
                cur_tokens.append(f"[0x{ins:08x}]")
                cur += 4
        flush_line()
        return "\n".join(lines)

    def extract_strings(self, xt: int, max_steps: int = 800) -> List[str]:
        off = xt - RAM_BASE
        if off < 0 or off + 8 > len(self.ram):
            return []
        if not (u32(self.ram, off) == 0x967EFFFC and u32(self.ram, off + 4) == 0x7E6802A6):
            return []
        out: List[str] = []
        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F
            if op == 18 and (ins & 3) == 0:
                if self._target(cur) == self.xt_exit:
                    break
                cur += 4
            elif op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                if tgt == self.xt_lit:
                    cur += 8
                elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    out.append(self.ram[cur + 5 : cur + 5 + slen].decode("latin1"))
                    cur += 4 + ((1 + slen + 3) & ~3)
                elif tgt in self.inline_branch_arg or tgt in self.inline_xt_arg:
                    cur += 8
                else:
                    cur += 4
            else:
                cur += 4
        return out


def unpack_quad_entry2_parcels(qrom: bytes, tbl: Dict[int, str]) -> Dict[str, Any]:
    """Unpack & detokenize all Entry 2 LZSS parcels in Quad 5.2.7f1 and diff vs iMac 5.2.6f1."""
    QUAD_PARCELS_DIR.mkdir(parents=True, exist_ok=True)
    QUAD_DETOK_DIR.mkdir(parents=True, exist_ok=True)

    b1_e2_off = 0x080000 + (u32(qrom, 0x080020) & 0xFFFFFFFC)
    b0_e2_off = 0x008000 + (u32(qrom, 0x008020) & 0xFFFFFFFC)

    # Walk until 0x00000000 terminator
    pos = 0
    while b1_e2_off + pos + 4 <= len(qrom):
        sz = u32(qrom, b1_e2_off + pos)
        if sz == 0:
            archive_len = pos
            break
        pos += sz
    else:
        raise RuntimeError("Missing Entry 2 terminator in Quad BootROM")

    b1_e2 = qrom[b1_e2_off : b1_e2_off + archive_len + 4]
    b0_e2 = qrom[b0_e2_off : b0_e2_off + archive_len + 4]
    bank_mirror_identical = (b1_e2 == b0_e2)

    # Load iMac 5.2.6f1 manifest for comparison
    imac_manifest = json.loads(IMAC_PARCELS_MANIFEST.read_text("utf-8"))
    imac_by_name = {p["name"]: p for p in imac_manifest["parcels"]}

    manifest_parcels: List[Dict[str, Any]] = []
    pos = 0
    idx = 0
    while pos + 0x20 <= len(b1_e2):
        sz = u32(b1_e2, pos)
        if sz == 0:
            break
        name = b1_e2[pos + 4 : pos + 0x20].split(b"\x00", 1)[0].decode("ascii", "replace")
        comp_rec = b1_e2[pos + 0x20 : pos + sz]
        u_len, trailer_word = struct.unpack_from(">II", comp_rec, len(comp_rec) - 8)
        dec = apple_of_lzss_decode(comp_rec[:-8], max_out=u_len)
        assert len(dec) == u_len, f"Parcel {idx} ({name}) length mismatch: {len(dec)} != {u_len}"

        w0, w1, w2, w3 = struct.unpack_from(">IIII", dec, 0)
        pci_did_vid = f"{w1 & 0xFFFF:04x}:{(w1 >> 16) & 0xFFFF:04x}" if w1 != 0xFFFFFFFF else None
        pci_class = f"0x{w2:08X}" if w2 != 0xFFFFFFFF else None
        extra_pci = parse_extra_pci_matches(dec, w0)

        fcode_info: Dict[str, Any]
        fcode_payload: Optional[bytes] = None
        if len(dec) >= 24 and dec[16] in (0xF0, 0xF1, 0xF2, 0xF3, 0xFD):
            start_tok = dec[16]
            fmt = dec[17]
            hdr_cksum, flen = struct.unpack_from(">HI", dec, 18)
            body_end = min(len(dec), 16 + flen)
            calc_cksum = sum(dec[24:body_end]) & 0xFFFF
            fcode_payload = dec[16:body_end]
            fcode_info = {
                "present": True,
                "start_token": f"0x{start_tok:02X}",
                "start_name": STD_FCODE_NAMES.get(start_tok, f"0x{start_tok:02X}"),
                "format": f"0x{fmt:02X}",
                "header_checksum": f"0x{hdr_cksum:04X}",
                "calc_checksum": f"0x{calc_cksum:04X}",
                "checksum_ok": (hdr_cksum == calc_cksum),
                "checksum_delta": f"0x{(hdr_cksum - calc_cksum) & 0xFFFF:04X}",
                "fcode_length": flen,
            }
            type_tag = "fcode" if start_tok in (0xF0, 0xF1, 0xF2, 0xF3) else "fcode_v1"
        else:
            fcode_info = {"present": False}
            type_tag = "tokens"

        clean_nm = sanitize_filename(name)
        out_name = f"{idx:02d}_{type_tag}_{clean_nm}.bin"
        (QUAD_PARCELS_DIR / out_name).write_bytes(dec)

        sig_scan = scan_binary_signatures(dec)
        detok_summary: Optional[Dict[str, Any]] = None
        if fcode_payload is not None:
            fth_src, detok = detokenize_fcode_image(fcode_payload, tbl)
            detok_file = QUAD_DETOK_DIR / f"{idx:02d}_{clean_nm}.fth"
            detok_file.write_text(fth_src, encoding="utf-8")
            detok_summary = {
                "detokenized_file": str(detok_file.relative_to(REPO_ROOT)),
                "defined_words": len(detok.defined_words),
                "strings_count": len(detok.strings_found),
                "sample_strings": detok.strings_found[:25],
                "reached_end0": ("\\ --- end0 at offset" in fth_src),
                "reached_end1": ("\\ --- end1 at offset" in fth_src),
            }

        sha = hashlib.sha256(dec).hexdigest()
        imac_p = imac_by_name.get(name)
        if imac_p is None:
            diff_status = "NEW_IN_QUAD_527F1"
        elif imac_p["sha256"] == sha:
            diff_status = "IDENTICAL_TO_526F1"
        else:
            diff_status = f"CHANGED_VS_526F1 (imac={imac_p['unpacked_bytes']}B, quad={len(dec)}B)"

        manifest_parcels.append({
            "index": idx,
            "name": name,
            "file": out_name,
            "bank1_rom_addr": f"0x{ROM_BASE + b1_e2_off + pos:08X}",
            "bank0_rom_addr": f"0x{ROM_BASE + b0_e2_off + pos:08X}",
            "file_offset": f"0x{b1_e2_off + pos:06X}",
            "total_record_bytes": sz,
            "compressed_bytes": sz - 32,
            "lzss_stream_bytes": (sz - 32) - 8,
            "trailer_unpacked_bytes": u_len,
            "trailer_word": f"0x{trailer_word:08X}",
            "unpacked_bytes": len(dec),
            "sha256": sha,
            "parcel_type": type_tag,
            "parcel_header_words": [f"0x{w0:08X}", f"0x{w1:08X}", f"0x{w2:08X}", f"0x{w3:08X}"],
            "pci_did_vid": pci_did_vid,
            "pci_class": pci_class,
            "additional_pci_matches": extra_pci,
            "fcode": fcode_info,
            "binary_scan": sig_scan,
            "detokenizer": detok_summary,
            "vs_imac_526f1": diff_status,
        })
        pos += sz
        idx += 1

    quad_names = {p["name"] for p in manifest_parcels}
    imac_only = sorted(n for n in imac_by_name if n not in quad_names)

    manifest = {
        "bootrom_file": str(QUAD_ROM_PATH.relative_to(REPO_ROOT)),
        "bootrom_sha256": hashlib.sha256(qrom).hexdigest(),
        "bootrom_version": "5.2.7f1",
        "entry2_bank1_addr": f"0x{ROM_BASE + b1_e2_off:08X}",
        "entry2_bank0_addr": f"0x{ROM_BASE + b0_e2_off:08X}",
        "entry2_file_offset": f"0x{b1_e2_off:06X}",
        "entry2_bytes_with_terminator": archive_len + 4,
        "bank0_bank1_identical": bank_mirror_identical,
        "parcel_count": len(manifest_parcels),
        "vs_imac_526f1_summary": {
            "imac_parcel_count": len(imac_by_name),
            "new_in_quad": [p["name"] for p in manifest_parcels if p["vs_imac_526f1"] == "NEW_IN_QUAD_527F1"],
            "changed_vs_imac": [p["name"] for p in manifest_parcels if p["vs_imac_526f1"].startswith("CHANGED_")],
            "identical_to_imac": [p["name"] for p in manifest_parcels if p["vs_imac_526f1"] == "IDENTICAL_TO_526F1"],
            "removed_from_quad_imac_only": imac_only,
        },
        "parcels": manifest_parcels,
    }
    manifest_path = QUAD_PARCELS_DIR / "parcels_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[+] Unpacked {len(manifest_parcels)} Quad Entry 2 parcels -> {QUAD_PARCELS_DIR}")
    print(
        f"    NEW={len(manifest['vs_imac_526f1_summary']['new_in_quad'])}, "
        f"CHANGED={len(manifest['vs_imac_526f1_summary']['changed_vs_imac'])}, "
        f"IDENTICAL={len(manifest['vs_imac_526f1_summary']['identical_to_imac'])}, "
        f"IMAC_ONLY={len(imac_only)}"
    )
    return manifest


def parse_dumpster_cmds(rom: bytes, bank_off: int, e0_len: int) -> Dict[str, Any]:
    e0 = rom[bank_off : bank_off + e0_len]
    tbl_off = e0.find(b"\x00\x00\x00?\x4b")
    if tbl_off == -1:
        tbl_off = e0.find(b"\x00\x00\x00?")
    cmds = []
    pos = tbl_off
    while pos + 8 <= len(e0):
        name_b = e0[pos : pos + 4]
        br_w = u32(e0, pos + 4)
        if name_b == b"\x00\x00\x00\x00" and br_w == 0:
            break
        cnm = name_b.lstrip(b"\x00").decode("ascii", "replace")
        li = br_w & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        hva = (ROM_BASE + bank_off + pos + 4 + li) & 0xFFFFFFFF
        cmds.append({"cmd": cnm, "tbl_va": f"0x{ROM_BASE + bank_off + pos:08X}", "handler_va": f"0x{hva:08X}"})
        pos += 8

    # Check help menu text & POST build string
    post_m = re.search(rb"POST:[A-Z0-9\-]+", e0)
    post_str = post_m.group(0).decode("ascii") if post_m else None

    # Check bypass branch around +0x194C
    bypass_ins = u32(e0, 0x194C)
    # Check ESCC UART init table @ 0x0978 in low header
    return {
        "post_date": post_str,
        "bypass_va": f"0x{ROM_BASE + bank_off + 0x194C:08X}",
        "bypass_word": f"0x{bypass_ins:08X}",
        "bypass_insn": disasm_ppc970(bypass_ins, ROM_BASE + bank_off + 0x194C),
        "cmd_table_va": f"0x{ROM_BASE + bank_off + tbl_off:08X}",
        "cmd_count": len(cmds),
        "cmds": cmds,
    }


def analyze_bootrom_diffs(qrom: bytes, irom: bytes) -> Dict[str, Any]:
    """Compare Quad 5.2.7f1 vs iMac 5.2.6f1 across Low 16KB, VPD, Bank0/1, Entry 0, Entry 1, boot-beep."""
    q_b0_e0_len = u32(qrom, 0x08014)
    i_b0_e0_len = u32(irom, 0x08014)
    q_b1_e1_off = 0x80000 + (u32(qrom, 0x80018) & 0xFFFFFFFC)
    q_b1_e1_len = u32(qrom, 0x8001C)
    i_b1_e1_off = 0x80000 + (u32(irom, 0x80018) & 0xFFFFFFFC)
    i_b1_e1_len = u32(irom, 0x8001C)

    # Low 16KB diff summary (excluding VPD 0x3F00..0x3FFF)
    low_diff_ranges = []
    in_diff = False
    ds = 0
    for off in range(0x3F00):
        if qrom[off] != irom[off]:
            if not in_diff:
                ds = off
                in_diff = True
        else:
            if in_diff:
                low_diff_ranges.append((ds, off))
                in_diff = False
    if in_diff:
        low_diff_ranges.append((ds, 0x3F00))

    # Disassemble key low diff blocks
    low_diff_details = []
    for a, b in low_diff_ranges:
        low_diff_details.append({
            "phys_start": f"0x{ROM_BASE + a:08X}",
            "phys_end": f"0x{ROM_BASE + b:08X}",
            "bytes": b - a,
            "quad_hex": qrom[a:b].hex()[:64],
            "imac_hex": irom[a:b].hex()[:64],
        })

    # Entry 0 Dumpster comparison
    qd = parse_dumpster_cmds(qrom, 0x08000, q_b0_e0_len)
    id_ = parse_dumpster_cmds(irom, 0x08000, i_b0_e0_len)

    # Check exact Entry 0 diff regions up to first shift
    qe0 = qrom[0x08000 : 0x08000 + q_b0_e0_len]
    ie0 = irom[0x08000 : 0x08000 + i_b0_e0_len]
    e0_common = min(len(qe0), len(ie0))
    first_e0_diffs = [off for off in range(e0_common) if qe0[off] != ie0[off]]
    e0_clusters = []
    if first_e0_diffs:
        cs = prev = first_e0_diffs[0]
        for x in first_e0_diffs[1:]:
            if x > prev + 16:
                e0_clusters.append((cs, prev + 1))
                cs = x
            prev = x
        e0_clusters.append((cs, prev + 1))

    # Check VPD
    qvpd = qrom[0x3F00:0x4000]
    ivpd = irom[0x3F00:0x4000]

    # Check Bank 0 vs Bank 1 in Quad
    q_b0_b1_diffs = [
        {"bank_off": f"0x{i:05X}", "b0_byte": f"0x{qrom[0x08000+i]:02X}", "b1_byte": f"0x{qrom[0x80000+i]:02X}"}
        for i in range(0x71B20)
        if qrom[0x08000 + i] != qrom[0x80000 + i]
    ]

    # Check Entry 0 ESCC init table & key SPRs
    scom_sprs = []
    for off in range(0, len(qe0) - 3, 4):
        ins = u32(qe0, off)
        if ((ins >> 26) & 0x3F) == 31 and ((ins >> 1) & 0x3FF) in (339, 467):
            spr = (((ins >> 11) & 0x1F) << 5) | ((ins >> 16) & 0x1F)
            if spr in (276, 277):
                scom_sprs.append(f"0x{ROM_BASE + 0x08000 + off:08X}")

    # Entry 1 bounded decompression & diff
    qe1 = apple_of_lzss_decode(qrom[q_b1_e1_off : q_b1_e1_off + q_b1_e1_len], max_out=0x200000)
    ie1 = apple_of_lzss_decode(irom[i_b1_e1_off : i_b1_e1_off + i_b1_e1_len], max_out=0x200000)

    def find_v1_fcode(buf: bytes) -> Dict[str, Any]:
        for off in range(0, len(buf) - 8):
            if buf[off] == 0xFD and buf[off + 1] == 0x08:
                ck, fl = struct.unpack_from(">HI", buf, off + 2)
                if 0x10000 < fl <= len(buf) - off:
                    calc = sum(buf[off + 8 : off + fl]) & 0xFFFF
                    return {"offset": f"0x{off:X}", "length": fl, "checksum": f"0x{ck:04X}", "calc": f"0x{calc:04X}", "ok": ck == calc}
        return {}

    # Check unique ASCII strings (len >= 6) in Entry 1
    q_strs = {m.group(0).decode("ascii") for m in re.finditer(rb"[ -~]{6,80}", qe1)}
    i_strs = {m.group(0).decode("ascii") for m in re.finditer(rb"[ -~]{6,80}", ie1)}
    e1_quad_only = sorted(s for s in q_strs - i_strs if any(c.isalpha() for c in s))
    e1_imac_only = sorted(s for s in i_strs - q_strs if any(c.isalpha() for c in s))

    # Free space & Adler-32
    q_b0_free_start = 0x08000 + 0x053340 + 0x1AE44 + 4
    q_b1_free_start = 0x80000 + 0x053340 + 0x1AE44 + 4
    return {
        "quad_sha256": hashlib.sha256(qrom).hexdigest(),
        "imac_sha256": hashlib.sha256(irom).hexdigest(),
        "quad_layout": {
            "version": f"0x{u32(qrom, 4):08X}",
            "build_date_bcd": f"0x{u32(qrom, 8):08X}",
            "bank0_adler_calc": f"0x{zlib.adler32(qrom[0x08000:0x7FFFC]) & 0xFFFFFFFF:08X}",
            "bank0_adler_stored": f"0x{u32(qrom, 0x7FFFC):08X}",
            "bank1_adler_calc": f"0x{zlib.adler32(qrom[0x80000:0xFFFFC]) & 0xFFFFFFFF:08X}",
            "bank1_adler_stored": f"0x{u32(qrom, 0xFFFFC):08X}",
            "entry0_len_incl_hdr": q_b0_e0_len,
            "entry0_trailer_b0": f"0x{u32(qrom, 0x08000 + q_b0_e0_len - 4):08X}",
            "entry0_trailer_b1": f"0x{u32(qrom, 0x80000 + q_b0_e0_len - 4):08X}",
            "entry1_b1_off": f"0x{q_b1_e1_off:06X}",
            "entry1_comp_len": q_b1_e1_len,
            "entry1_unpacked_len": len(qe1),
            "entry1_sha256": hashlib.sha256(qe1).hexdigest(),
            "entry1_fcode": find_v1_fcode(qe1),
            "entry2_b1_off": f"0x{0x80000 + (u32(qrom, 0x80020) & 0xFFFFFFFC):06X}",
            "entry2_alloc_hint": f"0x{u32(qrom, 0x80024):08X}",
            "bank0_free_flash_bytes": 0x7FFFC - q_b0_free_start,
            "bank1_free_flash_bytes": 0xF1B20 - q_b1_free_start,
            "boot_beep_identical_to_imac": (qrom[0x0F1B20 : 0x0F1B20 + 0xE4C8] == irom[0x0F1B20 : 0x0F1B20 + 0xE4C8]),
            "bank0_vs_bank1_diffs": q_b0_b1_diffs,
        },
        "imac_layout": {
            "version": f"0x{u32(irom, 4):08X}",
            "build_date_bcd": f"0x{u32(irom, 8):08X}",
            "entry0_len_incl_hdr": i_b0_e0_len,
            "entry1_comp_len": i_b1_e1_len,
            "entry1_unpacked_len": len(ie1),
            "entry1_fcode": find_v1_fcode(ie1),
            "entry2_alloc_hint": f"0x{u32(irom, 0x80024):08X}",
        },
        "vpd": {
            "quad_magic": f"0x{struct.unpack_from('>H', qvpd, 0)[0]:04X}",
            "quad_hwi_flags": qvpd[12:16].hex(),
            "quad_sysclk_hz": u32(qvpd, 0x14),
            "quad_bus_66_hz": u32(qvpd, 0x18),
            "quad_clock_1c_hz": u32(qvpd, 0x1C),
            "quad_mac_bytes_hex": qvpd[0x80:0x90].hex(),
            "quad_mlb_serial": qvpd[0xC0:0xD8].split(b"\xff", 1)[0].decode("ascii", "replace").strip(),
            "quad_board_id": qvpd[0xE8:0x100].split(b"\xff", 1)[0].decode("ascii", "replace").strip(),
            "quad_vpd_0x20_0x58_hex": qvpd[0x20:0x58].hex(),
            "imac_sysclk_hz": u32(ivpd, 0x14),
            "imac_mlb_serial": ivpd[0xC0:0xD8].split(b"\xff", 1)[0].decode("ascii", "replace").strip(),
            "imac_board_id": ivpd[0xE8:0x100].split(b"\xff", 1)[0].decode("ascii", "replace").strip(),
        },
        "low_16k_diff_count": len(low_diff_ranges),
        "low_16k_diffs": low_diff_details[:40],
        "dumpster_quad": qd,
        "dumpster_imac": id_,
        "entry0_scom_refs": scom_sprs,
        "entry0_diff_cluster_count": len(e0_clusters),
        "entry0_diff_clusters_head": [
            {"b0_start": f"0x{ROM_BASE + 0x08000 + a:08X}", "b0_end": f"0x{ROM_BASE + 0x08000 + b:08X}", "bytes": b - a}
            for a, b in e0_clusters[:30]
        ],
        "entry1_quad_only_interesting": [
            s for s in e1_quad_only
            if any(k in s.lower() for k in ("q63", "m23", "pump", "bcom", "970", "mp", "pcie", "nvda", "quad", "dual", "smu", "slewing", "scom", "get-config", "watch", "timer", "xmodem", "kudos", "powermac", "rack", "thermal", "cpu b"))
        ][:120],
        "entry1_imac_only_interesting": [
            s for s in e1_imac_only
            if any(k in s.lower() for k in ("q63", "m23", "imac", "pump", "bcom", "970", "pcie", "aty", "apollo", "aphrodite", "smu", "slewing", "get-config", "watch", "timer", "safe-sleep", "als", "ambient", "backlight", "ivad", "powermac"))
        ][:120],
    }


def analyze_sdb_diff() -> Dict[str, Any]:
    q_idx = json.loads(QUAD_SDB_INDEX.read_text("utf-8"))
    i_idx = json.loads(IMAC_SDB_INDEX.read_text("utf-8"))
    q_parts = {int(p["id"], 16): p for p in q_idx["partitions"]}
    i_parts = {int(p["id"], 16): p for p in i_idx["contiguous_parsed"]}

    all_ids = sorted(set(q_parts) | set(i_parts))
    comparison = []
    for pid in all_ids:
        qp = q_parts.get(pid)
        ip = i_parts.get(pid)
        if qp and ip:
            same = (qp["raw_hex"] == ip["raw_hex"])
            status = "IDENTICAL" if same else ("SAME_LEN_DIFF_DATA" if qp["size_bytes"] == ip["size_bytes"] else "DIFF_LEN")
        elif qp:
            status = "QUAD_ONLY"
        else:
            status = "IMAC_ONLY"
        comparison.append({
            "id": f"0x{pid:02X}",
            "name": (qp or ip)["name"],
            "status": status,
            "quad_bytes": qp["size_bytes"] if qp else None,
            "imac_bytes": ip["size_bytes"] if ip else None,
            "quad_ver": qp["version"] if qp else None,
            "imac_ver": ip["version"] if ip else None,
            "quad_flags": qp["flags"] if qp else None,
            "imac_flags": ip["flags"] if ip else None,
            "quad_raw_hex": qp["raw_hex"] if qp else None,
            "imac_raw_hex": ip["raw_hex"] if ip else None,
        })

    return {
        "quad_partition_count": len(q_parts),
        "imac_partition_count": len(i_parts),
        "quad_bank0_active_bytes": q_idx["bank0_active_bytes"],
        "quad_bank1_erased": q_idx["bank1_erased"],
        "quad_crc_match": q_idx["crc_match"],
        "quad_only_ids": [c["id"] for c in comparison if c["status"] == "QUAD_ONLY"],
        "imac_only_ids": [c["id"] for c in comparison if c["status"] == "IMAC_ONLY"],
        "shared_ids": [c["id"] for c in comparison if c["status"] in ("IDENTICAL", "SAME_LEN_DIFF_DATA", "DIFF_LEN")],
        "comparison": comparison,
    }


def compute_pkg_bounds(dt_nodes: List[Dict[str, Any]], ram_len: int) -> List[Dict[str, Any]]:
    sorted_nodes = sorted(dt_nodes, key=lambda n: int(n["phandle"], 16))
    out = []
    for i, n in enumerate(sorted_nodes):
        start = int(n["phandle"], 16)
        end = int(sorted_nodes[i + 1]["phandle"], 16) if i + 1 < len(sorted_nodes) else (RAM_BASE + ram_len)
        out.append({"path": n["path"], "name": n["name"], "device_type": n["device_type"], "start": start, "end": end})
    return out


def dump_range(dec: QuadForthDecompiler, start_va: int, end_va: int, title: str, include_anon: bool = True) -> str:
    lines = [
        "\\ ==========================================================================",
        f"\\ {title} (0x{start_va:08X} .. 0x{end_va:08X}, {end_va - start_va:,} bytes)",
        "\\ ==========================================================================",
        "",
    ]
    xts = sorted(
        xt for xt, nm in dec.xt_to_name.items()
        if start_va <= xt < end_va and (include_anon or not nm.startswith("anon_"))
    )
    lines.append(f"\\ Words emitted: {len(xts)}\n")
    for xt in xts:
        lines.append(dec.decompile_pretty(xt))
        lines.append("")
    return "\n".join(lines)


def dump_named(dec: QuadForthDecompiler, names: List[str], title: str) -> str:
    lines = [
        "\\ ==========================================================================",
        f"\\ {title}",
        "\\ ==========================================================================",
        "",
    ]
    for nm in names:
        xts = dec.by_name.get(nm, [])
        if not xts:
            lines.append(f"\\ (not found: {nm})")
            continue
        for xt in xts:
            callers = dec.get_callers(xt)
            if callers:
                c_str = ", ".join(f"{cn}@0x{ca:08X}" for ca, cn in callers[:12])
                if len(callers) > 12:
                    c_str += f" (+{len(callers) - 12} more)"
                lines.append(f"\\ Callers of {nm}@0x{xt:08X}: {c_str}")
            lines.append(dec.decompile_pretty(xt))
            lines.append("")
    return "\n".join(lines)


def write_fth_deliverables(
    dec: QuadForthDecompiler,
    headers: List[Dict[str, Any]],
    pkg_bounds: List[Dict[str, Any]],
) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def find_pkgs(pred) -> List[Dict[str, Any]]:
        return [p for p in pkg_bounds if pred(p)]

    # --- 1. Broadcom BCM5714 dual GbE + HT / PCI-X ---
    bcom_pkgs = find_pkgs(lambda p: "bcom" in p["path"].lower())
    ht_pkgs = find_pkgs(lambda p: p["path"] in ("/ht", "/ht/pci") and p["end"] - p["start"] > 0x400)
    # Include both bcom5714 packages (port 0 & port 1) and finish-bcom + HT bridge init
    fth1_parts = [
        "\\ Power Mac G5 Quad (PowerMac11,2 / Q63) BootROM 5.2.7f1",
        "\\ Subsystem 01: Broadcom BCM5714 Dual GbE (14e4:166a) + HT / PCI-X Bridge",
        "\\ Generated by live_session/of_quad_527f1_analyzer.py\n",
        dump_named(dec, [
            "finish-bcom", "finish-gmac", "finish-enet", "finish-init-sb",
            "probe-pci", "pci-probe-mask", "root-aapl,pci", "process-aapl,pci",
        ], "Broadcom BCM5714 Hook (`finish-bcom`) & PCI/PCI-X Probing"),
    ]
    for p in bcom_pkgs:
        fth1_parts.append(dump_range(dec, p["start"], p["end"], f"Package {p['path']}"))
    for p in ht_pkgs:
        fth1_parts.append(dump_range(dec, p["start"], p["end"], f"Package {p['path']}"))

    # Add Entry 2 BCOM parcel detokenized reference excerpt header note
    bcom_detok = QUAD_DETOK_DIR / "08_BCOM.fth"
    if bcom_detok.exists():
        fth1_parts.append(
            "\\ ==========================================================================\n"
            f"\\ Entry 2 Parcel #08 `BCOM` (14e4:166a/166b? — full detokenized: {bcom_detok.relative_to(REPO_ROOT)})\n"
            "\\ ==========================================================================\n"
        )
        fth1_parts.append("\n".join(bcom_detok.read_text("utf-8").splitlines()[:220]))
    fth1_path = OUT_DIR / "01_quad_bcom5714_and_ht_pcix.fth"
    fth1_path.write_text("\n\n".join(fth1_parts) + "\n", encoding="utf-8")

    # --- 2. Live relocated NVDA GeForce 6600 FCode + U4 PCIe Root/Switch init ---
    nvda_pkgs = find_pkgs(lambda p: "nvda" in p["path"].lower())
    pci_root_pkgs = find_pkgs(lambda p: p["path"] in ("/u4", "/pci", "/u4/dart", "/u4/mpic"))
    # Exact NVDA boundary: /pci/NVDA,Parent @ 0xFFA0A080 through end of gpu-diode-temperature pkg
    nvda_start = 0xFFA0A000
    nvda_end = 0xFFA32638  # Immediately before USB/ADB HID package (decode-unit@0xFFA32638)
    fth2_parts = [
        "\\ Power Mac G5 Quad (PowerMac11,2 / Q63) BootROM 5.2.7f1",
        "\\ Subsystem 02: Live Relocated NVDA GeForce 6600 (10de:0141) FCode + U4 PCIe Root",
        "\\ NOTE: 0xFFA0A080..0xFFA32637 = NVDA,Parent / Display-B / Display-A / gpu-diode-temperature",
        "\\ NOTE: 0xFFA32638..0xFFA3F0EF = HID/ADB + Platform-do-Q63; 0xFFA3F0F0..0xFFA40130 = OFC-Link capture stub",
        "\\ Generated by live_session/of_quad_527f1_analyzer.py\n",
        dump_named(dec, [
            "scan-displays", "scan-for-display-overrides", "scan-for-rack-displays",
            "override-no-connect-edid?", "digital-no-connect-edid", "analog-no-connect-edid",
            "boot-screen", "fb8-install",
        ], "Display Scanning & Headless EDID Override Helpers"),
        dump_range(dec, nvda_start, nvda_end, "Live Relocated NVDA GeForce 6600 FCode & Sensor Nodes"),
    ]
    for p in pci_root_pkgs:
        fth2_parts.append(dump_range(dec, p["start"], p["end"], f"Package {p['path']}"))
    fth2_path = OUT_DIR / "02_quad_nvda_geforce6600_and_pcie.fth"
    fth2_path.write_text("\n\n".join(fth2_parts) + "\n", encoding="utf-8")

    # --- 3. SMU, Pumps, 4-Way PPC970MP SMP, Slewing, SDB, get-config, Watchdog/Timers & Kudos ---
    smu_words_targets = [
        # Pumps & credits
        "fix-pumps", "kudos", "banner",
        # SMU SDB & timers/watchdogs
        "get-smu-data-block-record-cmd", "get-smu-data-block-record",
        "set-pwrup-timer-cmd", "get-pwrup-timer-cmd", "disable-pwrup-timer-cmd",
        "smu-set-timer", "smu-get-timer", "smu-disable-timer",
        "smu-cmd", "smu-version", "throwsmuerror",
        # NVRAM get-config hooks
        "get-config", "get-config?", "config-vars",
        # 4-way PPC970MP SMP & SCOM & SPRs
        "start-cpu#", "start-cpu#0", "start-cpu#1", "start-cpu#2", "start-cpu#3",
        "start-cpu", "start-cpu0", "start-cpu1", "start-cpu2", "start-cpu3",
        "cpu#", "mon#", "monarch?",
        "scomc@", "scomc!", "scomd@", "scomd!", "scom@", "scom!",
        "hid0@", "hid0!", "hid1@", "hid1!", "hid4@", "hid4!", "hid5@", "hid5!",
        "pvr@", "pir@",
        # Slewing / clocks
        "(slewing-done?)", "gpio-slewing-done?",
        "write-slewing-profile", "write-slewing-2-profile", "write-slewing-3-profile", "write-slewing-4-profile",
        "profile-slewing-setup?", "profile-slewing-2-setup?", "profile-slewing-3-setup?", "profile-slewing-4-setup?",
        "create-slewing-properties", "finish-platform-do-slewing-done",
        "finish-platform-do-cpu", "finish-platform-do-ecc", "finish-platform-do-clock",
        "check-calibration", "finish-clock-generation", "finish-misc",
        # Security / password / SHA-1 check
        "password-entered?", "security-mode",
    ]
    # Also dynamically grab all words matching pump / watchdog / smp / core / 970 / smu-timer / wdt
    extra_smu = sorted({
        str(h["name"]) for h in headers
        if any(k in str(h["name"]).lower() for k in ("watchdog", "wdt", "pump", "cpu-start", "stop-cpu", "mp-", "core", "nap", "doze", "smu-init", "smu-db", "sdb", "enclosure", "q63"))
        and int(h["xt"]) < 0xFFA3F000
    })
    smu_words_targets.extend([w for w in extra_smu if w not in smu_words_targets])

    # Include /smu, /smu/power-mgt, /smu/fans, /smu/sensors, /smu/switches
    smu_pkg_start = 0xFF996B70
    smu_pkg_end = 0xFF9A6648
    fth3_parts = [
        "\\ Power Mac G5 Quad (PowerMac11,2 / Q63) BootROM 5.2.7f1",
        "\\ Subsystem 03: SMU Liquid-Cooling Pumps, 4-Way PPC970MP SMP, SCOM, Slewing, Timers & Kudos",
        "\\ Generated by live_session/of_quad_527f1_analyzer.py\n",
        dump_named(dec, smu_words_targets, "Targeted SMU / Pump / SMP / SCOM / Slewing / get-config / Kudos Words"),
        dump_range(dec, smu_pkg_start, smu_pkg_end, "Packages /smu, /smu/power-mgt, /smu/fans (x9), /smu/sensors, /smu/switches"),
    ]
    fth3_path = OUT_DIR / "03_quad_smu_pumps_and_4way_smp.fth"
    fth3_path.write_text("\n\n".join(fth3_parts) + "\n", encoding="utf-8")

    # Collect structured info for JSON summary
    kudos_xt = dec.by_name["kudos"][0]
    kudos_strings = dec.extract_strings(kudos_xt)
    get_config_xt = dec.by_name["get-config"][0]
    get_config_q_xt = dec.by_name["get-config?"][0]
    get_config_callers = [
        {"caller": nm, "xt": f"0x{xt:08X}", "decomp": dec.decompile_pretty(xt, max_steps=160)}
        for xt, nm in dec.get_callers(get_config_xt)
    ]
    get_config_q_callers = [
        {"caller": nm, "xt": f"0x{xt:08X}", "strings": dec.extract_strings(xt)}
        for xt, nm in dec.get_callers(get_config_q_xt)
    ]

    # Collect all `config-vars` / `get-config` strings & `fix-pumps` strings
    fix_pumps_xt = dec.by_name["fix-pumps"][0]
    finish_bcom_xt = dec.by_name["finish-bcom"][0]
    sdb_rec_xt = dec.by_name["get-smu-data-block-record"][0]

    # Watchdog / timer words search
    wdt_words = [
        f"{h['name']}@{h['xt_hex']}" for h in headers
        if any(k in str(h["name"]).lower() for k in ("watch", "wdt", "timer", "alarm", "pwrup", "powerup", "reset-cause"))
        and int(h["xt"]) < 0xFFA3F000
    ]

    # Check NVDA word counts accurately
    nvda_named = [h for h in headers if 0xFFA0A000 <= int(h["xt"]) < 0xFFA32638]
    nvda_anon = [xt for xt, nm in dec.xt_to_name.items() if 0xFFA0A000 <= xt < 0xFFA32638 and nm.startswith("anon_")]

    # Check callers of fix-pumps and finish-bcom
    return {
        "fth_outputs": {
            fth1_path.name: fth1_path.stat().st_size,
            fth2_path.name: fth2_path.stat().st_size,
            fth3_path.name: fth3_path.stat().st_size,
        },
        "kudos_strings": kudos_strings,
        "fix_pumps_callers": [f"{nm}@0x{xt:08X}" for xt, nm in dec.get_callers(fix_pumps_xt)],
        "fix_pumps_decomp": dec.decompile_pretty(fix_pumps_xt),
        "finish_bcom_callers": [f"{nm}@0x{xt:08X}" for xt, nm in dec.get_callers(finish_bcom_xt)],
        "finish_bcom_decomp": dec.decompile_pretty(finish_bcom_xt),
        "sdb_record_callers": [f"{nm}@0x{xt:08X}" for xt, nm in dec.get_callers(sdb_rec_xt)],
        "get_config_callers_count": len(get_config_callers),
        "get_config_callers": get_config_callers,
        "get_config_q_callers_count": len(get_config_q_callers),
        "get_config_q_callers": get_config_q_callers,
        "nvda_live_stats": {
            "range": "0xFFA0A000..0xFFA32637",
            "named_words": len(nvda_named),
            "anon_colon_words": len(nvda_anon),
            "sample_named": [f"{h['name']}@{h['xt_hex']}" for h in nvda_named],
        },
        "watchdog_timer_words": wdt_words,
        "extra_smu_words": extra_smu,
        "bcom_packages": [f"{p['path']} 0x{p['start']:08X}..0x{p['end']:08X}" for p in bcom_pkgs],
        "nvda_packages": [f"{p['path']} 0x{p['start']:08X}..0x{p['end']:08X}" for p in nvda_pkgs],
        "sha1_words": [f"{h['name']}@{h['xt_hex']}" for h in headers if "sha" in str(h["name"]).lower()],
    }


def main() -> None:
    print("=== Power Mac G5 Quad (PowerMac11,2) BootROM 5.2.7f1 Analyzer ===")
    ram = QUAD_RAM_PATH.read_bytes()
    qrom = QUAD_ROM_PATH.read_bytes()
    irom = IMAC_ROM_PATH.read_bytes()
    dt_nodes = [json.loads(ln) for ln in QUAD_DT_PATH.read_text("utf-8").splitlines() if ln.strip()]

    # 1. Extract all FirmWorks + anonymous colon symbols
    xt_to_name, headers = extract_firmworks_words(ram)

    # 2. Export ELF32 BE PPC + Ghidra .sym
    elf_stats = export_elf_and_ghidra_sym(ram, xt_to_name, dt_nodes)

    # 3. Unpack & detokenize all 47 Entry 2 LZSS parcels (using Quad's own FCode table)
    fcode_tbl = build_fcode_table_from_headers(headers)
    print(f"[+] Built FCode table with {len(fcode_tbl)} entries (STD + Quad live headers)")
    parcel_manifest = unpack_quad_entry2_parcels(qrom, fcode_tbl)

    # 4. Decompile subsystem .fth deliverables
    dec = QuadForthDecompiler(ram, xt_to_name, headers)
    pkg_bounds = compute_pkg_bounds(dt_nodes, len(ram))
    fth_stats = write_fth_deliverables(dec, headers, pkg_bounds)

    # 5. BootROM 5.2.7f1 vs 5.2.6f1 structural, Dumpster, Entry 0/1 & VPD diff
    rom_diff = analyze_bootrom_diffs(qrom, irom)

    # 6. SMU SDB 26 vs 33 partition diff
    sdb_diff = analyze_sdb_diff()

    # 7. Compare live OF RAM symbol counts vs iMac 5.2.6f1
    imac_words_path = IMAC_CAP_DIR / "all_5471_named_words.json"
    imac_word_names = {w["name"] for w in json.loads(imac_words_path.read_text("utf-8"))} if imac_words_path.exists() else set()
    quad_word_names = {str(h["name"]) for h in headers}
    ram_words_diff = {
        "quad_named_count": len(headers),
        "quad_unique_names": len(quad_word_names),
        "imac_unique_names": len(imac_word_names),
        "quad_only_names_sample": sorted(
            w for w in quad_word_names - imac_word_names
            if not w.startswith("pdf-") and w not in ("tx", "cb", "lm", "m6", "rw", "ru", "tw", "tu", "ew", "et", "fd", "cs", "arp?", "arp!", "udp?", "hd", "rp", "pk", "mp", "c+", "ce", "ct", "dp", "dr", "dm", "de", "dsp", "oini", "led3", "qesc", "opl2", "ofc-serve", "boot-empty")
        )[:150],
    }

    summary = {
        "elf_stats": elf_stats,
        "parcel_summary": parcel_manifest["vs_imac_526f1_summary"],
        "fth_stats": fth_stats,
        "rom_diff": rom_diff,
        "sdb_diff": sdb_diff,
        "ram_words_diff": ram_words_diff,
    }
    summary_path = OUT_DIR / "quad_analysis_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[+] Wrote {summary_path} ({summary_path.stat().st_size:,} B)")
    print("[+] Done!")


if __name__ == "__main__":
    main()
