#!/usr/bin/env python3
"""
ofc_coredump_browser.py

Task 57A: OFC-Link `"OFCV"` Coredump Vault Browser & Symbolicator.
Supports:
  - Offline `.vault` inspection (`--vault <path>`)
  - Live OFC-Link UDP `:4242` queries (`--live-list`, `--live-inspect <slot>`, `--live-download <slot>`)
  - Optional dark-mode local HTTP viewer (`127.0.0.1:4250`, `--serve`)
  - Automatic symbolication of `SRR0`, `LR`, and stack addresses against repo
    symbol tables (`quad_of_symbols.sym`), with graceful fallback
  - `--selftest`: builds a synthetic `"OFCV"` vault containing a realistic
    `PPC970MP` `DSI 0x300` + `AAPL,OSXPanic` + SMU `"RONH"` `96 B` ring record,
    verifies CRC-32, parse, symbolication, HTML rendering, and writes
    `captures/ofc_bios_v2_build/coredump_browser_selftest.json`.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import html
import http.server
import json
import socket
import struct
import sys
import tempfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SYM_PATH = REPO_ROOT / "captures" / "g5_quad_11_2_20261220_033717" / "quad_of_symbols.sym"
SELFTEST_JSON = REPO_ROOT / "captures" / "ofc_bios_v2_build" / "coredump_browser_selftest.json"

OFCV_MAGIC = b"OFCV"
HDR_SIZE = 65536
SLOT_SIZE = 65536  # Compact slot size for selftest; live vaults use ~2 MB slots


class SymbolTable:
    """Fast binary-search symbolicator for `quad_of_symbols.sym` (graceful if missing)."""

    def __init__(self, sym_path: Optional[Path] = DEFAULT_SYM_PATH) -> None:
        self.addrs: List[int] = []
        self.names: List[str] = []
        self.source = ""
        if sym_path and sym_path.exists():
            self.source = str(sym_path.name)
            pairs: List[Tuple[int, str]] = []
            for line in sym_path.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split()
                if len(parts) >= 2:
                    try:
                        addr = int(parts[1], 16) if parts[1].startswith("0x") else int(parts[0], 16)
                        name = parts[0] if parts[1].startswith("0x") else parts[1]
                        pairs.append((addr, name))
                    except ValueError:
                        continue
            pairs.sort(key=lambda x: x[0])
            self.addrs = [p[0] for p in pairs]
            self.names = [p[1] for p in pairs]

    def resolve(self, addr: int) -> str:
        if not self.addrs:
            return f"0x{addr:08x} (no symtab)"
        idx = bisect.bisect_right(self.addrs, addr) - 1
        if 0 <= idx < len(self.addrs):
            delta = addr - self.addrs[idx]
            if delta <= 0x2000:
                return f"{self.names[idx]}+0x{delta:x} (0x{addr:08x})"
        return f"0x{addr:08x}"


def build_synthetic_vault(symtab: SymbolTable, slot_size: int = SLOT_SIZE) -> bytes:
    """Create a valid `"OFCV"` vault with 1 realistic PPC970MP DSI 0x300 + AAPL,OSXPanic + RONH ring slot."""
    num_slots = 4
    srr0 = symtab.addrs[len(symtab.addrs) // 3] + 0x14 if symtab.addrs else 0xFF997568
    lr = symtab.addrs[len(symtab.addrs) // 4] + 0x08 if symtab.addrs else 0xFF9975D8

    panic_text = b"panic(cpu 0 caller 0x000b6a50): DSI 0x300 DAR=0xF9000000 on PowerMac11,2\n"
    ronh_ring = bytes.fromhex(
        "a2a4b080b280a6b3bfb4b5bfb6b7b8b9baa2a4b080b280a6b000b2000051b000"
        "b200b010b2108390609170b020b2207374b030b2307692b040b240936162b050"
        "b2506364b060b2606566b070b2706794959697a1b1b2b3bfb4b5bfb6b7b8b9ba"
    )
    # Slot payload layout: magic(4) ver(4) vec(4) srr0(4) srr1(4) lr(4) dar(4) dsisr(4)
    #                      stack_count(4) panic_len(4) ronh_len(4) + stack[] + panic + ronh
    stack = [lr, srr0 - 0x40, 0xFF845818, 0xFF9975D8]
    body = bytearray()
    body += struct.pack(
        ">4sIIIIIIIIII",
        b"OFCD", 1, 0x300, srr0, 0x00003030, lr, 0xF9000000, 0x40000000,
        len(stack), len(panic_text), len(ronh_ring),
    )
    for sp in stack:
        body += struct.pack(">I", sp)
    body += panic_text
    body += ronh_ring
    slot_crc = zlib.crc32(body) & 0xFFFFFFFF

    slot0 = bytearray(slot_size)
    slot0[:len(body)] = body

    nonce = 0x4F464332
    hdr = bytearray(HDR_SIZE)
    struct.pack_into(">4sIIIII", hdr, 0, OFCV_MAGIC, 1, num_slots, slot_size, nonce, 1)
    # Directory entry 0 at offset 0x40: used(4), slot_off(4), body_len(4), slot_crc32(4), vec(4), ts(4)
    struct.pack_into(">IIIIII", hdr, 0x40, 1, HDR_SIZE, len(body), slot_crc, 0x300, 1766320000)
    hdr_crc = zlib.crc32(hdr[:0x200]) & 0xFFFFFFFF
    struct.pack_into(">I", hdr, 0x18, hdr_crc)

    vault = bytearray(HDR_SIZE + num_slots * slot_size)
    vault[:HDR_SIZE] = hdr
    vault[HDR_SIZE:HDR_SIZE + slot_size] = slot0
    return bytes(vault)


def parse_vault_bytes(data: bytes, symtab: SymbolTable) -> Dict[str, Any]:
    if len(data) < HDR_SIZE:
        raise ValueError(f"Vault too small: {len(data)} B < {HDR_SIZE} B")
    magic, ver, num_slots, slot_size, nonce, used_count = struct.unpack_from(">4sIIIII", data, 0)
    if magic != OFCV_MAGIC:
        raise ValueError(f"Bad OFCV magic: {magic!r}")
    hdr_crc_stored = struct.unpack_from(">I", data, 0x18)[0]
    hdr_copy = bytearray(data[:0x200])
    struct.pack_into(">I", hdr_copy, 0x18, 0)
    hdr_crc_calc = zlib.crc32(hdr_copy) & 0xFFFFFFFF

    slots: List[Dict[str, Any]] = []
    for i in range(num_slots):
        doff = 0x40 + i * 24
        if doff + 24 > HDR_SIZE:
            break
        used, soff, blen, scrc_stored, vec, ts = struct.unpack_from(">IIIIII", data, doff)
        if not used:
            continue
        raw_body = data[soff:soff + blen]
        scrc_calc = zlib.crc32(raw_body) & 0xFFFFFFFF
        entry: Dict[str, Any] = {
            "slot": i,
            "vector": f"0x{vec:x}",
            "timestamp": ts,
            "body_bytes": blen,
            "crc32_stored": f"0x{scrc_stored:08x}",
            "crc32_calc": f"0x{scrc_calc:08x}",
            "crc32_ok": (scrc_stored == scrc_calc),
        }
        if len(raw_body) >= 44 and raw_body[:4] == b"OFCD":
            _, dv, dvec, srr0, srr1, lr, dar, dsisr, nstk, plen, rlen = struct.unpack_from(">4sIIIIIIIIII", raw_body, 0)
            pos = 44
            if pos + nstk * 4 + plen + rlen > len(raw_body):
                entry["truncated"] = True
                slots.append(entry)
                continue
            stk_addrs = [struct.unpack_from(">I", raw_body, pos + k * 4)[0] for k in range(nstk)]
            pos += nstk * 4
            panic_str = raw_body[pos:pos + plen].decode("utf-8", errors="replace").strip()
            pos += plen
            ronh_hex = raw_body[pos:pos + rlen].hex()
            entry.update({
                "srr0": f"0x{srr0:08x}",
                "srr0_sym": symtab.resolve(srr0),
                "srr1": f"0x{srr1:08x}",
                "lr": f"0x{lr:08x}",
                "lr_sym": symtab.resolve(lr),
                "dar": f"0x{dar:08x}",
                "dsisr": f"0x{dsisr:08x}",
                "stack_syms": [symtab.resolve(a) for a in stk_addrs],
                "panic_text": panic_str,
                "ronh_ring_bytes": rlen,
                "ronh_ring_hex": ronh_hex,
            })
        elif soff + blen > len(data):
            entry["truncated"] = True
        slots.append(entry)

    return {
        "magic": magic.decode("ascii"),
        "version": ver,
        "num_slots": num_slots,
        "slot_size": slot_size,
        "nonce": f"0x{nonce:08x}",
        "used_count": used_count,
        "hdr_crc32_stored": f"0x{hdr_crc_stored:08x}",
        "hdr_crc32_calc": f"0x{hdr_crc_calc:08x}",
        "hdr_crc32_ok": (hdr_crc_stored == hdr_crc_calc),
        "symtab_source": symtab.source,
        "symtab_entries": len(symtab.addrs),
        "slots": slots,
    }


def render_html(parsed: Dict[str, Any]) -> str:
    rows = []
    for s in parsed.get("slots", []):
        stk = "<br>".join(html.escape(x) for x in s.get("stack_syms", []))
        rows.append(
            f"<div class='card'><h3>Slot {s['slot']} — Vector {html.escape(s['vector'])} "
            f"(CRC32 {'OK' if s['crc32_ok'] else 'ERR'})</h3>"
            f"<p><b>SRR0:</b> <code>{html.escape(s.get('srr0_sym',''))}</code><br>"
            f"<b>LR:</b> <code>{html.escape(s.get('lr_sym',''))}</code><br>"
            f"<b>DAR/DSISR:</b> <code>{html.escape(s.get('dar',''))} / {html.escape(s.get('dsisr',''))}</code></p>"
            f"<pre>{html.escape(s.get('panic_text',''))}</pre>"
            f"<p><b>Stack:</b><br><code>{stk}</code></p>"
            f"<p><b>SMU RONH Ring:</b> {s.get('ronh_ring_bytes',0)} B</p></div>"
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>OFC-BIOS v2.0 Coredump Vault Browser</title>"
        "<style>body{background:#0f111a;color:#e0e6f0;font-family:monospace;padding:24px;}"
        ".card{background:#1a1e2e;border:1px solid #303952;border-radius:8px;padding:16px;margin:12px 0;}"
        "h1{color:#7aa2f7;}h3{color:#9ece6a;margin-top:0;}pre{background:#121520;padding:10px;border-radius:4px;}</style>"
        f"</head><body><h1>OFC-BIOS v2.0 OFCV Coredump Vault Browser</h1>"
        f"<p>Nonce: <code>{html.escape(parsed['nonce'])}</code> | Header CRC32: {'OK' if parsed['hdr_crc32_ok'] else 'ERR'} | "
        f"Slots: {len(parsed['slots'])}/{parsed['num_slots']} | Symtab: {html.escape(parsed['symtab_source'])}</p>"
        + "".join(rows)
        + "</body></html>"
    )


def serve_http(parsed: Dict[str, Any], host: str = "127.0.0.1", port: int = 4250) -> None:
    page = render_html(parsed).encode("utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/json":
                body = json.dumps(parsed, indent=2).encode("utf-8")
                ctype = "application/json"
            else:
                body = page
                ctype = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    httpd = http.server.HTTPServer((host, port), Handler)
    print(f"[OK] Serving OFCV Coredump Browser at http://{host}:{port}/")
    httpd.serve_forever()


def live_udp_eval(host: str, port: int, cmd: str, timeout: float = 2.0) -> str:
    """Minimal OFC-Link UDP :4242 eval helper (used only with --live-*)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto((cmd + "\r").encode("ascii"), (host, port))
        data, _ = sock.recvfrom(65535)
        return data.decode("latin1", errors="replace")
    finally:
        sock.close()


