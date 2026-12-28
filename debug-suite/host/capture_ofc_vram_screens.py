#!/usr/bin/env python3
"""
capture_ofc_vram_screens.py -- Repeatable bare-metal Open Firmware VRAM
screen-capture & BootROM Easter-egg renderer for OFC-Link (UDP :4242).

Pure-stdlib Python 3 (zero Pillow/NumPy dependencies). Works identically from
either the private workspace (`tools/capture_ofc_vram_screens.py`) or the
exported public tree (`debug-suite/host/capture_ofc_vram_screens.py`).

Captures exact 8bpp indexed PNGs (with matching PLTE) directly from the live
target framebuffer while avoiding the four PowerMac11,2 5.2.7f1 VRAM gotchas:
  1. `_ob_fbok` gate: pause with `1 to _ob_pause 1 to _ob_fbok` (never 0!).
  2. FirmWorks interactive `" "` space-delimited ASCII string literals (`-13`).
  3. Hardware row pitch (`screen-width`, 0x600 = 1536 B on GeForce 6600) vs
     visible width (`_ob_w`, 0x500 = 1280 px) to eliminate diagonal shearing.
  4. Exact `OFC-BIOS v2.2.0` `_ob_p0/_ob_p1/_ob_p2` 8bpp CLUT (`0xE0..0xEF`)
     plus Apple Open Firmware console defaults (`0x00`, `0x0F`).

Safety invariant (AGENTS.md Rule #7): creates `live_session/hud_pause.lock`
before accessing UDP :4242 and always removes it in a `finally:` block.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent if SCRIPT_DIR.name == "tools" else SCRIPT_DIR.parent.parent

# Exact OFC-BIOS v2.2.0 8bpp CLUT (`captures/ofc_bios_v2_build/ofc_bios_v2.fth:96-100`).
OFC_BIOS_CLUT: Dict[int, Tuple[int, int, int]] = {
    0x00: (0x00, 0x00, 0x00),  # Apple OF console black
    0x0F: (0xE8, 0xE8, 0xE8),  # Apple OF console white
    0xE0: (0x09, 0x0D, 0x16),  # bg / shadow
    0xE1: (0x11, 0x18, 0x27),  # card fill
    0xE2: (0x1B, 0x26, 0x3B),  # alt panel / header
    0xE3: (0x0E, 0x3A, 0x5D),  # active highlight
    0xE4: (0x2A, 0x3B, 0x54),  # border
    0xE5: (0x00, 0xE5, 0xFF),  # cyan accent
    0xE6: (0x10, 0xE8, 0x78),  # green OK
    0xE7: (0xFF, 0xB0, 0x20),  # amber warn
    0xE8: (0xFF, 0x38, 0x60),  # red alert
    0xE9: (0xF1, 0xF5, 0xF9),  # crisp white text
    0xEA: (0x8B, 0x9B, 0xB4),  # muted text
    0xEB: (0x1E, 0x29, 0x3B),  # bar track
    0xEC: (0xA8, 0x55, 0xF7),  # purple accent
    0xED: (0x0B, 0x12, 0x20),  # deep dark slate
    0xEE: (0x1E, 0x3A, 0x5F),  # steel blue border
    0xEF: (0x38, 0xBD, 0xF8),  # sky blue accent
}

# Verified PowerMac11,2 (Open Firmware 5.2.7f1) Easter eggs & diagnostic hooks.
EASTER_EGG_SPECS: List[Tuple[str, str, str]] = [
    ("about", "0xFF8985A0", "about\\serverside.of build banner"),
    ("smu-reduce-power", "0xFF99DFF8", "orphaned 1.25 GHz OF power-tune routine"),
    ("nt-hack?", "0xFF855438", "legacy Windows NT / ARC toggle"),
    ("check-calibration", "0xFF9A08E8", "checks ignore-calibration-check NVRAM"),
    ("dumpster", "0xFFF0B668", "### Dumpster ### bare-metal POST monitor"),
    ("jc150", "Board ROM", "JC150 AirPort-slot BootROM override bus"),
    ("chord", "0xFF860CC0", "Ctrl+Cmd+Opt+O+F USB HID entry chord"),
]


def build_palette_bytes(clut: Optional[Dict[int, Tuple[int, int, int]]] = None) -> bytes:
    """Build a 256-entry RGB PLTE buffer (768 bytes) matching firmware indices."""
    lut = clut or OFC_BIOS_CLUT
    pal = bytearray(256 * 3)
    # Grayscale ramp fallback for unmapped indices so console glyphs stay legible.
    for i in range(256):
        pal[i * 3 : i * 3 + 3] = bytes((i, i, i))
    for idx, (r, g, b) in lut.items():
        if 0 <= idx <= 255:
            pal[idx * 3 : idx * 3 + 3] = bytes((r, g, b))
    return bytes(pal)


def sanitize_forth_str(text: str) -> str:
    """
    Convert arbitrary text into a FirmWorks interactive `" <ascii>"` literal.
    Interactive FirmWorks requires a space after `"`, rejects non-ASCII bytes,
    and breaks on literal double-quotes inside the string.
    """
    ascii_chars: List[str] = []
    for ch in text:
        if ch == '"':
            ascii_chars.append("'")
        elif ch in ("\r", "\n", "\t"):
            ascii_chars.append(" ")
        elif 0x20 <= ord(ch) <= 0x7E:
            ascii_chars.append(ch)
        else:
            ascii_chars.append("?")
    clean = "".join(ascii_chars).rstrip()
    return f'" {clean}"'


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def encode_indexed_png(
    fb_bytes: bytes,
    width: int,
    height: int,
    stride: int,
    clut: Optional[Dict[int, Tuple[int, int, int]]] = None,
) -> bytes:
    """
    Slice visible `width` bytes per scanline from a `stride`-byte hardware
    framebuffer and encode as a lossless 8bpp indexed PNG with embedded PLTE.
    """
    if width <= 0 or height <= 0 or stride < width:
        raise ValueError(f"Invalid geometry width={width} height={height} stride={stride}")
    needed = (height - 1) * stride + width
    if len(fb_bytes) < needed:
        raise ValueError(f"Framebuffer too small: got {len(fb_bytes)} B, need >= {needed} B")

    raw = bytearray((width + 1) * height)
    dst = 0
    for y in range(height):
        src = y * stride
        raw[dst] = 0  # filter type 0 (None)
        raw[dst + 1 : dst + 1 + width] = fb_bytes[src : src + width]
        dst += width + 1

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    plte = build_palette_bytes(clut)
    idat = zlib.compress(bytes(raw), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"PLTE", plte)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def load_ofc_link_client():
    """Dynamically import OFCLinkClient from workspace or exported repo layout."""
    candidates = [
        REPO_ROOT / "live_session",
        REPO_ROOT / "mission-control",
        SCRIPT_DIR.parent / "mission-control",
    ]
    for cand in candidates:
        if (cand / "ofc_link.py").is_file() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
    try:
        from ofc_link import OFCLinkClient  # type: ignore
        return OFCLinkClient
    except ImportError as exc:
        raise RuntimeError(
            "Unable to import OFCLinkClient from live_session/ofc_link.py or "
            f"mission-control/ofc_link.py ({exc})"
        ) from exc


def parse_hex_int(text: str) -> int:
    """Parse the first hex integer token returned by Open Firmware `.` / `u.`."""
    for tok in text.replace("\r", " ").replace("\n", " ").split():
        cleaned = tok.strip("()[]")
        if cleaned.startswith(("0x", "0X")):
            cleaned = cleaned[2:]
        if cleaned and all(c in "0123456789abcdefABCDEF" for c in cleaned):
            return int(cleaned, 16)
    raise ValueError(f"Could not parse hex integer from OF output: {text!r}")


def query_fb_geometry(client) -> Tuple[int, int, int, int]:
    """Query live (fb_addr, width, height, stride) from Open Firmware."""
    _, fb_out = client.eval_forth("hex frame-buffer-adr .")
    fb_addr = parse_hex_int(fb_out)

    _, sw_out = client.eval_forth("hex screen-width .")
    stride = parse_hex_int(sw_out)

    width = 0
    height = 0
    rc_w, w_out = client.eval_forth("hex _ob_w .")
    rc_h, h_out = client.eval_forth("hex _ob_h .")
    if rc_w == 0 and rc_h == 0:
        try:
            width = parse_hex_int(w_out)
            height = parse_hex_int(h_out)
        except ValueError:
            width = height = 0

    if width <= 0 or height <= 0:
        rc_d, d_out = client.eval_forth('hex " dimensions" stdout @ $call-method . .')
        if rc_d == 0:
            toks = [t for t in d_out.split() if all(c in "0123456789abcdefABCDEF" for c in t)]
            if len(toks) >= 2:
                # Top-of-stack prints height first, then width on `dimensions . .`.
                height = int(toks[0], 16)
                width = int(toks[1], 16)

    if width <= 0 or height <= 0:
        width, height = min(stride, 1280), 800
    if stride < width:
        stride = width
    return fb_addr, width, height, stride


def _draw_line_cmd(text: str, x: int, y: int, fg: int, bg: int) -> str:
    return f"{sanitize_forth_str(text)} {x:x} {y:x} {fg:x} {bg:x} _str"


def _draw_frame_header(client, title: str, subtitle: str, width: int, height: int) -> None:
    # Fill full background (0xE0), top bar (0xE2), border (0xE4), main card (0xE1).
    cmds = [
        f"hex e0 0 0 {width:x} {height:x} _rect",
        f"hex e2 0 0 {width:x} 38 _rect",
        f"hex e5 0 38 {width:x} 2 _rect",
        _draw_line_cmd(title, 24, 10, 0xE5, 0xE2),
        _draw_line_cmd(subtitle, 24, 30, 0xEA, 0xE2),
        f"hex e1 e4 18 4c {width - 48:x} {height - 88:x} _card",
        _draw_line_cmd(
            "Captured live over OFC-Link UDP :4242 | Exact _ob_p0/_ob_p1/_ob_p2 8bpp CLUT",
            24,
            height - 28,
            0xEA,
            0xE0,
        ),
    ]
    for cmd in cmds:
        client.eval_forth(cmd, silent=True)


def render_kudos_screen(client, width: int, height: int) -> None:
    _draw_frame_header(
        client,
        "OFC :: Apple BootROM 5.2.7f1 Hidden Engineering Credits (: kudos @ 0xFF9BC4E8)",
        "PowerMac11,2 Bare-Metal Open Firmware VRAM Capture",
        width,
        height,
    )
    rc, raw_kudos = client.eval_forth("kudos", silent=False)
    lines = [ln.rstrip() for ln in raw_kudos.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    if rc != 0 or not any(ln.strip() for ln in lines):
        lines = [
            "kudos unavailable on this target firmware.",
            f"(eval_forth catch=0x{rc:x})",
        ]
    y = 96
    for ln in lines:
        if y > height - 72:
            break
        fg = 0xE7 if ln.endswith(":") else (0xE9 if ln.strip() else 0xEA)
        client.eval_forth(f"hex {_draw_line_cmd(ln, 48, y, fg, 0xE1)}", silent=True)
        y += 22


def render_easter_eggs_screen(client, width: int, height: int) -> None:
    _draw_frame_header(
        client,
        "OFC :: Open Firmware 5.2.7f1 Hidden Words, Diagnostics & Hardware Hooks",
        "Live (see) Decompilations & Verified BootROM / Board Discoveries",
        width,
        height,
    )
    y = 92
    for word, addr, note in EASTER_EGG_SPECS:
        if y > height - 96:
            break
        hdr = f"[{word}] ({addr}) -- {note}"
        client.eval_forth(f"hex {_draw_line_cmd(hdr, 44, y, 0xE5, 0xE1)}", silent=True)
        y += 20
        if word in ("about", "smu-reduce-power", "nt-hack?", "check-calibration"):
            rc, see_out = client.eval_forth(f"see {word}", silent=False)
            snippet_lines = [
                ln.strip()
                for ln in see_out.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                if ln.strip()
            ][:3]
            if rc != 0 or not snippet_lines:
                snippet_lines = [f"(word not present or catch=0x{rc:x})"]
            for sl in snippet_lines:
                if y > height - 72:
                    break
                client.eval_forth(f"hex {_draw_line_cmd('  ' + sl[:140], 44, y, 0xE9, 0xE1)}", silent=True)
                y += 17
        else:
            client.eval_forth(f"hex {_draw_line_cmd('  Reference: ' + note, 44, y, 0xE6, 0xE1)}", silent=True)
            y += 18
        y += 12


def capture_to_png(client, out_path: Path) -> Tuple[int, int, int, int]:
    fb_addr, width, height, stride = query_fb_geometry(client)
    total_len = (height - 1) * stride + width
    print(f"[*] Reading VRAM @ 0x{fb_addr:08X} ({width}x{height}, stride={stride} B, {total_len:,} B)...")
    fb_bytes = client.read_range(fb_addr, total_len, label="VRAM")
    png_bytes = encode_indexed_png(fb_bytes, width, height, stride)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png_bytes)
    print(f"[+] Wrote {out_path} ({len(png_bytes):,} B, 8bpp indexed PNG)")
    return fb_addr, width, height, stride


def run_live(args: argparse.Namespace) -> int:
    OFCLinkClient = load_ofc_link_client()
    lock_dir = REPO_ROOT / "live_session"
    lock_path = lock_dir / "hud_pause.lock"
    created_lock = False

    client = OFCLinkClient(args.host, port=args.port, timeout=args.timeout)
    prev_pause: Optional[int] = None
    try:
        if lock_dir.is_dir() and not lock_path.exists():
            lock_path.write_text("capture_ofc_vram_screens\n", encoding="ascii")
            created_lock = True

        here_v, depth_v = client.ping()
        print(f"[+] Connected to OFC-Link {args.host}:{args.port} (HERE=0x{here_v:08X}, depth={depth_v})")

        fb_addr, width, height, stride = query_fb_geometry(client)
        print(f"[*] Target framebuffer: 0x{fb_addr:08X}, {width}x{height}, stride={stride} B")

        modes = ["kudos", "easter-eggs"] if args.mode == "all" else [args.mode]
        needs_ui_pause = any(m != "raw" for m in modes)
        if needs_ui_pause:
            rc_p, p_out = client.eval_forth("hex _ob_pause .")
            if rc_p == 0:
                try:
                    prev_pause = parse_hex_int(p_out)
                except ValueError:
                    prev_pause = 0
            # Keep _ob_fbok=1 so _rect/_card/_str keep drawing while BIOS loop pauses!
            client.eval_forth("1 to _ob_pause 1 to _ob_fbok", silent=True)

        out_dir = Path(args.out_dir)
        for mode in modes:
            if mode == "raw":
                capture_to_png(client, out_dir / "raw_vram_capture.png")
            elif mode == "kudos":
                render_kudos_screen(client, width, height)
                capture_to_png(client, out_dir / "13_ofc_quad_527f1_bootrom_kudos_vram.png")
            elif mode == "easter-eggs":
                render_easter_eggs_screen(client, width, height)
                capture_to_png(client, out_dir / "14_ofc_quad_527f1_hidden_easter_eggs_vram.png")
        return 0
    finally:
        if prev_pause is not None:
            try:
                client.eval_forth(
                    "_ob_draw_bg _ob_draw_hdr _b2_draw_right _ob_draw_ftr "
                    f"{prev_pause:x} to _ob_pause",
                    silent=True,
                )
            except Exception:
                pass
        try:
            client.close()
        except Exception:
            pass
        if created_lock:
            try:
                lock_path.unlink()
            except OSError:
                pass


def run_selftest() -> int:
    # 1. Verify CLUT palette bytes and firmware indices.
    pal = build_palette_bytes()
    assert len(pal) == 768, f"Expected 768-byte PLTE, got {len(pal)}"
    assert pal[0xE0 * 3 : 0xE0 * 3 + 3] == bytes((0x09, 0x0D, 0x16))
    assert pal[0xE5 * 3 : 0xE5 * 3 + 3] == bytes((0x00, 0xE5, 0xFF))
    assert pal[0xE9 * 3 : 0xE9 * 3 + 3] == bytes((0xF1, 0xF5, 0xF9))

    # 2. Verify FirmWorks interactive quote sanitizer.
    s1 = sanitize_forth_str('Hello "world"\u2014test\nline2')
    assert s1.startswith('" ') and s1.endswith('"'), f"Missing leading space: {s1!r}"
    assert '"' not in s1[2:-1], f"Unescaped quote inside literal: {s1!r}"
    s1.encode("ascii")  # Must be strict 7-bit ASCII.

    # 3. Verify stride vs visible width slicing (no diagonal shear) and PNG chunks.
    width, height, stride = 8, 4, 12
    fb = bytearray(stride * height)
    for y in range(height):
        for x in range(width):
            fb[y * stride + x] = 0xE9 if x == 0 else 0xE1
        for x in range(width, stride):
            fb[y * stride + x] = 0xE8  # padding bytes must be sliced off
    png = encode_indexed_png(bytes(fb), width, height, stride)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    pos = 8
    chunks = {}
    while pos < len(png):
        length = struct.unpack(">I", png[pos : pos + 4])[0]
        ctype = png[pos + 4 : pos + 8]
        cdata = png[pos + 8 : pos + 8 + length]
        chunks[ctype] = cdata
        pos += 12 + length
    for required in (b"IHDR", b"PLTE", b"IDAT", b"IEND"):
        assert required in chunks, f"Missing PNG chunk {required!r}"
    raw_scan = zlib.decompress(chunks[b"IDAT"])
    assert len(raw_scan) == (width + 1) * height
    for y in range(height):
        row = raw_scan[y * (width + 1) : (y + 1) * (width + 1)]
        assert row[0] == 0
        assert row[1] == 0xE9
        assert all(px == 0xE1 for px in row[2:])

    # 4. Verify hex parser and temp file write.
    assert parse_hex_int("90020000  ok") == 0x90020000
    assert parse_hex_int("0x600") == 0x600
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "test.png"
        out.write_bytes(png)
        assert out.stat().st_size == len(png)

    # 5. Verify OFCLinkClient import resolves cleanly.
    cls = load_ofc_link_client()
    assert hasattr(cls, "eval_forth") and hasattr(cls, "read_range")

    print("SELFTEST PASS: capture_ofc_vram_screens.py (CLUT, quote sanitizer, stride PNG, hex parser, OFCLinkClient)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Bare-metal Open Firmware VRAM screen-capture tool (OFC-Link UDP :4242)")
    ap.add_argument("--host", default="192.168.10.200", help="Target IP running ofc-serve")
    ap.add_argument("--port", type=int, default=4242, help="OFC-Link UDP port (default 4242)")
    ap.add_argument("--timeout", type=float, default=4.0, help="UDP socket timeout seconds")
    ap.add_argument(
        "--mode",
        choices=("raw", "kudos", "easter-eggs", "all"),
        default="raw",
        help="Capture mode (default: raw)",
    )
    ap.add_argument(
        "--out-dir",
        default=str(REPO_ROOT / "captures" / "release_screenshots"),
        help="Output directory for captured PNGs",
    )
    ap.add_argument("--selftest", action="store_true", help="Run offline unit tests without contacting hardware")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()
    return run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
