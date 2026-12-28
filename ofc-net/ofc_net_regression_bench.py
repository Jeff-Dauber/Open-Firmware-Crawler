#!/usr/bin/env python3
"""
ofc_net_regression_bench.py v2.4 — Standardized, hygiene-enforced OFC-Net &
OS X 10.8.5 RC1 regression benchmark harness:

v2.4 Upgrades:
  - Mandatory <= 60.0 C CPU thermal cooldown gate before every suite
    (wait_thermal_cool_strict), plus fixed thermal_log_slice counting
    ongoing active clamps at suite end (fixes CNN 90.81 C / 0.0 s bug).
  - True End-to-End Page Load Waterfall (measure_true_e2e_load): stamps t=0
    at /navigate, polls page_load_audit + viewport luma until readyState==complete,
    realPendingCount==0, visible images complete, statusBarText empty, and
    2 consecutive frames match (< 0.3% diff).
  - Suite A3: Hardware TOSLINK Optical S/PDIF loopback & A/V sync test via
    /usr/local/ofc/ofc_optical_loopback (--probe, --loopback-test, --av-sync).
  - Expanded zero-fork RC1 telemetry vectors: task_info RSS/vsize, Mach port
    count, FD count, vm_stat, OFC-Companion :4250/status, bundled toolchain
    smoke checks (curl --tlsv1.3, cmake MallocErrorAbort=1, gdb-967, rabin2).
  - Suite F (--only-suite f / --long-yt-id <id>): Full >30 min YouTube end-to-end
    playback soak verifying monotonic playback to end, live changing video
    frames, milestone PNGs, leak slopes (min 5 -> min 30), and optional passive
    S/PDIF optical RX continuity monitor.
  - Passes absolute dump_dir to MOZ_DUMP_AUDIO for e10s content WAV capture.
"""
import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
QSSH = pathlib.Path(r"<HOST_USER_PATH>")