def build_multi_slot_vault(
    symtab: SymbolTable,
    num_slots: int = 8,
    slot_size: int = SLOT_SIZE,
    valid_slots: Tuple[int, ...] = (0, 2, 4, 6),
    corrupt_slots: Tuple[int, ...] = (1, 5),
) -> bytes:
    """Create an 8-slot OFCV vault with mixed valid/corrupt CRCs and empty slots."""
    hdr = bytearray(HDR_SIZE)
    vault = bytearray(HDR_SIZE + num_slots * slot_size)
    used_total = 0
    for idx in range(num_slots):
        if idx not in valid_slots and idx not in corrupt_slots:
            continue
        used_total += 1
        vec = 0x300 + idx * 0x100
        panic_text = f"panic(cpu {idx % 4}): test slot {idx}\n".encode("ascii")
        ronh = bytes([idx & 0xFF]) * 96
        srr0 = symtab.addrs[10 + idx] + 4 if len(symtab.addrs) > 20 else 0xFF997568
        lr = symtab.addrs[5 + idx] + 8 if len(symtab.addrs) > 20 else 0xFF9975D8
        body = bytearray(
            struct.pack(
                ">4sIIIIIIIIII",
                b"OFCD", 1, vec, srr0, 0x3030, lr, 0xF9000000, 0x40000000,
                1, len(panic_text), len(ronh),
            )
        )
        body += struct.pack(">I", lr) + panic_text + ronh
        crc = zlib.crc32(body) & 0xFFFFFFFF
        if idx in corrupt_slots:
            crc ^= 0xDEADBEEF
        soff = HDR_SIZE + idx * slot_size
        vault[soff:soff + len(body)] = body
        struct.pack_into(">IIIIII", hdr, 0x40 + idx * 24, 1, soff, len(body), crc, vec, 1766320000 + idx)

    struct.pack_into(">4sIIIII", hdr, 0, OFCV_MAGIC, 1, num_slots, slot_size, 0x4F464332, used_total)
    hdr_crc = zlib.crc32(hdr[:0x200]) & 0xFFFFFFFF
    struct.pack_into(">I", hdr, 0x18, hdr_crc)
    vault[:HDR_SIZE] = hdr
    return bytes(vault)


