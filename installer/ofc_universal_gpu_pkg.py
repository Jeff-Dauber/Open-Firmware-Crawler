#!/usr/bin/env python3
r"""
OFC Track 1 (`ofc_universal_gpu_pkg.py`) — Universal Arbitrary PCIe GPU Support,
Option-ROM Ripper, AMD/ATI AtomBIOS Parser + AtomVM Bytecode Interpreter,
NVIDIA BIT Integration, VESA EDID Decoder, Open Firmware `fb8-install` Driver,
and Mac OS X 10.5.8 Tier-A / Tier-B (`IOBootNDRV`) Device-Tree Emitter.

Target Platform:
  Power Mac G5 Quad (`PowerMac11,2` / `Q63`, BootROM `5.2.7f1`)
    - `SLOT-1` (`x16`, Apple `U4` Rev `0x42`, `/pci@0,f0000000`, Bus `0x0A`)
    - `SLOT-3` (`x8`, Broadcom `HT2100`, `/ht@0,f2000000/pci@3`, BDF `0x1800`, Bus `0x06`)
    - `BRIDGE-E4` (Broadcom `HT2100`, `/ht@0,f2000000/pci@4`, BDF `0x2000`, Bus `0x07`)
    - `SLOT-2` (`x4`, Broadcom `HT2100`, `/ht@0,f2000000/pci@5`, BDF `0x2800`, Bus `0x08`)
    - `SLOT-4` (`x4`, Broadcom `HT2100`, `/ht@0,f2000000/pci@6`, BDF `0x3000`, Bus `0x09`)

Safety Rules Strictly Enforced:
  1. NEVER touch SMU/cooling fans unless explicit `--boost-fans` opt-in is passed.
  2. NEVER call `close-dev` on `/smu@0` (`_smi`).
  3. On Mac OS X 10.5.8 PPC, `GeForcePPC.kext` uses wildcard `"0x000010de&0x0000ffff"`.
     Mask `vendor-id` (`0x10DE -> 0x10DF`) ONLY for unsupported NVIDIA IDs when using
     Tier-B `IOBootNDRV`. Keep `0x1002` (ATI/AMD) unmasked — zero `ATIRadeon*.kext`
     drivers use a wildcard match.
  4. On `IOBootNDRV` nodes, NEVER set `"display-type" = "NONE"` (use `"LCD"` or omit),
     and NEVER set `"AAPL,boot-display"` on secondary extended-desktop nodes.
  5. Always zero upper 32 bits of 64-bit GPU BARs and bridge Prefetchable Base/Limit
     (`0x28`/`0x2C`) for `U4` / 32-bit Open Firmware compatibility.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import pathlib
import plistlib
import re
import struct
import sys
import time
import zipfile
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Tuple

HERE_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = HERE_DIR.parent
if str(HERE_DIR) not in sys.path:
    sys.path.insert(0, str(HERE_DIR))

import ofc_g96_gpu_bringup as g96  # noqa: E402
import ofc_link  # noqa: E402

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
QUAD_WORDS_TXT = g96.QUAD_WORDS_TXT
DEFAULT_5870_ROM = (
    ROOT_DIR
    / "Reference Material Archive"
    / "04_BootROM_GPU_OptionROM_and_Flashing_Tools"
    / "5870mac.rom"
)
DEFAULT_FIREGL_ZIP = (
    ROOT_DIR
    / "Reference Material Archive"
    / "04_BootROM_GPU_OptionROM_and_Flashing_Tools"
    / "FireGL_X3_mac.rom.zip"
)
DEFAULT_QUAD_VBIOS = g96.DEFAULT_QUAD_VBIOS
DEFAULT_QUAD_BMP = g96.DEFAULT_QUAD_BMP
DEFAULT_EDID_APPLE = ROOT_DIR / "captures" / "quad_osx_live" / "ioreg_blob_AppleDisplay_IODisplayEDID.bin"
DEFAULT_EDID_NV = ROOT_DIR / "captures" / "quad_osx_live" / "ioreg_blob_NVDA_Display-B_1_EDID.bin"
ATI_KEXT_EXTRACTED_DIR = ROOT_DIR / "captures" / "quad_osx_live" / "ati_kexts" / "extracted"
ATI_KEXT_INVENTORY_TXT = ROOT_DIR / "captures" / "quad_osx_live" / "ati_kexts" / "ati_kexts_inventory.txt"
NV_KEXT_EXTRACTED_DIR = ROOT_DIR / "captures" / "quad_osx_live" / "nvidia_kexts" / "extracted"

MAX_FORTH_LINE_LEN = 200
U4_ATI_HACK_ADDR = 0xFF979CC0
U4_ATI_HACK_SKIP_ADDR = 0xFF982674
DEFAULT_MMIO_BASE = 0xB0000000
DEFAULT_ROM_BASE = 0xB1000000
DEFAULT_VRAM_BASE = 0xC0000000
TEMP_ROM_VA = 0xF5800000
TEMP_MMIO_VA = 0xF5000000
TEMP_FB_VA = 0xF6200000

# ATI/AMD ROM aperture & shadow unlock offsets
ATI_PCI_ROM_DECODE_40 = 0x40
ATI_PCI_ROM_DECODE_54 = 0x54
ATI_MMIO_ROM_INDEX = 0x00A8
ATI_MMIO_ROM_DATA = 0x00AC

# Complete slot map on PowerMac11,2 (U4 + HT2100)
PCIE_SLOTS: List[Dict[str, Any]] = [
    {
        "slot": "SLOT-1",
        "controller": "U4",
        "dt_path": "/pci@0,f0000000",
        "bridge_bdf": None,
        "sec_bus": 0x0A,
        "dev_bdf": 0x0A0000,
        "physical_lanes": 16,
    },
    {
        "slot": "SLOT-3",
        "controller": "HT2100",
        "dt_path": "/ht@0,f2000000/pci@3",
        "bridge_bdf": 0x1800,
        "sec_bus": 0x06,
        "dev_bdf": 0x060000,
        "physical_lanes": 8,
    },
    {
        "slot": "SLOT-2",
        "controller": "HT2100",
        "dt_path": "/ht@0,f2000000/pci@5",
        "bridge_bdf": 0x2800,
        "sec_bus": 0x08,
        "dev_bdf": 0x080000,
        "physical_lanes": 4,
    },
    {
        "slot": "SLOT-4",
        "controller": "HT2100",
        "dt_path": "/ht@0,f2000000/pci@6",
        "bridge_bdf": 0x3000,
        "sec_bus": 0x09,
        "dev_bdf": 0x090000,
        "physical_lanes": 4,
    },
]

# Verified IOPCIMatch tables from live Mac OS X 10.5.8 PowerPC kexts (14 / 14 = 100%)
# (extracted from captures/quad_osx_live/{ati_kexts,nvidia_kexts}/extracted/)
ATIRADEON_R100_PPC_DIDS = {
    0x5144, 0x5159, 0x4C59, 0x4C5A, 0x4C57, 0x5157, 0x515A,
}
ATIRADEON8500_R200_PPC_DIDS = {
    0x514C, 0x516C, 0x4C66, 0x4966, 0x5960, 0x5961, 0x5C63, 0x4967, 0x5962, 0x5963,
}
ATIRADEON9700_PPC_DIDS = {
    0x4E44, 0x4144, 0x4E48, 0x4148, 0x4150, 0x4E50, 0x4152, 0x4E54,
    0x4A48, 0x4A49, 0x4A4A, 0x4A4B, 0x4A4C, 0x4A4D, 0x4A4E,
    0x5B60, 0x5B62, 0x3E50, 0x4E56, 0x5B64, 0x3E54,
}
ATIRADEONX1000_PPC_DIDS = {
    0x7187, 0x7210, 0x71DE, 0x7146, 0x7142, 0x7109, 0x71C5, 0x71C0,
    0x7240, 0x7249, 0x7291,
}
ATIRADEONX2000_I386_ONLY_DIDS = {
    0x9400, 0x9401, 0x9402, 0x9403, 0x9581, 0x9583, 0x9588, 0x94C8,
    0x94C9, 0x9500, 0x9501, 0x9505, 0x9507, 0x9504, 0x9506, 0x9598,
    0x9599, 0x9591, 0x9593, 0x9440, 0x9442, 0x9456, 0x944A, 0x945A,
    0x9490, 0x949E, 0x9480, 0x9540, 0x9541, 0x954E, 0x954F, 0x9552,
    0x9553, 0x9488,
}
# NVDANV40HalPPC.kext (ppc slice) exact masked ranges from Info.plist
NVDANV40_PPC_MASKS: List[Tuple[int, int]] = [
    (0x0040, 0xFFF0), (0x00C0, 0xFFF0), (0x0140, 0xFFE0),
    (0x0160, 0xFFE0), (0x01D0, 0xFFF0), (0x0210, 0xFFF0),
    (0x0220, 0xFFF0), (0x0240, 0xFFF0), (0x0290, 0xFFF0),
    (0x0390, 0xFFF0), (0x0090, 0xFFF0),
]
# NVDANV50Hal.kext (i386 only, no ppc slice!) representative Tesla IDs
NVDANV50_I386_MASKS: List[Tuple[int, int]] = [
    (0x0190, 0xFFF0), (0x0400, 0xFFE0), (0x0420, 0xFFF0),
    (0x05E0, 0xFFE0), (0x0600, 0xFFE0), (0x0620, 0xFFE0),
    (0x0640, 0xFFE0), (0x06E0, 0xFFF0), (0x0840, 0xFFC0),
    (0x08A0, 0xFFF0), (0x0A20, 0xFFE0), (0x0A60, 0xFFE0),
    (0x0CA0, 0xFFE0),
]

# Standard fallback VESA timings
STANDARD_MODES: Dict[str, Dict[str, int]] = {
    "1024x768@60": {
        "pixel_clock_khz": 65000, "h_active": 1024, "h_blank": 320, "h_fp": 24, "h_sync": 136,
        "v_active": 768, "v_blank": 38, "v_fp": 3, "v_sync": 6, "h_sync_pos": 0, "v_sync_pos": 0,
    },
    "1280x800@60": {
        "pixel_clock_khz": 83500, "h_active": 1280, "h_blank": 400, "h_fp": 72, "h_sync": 128,
        "v_active": 800, "v_blank": 31, "v_fp": 3, "v_sync": 6, "h_sync_pos": 0, "v_sync_pos": 1,
    },
    "1920x1080@60": {
        "pixel_clock_khz": 148500, "h_active": 1920, "h_blank": 280, "h_fp": 88, "h_sync": 44,
        "v_active": 1080, "v_blank": 45, "v_fp": 4, "v_sync": 5, "h_sync_pos": 1, "v_sync_pos": 1,
    },
}

# AtomBIOS MasterCommandTable & MasterDataTable slot names
ATOM_CMD_NAMES: List[str] = [
    "ASIC_Init", "GetDisplaySurfaceSize", "ASIC_RegistersInit", "VRAM_BlockVenderDetection",
    "DIGxEncoderControl", "MemoryControllerInit", "EnableCRTCMemReq", "MemoryParamAdjust",
    "DVOEncoderControl", "GPIOPinControl", "SetEngineClock", "SetMemoryClock",
    "SetPixelClock", "DynamicClockGating", "ResetMemoryDLL", "ResetMemoryDevice",
    "MemoryPLLInit", "AdjustDisplayPll", "AdjustMemoryController", "EnableASIC_StaticPwrMgt",
    "ASIC_StaticPwrMgtStatusChange", "DAC_LoadDetection", "LVTMAEncoderControl", "LCD1OutputControl",
    "DAC1EncoderControl", "DAC2EncoderControl", "DAC1OutputControl", "DAC2OutputControl",
    "DetectOutput", "TVOutputControl", "RGBEncoderControl", "YCbCrEncoderControl",
    "DVOOutputControl", "CV1OutputControl", "MVPU_Status", "SetCRTC_Timing",
    "SetCRTC_OverScan", "SetCRTC_Replication", "SelectCRTC_Source", "EnableGraphSurfaces",
    "UpdateCRTC_DoubleBufferRegisters", "LUT_AutoFill", "EnableHW_IconCursor", "GetMemoryClock",
    "GetEngineClock", "SetCRTC_UsingDTDTiming", "ExternalEncoderControl", "LVTMAOutputControl",
    "VRAM_BlockDetectionByStrap", "MemoryCleanUp", "ProcessI2cChannelTransaction", "WriteOneByteToHWAssistedI2C",
    "ReadHWAssistedI2CStatus", "SpeedFanControl", "PowerConnectorDetection", "MC_Synchronization",
    "ComputeMemoryEnginePLL", "MemoryRefreshConversion", "VRAM_GetCurrentInfoBlock", "DynamicMemorySettings",
    "MemoryTraining", "EnableSpreadSpectrumOnPPLL", "TMDSAOutputControl", "SetVoltage",
    "DAC1OutputControl2", "DAC2OutputControl2", "SetupHWAssistedI2CStatus", "ClockSource",
    "MemoryDeviceInit", "EnableYUV", "DIG1EncoderControl", "DIG2EncoderControl",
    "DIG1TransmitterControl", "DIG2TransmitterControl", "ProcessAuxChannelTransaction", "DPEncoderService",
    "Cmd_76_GetVoltageInfo", "Cmd_77", "Cmd_78_SetDCEClock", "Cmd_79_InitOverDrive",
]

ATOM_DATA_NAMES: List[str] = [
    "UtilityPipeLine", "MultimediaCapabilityInfo", "MultimediaConfigInfo", "StandardVESA_Timing",
    "FirmwareInfo", "PaletteData", "LCD_Info", "DIGTransmitterInfo",
    "AnalogTV_Info", "SupportedDevicesInfo", "GPIO_I2C_Info", "VRAM_UsageByFirmware",
    "GPIO_Pin_LUT", "VESA_ToInternalModeLUT", "ComponentVideoInfo", "PowerPlayInfo",
    "CompassionateData", "SaveRestoreInfo", "PPLL_SS_Info", "OemInfo",
    "XTMDS_Info", "MclkSS_Info", "Object_Header", "IndirectIOAccess",
    "MC_InitParameter", "ASIC_VDDC_Info", "ASIC_InternalSS_Info", "TV_VideoMode",
    "VRAM_Info", "MemoryTrainingInfo", "IntegratedSystemInfo", "ASIC_ProfilingInfo",
    "VoltageObjectInfo", "PowerSourceInfo",
]

# AtomBIOS Connector / Encoder ObjectID labels (from ObjectID.h)
ATOM_CONNECTOR_NAMES: Dict[int, str] = {
    0x01: "SINGLE_LINK_DVI_I",
    0x02: "DUAL_LINK_DVI_I",
    0x03: "SINGLE_LINK_DVI_D",
    0x04: "DUAL_LINK_DVI_D",
    0x05: "VGA",
    0x06: "COMPOSITE",
    0x07: "SVIDEO",
    0x08: "YPbPr",
    0x0C: "HDMI_TYPE_A",
    0x0D: "HDMI_TYPE_B",
    0x0E: "LVDS",
    0x10: "PCIE_CONNECTOR",
    0x11: "CONNECTOR_ID_0x11",
    0x12: "HARDCODE_DVI",
    0x13: "DISPLAYPORT",
    0x14: "eDP",
}
ATOM_ENCODER_NAMES: Dict[int, str] = {
    0x14: "INTERNAL_LVTM1",
    0x15: "INTERNAL_KLDSKP_DAC1",
    0x16: "INTERNAL_KLDSKP_DAC2",
    0x1E: "INTERNAL_UNIPHY",
    0x20: "INTERNAL_UNIPHY1",
    0x21: "INTERNAL_UNIPHY2",
}

# Verified AtomBIOS opcode table (0x01..0x7A — verified 58/58 OK-to-EOT on 5870mac.rom
# and cross-checked against ATY_Hypoprion.kext `_Process*` handler table).
ATOM_ARG_NAMES = {0: "REG", 1: "PS", 2: "WS", 3: "FB", 4: "ID", 5: "IMM", 6: "PLL", 7: "MC"}
# src_align = (attr >> 3) & 7: 0=DWORD(4B), 1=WORD0(2B), 2=WORD1(2B), 3=WORD2(2B), 4..7=BYTE0..3(1B)
ATOM_ALIGN_BYTES = {0: 4, 1: 2, 2: 2, 3: 2, 4: 1, 5: 1, 6: 1, 7: 1}
ATOM_ALIGN_SHIFTS = {0: 0, 1: 0, 2: 8, 3: 16, 4: 0, 5: 8, 6: 16, 7: 24}
ATOM_ALIGN_MASKS = {
    0: 0xFFFFFFFF, 1: 0xFFFF, 2: 0xFFFF, 3: 0xFFFF,
    4: 0xFF, 5: 0xFF, 6: 0xFF, 7: 0xFF,
}
ATOM_DST_DEF_SHIFT = {0: 0, 1: 0, 2: 8, 3: 16, 4: 0, 5: 8, 6: 16, 7: 24}
ATOM_DST_ALIGN_SHIFT = (0, 8, 16, 24)


def _build_atom_op_table() -> Dict[int, Tuple[str, str, int]]:
    """Return opcode -> (mnemonic, format_kind, dst_type_index)."""
    tbl: Dict[int, Tuple[str, str, int]] = {}
    alu_groups = [
        (0x01, "MOVE"), (0x07, "AND"), (0x0D, "OR"), (0x13, "SHL"),
        (0x19, "SHR"), (0x1F, "MUL"), (0x25, "DIV"), (0x2B, "ADD"),
        (0x31, "SUB"), (0x3C, "COMPARE"), (0x4A, "TEST"), (0x67, "XOR"),
        (0x6D, "SHL_VAR"), (0x73, "SHR_VAR"),
    ]
    dst_names = ("REG", "PS", "WS", "FB", "PLL", "MC")
    dst_map = (0, 1, 2, 3, 6, 7)
    for base, verb in alu_groups:
        for i, dname in enumerate(dst_names):
            tbl[base + i] = (f"{verb}_{dname}", "alu", dst_map[i])
    for i, dname in enumerate(dst_names):
        tbl[0x54 + i] = (f"CLEAR_{dname}", "clear", dst_map[i])
        tbl[0x5C + i] = (f"MASK_{dname}", "mask", dst_map[i])
    tbl.update({
        0x37: ("SET_ATI_PORT", "u16", -1),
        0x38: ("SET_PCI_PORT", "none", -1),
        0x39: ("SET_SYS_IO_PORT", "none", -1),
        0x3A: ("SET_REG_BLOCK", "u16", -1),
        0x3B: ("SET_FB_BASE", "src1", -1),
        0x42: ("SWITCH", "switch", -1),
        0x43: ("JUMP", "u16", -1),
        0x44: ("JUMP_Equal", "u16", -1),
        0x45: ("JUMP_Below", "u16", -1),
        0x46: ("JUMP_Above", "u16", -1),
        0x47: ("JUMP_BelowOrEqual", "u16", -1),
        0x48: ("JUMP_AboveOrEqual", "u16", -1),
        0x49: ("JUMP_NotEqual", "u16", -1),
        0x50: ("DELAY_MilliSec", "u8", -1),
        0x51: ("DELAY_MicroSec", "u8", -1),
        0x52: ("CALL_TABLE", "u8", -1),
        0x53: ("REPEAT", "none", -1),
        0x5A: ("NOP", "none", -1),
        0x5B: ("EOT", "eot", -1),
        0x62: ("POST_CARD", "u8", -1),
        0x63: ("BEEP", "none", -1),
        0x64: ("SAVE_REG", "none", -1),
        0x65: ("RESTORE_REG", "none", -1),
        0x66: ("SET_DATA_BLOCK", "u8", -1),
        0x79: ("DEBUG", "none", -1),
        0x7A: ("PROCESS_DS", "u16", -1),
    })
    return tbl


ATOM_OP_TABLE = _build_atom_op_table()

# ---------------------------------------------------------------------------
# Forth Vocabulary Auditing (`flags_hex & 0x0400`)
# ---------------------------------------------------------------------------
def load_visible_quad_vocab(path: pathlib.Path = QUAD_WORDS_TXT) -> set[str]:
    """Load all visible words (`flags & 0x0400 != 0`) from PowerMac11,2 5.2.7f1 dump."""
    vocab: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 5:
            try:
                flags = int(parts[2], 16)
            except ValueError:
                continue
            if flags & 0x0400:
                vocab.add(parts[4].lower())
    return vocab


def audit_forth_lines(
    lines: List[str],
    vocab: set[str],
    predefined: Optional[set[str]] = None,
    max_len: int = MAX_FORTH_LINE_LEN,
) -> Dict[str, Any]:
    """Audit Forth lines for length, visibility (`flags & 0x0400`), fan safety, and bans."""
    unknown: List[str] = []
    too_long: List[Tuple[int, int, str]] = []
    violations: List[str] = []
    defined: set[str] = set(w.lower() for w in (predefined or set()))
    imm = set(w.lower() for w in g96.FIRMWORKS_IMMEDIATE_WORDS)

    for idx, ln in enumerate(lines, 1):
        if len(ln) > max_len:
            too_long.append((idx, len(ln), ln))
        if "SetFanSpeedByID" in ln or "GetFanSpeedByID" in ln or "setfanspeedbyid" in ln or "getfanspeedbyid" in ln:
            violations.append(f"L{idx}: unexpected fan/SMU call")
        if "close-dev" in ln and "_smi" in ln:
            violations.append(f"L{idx}: forbidden close-dev on _smi")
        if "getenv" in ln.lower():
            violations.append(f"L{idx}: unavailable word getenv")
        clean = re.sub(r'" [^"]*"', " ", ln)
        toks = clean.split()
        i = 0
        while i < len(toks):
            t = toks[i]
            tl = t.lower()
            if tl == "boot":
                i += 2
                continue
            if tl in (":", "value", "constant", "variable", "create"):
                if i + 1 < len(toks):
                    defined.add(toks[i + 1].lower())
                i += 2
                continue
            if tl in ("[']", "to"):
                if i + 1 < len(toks):
                    tgt = toks[i + 1].lower()
                    if tgt not in vocab and tgt not in defined and tgt not in imm:
                        unknown.append(toks[i + 1])
                i += 2
                continue
            if tl in vocab or tl in defined or tl in imm or re.fullmatch(r"-?[0-9a-f]+", tl):
                i += 1
                continue
            unknown.append(t)
            i += 1
    return {
        "line_count": len(lines),
        "unknown_tokens": sorted(set(unknown)),
        "too_long": too_long,
        "violations": violations,
        "ok": (not unknown) and (not too_long) and (not violations),
    }


def _check_lines(lines: List[str]) -> List[str]:
    for ln in lines:
        if len(ln) > MAX_FORTH_LINE_LEN:
            raise ValueError(f"Forth line exceeds {MAX_FORTH_LINE_LEN} chars ({len(ln)}): {ln}")
    return lines


# ---------------------------------------------------------------------------
# Component A — Universal PCIe Slot Scanner, Bridge Programmer & 64-Bit BAR Sanitizer
# ---------------------------------------------------------------------------
def plan_gpu_bar_layout(
    raw_bar_masks: List[int],
    mmio_base: int = DEFAULT_MMIO_BASE,
    vram_base: int = DEFAULT_VRAM_BASE,
) -> Dict[str, Any]:
    """
    Size BAR0..BAR5 from PCI config mask readbacks (after writing 0xFFFFFFFF).
    Handles 32-bit MMIO, 64-bit prefetchable VRAM (upper dword zeroed for U4), and I/O BARs.
    """
    assert len(raw_bar_masks) == 6
    bars: List[Dict[str, Any]] = []
    next_mmio = mmio_base
    next_vram = vram_base
    i = 0
    while i < 6:
        mask = raw_bar_masks[i] & 0xFFFFFFFF
        if mask == 0:
            bars.append({"index": i, "offset": 0x10 + i * 4, "kind": "unused", "size": 0, "assign_phys": None, "is_64bit": False})
            i += 1
            continue
        if mask & 0x1:
            io_mask = mask & 0xFFFFFFFC
            size = (~io_mask + 1) & 0xFFFF
            bars.append({"index": i, "offset": 0x10 + i * 4, "kind": "io", "size": size, "assign_phys": None, "is_64bit": False})
            i += 1
            continue
        is_64 = ((mask >> 1) & 0x3) == 0x2
        is_pref = bool(mask & 0x8)
        mem_mask = mask & 0xFFFFFFF0
        if is_64 and i + 1 < 6:
            hi_mask = raw_bar_masks[i + 1] & 0xFFFFFFFF
            full_mask = (hi_mask << 32) | mem_mask
            size = ((~full_mask) + 1) & 0xFFFFFFFFFFFFFFFF
        else:
            size = ((~mem_mask) + 1) & 0xFFFFFFFF
        if size == 0 or (size & (size - 1)) != 0:
            bars.append({"index": i, "offset": 0x10 + i * 4, "kind": "invalid", "size": size, "assign_phys": None, "is_64bit": is_64})
            i += 2 if is_64 else 1
            continue
        if is_pref and size >= 0x04000000:
            # Align prefetchable VRAM inside U4-safe window (0xC0000000..0xEFFFFFFF)
            base = (next_vram + size - 1) & ~(size - 1)
            next_vram = base + size
            kind = "prefetchable_vram"
        else:
            base = (next_mmio + size - 1) & ~(size - 1)
            next_mmio = base + size
            kind = "prefetchable_mmio" if is_pref else "mmio"
        bars.append({
            "index": i,
            "offset": 0x10 + i * 4,
            "kind": kind,
            "size": size,
            "assign_phys": base,
            "is_64bit": is_64,
            "upper_dword_zeroed": is_64,
        })
        i += 2 if is_64 else 1
    return {
        "bars": bars,
        "mmio_window_end": next_mmio,
        "vram_window_end": next_vram,
        "u4_32bit_safe": next_mmio <= 0xC0000000 and next_vram <= 0xF0000000,
    }


# U4 (Kodiak / CPC945) & Broadcom HT2100 silicon constants verified from 5.2.7f1 RAM
U4_HT_HOST_BDF = 0x0000
U4_HT_SUBDECODE_REG80 = 0x80
U4_PCIE_SUBDECODE_REG = 0xF80903F0
U4_TLBIE_MASK_REG = 0xF8070200
U4_MSI_TARGET_ADDR = 0xF8005000
HT2100_EYE_BDF = 0x0800
FW_OHCI_PHYS_UPPER_BOUND = 0xFA400000

# Pre-mapped post-chime scratch RAM & 4-tier non-volatile storage budget (PowerMac11,2)
SCRATCH_RAM_REGIONS: Dict[str, Any] = {
    "post_chime_play_sound_scratch": {
        "start": "0xFF8CF000",
        "end": "0xFF93A000",
        "size_bytes": 0xFF93A000 - 0xFF8CF000,  # 438,272 B (~428 KB)
        "owner": "/packages/usb-audio-class play-sound @ 0xFF93A8D8",
        "note": "Pre-mapped contiguous RAM freed after startup chime; safe for OFC scratch/FCode/AtomVM staging.",
    },
    "nv_storage_tiers": [
        {"tier": 1, "name": "CHRP common NVRAM", "free_bytes": 2053, "notes": "nvramrc + boot-command + display-overrides"},
        {"tier": 2, "name": "Am29LV008B SA10/SA17 caves", "free_bytes": 55296, "notes": "SA10 0xFFF76188..0xFFF7FFFB + SA17/18 0xFFFEE188..0xFFFF1B1F"},
        {"tier": 3, "name": "GPU SPI Hybrid Option ROM", "free_bytes": 131072, "notes": "PC VBIOS + EFI + appended IEEE 1275 FCode (Code Type 0x01)"},
        {"tier": 4, "name": "CHRP-BOOT / JC150 AirPort ROM Override", "free_bytes": 1048576, "notes": "OFC-Boot disk/netboot or $15 JC150 JEDEC NOR Flash override"},
    ],
}

# Standard IEEE 1275-1994 FCode tokens verified against PowerMac11,2 RAM table
FCODE_TOKENS: Dict[str, int] = {
    "end0": 0x000,
    "b(lit)": 0x010,
    'b(")': 0x012,
    "offset16": 0x0CC,
    "my-address": 0x102,
    "my-space": 0x103,
    "property": 0x110,
    "encode-int": 0x111,
    "encode+": 0x112,
    "encode-phys": 0x113,
    "encode-string": 0x114,
    "encode-bytes": 0x115,
    "reg": 0x116,
    "model": 0x119,
    "device-type": 0x11A,
    "is-install": 0x11C,
    "is-remove": 0x11D,
    "new-device": 0x11F,
    "finish-device": 0x127,
    "fb8-install": 0x18B,
    "device-name": 0x201,
}


def _bit_reverse_16(v: int) -> int:
    v &= 0xFFFF
    r = 0
    for _ in range(16):
        r = (r << 1) | (v & 1)
        v >>= 1
    return r


def compute_u4_ht_config80_mask(addr: int, size: int = 0x10000000) -> int:
    """
    Exact `/ht@0:map-range` (`0xFF9835E8`) outbound 256 MB / 16 MB sub-decode mask
    for U4 Kodiak Host Bridge (`BDF 0x0000`, `106b:0074`) Config Register `0x80`.
    Constants verified straight from `quad_of_ram.bin`:
      ^0xff884818=0x1C, ^0xff84d6f0=0x0F, ^0xff84d710=0x10,
      ^0xff84d5f0=0x18, ^0xff853c58=0x80000000.
    """
    mask = 0
    cur = addr & 0xFFFFFFFF
    end = (cur + max(1, size)) & 0xFFFFFFFF
    if end == 0:
        end = 0x100000000
    while cur < end:
        hi = (cur >> 28) & 0xF
        if hi == 0xF:
            shift = (cur >> 24) & 0xF
            step = 0x01000000
            cur = (cur & 0xFF000000) + step
        else:
            shift = hi + 0x10
            step = 0x10000000
            cur = (cur & 0xF0000000) + step
        mask |= (0x80000000 >> shift) & 0xFFFFFFFF
    return mask


def compute_u4_pcie_f80903f0_and_tlbie(addr: int, size: int = 0x10000000) -> Tuple[int, int]:
    """
    Exact `/pci@0:map-range` (`0xFF981D68`) mask for `0xF80903F0` (LE32) and
    `finish-fix-tlbie-masks` (`0xFF9B8418`) bit-reversed complement for `0xF8070200 xl!`.
    """
    pcie_mask = 0
    cur = addr & 0xFFFFFFFF
    end = min(0x100000000, cur + max(1, size))
    while cur < end:
        hi = (cur >> 28) & 0xF
        if hi < 0xF:
            pcie_mask |= (1 << (hi + 0x10)) & 0xFFFFFFFF
        cur = (cur & 0xF0000000) + 0x10000000
    rev16 = _bit_reverse_16((pcie_mask >> 16) & 0xFFFF)
    tlbie_val = ((~rev16) & 0xFFFF) | 0xFFFF0000
    tlbie_val &= 0xFFFF00FF
    return pcie_mask, tlbie_val


def sanitize_pcie_devctl(devctl: int, mrrs_code: int = 1) -> int:
    """
    Clamp PCIe `Device Control` (`cap + 0x08`) for 2005 U4/HT2100 safety:
      - MPS [7:5] = 000b (128 B, per Apple `limit-device-payload` @ 0xFF97A810 mask 0x8F1F)
      - ExtTag [8] = 0 (prevents 8-bit tags overflowing 5-bit completion tables)
      - NoSnoop [11] = 0
      - MRRS [14:12] = mrrs_code (default 1 = 256 B, 2 = 512 B)
    Mask `0x8F1F & ~(0x0100 | 0x0800) == 0x861F`.
    """
    return (devctl & 0x861F) | ((mrrs_code & 0x7) << 12)


def build_u4_ht_map_range_and_bridge_ranges_lines(
    bridge_dt_path: str,
    phys_base: int,
    size: int = 0x10000000,
) -> List[str]:
    """
    Open U4 Kodiak `/ht@0` Config `0x80` outbound 256 MB sub-decode slice AND emit the
    required 8-cell (`32 B`) `"ranges"` property on `/ht@0/pci@X` so Mac OS X
    `IOPCIFamily` accepts `assigned-addresses` (matching `/ht@0/pci@2` line 836).
    """
    mask80 = compute_u4_ht_config80_mask(phys_base, size)
    return _check_lines([
        f"hex {U4_HT_SUBDECODE_REG80:x} _hcl {mask80:x} or {U4_HT_SUBDECODE_REG80:x} _hc!",
        f': _ofc-br-rng " {bridge_dt_path}" find-device',
        f"82000000 encode-int 0 encode-int+ {phys_base:x} encode-int+",
        f"82000000 encode-int+ 0 encode-int+ {phys_base:x} encode-int+",
        f'0 encode-int+ {size:x} encode-int+ " ranges" property device-end ;',
    ])


def build_u4_pcie_map_range_and_tlbie_lines(
    phys_base: int,
    size: int = 0x10000000,
) -> List[str]:
    """
    Open direct `U4` `/pci@0` (`SLOT-1`) outbound slice in `0xF80903F0` (LE32) and
    synchronize `finish-fix-tlbie-masks` (`0xF8070200 xl!`) so HT and PCIe never double-claim.
    """
    pcie_mask, tlbie_val = compute_u4_pcie_f80903f0_and_tlbie(phys_base, size)
    return _check_lines([
        f"hex {U4_PCIE_SUBDECODE_REG:x} 4c@-le {pcie_mask:x} or {U4_PCIE_SUBDECODE_REG:x} 4c!-le",
        f"{tlbie_val:x} {U4_TLBIE_MASK_REG:x} xl!",
    ])


def build_pcie_cap_sanitizer_lines(sec_bus: int, mrrs_code: int = 1) -> List[str]:
    """
    Walk PCI Capability list (`PCI 0x34`) on endpoint to sanitize `Cap ID 0x10` (PCIe:
    MPS=128B, ExtTag=0, NoSnoop=0, MRRS=256/512B) and report `Cap ID 0x05` (MSI target
    `0xF8005000` per `(enable-msi-interrupt)` @ `0xFF97A700`).
    """
    bdf = sec_bus << 16
    mrrs_bits = (mrrs_code & 0x7) << 12
    return _check_lines([
        f"hex {bdf + 0x34:x} _hcl fc and 0 value _cap 0 value _msi",
        "begin dup 40 u> over 0<> and while",
        f"  dup {bdf:x} + _hcl dup ff and",
        "  10 = if drop dup to _cap",
        f"    dup {bdf + 8:x} + _hcl 861f and {mrrs_bits:x} or over {bdf + 8:x} + _hc!",
        "  else 05 = if dup to _msi then then",
        "  8 rshift fc and",
        "repeat drop _cap u. _msi u. " + f"{U4_MSI_TARGET_ADDR:x} u. cr",
    ])


def build_adjust_rainier_pcie_eye_lines() -> List[str]:
    """
    Verbatim Broadcom `HT2100` (`BDF 0x0800`) SERDES PHY eye-tuning routine
    `adjust-rainier-pci-e-eye` decompiled from `01_quad_bcom5714_and_ht_pcix.fth:4597` (`0xFF984040`).
    """
    return _check_lines([
        "hex 1001f 880 _hc! 800080e0 884 _hc! 1 ms 10017 880 _hc! 80004830 884 _hc! 1 ms",
        "1f 880 _hc! 800080e0 884 _hc! 1 ms 17 880 _hc! 80004830 884 _hc! 1 ms",
        "2001f 880 _hc! 800080e0 884 _hc! 1 ms 20017 880 _hc! 80004830 884 _hc! 1 ms",
        "800 _hcl drop",
    ])


def build_apple_probe_hooks(vid: int, did: int, class_code: int = 0x030000, slot_mask: Optional[int] = None) -> Dict[str, Any]:
    """
    Generate Apple's 4 native `5.2.7f1` `probe-all` driver hooks:
      1. `aapl,debug-<did4><vid4>,<class8>` (`byte-load-file` @ 0xFF863DC0 + `id>config` @ 0xFF863D08, verified live in `of_logger_ring.bin`: e.g. `aapl,debug-3e501002,00030000`)
      2. `: pci-probe-mask <hex> ;` (`0xFF9C13D8`)
      3. `add-fcode-file` (`0xFF8640D8` -> `@startvec + 0x18`)
      4. `fcode-debug?=true`
    """
    key = f"aapl,debug-{did:04x}{vid:04x},{class_code:08x}"
    mask_val = 0xFFFFFFFF if slot_mask is None else slot_mask
    lines = [
        f"hex : pci-probe-mask {mask_val:x} ;",
    ]
    return {
        "nvram_auto_loader_key": key,
        "nvram_auto_loader_example": f'setenv {key} " enet:<TFTP_HOST_IP>,ofc_gpu.fcode"',
        "pci_probe_mask_forth": lines,
        "add_fcode_file_note": "BootROM word add-fcode-file @ 0xFF8640D8 (internal; links RAM FCode parcel into @startvec+0x18 prior to probe-all)",
        "fcode_debug_env": "setenv fcode-debug? true",
        "references": {
            "byte-load-file": "0xFF863DC0",
            "id>config": "0xFF863D08",
            "pci-probe-mask": "0xFF9C13D8",
            "add-fcode-file": "0xFF8640D8",
        },
    }


def _fcode_str(s: str) -> bytes:
    b = s.encode("ascii")
    return bytes([FCODE_TOKENS['b(")'], len(b)]) + b


def _fcode_lit(val: int) -> bytes:
    return bytes([FCODE_TOKENS["b(lit)"]]) + struct.pack(">I", val & 0xFFFFFFFF)


def _fcode_tok(tok: int) -> bytes:
    if tok >= 0x100:
        return struct.pack(">BB", (tok >> 8) & 0xFF, tok & 0xFF)
    return bytes([tok & 0xFF])


def compile_minimal_of_fb_fcode_image(
    vid: int,
    did: int,
    fb_phys: int = DEFAULT_VRAM_BASE,
    width: int = 1024,
    height: int = 768,
    depth: int = 32,
    vram_size: int = 0x01000000,
    node_name: str = "OFC,UniversalFB",
    primary_boot: bool = False,
) -> bytes:
    """
    Compile a deterministic IEEE 1275-1994 `Code Type 0x01` Open Firmware FCode Option ROM
    image (`0x55AA` + `PCIR` + `0xF1 0x08` `start1` + 16-bit FCode checksum + 512B pad + 8-bit PCI checksum).
    """
    linebytes = width * (depth // 8)
    body = bytearray()
    body += _fcode_tok(FCODE_TOKENS["offset16"])
    # " <node_name>" device-name ; " display" device-type
    body += _fcode_str(node_name) + _fcode_tok(FCODE_TOKENS["device-name"])
    body += _fcode_str("display") + _fcode_tok(FCODE_TOKENS["device-type"])
    # compatible = "display\0<node_name>\0"
    body += _fcode_str("display") + _fcode_tok(FCODE_TOKENS["encode-string"])
    body += _fcode_str(node_name) + _fcode_tok(FCODE_TOKENS["encode-string"]) + _fcode_tok(FCODE_TOKENS["encode+"])
    body += _fcode_str("compatible") + _fcode_tok(FCODE_TOKENS["property"])
    # display-type = "LCD" (never "NONE"!)
    body += _fcode_str("LCD") + _fcode_tok(FCODE_TOKENS["encode-string"])
    body += _fcode_str("display-type") + _fcode_tok(FCODE_TOKENS["property"])
    # Integer IOBootNDRV properties
    for pname, pval in [
        ("width", width), ("height", height), ("depth", depth),
        ("linebytes", linebytes), ("address", fb_phys), ("VRAM,memsize", vram_size),
    ]:
        body += _fcode_lit(pval) + _fcode_tok(FCODE_TOKENS["encode-int"])
        body += _fcode_str(pname) + _fcode_tok(FCODE_TOKENS["property"])
    # AAPL,vram-memory = <fb_phys vram_size>
    body += _fcode_lit(fb_phys) + _fcode_tok(FCODE_TOKENS["encode-int"])
    body += _fcode_lit(vram_size) + _fcode_tok(FCODE_TOKENS["encode-int"]) + _fcode_tok(FCODE_TOKENS["encode+"])
    body += _fcode_str("AAPL,vram-memory") + _fcode_tok(FCODE_TOKENS["property"])
    if primary_boot:
        body += _fcode_lit(0) + _fcode_tok(FCODE_TOKENS["encode-int"])
        body += _fcode_str("AAPL,boot-display") + _fcode_tok(FCODE_TOKENS["property"])
    body += _fcode_tok(FCODE_TOKENS["end0"])

    fcode_len = 8 + len(body)
    fcode_cksum = sum(body) & 0xFFFF
    fcode_img = struct.pack(">BBHI", 0xF1, 0x08, fcode_cksum, fcode_len) + bytes(body)

    fcode_off = 0x0040
    pcir_off = 0x001C
    raw_len = fcode_off + len(fcode_img)
    blocks = (raw_len + 511) // 512
    total_len = blocks * 512
    rom = bytearray(total_len)
    rom[0:2] = b"\x55\xaa"
    # Byte 0x02..0x03 holds FCode start offset (0x0040) matching FireGL_X3_mac.rom & of_fcode_tool.py
    struct.pack_into("<H", rom, 0x02, fcode_off)
    struct.pack_into("<H", rom, 0x18, pcir_off)
    struct.pack_into(
        "<4sHHHHBBBBHHBBH",
        rom,
        pcir_off,
        b"PCIR", vid & 0xFFFF, did & 0xFFFF, 0, 24, 0,
        0x00, 0x00, 0x03,  # class 0x030000 (VGA display controller)
        blocks, 0x0001, 0x01, 0x80, 0x0000,  # code type 0x01 FCode, last image 0x80
    )
    rom[fcode_off : fcode_off + len(fcode_img)] = fcode_img
    rom[-1] = (-sum(rom[:-1])) & 0xFF
    return bytes(rom)


def build_hybrid_option_rom(
    original_rom: bytes,
    fb_phys: int = DEFAULT_VRAM_BASE,
    width: int = 1024,
    height: int = 768,
    depth: int = 32,
    vram_size: int = 0x01000000,
    primary_boot: bool = False,
) -> bytes:
    """
    Chain `[Image 0..K-1: original PC x86 AtomBIOS/BIT + optional EFI GOP]` with a freshly
    compiled `[Image K: IEEE 1275 Open Firmware FCode Code Type 0x01]`.
    Clears bit 7 (`ind &= 0x7F`) on the prior last image and compensates PCIR reserved byte 0
    (`+0x16`) so zero bytes of x86/EFI code are altered and all 8-bit PCI checksums remain 0x00.
    """
    chain = parse_option_rom_chain(original_rom)
    if not chain["images"]:
        raise ValueError("Original ROM contains no valid 0x55AA PCI images")
    out = bytearray()
    vid = int(chain["images"][0]["vid"], 16)
    did = int(chain["images"][0]["did"], 16)
    for idx, img in enumerate(chain["images"]):
        start = img["offset"]
        sz = img["image_bytes"]
        chunk = bytearray(original_rom[start : start + sz])
        if len(chunk) < sz:
            chunk.extend(b"\xFF" * (sz - len(chunk)))
        pcir_off = struct.unpack_from("<H", chunk, 0x18)[0]
        old_ind = chunk[pcir_off + 0x15]
        new_ind = old_ind & 0x7F
        chunk[pcir_off + 0x15] = new_ind
        # Recompute 8-bit checksum cleanly via PCIR reserved byte (+0x16) so code/ATOM offsets stay untouched
        diff = (old_ind - new_ind) & 0xFF
        chunk[pcir_off + 0x16] = (chunk[pcir_off + 0x16] + diff) & 0xFF
        if (sum(chunk) & 0xFF) != 0:
            chunk[-1] = (chunk[-1] - (sum(chunk) & 0xFF)) & 0xFF
        out.extend(chunk)
    fcode_rom = compile_minimal_of_fb_fcode_image(
        vid=vid, did=did, fb_phys=fb_phys, width=width, height=height,
        depth=depth, vram_size=vram_size, primary_boot=primary_boot,
    )
    out.extend(fcode_rom)
    return bytes(out)


def build_headless_edid_override_lines() -> List[str]:
    """
    Headless / no-monitor fallback referencing Apple's built-in `digital-no-connect-edid`
    (`0xFF9B2A98`) and `scan-for-display-overrides` (`0xFF9B44C0`, NVRAM `display-overrides`).
    """
    return _check_lines([
        'hex : _ofc-headless-edid digital-no-connect-edid " override-no-connect" property ;',
    ])


def build_solo_primary_gpu_lines(
    promoted_dt_path: str,
    demoted_dt_path: Optional[str] = None,
    unlock_firewire_dma: bool = False,
) -> List[str]:
    """
    Promote a new GPU display node to primary OS X console (`AAPL,boot-display`),
    optionally strip `AAPL,boot-display` from the old secondary node so `getConsoleInfo()`
    binds cleanly, and optionally unlock K2/Agere FireWire OHCI Physical DMA (`0xFA400000`).
    """
    lines = [
        f'hex : _ofc-promote " {promoted_dt_path}" find-device 0 encode-int " AAPL,boot-display" property device-end ;',
    ]
    if demoted_dt_path:
        lines.append(
            f': _ofc-demote " {demoted_dt_path}" find-device " AAPL,boot-display" delete-property device-end ;'
        )
    if unlock_firewire_dma:
        # 3-line FireWire OHCI PhysicalUpperBound unlock (safe solo-SLOT-1 hang/XNU debug safety net)
        lines.extend([
            "hex f8000000 value _fwbar",
            ': _ofc-fw-dma _fwbar 0 1000 28 do-map ffffffff _fwbar 10c + 4c!-le ffffffff _fwbar 114 + 4c!-le _fwbar 1000 do-unmap ;',
        ])
    return _check_lines(lines)


def build_u4_ati_hack_brpatch_lines() -> List[str]:
    """
    Generate optional `brpatch` for legacy `U4 < 0x34` where `"Applying ATI hack"` runs at
    `0xFF979CC0`. Note PowerMac11,2 has `uni-n-revision = 0x42 >= 0x34`, which natively
    branches past it at `0xFF982674` — emit as a guarded diagnostic helper.
    """
    return _check_lines([
        f"hex : _ofc-ati-skip {U4_ATI_HACK_ADDR:x} {U4_ATI_HACK_SKIP_ADDR:x} brpatch ;",
        '" /pci@0,f0000000" find-package drop',
    ])


def build_universal_slot_scan_lines() -> List[str]:
    """Emit Forth to open U4 + HT2100 handles and probe SLOT-1, SLOT-3, SLOT-2, SLOT-4."""
    lines = [
        'hex 0 value _uh 0 value _hh',
        '" /pci@0,f0000000" open-dev to _uh',
        '" /ht@0,f2000000/pci@9" open-dev to _hh',
        ': _ucl " config-l@" _uh $call-method ; : _hcl " config-l@" _hh $call-method ;',
        ': _uc! " config-l!" _uh $call-method ; : _hc! " config-l!" _hh $call-method ;',
        ': _hcw! " config-w!" _hh $call-method ; : _hcw@ " config-w@" _hh $call-method ;',
        '0a0000 _ucl u. 0a0008 _ucl u. 0a002c _ucl u. cr',
    ]
    for slot in PCIE_SLOTS:
        if slot["bridge_bdf"] is None:
            continue
        b = slot["bridge_bdf"]
        sbus = slot["sec_bus"] << 16
        lines.append(
            f"{b + 0x48:x} _hcl u. {b + 0x74:x} _hcl u. {b + 0xBC:x} _hcl u. "
            f"{b + 0xC0:x} _hcl u. {sbus:x} _hcl u. {sbus + 0x08:x} _hcl u. {sbus + 0x2C:x} _hcl u. cr"
        )
    return _check_lines(lines)


def build_bar_probe_lines(sec_bus: int) -> List[str]:
    """Probe BAR0..BAR5 sizes safely (disable MEM decode, write FFFFFFFF, read mask, restore)."""
    bdf = sec_bus << 16
    lines = [
        f"hex {bdf + 0x04:x} _hcl value _ocmd {bdf + 0x04:x} _ocmd fffd and _hc!",
    ]
    for i in range(6):
        off = bdf + 0x10 + i * 4
        lines.append(
            f"{off:x} _hcl ffffffff {off:x} _hc! {off:x} _hcl u. {off:x} _hc!"
        )
    lines.append(f"_ocmd {bdf + 0x04:x} _hc! cr")
    return _check_lines(lines)


def build_bridge_and_bar_program_lines(
    bridge_bdf: int,
    sec_bus: int,
    bar_layout: Dict[str, Any],
    mmio_base: int = DEFAULT_MMIO_BASE,
    mmio_limit: int = 0xBFFF0000,
    vram_base: int = DEFAULT_VRAM_BASE,
    vram_limit: int = 0xDFFF0000,
) -> List[str]:
    """
    Program HT2100 upstream bridge MEM (`0x20`), PMEM (`0x24`), explicitly zero
    Prefetchable Upper 32 bits (`0x28`/`0x2C`), assign sized BAR0..BAR5 with 64-bit
    upper dwords zeroed, and enable `PCI_COMMAND |= 0x06` (MEM + Bus Master).
    """
    mem_val = ((mmio_limit & 0xFFF00000)) | ((mmio_base >> 16) & 0xFFF0)
    pmem_val = ((vram_limit & 0xFFF00000)) | ((vram_base >> 16) & 0xFFF0)
    bdf = sec_bus << 16
    lines = [
        f"hex {mem_val:x} {bridge_bdf + 0x20:x} _hc!",
        f"{pmem_val:x} {bridge_bdf + 0x24:x} _hc!",
        f"0 {bridge_bdf + 0x28:x} _hc! 0 {bridge_bdf + 0x2C:x} _hc!",
        f"7 {bridge_bdf + 0x04:x} _hcw!",
    ]
    for bar in bar_layout["bars"]:
        if bar["assign_phys"] is None:
            continue
        off = bdf + bar["offset"]
        phys = bar["assign_phys"]
        lines.append(f"{phys:x} {off:x} _hc!")
        if bar["is_64bit"]:
            lines.append(f"0 {off + 4:x} _hc!")
    lines.append(f"{bdf + 0x04:x} _hcl 6 or {bdf + 0x04:x} _hc!")
    return _check_lines(lines)


# ---------------------------------------------------------------------------
# Component B — Universal Live PCIe Option-ROM / VBIOS Ripper (3 Hardware Paths)
# ---------------------------------------------------------------------------
def parse_option_rom_chain(data: bytes) -> Dict[str, Any]:
    """
    Parse chained PCI Expansion ROM images (`0x55AA` + `PCIR` / `PCIS` quirk).
    Recognizes Code Type 0x00 (x86 VBIOS), 0x01 (Open Firmware FCode), and
    0x03 (EFI GOP / EBC), verifying 8-bit checksums and EFI PE/compressed headers.
    """
    images: List[Dict[str, Any]] = []
    warnings: List[str] = []
    off = 0
    idx = 0
    while off + 0x1C <= len(data) and data[off : off + 2] == b"\x55\xaa":
        blks = data[off + 2]
        pcir_off = struct.unpack_from("<H", data, off + 0x18)[0]
        if off + pcir_off + 24 > len(data):
            warnings.append(f"img{idx}@0x{off:x}: PCIR offset 0x{pcir_off:x} out of bounds")
            break
        sig, vid, did, vpd, slen, srev, c0, c1, c2, ilen, crev, ctype, ind, rsv = struct.unpack_from(
            "<4sHHHHBBBBHHBBH", data, off + pcir_off
        )
        if sig == b"PCIS":
            warnings.append(f"img{idx}@0x{off:x}: PCIS single-bit flip quirk detected (NV_PROM read quirk)")
        elif sig != b"PCIR":
            warnings.append(f"img{idx}@0x{off:x}: unexpected PCI data sig {sig!r}")
            break
        img_bytes = ilen * 512
        truncated = (off + img_bytes) > len(data)
        span = data[off : min(off + img_bytes, len(data))]
        csum = sum(span) & 0xFF
        ctype_name = {0x00: "x86_BIOS", 0x01: "OpenFirmware_FCode", 0x02: "HP_PA_RISC", 0x03: "EFI"}.get(
            ctype, f"UNKNOWN_0x{ctype:02x}"
        )
        entry: Dict[str, Any] = {
            "index": idx,
            "offset": off,
            "pcir_sig": sig.decode("ascii", "replace"),
            "vid": f"0x{vid:04x}",
            "did": f"0x{did:04x}",
            "class_code": f"0x{c2:02x}{c1:02x}{c0:02x}",
            "header_blocks_512": blks,
            "image_blocks_512": ilen,
            "image_bytes": img_bytes,
            "truncated": truncated,
            "code_revision": f"0x{crev:04x}",
            "code_type": ctype,
            "code_type_name": ctype_name,
            "indicator": f"0x{ind:02x}",
            "is_last": bool(ind & 0x80),
            "checksum_mod256": csum,
            "checksum_ok": (csum == 0) and not truncated,
        }
        if ctype == 0x00 and off + 0x4A <= len(data):
            atom_ptr = struct.unpack_from("<H", data, off + 0x48)[0]
            if off + atom_ptr + 8 <= len(data) and data[off + atom_ptr + 4 : off + atom_ptr + 8] == b"ATOM":
                entry["format"] = "AMD_AtomBIOS"
                entry["atombios_header_offset"] = off + atom_ptr
            elif b"BIT\x00" in span[:0x200]:
                entry["format"] = "NVIDIA_BIT"
        elif ctype == 0x01 and off + 0x48 <= len(data):
            fcode_hdr = data[off + 0x40 : off + 0x48]
            entry["fcode_header_hex"] = fcode_hdr.hex()
            if len(fcode_hdr) == 8 and fcode_hdr[0] in (0xF1, 0xFD, 0xF0):
                entry["fcode_length"] = struct.unpack_from(">I", fcode_hdr, 4)[0]
        elif ctype == 0x03 and off + 0x18 <= len(data):
            _, init_sz, efi_sig, efi_sub, efi_mach, efi_comp = struct.unpack_from("<HHIHHH", data, off)
            efi_off = struct.unpack_from("<H", data, off + 0x16)[0]
            mach_name = {0x0EBC: "EBC", 0x8664: "x86_64", 0x014C: "i386", 0xAA64: "ARM64"}.get(
                efi_mach, f"0x{efi_mach:04x}"
            )
            efi_info: Dict[str, Any] = {
                "efi_sig": f"0x{efi_sig:04x}",
                "subsystem": f"0x{efi_sub:04x}",
                "machine": mach_name,
                "compression": efi_comp,
                "image_offset": f"0x{efi_off:04x}",
            }
            if efi_comp == 1 and off + efi_off + 8 <= len(data):
                comp_sz, orig_sz = struct.unpack_from("<II", data, off + efi_off)
                efi_info["compressed_bytes"] = comp_sz
                efi_info["uncompressed_bytes"] = orig_sz
            entry["efi"] = efi_info
        images.append(entry)
        if ind & 0x80 or img_bytes == 0:
            break
        off += img_bytes
        idx += 1
    return {
        "total_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "image_count": len(images),
        "images": images,
        "warnings": warnings,
    }


def build_pci_rom_bar_rip_lines(
    sec_bus: int,
    rom_base: int = DEFAULT_ROM_BASE,
    rom_va: int = TEMP_ROM_VA,
    rom_size: int = 0x20000,
) -> List[str]:
    """Path 1: Generic PCIe Expansion ROM BAR (`PCI 0x30`) enable, probe header, and disable."""
    bdf = sec_bus << 16
    return _check_lines([
        f"hex {rom_base | 1:x} {bdf + 0x30:x} _hc!",
        f"{bdf + 0x04:x} _hcl 2 or {bdf + 0x04:x} _hc!",
        f"{rom_base:x} {rom_va:x} {rom_size:x} 28 do-map",
        f"{rom_va:x} 4c@-be u. {rom_va + 4:x} 4c@-be u. cr",
        f"{rom_va:x} {rom_size:x} do-unmap",
        f"0 {bdf + 0x30:x} _hc!",
    ])


def build_nvidia_nvprom_rip_lines(
    sec_bus: int,
    bar0_phys: int = DEFAULT_MMIO_BASE,
    mmio_va: int = TEMP_MMIO_VA,
    max_bytes: int = 0x40000,
) -> List[str]:
    """
    Path 2: NVIDIA direct `NV_PROM` (`BAR0 + 0x300000`, up to `256 KB` MX25L2005 full chip).
    Flips `NV_PMC_BOOT_1` (`+0x04 = 0x01000001` Big-Endian palindrome), unlocks PCI `0x50`
    and `BAR0 + 0x88050` bit 0, then reads `NV_PROM` header and cleans up mapping.
    """
    bdf = sec_bus << 16
    return _check_lines([
        f"hex {bdf + 0x50:x} _hcl fffffffe and {bdf + 0x50:x} _hc!",
        f"{bar0_phys:x} {mmio_va:x} 400000 28 do-map",
        f"1000001 {mmio_va + 4:x} 4c!-be",
        f"{mmio_va:x} 4c@-be u. {mmio_va + 0x101000:x} 4c@-be u. cr",
        f"{mmio_va + 0x88050:x} 4c@-be fffffffe and {mmio_va + 0x88050:x} 4c!-be",
        f"{mmio_va + 0x300000:x} 4c@-be u. {max_bytes:x} u. cr",
        f"{mmio_va:x} 400000 do-unmap",
    ])


def build_ati_rom_unlock_and_indirect_rip_lines(
    sec_bus: int,
    bar0_phys: int = DEFAULT_MMIO_BASE,
    mmio_va: int = TEMP_MMIO_VA,
    max_bytes: int = 0x20000,
) -> List[str]:
    """
    Path 3: AMD/ATI PCI `0x40`/`0x54` shadow ROM unlock + `ROM_INDEX`/`ROM_DATA`
    (`BAR0 + 0xA8 / 0xAC`) indirect aperture readback fallback for R5xx/R600+/Evergreen/GCN.
    """
    bdf = sec_bus << 16
    return _check_lines([
        f"hex {bdf + ATI_PCI_ROM_DECODE_40:x} _hcl 1 or {bdf + ATI_PCI_ROM_DECODE_40:x} _hc!",
        f"{bdf + ATI_PCI_ROM_DECODE_54:x} _hcl 80 or {bdf + ATI_PCI_ROM_DECODE_54:x} _hc!",
        f"{bar0_phys:x} {mmio_va:x} 10000 28 do-map",
        f"0 {mmio_va + ATI_MMIO_ROM_INDEX:x} 4c!-le {mmio_va + ATI_MMIO_ROM_DATA:x} 4c@-le u. cr",
        f"{max_bytes:x} u. {mmio_va:x} 10000 do-unmap",
    ])


# ---------------------------------------------------------------------------
# Component C — AMD/ATI AtomBIOS Parser & AtomVM Bytecode Disassembler/Interpreter
# ---------------------------------------------------------------------------
def _u8(buf: bytes, off: int) -> int:
    return buf[off]


def _u16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


def _u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _parse_firmware_info(data: bytes, ptr: int) -> Dict[str, Any]:
    sz, fmt, cont = struct.unpack_from("<HBB", data, ptr)
    info: Dict[str, Any] = {"offset": ptr, "size": sz, "format_rev": fmt, "content_rev": cont}
    if sz >= 0x10:
        info["firmware_revision"] = f"0x{_u32(data, ptr + 4):08x}"
        info["default_engine_clock_khz"] = _u32(data, ptr + 8) * 10
        info["default_memory_clock_khz"] = _u32(data, ptr + 12) * 10
    if sz >= 0x20:
        info["max_engine_clock_khz"] = _u32(data, ptr + 0x18) * 10
        info["max_memory_clock_khz"] = _u32(data, ptr + 0x1C) * 10
    if sz >= 0x34:
        info["bootup_engine_clock_khz"] = _u16(data, ptr + 0x2E) * 100
        info["bootup_memory_clock_khz"] = _u16(data, ptr + 0x32) * 100
    if sz >= 0x58:
        info["reference_clock_khz"] = _u16(data, ptr + 0x52) * 10
        info["ppll_ref_clock_khz"] = _u16(data, ptr + 0x54) * 10
        info["mpll_ref_clock_khz"] = _u16(data, ptr + 0x56) * 10
    elif sz >= 0x54:
        info["reference_clock_khz"] = _u16(data, ptr + 0x4C) * 10
    return info


def _parse_gpio_i2c_info(data: bytes, ptr: int) -> Dict[str, Any]:
    sz, fmt, cont = struct.unpack_from("<HBB", data, ptr)
    body = sz - 4
    # Cypress/Evergreen ATOM_GPIO_I2C_ASSIGMENT uses 27-byte records; older R5xx uses 24/27
    stride = 27 if body % 27 == 0 else (24 if body % 24 == 0 else 20)
    entries: List[Dict[str, Any]] = []
    for i in range(body // stride):
        eo = ptr + 4 + i * stride
        cm, ca, ce, cy, dm, da, de, dy = struct.unpack_from("<HHHHHHHH", data, eo)
        i2c_id = data[eo + 16] if stride >= 17 else 0
        if cm == 0 and dm == 0:
            continue
        entries.append({
            "index": i,
            "clk_mask_reg": f"0x{cm:04x}",
            "clk_a_reg": f"0x{ca:04x}",
            "clk_en_reg": f"0x{ce:04x}",
            "clk_y_reg": f"0x{cy:04x}",
            "data_mask_reg": f"0x{dm:04x}",
            "data_a_reg": f"0x{da:04x}",
            "data_en_reg": f"0x{de:04x}",
            "data_y_reg": f"0x{dy:04x}",
            "i2c_id": f"0x{i2c_id:02x}",
            "hw_capable": bool(i2c_id & 0x80),
            "line_id": i2c_id & 0x0F,
        })
    return {"offset": ptr, "size": sz, "format_rev": fmt, "content_rev": cont, "stride": stride, "channels": entries}


def _parse_object_header(data: bytes, ptr: int) -> Dict[str, Any]:
    sz, fmt, cont = struct.unpack_from("<HBB", data, ptr)
    out: Dict[str, Any] = {"offset": ptr, "size": sz, "format_rev": fmt, "content_rev": cont, "connectors": [], "encoders": [], "display_paths": []}
    if sz < 0x10:
        return out
    dev_sup, conn_off, router_off, enc_off, prot_off, path_off = struct.unpack_from("<HHHHHH", data, ptr + 4)
    out["device_support"] = f"0x{dev_sup:04x}"
    if conn_off and ptr + conn_off + 4 <= len(data):
        co = ptr + conn_off
        cnt = data[co]
        for i in range(cnt):
            eo = co + 4 + i * 8
            if eo + 8 > len(data):
                break
            oid, src_off, rec_off, _ = struct.unpack_from("<HHHH", data, eo)
            obj_num = oid & 0xFF
            out["connectors"].append({
                "index": i,
                "object_id": f"0x{oid:04x}",
                "type": ATOM_CONNECTOR_NAMES.get(obj_num, f"CONN_0x{obj_num:02x}"),
                "instance": (oid >> 8) & 0x0F,
                "src_dst_offset": f"0x{src_off:04x}",
                "record_offset": f"0x{rec_off:04x}",
            })
    if enc_off and ptr + enc_off + 4 <= len(data):
        eo_base = ptr + enc_off
        ecnt = data[eo_base]
        for i in range(ecnt):
            eo = eo_base + 4 + i * 8
            if eo + 8 > len(data):
                break
            oid, src_off, rec_off, _ = struct.unpack_from("<HHHH", data, eo)
            obj_num = oid & 0xFF
            out["encoders"].append({
                "index": i,
                "object_id": f"0x{oid:04x}",
                "type": ATOM_ENCODER_NAMES.get(obj_num, f"ENC_0x{obj_num:02x}"),
                "instance": (oid >> 8) & 0x0F,
                "src_dst_offset": f"0x{src_off:04x}",
                "record_offset": f"0x{rec_off:04x}",
            })
    if path_off and ptr + path_off + 2 <= len(data):
        po = ptr + path_off
        pcnt = data[po]
        for i in range(pcnt):
            ep = po + 2 + i * 10
            if ep + 10 > len(data):
                break
            dev_tag, size_b, conn_id, enc_id = struct.unpack_from("<HHHH", data, ep)
            out["display_paths"].append({
                "index": i,
                "device_tag": f"0x{dev_tag:04x}",
                "connector_id": f"0x{conn_id:04x}",
                "encoder_id": f"0x{enc_id:04x}",
            })
    return out


def parse_atombios_rom(data: bytes) -> Dict[str, Any]:
    """Parse an AMD/ATI AtomBIOS ROM image (`0x55AA`, `ATOM` header, Master tables, data tables)."""
    chain = parse_option_rom_chain(data)
    if data[:2] != b"\x55\xaa":
        raise ValueError("Not a valid PCI Option ROM (missing 0x55AA signature)")
    ah = _u16(data, 0x48)
    if ah + 0x24 > len(data) or data[ah + 4 : ah + 8] != b"ATOM":
        raise ValueError(f"Missing ATOM signature at header offset 0x{ah:x}")
    asz, afmt, acont = struct.unpack_from("<HBB", data, ah)
    sub_vid, sub_did, pci_info_off, mct_off, mdt_off = struct.unpack_from("<HHHHH", data, ah + 0x18)

    # MasterCommandTable
    mct_sz, mct_fmt, mct_cont = struct.unpack_from("<HBB", data, mct_off)
    cmd_tables: Dict[int, Dict[str, Any]] = {}
    cmd_by_name: Dict[str, int] = {}
    for i in range((mct_sz - 4) // 2):
        ptr = _u16(data, mct_off + 4 + i * 2)
        if not ptr or ptr + 6 > len(data):
            continue
        tsz, tfmt, tcont, ws_bytes, ps_bytes = struct.unpack_from("<HBBBB", data, ptr)
        name = ATOM_CMD_NAMES[i] if i < len(ATOM_CMD_NAMES) else f"Cmd_{i}"
        cmd_tables[i] = {
            "index": i,
            "name": name,
            "offset": ptr,
            "size": tsz,
            "format_rev": tfmt,
            "content_rev": tcont,
            "ws_bytes": ws_bytes,
            "ps_bytes": ps_bytes,
        }
        cmd_by_name[name] = i

    # MasterDataTable
    mdt_sz, mdt_fmt, mdt_cont = struct.unpack_from("<HBB", data, mdt_off)
    data_tables: Dict[int, Dict[str, Any]] = {}
    for i in range((mdt_sz - 4) // 2):
        ptr = _u16(data, mdt_off + 4 + i * 2)
        if not ptr or ptr + 4 > len(data):
            continue
        tsz, tfmt, tcont = struct.unpack_from("<HBB", data, ptr)
        name = ATOM_DATA_NAMES[i] if i < len(ATOM_DATA_NAMES) else f"Data_{i}"
        data_tables[i] = {
            "index": i,
            "name": name,
            "offset": ptr,
            "size": tsz,
            "format_rev": tfmt,
            "content_rev": tcont,
        }

    fw_info = _parse_firmware_info(data, data_tables[4]["offset"]) if 4 in data_tables else None
    gpio_i2c = _parse_gpio_i2c_info(data, data_tables[10]["offset"]) if 10 in data_tables else None
    obj_hdr = _parse_object_header(data, data_tables[22]["offset"]) if 22 in data_tables else None

    boot_msg_off = _u16(data, ah + 0x10)
    boot_msg = ""
    if boot_msg_off < len(data):
        end = data.find(b"\x00", boot_msg_off, min(boot_msg_off + 160, len(data)))
        boot_msg = data[boot_msg_off : (end if end != -1 else boot_msg_off + 80)].decode("latin1", "replace").strip()

    return {
        "option_rom_chain": chain,
        "atom_header_offset": ah,
        "atom_header_size": asz,
        "atom_format_rev": afmt,
        "atom_content_rev": acont,
        "subsystem_vendor_id": f"0x{sub_vid:04x}",
        "subsystem_id": f"0x{sub_did:04x}",
        "boot_message": boot_msg,
        "master_command_table_offset": mct_off,
        "master_command_slots": (mct_sz - 4) // 2,
        "master_command_populated": len(cmd_tables),
        "master_data_table_offset": mdt_off,
        "master_data_slots": (mdt_sz - 4) // 2,
        "master_data_populated": len(data_tables),
        "command_tables": cmd_tables,
        "command_by_name": cmd_by_name,
        "data_tables": data_tables,
        "firmware_info": fw_info,
        "gpio_i2c_info": gpio_i2c,
        "object_header": obj_hdr,
    }


@dataclasses.dataclass
class AtomTraceEvent:
    kind: str  # "reg_write", "reg_read", "pci_write", "pci_read", "delay_ms", "delay_us", "call", "ret", "note"
    addr: int = 0
    val: int = 0
    extra: str = ""


class AtomVM:
    """
    Pure-Python Big-Endian-safe AMD/ATI AtomBIOS bytecode disassembler & interpreter.
    Supports live MMIO callbacks OR dry-run simulation recording every register write,
    read, PCI config operation, and delay for transpilation to Forth or OFC-Link UDP.
    """

    def __init__(
        self,
        rom_bytes: bytes,
        parsed_rom: Optional[Dict[str, Any]] = None,
        mmio_read: Optional[Callable[[int], int]] = None,
        mmio_write: Optional[Callable[[int, int], None]] = None,
        pci_read: Optional[Callable[[int], int]] = None,
        pci_write: Optional[Callable[[int, int], None]] = None,
        max_steps: int = 25000,
    ) -> None:
        self.rom = rom_bytes
        self.parsed = parsed_rom or parse_atombios_rom(rom_bytes)
        self.mmio_read = mmio_read
        self.mmio_write = mmio_write
        self.pci_read = pci_read
        self.pci_write = pci_write
        self.max_steps = max_steps
        self.sim_regs: Dict[int, int] = {}
        self.sim_pci: Dict[int, int] = {}
        self.sim_pll: Dict[int, int] = {}
        self.sim_mc: Dict[int, int] = {}
        self.sim_fb: Dict[int, int] = {}
        self.fb_base: int = 0
        self.reg_block: int = 0
        self.data_block: int = 0
        self.io_mode: str = "ATI"  # "ATI", "PCI", "SYSIO"
        self.io_attr: int = 0
        self.cmp_eq: bool = False
        self.cmp_lt: bool = False
        self.cmp_gt: bool = False
        self.saved_regs: List[Tuple[int, int]] = []
        self.trace: List[AtomTraceEvent] = []
        self.steps: int = 0
        self.div_rem: int = 0
        self.ws_special: Dict[int, int] = {i: 0 for i in range(0x40, 0x49)}
        # Default dry-run poll-bypass prevents infinite waits when no physical GPU is attached;
        # disabled automatically when live `mmio_read` callbacks are supplied.
        self.sim_poll_limit: Optional[int] = None if mmio_read is not None else 32

    def _read_arg_raw(self, buf: bytes, p: int, arg_type: int, align: int, is_shift_imm: bool = False) -> Tuple[int, int]:
        if arg_type == 0:  # REG
            return _u16(buf, p), p + 2
        if arg_type in (1, 2, 3, 6, 7):  # PS, WS, FB, PLL, MC
            return buf[p], p + 1
        if arg_type == 4:  # ID (2-byte data-block offset)
            return _u16(buf, p), p + 2
        # IMM
        if is_shift_imm:
            return buf[p], p + 1
        nb = ATOM_ALIGN_BYTES.get(align, 1)
        if nb == 4:
            return _u32(buf, p), p + 4
        if nb == 2:
            return _u16(buf, p), p + 2
        return buf[p], p + 1

    def disassemble_table(self, table_index: int) -> Dict[str, Any]:
        """Disassemble a MasterCommandTable entry until EOT (`0x5B`), reporting unknown opcodes."""
        ct = self.parsed["command_tables"][table_index]
        start = ct["offset"]
        end = min(start + ct["size"], len(self.rom))
        buf = self.rom[start:end]
        p = 6
        insns: List[Dict[str, Any]] = []
        unknowns: List[Dict[str, Any]] = []
        hit_eot = False
        while p < len(buf):
            op = buf[p]
            if op not in ATOM_OP_TABLE:
                unknowns.append({"offset": p, "opcode": f"0x{op:02x}", "bytes": buf[p : p + 8].hex()})
                break
            mnemonic, kind, _ = ATOM_OP_TABLE[op]
            ip = p
            detail = ""
            p += 1
            if kind == "eot":
                insns.append({"off": ip, "op": f"0x{op:02x}", "mnemonic": mnemonic, "detail": ""})
                hit_eot = True
                break
            elif kind == "none":
                pass
            elif kind == "u8":
                detail = f"0x{buf[p]:02x}"
                p += 1
            elif kind == "u16":
                detail = f"0x{_u16(buf, p):04x}"
                p += 2
            elif kind == "src1":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                val, p = self._read_arg_raw(buf, p, st, sa)
                detail = f"{ATOM_ARG_NAMES[st]}[0x{val:x}]"
            elif kind == "clear":
                attr = buf[p]
                p += 1
                dt = ATOM_OP_TABLE[op][2]
                if dt == 0:
                    dst = _u16(buf, p)
                    p += 2
                else:
                    dst = buf[p]
                    p += 1
                detail = f"dst=0x{dst:x} attr=0x{attr:02x}"
            elif kind == "alu":
                attr = buf[p]
                p += 1
                dt = ATOM_OP_TABLE[op][2]
                st, sa = attr & 7, (attr >> 3) & 7
                if dt == 0:
                    dst = _u16(buf, p)
                    p += 2
                else:
                    dst = buf[p]
                    p += 1
                is_sh = 0x13 <= op <= 0x1E and st == 5
                src, p = self._read_arg_raw(buf, p, st, sa, is_shift_imm=is_sh)
                detail = f"attr=0x{attr:02x} dst=0x{dst:x} src={ATOM_ARG_NAMES[st]}(0x{src:x})"
            elif kind == "mask":
                attr = buf[p]
                p += 1
                dt = ATOM_OP_TABLE[op][2]
                st, sa = attr & 7, (attr >> 3) & 7
                if dt == 0:
                    dst = _u16(buf, p)
                    p += 2
                else:
                    dst = buf[p]
                    p += 1
                and_m, p = self._read_arg_raw(buf, p, 5, sa)
                or_v, p = self._read_arg_raw(buf, p, st, sa)
                detail = f"dst=0x{dst:x} &=0x{and_m:x} |={ATOM_ARG_NAMES[st]}(0x{or_v:x})"
            elif kind == "switch":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                val, p = self._read_arg_raw(buf, p, st, sa)
                csz = ATOM_ALIGN_BYTES.get(sa, 1)
                cases = []
                while p < len(buf):
                    tag = buf[p]
                    if tag == 0x63:  # 'c'
                        cv = int.from_bytes(buf[p + 1 : p + 1 + csz], "little")
                        tgt = _u16(buf, p + 1 + csz)
                        cases.append(f"0x{cv:x}->0x{tgt:x}")
                        p += 1 + csz + 2
                    elif tag == 0x5A:  # 'Z'
                        p += 1
                        break
                    else:
                        unknowns.append({"offset": p, "opcode": f"BAD_SWITCH_0x{tag:02x}", "bytes": buf[p : p + 8].hex()})
                        break
                detail = f"{ATOM_ARG_NAMES[st]}[0x{val:x}] cases=[{', '.join(cases[:6])}{'...' if len(cases) > 6 else ''}]"
            insns.append({"off": ip, "op": f"0x{op:02x}", "mnemonic": mnemonic, "detail": detail})
            if unknowns:
                break
        return {
            "index": table_index,
            "name": ct["name"],
            "offset": start,
            "size": ct["size"],
            "insn_count": len(insns),
            "hit_eot": hit_eot,
            "unknowns": unknowns,
            "insns": insns,
        }

    def disassemble_all_command_tables(self) -> Dict[str, Any]:
        tables = []
        unknown_total = 0
        eot_ok = 0
        for idx in sorted(self.parsed["command_tables"].keys()):
            d = self.disassemble_table(idx)
            tables.append({k: v for k, v in d.items() if k != "insns"})
            unknown_total += len(d["unknowns"])
            if d["hit_eot"] and not d["unknowns"]:
                eot_ok += 1
        return {
            "total_populated": len(tables),
            "eot_ok": eot_ok,
            "unknown_total": unknown_total,
            "tables": tables,
        }

    def _hw_read_reg(self, reg_idx: int) -> int:
        byte_addr = (reg_idx + self.reg_block) * 4
        if self.io_mode == "PCI":
            val = self.pci_read(reg_idx) if self.pci_read else self.sim_pci.get(reg_idx, 0)
            self.trace.append(AtomTraceEvent("pci_read", reg_idx, val & 0xFFFFFFFF))
            return val & 0xFFFFFFFF
        if self.mmio_read:
            val = self.mmio_read(byte_addr) & 0xFFFFFFFF
        else:
            val = self.sim_regs.get(byte_addr, 0) & 0xFFFFFFFF
        self.trace.append(AtomTraceEvent("reg_read", byte_addr, val))
        return val

    def _hw_write_reg(self, reg_idx: int, val: int) -> None:
        val &= 0xFFFFFFFF
        byte_addr = (reg_idx + self.reg_block) * 4
        if self.io_mode == "PCI":
            self.sim_pci[reg_idx] = val
            if self.pci_write:
                self.pci_write(reg_idx, val)
            self.trace.append(AtomTraceEvent("pci_write", reg_idx, val))
            return
        self.sim_regs[byte_addr] = val
        if self.mmio_write:
            self.mmio_write(byte_addr, val)
        self.trace.append(AtomTraceEvent("reg_write", byte_addr, val))

    def _get_val(self, arg_type: int, idx_or_imm: int, align: int, ps: List[int], ws: List[int], tbl_start: int) -> int:
        mask = ATOM_ALIGN_MASKS.get(align, 0xFFFFFFFF)
        shift = ATOM_ALIGN_SHIFTS.get(align, 0)
        if arg_type == 5:  # IMM
            return idx_or_imm & mask
        if arg_type == 0:  # REG
            raw = self._hw_read_reg(idx_or_imm)
        elif arg_type == 1:  # PS
            raw = ps[idx_or_imm] if idx_or_imm < len(ps) else 0
        elif arg_type == 2:  # WS
            if idx_or_imm == 0x40:
                raw = self.div_rem
            elif 0x41 <= idx_or_imm <= 0x48:
                raw = self.ws_special.get(idx_or_imm, 0)
            elif idx_or_imm < len(ws):
                raw = ws[idx_or_imm]
            else:
                raw = 0
        elif arg_type == 3:  # FB
            raw = self.sim_fb.get(self.fb_base + idx_or_imm * 4, 0)
        elif arg_type == 4:  # ID (data block pointer + WS_DATAPTR 0x42)
            if self.data_block == 0xFF:
                base = tbl_start
            else:
                dt = self.parsed["data_tables"].get(self.data_block)
                base = dt["offset"] if dt else 0
            off = base + self.ws_special.get(0x42, 0) + idx_or_imm
            raw = _u32(self.rom, off) if 0 <= off and off + 4 <= len(self.rom) else 0
        elif arg_type == 6:  # PLL
            raw = self.sim_pll.get(idx_or_imm, 0)
        elif arg_type == 7:  # MC
            raw = self.sim_mc.get(idx_or_imm, 0)
        else:
            raw = 0
        return (raw >> shift) & mask

    def _set_val(self, arg_type: int, idx: int, val: int, attr: int, ps: List[int], ws: List[int]) -> None:
        sa = (attr >> 3) & 7
        da = (attr >> 6) & 3
        mask = ATOM_ALIGN_MASKS.get(sa, 0xFFFFFFFF)
        shift = ATOM_DST_DEF_SHIFT.get(sa, 0) if sa in (0, 1, 2, 3) else ATOM_DST_ALIGN_SHIFT[da]
        wmask = (mask << shift) & 0xFFFFFFFF
        wval = (val << shift) & wmask

        def merge(old: int) -> int:
            return (old & (~wmask & 0xFFFFFFFF)) | wval

        if arg_type == 0:  # REG
            old = self._hw_read_reg(idx) if wmask != 0xFFFFFFFF else 0
            self._hw_write_reg(idx, merge(old))
        elif arg_type == 1:  # PS
            if idx < len(ps):
                ps[idx] = merge(ps[idx])
        elif arg_type == 2:  # WS
            if idx == 0x40:
                self.div_rem = merge(self.div_rem)
            elif 0x41 <= idx <= 0x48:
                self.ws_special[idx] = merge(self.ws_special.get(idx, 0))
            elif idx < len(ws):
                ws[idx] = merge(ws[idx])
        elif arg_type == 3:  # FB
            k = self.fb_base + idx * 4
            self.sim_fb[k] = merge(self.sim_fb.get(k, 0))
        elif arg_type == 6:  # PLL
            self.sim_pll[idx] = merge(self.sim_pll.get(idx, 0))
        elif arg_type == 7:  # MC
            self.sim_mc[idx] = merge(self.sim_mc.get(idx, 0))

    def execute_table(self, table_index: int, params: Optional[List[int]] = None, depth: int = 0) -> Dict[str, Any]:
        """Execute an AtomBIOS command table with cycle guard and full MMIO trace."""
        if depth > 8:
            return {"ok": False, "reason": "max_recursion_depth", "table": table_index}
        ct = self.parsed["command_tables"].get(table_index)
        if not ct:
            return {"ok": False, "reason": "table_absent", "table": table_index}
        self.trace.append(AtomTraceEvent("call", table_index, depth, ct["name"]))
        start = ct["offset"]
        buf = self.rom[start : min(start + ct["size"], len(self.rom))]
        ps = [0] * max(16, (ct["ps_bytes"] // 4) + 8)
        ws = [0] * max(80, (ct["ws_bytes"] // 4) + 80)
        if params:
            for i, v in enumerate(params):
                if i < len(ps):
                    ps[i] = v & 0xFFFFFFFF
        saved_db = self.data_block
        saved_rb = self.reg_block
        saved_dp = self.ws_special.get(0x42, 0)
        caller_ps_dwords = max(1, ct["ps_bytes"] // 4) if ct["ps_bytes"] else 0
        p = 6
        status = "ran_off_end"
        back_edge_hits: Dict[int, int] = {}
        while p < len(buf):
            if self.steps >= self.max_steps:
                status = "step_limit"
                break
            self.steps += 1
            op = buf[p]
            if op not in ATOM_OP_TABLE:
                status = f"unknown_op_0x{op:02x}"
                break
            mnemonic, kind, dt = ATOM_OP_TABLE[op]
            p += 1
            if kind == "eot":
                status = "EOT"
                break
            elif kind == "none":
                if op == 0x38:
                    self.io_mode = "PCI"
                elif op == 0x39:
                    self.io_mode = "SYSIO"
                elif op == 0x64:
                    self.saved_regs.append((self.reg_block, self.data_block))
                elif op == 0x65 and self.saved_regs:
                    self.reg_block, self.data_block = self.saved_regs.pop()
            elif kind == "u8":
                arg = buf[p]
                p += 1
                if op == 0x50:
                    self.trace.append(AtomTraceEvent("delay_ms", arg, 0))
                elif op == 0x51:
                    self.trace.append(AtomTraceEvent("delay_us", arg, 0))
                elif op == 0x52:
                    # AtomBIOS CALL_TABLE shares PS starting after caller's parameter frame
                    sub_params = ps[caller_ps_dwords:] if caller_ps_dwords < len(ps) else ps
                    sub_res = self.execute_table(arg, params=sub_params, depth=depth + 1)
                    if sub_res.get("status") == "step_limit":
                        status = "step_limit"
                        break
                elif op == 0x66:
                    self.data_block = arg
                    self.ws_special[0x42] = 0
                elif op == 0x62:
                    self.trace.append(AtomTraceEvent("note", arg, 0, f"POST_CARD 0x{arg:02x}"))
            elif kind == "u16":
                arg = _u16(buf, p)
                p += 2
                if op == 0x37:
                    self.io_mode = "ATI"
                    self.io_attr = arg
                elif op == 0x3A:
                    self.reg_block = arg
                elif op in (0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49):
                    take = (
                        op == 0x43
                        or (op == 0x44 and self.cmp_eq)
                        or (op == 0x45 and self.cmp_lt)
                        or (op == 0x46 and self.cmp_gt)
                        or (op == 0x47 and (self.cmp_lt or self.cmp_eq))
                        or (op == 0x48 and (self.cmp_gt or self.cmp_eq))
                        or (op == 0x49 and not self.cmp_eq)
                    )
                    if take:
                        if arg < p and self.sim_poll_limit is not None:
                            cnt = back_edge_hits.get(arg, 0) + 1
                            back_edge_hits[arg] = cnt
                            if cnt > self.sim_poll_limit:
                                self.trace.append(AtomTraceEvent("note", arg, cnt, f"sim_poll_bypass in {ct['name']}"))
                                continue
                        p = arg
            elif kind == "src1":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                sraw, p = self._read_arg_raw(buf, p, st, sa)
                if op == 0x3B:
                    self.fb_base = self._get_val(st, sraw, sa, ps, ws, start)
            elif kind == "clear":
                attr = buf[p]
                p += 1
                dst = _u16(buf, p) if dt == 0 else buf[p]
                p += 2 if dt == 0 else 1
                self._set_val(dt, dst, 0, attr, ps, ws)
            elif kind == "mask":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                dst = _u16(buf, p) if dt == 0 else buf[p]
                p += 2 if dt == 0 else 1
                and_raw, p = self._read_arg_raw(buf, p, 5, sa)
                or_raw, p = self._read_arg_raw(buf, p, st, sa)
                old = self._get_val(dt, dst, sa, ps, ws, start)
                orv = self._get_val(st, or_raw, sa, ps, ws, start)
                self._set_val(dt, dst, (old & and_raw) | orv, attr, ps, ws)
            elif kind == "switch":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                sraw, p = self._read_arg_raw(buf, p, st, sa)
                val = self._get_val(st, sraw, sa, ps, ws, start)
                csz = ATOM_ALIGN_BYTES.get(sa, 1)
                matched = None
                while p < len(buf):
                    tag = buf[p]
                    if tag == 0x63:
                        cv = int.from_bytes(buf[p + 1 : p + 1 + csz], "little")
                        tgt = _u16(buf, p + 1 + csz)
                        if cv == val and matched is None:
                            matched = tgt
                        p += 1 + csz + 2
                    elif tag == 0x5A:
                        p += 1
                        break
                    else:
                        break
                if matched is not None:
                    p = matched
            elif kind == "alu":
                attr = buf[p]
                p += 1
                st, sa = attr & 7, (attr >> 3) & 7
                dst = _u16(buf, p) if dt == 0 else buf[p]
                p += 2 if dt == 0 else 1
                is_sh = 0x13 <= op <= 0x1E and st == 5
                sraw, p = self._read_arg_raw(buf, p, st, sa, is_shift_imm=is_sh)
                sv = self._get_val(st, sraw, sa, ps, ws, start)
                verb = mnemonic.split("_")[0]
                if verb == "MOVE":
                    self._set_val(dt, dst, sv, attr, ps, ws)
                elif verb == "COMPARE":
                    dv = self._get_val(dt, dst, sa, ps, ws, start)
                    self.cmp_eq = dv == sv
                    self.cmp_lt = dv < sv
                    self.cmp_gt = dv > sv
                elif verb == "TEST":
                    dv = self._get_val(dt, dst, sa, ps, ws, start)
                    self.cmp_eq = (dv & sv) == 0
                    self.cmp_lt = False
                    self.cmp_gt = not self.cmp_eq
                else:
                    dv = self._get_val(dt, dst, sa, ps, ws, start)
                    res = dv
                    if verb == "AND":
                        res = dv & sv
                    elif verb == "OR":
                        res = dv | sv
                    elif verb == "XOR":
                        res = dv ^ sv
                    elif verb == "SHL":
                        res = (dv << (sv & 31)) & 0xFFFFFFFF
                    elif verb == "SHR":
                        res = (dv >> (sv & 31)) & 0xFFFFFFFF
                    elif verb == "ADD":
                        res = (dv + sv) & 0xFFFFFFFF
                    elif verb == "SUB":
                        res = (dv - sv) & 0xFFFFFFFF
                    elif verb == "MUL":
                        res = (dv * sv) & 0xFFFFFFFF
                    elif verb == "DIV":
                        if sv != 0:
                            res = (dv // sv) & 0xFFFFFFFF
                            self.div_rem = dv % sv
                        else:
                            res = 0
                    self._set_val(dt, dst, res, attr, ps, ws)
        self.data_block = saved_db
        self.reg_block = saved_rb
        self.ws_special[0x42] = saved_dp
        self.trace.append(AtomTraceEvent("ret", table_index, 0, status))
        return {
            "ok": status == "EOT",
            "status": status,
            "table": ct["name"],
            "steps": self.steps,
            "reg_writes": sum(1 for e in self.trace if e.kind == "reg_write"),
            "reg_reads": sum(1 for e in self.trace if e.kind == "reg_read"),
            "pci_ops": sum(1 for e in self.trace if e.kind.startswith("pci_")),
            "delays": sum(1 for e in self.trace if e.kind.startswith("delay_")),
        }


def transpile_atom_trace_to_forth(
    trace: List[AtomTraceEvent],
    bar0_phys: int = DEFAULT_MMIO_BASE,
    mmio_va: int = TEMP_MMIO_VA,
    max_writes: int = 128,
) -> List[str]:
    """Transpile an AtomVM MMIO trace into compact PowerPC Open Firmware Forth (`4c!-le`)."""
    lines = [
        f"hex {bar0_phys:x} {mmio_va:x} 100000 28 do-map",
    ]
    count = 0
    for ev in trace:
        if ev.kind == "reg_write" and count < max_writes:
            lines.append(f"{ev.val:x} {mmio_va + ev.addr:x} 4c!-le")
            count += 1
        elif ev.kind == "delay_ms":
            lines.append(f"{max(1, ev.addr):x} ms")
        elif ev.kind == "delay_us":
            lines.append(f"{max(1, ev.addr):x} us")
    lines.append(f"{mmio_va:x} 100000 do-unmap")
    return _check_lines(lines)


def transpile_atom_trace_to_ofc_link(
    trace: List[AtomTraceEvent],
    bar0_phys: int = DEFAULT_MMIO_BASE,
    max_writes: int = 128,
) -> List[Dict[str, Any]]:
    """Transpile an AtomVM MMIO trace into structured OFC-Link UDP write/delay commands."""
    cmds: List[Dict[str, Any]] = []
    writes = 0
    for ev in trace:
        if ev.kind == "reg_write" and writes < max_writes:
            cmds.append({"op": "mmio_w32_le", "phys": f"0x{bar0_phys + ev.addr:08x}", "val": f"0x{ev.val:08x}"})
            writes += 1
        elif ev.kind == "delay_ms":
            cmds.append({"op": "delay_ms", "ms": ev.addr})
        elif ev.kind == "delay_us":
            cmds.append({"op": "delay_us", "us": ev.addr})
    return cmds


# ---------------------------------------------------------------------------
# Component D — VESA DDC/EDID Parser, Tier-A/B Classifier, `fb8-install` & `IOBootNDRV`
# ---------------------------------------------------------------------------
def parse_edid(data: bytes) -> Dict[str, Any]:
    """Parse a 128-byte (or 256-byte CTA-861) VESA EDID block."""
    if len(data) < 128:
        raise ValueError(f"EDID too short ({len(data)} B < 128 B)")
    if data[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        raise ValueError("Invalid EDID header magic")
    csum = sum(data[:128]) & 0xFF
    mfg_raw = struct.unpack_from(">H", data, 8)[0]
    mfg = "".join(
        chr(ord("A") - 1 + ((mfg_raw >> shift) & 0x1F))
        for shift in (10, 5, 0)
    )
    prod_id = struct.unpack_from("<H", data, 10)[0]
    serial_num = struct.unpack_from("<I", data, 12)[0]
    week, year_off = data[16], data[17]
    edid_ver, edid_rev = data[18], data[19]
    monitor_name = ""
    serial_str = ""
    dtd1: Optional[Dict[str, Any]] = None
    for slot in range(4):
        base = 54 + slot * 18
        block = data[base : base + 18]
        pclk_10khz = struct.unpack_from("<H", block, 0)[0]
        if pclk_10khz == 0:
            tag = block[3]
            text = block[5:18].decode("latin1", "replace").strip("\x00\n\r ")
            if tag == 0xFC:
                monitor_name = text
            elif tag == 0xFF:
                serial_str = text
        elif dtd1 is None:
            ha = block[2] | ((block[4] & 0xF0) << 4)
            hb = block[3] | ((block[4] & 0x0F) << 8)
            va = block[5] | ((block[7] & 0xF0) << 4)
            vb = block[6] | ((block[7] & 0x0F) << 8)
            hfp = block[8] | ((block[11] & 0xC0) << 2)
            hs = block[9] | ((block[11] & 0x30) << 4)
            vfp = ((block[10] >> 4) & 0x0F) | ((block[11] & 0x0C) << 2)
            vs = (block[10] & 0x0F) | ((block[11] & 0x03) << 4)
            flags = block[17]
            pclk_khz = pclk_10khz * 10
            ht = ha + hb
            vt = va + vb
            refresh_hz = round((pclk_khz * 1000.0) / (ht * vt), 2) if (ht and vt) else 0.0
            dtd1 = {
                "pixel_clock_khz": pclk_khz,
                "h_active": ha,
                "h_blank": hb,
                "h_fp": hfp,
                "h_sync": hs,
                "v_active": va,
                "v_blank": vb,
                "v_fp": vfp,
                "v_sync": vs,
                "h_sync_pos": int(bool(flags & 0x02)),
                "v_sync_pos": int(bool(flags & 0x04)),
                "refresh_hz": refresh_hz,
            }
    return {
        "total_bytes": len(data),
        "extensions": data[126],
        "checksum_mod256": csum,
        "checksum_ok": csum == 0,
        "manufacturer": mfg,
        "product_id": f"0x{prod_id:04x}",
        "serial_number": serial_num,
        "serial_string": serial_str,
        "monitor_name": monitor_name,
        "manufacture_week": week,
        "manufacture_year": 1990 + year_off,
        "edid_version": f"{edid_ver}.{edid_rev}",
        "preferred_timing": dtd1,
    }


def classify_gpu_pci_id(vid: int, did: int) -> Dict[str, Any]:
    """
    Classify any PCIe GPU `(vid, did)` against exact live Mac OS X 10.5.8 PowerPC kexts.
    Enforces the wildcard rule: `GeForcePPC.kext` matches ALL `0x10DE`, while ZERO
    `ATIRadeon*.kext` drivers use a `0x1002` wildcard.
    """
    if vid == 0x1002:
        if did in ATIRADEON_R100_PPC_DIDS:
            return {
                "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
                "tier": "TIER_A_NATIVE_PPC_3D",
                "matched_kext": "ATIRadeon.kext (ppc+i386)",
                "ndrv_support": "Native FCode / ATIRNDRV",
                "mask_vendor_id": None,
                "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
                "notes": "Native PowerPC R100/RV100 Quartz Extreme 3D acceleration.",
            }
        if did in ATIRADEON8500_R200_PPC_DIDS:
            return {
                "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
                "tier": "TIER_A_NATIVE_PPC_3D",
                "matched_kext": "ATIRadeon8500.kext (ppc+i386)",
                "ndrv_support": "Native FCode / ATIRNDRV",
                "mask_vendor_id": None,
                "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
                "notes": "Native PowerPC R200/RV250/RV280 Quartz Extreme 3D acceleration.",
            }
        if did in ATIRADEON9700_PPC_DIDS:
            return {
                "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
                "tier": "TIER_A_NATIVE_PPC_3D",
                "matched_kext": "ATIRadeon9700.kext (ppc+i386)",
                "ndrv_support": "Native FCode / ATIRNDRV",
                "mask_vendor_id": None,
                "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
                "notes": "Native PowerPC R300/R4xx Quartz Extreme 3D acceleration.",
            }
        if did in ATIRADEONX1000_PPC_DIDS:
            return {
                "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
                "tier": "TIER_A_NATIVE_PPC_3D",
                "matched_kext": "ATIRadeonX1000.kext (ppc+i386)",
                "ndrv_support": "ATIRNDRV/ATY_Prionace (ppc+i386) or IOBootNDRV",
                "mask_vendor_id": None,
                "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
                "notes": "Native PowerPC R5xx AtomBIOS Quartz Extreme 3D acceleration!",
            }
        if did in ATIRADEONX2000_I386_ONLY_DIDS:
            return {
                "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
                "tier": "TIER_B_IOBOOTNDRV_LINEAR",
                "matched_kext": "NONE on PPC (ATIRadeonX2000.kext is i386-only!)",
                "ndrv_support": "IOBootNDRV linear scanout (AtomVM POST)",
                "mask_vendor_id": None,
                "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
                "notes": "No 0x1002 wildcard on OS X 10.5.8 PPC; leave vendor-id unmasked.",
            }
        return {
            "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "ATI/AMD",
            "tier": "TIER_B_IOBOOTNDRV_LINEAR",
            "matched_kext": "NONE on PPC",
            "ndrv_support": "IOBootNDRV linear scanout (AtomVM POST)",
            "mask_vendor_id": None,
            "rom_rip_paths": ["PCI_0x30", "ATI_ROM_INDEX_DATA"],
            "notes": "Arbitrary AMD/ATI AtomBIOS GPU (HD 5000..RX/RDNA); vendor-id stays 0x1002.",
        }
    if vid == 0x10DE:
        for base, mask in NVDANV40_PPC_MASKS:
            if (did & mask) == base:
                return {
                    "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "NVIDIA",
                    "tier": "TIER_A_NATIVE_PPC_3D",
                    "matched_kext": "GeForcePPC.kext + NVDANV40HalPPC.kext (ppc)",
                    "ndrv_support": "NVDAResmanPPC + NVDA,BMP",
                    "mask_vendor_id": None,
                    "rom_rip_paths": ["PCI_0x30", "NVIDIA_NV_PROM"],
                    "notes": "Native PowerPC NV4x/G7x Quartz Extreme 3D acceleration.",
                }
        tesla_hit = any((did & mask) == base for base, mask in NVDANV50_I386_MASKS)
        return {
            "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "NVIDIA",
            "tier": "TIER_B_IOBOOTNDRV_LINEAR",
            "matched_kext": (
                "NONE on PPC (NVDANV50Hal.kext is i386-only!)"
                if tesla_hit
                else "NONE on PPC (newer than NV4x/G7x)"
            ),
            "ndrv_support": "IOBootNDRV linear scanout (BIT/INIT POST)",
            "mask_vendor_id": "0x10df",
            "rom_rip_paths": ["PCI_0x30", "NVIDIA_NV_PROM"],
            "notes": "MANDATORY: Mask vendor-id 0x10DE -> 0x10DF to block GeForcePPC.kext wildcard (0x000010de&0x0000ffff).",
        }
    return {
        "vid": f"0x{vid:04x}", "did": f"0x{did:04x}", "vendor": "OTHER",
        "tier": "TIER_B_IOBOOTNDRV_LINEAR",
        "matched_kext": "NONE on PPC",
        "ndrv_support": "IOBootNDRV linear scanout",
        "mask_vendor_id": None,
        "rom_rip_paths": ["PCI_0x30"],
        "notes": "Generic PCIe display controller via PCI Expansion ROM BAR 0x30.",
    }


def build_of_fb8_driver_lines(
    fb_phys: int,
    width: int = 1024,
    height: int = 768,
    depth: int = 8,
    linebytes: Optional[int] = None,
    fb_va: int = TEMP_FB_VA,
    draw_pattern: bool = True,
) -> List[str]:
    """
    Emit complete Open Firmware display package installing `fb8-install` (`is-install`/`is-remove`)
    over any pre-initialized linear scanout buffer, with optional SMPTE color-bar test pattern.
    """
    if linebytes is None:
        linebytes = width * (depth // 8)
    size = linebytes * height
    bar_w = linebytes // 8
    lines = [
        f"hex {fb_phys:x} value _fbp {fb_va:x} value _fbv {size:x} value _fbs",
        f'{width:x} value _fbw {height:x} value _fbh {depth:x} value _fbd {linebytes:x} value _fbl',
        ": _ofc-fb-map _fbp _fbv _fbs 28 do-map ;",
        ": _ofc-fb-open _ofc-fb-map _fbv _fbw _fbh _fbl fb8-install ;",
        ": _ofc-fb-close _fbv _fbs do-unmap ;",
        "['] _ofc-fb-open is-install",
        "['] _ofc-fb-close is-remove",
    ]
    if draw_pattern:
        lines.extend([
            ": _ofc-bars _ofc-fb-map",
            f"_fbv {bar_w:x} 0 fill _fbv {bar_w:x} + {bar_w:x} 5 fill",
            f"_fbv {2 * bar_w:x} + {bar_w:x} 35 fill _fbv {3 * bar_w:x} + {bar_w:x} 20 fill",
            f"_fbv {4 * bar_w:x} + {bar_w:x} 15 fill _fbv {5 * bar_w:x} + {bar_w:x} d8 fill",
            f"_fbv {6 * bar_w:x} + {bar_w:x} f5 fill _fbv {7 * bar_w:x} + {bar_w:x} ff fill",
            "_fbh 1 do _fbv _fbv i _fbl * + _fbl move loop",
            f"4f464346 _fbv 4c!-be 42310000 _fbv 4 + 4c!-be _fbw _fbv 8 + 4c!-be _fbh _fbv c + 4c!-be",
            "_ofc-fb-close ;",
        ])
    return _check_lines(lines)


def build_osx_dt_node_lines(
    vid: int,
    did: int,
    fb_phys: int,
    width: int = 1024,
    height: int = 768,
    depth: int = 32,
    linebytes: Optional[int] = None,
    vram_size: int = 0x01000000,
    node_name: str = "OFC,Display",
    primary_boot: bool = False,
    parent_path: str = "/",
    vbios_prop_hint: bool = False,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Emit Mac OS X 10.5.8 Device Tree node properties:
      - Tier A (`ATIRadeon9700`, `ATIRadeonX1000`, `GeForcePPC NV4x/G7x`): preserves native
        VID:DID for full Quartz Extreme 3D kext binding (`ATY,bin_image` / `NVDA,BMP`).
      - Tier B (arbitrary AMD/ATI or newer NVIDIA): emits hardware-proven `IOBootNDRV`
        contract (`address`, `linebytes`, `width`, `height`, `depth`, `display-type="LCD"`,
        `AAPL,vram-memory`, `VRAM,memsize`, optional `AAPL,boot-display`), masking `0x10DE`
        -> `0x10DF` ONLY for unsupported NVIDIA IDs.
    """
    if linebytes is None:
        linebytes = width * (depth // 8)
    assert (fb_phys & 1) == 0 and (fb_phys & 0xFFFF) == 0, "fb_phys must be even & 64KB-aligned for IOBootNDRV"
    cls = classify_gpu_pci_id(vid, did)
    props: Dict[str, Any] = {
        "tier": cls["tier"],
        "matched_kext": cls["matched_kext"],
        "vendor_id_out": cls["mask_vendor_id"] or f"0x{vid:04x}",
        "device_id": f"0x{did:04x}",
        "display-type": "LCD",
        "address": f"0x{fb_phys:08x}",
        "linebytes": linebytes,
        "width": width,
        "height": height,
        "depth": depth,
        "AAPL,vram-memory": [f"0x{fb_phys:08x}", f"0x{vram_size:08x}"],
        "VRAM,memsize": f"0x{vram_size:08x}",
        "AAPL,boot-display": bool(primary_boot),
    }
    lines = [
        f'hex : _ofc-dt " {parent_path}" find-device new-device " {node_name}" device-name',
        '" display" device-type',
        f'0 encode-int {fb_phys:x} encode-int+ {vram_size:x} encode-int+ " reg" property',
        '" LCD" encode-string " display-type" property',
        '" display" encode-string " OFC,UniversalFB" encode-string encode+ " compatible" property',
        f'{width:x} encode-int " width" property {height:x} encode-int " height" property',
        f'{depth:x} encode-int " depth" property {linebytes:x} encode-int " linebytes" property',
        f'{fb_phys:x} encode-int " address" property',
        f'{fb_phys:x} encode-int {vram_size:x} encode-int+ " AAPL,vram-memory" property',
        f'{vram_size:x} encode-int " VRAM,memsize" property',
    ]
    if primary_boot:
        lines.append('0 encode-int " AAPL,boot-display" property')
    if cls["tier"] == "TIER_A_NATIVE_PPC_3D" and vbios_prop_hint:
        prop_name = "ATY,bin_image" if vid == 0x1002 else "NVDA,BMP"
        props["vbios_property"] = prop_name
    if cls["mask_vendor_id"]:
        # Explicit vendor-id override to block GeForcePPC.kext wildcard
        lines.append(f'{int(cls["mask_vendor_id"], 16):x} encode-int " vendor-id" property')
    lines.append('finish-device device-end ;')
    return props, _check_lines(lines)


# ---------------------------------------------------------------------------
# Live Probe & Rip Orchestrator (Strictly No Fan Changes Unless Opt-In)
# ---------------------------------------------------------------------------
def live_probe_and_rip(args: argparse.Namespace) -> int:
    if args.boost_fans:
        print("[WARN] Explicit --boost-fans requested; using safe persistent _smi helper.")
        with g96.OFCTransport(ip=args.ip, port=args.port, mc_url=args.mc_url) as tr:
            g96.boost_fans_and_read_thermals(tr, pcie_rpm=args.pcie_fan_rpm)
    else:
        print("[INFO] Leaving SMU cooling fans untouched (default safe policy).")
    with g96.OFCTransport(ip=args.ip, port=args.port, mc_url=args.mc_url) as tr:
        scan_lines = build_universal_slot_scan_lines()
        for ln in scan_lines:
            resp = tr.send_line(ln)
            print("  >", ln, "=>", resp)
    return 0


# ---------------------------------------------------------------------------
# Kext Inventory Auditor (ATI + NVIDIA + IONDRV on Mac OS X 10.5.8)
# ---------------------------------------------------------------------------
def build_full_kext_summary() -> Dict[str, Any]:
    """Audit all extracted 10.5.8 ATI + NVIDIA + IONDRV kexts for JSON dossier export."""
    def cpu_name(ct: int) -> str:
        return {18: "ppc", 0x01000012: "ppc64", 7: "i386", 0x01000007: "x86_64"}.get(ct, hex(ct))

    def parse_fat(data: bytes) -> List[Tuple[str, int, int]]:
        if len(data) < 8:
            return []
        magic = struct.unpack(">I", data[:4])[0]
        if magic == 0xCAFEBABE:
            n = struct.unpack(">I", data[4:8])[0]
            return [
                (cpu_name(struct.unpack_from(">I", data, 8 + i * 20)[0]),
                 struct.unpack_from(">I", data, 16 + i * 20)[0],
                 struct.unpack_from(">I", data, 20 + i * 20)[0])
                for i in range(n)
            ]
        if magic in (0xFEEDFACE, 0xCEFAEDFE, 0xFEEDFACF, 0xCFFAEDFE):
            e = ">" if magic in (0xFEEDFACE, 0xFEEDFACF) else "<"
            ct = struct.unpack(e + "I", data[4:8])[0]
            return [(cpu_name(ct), 0, len(data))]
        return []

    def parse_syms(sl: bytes) -> Tuple[List[str], List[str]]:
        magic = struct.unpack(">I", sl[:4])[0]
        if magic == 0xFEEDFACE:
            e, is64 = ">", False
        elif magic == 0xCEFAEDFE:
            e, is64 = "<", False
        elif magic == 0xFEEDFACF:
            e, is64 = ">", True
        elif magic == 0xCFFAEDFE:
            e, is64 = "<", True
        else:
            return [], []
        hdr_sz = 32 if is64 else 28
        ncmds = struct.unpack(e + "I", sl[16:20])[0]
        pos = hdr_sz
        d_syms, u_syms = [], []
        for _ in range(ncmds):
            if pos + 8 > len(sl):
                break
            cmd, cmdsz = struct.unpack(e + "II", sl[pos : pos + 8])
            if cmd == 2:
                symoff, nsyms, stroff, strsize = struct.unpack(e + "IIII", sl[pos + 8 : pos + 24])
                stab = sl[stroff : stroff + strsize]
                esz = 16 if is64 else 12
                for j in range(nsyms):
                    ent = sl[symoff + j * esz : symoff + (j + 1) * esz]
                    if len(ent) < esz:
                        break
                    nx, nt = struct.unpack(e + "IB", ent[:5])
                    if nx == 0 or nx >= len(stab) or (nt & 0xE0):
                        continue
                    end = stab.find(b"\x00", nx)
                    nm = stab[nx : (end if end != -1 else len(stab))].decode("latin1", "replace")
                    if (nt & 0x0E) == 0:
                        u_syms.append(nm)
                    elif (nt & 0x01) or (nt & 0x0E) == 0x0E:
                        d_syms.append(nm)
            pos += cmdsz
        return sorted(set(d_syms)), sorted(set(u_syms))

    def inspect_bundle(kdir: pathlib.Path, family: str) -> Dict[str, Any]:
        ip = kdir / "Contents" / "Info.plist"
        if not ip.exists():
            ip = kdir / "Info.plist"
        pl = plistlib.loads(ip.read_bytes()) if ip.exists() else {}
        exe = pl.get("CFBundleExecutable")
        bp = (kdir / "Contents" / "MacOS" / exe) if exe else None
        if bp and not bp.exists():
            bp = kdir / exe
        pers = {}
        wildcard = False
        for pk, pv in sorted((pl.get("IOKitPersonalities") or {}).items()):
            rec = {
                k: pv[k]
                for k in ("IOProviderClass", "IOClass", "IONameMatch", "IOPCIMatch", "IOPCIPrimaryMatch", "IOPCIClassMatch", "IOProbeScore")
                if k in pv
            }
            pci_m = str(rec.get("IOPCIMatch", "")) + " " + str(rec.get("IOPCIPrimaryMatch", ""))
            if "0x000010de&0x0000ffff" in pci_m.lower() or "0x00001002&0x0000ffff" in pci_m.lower():
                wildcard = True
            pers[pk] = rec
        slices = {}
        if bp and bp.exists():
            raw = bp.read_bytes()
            for arch, off, sz in parse_fat(raw):
                ds, us = parse_syms(raw[off : off + sz])
                atom_rosetta = [
                    s for s in ds
                    if any(k in s.lower() for k in ("_atom_", "atombios", "parsetable", "calltable", "mastertable", "mcil_execbiostable", "get1statomobject", "getatomobj", "pp_atomctrl_"))
                ]
                slices[arch] = {
                    "offset": f"0x{off:x}",
                    "size": sz,
                    "defined_count": len(ds),
                    "undef_count": len(us),
                    "atom_rosetta_count": len(atom_rosetta),
                    "atom_rosetta_syms": atom_rosetta[:40],
                }
        plugins = []
        pdir = kdir / "Contents" / "PlugIns"
        if pdir.is_dir():
            for child in sorted(pdir.iterdir()):
                if child.is_dir() and child.name.endswith(".kext"):
                    plugins.append(inspect_bundle(child, family))
        return {
            "name": kdir.name,
            "family": family,
            "bundle_id": pl.get("CFBundleIdentifier"),
            "version": pl.get("CFBundleVersion"),
            "has_vendor_wildcard": wildcard,
            "personalities": pers,
            "slices": slices,
            "plugins": plugins,
        }

    ati_list = []
    if ATI_KEXT_EXTRACTED_DIR.is_dir():
        for k in sorted(ATI_KEXT_EXTRACTED_DIR.iterdir()):
            if k.is_dir() and k.name.endswith(".kext"):
                ati_list.append(inspect_bundle(k, "ATI"))
    nv_list = []
    if NV_KEXT_EXTRACTED_DIR.is_dir():
        for k in sorted(NV_KEXT_EXTRACTED_DIR.iterdir()):
            if k.is_dir() and k.name.endswith(".kext"):
                nv_list.append(inspect_bundle(k, "NVIDIA/IONDRV"))
    inv = []
    if ATI_KEXT_INVENTORY_TXT.exists():
        inv = [ln.strip() for ln in ATI_KEXT_INVENTORY_TXT.read_text(encoding="utf-8").splitlines() if ln.strip()]
    extracted_ati_names = {x["name"] for x in ati_list}
    missing_from_tarballs = [n for n in inv if n not in extracted_ati_names]
    return {
        "ati_inventory_on_live_disk": inv,
        "ati_extracted_count": len(ati_list),
        "ati_not_in_tarballs": missing_from_tarballs,
        "ati_kexts": ati_list,
        "nvidia_and_iondrv_extracted_count": len(nv_list),
        "nvidia_and_iondrv_kexts": nv_list,
        "total_known_graphics_kexts": len(inv) + len(nv_list),
        "total_extracted_and_audited": len(ati_list) + len(nv_list),
        "ati_wildcard_present": any(k["has_vendor_wildcard"] for k in ati_list),
        "nvidia_wildcard_present": any(k["has_vendor_wildcard"] for k in nv_list),
    }


# ---------------------------------------------------------------------------
# Comprehensive Offline Self-Test
# ---------------------------------------------------------------------------
def run_selftest(write_summary_json: Optional[pathlib.Path] = None) -> int:
    print("=== OFC Universal PCIe GPU Framework Selftest ===")

    # 1. Load visible Quad BootROM 5.2.7f1 vocabulary (flags & 0x0400)
    assert QUAD_WORDS_TXT.exists(), f"Missing {QUAD_WORDS_TXT}"
    vocab = load_visible_quad_vocab(QUAD_WORDS_TXT)
    assert "fb8-install" in vocab and "brpatch" in vocab and "4c!-le" in vocab
    print(f"[PASS] Loaded {len(vocab)} visible (flags & 0x0400) PowerMac11,2 5.2.7f1 Forth words")

    # 2. BAR layout planner test (64-bit VRAM + 32-bit MMIO + IO BAR)
    layout = plan_gpu_bar_layout([0xFF000000, 0xF000000C, 0xFFFFFFFF, 0xFFFF0000, 0xFFFFFF81, 0])
    assert layout["u4_32bit_safe"] is True
    assert layout["bars"][0]["size"] == 0x01000000 and layout["bars"][0]["assign_phys"] == 0xB0000000
    assert layout["bars"][1]["is_64bit"] is True and layout["bars"][1]["size"] == 0x10000000
    assert layout["bars"][1]["assign_phys"] == 0xC0000000 and layout["bars"][1]["upper_dword_zeroed"] is True
    assert layout["bars"][2]["index"] == 3 and layout["bars"][2]["kind"] == "mmio" and layout["bars"][2]["size"] == 0x10000
    assert layout["bars"][3]["index"] == 4 and layout["bars"][3]["kind"] == "io"
    print("[PASS] BAR sizer: 16MB MMIO@0xB0000000, 256MB 64-bit VRAM@0xC0000000 (upper dword zeroed), 64KB MMIO@0xB1000000, IO skipped")

    # 3. Real Option-ROM & AtomBIOS test: 5870mac.rom
    assert DEFAULT_5870_ROM.exists(), f"Missing {DEFAULT_5870_ROM}"
    rom_5870 = DEFAULT_5870_ROM.read_bytes()
    atom_5870 = parse_atombios_rom(rom_5870)
    assert atom_5870["option_rom_chain"]["image_count"] == 2
    assert atom_5870["option_rom_chain"]["images"][0]["code_type_name"] == "x86_BIOS"
    assert atom_5870["option_rom_chain"]["images"][0]["checksum_ok"] is True
    assert atom_5870["option_rom_chain"]["images"][1]["code_type_name"] == "EFI"
    assert atom_5870["option_rom_chain"]["images"][1]["checksum_ok"] is True
    assert atom_5870["firmware_info"]["default_engine_clock_khz"] == 850000
    assert atom_5870["firmware_info"]["default_memory_clock_khz"] == 1200000
    assert atom_5870["firmware_info"]["reference_clock_khz"] == 27000
    assert len(atom_5870["gpio_i2c_info"]["channels"]) == 8
    assert len(atom_5870["object_header"]["connectors"]) == 6
    assert len(atom_5870["object_header"]["encoders"]) == 7
    vm = AtomVM(rom_5870, atom_5870)
    dis_all = vm.disassemble_all_command_tables()
    assert dis_all["unknown_total"] == 0, f"Unknown AtomBIOS opcodes: {dis_all['unknown_total']}"
    assert dis_all["eot_ok"] == dis_all["total_populated"], f"Not all tables hit EOT: {dis_all}"
    exec_res = vm.execute_table(
        atom_5870["command_by_name"]["ASIC_Init"],
        params=[atom_5870["firmware_info"]["default_engine_clock_khz"] // 10, atom_5870["firmware_info"]["default_memory_clock_khz"] // 10],
    )
    assert exec_res["ok"] is True and exec_res["status"] == "EOT", f"ASIC_Init sim failed: {exec_res}"
    print(
        f"[PASS] 5870mac.rom: 2-image chain (x86 AtomBIOS + EFI EBC, csum=0), "
        f"{dis_all['eot_ok']}/{dis_all['total_populated']} cmd tables disassembled (0 unknown opcodes), "
        f"ASIC_Init executed cleanly to EOT ({exec_res['steps']} steps, {exec_res['reg_writes']} wr, {exec_res['reg_reads']} rd)"
    )

    # 4. FireGL_X3_mac.rom.zip
    assert DEFAULT_FIREGL_ZIP.exists(), f"Missing {DEFAULT_FIREGL_ZIP}"
    with zipfile.ZipFile(DEFAULT_FIREGL_ZIP) as zf:
        fgl_bytes = zf.read("FireGL_X3_mac.rom")
    fgl_chain = parse_option_rom_chain(fgl_bytes)
    assert fgl_chain["images"][0]["vid"] == "0x1002" and fgl_chain["images"][0]["did"] == "0x4a4d"
    assert fgl_chain["images"][0]["code_type_name"] == "OpenFirmware_FCode"
    assert classify_gpu_pci_id(0x1002, 0x4A4D)["tier"] == "TIER_A_NATIVE_PPC_3D"
    print(f"[PASS] FireGL_X3_mac.rom: 1002:4a4d FCode (Tier-A ATIRadeon9700.kext match, truncated dump flagged={fgl_chain['images'][0]['truncated']})")

    # 5. NVIDIA captures delegated cleanly to ofc_g96_gpu_bringup
    vbios_nv = g96.parse_nvidia_vbios(DEFAULT_QUAD_VBIOS.read_bytes())
    bmp_nv = g96.parse_nvidia_vbios(DEFAULT_QUAD_BMP.read_bytes())
    nv_chain = parse_option_rom_chain(DEFAULT_QUAD_VBIOS.read_bytes())
    assert nv_chain["images"][0]["pcir_sig"] == "PCIS"
    assert any("PCIS" in w for w in nv_chain["warnings"])
    assert bmp_nv["bit"] is not None and bmp_nv["bit"]["checksum_ok"] is True
    assert len(bmp_nv["init_scripts"]) == 5
    print(f"[PASS] NVIDIA integration: quad_pcie_gpu_vbios.bin (PCIS quirk caught), NVDA,BMP BIT v{bmp_nv['bit']['version']} ({len(bmp_nv['init_scripts'])} scripts)")

    # 6. EDID captures
    edid_apple = parse_edid(DEFAULT_EDID_APPLE.read_bytes())
    edid_nv = parse_edid(DEFAULT_EDID_NV.read_bytes())
    assert edid_apple["checksum_ok"] is True and edid_apple["preferred_timing"] is not None
    assert edid_nv["checksum_ok"] is True
    print(
        f"[PASS] EDID parser: {edid_apple['manufacturer']} '{edid_apple['monitor_name']}' "
        f"{edid_apple['preferred_timing']['h_active']}x{edid_apple['preferred_timing']['v_active']}"
        f"@{edid_apple['preferred_timing']['refresh_hz']}Hz "
        f"(pclk={edid_apple['preferred_timing']['pixel_clock_khz']} kHz)"
    )

    # 7. Tier-A vs Tier-B kext routing checks (14/14 kexts)
    assert classify_gpu_pci_id(0x1002, 0x5144)["matched_kext"].startswith("ATIRadeon.kext")
    assert classify_gpu_pci_id(0x1002, 0x514C)["matched_kext"].startswith("ATIRadeon8500.kext")
    assert classify_gpu_pci_id(0x1002, 0x7109)["tier"] == "TIER_A_NATIVE_PPC_3D"
    assert classify_gpu_pci_id(0x1002, 0x6898)["tier"] == "TIER_B_IOBOOTNDRV_LINEAR"
    assert classify_gpu_pci_id(0x1002, 0x6898)["mask_vendor_id"] is None
    assert classify_gpu_pci_id(0x10DE, 0x0141)["tier"] == "TIER_A_NATIVE_PPC_3D"
    assert classify_gpu_pci_id(0x10DE, 0x0649)["tier"] == "TIER_B_IOBOOTNDRV_LINEAR"
    assert classify_gpu_pci_id(0x10DE, 0x0649)["mask_vendor_id"] == "0x10df"
    assert classify_gpu_pci_id(0x1002, 0x9440)["tier"] == "TIER_B_IOBOOTNDRV_LINEAR"
    print("[PASS] Tier-A vs Tier-B classifier: R100/R200/R300/R500/NV4x native PPC 3D; R600+/HD5870/G96 IOBootNDRV (0x10DE->0x10DF only)")

    # 7b. U4 Kodiak outbound 256MB sub-decode bitmasks, PCIe Cap sanitizer, & Apple hooks
    assert compute_u4_ht_config80_mask(0xB0000000, 0x10000000) == 0x00000010
    assert compute_u4_ht_config80_mask(0xC0000000, 0x10000000) == 0x00000008
    assert compute_u4_ht_config80_mask(0xD0000000, 0x10000000) == 0x00000004
    assert compute_u4_ht_config80_mask(0xE0000000, 0x10000000) == 0x00000002
    assert compute_u4_ht_config80_mask(0xFA000000, 0x01000000) == 0x00200000  # 0x80000000 >> 0xA verbatim from 0xFF9835E8
    pcie_m, tlbie_v = compute_u4_pcie_f80903f0_and_tlbie(0xB0000000, 0x10000000)
    assert pcie_m == (1 << 27) and (tlbie_v & 0x0000FF00) == 0
    assert sanitize_pcie_devctl(0x295F, mrrs_code=1) == 0x101F  # MPS=128B, ExtTag=0, NoSnoop=0, MRRS=256B
    hooks_5870 = build_apple_probe_hooks(0x1002, 0x6898)
    assert hooks_5870["nvram_auto_loader_key"] == "aapl,debug-68981002,00030000"
    print(f"[PASS] U4 sub-decode (0xB..0xE/0xFA), TLBIE (0x{tlbie_v:08x}), PCIe Cap sanitizer (0x295F->0x101F), & Apple probe hooks verified")

    # 7c. Hybrid 3-Image PC + EFI + Open Firmware FCode Option-ROM Builder
    hybrid_rom = build_hybrid_option_rom(rom_5870, fb_phys=0xC0000000, width=1280, height=800, depth=32)
    hchain = parse_option_rom_chain(hybrid_rom)
    assert hchain["image_count"] == 3, f"Expected 3 images, got {hchain}"
    assert [img["code_type"] for img in hchain["images"]] == [0x00, 0x03, 0x01]
    assert all(img["checksum_ok"] for img in hchain["images"]), f"Checksum failure: {hchain}"
    assert [img["is_last"] for img in hchain["images"]] == [False, False, True]
    import of_fcode_tool as ft
    fimg_off = hchain["images"][2]["offset"]
    fcode_start = struct.unpack_from("<H", hybrid_rom, fimg_off + 0x02)[0]
    fcode_blob = hybrid_rom[fimg_off + fcode_start :]
    stored_fc = struct.unpack_from(">H", fcode_blob, 2)[0]
    flen = struct.unpack_from(">I", fcode_blob, 4)[0]
    calc_fc = sum(fcode_blob[8:flen]) & 0xFFFF
    assert stored_fc == calc_fc, f"FCode 16-bit cksum mismatch: {stored_fc:#x} != {calc_fc:#x}"
    detok = ft.FCodeDetokenizer(ft.STD_FCODE_NAMES)
    detok_txt = detok.detokenize(fcode_blob)
    assert "OFC,UniversalFB" in detok_txt and "AAPL,vram-memory" in detok_txt and "end0" in detok_txt
    print(f"[PASS] Hybrid Option ROM: 3-image chain (AtomBIOS + EFI + OF FCode), 3x PCI csum=0x00, FCode cksum=0x{calc_fc:04x}, detokenized cleanly!")

    # 8. Forth audit on ALL emitted Forth groups (strict `flags & 0x0400`)
    atom_forth = transpile_atom_trace_to_forth(vm.trace)
    atom_udp = transpile_atom_trace_to_ofc_link(vm.trace)
    fb8_lines = build_of_fb8_driver_lines(0xC0000000, 1024, 768, 8)
    dt_props_b, dt_lines_b = build_osx_dt_node_lines(0x10DE, 0x0649, 0xC0000000, 1280, 800, 32, primary_boot=False)
    dt_props_a, dt_lines_a = build_osx_dt_node_lines(0x1002, 0x7109, 0xC0000000, 1920, 1080, 32, primary_boot=True, vbios_prop_hint=True)
    assert dt_props_b["display-type"] == "LCD" and dt_props_b["AAPL,boot-display"] is False
    assert dt_props_b["vendor_id_out"] == "0x10df"
    assert dt_props_a["display-type"] == "LCD" and dt_props_a["AAPL,boot-display"] is True
    assert dt_props_a["vendor_id_out"] == "0x1002" and dt_props_a["vbios_property"] == "ATY,bin_image"

    groups = {
        "u4_ati_hack": build_u4_ati_hack_brpatch_lines(),
        "u4_ht_map_range_and_ranges": build_u4_ht_map_range_and_bridge_ranges_lines("/ht@0,f2000000/pci@5", 0xB0000000, 0x10000000),
        "u4_pcie_map_range_tlbie": build_u4_pcie_map_range_and_tlbie_lines(0xB0000000, 0x10000000),
        "pcie_cap_sanitizer": build_pcie_cap_sanitizer_lines(0x08, mrrs_code=1),
        "adjust_rainier_eye": build_adjust_rainier_pcie_eye_lines(),
        "apple_probe_mask": hooks_5870["pci_probe_mask_forth"],
        "headless_edid_override": build_headless_edid_override_lines(),
        "solo_primary_fw_dma": build_solo_primary_gpu_lines("/ht@0,f2000000/pci@5/display@0", "/pci@0/NVDA,Parent@0/NVDA,Display-B@1", unlock_firewire_dma=True),
        "slot_scan": build_universal_slot_scan_lines(),
        "bar_probe": build_bar_probe_lines(0x08),
        "bridge_bar_prog": build_bridge_and_bar_program_lines(0x2800, 0x08, layout),
        "rom_rip_pci30": build_pci_rom_bar_rip_lines(0x08),
        "rom_rip_nvprom": build_nvidia_nvprom_rip_lines(0x08),
        "rom_rip_ati": build_ati_rom_unlock_and_indirect_rip_lines(0x08),
        "atom_transpile": atom_forth,
        "of_fb8_driver": fb8_lines,
        "osx_dt_tier_b_g96": dt_lines_b,
        "osx_dt_tier_a_r5xx": dt_lines_a,
    }
    predef = {"_uh", "_hh", "_ucl", "_hcl", "_uc!", "_hc!", "_hcw!", "_hcw@"}
    total_lines = 0
    for gname, lines in groups.items():
        res = audit_forth_lines(lines, vocab, predefined=predef)
        total_lines += res["line_count"]
        assert res["ok"], f"Forth audit FAILED in {gname}: {res}"
    print(f"[PASS] Forth audit: {len(groups)} groups / {total_lines} lines — 0 unknown tokens, 0 >200 chars, 0 fan calls!")

    # 9. Full kext matrix (14 / 14 = 100%) & JSON export
    kext_summary = build_full_kext_summary()
    assert kext_summary["ati_wildcard_present"] is False
    assert kext_summary["nvidia_wildcard_present"] is True
    assert kext_summary["ati_not_in_tarballs"] == [], f"Missing ATI kexts: {kext_summary['ati_not_in_tarballs']}"
    assert kext_summary["total_extracted_and_audited"] == 14
    print(
        f"[PASS] Kext matrix: {kext_summary['total_extracted_and_audited']}/{kext_summary['total_known_graphics_kexts']} bundles audited (100%! "
        f"ATI wildcard={kext_summary['ati_wildcard_present']}, NVIDIA wildcard={kext_summary['nvidia_wildcard_present']})"
    )

    if write_summary_json is not None:
        summary_payload = {
            "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "target_system": "PowerMac11,2 (Q63, 4x PPC970MP @ 2.5 GHz, BootROM 5.2.7f1)",
            "kexts": kext_summary,
            "roms_verified": {
                "5870mac.rom": {
                    "size_bytes": len(rom_5870),
                    "option_rom_chain": atom_5870["option_rom_chain"],
                    "atom_header_offset": f"0x{atom_5870['atom_header_offset']:x}",
                    "subsystem": f"{atom_5870['subsystem_vendor_id']}:{atom_5870['subsystem_id']}",
                    "boot_message": atom_5870["boot_message"],
                    "firmware_info": atom_5870["firmware_info"],
                    "gpio_i2c_channels": atom_5870["gpio_i2c_info"]["channels"],
                    "object_header": atom_5870["object_header"],
                    "command_table_disassembly": {
                        "total_populated": dis_all["total_populated"],
                        "eot_ok": dis_all["eot_ok"],
                        "unknown_total": dis_all["unknown_total"],
                    },
                    "asic_init_simulation": exec_res,
                    "sample_ofc_link_cmds": atom_udp[:8],
                },
                "FireGL_X3_mac.rom": fgl_chain,
                "quad_pcie_gpu_vbios.bin": nv_chain,
                "quad_geforce6600_nvda_bmp_6447b.bin": {
                    "size_bytes": DEFAULT_QUAD_BMP.stat().st_size,
                    "bit_present": bmp_nv["bit"] is not None,
                    "bit_version": bmp_nv["bit"]["version"],
                    "bit_checksum_ok": bmp_nv["bit"]["checksum_ok"],
                    "script_count": len(bmp_nv["init_scripts"]),
                    "dcb_entries": len((bmp_nv.get("dcb") or {}).get("entries", [])),
                },
            },
            "edids_verified": {
                "AppleDisplay": edid_apple,
                "NVDA_Display-B": edid_nv,
            },
            "u4_and_ht2100_silicon": {
                "ht_config80_masks": {
                    "0xB0000000": f"0x{compute_u4_ht_config80_mask(0xB0000000):08x}",
                    "0xC0000000": f"0x{compute_u4_ht_config80_mask(0xC0000000):08x}",
                    "0xD0000000": f"0x{compute_u4_ht_config80_mask(0xD0000000):08x}",
                    "0xE0000000": f"0x{compute_u4_ht_config80_mask(0xE0000000):08x}",
                    "0xFA000000_16MB": f"0x{compute_u4_ht_config80_mask(0xFA000000, 0x01000000):08x}",
                },
                "pcie_subdecode_reg": f"0x{U4_PCIE_SUBDECODE_REG:08x}",
                "tlbie_mask_reg": f"0x{U4_TLBIE_MASK_REG:08x}",
                "msi_target_addr": f"0x{U4_MSI_TARGET_ADDR:08x}",
                "devctl_sanitize_example": {"in": "0x295f", "out": f"0x{sanitize_pcie_devctl(0x295F, 1):04x}", "mask": "0x861f"},
                "ht2100_eye_tuning_addr": "0xFF984040",
                "fw_ohci_phys_upper_bound": f"0x{FW_OHCI_PHYS_UPPER_BOUND:08x}",
            },
            "hybrid_option_rom_verified": {
                "total_bytes": len(hybrid_rom),
                "image_count": hchain["image_count"],
                "images": hchain["images"],
                "fcode_16bit_checksum": f"0x{calc_fc:04x}",
                "fcode_checksum_ok": stored_fc == calc_fc,
            },
            "apple_probe_hooks_example": hooks_5870,
            "scratch_ram_and_nv_tiers": SCRATCH_RAM_REGIONS,
            "forth_audit": {
                "visible_vocab_count": len(vocab),
                "groups": len(groups),
                "total_lines": total_lines,
                "unknown_tokens": 0,
                "fan_calls": 0,
            },
        }
        write_summary_json.parent.mkdir(parents=True, exist_ok=True)
        write_summary_json.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
        print(f"[PASS] Wrote machine-readable summary JSON -> {write_summary_json}")

    print("=== ALL SELFTESTS PASSED (100%) ===")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="OFC Universal Arbitrary PCIe GPU Support Package")
    ap.add_argument("--selftest", action="store_true", help="Run full offline self-test suite")
    ap.add_argument("--write-summary-json", type=pathlib.Path, default=None, help="Export full kext & ROM summary JSON during --selftest")
    ap.add_argument("--inspect-rom", type=pathlib.Path, default=None, help="Inspect any PCIe Option ROM (x86/AtomBIOS/BIT/FCode/EFI)")
    ap.add_argument("--simulate-atombios", type=pathlib.Path, default=None, help="Parse, disassemble all tables, and dry-run ASIC_Init on an AtomBIOS ROM")
    ap.add_argument("--classify-pci", type=str, default=None, help="Classify VID:DID (e.g. 1002:6898 or 10de:0649)")
    ap.add_argument("--emit-stage1-forth", action="store_true", help="Print Stage-1 OF fb8-install + IOBootNDRV Forth template")
    ap.add_argument("--emit-probe-hooks", type=str, default=None, help="Emit Apple built-in probe-all hooks for VID:DID")
    ap.add_argument("--build-hybrid-rom", type=pathlib.Path, default=None, help="Append IEEE 1275 FCode (Code Type 0x01) onto PC/EFI Option ROM")
    ap.add_argument("--hybrid-out", type=pathlib.Path, default=None, help="Output path for --build-hybrid-rom")
    ap.add_argument("--live-probe-and-rip", action="store_true", help="Probe live Quad PCIe slots over OFC-Link (fans untouched unless --boost-fans)")
    ap.add_argument("--boost-fans", action="store_true", help="Explicit opt-in to raise SMU fan RPM during live operations")
    ap.add_argument("--pcie-fan-rpm", type=int, default=3000)
    ap.add_argument("--ip", type=str, default=ofc_link.DEFAULT_G5_IP)
    ap.add_argument("--port", type=int, default=ofc_link.DEFAULT_UDP_PORT)
    ap.add_argument("--mc-url", type=str, default=g96.DEFAULT_MC_URL)
    args = ap.parse_args()

    if args.selftest:
        return run_selftest(args.write_summary_json)
    if args.classify_pci:
        vid_s, did_s = args.classify_pci.split(":", 1)
        print(json.dumps(classify_gpu_pci_id(int(vid_s, 16), int(did_s, 16)), indent=2))
        return 0
    if args.inspect_rom:
        raw = args.inspect_rom.read_bytes()
        chain = parse_option_rom_chain(raw)
        out: Dict[str, Any] = {"option_rom_chain": chain}
        if any(img.get("format") == "AMD_AtomBIOS" for img in chain["images"]):
            atom = parse_atombios_rom(raw)
            out["atombios"] = {
                k: v for k, v in atom.items() if k not in ("option_rom_chain", "command_tables", "data_tables")
            }
        elif any(img.get("format") == "NVIDIA_BIT" for img in chain["images"]):
            out["nvidia_bit"] = g96.parse_nvidia_vbios(raw)
        print(json.dumps(out, indent=2, default=str))
        return 0
    if args.simulate_atombios:
        raw = args.simulate_atombios.read_bytes()
        atom = parse_atombios_rom(raw)
        vm = AtomVM(raw, atom)
        dis = vm.disassemble_all_command_tables()
        res = vm.execute_table(
            atom["command_by_name"]["ASIC_Init"],
            params=[atom["firmware_info"]["default_engine_clock_khz"] // 10, atom["firmware_info"]["default_memory_clock_khz"] // 10],
        )
        print(json.dumps({"disassembly": dis, "asic_init_sim": res, "forth_preview": transpile_atom_trace_to_forth(vm.trace)[:20]}, indent=2))
        return 0
    if args.emit_stage1_forth:
        print("! --- Open Firmware fb8-install Console ---")
        for ln in build_of_fb8_driver_lines(0xC0000000, 1024, 768, 8):
            print(ln)
        print("! --- Mac OS X 10.5.8 IOBootNDRV DT Node (Example: 1280x800x32) ---")
        _, lines = build_osx_dt_node_lines(0x1002, 0x6898, 0xC0000000, 1280, 800, 32, primary_boot=False)
        for ln in lines:
            print(ln)
        return 0
    if args.emit_probe_hooks:
        vid_s, did_s = args.emit_probe_hooks.split(":", 1)
        print(json.dumps(build_apple_probe_hooks(int(vid_s, 16), int(did_s, 16)), indent=2))
        return 0
    if args.build_hybrid_rom:
        out_path = args.hybrid_out or args.build_hybrid_rom.with_suffix(".hybrid.rom")
        hyb = build_hybrid_option_rom(args.build_hybrid_rom.read_bytes())
        out_path.write_bytes(hyb)
        print(json.dumps({"out": str(out_path), "chain": parse_option_rom_chain(hyb)}, indent=2))
        return 0
    if args.live_probe_and_rip:
        return live_probe_and_rip(args)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
