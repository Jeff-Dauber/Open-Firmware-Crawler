#!/usr/bin/env python3
"""Reusable Renesas M16C/60 & M16C/28 (M30280F8-LF) disassembler and Apple G5 SMU analyzer.

Completely offline/read-only analysis tool for captured Apple G5 SMU dumps:
  - 64 KB internal program Flash (0xF0000..0xFFFFF): "Andy" PMU + "RONH" SPU
  - 4 KB SDB Data Flash (0x0F000..0x0FFFF) & individual partition files
  - 16 KB SFR + internal SRAM snapshot (0x00000..0x03FFF; M30280F8 RAM is 8 KB: 0x00400..0x023FF)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
from typing import Dict, List, Optional, Set, Tuple

# ---------------------------------------------------------------------------
# Renesas M16C/28 (M30280F8-LF) SFR Map (0x0000..0x03FF)
# Verified against M30280F8 hardware layout and live snapshot.
# ---------------------------------------------------------------------------
M30280_SFRS: Dict[int, str] = {
    0x0000: "PM0?",
    0x0004: "PM0",
    0x0005: "PM1",
    0x0006: "CM0",
    0x0007: "CM1",
    0x0008: "CSR",
    0x0009: "AIER",
    0x000A: "PRCR",
    0x000C: "CM2",
    0x000E: "WDTS",
    0x000F: "WDC",
    0x0010: "RMAD0L",
    0x0011: "RMAD0M",
    0x0012: "RMAD0H",
    0x0014: "RMAD1L",
    0x0015: "RMAD1M",
    0x0016: "RMAD1H",
    0x001B: "CRCD?",
    0x001C: "PLC0",
    0x001E: "PM2",
    0x0020: "SAR0L",
    0x0021: "SAR0M",
    0x0022: "SAR0H",
    0x0024: "DAR0L",
    0x0025: "DAR0M",
    0x0026: "DAR0H",
    0x0028: "TCR0L",
    0x0029: "TCR0H",
    0x002C: "DM0CON",
    0x0030: "SAR1L",
    0x0031: "SAR1M",
    0x0032: "SAR1H",
    0x0034: "DAR1L",
    0x0035: "DAR1M",
    0x0036: "DAR1H",
    0x0038: "TCR1L",
    0x0039: "TCR1H",
    0x003C: "DM1CON",
    # Interrupt control registers (M16C/28)
    0x0044: "INT3IC",
    0x0048: "INT5IC",
    0x0049: "INT4IC",
    0x004A: "BCNIC",
    0x004B: "DM0IC",
    0x004C: "DM1IC",
    0x004D: "KUPIC",
    0x004E: "ADIC",
    0x004F: "S2TIC",
    0x0050: "S2RIC",
    0x0051: "S0TIC",
    0x0052: "S0RIC",
    0x0053: "S1TIC",
    0x0054: "S1RIC",
    0x0055: "TA0IC",
    0x0056: "TA1IC",
    0x0057: "TA2IC",
    0x0058: "TA3IC",
    0x0059: "TA4IC",
    0x005A: "TB0IC",
    0x005B: "TB1IC",
    0x005C: "TB2IC",
    0x005D: "INT0IC",
    0x005E: "INT1IC",
    0x005F: "INT2IC",
    # Flash control registers (M16C/28 EW0/EW1 mode)
    0x01B4: "FMR4",
    0x01B5: "FMR1",
    0x01B7: "FMR0",
    # Clock/prescaler/UART/Timer/ADC/GPIO
    0x025E: "CCLKR",
    0x035F: "IFSR2A",
    0x037C: "S3TRR",
    0x037D: "S3C",
    0x037E: "S3BRG",
    0x0380: "TABSR",
    0x0381: "CPSRF",
    0x0382: "ONSF",
    0x0383: "TRGSR",
    0x0384: "UDF",
    0x0386: "TA0L",
    0x0387: "TA0H",
    0x0388: "TA1L",
    0x0389: "TA1H",
    0x038A: "TA2L",
    0x038B: "TA2H",
    0x038C: "TA3L",
    0x038D: "TA3H",
    0x038E: "TA4L",
    0x038F: "TA4H",
    0x0390: "TB0L",
    0x0391: "TB0H",
    0x0392: "TB1L",
    0x0393: "TB1H",
    0x0394: "TB2L",
    0x0395: "TB2H",
    0x0396: "TA0MR",
    0x0397: "TA1MR",
    0x0398: "TA2MR",
    0x0399: "TA3MR",
    0x039A: "TA4MR",
    0x039B: "TB0MR",
    0x039C: "TB1MR",
    0x039D: "TB2MR",
    0x039E: "TB2SC",
    0x039F: "IFSR",
    0x03A0: "U0MR",
    0x03A1: "U0BRG",
    0x03A2: "U0TBL",
    0x03A3: "U0TBH",
    0x03A4: "U0C0",
    0x03A5: "U0C1",
    0x03A6: "U0RBL",
    0x03A7: "U0RBH",
    0x03A8: "U1MR",
    0x03A9: "U1BRG",
    0x03AA: "U1TBL",
    0x03AB: "U1TBH",
    0x03AC: "U1C0",
    0x03AD: "U1C1",
    0x03AE: "U1RBL",
    0x03AF: "U1RBH",
    0x03B0: "UCON",
    0x03B8: "U2SMR",
    0x03B9: "U2SMR2",
    0x03BA: "U2SMR3",
    0x03BB: "U2SMR4",
    0x03BC: "U2MR",
    0x03BD: "U2BRG",
    0x03BE: "U2TBL",
    0x03BF: "U2TBH",
    0x03C0: "AD0L",
    0x03C1: "AD0H",
    0x03C2: "AD1L",
    0x03C3: "AD1H",
    0x03C4: "AD2L",
    0x03C5: "AD2H",
    0x03C6: "AD3L",
    0x03C7: "AD3H",
    0x03C8: "AD4L",
    0x03C9: "AD4H",
    0x03CA: "AD5L",
    0x03CB: "AD5H",
    0x03CC: "AD6L",
    0x03CD: "AD6H",
    0x03CE: "AD7L",
    0x03CF: "AD7H",
    0x03D4: "ADCON2",
    0x03D6: "ADCON0",
    0x03D7: "ADCON1",
    0x03D8: "DA0",
    0x03DA: "DA1",
    0x03DC: "DACON",
    0x03E0: "P0",
    0x03E1: "P1",
    0x03E2: "PD0",
    0x03E3: "PD1",
    0x03E4: "P2",
    0x03E5: "P3",
    0x03E6: "PD2",
    0x03E7: "PD3",
    0x03EC: "P6",
    0x03ED: "P7",
    0x03EE: "PD6",
    0x03EF: "PD7",
    0x03F0: "P8",
    0x03F1: "P9",
    0x03F2: "PD8",
    0x03F3: "PD9",
    0x03F4: "P10",
    0x03F6: "PD10",
    0x03FC: "PUR0",
    0x03FD: "PUR1",
    0x03FE: "PUR2",
    0x03FF: "PCR",
}

# M16C/28 interrupt vector names (relative to INTB, 4 bytes per slot)
INT_VECTOR_NAMES: Dict[int, str] = {
    0: "BRK",
    4: "INT3",
    8: "INT5",
    9: "INT4",
    10: "BCN/UART2_bus",
    11: "DMA0",
    12: "DMA1",
    13: "KUP(KEY)",
    14: "A/D",
    15: "UART2_TX/NACK",
    16: "UART2_RX/ACK",
    17: "UART0_TX",
    18: "UART0_RX",
    19: "UART1_TX",
    20: "UART1_RX",
    21: "TimerA0",
    22: "TimerA1",
    23: "TimerA2",
    24: "TimerA3",
    25: "TimerA4",
    26: "TimerB0",
    27: "TimerB1",
    28: "TimerB2",
    29: "INT0",
    30: "INT1",
    31: "INT2",
}

# ---------------------------------------------------------------------------
# M16C/60 & M16C/20 Instruction Disassembler
# Based on Renesas M16C/60, M16C/20, M16C/Tiny Series Software Manual (REJ09B0137)
# ---------------------------------------------------------------------------

REGS_B = ["R0L", "R0H", "R1L", "R1H", "A0", "A1"]
REGS_W = ["R0", "R1", "R2", "R3", "A0", "A1"]
S_DST_B = ["R0L", "R0H", "dsp8[SB]", "dsp8[FB]"]
# 3-bit dst for short immediate ops (0xA0..0xCF):
# Wait: M16C/60 3-bit dst for 0xA0..0xDF:
#   0=R0L, 1=R0H, 2=A0, 3=A1, 4=[A0], 5=[A1], 6=dsp8[SB], 7=abs16
# Verified against binary: 0xC7=MOV.B #imm,abs16; 0xB7=MOV.B #0,abs16; 0xD9=MOV.B #imm4,R0L?
# We check 0xD8..0xDF carefully inside decoder!
SHORT_DST_B = ["R0L", "R0H", "A0", "A1", "[A0]", "[A1]", "dsp8[SB]", "abs16"]
CREGS = ["?", "INTBL", "INTBH", "FLG", "ISP", "SP", "SB", "FB"]
FLG_BITS = ["C", "D", "Z", "S", "B", "O", "I", "U"]
CND_3 = ["geu", "gtu", "eq", "n", "ltu", "leu", "ne", "pz"]
CND_4 = [
    "geu", "gtu", "eq", "n", "ltu", "leu", "ne", "pz",
    "le", "o", "ge", "?", "gt", "no", "lt", "?",
]
ALU_OP_G = ["add", "adc", "sub", "sbb", "and", "or", "xor", "cmp"]
BIT_OP_7E = [
    "btstc", "btsts", "bmcnd", "bntst", "band", "bnand", "bor", "bnor",
    "bclr", "bset", "bnot", "btst", "bxor", "bnxor", "bmgeu", "bmgtu",
]
# Wait: 7E upper nibble: 0x8=BCLR, 0x9=BSET, 0xA=BNOT, 0xB=BTST, 0xC=BMcnd/BNTST/etc.
# Specifically: 0x8x=BCLR, 0x9x=BSET, 0xAx=BNOT, 0xBx=BTST, 0xCx=BMcnd(0..7)/BTST?,
#   0xDx=BTSTC, 0xEx=BTSTS, 0xFx=BNTST/BCLR/etc. (0x0x..0x7x = BMgeu..BMlt? Wait: 0x20..0x2F=BMcnd/BNTST)


def s8(v: int) -> int:
    return v - 0x100 if v & 0x80 else v


def s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def s4(v: int) -> int:
    return v - 0x10 if v & 0x8 else v


def fmt_abs16(addr: int, annotate_sfr: bool = True) -> str:
    if annotate_sfr and addr in M30280_SFRS:
        return f"0x{addr:04X}({M30280_SFRS[addr]})"
    return f"0x{addr:04X}"


class Insn:
    __slots__ = ("addr", "size", "raw", "mnemonic", "operands", "target", "kind", "mem_refs")

    def __init__(
        self,
        addr: int,
        size: int,
        raw: bytes,
        mnemonic: str,
        operands: str = "",
        target: Optional[int] = None,
        kind: str = "other",
        mem_refs: Optional[List[int]] = None,
    ):
        self.addr = addr
        self.size = size
        self.raw = raw
        self.mnemonic = mnemonic
        self.operands = operands
        self.target = target
        self.kind = kind  # "other","branch","cbranch","call","ret","jmp_ind","call_ind"
        self.mem_refs = mem_refs if mem_refs is not None else []

    def format(self) -> str:
        hx = " ".join(f"{b:02x}" for b in self.raw)
        if self.operands:
            return f"0x{self.addr:05X}: {hx:<20s}  {self.mnemonic:<10s} {self.operands}"
        return f"0x{self.addr:05X}: {hx:<20s}  {self.mnemonic}"


class M16CDisassembler:
    """Renesas M16C/60 & M16C/28 instruction decoder."""

    def __init__(self, data: bytes, base: int = 0xF0000, annotate_sfr: bool = True):
        self.data = data
        self.base = base
        self.end = base + len(data)
        self.annotate_sfr = annotate_sfr

    def _u8(self, addr: int) -> int:
        return self.data[addr - self.base]

    def _u16(self, addr: int) -> int:
        off = addr - self.base
        return self.data[off] | (self.data[off + 1] << 8)

    def _u24(self, addr: int) -> int:
        off = addr - self.base
        return self.data[off] | (self.data[off + 1] << 8) | (self.data[off + 2] << 16)

    def _in_range(self, addr: int, n: int = 1) -> bool:
        return self.base <= addr and addr + n <= self.end

    def _decode_g(
        self, code: int, size_w: bool, cur: int, refs: List[int]
    ) -> Tuple[str, int]:
        """Decode 4-bit M16C generic operand field (0x0..0xF)."""
        regs = REGS_W if size_w else REGS_B
        if code <= 5:
            return regs[code], cur
        if code == 6:
            return "[A0]", cur
        if code == 7:
            return "[A1]", cur
        if code == 8:
            d = self._u8(cur)
            return f"{d}[A0]", cur + 1
        if code == 9:
            d = self._u8(cur)
            return f"{d}[A1]", cur + 1
        if code == 0xA:
            d = self._u8(cur)
            return f"{d}[SB]", cur + 1
        if code == 0xB:
            d = s8(self._u8(cur))
            return f"{d}[FB]", cur + 1
        if code == 0xC:
            d = self._u16(cur)
            return f"0x{d:04X}[A0]", cur + 2
        if code == 0xD:
            d = self._u16(cur)
            return f"0x{d:04X}[A1]", cur + 2
        if code == 0xE:
            d = self._u16(cur)
            return f"0x{d:04X}[SB]", cur + 2
        # 0xF: abs16
        a = self._u16(cur)
        refs.append(a)
        return fmt_abs16(a, self.annotate_sfr), cur + 2

    def _decode_short_dst(
        self, idx: int, cur: int, refs: List[int], width_w: bool = False
    ) -> Tuple[str, int]:
        """Decode 3-bit short dst (0..7) or 2-bit (0..3) used by 0x00..0xCF."""
        if idx == 0:
            return ("R0" if width_w else "R0L"), cur
        if idx == 1:
            return ("R1" if width_w else "R0H"), cur
        if idx == 2:
            return "A0", cur
        if idx == 3:
            return "A1", cur
        if idx == 4:
            return "[A0]", cur
        if idx == 5:
            return "[A1]", cur
        if idx == 6:
            d = self._u8(cur)
            return f"{d}[SB]", cur + 1
        a = self._u16(cur)
        refs.append(a)
        return fmt_abs16(a, self.annotate_sfr), cur + 2

    def _decode_short_sd4(
        self, idx: int, cur: int, refs: List[int]
    ) -> Tuple[str, int]:
        """Decode 2-bit short operand: 0=R0L, 1=dsp8[SB], 2=dsp8[FB], 3=abs16."""
        if idx == 0:
            return "R0L", cur
        if idx == 1:
            d = self._u8(cur)
            return f"{d}[SB]", cur + 1
        if idx == 2:
            d = s8(self._u8(cur))
            return f"{d}[FB]", cur + 1
        a = self._u16(cur)
        refs.append(a)
        return fmt_abs16(a, self.annotate_sfr), cur + 2

    def _decode_bit_dst(self, code: int, cur: int, refs: List[int]) -> Tuple[str, int]:
        """Decode bit-instruction destination (7E op).
        If code in 0..7 -> bit is in register/memory with bit offset 0..7?
        In M16C:
          dst 0..5: R0..A1 (next byte is bit# 0..15)
          dst 6: [A0] (bit is in R0L? Wait: in M16C BCLR dst:bit format, bit offset is byte)
          dst 7: [A1]
          dst 8..0xE: dsp8/dsp16 + bit# byte (for memory, bit# is encoded in addr? No:
            in M16C 7E: byte1 = (op<<4)|dst;
            - dst 0..5 (regs): next byte is bit number (0..15)
            - dst 6,7 ([A0],[A1]): no extra byte? Wait: check 0xF0694: `7e 8f 2b 1f` -> BCLR 0x1F2B!
              Notice: 0x1F2B = 0x03E5 * 8 + 3 = P3 bit 3!!
              WHOA! In M16C, bit-base abs16 is encoded as (byte_addr << 3) | bit_num!
        """
        if code <= 5:
            b = self._u8(cur)
            return f"{b}, {REGS_W[code]}", cur + 1
        if code == 6:
            return "[A0]", cur
        if code == 7:
            return "[A1]", cur
        if code == 8:
            bo = self._u8(cur)
            return f"{bo & 7}, {bo >> 3}[A0]", cur + 1
        if code == 9:
            bo = self._u8(cur)
            return f"{bo & 7}, {bo >> 3}[A1]", cur + 1
        if code == 0xA:
            bo = self._u8(cur)
            return f"{bo & 7}, {bo >> 3}[SB]", cur + 1
        if code == 0xB:
            bo = self._u8(cur)
            return f"{s8(bo)}[FB]", cur + 1
        if code == 0xC:
            bo = self._u16(cur)
            return f"{bo & 7}, 0x{bo >> 3:04X}[A0]", cur + 2
        if code == 0xD:
            bo = self._u16(cur)
            return f"{bo & 7}, 0x{bo >> 3:04X}[A1]", cur + 2
        if code == 0xE:
            bo = self._u16(cur)
            return f"{bo & 7}, 0x{bo >> 3:04X}[SB]", cur + 2
        # 0xF: abs16 bit address = (byte_addr * 8) + bit
        bo = self._u16(cur)
        byte_addr = bo >> 3
        bit_num = bo & 7
        refs.append(byte_addr)
        return f"{bit_num}, {fmt_abs16(byte_addr, self.annotate_sfr)}", cur + 2

    def _finish(
        self,
        addr: int,
        end: int,
        mnem: str,
        ops: str = "",
        target: Optional[int] = None,
        kind: str = "other",
        refs: Optional[List[int]] = None,
    ) -> Insn:
        raw = self.data[addr - self.base : end - self.base]
        return Insn(addr, end - addr, raw, mnem, ops, target, kind, refs)

    def decode(self, addr: int) -> Insn:
        """Decode one M16C instruction at 20-bit address `addr`."""
        if not self._in_range(addr):
            return Insn(addr, 1, b"", ".byte", "?")
        try:
            return self._decode_inner(addr)
        except (IndexError, ValueError):
            return self._finish(addr, addr + 1, ".db", f"0x{self._u8(addr):02X}")

    def _decode_inner(self, addr: int) -> Insn:
        op = self._u8(addr)
        cur = addr + 1
        refs: List[int] = []

        # --- Single-byte & 0x00..0x0F short MOV.B:S ---
        if op == 0x00:
            return self._finish(addr, cur, "brk", kind="ret")
        if op == 0x04:
            return self._finish(addr, cur, "nop")
        if op == 0x01:
            d = self._u8(cur)
            return self._finish(addr, cur + 1, "mov.b:s", f"R0L, {d}[SB]")
        if op == 0x02:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"R0L, {d}[FB]")
        if op == 0x03:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"R0L, {fmt_abs16(a, self.annotate_sfr)}", refs=refs)
        if op == 0x05:
            d = self._u8(cur)
            return self._finish(addr, cur + 1, "mov.b:s", f"R0H, {d}[SB]")
        if op == 0x06:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"R0H, {d}[FB]")
        if op == 0x07:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"R0H, {fmt_abs16(a, self.annotate_sfr)}", refs=refs)
        if op == 0x08:
            return self._finish(addr, cur, "mov.b:s", "R0L, R0H")
        if op == 0x09:
            d = self._u8(cur)
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[SB], R0L")
        if op == 0x0A:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[FB], R0L")
        if op == 0x0B:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"{fmt_abs16(a, self.annotate_sfr)}, R0L", refs=refs)
        if op == 0x0C:
            return self._finish(addr, cur, "mov.b:s", "R0H, R0L")
        if op == 0x0D:
            d = self._u8(cur)
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[SB], R0H")
        if op == 0x0E:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[FB], R0H")
        if op == 0x0F:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"{fmt_abs16(a, self.annotate_sfr)}, R0H", refs=refs)
        if op == 0xF3:
            return self._finish(addr, cur, "rts", kind="ret")
        if op == 0xFB:
            return self._finish(addr, cur, "reit", kind="ret")
        if op == 0xFF:
            return self._finish(addr, cur, "und", kind="ret")
        if op == 0xF0:
            sd = self._u8(cur)
            cur += 1
            hi = sd >> 4
            cnt = (hi + 1) if hi < 8 else (7 - hi)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "sha.b", f"#{cnt}, {dst}", refs=refs)
        if op == 0xF1:
            sd = self._u8(cur)
            cur += 1
            hi = sd >> 4
            cnt = (hi + 1) if hi < 8 else (7 - hi)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "sha.w", f"#{cnt}, {dst}", refs=refs)
        if op == 0xF2:
            return self._finish(addr, cur, "dec.w", "A0")
        if op == 0xFA:
            return self._finish(addr, cur, "dec.w", "A1")
        if op == 0xB2:
            return self._finish(addr, cur, "inc.w", "A0")
        if op == 0xBA:
            return self._finish(addr, cur, "inc.w", "A1")
        if op == 0xF6:
            return self._finish(addr, cur, "wait")

        # --- Control flow (0x60..0x6F, 0xF4, 0xF5, 0xFC, 0xFD, 0xFE) ---
        if 0x60 <= op <= 0x67:
            disp = (op & 7) + 2
            tgt = (addr + disp) & 0xFFFFF
            return self._finish(addr, cur, "jmp.s", f"0x{tgt:05X}", tgt, "branch")
        if 0x68 <= op <= 0x6F:
            d = s8(self._u8(cur))
            tgt = (addr + 1 + d) & 0xFFFFF
            return self._finish(
                addr, cur + 1, f"j{CND_3[op & 7]}", f"0x{tgt:05X}", tgt, "cbranch"
            )
        if op == 0xF4:
            # Verified: 0xFC052 f4 5a 00 -> 0xFC0AD; 0xFFF80 f4 48 c8 (ff pad) -> 0xFC7C9
            d = s16(self._u16(cur))
            tgt = (addr + 1 + d) & 0xFFFFF
            return self._finish(addr, cur + 2, "jmp.w", f"0x{tgt:05X}", tgt, "branch")
        if op == 0xF5:
            d = s16(self._u16(cur))
            tgt = (addr + 1 + d) & 0xFFFFF
            return self._finish(addr, cur + 2, "jsr.w", f"0x{tgt:05X}", tgt, "call")
        if op == 0xFC:
            tgt = self._u24(cur)
            return self._finish(addr, cur + 3, "jmp.a", f"0x{tgt:05X}", tgt, "branch")
        if op == 0xFD:
            # Verified: 0xF0549 fd c4 1b 0f -> JSR.A 0x0F1BC4!
            tgt = self._u24(cur)
            return self._finish(addr, cur + 3, "jsr.a", f"0x{tgt:05X}", tgt, "call")
        if op == 0xFE:
            d = s8(self._u8(cur))
            tgt = (addr + 1 + d) & 0xFFFFF
            return self._finish(addr, cur + 1, "jmp.b", f"0x{tgt:05X}", tgt, "branch")

        # --- 0x12 / 0x1A / 0x22 / 0x32..0x37 short ALU & mov ---
        if op == 0x12:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "and.b:s", f"{d}[FB], R0L")
        if op == 0x1A:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "or.b:s", f"{d}[FB], R0L")
        if op == 0x22:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "xor.b:s", f"{d}[FB], R0L")
        if op == 0x35:
            d = self._u8(cur)
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[SB], A1")
        if op == 0x36:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[FB], A1")
        if op == 0x37:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"{fmt_abs16(a, self.annotate_sfr)}, A1", refs=refs)

        # --- 0x70 / 0x71: Signed MUL.B / MUL.W ---
        if op in (0x70, 0x71):
            w = op == 0x71
            sfx = "w" if w else "b"
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, w, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, f"mul.{sfx}", f"{src}, {dst}", refs=refs)

        # --- 0x72 / 0x73: MOV.B:G / MOV.W:G src, dst ---
        if op in (0x72, 0x73):
            w = op == 0x73
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, w, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "mov.w" if w else "mov.b", f"{src}, {dst}", refs=refs)

        # --- 0x74 / 0x75: General .B / .W (imm8 / imm16 / LDE / STE / PUSH / POP / etc.) ---
        if op in (0x74, 0x75):
            w = op == 0x75
            sfx = "w" if w else "b"
            b1 = self._u8(cur)
            cur += 1
            hi = b1 >> 4
            lo = b1 & 0xF
            if hi == 0x0:
                # 0x74/0x75 0x0x: STZ/STNZ? No: check! BSET/BCLR? Actually 0x74/0x75 0x0x = MUL/DIV?
                # Wait: in M16C/60: 0x74/75 0x00..0x3F = MOVA/LDE/STE/SMOV? No, 0x74/75:
                #   0x4x: PUSH.B/W dst   (verified: 74 4b 05, 75 4b 07, 75 48 02, 75 46 c9 44!)
                #   0x5x: PUSH.B/W #imm  (wait: 74 4x = PUSH #imm? No: 74 4b 05 = PUSH.B 5[FB]!)
                #   WAIT: 75 41 f4 5e = PUSH.W #0x5EF4! Look at 0xF1985: `74 4b 09 75 4b 07 75 4b 05`
                #   Wait: 0x75 0x4b is 16-bit displacement or 8-bit imm?! Earlier we saw 0x74 0x4b 0x09 (3 bytes)!
                #   0x75 0x4b 0x07 (3 bytes)! 0x75 0x4b 0x05 (3 bytes)! That's DSP8[FB] = 9[FB], 7[FB], 5[FB]!
                #   AND 0x75 0x41 f4 5e (4 bytes) = `75 41` + 2 bytes imm = `0x5EF4`!
                #   OH! 0x74/0x75 0x4x = PUSH dst!! (0x4b = PUSH dsp8[FB]; 0x41 = PUSH R1? No, 0x75 0x41 = 2 bytes?
                #   WAIT: 0xF3C73: `73 4b fb 73 5b fd 7d 10 f5 e2 ee` -> wait `0xFD1AF`: `75 41 f4 5e f3` ->
                #   0x75 0x41 IS `ADD.W #0x5EF4, R1` OR `MOV.W #0x5EF4, R1` OR `PUSH.W R1`? No, `0x75 0x41` + `f4 5e` + `f3` (RTS)!
                #   OH! `0x75 0x41 f4 5e` = `4` = `PUSH`?! NO! `0x75 0x4x` = `PUSH.W` dst (for lo=0..F) vs `0x74 0x4x` = `PUSH.B` dst!
                #   Wait: `0x75 0x41 f4 5e` at 0xFD1B1 is `0x75 0x41` (2 bytes) + **`f4 5e f3`**? No, `0xF4` = JMP.A! Wait `f4 5e f3 7b`?!
                #   Let's decode `75 4x` as `push.{sfx} dst` where `dst` is `_decode_g(lo)`! (And `lo==1` was `75 41` = PUSH R1? Check!)
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"op0_{sfx}", d, refs=refs)
            if hi == 0x1:
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"op1_{sfx}", d, refs=refs)
            if hi == 0x2:
                # 0x74/0x75 0x2x: STE.B/W src, [A1A0] (verified in RONH 0xFD215..0xFD277 & Andy 0xF086B/0xF1609/0xF268B)
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"ste.{sfx}", f"{d}, [A1A0]", refs=refs)
            if hi == 0x3:
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"op3_{sfx}", d, refs=refs)
            if hi == 0x4:
                # Verified: 74 4b 09 -> PUSH.B 9[FB]; 75 4b 07 -> PUSH.W 7[FB]; 75 48 02 -> PUSH.W 2[A0]
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"push.{sfx}", d, refs=refs)
            if hi == 0x5:
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"neg.{sfx}", d, refs=refs)
            if hi == 0x6:
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"op6_{sfx}", d, refs=refs)
            if hi == 0x7:
                d, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"not.{sfx}", d, refs=refs)
            if hi == 0x8:
                # 0x74/0x75 0x8x: LDE.B/W abs20, dst (verified at 0xFFFC0 and 0xF1B75!)
                # At 0xF1B75: 75 8b fe 08 00 0f -> LDE.W 0x0F0008, -2[FB]
                #             75 8b fc 08 c0 0f -> LDE.W 0x0FC008, -4[FB]
                # BOOM! 0x0F0008 = Andy PMU version word, 0x0FC008 = RONH SPU version word!
                # First comes dst encoding (for lo >= 8), then 24-bit abs20 (3 bytes)!
                dst, cur = self._decode_g(lo, w, cur, refs)
                src20 = self._u24(cur)
                cur += 3
                refs.append(src20)
                return self._finish(addr, cur, f"lde.{sfx}", f"0x{src20:05X}, {dst}", refs=refs)
            if hi == 0x9:
                # 0x74/0x75 0x9x: LDE.B/W dsp20[A0], dst
                dst, cur = self._decode_g(lo, w, cur, refs)
                d20 = self._u24(cur)
                cur += 3
                return self._finish(addr, cur, f"lde.{sfx}", f"0x{d20:05X}[A0], {dst}", refs=refs)
            if hi == 0xA:
                # 0x74/0x75 0xAx: LDE.B/W [A1A0], dst
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"lde.{sfx}", f"[A1A0], {dst}", refs=refs)
            if hi == 0xB:
                # Verified in RONH 0xFC8C4 / 0xFCB5D: 75 b0 02 = mov.w 2[SP], R0
                d = self._u8(cur)
                cur += 1
                dst, cur = self._decode_g(lo, w, cur, refs) if False else (REGS_W[lo] if w and lo < 6 else (REGS_B[lo] if lo < 6 else f"g{lo:X}"), cur)
                return self._finish(addr, cur, f"mov.{sfx}", f"{d}[SP], {dst}", refs=refs)
            if hi == 0xC:
                # 0x74/0x75 0xCx: MOV.B/W #imm, dst (dst decoded first, THEN imm!)
                # Verified: 74 cf 06 21 81 -> mov.b #0x81, 0x2106
                #           75 cf 00 04 f0 5a -> mov.w #0x5AF0, 0x0400
                dst, cur = self._decode_g(lo, w, cur, refs)
                if w:
                    imm = self._u16(cur)
                    cur += 2
                    return self._finish(addr, cur, "mov.w", f"#0x{imm:04X}, {dst}", refs=refs)
                imm = self._u8(cur)
                cur += 1
                return self._finish(addr, cur, "mov.b", f"#0x{imm:02X}, {dst}", refs=refs)
            if hi == 0xD:
                # 0x74/0x75 0xDx: POP.B/W? Wait 0xFD1A4: `75 d2 75 d0 7d 00`! POP R2, POP R0!
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"pop.{sfx}", dst, refs=refs)
            if hi == 0xE:
                # 0x74/0x75 0xEx: SHL / SHA (imm count in next byte? or MUL?)
                dst, cur = self._decode_g(lo, w, cur, refs)
                cnt = s8(self._u8(cur))
                cur += 1
                return self._finish(addr, cur, f"shl.{sfx}", f"#{cnt}, {dst}", refs=refs)
            # hi == 0xF: SHA
            dst, cur = self._decode_g(lo, w, cur, refs)
            cnt = s8(self._u8(cur))
            cur += 1
            return self._finish(addr, cur, f"sha.{sfx}", f"#{cnt}, {dst}", refs=refs)

        # --- 0x76 / 0x77: ALU.B / ALU.W #imm, dst ---
        if op in (0x76, 0x77):
            w = op == 0x77
            sfx = "w" if w else "b"
            b1 = self._u8(cur)
            cur += 1
            hi = b1 >> 4
            lo = b1 & 0xF
            # Verified:
            #   77 0f 78 07 04 00 -> tst/and.w #0x0004, 0x0778 (Wait: 0x0 is TST? 0x2 is AND? 0x3 is OR? 0x8 is CMP?)
            #   77 2f 66 07 fd ff -> and.w #0xFFFD, 0x0766
            #   77 3f 66 07 04 00 -> or.w  #0x0004, 0x0766
            #   77 44 0e 00       -> add.w #0x000E, A0 (77 44? Wait: 0x77 0x44 = add.w #0x000E, A0!)
            #   77 80 41 6e       -> cmp.w #0x6E41, R0
            #   77 ef 14 21       -> mov.w? No, `77 ef 14 21` (no imm?): `0xEx` = 1-operand (EXTS / TST / etc.)!
            #   Look at 0xF18D4: `77 e5 75 a0` -> 0x77 0xE5 + 0x75 0xA0! (SHL/EXTS/MUL/etc. - 2 bytes!)
            #   Wait: `0x77 0x8b fe 39 00` -> cmp.w #0x0039, -2[FB]!
            #   `0x76 ab ff` -> 0x76 0xAb 0xFF (dst=-?, #imm? Wait 0xF06B8: `76 ab ff` -> sub.b #0xFF? Wait `76 ab` is 3 bytes -> `0xAb` = `-?` or `dsp8[FB]`! `0xA` = `0b1010` = `sub`/`add`/`cmp`? Wait: `76 8x`=cmp, `76 9x`=and? `76 ax`=add? `76 bx`=sub? No: check 0x76 0xab ff!)
            imm_ops = {
                0x0: "tst",
                0x1: "and",  # Wait 0x2 is AND (`fd ff`), 0x1 is XOR?
                0x2: "and",
                0x3: "or",
                0x4: "add",
                0x5: "sub",
                0x6: "adc",
                0x7: "sbb",
                0x8: "cmp",
                0x9: "add?",
                0xA: "add",
                0xB: "sub",
                0xC: "xor",
                0xD: "mov?",
            }
            if hi in (0x0, 0x1, 0x2, 0x3, 0x4, 0x5, 0x6, 0x7, 0x8, 0x9):
                dst, cur = self._decode_g(lo, w, cur, refs)
                if w:
                    imm = self._u16(cur)
                    cur += 2
                    mn = {0: "tst", 1: "xor", 2: "and", 3: "or", 4: "add", 5: "sub", 6: "adc", 7: "sbb", 8: "cmp", 9: "and?"}[hi]
                    return self._finish(addr, cur, f"{mn}.w", f"#0x{imm:04X}, {dst}", refs=refs)
                imm = self._u8(cur)
                cur += 1
                mn = {0: "tst", 1: "xor", 2: "and", 3: "or", 4: "add", 5: "sub", 6: "adc", 7: "sbb", 8: "cmp", 9: "and?"}[hi]
                return self._finish(addr, cur, f"{mn}.b", f"#0x{imm:02X}, {dst}", refs=refs)
            if hi == 0xE:
                # Verified: 77 e5 = adcf.w A1; 77 ef 14 21 = adcf.w 0x2114
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"adcf.{sfx}", dst, refs=refs)
            if hi in (0xA, 0xB):
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"rolc.{sfx}" if hi == 0xA else f"rorc.{sfx}", dst, refs=refs)
            if hi == 0xC:
                # Verified: 77 c1 (divu.w R1, 2B, no imm) at RONH 0xFC1B4 & 0xFCAAA
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"divu.{sfx}", dst, refs=refs)
            if hi == 0xD:
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"opD_{sfx}", dst, refs=refs)
            if hi == 0xE:
                # Verified: 77 ef 14 21 (4B, dst=0x2114), 77 e5 (2B, dst=A1), 77 e2 (2B, dst=R2)
                dst, cur = self._decode_g(lo, w, cur, refs)
                return self._finish(addr, cur, f"opE_{sfx}", dst, refs=refs)
            # hi == 0xF
            dst, cur = self._decode_g(lo, w, cur, refs)
            return self._finish(addr, cur, f"opF_{sfx}", dst, refs=refs)

        # --- 0x78 / 0x79: MUL / MULU / DIV / DIVU / etc. ---
        if op in (0x78, 0x79):
            w = op == 0x79
            sfx = "w" if w else "b"
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, w, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, f"mulu.{sfx}", f"{src}, {dst}", refs=refs)

        # --- 0x7A / 0x7B: STC / LDC control registers ---
        if op in (0x7A, 0x7B):
            b1 = self._u8(cur)
            cur += 1
            hi = b1 >> 4
            lo = b1 & 0xF
            creg_map = {0x9: "INTBL", 0xA: "INTBH", 0xB: "FLG", 0xC: "ISP", 0xD: "SP", 0xE: "SB", 0xF: "FB"}
            if hi in creg_map:
                d, cur = self._decode_g(lo, True, cur, refs)
                if op == 0x7B:
                    return self._finish(addr, cur, "stc", f"{creg_map[hi]}, {d}", refs=refs)
                return self._finish(addr, cur, "ldc", f"{d}, {creg_map[hi]}", refs=refs)
            if hi <= 0x5:
                regs = REGS_W if op == 0x7B else REGS_B
                d, cur = self._decode_g(lo, op == 0x7B, cur, refs)
                sfx = "w" if op == 0x7B else "b"
                return self._finish(addr, cur, f"xchg.{sfx}", f"{regs[hi]}, {d}", refs=refs)
            d, cur = self._decode_g(lo, True, cur, refs)
            return self._finish(addr, cur, f"op{op:02X}_{hi:X}", d, refs=refs)

        # --- 0x7C / 0x7D: Misc (ENTER, EXITD, EXTS, SMOVF, SSTR, PUSH/POP imm, JMPI, JSRI, ADDSP) ---
        if op == 0x7C:
            b1 = self._u8(cur)
            cur += 1
            if b1 == 0xF2:
                n = self._u8(cur)
                return self._finish(addr, cur + 1, "enter", f"#0x{n:02X}")
            if b1 == 0xE8:
                return self._finish(addr, cur, "smovf.b")
            if b1 == 0xE9:
                return self._finish(addr, cur, "smovb.b")
            if b1 == 0xEA:
                return self._finish(addr, cur, "sstr.b")
            if b1 == 0xE2:
                return self._finish(addr, cur + 1, "push.b", f"#0x{self._u8(cur):02X}")
            if b1 == 0xEB:
                d = s8(self._u8(cur))
                return self._finish(addr, cur + 1, "add.w", f"#{d}, SP")
            hi = b1 >> 4
            lo = b1 & 0xF
            if hi == 0xF and lo == 0x3:
                return self._finish(addr, cur, "exts.w", "R0")
            if hi == 0x5 and lo <= 5:
                imm = self._u8(cur)
                cur += 1
                return self._finish(addr, cur, "mulu.b", f"#0x{imm:02X}, {REGS_B[lo]}")
            if hi == 0x6:
                return self._finish(addr, cur, "exts.b", REGS_B[lo] if lo < 6 else f"0x{lo:X}")
            if hi == 0xC:
                dst, cur = self._decode_g(lo, False, cur, refs)
                return self._finish(addr, cur, "op7C_C", dst, refs=refs)
            dst, cur = self._decode_g(lo, False, cur, refs)
            return self._finish(addr, cur, f"op7C_{hi:X}", dst, refs=refs)

        if op == 0x7D:
            b1 = self._u8(cur)
            cur += 1
            if b1 == 0xF2:
                return self._finish(addr, cur, "exitd", kind="ret")
            if b1 == 0xE8:
                return self._finish(addr, cur, "smovf.w")
            if b1 == 0xE9:
                return self._finish(addr, cur, "smovb.w")
            if b1 == 0xEA:
                return self._finish(addr, cur, "sstr.w")
            if b1 == 0xE2:
                return self._finish(addr, cur + 2, "push.w", f"#0x{self._u16(cur):04X}")
            hi = b1 >> 4
            lo = b1 & 0xF
            if hi == 0x0:
                dst, cur = self._decode_g(lo, True, cur, refs)
                return self._finish(addr, cur, "jmpi.w", dst, kind="jmp_ind", refs=refs)
            if hi == 0x1:
                dst, cur = self._decode_g(lo, True, cur, refs)
                return self._finish(addr, cur, "jsri.w", dst, kind="call_ind", refs=refs)
            if hi == 0x2:
                if lo == 0xC:
                    t20 = self._u24(cur)
                    cur += 3
                    return self._finish(addr, cur, "jmpi.a", f"0x{t20:05X}[A0]", kind="jmp_ind", refs=[t20])
                dst, cur = self._decode_g(lo, True, cur, refs)
                return self._finish(addr, cur, "jmpi.a", dst, kind="jmp_ind", refs=refs)
            if hi == 0x3:
                dst, cur = self._decode_g(lo, True, cur, refs)
                return self._finish(addr, cur, "jsri.a", dst, kind="call_ind", refs=refs)
            if hi == 0x4 and lo <= 5:
                imm = self._u16(cur)
                cur += 2
                return self._finish(addr, cur, "mul.w", f"#0x{imm:04X}, {REGS_W[lo]}")
            if hi == 0x5 and lo <= 5:
                imm = self._u16(cur)
                cur += 2
                return self._finish(addr, cur, "mulu.w", f"#0x{imm:04X}, {REGS_W[lo]}")
            if hi == 0xB:
                return self._finish(addr, cur, "add.w", f"#{lo}, SP")
            if hi == 0xC and lo >= 0x8:
                d = s8(self._u8(cur))
                tgt = (addr + 2 + d) & 0xFFFFF
                return self._finish(addr, cur + 1, f"j{CND_4[lo]}", f"0x{tgt:05X}", tgt, "cbranch")
            dst, cur = self._decode_g(lo, True, cur, refs)
            return self._finish(addr, cur, f"op7D_{hi:X}", dst, refs=refs)

        # --- 0x7E: Bit operations ---
        if op == 0x7E:
            b1 = self._u8(cur)
            cur += 1
            hi = b1 >> 4
            lo = b1 & 0xF
            if hi == 0x2 and lo <= 5:
                bitn = self._u8(cur)
                cnd = self._u8(cur + 1)
                return self._finish(addr, cur + 2, "bmcnd", f"#{bitn}, {REGS_W[lo]}, cnd=0x{cnd:02X}")
            if hi == 0x2 and lo == 0xF:
                bo = self._u16(cur)
                cnd = self._u8(cur + 2)
                byte_addr = bo >> 3
                bit_num = bo & 7
                refs.append(byte_addr)
                return self._finish(addr, cur + 3, "bmcnd", f"{bit_num}, {fmt_abs16(byte_addr, self.annotate_sfr)}, cnd=0x{cnd:02X}", refs=refs)
            mn = BIT_OP_7E[hi]
            opnd, cur = self._decode_bit_dst(lo, cur, refs)
            return self._finish(addr, cur, mn, opnd, refs=refs)

        # --- 0xEB: Extended system/control/stack/flag ops ---
        if op == 0xEB:
            b1 = self._u8(cur)
            cur += 1
            if b1 == 0x74:
                return self._finish(addr, cur, "fset", "U")
            if b1 == 0x75:
                return self._finish(addr, cur, "fclr", "U")
            if b1 == 0x64:
                return self._finish(addr, cur, "fset", "I")
            if b1 == 0x65:
                return self._finish(addr, cur, "fclr", "I")
            if b1 == 0x44:
                return self._finish(addr, cur, "fset", "B")
            if b1 == 0x45:
                return self._finish(addr, cur, "fclr", "B")
            if b1 == 0x54:
                return self._finish(addr, cur, "fset", "O")
            if b1 == 0x55:
                return self._finish(addr, cur, "fclr", "O")
            if b1 == 0x34:
                return self._finish(addr, cur, "fset", "S")
            if b1 == 0x35:
                return self._finish(addr, cur, "fclr", "S")
            if b1 == 0x24:
                return self._finish(addr, cur, "fset", "Z")
            if b1 == 0x25:
                return self._finish(addr, cur, "fclr", "Z")
            if b1 == 0x14:
                return self._finish(addr, cur, "fset", "D")
            if b1 == 0x15:
                return self._finish(addr, cur, "fclr", "D")
            if b1 == 0x04:
                return self._finish(addr, cur, "fset", "C")
            if b1 == 0x05:
                return self._finish(addr, cur, "fclr", "C")
            hi = b1 >> 4
            lo = b1 & 0xF
            if lo == 0x0 and 1 <= hi <= 7:
                # Verified: EB 10 88 79 -> ldc #0x7988, INTBL
                #           EB 20 0F 00 -> ldc #0x000F, INTBH
                #           EB 30 00 00 -> ldc #0x0000, FLG
                #           EB 40 89 12 -> ldc #0x1289, ISP
                #           EB 50 89 18 -> ldc #0x1889, SP
                #           EB 60 18 04 -> ldc #0x0418, SB
                imm = self._u16(cur)
                cur += 2
                return self._finish(addr, cur, "ldc", f"#0x{imm:04X}, {CREGS[hi]}")
            if b1 == 0x72:
                return self._finish(addr, cur, "pushc", "FB")
            if b1 == 0x32:
                return self._finish(addr, cur, "pushc", "FLG")
            if 0x80 <= b1 <= 0x8F:
                cnt = (b1 & 7) + 1 if not (b1 & 8) else -((b1 & 7) + 1)
                return self._finish(addr, cur, "shl.l", f"#{cnt}, R2R0")
            if 0x90 <= b1 <= 0x9F:
                cnt = (b1 & 7) + 1 if not (b1 & 8) else -((b1 & 7) + 1)
                return self._finish(addr, cur, "shl.l", f"#{cnt}, R3R1")
            if 0xA0 <= b1 <= 0xAF:
                cnt = (b1 & 7) + 1 if not (b1 & 8) else -((b1 & 7) + 1)
                return self._finish(addr, cur, "sha.l", f"#{cnt}, R2R0")
            if 0xB0 <= b1 <= 0xBF:
                cnt = (b1 & 7) + 1 if not (b1 & 8) else -((b1 & 7) + 1)
                return self._finish(addr, cur, "sha.l", f"#{cnt}, R3R1")
            if lo == 0x2 and hi <= 7:
                return self._finish(addr, cur, "pushc", CREGS[hi])
            if lo == 0x3 and hi <= 7:
                return self._finish(addr, cur, "popc", CREGS[hi])
            if lo == 0xB and hi in (1, 4, 5):
                d = s8(self._u8(cur))
                reg_m = {1: "R1", 4: "A0", 5: "A1"}[hi]
                return self._finish(addr, cur + 1, "mova", f"{d}[FB], {reg_m}")
            if lo == 0xB:
                d = s8(self._u8(cur))
                return self._finish(addr, cur + 1, f"eb_{hi:X}b", f"{d}[FB]")
            if lo == 0xC or lo == 0x4:
                return self._finish(addr, cur, f"eb_{b1:02X}", "")
            return self._finish(addr, cur, f"eb_{b1:02X}", "")

        # --- 0xEC / 0xED: PUSHM / POPM ---
        if op == 0xEC:
            mask = self._u8(cur)
            return self._finish(addr, cur + 1, "pushm", f"0x{mask:02X}")
        if op == 0xED:
            mask = self._u8(cur)
            return self._finish(addr, cur + 1, "popm", f"0x{mask:02X}")

        # --- 0xC0..0xCF: CMP / MOV.B:S / ADD:Q ---
        if op == 0xC0:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "cmp.b", f"{src}, {dst}", refs=refs)
        if op == 0xC1:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "cmp.w", f"{src}, {dst}", refs=refs)
        if 0xC3 <= op <= 0xC7:
            imm = self._u8(cur)
            cur += 1
            dst_map = {3: "R0H", 4: "R0L", 5: "sb", 6: "fb", 7: "abs"}
            k = dst_map[op & 7]
            if k == "sb":
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == "fb":
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            elif k == "abs":
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            else:
                dst = k
            return self._finish(addr, cur, "mov.b:s", f"#0x{imm:02X}, {dst}", refs=refs)
        if op in (0xC8, 0xC9):
            w = op == 0xC9
            sd = self._u8(cur)
            cur += 1
            imm4 = s4(sd >> 4)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "add.w:q" if w else "add.b:q", f"#{imm4}, {dst}", refs=refs)
        if 0xCB <= op <= 0xCF:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "stz", f"#0x{imm:02X}, {dst}", refs=refs)
        if op == 0xCA:
            return self._finish(addr, cur, "opCA", "")

        # --- 0xB0..0xBF: ADC / MOV.B:S #0 / SBB / etc. ---
        if op == 0xB0:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "adc.b", f"{src}, {dst}", refs=refs)
        if op == 0xB1:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "adc.w", f"{src}, {dst}", refs=refs)
        if 0xB3 <= op <= 0xB7:
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "mov.b:z", f"#0, {dst}", refs=refs)
        if op in (0xB8, 0xB9):
            w = op == 0xB9
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, w, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "sbb.w" if w else "sbb.b", f"{src}, {dst}", refs=refs)
        if 0xBB <= op <= 0xBF:
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "not.b", dst, refs=refs)

        # --- 0xA0..0xAF: ADD / MOV.W #imm16, A0/A1 / SUB / INC / DEC ---
        if op == 0xA0:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "add.b", f"{src}, {dst}", refs=refs)
        if op == 0xA1:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "add.w", f"{src}, {dst}", refs=refs)
        if op == 0xA2:
            imm = self._u16(cur)
            return self._finish(addr, cur + 2, "mov.w:s", f"#0x{imm:04X}, A0")
        if op == 0xAA:
            imm = self._u16(cur)
            return self._finish(addr, cur + 2, "mov.w:s", f"#0x{imm:04X}, A1")
        if 0xA3 <= op <= 0xA7:
            k = op & 7
            dst = "R0H" if k == 3 else ("R0L" if k == 4 else None)
            if dst is None:
                if k == 5:
                    dst = f"{self._u8(cur)}[SB]"
                    cur += 1
                elif k == 6:
                    dst = f"{s8(self._u8(cur))}[FB]"
                    cur += 1
                else:
                    a = self._u16(cur)
                    refs.append(a)
                    dst = fmt_abs16(a, self.annotate_sfr)
                    cur += 2
            return self._finish(addr, cur, "inc.b:s", dst, refs=refs)
        if op in (0xA8, 0xA9):
            w = op == 0xA9
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, w, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "sub.w" if w else "sub.b", f"{src}, {dst}", refs=refs)
        if 0xAB <= op <= 0xAF:
            k = op & 7
            dst = "R0H" if k == 3 else ("R0L" if k == 4 else None)
            if dst is None:
                if k == 5:
                    dst = f"{self._u8(cur)}[SB]"
                    cur += 1
                elif k == 6:
                    dst = f"{s8(self._u8(cur))}[FB]"
                    cur += 1
                else:
                    a = self._u16(cur)
                    refs.append(a)
                    dst = fmt_abs16(a, self.annotate_sfr)
                    cur += 2
            return self._finish(addr, cur, "dec.b:s", dst, refs=refs)

        # --- 0x90..0x9F: AND / OR ---
        if op == 0x90:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "and.b", f"{src}, {dst}", refs=refs)
        if op == 0x91:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "and.w", f"{src}, {dst}", refs=refs)
        if 0x93 <= op <= 0x97:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "and.b:s", f"#0x{imm:02X}, {dst}", refs=refs)
        if op == 0x98:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "or.b", f"{src}, {dst}", refs=refs)
        if op == 0x99:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "or.w", f"{src}, {dst}", refs=refs)
        if 0x9B <= op <= 0x9F:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "or.b:s", f"#0x{imm:02X}, {dst}", refs=refs)

        # --- 0xD0..0xDF: CMP:Q / MOV:Q / STNZ / STZX ---
        if op in (0xD0, 0xD1):
            w = op == 0xD1
            sd = self._u8(cur)
            cur += 1
            imm4 = s4(sd >> 4)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "cmp.w:q" if w else "cmp.b:q", f"#{imm4}, {dst}", refs=refs)
        if 0xD3 <= op <= 0xD7:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "stnz", f"#0x{imm:02X}, {dst}", refs=refs)
        if op in (0xD8, 0xD9):
            w = op == 0xD9
            sd = self._u8(cur)
            cur += 1
            imm4 = s4(sd >> 4)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "mov.w:q" if w else "mov.b:q", f"#{imm4}, {dst}", refs=refs)
        if 0xDB <= op <= 0xDF:
            imm1 = self._u8(cur)
            imm2 = self._u8(cur + 1)
            cur += 2
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "stzx", f"#0x{imm1:02X}, #0x{imm2:02X}, {dst}", refs=refs)
        if 0xE3 <= op <= 0xE7:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "cmp.b:s", f"#0x{imm:02X}, {dst}", refs=refs)
        if op in (0xE8, 0xE9):
            w = op == 0xE9
            sd = self._u8(cur)
            cur += 1
            hi = sd >> 4
            cnt = (hi + 1) if hi < 8 else (7 - hi)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "shl.w" if w else "shl.b", f"#{cnt}, {dst}", refs=refs)

        if op == 0x80:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "tst.b", f"{src}, {dst}", refs=refs)
        if op == 0x81:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "tst.w", f"{src}, {dst}", refs=refs)
        if op == 0x82:
            return self._finish(addr, cur, "push.b", "R0L")
        if op == 0x8A:
            return self._finish(addr, cur, "push.b", "R0H")
        if 0x83 <= op <= 0x87:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "add.b:s", f"#0x{imm:02X}, {dst}", refs=refs)
        if 0x8B <= op <= 0x8F:
            imm = self._u8(cur)
            cur += 1
            k = op & 7
            if k == 3:
                dst = "R0H"
            elif k == 4:
                dst = "R0L"
            elif k == 5:
                dst = f"{self._u8(cur)}[SB]"
                cur += 1
            elif k == 6:
                dst = f"{s8(self._u8(cur))}[FB]"
                cur += 1
            else:
                a = self._u16(cur)
                refs.append(a)
                dst = fmt_abs16(a, self.annotate_sfr)
                cur += 2
            return self._finish(addr, cur, "sub.b:s", f"#0x{imm:02X}, {dst}", refs=refs)
        if op == 0x32:
            d = s8(self._u8(cur))
            return self._finish(addr, cur + 1, "mov.b:s", f"{d}[FB], A0")
        if op == 0x33:
            a = self._u16(cur)
            refs.append(a)
            return self._finish(addr, cur + 2, "mov.b:s", f"{fmt_abs16(a, self.annotate_sfr)}, A0", refs=refs)
        if op == 0x3C:
            return self._finish(addr, cur, "cmp.b:s", "R0H, R0L")
        if op == 0x88:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, False, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, False, cur, refs)
            return self._finish(addr, cur, "xor.b", f"{src}, {dst}", refs=refs)
        if op == 0x89:
            sd = self._u8(cur)
            cur += 1
            src, cur = self._decode_g(sd >> 4, True, cur, refs)
            dst, cur = self._decode_g(sd & 0xF, True, cur, refs)
            return self._finish(addr, cur, "xor.w", f"{src}, {dst}", refs=refs)
        if op in (0xE0, 0xE1):
            w = op == 0xE1
            sd = self._u8(cur)
            cur += 1
            hi = sd >> 4
            cnt = (hi + 1) if hi < 8 else (7 - hi)
            dst, cur = self._decode_g(sd & 0xF, w, cur, refs)
            return self._finish(addr, cur, "rot.w" if w else "rot.b", f"#{cnt}, {dst}", refs=refs)
        # --- Fallback 1-byte ---
        return self._finish(addr, cur, ".db", f"0x{op:02X}")


# ---------------------------------------------------------------------------
# Apple SMU SDB Parser (with CRC-16/X.25 reflected 0x8408 check)
# ---------------------------------------------------------------------------
KNOWN_SDB_NAMES: Dict[int, str] = {
    0x01: "header-data",
    0x04: "platform-config-flags",
    0x06: "mlb-serial-number",
    0x11: "factory-board-tag",
    0x12: "cpu-fvt-data",
    0x13: "pulsar2-sysclk-band-table",
    0x14: "api-baseline-data",
    0x16: "platform-init-bitfields",
    0x17: "cpu-thermal-current-cal",
    0x18: "cpu-diode-factory-cal",
    0x19: "cpu-thermal-offset-cal",
    0x1A: "cpu-vid-vslew-table",
    0x1C: "max-sysclk-freq-data",
    0x1D: "pref-oper-point-data",
    0x21: "thermal-pid-coeffs",
    0x25: "sensor-tree-data",
    0x29: "fan-controller-descriptors",
    0x37: "clk-init-vm-root",
    0x38: "clk-init-vm-sub-38",
    0x3A: "pulsar2-reg-script-3a",
    0x3B: "pulsar2-reg-script-3b",
    0x3C: "clk-init-vm-sub-3c",
    0x3D: "dfs-freq-pulsar2-table",
    0x40: "pwrseq-vm-script-40",
    0x41: "pwrseq-vm-script-41",
    0x48: "pm-register-table-48",
    0x50: "single-led-data",
    0x81: "complement-mask-81",
    0x88: "host-doorbell-ack-table",
    0xA0: "unused-gpio-init-table",
    0xC2: "platform-reg-patch-table-c2",
    0xFD: "pwrseq-logical-gpio-map",
    0xFE: "crc-data",
}


def sdb_crc16(data: bytes, init: int = 0) -> int:
    crc = init
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return crc & 0xFFFF


def parse_sdb_flash(sdb_raw: bytes, redact_serials: bool = False) -> dict:
    """Parse 4 KB SMU SDB Data Flash (two 2 KB banks: 0x0F000 and 0x0F800)."""
    _ = redact_serials  # Retained for signature compatibility; SDB 0x06 is always emitted in full.
    parts = []
    pos = 0
    crc_buf = bytearray()
    stored_crc = None
    while pos + 4 <= len(sdb_raw):
        pid = sdb_raw[pos]
        if pid == 0xFF:
            break
        len_dw = sdb_raw[pos + 1]
        ver = sdb_raw[pos + 2]
        flags = sdb_raw[pos + 3]
        size = len_dw * 4
        if len_dw == 0 or pos + size > len(sdb_raw):
            break
        blob = sdb_raw[pos : pos + size]
        nc = bool(flags & 0x80)
        preserve = not bool(flags & 0x40)
        if pid == 0xFE and size >= 8:
            stored_crc = struct.unpack_from(">H", blob, 4)[0]
        crc_buf.extend(blob[:4] if nc else blob)
        rec = {
            "offset": f"0x{pos:04X}",
            "m16c_addr": f"0x{0x0F000 + pos:05X}",
            "id": f"0x{pid:02X}",
            "name": KNOWN_SDB_NAMES.get(pid, "unknown"),
            "len_dwords": len_dw,
            "size_bytes": size,
            "version": ver,
            "flags": f"0x{flags:02X}",
            "no_crc_body": nc,
            "preserve_on_update": preserve,
            "raw_hex": blob.hex(),
        }
        if pid == 0x06:
            rec["ascii"] = blob[4:].split(b"\xff", 1)[0].decode("ascii", errors="replace")
        parts.append(rec)
        pos += size
    calc_crc = sdb_crc16(bytes(crc_buf), 0)
    calc_crc_swapped = ((calc_crc & 0xFF) << 8) | ((calc_crc >> 8) & 0xFF)
    return {
        "bank0_active_bytes": pos,
        "bank1_erased": all(b == 0xFF for b in sdb_raw[0x800:]),
        "partition_count": len(parts),
        "stored_crc_bytes_as_be": f"0x{stored_crc:04X}" if stored_crc is not None else None,
        "stored_crc_le16": f"0x{((stored_crc & 0xFF) << 8) | (stored_crc >> 8):04X}" if stored_crc is not None else None,
        "computed_crc16_8408": f"0x{calc_crc:04X}",
        "crc_match": (stored_crc == calc_crc_swapped),
        "partitions": parts,
    }


ANDY_DOORBELL_OPCODES: List[Tuple[int, int, str]] = [
    (0x3E, 0xF7490, "SDB partition lookup (sub 0=nop, 1=latest, 2=bank0, 3=bank1)"),
    (0x4A, 0xF559E, "Fan/motor control (sub 0x00/0x01/0x02/0x20/>=0x30)"),
    (0x70, 0xF2BE8, "Set system mode/byte 0x056A and kick task 0xF2B9C"),
    (0x78, 0xF2C06, "Status/poll fast-path (skips pre-hook 0xF42B4)"),
    (0x8E, 0xF46BE, "RTC, PRAM, alarm & timer (sub 0x00/01/02/06/20..23/28..2A/80..83)"),
    (0x8F, 0xF3824, "Power/event flags, RTC NVRAM 0x0B, last-shutdown 0x07, ANDY byte 0x09"),
    (0x9A, 0xF2A80, "SMU I2C proxy (20B command buffer @ 0x0716)"),
    (0xAA, 0xF394C, "ASCII command: RESTART / SLEEP / SHUTDOWN / VSLEW (DONE/ERROR)"),
    (0xD8, 0xF17A0, "Read internal 10-bit M16C ADC channel (ADCON0/ADCON2/AD0..7)"),
    (0xDC, 0xF513A, "Read & clear switches/GPI status word 0x0604"),
    (0xDF, 0xF4A5C, "System/debug: 00=LED, 02=mode, 04=NMI, 0E=ANDY cache, 55=boot, 97/98/99"),
    (0xE0, 0xF1CF8, "No-op (empty OK reply, len=0)"),
    (0xE1, 0xF55D2, "Trigger Flash/SPU firmware update task (0x0E57=1 -> 0xF55D8)"),
    (0xE8, 0xF1CFE, "Read 16-bit internal M16C memory/SFR/SRAM [addr16_be, len8]"),
    (0xEA, 0xF515C, "Version query (sub 0=running, 1=base 0xF0000/0xFC000, 2=update 0xE8000/0xF8000)"),
    (0xEE, 0xF1FCE, "Extended debug/control: 01=+3->04, 02=16/32b R/W/AND/OR, 03=stat, 04=flags/LED, 05=delay/inject"),
]


def extract_dispatch_info(fl: bytes) -> dict:
    """Extract Andy primary doorbell table, RONH 10-entry table, and Forth dispatch table."""
    ronh_entries = [
        {
            "index": i,
            "cmd_id": f"0x{0x81 + i:02X}",
            "entry_addr": f"0x{0xFC000 + struct.unpack_from('<H', fl, 0xC00E + i * 2)[0]:05X}",
        }
        for i in range(10)
    ]
    ronh_forth_tbl = [
        {
            "cmd_id": f"0x{0x80 + i:02X}",
            "handler_addr": f"0x{0xF0000 + struct.unpack_from('<H', fl, 0xFDD6 + i * 2)[0]:05X}",
        }
        for i in range(1, 11)
    ]
    return {
        "andy_primary_opcodes": [
            {"opcode": f"0x{op:02X}", "handler": f"0x{addr:05X}", "description": desc}
            for op, addr, desc in ANDY_DOORBELL_OPCODES
        ],
        "ronh_entry_table_0xFC00E": ronh_entries,
        "ronh_forth_dispatch_0xFFDD6": ronh_forth_tbl,
    }


def extract_vectors_and_tables(fl: bytes) -> dict:
    """Extract Andy TABLE 1/TABLE 2/INTB and RONH fixed vector table."""
    tasks = [f"0x{struct.unpack_from('<I', fl, 0x78AC + i * 4)[0]:08X}" for i in range(33)]
    inits = [f"0x{struct.unpack_from('<I', fl, 0x7930 + i * 4)[0]:08X}" for i in range(21)]
    intb = []
    for i in range(48):
        v = struct.unpack_from("<I", fl, 0x7988 + i * 4)[0]
        if v != 0x000F054F:
            intb.append({
                "vector": i,
                "name": INT_VECTOR_NAMES.get(i, f"vec{i}"),
                "handler": f"0x{v:08X}",
            })
    fixed_names = {
        0: "UND", 1: "OVERFLOW", 2: "BRK", 3: "ADDR_MATCH",
        4: "SINGLE_STEP", 5: "WDT_OSC_STOP", 6: "DBC", 7: "NMI", 8: "RESET",
    }
    fixed = []
    for i in range(9):
        raw3 = fl[0xFFDC - 0x0000 + i * 4 : 0xFFDC - 0x0000 + i * 4 + 3]
        addr20 = raw3[0] | (raw3[1] << 8) | (raw3[2] << 16)
        fixed.append({
            "offset": f"0x{0xFFFDC + i * 4:05X}",
            "name": fixed_names[i],
            "handler": f"0x{addr20:06X}",
        })
    return {
        "andy_table1_scheduler_tasks": tasks,
        "andy_table2_init_callbacks": inits,
        "andy_intb_active_vectors": intb,
        "ronh_fixed_vectors": fixed,
    }


def extract_sfr_xrefs(dis: M16CDisassembler, start: int, end: int) -> Dict[str, List[str]]:
    """Collect SFR accesses (0x0000..0x03FF) across a flash address range."""
    hits: Dict[str, List[str]] = {}
    a = start
    while a < end:
        ins = dis.decode(a)
        for r in ins.mem_refs:
            if 0x0000 <= r < 0x0400:
                nm = M30280_SFRS.get(r, f"0x{r:04X}")
                hits.setdefault(nm, []).append(f"0x{a:05X}: {ins.mnemonic} {ins.operands}")
        a += max(1, ins.size)
    return {k: hits[k] for k in sorted(hits)}


def build_summary_json(fl: bytes, sdb: bytes, sram: Optional[bytes] = None) -> dict:
    """Build structured summary JSON for SMU Flash, SRAM, and SDB."""
    dis = M16CDisassembler(fl, base=0xF0000)
    andy_len = struct.unpack_from("<H", fl, 0x000A)[0]
    ronh_len_le = struct.unpack_from("<H", fl, 0xC00A)[0]
    andy_crc = sdb_crc16(fl[2:andy_len], 0)
    ronh_crc = sdb_crc16(fl[0xC002 : 0xC000 + ronh_len_le], 0)
    andy_hdr_crc = struct.unpack_from("<H", fl, 0x0000)[0]
    ronh_hdr_crc = struct.unpack_from("<H", fl, 0xC000)[0]
    out = {
        "device": "Apple G5 SMU (U2800 Renesas M16C/28 M30280F8-LF, QFP-80)",
        "flash_sha256": hashlib.sha256(fl).hexdigest(),
        "flash_bytes": len(fl),
        "images": {
            "andy_pmu": {
                "base": "0xF0000",
                "length_bytes_le": andy_len,
                "magic": fl[2:6].decode("ascii", errors="replace"),
                "version_hex": fl[7:10].hex(),
                "entry_cold": f"0x{0xF0000 + struct.unpack_from('<H', fl, 0x000E)[0]:05X}",
                "entry_alt": f"0x{0xF0000 + struct.unpack_from('<H', fl, 0x0010)[0]:05X}",
                "header_crc16_le": f"0x{andy_hdr_crc:04X}",
                "computed_crc16_8408": f"0x{andy_crc:04X}",
                "crc_match": andy_hdr_crc == andy_crc,
            },
            "update_spu_slot": {
                "base": "0xF8000",
                "size_bytes": 16384,
                "erased": all(b == 0xFF for b in fl[0x8000:0xC000]),
            },
            "ronh_spu": {
                "base": "0xFC000",
                "length_bytes_le": ronh_len_le,
                "magic": fl[0xC002:0xC006].decode("ascii", errors="replace"),
                "version_hex": fl[0xC007:0xC00A].hex(),
                "entry_count_be": struct.unpack_from(">H", fl, 0xC00C)[0],
                "header_crc16_le": f"0x{ronh_hdr_crc:04X}",
                "computed_crc16_8408": f"0x{ronh_crc:04X}",
                "crc_match": ronh_hdr_crc == ronh_crc,
                "jtag_pins": {
                    "SMU_JTAG_TDI": "P3.2 (pin 36, RONH 0xFD11B/0xFD121)",
                    "SMU_JTAG_TCK": "P3.3 (pin 35, RONH 0xFD127/0xFD12D)",
                    "SMU_CPU_NB_SEL": "P7.2 (pin 23, RONH 0xFD140/0xFD146)",
                    "SMU_JTAG_TMS": "P8.5 (pin 8, RONH 0xFD10F/0xFD115)",
                    "SMU_JTAG_TDO": "P10.7 (pin 69, RONH 0xFD135)",
                },
            },
        },
        "dispatch": extract_dispatch_info(fl),
        "vectors_and_tables": extract_vectors_and_tables(fl),
        "sdb": parse_sdb_flash(sdb),
        "sfr_xref_counts": {
            "andy": {k: len(v) for k, v in extract_sfr_xrefs(dis, 0xF0465, 0xF782C).items()},
            "ronh": {k: len(v) for k, v in extract_sfr_xrefs(dis, 0xFC022, 0xFFE78).items()},
        },
    }
    if sram is not None and len(sram) >= 0x0E88:
        out["live_sram_pointers"] = {
            "SB": "0x0418",
            "SP": "0x1889",
            "ISP": "0x1289",
            "INTB": "0x0F7988",
            "sdb_0x04_ptr_0x0DD0": f"0x{struct.unpack_from('<H', sram, 0x0DD0)[0]:04X}",
            "sdb_bank_flags_0x0DD6": f"0x{struct.unpack_from('<H', sram, 0x0DD6)[0]:04X}",
            "sdb_0x37_ptr_0x0820": f"0x{struct.unpack_from('<H', sram, 0x0820)[0]:04X}",
            "sdb_0x38_ptr_0x0822": f"0x{struct.unpack_from('<H', sram, 0x0822)[0]:04X}",
            "sdb_0x3C_ptr_0x0824": f"0x{struct.unpack_from('<H', sram, 0x0824)[0]:04X}",
            "sdb_0x3D_ptr_0x0830": f"0x{struct.unpack_from('<H', sram, 0x0830)[0]:04X}",
            "sdb_0x40_ptr_0x0832": f"0x{struct.unpack_from('<H', sram, 0x0832)[0]:04X}",
            "sdb_0x41_ptr_0x0834": f"0x{struct.unpack_from('<H', sram, 0x0834)[0]:04X}",
            "sdb_0xFD_ptr_0x0836": f"0x{struct.unpack_from('<H', sram, 0x0836)[0]:04X}",
            "sdb_0x43_ptr_0x083A": f"0x{struct.unpack_from('<H', sram, 0x083A)[0]:04X}",
            "sdb_0x1A_ptr_0x0848": f"0x{struct.unpack_from('<H', sram, 0x0848)[0]:04X}",
            "active_spu_base": f"0x{struct.unpack_from('<I', sram, 0x083E)[0]:06X}",
            "active_spu_version": f"0x{struct.unpack_from('<H', sram, 0x0846)[0]:04X}",
            "doorbell_state_0x0E54": f"0x{sram[0x0E54]:02X}",
            "power_state_0x0E2F": f"0x{sram[0x0E2F]:02X}",
            "target_power_state_0x0E30": f"0x{sram[0x0E30]:02X}",
            "cached_mailbox_0x07F4": f"0x{struct.unpack_from('>I', sram, 0x07F4)[0]:08X}",
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Analyze Apple G5 SMU M16C/28 Flash, SRAM, and SDB dumps.")
    ap.add_argument(
        "--inv-dir",
        default=r"captures\g5_nvm_inventory",
        help="Path to g5_nvm_inventory directory",
    )
    ap.add_argument("--disasm", nargs=2, metavar=("START_HEX", "END_HEX"), help="Disassemble range")
    ap.add_argument("--sdb-summary", action="store_true", help="Print SDB bank/CRC summary")
    ap.add_argument("--dispatch-table", action="store_true", help="Print Andy & RONH command dispatch tables")
    ap.add_argument("--vectors", action="store_true", help="Print Andy TABLE 1/2/INTB & RONH fixed vectors")
    ap.add_argument("--sfr-xref", action="store_true", help="Print SFR/GPIO cross-references for Andy & RONH")
    ap.add_argument("--json-summary", metavar="OUT_PATH", help="Write structured JSON summary to OUT_PATH")
    args = ap.parse_args()

    inv = pathlib.Path(args.inv_dir)
    fl = (inv / "smu_m16c_flash_64kb.bin").read_bytes()
    sdb = (inv / "smu_sdb_raw_flash.bin").read_bytes()
    sram_path = inv / "smu_m16c_sfr_ram_0x0000_0x3fff.bin"
    sram = sram_path.read_bytes() if sram_path.exists() else None
    dis = M16CDisassembler(fl, base=0xF0000)

    if args.sdb_summary:
        print(json.dumps(parse_sdb_flash(sdb), indent=2))
    if args.dispatch_table:
        print(json.dumps(extract_dispatch_info(fl), indent=2))
    if args.vectors:
        print(json.dumps(extract_vectors_and_tables(fl), indent=2))
    if args.sfr_xref:
        print(json.dumps({
            "andy": extract_sfr_xrefs(dis, 0xF0465, 0xF782C),
            "ronh": extract_sfr_xrefs(dis, 0xFC022, 0xFFE78),
        }, indent=2))
    if args.json_summary:
        out_p = pathlib.Path(args.json_summary)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(build_summary_json(fl, sdb, sram), indent=2) + "\n", encoding="utf-8")
        print(f"Wrote summary JSON to {out_p}")
    if args.disasm:
        a = int(args.disasm[0], 16)
        b = int(args.disasm[1], 16)
        while a < b:
            ins = dis.decode(a)
            print(ins.format())
            a += max(1, ins.size)


if __name__ == "__main__":
    main()
