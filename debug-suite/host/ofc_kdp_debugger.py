#!/usr/bin/env python3
"""
ofc_kdp_debugger.py

Pure-Python 3 stdlib XNU PowerPC `KDP` Ethernet Kernel Debugger (UDP :41139)
+ Built-in `GDB Remote Serial Protocol (RSP)` TCP Bridge (default 127.0.0.1:41140)
+ Mach-O `LC_SYMTAB` (`mach_kernel`) & `kextstat` Stack Unwinder / Symbolizer.

Zero pip dependencies. Targets PowerMac11,2 (G5 Quad) running:
  - Mac OS X 10.5.8 (Darwin 9.8.0)
  - ML-PPC 10.8.5-OFC1 (xnu-ml-ppc-kt, Darwin 12.5.0)

Modes:
  --selftest
  --regs --host 192.168.10.200
  --backtrace --host 192.168.10.200
  --gdb-bridge 127.0.0.1:41140 --host 192.168.10.200
"""

from __future__ import annotations

import argparse
import bisect
import pathlib
import re
import socket
import struct
import sys
import threading
from typing import Any, Dict, List, Optional, Tuple


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_MACH_KERNEL = (
    REPO_ROOT / "captures" / "ml_ppc_10_8_5_dissection" / "extracted_bins" / "mach_kernel"
)
DEFAULT_KEXT_REPORT = (
    REPO_ROOT / "captures" / "ml_ppc_ofc1_build" / "live_10_8_5_ofc1_boot_report.json"
)

# XNU osfmk/kdp/kdp_protocol.h command IDs (big-endian network byte order)
KDP_PORT = 41139
KDP_CONNECT = 0
KDP_DISCONNECT = 1
KDP_HOSTINFO = 2
KDP_VERSION = 3
KDP_MAXBYTES = 4
KDP_READMEM = 5
KDP_WRITEMEM = 6
KDP_READREGS = 7
KDP_WRITEREGS = 8
KDP_RESUMECPUS = 14
KDP_BREAKPOINT_SET = 16
KDP_BREAKPOINT_REMOVE = 17
KDP_KERNELVERSION = 18
KDP_READPHYSMEM64 = 21

KDP_REPLY_BIT = 0x80
PPC_TRAP_OPCODE = 0x7FE00008  # tw 31, r0, r0

# PPC32 ppc_thread_state_t layout: 39 x uint32 (156 bytes)
PPC32_REG_NAMES: Tuple[str, ...] = (
    "srr0", "srr1",
    "r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7",
    "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15",
    "r16", "r17", "r18", "r19", "r20", "r21", "r22", "r23",
    "r24", "r25", "r26", "r27", "r28", "r29", "r30", "r31",
    "cr", "xer", "lr", "ctr", "mq", "vrsave",
)
PPC32_REG_SIZE = len(PPC32_REG_NAMES) * 4  # 160 B (40 u32s incl. vrsave)

# PPC64 thread state layout: srr0, srr1, r0..r31 (u64) + cr(u32), xer(u64), lr(u64), ctr(u64), vrsave(u32)
PPC64_HDR_REGS = ("srr0", "srr1") + tuple(f"r{i}" for i in range(32))
PPC64_REG_SIZE = len(PPC64_HDR_REGS) * 8 + 4 + 8 + 8 + 8 + 4  # 304 B

KDP_HDR_FMT = ">BBHI"  # request(1), seq(1), len(2), key(4)
KDP_HDR_SIZE = 8


def pack_ppc32_regs(regs: Dict[str, int]) -> bytes:
    return struct.pack(f">{len(PPC32_REG_NAMES)}I", *(regs.get(n, 0) & 0xFFFFFFFF for n in PPC32_REG_NAMES))


def unpack_ppc32_regs(data: bytes) -> Dict[str, int]:
    if len(data) < PPC32_REG_SIZE:
        raise ValueError(f"Short PPC32 reg buffer: {len(data)} < {PPC32_REG_SIZE}")
    vals = struct.unpack_from(f">{len(PPC32_REG_NAMES)}I", data, 0)
    return dict(zip(PPC32_REG_NAMES, vals))


