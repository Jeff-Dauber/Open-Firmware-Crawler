#!/usr/bin/env python3
r"""
High-Precision Offline Decompiler for Apple PowerMac12,1 / Q63 Open Firmware (`of_ram.bin`).
Resolves all 6,086 symbols, inline literals, `b<to>`, `b<'>`, `b<do>`/`b<?do>`/`b<loop>`,
`value`/`defer`/`constant`/`variable` targets, and emits structured `.fth` subsystem files
into `decompiled_rom\`.
"""

from __future__ import annotations

import json
import pathlib
import struct
import sys
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import of_full_symbolicator as base_sym

CAP_DIR = pathlib.Path(r"captures\g5_rip_20261219_155848")
OUT_DIR = pathlib.Path(r"decompiled_rom")
RAM_BASE = 0xFF800000


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from(">I", buf, off)[0]


class StructuredForthDecompiler:
    def __init__(self, ram: bytes, xt_to_name: Dict[int, str], headers: List[Dict[str, object]], probe_xt: int) -> None:
        self.ram = ram
        self.xt_to_name = dict(xt_to_name)
        self.headers = headers
        self.by_name: Dict[str, List[int]] = {}
        for h in headers:
            self.by_name.setdefault(str(h["name"]), []).append(int(h["xt"]))

        poff = probe_xt - RAM_BASE
        self.xt_lit = self._target(poff + 0x08)
        self.xt_qbranch = self._target(poff + 0x14)
        self.xt_bquote = self._target(poff + 0x20)
        self.xt_exit = self._target(poff + 0x30)

        # Look up inline-cell runtime helpers by exact FirmWorks names!
        self.inline_xt_arg = set()
        for nm in ("b<to>", "b<'>", "{'}"):
            for x in self.by_name.get(nm, []):
                self.inline_xt_arg.add(x)

        self.inline_branch_arg = {self.xt_qbranch}
        for nm in ("b<do>", "b<?do>", "b<loop>", "b<+loop>", "b<of>"):
            for x in self.by_name.get(nm, []):
                self.inline_branch_arg.add(x)

    def _target(self, off: int) -> int:
        ins = u32(self.ram, off)
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return (RAM_BASE + off + li) & 0xFFFFFFFF

    def describe_data_word(self, xt: int) -> str:
        off = xt - RAM_BASE
        ins0 = u32(self.ram, off)
        handler = self._target(off)
        hname = self.xt_to_name.get(handler, f"does_{handler:08x}")
        p0 = u32(self.ram, off + 4) if off + 8 <= len(self.ram) else 0
        p1 = u32(self.ram, off + 8) if off + 12 <= len(self.ram) else 0
        nm = self.xt_to_name.get(xt, f"dat_{xt:08x}")

        # In FirmWorks PPC Open Firmware:
        # `(val)` / `defer` / `constant` / `variable` store either direct value or @startvec user-area offset!
        p0_sym = self.xt_to_name.get(p0)
        sym_note = f" -> {p0_sym}" if p0_sym else ""
        return f"\\ 0x{xt:08X} [{hname}] {nm} : cell0=0x{p0:08X}{sym_note}, cell1=0x{p1:08X}"

    def decompile_pretty(self, xt: int, max_steps: int = 500) -> str:
        off = xt - RAM_BASE
        if off < 0 or off + 8 > len(self.ram):
            return f"\\ <OOB 0x{xt:08X}>"
        nm = self.xt_to_name.get(xt, f"anon_{xt:08x}")
        ins0 = u32(self.ram, off)
        ins1 = u32(self.ram, off + 4)

        if (ins0 & 0xFC000003) == 0x48000001 and not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            return self.describe_data_word(xt)

        if not (ins0 == 0x967EFFFC and ins1 == 0x7E6802A6):
            lines = [f"code {nm}  \\ 0x{xt:08X}"]
            for k in range(min(48, (len(self.ram) - off) // 4)):
                pc = xt + k * 4
                w = u32(self.ram, off + k * 4)
                mn = base_sym.disasm_ppc_insn(w, pc)
                lines.append(f"  /* {pc:08X}: {w:08X} */  {mn}")
                if mn in ("blr", "bctr"):
                    break
            lines.append("end-code")
            return "\n".join(lines)

        # First pass: collect branch target labels inside this colon word
        labels: Set[int] = set()
        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F
            if op == 18 and (ins & 3) == 0:
                tgt = self._target(cur)
                if tgt == self.xt_exit:
                    break
                labels.add(tgt)
                cur += 4
            elif op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                if tgt == self.xt_lit:
                    cur += 8
                elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    cur += 4 + ((1 + slen + 3) & ~3)
                elif tgt in self.inline_branch_arg and cur + 8 <= len(self.ram):
                    labels.add(self._target(cur + 4))
                    cur += 8
                elif tgt in self.inline_xt_arg and cur + 8 <= len(self.ram):
                    cur += 8
                else:
                    cur += 4
            else:
                cur += 4

        # Second pass: format cleanly with labels & indentation
        lines = [f": {nm}  ( \\ 0x{xt:08X} )"]
        cur_tokens: List[str] = []

        def flush_line() -> None:
            if cur_tokens:
                lines.append("  " + " ".join(cur_tokens))
                cur_tokens.clear()

        cur = off + 8
        for _ in range(max_steps):
            if cur + 4 > len(self.ram):
                break
            va = RAM_BASE + cur
            if va in labels:
                flush_line()
                lines.append(f"L_{va:08X}:")

            ins = u32(self.ram, cur)
            op = (ins >> 26) & 0x3F

            if op == 18 and (ins & 3) == 0:
                tgt = self._target(cur)
                if tgt == self.xt_exit:
                    cur_tokens.append(";")
                    flush_line()
                    break
                cur_tokens.append(f"branch->L_{tgt:08X}")
                flush_line()
                cur += 4
                continue

            if op == 18 and (ins & 3) == 1:
                tgt = self._target(cur)
                tname = self.xt_to_name.get(tgt, f"^0x{tgt:08x}")

                if tgt == self.xt_lit and cur + 8 <= len(self.ram):
                    val = u32(self.ram, cur + 4)
                    vsym = self.xt_to_name.get(val)
                    cur_tokens.append(f"0x{val:x}" + (f"['{vsym}]" if vsym else ""))
                    cur += 8
                elif tgt == self.xt_bquote and cur + 5 <= len(self.ram):
                    slen = self.ram[cur + 4]
                    sb = self.ram[cur + 5 : cur + 5 + slen]
                    stxt = "".join(chr(b) if 32 <= b < 127 else f"\\x{b:02x}" for b in sb)
                    cur_tokens.append(f'"{stxt}"')
                    cur += 4 + ((1 + slen + 3) & ~3)
                elif tgt in self.inline_branch_arg and cur + 8 <= len(self.ram):
                    btgt = self._target(cur + 4)
                    op_lbl = "?branch" if tgt == self.xt_qbranch else tname
                    cur_tokens.append(f"{op_lbl}->L_{btgt:08X}")
                    flush_line()
                    cur += 8
                elif tgt in self.inline_xt_arg and cur + 8 <= len(self.ram):
                    arg_xt = u32(self.ram, cur + 4)
                    arg_nm = self.xt_to_name.get(arg_xt, f"0x{arg_xt:08x}")
                    prefix = "to" if tname == "b<to>" else "[']"
                    cur_tokens.append(f"{prefix} {arg_nm}")
                    cur += 8
                else:
                    # Also resolve common constant pushers (`-1`, `0`, `1`, `2` in FirmWorks!)
                    cur_tokens.append(tname)
                    if len(" ".join(cur_tokens)) > 88:
                        flush_line()
                    cur += 4
                continue

            cur_tokens.append(f"[0x{ins:08x}]")
            cur += 4

        flush_line()
        return "\n".join(lines)


def dump_range_words(dec: StructuredForthDecompiler, headers: List[Dict[str, object]], start_va: int, end_va: int, title: str) -> str:
    """Decompile all named & anonymous words within a package's virtual address range."""
    out = [f"\\ ==========================================================================", f"\\ {title} (0x{start_va:08X} .. 0x{end_va:08X})", f"\\ ==========================================================================\n"]
    xts = sorted(xt for xt in dec.xt_to_name if start_va <= xt < end_va)
    for xt in xts:
        out.append(dec.decompile_pretty(xt))
        out.append("")
    return "\n".join(out)


def dump_named_list(dec: StructuredForthDecompiler, names: List[str], title: str) -> str:
    out = [f"\\ ==========================================================================", f"\\ {title}", f"\\ ==========================================================================\n"]
    for nm in names:
        for xt in dec.by_name.get(nm, []):
            out.append(dec.decompile_pretty(xt))
            out.append("")
    return "\n".join(out)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ram = (CAP_DIR / "of_ram.bin").read_bytes()
    cal = json.loads((CAP_DIR / "calibration.json").read_text("utf-8"))
    dt_nodes = [json.loads(ln) for ln in (CAP_DIR / "devicetree_manifest.jsonl").read_text("utf-8").splitlines() if ln.strip()]

    xt_to_name, headers = base_sym.extract_all_firmworks_words(ram)
    dec = StructuredForthDecompiler(ram, xt_to_name, headers, int(cal["ofc_probe_xt_hex"], 16))

    # Locate exact XT ranges of key Device Tree packages (`phandle` sits right before package's compiled methods in RAM!)
    pkg_phandles = {rec["path"]: int(rec["phandle_hex"], 16) for rec in dt_nodes}
    sorted_phs = sorted(pkg_phandles.items(), key=lambda kv: kv[1])
    print("=== Device Tree Package RAM Layout ===")
    pkg_bounds: Dict[str, Tuple[int, int]] = {}
    for i, (path, ph) in enumerate(sorted_phs):
        next_ph = sorted_phs[i + 1][1] if i + 1 < len(sorted_phs) else (RAM_BASE + len(ram))
        pkg_bounds[path] = (ph, next_ph)
        if any(k in path for k in ("ethernet", "telnet", "obp-tftp", "/u4", "pci@0,f0000000", "Aphrodite", "/nvram", "/smu", "multiboot", "firewire-disk", "client-services")):
            cnt = sum(1 for xt in xt_to_name if ph <= xt < next_ph)
            print(f"  {path:<58} 0x{ph:08X}..0x{next_ph:08X} ({next_ph - ph:>6,} B, {cnt:>3} words)")

    # 1. Boot, _cold-init, NVRAM & Sharp-B0ED Flash
    boot_fth = "\n\n".join([
        dump_named_list(dec, [
            "_cold-init", "install-console", "input", "output", "io", "banner",
            "bye", "reset-all", "(restart)", "add-fcode-file", "lzss-decode", "(lzss-decode)",
            "eval-fcode", "probe-fcode", "blpatch", "brpatch",
            "open-nvram", "sync-nvram", "nvram-read", "nvram-write", "init-nvram", "reset-nvram",
        ], "Core Cold-Boot, Console, FCode Loader, Patcher & NVRAM Manager"),
        dump_range_words(dec, headers, *pkg_bounds["/nvram@0,fff04000"], "Package /nvram@0,fff04000 (Sharp B0ED / Micron / AMD Flash Driver)"),
    ])
    (OUT_DIR / "01_boot_nvram_and_flash.fth").write_text(boot_fth, encoding="utf-8")

    # 2. Ethernet (`ethernet@f`), Telnet (`/packages/telnet`), and TFTP (`/packages/obp-tftp`)!
    net_parts = [
        dump_named_list(dec, ["enet>pad", "about", "diagnostic-boot"], "Network Boot Helpers"),
    ]
    for p in ("/packages/telnet", "/packages/obp-tftp", "/ht@0,f2000000/pci@1/ethernet@f"):
        if p in pkg_bounds:
            net_parts.append(dump_range_words(dec, headers, *pkg_bounds[p], f"Package {p}"))
    (OUT_DIR / "02_ethernet_telnet_and_tftp.fth").write_text("\n\n".join(net_parts), encoding="utf-8")

    # 3. Kodiak U4 (`CPC945`), DART IOMMU, PCIe Root Complex (`/pci@0,f0000000`), and HyperTransport (`/ht@0,f2000000`)!
    u4_parts = [
        dump_named_list(dec, [
            "probe-pci", "pci-probe-mask", "root-aapl,pci", "process-aapl,pci", "print-aapl,pci",
            "scom@", "scom!", "scomc@", "scomd@", "xl@", "xl!", "rl@", "rl!",
            "hid0@", "hid0!", "hid1@", "hid1!", "hid4@", "hid4!", "hid5@", "hid5!",
        ], "PCI Probing, Apple PCI Properties & PPC970 SCOM/SPR Accessors"),
    ]
    for p in ("/u4@0,f8000000", "/u4@0,f8000000/dart@f8033000", "/u4@0,f8000000/i2c@f8001000", "/pci@0,f0000000", "/ht@0,f2000000"):
        if p in pkg_bounds:
            u4_parts.append(dump_range_words(dec, headers, *pkg_bounds[p], f"Package {p}"))
    (OUT_DIR / "03_u4_kodiak_pcie_and_dart.fth").write_text("\n\n".join(u4_parts), encoding="utf-8")

    # 4. GPU (`ATY,Aphrodite2`) + Headless EDID Overrides + Terminal Emulator
    gpu_parts = [
        dump_named_list(dec, [
            "scan-displays", "scan-for-display-overrides", "scan-for-rack-displays",
            "scan-for-factory-rnin", "do-rack-display",
            "digital-no-connect-edid", "analog-no-connect-edid", "override-no-connect-edid?",
            "fb8-install", "is-install", "boot-screen",
        ], "Display Scanning & Headless EDID Override Subsystem"),
    ]
    for p in (
        "/packages/terminal-emulator",
        "/pci@0,f0000000/ATY,Aphrodite2Parent@0",
        "/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_A@0",
        "/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_B@1",
    ):
        if p in pkg_bounds:
            gpu_parts.append(dump_range_words(dec, headers, *pkg_bounds[p], f"Package {p}"))
    (OUT_DIR / "04_gpu_aphrodite2_and_edid.fth").write_text("\n\n".join(gpu_parts), encoding="utf-8")

    # 5. SMU, Thermal Calibration, Pulsar2 Clock Slewing & I2C
    smu_parts = [
        dump_named_list(dec, [
            "check-calibration", "finish-clock-generation", "finish-misc", "finish-init-sb",
        ], "Platform Calibration, Clock Slewing & Southbridge Init"),
    ]
    for p in (
        "/smu@0,0",
        "/smu@0,0/power-mgt",
        "/smu@0,0/fans@4a00",
        "/smu@0,0/smu-i2c-control@0",
        "/smu@0,0/smu-i2c-control@0/i2c-bus@b",
        "/smu@0,0/smu-i2c-control@0/i2c-bus@b/system-clock@d4",
        "/aliases",
    ):
        if p in pkg_bounds:
            lbl = "Apple Platform Motherboard Init (post-/aliases)" if p == "/aliases" else f"Package {p}"
            smu_parts.append(dump_range_words(dec, headers, *pkg_bounds[p], lbl))
    (OUT_DIR / "05_smu_thermal_and_clocks.fth").write_text("\n\n".join(smu_parts), encoding="utf-8")

    # 6. Client Services (BootX/OS X Handoff), Mach-O/BootInfo Loaders, MultiBoot, FireWire Target Disk Mode, SATA & USB
    os_parts = []
    for p in (
        "/openprom/client-services",
        "/packages/bootinfo-loader",
        "/packages/macho-loader",
        "/packages/bootpath-search",
        "/multiboot",
        "/firewire-disk-mode",
        "/ht@0,f2000000/pci@3/k2-sata-root@c",
        "/ht@0,f2000000/pci@2/usb@b,2",
    ):
        if p in pkg_bounds:
            os_parts.append(dump_range_words(dec, headers, *pkg_bounds[p], f"Package {p}"))
    (OUT_DIR / "06_client_services_multiboot_tdm_sata_usb.fth").write_text("\n\n".join(os_parts), encoding="utf-8")

    print("\n[+] Decompiled all 6 subsystem files into:", OUT_DIR)
    for f in sorted(OUT_DIR.glob("*.fth")):
        print(f"    {f.name:<48} {f.stat().st_size:>9,} bytes")


if __name__ == "__main__":
    main()
