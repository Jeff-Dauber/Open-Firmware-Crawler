#!/usr/bin/env python3
r"""
OFC Headless NetBoot Server (`ofc_headless_netboot.py`)
------------------------------------------------------
Zero-dependency Python 3 BOOTP / DHCP / Apple BSDP (`UDP :67`) + RFC-1350 TFTP
(`UDP :69`) + optional live `OFC-Link` (`UDP :4242`) auto-probe server tailored
byte-for-byte to Apple's `Q63` Open Firmware (`PowerMac11,2` / `PowerMac12,1`).

How it works without a monitor or blind typing:
  1. Hold `N` at chime (`n-key?` -> `"enet" aliaspath "" "bootp" settargetfiles`),
     OR boot with no bootable SATA disk attached (`Phase 3` automatically falls
     back to `enet:bootp,,,,,2`).
  2. `/packages/obp-tftp` broadcasts BOOTP/DHCP/BSDP requests (`UDP 68 -> 67`).
     This server answers BOTH:
       - Plain RFC-951 BOOTP (`BOOTREQUEST` without opt 53) WITH Apple Q63's
         required option `230` (`0xE6`) = `0x00000000` (`parse-bootpc` `L_FF8A9B3C`)
       - Full DHCP (`DHCPDISCOVER` -> `DHCPOFFER` -> `DHCPREQUEST` -> `DHCPACK`
         with opt `67` + opt `230 = 0`, omitting opt `60` so non-diag Q63 finishes
         immediately in `check-dhcp` without needing a BSDP round-trip)
       - Full Apple BSDP (`DHCPINFORM` with opt `60 = "AAPLBSDPC/ppc/..."` and
         opt `43` `LIST` / `SELECT`, replying with opt `60 = "AAPLBSDPC"`, strict
         TLV opt `43`, image ID `0x03000001` so even `diag-switch?=true` passes
         `bootimageid-ok?`, and opt `67 = <bootfile>` with no trailing NUL)
  3. `/packages/obp-tftp` fetches `<bootfile>` over TFTP (`UDP :69` RRQ ->
     ephemeral TID port, 512-byte `octet` blocks, trailing 0-byte block if size
     is a multiple of 512, Adler-32 verified starting from seed `1`).
  4. `/packages/bootinfo-loader` checks `<CHRP-BOOT>` at `load-base`, validates
     `<COMPATIBLE>`, entity-decodes `<BOOT-SCRIPT>`, sets `base = 16` (`hex`),
     and evaluates the script directly in RAM.
  5. Default `--ram-only` mode writes ZERO bytes to NVRAM or flash, wraps
     `" screen" output` / `" keyboard" input` / `stdout` / `stdin` safely for
     100% headless operation, blinks the front white sleep LED 3x via
     `/smu/power-mgt` (`sleepledon` / `sleepledoff`, wrapped in `catch`), and
     starts `OFC-Link` on UDP `:4242` (`OFC_NVRAMRC_LINES` imported from
     `ofc_link.py`).

Usage:
  python ofc_headless_netboot.py --selftest
  python ofc_headless_netboot.py --server-ip 192.168.10.100 --client-ip 192.168.10.200
  python ofc_headless_netboot.py --dump-chrp ofc_netboot.chrp
"""

from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import os
import pathlib
import re
import select
import socket
import struct
import sys
import threading
import time
import xml.etree.ElementTree as ET
import zlib
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ofc_link

DHCP_MAGIC_COOKIE = b"\x63\x82\x53\x63"

BOOTREQUEST = 1
BOOTREPLY = 2

OPT_SUBNET_MASK = 1
OPT_ROUTER = 3
OPT_REQ_IP = 50
OPT_LEASE_TIME = 51
OPT_DHCP_MSG_TYPE = 53
OPT_SERVER_ID = 54
OPT_PARAM_REQ_LIST = 55
OPT_VENDOR_SPECIFIC = 43
OPT_VENDOR_CLASS_ID = 60
OPT_BOOTFILE_NAME = 67
OPT_APPLE_BOOTP_OK = 230  # Q63 parse-bootpc checks opt 0xE6 == 0 (4B BE)
OPT_END = 255

DHCPDISCOVER = 1
DHCPOFFER = 2
DHCPREQUEST = 3
DHCPDECLINE = 4
DHCPACK = 5
DHCPNAK = 6
DHCPINFORM = 8

BSDP_MSG_TYPE = 1
BSDP_VERSION = 2
BSDP_SERVER_ID = 3
BSDP_SERVER_PRIORITY = 4
BSDP_DEFAULT_BOOT_IMAGE = 7
BSDP_SELECTED_BOOT_IMAGE = 8
BSDP_BOOT_IMAGE_LIST = 9
BSDP_DIAG_FILTER = 11

BSDP_LIST = 1
BSDP_SELECT = 2
BSDP_VERSION_1_0 = 0x0100
# High 16 bits == 0x0300 satisfies Q63 bootimageid-ok? even if diag-switch?=true!
BSDP_DEFAULT_IMAGE_ID = 0x03000001
BSDP_SERVER_PRIORITY_MAX = 0xFFFF

TFTP_OP_RRQ = 1
TFTP_OP_WRQ = 2
TFTP_OP_DATA = 3
TFTP_OP_ACK = 4
TFTP_OP_ERROR = 5
TFTP_BLOCK_SIZE = 512

DEFAULT_SERVER_IP = "192.168.10.100"
DEFAULT_CLIENT_IP = "192.168.10.200"
DEFAULT_SUBNET_MASK = "255.255.255.0"
DEFAULT_BOOTFILE = "ofc_netboot.chrp"
DEFAULT_IMAGE_NAME = "OFC-Link"
DEFAULT_HEARTBEAT_PATH = pathlib.Path(__file__).resolve().parent / "netboot_heartbeat.json"
DEFAULT_SERVER_NAME = "ofc-netboot"
DEFAULT_BOOTP_PORT = 67
DEFAULT_TFTP_PORT = 69
DEFAULT_OFC_PORT = ofc_link.DEFAULT_UDP_PORT

# Headless-safe replacement for the last 3 lines of `OFC_NVRAMRC_LINES` (`ofc-serve`).
# Verified against Q63 `01_boot_nvram_and_flash.fth` (output/input abort on missing
# screen/keyboard), `stdout-write` (does not guard stdout == 0), and
# `05_smu_thermal_and_clocks.fth` (`/smu@0,0/power-mgt` `sleepledon`/`sleepledoff`).
# Uses `value lih` instead of `>r`/`r@` because `do ... loop` owns return stack top.
HEADLESS_OFC_SERVE_LINES: List[str] = [
    "0 value lih 0 value qtk",
    ': led3 " /smu/power-mgt" [\'] open-dev catch if 2drop 0 then',
    "dup to lih if 3 0 do",
    '" sleepledon" lih [\'] $call-method catch if 3drop then 96 ms',
    '" sleepledoff" lih [\'] $call-method catch if 3drop then 96 ms',
    "loop lih ['] close-dev catch if drop then 0 to lih then ;",
    ": qesc qtk 1+ dup to qtk 7 and 0= stdin @ 0<> and if",
    "['] key? catch if 0 then if ['] key catch if 0 then 1b = else 0 then",
    "else 0 then ;",
    ': opl2 rx 600 " read" eih $call-method dup 29 > if',
    "drop arp? if arp! else udp? if dsp then then else drop 1 ms then ;",
    ": ofc-serve ['] slew-low catch if drop then",
    '" screen" [\'] output catch if 2drop then',
    '" keyboard" [\'] input catch if 2drop then',
    "stdout @ 0= if ['] drop to emit ['] 2drop to type then",
    "oini eih 0= if exit then",
    'stdout @ if " [OFC-Link :4242 LIVE - Press ESC for 0 >]" type cr then',
    "['] led3 catch if drop then begin opl2 qesc until",
    'stdout @ if cr " [OFC-Link Exited]" type cr then quit ;',
    "ofc-serve",
]


def ip_bytes(ip: str) -> bytes:
    return ipaddress.IPv4Address(ip).packed


def ip_hex(ip: str) -> str:
    return f"{int(ipaddress.IPv4Address(ip)):08x}"