def pack_ppc64_regs(regs: Dict[str, int]) -> bytes:
    out = bytearray()
    for n in PPC64_HDR_REGS:
        out += struct.pack(">Q", regs.get(n, 0) & 0xFFFFFFFFFFFFFFFF)
    out += struct.pack(
        ">IQQQI",
        regs.get("cr", 0) & 0xFFFFFFFF,
        regs.get("xer", 0) & 0xFFFFFFFFFFFFFFFF,
        regs.get("lr", 0) & 0xFFFFFFFFFFFFFFFF,
        regs.get("ctr", 0) & 0xFFFFFFFFFFFFFFFF,
        regs.get("vrsave", 0) & 0xFFFFFFFF,
    )
    return bytes(out)


def unpack_ppc64_regs(data: bytes) -> Dict[str, int]:
    if len(data) < PPC64_REG_SIZE:
        raise ValueError(f"Short PPC64 reg buffer: {len(data)} < {PPC64_REG_SIZE}")
    vals = struct.unpack_from(f">{len(PPC64_HDR_REGS)}Q", data, 0)
    regs = dict(zip(PPC64_HDR_REGS, vals))
    cr, xer, lr, ctr, vrsave = struct.unpack_from(">IQQQI", data, len(PPC64_HDR_REGS) * 8)
    regs.update({"cr": cr, "xer": xer, "lr": lr, "ctr": ctr, "vrsave": vrsave})
    return regs


def build_kdp_packet(req: int, seq: int, key: int, body: bytes = b"") -> bytes:
    total_len = KDP_HDR_SIZE + len(body)
    return struct.pack(KDP_HDR_FMT, req & 0xFF, seq & 0xFF, total_len, key & 0xFFFFFFFF) + body


def parse_kdp_packet(pkt: bytes) -> Tuple[int, int, int, int, bytes]:
    if len(pkt) < KDP_HDR_SIZE:
        raise ValueError(f"Short KDP packet: {len(pkt)} B")
    req, seq, total_len, key = struct.unpack_from(KDP_HDR_FMT, pkt, 0)
    return req, seq, total_len, key, pkt[KDP_HDR_SIZE:total_len]


# ===========================================================================
# Mach-O LC_SYMTAB & Kextstat Symbolizer
# ===========================================================================
class KernelSymbolizer:
    """Resolves PPC kernel & kext addresses via Mach-O `LC_SYMTAB` + `kextstat`."""

    def __init__(
        self,
        mach_kernel_path: Optional[pathlib.Path] = DEFAULT_MACH_KERNEL,
        kext_report_path: Optional[pathlib.Path] = DEFAULT_KEXT_REPORT,
    ) -> None:
        self.addrs: List[int] = []
        self.names: List[str] = []
        self.total_nsyms: int = 0
        self.kexts: List[Tuple[int, int, str]] = []  # (base, end, name)
        if mach_kernel_path and mach_kernel_path.exists():
            self._load_macho_symtab(mach_kernel_path)
        if kext_report_path and kext_report_path.exists():
            self._load_kextstat_report(kext_report_path)

    def _load_macho_symtab(self, path: pathlib.Path) -> None:
        data = path.read_bytes()
        magic = struct.unpack_from(">I", data, 0)[0]
        if magic != 0xFEEDFACE:
            return
        _cputype, _cpusub, _ftype, ncmds, _sizeofcmds, _flags = struct.unpack_from(">IIIIII", data, 4)
        off = 28
        symoff = nsyms = stroff = strsize = 0
        for _ in range(ncmds):
            cmd, cmdsize = struct.unpack_from(">II", data, off)
            if cmd == 0x2:  # LC_SYMTAB
                symoff, nsyms, stroff, strsize = struct.unpack_from(">IIII", data, off + 8)
                break
            off += cmdsize
        if not nsyms:
            return
        self.total_nsyms = nsyms
        strtab = data[stroff:stroff + strsize]
        pairs: List[Tuple[int, str]] = []
        for i in range(nsyms):
            n_strx, n_type, _n_sect, _n_desc, n_value = struct.unpack_from(">IBBHI", data, symoff + i * 12)
            # Keep defined symbols with non-zero addresses (skip STABs)
            if (n_type & 0xE0) != 0 or n_value == 0:
                continue
            if n_strx >= len(strtab):
                continue
            end = strtab.find(b"\x00", n_strx)
            nm = strtab[n_strx:end if end != -1 else len(strtab)].decode("latin1", errors="replace")
            if nm:
                pairs.append((n_value, nm))
        pairs.sort(key=lambda x: x[0])
        self.addrs = [p[0] for p in pairs]
        self.names = [p[1] for p in pairs]

    def _load_kextstat_report(self, path: pathlib.Path) -> None:
        import json

        rep = json.loads(path.read_text(encoding="utf-8"))
        diag = rep.get("post_boot_diag", "")
        in_ks = False
        pat = re.compile(r"^\s*\d+\s+\d+\s+(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s+0x[0-9a-fA-F]+\s+(\S+)")
        for line in diag.splitlines():
            if "===KEXTSTAT===" in line:
                in_ks = True
                continue
            if in_ks and line.startswith("==="):
                break
            if in_ks:
                m = pat.match(line)
                if m:
                    base = int(m.group(1), 16)
                    sz = int(m.group(2), 16)
                    name = m.group(3)
                    self.kexts.append((base, base + sz, name))

    def resolve(self, addr: int) -> str:
        # 1. Check loaded kext ranges first
        for base, end, name in self.kexts:
            if base <= addr < end:
                return f"0x{addr:08x} ({name}+0x{addr - base:x})"
        # 2. Check mach_kernel LC_SYMTAB
        if self.addrs:
            idx = bisect.bisect_right(self.addrs, addr) - 1
            if 0 <= idx < len(self.addrs):
                delta = addr - self.addrs[idx]
                if delta <= 0x10000:
                    return f"{self.names[idx]}+0x{delta:x} (0x{addr:08x})"
        return f"0x{addr:08x}"


