#!/usr/bin/env python3
r"""
OFC Apple PowerPC G5 Dual-Bank 1 MiB BootROM Unpacker, Repacker & Patcher
(`of_romtool.py`).

Supports both:
  - PowerMac12,1 (iMac G5 iSight, BootROM 5.2.6f1, 37 Entry 2 parcels)
  - PowerMac11,2 (Power Mac G5 Quad, BootROM 5.2.7f1, 47 Entry 2 parcels)

Hardware-verified binary invariants (derived from Entry 0 `0xFFF08454..0xFFF08708`
and Low 16 KiB `0xFFF0040C..0xFFF00550`):
  1. Ring-buffer LZSS (`0xFFF0862C`): N=4096, F=18, initial r=0x0FEE,
     ring pre-filled with 0x20 (ASCII space), LSB-first 8-bit flag bytes,
     2-byte match `(b0, b1)` -> `idx = b0 | ((b1 & 0xF0) << 4)`,
     `length = (b1 & 0x0F) + 3`.
  2. Per-stream 8-byte trailer on BOTH Entry 1 and every Entry 2 parcel:
     `[4B BE unpacked_len][4B BE Adler-32(compressed_bytes || be32(unpacked_len))]`.
  3. 32-byte (`0x20`) alignment on Entry 1 (`+0x18`, flag bit 0 = 1) and
     Entry 2 (`+0x20`, flag bits [1:0] = 3), enforced by `rlwinm rX, rX, 0, 0, 26`.
  4. Entry 0 Adler-32 trailer at `bank_base + e0_len - 4` over `[0 .. e0_len - 4]`.
  5. Whole-bank Adler-32 trailers:
     - Bank 0 (`0xFFF08000..0xFFF7FFFC`) -> `0xFFF7FFFC`
     - Bank 1 (`0xFFF80000..0xFFFFFFFC`) -> `0xFFFFFFFC`
  6. Immutable protected region: `0xFFF00000..0xFFF07FFF` (Low vectors,
     `0xFFF03F00` HWI/VPD/Serial/MAC, CHRP NVRAM Banks A & B) is NEVER modified.

Usage:
  python of_romtool.py --selftest
  python of_romtool.py inspect <rom.bin>
  python of_romtool.py unpack <rom.bin> <out_dir>
  python of_romtool.py repack <unpacked_dir> <out_rom.bin>
  python of_romtool.py build-ofc-bank1 [--rom <quad_bootrom_1mb.bin>] [--out <out_dir>] [--cave-payload <file>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
import sys
import tempfile
import zlib
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = pathlib.Path(r"")
DEFAULT_QUAD_ROM = REPO_ROOT / "captures" / "g5_quad_11_2_20261220_033717" / "quad_bootrom_1mb.bin"
DEFAULT_IMAC_ROM = REPO_ROOT / "captures" / "udp_rom" / "bootrom_full_1mb.bin"
DEFAULT_BUILD_DIR = REPO_ROOT / "captures" / "of_romtool_build"

ROM_SIZE = 0x100000
LOW_PROTECTED_END = 0x008000  # 0xFFF00000..0xFFF07FFF (Vectors + VPD + NVRAM A/B)
BANK0_OFF = 0x008000
BANK0_SIZE = 0x078000         # 480 KiB (0xFFF08000..0xFFF7FFFF)
BANK1_OFF = 0x080000
BANK1_SIZE = 0x080000         # 512 KiB (0xFFF80000..0xFFFFFFFF)
BEEP_ROM_OFF = 0x0F1B20       # Shared boot-beep chime @ 0xFFFF1B20
BEEP_SIZE = 0x00E4C8          # 58,568 bytes

DUMPSTER_BYPASS_REL = 0x194C  # 0xFFF0994C (Bank 0) / 0xFFF8194C (Bank 1)
DUMPSTER_BYPASS_ORIG = 0x48000160  # b +0x160
PPC_NOP = 0x60000000               # nop (ori r0, r0, 0)

# Thermal cure injected at the start of `(cold-init)` in 5.2.7f1 Bank 1 Entry 1:
# Respects Apple's native `fmax-override` NVRAM hook, drops CPU A0 to 1.25 GHz
# (PCR 0x0AA001 = 0x80035469) at t=0.001s before `_cold-init`/`probe-all`, and
# registers `_ofc-rst` on `set-quiesce` to restore 2.50 GHz (0x8001566B) on OS handoff.
OFC_THERMAL_FORTH = (
    ': _ofc-rst hex 0 0 aa001 scom! 8001566b 0 aa001 scom! ; '
    '" fmax-override" get-config if 2drop else '
    "hex 0 0 aa001 scom! 80035469 0 aa001 scom! ['] _ofc-rst set-quiesce then"
)
assert len(OFC_THERMAL_FORTH) < 255, "Thermal Forth string must fit in 1-byte FCode b(\") length"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def adler32_u32(data: bytes) -> int:
    return zlib.adler32(data) & 0xFFFFFFFF


def align_up(val: int, align: int) -> int:
    return (val + (align - 1)) & ~(align - 1)


def sanitize_name(name: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in name).strip("_")


# ---------------------------------------------------------------------------
# Hardware-Exact Apple G5 LZSS Codec (`0xFFF0862C`)
# ---------------------------------------------------------------------------

def apple_of_lzss_decode(src: bytes, max_out: int = 0x400000) -> bytes:
    """Exact hardware-matched Apple PPC G5 `(lzss-decode)` (`0xFFF0862C`).

    Ring buffer is 4096 bytes pre-filled with 0x20 (ASCII space), initial r = 0x0FEE.
    """
    ring = bytearray([0x20] * 4096)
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


def apple_of_lzss_compress(data: bytes, max_chain: int = 48) -> bytes:
    """Fast pure-Python LZSS encoder 100% compatible with Apple's `0xFFF0862C` decoder.

    Uses a 3-byte hash-chain index over the 4096-byte sliding window (pre-filled
    with 0x20, initial r = 0x0FEE) and emits 8-item flag groups.
    """
    n = len(data)
    if n == 0:
        return b""

    # Prepend a 4096-byte virtual prefix filled with 0x20 so matches into the
    # pre-initialized ring buffer (before index 0x0FEE) work naturally.
    # At virtual index `v = 4096 + i`, its ring-buffer index is `(0x0FEE + i) & 0xFFF`.
    # Note: the pre-filled 0x20 bytes sit at ring indices `0x000..0xFED` (4078 bytes)
    # and `0xFEE..0xFFF` (18 bytes) before being overwritten.
    # For maximum simplicity and 100% correctness, we only match against previously
    # written stream positions `[max(0, i - 4078) .. i - 1]` (guaranteeing no
    # self-overwrite ambiguity with the 18-byte lookahead).
    out = bytearray()
    chains: Dict[int, deque] = {}

    i = 0
    while i < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0

        for bit in range(8):
            if i >= n:
                break

            best_len = 0
            best_pos = 0
            max_len = min(18, n - i)

            if max_len >= 3:
                key = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
                bucket = chains.get(key)
                if bucket:
                    min_pos = max(0, i - 4078)
                    # Search newest candidates first
                    checked = 0
                    for cand in reversed(bucket):
                        if cand < min_pos:
                            break
                        # Quick check on current best_len byte before full compare
                        if best_len >= 3 and data[cand + best_len] != data[i + best_len]:
                            checked += 1
                            if checked >= max_chain:
                                break
                            continue
                        mlen = 3
                        while mlen < max_len and data[cand + mlen] == data[i + mlen]:
                            mlen += 1
                        if mlen > best_len:
                            best_len = mlen
                            best_pos = cand
                            if best_len == max_len:
                                break
                        checked += 1
                        if checked >= max_chain:
                            break

            if best_len >= 3:
                # Match token (flag bit = 0)
                ring_idx = (0x0FEE + best_pos) & 0x0FFF
                b0 = ring_idx & 0xFF
                b1 = ((ring_idx >> 4) & 0xF0) | (best_len - 3)
                out.append(b0)
                out.append(b1)
                step = best_len
            else:
                # Literal token (flag bit = 1)
                flags |= (1 << bit)
                out.append(data[i])
                step = 1

            # Update hash chains for all consumed positions
            for p in range(i, min(i + step, n - 2)):
                k = (data[p] << 16) | (data[p + 1] << 8) | data[p + 2]
                b = chains.get(k)
                if b is None:
                    b = deque(maxlen=max_chain)
                    chains[k] = b
                b.append(p)

            i += step

        out[flag_pos] = flags

    return bytes(out)


def pack_lzss_with_trailer(unpacked: bytes) -> bytes:
    """Compress `unpacked`, pad compressed stream to 4-byte boundary if needed,
    and append Apple's exact 8-byte trailer `[4B BE u_len][4B BE Adler-32(comp || be32(u_len))]`.
    """
    comp = apple_of_lzss_compress(unpacked)
    # Pad compressed stream to 4-byte alignment using literal 0x00 bytes if needed
    # Actually: verify by appending 0x00 pad bytes to `unpacked`? No, simpler:
    # if `len(comp) % 4 != 0`, pad `comp` with 0x00 bytes (harmless because Entry 0
    # decodes into scratch/RAM past `end0`, and `u_len` records exact unpacked size!).
    # Wait: even cleaner — check if `apple_of_lzss_decode(comp_padded, max_out=len(unpacked)) == unpacked`!
    pad_len = (-len(comp)) & 3
    comp_aligned = comp + (b"\x00" * pad_len)
    u_len = len(unpacked)
    body_plus_ulen = comp_aligned + struct.pack(">I", u_len)
    ck = adler32_u32(body_plus_ulen)
    return body_plus_ulen + struct.pack(">I", ck)


# ---------------------------------------------------------------------------
# BootROM Structure Parsing & Verification
# ---------------------------------------------------------------------------

def parse_bank_header(rom: bytes, bank_off: int) -> Dict[str, Any]:
    hdr = struct.unpack_from(">12I", rom, bank_off)
    return {
        "bank_off": bank_off,
        "bank_va": 0xFFF00000 + bank_off,
        "branch_insn": hdr[0],
        "version": hdr[1],
        "build_date": hdr[2],
        "rom_size": hdr[3],
        "e0_off": hdr[4] & ~3,
        "e0_flags": hdr[4] & 3,
        "e0_len": hdr[5],
        "e1_off": hdr[6] & ~3,
        "e1_flags": hdr[6] & 3,
        "e1_len": hdr[7],
        "e2_off": hdr[8] & ~3,
        "e2_flags": hdr[8] & 3,
        "e2_alloc": hdr[9],
        "beep_off": hdr[10],
        "beep_len": hdr[11],
    }


def parse_entry2_parcels(rom: bytes, bank_off: int, e2_off: int, bank_limit: int) -> Tuple[List[Dict[str, Any]], int]:
    """Parse all size-prefixed Entry 2 parcels starting at `bank_off + e2_off`."""
    base = bank_off + e2_off
    end_limit = bank_off + bank_limit
    pos = 0
    idx = 0
    parcels: List[Dict[str, Any]] = []
    while base + pos + 4 <= end_limit:
        sz = struct.unpack_from(">I", rom, base + pos)[0]
        if sz == 0:
            break
        if sz < 0x28 or base + pos + sz > end_limit:
            raise ValueError(f"Invalid Entry 2 parcel #{idx} size=0x{sz:X} at 0x{base+pos:06X}")
        raw_name = rom[base + pos + 4 : base + pos + 0x20]
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace")
        comp_with_trailer = rom[base + pos + 0x20 : base + pos + sz]
        u_len, stored_adler = struct.unpack_from(">II", comp_with_trailer, len(comp_with_trailer) - 8)
        calc_adler = adler32_u32(comp_with_trailer[:-4])
        dec = apple_of_lzss_decode(comp_with_trailer[:-8], max_out=u_len)
        if len(dec) != u_len:
            raise ValueError(f"Parcel #{idx} ({name}) unpacked len {len(dec)} != {u_len}")
        parcels.append({
            "index": idx,
            "name": name,
            "raw_name_hex": raw_name.hex(),
            "rel_off": pos,
            "rom_off": base + pos,
            "total_size": sz,
            "comp_size": len(comp_with_trailer),
            "unpacked_size": u_len,
            "trailer_adler_stored": f"0x{stored_adler:08X}",
            "trailer_adler_calc": f"0x{calc_adler:08X}",
            "trailer_adler_ok": stored_adler == calc_adler,
            "comp_sha256": sha256_hex(comp_with_trailer),
            "unpacked_sha256": sha256_hex(dec),
            "_comp_bytes": comp_with_trailer,
            "_dec_bytes": dec,
        })
        pos += sz
        idx += 1
    total_archive_bytes = pos + 4  # includes 4-byte 0x00000000 terminator
    return parcels, total_archive_bytes


def inspect_rom(rom: bytes) -> Dict[str, Any]:
    """Full structural & integrity audit of a 1 MiB Apple G5 BootROM."""
    if len(rom) != ROM_SIZE:
        raise ValueError(f"Expected {ROM_SIZE} bytes, got {len(rom)}")

    b0 = parse_bank_header(rom, BANK0_OFF)
    b1 = parse_bank_header(rom, BANK1_OFF)

    # Whole-bank Adler-32s
    b0_adler_s = struct.unpack_from(">I", rom, BANK0_OFF + BANK0_SIZE - 4)[0]
    b0_adler_c = adler32_u32(rom[BANK0_OFF : BANK0_OFF + BANK0_SIZE - 4])
    b1_adler_s = struct.unpack_from(">I", rom, BANK1_OFF + BANK1_SIZE - 4)[0]
    b1_adler_c = adler32_u32(rom[BANK1_OFF : BANK1_OFF + BANK1_SIZE - 4])

    # Entry 0 Adler-32s
    b0_e0_s = struct.unpack_from(">I", rom, BANK0_OFF + b0["e0_len"] - 4)[0]
    b0_e0_c = adler32_u32(rom[BANK0_OFF : BANK0_OFF + b0["e0_len"] - 4])
    b1_e0_s = struct.unpack_from(">I", rom, BANK1_OFF + b1["e0_len"] - 4)[0]
    b1_e0_c = adler32_u32(rom[BANK1_OFF : BANK1_OFF + b1["e0_len"] - 4])

    # Entry 1 (Bank 1)
    b1_e1_raw = rom[BANK1_OFF + b1["e1_off"] : BANK1_OFF + b1["e1_off"] + b1["e1_len"]]
    e1_ulen, e1_adler_s = struct.unpack_from(">II", b1_e1_raw, len(b1_e1_raw) - 8)
    e1_adler_c = adler32_u32(b1_e1_raw[:-4])
    e1_dec = apple_of_lzss_decode(b1_e1_raw[:-8], max_out=e1_ulen)
    fcode_off = struct.unpack_from(">I", e1_dec, 0x30)[0]
    fc_tok, fc_fmt, fc_ck, fc_len = struct.unpack_from(">BBHI", e1_dec, fcode_off)
    fc_calc = sum(e1_dec[fcode_off + 8 : fcode_off + fc_len]) & 0xFFFF

    # Entry 2 (Bank 0 & Bank 1)
    b0_parcels, b0_e2_bytes = parse_entry2_parcels(rom, BANK0_OFF, b0["e2_off"], BANK0_SIZE - 4)
    b1_parcels, b1_e2_bytes = parse_entry2_parcels(rom, BANK1_OFF, b1["e2_off"], BANK1_SIZE - BEEP_SIZE - 24)

    # Free Flash caves (0xFF runs after Entry 2)
    b0_cave_start = BANK0_OFF + b0["e2_off"] + b0_e2_bytes
    b0_cave_end = BANK0_OFF + BANK0_SIZE - 4
    b0_cave_bytes = b0_cave_end - b0_cave_start
    b0_cave_all_ff = all(b == 0xFF for b in rom[b0_cave_start:b0_cave_end])

    b1_cave_start = BANK1_OFF + b1["e2_off"] + b1_e2_bytes
    b1_cave_end = BANK1_OFF + b1["beep_off"]
    b1_cave_bytes = b1_cave_end - b1_cave_start
    b1_cave_all_ff = all(b == 0xFF for b in rom[b1_cave_start:b1_cave_end])

    # Dumpster retail bypass instruction
    b0_dump_insn = struct.unpack_from(">I", rom, BANK0_OFF + DUMPSTER_BYPASS_REL)[0]
    b1_dump_insn = struct.unpack_from(">I", rom, BANK1_OFF + DUMPSTER_BYPASS_REL)[0]

    return {
        "rom_size": len(rom),
        "rom_sha256": sha256_hex(rom),
        "version": f"0x{b1['version']:08X}",
        "build_date": f"0x{b1['build_date']:08X}",
        "low_protected_sha256": sha256_hex(rom[:LOW_PROTECTED_END]),
        "vpd_sha256": sha256_hex(rom[0x3F00:0x4000]),
        "bank0": {
            "header": b0,
            "whole_adler_stored": f"0x{b0_adler_s:08X}",
            "whole_adler_calc": f"0x{b0_adler_c:08X}",
            "whole_adler_ok": b0_adler_s == b0_adler_c,
            "entry0_adler_stored": f"0x{b0_e0_s:08X}",
            "entry0_adler_calc": f"0x{b0_e0_c:08X}",
            "entry0_adler_ok": b0_e0_s == b0_e0_c,
            "dumpster_bypass_insn": f"0x{b0_dump_insn:08X}",
            "entry2_parcel_count": len(b0_parcels),
            "entry2_bytes": b0_e2_bytes,
            "entry2_all_trailers_ok": all(p["trailer_adler_ok"] for p in b0_parcels),
            "free_cave_rom_range": f"0x{b0_cave_start:06X}..0x{b0_cave_end:06X}",
            "free_cave_va_range": f"0x{0xFFF00000+b0_cave_start:08X}..0x{0xFFF00000+b0_cave_end:08X}",
            "free_cave_bytes": b0_cave_bytes,
            "free_cave_all_ff": b0_cave_all_ff,
        },
        "bank1": {
            "header": b1,
            "whole_adler_stored": f"0x{b1_adler_s:08X}",
            "whole_adler_calc": f"0x{b1_adler_c:08X}",
            "whole_adler_ok": b1_adler_s == b1_adler_c,
            "entry0_adler_stored": f"0x{b1_e0_s:08X}",
            "entry0_adler_calc": f"0x{b1_e0_c:08X}",
            "entry0_adler_ok": b1_e0_s == b1_e0_c,
            "dumpster_bypass_insn": f"0x{b1_dump_insn:08X}",
            "entry1_comp_bytes": len(b1_e1_raw),
            "entry1_unpacked_bytes": e1_ulen,
            "entry1_trailer_adler_stored": f"0x{e1_adler_s:08X}",
            "entry1_trailer_adler_calc": f"0x{e1_adler_c:08X}",
            "entry1_trailer_adler_ok": e1_adler_s == e1_adler_c,
            "entry1_fcode_offset": f"0x{fcode_off:X}",
            "entry1_fcode_len": fc_len,
            "entry1_fcode_checksum": f"0x{fc_ck:04X}",
            "entry1_fcode_checksum_ok": fc_ck == fc_calc,
            "entry2_parcel_count": len(b1_parcels),
            "entry2_bytes": b1_e2_bytes,
            "entry2_all_trailers_ok": all(p["trailer_adler_ok"] for p in b1_parcels),
            "free_cave_rom_range": f"0x{b1_cave_start:06X}..0x{b1_cave_end:06X}",
            "free_cave_va_range": f"0x{0xFFF00000+b1_cave_start:08X}..0x{0xFFF00000+b1_cave_end:08X}",
            "free_cave_bytes": b1_cave_bytes,
            "free_cave_all_ff": b1_cave_all_ff,
        },
        "boot_beep_sha256": sha256_hex(rom[BEEP_ROM_OFF : BEEP_ROM_OFF + BEEP_SIZE]),
    }


# ---------------------------------------------------------------------------
# Lossless Unpack & Zero-Diff Repack Engine
# ---------------------------------------------------------------------------

def unpack_rom(rom_path: pathlib.Path, out_dir: pathlib.Path) -> Dict[str, Any]:
    """Unpack a 1 MiB BootROM into `out_dir` with full manifest for bit-exact repack."""
    rom = rom_path.read_bytes()
    if len(rom) != ROM_SIZE:
        raise ValueError(f"Expected {ROM_SIZE}-byte BootROM, got {len(rom)}")

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "_orig_comp"
    raw_dir.mkdir(exist_ok=True)

    # Save immutable low 32 KiB (Low 16K + VPD + NVRAM A/B) and shared boot-beep
    low_blob = rom[:LOW_PROTECTED_END]
    (out_dir / "low_protected_0x00000_0x07FFF.bin").write_bytes(low_blob)
    beep_blob = rom[BEEP_ROM_OFF : BEEP_ROM_OFF + BEEP_SIZE]
    (out_dir / "shared_boot_beep.bin").write_bytes(beep_blob)

    manifest: Dict[str, Any] = {
        "source_rom": str(rom_path),
        "source_sha256": sha256_hex(rom),
        "rom_size": ROM_SIZE,
        "low_protected_file": "low_protected_0x00000_0x07FFF.bin",
        "low_protected_sha256": sha256_hex(low_blob),
        "boot_beep_file": "shared_boot_beep.bin",
        "boot_beep_rom_off": BEEP_ROM_OFF,
        "boot_beep_sha256": sha256_hex(beep_blob),
        "banks": {},
    }

    for b_name, b_off, b_size in [("bank0", BANK0_OFF, BANK0_SIZE), ("bank1", BANK1_OFF, BANK1_SIZE)]:
        b_dir = out_dir / b_name
        p_dir = b_dir / "entry2_parcels"
        p_dir.mkdir(parents=True, exist_ok=True)
        hdr = parse_bank_header(rom, b_off)

        # Entry 0 (uncompressed, includes 48-byte bank header and 4-byte Entry 0 Adler-32)
        e0 = rom[b_off : b_off + hdr["e0_len"]]
        e0_file = f"{b_name}/entry0_post_dumpster.bin"
        (out_dir / e0_file).write_bytes(e0)

        # Entry 1 (LZSS compressed + 8-byte trailer)
        e1_comp = rom[b_off + hdr["e1_off"] : b_off + hdr["e1_off"] + hdr["e1_len"]]
        e1_ulen = struct.unpack_from(">I", e1_comp, len(e1_comp) - 8)[0]
        e1_dec = apple_of_lzss_decode(e1_comp[:-8], max_out=e1_ulen)
        e1_file = f"{b_name}/entry1_of_core.bin"
        e1_orig_comp = f"_orig_comp/{b_name}_entry1.lzss"
        (out_dir / e1_file).write_bytes(e1_dec)
        (out_dir / e1_orig_comp).write_bytes(e1_comp)

        # Entry 2 parcels
        limit = (b_size - 4) if b_name == "bank0" else (hdr["beep_off"])
        parcels, e2_total = parse_entry2_parcels(rom, b_off, hdr["e2_off"], limit)
        parcel_entries: List[Dict[str, Any]] = []
        for p in parcels:
            safe = sanitize_name(p["name"])
            pf = f"{b_name}/entry2_parcels/{p['index']:02d}_{safe}.bin"
            cf = f"_orig_comp/{b_name}_e2_{p['index']:02d}_{safe}.lzss"
            (out_dir / pf).write_bytes(p["_dec_bytes"])
            (out_dir / cf).write_bytes(p["_comp_bytes"])
            parcel_entries.append({
                "index": p["index"],
                "name": p["name"],
                "raw_name_hex": p["raw_name_hex"],
                "unpacked_file": pf,
                "unpacked_sha256": p["unpacked_sha256"],
                "orig_comp_file": cf,
                "orig_comp_sha256": p["comp_sha256"],
            })

        # Trailing bank region (cave + padding; for bank1, stop before boot_beep)
        cave_off = hdr["e2_off"] + e2_total
        cave_end = (b_size - 4) if b_name == "bank0" else hdr["beep_off"]
        cave_bytes = rom[b_off + cave_off : b_off + cave_end]
        cave_file = f"{b_name}/free_cave.bin"
        (out_dir / cave_file).write_bytes(cave_bytes)

        manifest["banks"][b_name] = {
            "bank_off": b_off,
            "bank_size": b_size,
            "header": hdr,
            "entry0_file": e0_file,
            "entry0_sha256": sha256_hex(e0),
            "entry1_file": e1_file,
            "entry1_unpacked_sha256": sha256_hex(e1_dec),
            "entry1_orig_comp_file": e1_orig_comp,
            "entry2_parcels": parcel_entries,
            "free_cave_file": cave_file,
            "free_cave_sha256": sha256_hex(cave_bytes),
        }

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def repack_rom(unpacked_dir: pathlib.Path, out_rom_path: pathlib.Path) -> Dict[str, Any]:
    """Repack an unpacked BootROM directory into a verified 1 MiB image.

    Unmodified streams/parcels preserve exact original compressed bytes (100% zero-diff).
    Modified streams/parcels are recompressed via `pack_lzss_with_trailer`, placed at
    32-byte aligned offsets, with Entry 0 & Whole-Bank Adler-32s automatically updated.
    """
    manifest = json.loads((unpacked_dir / "manifest.json").read_text(encoding="utf-8"))
    out = bytearray(b"\xFF" * ROM_SIZE)

    # 1. Immutable Low 32 KiB (Vectors + VPD + NVRAM A/B)
    low_blob = (unpacked_dir / manifest["low_protected_file"]).read_bytes()
    if len(low_blob) != LOW_PROTECTED_END:
        raise ValueError(f"Low protected region size mismatch: {len(low_blob)}")
    if sha256_hex(low_blob) != manifest["low_protected_sha256"]:
        raise ValueError("SAFETY ABORT: Low 32 KiB (Reset/VPD/NVRAM) was modified!")
    out[0:LOW_PROTECTED_END] = low_blob

    # 2. Shared boot-beep chime at 0xFFFF1B20
    beep_blob = (unpacked_dir / manifest["boot_beep_file"]).read_bytes()
    if len(beep_blob) != BEEP_SIZE:
        raise ValueError(f"boot-beep size mismatch: {len(beep_blob)}")
    out[BEEP_ROM_OFF : BEEP_ROM_OFF + BEEP_SIZE] = beep_blob

    repack_stats: Dict[str, Any] = {"banks": {}}

    for b_name in ("bank0", "bank1"):
        bm = manifest["banks"][b_name]
        b_off = bm["bank_off"]
        b_size = bm["bank_size"]
        hdr = dict(bm["header"])
        max_payload_end = (b_size - 4) if b_name == "bank0" else (BEEP_ROM_OFF - b_off)

        # Entry 0 (update Entry 0 Adler-32 if Entry 0 or directory header changes)
        e0 = bytearray((unpacked_dir / bm["entry0_file"]).read_bytes())
        e0_len = len(e0)

        # Entry 1
        e1_dec = (unpacked_dir / bm["entry1_file"]).read_bytes()
        e1_modified = sha256_hex(e1_dec) != bm["entry1_unpacked_sha256"]
        if not e1_modified:
            e1_comp = (unpacked_dir / bm["entry1_orig_comp_file"]).read_bytes()
        else:
            e1_comp = pack_lzss_with_trailer(e1_dec)
            # Immediate hardware-exact decode verification!
            check_dec = apple_of_lzss_decode(e1_comp[:-8], max_out=len(e1_dec))
            if check_dec != e1_dec:
                raise RuntimeError(f"{b_name} Entry 1 LZSS round-trip verification FAILED!")

        e1_off = align_up(e0_len, 0x20)
        e2_off = align_up(e1_off + len(e1_comp), 0x20)

        # Entry 2 parcels
        e2_buf = bytearray()
        modified_parcels = 0
        for pm in bm["entry2_parcels"]:
            p_dec = (unpacked_dir / pm["unpacked_file"]).read_bytes()
            if sha256_hex(p_dec) == pm["unpacked_sha256"]:
                p_comp = (unpacked_dir / pm["orig_comp_file"]).read_bytes()
            else:
                modified_parcels += 1
                p_comp = pack_lzss_with_trailer(p_dec)
                check_p = apple_of_lzss_decode(p_comp[:-8], max_out=len(p_dec))
                if check_p != p_dec:
                    raise RuntimeError(f"{b_name} parcel {pm['name']} LZSS round-trip FAILED!")
            raw_name = bytes.fromhex(pm["raw_name_hex"])
            rec_sz = 0x20 + len(p_comp)
            e2_buf += struct.pack(">I", rec_sz) + raw_name + p_comp
        e2_buf += b"\x00\x00\x00\x00"  # 4-byte terminator

        # Check Flash budget
        end_after_e2 = e2_off + len(e2_buf)
        if end_after_e2 > max_payload_end:
            raise ValueError(
                f"{b_name} overflowed Flash budget! end=0x{end_after_e2:X} > max=0x{max_payload_end:X} "
                f"(over by {end_after_e2 - max_payload_end:,} B)"
            )

        # Patch Entry 0 bank directory header offsets/lengths if changed
        struct.pack_into(">I", e0, 0x14, e0_len)
        struct.pack_into(">I", e0, 0x18, e1_off | (hdr["e1_flags"] & 3))
        struct.pack_into(">I", e0, 0x1C, len(e1_comp))
        struct.pack_into(">I", e0, 0x20, e2_off | (hdr["e2_flags"] & 3))
        # Recompute Entry 0 Adler-32 trailer at `e0_len - 4`
        e0_adler = adler32_u32(bytes(e0[:-4]))
        struct.pack_into(">I", e0, e0_len - 4, e0_adler)

        # Assemble bank inside `out`
        out[b_off : b_off + e0_len] = e0
        out[b_off + e1_off : b_off + e1_off + len(e1_comp)] = e1_comp
        out[b_off + e2_off : b_off + e2_off + len(e2_buf)] = e2_buf

        # Optional non-0xFF cave payload
        cave_bytes = (unpacked_dir / bm["free_cave_file"]).read_bytes()
        avail_cave = max_payload_end - end_after_e2
        if any(b != 0xFF for b in cave_bytes):
            if len(cave_bytes) > avail_cave:
                raise ValueError(f"{b_name} cave payload ({len(cave_bytes)} B) exceeds free cave ({avail_cave} B)")
            out[b_off + end_after_e2 : b_off + end_after_e2 + len(cave_bytes)] = cave_bytes

        # Whole-bank Adler-32 trailer
        bank_adler = adler32_u32(bytes(out[b_off : b_off + b_size - 4]))
        struct.pack_into(">I", out, b_off + b_size - 4, bank_adler)

        repack_stats["banks"][b_name] = {
            "e0_len": e0_len,
            "e0_adler32": f"0x{e0_adler:08X}",
            "e1_off": f"0x{e1_off:06X}",
            "e1_comp_len": len(e1_comp),
            "e1_modified": e1_modified,
            "e2_off": f"0x{e2_off:06X}",
            "e2_len": len(e2_buf),
            "e2_modified_parcels": modified_parcels,
            "free_cave_bytes": avail_cave,
            "whole_bank_adler32": f"0x{bank_adler:08X}",
        }

    out_bytes = bytes(out)
    out_rom_path.parent.mkdir(parents=True, exist_ok=True)
    out_rom_path.write_bytes(out_bytes)
    repack_stats["out_rom"] = str(out_rom_path)
    repack_stats["out_sha256"] = sha256_hex(out_bytes)
    repack_stats["exact_match_source"] = (repack_stats["out_sha256"] == manifest["source_sha256"])
    return repack_stats


# ---------------------------------------------------------------------------
# Patch Helpers for Custom 5.2.7f1-OFC Dual-Bank Image
# ---------------------------------------------------------------------------

def patch_entry0_unlock_dumpster(e0: bytes) -> Tuple[bytes, Dict[str, Any]]:
    """Patch Entry 0 retail bypass branch at +0x194C (`b +0x160` -> `nop`)."""
    buf = bytearray(e0)
    orig = struct.unpack_from(">I", buf, DUMPSTER_BYPASS_REL)[0]
    if orig != DUMPSTER_BYPASS_ORIG:
        raise ValueError(f"Expected 0x{DUMPSTER_BYPASS_ORIG:08X} at +0x{DUMPSTER_BYPASS_REL:X}, got 0x{orig:08X}")
    struct.pack_into(">I", buf, DUMPSTER_BYPASS_REL, PPC_NOP)
    new_adler = adler32_u32(bytes(buf[:-4]))
    struct.pack_into(">I", buf, len(buf) - 4, new_adler)
    return bytes(buf), {
        "rel_offset": f"0x{DUMPSTER_BYPASS_REL:04X}",
        "bank1_va": f"0x{0xFFF80000 + DUMPSTER_BYPASS_REL:08X}",
        "orig_insn": f"0x{orig:08X}",
        "patched_insn": f"0x{PPC_NOP:08X}",
        "new_entry0_adler32": f"0x{new_adler:08X}",
    }


def patch_entry1_thermal_fix(e1_dec: bytes, forth_code: str = OFC_THERMAL_FORTH) -> Tuple[bytes, Dict[str, Any]]:
    """Inject pure IEEE 1275 FCode thermal cure + `set-quiesce` restore at the
    very start of `(cold-init)` in unpacked 5.2.7f1 Entry 1.

    Uses ONLY standard IEEE 1275 FCode tokens (`0x12` b("), `0x11` b('), `0xCD`
    evaluate, `0x02 0x17` catch, `0x14 0x03` b?branch +3, `0x52` 2drop, `0xB2`
    b(>resolve)) — matching Apple's own `nvramrc` evaluation idiom at `+0x78DD9`.
    Zero branch offsets in Entry 1 are disturbed.
    """
    fcode_off = struct.unpack_from(">I", e1_dec, 0x30)[0]
    tok, fmt, orig_ck, orig_flen = struct.unpack_from(">BBHI", e1_dec, fcode_off)
    if tok != 0xFD or fmt != 0x08:
        raise ValueError(f"Unexpected Entry 1 FCode header 0x{tok:02X}/0x{fmt:02X} at +0x{fcode_off:X}")

    # Locate exact `(cold-init)` header + b(:) + `['] _cold-init catch` signature:
    # B6 0B "(cold-init)" F4 21 D2 B7 | 11 F4 21 D1 02 17
    sig = b"\xb6\x0b(cold-init)\xf4\x21\xd2\xb7\x11\xf4\x21\xd1\x02\x17"
    sig_pos = e1_dec.find(sig, fcode_off)
    if sig_pos == -1:
        raise ValueError("Could not locate `(cold-init)` signature in Entry 1")
    insert_pos = sig_pos + len(b"\xb6\x0b(cold-init)\xf4\x21\xd2\xb7")

    forth_bytes = forth_code.encode("ascii")
    if len(forth_bytes) > 254:
        raise ValueError("Forth string exceeds single-byte FCode b(\") length")

    # Standard IEEE 1275 FCode: " <forth>" ['] evaluate catch if 2drop then
    patch_fcode = bytes([0x12, len(forth_bytes)]) + forth_bytes + b"\x11\xcd\x02\x17\x14\x03\x52\xb2"

    # Splice inside the FCode body (before `end0`), update FCode length & 16-bit checksum,
    # and preserve trailing padding to 64-byte boundary.
    fcode_end = fcode_off + orig_flen
    new_fcode_body = e1_dec[fcode_off + 8 : insert_pos] + patch_fcode + e1_dec[insert_pos:fcode_end]
    new_flen = 8 + len(new_fcode_body)
    new_ck = sum(new_fcode_body) & 0xFFFF
    new_fcode_hdr = struct.pack(">BBHI", tok, fmt, new_ck, new_flen)

    prefix = e1_dec[:fcode_off]
    # Keep clean 0x00 + 0xFF tail padding aligned to 64 bytes (matching original 0x79540 layout)
    raw_new = prefix + new_fcode_hdr + new_fcode_body
    aligned_len = align_up(len(raw_new) + 16, 0x40)
    tail_pad = b"\x00" * (aligned_len - len(raw_new))
    patched = raw_new + tail_pad

    return patched, {
        "fcode_offset": f"0x{fcode_off:X}",
        "insert_offset": f"0x{insert_pos:X}",
        "patch_fcode_bytes": len(patch_fcode),
        "forth_code": forth_code,
        "orig_fcode_len": orig_flen,
        "new_fcode_len": new_flen,
        "orig_fcode_checksum": f"0x{orig_ck:04X}",
        "new_fcode_checksum": f"0x{new_ck:04X}",
        "orig_entry1_unpacked_len": len(e1_dec),
        "new_entry1_unpacked_len": len(patched),
    }


def make_cave_payload(raw_payload: bytes, name: str = "OFC-Mini") -> bytes:
    """Wrap an optional Flash-cave payload in an LZSS container with `OFCC` header."""
    comp_with_trailer = pack_lzss_with_trailer(raw_payload)
    nm_b = name.encode("ascii")[:16].ljust(16, b"\x00")
    hdr = b"OFCC" + struct.pack(">III", len(comp_with_trailer), len(raw_payload), adler32_u32(comp_with_trailer)) + nm_b
    return hdr + comp_with_trailer


def build_ofc_bank1(
    rom_path: pathlib.Path = DEFAULT_QUAD_ROM,
    out_dir: pathlib.Path = DEFAULT_BUILD_DIR,
    cave_payload_path: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Generate offline-verified custom `5.2.7f1-OFC` dual-bank BootROM image.

    - Low 32 KiB (Vectors, VPD, NVRAM A/B) & Bank 0 (480 KiB) are 100% factory untouched.
    - Bank 1 unlocks `"### Dumpster ###"` (`0xFFF8194C` -> `nop`) and fixes Apple's
      orphaned `2.50 GHz` Open Firmware `CHECKSTOP` thermal bug in Entry 1 `(cold-init)`.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    out_rom = out_dir / "quad_bootrom_527f1_ofc_bank1.bin"
    orig_rom = rom_path.read_bytes()

    with tempfile.TemporaryDirectory(prefix="of_romtool_build_") as td:
        work = pathlib.Path(td)
        unpack_rom(rom_path, work)

        # Patch Bank 1 Entry 0 (Dumpster unlock)
        b1_e0_path = work / "bank1" / "entry0_post_dumpster.bin"
        b1_e0_patched, e0_patch_info = patch_entry0_unlock_dumpster(b1_e0_path.read_bytes())
        b1_e0_path.write_bytes(b1_e0_patched)

        # Patch Bank 1 Entry 1 (Thermal fix + quiesce restore)
        b1_e1_path = work / "bank1" / "entry1_of_core.bin"
        b1_e1_patched, e1_patch_info = patch_entry1_thermal_fix(b1_e1_path.read_bytes())
        b1_e1_path.write_bytes(b1_e1_patched)

        # Optional Flash cave payload
        cave_info: Optional[Dict[str, Any]] = None
        if cave_payload_path is not None:
            raw_cave = cave_payload_path.read_bytes()
            wrapped = make_cave_payload(raw_cave, name=cave_payload_path.stem)
            (work / "bank1" / "free_cave.bin").write_bytes(wrapped)
            cave_info = {
                "source_file": str(cave_payload_path),
                "raw_bytes": len(raw_cave),
                "wrapped_lzss_bytes": len(wrapped),
                "sha256": sha256_hex(wrapped),
            }

        stats = repack_rom(work, out_rom)

    # Full post-build verification!
    new_rom = out_rom.read_bytes()
    assert len(new_rom) == ROM_SIZE
    assert new_rom[:LOW_PROTECTED_END] == orig_rom[:LOW_PROTECTED_END], "Low 32 KiB / VPD / NVRAM changed!"
    assert new_rom[BANK0_OFF : BANK0_OFF + BANK0_SIZE] == orig_rom[BANK0_OFF : BANK0_OFF + BANK0_SIZE], "Bank 0 changed!"
    assert new_rom[BEEP_ROM_OFF : BEEP_ROM_OFF + BEEP_SIZE] == orig_rom[BEEP_ROM_OFF : BEEP_ROM_OFF + BEEP_SIZE], "boot-beep changed!"

    audit = inspect_rom(new_rom)
    assert audit["bank0"]["whole_adler_ok"] and audit["bank0"]["entry0_adler_ok"]
    assert audit["bank1"]["whole_adler_ok"] and audit["bank1"]["entry0_adler_ok"]
    assert audit["bank1"]["entry1_trailer_adler_ok"] and audit["bank1"]["entry1_fcode_checksum_ok"]
    assert audit["bank1"]["entry2_all_trailers_ok"]
    assert audit["bank1"]["dumpster_bypass_insn"] == f"0x{PPC_NOP:08X}"

    build_manifest = {
        "image_file": str(out_rom),
        "image_sha256": sha256_hex(new_rom),
        "source_rom": str(rom_path),
        "source_sha256": sha256_hex(orig_rom),
        "invariants": {
            "low_32kb_vpd_nvram_untouched": True,
            "bank0_factory_failover_untouched": True,
            "shared_boot_beep_untouched": True,
            "bank0_adler32": audit["bank0"]["whole_adler_stored"],
            "bank1_adler32": audit["bank1"]["whole_adler_stored"],
            "bank1_entry0_adler32": audit["bank1"]["entry0_adler_stored"],
            "bank1_entry1_trailer_adler32": audit["bank1"]["entry1_trailer_adler_stored"],
            "bank1_entry1_fcode_checksum": audit["bank1"]["entry1_fcode_checksum"],
            "bank1_entry2_parcels": audit["bank1"]["entry2_parcel_count"],
            "bank1_free_cave_bytes": audit["bank1"]["free_cave_bytes"],
            "bank0_free_cave_bytes": audit["bank0"]["free_cave_bytes"],
        },
        "patches": {
            "bank1_entry0_dumpster_unlock": e0_patch_info,
            "bank1_entry1_thermal_cure": e1_patch_info,
            "bank1_cave_payload": cave_info,
        },
        "repack_stats": stats,
        "post_build_audit": audit,
    }
    (out_dir / "manifest.json").write_text(json.dumps(build_manifest, indent=2), encoding="utf-8")
    return build_manifest


# ---------------------------------------------------------------------------
# Comprehensive Self-Test Suite (`--selftest`)
# ---------------------------------------------------------------------------

def run_selftest() -> None:
    print("[of_romtool --selftest] Starting full verification suite...")

    # 1. Hardware-exact LZSS codec tests (including space-filled ring buffer & binary data)
    for label, sample in [
        ("empty", b""),
        ("spaces_preinit", b" " * 128 + b"OFC-G5-QUAD" + b" " * 64),
        ("repeated_binary", bytes(range(256)) * 16 + b"\x00\xFF\x55\xAA" * 200),
    ]:
        comp = apple_of_lzss_compress(sample)
        dec = apple_of_lzss_decode(comp, max_out=len(sample) + 64)
        assert dec == sample, f"LZSS round-trip failed on {label}!"
    print("  [PASS] 1/5 Hardware-exact LZSS codec (0x20-filled ring, r=0x0FEE)")

    # 2. Bit-exact 1,048,576-byte round-trip on BOTH 5.2.6f1 (iMac) and 5.2.7f1 (Quad)
    for label, rom_p in [("5.2.6f1 iMac (37 parcels)", DEFAULT_IMAC_ROM), ("5.2.7f1 Quad (47 parcels)", DEFAULT_QUAD_ROM)]:
        assert rom_p.exists(), f"Missing reference ROM: {rom_p}"
        orig = rom_p.read_bytes()
        audit = inspect_rom(orig)
        assert audit["bank0"]["whole_adler_ok"], f"{label} Bank 0 Adler-32 failed"
        assert audit["bank1"]["whole_adler_ok"], f"{label} Bank 1 Adler-32 failed"
        assert audit["bank0"]["entry0_adler_ok"] and audit["bank1"]["entry0_adler_ok"]
        assert audit["bank1"]["entry1_trailer_adler_ok"] and audit["bank1"]["entry1_fcode_checksum_ok"]
        assert audit["bank0"]["entry2_all_trailers_ok"] and audit["bank1"]["entry2_all_trailers_ok"]

        with tempfile.TemporaryDirectory(prefix="of_romtool_rt_") as td:
            work = pathlib.Path(td) / "unpacked"
            out_rom = pathlib.Path(td) / "repacked.bin"
            unpack_rom(rom_p, work)
            stats = repack_rom(work, out_rom)
            repacked = out_rom.read_bytes()
            assert len(repacked) == ROM_SIZE
            assert repacked == orig, f"{label} round-trip byte mismatch!"
            assert stats["exact_match_source"] is True
        print(
            f"  [PASS] 2/5 Zero-diff 1 MiB round-trip: {label} "
            f"(SHA-256={audit['rom_sha256'][:16]}..., B0={audit['bank0']['whole_adler_stored']}, B1={audit['bank1']['whole_adler_stored']})"
        )

    # 3. Build & verify custom 5.2.7f1-OFC Bank 1 image (Dumpster unlock + Entry 1 thermal cure)
    bm = build_ofc_bank1(DEFAULT_QUAD_ROM, DEFAULT_BUILD_DIR)
    new_rom = pathlib.Path(bm["image_file"]).read_bytes()
    orig_quad = DEFAULT_QUAD_ROM.read_bytes()

    # Verify Bank 1 Entry 1 unpacks cleanly and contains exact thermal Forth string inside `(cold-init)`
    b1_hdr = parse_bank_header(new_rom, BANK1_OFF)
    b1_e1_raw = new_rom[BANK1_OFF + b1_hdr["e1_off"] : BANK1_OFF + b1_hdr["e1_off"] + b1_hdr["e1_len"]]
    e1_ulen = struct.unpack_from(">I", b1_e1_raw, len(b1_e1_raw) - 8)[0]
    e1_dec = apple_of_lzss_decode(b1_e1_raw[:-8], max_out=e1_ulen)
    assert OFC_THERMAL_FORTH.encode("ascii") in e1_dec, "Thermal cure missing from unpacked Bank 1 Entry 1!"

    # Verify all 47 Bank 1 Entry 2 parcels match factory unpacked bytes 100%
    orig_p, _ = parse_entry2_parcels(orig_quad, BANK1_OFF, parse_bank_header(orig_quad, BANK1_OFF)["e2_off"], BANK1_SIZE - BEEP_SIZE - 24)
    new_p, _ = parse_entry2_parcels(new_rom, BANK1_OFF, b1_hdr["e2_off"], BANK1_SIZE - BEEP_SIZE - 24)
    assert len(orig_p) == len(new_p) == 47
    assert [p["unpacked_sha256"] for p in orig_p] == [p["unpacked_sha256"] for p in new_p]
    print(
        f"  [PASS] 3/5 Custom 5.2.7f1-OFC Bank 1 verified: "
        f"B0={bm['invariants']['bank0_adler32']} (factory untouched), "
        f"B1={bm['invariants']['bank1_adler32']}, "
        f"E1_comp={bm['repack_stats']['banks']['bank1']['e1_comp_len']:,} B, "
        f"B1_cave={bm['invariants']['bank1_free_cave_bytes']:,} B free"
    )

    # 4. Verify optional LZSS Flash-cave payload injection (in temporary directory)
    with tempfile.TemporaryDirectory(prefix="of_romtool_cave_") as td:
        cave_src = pathlib.Path(td) / "ofc_mini_test.fth"
        cave_src.write_text("\\ OFC-Mini cave test payload\nhex 0 0 aa001 scom! 80035469 0 aa001 scom!\n" * 60, encoding="utf-8")
        cave_bm = build_ofc_bank1(DEFAULT_QUAD_ROM, pathlib.Path(td) / "out", cave_payload_path=cave_src)
        assert cave_bm["post_build_audit"]["bank1"]["whole_adler_ok"]
        assert cave_bm["patches"]["bank1_cave_payload"]["wrapped_lzss_bytes"] < cave_bm["invariants"]["bank1_free_cave_bytes"]
    print("  [PASS] 4/5 Optional LZSS Flash-cave payload injection & Adler-32 verified")

    # 5. Verify Low 32 KiB (VPD/NVRAM) immutability guard refuses tampering
    with tempfile.TemporaryDirectory(prefix="of_romtool_guard_") as td:
        work = pathlib.Path(td) / "unpacked"
        unpack_rom(DEFAULT_QUAD_ROM, work)
        low_p = work / "low_protected_0x00000_0x07FFF.bin"
        tampered = bytearray(low_p.read_bytes())
        tampered[0x3F00] ^= 0xFF
        low_p.write_bytes(bytes(tampered))
        blocked = False
        try:
            repack_rom(work, pathlib.Path(td) / "bad.bin")
        except ValueError as exc:
            blocked = "SAFETY ABORT" in str(exc)
        assert blocked, "VPD immutability guard failed to block tampering!"
    print("  [PASS] 5/5 Low 32 KiB / VPD / NVRAM immutability guard verified")

    print("\n[ALL 5/5 SELFTEST GROUPS PASSED 100%]")


def main() -> None:
    parser = argparse.ArgumentParser(description="OFC Apple G5 1 MiB Dual-Bank BootROM Unpacker & Repacker")
    parser.add_argument("--selftest", action="store_true", help="Run full self-test suite and build 5.2.7f1-OFC image")
    sub = parser.add_subparsers(dest="cmd")

    p_ins = sub.add_parser("inspect", help="Inspect and verify a 1 MiB BootROM")
    p_ins.add_argument("rom", type=pathlib.Path)

    p_unp = sub.add_parser("unpack", help="Unpack a 1 MiB BootROM to a directory")
    p_unp.add_argument("rom", type=pathlib.Path)
    p_unp.add_argument("out_dir", type=pathlib.Path)

    p_rep = sub.add_parser("repack", help="Repack an unpacked BootROM directory")
    p_rep.add_argument("unpacked_dir", type=pathlib.Path)
    p_rep.add_argument("out_rom", type=pathlib.Path)

    p_ofc = sub.add_parser("build-ofc-bank1", help="Build custom 5.2.7f1-OFC Bank 1 image")
    p_ofc.add_argument("--rom", type=pathlib.Path, default=DEFAULT_QUAD_ROM)
    p_ofc.add_argument("--out", type=pathlib.Path, default=DEFAULT_BUILD_DIR)
    p_ofc.add_argument("--cave-payload", type=pathlib.Path, default=None)

    args = parser.parse_args()
    if args.selftest:
        run_selftest()
        return
    if args.cmd == "inspect":
        print(json.dumps(inspect_rom(args.rom.read_bytes()), indent=2))
    elif args.cmd == "unpack":
        m = unpack_rom(args.rom, args.out_dir)
        print(f"[+] Unpacked {args.rom} -> {args.out_dir} (SHA-256={m['source_sha256']})")
    elif args.cmd == "repack":
        s = repack_rom(args.unpacked_dir, args.out_rom)
        print(json.dumps(s, indent=2))
    elif args.cmd == "build-ofc-bank1":
        bm = build_ofc_bank1(args.rom, args.out, args.cave_payload)
        print(json.dumps(bm["invariants"], indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