REMOTE_BENCH_PY = r'''
import ctypes, http.server, json, os, signal, struct, subprocess, sys, threading, time, urllib.request, wave

TAG = sys.argv[1]
TRACE_AUDIO = ("--trace-audio" in sys.argv[2:])
ONLY_SUITE = None
WATCH_SECONDS = 40
COLD_PURGE = ("--cold-purge" in sys.argv[2:])
NO_SCREEN = ("--no-screen" in sys.argv[2:])
OPTICAL_LOOPBACK = ("--optical-loopback" in sys.argv[2:])
SKIP_COOLDOWN = ("--skip-cooldown" in sys.argv[2:])
CARD_B_INVERSION = ("--card-b-inversion" in sys.argv[2:])
LONG_YT_ID = None
LONG_YT_MAX_S = 2700
SCREEN_DIR = "/tmp/ofc_screens_" + TAG
for _a in sys.argv[2:]:
    if _a.startswith("--only-suite="):
        ONLY_SUITE = _a.split("=", 1)[1].strip().lower()
    elif _a.startswith("--watch-seconds="):
        try: WATCH_SECONDS = max(10, int(_a.split("=", 1)[1].strip()))
        except Exception: pass
    elif _a.startswith("--long-yt-id="):
        LONG_YT_ID = _a.split("=", 1)[1].strip()
    elif _a.startswith("--long-yt-max-s="):
        try: LONG_YT_MAX_S = max(120, int(_a.split("=", 1)[1].strip()))
        except Exception: pass
LOCK = "/tmp/ofc_target_bench.lock"
OFC_LOG = "/tmp/ofc_net_bench_" + TAG + ".log"

def get_json(path, timeout=20, tries=4):
    last = None
    for _ in range(tries):
        try:
            with urllib.request.urlopen("http://127.0.0.1:4256" + path, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            last = e
            time.sleep(0.8)
    return {"ok": False, "error": str(last)}

def post_json(path, obj, timeout=30, tries=3):
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:4256" + path,
                data=json.dumps(obj).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            last = e
            time.sleep(0.8)
    return {"ok": False, "error": str(last)}

def scan_all_browser_procs():
    out = subprocess.check_output(["ps", "auxww"], text=True)
    parents = []
    contents = []
    powerfox = []
    coreaudiod = None
    for line in out.splitlines()[1:]:
        if "grep" in line:
            continue
        parts = line.split()
        if len(parts) < 11:
            continue
        pid = int(parts[1])
        cpu = float(parts[2])
        rss_mb = round(int(parts[5]) / 1024.0, 1)
        cmd_s = " ".join(parts[10:])
        info = {"pid": pid, "cpu_pct": cpu, "rss_mb": rss_mb}
        if "plugin-container" in cmd_s and "OFC-Net" in cmd_s:
            contents.append(info)
        elif "OFC-Net.app/Contents/MacOS/ofc-net" in cmd_s:
            parents.append(info)
        elif "powerfox" in cmd_s.lower() and "python" not in cmd_s.lower():
            powerfox.append(info)
        elif "/usr/sbin/coreaudiod" in cmd_s:
            coreaudiod = info
    return parents, contents, powerfox, coreaudiod

def get_procs():
    parents, contents, _, _ = scan_all_browser_procs()
    return (parents[0] if parents else None), (contents[0] if contents else None)

def count_97r_threads(pid):
    if not pid:
        return 0
    try:
        out = subprocess.check_output(["ps", "-M", "-p", str(pid)], text=True)
        return sum(1 for ln in out.splitlines()[1:] if "97R" in ln.split())
    except Exception:
        return 0

def get_login_pid():
    out = subprocess.check_output(["ps", "auxww"], text=True)
    for line in out.splitlines():
        if "loginwindow" in line and "grep" not in line:
            return line.split()[1]
    return ""

def purge_sessionstore():
    prof_root = "/Users/user/Library/Application Support/OFC-Net/Profiles"
    if not os.path.isdir(prof_root):
        return
    for d in os.listdir(prof_root):
        pd = os.path.join(prof_root, d)
        if not os.path.isdir(pd):
            continue
        for sf in ("sessionstore.js", "sessionstore.bak", "sessionstore.jsonlz4", ".parentlock", "localstore-safe.rdf"):
            p = os.path.join(pd, sf)
            if os.path.exists(p):
                try: os.unlink(p)
                except OSError: pass
        comp = os.path.join(pd, "compatibility.ini")
        if os.path.exists(comp):
            try:
                ctext = open(comp, "r", errors="replace").read()
                if "Safe Mode" in ctext:
                    os.unlink(comp)
            except OSError:
                pass
        prefs_p = os.path.join(pd, "prefs.js")
        if os.path.exists(prefs_p):
            try:
                st = os.stat(prefs_p)
                lines = open(prefs_p, "r", errors="replace").read().splitlines(True)
                filtered = [ln for ln in lines if "toolkit.startup.recent_crashes" not in ln]
                if len(filtered) != len(lines):
                    with open(prefs_p, "w") as pf:
                        pf.writelines(filtered)
                    os.chown(prefs_p, st.st_uid, st.st_gid)
                    os.chmod(prefs_p, st.st_mode & 0o777)
            except OSError:
                pass
        sb = os.path.join(pd, "sessionstore-backups")
        if os.path.isdir(sb):
            for fn in os.listdir(sb):
                try: os.unlink(os.path.join(sb, fn))
                except OSError: pass

def clean_kill_browser(stage="cleanup"):
    method = "none_running"
    parents, contents, powerfox, _ = scan_all_browser_procs()
    if not (parents or contents or powerfox):
        return {"stage": stage, "method": method, "remaining": 0}
    try:
        req = urllib.request.Request("http://127.0.0.1:4256/quit", data=b"{}", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).read()
        method = "graceful_quit"
        for _ in range(12):
            time.sleep(0.25)
            p, c, pf, _ = scan_all_browser_procs()
            if not (p or c or pf):
                return {"stage": stage, "method": method, "remaining": 0}
    except Exception:
        pass
    for sig, label in ((signal.SIGTERM, "sigterm"), (signal.SIGKILL, "sigkill")):
        p, c, pf, _ = scan_all_browser_procs()
        pids = [x["pid"] for x in p + c + pf]
        if not pids:
            break
        method = label
        for pid in pids:
            try: os.kill(pid, sig)
            except OSError: pass
        for _ in range(10):
            time.sleep(0.25)
            p, c, pf, _ = scan_all_browser_procs()
            if not (p or c or pf):
                return {"stage": stage, "method": method, "remaining": 0}
    p, c, pf, _ = scan_all_browser_procs()
    return {"stage": stage, "method": method, "remaining": len(p) + len(c) + len(pf)}

def coreaudio_gone():
    try:
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        def fcc(s): return struct.unpack(">I", s.encode("ascii"))[0]
        class Addr(ctypes.Structure):
            _fields_ = [("mSelector", ctypes.c_uint32), ("mScope", ctypes.c_uint32), ("mElement", ctypes.c_uint32)]
        dev = ctypes.c_uint32(0); sz = ctypes.c_uint32(4)
        ca.AudioObjectGetPropertyData(1, ctypes.byref(Addr(fcc("dOut"), fcc("glob"), 0)), 0, None, ctypes.byref(sz), ctypes.byref(dev))
        gone = ctypes.c_uint32(0); sz2 = ctypes.c_uint32(4)
        ca.AudioObjectGetPropertyData(dev.value, ctypes.byref(Addr(fcc("gone"), fcc("glob"), 0)), 0, None, ctypes.byref(sz2), ctypes.byref(gone))
        vol = ctypes.c_float(-1.0); sz3 = ctypes.c_uint32(4)
        ca.AudioObjectGetPropertyData(dev.value, ctypes.byref(Addr(fcc("volm"), fcc("outp"), 0)), 0, None, ctypes.byref(sz3), ctypes.byref(vol))
        mut = ctypes.c_uint32(99); sz4 = ctypes.c_uint32(4)
        ca.AudioObjectGetPropertyData(dev.value, ctypes.byref(Addr(fcc("mute"), fcc("outp"), 0)), 0, None, ctypes.byref(sz4), ctypes.byref(mut))
        src = ctypes.c_uint32(0); sz5 = ctypes.c_uint32(4)
        ca.AudioObjectGetPropertyData(dev.value, ctypes.byref(Addr(fcc("ssrc"), fcc("outp"), 0)), 0, None, ctypes.byref(sz5), ctypes.byref(src))
        return {
            "defaultOutDev": dev.value,
            "route": struct.pack(">I", src.value).decode("ascii", "replace"),
            "runningSomewhere": gone.value,
            "vol": round(vol.value, 3),
            "mute": mut.value,
        }
    except Exception as e:
        return {"error": str(e)}

def ensure_coreaudio_idle_health():
    ca0 = coreaudio_gone()
    if ca0.get("runningSomewhere") == 1:
        for _ in range(6):
            time.sleep(0.5)
            ca0 = coreaudio_gone()
            if ca0.get("runningSomewhere") == 0:
                break
    _, _, _, cad = scan_all_browser_procs()
    ca_97r = count_97r_threads(cad["pid"]) if cad else 0
    restarted = False
    if cad is None or ca0.get("defaultOutDev", 0) == 0 or cad.get("cpu_pct", 0.0) > 5.0 or ca0.get("runningSomewhere") == 1:
        # Clean killall coreaudiod ONLY (never -9!)
        subprocess.call(["killall", "coreaudiod"])
        time.sleep(2.2)
        restarted = True
        ca0 = coreaudio_gone()
        _, _, _, cad = scan_all_browser_procs()
        ca_97r = count_97r_threads(cad["pid"]) if cad else 0
    return {"state": ca0, "daemon": cad, "daemon_97r": ca_97r, "restarted": restarted}

def launch_fresh_browser(dump_dir=None, enable_audio_trace=False):
    purge_sessionstore()
    login_pid = get_login_pid()
    wrapper_sh = f"/tmp/ofc_launch_{TAG}.sh"
    purge_flag = "-purgecaches " if COLD_PURGE else ""
    with open(wrapper_sh, "w") as wf:
        wf.write("#!/bin/sh\n")
        if enable_audio_trace and dump_dir:
            os.makedirs(dump_dir, exist_ok=True)
            os.chmod(dump_dir, 0o777)
            wf.write(f"cd {dump_dir}\n")
            wf.write("export MOZ_LOG=cubeb:5,AudioStream:5,sync\n")
            wf.write(f"export MOZ_LOG_FILE=/tmp/bench_nspr_{TAG}.log\n")
            wf.write("export NSPR_LOG_MODULES=cubeb:5,AudioStream:5,sync\n")
            wf.write(f"export NSPR_LOG_FILE=/tmp/bench_nspr_{TAG}.log\n")
            wf.write("export MOZ_DUMP_AUDIO=" + dump_dir + "\n")
        wf.write("export MOZ_DISABLE_AUTO_SAFE_MODE=1\n")
        wf.write(f"nohup /Applications/OFC-Net.app/Contents/MacOS/ofc-net {purge_flag}about:blank >{OFC_LOG} 2>&1 </dev/null &\n")
        wf.write("exit 0\n")
    os.chmod(wrapper_sh, 0o755)
    subprocess.run(
        ["launchctl", "bsexec", login_pid, "su", "-", "user", "-c", wrapper_sh],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15
    )
    for _ in range(45):
        time.sleep(0.7)
        st = get_json("/status", timeout=4, tries=1)
        if st.get("ok") and (st.get("tabs") or []):
            time.sleep(1.0)
            return st
    return {"ok": False, "error": "launch_timeout"}

def check_proc_hygiene(label, expected_parent_pid, log_list):
    parents, contents, powerfox, cad = scan_all_browser_procs()
    ok = (
        len(parents) == 1
        and len(powerfox) == 0
        and len(contents) <= 3
        and (expected_parent_pid is None or parents[0]["pid"] == expected_parent_pid)
    )
    snap = {
        "checkpoint": label,
        "ok": ok,
        "ofc_net_count": len(parents),
        "plugin_container_count": len(contents),
        "powerfox_count": len(powerfox),
        "parent_pids": [x["pid"] for x in parents],
        "content_pids": [x["pid"] for x in contents],
        "coreaudiod": cad,
    }
    log_list.append(snap)
    if not ok:
        sys.stderr.write(f"[HYGIENE WARN] {label}: {json.dumps(snap)}\n")
    return snap

def wav_stats(path):
    """Parse WAV RIFF chunks directly and unpack little-endian PCM (Py2.6 + Py3.x identical)."""
    try:
        sz = os.path.getsize(path)
        if sz <= 44:
            return {"path": path, "bytes": sz, "rms": 0.0, "peak": 0}
        with open(path, "rb") as f:
            data = f.read(min(sz, 44100 * 4 * 6 + 4096))
        if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            return {"path": path, "bytes": sz, "err": "not_riff_wave"}
        off = 12
        ch = sw = sr = 0
        pcm_off = 44
        data_sz = sz - 44
        while off + 8 <= len(data):
            cid = data[off:off + 4]
            csz = struct.unpack("<I", data[off + 4:off + 8])[0]
            if cid == b"fmt " and csz >= 16 and off + 8 + 16 <= len(data):
                _af, ch, sr, _br, _ba, bps = struct.unpack("<HHIIHH", data[off + 8:off + 24])
                sw = bps // 8
            elif cid == b"data":
                pcm_off = off + 8
                data_sz = csz
                break
            off += 8 + csz + (csz & 1)
        if sw == 2 and ch > 0:
            raw = data[pcm_off:min(len(data), pcm_off + 44100 * ch * 2 * 5)]
            n = len(raw) // 2
            samples = struct.unpack("<%dh" % n, raw[:n * 2])
            peak = max(abs(x) for x in samples) if n else 0
            rms = ((sum(float(x) * float(x) for x in samples) / n) ** 0.5 / 32768.0) if n else 0.0
            actual_frames = (sz - pcm_off) // (ch * 2) if sz >= pcm_off else 0
            return {
                "path": path, "bytes": sz, "ch": ch, "sr": sr,
                "header_data_bytes": data_sz,
                "header_frames": data_sz // (ch * 2),
                "actual_frames": actual_frames,
                "peak": peak, "rms": round(rms, 6),
            }
        return {"path": path, "bytes": sz, "ch": ch, "sr": sr, "sw": sw}
    except Exception as e:
        return {"path": path, "err": str(e)}

def thermal_log_pos():
    lp = "/var/log/ofc_thermal_guard.log"
    try:
        return os.path.getsize(lp)
    except Exception:
        return 0

def _thermal_state_at(pos):
    lp = "/var/log/ofc_thermal_guard.log"
    try:
        with open(lp, "rb") as f:
            f.seek(max(0, pos - 4096))
            tail = f.read(min(pos, 4096)).decode("utf-8", "replace")
        for ln in reversed(tail.splitlines()):
            if "-> 1.25GHz" in ln:
                return True
            if "CPU cooled" in ln or "-> 2.50GHz" in ln:
                return False
    except Exception:
        pass
    return False

def thermal_log_slice(start_pos, temps_hint=None, suite_start_ts=None):
    import calendar, re
    lp = "/var/log/ofc_thermal_guard.log"
    now_ts = time.time()
    clip_start = float(suite_start_ts) if suite_start_ts is not None else None
    events_125 = 0
    panic_events = 0
    clamped_s = 0.0
    started_clamped = _thermal_state_at(start_pos)
    currently_clamped = started_clamped
    last_throttle_ts = clip_start if (started_clamped and clip_start is not None) else (now_ts if started_clamped else None)
    peak_c = None
    if isinstance(temps_hint, dict):
        for v in temps_hint.values():
            if isinstance(v, (int, float)) and (peak_c is None or v > peak_c):
                peak_c = float(v)
    def _parse_ts(ln):
        m_ts = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", ln)
        if not m_ts:
            return None
        try:
            return time.mktime(time.strptime(m_ts.group(1), "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            return None
    def _add_clipped(dur_s, end_ts=None):
        val = float(dur_s)
        if clip_start is not None:
            e = end_ts if end_ts is not None else now_ts
            max_win = max(0.0, e - clip_start)
            val = min(val, max_win)
        if 0.0 < val < 7200.0:
            return val
        return 0.0
    try:
        with open(lp, "rb") as f:
            f.seek(start_pos)
            chunk = f.read().decode("utf-8", "replace")
        for ln in chunk.splitlines():
            ts = _parse_ts(ln)
            if "1.25GHz" in ln:
                events_125 += 1
                if not currently_clamped:
                    currently_clamped = True
                    t_ev = ts if ts is not None else now_ts
                    last_throttle_ts = max(t_ev, clip_start) if clip_start is not None else t_ev
            if "CPU PANIC" in ln:
                panic_events += 1
            mh = re.search(r"held=([0-9]+\.[0-9]+)s", ln)
            if mh:
                clamped_s += _add_clipped(float(mh.group(1)), ts)
                currently_clamped = False
                last_throttle_ts = None
            elif "CPU cooled" in ln or "-> 2.50GHz" in ln:
                if currently_clamped and last_throttle_ts is not None and ts is not None and ts >= last_throttle_ts:
                    clamped_s += _add_clipped(ts - last_throttle_ts, ts)
                currently_clamped = False
                last_throttle_ts = None
            m = re.search(r"([0-9]+\.[0-9]+)C", ln)
            if m:
                val = float(m.group(1))
                if peak_c is None or val > peak_c:
                    peak_c = val
        # Count ongoing active clamp time through suite end, clipped to suite window!
        if currently_clamped and last_throttle_ts is not None:
            t_s = max(last_throttle_ts, clip_start) if clip_start is not None else last_throttle_ts
            clamped_s += _add_clipped(now_ts - t_s, now_ts)
    except Exception:
        pass
    if clip_start is not None:
        clamped_s = min(clamped_s, max(0.0, now_ts - clip_start))
    return {
        "thermal_125ghz_events": events_125,
        "thermal_panic_events": panic_events,
        "started_clamped": started_clamped,
        "ended_clamped": currently_clamped,
        "clamped_s": round(clamped_s, 1),
        "peak_temp_c": round(peak_c, 2) if peak_c is not None else None,
    }

def capture_screen_png(out_png):
    if NO_SCREEN:
        return False
    try:
        os.makedirs(SCREEN_DIR, exist_ok=True)
        os.chmod(SCREEN_DIR, 0o777)
        login_pid = get_login_pid()
        if not login_pid:
            return False
        rc = subprocess.call(
            ["launchctl", "bsexec", login_pid, "su", "-", "user", "-c", f"/usr/sbin/screencapture -x -t png '{out_png}'"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8
        )
        return rc == 0 and os.path.isfile(out_png) and os.path.getsize(out_png) > 10000
    except Exception:
        return False

def capture_viewport_luma(tag_tmp):
    """Capture Aqua framebuffer -> 320px BMP -> flat list of luma bytes (viewport region)."""
    if NO_SCREEN:
        return None, None
    png_p = f"/tmp/ofc_vp_{TAG}_{tag_tmp}.png"
    bmp_p = f"/tmp/ofc_vp_{TAG}_{tag_tmp}.bmp"
    if not capture_screen_png(png_p):
        return None, None
    try:
        rc = subprocess.call(
            ["/usr/bin/sips", "-Z", "320", "-s", "format", "bmp", png_p, "--out", bmp_p],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6
        )
        if rc != 0 or not os.path.isfile(bmp_p):
            return None, png_p
        raw = open(bmp_p, "rb").read()
        if raw[:2] != b"BM" or len(raw) < 54:
            return None, png_p
        data_off = struct.unpack_from("<I", raw, 10)[0]
        w, h_raw = struct.unpack_from("<ii", raw, 18)
        bpp = struct.unpack_from("<H", raw, 28)[0]
        if w <= 0 or h_raw == 0 or bpp not in (24, 32):
            return None, png_p
        h = abs(h_raw)
        bytes_px = bpp // 8
        stride = ((w * bytes_px + 3) // 4) * 4
        # Crop middle viewport region (skip top menu bar + URL chrome and bottom dock)
        y0 = int(h * 0.16)
        y1 = int(h * 0.86)
        x0 = int(w * 0.04)
        x1 = int(w * 0.96)
        luma = []
        for y in range(y0, y1, 2):
            ry = (h - 1 - y) if h_raw > 0 else y
            row_off = data_off + ry * stride
            for x in range(x0, x1, 2):
                po = row_off + x * bytes_px
                if po + 2 < len(raw):
                    b, g, r = raw[po], raw[po + 1], raw[po + 2]
                    luma.append((r * 299 + g * 587 + b * 114) // 1000)
        try: os.unlink(bmp_p)
        except OSError: pass
        return luma, png_p
    except Exception:
        return None, png_p

def frame_diff_pct(a, b):
    if not a or not b or len(a) != len(b):
        return 100.0
    n = len(a)
    changed = sum(1 for i in range(n) if abs(a[i] - b[i]) >= 12)
    return round(100.0 * changed / n, 2)

def measure_visual_load(url, label, max_wait_s=50, final_png_name=None):
    """Navigate and sample real framebuffer pixels every ~2s to measure true visual load times."""
    blank_luma, blank_png = capture_viewport_luma(label + "_blank")
    if blank_png and os.path.exists(blank_png):
        try: os.unlink(blank_png)
        except OSError: pass
    t0 = time.time()
    post_json("/navigate", {"url": url})
    first_content_ms = None
    settled_ms = None
    last_luma = blank_luma
    last_png = None
    samples = []
    ready_state = None
    stable_streak = 0
    while (time.time() - t0) < max_wait_s:
        time.sleep(2.0)
        el_ms = round((time.time() - t0) * 1000)
        cur_luma, cur_png = capture_viewport_luma(f"{label}_{el_ms}")
        diff_blank = frame_diff_pct(blank_luma, cur_luma) if (blank_luma and cur_luma) else None
        diff_prev = frame_diff_pct(last_luma, cur_luma) if (last_luma and cur_luma) else None
        if diff_blank is not None and first_content_ms is None and diff_blank >= 8.0:
            first_content_ms = el_ms
        if first_content_ms is not None and diff_prev is not None:
            if diff_prev < 2.2:
                stable_streak += 1
                if stable_streak >= 2 and settled_ms is None:
                    settled_ms = el_ms
            else:
                stable_streak = 0
        # Non-blocking quick readyState check
        ev = post_json("/tab_cmd", {"action": "eval", "code": "document.readyState", "timeoutMs": 2500}, timeout=4)
        rs = ((ev.get("result") or {}).get("value")) if isinstance(ev, dict) else None
        if isinstance(rs, str):
            ready_state = rs
        samples.append({"t_ms": el_ms, "diff_blank_pct": diff_blank, "diff_prev_pct": diff_prev, "readyState": ready_state})
        if last_png and last_png != cur_png and os.path.exists(last_png):
            try: os.unlink(last_png)
            except OSError: pass
        last_luma = cur_luma
        last_png = cur_png
        if settled_ms is not None and (ready_state == "complete" or (time.time() - t0) >= (settled_ms / 1000.0 + 4.0)):
            break
    if final_png_name and last_png and os.path.exists(last_png):
        os.makedirs(SCREEN_DIR, exist_ok=True)
        dst = os.path.join(SCREEN_DIR, final_png_name)
        try:
            os.replace(last_png, dst)
        except Exception:
            pass
    elif last_png and os.path.exists(last_png):
        try: os.unlink(last_png)
        except OSError: pass
    return {
        "visual_first_content_ms": first_content_ms,
        "visual_settled_ms": settled_ms,
        "readyState_at_end": ready_state,
        "timed_out": settled_ms is None and ready_state != "complete",
        "elapsed_ms": round((time.time() - t0) * 1000),
        "visual_samples": samples[-12:],
        "screenshot": final_png_name if (final_png_name and os.path.isfile(os.path.join(SCREEN_DIR, final_png_name))) else None,
    }

def read_mem_tier_snapshot():
    snap = {}
    try:
        if os.path.isfile("/var/run/ofc_mem_tier.json"):
            snap["mem_tier"] = json.load(open("/var/run/ofc_mem_tier.json"))
    except Exception:
        pass
    try:
        snap["mount_root"] = [ln for ln in subprocess.check_output(["mount"], text=True).splitlines() if " on / " in ln or "ofc_ram" in ln]
    except Exception:
        pass
    try:
        snap["vm_stat"] = subprocess.check_output(["vm_stat"], text=True)
    except Exception:
        pass
    return snap

def cpu_load_snapshot():
    """Read per-CPU ticks (user, sys, idle, nice) via Mach host_processor_info(CPU_LOAD_INFO=2)."""
    try:
        libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        libc.mach_host_self.restype = ctypes.c_uint32
        host = libc.mach_host_self()
        pcount = ctypes.c_uint32(0)
        info_ptr = ctypes.c_void_p(0)
        icount = ctypes.c_uint32(0)
        rc = libc.host_processor_info(host, 2, ctypes.byref(pcount), ctypes.byref(info_ptr), ctypes.byref(icount))
        if rc != 0 or pcount.value == 0:
            return None
        words = (ctypes.c_uint32 * icount.value).from_address(info_ptr.value)
        stride = icount.value // pcount.value
        out = {}
        for i in range(pcount.value):
            u, s, idl, ni = int(words[i*stride]), int(words[i*stride+1]), int(words[i*stride+2]), int(words[i*stride+3])
            out[str(i)] = {"user": u, "sys": s, "idle": idl, "nice": ni}
        try:
            libc.vm_deallocate.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
            libc.vm_deallocate(libc.mach_task_self(), info_ptr, icount.value * 4)
        except Exception:
            pass
        return out
    except Exception:
        return None

def cpu_load_delta(s0, s1):
    if not s0 or not s1:
        return None
    per_cpu = {}
    a_busy = a_tot = b_busy = b_tot = 0
    for k in sorted(s1.keys()):
        if k not in s0:
            continue
        du = (s1[k]["user"] - s0[k]["user"]) & 0xffffffff
        ds = (s1[k]["sys"] - s0[k]["sys"]) & 0xffffffff
        di = (s1[k]["idle"] - s0[k]["idle"]) & 0xffffffff
        dn = (s1[k]["nice"] - s0[k]["nice"]) & 0xffffffff
        busy = du + ds + dn
        tot = busy + di
        pct = round((100.0 * busy / tot), 1) if tot > 0 else 0.0
        per_cpu[k] = {"busy_pct": pct, "busy_ticks": busy, "total_ticks": tot}
        if k in ("0", "1"):
            a_busy += busy; a_tot += tot
        else:
            b_busy += busy; b_tot += tot
    all_busy = a_busy + b_busy
    return {
        "per_cpu": per_cpu,
        "card_a_busy_pct": round((100.0 * a_busy / a_tot), 1) if a_tot > 0 else 0.0,
        "card_b_busy_pct": round((100.0 * b_busy / b_tot), 1) if b_tot > 0 else 0.0,
        "card_b_share_pct": round((100.0 * b_busy / all_busy), 1) if all_busy > 0 else 0.0,
    }

def read_card_temps():
    """Fast read of Card A/B diode temps via ioreg IOHWSensor (per-block parse)."""
    import re
    try:
        out = subprocess.check_output(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"], text=True, timeout=5)
        vals = {}
        for blk in out.split("+-o IOHWSensor"):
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
                vals[ml.group(1)] = round(deg, 2)
        return vals if vals else None
    except Exception:
        return None

def wait_thermal_cool(max_wait_s=90, target_c=60.0):
    """Strict fail-closed <= 60.0 C CPU diode cooldown gate + 2.50 GHz DPS check."""
    if SKIP_COOLDOWN:
        return {"skipped": True, "cooled_ok": True, "wait_s": 0.0}
    t0 = time.time()
    t_start = read_card_temps() or {}
    last_t = t_start
    cooled_ok = False
    while (time.time() - t0) < max_wait_s:
        last_t = read_card_temps() or {}
        max_c = max(last_t.values()) if last_t else None
        clamped = _thermal_state_at(thermal_log_pos())
        if max_c is not None and len(last_t) >= 2 and max_c <= target_c and not clamped:
            cooled_ok = True
            break
        time.sleep(2.5)
    end_clamped = _thermal_state_at(thermal_log_pos())
    return {
        "cooled_ok": bool(cooled_ok and not end_clamped),
        "wait_s": round(time.time() - t0, 1),
        "start_max_c": round(max(t_start.values()), 2) if t_start else None,
        "end_max_c": round(max(last_t.values()), 2) if last_t else None,
        "end_clamped": end_clamped,
        "target_c": target_c,
    }

def collect_proc_leaks(pid):
    """Zero-fork task_info RSS/vsize + mach_port_names count + lsof FD count."""
    if not pid:
        return None
    out = {"pid": pid}
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        lib.mach_task_self.restype = ctypes.c_uint32
        self_task = lib.mach_task_self()
        task = ctypes.c_uint32(0)
        if lib.task_for_pid(self_task, int(pid), ctypes.byref(task)) == 0:
            # TASK_BASIC_INFO = 4 (PPC32 Darwin: 5 uint32s + 2*time_value_t + policy = 9 ints)
            buf = (ctypes.c_uint32 * 16)()
            cnt = ctypes.c_uint32(16)
            if lib.task_info(task, 4, ctypes.byref(buf), ctypes.byref(cnt)) == 0:
                out["vsize_mb"] = round(buf[1] / (1024.0 * 1024.0), 1)
                out["rss_mb"] = round(buf[2] / (1024.0 * 1024.0), 1)
            names = ctypes.c_void_p(0)
            ncnt = ctypes.c_uint32(0)
            types = ctypes.c_void_p(0)
            tcnt = ctypes.c_uint32(0)
            if lib.mach_port_names(task, ctypes.byref(names), ctypes.byref(ncnt), ctypes.byref(types), ctypes.byref(tcnt)) == 0:
                out["mach_ports"] = int(ncnt.value)
                try:
                    lib.vm_deallocate.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
                    if names.value: lib.vm_deallocate(self_task, names, ncnt.value * 4)
                    if types.value: lib.vm_deallocate(self_task, types, tcnt.value * 4)
                except Exception:
                    pass
    except Exception:
        pass
    try:
        lout = subprocess.check_output(["/usr/sbin/lsof", "-nP", "-p", str(pid)], text=True, stderr=subprocess.DEVNULL, timeout=5)
        out["open_fds"] = max(0, len(lout.splitlines()) - 1)
    except Exception:
        pass
    return out

def collect_rc1_platform_snapshot():
    """Expanded Layer 0 OS X 10.8.5 RC1 telemetry snapshot."""
    snap = {"temps": read_card_temps()}
    try:
        with urllib.request.urlopen("http://127.0.0.1:4250/status", timeout=3) as r:
            snap["companion"] = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        snap["companion"] = {"error": str(e)}
    try:
        out = subprocess.check_output(["/usr/sbin/sysctl", "kern.num_tasks", "kern.maxproc", "kern.maxvnodes", "vm.loadavg"], text=True, timeout=4)
        snap["sysctl"] = out.strip().splitlines()
    except Exception:
        pass
    try:
        ioacc = subprocess.check_output(["/usr/sbin/ioreg", "-r", "-c", "IOAccelerator", "-d", "2"], text=True, timeout=4)
        keep = [ln.strip() for ln in ioacc.splitlines() if any(k in ln for k in ("VRAM", "vram", "GART", "gart", "Surface", "Performance", "CoreClock", "MemoryClock"))]
        snap["gpu_ioreg"] = keep[:20]
    except Exception:
        pass
    try:
        tc = {}
        p = subprocess.run(["/usr/local/bin/curl", "--version"], capture_output=True, text=True, timeout=4)
        tc["curl"] = (p.stdout or "").splitlines()[0] if p.returncode == 0 else f"rc={p.returncode}"
        p2 = subprocess.run(["/usr/local/bin/gdb", "--version"], capture_output=True, text=True, timeout=4)
        tc["gdb"] = (p2.stdout or "").splitlines()[0] if p2.returncode == 0 else f"rc={p2.returncode}"
        p3 = subprocess.run(["/usr/local/bin/rabin2", "-v"], capture_output=True, text=True, timeout=4)
        tc["rabin2"] = (p3.stdout or "").splitlines()[0] if p3.returncode == 0 else f"rc={p3.returncode}"
        env_m = dict(os.environ); env_m["MallocErrorAbort"] = "1"
        p4 = subprocess.run(["/usr/local/bin/cmake", "--version"], env=env_m, capture_output=True, text=True, timeout=4)
        tc["cmake_malloc_abort"] = ((p4.stdout or "").splitlines()[0] if p4.returncode == 0 else f"rc={p4.returncode}")
        snap["toolchain"] = tc
    except Exception as e:
        snap["toolchain_error"] = str(e)
    return snap

def run_optical_tool(args, timeout=30):
    bin_p = "/usr/local/ofc/ofc_optical_loopback"
    if not os.path.isfile(bin_p):
        return {"ok": False, "error": "ofc_optical_loopback_missing"}
    try:
        p = subprocess.run([bin_p] + list(args), capture_output=True, text=True, timeout=timeout)
        txt = (p.stdout or "").strip()
        try:
            d = json.loads(txt)
            d["_rc"] = p.returncode
            return d
        except Exception:
            return {"ok": False, "_rc": p.returncode, "stdout": txt[-400:], "stderr": (p.stderr or "")[-400:]}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def measure_true_e2e_load(url, label, max_wait_s=65, final_png_name=None):
    """True t=0 -> all visible assets loaded + network quiescent + screenshot verified."""
    blank_luma, blank_png = capture_viewport_luma(label + "_blank")
    if blank_png and os.path.exists(blank_png):
        try: os.unlink(blank_png)
        except OSError: pass
    t0 = time.time()
    post_json("/navigate", {"url": url})
    first_content_ms = None
    settled_ms = None
    assets_complete_ms = None
    net_quiescent_ms = None
    last_luma = blank_luma
    last_png = None
    last_audit = {}
    samples = []
    ready_state = None
    stable_streak = 0
    while (time.time() - t0) < max_wait_s:
        time.sleep(1.5)
        el_ms = round((time.time() - t0) * 1000)
        cur_luma, cur_png = capture_viewport_luma(f"{label}_{el_ms}")
        diff_blank = frame_diff_pct(blank_luma, cur_luma) if (blank_luma and cur_luma) else None
        diff_prev = frame_diff_pct(last_luma, cur_luma) if (last_luma and cur_luma) else None
        if diff_blank is not None and first_content_ms is None and diff_blank >= 8.0:
            first_content_ms = el_ms
        # Fast single-IPC page_load_audit (falls back to eval if older XUL)
        au_r = post_json("/tab_cmd", {"action": "page_load_audit", "timeoutMs": 3000}, timeout=4, tries=1)
        if isinstance(au_r, dict) and au_r.get("ok") and isinstance(au_r.get("result"), dict):
            last_audit = au_r["result"]
            ready_state = last_audit.get("readyState")
        else:
            ev = post_json("/tab_cmd", {"action": "eval", "code": "(function(){ var ims=document.querySelectorAll('img'), vt=0, vc=0, vb=0, th=0, vh=window.innerHeight||800; for(var i=0;i<ims.length;i++){var r=ims[i].getBoundingClientRect(); if(r.width>0&&r.height>0&&r.bottom>0&&r.top<vh){vt++; if(ims[i].complete){vc++; if(ims[i].naturalWidth===0)vb++; else if(ims[i].naturalWidth>=120)th++;}}} var pt=null; try{var t=performance.timing,ns=t.navigationStart||0;pt={dns_ms:t.domainLookupEnd>t.domainLookupStart?(t.domainLookupEnd-t.domainLookupStart):null,tcp_ms:t.connectEnd>t.connectStart?(t.connectEnd-t.connectStart):null,tls_ms:t.secureConnectionStart>0?(t.connectEnd-t.secureConnectionStart):null,ttfb_ms:t.responseStart>ns?(t.responseStart-ns):null,domInteractive_ms:t.domInteractive>ns?(t.domInteractive-ns):null,domContentLoaded_ms:t.domContentLoadedEventEnd>ns?(t.domContentLoadedEventEnd-ns):null,loadEventEnd_ms:t.loadEventEnd>ns?(t.loadEventEnd-ns):null};}catch(e){} return {readyState:document.readyState,visImgsTotal:vt,visImgsComplete:vc,visImgsBroken:vb,visThumbCount:th,domNodes:document.getElementsByTagName('*').length,perfTiming:pt}; })()", "timeoutMs": 3000}, timeout=4, tries=1)
            val = ((ev.get("result") or {}).get("value")) if isinstance(ev, dict) else None
            if isinstance(val, dict):
                last_audit = val
                ready_state = val.get("readyState")
        rp = last_audit.get("realPendingCount")
        vt = last_audit.get("visImgsTotal")
        vc = last_audit.get("visImgsComplete")
        vthumb = last_audit.get("visThumbCount")
        sb = (last_audit.get("statusBarText") or "").strip()
        need_thumbs = (label == "yt_home")
        thumbs_ok = (not need_thumbs) or (vthumb is not None and vthumb >= 4)
        if ready_state == "complete" and vt is not None and vt >= 1 and vc is not None and vc >= vt and thumbs_ok and assets_complete_ms is None:
            assets_complete_ms = el_ms
        if rp is not None and rp == 0 and net_quiescent_ms is None and first_content_ms is not None:
            net_quiescent_ms = el_ms
        if first_content_ms is not None and diff_prev is not None:
            if diff_prev < 0.35:
                stable_streak += 1
                if stable_streak >= 2 and settled_ms is None:
                    settled_ms = el_ms
            else:
                stable_streak = 0
                settled_ms = None
        samples.append({
            "t_ms": el_ms, "diff_blank_pct": diff_blank, "diff_prev_pct": diff_prev,
            "readyState": ready_state, "realPending": rp, "visImgs": f"{vc}/{vt}" if vt is not None else None,
            "visThumbCount": vthumb,
        })
        if cur_png and os.path.exists(cur_png):
            if last_png and last_png != cur_png and os.path.exists(last_png):
                try: os.unlink(last_png)
                except OSError: pass
            last_png = cur_png
        if cur_luma:
            last_luma = cur_luma
        all_done = (
            settled_ms is not None
            and ready_state == "complete"
            and (rp is not None and rp == 0)
            and (vt is not None and vt >= 1 and vc is not None and vc >= vt)
            and thumbs_ok
            and (sb == "" or el_ms >= settled_ms + 3000)
        )
        if all_done:
            break
    if final_png_name and last_png and os.path.exists(last_png):
        os.makedirs(SCREEN_DIR, exist_ok=True)
        dst = os.path.join(SCREEN_DIR, final_png_name)
        try: os.replace(last_png, dst)
        except Exception: pass
    elif last_png and os.path.exists(last_png):
        try: os.unlink(last_png)
        except OSError: pass
    el_end = round((time.time() - t0) * 1000)
    pt = last_audit.get("perfTiming") or {}
    true_e2e = settled_ms if (settled_ms is not None and ready_state == "complete") else (assets_complete_ms or settled_ms)
    return {
        "visual_first_content_ms": first_content_ms,
        "first_paint_ms": first_content_ms,
        "hero_media_ready_ms": assets_complete_ms,
        "onload_ms": pt.get("loadEventEnd_ms"),
        "visual_settled_ms": settled_ms,
        "visible_assets_complete_ms": assets_complete_ms,
        "network_quiescent_ms": net_quiescent_ms,
        "true_e2e_visual_load_ms": true_e2e,
        "waterfall": {
            "dns_ms": pt.get("dns_ms"),
            "tcp_ms": pt.get("tcp_ms"),
            "tls_ms": pt.get("tls_ms"),
            "ttfb_ms": pt.get("ttfb_ms"),
            "dom_interactive_ms": pt.get("domInteractive_ms"),
            "dom_content_loaded_ms": pt.get("domContentLoaded_ms"),
            "browser_onload_ms": pt.get("loadEventEnd_ms"),
            "visual_first_paint_ms": first_content_ms,
            "visible_assets_complete_ms": assets_complete_ms,
            "network_quiescent_ms": net_quiescent_ms,
            "true_e2e_visual_load_ms": true_e2e,
        },
        "audit_end": last_audit,
        "readyState_at_end": ready_state,
        "timed_out": true_e2e is None,
        "elapsed_ms": el_end,
        "visual_samples": samples[-16:],
        "screenshot": final_png_name if (final_png_name and os.path.isfile(os.path.join(SCREEN_DIR, final_png_name))) else None,
    }

def wait_complete(substr, max_s=40):
    t0 = time.time()
    last_r = None
    while time.time() - t0 < max_s:
        rem = max(2, int(max_s - (time.time() - t0)))
        req_to = min(10, rem + 1)
        vs = post_json("/tab_cmd", {"action": "video_state", "timeoutMs": min(6000, req_to * 1000)}, timeout=req_to, tries=1)
        r = vs.get("result") or {}
        if substr in (r.get("url") or ""):
            last_r = r
            if r.get("readyState") == "complete":
                return round((time.time() - t0) * 1000), r
        time.sleep(0.6)
    return round((time.time() - t0) * 1000), last_r

def run_mach(pid, out_path, dur=15, interval=0.005):
    if not pid:
        return {"error": "no_pid"}
    try:
        p = subprocess.run(
            [
                "/usr/bin/python", "/usr/local/ofc/ofc_fast_mach_hist.py",
                f"--pid={pid}", f"--duration={dur}", f"--interval={interval}",
                "--sample-waiting-every=5", f"--extra-log={OFC_LOG}", f"--out={out_path}"
            ],
            capture_output=True, text=True, timeout=dur + 35
        )
        if p.returncode != 0 or not os.path.exists(out_path):
            return {"ok": False, "rc": p.returncode, "error": f"rc={p.returncode}", "stderr": (p.stderr or "")[-600:], "stdout": (p.stdout or "")[-300:]}
        d = json.load(open(out_path))
        return {
            "ok": True,
            "rc": 0,
            "version": d.get("version"),
            "sym_source": d.get("sym_source"),
            "syms_cache_status": d.get("syms_cache_status"),
            "malloc_error_break_count": d.get("malloc_error_break_count", 0),
            "malloc_error_break_hits": bool(d.get("malloc_error_break_hits", False)),
            "interval_s": d.get("interval_s"),
            "samples_ok": d.get("samples_ok"),
            "active_thread_samples": d.get("active_thread_samples"),
            "blocked_threads_sampled": d.get("blocked_threads_sampled"),
            "threads_suspended": d.get("threads_suspended"),
            "threads_seen": d.get("threads_seen"),
            "all_threads_run_states": d.get("all_threads_run_states"),
            "task_events_delta": d.get("task_events_delta"),
            "signal_markers": d.get("signal_markers"),
            "th0_wait_states": d.get("th0_wait_states"),
            "blocked_wait_states": d.get("blocked_wait_states"),
            "top_blocked_stacks": (d.get("top_blocked_stacks") or [])[:8],
            "top_srr0": (d.get("top_srr0") or [])[:10],
            "top_lr": (d.get("top_lr") or [])[:8],
        }
    except Exception as e:
        return {"error": str(e)}

def delta_stats(a, b):
    sa, sb = (a.get("shield") or {}), (b.get("shield") or {})
    ma, mb = (a.get("media") or {}), (b.get("media") or {})
    return {
        "engine": sb.get("engine"),
        "allowed_delta": (sb.get("allowed") or 0) - (sa.get("allowed") or 0),
        "blocked_delta": (sb.get("blocked") or 0) - (sa.get("blocked") or 0),
        "gv_allowed_delta": (mb.get("googlevideoAllowed") or 0) - (ma.get("googlevideoAllowed") or 0),
        "gv_blocked_ad_delta": (mb.get("googlevideoBlockedAd") or 0) - (ma.get("googlevideoBlockedAd") or 0),
        "an_webp_delta": (mb.get("anWebpBlocked") or 0) - (ma.get("anWebpBlocked") or 0),
        "yt_thumb_ds_delta": (mb.get("ytThumbDownscaled") or 0) - (ma.get("ytThumbDownscaled") or 0),
        "cnn_img_ds_delta": (mb.get("cnnImgDownscaled") or 0) - (ma.get("cnnImgDownscaled") or 0),
    }

def main():
    open(LOCK, "w").write("ofc_net_regression_bench:" + TAG + "\n")
    try:
        res = {"tag": TAG, "bench_version": 2.5, "only_suite": ONLY_SUITE, "watch_seconds": WATCH_SECONDS, "card_b_inversion": CARD_B_INVERSION, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        hygiene = []
        res["process_hygiene"] = hygiene
        if CARD_B_INVERSION and os.path.isfile("/usr/local/ofc/ofc_card_affinity_balancer.py"):
            subprocess.run(["/usr/bin/python", "/usr/local/ofc/ofc_card_affinity_balancer.py", "--enable-card-b-inversion"], timeout=15)
        t_init = read_card_temps()
        if not t_init:
            time.sleep(0.5)
            t_init = read_card_temps() or {}
        res["temps_start"] = t_init
        res["rc1_platform_snapshot"] = collect_rc1_platform_snapshot()
        try:
            res["hw_availcpu"] = int(subprocess.check_output(["sysctl", "-n", "hw.availcpu"], text=True).strip())
        except Exception:
            res["hw_availcpu"] = None

        res["tag"] = TAG
        res["mem_tier_snapshot"] = read_mem_tier_snapshot()
        res["cold_purge"] = COLD_PURGE
        # Strict clean start
        res["pre_clean_kill"] = clean_kill_browser("pre_start")
        # If optical loopback requested, route Built-in Audio exclusively to 'spdf'
        # while browsers are closed (silences PC speaker & avoids mid-stream coreaudiod stall).
        if OPTICAL_LOOPBACK:
            res["optical_set_route"] = run_optical_tool(["--set-route", "spdf"], timeout=20)
        res["coreaudio_idle_check"] = ensure_coreaudio_idle_health()
        if OPTICAL_LOOPBACK and (res["coreaudio_idle_check"].get("state") or {}).get("route") != "spdf":
            res["optical_set_route_retry"] = run_optical_tool(["--set-route", "spdf"], timeout=20)
        dump_dir = f"/tmp/bench_audio_dump_{TAG}" if TRACE_AUDIO else None
        if dump_dir and os.path.exists(dump_dir):
            subprocess.call(["rm", "-rf", dump_dir])
        # Scope MOZ_DUMP_AUDIO=1 + sync logging STRICTLY to Suite A!
        suite_a_trace = bool(TRACE_AUDIO and ONLY_SUITE == "a")
        st0 = launch_fresh_browser(dump_dir, enable_audio_trace=suite_a_trace)
        res["browser_init"] = {"multiProcess": st0.get("multiProcess"), "tabs": st0.get("tabs"), "ok": st0.get("ok")}
        if not st0.get("ok"):
            out_file = "/tmp/bench_" + TAG + ".json"
            open(out_file, "w").write(json.dumps(res, indent=2))
            print("BENCH_FAIL " + out_file)
            return
        p0, c0 = get_procs()
        expected_parent_pid = p0["pid"] if p0 else None
        check_proc_hygiene("before_suite_a", expected_parent_pid, hygiene)

        # -------- Suite A: Two-Phase Local Muxed MP4 Audio Ground Truth --------
        def _want(s):
            if s == "f":
                return (ONLY_SUITE == "f") or bool(LONG_YT_ID)
            return (ONLY_SUITE is None) or (ONLY_SUITE == s)
        def ensure_test_media():
            import shutil
            media_dir = "/usr/local/ofc/test_media"
            try:
                os.makedirs(media_dir, exist_ok=True)
            except Exception:
                pass
            ff_bin = "/usr/local/bin/ffmpeg" if os.path.isfile("/usr/local/bin/ffmpeg") else "/opt/ofc_ports/bin/ffmpeg"

            class _BW:
                def __init__(self): self.bits = []
                def u(self, val, n):
                    for i in range(n - 1, -1, -1): self.bits.append((val >> i) & 1)
                def ue(self, val):
                    v = val + 1; bl = v.bit_length()
                    for _ in range(bl - 1): self.bits.append(0)
                    self.u(v, bl)
                def se(self, val): self.ue(-2 * val if val <= 0 else 2 * val - 1)
                def rbsp_trailing(self):
                    self.u(1, 1)
                    while len(self.bits) % 8 != 0: self.bits.append(0)
                def to_bytes(self):
                    return bytes(int("".join(str(b) for b in self.bits[i:i+8]), 2) for i in range(0, len(self.bits), 8))

            def _ebsp(rbsp):
                out = bytearray(); z = 0
                for c in rbsp:
                    if z == 2 and c in (0, 1, 2, 3): out.append(3); z = 0
                    out.append(c); z = z + 1 if c == 0 else 0
                return bytes(out)

            def _nal(hdr, rbsp): return b"\x00\x00\x00\x01" + bytes([hdr]) + _ebsp(rbsp)

            def _put_zero_luma_dc(sw, nC):
                if nC < 2: sw.u(1, 1)
                elif nC < 4: sw.u(0b11, 2)
                elif nC < 8: sw.u(0b1111, 4)
                else: sw.u(0b000011, 6)

            def _build_h264_mp4(dst_mp4, n_frames, w_mb, h_mb, frame_luma_fn, audio_rate, pip_times_s=None, tone_hz=440.0):
                import math, struct, wave
                sps = _BW()
                sps.u(66, 8); sps.u(0x40, 8); sps.u(31, 8)
                sps.ue(0); sps.ue(0); sps.ue(2); sps.ue(1); sps.u(0, 1)
                sps.ue(w_mb - 1); sps.ue(h_mb - 1); sps.u(1, 1); sps.u(1, 1)
                sps.u(1, 1); sps.ue(0); sps.ue(5); sps.ue(0); sps.ue(0)
                sps.u(0, 1); sps.rbsp_trailing()
                sps_nal = _nal(0x67, sps.to_bytes())
                pps = _BW()
                pps.ue(0); pps.ue(0); pps.u(0, 1); pps.u(0, 1); pps.ue(0); pps.ue(0); pps.ue(0)
                pps.u(0, 1); pps.u(0, 2); pps.se(0); pps.se(0); pps.se(0); pps.u(0, 1); pps.u(0, 1); pps.u(0, 1)
                pps.rbsp_trailing()
                pps_nal = _nal(0x68, pps.to_bytes())

                def _make_idr(luma_val, fid):
                    sw = _BW()
                    sw.ue(0); sw.ue(7); sw.ue(0); sw.u(0, 4); sw.ue(fid & 0xFF); sw.u(0, 1); sw.u(0, 1); sw.se(0)
                    nc_grid = [[0] * w_mb for _ in range(h_mb)]
                    for mby in range(h_mb):
                        for mbx in range(w_mb):
                            if mbx == 0 and mby == 0:
                                sw.ue(25)
                                while len(sw.bits) % 8 != 0: sw.u(0, 1)
                                for _ in range(256): sw.u(luma_val, 8)
                                for _ in range(128): sw.u(128, 8)
                                nc_grid[0][0] = 16
                            else:
                                sw.ue(2 if mby == 0 else 1)
                                sw.ue(0); sw.se(0)
                                has_a = mbx > 0; has_b = mby > 0
                                if has_a and has_b: nC = (nc_grid[mby][mbx-1] + nc_grid[mby-1][mbx] + 1) >> 1
                                elif has_a: nC = nc_grid[mby][mbx-1]
                                elif has_b: nC = nc_grid[mby-1][mbx]
                                else: nC = 0
                                _put_zero_luma_dc(sw, nC)
                                nc_grid[mby][mbx] = 0
                    sw.rbsp_trailing()
                    return _nal(0x65, sw.to_bytes())

                cache = {}
                raw_h264 = dst_mp4 + ".h264"
                raw_wav = dst_mp4 + ".wav"
                tmp_mp4 = dst_mp4 + ".tmp.mp4"
                with open(raw_h264, "wb") as fh:
                    for i in range(n_frames):
                        lv = frame_luma_fn(i)
                        if lv not in cache:
                            cache[lv] = _make_idr(lv, len(cache))
                        fh.write(sps_nal + pps_nal + cache[lv])
                dur_s = n_frames / 30.0
                n_samp = int(round(dur_s * audio_rate))
                with wave.open(raw_wav, "wb") as wf:
                    wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(audio_rate)
                    frames = bytearray()
                    for s in range(n_samp):
                        t = s / float(audio_rate)
                        if pip_times_s is None:
                            amp = 0.5
                        else:
                            amp = 0.8 if any(pt <= t < pt + 0.04 for pt in pip_times_s) else 0.0
                        val = int(max(-32767, min(32767, round(amp * 32767.0 * math.sin(2.0 * math.pi * tone_hz * t)))))
                        frames.extend(struct.pack("<hh", val, val))
                    wf.writeframes(bytes(frames))
                try:
                    subprocess.run(
                        [ff_bin, "-nostdin", "-y", "-r", "30", "-i", raw_h264, "-i", raw_wav,
                         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                         "-c:a", "aac", "-ar", str(audio_rate), "-ac", "2", "-b:a", "160k",
                         "-movflags", "+faststart", tmp_mp4],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                    )
                    os.replace(tmp_mp4, dst_mp4)
                finally:
                    for p in (raw_h264, raw_wav, tmp_mp4):
                        if os.path.exists(p):
                            try: os.unlink(p)
                            except OSError: pass

            def _ensure_one(name, gen_fn):
                tmp_p = "/tmp/" + name
                cache_p = os.path.join(media_dir, name)
                if os.path.isfile(tmp_p) and os.path.getsize(tmp_p) > 4096:
                    if not os.path.isfile(cache_p):
                        try: shutil.copyfile(tmp_p, cache_p)
                        except Exception: pass
                    return
                if os.path.isfile(cache_p) and os.path.getsize(cache_p) > 4096:
                    shutil.copyfile(cache_p, tmp_p)
                    return
                target_p = cache_p if os.path.isdir(media_dir) else tmp_p
                gen_fn(target_p)
                if target_p != tmp_p:
                    shutil.copyfile(target_p, tmp_p)

            _ensure_one(
                "ofc_test_sample.mp4",
                lambda out_p: _build_h264_mp4(
                    out_p, 120, 20, 15,
                    lambda i: 180 if (i % 30) < 6 else 40,
                    48000, pip_times_s=None, tone_hz=440.0
                ),
            )
            flash_starts = (60, 120, 180, 240, 300)
            _ensure_one(
                "ofc_avsync_flash_chirp.mp4",
                lambda out_p: _build_h264_mp4(
                    out_p, 360, 54, 30,
                    lambda i: 235 if any(fs <= i < fs + 4 for fs in flash_starts) else 16,
                    48000, pip_times_s=(2.0, 4.0, 6.0, 8.0, 10.0), tone_hz=1000.0
                ),
            )

        if _want("a"):
            sys.stderr.write("[BENCH] Suite A: local muxed MP4 (Phase A1 Direct + Phase A2 WebAudio)\n")
            ensure_test_media()
        class _LocalMP4Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith("/sample.mp4"):
                    data = open("/tmp/ofc_test_sample.mp4", "rb").read()
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif self.path.startswith("/direct"):
                    html = b"<!doctype html><html><body><button id='go'>Go</button><video id='v' src='/sample.mp4' controls playsinline></video></body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                else:
                    html = b"<!doctype html><html><body><button id='arm'>Arm</button><video id='v' src='/sample.mp4' controls playsinline></video></body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
        if _want("a"):
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 4257), _LocalMP4Handler)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            cpu_a0 = cpu_load_snapshot()
        else:
            srv = None
            cpu_a0 = None
        def _start_opt_mon(label, dur_s, interval_s=1):
            if not OPTICAL_LOOPBACK or not os.path.isfile("/usr/local/ofc/ofc_optical_loopback"):
                return None, None
            out_p = f"/tmp/ofc_opt_mon_{TAG}_{label}.json"
            if os.path.exists(out_p):
                try: os.unlink(out_p)
                except OSError: pass
            try:
                pr = subprocess.Popen(
                    ["/usr/local/ofc/ofc_optical_loopback", "--monitor", "--seconds", str(dur_s), "--interval", str(interval_s), "--rate", "48000", "--force-rate", "--out", out_p],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                return pr, out_p
            except Exception:
                return None, None

        def _stop_opt_mon(pr, out_p):
            if pr is None:
                return None
            try:
                pr.terminate()
                pr.wait(timeout=8)
            except Exception:
                try: pr.kill()
                except Exception: pass
            if out_p and os.path.isfile(out_p):
                try: return json.load(open(out_p))
                except Exception: pass
            return None

        if srv is not None:
          try:
            # Phase A1: Direct <video> AudioStream (NO WebAudio) + live S/PDIF RX monitor
            post_json("/navigate", {"url": "http://127.0.0.1:4257/direct"})
            time.sleep(1.5)
            for _ in range(6):
                rs_chk = post_json("/tab_cmd", {"action": "eval", "code": "var v=document.getElementById('v'); v ? v.readyState : 0"})
                if ((rs_chk.get("result") or {}).get("value") or 0) >= 1:
                    break
                time.sleep(0.5)
            ca_a1_pre = coreaudio_gone()
            _, _, _, cad_pre = scan_all_browser_procs()
            om_a1_p, om_a1_f = _start_opt_mon("a1", 8, 1)
            post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
              var b = document.getElementById('go'), v = document.getElementById('v');
              if (!b || !v) return false;
              b.addEventListener('click', function(){ v.muted=false; v.volume=1.0; v.play(); }, false);
              return true;
            })()"""})
            post_json("/tab_cmd", {"action": "click_selector", "selector": "#go"})
            time.sleep(3.5)
            p_a1, c_a1 = get_procs()
            _, _, _, cad_a1 = scan_all_browser_procs()
            ca_a1_mid = coreaudio_gone()
            rt_p_a1 = count_97r_threads(p_a1["pid"] if p_a1 else 0)
            rt_c_a1 = count_97r_threads(c_a1["pid"] if c_a1 else 0)
            a1_vs = post_json("/tab_cmd", {"action": "video_state"})
            a1_v = ((a1_vs.get("result") or {}).get("videos") or [{}])[0]
            om_a1_data = _stop_opt_mon(om_a1_p, om_a1_f)
            phase_a1 = {
                "currentTime": a1_v.get("currentTime"),
                "paused": a1_v.get("paused"),
                "muted": a1_v.get("muted"),
                "mozHasAudio": a1_v.get("mozHasAudio"),
                "mozChannels": a1_v.get("mozChannels"),
                "mozSampleRate": a1_v.get("mozSampleRate"),
                "coreaudio_pre": ca_a1_pre,
                "coreaudio_mid": ca_a1_mid,
                "coreaudiod_cpu_pre": cad_pre["cpu_pct"] if cad_pre else None,
                "coreaudiod_cpu_mid": cad_a1["cpu_pct"] if cad_a1 else None,
                "rt_97r_parent": rt_p_a1,
                "rt_97r_content": rt_c_a1,
                "optical_monitor": om_a1_data,
            }

            # Phase A2: WebAudio AudioContext + AnalyserNode + live S/PDIF RX monitor
            post_json("/navigate", {"url": "http://127.0.0.1:4257/"})
            time.sleep(2.0)
            om_a2_p, om_a2_f = _start_opt_mon("a2", 8, 1)
            post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
              var btn = document.getElementById("arm");
              var v = document.getElementById("v");
              if (!btn || !v) return {found: false};
              btn.addEventListener("click", function() {
                v.muted = false; v.volume = 1.0;
                try {
                  var AC = window.AudioContext || window.webkitAudioContext;
                  if (AC && !window.__ofcRmsCtx) {
                    var ctx = new AC();
                    var src = ctx.createMediaElementSource(v);
                    var an = ctx.createAnalyser();
                    an.fftSize = 2048;
                    src.connect(an);
                    an.connect(ctx.destination);
                    window.__ofcRmsCtx = ctx; window.__ofcRmsAn = an;
                    window.__ofcRmsArr = new Float32Array(an.fftSize);
                  }
                  if (window.__ofcRmsCtx && window.__ofcRmsCtx.resume) {
                    window.__ofcRmsCtx.resume();
                  }
                } catch(e) { window.__ofcRmsErr = String(e); }
                try { var p = v.play(); if (p && p.catch) p.catch(function(){}); } catch(e){}
              }, false);
              return {found: true, wired: true};
            })()"""})
            post_json("/tab_cmd", {"action": "click_selector", "selector": "#arm"})
            time.sleep(0.5)
            mp4_setup = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
              var v = document.getElementById("v");
              if (!v) return {found: false};
              return {
                found: true,
                ctxState: window.__ofcRmsCtx ? window.__ofcRmsCtx.state : "none",
                err: window.__ofcRmsErr || null,
              };
            })()"""})
            max_rms = 0.0
            max_peak = 0.0
            non_finite_total = 0
            last_ctx_state = None
            for _ in range(8):
                time.sleep(0.5)
                r = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
                  var an = window.__ofcRmsAn, arr = window.__ofcRmsArr;
                  if (!an || !arr) return {rms: -1, peak: -1, nonFinite: 0, ctxState: window.__ofcRmsCtx ? window.__ofcRmsCtx.state : "none"};
                  an.getFloatTimeDomainData(arr);
                  var s = 0, pk = 0, nf = 0;
                  for (var i = 0; i < arr.length; i++) {
                    var x = arr[i];
                    if (!isFinite(x)) { nf++; continue; }
                    var ax = Math.abs(x);
                    if (ax > pk) pk = ax;
                    s += x * x;
                  }
                  var valid = arr.length - nf;
                  return {rms: valid > 0 ? Math.sqrt(s / valid) : -1, peak: pk, nonFinite: nf, ctxState: window.__ofcRmsCtx.state};
                })()"""})
                d_r = (r.get("result") or {}).get("value") or {}
                last_ctx_state = d_r.get("ctxState")
                val = d_r.get("rms", -1)
                pk = d_r.get("peak", 0)
                nf = d_r.get("nonFinite", 0)
                if isinstance(nf, (int, float)): non_finite_total += int(nf)
                if isinstance(pk, (int, float)) and pk > max_peak: max_peak = pk
                if isinstance(val, (int, float)) and val > max_rms: max_rms = val
            p_a2, c_a2 = get_procs()
            rt_p_a2 = count_97r_threads(p_a2["pid"] if p_a2 else 0)
            rt_c_a2 = count_97r_threads(c_a2["pid"] if c_a2 else 0)
            mp4_vs = post_json("/tab_cmd", {"action": "video_state"})
            mp4_v = ((mp4_vs.get("result") or {}).get("videos") or [{}])[0]
            dumped_wavs = []
            if dump_dir and os.path.isdir(dump_dir):
                for fn in sorted(os.listdir(dump_dir)):
                    if fn.endswith(".wav"):
                        dumped_wavs.append(wav_stats(os.path.join(dump_dir, fn)))
            om_a2_data = _stop_opt_mon(om_a2_p, om_a2_f)
            res["suite_a_local_mp4"] = {
                "phase_a1_direct": phase_a1,
                "setup": (mp4_setup.get("result") or {}).get("value"),
                "ctx_state_end": last_ctx_state,
                "webaudio_max_rms": round(max_rms, 6),
                "webaudio_peak": round(max_peak, 6),
                "webaudio_non_finite": non_finite_total,
                "readyState": mp4_v.get("readyState"),
                "paused": mp4_v.get("paused"),
                "muted": mp4_v.get("muted"),
                "currentTime": mp4_v.get("currentTime"),
                "mozHasAudio": mp4_v.get("mozHasAudio"),
                "mozChannels": mp4_v.get("mozChannels"),
                "mozSampleRate": mp4_v.get("mozSampleRate"),
                "mozDecodedFrames": mp4_v.get("mozDecodedFrames"),
                "mozPresentedFrames": mp4_v.get("mozPresentedFrames"),
                "rt_97r_parent": rt_p_a2,
                "rt_97r_content": rt_c_a2,
                "coreaudio": coreaudio_gone(),
                "optical_monitor": om_a2_data,
                "dumped_wavs": dumped_wavs,
                "cpu_load": cpu_load_delta(cpu_a0, cpu_load_snapshot()),
            }
          finally:
            try:
                post_json("/navigate", {"url": "about:blank"})
                time.sleep(0.5)
            except Exception:
                pass
            srv.shutdown()
            srv.server_close()

            res["suite_a_local_mp4"]["optical_probe"] = run_optical_tool(["--probe"], timeout=15)
            res["suite_a_local_mp4"]["optical_loopback"] = run_optical_tool(["--loopback-test", "--seconds", "5", "--rate", "48000", "--force-rate"], timeout=25)
            # Suite A3: Browser flash+chirp A/V sync test over exclusive S/PDIF loopback (no bypass!)
            if res["suite_a_local_mp4"]["optical_loopback"].get("loopback_detected") and os.path.isfile("/tmp/ofc_avsync_flash_chirp.mp4"):
                class _AVSyncHandler(http.server.BaseHTTPRequestHandler):
                    def log_message(self, *a): pass
                    def do_GET(self):
                        if self.path.startswith("/avsync.mp4"):
                            data = open("/tmp/ofc_avsync_flash_chirp.mp4", "rb").read()
                            self.send_response(200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                        else:
                            html = b"<!doctype html><html><body style='margin:0;background:#000;overflow:hidden'><button id='go' style='position:fixed;left:4px;top:4px;z-index:9'>Go</button><video id='v' src='/avsync.mp4' style='width:100vw;height:100vh;object-fit:contain;display:block;background:#000'></video></body></html>"
                            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(html))); self.end_headers(); self.wfile.write(html)
                av_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 4258), _AVSyncHandler)
                threading.Thread(target=av_srv.serve_forever, daemon=True).start()
                try:
                    post_json("/navigate", {"url": "http://127.0.0.1:4258/"})
                    time.sleep(1.5)
                    post_json("/tab_cmd", {"action": "eval", "code": "var b=document.getElementById('go'),v=document.getElementById('v'); if(b&&v){b.addEventListener('click',function(){v.muted=false;v.volume=1.0;v.currentTime=0;v.play();},false);}"})
                    av_proc = subprocess.Popen(
                        ["/usr/local/ofc/ofc_optical_loopback", "--av-sync", "--seconds", "13", "--roi", "560,300,160,160", "--rate", "48000", "--force-rate"],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
                    )
                    time.sleep(0.3)
                    post_json("/tab_cmd", {"action": "click_selector", "selector": "#go"})
                    aso, ase = av_proc.communicate(timeout=26)
                    try: res["suite_a_local_mp4"]["optical_av_sync"] = json.loads((aso or "").strip())
                    except Exception: res["suite_a_local_mp4"]["optical_av_sync"] = {"ok": False, "stdout": (aso or "")[-400:], "stderr": (ase or "")[-400:]}
                finally:
                    av_srv.shutdown(); av_srv.server_close()

        if _want("a"):
            check_proc_hygiene("after_suite_a", expected_parent_pid, hygiene)

        # -------- Suite B: CNN Homepage (Visual Ground Truth + DOM) --------
        if _want("b"):
            sys.stderr.write("[BENCH] Suite B: CNN homepage (visual screencapture)\n")
            post_json("/navigate", {"url": "about:blank"})
            cool_b = wait_thermal_cool(90, 60.0)
            time.sleep(1.5)
            st_b0 = get_json("/status")
            tb0 = thermal_log_pos()
            tb0_ts = time.time()
            cpu_b0 = cpu_load_snapshot()
            vis_b = measure_true_e2e_load("https://www.cnn.com", "cnn", max_wait_s=65, final_png_name="cnn.png")
            pending_b = get_json("/pending_requests", timeout=8, tries=1) if vis_b.get("timed_out") else None
            st_b1 = get_json("/status")
            large_imgs = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
              var out = [], imgs = document.querySelectorAll("img");
              for (var i = 0; i < imgs.length; i++) {
                var im = imgs[i];
                if ((im.naturalWidth || 0) >= 800) {
                  out.push({nw: im.naturalWidth, nh: im.naturalHeight, src: String(im.currentSrc || im.src || "").slice(0, 220)});
                  if (out.length >= 10) break;
                }
              }
              var pt = null;
              try {
                var t = performance.timing;
                var ns = t.navigationStart || 0;
                pt = {
                  ttfb_ms: t.responseStart > ns ? (t.responseStart - ns) : null,
                  domInteractive_ms: t.domInteractive > ns ? (t.domInteractive - ns) : null,
                  domContentLoaded_ms: t.domContentLoadedEventEnd > ns ? (t.domContentLoadedEventEnd - ns) : null,
                  loadEventEnd_ms: t.loadEventEnd > ns ? (t.loadEventEnd - ns) : null
                };
              } catch(e){}
              return {large: out, perfTiming: pt, domNodes: document.getElementsByTagName("*").length, readyState: document.readyState, viewportShield: window.__ofcViewportShield || null};
            })()"""}, timeout=10, tries=1)
            lb_val = (large_imgs.get("result") or {}).get("value") or {}
            p_list_b, c_list_b, _, _ = scan_all_browser_procs()
            temps_b = read_card_temps()
            pt_b = lb_val.get("perfTiming") or {}
            res["suite_b_cnn"] = {
                "load_ms": vis_b.get("visual_settled_ms") or pt_b.get("loadEventEnd_ms") or vis_b.get("elapsed_ms"),
                "onload_ms": pt_b.get("loadEventEnd_ms"),
                "harness_elapsed_ms": vis_b.get("elapsed_ms"),
                "timed_out": vis_b.get("timed_out"),
                "visual": vis_b,
                "readyState_end": lb_val.get("readyState") or vis_b.get("readyState_at_end"),
                "domNodes": lb_val.get("domNodes"),
                "perf_timing": pt_b,
                "viewportShield": lb_val.get("viewportShield"),
                "pending_requests": pending_b,
                "large_img_samples": lb_val.get("large") or [],
                "shield_delta": delta_stats(st_b0, st_b1),
                "thermal_cool_gate": cool_b,
                "thermal": thermal_log_slice(tb0, temps_b, suite_start_ts=tb0_ts),
                "temps_end": temps_b,
                "cpu_load": cpu_load_delta(cpu_b0, cpu_load_snapshot()),
                "parent_proc": p_list_b[0] if p_list_b else None,
                "content_proc": c_list_b[0] if c_list_b else None,
                "content_procs_all": c_list_b,
                "content_rss_total_mb": round(sum(x.get("rss_mb", 0.0) for x in c_list_b), 1),
            }
            check_proc_hygiene("after_suite_b", expected_parent_pid, hygiene)

        # -------- Suite E: Reddit Homepage (Visual Ground Truth + DOM) --------
        if _want("e"):
            sys.stderr.write("[BENCH] Suite E: Reddit homepage (visual screencapture)\n")
            post_json("/navigate", {"url": "about:blank"})
            cool_e = wait_thermal_cool(90, 60.0)
            time.sleep(1.5)
            st_e0 = get_json("/status")
            te0 = thermal_log_pos()
            te0_ts = time.time()
            cpu_e0 = cpu_load_snapshot()
            vis_e = measure_true_e2e_load("https://www.reddit.com", "reddit", max_wait_s=55, final_png_name="reddit.png")
            st_e1 = get_json("/status")
            red_vs_eval = post_json("/tab_cmd", {"action": "eval", "code": "(function(){ var pt=null; try{var t=performance.timing,ns=t.navigationStart||0;pt={domInteractive_ms:t.domInteractive>ns?(t.domInteractive-ns):null,domContentLoaded_ms:t.domContentLoadedEventEnd>ns?(t.domContentLoadedEventEnd-ns):null,loadEventEnd_ms:t.loadEventEnd>ns?(t.loadEventEnd-ns):null};}catch(e){} return {domNodes: document.getElementsByTagName('*').length, readyState: document.readyState, perfTiming: pt, viewportShield: window.__ofcViewportShield || null}; })()"}, timeout=10, tries=1)
            red_ev = (red_vs_eval.get("result") or {}).get("value") or {}
            p_list_e, c_list_e, _, _ = scan_all_browser_procs()
            temps_e = read_card_temps()
            pt_e = red_ev.get("perfTiming") or {}
            res["suite_e_reddit"] = {
                "load_ms": vis_e.get("visual_settled_ms") or pt_e.get("loadEventEnd_ms") or vis_e.get("elapsed_ms"),
                "onload_ms": pt_e.get("loadEventEnd_ms"),
                "harness_elapsed_ms": vis_e.get("elapsed_ms"),
                "timed_out": vis_e.get("timed_out"),
                "visual": vis_e,
                "readyState_end": red_ev.get("readyState") or vis_e.get("readyState_at_end"),
                "domNodes": red_ev.get("domNodes"),
                "perf_timing": pt_e,
                "viewportShield": red_ev.get("viewportShield"),
                "shield_delta": delta_stats(st_e0, st_e1),
                "thermal_cool_gate": cool_e,
                "thermal": thermal_log_slice(te0, temps_e, suite_start_ts=te0_ts),
                "temps_end": temps_e,
                "cpu_load": cpu_load_delta(cpu_e0, cpu_load_snapshot()),
                "parent_proc": p_list_e[0] if p_list_e else None,
                "content_proc": c_list_e[0] if c_list_e else None,
                "content_procs_all": c_list_e,
                "content_rss_total_mb": round(sum(x.get("rss_mb", 0.0) for x in c_list_e), 1),
            }
            check_proc_hygiene("after_suite_e", expected_parent_pid, hygiene)

        # -------- Suite C: YouTube Homepage + Visual Load + Hover Sweep --------
        if _want("c"):
            sys.stderr.write("[BENCH] Suite C: YouTube homepage (visual screencapture)\n")
            post_json("/navigate", {"url": "about:blank"})
            cool_c = wait_thermal_cool(90, 60.0)
            time.sleep(1.5)
            st_c0 = get_json("/status")
            tc0 = thermal_log_pos()
            tc0_ts = time.time()
            cpu_c0 = cpu_load_snapshot()
            vis_c = measure_true_e2e_load("https://www.youtube.com", "yt_home", max_wait_s=55, final_png_name="yt_home.png")
            # Wait up to 4s for thumbnail cards to hydrate before hover_sweep
            for _ in range(8):
                cnt_r = post_json("/tab_cmd", {"action": "eval", "code": "document.querySelectorAll('ytd-rich-item-renderer a#thumbnail, a#thumbnail').length"})
                if ((cnt_r.get("result") or {}).get("value") or 0) >= 3:
                    break
                time.sleep(0.5)
            hover = post_json("/tab_cmd", {"action": "hover_sweep", "count": 6, "delayMs": 150, "timeoutMs": 25000}, timeout=30)
            yt_ev_r = post_json("/tab_cmd", {"action": "eval", "code": "({domNodes:document.getElementsByTagName('*').length,viewportShield:window.__ofcViewportShield||null})"})
            yt_ev = (yt_ev_r.get("result") or {}).get("value") or {}
            st_c1 = get_json("/status")
            hr = hover.get("result") or {}
            tested = hr.get("tested") or 0
            temps_c = read_card_temps()
            res["suite_c_yt_home"] = {
                "load_ms": vis_c.get("visual_settled_ms") or vis_c.get("elapsed_ms"),
                "harness_elapsed_ms": vis_c.get("elapsed_ms"),
                "timed_out": vis_c.get("timed_out"),
                "visual": vis_c,
                "domNodes": yt_ev.get("domNodes"),
                "viewportShield": yt_ev.get("viewportShield"),
                "hover_tested": tested,
                "hover_ok": tested > 0,
                "hovered_count": hr.get("hoveredCount"),
                "avg_latency_ms": hr.get("avgLatencyMs"),
                "max_latency_ms": hr.get("maxLatencyMs"),
                "videos_after_hover": len(((hr.get("media") or {}).get("videos")) or []),
                "thermal_cool_gate": cool_c,
                "thermal": thermal_log_slice(tc0, temps_c, suite_start_ts=tc0_ts),
                "temps_end": temps_c,
                "cpu_load": cpu_load_delta(cpu_c0, cpu_load_snapshot()),
                "shield_delta": delta_stats(st_c0, st_c1),
            }
            check_proc_hygiene("after_suite_c", expected_parent_pid, hygiene)

        # -------- Suite D: YouTube Watch Playback + 5 ms Mach v2 Profiles --------
        if _want("d"):
            sys.stderr.write(f"[BENCH] Suite D: YouTube watch (aqz-KE-bpKQ) @ 5ms Mach v2 ({WATCH_SECONDS}s poll)\n")
            post_json("/navigate", {"url": "about:blank"})
            cool_d = wait_thermal_cool(90, 60.0)
            time.sleep(1.5)
            get_json("/console?clear=1")
            st_d0 = get_json("/status")
            td0 = thermal_log_pos()
            td0_ts = time.time()
            cpu_d0 = cpu_load_snapshot()
            try:
                with urllib.request.urlopen("http://127.0.0.1:4255/health", timeout=5) as _hr:
                    yt_health = json.loads(_hr.read().decode("utf-8", "replace"))
            except Exception as _he:
                yt_health = {"ytdlp_ok": False, "error": str(_he)}
            post_json("/navigate", {"url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"})
            t_mount = time.time()
            pre_vs = {}
            while time.time() - t_mount < 25:
                pre_vs = post_json("/tab_cmd", {"action": "video_state"})
                if ((pre_vs.get("result") or {}).get("videos") or []):
                    time.sleep(2.0)
                    pre_vs = post_json("/tab_cmd", {"action": "video_state"})
                    break
                time.sleep(1.0)
            pre_v = ((pre_vs.get("result") or {}).get("videos") or [{}])[0]
            gesture_used = False
            click_diag = None
            if pre_v.get("paused", True):
                pick = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
                  var sels = ["#movie_player .ytp-large-play-button", "#movie_player .ytp-play-button", "#movie_player video", "video"];
                  for (var i = 0; i < sels.length; i++) {
                    var el = document.querySelector(sels[i]);
                    if (!el) continue;
                    var br = el.getBoundingClientRect();
                    if (br.width > 10 && br.height > 10) {
                      return {sel: sels[i], x: Math.round(br.left + br.width / 2), y: Math.round(br.top + br.height / 2)};
                    }
                  }
                  return null;
                })()"""})
                pv = (pick.get("result") or {}).get("value")
                target_sel = (pv or {}).get("sel") or "#movie_player video"
                clk = post_json("/tab_cmd", {"action": "click_selector", "selector": target_sel})
                click_diag = {"picked": pv, "clk_ok": clk.get("ok"), "clk_err": clk.get("error")}
                gesture_used = bool(clk.get("ok"))
                time.sleep(1.5)
                chk_p = post_json("/tab_cmd", {"action": "eval", "code": "(function(){ var v=document.querySelector('video'); var mp=document.getElementById('movie_player'); var wmp=mp&&(mp.wrappedJSObject||mp); if(v&&v.paused){ try{if(wmp&&wmp.playVideo)wmp.playVideo();}catch(e){} try{var p=v.play();if(p&&p.catch)p.catch(function(){});}catch(e){} } return v?{paused:v.paused,ct:v.currentTime,rs:v.readyState}:null; })()"})
                click_diag["after_click"] = (chk_p.get("result") or {}).get("value")
                time.sleep(1.0)
            post_json("/tab_cmd", {"action": "play_unmuted"})
            time.sleep(2.5)
            chk_u = post_json("/tab_cmd", {"action": "video_state"})
            uv = ((chk_u.get("result") or {}).get("videos") or [{}])[0]
            if uv.get("paused", True):
                post_json("/tab_cmd", {"action": "click_selector", "selector": "video"})
                time.sleep(0.8)
                post_json("/tab_cmd", {"action": "play_unmuted"})
                time.sleep(1.5)
            p_d, c_d = get_procs()
            check_proc_hygiene("during_suite_d", expected_parent_pid, hygiene)
            rt_p_d = count_97r_threads(p_d["pid"] if p_d else 0)
            rt_c_d = count_97r_threads(c_d["pid"] if c_d else 0)
            mach_parent = run_mach(p_d["pid"] if p_d else None, "/tmp/bench_parent_" + TAG + ".json", 15, 0.005)
            mach_content = run_mach(c_d["pid"] if c_d else None, "/tmp/bench_content_" + TAG + ".json", 15, 0.005)
            ca_watch = coreaudio_gone()
            om_d_p, om_d_f = _start_opt_mon("d", WATCH_SECONDS + 10, 5)
            max_ct = 0.0
            last_rs = 0
            last_buf = []
            last_dom = 0
            snap30 = snap95 = False
            t_start = time.time()
            while time.time() - t_start < WATCH_SECONDS:
                el_s = time.time() - t_start
                vs = post_json("/tab_cmd", {"action": "video_state"})
                r = vs.get("result") or {}
                last_dom = r.get("domNodes") or last_dom
                for v in (r.get("videos") or []):
                    ct = v.get("currentTime") or 0
                    if ct > max_ct:
                        max_ct = ct
                        last_rs = v.get("readyState") or 0
                        last_buf = v.get("buffered") or []
                if not snap30 and (max_ct >= 25.0 or el_s >= 28.0):
                    snap30 = capture_screen_png(os.path.join(SCREEN_DIR, "yt_30s.png"))
                if not snap95 and (max_ct >= 90.0 or el_s >= min(95.0, WATCH_SECONDS - 6.0)):
                    snap95 = capture_screen_png(os.path.join(SCREEN_DIR, "yt_95s.png"))
                time.sleep(4)
            temps_d = read_card_temps()
            om_d_data = _stop_opt_mon(om_d_p, om_d_f)
            ca_watch_end = coreaudio_gone()
            dbg_eval = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
              var mp = document.getElementById("movie_player");
              var wmp = mp && (mp.wrappedJSObject || mp);
              var vd = null, sfn = null;
              try { if (wmp && wmp.getVideoData) vd = wmp.getVideoData(); } catch(e){}
              try { if (wmp && wmp.getStatsForNerds) { var raw = wmp.getStatsForNerds(); sfn = {codecs: raw.codecs, debug_info: raw.debug_info, resolution: raw.resolution}; } } catch(e){}
              var sec = document.querySelector("ytd-watch-flexy #secondary") || document.querySelector("#secondary");
              var directVid = document.getElementById("ofc-direct-video");
              var rectEl = directVid || document.querySelector("#movie_player video");
              var vr = rectEl ? rectEl.getBoundingClientRect() : null;
              var videoRect = vr ? {x: Math.round(vr.left), y: Math.round(vr.top), w: Math.round(vr.width), h: Math.round(vr.height)} : null;
              var videoRectOk = !!(vr && vr.width >= 600 && vr.height >= 330 && vr.left >= 0 && vr.left <= 320);
              return {errorCode: vd ? vd.errorCode : null, sfn: sfn, secondaryDisplay: sec ? getComputedStyle(sec).display : null, videoFirstStyle: !!document.getElementById("ofc-yt-video-first-style"), directActive: !!directVid, directCt: directVid ? +directVid.currentTime.toFixed(3) : null, directSrc: directVid ? String(directVid.currentSrc || directVid.src || "").slice(0, 120) : null, videoRect: videoRect, videoRectOk: videoRectOk, popoutBtns: document.querySelectorAll("#ofc-yt-popout-btn, #ofc-universal-popout-btn").length};
            })()"""})
            st_d1 = get_json("/status")
            cons = get_json("/console", timeout=20)
            logs = cons.get("logs") or []
            rec_cnt = sum(1 for x in logs if "too much recursion" in (x.get("msg") or "").lower())
            wg_cnt = sum(1 for x in logs if "webgl" in (x.get("msg") or "").lower())
            us_err_cnt = sum(1 for x in logs if "ofc-userscript-err" in (x.get("msg") or "").lower())
            us_ok_cnt = sum(1 for x in logs if "ofc-userscript-ok" in (x.get("msg") or "").lower())
            cons_http_ok = bool(cons.get("ok", True))
            p_d2, c_d2 = get_procs()
            res["suite_d_yt_watch"] = {
                "pre_unmute_v0": {"paused": pre_v.get("paused"), "muted": pre_v.get("muted"), "readyState": pre_v.get("readyState"), "mozHasAudio": pre_v.get("mozHasAudio")},
                "gesture_click_used": gesture_used,
                "click_diag": click_diag,
                "max_current_time_s": round(max_ct, 3),
                "ready_state_at_max_ct": last_rs,
                "buffered_at_max_ct": last_buf,
                "domNodes": last_dom,
                "player_diag": (dbg_eval.get("result") or {}).get("value"),
                "rt_97r_parent": rt_p_d,
                "rt_97r_content": rt_c_d,
                "coreaudio": ca_watch,
                "coreaudio_end": ca_watch_end,
                "optical_monitor": om_d_data,
                "console_total": len(logs),
                "console_http_ok": cons_http_ok,
                "console_truncated": len(logs) >= 120,
                "too_much_recursion_count": rec_cnt,
                "webgl_warn_count": wg_cnt,
                "userscript_err_count": us_err_cnt,
                "userscript_ok_count": us_ok_cnt,
                "yt_bridge_health": yt_health,
                "thermal_cool_gate": cool_d,
                "thermal": thermal_log_slice(td0, temps_d, suite_start_ts=td0_ts),
                "temps_end": temps_d,
                "screenshots": {"yt_30s": snap30, "yt_95s": snap95},
                "cpu_load": cpu_load_delta(cpu_d0, cpu_load_snapshot()),
                "parent_proc_end": p_d2,
                "content_proc_end": c_d2,
                "mach_parent": mach_parent,
                "mach_content": mach_content,
                "shield_delta": delta_stats(st_d0, st_d1),
            }

        # -------- Suite F: Full >30 Min YouTube End-to-End Playback Soak --------
        if _want("f"):
            yt_id = LONG_YT_ID or "WZIoaFx5Kck"
            sys.stderr.write(f"[BENCH] Suite F: >30 min YouTube soak ({yt_id}, max={LONG_YT_MAX_S}s)\n")
            post_json("/navigate", {"url": "about:blank"})
            cool_f = wait_thermal_cool(90, 60.0)
            tf0 = thermal_log_pos()
            cpu_f0 = cpu_load_snapshot()
            opt_probe_f = run_optical_tool(["--probe"], timeout=15)
            opt_lb_f = run_optical_tool(["--loopback-test", "--seconds", "4", "--rate", "48000"], timeout=20)
            # On PowerMac11,2 10.8.5, Onyx mirrors audio to TOSLINK optical out without toggling 'ssrc'
            # (dynamic 'ssrc' switch stalls coreaudiod). Monitor DeviceName3 S/PDIF In passively!
            opt_use_spdf = bool(opt_lb_f.get("loopback_detected") or OPTICAL_LOOPBACK)
            opt_mon_out = f"/tmp/ofc_opt_mon_{TAG}.json"
            opt_mon_proc = None
            prev_route_f = (coreaudio_gone().get("route") or "ispk")
            if os.path.isfile("/usr/local/ofc/ofc_optical_loopback") and opt_probe_f.get("devices"):
                try:
                    opt_mon_proc = subprocess.Popen(
                        ["/usr/local/ofc/ofc_optical_loopback", "--monitor", "--seconds", str(LONG_YT_MAX_S), "--interval", "30", "--rate", "48000", "--force-rate", "--out", opt_mon_out],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                    )
                except Exception:
                    opt_mon_proc = None
            post_json("/navigate", {"url": f"https://www.youtube.com/watch?v={yt_id}"})
            # Wait for video element or :4255 swap
            t_wait = time.time()
            while time.time() - t_wait < 45:
                vs = post_json("/tab_cmd", {"action": "video_state"})
                if ((vs.get("result") or {}).get("videos") or []):
                    break
                time.sleep(2.0)
            post_json("/tab_cmd", {"action": "play_unmuted"})
            t_f0 = time.time()
            timeline_f = []
            milestones = {60: "yt_long_1m.png", 600: "yt_long_10m.png", 1200: "yt_long_20m.png", 1800: "yt_long_30m.png"}
            snaps_taken = {}
            prev_luma_f = None
            max_ct_f = 0.0
            dur_f = 0.0
            ended_f = False
            stall_count = 0
            last_ct_seen = -1.0
            while (time.time() - t_f0) < LONG_YT_MAX_S:
                el_s = round(time.time() - t_f0, 1)
                ev = post_json("/tab_cmd", {"action": "eval", "code": r"""(function(){
                  var dv = document.getElementById("ofc-direct-video");
                  var v = dv || document.querySelector("#movie_player video") || document.querySelector("video");
                  if (!v) return {hasVideo: false};
                  var q = (v.getVideoPlaybackQuality && v.getVideoPlaybackQuality()) || {};
                  return {
                    hasVideo: true, directActive: !!dv,
                    ct: +(v.currentTime || 0).toFixed(2),
                    duration: isFinite(v.duration) ? +v.duration.toFixed(2) : 0,
                    paused: !!v.paused, ended: !!v.ended, rs: v.readyState,
                    vw: v.videoWidth || 0, vh: v.videoHeight || 0,
                    decoded: v.mozDecodedFrames || q.totalVideoFrames || 0,
                    presented: v.mozPresentedFrames || 0,
                    dropped: q.droppedVideoFrames || 0,
                    src: String(v.currentSrc || v.src || "").slice(0, 120)
                  };
                })()""", "timeoutMs": 6000}, timeout=10, tries=1)
                st_v = ((ev.get("result") or {}).get("value")) if isinstance(ev, dict) else {}
                st_v = st_v if isinstance(st_v, dict) else {}
                ct = float(st_v.get("ct") or 0.0)
                dur = float(st_v.get("duration") or 0.0)
                if ct > max_ct_f: max_ct_f = ct
                if dur > dur_f: dur_f = dur
                if last_ct_seen >= 0 and abs(ct - last_ct_seen) < 0.5 and not st_v.get("ended") and st_v.get("hasVideo"):
                    stall_count += 1
                last_ct_seen = ct
                cur_luma_f, cur_png_f = capture_viewport_luma(f"long_{int(el_s)}")
                fdiff = frame_diff_pct(prev_luma_f, cur_luma_f) if (prev_luma_f and cur_luma_f) else None
                prev_luma_f = cur_luma_f
                p_f, c_f = get_procs()
                sample_f = {
                    "t_s": el_s, "video": st_v, "frame_diff_pct": fdiff,
                    "temps": read_card_temps(),
                    "parent_leaks": collect_proc_leaks(p_f["pid"] if p_f else None),
                    "content_leaks": collect_proc_leaks(c_f["pid"] if c_f else None),
                    "coreaudio": coreaudio_gone(),
                }
                timeline_f.append(sample_f)
                for ms_s, fn in milestones.items():
                    if fn not in snaps_taken and max_ct_f >= ms_s:
                        if cur_png_f and os.path.exists(cur_png_f):
                            os.makedirs(SCREEN_DIR, exist_ok=True)
                            try: os.replace(cur_png_f, os.path.join(SCREEN_DIR, fn)); snaps_taken[fn] = round(max_ct_f, 1)
                            except Exception: pass
                            cur_png_f = None
                if cur_png_f and os.path.exists(cur_png_f):
                    try: os.unlink(cur_png_f)
                    except OSError: pass
                sys.stderr.write(f"[SOAK] t={el_s:.0f}s ct={ct:.1f}/{dur:.1f}s direct={st_v.get('directActive')} diff={fdiff}%\n")
                if st_v.get("ended") or (dur > 600 and ct >= dur - 3.0):
                    ended_f = True
                    capture_screen_png(os.path.join(SCREEN_DIR, "yt_long_end.png"))
                    snaps_taken["yt_long_end.png"] = round(ct, 1)
                    break
                time.sleep(60.0)
            if "yt_long_end.png" not in snaps_taken:
                capture_screen_png(os.path.join(SCREEN_DIR, "yt_long_end.png"))
                snaps_taken["yt_long_end.png"] = round(max_ct_f, 1)
            opt_mon_data = None
            if opt_mon_proc is not None:
                try:
                    opt_mon_proc.terminate()
                    opt_mon_proc.wait(timeout=8)
                except Exception:
                    try: opt_mon_proc.kill()
                    except Exception: pass
                if os.path.isfile(opt_mon_out):
                    try: opt_mon_data = json.load(open(opt_mon_out))
                    except Exception: pass
            temps_f = read_card_temps()
            # Compute leak slopes between ~min 5 and last sample
            s_early = timeline_f[min(4, len(timeline_f) - 1)] if timeline_f else {}
            s_late = timeline_f[-1] if timeline_f else {}
            res["suite_f_long_yt"] = {
                "video_id": yt_id,
                "optical_route_used": f"{prev_route_f}+spdf_mirror" if opt_use_spdf else prev_route_f,
                "optical_pre_loopback": opt_lb_f,
                "cooldown": cool_f,
                "duration_s": dur_f,
                "max_current_time_s": round(max_ct_f, 2),
                "completed": ended_f,
                "stall_samples": stall_count,
                "elapsed_s": round(time.time() - t_f0, 1),
                "milestones": snaps_taken,
                "thermal": thermal_log_slice(tf0, temps_f),
                "temps_end": temps_f,
                "cpu_load": cpu_load_delta(cpu_f0, cpu_load_snapshot()),
                "early_sample_t_s": s_early.get("t_s"),
                "late_sample_t_s": s_late.get("t_s"),
                "parent_rss_delta_mb": round((s_late.get("parent_leaks", {}) or {}).get("rss_mb", 0) - (s_early.get("parent_leaks", {}) or {}).get("rss_mb", 0), 1),
                "content_rss_delta_mb": round((s_late.get("content_leaks", {}) or {}).get("rss_mb", 0) - (s_early.get("content_leaks", {}) or {}).get("rss_mb", 0), 1),
                "parent_ports_delta": ((s_late.get("parent_leaks", {}) or {}).get("mach_ports", 0) - (s_early.get("parent_leaks", {}) or {}).get("mach_ports", 0)),
                "content_ports_delta": ((s_late.get("content_leaks", {}) or {}).get("mach_ports", 0) - (s_early.get("content_leaks", {}) or {}).get("mach_ports", 0)),
                "optical_monitor": opt_mon_data,
                "timeline": timeline_f,
            }

        check_proc_hygiene("before_teardown", expected_parent_pid, hygiene)
        res["all_hygiene_ok"] = all(h.get("ok") for h in hygiene)
        # Fail-closed overall_pass gate (v2.5)
        gate_failures = []
        if not res["all_hygiene_ok"]:
            gate_failures.append("process_hygiene")
        for sname in ("suite_b_cnn", "suite_e_reddit", "suite_c_yt_home", "suite_d_yt_watch"):
            sdata = res.get(sname)
            if isinstance(sdata, dict):
                th = sdata.get("thermal") or {}
                if (th.get("thermal_panic_events") or 0) > 0:
                    gate_failures.append(sname + ":thermal_panic")
                if sname in ("suite_b_cnn", "suite_e_reddit", "suite_c_yt_home") and sdata.get("timed_out"):
                    gate_failures.append(sname + ":timed_out")
        if isinstance(res.get("suite_c_yt_home"), dict) and not res["suite_c_yt_home"].get("hover_ok"):
            gate_failures.append("suite_c_yt_home:hover_ok")
        if isinstance(res.get("suite_d_yt_watch"), dict):
            sd = res["suite_d_yt_watch"]
            yh = sd.get("yt_bridge_health") or {}
            if not yh.get("ytdlp_ok"):
                gate_failures.append("suite_d:ytdlp_ok")
            pd = sd.get("player_diag") or {}
            if pd.get("errorCode") == "ump.spsrejectfailure":
                gate_failures.append("suite_d:ump_spsrejectfailure")
            if not pd.get("directActive"):
                gate_failures.append("suite_d:directActive")
            if not pd.get("videoRectOk"):
                gate_failures.append("suite_d:videoRect")
            if not (sd.get("mach_parent") or {}).get("ok") or not (sd.get("mach_content") or {}).get("ok"):
                gate_failures.append("suite_d:mach_rc")
        if OPTICAL_LOOPBACK and isinstance(res.get("suite_a_local_mp4"), dict):
            lb = res["suite_a_local_mp4"].get("optical_loopback") or {}
            rx_sr = ((lb.get("rx_asbd") or {}).get("sample_rate")) or 0
            if not lb.get("loopback_detected"):
                gate_failures.append("suite_a:loopback_detected")
            if abs(float(rx_sr) - 48000.0) > 50.0:
                gate_failures.append("suite_a:sample_rate_%s" % rx_sr)
        res["overall_gate_failures"] = gate_failures
        res["overall_pass"] = (len(gate_failures) == 0)
        post_json("/navigate", {"url": "about:blank"})
        out_file = "/tmp/bench_" + TAG + ".json"
        open(out_file, "w").write(json.dumps(res, indent=2))
        print("BENCH_OK " + out_file)
    finally:
        if CARD_B_INVERSION and os.path.isfile("/usr/local/ofc/ofc_card_affinity_balancer.py"):
            try:
                subprocess.run(["/usr/bin/python", "/usr/local/ofc/ofc_card_affinity_balancer.py", "--restore"], timeout=15)
            except Exception:
                pass
        if os.path.exists(LOCK):
            try: os.unlink(LOCK)
            except Exception: pass

if __name__ == "__main__":
    main()
'''

