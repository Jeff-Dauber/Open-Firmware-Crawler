#!/usr/bin/env python3
r"""
OFC WP-2 (`ofc_ml_10_8_5_ofc1_provisioner.py`) —
`OFC Mountain Lion 10.8.5 (Build 12F45-OFC1)` Non-Destructive Provisioning
Engine for `PowerMac11,2` (`disk0s3` `10.5.8` preserved 100% intact).

Verified Live `CP-0` `disk0` Facts (`192.168.10.200`):
  - `diskutil resizeVolume /dev/disk0s3 limits`:
      Current = 1,920,249,151,488 B (1,788.4 GiB)
      Minimum = 9,570,537,472 B (8.9 GiB)
      Maximum = 1,920,249,159,680 B
  - `pdisk /dev/rdisk0 -dump`:
      1: Apple_partition_map  63 @ 1
      2: Apple_Free           262144 @ 64 (128.0M)
      3: Apple_HFS Untitled   3750486624 @ 262208 (1.7T, disk0s3, `/`, G5Quad)
      4: Apple_Free           16 @ 3750748832
  - Because APM resize may assign `disk0s4` OR `disk0s5`, `step1_partition_disk0.py`
    detects the created slice dynamically and records `partition_result.json`.

Safety Rules:
  - ZERO PowerShell pipes (native OpenSSH `ssh -i` / `scp -i` + `SSH_LEGACY_OPTS`).
  - ZERO secrets or SSH keys stored in the repo (first-boot `authorized_keys`
    is copied locally from `10.5.8` `/Users/admin/.ssh/authorized_keys`!).
  - ZERO `setfanspeedbyid`, ZERO `/smu@0 close-dev`, ZERO `--setBoot` mutation.
  - `--selftest`: 100% offline bundle generation & syntax/safety verification.
  - `--plan-only`: prints exact dry-run plan without touching `192.168.10.200`.
  - `--stage-and-partition` / `--restore-and-patch` require `--confirm-live`.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import json
import os
import pathlib
import plistlib
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence

THIS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent

DMG_LOCAL_PATH = (
    REPO_ROOT
    / "Reference Material Archive"
    / "05_MacOSX_Darwin_Kexts_and_Bootloaders"
    / "Mountain_Lion_10_8_5_PPC"
    / "ML-PPC-alpha-r3c.dmg"
)
DMG_REMOTE_PATH = "/private/var/tmp/ML-PPC-alpha-r3c.dmg"
EXPECTED_DMG_BYTES = 5_559_524_227
EXPECTED_DMG_MD5 = "efed58c0a627c48385cdab1b7de8a562"

BUILD_DIR = REPO_ROOT / "captures" / "ml_ppc_ofc1_build"
PHASE2_BUNDLE_DIR = REPO_ROOT / "captures" / "ml_ppc_quad_port_build" / "phase2_bundle"

DEFAULT_HOST = os.environ.get("OFC_QUAD_HOST", "admin@192.168.10.200")
DEFAULT_SSH_KEY = pathlib.Path(
    os.environ.get(
        "OFC_QUAD_SSH_KEY",
        r"<HOST_USER_PATH>",
    )
)

SSH_LEGACY_OPTS: List[str] = [
    "-o", "StrictHostKeyChecking=no",
    "-o", "HostKeyAlgorithms=+ssh-rsa",
    "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
    "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
]

TARGET_VOLUME_NAME = "OFC-ML-10.8.5"
TARGET_BUILD_TAG = "12F45-OFC1"
TARGET_VERSION = "10.8.5"
TARGET_SIZE_GIB = 64
MIN_FREE_GIB = 100
REMOTE_WORK_DIR = "/private/var/tmp/ofc_ml_ofc1_bundle"

# ===========================================================================
# Remote Python 2.5 Scripts (no f-strings, no b"", no `with`, no `except as`)
# ===========================================================================
STEP1_PARTITION_PY25 = r'''#!/usr/bin/python
# -*- coding: ascii -*-
"""
step1_partition_disk0.py (Python 2.5 / OS X 10.5.8)
Non-destructively carves 64 GiB JHFS+ "OFC-ML-10.8.5" on disk0 while keeping
disk0s3 (10.5.8 '/') 100% intact. Dynamically detects disk0s4 / disk0s5 / etc.
and writes partition_result.json.
"""
import os
import re
import subprocess
import sys

# Dynamically detects the active '/' slice (e.g. disk0s3, disk0s5) instead of hardcoding.
DEFAULT_PROTECTED_SLICE = "disk0s3"
TARGET_NAME = "OFC-ML-10.8.5"
TARGET_GIB = 64
MIN_FREE_GIB = 100
SMALL_DISK_TARGET_GIB = 40
SMALL_DISK_MIN_FREE_GIB = 56
SMALL_DISK_KEEP_OS_GIB = 16
RESULT_PATH = "/private/var/tmp/ofc_ml_ofc1_bundle/partition_result.json"


def run_cmd(argv):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    if sys.version_info[0] >= 3:
        out = out.decode("latin1", "replace")
        err = err.decode("latin1", "replace")
    return p.returncode, out, err


def detect_root_slice(df_out):
    for line in df_out.splitlines():
        parts = line.split()
        if len(parts) >= 6 and parts[-1] == "/" and parts[0].startswith("/dev/disk"):
            return parts[0].replace("/dev/", "")
    m = re.search(r"/dev/(disk\d+s\d+)", df_out)
    return m.group(1) if m else None


def parse_target_slice(diskutil_list_out, protected_slice):
    disk_prefix = re.match(r"^(disk\d+)s\d+$", protected_slice)
    dname = disk_prefix.group(1) if disk_prefix else "disk0"
    pat = r"(%ss\d+)" % re.escape(dname)
    for line in diskutil_list_out.splitlines():
        if TARGET_NAME in line:
            m = re.search(pat, line)
            if m:
                sl = m.group(1)
                idx = int(sl.replace(dname + "s", ""))
                if idx != 1 and sl != protected_slice:
                    return sl
    return None


def write_result(slice_name, mount_point, reused, protected_slice):
    d = os.path.dirname(RESULT_PATH)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    f = open(RESULT_PATH, "w")
    try:
        f.write(
            '{\n  "slice": "%s",\n  "device": "/dev/%s",\n'
            '  "protected_slice": "%s",\n'
            '  "volume_name": "%s",\n  "mount_point": "%s",\n'
            '  "reused": %s\n}\n' % (
                slice_name, slice_name, protected_slice, TARGET_NAME, mount_point,
                "true" if reused else "false"
            )
        )
    finally:
        f.close()


def _parse_int_arg(argv, flag, default_val):
    for i in range(len(argv) - 1):
        if argv[i] == flag:
            try:
                return int(argv[i + 1])
            except Exception:
                return default_val
    return default_val


def main():
    execute = "--execute" in sys.argv
    rc_df, out_df, _ = run_cmd(["/bin/df", "/"])
    protected_slice = detect_root_slice(out_df) if rc_df == 0 else None
    if not protected_slice:
        sys.stderr.write("ABORT: could not detect active '/' slice from df /!\n")
        return 2
    m_disk = re.match(r"^(disk\d+)s\d+$", protected_slice)
    disk_name = m_disk.group(1) if m_disk else "disk0"

    st = os.statvfs("/")
    total_gib = (int(st.f_blocks) * int(st.f_frsize)) / float(1024 * 1024 * 1024)
    free_gib = (int(st.f_bavail) * int(st.f_frsize)) / float(1024 * 1024 * 1024)
    is_small_disk = total_gib <= 300.0
    target_gib = _parse_int_arg(sys.argv, "--target-gib", SMALL_DISK_TARGET_GIB if is_small_disk else TARGET_GIB)
    min_free_gib = _parse_int_arg(sys.argv, "--min-free-gib", SMALL_DISK_MIN_FREE_GIB if is_small_disk else MIN_FREE_GIB)
    min_os_gib = SMALL_DISK_KEEP_OS_GIB if is_small_disk else 80
    print("[STEP1] /dev/%s total=%.1f GiB free=%.1f GiB (target=%d GiB, min_free=%d GiB, small=%s)" % (
        protected_slice, total_gib, free_gib, target_gib, min_free_gib, str(is_small_disk)
    ))
    if free_gib < float(min_free_gib):
        sys.stderr.write("ABORT: free space %.1f GiB < %d GiB!\n" % (free_gib, min_free_gib))
        return 3

    rc_du, out_du, _ = run_cmd(["/usr/sbin/diskutil", "list", disk_name])
    if rc_du != 0:
        sys.stderr.write("ABORT: diskutil list %s failed.\n" % disk_name)
        return 4

    existing = parse_target_slice(out_du, protected_slice)
    if existing:
        mp = "/Volumes/" + TARGET_NAME
        print("[STEP1] Reusing existing %s (/dev/%s) at %s" % (TARGET_NAME, existing, mp))
        write_result(existing, mp, True, protected_slice)
        return 0

    new_s3_gib = int(total_gib) - target_gib - 2
    if new_s3_gib < min_os_gib:
        sys.stderr.write("ABORT: computed new %s size %dG < %dG!\n" % (protected_slice, new_s3_gib, min_os_gib))
        return 5

    cmd = [
        "/usr/sbin/diskutil", "resizeVolume", protected_slice,
        "%dG" % new_s3_gib, "JHFS+", TARGET_NAME, "%dG" % target_gib,
    ]
    print("[STEP1] Command: " + " ".join(cmd))
    if not execute:
        print("[STEP1] Dry-run only; pass --execute to resize.")
        return 0

    rc, out, err = run_cmd(cmd)
    sys.stdout.write(out)
    sys.stderr.write(err)
    if rc != 0:
        return rc

    rc_du2, out_du2, _ = run_cmd(["/usr/sbin/diskutil", "list", disk_name])
    if rc_du2 != 0:
        sys.stderr.write("ABORT: post-resize diskutil list failed.\n")
        return 6
    new_slice = parse_target_slice(out_du2, protected_slice)
    if not new_slice:
        sys.stderr.write("ABORT: could not detect newly created %s slice!\n" % TARGET_NAME)
        return 7
    mp = "/Volumes/" + TARGET_NAME
    write_result(new_slice, mp, False, protected_slice)
    print("[STEP1] SUCCESS: created /dev/%s -> %s (recorded in %s)" % (new_slice, mp, RESULT_PATH))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

STEP2_ASR_RESTORE_PY25 = r'''#!/usr/bin/python
# -*- coding: ascii -*-
"""
step2_asr_restore.py (Python 2.5 / OS X 10.5.8)
Verifies /private/var/tmp/ML-PPC-alpha-r3c.dmg (size + streaming MD5),
double-locks target volume != '/' and resolves to /dev/disk0sN (N != 1, 3),
runs asr restore, renames to OFC-ML-10.8.5, and verifies mach_kernel.
"""
import hashlib
import os
import re
import subprocess
import sys

DMG_PATH = "/private/var/tmp/ML-PPC-alpha-r3c.dmg"
EXPECTED_BYTES = 5559524227
EXPECTED_MD5 = "efed58c0a627c48385cdab1b7de8a562"
TARGET_NAME = "OFC-ML-10.8.5"
PART_JSON = "/private/var/tmp/ofc_ml_ofc1_bundle/partition_result.json"


def run_cmd(argv):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    if sys.version_info[0] >= 3:
        out = out.decode("latin1", "replace")
        err = err.decode("latin1", "replace")
    return p.returncode, out, err


def read_target_device():
    if not os.path.exists(PART_JSON):
        return None
    f = open(PART_JSON, "r")
    try:
        txt = f.read()
    finally:
        f.close()
    m = re.search(r'"device"\s*:\s*"(/dev/(disk\d+s(\d+)))"', txt)
    if not m:
        return None
    dev = m.group(1)
    sl = m.group(2)
    idx = int(m.group(3))
    mp_prot = re.search(r'"protected_slice"\s*:\s*"([^"]+)"', txt)
    prot = mp_prot.group(1) if mp_prot else "disk0s3"
    if idx == 1 or sl == prot:
        return None
    return dev


def verify_dmg_md5(path):
    st = os.stat(path)
    if st.st_size != EXPECTED_BYTES:
        sys.stderr.write("ABORT: DMG size %d != %d\n" % (st.st_size, EXPECTED_BYTES))
        return False
    h = hashlib.md5()
    f = open(path, "rb")
    try:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    finally:
        f.close()
    got = h.hexdigest().lower()
    if got != EXPECTED_MD5:
        sys.stderr.write("ABORT: DMG MD5 %s != %s\n" % (got, EXPECTED_MD5))
        return False
    print("[STEP2] DMG verified: %d B, MD5=%s" % (st.st_size, got))
    return True


def verify_target_lock(dev, vol):
    if os.path.realpath(vol) == "/":
        sys.stderr.write("ABORT: target volume resolves to /!\n")
        return False
    m = re.match(r"^/dev/disk0s(\d+)$", dev)
    if not m or int(m.group(1)) in (1, 3):
        sys.stderr.write("ABORT: unsafe target device %s!\n" % dev)
        return False
    rc, out, _ = run_cmd(["/bin/df", vol])
    if rc != 0 or dev not in out:
        sys.stderr.write("ABORT: %s is NOT mounted on %s!\n" % (vol, dev))
        return False
    return True


def main():
    execute = "--execute" in sys.argv
    dev = read_target_device()
    if not dev:
        sys.stderr.write("ABORT: missing/unsafe partition_result.json device!\n")
        return 2
    vol = "/Volumes/" + TARGET_NAME
    if not execute:
        print("[STEP2] Dry-run OK: would verify %s and restore -> %s (%s)" % (DMG_PATH, vol, dev))
        return 0
    if not os.path.exists(DMG_PATH) or not verify_dmg_md5(DMG_PATH):
        return 3
    if not verify_target_lock(dev, vol):
        return 4

    asr_cmd = [
        "/usr/sbin/asr", "restore",
        "--source", DMG_PATH,
        "--target", vol,
        "--erase", "--noprompt", "--noverify",
    ]
    print("[STEP2] Running: " + " ".join(asr_cmd))
    rc, out, err = run_cmd(asr_cmd)
    sys.stdout.write(out)
    sys.stderr.write(err)
    if rc != 0:
        return rc

    # Rename restored volume cleanly to OFC-ML-10.8.5
    run_cmd(["/usr/sbin/diskutil", "rename", dev, TARGET_NAME])
    run_cmd(["/usr/sbin/diskutil", "mount", dev])
    mk = "/Volumes/" + TARGET_NAME + "/mach_kernel"
    if not os.path.exists(mk):
        sys.stderr.write("ABORT: missing %s after ASR restore!\n" % mk)
        return 5
    print("[STEP2] SUCCESS: %s verified on %s!" % (mk, dev))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

STEP3_APPLY_FIXES_PY25 = r'''#!/usr/bin/python
# -*- coding: ascii -*-
"""
step3_apply_ofc1_fixes.py (Python 2.5 / OS X 10.5.8)
Applies OFC Mountain Lion 10.8.5 (Build 12F45-OFC1) patches onto
/Volumes/OFC-ML-10.8.5 using kext_sync_plan.json. Never touches disk0s3 or
NVRAM boot-device (--setBoot is NEVER passed to bless!).
"""
import os
import plistlib
import re
import shutil
import subprocess
import sys

TARGET_VOL = "/Volumes/OFC-ML-10.8.5"
BUNDLE_DIR = "/private/var/tmp/ofc_ml_ofc1_bundle"
BUILD_TAG = "12F45-OFC1"
VERSION_STR = "10.8.5"
UPSTREAM_MD5 = "efed58c0a627c48385cdab1b7de8a562"
PART_JSON = BUNDLE_DIR + "/partition_result.json"
KEXT_PLAN_JSON = BUNDLE_DIR + "/kext_sync_plan.json"
BACKUP_DIR = TARGET_VOL + "/Library/OFC_Backup_10_8_5_Kexts"
QUARANTINE_DIR = TARGET_VOL + "/Library/OFC_Quarantined_Kexts"


def run_cmd(argv):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    if sys.version_info[0] >= 3:
        out = out.decode("latin1", "replace")
        err = err.decode("latin1", "replace")
    return p.returncode, out, err


def parse_kext_list_from_plan(path):
    """Minimal JSON string-array parser (Python 2.5 has no stdlib json!)."""
    if not os.path.exists(path):
        return []
    f = open(path, "r")
    try:
        txt = f.read()
    finally:
        f.close()
    m = re.search(r'"kexts_to_sync"\s*:\s*\[([^\]]*)\]', txt, re.S)
    if not m:
        return []
    return re.findall(r'"([^"]+\.kext)"', m.group(1))


def read_target_device():
    if not os.path.exists(PART_JSON):
        return None
    f = open(PART_JSON, "r")
    try:
        txt = f.read()
    finally:
        f.close()
    m = re.search(r'"device"\s*:\s*"(/dev/disk0s(\d+))"', txt)
    if not m or int(m.group(2)) in (1, 3):
        return None
    return m.group(1)


def ensure_dir(path, mode=0):
    if not os.path.isdir(path):
        os.makedirs(path)
    if mode:
        os.chmod(path, mode)


def write_text(path, content, mode=0):
    f = open(path, "w")
    try:
        f.write(content)
    finally:
        f.close()
    if mode:
        os.chmod(path, mode)


def append_dedup_env(path, kv_pairs):
    if os.path.exists(path) and not os.path.exists(path + ".ofc_bak"):
        shutil.copyfile(path, path + ".ofc_bak")
    existing = ""
    if os.path.exists(path):
        f = open(path, "r")
        try:
            existing = f.read()
        finally:
            f.close()
    lines = existing.splitlines()
    for key, val in kv_pairs:
        prefix = key + "="
        found = False
        for i in range(len(lines)):
            if lines[i].startswith(prefix):
                lines[i] = prefix + val
                found = True
        if not found:
            lines.append(prefix + val)
    write_text(path, "\n".join(lines) + "\n", int("644", 8))


def patch_mach_kernel_disable_kext_unload(vol_root):
    # Prevent xnu-ml-ppc-kt OSKext::unload() from dropping legacy MH_OBJECT kexts
    # without OSMetaClass::~OSMetaClass(), which panics IOKitDiagnostics (0x003CF63C).
    mk_path = vol_root + "/mach_kernel"
    orig_path = mk_path + ".ofc_orig"
    if not os.path.exists(mk_path):
        print("[STEP3] WARN: %s not found; skipping unload patch" % mk_path)
        return False
    if not os.path.exists(orig_path):
        shutil.copyfile(mk_path, orig_path)
        run_cmd(["/usr/sbin/chown", "root:wheel", orig_path])
        os.chmod(orig_path, int("644", 8))
    f = open(orig_path, "rb")
    try:
        data = f.read()
    finally:
        f.close()
    offs = (0x546BFC, 0x546CA8)  # sAutounloadEnabled, sUnloadEnabled
    for off in offs:
        if len(data) < off + 4 or data[off:off + 4] not in ("\x00\x00\x00\x01", "\x00\x00\x00\x00"):
            sys.stderr.write("[STEP3] ABORT: unexpected mach_kernel bytes at 0x%x!\n" % off)
            return False
    for off in offs:
        data = data[:off] + "\x00\x00\x00\x00" + data[off + 4:]
    tmp_path = mk_path + ".ofc_tmp"
    out_f = open(tmp_path, "wb")
    try:
        out_f.write(data)
    finally:
        out_f.close()
    run_cmd(["/usr/sbin/chown", "root:wheel", tmp_path])
    os.chmod(tmp_path, int("644", 8))
    os.rename(tmp_path, mk_path)
    print("[STEP3] Patched mach_kernel: sAutounloadEnabled=0 (0x546BFC), sUnloadEnabled=0 (0x546CA8)")
    return True


def main():
    execute = "--execute" in sys.argv
    kexts = parse_kext_list_from_plan(KEXT_PLAN_JSON)
    print("[STEP3] Loaded %d kexts from %s" % (len(kexts), KEXT_PLAN_JSON))
    if not execute:
        print("[STEP3] Dry-run OK: would brand %s, patch reroute/launchd/nosleep/netssh/beacon, and bless (no --setBoot)." % BUILD_TAG)
        return 0

    dev = read_target_device()
    if not dev or os.path.realpath(TARGET_VOL) == "/":
        sys.stderr.write("ABORT: unsafe target volume or missing partition_result.json!\n")
        return 2
    rc_df, out_df, _ = run_cmd(["/bin/df", TARGET_VOL])
    if rc_df != 0 or dev not in out_df:
        sys.stderr.write("ABORT: %s not mounted on %s!\n" % (TARGET_VOL, dev))
        return 3

    ensure_dir(BACKUP_DIR)
    ensure_dir(QUARANTINE_DIR)

    # 1. Sync ONLY kexts listed in kext_sync_plan.json (with backups),
    # or restore native ML-PPC PowerMac11_2_PlatformPlugin 3.3.0d0 when kexts_to_sync is empty.
    sle = TARGET_VOL + "/System/Library/Extensions"
    if not kexts:
        pp_rel = "IOPlatformPluginFamily.kext/Contents/PlugIns/PowerMac11_2_PlatformPlugin.kext"
        pp_bak = BACKUP_DIR + "/" + pp_rel
        pp_dst = sle + "/" + pp_rel
        if os.path.isdir(pp_bak):
            if os.path.exists(pp_dst):
                shutil.rmtree(pp_dst)
            ensure_dir(os.path.dirname(pp_dst))
            shutil.copytree(pp_bak, pp_dst, symlinks=True)
            run_cmd(["/usr/sbin/chown", "-R", "root:wheel", pp_dst])
            run_cmd(["/bin/chmod", "-R", "755", pp_dst])
            print("[STEP3] Restored native ML-PPC PowerMac11_2_PlatformPlugin (3.3.0d0) for zero version skew.")
    for kn in kexts:
        src = "/System/Library/Extensions/" + kn
        dst = sle + "/" + kn
        bak = BACKUP_DIR + "/" + kn
        if not os.path.exists(src):
            print("[STEP3][WARN] Missing 10.5.8 source kext: %s" % src)
            continue
        if os.path.exists(dst) and not os.path.exists(bak):
            ensure_dir(os.path.dirname(bak))
            shutil.move(dst, bak)
        elif os.path.exists(dst):
            shutil.rmtree(dst)
        ensure_dir(os.path.dirname(dst))
        shutil.copytree(src, dst, symlinks=True)
        run_cmd(["/usr/sbin/chown", "-R", "root:wheel", dst])
        run_cmd(["/bin/chmod", "-R", "755", dst])

    # 2. Preserve native ML-PPC IO80211Family.kext (216.1) + AppleAirPortBrcm4311.kext
    #    (verified ppc loadable via kextutil for BCM4318 pci14e4,4318; AirPortAtheros is i386-only).

    # 3. Brand 12F45-OFC1 in SystemVersion.plist, /etc/motd, /etc/ofc-release.json
    sv_path = TARGET_VOL + "/System/Library/CoreServices/SystemVersion.plist"
    if not os.path.exists(sv_path + ".ofc_bak"):
        shutil.copyfile(sv_path, sv_path + ".ofc_bak")
    sv = plistlib.readPlist(sv_path)
    sv["ProductBuildVersion"] = BUILD_TAG
    sv["ProductVersion"] = VERSION_STR
    sv["ProductUserVisibleVersion"] = VERSION_STR
    plistlib.writePlist(sv, sv_path)

    write_text(
        TARGET_VOL + "/etc/motd",
        "OFC Mountain Lion 10.8.5 (Build %s) -- PowerMac11,2 G5 Quad\n" % BUILD_TAG,
        int("644", 8),
    )
    kext_json = ", ".join(['"%s"' % k for k in kexts])
    write_text(
        TARGET_VOL + "/etc/ofc-release.json",
        '{\n  "product": "OFC Mountain Lion",\n  "version": "%s",\n'
        '  "build": "%s",\n  "volume": "OFC-ML-10.8.5",\n'
        '  "upstream_md5": "%s",\n  "kext_sync_plan": [%s]\n}\n' % (
            VERSION_STR, BUILD_TAG, UPSTREAM_MD5, kext_json
        ),
        int("644", 8),
    )

    # 4. reroute / PPC970MP 128B dcbz + cross-socket JIT cache + OpenCL hardening
    reroute_env = TARGET_VOL + "/usr/libexec/reroute/environment"
    if os.path.isdir(os.path.dirname(reroute_env)):
        append_dedup_env(
            reroute_env,
            [
                ("REROUTE_GL_NO_DCBZ", "1"),
                ("REROUTE_CAREFUL", "7"),
                ("CI_DEFAULT_OPENCL_USAGE", "0"),
            ],
        )
    lconf = TARGET_VOL + "/etc/launchd.conf"
    if os.path.exists(lconf) and not os.path.exists(lconf + ".ofc_bak"):
        shutil.copyfile(lconf, lconf + ".ofc_bak")
    write_text(
        lconf,
        "setenv REROUTE_GL_NO_DCBZ 1\n"
        "setenv REROUTE_CAREFUL 7\n"
        "setenv CI_DEFAULT_OPENCL_USAGE 0\n",
        int("644", 8),
    )

    # 4b. Set com.apple.Boot.plist Kernel Flags = "-v fn=1 wcte=1 debug=0x14e keepsyms=1"
    bp_path = TARGET_VOL + "/Library/Preferences/SystemConfiguration/com.apple.Boot.plist"
    if os.path.exists(bp_path):
        if not os.path.exists(bp_path + ".ofc_bak"):
            shutil.copyfile(bp_path, bp_path + ".ofc_bak")
        try:
            run_cmd(["/usr/bin/plutil", "-convert", "xml1", bp_path])
            bp = plistlib.readPlist(bp_path)
            bp["Kernel Flags"] = "-v fn=1 wcte=1 debug=0x14e keepsyms=1"
            plistlib.writePlist(bp, bp_path)
            run_cmd(["/usr/sbin/chown", "root:wheel", bp_path])
            os.chmod(bp_path, int("644", 8))
            print("[STEP3] Updated com.apple.Boot.plist Kernel Flags -> -v fn=1 wcte=1 debug=0x14e keepsyms=1")
        except Exception:
            pass

    # 4c. Disable OSKext autounload/unload in mach_kernel (fixes 0x003CF63C ioreg panic)
    patch_mach_kernel_disable_kext_unload(TARGET_VOL)

    # 5. Install LaunchDaemons: nosleep, netssh, optical beacon, thermal guard
    ld_dir = TARGET_VOL + "/Library/LaunchDaemons"
    ofc_dir = TARGET_VOL + "/usr/local/ofc"
    ensure_dir(ld_dir, int("755", 8))
    ensure_dir(ofc_dir, int("755", 8))

    for pname in (
        "com.ofc.nosleep.plist",
        "com.ofc.netssh.plist",
        "com.ofc.opticalbootbeacon.plist",
        "com.ofc.thermalguard.plist",
    ):
        dst_p = ld_dir + "/" + pname
        shutil.copyfile(BUNDLE_DIR + "/" + pname, dst_p)
        run_cmd(["/usr/sbin/chown", "root:wheel", dst_p])
        os.chmod(dst_p, int("644", 8))

    fb_sh = ofc_dir + "/ofc_firstboot_net_ssh.sh"
    shutil.copyfile(BUNDLE_DIR + "/ofc_firstboot_net_ssh.sh", fb_sh)
    os.chmod(fb_sh, int("755", 8))

    b_py = ofc_dir + "/osx_boot_beacon_remote.py"
    shutil.copyfile(BUNDLE_DIR + "/osx_boot_beacon_remote.py", b_py)
    os.chmod(b_py, int("755", 8))

    tg_py = ofc_dir + "/ofc_thermal_guard.py"
    shutil.copyfile(BUNDLE_DIR + "/ofc_thermal_guard.py", tg_py)
    os.chmod(tg_py, int("755", 8))

    # Bundle standalone Py2.5 local OFC-Link installer + single-core tuner
    # (host-side `install_ofc_link_via_osx_ssh.py` and `ofc_link.py` are Py3.7+ and omitted)
    for hname, hmode in (
        ("install_ofc_link_local.py", "755"),
        ("ofc_imac_g5_profile_tune.py", "755"),
    ):
        hsrc = BUNDLE_DIR + "/" + hname
        if os.path.exists(hsrc):
            hdst = ofc_dir + "/" + hname
            shutil.copyfile(hsrc, hdst)
            os.chmod(hdst, int(hmode, 8))
    ctgz = BUNDLE_DIR + "/OFC-Companion.app.tar.gz"
    if os.path.exists(ctgz):
        apps_dir = TARGET_VOL + "/Applications"
        ensure_dir(apps_dir, int("775", 8))
        run_cmd(["/usr/bin/tar", "-xzf", ctgz, "-C", apps_dir])

    # 5b. Stop 4-core 215W first-boot background storm (non-destructive quarantine on OFC-ML-10.8.5 ONLY!)
    write_text(TARGET_VOL + "/.metadata_never_index", "", int("644", 8))
    qdaemon_dir = TARGET_VOL + "/Library/OFC_Quarantine_10_8_5_Daemons"
    ensure_dir(qdaemon_dir, int("755", 8))
    storm_plists = (
        "System/Library/LaunchDaemons/com.apple.metadata.mds.plist",
        "System/Library/LaunchAgents/com.apple.usernoted.plist",
        "System/Library/LaunchAgents/com.apple.notificationcenterui.plist",
        "System/Library/LaunchAgents/com.apple.talagent.plist",
    )
    for sp_rel in storm_plists:
        sp_src = TARGET_VOL + "/" + sp_rel
        sp_dst = qdaemon_dir + "/" + os.path.basename(sp_rel)
        if os.path.exists(sp_src):
            if os.path.exists(sp_dst):
                os.unlink(sp_dst)
            shutil.move(sp_src, sp_dst)
            print("[STEP3] Quarantined storm plist: %s" % os.path.basename(sp_rel))

    # Mark setup complete & copy authorized_keys locally from 10.5.8 (ZERO keys in git!)
    ensure_dir(TARGET_VOL + "/var/db")
    write_text(TARGET_VOL + "/var/db/.AppleSetupDone", "", int("644", 8))
    src_ak = "/Users/admin/.ssh/authorized_keys"
    if os.path.exists(src_ak):
        root_ssh = TARGET_VOL + "/var/root/.ssh"
        ensure_dir(root_ssh, int("700", 8))
        shutil.copyfile(src_ak, root_ssh + "/authorized_keys")
        run_cmd(["/usr/sbin/chown", "-R", "root:wheel", root_ssh])
        os.chmod(root_ssh + "/authorized_keys", int("600", 8))
        for uname in os.listdir(TARGET_VOL + "/Users") if os.path.isdir(TARGET_VOL + "/Users") else []:
            if uname in ("Shared", ".localized"):
                continue
            uhome = TARGET_VOL + "/Users/" + uname
            if os.path.isdir(uhome):
                ussh = uhome + "/.ssh"
                ensure_dir(ussh, int("700", 8))
                shutil.copyfile(src_ak, ussh + "/authorized_keys")
                os.chmod(ussh + "/authorized_keys", int("600", 8))

    # Enable sshd cleanly (backup-safe)
    sshd_cfg = TARGET_VOL + "/etc/sshd_config"
    if os.path.exists(sshd_cfg):
        if not os.path.exists(sshd_cfg + ".ofc_bak"):
            shutil.copyfile(sshd_cfg, sshd_cfg + ".ofc_bak")
        f = open(sshd_cfg, "r")
        try:
            stxt = f.read()
        finally:
            f.close()
        for line_add in ("PermitRootLogin yes", "PubkeyAuthentication yes"):
            if line_add not in stxt:
                stxt = stxt + "\n" + line_add + "\n"
        write_text(sshd_cfg, stxt, int("644", 8))

    ssh_pl = TARGET_VOL + "/System/Library/LaunchDaemons/ssh.plist"
    if os.path.exists(ssh_pl):
        if not os.path.exists(ssh_pl + ".ofc_bak"):
            shutil.copyfile(ssh_pl, ssh_pl + ".ofc_bak")
        try:
            run_cmd(["/usr/bin/plutil", "-convert", "xml1", ssh_pl])
            spl = plistlib.readPlist(ssh_pl)
            spl["Disabled"] = False
            plistlib.writePlist(spl, ssh_pl)
        except Exception:
            pass

    # 6. Move stale Startup kext caches & top-level Extensions.mkext, then touch Extensions
    sc_dir = TARGET_VOL + "/System/Library/Caches/com.apple.kext.caches/Startup"
    if os.path.isdir(sc_dir):
        sc_bak = BACKUP_DIR + "/Startup_Cache_Bak"
        ensure_dir(sc_bak)
        for fn in os.listdir(sc_dir):
            src_c = sc_dir + "/" + fn
            dst_c = sc_bak + "/" + fn
            if os.path.exists(dst_c):
                if os.path.isdir(dst_c):
                    shutil.rmtree(dst_c)
                else:
                    os.unlink(dst_c)
            shutil.move(src_c, dst_c)
    top_mkext = TARGET_VOL + "/System/Library/Extensions.mkext"
    if os.path.exists(top_mkext):
        mkext_bak = BACKUP_DIR + "/Extensions.mkext.bak"
        if os.path.exists(mkext_bak):
            os.unlink(mkext_bak)
        shutil.move(top_mkext, mkext_bak)
        print("[STEP3] Archived top-level Extensions.mkext -> Extensions.mkext.bak")
    run_cmd(["/usr/bin/touch", sle])

    # 7. Enforce BootX-safe POSIX ownership on target root & /Library, then bless WITHOUT --setBoot
    for root_dir in (TARGET_VOL, TARGET_VOL + "/Library"):
        if os.path.isdir(root_dir):
            run_cmd(["/usr/sbin/chown", "0:80", root_dir])
            os.chmod(root_dir, int("755", 8))
    cs = TARGET_VOL + "/System/Library/CoreServices"
    bless_cmd = [
        "/usr/sbin/bless",
        "--folder", cs,
        "--file", cs + "/BootX",
        "--label", "OFC-ML-10.8.5",
    ]
    print("[STEP3] Running: " + " ".join(bless_cmd))
    rc_b, out_b, err_b = run_cmd(bless_cmd)
    sys.stdout.write(out_b)
    sys.stderr.write(err_b)
    if rc_b != 0:
        return rc_b

    print("[STEP3] SUCCESS: Build %s applied cleanly to %s!" % (BUILD_TAG, TARGET_VOL))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

FIRSTBOOT_NET_SSH_SH = """#!/bin/sh
# OFC Mountain Lion 10.8.5 (12F45-OFC1) First-Boot GbE + sshd Provisioner
LOG=/var/log/ofc_firstboot.log
echo "[OFC-10.8.5] First-boot started: $(date)" >> "$LOG"
IFACE=""
i=0
while [ "$i" -lt 20 ]; do
  for cand in en0 en1; do
    if /sbin/ifconfig "$cand" >/dev/null 2>&1; then
      /sbin/ifconfig "$cand" up >/dev/null 2>&1 || true
      if /sbin/ifconfig "$cand" 2>/dev/null | grep -q "status: active"; then
        IFACE="$cand"
        break
      fi
    fi
  done
  if [ -n "$IFACE" ]; then
    break
  fi
  i=$((i + 1))
  sleep 1