# ===========================================================================
# KDP UDP Client
# ===========================================================================
class KDPClient:
    def __init__(
        self,
        host: str = "192.168.10.200",
        port: int = KDP_PORT,
        timeout: float = 1.5,
        retries: int = 3,
    ) -> None:
        self.host = host
        self.port = port
        self.retries = retries
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)
        self.seq = 0
        self.key = 0
        self.connected = False

    def close(self) -> None:
        self.sock.close()

    def _rpc(self, req: int, body: bytes = b"") -> Tuple[int, int, bytes]:
        seq = self.seq & 0xFF
        self.seq = (self.seq + 1) & 0xFF
        pkt = build_kdp_packet(req, seq, self.key, body)
        last_err: Optional[Exception] = None
        for _ in range(self.retries):
            try:
                self.sock.sendto(pkt, (self.host, self.port))
                while True:
                    resp, _ = self.sock.recvfrom(4096)
                    r_req, r_seq, _rlen, r_key, r_body = parse_kdp_packet(resp)
                    if (r_req & 0x7F) == req and (r_req & KDP_REPLY_BIT) and r_seq == seq:
                        return r_req, r_key, r_body
            except socket.timeout as exc:
                last_err = exc
        raise TimeoutError(f"KDP RPC req={req} seq={seq} timed out: {last_err}")

    def connect(self, greeting: str = "OFC pure-Python KDP debugger") -> int:
        # KDP_CONNECT body: req_reply_port(2) exc_note_port(2) greeting\0
        body = struct.pack(">HH", 0, 0) + greeting.encode("ascii") + b"\x00"
        _, r_key, r_body = self._rpc(KDP_CONNECT, body)
        err = struct.unpack_from(">I", r_body, 0)[0] if len(r_body) >= 4 else 0
        if err != 0:
            raise RuntimeError(f"KDP_CONNECT failed with error {err}")
        self.key = r_key
        self.connected = True
        return err

    def disconnect(self) -> None:
        if self.connected:
            self._rpc(KDP_DISCONNECT)
            self.connected = False

    def hostinfo(self) -> Dict[str, int]:
        _, _, body = self._rpc(KDP_HOSTINFO)
        cpu_mask, cpu_type, cpu_subtype = struct.unpack_from(">III", body, 0)
        return {"cpu_mask": cpu_mask, "cpu_type": cpu_type, "cpu_subtype": cpu_subtype}

    def version(self) -> Tuple[int, int]:
        _, _, body = self._rpc(KDP_VERSION)
        ver, feat = struct.unpack_from(">II", body, 0)
        return ver, feat

    def maxbytes(self) -> int:
        _, _, body = self._rpc(KDP_MAXBYTES)
        return struct.unpack_from(">I", body, 0)[0]

    def kernelversion(self) -> str:
        _, _, body = self._rpc(KDP_KERNELVERSION)
        return body.split(b"\x00", 1)[0].decode("latin1", errors="replace")

    def readmem(self, addr: int, nbytes: int) -> bytes:
        body = struct.pack(">II", addr & 0xFFFFFFFF, nbytes & 0xFFFFFFFF)
        _, _, rbody = self._rpc(KDP_READMEM, body)
        err = struct.unpack_from(">I", rbody, 0)[0]
        if err != 0:
            raise RuntimeError(f"KDP_READMEM(0x{addr:08x}, {nbytes}) err={err}")
        return rbody[4:4 + nbytes]

    def writemem(self, addr: int, data: bytes) -> int:
        body = struct.pack(">II", addr & 0xFFFFFFFF, len(data)) + data
        _, _, rbody = self._rpc(KDP_WRITEMEM, body)
        return struct.unpack_from(">I", rbody, 0)[0]

    def readphysmem64(self, paddr: int, nbytes: int) -> bytes:
        body = struct.pack(">QI", paddr & 0xFFFFFFFFFFFFFFFF, nbytes & 0xFFFFFFFF)
        _, _, rbody = self._rpc(KDP_READPHYSMEM64, body)
        err = struct.unpack_from(">I", rbody, 0)[0]
        if err != 0:
            raise RuntimeError(f"KDP_READPHYSMEM64(0x{paddr:x}, {nbytes}) err={err}")
        return rbody[4:4 + nbytes]

    def readregs(self, cpu: int = 0, flavor: int = 1) -> Dict[str, int]:
        body = struct.pack(">II", cpu & 0xFFFFFFFF, flavor & 0xFFFFFFFF)
        _, _, rbody = self._rpc(KDP_READREGS, body)
        err = struct.unpack_from(">I", rbody, 0)[0]
        if err != 0:
            raise RuntimeError(f"KDP_READREGS err={err}")
        return unpack_ppc32_regs(rbody[4:])

    def writeregs(self, regs: Dict[str, int], cpu: int = 0, flavor: int = 1) -> int:
        body = struct.pack(">II", cpu & 0xFFFFFFFF, flavor & 0xFFFFFFFF) + pack_ppc32_regs(regs)
        _, _, rbody = self._rpc(KDP_WRITEREGS, body)
        return struct.unpack_from(">I", rbody, 0)[0]

    def resumecpus(self, cpu_mask: int = 0xFFFFFFFF) -> None:
        self._rpc(KDP_RESUMECPUS, struct.pack(">I", cpu_mask & 0xFFFFFFFF))

    def breakpoint_set(self, addr: int) -> int:
        _, _, rbody = self._rpc(KDP_BREAKPOINT_SET, struct.pack(">I", addr & 0xFFFFFFFF))
        return struct.unpack_from(">I", rbody, 0)[0]

    def breakpoint_remove(self, addr: int) -> int:
        _, _, rbody = self._rpc(KDP_BREAKPOINT_REMOVE, struct.pack(">I", addr & 0xFFFFFFFF))
        return struct.unpack_from(">I", rbody, 0)[0]

    def unwind_backtrace(
        self,
        sym: KernelSymbolizer,
        max_frames: int = 16,
    ) -> List[Dict[str, Any]]:
        regs = self.readregs()
        frames: List[Dict[str, Any]] = [
            {"idx": 0, "pc": regs["srr0"], "sp": regs["r1"], "symbol": sym.resolve(regs["srr0"])}
        ]
        sp = regs["r1"]
        for i in range(1, max_frames):
            if sp == 0 or (sp & 3) != 0:
                break
            try:
                raw = self.readmem(sp, 12)
                next_sp, _cr, saved_lr = struct.unpack(">III", raw)
            except Exception:
                break
            if saved_lr == 0:
                break
            frames.append({"idx": i, "pc": saved_lr, "sp": sp, "symbol": sym.resolve(saved_lr)})
            if next_sp <= sp:
                break
            sp = next_sp
        return frames


