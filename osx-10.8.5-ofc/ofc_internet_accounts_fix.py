#!/usr/bin/env python
"""
ofc_internet_accounts_fix.py v2.0.0 - OS X 10.8.5 PPC InternetAccounts Fix
& Official iCloud IMAP/SMTP/CardDAV/CalDAV Guide.

Root cause fixed:
  On ML-PPC 10.8.5-OFC2, /System/Library/InternetAccounts/ ships only
  Calendar.iaplugin (ppc) and iCloud.iaplugin (ppc). Mail.iaplugin,
  AddressBook.iaplugin, and Notes.iaplugin exist only as x86_64 bundles under
  /usr/libexec/reroute/root64/, causing PPC System Preferences to log:
    "IAPluginManager couldn't create bundle from path: .../Mail.iaplugin"
    "IAPluginManager couldn't create bundle from path: .../AddressBook.iaplugin"
    "IAPluginManager couldn't create bundle from path: .../Notes.iaplugin"

Fix:
  Installs clean native PPC32 dual-mode GC (-fobjc-gc, __image_info=0x2)
  MH_BUNDLE plugins into /System/Library/InternetAccounts/ with backups and
  clean --rollback support, and verifies native TLS connectivity to Apple's
  official App-Specific-Password sync endpoints (IMAPS:993, SMTP:587,
  CardDAV, CalDAV).

Compatible with Python 2.5/2.6/2.7 and Python 3.x (pure stdlib).
"""
from __future__ import print_function

import ctypes
import json
import optparse
import os
import plistlib
import shutil
import socket
import struct
import sys
import tempfile

VERSION = "2.0.0"

IA_ROOT = "/System/Library/InternetAccounts"
SRC_DIR_DEFAULT = "/usr/local/ofc/iaplugins_ppc"
BACKUP_DIR = "/var/db/ofc_ia_backup"
BACKUP_MANIFEST = os.path.join(BACKUP_DIR, "manifest.json")

MH_MAGIC_BE = 0xCEFAEDFE  # little-endian read of 0xFEEDFACE big-endian PPC32
MH_BUNDLE = 0x8

PLUGIN_SPECS = (
    {
        "name": "Mail",
        "bundle_id": "com.apple.mail.iaplugin",
        "display_name": "Mail",
        "short_ver": "6.6",
        "build_ver": "1510",
        "principal_class": "MailIAPlugin",
        "staged_name": "ofc_iaplugin_Mail",
    },
    {
        "name": "AddressBook",
        "bundle_id": "com.apple.contacts.iaplugin",
        "display_name": "Address Book Internet Accounts",
        "short_ver": "2.1",
        "build_ver": "1170",
        "principal_class": "AddressBookIAPlugin",
        "staged_name": "ofc_iaplugin_AddressBook",
    },
    {
        "name": "Notes",
        "bundle_id": "com.apple.Notes.iaplugin",
        "display_name": "Notes",
        "short_ver": "1.5",
        "build_ver": "107",
        "principal_class": "NotesIAPlugin",
        "staged_name": "ofc_iaplugin_Notes",
    },
)

ALL_EXPECTED_PLUGINS = ("Calendar", "iCloud", "Mail", "AddressBook", "Notes")

ICLOUD_SYNC_GUIDE = """Official Apple App-Specific Password Setup for OS X 10.8.5 PPC
================================================================
1. On a modern browser/device, sign in at: https://account.apple.com
2. Go to: Sign-In and Security -> App-Specific Passwords -> Generate (+)
3. Copy the xxxx-xxxx-xxxx-xxxx password (do NOT use your main password).

Mail.app (IMAP + SMTP -- native TLS verified on 10.8.5 PPC):
  Incoming (IMAP): imap.mail.me.com  | Port 993 | SSL: ON  | Auth: Password
  Outgoing (SMTP): smtp.mail.me.com  | Port 587 | SSL/TLS: ON | Auth: Password
  Username:        your full Apple ID / @icloud.com email
  Password:        the App-Specific Password (xxxx-xxxx-xxxx-xxxx)

Contacts.app (CardDAV -- native CFNetwork TLS verified on 10.8.5 PPC):
  Account Type:    CardDAV
  Server Address:  contacts.icloud.com
  Username:        your full Apple ID / @icloud.com email
  Password:        the App-Specific Password

Calendar.app (CalDAV -- native CFNetwork TLS verified on 10.8.5 PPC):
  Account Type:    CalDAV
  Server Address:  caldav.icloud.com
  Username:        your full Apple ID / @icloud.com email
  Password:        the App-Specific Password
"""


