#!/usr/bin/env python3
"""JEDEC DDR2 SPD, PowerMac G5 8-slot dimm-info (1024 B), and ioreg memory decoder.

Promoted from archived Main Thread live SPD decoder. Pure Python 3 stdlib.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN_DIMM_INFO = REPO_ROOT / "captures" / "quad_ddr2_6gb_golden" / "dimm_info_6gb_1024b.bin"

G5_QUAD_SLOTS = [
    "DIMM0/J6700", "DIMM1/J6800", "DIMM2/J6900", "DIMM3/J7000",
    "DIMM4/J7100", "DIMM5/J7200", "DIMM6/J7300", "DIMM7/J7400",
]

RANK_DENSITY_MB = {
    0x01: 1024, 0x02: 2048, 0x04: 4096, 0x08: 8192,
    0x10: 16384, 0x20: 128, 0x40: 256, 0x80: 512,
}


def decode_spd_block(s: bytes, slot_label: str = "SLOT0") -> Dict[str, Any]:
    """Decode a single 128-byte JEDEC DDR2 SPD block."""
    if len(s) != 128:
        raise ValueError(f"SPD block must be exactly 128 bytes, got {len(s)}")
    present = any(b not in (0x00, 0xFF) for b in s[:64])
    if not present:
        return {"slot": slot_label, "present": False, "total_mb": 0, "checksum_ok": False}
    ranks = (s[5] & 0x07) + 1
    rank_mb = RANK_DENSITY_MB.get(s[31], 0)
    tot_mb = rank_mb * ranks
    mfg = s[64:72].rstrip(b"\xff\x00").hex()
    pn = "".join(chr(b) if 32 <= b < 127 else "." for b in s[73:91]).strip()
    csum_calc = sum(s[:63]) & 0xFF
    csum_stored = s[63]
    return {
        "slot": slot_label,
        "present": True,
        "total_mb": tot_mb,
        "ranks": ranks,
        "rank_mb": rank_mb,
        "mem_type": f"0x{s[2]:02x}",
        "row_bits": s[3],
        "col_bits": s[4],
        "cfg_ecc": f"0x{s[11]:02x}",
        "primary_width": s[13],
        "banks": s[17],
        "cas_mask": f"0x{s[18]:02x}",
        "tCLK_raw": f"0x{s[9]:02x}",
        "tRP_raw": f"0x{s[27]:02x}",
        "tRCD_raw": f"0x{s[29]:02x}",
        "byte5": f"0x{s[5]:02x}",
        "byte21": f"0x{s[21]:02x}",
        "mfg_hex": mfg,
        "part_number": pn,
        "checksum_stored": f"0x{csum_stored:02x}",
        "checksum_calc": f"0x{csum_calc:02x}",
        "checksum_ok": csum_calc == csum_stored,
    }


def decode_dimm_info_blob(data: bytes, slot_labels: Optional[List[str]] = None) -> Dict[str, Any]:
    """Decode one or more concatenated 128-byte SPD blocks (e.g., 1024-byte G5 dimm-info)."""
    if len(data) == 0 or len(data) % 128 != 0:
        raise ValueError(f"dimm-info length must be a positive multiple of 128, got {len(data)}")
    n = len(data) // 128
    labels = slot_labels or (G5_QUAD_SLOTS if n <= len(G5_QUAD_SLOTS) else [f"DIMM{i}" for i in range(n)])
    slots = [decode_spd_block(data[i * 128 : (i + 1) * 128], labels[i]) for i in range(n)]
    return {
        "slot_count": n,
        "populated_slots": sum(1 for x in slots if x["present"]),
        "total_mb": sum(x["total_mb"] for x in slots),
        "all_checksums_ok": all(x["checksum_ok"] for x in slots if x["present"]),
        "slots": slots,
    }


def parse_ioreg_memory_output(text: str) -> Dict[str, Any]:
    """Parse `ioreg -n memory -r -p IODeviceTree -l` text for `dimm-info` and `bank-sizes`."""
    m = re.search(r'"dimm-info"\s*=\s*<([0-9a-fA-F\s]+)>', text)
    if not m:
        raise ValueError("No dimm-info property found in ioreg output")
    raw = bytes.fromhex(re.sub(r"\s+", "", m.group(1)))
    result = decode_dimm_info_blob(raw)
    mb = re.search(r'"bank-sizes"\s*=\s*<([0-9a-fA-F\s]+)>', text)
    if mb:
        bs_raw = bytes.fromhex(re.sub(r"\s+", "", mb.group(1)))
        n_banks = len(bs_raw) // 4
        bs = struct.unpack(f">{n_banks}I", bs_raw[: n_banks * 4])
        result["bank_sizes_mb"] = [b // (1024 * 1024) for b in bs]
        result["bank_sizes_total_mb"] = sum(result["bank_sizes_mb"])
    return result


def format_table(decoded: Dict[str, Any]) -> str:
    lines = [f"Slots: {decoded['populated_slots']}/{decoded['slot_count']} populated | Total: {decoded['total_mb']} MB | Checksums OK: {decoded['all_checksums_ok']}"]
    for s in decoded["slots"]:
        if not s["present"]:
            lines.append(f"  {s['slot']:<12s}: <empty>")
        else:
            cs = "OK" if s["checksum_ok"] else f"BAD({s['checksum_stored']}!={s['checksum_calc']})"
            lines.append(
                f"  {s['slot']:<12s}: {s['total_mb']:4d} MB ({s['ranks']}R x {s['rank_mb']}MB) "
                f"row={s['row_bits']} col={s['col_bits']} ECC={s['cfg_ecc']} CAS={s['cas_mask']} "
                f"tCLK={s['tCLK_raw']} pn={s['part_number']!r} csum={cs}"
            )
    if "bank_sizes_mb" in decoded:
        lines.append(f"  bank-sizes (MB): {decoded['bank_sizes_mb']} (total={decoded['bank_sizes_total_mb']} MB)")
    return "\n".join(lines)


def selftest() -> Dict[str, Any]:
    # Construct valid checksummed 128-byte DDR2-533 1 GB (2R x 512 MB) SPD
    spd = bytearray(128)
    spd[0] = 0x80
    spd[1] = 0x08
    spd[2] = 0x08  # DDR2
    spd[3] = 14    # rows
    spd[4] = 10    # cols
    spd[5] = 0x61  # 2 ranks (bits 2:0 == 1)
    spd[9] = 0x3D  # tCLK 3.75 ns (DDR2-533)
    spd[11] = 0x00
    spd[13] = 8
    spd[17] = 4
    spd[18] = 0x38
    spd[27] = 0x3C
    spd[29] = 0x3C
    spd[31] = 0x80  # 512 MB per rank -> 1024 MB total
    spd[63] = sum(spd[:63]) & 0xFF
    spd[64:66] = b"\x7f\x9b"
    pn = b"OFC-DDR2-533-1GB"
    spd[73 : 73 + len(pn)] = pn

    d = decode_spd_block(bytes(spd), "DIMM0/J6700")
    assert d["present"] and d["checksum_ok"] and d["total_mb"] == 1024 and d["ranks"] == 2, d

    # Verify ioreg parser wrapper
    ioreg_txt = f'"dimm-info" = <{bytes(spd).hex()}>\n"bank-sizes" = <40000000>\n'
    p = parse_ioreg_memory_output(ioreg_txt)
    assert p["total_mb"] == 1024 and p["bank_sizes_mb"] == [1024], p

    golden_info = None
    if DEFAULT_GOLDEN_DIMM_INFO.is_file():
        g = decode_dimm_info_blob(DEFAULT_GOLDEN_DIMM_INFO.read_bytes())
        assert g["total_mb"] == 6144 and g["all_checksums_ok"], g
        golden_info = {"populated": g["populated_slots"], "total_mb": g["total_mb"]}
    return {"ok": True, "synthetic_mb": d["total_mb"], "golden_6gb": golden_info}


def main() -> int:
    ap = argparse.ArgumentParser(description="JEDEC DDR2 SPD & G5 dimm-info decoder")
    ap.add_argument("--bin", type=Path, help="Raw 128 B SPD or N*128 B dimm-info binary")
    ap.add_argument("--ioreg-file", type=Path, help="Saved `ioreg -n memory -r -p IODeviceTree -l` text")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] ddr2_spd_decoder: {res}")
        return 0
    if args.ioreg_file:
        res = parse_ioreg_memory_output(args.ioreg_file.read_text(encoding="utf-8", errors="replace"))
    elif args.bin:
        res = decode_dimm_info_blob(args.bin.read_bytes())
    elif DEFAULT_GOLDEN_DIMM_INFO.is_file():
        res = decode_dimm_info_blob(DEFAULT_GOLDEN_DIMM_INFO.read_bytes())
    else:
        ap.print_help()
        return 1
    print(json.dumps(res, indent=2) if args.json else format_table(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
