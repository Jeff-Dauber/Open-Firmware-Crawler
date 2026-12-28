#!/usr/bin/env python
# -*- coding: ascii -*-
"""
tools/audit_gpu_kexts_10_8_5.py -- OFC v2.0.0
GPU driver compatibility matrix & Info.plist IOPCIMatch patch-prep generator
for Mac OS X 10.8.5 OFC (v2 RC1) on Power Mac G5 (PCIe / AGP) & iMac G5.

Key Architectural Fact (verified from live PowerMac11,2 10.8.5-OFC1 dmesg):
  `xnu-ml-ppc-kt` loads NATIVE PowerPC kexts ONLY (`NVDAResmanPPC`,
  `NVDANV40HAL`, `GeForcePPC`). It CANNOT load Intel x86_64 Mountain Lion
  or Metal kexts via `reroute64`. Therefore GPU upgrades rely on 10.5.8 PPC
  kexts (or early 10.6 10A96/10A190 PPC builds for experimental R6xx/NV50).

Pure stdlib (Python 2.6/2.7 and 3.x compatible). Strictly read-only / emits
patch templates to stdout or JSON -- never mutates /System/Library/Extensions.
"""

import json
import optparse
import os
import re
import sys
import tempfile

VERSION = "2.1.0"

GPU_MATRIX = [
    {
        "pci_id": "10de:0141",
        "name": "NVIDIA GeForce 6600 (NV43 rev A4, 256 MB)",
        "bus": "PCIe",
        "arch": "NV43",
        "ppc_kexts": ["NVDAResmanPPC.kext", "NVDANV40HAL.kext", "GeForcePPC.kext"],
        "source_os": "10.5.8 / 10.8.5-OFC1 bundled",
        "of_rom": "Apple PowerPC FCode ROM (factory G5 Quad/DC)",
        "accel_tier": "Tier A (QE/CI - LIVE VERIFIED)",
        "patch_needed": False,
        "recommended_buy": "Baseline installed card (verified BAR0=0xA1000000, PCRTC0=60Hz)",
        "notes": "Confirmed loaded in live PowerMac11,2 10.8.5-OFC1 kernel log.",
    },
    {
        "pci_id": "10de:0091",
        "name": "NVIDIA GeForce 7800 GT (G70, 256 MB)",
        "bus": "PCIe",
        "arch": "G70 (NV47)",
        "ppc_kexts": ["NVDAResmanPPC.kext", "NVDANV40HAL.kext", "GeForcePPC.kext"],
        "source_os": "10.5.8 PPC",
        "of_rom": "Apple/flashed G5 FCode ROM required for boot screen",
        "accel_tier": "Tier A (QE/CI - Compatible PPC Stack)",
        "patch_needed": False,
        "patch_candidate_plist": "NVDANV40HAL.kext/Contents/Info.plist (verify IOPCIMatch includes 0x009110de)",
        "recommended_buy": "Best low-risk NVIDIA upgrade for G5 PCIe",
        "notes": "Factory OEM option on Late 2005 Power Mac G5; verify live under 10.8.5 OFC2 once acquired.",
    },
    {
        "pci_id": "10de:009d",
        "name": "NVIDIA Quadro FX 4500 (G70GL, 512 MB)",
        "bus": "PCIe",
        "arch": "G70GL",
        "ppc_kexts": ["NVDAResmanPPC.kext", "NVDANV40HAL.kext", "GeForcePPC.kext"],
        "source_os": "10.5.8 PPC",
        "of_rom": "Apple/flashed G5 FCode ROM required for boot screen (dual-slot power!)",
        "accel_tier": "Tier A (QE/CI - Compatible PPC Stack, 512 MB VRAM)",
        "patch_needed": False,
        "patch_candidate_plist": "NVDANV40HAL.kext/Contents/Info.plist (verify IOPCIMatch includes 0x009d10de)",
        "recommended_buy": "Best NVIDIA VRAM upgrade (512 MB) for G5 Quad",
        "notes": "Check dual-slot clearance and aux PCIe power cable; verify live once acquired.",
    },
    {
        "pci_id": "1002:7249",
        "name": "ATI Radeon X1900 G5 / X1900 XT (R580, 256/512 MB)",
        "bus": "PCIe",
        "arch": "R580 (R5xx)",
        "ppc_kexts": ["ATIRadeonX1000.kext", "ATINDRV.kext", "ATIFramebuffer.kext"],
        "source_os": "10.5.8 PPC",
        "of_rom": "Apple G5 Edition FCode ROM (PC X1900 XT needs mac-flashed ROM for OF display)",
        "accel_tier": "Tier A (QE/CI - Best Supported PPC Card)",
        "patch_needed": True,
        "patch_candidate_plist": "ATIRadeonX1000.kext/Contents/Info.plist (IOPCIMatch: 0x72491002 / 0x724b1002)",
        "recommended_buy": "TOP PICK for G5 Quad performance on native PPC kexts",
        "notes": "X1900 G5 Mac Edition (0x7249/0x724B) requires 10.5.8 ATIRadeonX1000 PPC slice check on 10.8.5-OFC2.",
    },
    {
        "pci_id": "1002:7240",
        "name": "ATI Radeon X1950 XTX (R580+, 512 MB)",
        "bus": "PCIe",
        "arch": "R580+",
        "ppc_kexts": ["ATIRadeonX1000.kext", "ATINDRV.kext"],
        "source_os": "10.5.8 PPC (IOPCIMatch patch)",
        "of_rom": "Needs G5 FCode flash or blind boot",
        "accel_tier": "Tier B (Experimental plist-patch port)",
        "patch_needed": True,
        "patch_candidate_plist": "ATIRadeonX1000.kext/Contents/Info.plist (add 0x72401002)",
        "recommended_buy": "Budget X1900 alternative only if comfortable flashing/testing",
        "notes": "Not factory Apple ID; requires IOPCIMatch patch and live stability test.",
    },
    {
        "pci_id": "1002:9588",
        "name": "ATI Radeon HD 2600 XT (RV630, 256 MB)",
        "bus": "PCIe",
        "arch": "R6xx (RV630)",
        "ppc_kexts": ["ATIRadeonX2000.kext (10.6 10A96/10A190 PPC experimental)"],
        "source_os": "Early 10.6 DP (10A96 / 10A190) PPC slices",
        "of_rom": "NO Apple PPC FCode ROM (EFI32/64 only -> blind OF boot)",
        "accel_tier": "Tier B/Experimental (Post-RC1 Research)",
        "patch_needed": True,
        "patch_candidate_plist": "ATIRadeonX2000.kext/Contents/Info.plist (check PPC slice arch via `file`/`lipo -info`)",
        "recommended_buy": "Experiment only -- do NOT buy as primary RC1 card",
        "notes": "Requires verifying PPC32 KPI link compatibility with xnu-ml-ppc-kt (KPI mismatch risk!).",
    },
    {
        "pci_id": "1002:9440",
        "name": "AMD/ATI Radeon HD 4870 (RV770, 512/1024 MB)",
        "bus": "PCIe",
        "arch": "R7xx (RV770)",
        "ppc_kexts": ["NONE on 10.5.8; ATIRadeonX2000 10.6 Intel-only for RV770"],
        "source_os": "10.5.7+ / 10.8.5 Intel-only (x86_64/i386)",
        "of_rom": "NO PPC Open Firmware ROM (EFI64 Mac Pro 2009 only)",
        "accel_tier": "Tier C (NO PPC 3D accel / Framebuffer-only or blank)",
        "patch_needed": True,
        "recommended_buy": "AVOID for 10.8.5 OFC2 PPC",
        "notes": "No native PPC FCode boot ROM and no proven PPC RV770 accelerator slice.",
    },
    {
        "pci_id": "1002:67df",
        "name": "AMD Radeon RX 480/580 (Polaris / GCN4)",
        "bus": "PCIe",
        "arch": "GCN4 (Metal)",
        "ppc_kexts": ["NONE (x86_64 Metal only)"],
        "source_os": "macOS 10.12+ x86_64 only",
        "of_rom": "UEFI only (no FCode)",
        "accel_tier": "Tier C (NO accel; cannot break 10.14 Metal wall)",
        "patch_needed": False,
        "recommended_buy": "AVOID for PowerMac11,2 OS X",
        "notes": "Per docs/160: Apple Metal/Polaris kexts are x86_64-only and cannot run on xnu-ml-ppc-kt.",
    },
    {
        "pci_id": "10de:0393",
        "name": "NVIDIA GeForce 7300 GT (G73, 256 MB)",
        "bus": "PCIe",
        "arch": "G73 (NV4x)",
        "ppc_kexts": ["NVDAResmanPPC.kext", "NVDANV40HAL.kext", "GeForcePPC.kext"],
        "source_os": "10.5.8 PPC",
        "of_rom": "EFI/PC BIOS (needs G5 FCode flash or blind boot)",
        "accel_tier": "Tier B (Experimental; verify IOPCIMatch 0x039310de)",
        "patch_needed": True,
        "recommended_buy": "Prefer Quadro FX 4500 or 7800 GT for native G5 FCode",
        "notes": "Verify G73 device-id in NVDANV40HAL Info.plist before testing.",
    },
    {
        "pci_id": "10de:0611",
        "name": "NVIDIA GeForce 8800 GT (G92 / NV50, 512 MB)",
        "bus": "PCIe",
        "arch": "G92 (NV50)",
        "ppc_kexts": ["NVDANV50HAL (10A96/10A190 PPC experimental only)"],
        "source_os": "Early 10.6 DP (10A96 / 10A190) PPC experimental",
        "of_rom": "EFI32/64 / PC BIOS (NO Apple PPC FCode ROM)",
        "accel_tier": "Tier B/Experimental (Post-RC1 Research)",
        "patch_needed": True,
        "recommended_buy": "Prefer Quadro FX 4500 or 7800 GT over 8800 GT",
        "notes": "Separate NV50 HAL KPI check required before testing any 8800 GT.",
    },
    {
        "pci_id": "1002:3e50",
        "name": "ATI Radeon X600 XT (RV380, ATY,Aphrodite2, iMac G5 20\" PowerMac12,1)",
        "bus": "PCIe (onboard)",
        "arch": "RV380 (R3xx)",
        "ppc_kexts": ["ATIRadeon9700.kext", "ATINDRV.kext"],
        "source_os": "10.5.8 PPC",
        "of_rom": "Factory Apple iMac G5 iSight FCode (ATY,Aphrodite2Parent@0)",
        "accel_tier": "Tier A (10.5.8 live; 10.8.5 OFC2 sanity pending)",
        "patch_needed": False,
        "recommended_buy": "Onboard on PowerMac12,1",
        "notes": "Verified in captures/g5_rip_20261219_155848/devicetree_manifest.jsonl: ATY,Aphrodite2Parent@0, vendor-id=0x1002, device-id=0x3e50, model=ATY,RV380, VRAM=128 MB (0x08000000), 1680x1050 LCD. Verify 10.5.8 ATIRadeon9700 PPC slice load on 10.8.5-OFC2.",
    },
]