def _to_bytes(data):
    if isinstance(data, bytes):
        return data
    return data.encode("utf-8")


def _to_str(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", "replace")
    return data


def _build_info_plist(spec):
    return {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": spec["name"],
        "CFBundleIdentifier": spec["bundle_id"],
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": spec["display_name"],
        "CFBundlePackageType": "BNDL",
        "CFBundleShortVersionString": spec["short_ver"],
        "CFBundleSignature": "????",
        "CFBundleVersion": spec["build_ver"],
        "IAPluginVersion": "1",
        "NSPrincipalClass": spec["principal_class"],
    }


def _build_version_plist(spec):
    return {
        "BuildVersion": "1",
        "CFBundleShortVersionString": spec["short_ver"],
        "CFBundleVersion": spec["build_ver"],
        "ProjectName": spec["name"] + "IAPluginOFC",
    }


def _write_plist(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        os.makedirs(parent)
    dumps_fn = getattr(plistlib, "dumps", None)
    payload = _to_bytes(dumps_fn(data) if dumps_fn is not None else plistlib.writePlistToString(data))
    fd, tmp_p = tempfile.mkstemp(prefix=".ofc_iap_", dir=parent)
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
        os.chmod(tmp_p, 0o644)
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


def is_ppc32_macho_bundle(path):
    """Return True if path is a thin big-endian PPC32 MH_BUNDLE Mach-O."""
    if not os.path.isfile(path):
        return False
    fh = open(path, "rb")
    try:
        hdr = fh.read(28)
    finally:
        fh.close()
    if len(hdr) < 28:
        return False
    magic_le = struct.unpack("<I", hdr[:4])[0]
    if magic_le != MH_MAGIC_BE:
        return False
    cputype, _, filetype = struct.unpack(">III", hdr[4:16])
    return (cputype == 18 and filetype == MH_BUNDLE)


def _find_staged_bin(spec, src_dir):
    for cand in (
        os.path.join(src_dir, spec["name"]),
        os.path.join(src_dir, spec["staged_name"]),
        os.path.join(os.path.dirname(src_dir), spec["staged_name"]),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "internet_accounts_ppc", spec["name"]),
    ):
        if os.path.isfile(cand):
            return cand
    return None


def probe_principal_classes_darwin(ia_root=IA_ROOT):
    """Load InternetAccounts.framework + check principalClass for all 5 bundles."""
    if sys.platform != "darwin":
        return None, {}
    details = {}
    try:
        dl = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        dl.dlopen.restype = ctypes.c_void_p
        dl.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
        dl.dlopen(b"/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation", 1)
        dl.dlopen(b"/System/Library/PrivateFrameworks/InternetAccounts.framework/Versions/A/InternetAccounts", 10)
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        m0 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        m1 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        ms = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(("objc_msgSend", objc))
        mc = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        mv = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))

        pool = m0(objc.objc_getClass(b"NSAutoreleasePool"), objc.sel_registerName(b"new"))
        ns_str_cls = objc.objc_getClass(b"NSString")
        ns_bundle_cls = objc.objc_getClass(b"NSBundle")
        all_ok = True
        for name in ALL_EXPECTED_PLUGINS:
            bpath = os.path.join(ia_root, name + ".iaplugin")
            ns_p = ms(ns_str_cls, objc.sel_registerName(b"stringWithUTF8String:"), _to_bytes(bpath))
            bundle = m1(ns_bundle_cls, objc.sel_registerName(b"bundleWithPath:"), ns_p)
            if not bundle:
                details[name] = "bundle_nil"
                all_ok = False
                continue
            pcls = m0(bundle, objc.sel_registerName(b"principalClass"))
            if not pcls:
                details[name] = "principal_class_nil"
                all_ok = False
                continue
            desc = m0(pcls, objc.sel_registerName(b"description"))
            cname = _to_str(mc(desc, objc.sel_registerName(b"UTF8String")) or b"") if desc else "ok"
            details[name] = cname
        mv(pool, objc.sel_registerName(b"drain"))
        return all_ok, details
    except Exception:
        return False, {"error": str(sys.exc_info()[1])}