def run_extended_unit_tests(symtab: SymbolTable) -> Dict[str, Any]:
    # 1. 8-slot vault with mixed valid/corrupt CRC and unused slots
    mv = build_multi_slot_vault(symtab)
    mp = parse_vault_bytes(mv, symtab)
    assert mp["hdr_crc32_ok"] and mp["num_slots"] == 8 and len(mp["slots"]) == 6
    by_slot = {s["slot"]: s for s in mp["slots"]}
    for s in (0, 2, 4, 6):
        assert by_slot[s]["crc32_ok"] is True, f"slot {s} expected valid CRC"
    for s in (1, 5):
        assert by_slot[s]["crc32_ok"] is False, f"slot {s} expected corrupt CRC"
    assert 3 not in by_slot and 7 not in by_slot

    # 2. Truncated tail (cut off middle of slot 6 payload)
    trunc = mv[:HDR_SIZE + 6 * SLOT_SIZE + 50]
    tp = parse_vault_bytes(trunc, symtab)
    t_by_slot = {s["slot"]: s for s in tp["slots"]}
    assert t_by_slot[6]["crc32_ok"] is False and t_by_slot[6].get("truncated") is True

    # 3. Empty 8-slot vault
    ev = build_multi_slot_vault(symtab, valid_slots=(), corrupt_slots=())
    ep = parse_vault_bytes(ev, symtab)
    assert ep["hdr_crc32_ok"] and ep["used_count"] == 0 and len(ep["slots"]) == 0

    # 4. Too-small buffer & bad magic
    too_small_ok = False
    try:
        parse_vault_bytes(b"OFCV" * 4, symtab)
    except ValueError:
        too_small_ok = True
    assert too_small_ok, "expected ValueError for truncated header"

    bad_magic_ok = False
    try:
        parse_vault_bytes(b"XXXX" + b"\x00" * (HDR_SIZE - 4), symtab)
    except ValueError:
        bad_magic_ok = True
    assert bad_magic_ok, "expected ValueError for bad magic"

    return {
        "multi_slot_8_mixed_crc_ok": True,
        "truncated_tail_handled_ok": True,
        "empty_vault_ok": True,
        "too_small_header_rejected": too_small_ok,
        "bad_magic_rejected": bad_magic_ok,
    }