def lookup_pci(pci_id):
    norm = pci_id.strip().lower()
    for entry in GPU_MATRIX:
        if entry["pci_id"] == norm:
            return entry
    return None


def make_iopci_match_hex(pci_id):
    """Convert 'vvv:dddd' (optional '0x' prefix) -> Apple IOPCIMatch string '0xddddvvvv'."""
    parts = pci_id.strip().lower().split(":")
    if len(parts) != 2:
        raise ValueError("Expected vvvv:dddd PCI ID, got: %r" % (pci_id,))
    vend = parts[0][2:] if parts[0].startswith("0x") else parts[0]
    dev = parts[1][2:] if parts[1].startswith("0x") else parts[1]
    if len(vend) != 4 or len(dev) != 4:
        raise ValueError("Expected vvvv:dddd PCI ID, got: %r" % (pci_id,))
    int(vend, 16)
    int(dev, 16)
    return "0x%s%s" % (dev, vend)


def check_plist_for_match(plist_path, match_token):
    """Read-only check whether an Info.plist already contains match_token in IOPCIMatch."""
    f = open(plist_path, "rb")
    try:
        raw = f.read().decode("utf-8", "replace")
    finally:
        f.close()
    blocks = re.findall(r"<key>\s*IOPCIMatch\s*</key>\s*<string>(.*?)</string>", raw, re.S | re.I)
    tokens = []
    for blk in blocks:
        for tok in blk.split():
            if tok.lower().startswith("0x"):
                tokens.append(tok.lower())
    target = match_token.lower()
    # Direct match or masked match (e.g. 0x72401002&0xfff0ffff)
    direct_hit = target in tokens
    mask_hit = False
    target_val = int(target, 16)
    for tok in tokens:
        if "&amp;" in tok or "&" in tok:
            norm = tok.replace("&amp;", "&")
            parts = norm.split("&", 1)
            if len(parts) == 2:
                try:
                    base_v = int(parts[0], 16)
                    mask_v = int(parts[1], 16)
                    if (target_val & mask_v) == (base_v & mask_v):
                        mask_hit = True
                except ValueError:
                    pass
    return {
        "plist_path": plist_path,
        "target_token": match_token,
        "iopcimatch_entries": len(blocks),
        "tokens_found": tokens,
        "already_matched": bool(direct_hit or mask_hit),
        "match_type": "direct" if direct_hit else ("masked" if mask_hit else "missing"),
    }