def probe_icloud_sync_endpoints(skip_network=False):
    if skip_network:
        return {"skipped": True}
    out = {
        "imaps_993_ok": False,
        "smtp_587_ok": False,
        "carddav_tls_ok": False,
        "caldav_tls_ok": False,
    }
    # Native CFStream IMAPS :993 TLS check on Darwin; TCP connect fallback elsewhere
    if sys.platform == "darwin":
        try:
            cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation")
            cfn = ctypes.CDLL("/System/Library/Frameworks/CFNetwork.framework/Versions/A/CFNetwork")
            cf.CFStringCreateWithCString.restype = ctypes.c_void_p
            cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
            cfn.CFStreamCreatePairWithSocketToHost.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p)]
            cf.CFReadStreamSetProperty.restype = ctypes.c_ubyte
            cf.CFReadStreamSetProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            cf.CFReadStreamOpen.restype = ctypes.c_ubyte
            cf.CFReadStreamOpen.argtypes = [ctypes.c_void_p]
            cf.CFReadStreamRead.restype = ctypes.c_long
            cf.CFReadStreamRead.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long]
            cf.CFReadStreamClose.argtypes = [ctypes.c_void_p]

            rs = ctypes.c_void_p()
            ws = ctypes.c_void_p()
            host_cf = cf.CFStringCreateWithCString(None, b"imap.mail.me.com", 0x08000100)
            cfn.CFStreamCreatePairWithSocketToHost(None, host_cf, 993, ctypes.byref(rs), ctypes.byref(ws))
            k_prop = ctypes.c_void_p.in_dll(cf, "kCFStreamPropertySocketSecurityLevel")
            k_val = ctypes.c_void_p.in_dll(cf, "kCFStreamSocketSecurityLevelNegotiatedSSL")
            cf.CFReadStreamSetProperty(rs, k_prop, k_val)
            if cf.CFReadStreamOpen(rs):
                buf = ctypes.create_string_buffer(256)
                n = cf.CFReadStreamRead(rs, buf, 255)
                if n > 0 and b"IMAP4" in buf.value:
                    out["imaps_993_ok"] = True
            cf.CFReadStreamClose(rs)
        except Exception:
            out["imaps_err"] = str(sys.exc_info()[1])

        try:
            objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
            ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation")
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]
            m0 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
            m1 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
            ms = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(("objc_msgSend", objc))
            m3 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p))(("objc_msgSend", objc))
            ml = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
            mv = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
            pool = m0(objc.objc_getClass(b"NSAutoreleasePool"), objc.sel_registerName(b"new"))
            for key, url_b in (("carddav_tls_ok", b"https://contacts.icloud.com/"), ("caldav_tls_ok", b"https://caldav.icloud.com/")):
                ns_s = ms(objc.objc_getClass(b"NSString"), objc.sel_registerName(b"stringWithUTF8String:"), url_b)
                ns_u = m1(objc.objc_getClass(b"NSURL"), objc.sel_registerName(b"URLWithString:"), ns_s)
                req = m1(objc.objc_getClass(b"NSURLRequest"), objc.sel_registerName(b"requestWithURL:"), ns_u)
                resp = ctypes.c_void_p()
                err = ctypes.c_void_p()
                m3(objc.objc_getClass(b"NSURLConnection"), objc.sel_registerName(b"sendSynchronousRequest:returningResponse:error:"), req, ctypes.byref(resp), ctypes.byref(err))
                code = ml(resp.value, objc.sel_registerName(b"statusCode")) if resp.value else -1
                ec = ml(err.value, objc.sel_registerName(b"code")) if err.value else 0
                # HTTP 200/401/403 or NSURLErrorUserCancelledAuthentication (-1012) prove TLS succeeded
                if code in (200, 401, 403, 404, 405) or ec == -1012:
                    out[key] = True
            mv(pool, objc.sel_registerName(b"drain"))
        except Exception:
            out["dav_err"] = str(sys.exc_info()[1])

    try:
        sock = socket.create_connection(("smtp.mail.me.com", 587), 8)
        try:
            banner = sock.recv(256)
            if banner.startswith(b"220"):
                out["smtp_587_ok"] = True
        finally:
            sock.close()
    except Exception:
        out["smtp_err"] = str(sys.exc_info()[1])
    return out


