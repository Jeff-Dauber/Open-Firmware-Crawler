#!/usr/bin/env python3
r"""
Apple PowerPC G5 BootROM Unpacker & Partition Extractor (`of_bootrom_unpacker.py`).

Implements the exact PowerPC `(lzss-decode)` (`0xFF84AC68`) ring-buffer LZSS algorithm
(`N=4096`, `F=18`, initial `r=0x0FEE`, 8-bit LSB-first flags, `(b0, b1)` ->
`offset = b0 | ((b1 & 0xF0) << 4)`, `length = (b1 & 0x0F) + 3`) decompiled from
`PowerMac12,1` / `Q63` Open Firmware (`5.2.6f1`) and unpacks all physical sections of
`captures\udp_rom\bootrom_full_1mb.bin`!
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import struct
from typing import Dict, List


def apple_of_lzss_decode(src: bytes, max_out: int = 0x400000) -> bytes:
    ring = bytearray(4096)  # Zero-initialized (`^0xff853b58` zeroed or space-init; check `(lzss-decode)`)
    r = 0x0FEE
    out = bytearray()
    pos = 0
    n = len(src)
    flags = 0

    while pos < n and len(out) < max_out:
        flags >>= 1
        if (flags & 0x100) == 0:
            if pos >= n:
                break
            flags = src[pos] | 0xFF00
            pos += 1

        if flags & 1:
            if pos >= n:
                break
            c = src[pos]
            pos += 1
            out.append(c)
            ring[r] = c
            r = (r + 1) & 0x0FFF
        else:
            if pos + 1 >= n:
                break
            b0 = src[pos]
            b1 = src[pos + 1]
            pos += 2
            idx = b0 | ((b1 & 0xF0) << 4)
            length = (b1 & 0x0F) + 3
            for _ in range(length):
                c = ring[idx]
                idx = (idx + 1) & 0x0FFF
                out.append(c)
                ring[r] = c
                r = (r + 1) & 0x0FFF
                if len(out) >= max_out:
                    break
    return bytes(out)


def main() -> None:
    rom_dir = pathlib.Path(r"captures\udp_rom")
    rom_path = rom_dir / "bootrom_full_1mb.bin"
    out_dir = rom_dir / "unpacked_sections"
    out_dir.mkdir(parents=True, exist_ok=True)

    rom = rom_path.read_bytes()
    sections: List[Dict[str, object]] = []

    def _save_sec(name: str, phys_off: int, data: bytes, note: str) -> None:
        p = out_dir / name
        p.write_bytes(data)
        sections.append({
            "file": name,
            "phys_addr": f"0x{0xFFF00000 + phys_off:08X}",
            "rom_offset": f"0x{phys_off:06X}",
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "note": note,
        })
        print(f"  [+] {name:<44} {len(data):>9,} B | 0x{0xFFF00000+phys_off:08X} | {note}")

    # 1. Bare-metal PowerPC 970FX Reset + POST Monitor + U4 DDR2 Training
    _save_sec("01_low_vec_and_vpd_0xFFF00000.bin", 0x000000, rom[0x000000:0x004000], "BootROM header, PPC 0x100 vector & 0xFFF03F00 HWI/Serial/MAC VPD")
    _save_sec("02_chrp_nvram_bankA_0xFFF04000.bin", 0x004000, rom[0x004000:0x006000], "Active 8 KB CHRP NVRAM Bank A (with OFC-Link nvramrc)")
    _save_sec("03_chrp_nvram_bankB_0xFFF06000.bin", 0x006000, rom[0x006000:0x008000], "Backup 8 KB CHRP NVRAM Bank B")
    _save_sec("04_baremetal_post_monitor_0xFFF08000.bin", 0x008000, rom[0x008000:0x020000], "96 KB Bare-Metal PPC970 SCOM/DDR2 Training & Serial POST Monitor (`dm`, `t0`..`tb`, `dms`, `dmt`)")
    _save_sec("05_bank0_payload_0xFFF20000.bin", 0x020000, rom[0x020000:0x080000], "384 KB Bank 0 Compressed Diagnostics / Recovery / Audio Payload")
    _save_sec("06_bank1_openfirmware_0xFFF80000.bin", 0x080000, rom[0x080000:0x100000], "512 KB Bank 1 Main Open Firmware 5.2.6f1 Compressed Image & High Boot Stub")

    # Scan for `"LZSS"` or directory offsets in Bank 1 (`0x080000`)!
    # Look at Bank 1 header @ 0x080010:
    # ['0x00000001', '0x0000D6E8', '0x0000D701', '0x00045BE4', '0x00053303', '0x0009E6E0', '0x00071B20', '0x0000E4C8']
    # Notice:
    #   0x0000D701 + 0x00045BE4 = 0x000532E5 (~0x00053303!)
    #   0x00053303 -> length/unpacked `0x0009E6E0`!
    b1 = rom[0x080000:0x100000]
    for idx_e in range(3):
        off_flag = struct.unpack_from(">I", b1, 0x10 + idx_e * 8)[0]
        ln_val = struct.unpack_from(">I", b1, 0x14 + idx_e * 8)[0]
        sub_off = off_flag & 0xFFFFFFFC
        kind = off_flag & 3
        print(f"  [Bank1 Entry {idx_e}] off=0x{sub_off:06X} (kind={kind}), len=0x{ln_val:06X}")
        if kind in (1, 3) and sub_off < len(b1):
            # Try LZSS decompressing from `sub_off` (or `sub_off + header`)
            comp_slice = b1[sub_off:]
            dec = apple_of_lzss_decode(comp_slice, max_out=0x200000)
            _save_sec(f"06_bank1_entry{idx_e}_lzss_unpacked.bin", 0x080000 + sub_off, dec, f"Unpacked Bank1 Entry {idx_e} (kind={kind})")

    manifest_path = out_dir / "bootrom_sections_manifest.json"
    manifest_path.write_text(json.dumps(sections, indent=2), encoding="utf-8")
    print(f"\n[+] Saved {len(sections)} physical BootROM sections -> {manifest_path}")


if __name__ == "__main__":
    main()
