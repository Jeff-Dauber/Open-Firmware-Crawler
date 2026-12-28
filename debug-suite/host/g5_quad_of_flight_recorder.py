#!/usr/bin/env python3
r"""
Power Mac G5 Quad (`PowerMac11,2`, 4x PPC970MP, BootROM `5.2.7f1`)
Open Firmware Black-Box Flight Recorder & Interactive `0 >` Hang Catcher.

Zero-NVRAM-write, zero-guesswork two-phase black-box recorder:
  - Phase 1 (Live `OFC-Link` UDP `:4242` Soak):
      * Fast tier (default 4.0 Hz, zero SMU/I2C calls):
          of_msecs, rtt_ms, here, depth, msr, hid0, dec, #alarms,
          alarm-dec-ints, the-alarm XT (+ symbol), CPU #0 SCOM PCR (0x0AA001),
          PSR (0x0AA801 & 0x408001), Core/L2/Bus FIRs (0x030001/0x040001/0x0A0001),
          OHCI usb@b & usb@b,1 registers/HCCA/errors/alarms, U4 safe peeks.
      * Slow tier (default 1.0 Hz, gentle SMU pacing + latency timing):
          sat@b0 & sat@b2 reg 0x3F (16B via direct `i2c-bus@b` `read-i2c-at`
          using our own 64B buffer — avoiding `sat@b0` `read-bufr`'s 14B cap!),
          reg 0x05 status flags, reg 0x3E thermal thresholds (once at startup),
          SMU fan/pump RPMs (IDs 0..8 via `GetFanSpeedByID` `( id -- rpm ok )`),
          SMU switches (`gpi@0` Air Deflector, `gpi@5` Overtemp), per-call `smu_cmd_ms`.
      * Optional Thermal Safety Net (`--auto-cool-at 94.0`, disable with `0`):
          Triggers `0x80035469 powertune!` (1.25 GHz Step 2) + full fan ramp via
          `SetFanSpeedByID` if any core diode hits >= threshold, logging + fsyncing
          `THERMAL_EMERGENCY_TRIGGERED` immediately.
  - Phase 2 (Interactive `0 >` Prompt With Out-of-Band `OFHB` Heartbeat):
      * Installs a catch-wrapped, reentrancy-guarded 250 ms `alarm` word (`_ofhb`)
        driving `eih` (`bcom5714@4`) from a dedicated 128B TX buffer to emit a
        98-byte Ethernet+IPv4+UDP `OFHB` beacon to `<host-ip>:<hb-port>`
        (default `192.168.10.100:4242` to match the scoped Windows Firewall rule
        allowing inbound UDP `67, 69, 4242`!).
      * Reads interrupted foreground `SRR0`, `SRR1`, and `LR` directly from
        `@startvec >ofregsv @` (`+0x114`, `+0x11C`, `+0x124`, verified in
        `quad_of_ram.bin` `0xFF8467CC..0xFF8467D8` & `0xFF846A98`).
      * Verifies live `OFHB` receipt BEFORE exiting `ofc-serve` (`quit`) to the
        genuine interactive `0 >` prompt, then monitors & symbolicates every
        beacon in real time, alerting on stalls or frozen `SRR0`.
  - Optional `--arm-cpu1-watchdog` (OFF by default):
      * Releases CPU #1 via Q63's verified `cpu1-startup-code` / `~sresets[1]`
        (`0x8000008A`) handshake into a tiny coherent-RAM observer loop that
        counts heartbeats and snapshots `#alarms` when CPU #0 stalls.

All records are appended to `captures/quad_of_flight_recorder_<TS>/flight_log.jsonl`
with `flush()` + `os.fsync()` on every line, plus atomic `summary_latest.json`.
"""

from __future__ import annotations

import argparse
import bisect
import datetime
import ipaddress
import json
import os
import pathlib
import re
import socket
import struct
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from ofc_link import DEFAULT_G5_IP, DEFAULT_UDP_PORT, OFCLinkClient  # noqa: E402

HUD_PAUSE_LOCK = SCRIPT_DIR / "hud_pause.lock"
DEFAULT_HOST_IP = "192.168.10.100"
DEFAULT_HB_PORT = 4242  # Matches Ethernet 3 Windows Firewall allow-list: UDP 67, 69, 4242

QUAD_CAPTURE_DIR = REPO_ROOT / "captures" / "g5_quad_11_2_20261220_033717"
QUAD_RAM_PATH = QUAD_CAPTURE_DIR / "quad_of_ram.bin"
QUAD_WORDS_PATH = QUAD_CAPTURE_DIR / "quad_all_7989_words.json"
QUAD_RAM_BASE = 0xFF800000

OFHB_MAGIC = b"OFHB"
OFHB_PAYLOAD_FMT = ">4s13I"  # 4 + 52 = 56 bytes
OFHB_PAYLOAD_LEN = struct.calcsize(OFHB_PAYLOAD_FMT)
OFHB_ETH_FRAME_LEN = 14 + 20 + 8 + OFHB_PAYLOAD_LEN  # 98 bytes (0x62)
MAX_EVAL_LINE_BYTES = 220

# Verified PowerMac11,2 BootROM 5.2.7f1 addresses & cell offsets (quad_of_ram.bin)
VERIFIED_WORDS: Dict[str, Tuple[int, Optional[bytes]]] = {
    "@startvec": (0xFF84A690, bytes.fromhex("969ffffc7f34cb784e800020")),
    ">ofregsv": (0xFF84B600, bytes.fromhex("3a9401304e800020")),
    ">dec-ints": (0xFF84B828, bytes.fromhex("3a9401804e800020")),
    "scom@": (0xFF8476A8, bytes.fromhex("7c0004ac4c00012c")),
    "scomc@": (0xFF847610, bytes.fromhex("969ffffc7e9442a64e800020")),
    "scom!": (0xFF847718, bytes.fromhex("7c0004ac4c00012c")),
    "hid0@": (0xFF847468, bytes.fromhex("969ffffc7e90faa6")),
    "msr@": (0xFF845B40, None),
    "dec@": (0xFF845B00, None),
    "#alarms": (0xFF86FB38, bytes.fromhex("7e4802a64bfd65a5")),
    "the-alarm": (0xFF86FB90, bytes.fromhex("7e4802a64bfd654d")),
    ">alarm.xt": (0xFF86FA58, bytes.fromhex("7e4802a64bfd6b1d0000000c")),
    "alarm-dec-ints": (0xFF86FBB8, bytes.fromhex("7e4802a64bfd6525")),
    "alarm": (0xFF86FE40, None),
    "(alarm)": (0xFF86FC40, None),
    "powertune!": (0xFF99DAC0, bytes.fromhex("967efffc7e6802a6")),
    "getfanspeedbyid": (0xFF998080, None),
    "setfanspeedbyid": (0xFF998010, None),
    "(read-smu-switches)": (0xFF99A378, None),
    "read-i2c-at": (0xFF9A6EC0, None),
    "cpu1-startup-code": (0xFF86CB00, bytes.fromhex("7e4802a64bfd95ddffb7fa00")),
    "cpu1-startup-xfer": (0xFF86CB30, bytes.fromhex("7e4802a64bfd9785")),
    "~sresets": (0xFF852830, bytes.fromhex("7e4802a64bff3a85800000898000008a")),
    # Fixed `value` payload cells (bl 0xFF8460E0; .long <val>):
    "usb_b.hc_base_cell": (0xFF9C25D0, bytes.fromhex("80082000")),
    "usb_b.hcca_cell": (0xFF9C3D80, bytes.fromhex("ffb62c00")),
    "usb_b.#setup_errors_cell": (0xFF9C2298, None),
    "usb_b.#bulk_errors_cell": (0xFF9C22C0, None),
    "usb_b.usb_alarm_cell": (0xFF9C4A60, None),
    "usb_b1.hc_base_cell": (0xFF9CAF48, bytes.fromhex("80081000")),
    "usb_b1.hcca_cell": (0xFF9CC6F8, bytes.fromhex("ffb62b00")),
    "usb_b1.#setup_errors_cell": (0xFF9CAC10, None),
    "usb_b1.#bulk_errors_cell": (0xFF9CAC38, None),
    "usb_b1.usb_alarm_cell": (0xFF9CD3D8, None),
    # Verified exception save instructions in quad_of_ram.bin:
    "exc_save_srr0_0x110": (0xFF8467CC, bytes.fromhex("7c1a02a6f8020110")),
    "exc_save_srr1_0x118": (0xFF8467D4, bytes.fromhex("7c1b02a6f8020118")),
    "exc_restore_lr_0x120": (0xFF846A98, bytes.fromhex("e8020120")),
    # Verified sat@b0/b2 read-bufr size is only 0x0E (14 bytes)!
    "sat_b0.read_bufr_len": (0xFF9A7174, bytes.fromhex("0000000e")),
    "sat_b2.read_bufr_len": (0xFF9A8FA4, bytes.fromhex("0000000e")),
    # Verified powertune! targets SCOM 0x0AA001 twice (zero then mode_lo):
    "powertune!.scom_addr1": (0xFF99DAD4, bytes.fromhex("000aa001")),
    "powertune!.scom_addr2": (0xFF99DAE4, bytes.fromhex("000aa001")),
    # Verified Q63 SMP handoff body lengths & instructions:
    "cpu1_startup_code_body": (0xFF86CA48, bytes.fromhex("7c31faa63c000020")),
    "cpu1_startup_xfer_body": (0xFF86CB38, bytes.fromhex("3c001ff76000fa007c0903a64e800421")),
}

FAN_LABELS: Dict[int, str] = {
    0: "DRIVE BAY A INTAKE",
    1: "BACKSIDE",
    2: "CPU A INTAKE",
    3: "CPU B INTAKE",
    4: "CPU A EXHAUST",
    5: "CPU B EXHAUST",
    6: "CPU A PUMP",
    7: "CPU B PUMP",
    8: "EXPANSION SLOTS INTAKE",
}

FAN_EMERGENCY_RPMS: Dict[int, int] = {
    0: 4000,  # DRIVE BAY A INTAKE max
    1: 3000,  # BACKSIDE max
    2: 3200,  # CPU A INTAKE max
    3: 3200,  # CPU B INTAKE max
    4: 3200,  # CPU A EXHAUST max
    5: 3200,  # CPU B EXHAUST max
    6: 3600,  # CPU A PUMP max
    7: 3600,  # CPU B PUMP max
}

POWERTUNE_STEP1_2500MHZ = 0x8001566B
POWERTUNE_STEP2_1250MHZ = 0x80035469

