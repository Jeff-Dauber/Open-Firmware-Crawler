#!/usr/bin/env python3
r"""
OFC Track 2 (`stage_ppc_devtools_and_kext_sdk.py`) — PPC-Native Devtools &
Darwin 12.5.0 (`10.8.5-OFC1`) Kext SDK Staging Tool with Hard Brick-Trap Gate.

Strictly offline by default (zero network/SSH/live touches unless explicitly
invoked by an operator on the target machine).

Safety Gate (ENFORCED & TESTED IN `--selftest`):
  - REFUSES `-target /` on Darwin 12 (`10.8.5-OFC1`) for `DevSDK.pkg`,
    `DeveloperToolsSystem.pkg`, or full `XcodeTools.mpkg` because Leopard
    `DevSDK.pkg` overwrites `/usr/include` and `/usr/lib/*.dylib` symlinks
    with Darwin 9 `libSystem.B.dylib` stubs and BRICKS 10.8.5 userland!
  - Full Xcode 3.1.4 install is allowed ONLY on `/Volumes/G5Quad` (10.5.8).
  - On `10.8.5-OFC1`, packages are expanded via `pkgutil --expand` + `pax`
    strictly into isolated `/Developer_PPC` and `/Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk`.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any, Dict, List

HERE_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = HERE_DIR.parent
PACK_DIR = ROOT_DIR / "sdk" / "ppc_native_pack"

# Period Apple PowerPC & Darwin 12.5.0 source manifest (no personal paths/secrets)
PACKAGE_MANIFEST: List[Dict[str, Any]] = [
    {
        "id": "xcode_3_1_4",
        "filename": "xcode314_2809_developerdvd.dmg",
        "role": "Final native PowerPC Xcode (gcc-4.0 build 5493, gcc-4.2 build 5577, llvm-gcc-4.2, cctools, gdb, SDKs)",
        "subpackages": [
            "Packages/DeveloperToolsCLI.pkg",
            "Packages/gcc4.0.pkg",
            "Packages/gcc4.2.pkg",
            "Packages/llvm-gcc4.2.pkg",
            "Packages/MacOSX10.5.sdk.pkg",
            "Packages/MacOSX10.4.Universal.sdk.pkg",
            "Packages/MacOSX10.3.9.sdk.pkg",
            "Packages/CoreAudioSDK.pkg",
            "Packages/OpenGLApps.pkg",
            "Packages/FireWireSDK.pkg",
        ],
        "forbidden_on_darwin12_root": [
            "DevSDK.pkg",
            "DeveloperToolsSystem.pkg",
            "XcodeTools.mpkg",
        ],
    },
    {
        "id": "chud_4_6_2",
        "filename": "Packages/CHUD.pkg",
        "role": "Shark, Saturn, Amber, Reggie SE, Hardware Prefs (PPC970MP MMCR0/1/A + PMC1..8 profiling)",
        "target_policy": "full_install_10_5_8_only_do_not_load_kext_on_darwin12",
    },
    {
        "id": "xnu_darwin12_headers",
        "filename": "xnu-2050.24.15.tar.gz",
        "role": "Darwin 12.5.0 Kernel.framework/Headers & PrivateHeaders for /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk",
        "target_policy": "extract_headers_into_isolated_sdk_only",
    },
    {
        "id": "macports_ppc",
        "filename": "MacPorts-PowerPC (macos-powerpc.org binary cache)",
        "role": "Prebuilt binary git, curl, cctools, openssl, ffmpeg deps with minimal thermal compile load",
        "target_policy": "prefix_opt_local_only",
    },
]

FORBIDDEN_DARWIN12_ROOT_PKGS = {
    "devsdk.pkg",
    "developertoolssystem.pkg",
    "xcodetools.mpkg",
}


def validate_install_action(pkg_name: str, target_mount: str, target_darwin_major: int) -> None:
    """
    HARD SAFETY GATE: raises RuntimeError if an older Darwin 9 SDK/system
    installer targets `/` on Darwin 12 (`10.8.5-OFC1`).
    """
    base = pkg_name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    norm_target = target_mount.rstrip("/") or "/"
    if target_darwin_major >= 12 and norm_target == "/" and base in FORBIDDEN_DARWIN12_ROOT_PKGS:
        raise RuntimeError(
            f"SAFETY GATE BLOCKED: refusing to install {pkg_name!r} onto -target / "
            f"on Darwin {target_darwin_major} (10.8.5-OFC1)! Leopard DevSDK overwrites "
            "/usr/include and /usr/lib/*.dylib with Darwin 9 stubs and bricks userland."
        )


def generate_install_plan(dmg_path: str = "/path/to/xcode314_2809_developerdvd.dmg") -> Dict[str, Any]:
    """Generate exact non-destructive staging command plan for dual-boot PowerMac11,2."""
    leopard_cmds = [
        f'hdiutil attach -nobrowse "{dmg_path}"',
        'sudo installer -pkg "/Volumes/Xcode Tools/Packages/DeveloperToolsCLI.pkg" -target /Volumes/G5Quad',
        'sudo installer -pkg "/Volumes/Xcode Tools/Packages/gcc4.0.pkg" -target /Volumes/G5Quad',
        'sudo installer -pkg "/Volumes/Xcode Tools/Packages/gcc4.2.pkg" -target /Volumes/G5Quad',
        'sudo installer -pkg "/Volumes/Xcode Tools/Packages/MacOSX10.5.sdk.pkg" -target /Volumes/G5Quad',
        'sudo installer -pkg "/Volumes/Xcode Tools/Packages/CHUD.pkg" -target /Volumes/G5Quad',
        'hdiutil detach "/Volumes/Xcode Tools"',
    ]
    darwin12_isolated_cmds = [
        "sudo mkdir -p /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework",
        f'hdiutil attach -nobrowse "{dmg_path}"',
        'pkgutil --expand "/Volumes/Xcode Tools/Packages/DeveloperToolsCLI.pkg" /tmp/ofc_xc_cli',
        "(cd /Developer_PPC && sudo pax -rz -f /tmp/ofc_xc_cli/Payload)",
        'pkgutil --expand "/Volumes/Xcode Tools/Packages/gcc4.0.pkg" /tmp/ofc_xc_gcc40',
        "(cd /Developer_PPC && sudo pax -rz -f /tmp/ofc_xc_gcc40/Payload)",
        'pkgutil --expand "/Volumes/Xcode Tools/Packages/MacOSX10.5.sdk.pkg" /tmp/ofc_xc_sdk105',
        "(cd /Developer_PPC && sudo pax -rz -f /tmp/ofc_xc_sdk105/Payload)",
        "sudo rm -rf /tmp/ofc_xc_cli /tmp/ofc_xc_gcc40 /tmp/ofc_xc_sdk105",
        'hdiutil detach "/Volumes/Xcode Tools"',
        "# Populate MacOSX10.8.5-OFC1-Kext.sdk Headers/PrivateHeaders from xnu-2050.24.15 (preserving 58 IOService slots 6..63)",
        "# NEVER install DevSDK.pkg, DeveloperToolsSystem.pkg, or XcodeTools.mpkg to -target / on Darwin 12!",
    ]
    return {
        "manifest_count": len(PACKAGE_MANIFEST),
        "packages": PACKAGE_MANIFEST,
        "plan_10_5_8_leopard": leopard_cmds,
        "plan_10_8_5_ofc1_isolated": darwin12_isolated_cmds,
        "sdk_pack_dir": str(PACK_DIR),
    }


def check_pack_files() -> Dict[str, Any]:
    required = [
        PACK_DIR / "OFCProbeKext" / "Info.plist",
        PACK_DIR / "OFCProbeKext" / "OFCProbeKext.h",
        PACK_DIR / "OFCProbeKext" / "OFCProbeKext.cpp",
        PACK_DIR / "OFCProbeKext" / "Makefile",
        PACK_DIR / "mozglue_shim" / "libofc_mozglue_shim.c",
        PACK_DIR / "mozglue_shim" / "Makefile",
        PACK_DIR / "ffmpeg_altivec" / "build_libavcodec61_g5_altivec.sh",
    ]
    present = [str(p.relative_to(ROOT_DIR)).replace("\\", "/") for p in required if p.exists()]
    missing = [str(p.relative_to(ROOT_DIR)).replace("\\", "/") for p in required if not p.exists()]
    return {"passed": len(missing) == 0, "present": present, "missing": missing}


def run_selftest() -> int:
    # 1. Verify HARD SAFETY GATE rejects all 3 brick-trap packages on Darwin 12 `-target /`
    blocked = 0
    for bad_pkg in ("DevSDK.pkg", "DeveloperToolsSystem.pkg", "XcodeTools.mpkg"):
        try:
            validate_install_action(bad_pkg, "/", 12)
            print(f"[FAIL] Safety gate did NOT block {bad_pkg} on Darwin 12 /!")
            return 1
        except RuntimeError:
            blocked += 1

    # 2. Verify allowed paths pass cleanly
    validate_install_action("DeveloperToolsCLI.pkg", "/Volumes/G5Quad", 9)
    validate_install_action("DevSDK.pkg", "/Volumes/G5Quad", 9)
    validate_install_action("DeveloperToolsCLI.pkg", "/Developer_PPC", 12)

    # 3. Verify plan generation & sdk/ppc_native_pack completeness
    plan = generate_install_plan()
    assert plan["manifest_count"] == 4
    assert any("pax -rz" in c for c in plan["plan_10_8_5_ofc1_isolated"])
    pack = check_pack_files()
    assert pack["passed"], f"Missing pack files: {pack['missing']}"

    print(f"[TRACK-2 SELFTEST] Safety Gate: blocked {blocked}/3 brick-trap pkgs on Darwin 12 /")
    print(f"[TRACK-2 SELFTEST] Manifest   : {plan['manifest_count']} period sources OK")
    print(f"[TRACK-2 SELFTEST] Source Pack: {len(pack['present'])}/7 files present & verified")
    print("[SELFTEST] PASS")
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage PPC-native devtools & Darwin 12.5.0 kext SDK safely.")
    parser.add_argument("--selftest", action="store_true", help="Run offline safety gate & source-pack verification.")
    parser.add_argument("--plan", action="store_true", help="Print safe JSON staging plan.")
    parser.add_argument("--stage", action="store_true", help="Validate explicit --pkg/--target/--darwin-major action.")
    parser.add_argument("--pkg", default="", help="Package filename for --stage validation.")
    parser.add_argument("--target", default="/Developer_PPC", help="Target mount/dir for --stage.")
    parser.add_argument("--darwin-major", type=int, default=12, help="Target Darwin major version (9 or 12).")
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()
    if args.plan:
        print(json.dumps(generate_install_plan(), indent=2))
        return 0
    if args.stage:
        if not args.pkg:
            print("[ERROR] --stage requires --pkg", file=sys.stderr)
            return 2
        validate_install_action(args.pkg, args.target, args.darwin_major)
        print(f"[OK] Action permitted: {args.pkg} -> {args.target} (Darwin {args.darwin_major})")
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
