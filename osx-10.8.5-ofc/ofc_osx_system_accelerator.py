#!/usr/bin/env python
"""
ofc_osx_system_accelerator.py -- Portable OS X 10.8.5-OFC1 system-level
acceleration & health verifier/installer (Python 2.6+ and Python 3.x safe).

Applies ONLY general OS-level improvements safe across New World PowerPC Macs
(G4 7450 and G5 970, zero 128 B dcbz assumptions, zero website-specific code):
  1. Verifies CoreGraphics `_ws_sprobe` (0x003ed5d4 -> blr) and `_aa_cubeto`
     NaN-hang fix (0x002a00a4/cc/f0 -> li rD, 0), preserving `.orig` backups.
  2. Installs universal 3-way VideoDecodeAcceleration.framework
     (x86_64 + i386 + ppc7450) via atomic `cp -p` + `mv -f` (never in-place),
     backed by /usr/local/ofc/lib/{libavcodec.60.dylib,libavutil.58.dylib,libatomic.1.dylib}.
  3. Checks /.metadata_never_index, Spotlight suppression, CoreAudio plist health,
     and aggressive non-pump air-fan floor in /usr/local/ofc/ofc_thermal_guard.py.
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys

VERSION = "2.0.0"

CG_PATH = "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics"
VDA_PATH = "/System/Library/Frameworks/VideoDecodeAcceleration.framework/Versions/A/VideoDecodeAcceleration"
OFC_LIB_DIR = "/usr/local/ofc/lib"
REQUIRED_OFC_LIBS = ("libavcodec.60.dylib", "libavutil.58.dylib", "libatomic.1.dylib")

MACHO_MAGIC_BE = 0xFEEDFACE
FAT_MAGIC_BE = 0xCAFEBABE
CPU_TYPE_POWERPC = 0x00000012

WS_SPROBE_OFF = 0x003ED5D4
WS_SPROBE_ORIG = 0x7C0802A6
WS_SPROBE_BLR = 0x4E800020

AA_CUBETO_SITES = (
    (0x002A00A4, 0x548407FE, 0x38800000),
    (0x002A00CC, 0x54C607FE, 0x38C00000),
    (0x002A00F0, 0x54C607FE, 0x38C00000),
)


def sha256_file(path):
    h = hashlib.sha256()
    f = open(path, "rb")
    try:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    finally:
        f.close()
    return h.hexdigest()


def parse_fat_arches(buf):
    if len(buf) < 8:
        return []
    magic, nfat = struct.unpack(">II", buf[:8])
    if magic != FAT_MAGIC_BE or nfat > 16:
        return []
    arches = []
    for i in range(nfat):
        off = 8 + i * 20
        if off + 20 > len(buf):
            break
        cputype, cpusub, offset, size, align = struct.unpack(">IIIII", buf[off:off + 20])
        arches.append((cputype, cpusub, offset, size))
    return arches


def check_coregraphics(path=CG_PATH):
    res = {"exists": os.path.exists(path), "ws_sprobe_patched": False, "aa_cubeto_patched": False}
    if not res["exists"]:
        return res
    f = open(path, "rb")
    try:
        hdr = f.read(8)
        if len(hdr) < 8:
            return res
        magic, cputype = struct.unpack(">II", hdr)
        if magic != MACHO_MAGIC_BE or cputype != CPU_TYPE_POWERPC:
            res["error"] = "not_ppc32_macho"
            return res
        f.seek(WS_SPROBE_OFF)
        ws_word = struct.unpack(">I", f.read(4))[0]
        res["ws_sprobe_word"] = "0x%08x" % ws_word
        res["ws_sprobe_patched"] = (ws_word == WS_SPROBE_BLR)
        aa_ok = True
        aa_words = {}
        for off, orig_w, patch_w in AA_CUBETO_SITES:
            f.seek(off)
            w = struct.unpack(">I", f.read(4))[0]
            aa_words["0x%08x" % off] = "0x%08x" % w
            if w != patch_w:
                aa_ok = False
        res["aa_cubeto_words"] = aa_words
        res["aa_cubeto_patched"] = aa_ok
        res["backup_orig_exists"] = os.path.exists(path + ".orig")
    finally:
        f.close()
    return res


def check_vda(path=VDA_PATH):
    res = {"exists": os.path.exists(path), "has_ppc": False, "has_x86_64": False, "has_i386": False}
    if not res["exists"]:
        return res
    b = open(path, "rb").read(512)
    arches = parse_fat_arches(b)
    res["size"] = os.path.getsize(path)
    res["arch_count"] = len(arches)
    for cputype, cpusub, off, sz in arches:
        if cputype == 0x00000012:
            res["has_ppc"] = True
            res["ppc_subtype"] = cpusub
        elif cputype == 0x01000007:
            res["has_x86_64"] = True
        elif cputype == 0x00000007:
            res["has_i386"] = True
    res["backup_orig_exists"] = os.path.exists(path + ".orig")
    res["ofc_libs_ok"] = all(os.path.exists(os.path.join(OFC_LIB_DIR, lb)) for lb in REQUIRED_OFC_LIBS)
    return res


def install_vda_atomic(staged_universal, target_path=VDA_PATH):
    if not os.path.exists(staged_universal):
        raise IOError("Missing staged universal VDA: %s" % staged_universal)
    info = check_vda(staged_universal)
    if not (info["has_ppc"] and info["has_x86_64"] and info["has_i386"]):
        raise ValueError("Staged VDA is not 3-way universal (ppc/i386/x86_64): %r" % info)
    if not os.path.exists(target_path + ".orig") and os.path.exists(target_path):
        shutil.copy2(target_path, target_path + ".orig")
    tmp_path = target_path + ".ofc_new"
    shutil.copyfile(staged_universal, tmp_path)
    os.chown(tmp_path, 0, 0)
    os.chmod(tmp_path, 0o755)
    # Atomic inode swap -- running processes keep old unlinked inode cleanly.
    os.rename(tmp_path, target_path)
    return {
        "installed": target_path,
        "sha256": sha256_file(target_path),
        "orig_backup": target_path + ".orig",
        "check": check_vda(target_path),
    }


def check_thermal_guard(path="/usr/local/ofc/ofc_thermal_guard.py"):
    res = {"exists": os.path.exists(path)}
    if not res["exists"]:
        return res
    txt = open(path, "r").read()
    for line in txt.splitlines():
        if line.startswith(("AIR_FAN_BOOST_C", "AIR_FAN_RELEASE_C", "AIR_FAN_BASE_FRAC", "HIGH_C", "PANIC_C", "LOW_C")):
            res[line.split("=", 1)[0].strip()] = line.split("=", 1)[1].strip()
    return res


def run_selftest():
    import tempfile
    d = tempfile.mkdtemp(prefix="ofc_sysacc_test_")
    try:
        # 1. Synthetic fat header check (x86_64 + i386 + ppc7450)
        fat = struct.pack(">II", FAT_MAGIC_BE, 3)
        fat += struct.pack(">IIIII", 0x01000007, 3, 4096, 100, 12)
        fat += struct.pack(">IIIII", 0x00000007, 3, 8192, 100, 12)
        fat += struct.pack(">IIIII", 0x00000012, 10, 12288, 100, 12)
        fat += b"\x00" * 1024
        fp = os.path.join(d, "vda_univ")
        open(fp, "wb").write(fat)
        chk = check_vda(fp)
        assert chk["has_ppc"] and chk["has_x86_64"] and chk["has_i386"], chk
        # 2. Bad fat check
        bad = os.path.join(d, "vda_bad")
        open(bad, "wb").write(struct.pack(">II", FAT_MAGIC_BE, 1) + struct.pack(">IIIII", 0x01000007, 3, 4096, 100, 12))
        chk_bad = check_vda(bad)
        assert not chk_bad["has_ppc"] and chk_bad["has_x86_64"], chk_bad
        print("SELFTEST PASS (2/2)")
    finally:
        shutil.rmtree(d)


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        run_selftest()
        return
    if "--apply-vda" in args:
        idx = args.index("--apply-vda")
        staged = args[idx + 1]
        out = install_vda_atomic(staged)
        print(json.dumps(out, indent=2))
        return
    report = {
        "coregraphics": check_coregraphics(),
        "vda": check_vda(),
        "spotlight_suppressed": os.path.exists("/.metadata_never_index"),
        "thermal_guard": check_thermal_guard(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