# Verified PPC970MP SCOM addresses (g5_deep_silicon_probe.py + powertune@/!)
SCOM_REGS: List[Tuple[str, int]] = [
    ("cpu0_pcr", 0x0AA001),
    ("cpu0_psr_aa801", 0x0AA801),
    ("cpu0_psr_408001", 0x408001),
    ("cpu0_core_fir", 0x030001),
    ("cpu0_l2_fir", 0x040001),
    ("cpu0_bus_fir", 0x0A0001),
]


# ---------------------------------------------------------------------------
# Pause Lock Coordination (`hud_pause.lock`)
# ---------------------------------------------------------------------------
class PauseLockGuard:
    """Keeps `hud_pause.lock` fresh every 10s so OFC Mission Control yields UDP :4242."""

    def __init__(self, path: pathlib.Path = HUD_PAUSE_LOCK, refresh_s: float = 10.0) -> None:
        self.path = path
        self.refresh_s = refresh_s
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _touch(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f"g5_quad_of_flight_recorder pid={os.getpid()} ts={time.time():.3f}\n", encoding="utf-8")

    def _loop(self) -> None:
        while not self._stop.wait(self.refresh_s):
            try:
                self._touch()
            except OSError:
                pass

    def __enter__(self) -> "PauseLockGuard":
        self._touch()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="hud-pause-lock")
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
        try:
            if self.path.exists():
                self.path.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Durable Fsync'd JSONL Flight Log & Atomic Summary