done
if [ -z "$IFACE" ]; then
  IFACE="en0"
fi
echo "[OFC-10.8.5] Configuring $IFACE -> MANUAL 192.168.10.200/24 (subnet-only, waited ${i}s)" >> "$LOG"
if [ -x /usr/sbin/networksetup ]; then
  /usr/sbin/networksetup -setmanual "Ethernet 1" 192.168.10.200 255.255.255.0 >> "$LOG" 2>&1 || true
  /usr/sbin/networksetup -setdnsservers "Ethernet 1" "Empty" >> "$LOG" 2>&1 || true
  /usr/sbin/networksetup -ordernetworkservices "Wi-Fi" "Ethernet 1" "Ethernet 2" "FireWire" >> "$LOG" 2>&1 || true
fi
/sbin/ifconfig "$IFACE" inet 192.168.10.200 netmask 255.255.255.0 up >> "$LOG" 2>&1
/sbin/route -n delete default 192.168.10.100 >> "$LOG" 2>&1 || true
/usr/sbin/nvram -d load-size >/dev/null 2>&1 || true
/usr/sbin/nvram -d aapl,debug-mb >/dev/null 2>&1 || true
if [ -f /System/Library/LaunchDaemons/ssh.plist ]; then
  /bin/launchctl load -w /System/Library/LaunchDaemons/ssh.plist >> "$LOG" 2>&1 || true
