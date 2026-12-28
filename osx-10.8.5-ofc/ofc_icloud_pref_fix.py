#!/usr/bin/env python
"""
ofc_icloud_pref_fix.py v2.0.1 - OS X 10.8.5 iCloud Sign-In Stage-1 & Stage-2 Fix.

Fixes two independent blockers on PowerMac11,2 10.8.5-OFC2:
  Stage 1 (rdar://11283627 XPC client signature gate):
    Unsigned System Preferences.app triggers com.apple.iCloudHelper
    +[AOSConfig isClientValidationEnabled], reading ClientValidationEnabled
    from com.apple.AOSKit (defaults to true) and returning
    "Unauthorized client error". Fixed by setting ClientValidationEnabled=false
    across AnyUser, ByHost, and console-user preference domains.

  Stage 2 (Missing FairPlay NAC symbols -> dyld SIGTRAP):
    ML-PPC rebuilt AOSKit.framework (ppc) without Apple's closed-source
    libnac.a, leaving _KxmB0CKvgWt, _nDYmeMqvWb, and _t1BoNctgaUu66 as
    unresolved dynamic_lookup symbols. During credential submission,
    com.apple.iCloudHelper hits _KxmB0CKvgWt (0x0001a88c) and crashes with
    Trace/BPT trap: 5 (SIGTRAP) -> XPC_TYPE_ERROR [Connection interrupted]
    (silent spinner failure, zero login HTTP request sent to Apple).
    Fixed by injecting LC_LOAD_DYLIB /usr/local/ofc/ofc_aos_nac_shim.dylib
    into com.apple.iCloudHelper (with full original backup for --rollback).

Compatible with Python 2.6/2.7 and Python 3.x (pure stdlib + optional ctypes).
"""
from __future__ import print_function

import ctypes
import gc
import json
import optparse
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

VERSION = "2.0.1"

PREF_DOMAIN = "com.apple.AOSKit"
PREF_KEY = "ClientValidationEnabled"
LOG_LEVEL_KEY = "com.apple.AOSKit.LogLevel"
BACKUP_PATH = "/var/db/ofc_icloud_pref_backup.json"
HELPER_BIN_PATH = "/System/Library/PrivateFrameworks/AOSKit.framework/Versions/A/XPCServices/com.apple.iCloudHelper.xpc/Contents/MacOS/com.apple.iCloudHelper"
HELPER_BACKUP_DIR = "/var/db/ofc_icloud_backup"
HELPER_BACKUP_PATH = os.path.join(HELPER_BACKUP_DIR, "com.apple.iCloudHelper.orig")
NAC_SHIM_PATH = "/usr/local/ofc/ofc_aos_nac_shim.dylib"
DAEMON_PLIST_PATH = "/Library/LaunchDaemons/com.ofc.icloudpref.plist"
SETUP_INIT_URL = "https://setup.icloud.com/configurations/init?context=settings"
CURL_CANDIDATES = ("/opt/ofc_ports/bin/curl", "/usr/local/bin/curl", "/usr/bin/curl")

LC_SEGMENT = 0x1
LC_LOAD_DYLIB = 0xC
LC_SEGMENT_64 = 0x19
MH_MAGIC_LE = 0xFEEDFACE
MH_MAGIC_BE = 0xCEFAEDFE
MH_MAGIC_64_LE = 0xFEEDFACF

LAUNCHD_PLIST_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ofc.icloudpref</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python</string>
        <string>/usr/local/ofc/ofc_icloud_pref_fix.py</string>
        <string>--apply</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>/var/log/ofc_icloud_pref_fix.log</string>
    <key>StandardErrorPath</key>
    <string>/var/log/ofc_icloud_pref_fix.log</string>
