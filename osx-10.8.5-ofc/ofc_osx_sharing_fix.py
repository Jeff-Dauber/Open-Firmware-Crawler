#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ofc_osx_sharing_fix.py - Mac OS X 10.8.5-OFC1 System Preferences -> Sharing fix.

Compatible with Python 2.6.1 (target OS X 10.8.5-OFC1) and Python 3.x (host tests).

Commands:
  --selftest                          Run offline self-tests (no system mutations).
  --status                            Print Track-4 JSON contract & exit 0 if ok.
  --apply [--donor PATH]              Backup, verify PPC donor dylibs via rabin2,
          [--skip-donor-graft]        graft donor bundles, install writeconfigd +
          [--dry-run]                 shim + launchd plist, quarantine prewarm.
  --rollback [--backup-dir PATH]      Restore original bundles from backup.
"""
from __future__ import print_function

import datetime
import json
import optparse
import os
import plistlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile

LAUNCHD_LABEL = "com.apple.systempreferences.writeconfig"
LAUNCHD_PLIST_DST = "/System/Library/LaunchDaemons/com.apple.systempreferences.writeconfig.plist"
WRITECONFIGD_DST = "/usr/local/ofc/ofc_writeconfigd"
SHIM_DST = "/usr/local/ofc/ab_lockfile_shim.dylib"
PREWARM_PATH = "/usr/local/ofc/ofc_powerfox_prewarm.sh"
LAUNCHD_CONF_PATH = "/etc/launchd.conf"
BACKUP_ROOT = "/var/db/ofc_sharing_backup"
RABIN2_PATH = "/usr/local/bin/rabin2"
APPLE_WRITECONFIG_PATH = "/System/Library/PrivateFrameworks/Admin.framework/Versions/A/Resources/writeconfig"

DONOR_BUNDLES = [
    {
        "name": "ARDAgent.app",
        "rel_path": "System/Library/CoreServices/RemoteManagement/ARDAgent.app",
        "exe_rel": "Contents/MacOS/ARDAgent",
        "exe_mode": 0o4755,
    },
    {
        "name": "AppleVNCServer.bundle",
        "rel_path": "System/Library/CoreServices/RemoteManagement/AppleVNCServer.bundle",
        "exe_rel": "Contents/MacOS/AppleVNCServer",
        "exe_mode": 0o0755,
    },
    {
        "name": "RemoteDesktop.bundle",
        "rel_path": "System/Library/PreferencePanes/SharingPref.prefPane/Contents/Resources/RemoteDesktop.bundle",
        "exe_rel": "Contents/MacOS/RemoteDesktop",
        "exe_mode": 0o0755,
    },
]

FORBIDDEN_LAUNCHD_CONF_TOKENS = ("DYLD_INSERT_LIBRARIES", "X64_PCACHE_SYNC")

EXPECTED_STATUS_KEYS = (
    "ok",
    "launchd_label",
    "launchd_loaded",
    "writeconfigd_exists",
    "mach_service_reachable",
    "remote_desktop_bundle_has_ppc",
    "ardagent_has_ppc",
    "apple_vnc_has_ppc",
    "ab_lockfile_shim_present",
    "ssh_enabled",
    "errors",
)


def run_cmd(argv, timeout=30):
    """Run subprocess without shell; returns (rc, stdout_str, stderr_str)."""
    try:
        proc = subprocess.Popen(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, err = proc.communicate()
        if not isinstance(out, str):
            out = out.decode("utf-8", "replace")
        if not isinstance(err, str):
            err = err.decode("utf-8", "replace")
        return proc.returncode, out, err
    except OSError as exc:
        return 127, "", str(exc)


def parse_rabin2_libs(output):
    """Extract absolute dylib/framework paths from `rabin2 -a ppc -b 32 -l` output."""
    libs = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("[") or line.startswith("Linked"):
            continue
        match = re.search(r"(/[^\s]+)", line)
        if match:
            path = match.group(1)
            if path not in libs:
                libs.append(path)
    return libs


def verify_donor_binary(bin_path, rabin2_path=RABIN2_PATH, root_prefix="/", cmd_runner=run_cmd):
    """Verify binary exists, has PPC slice, and all rabin2-listed dylibs exist under root_prefix."""
    errors = []
    if not os.path.exists(bin_path):
        return False, ["missing donor binary: %s" % bin_path], []

    has_ppc, arch_err = binary_has_ppc_slice(bin_path, cmd_runner=cmd_runner)
    if not has_ppc:
        errors.append("no PPC slice in %s (%s)" % (bin_path, arch_err))
        return False, errors, []

    rc, out, err = cmd_runner([rabin2_path, "-a", "ppc", "-b", "32", "-l", bin_path])
    if rc != 0:
        errors.append("rabin2 failed on %s (rc=%d: %s)" % (bin_path, rc, err.strip()))
        return False, errors, []

    libs = parse_rabin2_libs(out)
    missing = []
    for lib in libs:
        # Resolve relative to root_prefix for offline testability
        rel = lib.lstrip("/")
        resolved = os.path.join(root_prefix, rel) if root_prefix != "/" else lib
        if not os.path.exists(resolved):
            missing.append(lib)
    if missing:
        errors.append("missing dylibs for %s: %s" % (bin_path, ", ".join(missing)))
        return False, errors, libs

    return True, errors, libs


def binary_has_ppc_slice(bin_path, cmd_runner=run_cmd):
    """Check whether Mach-O binary contains a ppc or ppc7400 architecture slice."""
    if not os.path.exists(bin_path):
        return False, "file missing"
    rc, out, err = cmd_runner(["/usr/bin/lipo", "-info", bin_path])
    if rc == 0 and out:
        tokens = out.lower().replace(":", " ").split()
        if "ppc" in tokens or "ppc7400" in tokens or "ppc750" in tokens or "ppc970" in tokens:
            return True, out.strip()
        return False, out.strip()
    rc2, out2, err2 = cmd_runner(["/usr/bin/file", bin_path])
    if rc2 == 0 and ("ppc" in out2.lower() or "powerpc" in out2.lower()):
        return True, out2.strip()
    return False, (out2 or err2 or out or err or "unknown arch").strip()


def validate_launchd_conf(path=LAUNCHD_CONF_PATH):
    """Return list of forbidden tokens found in /etc/launchd.conf."""
    if not os.path.exists(path):
        return []
    fh = open(path, "r")
    try:
        text = fh.read()
    finally:
        fh.close()
    bad = []
    for token in FORBIDDEN_LAUNCHD_CONF_TOKENS:
        if token in text:
            bad.append(token)
    return bad


def validate_writeconfig_plist_dict(data):
    """Validate com.apple.systempreferences.writeconfig launchd plist dictionary."""
    errors = []
    if data.get("Label") != LAUNCHD_LABEL:
        errors.append("Label mismatch: %r" % (data.get("Label"),))
    mach = data.get("MachServices")
    if not isinstance(mach, dict) or not mach.get(LAUNCHD_LABEL):
        errors.append("MachServices missing %s=true" % LAUNCHD_LABEL)
    prog = data.get("ProgramArguments")
    if not isinstance(prog, list) or not prog or prog[0] != WRITECONFIGD_DST:
        errors.append("ProgramArguments[0] must be %s" % WRITECONFIGD_DST)
    if data.get("UserName") != "root":
        errors.append("UserName must be root")
    if data.get("KeepAlive") is not False:
        errors.append("KeepAlive should be false (on-demand launchd daemon)")
    return errors


def read_plist_file(path):
    """Python 2.6 + Python 3 compatible XML plist reader."""
    if hasattr(plistlib, "load"):
        fh = open(path, "rb")
        try:
            return plistlib.load(fh)
        finally:
            fh.close()
    return plistlib.readPlist(path)


def check_ssh_enabled(cmd_runner=run_cmd):
    """Verify SSH daemon is loaded in launchd or TCP :22 is accepting connections."""
    rc, out, err = cmd_runner(["/bin/launchctl", "list"])
    if rc == 0 and "com.openssh.sshd" in out:
        return True
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2.0)
    try:
        sock.connect(("127.0.0.1", 22))
        return True
    except socket.error:
        return False
    finally:
        sock.close()


def check_mach_service_reachable(cmd_runner=run_cmd):
    """Check whether com.apple.systempreferences.writeconfig is registered in launchd."""
    rc, out, err = cmd_runner(["/bin/launchctl", "list", LAUNCHD_LABEL])
    if rc == 0:
        return True
    rc2, out2, err2 = cmd_runner(["/bin/launchctl", "bslist"])
    if rc2 == 0 and LAUNCHD_LABEL in out2:
        return True
    return False


def collect_status(cmd_runner=run_cmd, root_prefix="/"):
    """Collect Track-4 locked JSON status dictionary."""
    errors = []

    def rp(abs_path):
        if root_prefix == "/":
            return abs_path
        return os.path.join(root_prefix, abs_path.lstrip("/"))

    rc, out, err = cmd_runner(["/bin/launchctl", "list", LAUNCHD_LABEL])
    launchd_loaded = (rc == 0)
    if not launchd_loaded:
        errors.append("launchd job not loaded: %s" % LAUNCHD_LABEL)

    writeconfigd_exists = os.path.isfile(rp(WRITECONFIGD_DST)) and os.access(rp(WRITECONFIGD_DST), os.X_OK)
    if not writeconfigd_exists:
        errors.append("missing/non-exec %s" % WRITECONFIGD_DST)

    mach_reachable = check_mach_service_reachable(cmd_runner=cmd_runner)
    if not mach_reachable:
        errors.append("mach service unreachable: %s" % LAUNCHD_LABEL)

    rd_ok, rd_err = binary_has_ppc_slice(rp("/" + DONOR_BUNDLES[2]["rel_path"] + "/" + DONOR_BUNDLES[2]["exe_rel"]), cmd_runner=cmd_runner)
    if not rd_ok:
        errors.append("RemoteDesktop.bundle missing PPC slice: %s" % rd_err)

    ard_ok, ard_err = binary_has_ppc_slice(rp("/" + DONOR_BUNDLES[0]["rel_path"] + "/" + DONOR_BUNDLES[0]["exe_rel"]), cmd_runner=cmd_runner)
    if not ard_ok:
        errors.append("ARDAgent missing PPC slice: %s" % ard_err)

    vnc_ok, vnc_err = binary_has_ppc_slice(rp("/" + DONOR_BUNDLES[1]["rel_path"] + "/" + DONOR_BUNDLES[1]["exe_rel"]), cmd_runner=cmd_runner)
    if not vnc_ok:
        errors.append("AppleVNCServer missing PPC slice: %s" % vnc_err)

    shim_present = os.path.isfile(rp(SHIM_DST))
    if not shim_present:
        errors.append("missing %s" % SHIM_DST)

    ssh_enabled = check_ssh_enabled(cmd_runner=cmd_runner)
    if not ssh_enabled:
        errors.append("ssh not enabled")

    bad_launchd_conf = validate_launchd_conf(rp(LAUNCHD_CONF_PATH))
    if bad_launchd_conf:
        errors.append("forbidden tokens in launchd.conf: %s" % ", ".join(bad_launchd_conf))

    ok = (
        launchd_loaded
        and writeconfigd_exists
        and mach_reachable
        and rd_ok
        and ard_ok
        and vnc_ok
        and shim_present
        and ssh_enabled
        and not bad_launchd_conf
    )

    return {
        "ok": bool(ok),
        "launchd_label": LAUNCHD_LABEL,
        "launchd_loaded": bool(launchd_loaded),
        "writeconfigd_exists": bool(writeconfigd_exists),
        "mach_service_reachable": bool(mach_reachable),
        "remote_desktop_bundle_has_ppc": bool(rd_ok),
        "ardagent_has_ppc": bool(ard_ok),
        "apple_vnc_has_ppc": bool(vnc_ok),
        "ab_lockfile_shim_present": bool(shim_present),
        "ssh_enabled": bool(ssh_enabled),
        "errors": errors,
    }


def quarantine_prewarm(path=PREWARM_PATH, dry_run=False):
    """Rename stale ofc_powerfox_prewarm.sh -> .disabled if present."""
    dst = path + ".disabled"
    if not os.path.exists(path):
        return False, "absent"
    if dry_run:
        return True, "dry-run would rename %s -> %s" % (path, dst)
    if os.path.exists(dst):
        os.unlink(dst)
    os.rename(path, dst)
    return True, "renamed %s -> %s" % (path, dst)


def copy_bundle_preserving_metadata(src, dst):
    """Copy a macOS bundle preserving symlinks, ownership, and setuid modes."""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    if os.path.exists("/usr/bin/ditto"):
        rc, out, err = run_cmd(["/usr/bin/ditto", src, dst])
        if rc != 0:
            raise RuntimeError("ditto %s -> %s failed: %s" % (src, dst, err.strip()))
    else:
        shutil.copytree(src, dst, symlinks=True)


def apply_fix(donor_root="/Volumes/G5Quad", skip_donor_graft=False, dry_run=False,
              src_dir=None, backup_root=BACKUP_ROOT, root_prefix="/", cmd_runner=run_cmd):
    """Apply Sharing fix with full rabin2 preflight and backup."""
    if src_dir is None:
        src_dir = os.path.dirname(os.path.abspath(__file__))

    def rp(abs_path):
        if root_prefix == "/":
            return abs_path
        return os.path.join(root_prefix, abs_path.lstrip("/"))

    # 1. Refuse dirty /etc/launchd.conf
    bad_tokens = validate_launchd_conf(rp(LAUNCHD_CONF_PATH))
    if bad_tokens:
        raise RuntimeError("Refusing apply: forbidden tokens in %s: %s" % (
            LAUNCHD_CONF_PATH, ", ".join(bad_tokens)))

    # 2. Verify donor bundles BEFORE mutating anything
    donor_checks = []
    if not skip_donor_graft:
        for b in DONOR_BUNDLES:
            src_bundle = os.path.join(donor_root, b["rel_path"])
            src_exe = os.path.join(src_bundle, b["exe_rel"])
            ok, errs, libs = verify_donor_binary(
                src_exe, rabin2_path=RABIN2_PATH, root_prefix=root_prefix, cmd_runner=cmd_runner)
            if not ok:
                raise RuntimeError("Donor preflight failed for %s: %s" % (b["name"], "; ".join(errs)))
            donor_checks.append((b, src_bundle, libs))
            print("PREFLIGHT OK: %s (%d dylibs verified)" % (b["name"], len(libs)))

    # 3. Backup existing target bundles
    ts = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(backup_root, ts)
    if not dry_run and not skip_donor_graft:
        os.makedirs(backup_dir)
        for b, src_bundle, libs in donor_checks:
            dst_bundle = rp("/" + b["rel_path"])
            if os.path.exists(dst_bundle):
                bak_bundle = os.path.join(backup_dir, b["name"])
                copy_bundle_preserving_metadata(dst_bundle, bak_bundle)
                print("BACKUP OK: %s -> %s" % (dst_bundle, bak_bundle))
        # Record manifest for deterministic rollback
        manifest_fh = open(os.path.join(backup_dir, "manifest.json"), "w")
        try:
            json.dump({"timestamp": ts, "donor_root": donor_root, "bundles": DONOR_BUNDLES}, manifest_fh, indent=2)
        finally:
            manifest_fh.close()

    # 4. Graft donor bundles atomically with exact permissions (preserving 04755 root:wheel on ARDAgent)
    if not skip_donor_graft:
        for b, src_bundle, libs in donor_checks:
            dst_bundle = rp("/" + b["rel_path"])
            dst_exe = os.path.join(dst_bundle, b["exe_rel"])
            if dry_run:
                print("DRY-RUN GRAFT: %s -> %s (mode %o)" % (src_bundle, dst_bundle, b["exe_mode"]))
                continue
            tmp_bundle = dst_bundle + ".ofc_new"
            if os.path.exists(tmp_bundle):
                shutil.rmtree(tmp_bundle)
            copy_bundle_preserving_metadata(src_bundle, tmp_bundle)
            old_bundle = dst_bundle + ".ofc_old"
            if os.path.exists(old_bundle):
                shutil.rmtree(old_bundle)
            if os.path.exists(dst_bundle):
                os.rename(dst_bundle, old_bundle)
            os.rename(tmp_bundle, dst_bundle)
            if os.path.exists(old_bundle):
                shutil.rmtree(old_bundle)
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                os.chown(dst_exe, 0, 0)
            os.chmod(dst_exe, b["exe_mode"])
            print("GRAFT OK: %s (mode %04o)" % (dst_bundle, b["exe_mode"]))

    # 5. Install compiled daemon, shim, and LaunchDaemon plist if staged beside script
    staged_pairs = [
        (os.path.join(src_dir, "ofc_writeconfigd"), rp(WRITECONFIGD_DST), 0o0755),
        (os.path.join(src_dir, "ab_lockfile_shim.dylib"), rp(SHIM_DST), 0o0755),
        (os.path.join(src_dir, "com.apple.systempreferences.writeconfig.plist"), rp(LAUNCHD_PLIST_DST), 0o0644),
    ]
    for src_path, dst_path, mode in staged_pairs:
        if os.path.isfile(src_path):
            if src_path.endswith(".plist"):
                pdata = read_plist_file(src_path)
                perrs = validate_writeconfig_plist_dict(pdata)
                if perrs:
                    raise RuntimeError("Invalid plist %s: %s" % (src_path, "; ".join(perrs)))
            if dry_run:
                print("DRY-RUN INSTALL: %s -> %s (mode %04o)" % (src_path, dst_path, mode))
            else:
                parent = os.path.dirname(dst_path)
                if not os.path.isdir(parent):
                    os.makedirs(parent)
                shutil.copy2(src_path, dst_path)
                if hasattr(os, "geteuid") and os.geteuid() == 0:
                    os.chown(dst_path, 0, 0)
                os.chmod(dst_path, mode)
                print("INSTALL OK: %s (mode %04o)" % (dst_path, mode))

    # 6. Quarantine stale PowerFox prewarm script
    q_changed, q_msg = quarantine_prewarm(rp(PREWARM_PATH), dry_run=dry_run)
    print("PREWARM: %s" % q_msg)

    # 7. Load launchd daemon (on-demand)
    plist_path = rp(LAUNCHD_PLIST_DST)
    if not dry_run and root_prefix == "/" and os.path.isfile(plist_path):
        cmd_runner(["/bin/launchctl", "unload", plist_path])
        rc, out, err = cmd_runner(["/bin/launchctl", "load", "-w", plist_path])
        if rc != 0:
            raise RuntimeError("launchctl load failed (rc=%d): %s" % (rc, err.strip()))
        print("LAUNCHD OK: loaded %s" % LAUNCHD_LABEL)

    return backup_dir


def rollback_fix(backup_dir=None, backup_root=BACKUP_ROOT, root_prefix="/", cmd_runner=run_cmd):
    """Restore backed-up Sharing bundles and unload ofc_writeconfigd."""
    def rp(abs_path):
        if root_prefix == "/":
            return abs_path
        return os.path.join(root_prefix, abs_path.lstrip("/"))

    if backup_dir is None:
        if not os.path.isdir(backup_root):
            raise RuntimeError("No backup root found at %s" % backup_root)
        entries = sorted([d for d in os.listdir(backup_root) if os.path.isdir(os.path.join(backup_root, d))])
        if not entries:
            raise RuntimeError("No backups found under %s" % backup_root)
        backup_dir = os.path.join(backup_root, entries[-1])

    if root_prefix == "/" and os.path.isfile(LAUNCHD_PLIST_DST):
        cmd_runner(["/bin/launchctl", "unload", "-w", LAUNCHD_PLIST_DST])

    for b in DONOR_BUNDLES:
        bak_bundle = os.path.join(backup_dir, b["name"])
        dst_bundle = rp("/" + b["rel_path"])
        if os.path.exists(bak_bundle):
            copy_bundle_preserving_metadata(bak_bundle, dst_bundle)
            dst_exe = os.path.join(dst_bundle, b["exe_rel"])
            if os.path.exists(dst_exe):
                if hasattr(os, "geteuid") and os.geteuid() == 0:
                    os.chown(dst_exe, 0, 0)
                os.chmod(dst_exe, b["exe_mode"])
            print("RESTORE OK: %s -> %s" % (bak_bundle, dst_bundle))

    return backup_dir


def run_selftest():
    """Offline self-test verifying parsers, validators, guards, and status JSON schema."""
    sample_rabin2 = (
        "[Libs]\n"
        "/usr/lib/libSystem.B.dylib\n"
        "/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation\n"
        "/usr/lib/libcrypto.0.9.7.dylib\n"
    )
    libs = parse_rabin2_libs(sample_rabin2)
    assert len(libs) == 3, libs
    assert libs[0] == "/usr/lib/libSystem.B.dylib"

    tmp = tempfile.mkdtemp(prefix="ofc_sharing_selftest_")
    try:
        # Test launchd.conf validator
        lc_clean = os.path.join(tmp, "launchd_clean.conf")
        fh = open(lc_clean, "w")
        fh.write("setenv CI_DEFAULT_OPENCL_USAGE 0\n")
        fh.close()
        assert validate_launchd_conf(lc_clean) == []

        lc_dirty = os.path.join(tmp, "launchd_dirty.conf")
        fh = open(lc_dirty, "w")
        fh.write("setenv DYLD_INSERT_LIBRARIES /tmp/bad.dylib\nsetenv X64_PCACHE_SYNC 1\n")
        fh.close()
        assert set(validate_launchd_conf(lc_dirty)) == set(FORBIDDEN_LAUNCHD_CONF_TOKENS)

        # Test prewarm quarantine
        pw = os.path.join(tmp, "ofc_powerfox_prewarm.sh")
        fh = open(pw, "w")
        fh.write("#!/bin/sh\n")
        fh.close()
        changed, msg = quarantine_prewarm(pw, dry_run=False)
        assert changed and not os.path.exists(pw) and os.path.exists(pw + ".disabled")

        # Test plist validator
        good_plist = {
            "Label": LAUNCHD_LABEL,
            "MachServices": {LAUNCHD_LABEL: True},
            "ProgramArguments": [WRITECONFIGD_DST],
            "UserName": "root",
            "KeepAlive": False,
        }
        assert validate_writeconfig_plist_dict(good_plist) == []
        bad_plist = dict(good_plist)
        bad_plist["UserName"] = "nobody"
        assert len(validate_writeconfig_plist_dict(bad_plist)) == 1

        # Test status JSON contract shape
        def fake_runner(argv):
            if argv[0] == "/bin/launchctl":
                return 0, "com.openssh.sshd\n" + LAUNCHD_LABEL + "\n", ""
            if argv[0] == "/usr/bin/lipo":
                return 0, "Architectures in the fat file: x are: i386 ppc\n", ""
            return 0, "", ""

        for rel in (
            WRITECONFIGD_DST,
            SHIM_DST,
            "/" + DONOR_BUNDLES[0]["rel_path"] + "/" + DONOR_BUNDLES[0]["exe_rel"],
            "/" + DONOR_BUNDLES[1]["rel_path"] + "/" + DONOR_BUNDLES[1]["exe_rel"],
            "/" + DONOR_BUNDLES[2]["rel_path"] + "/" + DONOR_BUNDLES[2]["exe_rel"],
        ):
            p = os.path.join(tmp, rel.lstrip("/"))
            parent = os.path.dirname(p)
            if not os.path.isdir(parent):
                os.makedirs(parent)
            fh = open(p, "w")
            fh.write("bin")
            fh.close()
            os.chmod(p, 0o0755)

        st = collect_status(cmd_runner=fake_runner, root_prefix=tmp)
        for k in EXPECTED_STATUS_KEYS:
            assert k in st, "missing key %s" % k
        assert st["ok"] is True, st
        assert st["errors"] == [], st
        line = json.dumps(st, separators=(",", ":"))
        assert "\n" not in line
    finally:
        shutil.rmtree(tmp)

    print("SELFTEST OK")
    return 0


def main(argv=None):
    parser = optparse.OptionParser(usage="%prog [--selftest | --status | --apply | --rollback]")
    parser.add_option("--selftest", action="store_true", dest="selftest", default=False)
    parser.add_option("--status", action="store_true", dest="status", default=False)
    parser.add_option("--apply", action="store_true", dest="apply_fix", default=False)
    parser.add_option("--rollback", action="store_true", dest="rollback", default=False)
    parser.add_option("--donor", dest="donor", default="/Volumes/G5Quad")
    parser.add_option("--skip-donor-graft", action="store_true", dest="skip_donor_graft", default=False)
    parser.add_option("--dry-run", action="store_true", dest="dry_run", default=False)
    parser.add_option("--backup-dir", dest="backup_dir", default=None)
    parser.add_option("--src-dir", dest="src_dir", default=None)
    opts, args = parser.parse_args(argv)

    if opts.selftest:
        return run_selftest()
    if opts.status:
        st = collect_status()
        print(json.dumps(st, separators=(",", ":")))
        return 0 if st["ok"] else 1
    if opts.apply_fix:
        apply_fix(
            donor_root=opts.donor,
            skip_donor_graft=opts.skip_donor_graft,
            dry_run=opts.dry_run,
            src_dir=opts.src_dir,
        )
        return 0
    if opts.rollback:
        rollback_fix(backup_dir=opts.backup_dir)
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