# ===========================================================================
# GDB Remote Serial Protocol (RSP) TCP Bridge
# ===========================================================================
def rsp_frame(payload: str) -> bytes:
    b = payload.encode("ascii")
    chk = sum(b) & 0xFF
    return b"$" + b + f"#{chk:02x}".encode("ascii")


def handle_rsp_command(kdp: KDPClient, cmd: str) -> str:
    if cmd == "?":
        return "S05"  # SIGTRAP
    if cmd.startswith("qSupported"):
        return "PacketSize=1000"
    if cmd == "qAttached":
        return "1"
    if cmd.startswith("Hg") or cmd.startswith("Hc"):
        return "OK"
    if cmd == "g":
        regs = kdp.readregs()
        return pack_ppc32_regs(regs).hex()
    if cmd.startswith("G"):
        raw = bytes.fromhex(cmd[1:])
        kdp.writeregs(unpack_ppc32_regs(raw))
        return "OK"
    if cmd.startswith("m"):
        addr_s, len_s = cmd[1:].split(",", 1)
        data = kdp.readmem(int(addr_s, 16), int(len_s, 16))
        return data.hex()
    if cmd.startswith("M"):
        hdr, hexdata = cmd[1:].split(":", 1)
        addr_s, _len_s = hdr.split(",", 1)
        kdp.writemem(int(addr_s, 16), bytes.fromhex(hexdata))
        return "OK"
    if cmd.startswith("Z0,"):
        addr_s = cmd[3:].split(",", 1)[0]
        kdp.breakpoint_set(int(addr_s, 16))
        return "OK"
    if cmd.startswith("z0,"):
        addr_s = cmd[3:].split(",", 1)[0]
        kdp.breakpoint_remove(int(addr_s, 16))
        return "OK"
    if cmd in ("c", "s"):
        kdp.resumecpus()
        return "S05"
    if cmd in ("D", "k"):
        kdp.disconnect()
        return "OK"
    return ""