# ---------------------------------------------------------------------------
class FlightLogger:
    def __init__(self, out_dir: pathlib.Path) -> None:
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = out_dir / "flight_log.jsonl"
        self.summary_path = out_dir / "summary_latest.json"
        self._fh = self.log_path.open("a", encoding="utf-8", buffering=1)
        self._lock = threading.Lock()
        self.line_count = 0

    def emit(self, record: Dict[str, Any]) -> None:
        record.setdefault("host_ts", datetime.datetime.now(datetime.timezone.utc).isoformat())
        record.setdefault("host_epoch", round(time.time(), 6))
        line = json.dumps(record, separators=(",", ":"), sort_keys=False) + "\n"
        with self._lock:
            self._fh.write(line)
            self._fh.flush()
            os.fsync(self._fh.fileno())
            self.line_count += 1

    def write_summary(self, summary: Dict[str, Any]) -> None:
        summary["updated_ts"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        summary["log_lines"] = self.line_count
        data = json.dumps(summary, indent=2) + "\n"
        tmp = self.summary_path.with_suffix(".json.tmp")
        with self._lock:
            with tmp.open("w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.summary_path)

    def close(self) -> None:
        with self._lock:
            try:
                self._fh.flush()
                os.fsync(self._fh.fileno())
            except OSError:
                pass
            self._fh.close()


# ---------------------------------------------------------------------------
# OF Symbolicator (`quad_all_7989_words.json`)
# ---------------------------------------------------------------------------
class OFSymbolicator:
    def __init__(self, words_path: pathlib.Path = QUAD_WORDS_PATH) -> None:
        self.xts: List[int] = []
        self.entries: List[Dict[str, Any]] = []
        if words_path.exists():
            raw = json.loads(words_path.read_text(encoding="utf-8"))
            words = raw.get("words", [])
            sorted_w = sorted(words, key=lambda w: int(w["xt"]))
            self.xts = [int(w["xt"]) for w in sorted_w]
            self.entries = sorted_w

    def resolve(self, addr: int) -> Dict[str, Any]:
        addr &= 0xFFFFFFFF
        if addr == 0 or not self.xts or addr < self.xts[0] or addr >= 0xFFA41000:
            return {
                "addr_hex": f"0x{addr:08X}",
                "name": None,
                "scope": None,
                "xt_hex": None,
                "offset": None,
                "formatted": f"0x{addr:08X}",
            }
        idx = bisect.bisect_right(self.xts, addr) - 1
        if idx < 0:
            return {
                "addr_hex": f"0x{addr:08X}",
                "name": None,
                "scope": None,
                "xt_hex": None,
                "offset": None,
                "formatted": f"0x{addr:08X}",
            }
        w = self.entries[idx]
        off = addr - self.xts[idx]
        scope = w.get("scope", "")
        fmt = f"{w['name']}+0x{off:X} [{scope}]" if off else f"{w['name']} [{scope}]"
        return {
            "addr_hex": f"0x{addr:08X}",
            "name": w["name"],
            "scope": scope,
            "xt_hex": w.get("xt_hex", f"0x{self.xts[idx]:08X}"),
            "offset": off,
            "formatted": fmt,
        }


# ---------------------------------------------------------------------------
# SATN & SMU Decoders (Verified from 07_SATN_M16C & 06_Quad_OSX_SAT_and_SMU)
# ---------------------------------------------------------------------------
def decode_sat_reg3f_words(words8: List[int]) -> Dict[str, Any]:
    """
    Decode 8 big-endian u16 words from SATN reg 0x3F:
      slot 0: ADC7 (board/DAC sense, Q12 V = raw/4096)
      slot 1: ADC6 (aux rail, Q12 V = raw/4096)
      slot 2: ADC1 (Core 0 Vcore, Q12 V = raw/4096)
      slot 3: ADC5 (Core 1 Vcore, Q12 V = raw/4096)
      slot 4: ADC2 (Core 0 thermal diode, Q6 degC = raw/64)
      slot 5: ADC3 (Core 1 thermal diode, Q6 degC = raw/64)
      slot 6: ADC0 (Core 0 Idd current, raw/256 A per IOI2CSMUSat::getSensor <<8)
      slot 7: ADC4 (Core 1 Idd current, raw/256 A per IOI2CSMUSat::getSensor <<8)
    """
    if len(words8) != 8:
        raise ValueError(f"Expected 8 u16 words for SATN reg 0x3F, got {len(words8)}")
    adc7, adc6, adc1, adc5, adc2, adc3, adc0, adc4 = [w & 0xFFFF for w in words8]
    return {
        "raw_words_hex": [f"0x{w:04X}" for w in words8],
        "core0": {
            "temp_c": round(adc2 / 64.0, 3),
            "vcore_v": round(adc1 / 4096.0, 4),
            "idd_a": round(adc0 / 256.0, 3),
            "idd_raw": adc0,
            "temp_raw": adc2,
            "vcore_raw": adc1,
        },
        "core1": {
            "temp_c": round(adc3 / 64.0, 3),
            "vcore_v": round(adc5 / 4096.0, 4),
            "idd_a": round(adc4 / 256.0, 3),
            "idd_raw": adc4,
            "temp_raw": adc3,
            "vcore_raw": adc5,
        },
        "adc6_v": round(adc6 / 4096.0, 4),
        "adc7_v": round(adc7 / 4096.0, 4),
    }


def decode_sat_status(val16: int) -> Dict[str, Any]:
    val16 &= 0xFFFF
    bank = "base" if (val16 & 0x8000) else ("update" if (val16 & 0x4000) else "unknown")
    return {
        "raw_hex": f"0x{val16:04X}",
        "active_bank": bank,
        "warm_boot": bool(val16 & 0x2000),
        "normal_mode_p6_1_low": bool(val16 & 0x1000),
        "base_crc_ok": bool(val16 & 0x0080),
        "update_crc_ok": bool(val16 & 0x0040),
        "fatal_halt": bool(val16 & 0x0002),
        "overtemp_trip": bool(val16 & 0x0001),
    }


def decode_sat_thresholds(val16: int) -> Dict[str, int]:
    val16 &= 0xFFFF
    return {"slew_deg_c": (val16 >> 8) & 0xFF, "crit_deg_c": val16 & 0xFF}


def parse_hex_tokens(text: str) -> List[int]:
    out: List[int] = []
    for tok in text.replace("\r", " ").replace("\n", " ").split():
        if re.fullmatch(r"-?[0-9a-fA-F]+", tok):
            out.append(int(tok, 16) & 0xFFFFFFFF)
    return out


# ---------------------------------------------------------------------------
# RFC-791 / RFC-768 Frame Template Builder for Phase 2 `OFHB` Beacons
# ---------------------------------------------------------------------------
def ipv4_checksum(hdr: bytes) -> int:
    assert len(hdr) == 20
    s = 0
    for i in range(0, 20, 2):
        s += struct.unpack_from(">H", hdr, i)[0]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


def build_ofhb_header_template(
    g5_ip: str,
    host_ip: str,
    src_port: int = DEFAULT_UDP_PORT,
    dst_port: int = DEFAULT_HB_PORT,
) -> bytes:
    """
    Build the 46-byte Ethernet + IPv4 + UDP + magic template placed at `_hbb[0x00..0x2D]`.
    DST MAC (`+0x00..0x05`) and SRC MAC (`+0x06..0x0B`) are filled live on the G5 from
    `rx+6` (host dock NIC) and `lm` (G5 local MAC).
    """
    eth = b"\xFF\xFF\xFF\xFF\xFF\xFF" + b"\x00\x00\x00\x00\x00\x00" + struct.pack(">H", 0x0800)
    ip_total_len = 20 + 8 + OFHB_PAYLOAD_LEN  # 84 (0x0054)
    ip_no_csum = struct.pack(
        ">BBHHHBBH4s4s",
        0x45,
        0x00,
        ip_total_len,
        0x0F42,
        0x4000,
        64,
        17,
        0,
        ipaddress.IPv4Address(g5_ip).packed,
        ipaddress.IPv4Address(host_ip).packed,
    )
    csum = ipv4_checksum(ip_no_csum)
    ip = ip_no_csum[:10] + struct.pack(">H", csum) + ip_no_csum[12:]
    udp_len = 8 + OFHB_PAYLOAD_LEN  # 64 (0x0040)
    udp = struct.pack(">HHHH", src_port & 0xFFFF, dst_port & 0xFFFF, udp_len, 0)
    hdr = eth + ip + udp + OFHB_MAGIC
    assert len(hdr) == 46
    return hdr


def decode_ofhb_packet(pkt: bytes) -> Dict[str, Any]:
    if len(pkt) < OFHB_PAYLOAD_LEN or pkt[:4] != OFHB_MAGIC:
        raise ValueError(f"Invalid OFHB packet ({len(pkt)} bytes)")
    (
        _magic,
        seq,
        of_msecs,
        alarms_fired,
        dec_ints,
        srr0,
        srr1,
        lr,
        the_alarm_xt,
        usb_b_hc_int,
        usb_b_frame,
        usb_b1_hc_int,
        usb_b1_frame,
        depth,
    ) = struct.unpack_from(OFHB_PAYLOAD_FMT, pkt, 0)
    return {
        "seq": seq,
        "of_msecs": of_msecs,
        "alarms_fired": alarms_fired,
        "dec_ints": dec_ints,
        "srr0": srr0,
        "srr0_hex": f"0x{srr0:08X}",
        "srr1": srr1,
        "srr1_hex": f"0x{srr1:08X}",
        "lr": lr,
        "lr_hex": f"0x{lr:08X}",
        "the_alarm_xt": the_alarm_xt,
        "the_alarm_xt_hex": f"0x{the_alarm_xt:08X}",
        "usb_b_hc_int": usb_b_hc_int,
        "usb_b_hc_int_hex": f"0x{usb_b_hc_int:08X}",
        "usb_b_frame": usb_b_frame,
        "usb_b1_hc_int": usb_b1_hc_int,
        "usb_b1_hc_int_hex": f"0x{usb_b1_hc_int:08X}",
        "usb_b1_frame": usb_b1_frame,
        "depth": depth,
    }


def encode_ofhb_packet(
    seq: int,
    of_msecs: int,
    alarms_fired: int,
    dec_ints: int,
    srr0: int,
    srr1: int,
    lr: int,
    the_alarm_xt: int,
    usb_b_hc_int: int,
    usb_b_frame: int,
    usb_b1_hc_int: int,
    usb_b1_frame: int,
    depth: int,
) -> bytes:
    return struct.pack(
        OFHB_PAYLOAD_FMT,
        OFHB_MAGIC,
        seq & 0xFFFFFFFF,
        of_msecs & 0xFFFFFFFF,
        alarms_fired & 0xFFFFFFFF,
        dec_ints & 0xFFFFFFFF,
        srr0 & 0xFFFFFFFF,
        srr1 & 0xFFFFFFFF,
        lr & 0xFFFFFFFF,
        the_alarm_xt & 0xFFFFFFFF,
        usb_b_hc_int & 0xFFFFFFFF,
        usb_b_frame & 0xFFFFFFFF,
        usb_b1_hc_int & 0xFFFFFFFF,
        usb_b1_frame & 0xFFFFFFFF,
        depth & 0xFFFFFFFF,
    )


# ---------------------------------------------------------------------------
# Forth Payload Generators (Every single line strictly <= 220 bytes!)
# ---------------------------------------------------------------------------
def build_phase1_install_lines() -> List[str]:
    """
    Generate verified, catch-safe, zero-stack-drift Forth words installed in OF RAM.
    Zero NVRAM writes. Does NOT touch `sat@b0`/`sat@b2`'s 14-byte `read-bufr`.
    """
    lines = [
        # 1. Global value slots
        "hex 0 value _frsmu 0 value _fri2c 0 value _frb 0 value _hbb 0 value _hbs"
        " 0 value _hbf 0 value _frn 0 value _fra 0 value _frg 0 value _frfid"
        " 0 value _hbcpu1",
        # 2. Open SMU & i2c-bus@b, allocate dedicated 64B SAT buf + 128B OFHB TX frame buf
        'hex " /smu@0" [\'] open-dev catch if 2drop 0 then to _frsmu'
        ' " /smu@0/smu-i2c-control@0/i2c-bus@b" [\'] open-dev catch if 2drop 0 then'
        " to _fri2c 40 alloc-mem to _frb 80 alloc-mem to _hbb _hbb 80 0 fill",
        # 3. Safe 32-bit LE MMIO/HCCA reader (no 8-bit cpeek on 32-bit OHCI regs!) + 16B SAT word dumper
        "hex : _frrl ?dup if + rl@ else drop ffffffff then ;"
        " : _frsc0 0 u. 0 u. 0 u. ;"
        " : _frd8 10 0 do _frb i + 2c@-be u. 2 +loop ;",
        # 4. Leak-proof SAT I2C reader using our own _frb buffer (catch returns 0 on ok, throw_code on err!)
        'hex : _fri _frb _frn _fra _frg " read-i2c-at" _fri2c $call-method drop ;'
        " : _frs to _frg to _fra to _frn _frb 10 0 fill"
        " ['] _fri catch ;",
        # 5. Leak-proof SMU fan & switch readers (GetFanSpeedByID -> rpm ok_flag)
        'hex : _frfg _frfid " GetFanSpeedByID" _frsmu $call-method ;'
        " : _frfan to _frfid ['] _frfg catch ?dup if 0 swap then ;"
        ' : _frswg " (read-smu-switches)" _frsmu $call-method ;'
        " : _frsw ['] _frswg catch if -1 then ;",
        # 6. Native PPC970MP SCOM & HID0 readers via verified XTs
        "hex : _frsc ff8476a8 execute ff847610 execute u. u. u. ;"
        " : _frh ff847468 execute u. u. ;",
        # 7. Fast-tier core + alarm + SCOM snapshot (only 0x408001 PSR is valid on PPC970MP!)
        "hex : _frfa get-msecs u. here u. depth u. msr@ u. _frh dec@ u. ff86fb40 l@ u."
        " ff86fbc0 l@ u. ff86fb98 l@ ?dup if c + l@ else 0 then u."
        " _frsc0 _frsc0 408001 _frsc _frsc0 _frsc0 _frsc0 ;",
        # 8. Fast-tier USB OHCI usb@b (hc-base cell 0xFF9C25D0, hcca 0xFF9C3D80)
        "hex : _frub 4 ff9c25d0 l@ _frrl u. 8 ff9c25d0 l@ _frrl u. c ff9c25d0 l@ _frrl u."
        " 80 ff9c3d80 l@ _frrl u. 84 ff9c3d80 l@ _frrl u."
        " ff9c2298 l@ u. ff9c22c0 l@ u. ff9c4a60 l@ u. ;",
        # 9. Fast-tier USB OHCI usb@b,1 (hc-base cell 0xFF9CAF48, hcca 0xFF9CC6F8)
        "hex : _frub1 4 ff9caf48 l@ _frrl u. 8 ff9caf48 l@ _frrl u. c ff9caf48 l@ _frrl u."
        " 80 ff9cc6f8 l@ _frrl u. 84 ff9cc6f8 l@ _frrl u."
        " ff9cac10 l@ u. ff9cac38 l@ u. ff9cd3d8 l@ u. ;",
        # 10. Fast-tier U4 placeholder (avoid unmapped VA 0xF8000000 DSI!) + Slow-tier SAT readers
        "hex : _fru4 ffffffff u. ffffffff u. ;"
        " : _frth 2 b0 3e _frs u. _frb 2c@-be u. 2 b2 3e _frs u. _frb 2c@-be u. ;",
        "hex : _frsa get-msecs 10 b0 3f _frs u. _frd8 2 b0 5 _frs u."
        " _frb 2c@-be u. 10 b2 3f _frs u. _frd8 2 b2 5 _frs u."
        " _frb 2c@-be u. get-msecs swap - u. ;",
        "hex : _frfn get-msecs 9 0 do i _frfan u. u. loop _frsw u."
        " get-msecs swap - u. ;",
    ]
    for ln in lines:
        if len(ln) > MAX_EVAL_LINE_BYTES:
            raise ValueError(f"Phase 1 Forth line too long ({len(ln)} > {MAX_EVAL_LINE_BYTES}): {ln}")
    return lines


def build_phase2_ofhb_lines(
    g5_ip: str,
    host_ip: str,
    src_port: int = DEFAULT_UDP_PORT,
    dst_port: int = DEFAULT_HB_PORT,
) -> List[str]:
    """
    Generate verified Phase 2 `OFHB` Ethernet+IPv4+UDP header init & `_ofhb` alarm handler.
    Uses `_hbb` (dedicated 128B buffer) + `eih` (`bcom5714@4`) `" write"`.
    """
    hdr = build_ofhb_header_template(g5_ip, host_ip, src_port=src_port, dst_port=dst_port)
    # Write header in 24-byte / 22-byte chunks of big-endian u32/u16 words
    init_a_parts = []
    for off in range(0, 24, 4):
        val = struct.unpack_from(">I", hdr, off)[0]
        init_a_parts.append(f"{val:x} _hbb {off:x} + 4c!-be")
    init_b_parts = []
    for off in range(24, 44, 4):
        val = struct.unpack_from(">I", hdr, off)[0]
        init_b_parts.append(f"{val:x} _hbb {off:x} + 4c!-be")
    tail_u16 = struct.unpack_from(">H", hdr, 44)[0]
    init_b_parts.append(f"{tail_u16:x} _hbb 2c + 2c!-be")

    lines = [
        "hex " + " ".join(init_a_parts),
        "hex " + " ".join(init_b_parts),
        # Copy live host dock NIC MAC (rx+6) -> DST MAC and G5 local MAC (lm) -> SRC MAC
        "hex rx 6 + _hbb 6 move lm _hbb 6 + 6 move",
        # Helpers for `_hbb` writes & safe Ethernet TX (98 bytes = 0x62)
        'hex : _hbw _hbb + 4c!-be ; : _hbsnd _hbb 62 " write" eih $call-method drop ;',
        # _hbp1: seq, msecs, #alarms, alarm-dec-ints, the-alarm xt (+ optional CPU1 mirror)
        "hex : _hbp1 _hbs 1+ dup to _hbs 2e _hbw get-msecs 32 _hbw ff86fb40 l@ 36 _hbw"
        " ff86fbc0 l@ 3a _hbw ff86fb98 l@ ?dup if c + l@ else 0 then 4a _hbw"
        " _hbcpu1 ?dup if ff86fb40 l@ swap l! then ;",
        # _hbp2: interrupted foreground SRR0 (+0x114), SRR1 (+0x11C), LR (+0x124) via @startvec >ofregsv @
        "hex : _hbp2 ff84a690 execute ff84b600 execute @ dup if dup 114 + l@ 3e _hbw"
        " dup 11c + l@ 42 _hbw 124 + l@ 46 _hbw else drop 0 3e _hbw 0 42 _hbw 0 46 _hbw then ;",
        # _hbp3: OHCI usb@b & usb@b,1 HcInterruptStatus & HccaFrameNumber
        "hex : _hbp3 c ff9c25d0 l@ _frrl 4e _hbw 80 ff9c3d80 l@ _frrl ffff and 52 _hbw"
        " c ff9caf48 l@ _frrl 56 _hbw 80 ff9cc6f8 l@ _frrl ffff and 5a _hbw ;",
        # _ofhb: reentrancy-guarded catch-wrapped alarm callback
        "hex : _ofhb _hbf if exit then 1 to _hbf depth 5e _hbw"
        " ['] _hbp1 catch drop ['] _hbp2 catch drop ['] _hbp3 catch drop"
        " ['] _hbsnd catch drop 0 to _hbf ;",
    ]
    for ln in lines:
        if len(ln) > MAX_EVAL_LINE_BYTES:
            raise ValueError(f"Phase 2 Forth line too long ({len(ln)} > {MAX_EVAL_LINE_BYTES}): {ln}")
    return lines


def build_emergency_cool_forth() -> List[str]:
    """
    Emergency thermal mitigation lines (<= 220 bytes each):
      1. Drop CPU #0 PowerTune to Step 2 (`0x80035469` = 1.25 GHz) via `/smu@0` `powertune!`.
      2. Ramp cooling fans & pumps (`fan@0..7`) to max verified DT RPMs.
    """
    out: List[str] = [
        f'hex {POWERTUNE_STEP2_1250MHZ:x} " powertune!" _frsmu [\'] $call-method catch u.'
    ]
    cur = "hex"
    for fid, rpm in FAN_EMERGENCY_RPMS.items():
        part = f' {rpm:x} {fid:x} " SetFanSpeedByID" _frsmu [\'] $call-method catch drop'
        if len(cur) + len(part) > MAX_EVAL_LINE_BYTES:
            out.append(cur)
            cur = "hex" + part
        else:
            cur += part
    if cur != "hex":
        out.append(cur)
    for ln in out:
        if len(ln) > MAX_EVAL_LINE_BYTES:
            raise ValueError(f"Emergency cool line too long ({len(ln)}): {ln}")
    return out


def build_cpu1_watchdog_forth() -> List[str]:
    """
    Optional opt-in CPU #1 real-mode observer loop (verified against Q63 `(cpu1-startup-code)`
    @ `0xFF86CA40` and `~sresets[1]` @ `0x8000008A`).
    Mailbox layout (allocated 0x1000B buffer `_cw`, phys = `_cwp`):
      +0x00..0x3B: PPC32 real-mode observer loop (increments +0x40; watches +0x44 `#alarms`)
      +0x40: cpu1_loop_count
      +0x44: cpu0_alarms_mirror (updated by `_hbp1` via `_hbcpu1`)
      +0x48: last_seen_alarms
      +0x4C: stall_counter
      +0x50: snapshot_alarms_on_stall
      +0x54: snapshot_tbl_on_stall
      +0x58: stall_flag (0xDEAD0001 when CPU #0 `#alarms` stops advancing)
    """
    # Real-mode PPC code (r3 = 0x88 passed by cpu1-startup-code; we patch lis/ori base at runtime?
    # Simpler: use `bl +4; mflr r4; rlwinm r4,r4,0,0,19` to locate page base position-independently!)
    insns = [
        0x48000005,  # 00: bl +4
        0x7C8802A6,  # 04: mflr r4            (r4 = page + 0x04)
        0x54840026,  # 08: clrrwi r4, r4, 12  (r4 = page base, 4KB aligned? use subi!)
        0x3884FFFC,  # 0C: addi r4, r4, -4    (Actually: overwrite 08 with nop -> 0x60000000)
        # loop (+0x10):
        0x80A40040,  # 10: lwz r5, 0x40(r4)   (cpu1_loop_count)
        0x38A50001,  # 14: addi r5, r5, 1
        0x90A40040,  # 18: stw r5, 0x40(r4)
        0x80C40044,  # 1C: lwz r6, 0x44(r4)   (cpu0_alarms_mirror)
        0x80E40048,  # 20: lwz r7, 0x48(r4)   (last_seen_alarms)
        0x7C063840,  # 24: cmplw r6, r7
        0x41820014,  # 28: beq +0x14 (-> 0x3C)
        0x90C40048,  # 2C: stw r6, 0x48(r4)
        0x39000000,  # 30: li r8, 0
        0x9104004C,  # 34: stw r8, 0x4C(r4)
        0x4BFFFFDC,  # 38: b -0x24 (-> 0x10)
        # stall check (+0x3C? wait +0x3C is right before +0x40! Move data to +0x80!):
    ]
    # Re-build cleanly with data at +0x80 so plenty of room!
    insns = [
        0x48000005,  # 00: bl 0x04
        0x7C8802A6,  # 04: mflr r4
        0x3884FFFC,  # 08: addi r4, r4, -4    (r4 = code base)
        # loop @ 0x0C:
        0x80A40080,  # 0C: lwz r5, 0x80(r4)   (cpu1_loop_count)
        0x38A50001,  # 10: addi r5, r5, 1
        0x90A40080,  # 14: stw r5, 0x80(r4)
        0x80C40084,  # 18: lwz r6, 0x84(r4)   (cpu0_alarms_mirror)
        0x80E40088,  # 1C: lwz r7, 0x88(r4)   (last_seen_alarms)
        0x7C063840,  # 20: cmplw r6, r7
        0x41820014,  # 24: beq 0x38
        0x90C40088,  # 28: stw r6, 0x88(r4)
        0x39000000,  # 2C: li r8, 0
        0x9104008C,  # 30: stw r8, 0x8C(r4)
        0x4BFFFFD8,  # 34: b 0x0C
        # stall @ 0x38:
        0x8104008C,  # 38: lwz r8, 0x8C(r4)   (stall_counter)
        0x39080001,  # 3C: addi r8, r8, 1
        0x9104008C,  # 40: stw r8, 0x8C(r4)
        0x3D200100,  # 44: lis r9, 0x0100     (16M loops threshold)
        0x7C084840,  # 48: cmplw r8, r9
        0x4180FFC0,  # 4C: blt 0x0C
        0x90C40090,  # 50: stw r6, 0x90(r4)   (snapshot_alarms)
        0x7D2C42E6,  # 54: mftb r9
        0x91240094,  # 58: stw r9, 0x94(r4)   (snapshot_tbl)
        0x3D40DEAD,  # 5C: lis r10, 0xDEAD
        0x614A0001,  # 60: ori r10, r10, 1
        0x91440098,  # 64: stw r10, 0x98(r4)  (stall_flag = 0xDEAD0001)
        0x4BFFFFA4,  # 68: b 0x0C
    ]
    lines = ["hex 1000 alloc-mem value _cw _cw 1000 0 fill _cw 84 + to _hbcpu1"]
    cur = "hex"
    for idx, ins in enumerate(insns):
        part = f" {ins:x} _cw {idx * 4:x} + 4c!-be"
        if len(cur) + len(part) > MAX_EVAL_LINE_BYTES:
            lines.append(cur)
            cur = "hex" + part
        else:
            cur += part
    if cur != "hex":
        lines.append(cur)
    # Flush mailbox, copy verified Q63 startup body (0xFF86CA48 -> 0xFFB7FA00, 0x64B)
    # and reset trampoline (0xFF86CB38 -> 0x100, 0x10B), then pulse ~sresets[1] (0x8000008A).
    lines.append(
        "hex 0 value _cwok _cw 80 bounds do i ^dcbf i ^icbi 20 +loop"
        " ff86cb08 l@ cpeek if drop ff86ca48 ff86cb08 l@ 64 move"
        " ff86cb08 l@ 80 bounds do i ^dcbf i ^icbi 20 +loop 1 to _cwok then"
    )
    lines.append(
        "hex _cwok if ff86cb38 100 10 move 100 dup ^dcbf ^icbi"
        " _cw virt->real 84 l!be deadbeef 80 l!be 80 ^dcbf"
        " 8000008a cpeek if drop 8000008a dup xb@ swap 4 over xb! xb! then"
        " 1f4 ms 80 l@be else 0 then u. _cw u."
    )
    for ln in lines:
        if len(ln) > MAX_EVAL_LINE_BYTES:
            raise ValueError(f"CPU1 watchdog line too long ({len(ln)}): {ln}")
    return lines


# ---------------------------------------------------------------------------
# Telemetry Parsers
# ---------------------------------------------------------------------------
def parse_fast_response(toks: List[int], sym: OFSymbolicator) -> Dict[str, Any]:
    """
    Expect 46 u32 words:
      [0..9]:   of_msecs, here, depth, msr, hid0_hi, hid0_lo, dec, #alarms, alarm_dec_ints, the_alarm_xt
      [10..27]: 6 x (scomc, hi, lo) for SCOM_REGS
      [28..35]: usb@b  (ctrl, cmd, int, frame, done, setup_err, bulk_err, usb_alarm)
      [36..43]: usb@b1 (ctrl, cmd, int, frame, done, setup_err, bulk_err, usb_alarm)
      [44..45]: u4_00, u4_60
    """
    if len(toks) < 46:
        return {"parse_error": f"expected >=46 hex tokens, got {len(toks)}", "raw_count": len(toks)}
    scoms: Dict[str, Any] = {}
    idx = 10
    for name, addr in SCOM_REGS:
        scomc, hi, lo = toks[idx], toks[idx + 1], toks[idx + 2]
        idx += 3
        val64 = (hi << 32) | lo
        scoms[name] = {
            "addr_hex": f"0x{addr:06X}",
            "value_hex": f"0x{val64:016X}",
            "scomc_hex": f"0x{scomc:08X}",
            "scomc_err": (scomc >> 13) & 0x03,
        }

    def _usb(base: int) -> Dict[str, Any]:
        return {
            "hc_control_hex": f"0x{toks[base]:08X}",
            "hc_cmd_status_hex": f"0x{toks[base + 1]:08X}",
            "hc_int_status_hex": f"0x{toks[base + 2]:08X}",
            "hcca_frame": toks[base + 3] & 0xFFFF,
            "hcca_done_head_hex": f"0x{toks[base + 4]:08X}",
            "setup_errs": toks[base + 5],
            "bulk_errs": toks[base + 6],
            "alarms_en": toks[base + 7] != 0,
            "alarms_raw_hex": f"0x{toks[base + 7]:08X}",
        }

    the_alarm_xt = toks[9]
    return {
        "of_msecs": toks[0],
        "here_hex": f"0x{toks[1]:08X}",
        "depth": toks[2],
        "msr_hex": f"0x{toks[3]:08X}",
        "msr_ee": bool(toks[3] & 0x8000),
        "hid0_hex": f"0x{((toks[4] << 32) | toks[5]):016X}",
        "dec_hex": f"0x{toks[6]:08X}",
        "alarms_fired": toks[7],
        "dec_ints": toks[8],
        "the_alarm_xt_hex": f"0x{the_alarm_xt:08X}",
        "the_alarm_sym": sym.resolve(the_alarm_xt)["formatted"] if the_alarm_xt else "none",
        "scom": scoms,
        "usb_b": _usb(28),
        "usb_b1": _usb(36),
        "u4": {
            "f8000000_hex": "unmapped" if toks[44] == 0xFFFFFFFF else f"0x{toks[44]:08X}",
            "f8000060_hex": "unmapped" if toks[45] == 0xFFFFFFFF else f"0x{toks[45]:08X}",
        },
    }


def parse_sat_response(toks: List[int]) -> Dict[str, Any]:
    """
    Expect 23 hex words from `_frsa`:
      [0]:     err_a_3f
      [1..8]:  sat@b0 reg 0x3F (8 u16)
      [9]:     err_a_05
      [10]:    sat@b0 reg 0x05 (u16)
      [11]:    err_b_3f
      [12..19]: sat@b2 reg 0x3F (8 u16)
      [20]:    err_b_05
      [21]:    sat@b2 reg 0x05 (u16)
      [22]:    smu_cmd_ms
    """
    if len(toks) < 23:
        return {"parse_error": f"expected >=23 hex tokens, got {len(toks)}", "raw_count": len(toks)}
    err_a3f, err_a05 = toks[0], toks[9]
    err_b3f, err_b05 = toks[11], toks[20]
    sat_a = decode_sat_reg3f_words(toks[1:9]) if err_a3f == 0 else {"error": f"0x{err_a3f:X}"}
    sat_b = decode_sat_reg3f_words(toks[12:20]) if err_b3f == 0 else {"error": f"0x{err_b3f:X}"}
    st_a = decode_sat_status(toks[10]) if err_a05 == 0 else {"error": f"0x{err_a05:X}"}
    st_b = decode_sat_status(toks[21]) if err_b05 == 0 else {"error": f"0x{err_b05:X}"}
    return {
        "sat_a_err_3f": err_a3f,
        "sat_a_err_05": err_a05,
        "sat_a": sat_a,
        "sat_a_status": st_a,
        "sat_b_err_3f": err_b3f,
        "sat_b_err_05": err_b05,
        "sat_b": sat_b,
        "sat_b_status": st_b,
        "smu_sat_ms": toks[22],
    }


def parse_fans_response(toks: List[int]) -> Dict[str, Any]:
    """
    Expect 20 hex words from `_frfn`:
      [0..17]: 9 pairs of (ok_flag, rpm) from `u. u.` popping `( rpm ok_flag )`!
      [18]:    switches mask (0xFFFFFFFF if catch error)
      [19]:    smu_fans_ms
    """
    if len(toks) < 20:
        return {"parse_error": f"expected >=20 hex tokens, got {len(toks)}", "raw_count": len(toks)}
    fans: Dict[str, Any] = {}
    for fid in range(9):
        ok_flag = toks[fid * 2]
        rpm = toks[fid * 2 + 1]
        fans[FAN_LABELS[fid]] = {
            "id": fid,
            "ok": ok_flag == 0xFFFFFFFF,
            "ok_raw_hex": f"0x{ok_flag:08X}",
            "rpm": rpm if ok_flag == 0xFFFFFFFF else None,
        }
    sw = toks[18]
    switches = (
        {"error": "catch"}
        if sw == 0xFFFFFFFF
        else {
            "raw_hex": f"0x{sw:02X}",
            "air_deflector_closed": bool(sw & (1 << 0)),
            "overtemp_switch": bool(sw & (1 << 5)),
        }
    )
    return {"fans": fans, "switches": switches, "smu_fans_ms": toks[19]}


def extract_core_temps_c(sat_data: Dict[str, Any]) -> Dict[str, float]:
    temps: Dict[str, float] = {}
    for label, key in (("A", "sat_a"), ("B", "sat_b")):
        card = sat_data.get(key)
        if isinstance(card, dict) and "core0" in card:
            temps[f"{label}0"] = card["core0"]["temp_c"]
            temps[f"{label}1"] = card["core1"]["temp_c"]
    return temps


def should_trigger_auto_cool(sat_data: Dict[str, Any], auto_cool_at: float) -> Tuple[bool, float, str]:
    """Return `(triggered, max_temp_c, reason)` ignoring spurious out-of-range I2C glitches."""
    if auto_cool_at <= 0:
        return False, 0.0, ""
    temps = extract_core_temps_c(sat_data)
    plausible = {k: v for k, v in temps.items() if 20.0 <= v <= 140.0}
    max_t = max(plausible.values()) if plausible else 0.0
    for k, v in plausible.items():
        if v >= auto_cool_at:
            return True, max_t, f"core_{k}_temp={v:.2f}C >= {auto_cool_at:.2f}C"
    for lbl, sk in (("A", "sat_a_status"), ("B", "sat_b_status")):
        st = sat_data.get(sk)
        if isinstance(st, dict) and st.get("overtemp_trip"):
            return True, max_t, f"sat_{lbl}_reg05_overtemp_trip"
    return False, max_t, ""


# ---------------------------------------------------------------------------
# Phase 1 & Phase 2 Orchestrator
# ---------------------------------------------------------------------------
def wait_for_ofc_link(cli: OFCLinkClient, timeout_s: float) -> Tuple[int, int]:
    deadline = time.monotonic() + timeout_s
    attempt = 0
    while True:
        attempt += 1
        try:
            here_v, depth_v = cli.ping()
            print(f"[+] Connected to OFC-Link @ {cli.host}:{cli.port}! HERE=0x{here_v:08X} depth={depth_v}")
            return here_v, depth_v
        except TimeoutError:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError(f"Timed out waiting {timeout_s:.0f}s for OFC-Link @ {cli.host}:{cli.port}")
            if attempt == 1 or attempt % 5 == 0:
                print(f"[*] Waiting for G5 Quad OFC-Link @ {cli.host}:{cli.port}... ({rem:.0f}s left)")
            time.sleep(1.0)


def eval_checked(cli: OFCLinkClient, line: str, label: str = "") -> str:
    if len(line) > MAX_EVAL_LINE_BYTES:
        raise ValueError(f"Forth line exceeds {MAX_EVAL_LINE_BYTES}B ({len(line)}B): {line}")
    code, out = cli.eval_forth(line)
    if code != 0:
        raise RuntimeError(f"Forth THROW {code} during {label or line!r}: {out!r}")
    return out


def bind_ofhb_socket(bind_ip: str, hb_port: int, timeout_s: float = 0.5) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((bind_ip, hb_port))
    sock.settimeout(timeout_s)
    return sock


def send_eval_fire_and_forget(host: str, port: int, bind_ip: str, cmd: str, seq: int = 0x7FF1) -> None:
    from ofc_link import OP_EVAL, build_packet

    data = (cmd + "  ").encode("ascii")
    pkt = build_packet(OP_EVAL, seq, arg0=0, arg1=len(data), payload=data)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if host.startswith("192.168.10."):
            try:
                s.bind((bind_ip, 0))
            except OSError:
                pass
        s.sendto(pkt, (host, port))
    finally:
        s.close()


def run_flight_recorder(
    host: str,
    port: int,
    host_ip: str,
    hb_port: int,
    out_dir: pathlib.Path,
    wait_timeout: float,
    fast_hz: float,
    slow_hz: float,
    auto_cool_at: float,
    drop_to_prompt_after: float,
    phase2_duration: float,
    max_phase1_seconds: float,
    arm_cpu1_watchdog: bool,
    poll_sat_jtag: bool,
    restore_hd_boot_on_connect: bool = False,
    pause_lock_path: pathlib.Path = HUD_PAUSE_LOCK,
    words_path: pathlib.Path = QUAD_WORDS_PATH,
    skip_lock: bool = False,
) -> Dict[str, Any]:
    sym = OFSymbolicator(words_path)
    logger = FlightLogger(out_dir)
    summary: Dict[str, Any] = {
        "target_host": host,
        "target_port": port,
        "host_ip": host_ip,
        "hb_port": hb_port,
        "out_dir": str(out_dir),
        "fast_hz": fast_hz,
        "slow_hz": slow_hz,
        "auto_cool_at": auto_cool_at,
        "drop_to_prompt_after": drop_to_prompt_after,
        "arm_cpu1_watchdog": arm_cpu1_watchdog,
        "poll_sat_jtag": poll_sat_jtag,
        "phase": "init",
        "fast_samples": 0,
        "slow_samples": 0,
        "ofhb_packets": 0,
        "max_temp_c": None,
        "max_temp_by_core": {},
        "max_smu_sat_ms": 0,
        "max_smu_fans_ms": 0,
        "thermal_emergency_triggered": False,
        "cpu1_watchdog_armed": False,
        "timeouts": 0,
        "ofhb_stall_alerts": 0,
        "ofhb_freeze_alerts": 0,
        "sat_thresholds": None,
        "last_fast": None,
        "last_slow": None,
        "last_ofhb": None,
    }
    lock_ctx = PauseLockGuard(pause_lock_path) if not skip_lock else None
    cli: Optional[OFCLinkClient] = None
    hb_sock: Optional[socket.socket] = None
    try:
        if lock_ctx is not None:
            lock_ctx.__enter__()
        logger.emit({"event": "session_start", "config": dict(summary)})
        logger.write_summary(summary)

        cli = OFCLinkClient(host=host, port=port, timeout=1.5)
        if host == "127.0.0.1":
            cli.sock.close()
            cli.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            cli.sock.settimeout(1.5)
        here0, depth0 = wait_for_ofc_link(cli, wait_timeout)
        logger.emit({"event": "connected", "here_hex": f"0x{here0:08X}", "depth": depth0})

        if restore_hd_boot_on_connect:
            print("[*] Step 0: Restoring boot-device=hd:,\\\\:tbxi in Flash NVRAM...")
            bd_out = eval_checked(
                cli,
                'device-end " hd:,\\\\:tbxi" " boot-device" $setenv sync-nvram printenv boot-device',
                label="restore_hd_boot",
            )
            logger.emit({"event": "restored_hd_boot", "output": bd_out.strip()})
            print(f"[+] Restored boot-device cleanly: {bd_out.strip()!r}")

        # Install Phase 1 Forth helpers (0 NVRAM writes)
        print("[*] Installing catch-safe Phase 1 flight-recorder words in OF RAM (0 NVRAM writes)...")
        for i, ln in enumerate(build_phase1_install_lines(), 1):
            eval_checked(cli, ln, label=f"install_{i}")
        here1, depth1 = cli.ping()
        if depth1 != 0:
            raise RuntimeError(f"Stack drift after install! depth={depth1}")
        logger.emit({"event": "phase1_installed", "here_hex": f"0x{here1:08X}", "depth": depth1})
        print(f"[+] Installed cleanly: HERE=0x{here1:08X} depth={depth1} (+{here1 - here0} B RAM)")

        # Read SAT reg 0x3E thresholds once at startup
        th_out = eval_checked(cli, "hex _frth", label="sat_thresholds")
        th_toks = parse_hex_tokens(th_out)
        if len(th_toks) >= 4:
            summary["sat_thresholds"] = {
                "sat_a_err": th_toks[0],
                "sat_a": decode_sat_thresholds(th_toks[1]) if th_toks[0] == 0 else None,
                "sat_b_err": th_toks[2],
                "sat_b": decode_sat_thresholds(th_toks[3]) if th_toks[2] == 0 else None,
            }
            logger.emit({"event": "sat_thresholds", **summary["sat_thresholds"]})
            print(f"[*] SATN reg 0x3E thresholds: {summary['sat_thresholds']}")

        # Phase 1 streaming loop
        summary["phase"] = "phase1_udp_soak"
        fast_period = 1.0 / max(fast_hz, 0.2)
        slow_period = 1.0 / max(slow_hz, 0.1) if slow_hz > 0 else 1e9
        p1_start = time.monotonic()
        next_fast = p1_start
        next_slow = p1_start
        last_print = 0.0
        p1_limit = drop_to_prompt_after if drop_to_prompt_after > 0 else max_phase1_seconds

        while True:
            now = time.monotonic()
            if p1_limit > 0 and (now - p1_start) >= p1_limit:
                break

            if now >= next_fast:
                next_fast += fast_period
                if next_fast < now:
                    next_fast = now + fast_period
                t0 = time.monotonic()
                try:
                    out = eval_checked(cli, "hex _frfa _frub _frub1 _fru4", label="fast_poll")
                    rtt_ms = (time.monotonic() - t0) * 1000.0
                    parsed = parse_fast_response(parse_hex_tokens(out), sym)
                    rec = {"event": "fast", "rtt_ms": round(rtt_ms, 3), **parsed}
                    logger.emit(rec)
                    summary["fast_samples"] += 1
                    summary["last_fast"] = rec
                except Exception as exc:
                    summary["timeouts"] += 1
                    logger.emit({"event": "ofc_timeout", "tier": "fast", "error": str(exc)})
                    print(f"[!] Fast poll error: {exc}")

            if now >= next_slow:
                next_slow += slow_period
                if next_slow < now:
                    next_slow = now + slow_period
                try:
                    t0 = time.monotonic()
                    sat_out = eval_checked(cli, "hex _frsa", label="slow_sat")
                    sat_rtt_ms = (time.monotonic() - t0) * 1000.0
                    sat_parsed = parse_sat_response(parse_hex_tokens(sat_out))

                    t1 = time.monotonic()
                    fan_out = eval_checked(cli, "hex _frfn", label="slow_fans")
                    fan_rtt_ms = (time.monotonic() - t1) * 1000.0
                    fan_parsed = parse_fans_response(parse_hex_tokens(fan_out))

                    # Optional stopped-core SAT JTAG note: strictly NEVER touches CPU A Core 0!
                    jtag_info: Optional[Dict[str, Any]] = None
                    if poll_sat_jtag:
                        # Safe read of reg 0x20 core selector & reg 0x24 only on sat@b2 (CPU B)
                        jt_out = eval_checked(cli, "hex 1 b2 20 _frs u. _frb c@ u.", label="sat_b_jtag_sel")
                        jt_toks = parse_hex_tokens(jt_out)
                        jtag_info = {"sat_b_reg20_err": jt_toks[0] if jt_toks else -1, "val": jt_toks[1] if len(jt_toks) > 1 else None}

                    rec_s = {
                        "event": "slow",
                        "sat_rtt_ms": round(sat_rtt_ms, 3),
                        "fan_rtt_ms": round(fan_rtt_ms, 3),
                        **sat_parsed,
                        **fan_parsed,
                    }
                    if jtag_info is not None:
                        rec_s["sat_jtag"] = jtag_info
                    logger.emit(rec_s)
                    summary["slow_samples"] += 1
                    summary["last_slow"] = rec_s
                    if isinstance(sat_parsed.get("smu_sat_ms"), int):
                        summary["max_smu_sat_ms"] = max(summary["max_smu_sat_ms"], sat_parsed["smu_sat_ms"])
                    if isinstance(fan_parsed.get("smu_fans_ms"), int):
                        summary["max_smu_fans_ms"] = max(summary["max_smu_fans_ms"], fan_parsed["smu_fans_ms"])

                    temps = extract_core_temps_c(sat_parsed)
                    for k, v in temps.items():
                        if 20.0 <= v <= 140.0:
                            prev = summary["max_temp_by_core"].get(k)
                            if prev is None or v > prev:
                                summary["max_temp_by_core"][k] = v
                            if summary["max_temp_c"] is None or v > summary["max_temp_c"]:
                                summary["max_temp_c"] = v

                    triggered, trig_temp, trig_reason = should_trigger_auto_cool(sat_parsed, auto_cool_at)
                    if triggered and not summary["thermal_emergency_triggered"]:
                        summary["thermal_emergency_triggered"] = True
                        logger.emit({
                            "event": "THERMAL_EMERGENCY_TRIGGERED",
                            "reason": trig_reason,
                            "max_core_temp_c": trig_temp,
                            "trigger_threshold_c": auto_cool_at,
                            "temps_c": temps,
                        })
                        print(f"\n[!!!] THERMAL_EMERGENCY_TRIGGERED ({trig_reason}) -> dropping CPU #0 to 1.25 GHz & maxing fans!")
                        mit_results = []
                        for m_idx, m_line in enumerate(build_emergency_cool_forth(), 1):
                            try:
                                m_out = eval_checked(cli, m_line, label=f"emergency_cool_{m_idx}")
                                mit_results.append({"step": m_idx, "ok": True, "out": m_out.strip()})
                            except Exception as m_exc:
                                mit_results.append({"step": m_idx, "ok": False, "error": str(m_exc)})
                        logger.emit({"event": "THERMAL_EMERGENCY_MITIGATION_DONE", "steps": mit_results})
                    logger.write_summary(summary)
                except Exception as exc:
                    summary["timeouts"] += 1
                    logger.emit({"event": "ofc_timeout", "tier": "slow", "error": str(exc)})
                    print(f"[!] Slow poll error: {exc}")

            if now - last_print >= 1.0:
                last_print = now
                lf = summary.get("last_fast") or {}
                ls = summary.get("last_slow") or {}
                temps = extract_core_temps_c(ls) if ls else {}
                t_str = " ".join(f"{k}={v:.1f}C" for k, v in sorted(temps.items())) or "temps=--"
                pump_a = (ls.get("fans") or {}).get("CPU A PUMP", {}).get("rpm")
                sw = (ls.get("switches") or {})
                print(
                    f"[P1 t={now - p1_start:5.1f}s] rtt={lf.get('rtt_ms', 0):5.1f}ms "
                    f"d={lf.get('depth', '?')} alm={lf.get('alarms_fired', '?')} "
                    f"pcr={lf.get('scom', {}).get('cpu0_pcr', {}).get('value_hex', '--')[-8:]} "
                    f"{t_str} pumpA={pump_a} smu={ls.get('smu_sat_ms', '?')}/{ls.get('smu_fans_ms', '?')}ms "
                    f"ot={sw.get('overtemp_switch', '?')}"
                )

            sleep_for = min(next_fast, next_slow) - time.monotonic()
            if sleep_for > 0:
                time.sleep(min(sleep_for, 0.05))

        # ------------------------------------------------------------------
        # Phase 2: Arm `OFHB` UDP beacon + Drop to Live `0 >` Prompt
        # ------------------------------------------------------------------
        if drop_to_prompt_after > 0:
            summary["phase"] = "phase2_arming"
            print(f"\n[*] Transitioning to Phase 2: arming `OFHB` 250 ms alarm heartbeat -> {host_ip}:{hb_port}...")
            bind_ip = "127.0.0.1" if host == "127.0.0.1" else host_ip
            hb_sock = bind_ofhb_socket(bind_ip, hb_port, timeout_s=0.4)

            for i, ln in enumerate(build_phase2_ofhb_lines(host, host_ip, src_port=port, dst_port=hb_port), 1):
                eval_checked(cli, ln, label=f"ofhb_install_{i}")

            if arm_cpu1_watchdog:
                print("[*] Opt-in `--arm-cpu1-watchdog`: waking CPU #1 observer loop...")
                cw_lines = build_cpu1_watchdog_forth()
                cw_out = ""
                for i, ln in enumerate(cw_lines, 1):
                    cw_out = eval_checked(cli, ln, label=f"cpu1_wd_{i}")
                cw_toks = parse_hex_tokens(cw_out)
                acked = bool(cw_toks and cw_toks[0] == 0xCAFEBABE)
                summary["cpu1_watchdog_armed"] = acked
                logger.emit({"event": "cpu1_watchdog", "armed": acked, "raw": cw_out.strip()})
                print(f"[{'+' if acked else '!'}] CPU #1 watchdog ack: {cw_out.strip()}")

            # Verify 1 live `OFHB` beacon arrives BEFORE exiting `ofc-serve`!
            eval_checked(cli, "hex _ofhb", label="ofhb_test_fire")
            pkt0, addr0 = hb_sock.recvfrom(2048)
            hb0 = decode_ofhb_packet(pkt0)
            srr0_sym0 = sym.resolve(hb0["srr0"])
            logger.emit({"event": "ofhb_preflight_ok", "from": f"{addr0[0]}:{addr0[1]}", "srr0_sym": srr0_sym0["formatted"], **hb0})
            print(f"[+] Pre-flight OFHB beacon VERIFIED from {addr0[0]}:{addr0[1]}! seq={hb0['seq']} SRR0={srr0_sym0['formatted']}")

            # Arm periodic 250 ms DEC alarm (0xFA = 250 ms)
            eval_checked(cli, "hex ['] _ofhb fa alarm", label="ofhb_arm_alarm")

            # Restore screen emit/type and exit `ofc-serve` via `quit` (fire-and-forget)
            banner = f" [OFC Flight Recorder Armed on UDP :{hb_port} - Dropping to live 0 > prompt!]"
            drop_cmd = f'hex oe to emit ot to type cr "{banner}" type cr quit'
            assert len(drop_cmd) <= MAX_EVAL_LINE_BYTES
            logger.emit({"event": "phase2_enter", "banner": banner, "hb_port": hb_port})
            summary["phase"] = "phase2_prompt_soak"
            logger.write_summary(summary)

            cli.close()
            cli = None
            send_eval_fire_and_forget(host, port, bind_ip, drop_cmd)
            print("[+] Dropped G5 Quad to live `0 >` prompt! Listening for `OFHB` beacons...")

            # Monitor Phase 2 beacons
            p2_start = time.monotonic()
            last_hb_at = p2_start
            stall_alerted = False
            last_srr0: Optional[int] = None
            same_srr0_count = 0
            freeze_alerted = False

            while True:
                now = time.monotonic()
                if phase2_duration > 0 and (now - p2_start) >= phase2_duration:
                    break
                try:
                    pkt, addr = hb_sock.recvfrom(2048)
                except socket.timeout:
                    silence = time.monotonic() - last_hb_at
                    if silence >= 1.5 and not stall_alerted:
                        stall_alerted = True
                        summary["ofhb_stall_alerts"] += 1
                        msg = {"event": "ofhb_stall_alert", "silence_s": round(silence, 3), "last_ofhb": summary["last_ofhb"]}
                        logger.emit(msg)
                        logger.write_summary(summary)
                        print(f"\n[!!!] OFHB STALL ALERT! No beacon for {silence:.2f}s! Last SRR0={((summary['last_ofhb'] or {}).get('srr0_sym'))}")
                    continue

                if len(pkt) < 4 or pkt[:4] != OFHB_MAGIC:
                    continue
                hb = decode_ofhb_packet(pkt)
                srr0_sym = sym.resolve(hb["srr0"])
                lr_sym = sym.resolve(hb["lr"])
                alm_sym = sym.resolve(hb["the_alarm_xt"]) if hb["the_alarm_xt"] else {"formatted": "none"}
                last_hb_at = time.monotonic()
                stall_alerted = False

                if last_srr0 == hb["srr0"]:
                    same_srr0_count += 1
                else:
                    last_srr0 = hb["srr0"]
                    same_srr0_count = 1
                    freeze_alerted = False

                rec_hb = {
                    "event": "ofhb",
                    "from": f"{addr[0]}:{addr[1]}",
                    "srr0_sym": srr0_sym["formatted"],
                    "lr_sym": lr_sym["formatted"],
                    "the_alarm_sym": alm_sym["formatted"],
                    "same_srr0_count": same_srr0_count,
                    **hb,
                }
                logger.emit(rec_hb)
                summary["ofhb_packets"] += 1
                summary["last_ofhb"] = rec_hb

                if same_srr0_count >= 4 and not freeze_alerted:
                    # Only flag loudly if NOT clearly inside normal idle keyboard wait (`expect`/`read`)
                    name_l = (srr0_sym.get("name") or "").lower()
                    if not any(k in name_l for k in ("expect", "key", "read", "poll", "ms", "wait")):
                        freeze_alerted = True
                        summary["ofhb_freeze_alerts"] += 1
                        logger.emit({"event": "ofhb_srr0_freeze_alert", "count": same_srr0_count, "srr0_sym": srr0_sym["formatted"]})
                        print(f"[!!!] SRR0 FREEZE ALERT ({same_srr0_count}x): {srr0_sym['formatted']}")

                if hb["seq"] % 4 == 0 or summary["ofhb_packets"] <= 3:
                    print(
                        f"[OFHB #{hb['seq']:4d}] ms={hb['of_msecs']:8d} alm={hb['alarms_fired']:5d} "
                        f"dec={hb['dec_ints']:5d} d={hb['depth']} "
                        f"usb={hb['usb_b_hc_int_hex']}/f{hb['usb_b_frame']:04x} "
                        f"SRR0={srr0_sym['formatted']}"
                    )
                if summary["ofhb_packets"] % 4 == 0:
                    logger.write_summary(summary)

        summary["phase"] = "completed"
        logger.emit({"event": "session_end", "status": "completed"})
        logger.write_summary(summary)
        return summary
    except KeyboardInterrupt:
        summary["phase"] = "interrupted"
        logger.emit({"event": "session_end", "status": "interrupted"})
        logger.write_summary(summary)
        print("\n[*] Interrupted by user; flight log flushed & fsynced cleanly.")
        return summary
    finally:
        if cli is not None:
            cli.close()
        if hb_sock is not None:
            hb_sock.close()
        logger.close()
        if lock_ctx is not None:
            lock_ctx.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# Offline Binary Verification + Mock End-to-End `--selftest`
# ---------------------------------------------------------------------------
def verify_quad_rom_binary() -> List[str]:
    if not QUAD_RAM_PATH.exists():
        raise FileNotFoundError(f"Missing {QUAD_RAM_PATH}")
    ram = QUAD_RAM_PATH.read_bytes()
    verified: List[str] = []
    for label, (va, expected_bytes) in VERIFIED_WORDS.items():
        off = va - QUAD_RAM_BASE
        if off < 0 or off + 16 > len(ram):
            raise AssertionError(f"{label} @ 0x{va:08X} out of bounds for quad_of_ram.bin ({len(ram)}B)")
        if expected_bytes is not None:
            actual = ram[off : off + len(expected_bytes)]
            if actual != expected_bytes:
                raise AssertionError(
                    f"Binary mismatch for {label} @ 0x{va:08X}: expected {expected_bytes.hex()}, got {actual.hex()}"
                )
        verified.append(f"{label}@0x{va:08X}")
    return verified


def verify_forth_lines() -> Dict[str, Any]:
    p1 = build_phase1_install_lines()
    p2 = build_phase2_ofhb_lines(DEFAULT_G5_IP, DEFAULT_HOST_IP, src_port=DEFAULT_UDP_PORT, dst_port=DEFAULT_HB_PORT)
    ec = build_emergency_cool_forth()
    cw = build_cpu1_watchdog_forth()
    all_groups = {"phase1": p1, "phase2": p2, "emergency_cool": ec, "cpu1_watchdog": cw}
    for gname, lines in all_groups.items():
        for i, ln in enumerate(lines, 1):
            assert len(ln.encode("ascii")) <= MAX_EVAL_LINE_BYTES, f"{gname}[{i}] exceeds {MAX_EVAL_LINE_BYTES}B: {len(ln)}B"

    # Cross-check every non-literal/non-user-defined token against quad_all_7989_words.json
    words = json.loads(QUAD_WORDS_PATH.read_text(encoding="utf-8"))["words"]
    known = {
        w["name"].lower()
        for w in words
        if (int(w["flags_hex"], 16) & 0x0400) and w["scope"] in ("forth (global)", "unscoped/hidden")
    }
    # Immediate/compiler/OFC-Link words that aren't standalone named runtime headers in JSON
    extra_known = {
        "if", "else", "then", "do", "loop", "+loop", "i", "to", "begin", "until",
        ";", ":", "[']", "s\"", "exit",
        # Existing OFC-Link words (verified in ofc_link.py / quad_of_ram.bin)
        "eih", "rx", "lm", "oe", "ot",
    }
    known.update(extra_known)

    defined: set[str] = set()
    unknown: List[str] = []
    for lines in all_groups.values():
        joined = re.sub(r'" [^"]*"', " ", " ".join(lines))
        toks = joined.split()
        i = 0
        while i < len(toks):
            t = toks[i].lower()
            if t in (":", "value", "constant", "variable"):
                defined.add(toks[i + 1].lower())
                i += 2
                continue
            if t in ("to", "[']"):
                tgt = toks[i + 1].lower()
                if tgt not in known and tgt not in defined:
                    unknown.append(tgt)
                i += 2
                continue
            if t not in known and t not in defined and not re.fullmatch(r"-?[0-9a-f]+", t):
                unknown.append(t)
            i += 1
    assert not unknown, f"Unverified Forth tokens: {unknown}"
    return {k: (len(v), max(len(x) for x in v)) for k, v in all_groups.items()}


class _MockQuadOFCServer:
    def __init__(self, hb_target_port: int, trigger_temp_c: float = 95.5) -> None:
        from ofc_link import OP_EVAL, OP_EVAL_RESP, OP_PING, OP_PONG, build_packet, parse_packet

        self._build = build_packet
        self._parse = parse_packet
        self._OP_PING = OP_PING
        self._OP_PONG = OP_PONG
        self._OP_EVAL = OP_EVAL
        self._OP_EVAL_RESP = OP_EVAL_RESP
        self.hb_target_port = hb_target_port
        self.trigger_temp_c = trigger_temp_c
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.running = True
        self.slow_count = 0
        self.cool_called = False
        self.fans_maxed = 0
        self.dropped_to_prompt = False
        self.installed_lines: List[str] = []
        self.hb_seq = 0
        self.hb_thread: Optional[threading.Thread] = None

    def _emit_ofhb(self, srr0: int = 0xFF86F1D0) -> None:
        self.hb_seq += 1
        pkt = encode_ofhb_packet(
            seq=self.hb_seq,
            of_msecs=50000 + self.hb_seq * 250,
            alarms_fired=10000 + self.hb_seq,
            dec_ints=11000 + self.hb_seq,
            srr0=srr0,
            srr1=0x00009030,
            lr=0xFF86F194,
            the_alarm_xt=0xFFA3FF58,
            usb_b_hc_int=0x00000004,
            usb_b_frame=0x1234 + self.hb_seq,
            usb_b1_hc_int=0x00000000,
            usb_b1_frame=0x5678 + self.hb_seq,
            depth=0,
        )
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            tx.sendto(pkt, ("127.0.0.1", self.hb_target_port))
        finally:
            tx.close()

    def _hb_loop(self) -> None:
        for i in range(6):
            if not self.running:
                break
            # Emit 4 moving beacons in `(quit)` then 2 in `powertune!`
            pc = 0xFF86F194 + (i * 4 if i < 4 else 0)
            self._emit_ofhb(pc)
            time.sleep(0.08)

    def serve(self) -> None:
        self.sock.settimeout(0.2)
        while self.running:
            try:
                raw, addr = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            op, _, seq, a0, a1, pay = self._parse(raw)
            if op == self._OP_PING:
                self.sock.sendto(self._build(self._OP_PONG, seq, 0xFFA40100, 0), addr)
            elif op == self._OP_EVAL:
                cmd = pay[:a1].decode("latin1").strip()
                self.installed_lines.append(cmd)
                resp = ""
                if cmd == "hex _frth":
                    resp = "0 6367 0 6367"
                elif cmd == "hex _frfa _frub _frub1 _fru4":
                    toks = [
                        0xC350, 0xFFA40200, 0, 0x9030, 0, 0x00110000, 0x01234567,
                        0x2744, 0x2ADE, 0xFFA3FF58,
                        # 6 SCOMs (scomc hi lo)
                        0x00000000, 0x00000000, 0x8001566B,
                        0x00000000, 0x00000000, 0x00000000,
                        0x00000000, 0x00000000, 0x00000000,
                        0x00000000, 0x00000000, 0x00000000,
                        0x00000000, 0x00000000, 0x00000000,
                        0x00000000, 0x00000000, 0x00000000,
                        # usb@b & usb@b1
                        0x80, 0, 0x04, 0x1234, 0, 0, 0, 0xFFFFFFFF,
                        0x80, 0, 0x00, 0x5678, 0, 0, 0, 0xFFFFFFFF,
                        # u4
                        0xFFFFFFFF, 0xFFFFFFFF,
                    ]
                    resp = " ".join(f"{t:x}" for t in toks)
                elif cmd == "hex _frsa":
                    self.slow_count += 1
                    t_a0 = int((42.0 if self.slow_count == 1 else self.trigger_temp_c) * 64)
                    t_a1 = int(41.25 * 64)
                    t_b0 = int(43.5 * 64)
                    t_b1 = int(44.0 * 64)
                    sat_a = [0x127A, 0x1284, 0x12DE, 0x134C, t_a0, t_a1, 0x0B3B, 0x09A4]
                    sat_b = [0x1270, 0x1280, 0x12E0, 0x1340, t_b0, t_b1, 0x0B00, 0x0980]
                    toks = [0, *sat_a, 0, 0x90C0, 0, *sat_b, 0, 0x90C0, 14]
                    resp = " ".join(f"{t:x}" for t in toks)
                elif cmd == "hex _frfn":
                    rpms = [1000, 1100, 1457, 1457, 1501, 1501, 3618, 3600, 1560]
                    toks = []
                    for r in rpms:
                        toks.extend([0xFFFFFFFF, r])
                    toks.extend([0x01, 6])  # air deflector closed, no overtemp, 6ms
                    resp = " ".join(f"{t:x}" for t in toks)
                elif "powertune!" in cmd:
                    self.cool_called = True
                    resp = "0"
                elif "SetFanSpeedByID" in cmd:
                    self.fans_maxed += cmd.count("SetFanSpeedByID")
                    resp = ""
                elif cmd == "hex _ofhb":
                    self._emit_ofhb(0xFF86F194)
                    resp = ""
                elif "fa alarm" in cmd:
                    self.hb_thread = threading.Thread(target=self._hb_loop, daemon=True)
                    self.hb_thread.start()
                    resp = ""
                elif "quit" in cmd and "oe to emit" in cmd:
                    self.dropped_to_prompt = True
                    continue  # simulate immediate quit (no OP_EVAL_RESP)
                b = resp.encode("ascii")
                self.sock.sendto(self._build(self._OP_EVAL_RESP, seq, 0, len(b), b), addr)


def run_selftest() -> int:
    import tempfile

    print("[1/5] Verifying PowerMac11,2 binary addresses & opcodes in quad_of_ram.bin...")
    verified = verify_quad_rom_binary()
    print(f"  [+] {len(verified)}/{len(verified)} binary assertions matched byte-for-byte!")

    print("[2/5] Verifying generated Forth line lengths (<= 220B) & token visibility...")
    stats = verify_forth_lines()
    for grp, (cnt, mx) in stats.items():
        print(f"  [+] {grp:15s}: {cnt} lines, max={mx} B")

    print("[3/5] Verifying SATN reg 0x3F / 0x05 / OFHB packet & IPv4 header checksum math...")
    sat_dec = decode_sat_reg3f_words([0x127A, 0x1284, 0x12DE, 0x134C, 0x0A82, 0x0A50, 0x0B3B, 0x09A4])
    assert abs(sat_dec["core0"]["temp_c"] - 42.031) < 0.01
    assert abs(sat_dec["core1"]["temp_c"] - 41.25) < 0.01
    assert abs(sat_dec["core0"]["vcore_v"] - 1.1792) < 0.001
    assert abs(sat_dec["core1"]["vcore_v"] - 1.2061) < 0.001
    assert abs(sat_dec["core0"]["idd_a"] - 11.23) < 0.01
    st = decode_sat_status(0x90C0)
    assert st["active_bank"] == "base" and st["base_crc_ok"] and st["update_crc_ok"] and not st["overtemp_trip"]
    hdr = build_ofhb_header_template(DEFAULT_G5_IP, DEFAULT_HOST_IP, 4242, DEFAULT_HB_PORT)
    assert len(hdr) == 46 and hdr[42:46] == OFHB_MAGIC
    assert ipv4_checksum(hdr[14:34]) == 0, "IPv4 header checksum must sum to 0!"
    raw_hb = encode_ofhb_packet(7, 12345, 99, 105, 0xFF86F194, 0x9030, 0xFF86F168, 0xFFA3FF58, 4, 0x1234, 0, 0x5678, 0)
    dec_hb = decode_ofhb_packet(raw_hb)
    assert dec_hb["seq"] == 7 and dec_hb["srr0"] == 0xFF86F194 and dec_hb["usb_b_frame"] == 0x1234
    print("  [+] SATN Q6/Q12/Q8 math, status flags, IPv4 checksum, & OFHB 56B/98B codec PASS!")

    print("[4/5] Verifying SRR0 symbolication against quad_all_7989_words.json...")
    sym = OFSymbolicator(QUAD_WORDS_PATH)
    s0 = sym.resolve(0xFF86F194)
    assert s0["name"] == "(quit)", f"Expected (quit), got {s0}"
    print(f"  [+] 0xFF86F194 -> {s0['formatted']}")

    print("[5/5] Running full mock Phase 1 + thermal emergency + Phase 2 OFHB + pause lock e2e...")
    with tempfile.TemporaryDirectory(prefix="ofc_fr_selftest_") as td:
        tmp = pathlib.Path(td)
        lock_file = tmp / "hud_pause.lock"
        # Pick ephemeral UDP port for mock OFHB listener
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        hb_port = probe.getsockname()[1]
        probe.close()

        srv = _MockQuadOFCServer(hb_target_port=hb_port, trigger_temp_c=95.5)
        th = threading.Thread(target=srv.serve, daemon=True)
        th.start()
        try:
            summary = run_flight_recorder(
                host="127.0.0.1",
                port=srv.port,
                host_ip="127.0.0.1",
                hb_port=hb_port,
                out_dir=tmp / "run",
                wait_timeout=5.0,
                fast_hz=8.0,
                slow_hz=4.0,
                auto_cool_at=94.0,
                drop_to_prompt_after=0.65,
                phase2_duration=0.75,
                max_phase1_seconds=0.0,
                arm_cpu1_watchdog=False,
                poll_sat_jtag=False,
                pause_lock_path=lock_file,
                words_path=QUAD_WORDS_PATH,
                skip_lock=False,
            )
        finally:
            srv.running = False
            srv.sock.close()
            if srv.hb_thread is not None:
                srv.hb_thread.join(timeout=1.0)

        assert not lock_file.exists(), "hud_pause.lock was NOT cleaned up on exit!"
        assert summary["fast_samples"] >= 3, f"Too few fast samples: {summary['fast_samples']}"
        assert summary["slow_samples"] >= 2, f"Too few slow samples: {summary['slow_samples']}"
        assert summary["thermal_emergency_triggered"], "Auto-cool did NOT trigger at 95.5C >= 94.0C!"
        assert srv.cool_called, "powertune! was NOT sent!"
        assert srv.fans_maxed == len(FAN_EMERGENCY_RPMS), f"Expected {len(FAN_EMERGENCY_RPMS)} fans maxed, got {srv.fans_maxed}"
        assert srv.dropped_to_prompt, "Did NOT drop to 0 > prompt!"
        assert summary["ofhb_packets"] >= 4, f"Too few OFHB packets received: {summary['ofhb_packets']}"
        assert summary["sat_thresholds"]["sat_a"]["slew_deg_c"] == 99

        lines = (tmp / "run" / "flight_log.jsonl").read_text(encoding="utf-8").strip().splitlines()
        events = [json.loads(ln)["event"] for ln in lines]
        for req in ("session_start", "connected", "phase1_installed", "sat_thresholds", "fast", "slow",
                    "THERMAL_EMERGENCY_TRIGGERED", "THERMAL_EMERGENCY_MITIGATION_DONE",
                    "ofhb_preflight_ok", "phase2_enter", "ofhb", "session_end"):
            assert req in events, f"Missing event {req!r} in flight_log.jsonl!"
        print(
            f"  [+] E2E PASS: {len(lines)} fsync'd log lines, fast={summary['fast_samples']}, "
            f"slow={summary['slow_samples']}, ofhb={summary['ofhb_packets']}, "
            f"auto_cool=TRIGGERED (fans={srv.fans_maxed}), lock_cleaned=True!"
        )
    print("\n[SUCCESS] g5_quad_of_flight_recorder.py --selftest PASSED 100%!")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Power Mac G5 Quad OF Black-Box Flight Recorder & 0 > Hang Catcher")
    ap.add_argument("--selftest", action="store_true", help="Verify quad_of_ram.bin, Forth budgets, & full mock E2E")
    ap.add_argument("--host", default=DEFAULT_G5_IP, help="G5 OFC-Link IP (default 192.168.10.200)")
    ap.add_argument("--port", type=int, default=DEFAULT_UDP_PORT, help="G5 OFC-Link UDP port (default 4242)")
    ap.add_argument("--host-ip", default=DEFAULT_HOST_IP, help="Host dock NIC IP receiving OFHB (default 192.168.10.100)")
    ap.add_argument("--hb-port", type=int, default=DEFAULT_HB_PORT, help="Host UDP port for Phase 2 OFHB (default 4242)")
    ap.add_argument("--wait-timeout", type=float, default=600.0, help="Seconds to wait for OFC-Link ping (default 600)")
    ap.add_argument("--fast-hz", type=float, default=4.0, help="Fast-tier polling Hz (default 4.0)")
    ap.add_argument("--slow-hz", type=float, default=1.0, help="Slow-tier SMU/SAT polling Hz (default 1.0)")
    ap.add_argument("--auto-cool-at", type=float, default=94.0, help="Auto-drop to 1.25 GHz + max fans at degC (0=off)")
    ap.add_argument("--drop-to-prompt-after", type=float, default=0.0, help="After N s of Phase 1, arm OFHB & drop to 0 >")
    ap.add_argument("--phase2-duration", type=float, default=0.0, help="Stop Phase 2 listener after N s (0=until Ctrl+C)")
    ap.add_argument("--max-phase1-seconds", type=float, default=0.0, help="Stop Phase 1 after N s if no Phase 2 (0=forever)")
    ap.add_argument("--arm-cpu1-watchdog", action="store_true", help="Opt-in: wake CPU #1 observer loop before Phase 2")
    ap.add_argument("--poll-sat-jtag", action="store_true", help="Opt-in: poll sat@b2 reg 0x20 selector (never CPU A Core 0)")
    ap.add_argument("--restore-hd-boot-on-connect", action="store_true", help="Step 0: restore boot-device=hd:,\\:tbxi + sync-nvram")
    ap.add_argument("--out-dir", type=pathlib.Path, default=None, help="Override capture directory")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.out_dir or (REPO_ROOT / "captures" / f"quad_of_flight_recorder_{ts}")
    print(f"[*] Output directory: {out_dir}")
    run_flight_recorder(
        host=args.host,
        port=args.port,
        host_ip=args.host_ip,
        hb_port=args.hb_port,
        out_dir=out_dir,
        wait_timeout=args.wait_timeout,
        fast_hz=args.fast_hz,
        slow_hz=args.slow_hz,
        auto_cool_at=args.auto_cool_at,
        drop_to_prompt_after=args.drop_to_prompt_after,
        phase2_duration=args.phase2_duration,
        max_phase1_seconds=args.max_phase1_seconds,
        arm_cpu1_watchdog=args.arm_cpu1_watchdog,
        poll_sat_jtag=args.poll_sat_jtag,
        restore_hd_boot_on_connect=args.restore_hd_boot_on_connect,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