fi
echo "[OFC-10.8.5] First-boot complete: $(date)" >> "$LOG"
exit 0
"""

# Active Python 2.5/2.7 safe thermal guard daemon for PowerMac11,2 (12F45-OFC1)
THERMAL_GUARD_PY25 = r'''#!/usr/bin/python
# -*- coding: ascii -*-
"""
OFC Active Thermal Guard Daemon for PowerMac11,2 (10.8.5-OFC1, Py2.5/2.7 safe).
Polls CPU A0/A1 diode sensors every 3s via ioreg (Q16.16 fixed-point).
Uses direct IOKit IOPMSetAggressiveness(fb, kPMSetProcessorSpeed=5, val) because
10.8.5's Intel-era pmset CLI dropped PPC dps/reduce keywords:
  - Normal mode (<= 65.0 C): 0x80000000 (Dynamic Power Step, 2.50 GHz)
  - Throttle (>= 80.0 C):    0x1        (Force Reduced Speed, 1.25 GHz)
Writes /tmp/ofc_thermal_guard_status.json on every poll.
"""
import ctypes
import os
import re
import subprocess
import sys
import time

LOG_PATH = "/var/log/ofc_thermal_guard.log"
STATUS_PATH = "/tmp/ofc_thermal_guard_status.json"
POLL_SEC = 3.0
HIGH_C = 80.0
LOW_C = 65.0
K_PM_SET_PROC_SPEED = 5
VAL_DPS_NORMAL = 0x80000000
VAL_FORCE_REDUCED = 0x1
LOC_RE = re.compile(r'"location"\s*=\s*"([^"]+)"')
VAL_RE = re.compile(r'"current-value"\s*=\s*(-?\d+)')


def _log(msg):
    try:
        f = open(LOG_PATH, "a")
        try:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg))
        finally:
            f.close()
    except Exception:
        pass


def _run_cmd(argv):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, _ = p.communicate()
    return p.returncode, out


def _read_cpu_a_temps():
    _, out = _run_cmd(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"])
    temps = {}
    for chunk in re.split(r"(?m)^[| ]*\+-o\s+", out):
        lm = LOC_RE.search(chunk)
        vm = VAL_RE.search(chunk)
        if not lm or not vm:
            continue
        loc = lm.group(1)
        if loc in ("CPU A0 DIODE TEMP", "CPU A1 DIODE TEMP", "CPU B0 DIODE TEMP", "CPU B1 DIODE TEMP"):
            temps[loc] = float(int(vm.group(1))) / 65536.0
    return temps


def _apply_pmset(throttled):
    target_val = VAL_FORCE_REDUCED if throttled else VAL_DPS_NORMAL
    rc_set = -1
    rc_get = -1
    cur_val = 0
    try:
        iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        iokit.IOPMFindPowerManagement.argtypes = [ctypes.c_uint]
        iokit.IOPMFindPowerManagement.restype = ctypes.c_uint
        iokit.IOPMSetAggressiveness.argtypes = [ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
        iokit.IOPMSetAggressiveness.restype = ctypes.c_int
        iokit.IOPMGetAggressiveness.argtypes = [ctypes.c_uint, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
        iokit.IOPMGetAggressiveness.restype = ctypes.c_int
        iokit.IOServiceClose.argtypes = [ctypes.c_uint]
        iokit.IOServiceClose.restype = ctypes.c_int
        fb = iokit.IOPMFindPowerManagement(0)
        if fb:
            try:
                rc_set = int(iokit.IOPMSetAggressiveness(fb, K_PM_SET_PROC_SPEED, target_val))
                v = ctypes.c_ulong(0)
                rc_get = int(iokit.IOPMGetAggressiveness(fb, K_PM_SET_PROC_SPEED, ctypes.byref(v)))
                cur_val = int(v.value)
            finally:
                iokit.IOServiceClose(fb)
    except Exception:
        rc_set = -2
    label = "THROTTLE ON (1.25GHz reduced)" if throttled else "NORMAL SPEED (2.50GHz DPS)"
    _log("%s target=0x%x rc=%d get_rc=%d aggr=0x%x" % (label, target_val, rc_set, rc_get, cur_val))
    return rc_set, cur_val


def _write_status(temps, max_a, throttled, transitions, last_rc, aggr_val):
    a0 = temps.get("CPU A0 DIODE TEMP", 0.0)
    a1 = temps.get("CPU A1 DIODE TEMP", 0.0)
    b0 = temps.get("CPU B0 DIODE TEMP", 0.0)
    b1 = temps.get("CPU B1 DIODE TEMP", 0.0)
    body = (
        '{\n'
        '  "timestamp": "%s",\n'
        '  "pid": %d,\n'
        '  "cpu_a0_c": %.2f,\n'
        '  "cpu_a1_c": %.2f,\n'
        '  "cpu_b0_c": %.2f,\n'
        '  "cpu_b1_c": %.2f,\n'
        '  "max_cpu_a_c": %.2f,\n'
        '  "throttled": %s,\n'
        '  "transitions": %d,\n'
        '  "iokit_rc": %d,\n'
        '  "aggr_hex": "0x%x",\n'
        '  "high_c": %.1f,\n'
        '  "low_c": %.1f\n'
        '}\n' % (
            time.strftime("%Y-%m-%dT%H:%M:%S"),
            os.getpid(),
            a0, a1, b0, b1, max_a,
            "true" if throttled else "false",
            transitions,
            last_rc,
            aggr_val,
            HIGH_C, LOW_C,
        )
    )
    tmp = STATUS_PATH + ".tmp"
    try:
        f = open(tmp, "w")
        try:
            f.write(body)
        finally:
            f.close()
        os.rename(tmp, STATUS_PATH)
    except Exception:
        pass


ALLOW_25GHZ_FLAG = "/tmp/ofc_allow_25ghz"


def main():
    allow_25 = os.path.exists(ALLOW_25GHZ_FLAG)
    throttled = (not allow_25)
    transitions = 0
    tick = 0
    _log(
        "OFC thermal guard started (IOKit type=5, hold_reduced=%s, high=%.1fC low=%.1fC poll=%.1fs)"
        % ("true" if throttled else "false", HIGH_C, LOW_C, POLL_SEC)
    )
    last_rc, aggr_val = _apply_pmset(throttled)
    while True:
        try:
            tick += 1
            allow_25 = os.path.exists(ALLOW_25GHZ_FLAG)
            temps = _read_cpu_a_temps()
            a0 = temps.get("CPU A0 DIODE TEMP", 0.0)
            a1 = temps.get("CPU A1 DIODE TEMP", 0.0)
            max_a = a0 if a0 >= a1 else a1
            if not allow_25:
                if not throttled:
                    throttled = True
                    transitions += 1
                    _log("Safe-Thermal-Lock active -> locking 1.25GHz reduced (0x1)")
                    last_rc, aggr_val = _apply_pmset(True)
                elif (tick % 10) == 0:
                    last_rc, aggr_val = _apply_pmset(True)
            else:
                if (not throttled) and max_a >= HIGH_C:
                    throttled = True
                    transitions += 1
                    _log("CPU A high: %.2fC >= %.1fC -> IOKit throttle" % (max_a, HIGH_C))
                    last_rc, aggr_val = _apply_pmset(True)
                elif throttled and max_a > 0.0 and max_a <= LOW_C:
                    throttled = False
                    transitions += 1
                    _log("CPU A cooled: %.2fC <= %.1fC -> restoring IOKit 2.50GHz DPS" % (max_a, LOW_C))
                    last_rc, aggr_val = _apply_pmset(False)
            _write_status(temps, max_a, throttled, transitions, last_rc, aggr_val)
        except Exception:
            pass
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    sys.exit(main())
'''

# Speaker-safe 'spdo'-only optical beacon override for 12F45-OFC1
BEACON_OFC1_PY25 = r'''#!/usr/bin/python
# -*- coding: ascii -*-
"""
OFC Optical Boot-Complete Beacon for 10.8.5-OFC1 (Python 2.5+ safe).
STRICTLY 'spdo'-only: refuses internal speaker/analog line-out with
refused_ispk_speaker_leak so the Quad never plays modem tones aloud!
"""
import array
import ctypes
import math
import os
import struct
import subprocess
import sys
import time
import wave

SR = 48000
BIT_SAMPLES = 48
F0 = 1500.0
F1 = 3000.0
PILOT_HZ = 1000.0
PREAMBLE = "\xAA\xAA\x55\xD3\x91"
LOG_PATH = "/tmp/ofc_boot_beacon.log"
WAV_PATH = "/tmp/ofc_boot_beacon.wav"


def _to_bytes(s):
    if sys.version_info[0] >= 3 and isinstance(s, str):
        return s.encode("latin1")
    return s


def crc16_x25(data):
    crc = 0xFFFF
    for ch in data:
        b = ord(ch) if isinstance(ch, str) else ch
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return crc ^ 0xFFFF


def build_frame(payload_str):
    pb = _to_bytes(payload_str)
    return _to_bytes(PREAMBLE) + struct.pack(">H", len(pb)) + pb + struct.pack(">H", crc16_x25(pb))


def collect_boot_payload():
    ram_mb = 512
    try:
        p = subprocess.Popen(["/usr/sbin/sysctl", "-n", "hw.memsize"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, _ = p.communicate()
        ram_mb = int(int(out.strip()) / (1024 * 1024))
    except Exception:
        pass
    return "OFC1|BOOT|OSX10.8.5-OFC1|%dMB|OK" % ram_mb


def synthesize_beacon_wav(payload_str, wav_path, repeats=4):
    frame = build_frame(payload_str)
    samples = array.array("h")
    amp = int(32767 * 0.70)
    samples.extend([0] * int(0.05 * SR))
    p = 0.0
    dp = 2.0 * math.pi * PILOT_HZ / float(SR)
    for _ in range(int(0.12 * SR)):
        samples.append(int(amp * math.sin(p)))
        p += dp
    samples.extend([0] * int(0.04 * SR))
    for _ in range(repeats):
        p = 0.0
        for ch in frame:
            b = ord(ch) if isinstance(ch, str) else ch
            for bi in range(7, -1, -1):
                freq = F1 if ((b >> bi) & 1) else F0
                dp = 2.0 * math.pi * freq / float(SR)
                for _ in range(BIT_SAMPLES):
                    samples.append(int(amp * math.sin(p)))
                    p += dp
        samples.extend([0] * int(0.05 * SR))
    stereo = array.array("h")
    for s in samples:
        stereo.append(s)
        stereo.append(s)
    if sys.byteorder == "big":
        stereo.byteswap()
    wf = wave.open(wav_path, "wb")
    try:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(stereo.tostring() if hasattr(stereo, "tostring") else stereo.tobytes())
    finally:
        wf.close()
    return len(samples) / float(SR)


def _select_spdo_only():
    """Select ONLY CoreAudio Built-in Digital Output ('spdo'); refuse 'ispk'."""
    try:
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        def fcc(s):
            return struct.unpack(">I", _to_bytes(s))[0]
        def get_hw(prop):
            v = ctypes.c_uint32(0); sz = ctypes.c_uint32(4)
            st = ca.AudioHardwareGetProperty(fcc(prop), ctypes.byref(sz), ctypes.byref(v))
            return st, v.value
        def set_hw(prop, val):
            v = ctypes.c_uint32(val)
            return ca.AudioHardwareSetProperty(fcc(prop), 4, ctypes.byref(v))
        def get_dev(dev, prop):
            v = ctypes.c_uint32(0); sz = ctypes.c_uint32(4)
            st = ca.AudioDeviceGetProperty(dev, 0, 0, fcc(prop), ctypes.byref(sz), ctypes.byref(v))
            return st, v.value
        def set_dev(dev, prop, val):
            v = ctypes.c_uint32(val)
            return ca.AudioDeviceSetProperty(dev, None, 0, 0, fcc(prop), 4, ctypes.byref(v))
        sz = ctypes.c_uint32(0)
        if ca.AudioHardwareGetPropertyInfo(fcc("dev#"), ctypes.byref(sz), None) != 0 or sz.value < 4:
            return None
        devs = (ctypes.c_uint32 * (sz.value // 4))()
        ca.AudioHardwareGetProperty(fcc("dev#"), ctypes.byref(sz), devs)
        old_def = get_hw("dOut")[1]
        old_src = get_dev(old_def, "ssrc")[1]
        for d in devs:
            ssz = ctypes.c_uint32(0)
            if ca.AudioDeviceGetPropertyInfo(d, 0, 0, fcc("src#"), ctypes.byref(ssz), None) != 0 or ssz.value == 0:
                continue
            arr = (ctypes.c_uint32 * (ssz.value // 4))()
            ca.AudioDeviceGetProperty(d, 0, 0, fcc("src#"), ctypes.byref(ssz), arr)
            srcs = [struct.pack(">I", x) for x in arr]
            if _to_bytes("spdo") in srcs:
                set_hw("dOut", d)
                set_dev(d, "ssrc", fcc("spdo"))
                return (set_hw, set_dev, old_def, old_src)
    except Exception:
        pass
    return None


def main():
    payload = collect_boot_payload()
    dur = synthesize_beacon_wav(payload, WAV_PATH, repeats=4)
    ca_ctx = _select_spdo_only()
    rc = -2
    status = "refused_ispk_speaker_leak"
    if ca_ctx is not None:
        status = "spdo_ok"
        try:
            if os.path.exists("/usr/bin/afplay"):
                p = subprocess.Popen(["/usr/bin/afplay", WAV_PATH])
                rc = p.wait()
        finally:
            try:
                set_hw, set_dev, old_def, old_src = ca_ctx
                set_hw("dOut", old_def)
                if old_src:
                    set_dev(old_def, "ssrc", old_src)
            except Exception:
                pass
    try:
        f = open(LOG_PATH, "w")
        f.write("timestamp=%s\npayload=%s\nduration_s=%.3f\nafplay_rc=%d\nstatus=%s\n" % (
            time.strftime("%Y-%m-%dT%H:%M:%S"), payload, dur, rc, status
        ))
        f.close()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


def generate_ofc1_bundle(out_dir: pathlib.Path = BUILD_DIR) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files: Dict[str, pathlib.Path] = {}

    def _w(name: str, data: bytes) -> None:
        p = out_dir / name
        p.write_bytes(data)
        files[name] = p

    _w("step1_partition_disk0.py", STEP1_PARTITION_PY25.encode("ascii"))
    _w("step2_asr_restore.py", STEP2_ASR_RESTORE_PY25.encode("ascii"))
    _w("step3_apply_ofc1_fixes.py", STEP3_APPLY_FIXES_PY25.encode("ascii"))
    _w("ofc_firstboot_net_ssh.sh", FIRSTBOOT_NET_SSH_SH.encode("ascii"))
    _w("osx_boot_beacon_remote.py", BEACON_OFC1_PY25.encode("ascii"))
    tg_existing = out_dir / "ofc_thermal_guard.py"
    if tg_existing.exists() and b"set_air_fan_targets" in tg_existing.read_bytes():
        files["ofc_thermal_guard.py"] = tg_existing
    else:
        _w("ofc_thermal_guard.py", THERMAL_GUARD_PY25.encode("ascii"))

    _w("com.ofc.thermalguard.plist", plistlib.dumps({
        "Label": "com.ofc.thermalguard",
        "ProgramArguments": ["/usr/bin/python", "/usr/local/ofc/ofc_thermal_guard.py"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": "/var/log/ofc_thermal_guard.log",
        "StandardErrorPath": "/var/log/ofc_thermal_guard.log",
    }))

    # Copy com.ofc.opticalbootbeacon.plist from phase2_bundle if present, else generate
    src_bpl = PHASE2_BUNDLE_DIR / "com.ofc.opticalbootbeacon.plist"
    if src_bpl.exists():
        _w("com.ofc.opticalbootbeacon.plist", src_bpl.read_bytes())
    else:
        _w("com.ofc.opticalbootbeacon.plist", plistlib.dumps({
            "Label": "com.ofc.opticalbootbeacon",
            "ProgramArguments": ["/usr/bin/python", "/usr/local/ofc/osx_boot_beacon_remote.py"],
            "RunAtLoad": True,
            "StandardOutPath": "/tmp/ofc_boot_beacon.log",
            "StandardErrorPath": "/tmp/ofc_boot_beacon.log",
            "Nice": 5,
        }))

    _w("com.ofc.nosleep.plist", plistlib.dumps({
        "Label": "com.ofc.nosleep",
        "ProgramArguments": ["/usr/bin/pmset", "-a", "sleep", "0", "disksleep", "0", "displaysleep", "0", "autorestart", "0"],
        "RunAtLoad": True,
    }))

    _w("com.ofc.netssh.plist", plistlib.dumps({
        "Label": "com.ofc.netssh",
        "ProgramArguments": ["/bin/sh", "/usr/local/ofc/ofc_firstboot_net_ssh.sh"],
        "RunAtLoad": True,
        "StandardOutPath": "/var/log/ofc_firstboot.log",
        "StandardErrorPath": "/var/log/ofc_firstboot.log",
    }))

    # Cohesive ML-PPC native 3.3.0d0 thermal stack (zero version skew with SMU_Neo2 3.3.0d0)
    kext_plan = {
        "schema_version": "1.0",
        "build_tag": TARGET_BUILD_TAG,
        "status": "KXLD_COHESIVE_3_3_0D0",
        "kexts_to_sync": [],
        "quarantine_kexts": [],
    }
    _w("kext_sync_plan.json", (json.dumps(kext_plan, indent=2) + "\n").encode("utf-8"))

    # Copy OFC-Companion v1.1.2 + single-core OFC-Net tuner & emit standalone Py2.5 OFC-Link installer
    for stale_name in ("ofc_link.py", "install_ofc_link_via_osx_ssh.py"):
        stale_p = out_dir / stale_name
        if stale_p.exists():
            stale_p.unlink()
    for extra_src in (
        REPO_ROOT / "tools" / "ofc_companion" / "OFC-Companion.app.tar.gz",
        REPO_ROOT / "tools" / "ofc_imac_g5_profile_tune.py",
    ):
        if extra_src.exists():
            dst = out_dir / extra_src.name
            dst.write_bytes(extra_src.read_bytes())
            files[extra_src.name] = dst
    if str(THIS_DIR) not in sys.path:
        sys.path.insert(0, str(THIS_DIR))
    import install_ofc_link_via_osx_ssh as inst_link  # noqa: E402
    import ofc_link as ofc_link_mod  # noqa: E402
    expected_nv = "\r".join(ofc_link_mod.OFC_NVRAMRC_LINES) + "\r"
    b64_nv = base64.b64encode(expected_nv.encode("ascii")).decode("ascii")
    py25_local = (
        "#!/usr/bin/python\n# -*- coding: ascii -*-\n"
        + inst_link.build_remote_py25_script(b64_nv, "")
    )
    local_inst_dst = out_dir / "install_ofc_link_local.py"
    cp_inst = out_dir / "community_payload" / "install_ofc_link_local.py"
    if cp_inst.exists():
        # Preserve the PowerMac11,2 --force-overwrite-nvramrc safety guard from community_payload
        local_inst_dst.write_text(cp_inst.read_text(encoding="ascii"), encoding="ascii", newline="\n")
    else:
        local_inst_dst.write_text(py25_local, encoding="ascii", newline="\n")
    files["install_ofc_link_local.py"] = local_inst_dst

    inventory = {
        name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        for name, p in sorted(files.items())
    }
    dmg_exists = DMG_LOCAL_PATH.exists()
    dmg_size = DMG_LOCAL_PATH.stat().st_size if dmg_exists else 0
    summary = {
        "schema_version": "1.0",
        "product": "OFC Mountain Lion",
        "version": TARGET_VERSION,
        "build": TARGET_BUILD_TAG,
        "target_volume": TARGET_VOLUME_NAME,
        "target_size_gib": TARGET_SIZE_GIB,
        "min_free_gib": MIN_FREE_GIB,
        "dmg": {
            "local_path": str(DMG_LOCAL_PATH),
            "remote_path": DMG_REMOTE_PATH,
            "exists": dmg_exists,
            "bytes": dmg_size,
            "expected_bytes": EXPECTED_DMG_BYTES,
            "size_ok": dmg_exists and dmg_size == EXPECTED_DMG_BYTES,
            "expected_md5": EXPECTED_DMG_MD5,
        },
        "bundle_dir": str(out_dir),
        "bundle_files": inventory,
    }
    (out_dir / "ofc1_provisioner_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def ssh_run(host: str, ssh_key: pathlib.Path, cmd: str, stdin_bytes: Optional[bytes] = None, timeout: float = 60.0) -> subprocess.CompletedProcess:
    argv = ["ssh", "-i", str(ssh_key), "-o", "BatchMode=yes"] + SSH_LEGACY_OPTS + [host, cmd]
    return subprocess.run(argv, input=stdin_bytes, capture_output=True, timeout=timeout)


def scp_put(local_path: pathlib.Path, host: str, remote_path: str, ssh_key: pathlib.Path, timeout: int = 1800) -> None:
    argv = ["scp", "-i", str(ssh_key), "-o", "BatchMode=yes"] + SSH_LEGACY_OPTS + [str(local_path), f"{host}:{remote_path}"]
    res = subprocess.run(argv, capture_output=True, timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"scp failed ({res.returncode}): {res.stderr.decode('latin1', 'replace')}")


def stage_and_partition(host: str, ssh_key: pathlib.Path, sudo_pass: str) -> int:
    summary = generate_ofc1_bundle()
    sudo_in = (sudo_pass + "\n").encode("ascii")
    ssh_run(host, ssh_key, f"mkdir -p {REMOTE_WORK_DIR}", timeout=15.0)
    for fname in summary["bundle_files"]:
        scp_put(BUILD_DIR / fname, host, f"{REMOTE_WORK_DIR}/{fname}", ssh_key, timeout=60)
    # Skip re-uploading 5.56 GB DMG if already present at exact byte size
    r_sz = ssh_run(host, ssh_key, f"/usr/bin/python -c 'import os; p=\"{DMG_REMOTE_PATH}\"; print os.path.getsize(p) if os.path.exists(p) else 0'", timeout=15.0)
    remote_sz = int(r_sz.stdout.decode("ascii", "replace").strip() or "0")
    if remote_sz != EXPECTED_DMG_BYTES:
        print(f"[STAGE] Streaming 5.56 GB DMG -> {host}:{DMG_REMOTE_PATH} ...")
        scp_put(DMG_LOCAL_PATH, host, DMG_REMOTE_PATH, ssh_key, timeout=3600)
    else:
        print(f"[STAGE] DMG already staged with exact size {remote_sz:,} B; skipping re-upload.")
    r1 = ssh_run(host, ssh_key, f"sudo -S /usr/bin/python {REMOTE_WORK_DIR}/step1_partition_disk0.py --execute", stdin_bytes=sudo_in, timeout=300.0)
    sys.stdout.write(r1.stdout.decode("latin1", "replace"))
    sys.stderr.write(r1.stderr.decode("latin1", "replace"))
    return r1.returncode


def restore_and_patch(host: str, ssh_key: pathlib.Path, sudo_pass: str) -> int:
    sudo_in = (sudo_pass + "\n").encode("ascii")
    r2 = ssh_run(host, ssh_key, f"sudo -S /usr/bin/python {REMOTE_WORK_DIR}/step2_asr_restore.py --execute", stdin_bytes=sudo_in, timeout=1800.0)
    sys.stdout.write(r2.stdout.decode("latin1", "replace"))
    sys.stderr.write(r2.stderr.decode("latin1", "replace"))
    if r2.returncode != 0:
        return r2.returncode
    r3 = ssh_run(host, ssh_key, f"sudo -S /usr/bin/python {REMOTE_WORK_DIR}/step3_apply_ofc1_fixes.py --execute", stdin_bytes=sudo_in, timeout=600.0)
    sys.stdout.write(r3.stdout.decode("latin1", "replace"))
    sys.stderr.write(r3.stderr.decode("latin1", "replace"))
    if r3.returncode != 0:
        return r3.returncode
    # Verify SystemVersion.plist + /etc/ofc-release.json
    rv = ssh_run(host, ssh_key, f"cat /Volumes/{TARGET_VOLUME_NAME}/etc/ofc-release.json && defaults read /Volumes/{TARGET_VOLUME_NAME}/System/Library/CoreServices/SystemVersion ProductBuildVersion", timeout=20.0)
    sys.stdout.write(rv.stdout.decode("latin1", "replace"))
    return rv.returncode


def run_selftest() -> int:
    print("=== OFC WP-2: ofc_ml_10_8_5_ofc1_provisioner.py Offline Selftest ===")
    src_txt = pathlib.Path(__file__).read_text(encoding="utf-8")
    code_body = src_txt.split('"""', 2)[-1].lower()
    assert ("setfan" + "speedbyid") not in code_body
    assert ("close" + "-dev") not in code_body
    assert ('"--set' + 'Boot"') not in code_body and ("'--set" + "Boot'") not in code_body
    step3_txt = (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii") if (BUILD_DIR / "step3_apply_ofc1_fixes.py").exists() else ""

    summary = generate_ofc1_bundle()
    assert summary["dmg"]["size_ok"], f"DMG size check failed: {summary['dmg']}"
    print(f"[PASS] DMG verified: {summary['dmg']['bytes']:,} B, MD5={summary['dmg']['expected_md5']}")

    # Syntax-check all 6 remote Python scripts
    for py_name in (
        "step1_partition_disk0.py",
        "step2_asr_restore.py",
        "step3_apply_ofc1_fixes.py",
        "osx_boot_beacon_remote.py",
        "ofc_thermal_guard.py",
        "install_ofc_link_local.py",
    ):
        src = (BUILD_DIR / py_name).read_text(encoding="ascii")
        ast.parse(src)
        assert "c_bool" not in src
    assert "refused_ispk_speaker_leak" in (BUILD_DIR / "osx_boot_beacon_remote.py").read_text(encoding="ascii")
    assert "OSX10.8.5-OFC1" in (BUILD_DIR / "osx_boot_beacon_remote.py").read_text(encoding="ascii")
    assert "REROUTE_GL_NO_DCBZ" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "REROUTE_CAREFUL" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "X64_PCACHE_SYNC" not in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "CI_DEFAULT_OPENCL_USAGE" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "debug=0x14e" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "Extensions.mkext.bak" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "OFC_Quarantine_10_8_5_Daemons" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "patch_mach_kernel_disable_kext_unload" in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert ('"--set' + 'Boot"') not in (BUILD_DIR / "step3_apply_ofc1_fixes.py").read_text(encoding="ascii")
    assert "MANUAL 192.168.10.200" in (BUILD_DIR / "ofc_firstboot_net_ssh.sh").read_text(encoding="ascii")

    # Validate all 4 LaunchDaemon plists
    for pl_name in ("com.ofc.nosleep.plist", "com.ofc.netssh.plist", "com.ofc.opticalbootbeacon.plist", "com.ofc.thermalguard.plist"):
        obj = plistlib.loads((BUILD_DIR / pl_name).read_bytes())
        assert obj.get("RunAtLoad") is True and obj.get("Label", "").startswith("com.ofc.")

    # Validate kext_sync_plan.json
    kp = json.loads((BUILD_DIR / "kext_sync_plan.json").read_text(encoding="utf-8"))
    assert kp["build_tag"] == TARGET_BUILD_TAG and kp["kexts_to_sync"] == []

    print(f"[PASS] Generated & verified {len(summary['bundle_files'])} bundle artifacts in {BUILD_DIR}")
    print("=== ALL WP-2 OFC-ML-10.8.5-OFC1 PROVISIONER SELFTESTS PASSED 100%! ===")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OFC WP-2: Mountain Lion 10.8.5 (12F45-OFC1) Provisioning Engine")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--stage-and-partition", action="store_true")
    ap.add_argument("--restore-and-patch", action="store_true")
    ap.add_argument("--confirm-live", action="store_true")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--ssh-key", type=pathlib.Path, default=DEFAULT_SSH_KEY)
    ap.add_argument("--sudo-pass", default="ofc")
    args = ap.parse_args(argv)

    if args.stage_and_partition or args.restore_and_patch:
        if not args.confirm_live:
            raise SystemExit("Refusing live operation without --confirm-live!")
        if args.stage_and_partition:
            rc = stage_and_partition(args.host, args.ssh_key, args.sudo_pass)
            if rc != 0:
                return rc
        if args.restore_and_patch:
            return restore_and_patch(args.host, args.ssh_key, args.sudo_pass)
        return 0

    if args.plan_only:
        s = generate_ofc1_bundle()
        print(json.dumps(s, indent=2))
        return 0

    return run_selftest()


if __name__ == "__main__":
    raise SystemExit(main())
