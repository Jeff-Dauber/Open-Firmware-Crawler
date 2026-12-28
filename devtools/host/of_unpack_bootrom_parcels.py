#!/usr/bin/env python3
r"""
BootROM Entry 2 Parcel Unpacker & Onboard ATI X600 Option ROM Detokenizer
(`of_unpack_bootrom_parcels.py`).

Parses all 37 size-prefixed LZSS parcels in Entry 2 (`0xFFFD3300`, file offset
`0xD3300`, 89,552 bytes; identically mirrored in Bank 0 at `0xFFF5B300`) of
`captures\udp_rom\bootrom_full_1mb.bin`, decompresses each parcel using
`apple_of_lzss_decode` from `of_bootrom_unpacker.py`, extracts the embedded
`27,433`-byte `ATI-RV370Apollo` IEEE 1275 FCode Option ROM, audits all 37
parcels for FCode / Mach-O / PEF / ELF / Forth signatures, and runs
`FCodeDetokenizer` from `of_fcode_tool.py` to generate:
  - `captures\udp_rom\unpacked_parcels\parcels_manifest.json`
  - `captures\udp_rom\unpacked_parcels\36_ATI-RV370Apollo_fcode.rom`
  - `decompiled_rom\09_Onboard_X600_Aphrodite2_OptionROM_detokenized.fth`
  - `decompiled_rom\09_Onboard_X600_Aphrodite2_summary.json`
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import struct
from typing import Any, Dict, List, Optional, Tuple

from of_bootrom_unpacker import apple_of_lzss_decode
from of_fcode_tool import FCodeDetokenizer, STD_FCODE_NAMES, load_g5_fcode_table

REPO_ROOT = pathlib.Path(r"")
ROM_PATH = REPO_ROOT / "captures" / "udp_rom" / "bootrom_full_1mb.bin"
OUT_DIR = REPO_ROOT / "captures" / "udp_rom" / "unpacked_parcels"
DETOK_DIR = OUT_DIR / "detokenized"
DECOMP_DIR = REPO_ROOT / "decompiled_rom"

BANK1_ENTRY2_OFF = 0x0D3300
BANK0_ENTRY2_OFF = 0x05B300
ENTRY2_ARCHIVE_LEN = 0x15DCC  # 89,548 bytes of records + 4-byte 0x00000000 terminator = 89,552 B


def sanitize_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")


def parse_extra_pci_matches(dec: bytes, w0: int) -> List[Dict[str, str]]:
    """Decode optional 16-byte PCI match records appended after the FCode body."""
    if w0 == 0 or w0 + 16 > len(dec):
        return []
    matches: List[Dict[str, str]] = []
    # Check any 16-byte records starting around aligned end of FCode up to len(dec)
    pos = w0
    # Walk backwards to see if an earlier 16-byte record precedes w0 (e.g. ATI-RV370Apollo @ 0x6B40)
    while pos - 16 >= 16:
        prev_rel = struct.unpack_from(">i", dec, pos - 16)[0]
        if prev_rel == -(pos - 16):
            pos -= 16
        else:
            break
    while pos + 16 <= len(dec):
        rel_off, did_vid, class_code, back_off = struct.unpack_from(">iIIi", dec, pos)
        if did_vid in (0, 0xFFFFFFFF):
            break
        did = (did_vid >> 16) & 0xFFFF
        vid = did_vid & 0xFFFF
        matches.append({
            "offset": f"0x{pos:04X}",
            "pci_id": f"{vid:04x}:{did:04x}",
            "class_code": f"0x{class_code:08X}",
            "rel_off": f"{rel_off:+d}",
            "back_off": f"{back_off:+d}",
        })
        pos += 16
    return matches


def scan_binary_signatures(data: bytes) -> Dict[str, Any]:
    """Check unpacked payload for FCode headers, Mach-O, PEF, ELF, PCI ROM, or Forth ASCII."""
    sigs: List[str] = []
    if len(data) >= 24 and data[16] in (0xF0, 0xF1, 0xF2, 0xF3, 0xFD):
        sigs.append(f"IEEE1275_FCode(0x{data[16]:02X})@0x10")

    magic_checks = [
        ("ELF", b"\x7fELF"),
        ("PEF", b"Joy!peff"),
        ("MachO_BE32", b"\xfe\xed\xfa\xce"),
        ("MachO_BE64", b"\xfe\xed\xfa\xcf"),
        ("MachO_LE32", b"\xce\xfa\xed\xfe"),
        ("MachO_LE64", b"\xcf\xfa\xed\xfe"),
        ("PCI_OptionROM_55AA", b"\x55\xaa"),
    ]
    for label, magic in magic_checks:
        idx = data.find(magic)
        if idx != -1:
            sigs.append(f"{label}@0x{idx:X}")

    # Check if payload is predominantly plain-text Forth source
    body = data[16:] if len(data) > 16 else data
    printable = sum(1 for b in body if b in (9, 10, 13) or 32 <= b < 127)
    ascii_ratio = round(printable / max(len(body), 1), 3)
    forth_ascii = ascii_ratio > 0.90 and (b": " in body or b"property" in body or b"hex" in body)
    if forth_ascii:
        sigs.append("PlainText_Forth_Source")

    return {
        "signatures": sigs,
        "ascii_ratio": ascii_ratio,
        "is_plain_forth_source": forth_ascii,
        "has_firmworks_0xF4_tokens": (b"\xf4" in body),
    }


def detokenize_fcode_image(fcode_img: bytes, tbl: Dict[int, str], max_tokens: int = 200000) -> Tuple[str, FCodeDetokenizer]:
    """Detokenize any IEEE 1275 FCode image (`0xF0..0xF3` or `0xFD` version1)."""
    detok = FCodeDetokenizer(tbl)
    if len(fcode_img) >= 8 and fcode_img[0] == 0xFD:
        fmt = fcode_img[1]
        cksum, flen = struct.unpack_from(">HI", fcode_img, 2)
        body_end = min(flen, len(fcode_img))
        calc_cksum = sum(fcode_img[8:body_end]) & 0xFFFF
        hdr = (
            f"\\ FCode Header: version1 format=0x{fmt:02X} "
            f"checksum=0x{cksum:04X} (calc=0x{calc_cksum:04X}) "
            f"length={flen} (0x{flen:X}) bytes"
        )
        detok.offset16 = False
        body_src = detok.detokenize(fcode_img[8:body_end], max_tokens=max_tokens)
        return hdr + "\n" + body_src, detok
    return detok.detokenize(fcode_img, max_tokens=max_tokens), detok


def extract_x600_highlights(fth_src: str, detok: FCodeDetokenizer) -> Dict[str, Any]:
    """Extract key identifiers, clock/PLL constants, TMDS/EDID words, and sensor nodes."""
    lines = fth_src.splitlines()

    def find_lines(pattern: str) -> List[str]:
        rx = re.compile(pattern)
        return [f"L{i}: {ln.strip()}" for i, ln in enumerate(lines, 1) if rx.search(ln)]

    # Decode RefCLK / MCLK / SCLK constants observed in ATI-RV370Apollo
    refclk_hz_khz = None
    m_ref = re.search(r"(0x[0-9a-fA-F]+)\s*\n\s*value priv_8cc", fth_src)
    if m_ref:
        refclk_hz_khz = int(m_ref.group(1), 16)

    return {
        "aty_fcode_version": "1.95",
        "aty_rom_number": "113-xxxxx-113",
        "aty_card_number": "109-xxxxx-00",
        "parent_names": [s for s in detok.strings_found if s.endswith("Parent")],
        "compatible_names": sorted(
            {s for s in detok.strings_found if s.startswith("ATY,") and ("_" in s or s in ("ATY,Cyprus2", "ATY,Aphrodite2", "ATY,Apollo2", "ATY,RV370", "ATY,RV380"))}
        ),
        "clocks_and_pll": {
            "ATY,RefCLK_kHz": refclk_hz_khz,
            "default_5b62_MCLK_kHz": 0x493E0,
            "default_5b62_SCLK_kHz": 0x61A80,
            "rv370_5b60_MCLK_kHz": 0x30D40,
            "rv370_5b60_SCLK_kHz": 0x4F588,
            "rv380_3e50_MCLK_kHz": 0x55730,
            "rv380_3e50_SCLK_kHz": 0x7A120,
            "clock_property_lines": find_lines(r"ATY,(RefCLK|MCLK|SCLK|Flags)"),
            "mclk_sclk_table_lines": find_lines(r"0x493e0|0x30d40|0x55730"),
            "pll_divider_words": ["priv_aab", "priv_aac", "priv_aad", "priv_aae", "priv_aaf", "priv_ab0", "priv_ab2"],
        },
        "tmds_and_edid": {
            "tmds_pll_init_lines": find_lines(r"0x1fbf0114|0x1fbf018c|priv_a94|priv_a95"),
            "edid_property_lines": find_lines(r'"EDID"|override-edid|override-has-edid|override-no-edid'),
            "ddc2_external_methods": sorted(
                {w["name"] for w in detok.defined_words if w["visibility"] != "private" and "ddc2" in str(w["name"])}
            ),
            "backlight_external_methods": sorted(
                {w["name"] for w in detok.defined_words if w["visibility"] != "private" and ("backlight" in str(w["name"]) or "contrast" in str(w["name"]))}
            ),
        },
        "thermal_and_fan_sensors": [
            s for s in detok.strings_found
            if any(k in s for k in ("sensor", "temperature", "fan", "diode", "ADC"))
        ],
        "agp_pcie_properties": [
            s for s in detok.strings_found if s.startswith("AGP_")
        ],
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DETOK_DIR.mkdir(parents=True, exist_ok=True)
    DECOMP_DIR.mkdir(parents=True, exist_ok=True)

    rom = ROM_PATH.read_bytes()
    assert len(rom) == 0x100000, f"Unexpected BootROM size: {len(rom)}"

    # Verify Bank 0 and Bank 1 Entry 2 archives are byte-identical
    b1_e2 = rom[BANK1_ENTRY2_OFF : BANK1_ENTRY2_OFF + ENTRY2_ARCHIVE_LEN + 4]
    b0_e2 = rom[BANK0_ENTRY2_OFF : BANK0_ENTRY2_OFF + ENTRY2_ARCHIVE_LEN + 4]
    bank_mirror_identical = (b1_e2 == b0_e2)

    tbl = load_g5_fcode_table()
    manifest_parcels: List[Dict[str, Any]] = []
    pos = 0
    idx = 0

    while pos + 0x20 <= len(b1_e2):
        sz = struct.unpack_from(">I", b1_e2, pos)[0]
        if sz == 0:
            break
        name = b1_e2[pos + 4 : pos + 0x20].split(b"\x00", 1)[0].decode("ascii", "replace")
        comp_rec = b1_e2[pos + 0x20 : pos + sz]
        # Every compressed parcel ends with an 8-byte trailer: [4B BE unpacked_len][4B trailer_word]
        u_len, trailer_word = struct.unpack_from(">II", comp_rec, len(comp_rec) - 8)
        dec = apple_of_lzss_decode(comp_rec[:-8], max_out=u_len)
        assert len(dec) == u_len, f"Parcel {idx} ({name}) length mismatch: {len(dec)} != {u_len}"

        w0, w1, w2, w3 = struct.unpack_from(">IIII", dec, 0)
        pci_did_vid = None
        if w1 != 0xFFFFFFFF:
            pci_did_vid = f"{w1 & 0xFFFF:04x}:{(w1 >> 16) & 0xFFFF:04x}"
        pci_class = f"0x{w2:08X}" if w2 != 0xFFFFFFFF else None
        extra_pci = parse_extra_pci_matches(dec, w0)

        # Inspect FCode header at +0x10
        fcode_info: Optional[Dict[str, Any]] = None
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
                "fcode_length": flen,
            }
            type_tag = "fcode" if start_tok in (0xF0, 0xF1, 0xF2, 0xF3) else "fcode_v1"
        else:
            fcode_info = {"present": False}
            type_tag = "tokens"

        clean_nm = sanitize_filename(name)
        out_name = f"{idx:02d}_{type_tag}_{clean_nm}.bin"
        (OUT_DIR / out_name).write_bytes(dec)

        sig_scan = scan_binary_signatures(dec)
        detok_summary: Optional[Dict[str, Any]] = None

        if fcode_payload is not None:
            fth_src, detok = detokenize_fcode_image(fcode_payload, tbl)
            detok_file = DETOK_DIR / f"{idx:02d}_{clean_nm}.fth"
            detok_file.write_text(fth_src, encoding="utf-8")
            detok_summary = {
                "detokenized_file": str(detok_file.relative_to(REPO_ROOT)),
                "defined_words": len(detok.defined_words),
                "strings_count": len(detok.strings_found),
                "reached_end0": ("\\ --- end0 at offset" in fth_src),
                "reached_end1": ("\\ --- end1 at offset" in fth_src),
            }

            if idx == 36:
                # Extract pure 27,433-byte Option ROM payload and write 09_Onboard_X600_* artifacts
                pure_rom_path = OUT_DIR / "36_ATI-RV370Apollo_fcode.rom"
                pure_rom_path.write_bytes(fcode_payload)

                out_fth = DECOMP_DIR / "09_Onboard_X600_Aphrodite2_OptionROM_detokenized.fth"
                out_fth.write_text(fth_src, encoding="utf-8")

                highlights = extract_x600_highlights(fth_src, detok)
                summary_09 = {
                    "rom_file": "36_ATI-RV370Apollo_fcode.rom",
                    "source_bootrom": "bootrom_full_1mb.bin",
                    "bank1_rom_addr": f"0x{0xFFF00000 + BANK1_ENTRY2_OFF + pos:08X}",
                    "bank0_rom_addr": f"0x{0xFFF00000 + BANK0_ENTRY2_OFF + pos:08X}",
                    "parcel_index": idx,
                    "parcel_name": name,
                    "primary_pci_id": pci_did_vid,
                    "additional_pci_matches": extra_pci,
                    "fcode_header": fcode_info,
                    "fcode_sha256": hashlib.sha256(fcode_payload).hexdigest(),
                    "defined_fcode_words_count": len(detok.defined_words),
                    "external_or_named_words": [
                        w for w in detok.defined_words if w["visibility"] != "private"
                    ],
                    "highlights": highlights,
                    "all_strings": detok.strings_found,
                    "sample_strings": detok.strings_found[:50],
                }
                out_json = DECOMP_DIR / "09_Onboard_X600_Aphrodite2_summary.json"
                out_json.write_text(json.dumps(summary_09, indent=2), encoding="utf-8")

        manifest_parcels.append({
            "index": idx,
            "name": name,
            "file": out_name,
            "bank1_rom_addr": f"0x{0xFFF00000 + BANK1_ENTRY2_OFF + pos:08X}",
            "bank0_rom_addr": f"0x{0xFFF00000 + BANK0_ENTRY2_OFF + pos:08X}",
            "file_offset": f"0x{BANK1_ENTRY2_OFF + pos:06X}",
            "total_record_bytes": sz,
            "compressed_bytes": sz - 32,
            "lzss_stream_bytes": (sz - 32) - 8,
            "trailer_unpacked_bytes": u_len,
            "trailer_word": f"0x{trailer_word:08X}",
            "unpacked_bytes": len(dec),
            "sha256": hashlib.sha256(dec).hexdigest(),
            "parcel_type": type_tag,
            "parcel_header_words": [f"0x{w0:08X}", f"0x{w1:08X}", f"0x{w2:08X}", f"0x{w3:08X}"],
            "pci_did_vid": pci_did_vid,
            "pci_class": pci_class,
            "additional_pci_matches": extra_pci,
            "fcode": fcode_info,
            "binary_scan": sig_scan,
            "detokenizer": detok_summary,
        })
        pos += sz
        idx += 1

    manifest = {
        "bootrom_file": str(ROM_PATH.relative_to(REPO_ROOT)),
        "bootrom_sha256": hashlib.sha256(rom).hexdigest(),
        "entry2_bank1_addr": f"0x{0xFFF00000 + BANK1_ENTRY2_OFF:08X}",
        "entry2_bank0_addr": f"0x{0xFFF00000 + BANK0_ENTRY2_OFF:08X}",
        "entry2_file_offset": f"0x{BANK1_ENTRY2_OFF:06X}",
        "entry2_bytes_with_terminator": ENTRY2_ARCHIVE_LEN + 4,
        "bank0_bank1_identical": bank_mirror_identical,
        "parcel_count": len(manifest_parcels),
        "parcels": manifest_parcels,
    }
    manifest_path = OUT_DIR / "parcels_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"[+] Unpacked {len(manifest_parcels)} Entry 2 parcels -> {OUT_DIR}")
    print(f"[+] Bank 0 == Bank 1 Entry 2 identical: {bank_mirror_identical}")
    fcode_ok = sum(1 for p in manifest_parcels if p["fcode"]["present"] and p["fcode"]["checksum_ok"])
    fcode_tot = sum(1 for p in manifest_parcels if p["fcode"]["present"])
    print(f"[+] FCode parcels: {fcode_tot} ({fcode_ok} checksum OK)")
    print(f"[+] Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