def generate_plist_patch_plan(pci_id, kext_plist=None):
    norm_match = make_iopci_match_hex(pci_id)
    vend = norm_match[6:10]
    dev = norm_match[2:6]
    norm_pci = "%s:%s" % (vend, dev)
    entry = lookup_pci(norm_pci)
    snippet = (
        "<!-- Add space-separated token inside target personality's IOPCIMatch <string> -->\n"
        "<key>IOPCIMatch</key>\n"
        "<string>... %s ...</string>\n"
        "<!-- Validate XML before reboot: plutil -lint <kext>/Contents/Info.plist -->"
    ) % norm_match
    plan = {
        "pci_id": norm_pci,
        "iopci_match_token": norm_match,
        "known_card": entry is not None,
        "entry": entry,
        "plist_xml_snippet": snippet,
        "safe_recovery_boot_args": "-v -x fn=1 keepsyms=1",
        "pre_patch_checks": [
            "1. Confirm native PPC slice exists: file <kext>/Contents/MacOS/<bin> (MUST contain ppc!)",
            "2. Check KPI dependencies: otool -L or Info.plist OSBundleLibraries against xnu-ml-ppc-kt (Darwin 12.5.0)",
            "3. Backup original kext to /Library/OFC_Kext_Backups/ BEFORE touching Info.plist",
            "4. Check live PCI ID & ROM: ioreg -l -p IODeviceTree | grep -E 'vendor-id|device-id|ATY|NVDA'",
            "5. Rebuild kernelcache safely and keep OF [F2] Safe Mode (-v -x fn=1) ready",
        ],
    }
    if kext_plist:
        plan["plist_audit"] = check_plist_for_match(kext_plist, norm_match)
    return plan