def print_compare(cur, base):
    def g(d, *keys):
        v = d
        for k in keys:
            if not isinstance(v, dict): return None
            v = v.get(k)
        return v
    rows = [
        ("Hygiene: all checkpoints OK", "n/a", g(cur,"all_hygiene_ok")),
        ("Suite A1: direct MP4 ct (s)", "n/a", g(cur,"suite_a_local_mp4","phase_a1_direct","currentTime")),
        ("Suite A1: direct MP4 CoreAudio 'gone'", "n/a", g(cur,"suite_a_local_mp4","phase_a1_direct","coreaudio_mid","runningSomewhere")),
        ("Suite A1: direct 97R threads (P/C)", "n/a", f"{g(cur,'suite_a_local_mp4','phase_a1_direct','rt_97r_parent')}/{g(cur,'suite_a_local_mp4','phase_a1_direct','rt_97r_content')}"),
        ("Suite A2: local MP4 WebAudio max RMS", g(base,"suite_a_local_mp4","webaudio_max_rms"), g(cur,"suite_a_local_mp4","webaudio_max_rms")),
        ("Suite A2: CoreAudio 'gone'", g(base,"suite_a_local_mp4","coreaudio","runningSomewhere"), g(cur,"suite_a_local_mp4","coreaudio","runningSomewhere")),
        ("Suite A2: WebAudio 97R threads (P/C)", "n/a", f"{g(cur,'suite_a_local_mp4','rt_97r_parent')}/{g(cur,'suite_a_local_mp4','rt_97r_content')}"),
        ("Suite A3: Optical loopback detected / SNR", "n/a", f"{g(cur,'suite_a_local_mp4','optical_loopback','loopback_detected')} / {g(cur,'suite_a_local_mp4','optical_loopback','corr_snr_db')} dB"),
        ("Suite A3: Optical A/V sync mean (ms)", "n/a", g(cur,"suite_a_local_mp4","optical_av_sync","av_sync_mean_ms")),
        ("Suite B: CNN visual first / settled (ms)", "n/a", f"{g(cur,'suite_b_cnn','visual','visual_first_content_ms')} / {g(cur,'suite_b_cnn','visual','visual_settled_ms')}"),
        ("Suite B: CNN true E2E / assets / netQ (ms)", "n/a", f"{g(cur,'suite_b_cnn','visual','true_e2e_visual_load_ms')} / {g(cur,'suite_b_cnn','visual','visible_assets_complete_ms')} / {g(cur,'suite_b_cnn','visual','network_quiescent_ms')}"),
        ("Suite B: CNN load (ms)", g(base,"suite_b_cnn","load_ms"), g(cur,"suite_b_cnn","load_ms")),
        ("Suite B: CNN shield blocked", g(base,"suite_b_cnn","shield_delta","blocked_delta"), g(cur,"suite_b_cnn","shield_delta","blocked_delta")),
        ("Suite B: CNN 1.25GHz events / clamped_s", f"{g(base,'suite_b_cnn','thermal','thermal_125ghz_events')} / {g(base,'suite_b_cnn','thermal','clamped_s')}", f"{g(cur,'suite_b_cnn','thermal','thermal_125ghz_events')} / {g(cur,'suite_b_cnn','thermal','clamped_s')}"),
        ("Suite B: CNN Card B CPU share %", g(base,"suite_b_cnn","cpu_load","card_b_share_pct"), g(cur,"suite_b_cnn","cpu_load","card_b_share_pct")),
        ("Suite B: CNN plugin-container RSS (MB)", g(base,"suite_b_cnn","content_proc","rss_mb"), g(cur,"suite_b_cnn","content_rss_total_mb") or g(cur,"suite_b_cnn","content_proc","rss_mb")),
        ("Suite E: Reddit visual first / settled (ms)", "n/a", f"{g(cur,'suite_e_reddit','visual','visual_first_content_ms')} / {g(cur,'suite_e_reddit','visual','visual_settled_ms')}"),
        ("Suite E: Reddit true E2E / assets / netQ (ms)", "n/a", f"{g(cur,'suite_e_reddit','visual','true_e2e_visual_load_ms')} / {g(cur,'suite_e_reddit','visual','visible_assets_complete_ms')} / {g(cur,'suite_e_reddit','visual','network_quiescent_ms')}"),
        ("Suite E: Reddit load (ms)", g(base,"suite_e_reddit","load_ms"), g(cur,"suite_e_reddit","load_ms")),
        ("Suite E: Reddit domNodes", g(base,"suite_e_reddit","domNodes"), g(cur,"suite_e_reddit","domNodes")),
        ("Suite E: Reddit 1.25GHz / clamped_s", f"{g(base,'suite_e_reddit','thermal','thermal_125ghz_events')} / {g(base,'suite_e_reddit','thermal','clamped_s')}", f"{g(cur,'suite_e_reddit','thermal','thermal_125ghz_events')} / {g(cur,'suite_e_reddit','thermal','clamped_s')}"),
        ("Suite C: YT home visual first / settled (ms)", "n/a", f"{g(cur,'suite_c_yt_home','visual','visual_first_content_ms')} / {g(cur,'suite_c_yt_home','visual','visual_settled_ms')}"),
        ("Suite C: YT home true E2E / assets / netQ (ms)", "n/a", f"{g(cur,'suite_c_yt_home','visual','true_e2e_visual_load_ms')} / {g(cur,'suite_c_yt_home','visual','visible_assets_complete_ms')} / {g(cur,'suite_c_yt_home','visual','network_quiescent_ms')}"),
        ("Suite C: YT home load (ms)", g(base,"suite_c_yt_home","load_ms"), g(cur,"suite_c_yt_home","load_ms")),
        ("Suite C: YT hover tested / ok", f"{g(base,'suite_c_yt_home','hover_tested')}/{g(base,'suite_c_yt_home','hover_ok')}", f"{g(cur,'suite_c_yt_home','hover_tested')}/{g(cur,'suite_c_yt_home','hover_ok')}"),
        ("Suite C: YT hover avg (ms)", g(base,"suite_c_yt_home","avg_latency_ms"), g(cur,"suite_c_yt_home","avg_latency_ms")),
        ("Suite C: YT videos after hover", g(base,"suite_c_yt_home","videos_after_hover"), g(cur,"suite_c_yt_home","videos_after_hover")),
        ("Suite D: YT watch max ct (s)", g(base,"suite_d_yt_watch","max_current_time_s"), g(cur,"suite_d_yt_watch","max_current_time_s")),
        ("Suite D: YT Card B CPU share %", g(base,"suite_d_yt_watch","cpu_load","card_b_share_pct"), g(cur,"suite_d_yt_watch","cpu_load","card_b_share_pct")),
        ("Suite D: YT 1.25GHz / clamped_s", f"{g(base,'suite_d_yt_watch','thermal','thermal_125ghz_events')} / {g(base,'suite_d_yt_watch','thermal','clamped_s')}", f"{g(cur,'suite_d_yt_watch','thermal','thermal_125ghz_events')} / {g(cur,'suite_d_yt_watch','thermal','clamped_s')}"),
        ("Suite D: videoFirstStyle", g(base,"suite_d_yt_watch","player_diag","videoFirstStyle"), g(cur,"suite_d_yt_watch","player_diag","videoFirstStyle")),
        ("Suite D: secondaryDisplay", g(base,"suite_d_yt_watch","player_diag","secondaryDisplay"), g(cur,"suite_d_yt_watch","player_diag","secondaryDisplay")),
        ("Suite D: userscript ok / err", "n/a", f"{g(cur,'suite_d_yt_watch','userscript_ok_count')}/{g(cur,'suite_d_yt_watch','userscript_err_count')}"),
        ("Suite D: WebGL warnings", g(base,"suite_d_yt_watch","webgl_warn_count"), g(cur,"suite_d_yt_watch","webgl_warn_count")),
        ("Suite D: too much recursion", g(base,"suite_d_yt_watch","too_much_recursion_count"), g(cur,"suite_d_yt_watch","too_much_recursion_count")),
        ("Suite D: 97R threads (P/C)", "n/a", f"{g(cur,'suite_d_yt_watch','rt_97r_parent')}/{g(cur,'suite_d_yt_watch','rt_97r_content')}"),
        ("Suite D: YT errorCode", g(base,"suite_d_yt_watch","player_diag","errorCode"), g(cur,"suite_d_yt_watch","player_diag","errorCode")),
    ]
    print("\n| Metric | Baseline (`%s`) | Current (`%s`) |" % (base.get("tag"), cur.get("tag")))
    print("| --- | ---: | ---: |")
    for label, bv, cv in rows:
        print("| %s | `%s` | `%s` |" % (label, bv, cv))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--compare", default=None)
    ap.add_argument("--trace-audio", action="store_true")
    ap.add_argument("--only-suite", default=None, choices=["a", "b", "c", "d", "e", "f"])
    ap.add_argument("--watch-seconds", type=int, default=40)
    ap.add_argument("--long-yt-id", default=None)
    ap.add_argument("--long-yt-max-s", type=int, default=2700)
    ap.add_argument("--cold-purge", action="store_true")
    ap.add_argument("--no-screen", action="store_true")
    ap.add_argument("--optical-loopback", action="store_true")
    ap.add_argument("--skip-cooldown", action="store_true")
    ap.add_argument("--card-b-inversion", action="store_true")
    args = ap.parse_args()

    out_dir = ROOT / "captures" / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    local_out = out_dir / f"{args.tag}.json"

    extra_flags = []
    if args.trace_audio:
        extra_flags.append("--trace-audio")
    if args.cold_purge:
        extra_flags.append("--cold-purge")
    if args.no_screen:
        extra_flags.append("--no-screen")
    if args.optical_loopback:
        extra_flags.append("--optical-loopback")
    if args.skip_cooldown:
        extra_flags.append("--skip-cooldown")
    if args.card_b_inversion:
        extra_flags.append("--card-b-inversion")
    if args.only_suite:
        extra_flags.append(f"--only-suite={args.only_suite}")
    if args.watch_seconds != 40:
        extra_flags.append(f"--watch-seconds={args.watch_seconds}")
    if args.long_yt_id:
        extra_flags.append(f"--long-yt-id={args.long_yt_id}")
    if args.long_yt_max_s != 2700:
        extra_flags.append(f"--long-yt-max-s={args.long_yt_max_s}")
    extra_flag = (" " + " ".join(extra_flags)) if extra_flags else ""
    remote_timeout = max(720, (args.long_yt_max_s + 240) if args.only_suite == "f" else (args.watch_seconds + 1080))
    remote_script = f"cat > /tmp/ofc_bench_run.py <<'PYEOF'\n{REMOTE_BENCH_PY}\nPYEOF\n/opt/local/bin/python3.12 /tmp/ofc_bench_run.py {args.tag}{extra_flag}\n"
    p = subprocess.run(
        ["python", str(QSSH), "cmd", "bash -s", str(remote_timeout)],
        input=remote_script.encode("utf-8"),
        capture_output=True,
        timeout=remote_timeout + 30,
    )
    sys.stdout.write(p.stdout.decode("utf-8", "replace"))
    if p.stderr:
        sys.stderr.write(p.stderr.decode("utf-8", "replace"))
    if p.returncode != 0:
        raise SystemExit(p.returncode)

    gp = subprocess.run(
        ["python", str(QSSH), "get", f"/tmp/bench_{args.tag}.json", str(local_out)],
        capture_output=True,
        timeout=60,
    )
    if gp.returncode != 0:
        sys.stderr.write(gp.stderr.decode("utf-8", "replace"))
        raise SystemExit(gp.returncode)

    cur = json.loads(local_out.read_text(encoding="utf-8"))
    print(f"SAVED {local_out}")
    # Pull live Aqua screenshots if captured
    if not args.no_screen:
        scr_local = out_dir / f"screens_{args.tag}"
        scr_local.mkdir(parents=True, exist_ok=True)
        for fn in ("cnn.png", "reddit.png", "yt_home.png", "yt_30s.png", "yt_95s.png", "yt_long_1m.png", "yt_long_10m.png", "yt_long_20m.png", "yt_long_30m.png", "yt_long_end.png"):
            subprocess.run(
                ["python", str(QSSH), "get", f"/tmp/ofc_screens_{args.tag}/{fn}", str(scr_local / fn)],
                capture_output=True, timeout=30
            )
        pulled = [p.name for p in sorted(scr_local.glob("*.png")) if p.stat().st_size > 1000]
        print(f"SCREENSHOTS ({len(pulled)}): {scr_local} -> {pulled}")
    if args.compare:
        base = json.loads(pathlib.Path(args.compare).read_text(encoding="utf-8"))
        print_compare(cur, base)

if __name__ == "__main__":
    main()
