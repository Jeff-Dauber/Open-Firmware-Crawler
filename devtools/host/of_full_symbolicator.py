#!/usr/bin/env python3
"""
Complete 5,471-Word FirmWorks Dictionary Extractor, Subroutine-Threaded Forth Decompiler,
PowerPC `code` Primitive Disassembler & ELF Symbolicator (`of_ram.bin`).
"""

from __future__ import annotations

import json
import pathlib
import re
import struct
from typing import Dict, List, Tuple

CAP_DIR = pathlib.Path(r"captures\g5_rip_20261219_155848")
RAM_BASE = 0xFF800000
ROM_BASE = 0xFFF00000


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from(">I", buf, off)[0]


SPR_NAMES = {
    1: "XER", 8: "LR", 9: "CTR", 18: "DSISR", 19: "DAR", 22: "DEC",
    25: "SDR1", 26: "SRR0", 27: "SRR1", 268: "TBL", 269: "TBU",
    272: "SPRG0", 273: "SPRG1", 274: "SPRG2", 275: "SPRG3",
    276: "SCOMC", 277: "SCOMD", 280: "ASR", 282: "EAR", 287: "PVR",
    1008: "HID0", 1009: "HID1", 1012: "HID4", 1013: "DABR", 1014: "HID5",
    1023: "PIR",
}


def disasm_ppc_insn(ins: int, pc: int) -> str:
    """Lightweight PowerPC / PPC970 disassembler for Open Firmware `code` primitives."""
    op = (ins >> 26) & 0x3F
    rd = (ins >> 21) & 0x1F
    ra = (ins >> 16) & 0x1F
    rb = (ins >> 11) & 0x1F
    imm_s = struct.unpack(">h", struct.pack(">H", ins & 0xFFFF))[0]
    imm_u = ins & 0xFFFF

    if ins == 0x4E800020:
        return "blr"
    if ins == 0x4E800420:
        return "bctr"
    if ins == 0x4E800421:
        return "bctrl"
    if ins == 0x44000002:
        return "sc"
    if ins == 0x7C0004AC:
        return "sync"
    if ins == 0x4C00012C:
        return "isync"
    if ins == 0x7C0006AC:
        return "eieio"
    if op == 18:
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        tgt = (pc + li) & 0xFFFFFFFF if (ins & 2) == 0 else (li & 0xFFFFFFFF)
        mn = "bl" if (ins & 1) else "b"
        return f"{mn} 0x{tgt:08X}"
    if op == 14:
        return f"li r{rd}, {imm_s}" if ra == 0 else f"addi r{rd}, r{ra}, {imm_s}"
    if op == 15:
        return f"lis r{rd}, 0x{imm_u:04X}" if ra == 0 else f"addis r{rd}, r{ra}, 0x{imm_u:04X}"
    if op == 24:
        return "nop" if ins == 0x60000000 else f"ori r{ra}, r{rd}, 0x{imm_u:04X}"
    if op == 32:
        return f"lwz r{rd}, {imm_s}(r{ra})"
    if op == 33:
        return f"lwzu r{rd}, {imm_s}(r{ra})"
    if op == 34:
        return f"lbz r{rd}, {imm_s}(r{ra})"
    if op == 36:
        return f"stw r{rd}, {imm_s}(r{ra})"
    if op == 37:
        return f"stwu r{rd}, {imm_s}(r{ra})"
    if op == 38:
        return f"stb r{rd}, {imm_s}(r{ra})"
    if op == 58 and (ins & 3) == 0:
        return f"ld r{rd}, {imm_s & ~3}(r{ra})"
    if op == 62 and (ins & 3) == 0:
        return f"std r{rd}, {imm_s & ~3}(r{ra})"
    if op == 31:
        xo = (ins >> 1) & 0x3FF
        spr = ((ins >> 11) & 0x1F) | (((ins >> 16) & 0x1F) << 5)
        spr_str = SPR_NAMES.get(spr, f"SPR_{spr}")
        if xo == 339:
            return f"mfspr r{rd}, {spr_str}"
        if xo == 467:
            return f"mtspr {spr_str}, r{rd}"
        if xo == 83:
            return f"mfmsr r{rd}"
        if xo == 146:
            return f"mtmsr r{rd}"
        if xo == 178:
            return f"mtmsrd r{rd}"
        if xo == 444 and rd == rb:
            return f"mr r{ra}, r{rd}"
        if xo == 534:
            return f"lwbrx r{rd}, r{ra}, r{rb}"
        if xo == 662:
            return f"stwbrx r{rd}, r{ra}, r{rb}"
    return f".long 0x{ins:08X}"


