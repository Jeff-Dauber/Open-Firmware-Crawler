#!/usr/bin/env python
"""
ofc_memgovernor.py v2.1.2 - Hardware-Adaptive Memory & VFS Governor (PowerMac / OFC).

Compatible with Python 2.6+ and Python 3.x (zero external dependencies).

Layers:
  1. VFS & Limits: noatime on /, zone_map-safe kern.maxvnodes, launchctl maxfiles.
  2. Unjournaled HFS+ ram:// volume (/private/var/run/ofc_ram) on Tier 2
     (>= 4.5 GB total RAM and >= 2.0 GB free RAM; 512 MB default, 1024 MB on
     >= 5.5 GB systems with safe idle-only resize), with atomic checksummed
     /private/var/db/ofc_pcache.tar save/restore. Global TMPDIR stays OFF ofc_ram.
  3. Thermal & audio-gated sequential 128 KB UBC pre-warmer (nice 20, ZERO mlock()).
  4. OFC-Net hardware-tier bundle prefs (00-ofc-hardware-tier.js) + sticky
     user.js / prefs.js scrub for overriding memory/disk/cache/ipc/stack keys.
  5. JSON telemetry (/var/run/ofc_mem_tier.json) and LaunchDaemon plist template.
"""
from __future__ import print_function

import errno
import glob
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

VERSION = "2.1.2"

GIB = 1024 * 1024 * 1024
MIB = 1024 * 1024

TIER1_MIN_BYTES = int(2.5 * GIB)
TIER2_MIN_BYTES = int(4.5 * GIB)
TIER2_6GB_MIN_BYTES = int(5.5 * GIB)
RAMDISK_MIN_FREE_BYTES = int(2.0 * GIB)
RAMDISK_SECTORS = 1048576  # 512 MB (512-byte sectors)
RAMDISK_SECTORS_6GB = 2097152  # 1024 MB (512-byte sectors)
RAMDISK_MOUNT = "/private/var/run/ofc_ram"
RAM_MUX_DIR = "/private/var/run/ofc_ram/yt_mux"
RAMDISK_VOL_NAME = "ofc_ram"

PCACHE_TAR = "/private/var/db/ofc_pcache.tar"
PCACHE_SHA = "/private/var/db/ofc_pcache.tar.sha256"

PROFILE_PATH = "/etc/ofc_mem_profile"
TELEMETRY_PATH = "/var/run/ofc_mem_tier.json"

OFC_NET_PREF_PATH = (
    "/Applications/OFC-Net.app/Contents/Resources/browser/"
    "defaults/preferences/00-ofc-hardware-tier.js"
)
OFC_NET_PROFILE_GLOB = (
    "/Users/*/Library/Application Support/OFC-Net/Profiles/*"
)


def discover_profile_dirs(profile_glob=None, users_root="/Users", console_dev="/dev/console"):
    """Discover OFC-Net profile directories dynamically (console user first, no hardcoded user)."""
    if profile_glob is not None and profile_glob != OFC_NET_PROFILE_GLOB:
        return sorted(glob.glob(profile_glob))
    found = []
    seen = {}

    def _add_home(home_dir):
        pat = os.path.join(home_dir, "Library", "Application Support", "OFC-Net", "Profiles", "*")
        for p in sorted(glob.glob(pat)):
            if p not in seen and os.path.isdir(p):
                seen[p] = True
                found.append(p)

    # 1. Active console user home (OS X /dev/console owner)
    try:
        import pwd
        if os.path.exists(console_dev):
            cst = os.stat(console_dev)
            if cst.st_uid != 0:
                pw = pwd.getpwuid(cst.st_uid)
                if pw and pw.pw_dir and os.path.isdir(pw.pw_dir):
                    _add_home(pw.pw_dir)
    except Exception:
        pass

    # 2. All real user homes under users_root (skipping Shared / dotfiles)
    if os.path.isdir(users_root):
        for entry in sorted(os.listdir(users_root)):
            if entry.startswith(".") or entry == "Shared":
                continue
            home_dir = os.path.join(users_root, entry)
            if os.path.isdir(home_dir):
                _add_home(home_dir)
    return found

TIER2_MAXVNODES = 49152
MAXFILES_SOFT = 2048
MAXFILES_HARD = 10240

PREWARM_START_MAX_C = 66.0
PREWARM_ABORT_C = 72.0
PREWARM_CHUNK_BYTES = 131072  # 128 KB

DEFAULT_PREWARM_PATHS = (
    "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/CoreGraphics.framework/CoreGraphics",
    "/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox",
    "/usr/libexec/reroute/reroute64",
    "/Applications/OFC-Net.app/Contents/MacOS/XUL",
    "/Applications/OFC-Net.app/Contents/MacOS/libfreebl3.dylib",
)

RAMDISK_SUBDIRS = (
    ("x64_pcache", 0o755),
    ("yt_mux", 0o1777),
    ("ck_tmp", 0o1777),
)

VALID_PROFILES = ("auto", "stock-disk", "turbo-ram")

SCRUB_EXACT_KEYS = (
    "browser.cache.memory.capacity",
    "dom.ipc.processCount",
    "browser.tabs.remote.autostart",
    "ofc.net.version",
    "image.mem.decode_bytes_at_a_time",
    "javascript.options.main_thread_stack_quota_cap",
    "javascript.options.mem.high_water_mark",
    "javascript.options.mem.gc_incremental_slice_ms",
    "gfx.font_rendering.graphite.enabled",
    "toolkit.storage.synchronous",
    "browser.sessionstore.interval",
    "extensions.autoDisableScopes",
    "extensions.enabledScopes",
    "extensions.e10sBlocksEnabling",
    "media.webm.enabled",
    "media.mediasource.webm.enabled",
    "webgl.disabled",
    "general.useragent.override.youtube.com",
    "general.useragent.override.www.youtube.com",
    "general.useragent.override.m.youtube.com",
    "network.http.accept-encoding",
    "network.http.accept-encoding.secure",
)
SCRUB_PREFIX_KEYS = (
    "browser.cache.disk.",
    "image.mem.surfacecache.",
)