def start_gdb_bridge(
    kdp: KDPClient,
    bind_host: str = "127.0.0.1",
    bind_port: int = 41140,
    stop_ev: Optional[threading.Event] = None,
) -> Tuple[socket.socket, int]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind_host, bind_port))
    srv.listen(1)
    srv.settimeout(0.2)
    actual_port = srv.getsockname()[1]

    def loop() -> None:
        try:
            while stop_ev is None or not stop_ev.is_set():
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(2.0)
                    buf = bytearray()
                    while stop_ev is None or not stop_ev.is_set():
                        try:
                            chunk = conn.recv(4096)
                        except socket.timeout:
                            continue
                        if not chunk:
                            break
                        buf.extend(chunk)
                        while True:
                            s_idx = buf.find(b"$")
                            if s_idx == -1:
                                buf.clear()
                                break
                            e_idx = buf.find(b"#", s_idx + 1)
                            if e_idx == -1 or e_idx + 2 >= len(buf):
                                break
                            payload = bytes(buf[s_idx + 1:e_idx])
                            chk_s = bytes(buf[e_idx + 1:e_idx + 3])
                            del buf[:e_idx + 3]
                            expected = f"{sum(payload) & 0xFF:02x}".encode("ascii")
                            if chk_s.lower() != expected:
                                conn.sendall(b"-")
                                continue
                            conn.sendall(b"+")
                            cmd = payload.decode("ascii", errors="replace")
                            reply = handle_rsp_command(kdp, cmd)
                            conn.sendall(rsp_frame(reply))
                            if cmd in ("D", "k"):
                                return
        finally:
            srv.close()

    threading.Thread(target=loop, daemon=True).start()
    return srv, actual_port