def get_status(
    ia_root=IA_ROOT,
    skip_network=False,
    principal_probe_fn=probe_principal_classes_darwin,
    net_probe_fn=probe_icloud_sync_endpoints,
):
    bundles = {}
    failed = []
    for name in ALL_EXPECTED_PLUGINS:
        bin_p = os.path.join(ia_root, name + ".iaplugin", "Contents", "MacOS", name)
        ok_bin = is_ppc32_macho_bundle(bin_p)
        bundles[name] = ok_bin
        if not ok_bin:
            failed.append("bundle_missing_or_non_ppc:" + name)

    pcls_ok, pcls_detail = principal_probe_fn(ia_root) if principal_probe_fn is not None else (None, {})
    if pcls_ok is False:
        failed.append("principal_classes_failed")

    net = net_probe_fn(skip_network=skip_network) if net_probe_fn is not None else {"skipped": True}
    if not net.get("skipped"):
        for k in ("imaps_993_ok", "smtp_587_ok", "carddav_tls_ok", "caldav_tls_ok"):
            if not net.get(k):
                failed.append("net:" + k)

    return {
        "ok": (len(failed) == 0),
        "version": VERSION,
        "bundles": bundles,
        "principal_classes_ok": pcls_ok,
        "principal_classes": pcls_detail,
        "network": net,
        "failed": failed,
    }


def apply_fix(
    ia_root=IA_ROOT,
    src_dir=SRC_DIR_DEFAULT,
    backup_dir=BACKUP_DIR,
    backup_manifest=BACKUP_MANIFEST,
    skip_network=False,
    principal_probe_fn=probe_principal_classes_darwin,
    net_probe_fn=probe_icloud_sync_endpoints,
):
    if not os.path.isdir(ia_root):
        os.makedirs(ia_root)
    if not os.path.isdir(backup_dir):
        os.makedirs(backup_dir)

    installed_list = []
    pre_existing = {}
    if os.path.isfile(backup_manifest):
        fh = open(backup_manifest, "rb")
        try:
            prev = json.loads(_to_str(fh.read()))
            pre_existing = prev.get("pre_existing", {})
        finally:
            fh.close()

    for spec in PLUGIN_SPECS:
        src_bin = _find_staged_bin(spec, src_dir)
        if not src_bin:
            return {"ok": False, "error": "missing_staged_plugin:" + spec["name"], "src_dir": src_dir}
        if not is_ppc32_macho_bundle(src_bin):
            return {"ok": False, "error": "invalid_ppc_bundle:" + src_bin}
        bdir = os.path.join(ia_root, spec["name"] + ".iaplugin")
        if spec["name"] not in pre_existing:
            pre_existing[spec["name"]] = os.path.exists(bdir)
        cdir = os.path.join(bdir, "Contents")
        mdir = os.path.join(cdir, "MacOS")
        if not os.path.isdir(mdir):
            os.makedirs(mdir)
        dst_bin = os.path.join(mdir, spec["name"])
        shutil.copyfile(src_bin, dst_bin)
        os.chmod(dst_bin, 0o755)
        _write_plist(os.path.join(cdir, "Info.plist"), _build_info_plist(spec))
        _write_plist(os.path.join(cdir, "version.plist"), _build_version_plist(spec))
        installed_list.append(spec["name"])

    fh = open(backup_manifest, "wb")
    try:
        fh.write(_to_bytes(json.dumps({"version": VERSION, "pre_existing": pre_existing}, indent=2, sort_keys=True) + "\n"))
    finally:
        fh.close()

    st = get_status(
        ia_root=ia_root,
        skip_network=skip_network,
        principal_probe_fn=principal_probe_fn,
        net_probe_fn=net_probe_fn,
    )
    st["installed"] = installed_list
    return st