USER_PREF_RE = re.compile(r'^\s*user_pref\s*\(\s*["\']([^"\']+)["\']\s*,')
MULTILINE_END_RE = re.compile(r'\)\s*;')
DEV_DISK_RE = re.compile(r'(/dev/disk\d+)')

LAUNCHD_PLIST_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ofc.memgovernor</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/arch</string>
        <string>-ppc</string>
        <string>/System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python</string>
        <string>/usr/local/ofc/ofc_memgovernor.py</string>
        <string>--apply</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>/var/log/ofc_memgovernor.log</string>
    <key>StandardErrorPath</key>
    <string>/var/log/ofc_memgovernor.log</string>
    <key>Nice</key>
    <integer>0</integer>
</dict>
</plist>
"""


def _to_str(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", "replace")
    return data


def _to_bytes(data):
    if isinstance(data, bytes):
        return data
    return data.encode("utf-8")


def _run_cmd(argv):
    try:
        proc = subprocess.Popen(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, err = proc.communicate()
        return proc.returncode, _to_str(out or b""), _to_str(err or b"")
    except Exception as exc:
        return 127, "", str(exc)


def _mkdir_p(path, mode=None):
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except OSError as exc:
            if exc.errno != errno.EEXIST or not os.path.isdir(path):
                raise
    if mode is not None:
        os.chmod(path, mode)


def _atomic_rename(src, dst):
    if os.name == "nt":
        repl = getattr(os, "replace", None)
        if repl is not None:
            repl(src, dst)
            return
        if os.path.exists(dst):
            os.unlink(dst)
    os.rename(src, dst)


def _write_all(fd, data):
    buf = _to_bytes(data)
    total = len(buf)
    sent = 0
    while sent < total:
        n = os.write(fd, buf[sent:])
        if n <= 0:
            raise IOError("short write on fd")
        sent += n


def _atomic_write_text(path, content, mode=0o644, uid=None, gid=None):
    parent = os.path.dirname(path) or "."
    if not os.path.isdir(parent):
        _mkdir_p(parent)
    fd, tmp_path = tempfile.mkstemp(prefix=".ofc_tmp_", dir=parent)
    try:
        try:
            _write_all(fd, content)
            try:
                os.fsync(fd)
            except OSError:
                pass
        finally:
            os.close(fd)
        os.chmod(tmp_path, mode)
        if uid is not None and gid is not None:
            chown_fn = getattr(os, "chown", None)
            if chown_fn is not None:
                try:
                    chown_fn(tmp_path, uid, gid)
                except OSError:
                    pass
        _atomic_rename(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _read_text_optional(path):
    try:
        fh = open(path, "rb")
        try:
            return _to_str(fh.read())
        finally:
            fh.close()
    except Exception:
        return ""


def _sysctl_int(name, runner=_run_cmd):
    rc, out, _ = runner(["/usr/sbin/sysctl", "-n", name])
    if rc != 0:
        return None
    val = out.strip()
    try:
        return int(val)
    except ValueError:
        return None


def _get_hw_info(runner=_run_cmd):
    memsize = _sysctl_int("hw.memsize", runner=runner)
    ncpu = _sysctl_int("hw.ncpu", runner=runner)
    maxvnodes = _sysctl_int("kern.maxvnodes", runner=runner)
    return {
        "memsize_bytes": memsize if memsize is not None else 0,
        "ncpu": ncpu if ncpu is not None else 1,
        "maxvnodes": maxvnodes,
    }


def _get_free_ram_bytes(runner=_run_cmd):
    rc, out, _ = runner(["/usr/bin/vm_stat"])
    if rc != 0 or not out:
        return None
    return parse_vm_stat_free_bytes(out)


def parse_vm_stat_free_bytes(vm_stat_text):
    page_size = 4096
    m_ps = re.search(r'page size of (\d+) bytes', vm_stat_text)
    if m_ps:
        page_size = int(m_ps.group(1))
    free_pages = 0
    found = False
    for line in vm_stat_text.splitlines():
        m = re.match(r'^Pages\s+(free|inactive|speculative):\s*(\d+)\.', line.strip())
        if m:
            free_pages += int(m.group(2))
            found = True
    if not found:
        return None
    return free_pages * page_size


def normalize_profile(text):
    val = (text or "").strip().lower()
    if val in VALID_PROFILES:
        return val
    return "auto"


def read_mem_profile(profile_path=PROFILE_PATH, runner=_run_cmd):
    file_raw = _read_text_optional(profile_path)
    file_prof = normalize_profile(file_raw)
    nvram_raw = ""
    rc, out, _ = runner(["/usr/sbin/nvram", "ofc-mem-profile"])
    if rc == 0 and out:
        line = out.strip().splitlines()[0].strip()
        if "=" in line:
            parts = line.split("=", 1)
            nvram_raw = parts[1].strip()
        else:
            parts = line.split(None, 1)
            if len(parts) == 2:
                nvram_raw = parts[1].strip()
            elif parts and parts[0] in VALID_PROFILES:
                nvram_raw = parts[0]
    nvram_prof = normalize_profile(nvram_raw) if nvram_raw else ""
    if nvram_prof == "stock-disk":
        return "stock-disk", "nvram"
    if file_prof != "auto":
        return file_prof, "etc"
    if nvram_prof in ("turbo-ram", "stock-disk"):
        return nvram_prof, "nvram"
    return "auto", "default"


def compute_tier(memsize_bytes, profile="auto"):
    prof = normalize_profile(profile)
    if prof == "stock-disk":
        return 0
    if prof == "turbo-ram":
        return 2
    if memsize_bytes >= TIER2_MIN_BYTES:
        return 2
    if memsize_bytes >= TIER1_MIN_BYTES:
        return 1
    return 0


def _parse_zprint_size_bytes(tok):
    m = re.match(r'^(\d+)(B|KB|K|MB|M|GB|G)?$', (tok or "").strip().upper())
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2) or "B"
    if unit == "B":
        return val
    if unit in ("K", "KB"):
        return val * 1024
    if unit in ("M", "MB"):
        return val * MIB
    if unit in ("G", "GB"):
        return val * GIB
    return None


def parse_zprint_vnode_headroom(zprint_text, extra_vnodes):
    """Return (safe, reason) after checking zprint zone sizing."""
    if not zprint_text or not zprint_text.strip():
        return False, "empty_zprint"
    if extra_vnodes <= 0:
        return True, "no_increase_needed"
    est_bytes = extra_vnodes * 2048
    matched_zone = False
    for line in zprint_text.splitlines():
        s = line.strip()
        if not s:
            continue
        cols = s.split()
        if len(cols) < 4:
            continue
        zname = cols[0].lower()
        if zname in ("vnodes", "vnode", "zone_map"):
            cur_size = _parse_zprint_size_bytes(cols[2])
            max_size = _parse_zprint_size_bytes(cols[3])
            if cur_size is None or max_size is None:
                continue
            if max_size > 0:
                matched_zone = True
                limit = int(max_size * 0.85)
                if cur_size + est_bytes > limit:
                    return False, "zone_headroom_low:{0}:{1}+{2}>{3}".format(
                        zname, cur_size, est_bytes, limit
                    )
    if not matched_zone:
        return False, "zprint_no_recognized_zones"
    return True, "ok"


def compute_target_maxvnodes(tier, current_vnodes):
    cur = int(current_vnodes) if current_vnodes is not None else 0
    if tier >= 2:
        return max(cur, TIER2_MAXVNODES)
    return cur


def apply_layer1_vfs_and_limits(tier, runner=_run_cmd, dry_run=False):
    actions = []
    if not dry_run:
        rc, _, err = runner(["/sbin/mount", "-u", "-o", "noatime", "/"])
    else:
        rc, err = 0, ""
    actions.append({"action": "mount_noatime_root", "rc": rc, "error": err.strip()})

    current_vnodes = _sysctl_int("kern.maxvnodes", runner=runner)
    target_vnodes = compute_target_maxvnodes(tier, current_vnodes)
    vnode_info = {
        "action": "kern.maxvnodes",
        "current": current_vnodes,
        "target": target_vnodes,
        "applied": False,
        "reason": "unchanged",
    }
    if current_vnodes is not None and target_vnodes > current_vnodes:
        rc_z, z_out, z_err = runner(["/usr/bin/zprint"])
        if rc_z != 0:
            vnode_info["reason"] = "zprint_failed:{0}".format(z_err.strip())
        else:
            safe, reason = parse_zprint_vnode_headroom(z_out, target_vnodes - current_vnodes)
            vnode_info["reason"] = reason
            if safe:
                if dry_run:
                    vnode_info["applied"] = True
                else:
                    rc_s, _, s_err = runner([
                        "/usr/sbin/sysctl", "-w",
                        "kern.maxvnodes={0}".format(target_vnodes),
                    ])
                    vnode_info["rc"] = rc_s
                    vnode_info["applied"] = (rc_s == 0)
                    if rc_s != 0:
                        vnode_info["reason"] = "sysctl_failed:{0}".format(s_err.strip())
    actions.append(vnode_info)

    maxfiles_cmd = ["/bin/launchctl", "limit", "maxfiles", str(MAXFILES_SOFT), str(MAXFILES_HARD)]
    if not dry_run:
        rc_m, _, m_err = runner(maxfiles_cmd)
    else:
        rc_m, m_err = 0, ""
    actions.append({
        "action": "launchctl_maxfiles",
        "soft": MAXFILES_SOFT,
        "hard": MAXFILES_HARD,
        "rc": rc_m,
        "error": m_err.strip(),
    })
    return actions


def compute_target_ramdisk_sectors(memsize_bytes):
    if memsize_bytes >= TIER2_6GB_MIN_BYTES:
        return RAMDISK_SECTORS_6GB
    return RAMDISK_SECTORS


def find_mount_device(mount_path=RAMDISK_MOUNT, runner=_run_cmd):
    rc, out, _ = runner(["/sbin/mount"])
    if rc == 0 and out:
        needle = " on {0} ".format(mount_path)
        for line in out.splitlines():
            if needle in line:
                m = DEV_DISK_RE.match(line.strip())
                if m:
                    return m.group(1)
                return line.strip().split()[0]
    return None


def get_mount_size_bytes(mount_path=RAMDISK_MOUNT, runner=_run_cmd):
    if runner is _run_cmd and hasattr(os, "statvfs") and os.path.isdir(mount_path):
        try:
            st = os.statvfs(mount_path)
            return int(st.f_blocks) * int(st.f_frsize)
        except Exception:
            pass
    rc, out, _ = runner(["/bin/df", "-k", mount_path])
    if rc == 0 and out:
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if len(lines) >= 2:
            cols = lines[1].split()
            if len(cols) >= 2:
                try:
                    return int(cols[1]) * 1024
                except ValueError:
                    pass
    return None


def check_dir_idle(path, runner=_run_cmd):
    """Return (idle, reason). Fails closed if lsof cannot run or reports open files."""
    if not path:
        return True, "no_path"
    if runner is _run_cmd and not os.path.isdir(path):
        return True, "dir_absent"
    lsof_bin = "/usr/sbin/lsof"
    if runner is _run_cmd and not os.path.isfile(lsof_bin):
        return False, "lsof_missing"
    rc, out, err = runner([lsof_bin, "+D", path])
    lines = [ln for ln in (out or "").splitlines() if ln.strip()]
    if rc == 127:
        return False, "lsof_unavailable:{0}".format((err or "").strip())
    if rc == 0:
        if len(lines) > 1:
            return False, "open_files:{0}".format(len(lines) - 1)
        if len(lines) == 1 and not lines[0].lower().startswith("command"):
            return False, "open_files:1"
        return True, "idle"
    if rc == 1 and not lines:
        return True, "idle"
    if len(lines) > 1:
        return False, "open_files:{0}".format(len(lines) - 1)
    if (err or "").strip():
        return False, "lsof_error:{0}".format(err.strip()[:120])
    return True, "idle"


def is_mountpoint_active(mount_path=RAMDISK_MOUNT, runner=_run_cmd):
    rc, out, _ = runner(["/sbin/mount"])
    if rc == 0 and out:
        needle = " on {0} ".format(mount_path)
        for line in out.splitlines():
            if needle in line:
                return True
    try:
        return bool(os.path.ismount(mount_path))
    except Exception:
        return False


def compute_sha256_file(path):
    h = hashlib.sha256()
    fh = open(path, "rb")
    try:
        while True:
            chunk = fh.read(PREWARM_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
    finally:
        fh.close()
    return h.hexdigest()


def verify_file_sha256(tar_path=PCACHE_TAR, sha_path=PCACHE_SHA):
    if not (os.path.isfile(tar_path) and os.path.isfile(sha_path)):
        return False, "missing_file"
    raw = _read_text_optional(sha_path).strip()
    if not raw:
        return False, "empty_sha256"
    expected = raw.split()[0].lower()
    if not re.match(r"^[0-9a-f]{64}$", expected):
        return False, "malformed_sha256"
    actual = compute_sha256_file(tar_path).lower()
    if actual != expected:
        return False, "sha256_mismatch"
    return True, actual


def _is_safe_tar_member(member):
    name = member.name
    if not name or name.startswith("/") or name.startswith("\\"):
        return False
    norm = os.path.normpath(name)
    if norm.startswith("..") or os.path.isabs(norm):
        return False
    parts = norm.split(os.sep)
    if ".." in parts:
        return False
    if member.issym() or member.islnk() or member.isdev():
        return False
    return True


def restore_pcache_atomic(
    dest_dir,
    tar_path=PCACHE_TAR,
    sha_path=PCACHE_SHA,
):
    ok, info = verify_file_sha256(tar_path=tar_path, sha_path=sha_path)
    if not ok:
        return False, info
    parent = os.path.dirname(os.path.abspath(dest_dir))
    _mkdir_p(parent)
    stage_dir = tempfile.mkdtemp(prefix=".pcache_restore_", dir=parent)
    backup_dir = None
    try:
        tf = tarfile.open(tar_path, "r:")
        try:
            members = tf.getmembers()
            for m in members:
                if not _is_safe_tar_member(m):
                    return False, "unsafe_tar_member:{0}".format(m.name)
            for m in members:
                tf.extract(m, path=stage_dir)
        finally:
            tf.close()
        os.chmod(stage_dir, 0o755)
        if os.path.exists(dest_dir):
            backup_dir = os.path.join(parent, ".pcache_old_{0}".format(os.getpid()))
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir)
            os.rename(dest_dir, backup_dir)
        os.rename(stage_dir, dest_dir)
        stage_dir = None
        if backup_dir and os.path.exists(backup_dir):
            shutil.rmtree(backup_dir)
        return True, "restored"
    except Exception as exc:
        if backup_dir and os.path.exists(backup_dir) and not os.path.exists(dest_dir):
            try:
                os.rename(backup_dir, dest_dir)
            except OSError:
                pass
        return False, "restore_error:{0}".format(exc)
    finally:
        if stage_dir and os.path.exists(stage_dir):
            try:
                shutil.rmtree(stage_dir)
            except OSError:
                pass


def persist_pcache_atomic(
    src_dir=None,
    tar_path=PCACHE_TAR,
    sha_path=PCACHE_SHA,
):
    if src_dir is None:
        src_dir = os.path.join(RAMDISK_MOUNT, "x64_pcache")
    if not os.path.isdir(src_dir):
        return False, "pcache_dir_missing"
    tar_parent = os.path.dirname(os.path.abspath(tar_path))
    sha_parent = os.path.dirname(os.path.abspath(sha_path))
    _mkdir_p(tar_parent)
    _mkdir_p(sha_parent)
    fd_t, tmp_tar = tempfile.mkstemp(prefix=".ofc_pcache_tar_", dir=tar_parent)
    os.close(fd_t)
    tmp_sha = None
    try:
        tf = tarfile.open(tmp_tar, "w:")
        try:
            for root, dirs, files in os.walk(src_dir, followlinks=False):
                dirs.sort()
                files.sort()
                rel_root = os.path.relpath(root, src_dir)
                if rel_root != ".":
                    tf.add(root, arcname=rel_root, recursive=False)
                # Skip symlinks/special files so restore_pcache_atomic never rejects the archive.
                dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                for fname in files:
                    full = os.path.join(root, fname)
                    if os.path.islink(full):
                        continue
                    try:
                        st = os.lstat(full)
                    except OSError:
                        continue
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    arcname = fname if rel_root == "." else os.path.join(rel_root, fname)
                    tf.add(full, arcname=arcname, recursive=False)
        finally:
            tf.close()
        fh = open(tmp_tar, "rb")
        try:
            os.fsync(fh.fileno())
        except OSError:
            pass
        finally:
            fh.close()
        digest = compute_sha256_file(tmp_tar)
        os.chmod(tmp_tar, 0o644)

        fd_s, tmp_sha = tempfile.mkstemp(prefix=".ofc_pcache_sha_", dir=sha_parent)
        try:
            line = "{0}  {1}\n".format(digest, os.path.basename(tar_path))
            _write_all(fd_s, line)
            try:
                os.fsync(fd_s)
            except OSError:
                pass
        finally:
            os.close(fd_s)
        os.chmod(tmp_sha, 0o644)

        _atomic_rename(tmp_tar, tar_path)
        tmp_tar = None
        _atomic_rename(tmp_sha, sha_path)
        tmp_sha = None
        return True, digest
    except Exception as exc:
        return False, "persist_error:{0}".format(exc)
    finally:
        for p in (tmp_tar, tmp_sha):
            if p and os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass


def ensure_ramdisk_subdirs(mount_path=RAMDISK_MOUNT):
    marker = os.path.join(mount_path, ".metadata_never_index")
    if not os.path.exists(marker):
        _atomic_write_text(marker, "", mode=0o644)
    for name, mode in RAMDISK_SUBDIRS:
        _mkdir_p(os.path.join(mount_path, name), mode=mode)


def can_enable_ramdisk(tier, memsize_bytes, free_bytes):
    if tier < 2:
        return False, "tier_below_2"
    if memsize_bytes < TIER2_MIN_BYTES:
        return False, "total_ram_below_4_5gb"
    if free_bytes is None:
        return False, "free_ram_unknown"
    if free_bytes < RAMDISK_MIN_FREE_BYTES:
        return False, "free_ram_below_2gb:{0}".format(free_bytes)
    return True, "ok"


def apply_layer2_ramdisk(
    tier,
    memsize_bytes,
    free_bytes,
    mount_path=RAMDISK_MOUNT,
    tar_path=PCACHE_TAR,
    sha_path=PCACHE_SHA,
    runner=_run_cmd,
    dry_run=False,
    mux_dir=None,
):
    target_sectors = compute_target_ramdisk_sectors(memsize_bytes)
    target_size_mb = target_sectors // 2048
    target_bytes = target_sectors * 512
    if mux_dir is None:
        mux_dir = os.path.join(mount_path, "yt_mux")
    result = {
        "mounted": False,
        "created": False,
        "resized": False,
        "mount_path": mount_path,
        "size_mb": target_size_mb,
        "target_size_mb": target_size_mb,
        "restored_pcache": False,
        "reason": "",
    }
    did_resize = False
    if is_mountpoint_active(mount_path=mount_path, runner=runner):
        cur_bytes = get_mount_size_bytes(mount_path=mount_path, runner=runner)
        cur_mb = (cur_bytes // MIB) if cur_bytes is not None else None
        result["mounted"] = True
        if cur_mb is not None:
            result["size_mb"] = cur_mb
        needs_resize = (
            cur_bytes is not None
            and cur_bytes < int(target_bytes * 0.90)
            and tier >= 2
        )
        if not needs_resize:
            result["reason"] = "already_mounted"
            if not dry_run:
                ensure_ramdisk_subdirs(mount_path)
            return result

        ok, reason = can_enable_ramdisk(tier, memsize_bytes, free_bytes)
        if not ok:
            result["reason"] = "resize_skipped:{0}".format(reason)
            if not dry_run:
                ensure_ramdisk_subdirs(mount_path)
            return result

        idle_mux, idle_reason = check_dir_idle(mux_dir, runner=runner)
        if not idle_mux:
            result["reason"] = "resize_deferred_busy:{0}".format(idle_reason)
            return result
        idle_mnt, idle_mnt_reason = check_dir_idle(mount_path, runner=runner)
        if not idle_mnt:
            result["reason"] = "resize_deferred_busy_mount:{0}".format(idle_mnt_reason)
            return result

        dev_old = find_mount_device(mount_path=mount_path, runner=runner)
        if not dev_old:
            result["reason"] = "resize_deferred_unknown_device"
            return result

        if dry_run:
            result["reason"] = "dry_run_would_resize"
            result["old_size_mb"] = cur_mb
            result["commands"] = [
                ["/sbin/umount", mount_path],
                ["/usr/bin/hdiutil", "detach", dev_old],
                ["/usr/bin/hdid", "-nomount", "ram://{0}".format(target_sectors)],
                ["/sbin/newfs_hfs", "-v", RAMDISK_VOL_NAME, "<dev>"],
                ["/sbin/mount_hfs", "-o", "nobrowse,noatime", "<dev>", mount_path],
            ]
            return result

        pcache_src = os.path.join(mount_path, "x64_pcache")
        if os.path.isdir(pcache_src):
            try:
                if os.listdir(pcache_src):
                    persist_pcache_atomic(src_dir=pcache_src, tar_path=tar_path, sha_path=sha_path)
            except OSError:
                pass

        rc_u, _, err_u = runner(["/sbin/umount", mount_path])
        if rc_u != 0:
            result["reason"] = "resize_umount_failed:{0}".format((err_u or "").strip())
            return result
        rc_d, _, err_d = runner(["/usr/bin/hdiutil", "detach", dev_old])
        if rc_d != 0:
            result["reason"] = "resize_detach_failed:{0}".format((err_d or "").strip())
            return result
        did_resize = True
        result["old_size_mb"] = cur_mb
        result["size_mb"] = target_size_mb
        result["mounted"] = False

    ok, reason = can_enable_ramdisk(tier, memsize_bytes, free_bytes)
    if not ok:
        result["reason"] = reason
        return result

    if dry_run:
        result["reason"] = "dry_run_would_mount"
        result["commands"] = [
            ["/usr/bin/hdid", "-nomount", "ram://{0}".format(target_sectors)],
            ["/sbin/newfs_hfs", "-v", RAMDISK_VOL_NAME, "<dev>"],
            ["/sbin/mount_hfs", "-o", "nobrowse,noatime", "<dev>", mount_path],
        ]
        return result

    rc, out, err = runner(["/usr/bin/hdid", "-nomount", "ram://{0}".format(target_sectors)])
    if rc != 0:
        result["reason"] = "hdid_failed:{0}".format(err.strip())
        return result
    m = DEV_DISK_RE.search(out)
    if not m:
        result["reason"] = "hdid_no_device:{0}".format(out.strip())
        return result
    dev = m.group(1)

    # IMPORTANT: NO -J journal flag on volatile RAM disk!
    rc, _, err = runner(["/sbin/newfs_hfs", "-v", RAMDISK_VOL_NAME, dev])
    if rc != 0:
        runner(["/usr/bin/hdiutil", "detach", dev])
        result["reason"] = "newfs_hfs_failed:{0}".format(err.strip())
        return result

    _mkdir_p(mount_path, mode=0o755)
    rc, _, err = runner(["/sbin/mount_hfs", "-o", "nobrowse,noatime", dev, mount_path])
    if rc != 0:
        runner(["/usr/bin/hdiutil", "detach", dev])
        result["reason"] = "mount_hfs_failed:{0}".format(err.strip())
        return result

    ensure_ramdisk_subdirs(mount_path)
    result["mounted"] = True
    result["created"] = True
    result["resized"] = did_resize
    result["device"] = dev
    result["reason"] = "resized" if did_resize else "mounted"

    r_ok, r_info = restore_pcache_atomic(
        os.path.join(mount_path, "x64_pcache"),
        tar_path=tar_path,
        sha_path=sha_path,
    )
    result["restored_pcache"] = r_ok
    result["restore_info"] = r_info
    return result


def parse_ioreg_max_cpu_c(ioreg_text):
    peak = None
    for blk in (ioreg_text or "").split("+-o IOHWSensor"):
        if not blk.strip():
            continue
        mt = re.search(r'"type"\s*=\s*"([^"]+)"', blk)
        if not mt or mt.group(1).lower() != "temp":
            continue
        ml = re.search(r'"location"\s*=\s*"([^"]+)"', blk)
        if not ml or "CPU" not in ml.group(1).upper():
            continue
        mv = re.search(r'"current-value"\s*=\s*(-?\d+)', blk)
        if not mv:
            continue
        deg = float(int(mv.group(1))) / 65536.0
        if 0.0 < deg < 130.0:
            if peak is None or deg > peak:
                peak = round(deg, 2)
    return peak


def read_max_cpu_c(runner=_run_cmd):
    rc, out, _ = runner(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"])
    if rc != 0 or not out:
        return None
    return parse_ioreg_max_cpu_c(out)


def read_coreaudio_running_somewhere():
    try:
        import ctypes
        import struct

        def fcc(s):
            return struct.unpack(">I", _to_bytes(s))[0]

        class AudioObjectPropertyAddress(ctypes.Structure):
            _fields_ = [
                ("mSelector", ctypes.c_uint32),
                ("mScope", ctypes.c_uint32),
                ("mElement", ctypes.c_uint32),
            ]

        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        dev = ctypes.c_uint32(0)
        sz = ctypes.c_uint32(4)
        st = ca.AudioObjectGetPropertyData(
            1,
            ctypes.byref(AudioObjectPropertyAddress(fcc("dOut"), fcc("glob"), 0)),
            0,
            None,
            ctypes.byref(sz),
            ctypes.byref(dev),
        )
        if st != 0 or dev.value == 0:
            return None
        gone = ctypes.c_uint32(0)
        sz2 = ctypes.c_uint32(4)
        st2 = ca.AudioObjectGetPropertyData(
            dev.value,
            ctypes.byref(AudioObjectPropertyAddress(fcc("gone"), fcc("glob"), 0)),
            0,
            None,
            ctypes.byref(sz2),
            ctypes.byref(gone),
        )
        if st2 != 0:
            return None
        return int(gone.value)
    except Exception:
        return None


def collect_prewarm_targets(base_paths=DEFAULT_PREWARM_PATHS, lib_glob="/usr/local/ofc/lib/*.dylib"):
    targets = []
    seen = {}
    for p in list(base_paths) + sorted(glob.glob(lib_glob)):
        if p not in seen and os.path.isfile(p):
            seen[p] = True
            targets.append(p)
    return targets


def run_prewarm(
    targets=None,
    temp_fn=read_max_cpu_c,
    audio_fn=read_coreaudio_running_somewhere,
    chunk_bytes=PREWARM_CHUNK_BYTES,
    start_max_c=PREWARM_START_MAX_C,
    abort_c=PREWARM_ABORT_C,
    apply_nice=True,
):
    if targets is None:
        targets = collect_prewarm_targets()
    max_c = temp_fn()
    if max_c is None:
        return {"ok": False, "aborted": True, "reason": "temp_unreadable", "bytes_read": 0, "files_read": 0}
    if max_c >= start_max_c:
        return {"ok": False, "aborted": True, "reason": "start_temp_hot:{0}".format(max_c), "bytes_read": 0, "files_read": 0}
    gone = audio_fn()
    if gone is None:
        return {"ok": False, "aborted": True, "reason": "coreaudio_unreadable", "bytes_read": 0, "files_read": 0}
    if gone != 0:
        return {"ok": False, "aborted": True, "reason": "audio_active", "bytes_read": 0, "files_read": 0}

    if apply_nice and hasattr(os, "nice"):
        try:
            cur_nice = os.nice(0)
            if cur_nice < 20:
                os.nice(20 - cur_nice)
        except OSError:
            pass

    bytes_read = 0
    bytes_since_check = 0
    check_interval = 4 * MIB
    files_read = 0
    for path in targets:
        if not os.path.isfile(path):
            continue
        fh = open(path, "rb")
        try:
            while True:
                data = fh.read(chunk_bytes)
                if not data:
                    break
                n = len(data)
                bytes_read += n
                bytes_since_check += n
                if bytes_since_check >= check_interval:
                    bytes_since_check = 0
                    cur_c = temp_fn()
                    if cur_c is None or cur_c >= abort_c:
                        return {
                            "ok": False,
                            "aborted": True,
                            "reason": "abort_temp:{0}".format(cur_c),
                            "bytes_read": bytes_read,
                            "files_read": files_read,
                        }
                    cur_gone = audio_fn()
                    if cur_gone is None or cur_gone != 0:
                        return {
                            "ok": False,
                            "aborted": True,
                            "reason": "abort_audio_active",
                            "bytes_read": bytes_read,
                            "files_read": files_read,
                        }
        finally:
            fh.close()
        files_read += 1

    return {
        "ok": True,
        "aborted": False,
        "reason": "completed",
        "bytes_read": bytes_read,
        "files_read": files_read,
    }


def get_tier_prefs(tier):
    if tier >= 2:
        return [
            ("app.update.enabled", False),
            ("app.update.auto", False),
            ("browser.cache.disk.enable", True),
            ("browser.cache.disk.parent_directory", "/private/var/run/ofc_ram/ofc_net_cache"),
            ("browser.cache.disk.capacity", 131072),
            ("browser.cache.memory.enable", True),
            ("browser.cache.memory.capacity", 327680),
            ("dom.script_loader.bytecode_cache.enabled", True),
            ("dom.script_loader.bytecode_cache.strategy", -1),
            ("image.mem.surfacecache.max_size_kb", 131072),
            ("image.mem.surfacecache.min_expiration_ms", 20000),
            ("image.mem.decode_bytes_at_a_time", 65536),
            ("dom.ipc.processCount", 2),
            ("browser.tabs.remote.autostart", True),
            ("browser.tabs.remote.autostart.2", True),
            ("ofc.net.version", "2.29.0"),
            ("toolkit.storage.synchronous", 0),
            ("javascript.options.main_thread_stack_quota_cap", 2097152),
            ("webgl.disabled", True),
            ("general.useragent.override.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("general.useragent.override.www.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("general.useragent.override.m.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("javascript.options.mem.high_water_mark", 256),
            ("javascript.options.mem.gc_incremental_slice_ms", 5),
            ("browser.sessionstore.interval", 180000),
            ("gfx.font_rendering.graphite.enabled", False),
            ("gfx.canvas.azure.accelerated", False),
            ("layers.acceleration.disabled", True),
            ("extensions.autoDisableScopes", 0),
            ("extensions.enabledScopes", 15),
            ("extensions.e10sBlocksEnabling", False),
            ("media.webm.enabled", False),
            ("media.mediasource.webm.enabled", False),
            ("network.http.accept-encoding", "gzip, deflate"),
            ("network.http.accept-encoding.secure", "gzip, deflate"),
        ]
    if tier == 1:
        return [
            ("app.update.enabled", False),
            ("app.update.auto", False),
            ("browser.cache.disk.enable", True),
            ("browser.cache.disk.parent_directory", "/private/var/run/ofc_ram/ofc_net_cache"),
            ("browser.cache.disk.capacity", 65536),
            ("browser.cache.memory.enable", True),
            ("browser.cache.memory.capacity", 196608),
            ("dom.script_loader.bytecode_cache.enabled", True),
            ("dom.script_loader.bytecode_cache.strategy", -1),
            ("image.mem.surfacecache.max_size_kb", 65536),
            ("image.mem.decode_bytes_at_a_time", 65536),
            ("dom.ipc.processCount", 2),
            ("browser.tabs.remote.autostart", True),
            ("browser.tabs.remote.autostart.2", True),
            ("ofc.net.version", "2.29.0"),
            ("toolkit.storage.synchronous", 0),
            ("gfx.font_rendering.graphite.enabled", False),
            ("javascript.options.main_thread_stack_quota_cap", 2097152),
            ("webgl.disabled", True),
            ("general.useragent.override.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("general.useragent.override.www.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("general.useragent.override.m.youtube.com", "Mozilla/5.0 (iPad; CPU OS 18_7_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"),
            ("gfx.canvas.azure.accelerated", False),
            ("layers.acceleration.disabled", True),
            ("network.http.accept-encoding", "gzip, deflate"),
            ("network.http.accept-encoding.secure", "gzip, deflate"),
        ]
    return [
        ("app.update.enabled", False),
        ("app.update.auto", False),
        ("browser.cache.disk.enable", True),
        ("browser.cache.memory.enable", True),
        ("browser.cache.memory.capacity", 65536),
        ("image.mem.surfacecache.max_size_kb", 32768),
        ("image.mem.decode_bytes_at_a_time", 65536),
        ("dom.ipc.processCount", 1),
        ("browser.tabs.remote.autostart", False),
        ("browser.tabs.remote.autostart.2", False),
        ("ofc.net.version", "2.29.0"),
        ("toolkit.storage.synchronous", 0),
        ("gfx.font_rendering.graphite.enabled", False),
        ("javascript.options.main_thread_stack_quota_cap", 5242880),
        ("gfx.canvas.azure.accelerated", False),
        ("layers.acceleration.disabled", True),
        ("network.http.accept-encoding", "gzip, deflate"),
        ("network.http.accept-encoding.secure", "gzip, deflate"),
    ]


def _js_literal(val):
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    return json.dumps(str(val))


def render_tier_prefs_js(tier):
    lines = [
        "// Auto-generated by ofc_memgovernor.py v{0} (Tier {1})".format(VERSION, tier),
        "// Loaded via Z->A sort order in browser/defaults/preferences/ (00- wins).",
    ]
    for k, v in get_tier_prefs(tier):
        lines.append('pref("{0}", {1});'.format(k, _js_literal(v)))
    lines.append("")
    return "\n".join(lines)


def should_scrub_pref_key(key):
    if key in SCRUB_EXACT_KEYS:
        return True
    for prefix in SCRUB_PREFIX_KEYS:
        if key.startswith(prefix):
            return True
    return False


def _resolve_target_owner(path):
    st = os.stat(path)
    parent = os.path.dirname(os.path.abspath(path))
    pst = os.stat(parent)
    if st.st_uid == 0 and pst.st_uid != 0:
        return pst.st_uid, pst.st_gid, True
    return st.st_uid, st.st_gid, False


def scrub_pref_file(path, dry_run=False):
    if not os.path.isfile(path):
        return 0
    fh = open(path, "rb")
    try:
        raw = _to_str(fh.read())
    finally:
        fh.close()

    kept = []
    removed = 0
    skipping_multiline = False
    for line in raw.splitlines(True):
        if skipping_multiline:
            removed += 1
            if MULTILINE_END_RE.search(line):
                skipping_multiline = False
            continue
        m = USER_PREF_RE.match(line)
        if m and should_scrub_pref_key(m.group(1)):
            removed += 1
            if not MULTILINE_END_RE.search(line):
                skipping_multiline = True
            continue
        kept.append(line)

    if not dry_run:
        uid, gid, needs_chown = _resolve_target_owner(path)
        mode = stat.S_IMODE(os.stat(path).st_mode) | 0o600
        if removed > 0:
            _atomic_write_text(path, "".join(kept), mode=mode, uid=uid, gid=gid)
        elif needs_chown:
            chown_fn = getattr(os, "chown", None)
            if chown_fn is not None:
                try:
                    chown_fn(path, uid, gid)
                except OSError:
                    pass
            try:
                os.chmod(path, mode)
            except OSError:
                pass
    return removed


def apply_layer4_ofc_net(
    tier,
    pref_path=OFC_NET_PREF_PATH,
    profile_glob=OFC_NET_PROFILE_GLOB,
    dry_run=False,
):
    content = render_tier_prefs_js(tier)
    wrote = False
    reason = "ok"
    if not dry_run:
        if pref_path == OFC_NET_PREF_PATH and not os.path.isdir("/Applications/OFC-Net.app"):
            reason = "app_missing"
        else:
            _atomic_write_text(pref_path, content, mode=0o644)
            wrote = True
    scrubbed = {}
    for prof_dir in discover_profile_dirs(profile_glob=profile_glob):
        for fname in ("user.js", "prefs.js"):
            fpath = os.path.join(prof_dir, fname)
            if os.path.isfile(fpath):
                n = scrub_pref_file(fpath, dry_run=dry_run)
                if n > 0:
                    scrubbed[fpath] = n
    return {
        "pref_path": pref_path,
        "wrote": wrote or dry_run,
        "reason": reason,
        "scrubbed": scrubbed,
    }


def write_telemetry(payload, path=TELEMETRY_PATH):
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    _atomic_write_text(path, text, mode=0o644)


def build_status(runner=_run_cmd):
    hw = _get_hw_info(runner=runner)
    profile, profile_src = read_mem_profile(runner=runner)
    tier = compute_tier(hw["memsize_bytes"], profile=profile)
    free_bytes = _get_free_ram_bytes(runner=runner)
    ram_mounted = is_mountpoint_active(RAMDISK_MOUNT, runner=runner)
    target_sectors = compute_target_ramdisk_sectors(hw["memsize_bytes"])
    cur_bytes = get_mount_size_bytes(RAMDISK_MOUNT, runner=runner) if ram_mounted else None
    actual_mb = (cur_bytes // MIB) if cur_bytes is not None else ((target_sectors // 2048) if ram_mounted else 0)
    return {
        "version": VERSION,
        "timestamp": int(time.time()),
        "profile": profile,
        "profile_source": profile_src,
        "tier": tier,
        "memsize_bytes": hw["memsize_bytes"],
        "memsize_gb": round(float(hw["memsize_bytes"]) / float(GIB), 2),
        "free_ram_bytes": free_bytes,
        "ncpu": hw["ncpu"],
        "maxvnodes": hw["maxvnodes"],
        "ramdisk_mount": RAMDISK_MOUNT,
        "ramdisk_mounted": ram_mounted,
        "ramdisk_size_mb": actual_mb,
        "ramdisk_target_size_mb": target_sectors // 2048,
        "pcache_tar_exists": os.path.isfile(PCACHE_TAR),
        "pcache_sha_exists": os.path.isfile(PCACHE_SHA),
        "tmpdir_env": os.environ.get("TMPDIR", ""),
    }


def _run_internal_selftest():
    # Basic smoke selftest (full test suite lives in tools/test_ofc_memgovernor.py).
    assert compute_tier(2 * GIB, "auto") == 0
    assert compute_tier(int(2.5 * GIB), "auto") == 1
    assert compute_tier(int(4.5 * GIB), "auto") == 2
    assert compute_tier(6 * GIB, "stock-disk") == 0
    assert compute_tier(2 * GIB, "turbo-ram") == 2
    assert compute_target_ramdisk_sectors(5 * GIB) == RAMDISK_SECTORS
    assert compute_target_ramdisk_sectors(6 * GIB) == RAMDISK_SECTORS_6GB
    assert compute_target_maxvnodes(2, 58368) == 58368
    assert compute_target_maxvnodes(2, 20000) == TIER2_MAXVNODES
    assert should_scrub_pref_key("browser.cache.disk.enable")
    assert should_scrub_pref_key("image.mem.surfacecache.max_size_kb")
    assert should_scrub_pref_key("dom.ipc.processCount")
    assert not should_scrub_pref_key("network.http.pipelining")
    assert "com.ofc.memgovernor" in LAUNCHD_PLIST_TEMPLATE
    impl_src = _read_text_optional(__file__).split("def _run_internal_selftest")[0]
    impl_no_doc = impl_src.split('"""', 2)[2] if impl_src.count('"""') >= 2 else impl_src
    assert "mlock(" not in impl_no_doc
    print("[PASS] ofc_memgovernor.py v{0} selftest OK".format(VERSION))
    return 0


def _parse_args(argv):
    opts = {
        "apply": False,
        "status": False,
        "off": False,
        "persist_pcache": False,
        "prewarm": False,
        "selftest": False,
        "plist": False,
        "dry_run": False,
    }
    for a in argv:
        if a == "--apply":
            opts["apply"] = True
        elif a == "--status":
            opts["status"] = True
        elif a == "--off":
            opts["off"] = True
        elif a == "--persist-pcache":
            opts["persist_pcache"] = True
        elif a == "--prewarm":
            opts["prewarm"] = True
        elif a == "--selftest":
            opts["selftest"] = True
        elif a == "--plist":
            opts["plist"] = True
        elif a == "--dry-run":
            opts["dry_run"] = True
        elif a in ("-h", "--help"):
            print(
                "Usage: ofc_memgovernor.py "
                "[--apply] [--status] [--off] [--persist-pcache] "
                "[--prewarm] [--plist] [--dry-run] [--selftest]"
            )
            sys.exit(0)
        else:
            sys.stderr.write("Unknown argument: {0}\n".format(a))
            sys.exit(2)
    return opts


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    opts = _parse_args(argv)
    if opts["selftest"]:
        return _run_internal_selftest()
    if opts["plist"]:
        sys.stdout.write(LAUNCHD_PLIST_TEMPLATE)
        return 0
    if opts["persist_pcache"]:
        ok, info = persist_pcache_atomic()
        print(json.dumps({"ok": ok, "info": info}, indent=2))
        return 0 if ok else 1
    if opts["prewarm"]:
        res = run_prewarm()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if opts["off"]:
        if not opts["dry_run"]:
            _atomic_write_text(PROFILE_PATH, "stock-disk\n", mode=0o644)
        l4 = apply_layer4_ofc_net(0, dry_run=opts["dry_run"])
        st = build_status()
        st["profile"] = "stock-disk"
        st["tier"] = 0
        st["layer4"] = l4
        st["note"] = "stock-disk set; active ofc_ram (if mounted) clears on next reboot"
        if not opts["dry_run"]:
            write_telemetry(st)
        print(json.dumps(st, indent=2))
        return 0
    if opts["apply"]:
        hw = _get_hw_info()
        profile, profile_src = read_mem_profile()
        tier = compute_tier(hw["memsize_bytes"], profile=profile)
        free_bytes = _get_free_ram_bytes()
        l1 = apply_layer1_vfs_and_limits(tier, dry_run=opts["dry_run"])
        l2 = apply_layer2_ramdisk(
            tier, hw["memsize_bytes"], free_bytes, dry_run=opts["dry_run"]
        )
        l4 = apply_layer4_ofc_net(tier, dry_run=opts["dry_run"])
        st = build_status()
        st["profile"] = profile
        st["profile_source"] = profile_src
        st["tier"] = tier
        st["layer1"] = l1
        st["layer2"] = l2
        st["layer4"] = l4
        if not opts["dry_run"]:
            write_telemetry(st)
        print(json.dumps(st, indent=2))
        return 0

    # Default / --status
    st = build_status()
    print(json.dumps(st, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