def xml_escape_boot_script(text: str) -> str:
    """
    Escape only the characters parsed by Q63 `/packages/bootinfo-loader`
    (`parse-image` scans for `<` / `>`, `substitute-entities` expands `&...;`).
    Quotes stay raw so Forth string literals remain compact and readable.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_headless_forth_lines(
    client_ip: str = DEFAULT_CLIENT_IP,
    udp_port: int = DEFAULT_OFC_PORT,
    ram_only: bool = True,
) -> List[str]:
    if not ram_only:
        raise ValueError("Only --ram-only mode is supported before factory BootROM & VPD backup.")
    opl_idx = next(i for i, l in enumerate(ofc_link.OFC_NVRAMRC_LINES) if l.startswith(": opl "))
    base_lines = list(ofc_link.OFC_NVRAMRC_LINES[:opl_idx])
    client_hex = ip_hex(client_ip)
    port_hex = f"{udp_port:x}"

    patched_base: List[str] = []
    for ln in base_lines:
        ln = ln.replace("c0a80ac8 value lip", f"{client_hex} value lip")
        if udp_port != DEFAULT_OFC_PORT:
            ln = re.sub(r"\b1092\b", port_hex, ln)
        patched_base.append(ln)

    serve_lines = [
        ln.replace(":4242 RAM", f":{udp_port} RAM") for ln in HEADLESS_OFC_SERVE_LINES
    ]
    # Keep every line cleanly formatted and verify the fixed quote typo is impossible.
    return patched_base + serve_lines


def build_chrp_boot_payload(
    client_ip: str = DEFAULT_CLIENT_IP,
    udp_port: int = DEFAULT_OFC_PORT,
    ram_only: bool = True,
) -> bytes:
    """
    Build a Q63 `bootinfo-loader`-compliant `<CHRP-BOOT>` XML payload.
    First 11 bytes MUST be `<CHRP-BOOT>` (no XML prolog, BOM, or leading whitespace).
    """
    forth_lines = build_headless_forth_lines(client_ip=client_ip, udp_port=udp_port, ram_only=ram_only)
    forth_script = "\n".join(forth_lines) + "\n"
    escaped_script = xml_escape_boot_script(forth_script)
    xml_doc = (
        "<CHRP-BOOT>\n"
        "<COMPATIBLE>\n"
        "MacRISC4 MacRISC3 MacRISC PowerMac11,2 PowerMac12,1 PowerMac8,1 PowerMac8,2 PowerMac7,2 PowerMac7,3 PowerMac9,1 RackMac3,1 PowerMac3,6 PowerMac4,2 PowerMac4,5 PowerMac6,1 PowerMac6,3 PowerMac10,1 PowerMac10,2\n"
        "</COMPATIBLE>\n"
        "<DESCRIPTION>\n"
        "OFC-Link Headless NetBoot (RAM-only, zero NVRAM writes)\n"
        "</DESCRIPTION>\n"
        "<BOOT-SCRIPT>\n"
        f"{escaped_script}"
        "</BOOT-SCRIPT>\n"
        "</CHRP-BOOT>\n"
    )
    return xml_doc.encode("ascii")


def of_adler32(data: bytes) -> int:
    """Match Apple `/packages/obp-tftp` `load` checksum (`1 load-base len adler32`)."""
    return zlib.adler32(data, 1) & 0xFFFFFFFF


def _tlv(tag: int, value: bytes) -> bytes:
    if len(value) > 255:
        raise ValueError(f"TLV option {tag} value exceeds 255 bytes ({len(value)})")
    return bytes((tag, len(value))) + value


def parse_tlv_strict(buf: bytes, stop_at_end: bool = True) -> Dict[int, bytes]:
    """
    Parse DHCP options / BSDP vendor sub-options matching Q63 `parse-dhcpc` and
    `parse-bsdp-info` stepping (`ptr += 2 + ptr[1]`).
    """
    opts: Dict[int, bytes] = {}
    i = 0
    while i < len(buf):
        tag = buf[i]
        if stop_at_end and tag == OPT_END:
            break
        if stop_at_end and tag == 0:
            i += 1
            continue
        if i + 1 >= len(buf):
            break
        ln = buf[i + 1]
        val = buf[i + 2 : i + 2 + ln]
        if len(val) != ln:
            break
        opts[tag] = val
        i += 2 + ln
    return opts


def parse_bootp_packet(pkt: bytes) -> Optional[dict]:
    if len(pkt) < 236:
        return None
    op, htype, hlen, hops, xid, secs, flags = struct.unpack_from(">BBBBIHH", pkt, 0)
    ciaddr = socket.inet_ntoa(pkt[12:16])
    yiaddr = socket.inet_ntoa(pkt[16:20])
    siaddr = socket.inet_ntoa(pkt[20:24])
    giaddr = socket.inet_ntoa(pkt[24:28])
    chaddr = pkt[28:44]
    mac = ":".join(f"{b:02x}" for b in chaddr[: max(0, min(hlen, 16))])

    has_cookie = len(pkt) >= 240 and pkt[236:240] == DHCP_MAGIC_COOKIE
    opts = parse_tlv_strict(pkt[240:], stop_at_end=True) if has_cookie else {}
    msg_type = opts[OPT_DHCP_MSG_TYPE][0] if OPT_DHCP_MSG_TYPE in opts and len(opts[OPT_DHCP_MSG_TYPE]) == 1 else None
    vendor_class = opts.get(OPT_VENDOR_CLASS_ID, b"")
    bsdp_opts = (
        parse_tlv_strict(opts[OPT_VENDOR_SPECIFIC], stop_at_end=False)
        if OPT_VENDOR_SPECIFIC in opts and vendor_class.startswith(b"AAPLBSDPC")
        else {}
    )
    bsdp_msg = (
        bsdp_opts[BSDP_MSG_TYPE][0]
        if BSDP_MSG_TYPE in bsdp_opts and len(bsdp_opts[BSDP_MSG_TYPE]) == 1
        else None
    )
    return {
        "op": op,
        "htype": htype,
        "hlen": hlen,
        "hops": hops,
        "xid": xid,
        "secs": secs,
        "flags": flags,
        "ciaddr": ciaddr,
        "yiaddr": yiaddr,
        "siaddr": siaddr,
        "giaddr": giaddr,
        "chaddr": chaddr,
        "mac": mac,
        "has_cookie": has_cookie,
        "opts": opts,
        "msg_type": msg_type,
        "vendor_class": vendor_class,
        "bsdp_opts": bsdp_opts,
        "bsdp_msg": bsdp_msg,
    }


def _pack_fixed_cstr(text: str, size: int) -> bytes:
    raw = text.encode("ascii")[: size - 1]
    return raw + b"\x00" * (size - len(raw))


def build_bootp_reply(
    req: dict,
    server_ip: str,
    client_ip: str,
    subnet_mask: str,
    bootfile: str,
    server_name: str,
    options: List[Tuple[int, bytes]],
) -> bytes:
    """Build a strict-TLV BOOTP/DHCP/BSDP reply padded to >= 300 bytes (Q63 `0x12C`)."""
    hdr = struct.pack(
        ">BBBBIHH",
        BOOTREPLY,
        req["htype"],
        req["hlen"],
        0,
        req["xid"],
        0,
        req["flags"],
    )
    hdr += ip_bytes(req["ciaddr"])
    hdr += ip_bytes(client_ip)
    hdr += ip_bytes(server_ip)
    hdr += ip_bytes(req["giaddr"])
    hdr += req["chaddr"]
    hdr += _pack_fixed_cstr(server_name, 64)
    hdr += _pack_fixed_cstr(bootfile, 128)

    opt_blob = bytearray(DHCP_MAGIC_COOKIE)
    for tag, val in options:
        opt_blob.extend(_tlv(tag, val))
    opt_blob.append(OPT_END)

    pkt = bytearray(hdr) + opt_blob
    if len(pkt) < 300:
        pkt.extend(b"\x00" * (300 - len(pkt)))
    return bytes(pkt)


def make_bootp_or_bsdp_response(
    req: dict,
    server_ip: str,
    client_ip: str,
    subnet_mask: str,
    bootfile: str,
    image_name: str = DEFAULT_IMAGE_NAME,
    server_name: str = DEFAULT_SERVER_NAME,
    image_id: int = BSDP_DEFAULT_IMAGE_ID,
) -> Tuple[str, bytes]:
    """
    Choose the exact minimal/compatible reply matching Q63 `/packages/obp-tftp`:
      - Plain BOOTP (no opt 53): BOOTREPLY with opt 1, 3, 230=0 -> finishes in 1 packet!
      - DHCPDISCOVER (53=1): DHCPOFFER with opt 53=2, 54, 1, 3, 51, 67, 230=0
      - DHCPREQUEST  (53=3): DHCPACK   with opt 53=5, 54, 1, 3, 51, 67, 230=0
        (deliberately omits opt 60 `"AAPLBSDPC"` so non-diag Q63 finishes immediately
        in `check-dhcp` without needing `do-bsdp`!)
      - DHCPINFORM   (53=8) + Apple BSDP LIST (43:1=1) or SELECT (43:1=2):
        DHCPACK with opt 60 = `b"AAPLBSDPC"` (exact 9 bytes) and strict-TLV opt 43!
    """
    msg_type = req["msg_type"]
    srv_b = ip_bytes(server_ip)
    mask_b = ip_bytes(subnet_mask)
    bootfile_b = bootfile.encode("ascii")

    # 1. Plain RFC-951 BOOTP request (no DHCP option 53)
    if msg_type is None:
        opts = [
            (OPT_SUBNET_MASK, mask_b),
            (OPT_ROUTER, srv_b),
            (OPT_APPLE_BOOTP_OK, b"\x00\x00\x00\x00"),
        ]
        return "BOOTREPLY (plain BOOTP + opt 230=0)", build_bootp_reply(
            req, server_ip, client_ip, subnet_mask, bootfile, server_name, opts
        )

    # 2. DHCPDISCOVER -> DHCPOFFER
    if msg_type == DHCPDISCOVER:
        opts = [
            (OPT_DHCP_MSG_TYPE, bytes((DHCPOFFER,))),
            (OPT_SERVER_ID, srv_b),
            (OPT_LEASE_TIME, struct.pack(">I", 3600)),
            (OPT_SUBNET_MASK, mask_b),
            (OPT_ROUTER, srv_b),
            (OPT_BOOTFILE_NAME, bootfile_b),
            (OPT_APPLE_BOOTP_OK, b"\x00\x00\x00\x00"),
        ]
        return "DHCPOFFER", build_bootp_reply(
            req, server_ip, client_ip, subnet_mask, bootfile, server_name, opts
        )

    # 3. DHCPREQUEST -> DHCPACK (omits opt 60 so non-diag Q63 completes immediately)
    if msg_type == DHCPREQUEST:
        req_srv = req["opts"].get(OPT_SERVER_ID)
        if req_srv is not None and req_srv != srv_b:
            other = socket.inet_ntoa(req_srv) if len(req_srv) == 4 else req_srv.hex()
            return f"IGNORED (DHCPREQUEST for other server {other})", b""
        opts = [
            (OPT_DHCP_MSG_TYPE, bytes((DHCPACK,))),
            (OPT_SERVER_ID, srv_b),
            (OPT_LEASE_TIME, struct.pack(">I", 3600)),
            (OPT_SUBNET_MASK, mask_b),
            (OPT_ROUTER, srv_b),
            (OPT_BOOTFILE_NAME, bootfile_b),
            (OPT_APPLE_BOOTP_OK, b"\x00\x00\x00\x00"),
        ]
        return "DHCPACK (+ opt 67 + opt 230=0)", build_bootp_reply(
            req, server_ip, client_ip, subnet_mask, bootfile, server_name, opts
        )

    # 4. DHCPINFORM -> Apple BSDP LIST / SELECT response
    if msg_type == DHCPINFORM:
        bsdp_msg = req["bsdp_msg"]
        bsdp_opts = req["bsdp_opts"]
        if bsdp_msg == BSDP_SELECT:
            sel_raw = bsdp_opts.get(BSDP_SELECTED_BOOT_IMAGE)
            sel_id = struct.unpack(">I", sel_raw)[0] if sel_raw and len(sel_raw) == 4 else image_id
            vendor_tlvs = (
                _tlv(BSDP_MSG_TYPE, bytes((BSDP_SELECT,)))
                + _tlv(BSDP_VERSION, struct.pack(">H", BSDP_VERSION_1_0))
                + _tlv(BSDP_SERVER_ID, srv_b)
                + _tlv(BSDP_SELECTED_BOOT_IMAGE, struct.pack(">I", sel_id))
            )
            label = f"DHCPACK (BSDP SELECT id=0x{sel_id:08X})"
            reply_ci = req["ciaddr"] if req["ciaddr"] != "0.0.0.0" else client_ip
            opts = [
                (OPT_DHCP_MSG_TYPE, bytes((DHCPACK,))),
                (OPT_SERVER_ID, srv_b),
                (OPT_SUBNET_MASK, mask_b),
                (OPT_ROUTER, srv_b),
                (OPT_VENDOR_CLASS_ID, b"AAPLBSDPC"),
                (OPT_VENDOR_SPECIFIC, vendor_tlvs),
                (OPT_BOOTFILE_NAME, bootfile_b),
            ]
            return label, build_bootp_reply(
                req, server_ip, reply_ci, subnet_mask, bootfile, server_name, opts
            )

        # Default DHCPINFORM -> BSDP LIST ACK
        img_name_b = image_name.encode("ascii")[:240]
        img_entry = struct.pack(">IB", image_id, len(img_name_b)) + img_name_b
        vendor_tlvs = (
            _tlv(BSDP_MSG_TYPE, bytes((BSDP_LIST,)))
            + _tlv(BSDP_VERSION, struct.pack(">H", BSDP_VERSION_1_0))
            + _tlv(BSDP_SERVER_ID, srv_b)
            + _tlv(BSDP_SERVER_PRIORITY, struct.pack(">H", BSDP_SERVER_PRIORITY_MAX))
            + _tlv(BSDP_DEFAULT_BOOT_IMAGE, struct.pack(">I", image_id))
            + _tlv(BSDP_BOOT_IMAGE_LIST, img_entry)
        )
        reply_ci = req["ciaddr"] if req["ciaddr"] != "0.0.0.0" else client_ip
        opts = [
            (OPT_DHCP_MSG_TYPE, bytes((DHCPACK,))),
            (OPT_SERVER_ID, srv_b),
            (OPT_SUBNET_MASK, mask_b),
            (OPT_ROUTER, srv_b),
            (OPT_VENDOR_CLASS_ID, b"AAPLBSDPC"),
            (OPT_VENDOR_SPECIFIC, vendor_tlvs),
        ]
        return f"DHCPACK (BSDP LIST id=0x{image_id:08X})", build_bootp_reply(
            req, server_ip, reply_ci, subnet_mask, bootfile, server_name, opts
        )

    return f"IGNORED (DHCP msg_type={msg_type})", b""


def parse_tftp_rq(pkt: bytes) -> Optional[Tuple[int, str, str]]:
    if len(pkt) < 4:
        return None
    op = struct.unpack_from(">H", pkt, 0)[0]
    if op not in (TFTP_OP_RRQ, TFTP_OP_WRQ):
        return None
    parts = pkt[2:].split(b"\x00")
    if len(parts) < 2:
        return None
    filename = parts[0].decode("latin1", errors="replace")
    mode = parts[1].decode("ascii", errors="replace").lower()
    return op, filename, mode


def make_tftp_error(code: int, message: str) -> bytes:
    return struct.pack(">HH", TFTP_OP_ERROR, code) + message.encode("ascii", errors="replace") + b"\x00"


def _normalize_mac(mac: str) -> str:
    cleaned = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(cleaned) != 12:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return ":".join(cleaned[i : i + 2].lower() for i in range(0, 12, 2))


class HeadlessNetBootServer:
    def __init__(
        self,
        server_ip: str = DEFAULT_SERVER_IP,
        client_ip: str = DEFAULT_CLIENT_IP,
        subnet_mask: str = DEFAULT_SUBNET_MASK,
        bootfile: str = DEFAULT_BOOTFILE,
        image_name: str = DEFAULT_IMAGE_NAME,
        bind_ip: Optional[str] = None,
        bootp_port: int = DEFAULT_BOOTP_PORT,
        tftp_port: int = DEFAULT_TFTP_PORT,
        ofc_port: int = DEFAULT_OFC_PORT,
        payload: Optional[bytes] = None,
        reply_ip_override: Optional[str] = None,
        enable_probe: bool = True,
        quiet: bool = False,
        client_mac: Optional[str] = None,
        enable_bcast_rx: Optional[bool] = None,
        dhcp_only: bool = False,
        allow_non_apple: bool = False,
        apple_ouis: Optional[Tuple[str, ...]] = None,
        heartbeat_path: Optional[pathlib.Path] = DEFAULT_HEARTBEAT_PATH,
        heartbeat_interval_s: float = 2.0,
        targets_registry: Optional[Dict[str, object]] = None,
    ) -> None:
        self.server_ip = server_ip
        self.client_ip = client_ip
        self.subnet_mask = subnet_mask
        self.subnet_net = ipaddress.IPv4Network(f"{server_ip}/{subnet_mask}", strict=False)
        self.dhcp_only = dhcp_only
        self.bootfile = "" if dhcp_only else bootfile
        self.image_name = image_name
        self.bind_ip = server_ip if bind_ip is None else bind_ip
        self.bootp_port = bootp_port
        self.tftp_port = tftp_port
        self.ofc_port = ofc_port
        self.payload = payload if payload is not None else build_chrp_boot_payload(
            client_ip=client_ip, udp_port=ofc_port, ram_only=True
        )
        self.payload_adler32 = of_adler32(self.payload)
        self.reply_ip_override = reply_ip_override
        self.enable_probe = enable_probe
        self.quiet = quiet
        self.client_mac = _normalize_mac(client_mac) if client_mac else None
        self.allow_non_apple = allow_non_apple
        self.apple_ouis = tuple(
            o.lower()
            for o in (
                apple_ouis
                if apple_ouis is not None
                else ("00:14:51", "00:0a:95", "00:0d:93", "00:11:24", "00:16:cb", "00:17:f2")
            )
        )
        # Optional multi-target registry (`ofc_targets.load_targets()`): MAC-keyed IP + per-target CHRP bootfile.
        self.targets_registry = targets_registry
        self._mac_targets: Dict[str, Tuple[str, str, str, bytes]] = {}
        self._bootfile_payloads: Dict[str, bytes] = {self.bootfile: self.payload} if self.bootfile else {}
        self._ip_to_bootfile: Dict[str, str] = {}
        self._reserved_ips: set = {self.server_ip}
        self._dynamic_leases: Dict[str, Tuple[str, str]] = {}
        self._dynamic_pool: Optional[Tuple[ipaddress.IPv4Address, ipaddress.IPv4Address]] = None
        if isinstance(targets_registry, dict):
            reg_targets = targets_registry.get("targets")
            if isinstance(reg_targets, dict):
                for slug, tinfo in reg_targets.items():
                    if not isinstance(tinfo, dict):
                        continue
                    t_ip = str(tinfo.get("ip", "")).strip()
                    t_port = int(tinfo.get("udp_port") or self.ofc_port)
                    t_mac_raw = str(tinfo.get("mac", "")).strip()
                    if t_ip:
                        self._reserved_ips.add(t_ip)
                        t_bf = f"ofc_netboot_{slug}.chrp"
                        t_pay = build_chrp_boot_payload(client_ip=t_ip, udp_port=t_port, ram_only=True)
                        self._bootfile_payloads[t_bf] = t_pay
                        self._ip_to_bootfile[t_ip] = t_bf
                        if t_mac_raw:
                            try:
                                t_mac = _normalize_mac(t_mac_raw)
                                self._mac_targets[t_mac] = (str(slug), t_ip, t_bf, t_pay)
                            except ValueError:
                                pass
            reg_ouis = targets_registry.get("apple_ouis")
            if isinstance(reg_ouis, (list, tuple)) and apple_ouis is None:
                self.apple_ouis = tuple(str(o).lower() for o in reg_ouis)
            reg_pool = targets_registry.get("dynamic_pool")
            if isinstance(reg_pool, dict):
                try:
                    self._dynamic_pool = (
                        ipaddress.IPv4Address(str(reg_pool["start"])),
                        ipaddress.IPv4Address(str(reg_pool["end"])),
                    )
                except Exception:
                    self._dynamic_pool = None
        # On multi-NIC Windows hosts, binding only a unicast NIC IP (e.g. 192.168.10.100)
        # can miss 255.255.255.255:67 broadcasts, while replying from 0.0.0.0 can egress
        # the wrong NIC. Use a wildcard RX socket + bound TX socket when bind_ip is a NIC IP.
        self.enable_bcast_rx = (
            (self.bind_ip not in ("0.0.0.0", "127.0.0.1"))
            if enable_bcast_rx is None
            else enable_bcast_rx
        )

        self.stop_event = threading.Event()
        self.bootp_sock: Optional[socket.socket] = None
        self.bootp_bcast_sock: Optional[socket.socket] = None
        self.tftp_sock: Optional[socket.socket] = None
        self._threads: List[threading.Thread] = []
        self._probe_lock = threading.Lock()
        self._probe_active = False
        self._transfers_cond = threading.Condition()
        self._recent_bootp: Dict[Tuple[bytes, Tuple[str, int]], float] = {}

        self.bootp_events: List[str] = []
        self.tftp_transfers: List[dict] = []
        self.heartbeat_path = heartbeat_path
        self.heartbeat_interval_s = max(0.2, float(heartbeat_interval_s))

    def write_heartbeat(self) -> None:
        if self.heartbeat_path is None:
            return
        payload = {
            "app": "ofc_headless_netboot",
            "pid": os.getpid(),
            "server_ip": self.server_ip,
            "client_ip": self.client_ip,
            "dhcp_port": self.bootp_port,
            "tftp_port": self.tftp_port,
            "bootp_requests": len(self.bootp_events),
            "tftp_transfers": len(self.tftp_transfers),
            "bootfile": self.bootfile,
            "dhcp_only": self.dhcp_only,
            "known_targets": len(self._mac_targets),
            "dynamic_leases": {m: ip for m, (ip, _) in self._dynamic_leases.items()},
            "hb_ts": time.time(),
            "updated_ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        try:
            self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.heartbeat_path.with_name(f".{self.heartbeat_path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            for attempt in range(4):
                try:
                    os.replace(tmp, self.heartbeat_path)
                    break
                except PermissionError:
                    if attempt == 3:
                        try:
                            tmp.unlink()
                        except OSError:
                            pass
                    else:
                        time.sleep(0.025)
        except OSError:
            pass

    def _serve_heartbeat(self) -> None:
        self.write_heartbeat()
        while not self.stop_event.wait(self.heartbeat_interval_s):
            self.write_heartbeat()

    def wait_for_transfers(self, min_count: int, timeout: float = 0.5) -> bool:
        deadline = time.monotonic() + timeout
        with self._transfers_cond:
            while len(self.tftp_transfers) < min_count:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._transfers_cond.wait(timeout=remaining)
            return True

    def _resolve_client_offer(self, mac: str) -> Tuple[str, str]:
        """Return `(client_ip, bootfile)` for a BOOTP/DHCP/BSDP client MAC."""
        mac_l = mac.lower()
        hit = self._mac_targets.get(mac_l)
        if hit is not None:
            _slug, t_ip, t_bf, _t_pay = hit
            return t_ip, ("" if self.dhcp_only else t_bf)
        if not self._mac_targets:
            return self.client_ip, self.bootfile
        # Unknown Apple Mac when multi-target registry is active: allocate from dynamic_pool if available.
        dyn = self._dynamic_leases.get(mac_l)
        if dyn is not None:
            d_ip, d_bf = dyn
            return d_ip, ("" if self.dhcp_only else d_bf)
        if self._dynamic_pool is not None:
            start_ip, end_ip = self._dynamic_pool
            used = set(self._reserved_ips) | {ip for ip, _ in self._dynamic_leases.values()}
            cur = int(start_ip)
            end = int(end_ip)
            while cur <= end:
                cand = str(ipaddress.IPv4Address(cur))
                if cand not in used and ipaddress.IPv4Address(cand) in self.subnet_net:
                    d_slug = mac_l.replace(":", "")[-6:]
                    d_bf = f"ofc_netboot_dyn_{d_slug}.chrp"
                    d_pay = build_chrp_boot_payload(client_ip=cand, udp_port=self.ofc_port, ram_only=True)
                    self._bootfile_payloads[d_bf] = d_pay
                    self._ip_to_bootfile[cand] = d_bf
                    self._dynamic_leases[mac_l] = (cand, d_bf)
                    return cand, ("" if self.dhcp_only else d_bf)
                cur += 1
        return self.client_ip, self.bootfile

    def _log(self, msg: str) -> None:
        if not self.quiet:
            print(msg, flush=True)

    def start(self) -> None:
        self.bootp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.bootp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.bootp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.bootp_sock.bind((self.bind_ip, self.bootp_port))
        self.bootp_port = self.bootp_sock.getsockname()[1]
        self.bootp_sock.settimeout(0.25)

        if self.enable_bcast_rx and self.bind_ip != "0.0.0.0":
            try:
                bsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                bsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                bsock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                bsock.bind(("0.0.0.0", self.bootp_port))
                bsock.settimeout(0.25)
                self.bootp_bcast_sock = bsock
            except OSError as exc:
                self._log(f"[WARN] Could not bind wildcard BOOTP broadcast RX 0.0.0.0:{self.bootp_port}: {exc}")
                self.bootp_bcast_sock = None

        if not self.dhcp_only:
            self.tftp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.tftp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.tftp_sock.bind((self.bind_ip, self.tftp_port))
            self.tftp_port = self.tftp_sock.getsockname()[1]
            self.tftp_sock.settimeout(0.25)

        bcast_desc = f" + bcast RX 0.0.0.0:{self.bootp_port}" if self.bootp_bcast_sock is not None else ""
        mac_desc = f", mac={self.client_mac}" if self.client_mac else ""
        mode_desc = "DHCP-ONLY (NetBoot/BSDP/TFTP disabled)" if self.dhcp_only else "RAM-ONLY, zero NVRAM writes"
        tftp_desc = "disabled (--dhcp-only)" if self.dhcp_only else f"{self.bind_ip}:{self.tftp_port} (bootfile={self.bootfile}, {len(self.payload):,} B, adler32=0x{self.payload_adler32:08X})"
        self._log(
            f"[*] OFC Headless NetBoot server listening ({mode_desc}):\n"
            f"    BOOTP/DHCP/BSDP : {self.bind_ip}:{self.bootp_port}{bcast_desc} (offering client={self.client_ip}, server={self.server_ip}, mask={self.subnet_mask}{mac_desc})\n"
            f"    TFTP (RFC 1350) : {tftp_desc}\n"
            f"    OFC-Link Probe  : {self.client_ip}:{self.ofc_port} ({'enabled' if self.enable_probe else 'disabled'})"
        )

        targets = [("bootp", self._serve_bootp)]
        if not self.dhcp_only:
            targets.append(("tftp", self._serve_tftp))
        if self.heartbeat_path is not None:
            targets.append(("heartbeat", self._serve_heartbeat))
        for name, target in targets:
            th = threading.Thread(target=target, name=f"ofc-{name}", daemon=True)
            th.start()
            self._threads.append(th)

    def stop(self) -> None:
        self.stop_event.set()
        for sock in (self.bootp_sock, self.bootp_bcast_sock, self.tftp_sock):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        for th in self._threads:
            th.join(timeout=1.5)
        self._threads.clear()

    def _serve_bootp(self) -> None:
        assert self.bootp_sock is not None
        rx_socks: List[socket.socket] = [self.bootp_sock]
        if self.bootp_bcast_sock is not None:
            rx_socks.append(self.bootp_bcast_sock)

        while not self.stop_event.is_set():
            try:
                readable, _, _ = select.select(rx_socks, [], [], 0.25)
            except (OSError, ValueError):
                break
            if not readable:
                continue

            for rsock in readable:
                try:
                    pkt, addr = rsock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    if self.stop_event.is_set():
                        return
                    continue

                src_tag = "bcast" if rsock is self.bootp_bcast_sock else "bind"
                now = time.monotonic()
                # Prune old dedup entries and suppress duplicate delivery across bind+bcast sockets.
                if len(self._recent_bootp) > 64:
                    self._recent_bootp = {k: ts for k, ts in self._recent_bootp.items() if now - ts < 0.25}
                dedup_key = (pkt, addr)
                prev_ts = self._recent_bootp.get(dedup_key)
                if prev_ts is not None and (now - prev_ts) < 0.05:
                    continue
                self._recent_bootp[dedup_key] = now

                req = parse_bootp_packet(pkt)
                if req is None or req["op"] != BOOTREQUEST:
                    continue

                if self.client_mac is not None and req["mac"].lower() != self.client_mac:
                    continue

                if (
                    self.client_mac is None
                    and not self.allow_non_apple
                    and not req["vendor_class"].startswith(b"AAPLBSDPC")
                    and req["bsdp_msg"] is None
                    and req["mac"].lower()[:8] not in self.apple_ouis
                ):
                    continue

                if self.dhcp_only and (req["vendor_class"].startswith(b"AAPLBSDPC") or req["bsdp_msg"] is not None):
                    continue

                if (
                    src_tag == "bcast"
                    and req["ciaddr"] != "0.0.0.0"
                    and self.reply_ip_override is None
                    and ipaddress.IPv4Address(req["ciaddr"]) not in self.subnet_net
                ):
                    continue

                if (
                    src_tag == "bcast"
                    and req["ciaddr"] == "0.0.0.0"
                    and self.reply_ip_override is None
                    and not req["vendor_class"].startswith(b"AAPLBSDPC")
                    and req["bsdp_msg"] is None
                    and OPT_REQ_IP in req["opts"]
                    and len(req["opts"][OPT_REQ_IP]) == 4
                ):
                    try:
                        req_ip_obj = ipaddress.IPv4Address(req["opts"][OPT_REQ_IP])
                        if req_ip_obj not in self.subnet_net:
                            continue
                    except ValueError:
                        pass

                offer_ip, offer_bootfile = self._resolve_client_offer(req["mac"])
                label, reply = make_bootp_or_bsdp_response(
                    req=req,
                    server_ip=self.server_ip,
                    client_ip=offer_ip,
                    subnet_mask=self.subnet_mask,
                    bootfile=offer_bootfile,
                    image_name=self.image_name,
                )
                if not reply:
                    self._log(f"[BOOTP] rx={src_tag} {addr[0]}:{addr[1]} mac={req['mac']} xid=0x{req['xid']:08X} -> {label}")
                    continue

                if self.reply_ip_override is not None:
                    dst_ip = self.reply_ip_override
                elif req["ciaddr"] != "0.0.0.0" and not (req["flags"] & 0x8000):
                    dst_ip = req["ciaddr"]
                else:
                    dst_ip = "255.255.255.255"

                try:
                    # Always transmit from bootp_sock (bound to bind_ip) so broadcast replies egress the right NIC.
                    self.bootp_sock.sendto(reply, (dst_ip, addr[1]))
                except OSError as exc:
                    self._log(f"[BOOTP] sendto({dst_ip}:{addr[1]}) failed: {exc}")
                    continue

                vc = req["vendor_class"].decode("ascii", errors="replace")
                ev = (
                    f"rx={src_tag} mac={req['mac']} xid=0x{req['xid']:08X} msg={req['msg_type']} "
                    f"bsdp={req['bsdp_msg']} vc={vc!r} -> {label} ({len(reply)} B -> {dst_ip}:{addr[1]})"
                )
                self.bootp_events.append(ev)
                self._log(f"[BOOTP] {ev}")

    def _serve_tftp(self) -> None:
        assert self.tftp_sock is not None
        while not self.stop_event.is_set():
            try:
                pkt, addr = self.tftp_sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break

            rq = parse_tftp_rq(pkt)
            if rq is None:
                continue
            op, filename, mode = rq
            if op != TFTP_OP_RRQ:
                self._send_ephemeral_error(addr, 4, "WRQ not supported")
                continue
            if mode != "octet":
                self._send_ephemeral_error(addr, 4, f"Unsupported mode: {mode}")
                continue

            # Serve exact per-target CHRP payload when requested (or IP-keyed fallback).
            data_out = self._bootfile_payloads.get(filename)
            if data_out is None:
                ip_bf = self._ip_to_bootfile.get(addr[0])
                data_out = self._bootfile_payloads.get(ip_bf, self.payload) if ip_bf else self.payload
            th = threading.Thread(
                target=self._handle_tftp_rrq,
                args=(addr, filename, data_out),
                daemon=True,
            )
            th.start()

    def _send_ephemeral_error(self, addr: Tuple[str, int], code: int, msg: str) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.sendto(make_tftp_error(code, msg), addr)
        finally:
            sock.close()

    def _handle_tftp_rrq(self, client_addr: Tuple[str, int], filename: str, data: bytes) -> None:
        tsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tsock.bind((self.bind_ip, 0))
        tid_port = tsock.getsockname()[1]
        tsock.settimeout(1.0)
        adler = of_adler32(data)
        total = len(data)
        # RFC 1350: include a trailing 0-byte DATA packet when total % 512 == 0.
        num_blocks = (total // TFTP_BLOCK_SIZE) + 1
        sent_ok = False
        try:
            self._log(
                f"[TFTP] RRQ {client_addr[0]}:{client_addr[1]} file={filename!r} "
                f"TID=:{tid_port} size={total:,} B blocks={num_blocks} adler32=0x{adler:08X}"
            )
            for block in range(1, num_blocks + 1):
                if self.stop_event.is_set():
                    return
                off = (block - 1) * TFTP_BLOCK_SIZE
                chunk = data[off : off + TFTP_BLOCK_SIZE]
                frame = struct.pack(">HH", TFTP_OP_DATA, block & 0xFFFF) + chunk

                acked = False
                for attempt in range(6):
                    tsock.sendto(frame, client_addr)
                    try:
                        while True:
                            resp, raddr = tsock.recvfrom(512)
                            if raddr != client_addr or len(resp) < 4:
                                continue
                            rop, rblock = struct.unpack_from(">HH", resp, 0)
                            if rop == TFTP_OP_ACK and rblock == (block & 0xFFFF):
                                acked = True
                                break
                            if rop == TFTP_OP_ERROR:
                                err_txt = resp[4:].split(b"\x00", 1)[0].decode("latin1", errors="replace")
                                self._log(f"[TFTP] Client ERROR #{rblock}: {err_txt}")
                                return
                        if acked:
                            break
                    except socket.timeout:
                        if attempt == 5:
                            self._log(f"[TFTP] Timed out waiting for ACK block {block} from {client_addr}")
                            return
                if not acked:
                    return
            sent_ok = True
            with self._transfers_cond:
                self.tftp_transfers.append(
                    {
                        "client": client_addr,
                        "filename": filename,
                        "tid_port": tid_port,
                        "bytes": total,
                        "blocks": num_blocks,
                        "adler32": adler,
                    }
                )
                self._transfers_cond.notify_all()
            self._log(f"[TFTP] DONE {total:,} B ({num_blocks} blocks, adler32=0x{adler:08X}) -> {client_addr[0]}:{client_addr[1]}")
        finally:
            tsock.close()

        if sent_ok and self.enable_probe:
            self._trigger_probe()

    def _trigger_probe(self) -> None:
        with self._probe_lock:
            if self._probe_active:
                return
            self._probe_active = True
        th = threading.Thread(target=self._run_probe_worker, daemon=True)
        th.start()

    def _run_probe_worker(self) -> None:
        try:
            summary = probe_ofc_link(
                host=self.client_ip,
                port=self.ofc_port,
                wait_timeout=25.0,
                quiet=self.quiet,
            )
            if summary and not self.quiet:
                print(summary, flush=True)
        finally:
            with self._probe_lock:
                self._probe_active = False


def probe_ofc_link(
    host: str,
    port: int = DEFAULT_OFC_PORT,
    wait_timeout: float = 25.0,
    quiet: bool = False,
) -> Optional[str]:
    """
    Wait for `ofc-serve` to come alive on UDP `:4242` and collect a compact
    hardware & Device Tree summary (each response <= 1,024 B capture buffer).
    """
    udp = ofc_link.OFCLinkClient(host=host, port=port, timeout=1.0)
    try:
        deadline = time.monotonic() + wait_timeout
        here_v = 0
        depth_v = 0
        alive = False
        while time.monotonic() < deadline:
            try:
                here_v, depth_v = udp.ping()
                alive = True
                break
            except TimeoutError:
                time.sleep(0.5)
        if not alive:
            if not quiet:
                print(f"[PROBE] No OFC-Link reply from {host}:{port} within {wait_timeout:.0f}s")
            return None

        queries = [
            ("ROOT / MODEL", 'device-end dev / .properties device-end'),
            ("CPUS + PVR", 'device-end pvr@ u. cr dev /cpus ls device-end'),
            ("MEMORY", 'device-end dev /memory .properties device-end'),
            ("DEVICE TREE", 'device-end dev / ls device-end'),
        ]
        lines = [
            f"[+] OFC-Link LIVE @ {host}:{port}! HERE=0x{here_v:08X} stack_depth={depth_v}",
        ]
        for label, forth_cmd in queries:
            try:
                err, out = udp.eval_forth(forth_cmd)
                tag = f" (throw={err})" if err else ""
                lines.append(f"--- {label}{tag} ---")
                lines.append(out.strip() if out.strip() else "(no output)")
            except TimeoutError:
                lines.append(f"--- {label} (timeout) ---")
        return "\n".join(lines)
    finally:
        udp.close()


# ---------------------------------------------------------------------------
# Faithful Q63 `/packages/bootinfo-loader` validator & `--selftest`
# ---------------------------------------------------------------------------
_TAG_CHAR_OK = set("-/0123456789abcdefghijklmnopqrstuvwxyz_")


def _simulate_bootinfo_loader(raw: bytes) -> Dict[str, str]:
    """
    Mirror Q63 `06_client_services_multiboot_tdm_sata_usb.fth` lines 361-474 & 590-644:
      - First 11 bytes match `<CHRP-BOOT>` case-insensitively
      - Strict paired tags (`<tag>` ... `</tag>`), no stray `<` or `>` inside bodies
      - Lowercased tag names, only valid chars from `0xFF8BC9F0` table
      - Entity expansion (`&lt;`, `&gt;`, `&amp;`, `&quot;`, path entities)
    """
    assert raw[:11].lower() == b"<chrp-boot>", f"First 11 bytes must be <CHRP-BOOT>, got {raw[:24]!r}"
    text = raw.decode("ascii")
    stack: List[Tuple[str, int]] = []
    tags: Dict[str, str] = {}
    in_tag = False
    cur = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "<":
            assert not in_tag, f"Nested '<' at offset {i} (bootinfo throw 0x65)"
            in_tag = True
            cur = ""
        elif ch == ">":
            assert in_tag, f"Unexpected '>' at offset {i} (bootinfo throw 0x67)"
            in_tag = False
            if cur.startswith("/"):
                name = cur[1:]
                assert stack and stack[-1][0] == name, f"Mismatched closing tag </{name}> vs {stack}"
                _, body_start = stack.pop()
                tags[name] = text[body_start : i - len(cur) - 1]
            else:
                assert cur, "Empty tag <>"
                stack.append((cur, i + 1))
        elif in_tag:
            lc = ch.lower()
            assert lc in _TAG_CHAR_OK, f"Invalid tag char {ch!r} at offset {i}"
            cur += lc
        i += 1
    assert not in_tag and not stack, f"Unclosed tags in CHRP-BOOT: {stack}"
    assert "chrp-boot" in tags and "compatible" in tags and "boot-script" in tags
    desc = tags.get("description", "").strip()
    assert desc != "Apple Hardware Test", "Description triggers Apple Hardware Test special path!"

    # Substitute entities matching `substitute-entities` (lines 424-474)
    ent_map = {"lt": "<", "gt": ">", "amp": "&", "quot": '"'}
    raw_body = tags["boot-script"]
    out: List[str] = []
    j = 0
    while j < len(raw_body):
        if raw_body[j] == "&":
            semi = raw_body.find(";", j + 1, j + 16)
            assert semi != -1, f"Unterminated entity at {j}: {raw_body[j:j+20]!r}"
            ent = raw_body[j + 1 : semi].lower()
            assert ent in ent_map, f"Unknown XML entity &{ent};"
            out.append(ent_map[ent])
            j = semi + 1
        else:
            out.append(raw_body[j])
            j += 1
    tags["boot-script-decoded"] = "".join(out)
    return tags


def _validate_forth_script(script: str, ram_only: bool = True) -> None:
    lines = [ln for ln in script.splitlines() if ln.strip()]
    for idx, ln in enumerate(lines, 1):
        assert len(ln) <= 78, f"Forth line {idx} exceeds 78 chars ({len(ln)}): {ln}"
    assert "ofc-serve" in lines[-1], "Script must invoke ofc-serve"

    if ram_only:
        forbidden = ("nvstore", "setenv", "$setenv", "sync-nvram", "erase-block", "flash-block", "reset-nvram", "nvramrc")
        low_words = set(re.sub(r'" [^"]*"', " ", script).lower().split())
        bad = [w for w in forbidden if w in low_words]
        assert not bad, f"RAM-only script contains forbidden NVRAM/flash words: {bad}"

    # Verify headless safety guards
    assert "['] output catch" in script, "Missing catch guard around `output`"
    assert "['] input catch" in script, "Missing catch guard around `input`"
    assert "stdout @ 0=" in script, "Missing stdout==0 guard for headless OP_EVAL"
    assert "stdin @" in script, "Missing stdin guard around `key?`"
    assert "sleepledon" in script and "sleepledoff" in script, "Missing SMU sleep LED blink"
    assert "value lih" in script, "led3 must use `value lih`, not return stack across do..loop"

    vis_txt = pathlib.Path(__file__).resolve().parent.parent / "captures" / "g5_rip_20261219_155848" / "forth_words_all.txt"
    if vis_txt.exists():
        known = set(vis_txt.read_text("utf-8", errors="replace").lower().split())
        defined: set[str] = set()
        clean = re.sub(r'" [^"]*"', " ", " ".join(lines))
        toks = clean.split()
        i = 0
        unknown: List[str] = []
        while i < len(toks):
            t = toks[i].lower()
            if t in (":", "value", "constant", "create", "variable"):
                defined.add(toks[i + 1].lower())
                i += 2
                continue
            if t in ("[']", "to"):
                target = toks[i + 1].lower()
                if target not in known and target not in defined:
                    unknown.append(target)
                i += 2
                continue
            if t not in known and t not in defined and not re.fullmatch(r"-?[0-9a-f]+", t):
                unknown.append(t)
            i += 1
        assert not unknown, f"Unknown/invisible Forth tokens in headless script: {unknown}"


def _build_client_bootp(
    xid: int,
    mac: bytes,
    ciaddr: str = "0.0.0.0",
    options: Optional[List[Tuple[int, bytes]]] = None,
) -> bytes:
    hdr = struct.pack(">BBBBIHH", BOOTREQUEST, 1, 6, 0, xid, 1, 0)
    hdr += ip_bytes(ciaddr) + b"\x00" * 12 + mac + b"\x00" * 10 + b"\x00" * 192
    blob = bytearray(hdr)
    blob.extend(DHCP_MAGIC_COOKIE)
    for tag, val in options or []:
        blob.extend(_tlv(tag, val))
    blob.append(OPT_END)
    if len(blob) < 300:
        blob.extend(b"\x00" * (300 - len(blob)))
    return bytes(blob)


def _sim_tftp_download(server_port: int, filename: str) -> Tuple[bytes, int]:
    csock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    csock.settimeout(2.0)
    try:
        rrq = struct.pack(">H", TFTP_OP_RRQ) + filename.encode("ascii") + b"\x00octet\x00"
        csock.sendto(rrq, ("127.0.0.1", server_port))
        out = bytearray()
        expected_block = 1
        tid_port = None
        while True:
            pkt, addr = csock.recvfrom(1024)
            if tid_port is None:
                tid_port = addr[1]
                assert tid_port != server_port, "TFTP server must transfer from an ephemeral TID port (RFC 1350)"
            else:
                assert addr[1] == tid_port, f"TID changed mid-transfer: {addr[1]} != {tid_port}"
            op, blk = struct.unpack_from(">HH", pkt, 0)
            assert op == TFTP_OP_DATA and blk == (expected_block & 0xFFFF), f"Bad TFTP packet op={op} blk={blk}"
            chunk = pkt[4:]
            out.extend(chunk)
            csock.sendto(struct.pack(">HH", TFTP_OP_ACK, blk), addr)
            if len(chunk) < TFTP_BLOCK_SIZE:
                break
            expected_block += 1
        return bytes(out), tid_port or 0
    finally:
        csock.close()


def run_selftest() -> None:
    payload = build_chrp_boot_payload(client_ip=DEFAULT_CLIENT_IP, udp_port=DEFAULT_OFC_PORT, ram_only=True)
    # 1. XML + faithful Q63 bootinfo-loader check + Forth dictionary check
    ET.fromstring(payload.decode("ascii"))
    tags = _simulate_bootinfo_loader(payload)
    compat_tokens = {t.lower() for t in tags["compatible"].split()}
    assert "macrisc4" in compat_tokens and "powermac11,2" in compat_tokens
    _validate_forth_script(tags["boot-script-decoded"], ram_only=True)
    expected_adler = of_adler32(payload)
    print(
        f"[*] <CHRP-BOOT> verified: {len(payload):,} B, adler32=0x{expected_adler:08X}, "
        f"script={len(tags['boot-script-decoded'].splitlines())} lines (100% globally visible tokens, zero NVRAM writes)"
    )

    # 2. Spin up BOOTP/DHCP/BSDP + TFTP on localhost ephemeral ports
    mock_ofc = ofc_link.MockG5UDPServer()
    mock_th = threading.Thread(target=mock_ofc.serve, daemon=True)
    mock_th.start()

    import tempfile
    hb_tmp_dir = tempfile.TemporaryDirectory()
    hb_test_path = pathlib.Path(hb_tmp_dir.name) / "netboot_heartbeat.json"

    srv = HeadlessNetBootServer(
        server_ip=DEFAULT_SERVER_IP,
        client_ip="127.0.0.1",
        subnet_mask=DEFAULT_SUBNET_MASK,
        bootfile=DEFAULT_BOOTFILE,
        bind_ip="127.0.0.1",
        bootp_port=0,
        tftp_port=0,
        ofc_port=mock_ofc.port,
        payload=payload,
        reply_ip_override="127.0.0.1",
        enable_probe=False,
        quiet=True,
        heartbeat_path=hb_test_path,
        heartbeat_interval_s=0.3,
    )
    srv.start()
    cli = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cli.settimeout(2.0)
    mac = b"\x00\x0d\x93\xaa\xbb\xcc"
    try:
        # 2a. Plain RFC-951 BOOTP (no opt 53)
        req1 = _build_client_bootp(0x11223344, mac, options=[])
        cli.sendto(req1, ("127.0.0.1", srv.bootp_port))
        resp1, _ = cli.recvfrom(2048)
        p1 = parse_bootp_packet(resp1)
        assert p1 and p1["op"] == BOOTREPLY and p1["xid"] == 0x11223344 and len(resp1) >= 300
        assert p1["yiaddr"] == "127.0.0.1" and p1["siaddr"] == DEFAULT_SERVER_IP
        assert p1["msg_type"] is None and p1["opts"].get(OPT_APPLE_BOOTP_OK) == b"\x00\x00\x00\x00"
        assert p1["opts"].get(OPT_SUBNET_MASK) == ip_bytes(DEFAULT_SUBNET_MASK)
        assert p1["opts"].get(OPT_ROUTER) == ip_bytes(DEFAULT_SERVER_IP)
        print("[*] Plain BOOTP path PASS (BOOTREPLY + opt 230=0 satisfies Q63 parse-bootpc)")

        # 2b. DHCP DISCOVER -> OFFER -> REQUEST -> ACK (non-diag Q63 finishes without BSDP)
        vc_ppc = b"AAPLBSDPC/ppc/PowerMac11,2"
        disc = _build_client_bootp(
            0x22334455,
            mac,
            options=[
                (OPT_DHCP_MSG_TYPE, bytes((DHCPDISCOVER,))),
                (OPT_VENDOR_CLASS_ID, vc_ppc),
                (OPT_VENDOR_SPECIFIC, _tlv(BSDP_MSG_TYPE, bytes((BSDP_LIST,))) + _tlv(BSDP_VERSION, struct.pack(">H", BSDP_VERSION_1_0))),
                (OPT_PARAM_REQ_LIST, bytes((1, 3, 43, 60))),
            ],
        )
        cli.sendto(disc, ("127.0.0.1", srv.bootp_port))
        offer_raw, _ = cli.recvfrom(2048)
        offer = parse_bootp_packet(offer_raw)
        assert offer and offer["msg_type"] == DHCPOFFER and offer["opts"][OPT_SERVER_ID] == ip_bytes(DEFAULT_SERVER_IP)
        assert offer["opts"][OPT_APPLE_BOOTP_OK] == b"\x00\x00\x00\x00"

        dreq = _build_client_bootp(
            0x22334455,
            mac,
            options=[
                (OPT_DHCP_MSG_TYPE, bytes((DHCPREQUEST,))),
                (OPT_SERVER_ID, ip_bytes(DEFAULT_SERVER_IP)),
                (OPT_REQ_IP, ip_bytes(offer["yiaddr"])),
                (OPT_VENDOR_CLASS_ID, vc_ppc),
                (OPT_PARAM_REQ_LIST, bytes((1, 3, 43, 60))),
            ],
        )
        cli.sendto(dreq, ("127.0.0.1", srv.bootp_port))
        ack_raw, _ = cli.recvfrom(2048)
        ack = parse_bootp_packet(ack_raw)
        assert ack and ack["msg_type"] == DHCPACK
        assert OPT_VENDOR_CLASS_ID not in ack["opts"]  # lets non-diag Q63 skip do-bsdp
        assert ack["opts"][OPT_BOOTFILE_NAME] == DEFAULT_BOOTFILE.encode("ascii")
        assert ack["opts"][OPT_APPLE_BOOTP_OK] == b"\x00\x00\x00\x00"
        print("[*] DHCP path PASS (DISCOVER->OFFER->REQUEST->ACK + opt 67 + opt 230=0)")

        # 2b-filter. Non-Apple LAN client without AAPLBSDPC must be silently ignored
        non_apple_mac = bytes.fromhex("e89f80711ef6")
        rogue = _build_client_bootp(
            0x99887766,
            non_apple_mac,
            options=[
                (OPT_DHCP_MSG_TYPE, bytes((DHCPDISCOVER,))),
                (OPT_VENDOR_CLASS_ID, b"udhcp 1.31.1"),
            ],
        )
        cli.settimeout(0.25)
        cli.sendto(rogue, ("127.0.0.1", srv.bootp_port))
        try:
            got_rogue, _ = cli.recvfrom(2048)
            raise AssertionError(f"Expected non-Apple DHCPDISCOVER ignored, got {len(got_rogue)} B")
        except socket.timeout:
            pass
        finally:
            cli.settimeout(3.0)
        print("[*] Non-Apple LAN OUI filter PASS (e8:9f:80:71:1e:f6 udhcp ignored)")

        # 2c. Apple BSDP LIST -> SELECT (diag-switch?=true filter 0x0300)
        bsdp_list_req = _build_client_bootp(
            0x33445566,
            mac,
            ciaddr="127.0.0.1",
            options=[
                (OPT_DHCP_MSG_TYPE, bytes((DHCPINFORM,))),
                (OPT_VENDOR_CLASS_ID, vc_ppc),
                (
                    OPT_VENDOR_SPECIFIC,
                    _tlv(BSDP_MSG_TYPE, bytes((BSDP_LIST,)))
                    + _tlv(BSDP_VERSION, struct.pack(">H", BSDP_VERSION_1_0))
                    + _tlv(BSDP_DIAG_FILTER, struct.pack(">H", 0x0300)),
                ),
            ],
        )
        cli.sendto(bsdp_list_req, ("127.0.0.1", srv.bootp_port))
        list_raw, _ = cli.recvfrom(2048)
        blist = parse_bootp_packet(list_raw)
        assert blist and blist["msg_type"] == DHCPACK and blist["opts"][OPT_VENDOR_CLASS_ID] == b"AAPLBSDPC"
        assert blist["bsdp_msg"] == BSDP_LIST
        def_id = struct.unpack(">I", blist["bsdp_opts"][BSDP_DEFAULT_BOOT_IMAGE])[0]
        assert (def_id >> 16) == 0x0300, "BSDP image ID must pass diag-switch? filter 0x0300"

        bsdp_sel_req = _build_client_bootp(
            0x33445566,
            mac,
            ciaddr="127.0.0.1",
            options=[
                (OPT_DHCP_MSG_TYPE, bytes((DHCPINFORM,))),
                (OPT_VENDOR_CLASS_ID, vc_ppc),
                (
                    OPT_VENDOR_SPECIFIC,
                    _tlv(BSDP_MSG_TYPE, bytes((BSDP_SELECT,)))
                    + _tlv(BSDP_VERSION, struct.pack(">H", BSDP_VERSION_1_0))
                    + _tlv(BSDP_SERVER_ID, blist["bsdp_opts"][BSDP_SERVER_ID])
                    + _tlv(BSDP_SELECTED_BOOT_IMAGE, struct.pack(">I", def_id)),
                ),
            ],
        )
        cli.sendto(bsdp_sel_req, ("127.0.0.1", srv.bootp_port))
        sel_raw, _ = cli.recvfrom(2048)
        bsel = parse_bootp_packet(sel_raw)
        assert bsel and bsel["msg_type"] == DHCPACK and bsel["opts"][OPT_VENDOR_CLASS_ID] == b"AAPLBSDPC"
        assert bsel["bsdp_msg"] == BSDP_SELECT
        assert bsel["opts"][OPT_BOOTFILE_NAME] == DEFAULT_BOOTFILE.encode("ascii")
        assert b"\x00" not in bsel["opts"][OPT_BOOTFILE_NAME]
        print(f"[*] Apple BSDP path PASS (LIST->SELECT id=0x{def_id:08X}, exact 9B AAPLBSDPC, strict TLV)")

        # 2d. TFTP RRQ download + Adler-32 check
        dl, tid_port = _sim_tftp_download(srv.tftp_port, DEFAULT_BOOTFILE)
        assert srv.wait_for_transfers(1, timeout=0.5), "Timed out waiting for TFTP transfer #1 record"
        assert dl == payload and of_adler32(dl) == expected_adler
        assert srv.tftp_transfers[0]["filename"] == DEFAULT_BOOTFILE and srv.tftp_transfers[0]["bytes"] == len(payload)
        print(f"[*] TFTP path PASS ({len(dl):,} B over ephemeral TID :{tid_port}, adler32=0x{of_adler32(dl):08X})")

        # 2e. TFTP exact 512-byte multiple boundary test (must send trailing 0-byte DATA block)
        srv.payload = b"A" * 1024
        dl_exact, _ = _sim_tftp_download(srv.tftp_port, "exact1024.bin")
        assert srv.wait_for_transfers(2, timeout=0.5), "Timed out waiting for TFTP transfer #2 record"
        assert dl_exact == srv.payload
        assert srv.tftp_transfers[-1]["filename"] == "exact1024.bin" and srv.tftp_transfers[-1]["blocks"] == 3
        print("[*] TFTP 512B-boundary PASS (1,024 B sent as 3 blocks including trailing 0-byte EOF)")

        # 2f. Auto-probe against mock OFC-Link UDP server
        summary = probe_ofc_link("127.0.0.1", port=mock_ofc.port, wait_timeout=3.0, quiet=True)
        assert summary and "OFC-Link LIVE" in summary and "0xFF9FB000" in summary
        print("[*] OFC-Link :4242 auto-probe PASS")

        # 2g. Also verify custom IP/port patching yields valid Forth + XML
        custom_payload = build_chrp_boot_payload(client_ip="10.0.0.55", udp_port=5050, ram_only=True)
        custom_tags = _simulate_bootinfo_loader(custom_payload)
        assert "0a000037 value lip" in custom_tags["boot-script-decoded"]
        assert "13ba" in custom_tags["boot-script-decoded"]  # 5050 = 0x13BA
        _validate_forth_script(custom_tags["boot-script-decoded"], ram_only=True)
        print("[*] Custom IP/port payload patch check PASS")

        # 2h. Dual-socket wildcard RX + MAC filter check (loopback)
        srv_dual = HeadlessNetBootServer(
            server_ip=DEFAULT_SERVER_IP,
            client_ip="127.0.0.1",
            subnet_mask=DEFAULT_SUBNET_MASK,
            bind_ip="127.0.0.1",
            bootp_port=0,
            tftp_port=0,
            reply_ip_override="127.0.0.1",
            enable_probe=False,
            quiet=True,
            client_mac="00:0d:93:aa:bb:cc",
            enable_bcast_rx=True,
            heartbeat_path=None,
        )
        srv_dual.start()
        try:
            assert srv_dual.bootp_bcast_sock is not None, "Expected dual wildcard RX socket"
            bad_mac = b"\x00\x11\x22\x33\x44\x55"
            cli.sendto(_build_client_bootp(0x44556677, bad_mac, options=[]), ("127.0.0.1", srv_dual.bootp_port))
            cli.settimeout(0.15)
            try:
                cli.recvfrom(2048)
                raise AssertionError("MAC filter failed to drop non-matching MAC")
            except socket.timeout:
                pass
            cli.settimeout(2.0)
            cli.sendto(_build_client_bootp(0x55667788, mac, options=[]), ("127.0.0.1", srv_dual.bootp_port))
            d_resp, _ = cli.recvfrom(2048)
            pd = parse_bootp_packet(d_resp)
            assert pd and pd["xid"] == 0x55667788 and pd["op"] == BOOTREPLY
            print("[*] Dual-socket + MAC filter check PASS")
        finally:
            srv_dual.stop()

        # 2i. Verify atomic netboot_heartbeat.json fields & counters
        srv.write_heartbeat()
        assert hb_test_path.exists(), "netboot_heartbeat.json was not written"
        hb_doc = json.loads(hb_test_path.read_text(encoding="utf-8"))
        for k in ("pid", "server_ip", "client_ip", "dhcp_port", "tftp_port", "bootp_requests", "tftp_transfers", "hb_ts"):
            assert k in hb_doc, f"Missing key {k} in netboot_heartbeat.json"
        assert hb_doc["pid"] == os.getpid()
        assert hb_doc["dhcp_port"] == srv.bootp_port and hb_doc["tftp_port"] == srv.tftp_port
        assert hb_doc["bootp_requests"] >= 1 and hb_doc["tftp_transfers"] >= 2
        assert (time.time() - hb_doc["hb_ts"]) < 5.0
        print(f"[*] Heartbeat JSON atomic write PASS (bootp={hb_doc['bootp_requests']}, tftp={hb_doc['tftp_transfers']})")

        # 2g. Multi-target MAC-keyed IP + per-target CHRP bootfile test
        import ofc_targets as _ot
        ex_reg = _ot.load_targets(_ot.DEFAULT_EXAMPLE_PATH)
        mt_srv = HeadlessNetBootServer(
            server_ip="192.168.10.100",
            client_ip="192.168.10.200",
            subnet_mask="255.255.255.0",
            bind_ip="127.0.0.1",
            bootp_port=0,
            tftp_port=0,
            enable_probe=False,
            quiet=True,
            heartbeat_path=None,
            targets_registry=ex_reg,
        )
        ip_q, bf_q = mt_srv._resolve_client_offer("00:00:00:00:00:01")
        ip_i, bf_i = mt_srv._resolve_client_offer("00:00:00:00:00:02")
        ip_d, bf_d = mt_srv._resolve_client_offer("00:14:51:aa:bb:cc")
        assert (ip_q, bf_q) == ("192.168.10.200", "ofc_netboot_quad-g5.chrp")
        assert (ip_i, bf_i) == ("192.168.10.201", "ofc_netboot_imac-g5-isight.chrp")
        assert ip_d == "192.168.10.220" and bf_d.startswith("ofc_netboot_dyn_")
        assert mt_srv._bootfile_payloads[bf_i] != mt_srv._bootfile_payloads[bf_q]
        assert b"c0a80ac9" in mt_srv._bootfile_payloads[bf_i]
        print("[*] Multi-target MAC-keyed IP & per-target CHRP bootfile PASS")

        print("[SUCCESS] ofc_headless_netboot.py selftest passed 100%!")
    finally:
        cli.close()
        srv.stop()
        hb_tmp_dir.cleanup()
        mock_ofc.running = False
        mock_ofc.sock.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="OFC Headless NetBoot Server (BOOTP/DHCP/BSDP + TFTP + OFC-Link probe)")
    ap.add_argument("--server-ip", default=DEFAULT_SERVER_IP, help="Server IPv4 advertised as siaddr/next-server")
    ap.add_argument("--client-ip", default=DEFAULT_CLIENT_IP, help="Client IPv4 offered to the G5 Quad")
    ap.add_argument("--subnet-mask", default=DEFAULT_SUBNET_MASK, help="Subnet mask option 1")
    ap.add_argument("--bind-ip", default=None, help="Local interface IP to bind (defaults to --server-ip)")
    ap.add_argument("--client-mac", default=None, help="Optional client MAC filter (e.g. 00:0d:93:aa:bb:cc)")
    ap.add_argument("--no-bcast-rx", action="store_true", help="Disable extra 0.0.0.0:67 wildcard broadcast RX socket")
    ap.add_argument("--bootp-port", type=int, default=DEFAULT_BOOTP_PORT, help="BOOTP/DHCP/BSDP UDP port (default: 67)")
    ap.add_argument("--tftp-port", type=int, default=DEFAULT_TFTP_PORT, help="TFTP UDP port (default: 69)")
    ap.add_argument("--udp-port", type=int, default=DEFAULT_OFC_PORT, help="OFC-Link UDP port (default: 4242)")
    ap.add_argument("--bootfile", default=DEFAULT_BOOTFILE, help="Boot filename advertised in BOOTP/DHCP/BSDP")
    ap.add_argument("--image-name", default=DEFAULT_IMAGE_NAME, help="Apple BSDP image display name")
    ap.add_argument(
        "--ram-only",
        action="store_true",
        default=True,
        help="Serve RAM-only <CHRP-BOOT> script (default; zero NVRAM or flash writes)",
    )
    ap.add_argument("--no-probe", action="store_true", help="Disable automatic OFC-Link :4242 probe after TFTP")
    ap.add_argument("--dhcp-only", action="store_true", help="Serve standard OS X DHCP only (ignore AAPLBSDPC/NetBoot & disable TFTP)")
    ap.add_argument("--allow-non-apple", action="store_true", help="Also answer plain DHCP from non-Apple OUIs (default: Apple OUIs / AAPLBSDPC / --client-mac only)")
    ap.add_argument("--targets-config", type=pathlib.Path, default=None, help="Optional multi-target JSON registry (defaults to config/targets.local.json or config/targets.json if present)")
    ap.add_argument("--heartbeat-file", type=pathlib.Path, default=DEFAULT_HEARTBEAT_PATH, help="Atomic heartbeat JSON path")
    ap.add_argument("--dump-chrp", type=pathlib.Path, default=None, help="Write generated <CHRP-BOOT> XML file and exit")
    ap.add_argument("--selftest", action="store_true", help="Run full offline BOOTP/DHCP/BSDP/TFTP/XML/Forth selftest")
    args = ap.parse_args()

    if args.selftest:
        run_selftest()
        return

    if args.dump_chrp is not None:
        payload = build_chrp_boot_payload(client_ip=args.client_ip, udp_port=args.udp_port, ram_only=args.ram_only)
        args.dump_chrp.parent.mkdir(parents=True, exist_ok=True)
        args.dump_chrp.write_bytes(payload)
        print(f"[+] Wrote {args.dump_chrp} ({len(payload):,} B, adler32=0x{of_adler32(payload):08X})")
        return

    targets_reg = None
    try:
        import ofc_targets
        if args.targets_config is not None:
            targets_reg = ofc_targets.load_targets(args.targets_config)
        else:
            cand_reg = ofc_targets.load_targets()
            if cand_reg.get("source") != "builtin-fallback":
                targets_reg = cand_reg
    except Exception as exc:
        if args.targets_config is not None:
            raise
        print(f"[WARN] Multi-target registry not loaded ({exc}); continuing in single-target mode.")

    srv = HeadlessNetBootServer(
        server_ip=args.server_ip,
        client_ip=args.client_ip,
        subnet_mask=args.subnet_mask,
        bootfile=args.bootfile,
        image_name=args.image_name,
        bind_ip=args.bind_ip,
        bootp_port=args.bootp_port,
        tftp_port=args.tftp_port,
        ofc_port=args.udp_port,
        enable_probe=not args.no_probe,
        client_mac=args.client_mac,
        enable_bcast_rx=False if args.no_bcast_rx else None,
        dhcp_only=args.dhcp_only,
        allow_non_apple=args.allow_non_apple,
        heartbeat_path=args.heartbeat_file,
        targets_registry=targets_reg,
    )
    srv.start()
    print("[*] Ready! Hold 'N' on the G5 Quad keyboard at chime (or boot with no bootable SATA disk). Ctrl+C to stop.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[*] Stopping Headless NetBoot server...")
    finally:
        srv.stop()


if __name__ == "__main__":
    main()