# ===========================================================================
# Ephemeral Loopback Mock PPC970MP KDP Responder (`--selftest`)
# ===========================================================================
def _start_mock_kdp(sym: KernelSymbolizer) -> Tuple[int, threading.Event, Dict[str, Any]]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(0.2)
    port = sock.getsockname()[1]
    stop = threading.Event()

    # Pick 2 real mach_kernel symbols + 1 real loaded kext address
    sym0 = sym.addrs[len(sym.addrs) // 3] if sym.addrs else 0x000B6A50
    sym1 = sym.addrs[len(sym.addrs) // 4] if sym.addrs else 0x000B6000
    kext_addr = (sym.kexts[21][0] + 0x100) if len(sym.kexts) > 21 else 0x5EF70100

    # Synthetic 3-frame PPC ABI stack chain in mock memory
    sp0, sp1, sp2 = 0x10001000, 0x10001040, 0x10001080
    mock_mem = bytearray(0x200)
    struct.pack_into(">III", mock_mem, 0x00, sp1, 0, sym1 + 0x10)
    struct.pack_into(">III", mock_mem, 0x40, sp2, 0, kext_addr)
    struct.pack_into(">III", mock_mem, 0x80, 0, 0, 0)

    state: Dict[str, Any] = {
        "regs": {"srr0": sym0 + 0x8, "srr1": 0x00003030, "r1": sp0, "lr": sym1 + 0x10, "r3": 0xCAFEBABE},
        "bps": set(),
        "resumed": False,
        "disconnected": False,
    }

    def serve() -> None:
        try:
            while not stop.is_set():
                try:
                    pkt, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                req, seq, _tlen, key, body = parse_kdp_packet(pkt)
                r_type = req | KDP_REPLY_BIT
                if req == KDP_CONNECT:
                    reply = build_kdp_packet(r_type, seq, 0x4B445031, struct.pack(">I", 0))
                elif req == KDP_DISCONNECT:
                    state["disconnected"] = True
                    reply = build_kdp_packet(r_type, seq, key, b"")
                elif req == KDP_HOSTINFO:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">III", 0xF, 18, 100))
                elif req == KDP_VERSION:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">II", 12, 1))
                elif req == KDP_MAXBYTES:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 1024))
                elif req == KDP_KERNELVERSION:
                    reply = build_kdp_packet(r_type, seq, key, b"Darwin Kernel Version 12.5.0: PowerMac11,2\x00")
                elif req == KDP_READREGS:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0) + pack_ppc32_regs(state["regs"]))
                elif req == KDP_WRITEREGS:
                    state["regs"] = unpack_ppc32_regs(body[8:])
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0))
                elif req == KDP_READMEM:
                    maddr, mlen = struct.unpack_from(">II", body, 0)
                    off = maddr - sp0
                    chunk = bytes(mock_mem[off:off + mlen]) if 0 <= off and off + mlen <= len(mock_mem) else bytes(mlen)
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0) + chunk)
                elif req == KDP_WRITEMEM:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0))
                elif req == KDP_BREAKPOINT_SET:
                    bp = struct.unpack_from(">I", body, 0)[0]
                    state["bps"].add(bp)
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0))
                elif req == KDP_BREAKPOINT_REMOVE:
                    bp = struct.unpack_from(">I", body, 0)[0]
                    state["bps"].discard(bp)
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0))
                elif req == KDP_RESUMECPUS:
                    state["resumed"] = True
                    reply = build_kdp_packet(r_type, seq, key, b"")
                else:
                    reply = build_kdp_packet(r_type, seq, key, struct.pack(">I", 0))
                sock.sendto(reply, addr)
        finally:
            sock.close()

    threading.Thread(target=serve, daemon=True).start()
    return port, stop, state


def _rsp_exchange(sock: socket.socket, cmd: str) -> str:
    sock.sendall(rsp_frame(cmd))
    ack = sock.recv(1)
    assert ack == b"+", f"expected '+', got {ack!r}"
    data = sock.recv(4096)
    s = data.index(b"$")
    e = data.index(b"#", s + 1)
    return data[s + 1:e].decode("ascii")


