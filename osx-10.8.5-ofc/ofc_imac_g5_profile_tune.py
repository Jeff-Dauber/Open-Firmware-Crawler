#!/usr/bin/python
"""
tools/ofc_imac_g5_profile_tune.py -- Hardware-aware OFC-Net single-core PPC970FX
(iMac G5 PowerMac8,1 / PowerMac8,2 / PowerMac12,1) user.js tuner.
Compatible with Python 2.5/2.6/2.7 and Python 3.x (stdlib only).

On 1-core / <= 2.5 GB RAM Macs (iMac G5 variants), writes a bounded OFC-Net
`user.js` block keeping `dom.ipc.processCount = 1`, conservative decode/raster
threads, and modest RAM cache caps so the OS never swaps or starves UI threads.
On multi-core towers (`hw.ncpu >= 2`), leaves settings untouched unless `--force`.
"""
import optparse
import os
import subprocess
import sys

VERSION = "2.0.0"
MARK_START = "// OFC_AUTO_HW_PROFILE_START"
MARK_END = "// OFC_AUTO_HW_PROFILE_END"


def sysctl_val(name, default=""):
    try:
        p = subprocess.Popen(["/usr/sbin/sysctl", "-n", name], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, _ = p.communicate()
        if isinstance(out, bytes):
            out = out.decode("ascii", "replace")
        val = out.strip()
        return val if p.returncode == 0 and val else default
    except Exception:
        return default


def build_prefs_block(model, ncpu, mem_mb):
    if ncpu <= 1 or mem_mb <= 2600:
        mem_cap_kb = 65536 if mem_mb <= 1536 else 131072
        img_cap_b = 33554432 if mem_mb <= 1536 else 67108864
        lines = [
            MARK_START,
            "// Hardware profile: model=%s ncpu=%d ram_mb=%d (single-core / compact RAM)" % (model, ncpu, mem_mb),
            'user_pref("dom.ipc.processCount", 1);',
            'user_pref("browser.tabs.remote.autostart", false);',
            'user_pref("layers.offmainthreadcomposition.enabled", true);',
            'user_pref("gfx.canvas.azure.backends", "skia");',
            'user_pref("browser.cache.memory.capacity", %d);' % mem_cap_kb,
            'user_pref("image.mem.surfacecache.max_size_kb", %d);' % (img_cap_b // 1024),
            'user_pref("media.ffvpx.enabled", false);',
            'user_pref("media.navigator.enabled", false);',
            'user_pref("dom.max_script_run_time", 25);',
            MARK_END,
        ]
        return "\n".join(lines) + "\n"
    return ""


def apply_user_js(profile_dir, block):
    path = os.path.join(profile_dir, "user.js")
    old = ""
    if os.path.exists(path):
        f = open(path, "r")
        try:
            old = f.read()
        finally:
            f.close()
    if MARK_START in old and MARK_END in old:
        pre = old.split(MARK_START)[0]
        post = old.split(MARK_END, 1)[1].lstrip("\r\n")
        new_txt = pre + block + post
    else:
        sep = "\n" if (old and not old.endswith("\n")) else ""
        new_txt = old + sep + block
    f = open(path, "w")
    try:
        f.write(new_txt)
    finally:
        f.close()
    return path


def main():
    op = optparse.OptionParser()
    op.add_option("--profile-dir", dest="profile_dir", default="")
    op.add_option("--dry-run", action="store_true", dest="dry_run")
    op.add_option("--selftest", action="store_true", dest="selftest")
    opts, _ = op.parse_args()

    if opts.selftest:
        b1 = build_prefs_block("PowerMac12,1", 1, 2048)
        assert 'dom.ipc.processCount", 1' in b1 and "browser.tabs.remote.autostart\", false" in b1
        assert "131072" in b1
        b2 = build_prefs_block("PowerMac8,1", 1, 1024)
        assert "65536" in b2
        b3 = build_prefs_block("PowerMac11,2", 4, 5120)
        assert b3 == ""
        print("[PASS] ofc_imac_g5_profile_tune.py selftest OK (12,1 / 8,1 / 11,2 profiles verified).")
        return 0

    model = sysctl_val("hw.model", "unknown")
    try:
        ncpu = int(sysctl_val("hw.ncpu", "1"))
    except Exception:
        ncpu = 1
    try:
        mem_mb = int(sysctl_val("hw.memsize", "0")) // (1024 * 1024)
    except Exception:
        mem_mb = 0
    block = build_prefs_block(model, ncpu, mem_mb)
    if not block:
        print("[SKIP] model=%s ncpu=%d ram_mb=%d (multi-core/high-RAM; unchanged)." % (model, ncpu, mem_mb))
        return 0
    if opts.dry_run or not opts.profile_dir:
        sys.stdout.write(block)
        return 0
    p = apply_user_js(opts.profile_dir, block)
    print("[OK] Wrote single-core OFC-Net profile block to %s" % p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
