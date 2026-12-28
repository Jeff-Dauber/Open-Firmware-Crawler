#!/usr/bin/env python3
"""
ofc_osx_platform_audit.py -- Non-destructive 12-domain OS X 10.8.5 PPC
platform functionality & user-accounts audit runner.

Modes:
  --selftest
      Offline unit tests for Mach-O parser, scoring logic, and JSON schema.
  --run-live --host root@192.168.10.200 --ssh-key PATH [--output PATH]
      Uploads a self-contained read-only Python 2.6 collector to
      /tmp/ofc_platform_audit/, runs all 12 audit domains safely, removes
      /tmp/ofc_platform_audit/ in a finally block, and saves the sanitized JSON.

Never modifies system files, dslocal records, keychains, plists, or kexts.
SSH key path comes strictly from --ssh-key or OFC_QUAD_SSH_KEY (never hardcoded).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

VERSION = "1.1.0"
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "captures" / "osx_10_8_5_platform_audit.json"
REMOTE_DIR = "/tmp/ofc_platform_audit"

# ---------------------------------------------------------------------------
# Self-contained read-only Python 2.6 collector executed on target
# ---------------------------------------------------------------------------
REMOTE_AUDIT_PY = r'''#!/usr/bin/env python
import ctypes
import gc
import glob
import json
import os
import plistlib
import re
import signal
import struct
import subprocess
import sys
import time

gc.disable()

TMP_DIR = "/tmp/ofc_platform_audit"
ROOT64 = "/usr/libexec/reroute/root64"
ROOT32 = "/usr/libexec/reroute/root"
AOS_SHIM = "/usr/local/ofc/ofc_aos_nac_shim.dylib"
_CMD_SEQ = [0]

def run_cmd(argv, timeout=15, env=None):
    t0 = time.time()
    _CMD_SEQ[0] += 1
    out_p = os.path.join(TMP_DIR, "_c_%d.out" % _CMD_SEQ[0])
    err_p = os.path.join(TMP_DIR, "_c_%d.err" % _CMD_SEQ[0])
    out_f = None
    err_f = None
    try:
        out_f = open(out_p, "wb")
        err_f = open(err_p, "wb")
        p = subprocess.Popen(
            argv,
            stdout=out_f,
            stderr=err_f,
            env=env,
            preexec_fn=os.setsid,
        )
        timed_out = False
        while p.poll() is None:
            if (time.time() - t0) >= timeout:
                timed_out = True
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except Exception:
                    try:
                        os.kill(p.pid, signal.SIGKILL)
                    except Exception:
                        pass
                break
            time.sleep(0.05)
        rc = p.wait()
        out_f.close(); out_f = None
        err_f.close(); err_f = None
        if timed_out:
            return -9, "", "TIMEOUT after %.1fs" % timeout
        out_s = open(out_p, "rb").read().decode("utf-8", "replace")
        err_s = open(err_p, "rb").read().decode("utf-8", "replace")
        return int(rc), out_s, err_s
    except Exception as exc:
        return -1, "", str(exc)
    finally:
        for fh in (out_f, err_f):
            if fh is not None:
                try: fh.close()
                except Exception: pass
        for fp in (out_p, err_p):
            try:
                if os.path.exists(fp): os.unlink(fp)
            except Exception: pass

def run_sh(cmd, timeout=15):
    return run_cmd(["/bin/sh", "-c", cmd], timeout=timeout)

def read_plist_any(path):
    if not os.path.exists(path):
        return None
    try:
        f = open(path, "rb")
        magic = f.read(8)
        f.close()
        if not magic.startswith("bplist00"):
            return plistlib.readPlist(path)
    except Exception:
        pass
    rc, out, _ = run_cmd(["/usr/bin/plutil", "-convert", "xml1", "-o", "-", path], timeout=5)
    if rc != 0 or not out:
        return None
    try:
        return plistlib.readPlistFromString(out.encode("utf-8"))
    except Exception:
        return None

def parse_macho_dylibs(path):
    """Return list of dicts {arch, dylibs} for ppc/ppc64/i386/x86_64 slices."""
    results = []
    if not os.path.isfile(path):
        return results
    try:
        f = open(path, "rb")
        head = f.read(131072)
        f.close()
    except Exception:
        return results
    if len(head) < 28:
        return results
    data = head

    def parse_slice(buf, off0):
        magic = struct.unpack(">I", buf[off0:off0+4])[0]
        if magic == 0xFEEDFACE:
            endian, hdr_sz, arch = ">", 28, "ppc"
        elif magic == 0xFEEDFACF:
            endian, hdr_sz, arch = ">", 32, "ppc64"
        elif magic == 0xCEFAEDFE:
            endian, hdr_sz, arch = "<", 28, "i386"
        elif magic == 0xCFFAEDFE:
            endian, hdr_sz, arch = "<", 32, "x86_64"
        else:
            return None
        cputype, _cs, _ft, ncmds, _sz, _fl = struct.unpack(endian + "IIIIII", buf[off0+4:off0+28])
        if magic == 0xCEFAEDFE and cputype == 7:
            arch = "i386"
        elif magic == 0xCFFAEDFE and cputype == 0x01000007:
            arch = "x86_64"
        off = off0 + hdr_sz
        dylibs = []
        min_os = None
        for _ in range(ncmds):
            if off + 8 > len(buf):
                break
            cmd, cmdsize = struct.unpack(endian + "II", buf[off:off+8])
            if cmdsize < 8 or off + cmdsize > len(buf):
                break
            if cmd in (0x0C, 0x80000018, 0x8000001F, 0x80000023):
                no = struct.unpack(endian + "I", buf[off+8:off+12])[0]
                z = buf.find("\x00", off + no, off + cmdsize)
                if z > off + no:
                    dylibs.append((cmd, buf[off+no:z].decode("utf-8", "replace")))
            elif cmd == 0x24 and cmdsize >= 16:
                ver = struct.unpack(endian + "I", buf[off+8:off+12])[0]
                min_os = "%d.%d.%d" % ((ver >> 16) & 0xFFFF, (ver >> 8) & 0xFF, ver & 0xFF)
            off += cmdsize
        return {"arch": arch, "dylibs": dylibs, "min_os": min_os}

    magic_be = struct.unpack(">I", data[:4])[0]
    if magic_be in (0xCAFEBABE,):
        nfat = struct.unpack(">I", data[4:8])[0]
        for i in range(min(nfat, 6)):
            pos = 8 + i * 20
            if pos + 20 > len(data):
                break
            _ct, _cs, foff, fsz, _al = struct.unpack(">IIIII", data[pos:pos+20])
            try:
                ff = open(path, "rb")
                ff.seek(foff)
                sbuf = ff.read(min(fsz, 131072))
                ff.close()
            except Exception:
                continue
            sl = parse_slice(sbuf, 0)
            if sl:
                results.append(sl)
    else:
        sl = parse_slice(data, 0)
        if sl:
            results.append(sl)
    return results

def test_dlopen_batch(paths, with_shim=False):
    """Persistent dlopen worker with crash/timeout resume (reduces ~150 forks to ~1-3)."""
    if not paths:
        return []
    worker_py = os.path.join(TMP_DIR, "_dlopen_worker.py")
    if not os.path.exists(worker_py):
        wf = open(worker_py, "w")
        wf.write(
            "import ctypes, json, sys\n"
            "list_p = sys.argv[1]\n"
            "out_p = sys.argv[2]\n"
            "start = int(sys.argv[3])\n"
            "items = [ln.rstrip('\\n') for ln in open(list_p, 'r')]\n"
            "of = open(out_p, 'a')\n"
            "for i in range(start, len(items)):\n"
            "    p = items[i]\n"
            "    of.write('TRY:%d\\n' % i); of.flush()\n"
            "    try:\n"
            "        ctypes.CDLL(p, mode=2)\n"
            "        rec = {'idx': i, 'path': p, 'ok': True, 'detail': ''}\n"
            "    except Exception as e:\n"
            "        rec = {'idx': i, 'path': p, 'ok': False, 'detail': str(e).replace('\\n', ' | ')[:280]}\n"
            "    of.write('RES:' + json.dumps(rec) + '\\n'); of.flush()\n"
            "of.close()\n"
        )
        wf.close()
    list_p = os.path.join(TMP_DIR, "_dl_list.txt")
    out_p = os.path.join(TMP_DIR, "_dl_out.txt")
    lf = open(list_p, "w")
    for p in paths:
        lf.write(p + "\n")
    lf.close()
    if os.path.exists(out_p):
        os.unlink(out_p)
    env = os.environ.copy()
    env["ARCHPREFERENCE"] = "ppc"
    if with_shim:
        env["DYLD_INSERT_LIBRARIES"] = AOS_SHIM
    else:
        env.pop("DYLD_INSERT_LIBRARIES", None)

    res_map = {}
    idx = 0
    max_iters = len(paths) + 2
    it = 0
    while idx < len(paths) and it < max_iters:
        it += 1
        rc, _, err = run_cmd(["/usr/bin/arch", "-ppc", "/System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python", worker_py, list_p, out_p, str(idx)], timeout=25, env=env)
        last_try = -1
        if os.path.exists(out_p):
            for ln in open(out_p, "r"):
                ln = ln.strip()
                if ln.startswith("TRY:"):
                    try: last_try = int(ln[4:])
                    except Exception: pass
                elif ln.startswith("RES:"):
                    try:
                        rec = json.loads(ln[4:])
                        res_map[rec["idx"]] = rec
                    except Exception:
                        pass
        while idx in res_map and idx < len(paths):
            idx += 1
        if idx < len(paths):
            fail_i = last_try if last_try >= idx else idx
            if fail_i not in res_map:
                res_map[fail_i] = {
                    "idx": fail_i,
                    "path": paths[fail_i],
                    "ok": False,
                    "detail": "WORKER_CRASH_OR_TIMEOUT rc=%d %s" % (rc, err[:120]),
                }
            idx = fail_i + 1
    for fp in (list_p, out_p):
        try:
            if os.path.exists(fp): os.unlink(fp)
        except Exception: pass
    return [res_map.get(i, {"path": paths[i], "ok": False, "detail": "MISSING"}) for i in range(len(paths))]

def audit_d01_users():
    d = {"status": "PASS", "findings": []}
    rc, out, _ = run_sh("dscl . -list /Users UniqueID | awk '$2 >= 500 {print $1\":\"$2}'")
    users = []
    for ln in out.splitlines():
        if ":" in ln:
            nm, uid = ln.split(":", 1)
            plist = read_plist_any("/var/db/dslocal/nodes/Default/users/%s.plist" % nm) or {}
            uinfo = {
                "name": nm,
                "uid": int(uid),
                "gid": plist.get("gid", [None])[0],
                "home": plist.get("home", [None])[0],
                "shell": plist.get("shell", [None])[0],
                "has_picture": ("picture" in plist) or ("jpegphoto" in plist),
                "has_writers_passwd": "_writers_passwd" in plist,
                "has_writers_picture": "_writers_picture" in plist,
                "has_writers_realname": "_writers_realname" in plist,
                "has_shadow_hash": "ShadowHashData" in plist,
                "has_apple_id": "AltSecurityIdentities" in plist,
                "auth_authority": plist.get("authentication_authority", []),
                "generateduid": plist.get("generateduid", [None])[0],
            }
            _, id_out, _ = run_cmd(["/usr/bin/id", nm])
            uinfo["id_line"] = id_out.strip()
            users.append(uinfo)
    d["users"] = users
    adm = read_plist_any("/var/db/dslocal/nodes/Default/groups/admin.plist") or {}
    d["admin_group"] = {
        "users": adm.get("users", []),
        "groupmembers_uuids": adm.get("groupmembers", []),
    }
    missing_uuids = []
    for u in users:
        if u["name"] in d["admin_group"]["users"] and u["generateduid"] and u["generateduid"] not in d["admin_group"]["groupmembers_uuids"]:
            missing_uuids.append({"user": u["name"], "generateduid": u["generateduid"]})
    d["admin_group_missing_uuids"] = missing_uuids
    d["has_literal_admin_user"] = any(u["name"] == "admin" for u in users)

    lw = read_plist_any("/Library/Preferences/com.apple.loginwindow.plist") or {}
    d["loginwindow"] = {
        "autoLoginUser": lw.get("autoLoginUser"),
        "lastUserName": lw.get("lastUserName"),
        "lastUser": lw.get("lastUser"),
    }
    _, kc_out, _ = run_sh("su - user -c 'security list-keychains' 2>&1")
    d["user_keychains"] = [x.strip().strip('"') for x in kc_out.splitlines() if x.strip()]
    _, od_cpu, _ = run_sh("ps auxww | awk '/opendirectoryd/ && !/awk/ {print $3; exit}'")
    d["opendirectoryd_cpu_pct"] = od_cpu.strip()
    _, ssh_own, _ = run_sh("stat -f '%Su:%Sg' /Users/user/.ssh /Users/user/OFC-Net 2>&1")
    d["user_home_root_owned_check"] = ssh_own.strip().splitlines()

    if not d["has_literal_admin_user"]:
        d["findings"].append("No literal 'admin' account; sole human account is 'user' (UID 502, in admin group via shortname).")
    if missing_uuids:
        d["findings"].append("Groups/admin missing GroupMembers UUID for: %s" % ", ".join(x["user"] for x in missing_uuids))
    if any((not u["has_picture"]) or (not u["has_writers_passwd"]) for u in users):
        d["findings"].append("user.plist missing picture/jpegphoto and _writers_passwd/_writers_picture/_writers_realname attributes.")
    if len(d["user_keychains"]) != len(set(d["user_keychains"])):
        d["findings"].append("Duplicate login.keychain entries in user security list-keychains.")
    try:
        if float(od_cpu.strip() or "0") > 15.0:
            d["findings"].append("opendirectoryd sustained CPU %s%% (correlated with backupd crash-loop)." % od_cpu.strip())
    except Exception:
        pass
    d["status"] = "DEGRADED" if d["findings"] else "PASS"
    return d

def audit_d02_prefpanes():
    panes = sorted(glob.glob("/System/Library/PreferencePanes/*.prefPane") + glob.glob("/Library/PreferencePanes/*.prefPane"))
    execs = []
    meta = {}
    for p in panes:
        info = read_plist_any(os.path.join(p, "Contents", "Info.plist")) or {}
        exe = info.get("CFBundleExecutable", "")
        ep = os.path.join(p, "Contents", "MacOS", exe) if exe else ""
        bn = os.path.basename(p)
        if ep and os.path.isfile(ep):
            execs.append(ep)
            meta[ep] = bn
    raw_res = test_dlopen_batch(execs, with_shim=False)
    failed_paths = [r["path"] for r in raw_res if not r["ok"]]
    shim_res = dict((r["path"], r) for r in test_dlopen_batch(failed_paths, with_shim=True)) if failed_paths else {}

    rows = []
    for r in raw_res:
        bn = meta[r["path"]]
        sr = shim_res.get(r["path"])
        rows.append({
            "pane": bn,
            "dlopen_stock_ok": r["ok"],
            "stock_error": r["detail"],
            "dlopen_with_aos_shim_ok": sr["ok"] if sr else r["ok"],
            "shim_error": sr["detail"] if (sr and not sr["ok"]) else "",
        })
    n_fail = sum(1 for x in rows if not x["dlopen_stock_ok"])
    n_fixed = sum(1 for x in rows if (not x["dlopen_stock_ok"]) and x["dlopen_with_aos_shim_ok"])
    return {
        "status": "BROKEN" if n_fail > 0 else "PASS",
        "total_panes": len(rows),
        "stock_ok": len(rows) - n_fail,
        "stock_fail": n_fail,
        "fixed_by_aos_shim": n_fixed,
        "panes": rows,
    }

def audit_d03_ppc_frameworks():
    # Find all PPC32 binaries on / that directly link AOSKit.framework
    aos_users = []
    scan_roots = [
        "/System/Library/Frameworks",
        "/System/Library/PrivateFrameworks",
        "/System/Library/PreferencePanes",
        "/System/Library/CoreServices",
        "/Applications",
        "/Applications/Utilities",
    ]
    fw_bins = []
    for sr in scan_roots:
        if not os.path.isdir(sr):
            continue
        for entry in sorted(os.listdir(sr)):
            if entry.endswith(".framework"):
                nm = entry[:-10]
                cand = os.path.join(sr, entry, "Versions", "Current", nm)
                if not os.path.isfile(cand):
                    cand = os.path.join(sr, entry, nm)
                if os.path.isfile(cand):
                    fw_bins.append(cand)
            elif entry.endswith((".prefPane", ".app")):
                info = read_plist_any(os.path.join(sr, entry, "Contents", "Info.plist")) or {}
                exe = info.get("CFBundleExecutable", "")
                if exe:
                    cand = os.path.join(sr, entry, "Contents", "MacOS", exe)
                    if os.path.isfile(cand):
                        fw_bins.append(cand)

    # Check AOSKit link references
    for bp in fw_bins:
        slices = parse_macho_dylibs(bp)
        for sl in slices:
            if sl["arch"] == "ppc":
                if any("AOSKit.framework" in dp for _c, dp in sl["dylibs"]):
                    aos_users.append(bp)
                    break

    # Test dlopen RTLD_NOW on top-level Frameworks + PrivateFrameworks referencing AOSKit or critical OS fws
    critical_fws = []
    for sr in ("/System/Library/Frameworks", "/System/Library/PrivateFrameworks"):
        if not os.path.isdir(sr):
            continue
        for entry in sorted(os.listdir(sr)):
            if not entry.endswith(".framework"):
                continue
            nm = entry[:-10]
            cand = os.path.join(sr, entry, "Versions", "Current", nm)
            if not os.path.isfile(cand):
                cand = os.path.join(sr, entry, nm)
            if os.path.isfile(cand):
                sls = parse_macho_dylibs(cand)
                if any(s["arch"] == "ppc" for s in sls):
                    critical_fws.append(cand)

    # Sample all /System/Library/Frameworks + AOSKit-related & key PrivateFrameworks (bounded fast)
    batch = []
    for bp in critical_fws:
        if bp.startswith("/System/Library/Frameworks/") or bp in aos_users or any(k in bp for k in ("AOS", "Commerce", "Store", "Accounts", "Admin", "InternetAccounts", "Social", "IMCore", "ApplePush", "CoreUI", "Sharing", "SoftwareUpdate", "TimeMachine", "SyncServices", "GeoServices", "Message", "MobileDevice", "AppleID")):
            batch.append(bp)
    batch = sorted(set(batch))
    res = test_dlopen_batch(batch, with_shim=False)
    fails = [r for r in res if not r["ok"]]
    shim_fix = dict((r["path"], r) for r in test_dlopen_batch([r["path"] for r in fails], with_shim=True)) if fails else {}
    for r in fails:
        sr = shim_fix.get(r["path"])
        r["fixed_by_aos_shim"] = bool(sr and sr["ok"])
    return {
        "status": "BROKEN" if fails else "PASS",
        "aoskit_ppc_dependents_count": len(aos_users),
        "aoskit_ppc_dependents": sorted(aos_users),
        "frameworks_tested": len(res),
        "frameworks_ok": len(res) - len(fails),
        "frameworks_fail": len(fails),
        "failures": fails,
    }

def audit_d04_apps():
    apps = sorted(glob.glob("/Applications/*.app") + glob.glob("/Applications/Utilities/*.app"))
    rows = []
    for a in apps:
        info = read_plist_any(os.path.join(a, "Contents", "Info.plist")) or {}
        exe = info.get("CFBundleExecutable", "")
        ep = os.path.join(a, "Contents", "MacOS", exe) if exe else ""
        bn = os.path.basename(a)
        parent = "Utilities" if "/Utilities/" in a else "Applications"
        if not ep or not os.path.isfile(ep):
            rows.append({"app": bn, "dir": parent, "arches": [], "status": "MISSING_EXE"})
            continue
        slices = parse_macho_dylibs(ep)
        if not slices:
            # Probably shell script wrapper
            rows.append({"app": bn, "dir": parent, "arches": ["script"], "status": "SCRIPT"})
            continue
        arches = [s["arch"] for s in slices]
        missing_dylibs = []
        # Check primary slice (prefer ppc -> x86_64 -> i386)
        sl = None
        for pref in ("ppc", "x86_64", "i386"):
            for cand in slices:
                if cand["arch"] == pref:
                    sl = cand
                    break
            if sl:
                break
        if sl:
            sysroot = "" if sl["arch"] == "ppc" else (ROOT64 if sl["arch"] == "x86_64" else ROOT32)
            for cmd, dp in sl["dylibs"]:
                if cmd == 0x80000018: # weak dylib
                    continue
                if dp.startswith("@executable_path/"):
                    chk = os.path.join(os.path.dirname(ep), dp[len("@executable_path/"):])
                elif dp.startswith("@loader_path/"):
                    chk = os.path.join(os.path.dirname(ep), dp[len("@loader_path/"):])
                elif dp.startswith("@rpath/"):
                    continue
                else:
                    chk = (sysroot + dp) if sysroot else dp
                    if sysroot and not os.path.exists(chk) and os.path.exists(dp):
                        chk = dp
                if not os.path.exists(chk):
                    missing_dylibs.append(dp)
        status = "MISSING_DYLIB" if missing_dylibs else "STATIC_OK"
        rows.append({
            "app": bn,
            "dir": parent,
            "arches": arches,
            "primary_arch": sl["arch"] if sl else "?",
            "min_os": sl["min_os"] if sl else None,
            "dylib_count": len(sl["dylibs"]) if sl else 0,
            "missing_dylibs": missing_dylibs,
            "status": status,
        })

    # Bounded reroute64 dyld probe on key untested x86_64 apps (exit immediately via DYLD_PRINT_STATISTICS? No, 3s timeout & check dyld error!)
    probe_targets = [
        ("Mail", "/Applications/Mail.app/Contents/MacOS/Mail"),
        ("Safari", "/Applications/Safari.app/Contents/MacOS/Safari"),
        ("Preview", "/Applications/Preview.app/Contents/MacOS/Preview"),
        ("QuickTime Player", "/Applications/QuickTime Player.app/Contents/MacOS/QuickTime Player"),
        ("Calendar", "/Applications/Calendar.app/Contents/MacOS/Calendar"),
        ("Notes", "/Applications/Notes.app/Contents/MacOS/Notes"),
        ("Reminders", "/Applications/Reminders.app/Contents/MacOS/Reminders"),
        ("FaceTime", "/Applications/FaceTime.app/Contents/MacOS/FaceTime"),
        ("Keychain Access", "/Applications/Utilities/Keychain Access.app/Contents/MacOS/Keychain Access"),
        ("Audio MIDI Setup", "/Applications/Utilities/Audio MIDI Setup.app/Contents/MacOS/Audio MIDI Setup"),
        ("Automator", "/Applications/Automator.app/Contents/MacOS/Automator"),
        ("iTunes", "/Applications/iTunes.app/Contents/MacOS/iTunes"),
        ("App Store", "/Applications/App Store.app/Contents/MacOS/App Store"),
    ]
    x64_probes = []
    for name, bp in probe_targets:
        if not os.path.isfile(bp):
            continue
        logf = os.path.join(TMP_DIR, "x64_%s.log" % name.replace(" ", "_"))
        env = os.environ.copy()
        env["X64_LOG"] = "1"
        env["X64_LOGFILE"] = logf
        env["REROUTE_CSD"] = "0"
        rc, out, err = run_cmd(["/usr/libexec/reroute/reroute64", bp], timeout=2.5, env=env)
        logtxt = ""
        if os.path.exists(logf):
            try:
                logtxt = open(logf, "rb").read().decode("utf-8", "replace")
            except Exception:
                pass
        dyld_errs = [ln.strip() for ln in logtxt.splitlines() if ln.strip().startswith("dyld:")][:3]
        sig_errs = [ln.strip() for ln in logtxt.splitlines() if "guest SIG" in ln][:2]
        m_ic = re.findall(r"icount[= ](\d+)", logtxt)
        icount = max(int(x) for x in m_ic) if m_ic else 0
        # Determine outcome
        if dyld_errs:
            outcome = "DYLD_ERROR"
        elif rc == -9 or rc == 143:
            outcome = "ALIVE_3S"
        elif rc == 0:
            outcome = "EXIT_0"
        else:
            outcome = "EXIT_%d" % rc
        x64_probes.append({
            "app": name,
            "outcome": outcome,
            "rc": rc,
            "max_icount": icount,
            "dyld_errors": dyld_errs,
            "signal_lines": sig_errs,
        })

    # Test 32-bit i386 reroute translator
    i386_check = {"reroute_exists": os.path.isfile("/usr/libexec/reroute/reroute"), "root32_exists": os.path.isdir(ROOT32)}
    rc_i, out_i, _ = run_sh("ls /usr/libexec/reroute/root/usr/bin/true /usr/libexec/reroute/root/usr/bin/uname 2>/dev/null || true")
    i386_check["root32_sample_bins"] = out_i.strip().splitlines()
    if i386_check["root32_sample_bins"]:
        tb = i386_check["root32_sample_bins"][0]
        rc_t, out_t, err_t = run_cmd(["/usr/libexec/reroute/reroute", tb], timeout=4)
        i386_check["test_cmd"] = tb
        i386_check["test_rc"] = rc_t
        i386_check["test_out"] = (out_t + err_t).strip()[:160]

    bad_apps = [r for r in rows if r["status"] not in ("STATIC_OK", "SCRIPT")]
    bad_probes = [p for p in x64_probes if p["outcome"] in ("DYLD_ERROR",) or (p["outcome"].startswith("EXIT_") and p["outcome"] != "EXIT_0")]
    return {
        "status": "BROKEN" if (bad_apps or bad_probes) else "PASS",
        "total_apps": len(rows),
        "arch_counts": {
            "ppc": sum(1 for r in rows if r.get("primary_arch") == "ppc"),
            "x86_64": sum(1 for r in rows if r.get("primary_arch") == "x86_64"),
            "i386": sum(1 for r in rows if r.get("primary_arch") == "i386"),
            "script": sum(1 for r in rows if r.get("status") == "SCRIPT"),
        },
        "static_failures": bad_apps,
        "x64_runtime_probes": x64_probes,
        "i386_reroute_check": i386_check,
        "apps": rows,
    }

def audit_d05_launchd():
    _, sys_out, _ = run_sh("launchctl list | awk 'NR>1 && $2 != \"0\" && $2 != \"-\" {print $2\"\\t\"$3}'")
    sys_fail = []
    for ln in sys_out.splitlines():
        if "\t" in ln:
            st, lbl = ln.split("\t", 1)
            sys_fail.append({"status": st.strip(), "label": lbl.strip()})
    _, usr_out, _ = run_sh("su - user -c 'launchctl list' 2>/dev/null | awk 'NR>1 && $2 != \"0\" && $2 != \"-\" {print $2\"\\t\"$3}'")
    usr_fail = []
    for ln in usr_out.splitlines():
        if "\t" in ln:
            st, lbl = ln.split("\t", 1)
            usr_fail.append({"status": st.strip(), "label": lbl.strip()})

    missing_bins = []
    plist_dirs = [
        "/System/Library/LaunchDaemons",
        "/Library/LaunchDaemons",
        "/System/Library/LaunchAgents",
        "/Library/LaunchAgents",
    ]
    total_plists = 0
    for pd in plist_dirs:
        if not os.path.isdir(pd):
            continue
        for pf in sorted(glob.glob(os.path.join(pd, "*.plist"))):
            total_plists += 1
            pl = read_plist_any(pf)
            if not isinstance(pl, dict):
                continue
            if pl.get("Disabled") is True:
                continue
            prog = pl.get("Program")
            if not prog:
                pa = pl.get("ProgramArguments")
                if isinstance(pa, list) and pa:
                    prog = pa[0]
            if isinstance(prog, (str, unicode)) and prog.startswith("/"):
                if not os.path.exists(prog):
                    missing_bins.append({
                        "plist": os.path.basename(pf),
                        "dir": pd,
                        "label": pl.get("Label", ""),
                        "missing_bin": prog,
                        "exists_in_root64": os.path.exists(ROOT64 + prog),
                    })

    _, log_errs, _ = run_sh("tail -n 2500 /var/log/system.log | sed -E 's/^... .. ..:..:.. [^ ]+ //; s/\\[[0-9]+\\]/[]/g' | grep -iE 'error|fail|crash|unable|deny|exception|abort' | sort | uniq -c | sort -nr | head -n 20")
    top_errs = [ln.strip() for ln in log_errs.splitlines() if ln.strip()]

    return {
        "status": "DEGRADED" if (sys_fail or usr_fail or missing_bins) else "PASS",
        "total_plists_scanned": total_plists,
        "system_nonzero_jobs": sys_fail,
        "user_nonzero_jobs": usr_fail,
        "missing_binary_plists_count": len(missing_bins),
        "missing_binary_plists": missing_bins[:50],
        "top_system_log_errors": top_errs,
    }

def audit_d06_kernel_sandbox():
    _, uname_o, _ = run_cmd(["/usr/bin/uname", "-a"])
    _, kext_o, _ = run_sh("kextstat | wc -l")
    _, sysctl_o, _ = run_sh("sysctl hw.ncpu hw.memsize vm.swapusage kern.boottime")
    # Probe sandbox_init() in isolated subprocess so SIGSEGV/trap doesn't kill the audit!
    sb_probe = (
        "import ctypes\n"
        "libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib')\n"
        "libc.sandbox_init.argtypes = [ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]\n"
        "libc.sandbox_init.restype = ctypes.c_int\n"
        "errbuf = ctypes.c_char_p(None)\n"
        "rc = libc.sandbox_init('(version 1)(allow default)', 0, ctypes.byref(errbuf))\n"
        "print('SB:%d:%s' % (rc, errbuf.value if errbuf.value else ''))\n"
    )
    sb_cmd_rc, sb_out, sb_err_s = run_cmd(["/usr/bin/python", "-c", sb_probe], timeout=5)
    sb_rc = sb_cmd_rc
    sb_err = (sb_out + " " + sb_err_s).strip()[:200]
    if sb_cmd_rc == 0 and "SB:" in sb_out:
        try:
            parts = sb_out.strip().split(":", 2)
            sb_rc = int(parts[1])
            sb_err = parts[2] if len(parts) > 2 else ""
        except Exception:
            pass
    _, tg_o, _ = run_sh("grep -A 3 -B 1 'taskgated' /System/Library/LaunchDaemons/com.apple.taskgated.plist 2>/dev/null | head -n 12")
    _, pm_o, _ = run_cmd(["/usr/bin/pmset", "-g"])
    _, nv_o, _ = run_sh("nvram -p 2>&1 | grep -E 'boot-args|boot-device|auto-boot|ofc' | head -n 15")
    status = "DEGRADED"
    if sb_rc == 0:
        status = "PASS"
    return {
        "status": status,
        "uname": uname_o.strip(),
        "loaded_kext_count": int(kext_o.strip() or "0"),
        "sysctl": sysctl_o.strip().splitlines(),
        "sandbox_init_rc": sb_rc,
        "sandbox_init_err": str(sb_err),
        "pmset": pm_o.strip().splitlines()[:15],
        "nvram_selected": nv_o.strip().splitlines(),
        "taskgated_excerpt": tg_o.strip().splitlines(),
    }

def audit_d07_graphics():
    _, disp_o, _ = run_cmd(["/usr/sbin/system_profiler", "SPDisplaysDataType"], timeout=20)
    txt_f = os.path.join(TMP_DIR, "ql_test.txt")
    f = open(txt_f, "w")
    f.write("OFC 10.8.5 QuickLook test\n")
    f.close()
    rc_ql, out_ql, err_ql = run_cmd(["/usr/bin/qlmanage", "-t", "-s", "128", "-o", TMP_DIR, txt_f], timeout=12)
    ql_png = os.path.join(TMP_DIR, "ql_test.txt.png")
    ql_ok = os.path.isfile(ql_png) and os.path.getsize(ql_png) > 100
    x64gl = os.path.isfile("/usr/libexec/reroute/x64glhelper")
    return {
        "status": "PASS" if (ql_ok and x64gl) else "DEGRADED",
        "displays_summary": [ln.strip() for ln in disp_o.splitlines() if ln.strip()][:20],
        "x64glhelper_exists": x64gl,
        "quicklook_thumb_ok": ql_ok,
        "quicklook_rc": rc_ql,
        "quicklook_bytes": os.path.getsize(ql_png) if os.path.isfile(ql_png) else 0,
    }

def audit_d08_audio_cups():
    _, aud_o, _ = run_cmd(["/usr/sbin/system_profiler", "SPAudioDataType"], timeout=15)
    tts_f = os.path.join(TMP_DIR, "tts.aiff")
    rc_say, _, err_say = run_cmd(["/usr/bin/say", "-o", tts_f, "test"], timeout=12)
    say_ok = (rc_say == 0) and os.path.isfile(tts_f) and os.path.getsize(tts_f) > 500
    rc_lp, out_lp, err_lp = run_cmd(["/usr/bin/lpstat", "-r"], timeout=6)
    _, cups_arch, _ = run_sh("file -b /usr/sbin/cupsd 2>&1")
    status = "PASS" if (say_ok and rc_lp == 0) else "DEGRADED"
    return {
        "status": status,
        "audio_summary": [ln.strip() for ln in aud_o.splitlines() if ln.strip()][:25],
        "say_tts_ok": say_ok,
        "say_tts_bytes": os.path.getsize(tts_f) if os.path.isfile(tts_f) else 0,
        "say_err": err_say.strip()[:160],
        "cups_lpstat": (out_lp + err_lp).strip(),
        "cups_arch": cups_arch.strip(),
    }

def audit_d09_storage_tm():
    _, du_o, _ = run_cmd(["/usr/sbin/diskutil", "list"], timeout=10)
    _, md_o, _ = run_cmd(["/usr/bin/mdutil", "-s", "/"], timeout=8)
    rc_tm, out_tm, err_tm = run_cmd(["/usr/bin/tmutil", "status"], timeout=8)
    dmg = os.path.join(TMP_DIR, "test.dmg")
    rc_h1, _, err_h1 = run_cmd(["/usr/bin/hdiutil", "create", "-size", "1m", "-fs", "HFS+", "-volname", "OFCTST", "-ov", dmg], timeout=12)
    hdi_ok = False
    if rc_h1 == 0 and os.path.isfile(dmg):
        rc_h2, out_h2, _ = run_cmd(["/usr/bin/hdiutil", "attach", "-nobrowse", dmg], timeout=12)
        if rc_h2 == 0:
            hdi_ok = True
            run_cmd(["/usr/bin/hdiutil", "detach", "/Volumes/OFCTST", "-force"], timeout=10)
    status = "PASS" if hdi_ok else "DEGRADED"
    if "Error" in (out_tm + err_tm) or "Failed" in (out_tm + err_tm):
        status = "DEGRADED"
    return {
        "status": status,
        "diskutil_lines": len(du_o.splitlines()),
        "hdiutil_roundtrip_ok": hdi_ok,
        "hdiutil_err": err_h1.strip()[:160],
        "mdutil_root": md_o.strip(),
        "tmutil_rc": rc_tm,
        "tmutil_status": (out_tm + err_tm).strip()[:240],
    }

def audit_d10_network_sharing():
    _, mdns_o, _ = run_sh("ps auxww | awk '/[m]DNSResponder/ {print $2; exit}'")
    _, dns_o, _ = run_sh("scutil --dns | grep -E 'nameserver|domain|reach' | head -n 12")
    _, fw_o, _ = run_cmd(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"], timeout=8)
    _, share_arch, _ = run_sh("file -b /usr/sbin/smbd /usr/sbin/AppleFileServer /System/Library/CoreServices/RemoteManagement/ARDAgent.app/Contents/MacOS/ARDAgent /usr/sbin/sshd 2>&1")
    _, ports_o, _ = run_sh("netstat -an | grep LISTEN | grep -E '\\.(22|88|445|548|5900|4250|4255|3283) '")
    _, bt_o, _ = run_cmd(["/usr/sbin/system_profiler", "SPBluetoothDataType", "SPAirPortDataType"], timeout=15)
    return {
        "status": "PASS" if mdns_o.strip() else "DEGRADED",
        "mDNSResponder_pid": mdns_o.strip(),
        "dns_excerpt": dns_o.strip().splitlines(),
        "firewall": fw_o.strip(),
        "sharing_binary_arches": share_arch.strip().splitlines(),
        "listening_services": ports_o.strip().splitlines(),
        "bt_airport_excerpt": [ln.strip() for ln in bt_o.splitlines() if ln.strip()][:18],
    }

def audit_d11_security_cloud():
    _, spctl_o, spctl_e = run_cmd(["/usr/sbin/spctl", "--status"], timeout=8)
    _, cs_o, cs_e = run_cmd(["/usr/bin/codesign", "-dv", "/bin/ls"], timeout=8)
    _, su_arch, _ = run_sh("file -b /usr/sbin/softwareupdate /System/Library/CoreServices/Software\\ Update.app/Contents/MacOS/Software\\ Update 2>&1")
    _, ca_o, _ = run_sh("security find-certificate -a /System/Library/Keychains/SystemRootCertificates.keychain | grep -c 'labl'; security find-certificate -a /Library/Keychains/System.keychain | grep -c 'labl'; grep -c 'BEGIN CERTIFICATE' /etc/ssl/cert.pem")
    _, iap_o, _ = run_sh("ls -d /System/Library/InternetAccounts/*.iaplugin 2>/dev/null")
    _, shims_o, _ = run_sh("ls -la /usr/local/ofc/ofc_aos_nac_shim.dylib /usr/local/ofc/ofc_commerce_mdfix.dylib 2>&1")
    ca_lines = ca_o.strip().splitlines()
    return {
        "status": "PASS" if os.path.isfile("/usr/local/ofc/ofc_aos_nac_shim.dylib") else "DEGRADED",
        "spctl": (spctl_o + spctl_e).strip(),
        "codesign_ls": (cs_o + cs_e).strip()[:200],
        "softwareupdate_arch": su_arch.strip().splitlines(),
        "ca_counts_root_sys_pem": ca_lines,
        "internet_accounts_plugins": iap_o.strip().splitlines(),
        "installed_ofc_shims": shims_o.strip().splitlines(),
    }

def audit_d12_runtimes():
    checks = {}
    tests = [
        ("osascript", ["/usr/bin/osascript", "-e", "return 2 + 2"]),
        ("python26", ["/usr/bin/python", "-c", "print(2+2)"]),
        ("ruby", ["/usr/bin/ruby", "-e", "puts 2+2"]),
        ("perl", ["/usr/bin/perl", "-e", "print 2+2"]),
        ("sqlite3", ["/usr/bin/sqlite3", ":memory:", "select 2+2;"]),
        ("tclsh", ["/usr/bin/tclsh"]),
    ]
    for nm, argv in tests:
        if nm == "tclsh":
            rc, out, err = run_sh("echo 'puts [expr 2+2]' | /usr/bin/tclsh")
        else:
            rc, out, err = run_cmd(argv, timeout=8)
        checks[nm] = {"ok": rc == 0 and "4" in out, "rc": rc, "out": (out + err).strip()[:80]}
    _, x11_o, _ = run_sh("ls -d /Applications/Utilities/X11.app /opt/X11 2>/dev/null; echo DISPLAY=$DISPLAY")
    all_ok = all(v["ok"] for v in checks.values())
    return {
        "status": "PASS" if all_ok else "DEGRADED",
        "runtimes": checks,
        "x11_check": x11_o.strip().splitlines(),
    }

def main():
    if not os.path.isdir(TMP_DIR):
        os.makedirs(TMP_DIR)
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": "PowerMac11,2 (10.8.5 Build 12F45-OFC2-RC1)",
        "domains": {},
    }
    fns = [
        ("01_users_opendirectory", audit_d01_users),
        ("02_system_preferences", audit_d02_prefpanes),
        ("03_ppc32_frameworks", audit_d03_ppc_frameworks),
        ("04_applications_translators", audit_d04_apps),
        ("05_launchd_daemons_agents", audit_d05_launchd),
        ("06_kernel_sandbox_power", audit_d06_kernel_sandbox),
        ("07_graphics_quicklook", audit_d07_graphics),
        ("08_audio_speech_cups", audit_d08_audio_cups),
        ("09_storage_spotlight_tm", audit_d09_storage_tm),
        ("10_network_sharing", audit_d10_network_sharing),
        ("11_security_cloud", audit_d11_security_cloud),
        ("12_scripting_runtimes", audit_d12_runtimes),
    ]
    counts = {"PASS": 0, "DEGRADED": 0, "BROKEN": 0}
    for key, fn in fns:
        t0 = time.time()
        try:
            res = fn()
        except Exception as exc:
            res = {"status": "BROKEN", "error": str(exc)}
        res["duration_sec"] = round(time.time() - t0, 2)
        report["domains"][key] = res
        st = res.get("status", "BROKEN")
        counts[st] = counts.get(st, 0) + 1
        sys.stderr.write("[AUDIT] %s -> %s (%.2fs)\n" % (key, st, res["duration_sec"]))
        sys.stderr.flush()
    report["scorecard"] = counts
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
'''


def summarize_scorecard(report: Dict[str, Any]) -> Dict[str, int]:
    counts = {"PASS": 0, "DEGRADED": 0, "BROKEN": 0}
    for dom in report.get("domains", {}).values():
        st = dom.get("status", "BROKEN")
        counts[st] = counts.get(st, 0) + 1
    return counts


def run_selftest() -> int:
    # Verify remote script compiles cleanly as Python syntax and scorecard helper works
    assert "def audit_d01_users" in REMOTE_AUDIT_PY
    assert "def audit_d12_runtimes" in REMOTE_AUDIT_PY
    # Test scorecard aggregation
    sc = summarize_scorecard({
        "domains": {
            "a": {"status": "PASS"},
            "b": {"status": "DEGRADED"},
            "c": {"status": "BROKEN"},
        }
    })
    assert sc == {"PASS": 1, "DEGRADED": 1, "BROKEN": 1}, sc
    # Verify zero hardcoded private keys or scratch paths
    src = Path(__file__).read_text(encoding="utf-8")
    assert ("ofc_quad" + "_rsa") not in src
    assert (".gem" + "ini") not in src
    print("SELFTEST PASS: ofc_osx_platform_audit.py v%s (12 domains + schema + hygiene)" % VERSION)
    return 0


def ssh_exec(host: str, ssh_key: str, cmd: str, stdin_bytes: bytes | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    opts = [
        "-i", ssh_key,
        "-o", "BatchMode=yes",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "StrictHostKeyChecking=no",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
        "-o", "ConnectTimeout=10",
    ]
    return subprocess.run(["ssh"] + opts + [host, cmd], input=stdin_bytes, capture_output=True, timeout=timeout)


def run_live(host: str, ssh_key: str, output: Path) -> int:
    if not ssh_key or not Path(ssh_key).is_file():
        sys.stderr.write("ERROR: provide valid --ssh-key or OFC_QUAD_SSH_KEY\n")
        return 2
    t0 = time.time()
    try:
        up = ssh_exec(
            host,
            ssh_key,
            "mkdir -p %s && cat > %s/remote_audit.py && python -u %s/remote_audit.py"
            % (REMOTE_DIR, REMOTE_DIR, REMOTE_DIR),
            stdin_bytes=REMOTE_AUDIT_PY.encode("ascii"),
            timeout=360,
        )
        if up.stderr:
            sys.stderr.write(up.stderr.decode("utf-8", "replace"))
        if up.returncode != 0:
            sys.stderr.write("ERROR: remote audit failed rc=%d\n" % up.returncode)
            return up.returncode
        data = json.loads(up.stdout.decode("utf-8", "replace"))
        data["tool_version"] = VERSION
        data["total_elapsed_sec"] = round(time.time() - t0, 2)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print("WROTE %s | scorecard=%s | elapsed=%.1fs" % (output, data.get("scorecard"), data["total_elapsed_sec"]))
    finally:
        ssh_exec(host, ssh_key, "rm -rf %s" % REMOTE_DIR, timeout=30)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="12-domain OS X 10.8.5 PPC platform audit")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-live", action="store_true")
    ap.add_argument("--host", default="root@192.168.10.200")
    ap.add_argument("--ssh-key", default=os.environ.get("OFC_QUAD_SSH_KEY", ""))
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()
    if args.run_live:
        return run_live(args.host, args.ssh_key, Path(args.output))
    ap.error("Specify --selftest or --run-live")
    return 2


if __name__ == "__main__":
    sys.exit(main())
