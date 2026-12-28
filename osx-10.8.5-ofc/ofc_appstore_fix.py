#!/usr/bin/env python
"""
ofc_appstore_fix.py v2.0.1 - OS X 10.8.5 App Store / storeagent Fix.

Root cause fixed:
  With com.apple.metadata.mds.plist quarantined (to prevent Spotlight thermal
  storms on G5 LCS hardware), CKSoftwareMap (root64 CommerceKit Pisa-135.34)
  and ISSoftwareMap wait forever on _mdSemaphore / _loadSemaphore for
  kMDQueryDidFinishNotification, stalling App Store & storeagent requests
  (including sign-in) with "timed out waiting for mdSemaphore".

Fix:
  Injects LC_LOAD_DYLIB /usr/local/ofc/ofc_commerce_mdfix.dylib into BOTH
  /usr/libexec/reroute/root64/System/Library/PrivateFrameworks/CommerceKit.framework/
  Versions/A/CommerceKit (covers App Store.app, storeagent, and all x86_64
  CommerceKit clients) AND .../Resources/storeagent (backing up both originals
  for --rollback).
  When com.apple.metadata.mds IS running, the shim delegates straight to the
  original _startMDQuery. When mds is offline, it marks _isLoaded=1 and
  signals _mdSemaphore / _loadSemaphore immediately.

Compatible with Python 2.6/2.7 and Python 3.x (pure stdlib).
"""
from __future__ import print_function

import gc
import json
import optparse
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile

VERSION = "2.0.1"

MDFIX_DYLIB_PATH = "/usr/local/ofc/ofc_commerce_mdfix.dylib"
R64_COMMERCEKIT = "/usr/libexec/reroute/root64/System/Library/PrivateFrameworks/CommerceKit.framework/Versions/A/CommerceKit"
R64_STOREAGENT = "/usr/libexec/reroute/root64/System/Library/PrivateFrameworks/CommerceKit.framework/Versions/A/Resources/storeagent"
STOREAGENT_PLIST = "/System/Library/LaunchAgents/com.apple.storeagent.plist"
APPSTORE_LOG = "/Users/user/Library/Logs/appstore.log"
BACKUP_DIR = "/var/db/ofc_appstore_backup"
BACKUP_CK = os.path.join(BACKUP_DIR, "CommerceKit.r64.orig")
BACKUP_SA = os.path.join(BACKUP_DIR, "storeagent.r64.orig")
BACKUP_PLIST = os.path.join(BACKUP_DIR, "com.apple.storeagent.plist.orig")
BAG_URL = "https://init.itunes.apple.com/bag.xml?ix=6"
CURL_CANDIDATES = ("/opt/ofc_ports/bin/curl", "/usr/local/bin/curl", "/usr/bin/curl")

LC_SEGMENT = 0x1
LC_LOAD_DYLIB = 0xC
LC_SEGMENT_64 = 0x19
MH_MAGIC_LE = 0xFEEDFACE
MH_MAGIC_BE = 0xCEFAEDFE
MH_MAGIC_64_LE = 0xFEEDFACF