def extract_all_firmworks_words(ram: bytes) -> Tuple[Dict[int, str], List[Dict[str, object]]]:
    """Extract all 8-byte-aligned FirmWorks Forth headers + anonymous colon routines."""
    xt_to_name: Dict[int, str] = {}
    headers: List[Dict[str, object]] = []

    for hdr_off in range(0, len(ram) - 24, 8):
        b4 = ram[hdr_off + 4]
        b5 = ram[hdr_off + 5]
        if (b4 & 0x60) != 0x00 or (b4 & 0x80) == 0:
            continue
        if b5 not in (0xBF, 0xB7, 0xAF, 0x9F, 0xFF):
            continue
        nlen = ram[hdr_off + 8]
        if not (1 <= nlen <= 44):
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
        # Keep first or append address suffix in symbol table if duplicate package method (`open`, `close`)
        xt_to_name[xt_va] = name
        headers.append(
            {
                "xt": xt_va,
                "xt_hex": f"0x{xt_va:08X}",
                "hdr_hex": f"0x{RAM_BASE + hdr_off:08X}",
                "name": name,
                "kind": kind,
                "fcode_token": f"0x{fcode_tok:04X}" if fcode_tok != 0xFFFF else None,
                "flags_hex": f"0x{b4:02X}{b5:02X}",
                "link_rel": link_rel,
            }
        )

    # Also tag headerless colon routines
    anon_cnt = 0
    for xt_off in range(0, len(ram) - 8, 4):
        if u32(ram, xt_off) == 0x967EFFFC and u32(ram, xt_off + 4) == 0x7E6802A6:
            xt_va = RAM_BASE + xt_off
            if xt_va not in xt_to_name:
                anon_cnt += 1
                xt_to_name[xt_va] = f"anon_{xt_va:08x}"

    print(f"[+] Extracted {len(headers)} named FirmWorks words + {anon_cnt} headerless colon words = {len(xt_to_name)} total symbols!")
    return xt_to_name, headers


