#!/usr/bin/env python3
"""IEEE-1275 32-bit Forth VM simulator & raw Ethernet/ARP/IPv4/UDP frame verifier.

Promoted and cleaned from archived OFC-Link packet verification harness.
Pure Python 3 stdlib; zero hardware side effects.
"""
from __future__ import annotations

import argparse
import json
import struct
from typing import Any, Dict, List, Optional, Tuple


def ipv4_checksum(hdr: bytes) -> int:
    """Compute RFC-791 one's-complement checksum (returns 0x0000 for valid completed header)."""
    if len(hdr) % 2 == 1:
        hdr = hdr + b"\x00"
    total = 0
    for i in range(0, len(hdr), 2):
        total += (hdr[i] << 8) | hdr[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def build_arp_request(
    src_mac: bytes,
    src_ip: Tuple[int, int, int, int],
    target_ip: Tuple[int, int, int, int],
) -> bytes:
    """Build a 60-byte padded Ethernet II ARP request frame."""
    if len(src_mac) != 6:
        raise ValueError("src_mac must be 6 bytes")
    eth = b"\xff\xff\xff\xff\xff\xff" + src_mac + struct.pack(">H", 0x0806)
    arp = struct.pack(
        ">HHBBH6s4s6s4s",
        1, 0x0800, 6, 4, 1,
        src_mac, bytes(src_ip), b"\x00" * 6, bytes(target_ip),
    )
    frame = eth + arp
    return frame.ljust(60, b"\x00")


def build_udp_ipv4_frame(
    dst_mac: bytes,
    src_mac: bytes,
    src_ip: Tuple[int, int, int, int],
    dst_ip: Tuple[int, int, int, int],
    src_port: int,
    dst_port: int,
    payload: bytes,
    ip_id: int = 0x1234,
) -> bytes:
    """Build a padded >=60-byte Ethernet II + IPv4 + UDP frame with valid IPv4 checksum."""
    if len(dst_mac) != 6 or len(src_mac) != 6:
        raise ValueError("MAC addresses must be 6 bytes")
    udp_len = 8 + len(payload)
    ip_len = 20 + udp_len
    ip_hdr = struct.pack(
        ">BBHHHBBH4s4s",
        0x45, 0, ip_len, ip_id, 0, 64, 17, 0, bytes(src_ip), bytes(dst_ip),
    )
    csum = ipv4_checksum(ip_hdr)
    ip_hdr = ip_hdr[:10] + struct.pack(">H", csum) + ip_hdr[12:]
    udp_hdr = struct.pack(">HHHH", src_port, dst_port, udp_len, 0)
    eth = dst_mac + src_mac + struct.pack(">H", 0x0800)
    frame = eth + ip_hdr + udp_hdr + payload
    return frame.ljust(60, b"\x00")


def verify_frame_invariants(frame: bytes) -> Dict[str, Any]:
    """Verify minimum Ethernet length (>=60 B) and IPv4 header checksum if EtherType 0x0800."""
    issues: List[str] = []
    if len(frame) < 60:
        issues.append(f"runt frame: {len(frame)} < 60 bytes")
    if len(frame) < 14:
        return {"ok": False, "len": len(frame), "ethertype": None, "issues": issues}
    ethertype = struct.unpack_from(">H", frame, 12)[0]
    ip_csum_sum: Optional[int] = None
    udp_ports: Optional[Tuple[int, int]] = None
    if ethertype == 0x0800 and len(frame) >= 34:
        ihl = (frame[14] & 0x0F) * 4
        if ihl < 20 or len(frame) < 14 + ihl:
            issues.append(f"invalid IPv4 IHL={ihl}")
        else:
            ip_csum_sum = ipv4_checksum(frame[14 : 14 + ihl])
            if ip_csum_sum != 0:
                issues.append(f"bad IPv4 checksum residual=0x{ip_csum_sum:04x}")
            proto = frame[14 + 9]
            if proto == 17 and len(frame) >= 14 + ihl + 8:
                udp_ports = struct.unpack_from(">HH", frame, 14 + ihl)
    return {
        "ok": len(issues) == 0,
        "len": len(frame),
        "ethertype": f"0x{ethertype:04x}",
        "ipv4_checksum_residual": None if ip_csum_sum is None else f"0x{ip_csum_sum:04x}",
        "udp_ports": udp_ports,
        "issues": issues,
    }


class MiniOFForthVM:
    """Compact 32-bit IEEE-1275 Forth VM for offline stack, memory, and control-flow checks."""

    def __init__(self, mem_size: int = 0x20000) -> None:
        self.mem = bytearray(mem_size)
        self.heap_ptr = 0x1000
        self.here = 0xFF9FB120
        self.d: List[int] = []
        self.r: List[int] = []
        self.base = 16
        self.words: Dict[str, Any] = {}
        self.values: Dict[str, int] = {}
        self.tx_frames: List[bytes] = []
        self.reboots = 0
        self.stdout = bytearray()
        self._install_prims()

    @staticmethod
    def u32(x: int) -> int:
        return x & 0xFFFFFFFF

    @staticmethod
    def s32(x: int) -> int:
        x &= 0xFFFFFFFF
        return x - 0x100000000 if x & 0x80000000 else x

    def _alloc(self, n: int) -> None:
        addr = self.heap_ptr
        self.heap_ptr = (self.heap_ptr + n + 7) & ~7
        if self.heap_ptr > len(self.mem):
            raise MemoryError("MiniOFForthVM heap exhausted")
        self.d.append(addr)

    def _install_prims(self) -> None:
        d, r = self.d, self.r
        self.words.update({
            "hex": lambda: setattr(self, "base", 16),
            "decimal": lambda: setattr(self, "base", 10),
            "dup": lambda: d.append(d[-1]),
            "?dup": lambda: d.append(d[-1]) if d[-1] != 0 else None,
            "drop": lambda: d.pop(),
            "2drop": lambda: (d.pop(), d.pop()),
            "swap": lambda: d.extend([d.pop(), d.pop()]),
            "over": lambda: d.append(d[-2]),
            "rot": lambda: d.append(d.pop(-3)),
            "nip": lambda: d.pop(-2),
            "2dup": lambda: d.extend([d[-2], d[-1]]),
            ">r": lambda: r.append(d.pop()),
            "r>": lambda: d.append(r.pop()),
            "r@": lambda: d.append(r[-1]),
            "+": lambda: d.append(self.u32(d.pop() + d.pop())),
            "-": lambda: (lambda b, a: d.append(self.u32(a - b)))(d.pop(), d.pop()),
            "*": lambda: d.append(self.u32(d.pop() * d.pop())),
            "1+": lambda: d.append(self.u32(d.pop() + 1)),
            "1-": lambda: d.append(self.u32(d.pop() - 1)),
            "and": lambda: d.append(d.pop() & d.pop()),
            "or": lambda: d.append(d.pop() | d.pop()),
            "xor": lambda: d.append(d.pop() ^ d.pop()),
            "invert": lambda: d.append(self.u32(~d.pop())),
            "lshift": lambda: (lambda n, x: d.append(self.u32(x << n)))(d.pop(), d.pop()),
            "rshift": lambda: (lambda n, x: d.append((x & 0xFFFFFFFF) >> n))(d.pop(), d.pop()),
            "=": lambda: d.append(0xFFFFFFFF if d.pop() == d.pop() else 0),
            "<>": lambda: d.append(0xFFFFFFFF if d.pop() != d.pop() else 0),
            "0=": lambda: d.append(0xFFFFFFFF if d.pop() == 0 else 0),
            "<": lambda: (lambda b, a: d.append(0xFFFFFFFF if self.s32(a) < self.s32(b) else 0))(d.pop(), d.pop()),
            ">": lambda: (lambda b, a: d.append(0xFFFFFFFF if self.s32(a) > self.s32(b) else 0))(d.pop(), d.pop()),
            "min": lambda: (lambda b, a: d.append(a if self.s32(a) < self.s32(b) else b))(d.pop(), d.pop()),
            "max": lambda: (lambda b, a: d.append(a if self.s32(a) > self.s32(b) else b))(d.pop(), d.pop()),
            "bounds": lambda: (lambda n, a: d.extend([self.u32(a + n), a]))(d.pop(), d.pop()),
            "c@": lambda: d.append(self.mem[d.pop()]),
            "c!": lambda: (lambda a, v: self.mem.__setitem__(a, v & 0xFF))(d.pop(), d.pop()),
            "2c@-be": lambda: (lambda a: d.append(struct.unpack_from(">H", self.mem, a)[0]))(d.pop()),
            "4c@-be": lambda: (lambda a: d.append(struct.unpack_from(">I", self.mem, a)[0]))(d.pop()),
            "2c!-be": lambda: (lambda a, v: struct.pack_into(">H", self.mem, a, v & 0xFFFF))(d.pop(), d.pop()),
            "4c!-be": lambda: (lambda a, v: struct.pack_into(">I", self.mem, a, v & 0xFFFFFFFF))(d.pop(), d.pop()),
            "move": lambda: (lambda n, dst, src: self.mem.__setitem__(slice(dst, dst + n), bytes(self.mem[src : src + n])))(d.pop(), d.pop(), d.pop()),
            "erase": lambda: (lambda n, a: self.mem.__setitem__(slice(a, a + n), b"\x00" * n))(d.pop(), d.pop()),
            "alloc-mem": lambda: self._alloc(d.pop()),
            "here": lambda: d.append(self.here),
            "depth": lambda: d.append(len(d)),
            "emit": lambda: self.stdout.append(d.pop() & 0xFF),
            "reset-all": lambda: setattr(self, "reboots", self.reboots + 1),
        })

    def _exec_tokens(self, toks: List[str]) -> None:
        i = 0
        n = len(toks)
        while i < n:
            tok = toks[i]
            if tok == "(":
                while i < n and toks[i] != ")":
                    i += 1
                i += 1
                continue
            if tok == "\\":
                break
            if tok == ":":
                name = toks[i + 1]
                body: List[str] = []
                i += 2
                while i < n and toks[i] != ";":
                    body.append(toks[i])
                    i += 1
                self.words[name] = body
                i += 1
                continue
            if tok == "value":
                name = toks[i + 1]
                self.values[name] = self.d.pop()
                i += 2
                continue
            if tok == "constant":
                name = toks[i + 1]
                val = self.d.pop()
                self.words[name] = lambda v=val: self.d.append(v)
                i += 2
                continue
            if tok == "to":
                self.values[toks[i + 1]] = self.d.pop()
                i += 2
                continue
            if tok == "if":
                cond = self.d.pop()
                depth = 1
                else_idx = -1
                j = i + 1
                while j < n and depth > 0:
                    if toks[j] == "if":
                        depth += 1
                    elif toks[j] == "else" and depth == 1:
                        else_idx = j
                    elif toks[j] == "then":
                        depth -= 1
                    j += 1
                then_end = else_idx if else_idx != -1 else j - 1
                if cond != 0:
                    self._exec_tokens(toks[i + 1 : then_end])
                elif else_idx != -1:
                    self._exec_tokens(toks[else_idx + 1 : j - 1])
                i = j
                continue
            if tok == "begin":
                depth = 1
                j = i + 1
                while j < n and depth > 0:
                    if toks[j] == "begin":
                        depth += 1
                    elif toks[j] in ("until", "repeat"):
                        depth -= 1
                    j += 1
                body = toks[i + 1 : j - 1]
                guard = 0
                while True:
                    guard += 1
                    if guard > 10000:
                        raise RuntimeError("Infinite loop guard triggered in begin..until")
                    self._exec_tokens(body)
                    if toks[j - 1] == "until" and self.d.pop() != 0:
                        break
                    if toks[j - 1] == "repeat":
                        break
                i = j
                continue
            if tok in self.values:
                self.d.append(self.values[tok])
            elif tok in self.words:
                fn = self.words[tok]
                if callable(fn):
                    fn()
                else:
                    self._exec_tokens(fn)
            else:
                if tok.startswith("d#"):
                    self.d.append(self.u32(int(tok[2:], 10)))
                elif tok.startswith("h#"):
                    self.d.append(self.u32(int(tok[2:], 16)))
                else:
                    self.d.append(self.u32(int(tok, self.base)))
            i += 1

    def eval_line(self, line: str) -> List[int]:
        toks = line.strip().split()
        if toks:
            self._exec_tokens(toks)
        return list(self.d)


def selftest() -> Dict[str, Any]:
    vm = MiniOFForthVM()
    vm.eval_line("hex 10 20 + 4 * 0c0 -")
    assert vm.d == [0], f"arithmetic mismatch: {vm.d}"
    vm.eval_line(": add1 1+ ; 9 add1 drop")
    assert len(vm.d) == 1 and vm.d.pop() == 0, f"stack imbalance: {vm.d}"
    vm.eval_line("decimal 100 alloc-mem value buf 4660 buf 2c!-be buf 2c@-be 4660 = if 1 else 0 then")
    assert vm.d.pop() == 1 and len(vm.d) == 0, f"memory/branch fail: {vm.d}"

    mac_a = bytes.fromhex("001451123456")
    mac_b = bytes.fromhex("020000000001")
    arp = build_arp_request(mac_a, (192, 168, 10, 200), (192, 168, 10, 100))
    arp_v = verify_frame_invariants(arp)
    assert arp_v["ok"] and arp_v["len"] == 60, arp_v

    udp = build_udp_ipv4_frame(mac_b, mac_a, (192, 168, 10, 200), (192, 168, 10, 100), 4242, 4242, b"OFC!")
    udp_v = verify_frame_invariants(udp)
    assert udp_v["ok"] and udp_v["ipv4_checksum_residual"] == "0x0000" and udp_v["udp_ports"] == (4242, 4242), udp_v
    return {"ok": True, "arp": arp_v, "udp": udp_v, "vm_depth": len(vm.d)}


def main() -> int:
    ap = argparse.ArgumentParser(description="IEEE-1275 Forth VM & raw Ethernet/ARP/UDP verifier")
    ap.add_argument("--eval", dest="expr", help="Evaluate a Forth line in MiniOFForthVM")
    ap.add_argument("--selftest", action="store_true", help="Run built-in VM & frame checks")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] forth_vm_net_sim: {res}")
        return 0
    if args.expr:
        vm = MiniOFForthVM()
        stack = vm.eval_line(args.expr)
        out = {"stack_hex": [f"0x{x:x}" for x in stack], "depth": len(stack), "here": f"0x{vm.here:x}", "stdout": vm.stdout.decode("latin1", "replace")}
        print(json.dumps(out, indent=2) if args.json else f"depth={out['depth']} stack={out['stack_hex']}")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