def _to_str(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", "replace")
    return data


def _to_bytes(data):
    if isinstance(data, bytes):
        return data
    return data.encode("utf-8")


def _run_cmd(argv):
    gc_was_enabled = gc.isenabled()
    try:
        if gc_was_enabled:
            gc.disable()
        proc = subprocess.Popen(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, err = proc.communicate()
        return proc.returncode, _to_str(out or b""), _to_str(err or b"")
    except Exception:
        return 127, "", str(sys.exc_info()[1])
    finally:
        if gc_was_enabled:
            gc.enable()


def _parse_macho_header(data):
    """Return (endian, hdr_sz, ncmds, szcmds, min_sect, loaded_dylibs) or None."""
    if len(data) < 32:
        return None
    magic_le = struct.unpack("<I", data[:4])[0]
    if magic_le == MH_MAGIC_64_LE:
        endian, hdr_sz = "<", 32
    elif magic_le == MH_MAGIC_LE:
        endian, hdr_sz = "<", 28
    elif magic_le == MH_MAGIC_BE:
        endian, hdr_sz = ">", 28
    else:
        return None
    ncmds = struct.unpack(endian + "I", data[16:20])[0]
    szcmds = struct.unpack(endian + "I", data[20:24])[0]
    if hdr_sz + szcmds > len(data):
        return None
    pos = hdr_sz
    min_sect = len(data)
    dylibs = []
    for _ in range(ncmds):
        if pos + 8 > len(data):
            return None
        cmd, cmdsz = struct.unpack(endian + "II", data[pos:pos + 8])
        if cmdsz < 8 or pos + cmdsz > len(data):
            return None
        if cmd == LC_LOAD_DYLIB and cmdsz >= 24:
            str_off = struct.unpack(endian + "I", data[pos + 8:pos + 12])[0]
            if str_off < cmdsz:
                raw_s = data[pos + str_off:pos + cmdsz]
                nul = raw_s.find(b"\x00")
                if nul >= 0:
                    raw_s = raw_s[:nul]
                dylibs.append(_to_str(raw_s))
        elif cmd == LC_SEGMENT and cmdsz >= 56:
            nsects = struct.unpack(endian + "I", data[pos + 48:pos + 52])[0]
            for s in range(nsects):
                soff_pos = pos + 56 + s * 68 + 40
                if soff_pos + 4 <= len(data):
                    soff = struct.unpack(endian + "I", data[soff_pos:soff_pos + 4])[0]
                    if 0 < soff < min_sect:
                        min_sect = soff
        elif cmd == LC_SEGMENT_64 and cmdsz >= 72:
            nsects = struct.unpack(endian + "I", data[pos + 64:pos + 68])[0]
            for s in range(nsects):
                soff_pos = pos + 72 + s * 80 + 48
                if soff_pos + 4 <= len(data):
                    soff = struct.unpack(endian + "I", data[soff_pos:soff_pos + 4])[0]
                    if 0 < soff < min_sect:
                        min_sect = soff
        pos += cmdsz
    return endian, hdr_sz, ncmds, szcmds, min_sect, dylibs


def macho_has_load_dylib(path, dylib_path):
    if not os.path.isfile(path):
        return False
    fh = open(path, "rb")
    try:
        data = fh.read()
    finally:
        fh.close()
    parsed = _parse_macho_header(data)
    if not parsed:
        return False
    return dylib_path in parsed[5]


def macho_add_load_dylib(path, dylib_path):
    """Idempotently inject LC_LOAD_DYLIB into a thin Mach-O binary if header pad permits."""
    fh = open(path, "rb")
    try:
        orig_bytes = fh.read()
    finally:
        fh.close()
    parsed = _parse_macho_header(orig_bytes)
    if not parsed:
        return {"ok": False, "error": "unsupported_macho"}
    endian, hdr_sz, ncmds, szcmds, min_sect, dylibs = parsed
    if dylib_path in dylibs:
        return {"ok": True, "already_present": True}

    name_bytes = _to_bytes(dylib_path) + b"\x00"
    align = 8 if hdr_sz == 32 else 4
    cmdsz = (24 + len(name_bytes) + align - 1) & ~(align - 1)
    pad = min_sect - (hdr_sz + szcmds)
    if pad < cmdsz:
        return {"ok": False, "error": "insufficient_header_pad", "pad": pad, "need": cmdsz}

    lc_bytes = struct.pack(endian + "IIIIII", LC_LOAD_DYLIB, cmdsz, 24, 2, 0x00010000, 0x00010000) + name_bytes + (b"\x00" * (cmdsz - 24 - len(name_bytes)))
    ins_off = hdr_sz + szcmds
    mv_out = orig_bytes[:16] + struct.pack(endian + "II", ncmds + 1, szcmds + cmdsz) + orig_bytes[24:ins_off] + lc_bytes + orig_bytes[ins_off + cmdsz:]

    st = os.stat(path)
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp_p = tempfile.mkstemp(prefix=".ofc_macho_", dir=parent)
    try:
        try:
            mv = mv_out
            pos = 0
            while pos < len(mv):
                n = os.write(fd, mv[pos:])
                if n <= 0:
                    raise IOError("short write")
                pos += n
        finally:
            os.close(fd)
        os.chmod(tmp_p, st.st_mode & 0o7777)
        if hasattr(os, "chown"):
            try:
                os.chown(tmp_p, st.st_uid, st.st_gid)
            except OSError:
                pass
        if os.name == "nt" and os.path.exists(path):
            os.unlink(path)
        os.rename(tmp_p, path)
    except Exception:
        if os.path.exists(tmp_p):
            try:
                os.unlink(tmp_p)
            except OSError:
                pass
        raise
    return {"ok": True, "already_present": False, "cmdsz": cmdsz, "pad_remaining": pad - cmdsz}


def probe_bag_http(runner=_run_cmd, skip_network=False):
    if skip_network:
        return None
    for cand in CURL_CANDIDATES:
        if os.path.isfile(cand):
            rc, out, _ = runner([cand, "-sS", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "10", BAG_URL])
            if rc == 0 and out.strip().isdigit():
                return int(out.strip())
    return None


def get_status(
    storeagent_path=R64_STOREAGENT,
    commercekit_path=R64_COMMERCEKIT,
    dylib_path=MDFIX_DYLIB_PATH,
    backup_sa=BACKUP_SA,
    backup_ck=BACKUP_CK,
    skip_network=False,
    http_probe_fn=None,
    runner=_run_cmd,
):
    dylib_ok = os.path.isfile(dylib_path)
    ck_patched_ok = macho_has_load_dylib(commercekit_path, dylib_path) if commercekit_path else True
    patched_ok = macho_has_load_dylib(storeagent_path, dylib_path)
    backup_ok = os.path.isfile(backup_sa)
    backup_ck_ok = os.path.isfile(backup_ck) if commercekit_path else True
    bag_http = http_probe_fn() if http_probe_fn is not None else probe_bag_http(runner=runner, skip_network=skip_network)
    failed = []
    if not dylib_ok:
        failed.append("dylib_missing")
    if commercekit_path and not ck_patched_ok:
        failed.append("commercekit_not_patched")
    if not patched_ok:
        failed.append("storeagent_not_patched")
    if bag_http is not None and bag_http != 200:
        failed.append("bag_http")
    return {
        "ok": (len(failed) == 0),
        "version": VERSION,
        "dylib_present": dylib_ok,
        "commercekit_patched": ck_patched_ok,
        "storeagent_patched": patched_ok,
        "backup_exists": backup_ok,
        "backup_ck_exists": backup_ck_ok,
        "bag_http": bag_http,
        "failed": failed,
    }


def _backup_and_patch(target_path, backup_path, dylib_path, backup_dir):
    if not os.path.isdir(backup_dir):
        os.makedirs(backup_dir)
    if not os.path.isfile(backup_path):
        shutil.copyfile(target_path, backup_path)
        os.chmod(backup_path, 0o600)
    return macho_add_load_dylib(target_path, dylib_path)


def _restore_from_backup(target_path, backup_path):
    if not os.path.isfile(backup_path):
        return False
    st = os.stat(target_path) if os.path.isfile(target_path) else None
    shutil.copyfile(backup_path, target_path)
    if st is not None:
        os.chmod(target_path, st.st_mode & 0o7777)
        if hasattr(os, "chown"):
            try:
                os.chown(target_path, st.st_uid, st.st_gid)
            except OSError:
                pass
    return True


def apply_fix(
    storeagent_path=R64_STOREAGENT,
    commercekit_path=R64_COMMERCEKIT,
    dylib_path=MDFIX_DYLIB_PATH,
    backup_dir=BACKUP_DIR,
    backup_sa=BACKUP_SA,
    backup_ck=BACKUP_CK,
    skip_restart=False,
    skip_network=False,
    http_probe_fn=None,
    runner=_run_cmd,
):
    if not os.path.isfile(dylib_path):
        return {"ok": False, "error": "missing_dylib", "dylib_path": dylib_path}
    if commercekit_path and not os.path.isfile(commercekit_path):
        return {"ok": False, "error": "missing_commercekit", "commercekit_path": commercekit_path}
    if not os.path.isfile(storeagent_path):
        return {"ok": False, "error": "missing_storeagent", "storeagent_path": storeagent_path}
    ck_res = None
    if commercekit_path:
        ck_res = _backup_and_patch(commercekit_path, backup_ck, dylib_path, backup_dir)
        if not ck_res.get("ok"):
            return ck_res
    sa_res = _backup_and_patch(storeagent_path, backup_sa, dylib_path, backup_dir)
    if not sa_res.get("ok"):
        return sa_res
    if not skip_restart:
        runner(["/usr/bin/killall", "-TERM", "storeagent"])
    st = get_status(
        storeagent_path=storeagent_path,
        commercekit_path=commercekit_path,
        dylib_path=dylib_path,
        backup_sa=backup_sa,
        backup_ck=backup_ck,
        skip_network=skip_network,
        http_probe_fn=http_probe_fn,
        runner=runner,
    )
    st["patch_detail"] = sa_res
    if ck_res is not None:
        st["commercekit_patch_detail"] = ck_res
    return st


def rollback_fix(
    storeagent_path=R64_STOREAGENT,
    commercekit_path=R64_COMMERCEKIT,
    backup_sa=BACKUP_SA,
    backup_ck=BACKUP_CK,
    skip_restart=False,
    runner=_run_cmd,
):
    restored = []
    if _restore_from_backup(storeagent_path, backup_sa):
        restored.append(storeagent_path)
    if commercekit_path and _restore_from_backup(commercekit_path, backup_ck):
        restored.append(commercekit_path)
    if not restored:
        return {"ok": False, "error": "backup_missing"}
    if not skip_restart:
        runner(["/usr/bin/killall", "-TERM", "storeagent"])
    return {"ok": True, "restored": restored}


def _make_fake_macho_64():
    """Minimal thin x86_64 Mach-O header with 1 LC_SEGMENT_64 and 192B free pad."""
    hdr = struct.pack("<IIIIIIII", MH_MAGIC_64_LE, 0x01000007, 3, 2, 1, 152, 0, 0)
    seg = struct.pack("<II", LC_SEGMENT_64, 152) + (b"\x00" * 56) + struct.pack("<I", 1) + (b"\x00" * 52) + struct.pack("<I", 512) + (b"\x00" * 28)
    buf = hdr + seg
    return buf + (b"\x00" * (4096 - len(buf)))


def _run_selftest():
    td = tempfile.mkdtemp(prefix="ofc_as_self_")
    try:
        sa = os.path.join(td, "storeagent")
        ck = os.path.join(td, "CommerceKit")
        dy = os.path.join(td, "mdfix.dylib")
        bdir = os.path.join(td, "bak")
        bsa = os.path.join(bdir, "storeagent.orig")
        bck = os.path.join(bdir, "CommerceKit.orig")
        open(sa, "wb").write(_make_fake_macho_64())
        open(ck, "wb").write(_make_fake_macho_64())
        open(dy, "wb").write(b"fake")
        res = apply_fix(
            storeagent_path=sa,
            commercekit_path=ck,
            dylib_path=dy,
            backup_dir=bdir,
            backup_sa=bsa,
            backup_ck=bck,
            skip_restart=True,
            skip_network=True,
            http_probe_fn=lambda: 200,
        )
        assert res["ok"] is True and res["storeagent_patched"] is True and res["commercekit_patched"] is True, res
        # Idempotent second call
        res2 = macho_add_load_dylib(sa, dy)
        assert res2["ok"] is True and res2["already_present"] is True, res2
        res3 = macho_add_load_dylib(ck, dy)
        assert res3["ok"] is True and res3["already_present"] is True, res3
        # Rollback restores unpatched originals
        rb = rollback_fix(storeagent_path=sa, commercekit_path=ck, backup_sa=bsa, backup_ck=bck, skip_restart=True)
        assert rb["ok"] is True
        assert not macho_has_load_dylib(sa, dy)
        assert not macho_has_load_dylib(ck, dy)
        print("[PASS] ofc_appstore_fix.py --selftest OK")
        return 0
    finally:
        shutil.rmtree(td)


def main(argv=None):
    parser = optparse.OptionParser(version="ofc_appstore_fix {0}".format(VERSION))
    parser.add_option("--status", action="store_true", dest="do_status", default=False)
    parser.add_option("--apply", action="store_true", dest="do_apply", default=False)
    parser.add_option("--rollback", action="store_true", dest="do_rollback", default=False)
    parser.add_option("--selftest", action="store_true", dest="do_selftest", default=False)
    parser.add_option("--no-network", action="store_true", dest="no_network", default=False)
    opts, _ = parser.parse_args(argv)

    if opts.do_selftest:
        return _run_selftest()
    if opts.do_rollback:
        res = rollback_fix()
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1
    if opts.do_apply:
        res = apply_fix(skip_network=opts.no_network)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1
    res = get_status(skip_network=opts.no_network)
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