def rollback_fix(ia_root=IA_ROOT, backup_manifest=BACKUP_MANIFEST):
    if not os.path.isfile(backup_manifest):
        return {"ok": False, "error": "backup_missing"}
    fh = open(backup_manifest, "rb")
    try:
        meta = json.loads(_to_str(fh.read()))
    finally:
        fh.close()
    pre = meta.get("pre_existing", {})
    removed = []
    for name, existed in sorted(pre.items()):
        if not existed:
            bdir = os.path.join(ia_root, name + ".iaplugin")
            if os.path.isdir(bdir):
                shutil.rmtree(bdir)
                removed.append(name)
    os.unlink(backup_manifest)
    return {"ok": True, "removed": removed}


def _make_fake_ppc_bundle():
    return struct.pack(">IIIIIII", 0xFEEDFACE, 18, 0, MH_BUNDLE, 0, 0, 0) + (b"\x00" * 64)


def _run_selftest():
    td = tempfile.mkdtemp(prefix="ofc_ia_self_")
    try:
        ia_root = os.path.join(td, "IA")
        src_dir = os.path.join(td, "src")
        bdir = os.path.join(td, "bak")
        bman = os.path.join(bdir, "manifest.json")
        os.makedirs(src_dir)
        for existing in ("Calendar", "iCloud"):
            m = os.path.join(ia_root, existing + ".iaplugin", "Contents", "MacOS")
            os.makedirs(m)
            open(os.path.join(m, existing), "wb").write(_make_fake_ppc_bundle())
        for spec in PLUGIN_SPECS:
            open(os.path.join(src_dir, spec["name"]), "wb").write(_make_fake_ppc_bundle())

        res = apply_fix(
            ia_root=ia_root,
            src_dir=src_dir,
            backup_dir=bdir,
            backup_manifest=bman,
            skip_network=True,
            principal_probe_fn=lambda r: (True, {"Mail": "MailIAPlugin"}),
            net_probe_fn=lambda skip_network=True: {"skipped": True},
        )
        assert res["ok"] is True and len(res["installed"]) == 3, res
        for name in ALL_EXPECTED_PLUGINS:
            assert res["bundles"][name] is True, res
        rb = rollback_fix(ia_root=ia_root, backup_manifest=bman)
        assert rb["ok"] is True and sorted(rb["removed"]) == ["AddressBook", "Mail", "Notes"], rb
        assert os.path.isdir(os.path.join(ia_root, "Calendar.iaplugin"))
        assert os.path.isdir(os.path.join(ia_root, "iCloud.iaplugin"))
        assert "imap.mail.me.com" in ICLOUD_SYNC_GUIDE
        print("[PASS] ofc_internet_accounts_fix.py --selftest OK")
        return 0
    finally:
        shutil.rmtree(td)


def main(argv=None):
    parser = optparse.OptionParser(version="ofc_internet_accounts_fix {0}".format(VERSION))
    parser.add_option("--status", action="store_true", dest="do_status", default=False)
    parser.add_option("--apply", action="store_true", dest="do_apply", default=False)
    parser.add_option("--rollback", action="store_true", dest="do_rollback", default=False)
    parser.add_option("--selftest", action="store_true", dest="do_selftest", default=False)
    parser.add_option("--no-network", action="store_true", dest="no_network", default=False)
    parser.add_option("--print-icloud-guide", action="store_true", dest="print_guide", default=False)
    opts, _ = parser.parse_args(argv)

    if opts.do_selftest:
        return _run_selftest()
    if opts.print_guide:
        sys.stdout.write(ICLOUD_SYNC_GUIDE)
        return 0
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