def _selftest():
    assert len(GPU_MATRIX) >= 9
    nv43 = lookup_pci("10de:0141")
    assert nv43 is not None and not nv43["patch_needed"]
    x600 = lookup_pci("1002:3e50")
    assert x600 is not None and "ATY,RV380" in x600["notes"]
    assert make_iopci_match_hex("1002:7249") == "0x72491002"
    assert make_iopci_match_hex("0x1002:0x7249") == "0x72491002"
    assert make_iopci_match_hex("10de:009d") == "0x009d10de"
    plan = generate_plist_patch_plan("1002:7249")
    assert plan["iopci_match_token"] == "0x72491002"
    assert plan["known_card"] is True
    assert "<key>IOPCIMatch</key>" in plan["plist_xml_snippet"]
    assert "0x72491002" in plan["plist_xml_snippet"]
    assert len(plan["pre_patch_checks"]) == 5
    # Verify read-only plist checker (direct, masked, missing)
    fd, tmp_pl = tempfile.mkstemp(suffix=".plist")
    try:
        os.write(fd, (
            "<dict><key>IOPCIMatch</key>"
            "<string>0x72491002 0x72401002&amp;0xfff0ffff</string></dict>"
        ).encode("utf-8"))
        os.close(fd)
        fd = -1
        c_dir = check_plist_for_match(tmp_pl, "0x72491002")
        assert c_dir["already_matched"] is True and c_dir["match_type"] == "direct"
        c_msk = check_plist_for_match(tmp_pl, "0x724b1002")
        assert c_msk["already_matched"] is True and c_msk["match_type"] == "masked"
        c_mis = check_plist_for_match(tmp_pl, "0x95881002")
        assert c_mis["already_matched"] is False and c_mis["match_type"] == "missing"
    finally:
        if fd >= 0:
            os.close(fd)
        if os.path.exists(tmp_pl):
            os.unlink(tmp_pl)
    # Invalid PCI ID rejected
    bad_ok = False
    try:
        make_iopci_match_hex("bad")
    except ValueError:
        bad_ok = True
    assert bad_ok, "expected ValueError on invalid PCI ID"
    print("GPU_AUDIT_SELFTEST: PASS (%d cards indexed, IOPCIMatch + Info.plist checker verified, 0 system writes)" % len(GPU_MATRIX))
    return 0


def main():
    op = optparse.OptionParser(usage="%prog [--pci-id VVVV:DDDD [--kext-plist PATH] | --list | --selftest]")
    op.add_option("--pci-id", default=None, help="Generate read-only Info.plist patch prep for PCI ID (e.g. 1002:7249 or 0x1002:0x7249)")
    op.add_option("--kext-plist", default=None, help="Optional Info.plist path to audit read-only against --pci-id")
    op.add_option("--list", action="store_true", default=False, help="Dump full GPU driver compatibility matrix JSON")
    op.add_option("--selftest", action="store_true", default=False, help="Run offline self-test")
    opts, _args = op.parse_args()
    if opts.selftest:
        return _selftest()
    if opts.pci_id:
        sys.stdout.write(json.dumps(generate_plist_patch_plan(opts.pci_id, kext_plist=opts.kext_plist), indent=2) + "\n")
        return 0
    out = {
        "tool": "audit_gpu_kexts_10_8_5.py",
        "version": VERSION,
        "release": "10.8.5 OFC (v2 RC1)",
        "architecture_rule": "xnu-ml-ppc-kt loads native PPC kexts ONLY (no Intel x86_64/Metal kexts).",
        "matrix": GPU_MATRIX,
    }
    sys.stdout.write(json.dumps(out, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