class FullForthDecompiler:
    def __init__(self, ram: bytes, xt_to_name: Dict[int, str], probe_xt: int) -> None:
        self.ram = ram
        self.xt_to_name = dict(xt_to_name)
        poff = probe_xt - RAM_BASE
        self.xt_lit = self._target(poff + 0x08)
        self.xt_qbranch = self._target(poff + 0x14)
        self.xt_bquote = self._target(poff + 0x20)
        self.xt_exit = self._target(poff + 0x30)
        self.xt_to_name.setdefault(self.xt_lit, "(lit)")
        self.xt_to_name.setdefault(self.xt_qbranch, "(?branch)")
        self.xt_to_name.setdefault(self.xt_bquote, '("(str)")')
        self.xt_to_name.setdefault(self.xt_exit, "(;exit)")

    def _target(self, off: int) -> int:
        ins = u32(self.ram, off)
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return (RAM_BASE + off + li) & 0xFFFFFFFF

    def decompile(self, xt: int, max_steps: int = 200) -> str:
        off = xt - RAM_BASE
        if off < 0 or off + 8 > len(self.ram):
            return f"<OOB 0x{xt:08X}>"
        name = self.xt_to_name.get(xt, f"sub_{xt:08x}")
        ins0 = u32(self.ram, off)
        ins1 = u32(self.ram, off + 4)

        if (ins0 & 0xFC000003) == 0x48000001 and not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            handler = self._target(off)
            hname = self.xt_to_name.get(handler, f"does_{handler:08x}")
            p0 = u32(self.ram, off + 4)
            p1 = u32(self.ram, off + 8) if off + 12 <= len(self.ram) else 0
            p0_sym = self.xt_to_name.get(p0, "")
            return f"[{hname}] {name} (0x{xt:08X}) = 0x{p0:08X}" + (f" ('{p0_sym}')" if p0_sym else "") + f" [p1=0x{p1:08X}]"

        if not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            asm = []
            for k in range(min(32, (len(self.ram) - off) // 4)):
                pc = xt + k * 4
                w = u32(self.ram, off + k * 4)
                mn = disasm_ppc_insn(w, pc)
                asm.append(mn)
                if mn in ("blr", "bctr"):
                    break
            return f"code {name} (0x{xt:08X}):\n      " + "\n      ".join(asm)

        out = [f": {name} (0x{xt:08X})"]
        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F
            if op == 18 and (ins & 3) == 0:
                tgt = self._target(cur)
                if tgt == self.xt_exit:
                    out.append(";")
                    break
                out.append(f"branch->{tgt:08x}")
                cur += 4
                continue
            if op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                tname = self.xt_to_name.get(tgt, f"^0x{tgt:08x}")
                if tgt == self.xt_lit and cur + 8 <= len(self.ram):
                    val = u32(self.ram, cur + 4)
                    vsym = self.xt_to_name.get(val)
                    out.append(f"0x{val:x}" + (f"['{vsym}]" if vsym else ""))
                    cur += 8
                    continue
                if tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    sb = self.ram[cur + 5 : cur + 5 + slen]
                    stxt = "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in sb)
                    out.append(f'"{stxt}"')
                    cur += 4 + ((1 + slen + 3) & ~3)
                    continue
                if tgt == self.xt_qbranch and cur + 8 <= len(self.ram):
                    btgt = self._target(cur + 4)
                    out.append(f"?branch->{btgt:08x}")
                    cur += 8
                    continue
                out.append(tname)
                cur += 4
                continue
            out.append(f"[0x{ins:08x}]")
            cur += 4
        return " ".join(out)


# Import write_elf32_ppc_be from of_offline_sleuth
import sys
sys.path.insert(0, str(pathlib.Path(r"live_session")))
from of_offline_sleuth import write_elf32_ppc_be


def main() -> None:
    ram = (CAP_DIR / "of_ram.bin").read_bytes()
    cal = json.loads((CAP_DIR / "calibration.json").read_text("utf-8"))
    probe_xt = int(cal["ofc_probe_xt_hex"], 16)

    xt_to_name, headers = extract_all_firmworks_words(ram)
    (CAP_DIR / "all_5471_named_words.json").write_text(json.dumps(headers, indent=2), encoding="utf-8")

    dec = FullForthDecompiler(ram, xt_to_name, probe_xt)
    by_name: Dict[str, List[int]] = {}
    for h in headers:
        by_name.setdefault(str(h["name"]), []).append(int(h["xt"]))

    # 1. Search all 5,471 word names for juicy hardware/security/override/secret subsystems!
    categories = {
        "security_password_key": ("password", "security", "lock", "key-", "chord", "secret", "override", "mfg", "diag"),
        "rom_flash_nvram_fcode": ("flash", "sharp", "b0ed", "bootrom", "rom-", "nvram", "fcode", "startvec", "lzss", "uncompress"),
        "scom_jtag_cpu_spr": ("scom", "hid", "pvr", "pir", "msr", "xl@", "xl!", "rl@", "rl!", "monarch", "ipc", "nap", "doze", "slew"),
        "u4_dart_pcie_shasta": ("u4", "kodiak", "dart", "ht", "shasta", "pci-probe", "aapl,pci", "veo", "vsp", "pulsar", "spread"),
        "display_edid_headless": ("edid", "rack", "display-override", "no-connect", "ivad", "backlight", "boot-screen"),
        "patch_debug_logger": ("blpatch", "brpatch", "logger", "cidebug", "debug", "ring", "doorbell"),
    }
    cat_hits = {}
    print("\n=== Exhaustive Keyword Sweep Across All 5,471 Named Words ===")
    for cat, kws in categories.items():
        matches = [
            f"{h['name']} ({h['xt_hex']})"
            for h in headers
            if any(kw in h["name"].lower() for kw in kws)
        ]
        cat_hits[cat] = matches
        print(f"  [{cat}] ({len(matches)} words): {', '.join(matches[:28])}")

    # 2. Decompile high-interest words & mystery XTs with full 5,471-symbol resolution!
    targets = [
        "scom@", "scom!", "xl@", "rl@", "blpatch", "brpatch",
        "scan-displays", "scan-for-display-overrides", "scan-for-rack-displays",
        "override-no-connect-edid?", "digital-no-connect-edid",
        "probe-pci", "pci-probe-mask",
        "sync-nvram", "don't-save-nvram?",
        "use-serial?", "case-closed?",
        "logger", "cidebug?",
        "multi-boot-menu", "target-mode",
    ]
    deep_decomp: Dict[str, str] = {}
    for nm in targets:
        for xt in by_name.get(nm, [])[:2]:
            deep_decomp[f"{nm}@{xt:08X}"] = dec.decompile(xt)

    # Plus mystery XTs from `install-console` and `AAPL,add-fcode-file`:
    for label, mxt in [
        ("AAPL,add-fcode-file", 0xFF863FE8),
        ("install-console_keychord_e0e3e21209", 0xFF860A48),
        ("install-console_u4_f8000070_mask", 0xFF853A98),
        ("install-console_debug_print_check", 0xFF85A9F0),
        ("install-console_display_case_check", 0xFF868258),
    ]:
        deep_decomp[f"{label}@{mxt:08X}"] = dec.decompile(mxt)

    # Also find & decompile `/nvram`'s `sharp-B0ED` flash write/erase routines (`0xFF973AA0` region)!
    nvram_words = [h for h in headers if 0xFF973A00 <= int(h["xt"]) <= 0xFF976000]
    deep_decomp["nvram_sharp_B0ED_package_words"] = ", ".join(f"{h['name']}@{h['xt_hex']}" for h in nvram_words)
    for h in nvram_words[:8]:
        deep_decomp[f"nvram_{h['name']}@{int(h['xt']):08X}"] = dec.decompile(int(h["xt"]))

    (CAP_DIR / "deep_decompiled_report.json").write_text(
        json.dumps({"category_hits": cat_hits, "decompiled": deep_decomp}, indent=2),
        encoding="utf-8",
    )

    print("\n=== Key Decompiled Routines (With Full 5,471-Symbol Resolution!) ===")
    for k, v in deep_decomp.items():
        print(f"--- {k} ---\n  {v[:500]}\n")

    # 3. Regenerate `of_ram.elf` with disambiguated symbol names (e.g. `open_ff973b10` on collisions)
    seen_names: Dict[str, int] = {}
    elf_syms: List[Tuple[int, str, int]] = []
    for xt, nm in sorted(xt_to_name.items()):
        cnt = seen_names.get(nm, 0)
        seen_names[nm] = cnt + 1
        sym_nm = nm if cnt == 0 else f"{nm}_{xt:08x}"
        elf_syms.append((xt, sym_nm, 4))

    write_elf32_ppc_be(CAP_DIR / "of_ram.elf", RAM_BASE, ram, elf_syms)
    print(f"[+] Updated of_ram.elf with {len(elf_syms):,} symbols!")


if __name__ == "__main__":
    main()