def run_selftest() -> int:
    symtab = SymbolTable(DEFAULT_SYM_PATH)
    vbytes = build_synthetic_vault(symtab)
    with tempfile.TemporaryDirectory(prefix="ofcv_test_") as td:
        vp = Path(td) / "ofc_dumps.vault"
        vp.write_bytes(vbytes)
        parsed = parse_vault_bytes(vp.read_bytes(), symtab)
    page = render_html(parsed)
    unit_tests = run_extended_unit_tests(symtab)

    assert parsed["magic"] == "OFCV", "bad magic"
    assert parsed["hdr_crc32_ok"], "header crc mismatch"
    assert len(parsed["slots"]) == 1, f"expected 1 slot, got {len(parsed['slots'])}"
    s0 = parsed["slots"][0]
    assert s0["crc32_ok"], "slot crc mismatch"
    assert s0["vector"] == "0x300", "bad vector"
    assert s0["ronh_ring_bytes"] == 96, "bad RONH ring size"
    assert "AAPL" in s0["panic_text"] or "DSI 0x300" in s0["panic_text"], "missing panic text"
    assert "<h1>OFC-BIOS v2.0 OFCV Coredump Vault Browser</h1>" in page, "HTML render failed"

    out = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "selftest": "PASS",
        "vault_bytes": len(vbytes),
        "vault_sha256": hashlib.sha256(vbytes).hexdigest(),
        "parsed": parsed,
        "extended_unit_tests": unit_tests,
        "html_bytes": len(page.encode("utf-8")),
    }
    SELFTEST_JSON.parent.mkdir(parents=True, exist_ok=True)
    SELFTEST_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        f"[PASS] selftest OK: OFCV ({len(vbytes):,} B), hdr_crc=OK, slot0 CRC32=OK, "
        f"srr0={s0['srr0_sym']}, RONH={s0['ronh_ring_bytes']}B, symtab={len(symtab.addrs)} syms, "
        f"ext_tests=5/5 PASS, HTML={len(page)}B -> {SELFTEST_JSON.name}."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="OFC-Link OFCV Coredump Vault Browser & Symbolicator.")
    parser.add_argument("--vault", type=Path, help="Offline .vault path")
    parser.add_argument("--sym", type=Path, default=DEFAULT_SYM_PATH)
    parser.add_argument("--serve", action="store_true", help="Serve dark-mode HTTP viewer on 127.0.0.1:4250")
    parser.add_argument("--port", type=int, default=4250)
    parser.add_argument("--live-host", default="192.168.10.200")
    parser.add_argument("--live-port", type=int, default=4242)
    parser.add_argument("--live-list", action="store_true")
    parser.add_argument("--live-inspect", type=int)
    parser.add_argument("--live-download", type=int)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()
    if args.live_list:
        print(live_udp_eval(args.live_host, args.live_port, "ofcv-list"))
        return 0
    if args.live_inspect is not None:
        print(live_udp_eval(args.live_host, args.live_port, f"{args.live_inspect} ofcv-read-hdr"))
        return 0
    if args.live_download is not None:
        print(live_udp_eval(args.live_host, args.live_port, f"{args.live_download} ofcv-dump-slot"))
        return 0
    if args.vault:
        symtab = SymbolTable(args.sym)
        parsed = parse_vault_bytes(args.vault.read_bytes(), symtab)
        if args.serve:
            serve_http(parsed, port=args.port)
        else:
            print(json.dumps(parsed, indent=2))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