</dict>
</plist>
"""

UUID_RE = re.compile(r'"IOPlatformUUID"\s*=\s*"([0-9A-Fa-f-]{36})"')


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


def _read_plist(path, runner=_run_cmd):
    if not os.path.isfile(path):
        return {}
    fh = open(path, "rb")
    try:
        raw = fh.read()
    finally:
        fh.close()
    if raw.startswith(b"bplist"):
        rc, out, _ = runner(["/usr/bin/plutil", "-convert", "xml1", "-o", "-", path])
        if rc != 0 or not out:
            return {}
        raw = _to_bytes(out)
    loads_fn = getattr(plistlib, "loads", None)
    if loads_fn is not None:
        return loads_fn(raw)
    return plistlib.readPlistFromString(raw)


def _write_plist(path, data, mode=0o644, uid=None, gid=None):
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        os.makedirs(parent)
    dumps_fn = getattr(plistlib, "dumps", None)
    if dumps_fn is not None:
        payload = dumps_fn(data)
    else:
        payload = plistlib.writePlistToString(data)
    payload = _to_bytes(payload)
    fd, tmp_path = tempfile.mkstemp(prefix=".ofc_ic_", dir=parent)
    try:
        try:
            pos = 0
            while pos < len(payload):
                n = os.write(fd, payload[pos:])
                if n <= 0:
                    raise IOError("short write")
                pos += n
        finally:
            os.close(fd)
        os.chmod(tmp_path, mode)
        if uid is not None and gid is not None and hasattr(os, "chown"):
            try:
                os.chown(tmp_path, uid, gid)
            except OSError:
                pass
        if os.name == "nt" and os.path.exists(path):
            os.unlink(path)
        os.rename(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def _parse_macho_header(data):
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
    if not path or not os.path.isfile(path):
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
    fd, tmp_p = tempfile.mkstemp(prefix=".ofc_icbin_", dir=parent)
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


def get_platform_uuid(runner=_run_cmd, override_uuid=None):
    if override_uuid:
        return override_uuid.strip()
    rc, out, _ = runner(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"])
    if rc != 0 or not out:
        return None
    m = UUID_RE.search(out)
    if not m:
        return None
    return m.group(1)


def discover_console_user_home(users_root="/Users", console_dev="/dev/console"):
    try:
        import pwd
        if os.path.exists(console_dev):
            cst = os.stat(console_dev)
            if cst.st_uid != 0:
                pw = pwd.getpwuid(cst.st_uid)
                if pw and pw.pw_dir and os.path.isdir(pw.pw_dir):
                    return pw.pw_dir, cst.st_uid, cst.st_gid
    except Exception:
        pass
    if os.path.isdir(users_root):
        for entry in sorted(os.listdir(users_root)):
            if entry.startswith(".") or entry == "Shared":
                continue
            cand = os.path.join(users_root, entry)
            if os.path.isdir(cand):
                try:
                    st = os.stat(cand)
                    return cand, st.st_uid, st.st_gid
                except OSError:
                    return cand, None, None
    return None, None, None


def target_plist_paths(platform_uuid, root_prefix="/", user_home=None):
    sys_prefs = os.path.join(root_prefix, "Library", "Preferences")
    anyuser = os.path.join(sys_prefs, "{0}.plist".format(PREF_DOMAIN))
    byhost = os.path.join(sys_prefs, "ByHost", "{0}.{1}.plist".format(PREF_DOMAIN, platform_uuid))
    user_any = None
    user_byhost = None
    if user_home:
        uprefs = os.path.join(user_home, "Library", "Preferences")
        user_any = os.path.join(uprefs, "{0}.plist".format(PREF_DOMAIN))
        user_byhost = os.path.join(uprefs, "ByHost", "{0}.{1}.plist".format(PREF_DOMAIN, platform_uuid))
    return {
        "anyuser": anyuser,
        "byhost": byhost,
        "user_any": user_any,
        "user_byhost": user_byhost,
    }


def _save_backup(paths, backup_path=BACKUP_PATH, runner=_run_cmd):
    if os.path.isfile(backup_path):
        return False
    entries = {}
    for label, p in sorted(paths.items()):
        if not p:
            continue
        if os.path.isfile(p):
            data = _read_plist(p, runner=runner)
            entries[label] = {
                "path": p,
                "existed_file": True,
                "had_key": (PREF_KEY in data),
                "prev_value": data.get(PREF_KEY),
            }
        else:
            entries[label] = {
                "path": p,
                "existed_file": False,
                "had_key": False,
                "prev_value": None,
            }
    parent = os.path.dirname(os.path.abspath(backup_path))
    if not os.path.isdir(parent):
        os.makedirs(parent)
    fh = open(backup_path, "wb")
    try:
        fh.write(_to_bytes(json.dumps({"version": VERSION, "entries": entries}, indent=2, sort_keys=True) + "\n"))
    finally:
        fh.close()
    os.chmod(backup_path, 0o600)
    return True


def restart_icloud_helper(runner=_run_cmd):
    runner(["/usr/bin/killall", "-TERM", "cfprefsd"])
    runner(["/usr/bin/killall", "-TERM", "com.apple.iCloudHelper"])


def check_aosconfig_validation_disabled():
    """Return True if AOSConfig.isClientValidationEnabled() is False/0, False if True, None if unavailable."""
    if sys.platform != "darwin":
        return None
    try:
        dl = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        dl.dlopen.restype = ctypes.c_void_p
        dl.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
        if os.path.isfile(NAC_SHIM_PATH):
            dl.dlopen(NAC_SHIM_PATH.encode("utf-8"), 10)  # RTLD_NOW | RTLD_GLOBAL
        dl.dlopen(b"/System/Library/PrivateFrameworks/AOSKit.framework/Versions/A/AOSKit", 1)
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        cls = objc.objc_getClass(b"AOSConfig")
        if not cls:
            return None
        msg = ctypes.CFUNCTYPE(ctypes.c_byte, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        val = msg(cls, objc.sel_registerName(b"isClientValidationEnabled"))
        return (not bool(val))
    except Exception:
        return None


def probe_setup_init_http(runner=_run_cmd, skip_network=False):
    if skip_network:
        return None
    curl_bin = None
    for cand in CURL_CANDIDATES:
        if os.path.isfile(cand):
            curl_bin = cand
            break
    if curl_bin:
        rc, out, _ = runner([
            curl_bin, "-sS", "-o", "/dev/null", "-w", "%{http_code}",
            "-H", "User-Agent: Mac OS X/10.8.5 (12F45) AOSKit/152.4",
            "-H", "X-MMe-Client-Info: <PowerMac11,2> <Mac OS X;10.8.5;12F45> <com.apple.AOSKit/152.4>",
            "--max-time", "8", SETUP_INIT_URL,
        ])
        if rc == 0 and out.strip().isdigit():
            return int(out.strip())
    try:
        try:
            from urllib.request import Request, urlopen
        except ImportError:
            from urllib2 import Request, urlopen
        req = Request(SETUP_INIT_URL, headers={
            "User-Agent": "Mac OS X/10.8.5 (12F45) AOSKit/152.4",
            "X-MMe-Client-Info": "<PowerMac11,2> <Mac OS X;10.8.5;12F45> <com.apple.AOSKit/152.4>",
        })
        resp = urlopen(req, timeout=8)
        code = getattr(resp, "getcode", lambda: None)()
        try:
            resp.close()
        except Exception:
            pass
        if code is not None:
            return int(code)
    except Exception:
        pass
    return None


def _plist_key_is_false(path, runner=_run_cmd):
    if not path or not os.path.isfile(path):
        return False
    try:
        data = _read_plist(path, runner=runner)
        return (PREF_KEY in data) and (data[PREF_KEY] is False)
    except Exception:
        return False


def set_debug_log_level(level, runner=_run_cmd, override_uuid=None, root_prefix="/", user_home=None):
    if user_home is None:
        user_home, uid, gid = discover_console_user_home()
    else:
        uid, gid = None, None
    uuid = get_platform_uuid(runner=runner, override_uuid=override_uuid)
    paths = target_plist_paths(uuid or "", root_prefix=root_prefix, user_home=user_home)
    updated = []
    for label in ("anyuser", "user_any"):
        p = paths.get(label)
        if not p:
            continue
        data = _read_plist(p, runner=runner)
        if level is None:
            if LOG_LEVEL_KEY in data:
                del data[LOG_LEVEL_KEY]
        else:
            data[LOG_LEVEL_KEY] = int(level)
        if label.startswith("user_"):
            _write_plist(p, data, mode=0o644, uid=uid, gid=gid)
        else:
            _write_plist(p, data, mode=0o644)
        updated.append(p)
    restart_icloud_helper(runner=runner)
    return {"ok": True, "log_level": level, "updated": updated}


def get_status(
    runner=_run_cmd,
    override_uuid=None,
    root_prefix="/",
    user_home=None,
    daemon_plist_path=DAEMON_PLIST_PATH,
    helper_bin_path=HELPER_BIN_PATH,
    nac_shim_path=NAC_SHIM_PATH,
    aos_check_fn=check_aosconfig_validation_disabled,
    http_probe_fn=None,
    skip_network=False,
):
    uuid = get_platform_uuid(runner=runner, override_uuid=override_uuid)
    if user_home is None:
        user_home, _, _ = discover_console_user_home()
    failed = []
    if not uuid:
        return {
            "ok": False,
            "version": VERSION,
            "uuid": "",
            "anyuser_plist_ok": False,
            "byhost_plist_ok": False,
            "user_plist_ok": False,
            "nac_shim_present": os.path.isfile(nac_shim_path),
            "helper_nac_patched": macho_has_load_dylib(helper_bin_path, nac_shim_path),
            "aosconfig_validation_disabled": None,
            "setup_init_http": None,
            "daemon_installed": os.path.isfile(daemon_plist_path),
            "failed": ["ioplatform_uuid_missing"],
        }
    paths = target_plist_paths(uuid, root_prefix=root_prefix, user_home=user_home)
    any_ok = _plist_key_is_false(paths["anyuser"], runner=runner)
    byhost_ok = _plist_key_is_false(paths["byhost"], runner=runner)
    user_ok = True
    if paths["user_byhost"] and paths["user_any"]:
        user_ok = (
            _plist_key_is_false(paths["user_any"], runner=runner)
            and _plist_key_is_false(paths["user_byhost"], runner=runner)
        )
    nac_present = os.path.isfile(nac_shim_path)
    helper_patched = macho_has_load_dylib(helper_bin_path, nac_shim_path)
    aos_disabled = aos_check_fn() if aos_check_fn is not None else None
    if http_probe_fn is not None:
        http_code = http_probe_fn()
    else:
        http_code = probe_setup_init_http(runner=runner, skip_network=skip_network)
    daemon_ok = os.path.isfile(daemon_plist_path)

    if not any_ok:
        failed.append("anyuser_plist_ok")
    if not byhost_ok:
        failed.append("byhost_plist_ok")
    if not user_ok:
        failed.append("user_plist_ok")
    if not nac_present:
        failed.append("nac_shim_missing")
    if not helper_patched:
        failed.append("helper_nac_not_patched")
    if aos_disabled is False:
        failed.append("aosconfig_validation_disabled")
    if http_code is not None and http_code != 200:
        failed.append("setup_init_http")

    return {
        "ok": (len(failed) == 0),
        "version": VERSION,
        "uuid": uuid,
        "anyuser_plist_ok": any_ok,
        "byhost_plist_ok": byhost_ok,
        "user_plist_ok": user_ok,
        "nac_shim_present": nac_present,
        "helper_nac_patched": helper_patched,
        "aosconfig_validation_disabled": aos_disabled,
        "setup_init_http": http_code,
        "daemon_installed": daemon_ok,
        "failed": failed,
    }


def apply_fix(
    runner=_run_cmd,
    override_uuid=None,
    root_prefix="/",
    user_home=None,
    user_uid=None,
    user_gid=None,
    backup_path=BACKUP_PATH,
    daemon_plist_path=DAEMON_PLIST_PATH,
    helper_bin_path=HELPER_BIN_PATH,
    helper_backup_dir=HELPER_BACKUP_DIR,
    helper_backup_path=HELPER_BACKUP_PATH,
    nac_shim_path=NAC_SHIM_PATH,
    skip_restart=False,
    skip_network=False,
    aos_check_fn=check_aosconfig_validation_disabled,
    http_probe_fn=None,
):
    uuid = get_platform_uuid(runner=runner, override_uuid=override_uuid)
    if not uuid:
        return {
            "ok": False,
            "version": VERSION,
            "uuid": "",
            "error": "IOPlatformUUID unreadable",
            "failed": ["ioplatform_uuid_missing"],
        }
    if user_home is None:
        user_home, user_uid, user_gid = discover_console_user_home()
    paths = target_plist_paths(uuid, root_prefix=root_prefix, user_home=user_home)
    _save_backup(paths, backup_path=backup_path, runner=runner)

    for label in ("anyuser", "byhost", "user_any", "user_byhost"):
        p = paths.get(label)
        if not p:
            continue
        data = _read_plist(p, runner=runner)
        data[PREF_KEY] = False
        if label.startswith("user_"):
            _write_plist(p, data, mode=0o644, uid=user_uid, gid=user_gid)
        else:
            _write_plist(p, data, mode=0o644)

    patch_detail = None
    if os.path.isfile(nac_shim_path) and os.path.isfile(helper_bin_path):
        if not os.path.isdir(helper_backup_dir):
            os.makedirs(helper_backup_dir)
        if not os.path.isfile(helper_backup_path):
            shutil.copyfile(helper_bin_path, helper_backup_path)
            os.chmod(helper_backup_path, 0o600)
        patch_detail = macho_add_load_dylib(helper_bin_path, nac_shim_path)

    if not skip_restart:
        restart_icloud_helper(runner=runner)

    res = get_status(
        runner=runner,
        override_uuid=uuid,
        root_prefix=root_prefix,
        user_home=user_home,
        daemon_plist_path=daemon_plist_path,
        helper_bin_path=helper_bin_path,
        nac_shim_path=nac_shim_path,
        aos_check_fn=aos_check_fn,
        http_probe_fn=http_probe_fn,
        skip_network=skip_network,
    )
    if patch_detail is not None:
        res["helper_patch_detail"] = patch_detail
    return res


def rollback_fix(
    backup_path=BACKUP_PATH,
    helper_bin_path=HELPER_BIN_PATH,
    helper_backup_path=HELPER_BACKUP_PATH,
    runner=_run_cmd,
    skip_restart=False,
):
    restored = 0
    helper_restored = False
    if os.path.isfile(backup_path):
        fh = open(backup_path, "rb")
        try:
            meta = json.loads(_to_str(fh.read()))
        finally:
            fh.close()
        entries = meta.get("entries", {})
        for label in sorted(entries.keys()):
            info = entries[label]
            p = info["path"]
            if not info.get("existed_file"):
                if os.path.isfile(p):
                    os.unlink(p)
                    restored += 1
                continue
            if os.path.isfile(p):
                data = _read_plist(p, runner=runner)
                if info.get("had_key"):
                    data[PREF_KEY] = info.get("prev_value")
                elif PREF_KEY in data:
                    del data[PREF_KEY]
                _write_plist(p, data, mode=0o644)
                restored += 1
        os.unlink(backup_path)
    if os.path.isfile(helper_backup_path) and os.path.isfile(helper_bin_path):
        st = os.stat(helper_bin_path)
        shutil.copyfile(helper_backup_path, helper_bin_path)
        os.chmod(helper_bin_path, st.st_mode & 0o7777)
        if hasattr(os, "chown"):
            try:
                os.chown(helper_bin_path, st.st_uid, st.st_gid)
            except OSError:
                pass
        helper_restored = True
    if not restored and not helper_restored:
        return {"ok": False, "error": "backup_missing"}
    if not skip_restart:
        restart_icloud_helper(runner=runner)
    return {"ok": True, "restored": restored, "helper_restored": helper_restored}


def _make_fake_ppc_macho():
    hdr = struct.pack(">IIIIIII", MH_MAGIC_LE, 18, 0, 2, 1, 124, 0)
    seg = struct.pack(">II", LC_SEGMENT, 124) + (b"\x00" * 40) + struct.pack(">I", 1) + (b"\x00" * 44) + struct.pack(">I", 512) + (b"\x00" * 24)
    buf = hdr + seg
    return buf + (b"\x00" * (4096 - len(buf)))


def _run_selftest():
    td = tempfile.mkdtemp(prefix="ofc_ic_self_")
    try:
        root_p = os.path.join(td, "sys")
        uhome = os.path.join(td, "home_alice")
        os.makedirs(uhome)
        bkp = os.path.join(td, "backup.json")
        hbin = os.path.join(td, "com.apple.iCloudHelper")
        hbdir = os.path.join(td, "hbak")
        hbkp = os.path.join(hbdir, "com.apple.iCloudHelper.orig")
        shim = os.path.join(td, "ofc_aos_nac_shim.dylib")
        open(hbin, "wb").write(_make_fake_ppc_macho())
        open(shim, "wb").write(b"fake")
        fake_uuid = "11111111-2222-3333-4444-555555555555"
        fake_ioreg = '"IOPlatformUUID" = "{0}"\n'.format(fake_uuid)

        def fake_runner(argv):
            if argv[0] == "/usr/sbin/ioreg":
                return 0, fake_ioreg, ""
            return 0, "", ""

        res = apply_fix(
            runner=fake_runner,
            root_prefix=root_p,
            user_home=uhome,
            backup_path=bkp,
            daemon_plist_path=os.path.join(td, "missing.plist"),
            helper_bin_path=hbin,
            helper_backup_dir=hbdir,
            helper_backup_path=hbkp,
            nac_shim_path=shim,
            skip_restart=True,
            skip_network=True,
            aos_check_fn=lambda: True,
            http_probe_fn=lambda: 200,
        )
        assert res["ok"] is True, res
        assert res["uuid"] == fake_uuid
        assert res["anyuser_plist_ok"] is True
        assert res["byhost_plist_ok"] is True
        assert res["user_plist_ok"] is True
        assert res["nac_shim_present"] is True
        assert res["helper_nac_patched"] is True
        assert res["aosconfig_validation_disabled"] is True
        assert res["setup_init_http"] == 200

        rb = rollback_fix(
            backup_path=bkp,
            helper_bin_path=hbin,
            helper_backup_path=hbkp,
            runner=fake_runner,
            skip_restart=True,
        )
        assert rb["ok"] is True and rb["restored"] == 4 and rb["helper_restored"] is True
        assert not macho_has_load_dylib(hbin, shim)
        print("[PASS] ofc_icloud_pref_fix.py --selftest OK")
        return 0
    finally:
        shutil.rmtree(td)


def main(argv=None):
    parser = optparse.OptionParser(version="ofc_icloud_pref_fix {0}".format(VERSION))
    parser.add_option("--apply", action="store_true", dest="do_apply", default=False)
    parser.add_option("--status", action="store_true", dest="do_status", default=False)
    parser.add_option("--rollback", action="store_true", dest="do_rollback", default=False)
    parser.add_option("--selftest", action="store_true", dest="do_selftest", default=False)
    parser.add_option("--no-network", action="store_true", dest="no_network", default=False)
    parser.add_option("--enable-debug-log", action="store_true", dest="enable_dbg", default=False)
    parser.add_option("--disable-debug-log", action="store_true", dest="disable_dbg", default=False)
    parser.add_option("--platform-uuid", dest="override_uuid", default=None)
    opts, _ = parser.parse_args(argv)

    if opts.do_selftest:
        return _run_selftest()
    if opts.enable_dbg:
        print(json.dumps(set_debug_log_level(4, override_uuid=opts.override_uuid), indent=2, sort_keys=True))
        return 0
    if opts.disable_dbg:
        print(json.dumps(set_debug_log_level(None, override_uuid=opts.override_uuid), indent=2, sort_keys=True))
        return 0
    if opts.do_rollback:
        res = rollback_fix()
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1
    if opts.do_apply:
        res = apply_fix(override_uuid=opts.override_uuid, skip_network=opts.no_network)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1
    res = get_status(override_uuid=opts.override_uuid, skip_network=opts.no_network)
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