def run_selftest() -> int:
    sym = KernelSymbolizer(DEFAULT_MACH_KERNEL, DEFAULT_KEXT_REPORT)
    assert len(sym.addrs) > 30000, f"Expected >30k defined mach_kernel symbols, got {len(sym.addrs)}"
    assert sym.total_nsyms >= 70000, f"Expected >=70k total LC_SYMTAB entries, got {sym.total_nsyms}"
    assert len(sym.kexts) >= 100, f"Expected >=100 kexts from boot report, got {len(sym.kexts)}"

    # PPC64 pack/unpack round-trip
    r64 = {"srr0": 0x0123456789ABCDEF, "r1": 0xDEADBEEFCAFEBABE, "cr": 0x22000044, "vrsave": 0x80000000}
    assert unpack_ppc64_regs(pack_ppc64_regs(r64))["srr0"] == 0x0123456789ABCDEF

    kdp_port, stop_udp, state = _start_mock_kdp(sym)
    kdp = KDPClient(host="127.0.0.1", port=kdp_port, timeout=1.5)
    stop_tcp = threading.Event()
    try:
        assert kdp.connect() == 0
        hi = kdp.hostinfo()
        assert hi["cpu_mask"] == 0xF and hi["cpu_type"] == 18
        ver, feat = kdp.version()
        assert ver == 12 and feat == 1
        assert kdp.maxbytes() == 1024
        kver = kdp.kernelversion()
        assert "12.5.0" in kver
        assert kdp.breakpoint_set(0x000B6A50) == 0 and 0x000B6A50 in state["bps"]
        assert kdp.breakpoint_remove(0x000B6A50) == 0 and not state["bps"]

        frames = kdp.unwind_backtrace(sym, max_frames=8)
        assert len(frames) == 3, f"expected 3 frames, got {len(frames)}: {frames}"

        # GDB RSP TCP bridge exercise (?, qSupported, g, m, Z0, z0, D)
        _srv, tcp_port = start_gdb_bridge(kdp, "127.0.0.1", 0, stop_ev=stop_tcp)
        with socket.create_connection(("127.0.0.1", tcp_port), timeout=2.0) as tcp:
            assert _rsp_exchange(tcp, "?") == "S05"
            assert "PacketSize=" in _rsp_exchange(tcp, "qSupported")
            g_hex = _rsp_exchange(tcp, "g")
            assert len(g_hex) == PPC32_REG_SIZE * 2
            m_hex = _rsp_exchange(tcp, "m10001000,10")
            assert len(m_hex) == 32
            assert _rsp_exchange(tcp, "Z0,000b6a50,4") == "OK"
            assert _rsp_exchange(tcp, "z0,000b6a50,4") == "OK"
            assert _rsp_exchange(tcp, "D") == "OK"

        # Verify resume + disconnect directly
        kdp.connected = True
        kdp.resumecpus()
        assert state["resumed"] is True
        kdp.disconnect()
        assert state["disconnected"] is True
    finally:
        stop_tcp.set()
        stop_udp.set()
        kdp.close()

    print(
        f"[PASS] ofc_kdp_debugger selftest OK: lc_symtab={sym.total_nsyms:,} "
        f"(defined={len(sym.addrs):,}), kexts={len(sym.kexts)}, frames=3, GDB_RSP=7/7 OK, KDP=OK."
    )
    for fr in frames:
        print(f"  #{fr['idx']} sp=0x{fr['sp']:08x} pc=0x{fr['pc']:08x} -> {fr['symbol']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Pure-Python XNU PowerPC KDP Debugger & GDB RSP Bridge.")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--host", default="192.168.10.200")
    ap.add_argument("--port", type=int, default=KDP_PORT)
    ap.add_argument("--regs", action="store_true")
    ap.add_argument("--backtrace", action="store_true")
    ap.add_argument("--gdb-bridge", metavar="HOST:PORT")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    kdp = KDPClient(host=args.host, port=args.port)
    sym = KernelSymbolizer(DEFAULT_MACH_KERNEL, DEFAULT_KEXT_REPORT)
    try:
        kdp.connect()
        if args.regs:
            for k, v in kdp.readregs().items():
                print(f"{k:8s} = 0x{v:08x}")
            return 0
        if args.backtrace:
            for fr in kdp.unwind_backtrace(sym):
                print(f"#{fr['idx']:2d} sp=0x{fr['sp']:08x} pc=0x{fr['pc']:08x}  {fr['symbol']}")
            return 0
        if args.gdb_bridge:
            bh, bp_s = args.gdb_bridge.rsplit(":", 1)
            stop_ev = threading.Event()
            _srv, actual_port = start_gdb_bridge(kdp, bh, int(bp_s), stop_ev=stop_ev)
            print(f"[OK] GDB RSP bridge listening on {bh}:{actual_port} -> KDP {args.host}:{args.port}")
            try:
                stop_ev.wait()
            except KeyboardInterrupt:
                stop_ev.set()
            return 0
        print(f"Connected to KDP {args.host}:{args.port}: {kdp.kernelversion()}")
        return 0
    finally:
        kdp.close()


if __name__ == "__main__":
    raise SystemExit(main())
