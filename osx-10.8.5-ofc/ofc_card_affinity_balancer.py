#!/usr/bin/env python
"""
ofc_card_affinity_balancer.py

Power Mac G5 Quad (PowerMac11,2, Darwin 12.5.0 / xnu-ml-ppc-kt) CPU Card A vs
Card B thermal & thread-affinity load balancer.
Compatible with Python 2.6/2.7 and Python 3.x (ASCII-only, stdlib only).

v2.1.0 changes:
  - Lazy ctypes loader (_get_libc / _get_iokit) so --selftest runs on any OS.
  - Strict hw.ncpu == 4 gate for set_cpu_slot_online(1, False) + optional
    --min-delta-c Card A-B thermal delta threshold (safe noop on < 4 cores).
  - Leak-free Mach cleanup: vm_deallocate + mach_port_deallocate in
    get_processor_ports()/release_processor_ports() and try/finally task-port
    release in tag_process_threads().
  - Zero-fork sysctlbyname (hw.ncpu, hw.availcpu) and in-process IOKit
    IOHWSensor CPU diode temp reader (with ioreg fallback).
  - Tightened executable basename matching for "ffmpeg" (never substring match).
  - Daemon PID/thread-count cache + SIGTERM/SIGINT handler restoring CPU 1.
  - Built-in --selftest verifying all safety invariants without target hardware.
"""
import ctypes
import json
import optparse
import os
import re
import signal
import subprocess
import sys
import time

VERSION = "2.1.1"

PROCESSOR_BASIC_INFO = 1
PROCESSOR_CPU_LOAD_INFO = 2
THREAD_AFFINITY_POLICY = 4
THREAD_PRECEDENCE_POLICY = 3
DEFAULT_PID_FILE = "/var/run/ofc_card_affinity.pid"

_LIBC_CACHE = None
_IOKIT_CACHE = None
_CF_CACHE = None
_STOP_REQUESTED = False
_CPU1_PARKED_BY_US = False


def _get_libc():
    global _LIBC_CACHE
    if _LIBC_CACHE is not None:
        return _LIBC_CACHE
    if sys.platform != "darwin":
        return None
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_host_self.restype = ctypes.c_uint32
    lib.mach_task_self.restype = ctypes.c_uint32
    _LIBC_CACHE = lib
    return lib


def _get_iokit():
    global _IOKIT_CACHE, _CF_CACHE
    if _IOKIT_CACHE is not None and _CF_CACHE is not None:
        return _IOKIT_CACHE, _CF_CACHE
    if sys.platform != "darwin":
        return None, None
    try:
        iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        iokit.IOServiceMatching.restype = ctypes.c_void_p
        iokit.IOServiceMatching.argtypes = [ctypes.c_char_p]
        iokit.IOServiceGetMatchingServices.restype = ctypes.c_int32
        iokit.IOServiceGetMatchingServices.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        iokit.IOIteratorNext.restype = ctypes.c_uint32
        iokit.IOIteratorNext.argtypes = [ctypes.c_uint32]
        iokit.IOObjectRelease.restype = ctypes.c_int32
        iokit.IOObjectRelease.argtypes = [ctypes.c_uint32]
        iokit.IORegistryEntryCreateCFProperty.restype = ctypes.c_void_p
        iokit.IORegistryEntryCreateCFProperty.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFNumberGetValue.restype = ctypes.c_bool
        cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        cf.CFRelease.restype = None
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _IOKIT_CACHE, _CF_CACHE = iokit, cf
        return iokit, cf
    except Exception:
        return None, None


def _sysctl_int(name, default=-1, libc=None):
    lib = libc if libc is not None else _get_libc()
    if lib is not None:
        try:
            val = ctypes.c_int(0)
            sz = ctypes.c_size_t(ctypes.sizeof(val))
            bname = name.encode("ascii") if isinstance(name, str) else name
            rc = lib.sysctlbyname(bname, ctypes.byref(val), ctypes.byref(sz), None, 0)
            if rc == 0:
                return int(val.value)
        except Exception:
            pass
    try:
        p = subprocess.Popen(["sysctl", "-n", name], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, _ = p.communicate()
        return int(out.strip())
    except Exception:
        return default


def get_ncpu(libc=None):
    return _sysctl_int("hw.ncpu", default=1, libc=libc)


def get_availcpu(libc=None):
    return _sysctl_int("hw.availcpu", default=-1, libc=libc)


def get_processor_ports(libc=None):
    """Return (ports_list, plist_ptr, pcnt) so caller can vm_deallocate + mach_port_deallocate."""
    lib = libc if libc is not None else _get_libc()
    if lib is None:
        return []
    host = lib.mach_host_self()
    plist = ctypes.c_void_p(0)
    pcnt = ctypes.c_uint32(0)
    rc = lib.host_processors(host, ctypes.byref(plist), ctypes.byref(pcnt))
    if rc != 0 or pcnt.value == 0:
        return []
    arr = (ctypes.c_uint32 * pcnt.value).from_address(plist.value)
    ports = [int(arr[i]) for i in range(pcnt.value)]
    try:
        lib.vm_deallocate(lib.mach_task_self(), plist, pcnt.value * 4)
    except Exception:
        pass
    return ports


def release_processor_ports(ports, libc=None):
    lib = libc if libc is not None else _get_libc()
    if lib is None or not ports:
        return
    task = lib.mach_task_self()
    for port in ports:
        try:
            lib.mach_port_deallocate(task, int(port))
        except Exception:
            pass


def get_basic_info(libc=None):
    lib = libc if libc is not None else _get_libc()
    if lib is None:
        return []
    host = lib.mach_host_self()
    pcount = ctypes.c_uint32(0)
    info_ptr = ctypes.c_void_p(0)
    icount = ctypes.c_uint32(0)
    rc = lib.host_processor_info(
        host, PROCESSOR_BASIC_INFO, ctypes.byref(pcount), ctypes.byref(info_ptr), ctypes.byref(icount)
    )
    if rc != 0 or pcount.value == 0:
        return []
    rows = []
    try:
        words = (ctypes.c_int32 * icount.value).from_address(info_ptr.value)
        stride = icount.value // pcount.value
        for i in range(pcount.value):
            rows.append({
                "index": i,
                "cpu_type": int(words[i * stride + 0]),
                "cpu_subtype": int(words[i * stride + 1]),
                "running": int(words[i * stride + 2]),
                "slot_num": int(words[i * stride + 3]),
                "is_master": int(words[i * stride + 4]),
            })
    finally:
        try:
            lib.vm_deallocate(lib.mach_task_self(), info_ptr, icount.value * 4)
        except Exception:
            pass
    return rows


def get_load_ticks(libc=None):
    lib = libc if libc is not None else _get_libc()
    if lib is None:
        return {}
    host = lib.mach_host_self()
    pcount = ctypes.c_uint32(0)
    info_ptr = ctypes.c_void_p(0)
    icount = ctypes.c_uint32(0)
    rc = lib.host_processor_info(
        host, PROCESSOR_CPU_LOAD_INFO, ctypes.byref(pcount), ctypes.byref(info_ptr), ctypes.byref(icount)
    )
    if rc != 0 or pcount.value == 0:
        return {}
    out = {}
    try:
        words = (ctypes.c_uint32 * icount.value).from_address(info_ptr.value)
        stride = icount.value // pcount.value
        for i in range(pcount.value):
            out[i] = (
                int(words[i * stride + 0]),
                int(words[i * stride + 1]),
                int(words[i * stride + 2]),
                int(words[i * stride + 3]),
            )
    finally:
        try:
            lib.vm_deallocate(lib.mach_task_self(), info_ptr, icount.value * 4)
        except Exception:
            pass
    return out


def load_delta(t0, t1):
    res = {}
    a_b = a_t = b_b = b_t = 0
    for i in sorted(t1.keys()):
        if i not in t0:
            continue
        du = (t1[i][0] - t0[i][0]) & 0xffffffff
        ds = (t1[i][1] - t0[i][1]) & 0xffffffff
        di = (t1[i][2] - t0[i][2]) & 0xffffffff
        dn = (t1[i][3] - t0[i][3]) & 0xffffffff
        busy = du + ds + dn
        tot = busy + di
        pct = (100.0 * busy / tot) if tot > 0 else 0.0
        res[str(i)] = {"busy_pct": round(pct, 1), "busy_ticks": busy, "total_ticks": tot}
        if i in (0, 1):
            a_b += busy
            a_t += tot
        else:
            b_b += busy
            b_t += tot
    all_b = a_b + b_b
    return {
        "per_cpu": res,
        "card_a_busy_pct": round((100.0 * a_b / a_t), 1) if a_t > 0 else 0.0,
        "card_b_busy_pct": round((100.0 * b_b / b_t), 1) if b_t > 0 else 0.0,
        "card_b_share_pct": round((100.0 * b_b / all_b), 1) if all_b > 0 else 0.0,
    }


def _read_temps_iokit():
    iokit, cf = _get_iokit()
    if iokit is None or cf is None:
        return None
    kCFStringEncodingUTF8 = 0x08000100
    kCFNumberSInt32Type = 3
    matching = iokit.IOServiceMatching(b"IOHWSensor")
    if not matching:
        return None
    it = ctypes.c_uint32(0)
    rc = iokit.IOServiceGetMatchingServices(0, matching, ctypes.byref(it))
    if rc != 0 or not it.value:
        return None
    k_type = cf.CFStringCreateWithCString(None, b"type", kCFStringEncodingUTF8)
    k_loc = cf.CFStringCreateWithCString(None, b"location", kCFStringEncodingUTF8)
    k_val = cf.CFStringCreateWithCString(None, b"current-value", kCFStringEncodingUTF8)
    vals = {}
    try:
        while True:
            svc = iokit.IOIteratorNext(it.value)
            if not svc:
                break
            try:
                p_type = iokit.IORegistryEntryCreateCFProperty(svc, k_type, None, 0)
                if not p_type:
                    continue
                try:
                    buf = ctypes.create_string_buffer(64)
                    if not cf.CFStringGetCString(p_type, buf, 64, kCFStringEncodingUTF8):
                        continue
                    if buf.value.decode("utf-8", "replace").lower() != "temp":
                        continue
                finally:
                    cf.CFRelease(p_type)

                p_loc = iokit.IORegistryEntryCreateCFProperty(svc, k_loc, None, 0)
                if not p_loc:
                    continue
                try:
                    lbuf = ctypes.create_string_buffer(128)
                    if not cf.CFStringGetCString(p_loc, lbuf, 128, kCFStringEncodingUTF8):
                        continue
                    loc_s = lbuf.value.decode("utf-8", "replace")
                finally:
                    cf.CFRelease(p_loc)
                if "CPU" not in loc_s.upper():
                    continue

                p_val = iokit.IORegistryEntryCreateCFProperty(svc, k_val, None, 0)
                if not p_val:
                    continue
                try:
                    raw = ctypes.c_int32(0)
                    if not cf.CFNumberGetValue(p_val, kCFNumberSInt32Type, ctypes.byref(raw)):
                        continue
                    deg = float(raw.value) / 65536.0
                    if 0.0 < deg < 130.0:
                        vals[loc_s] = round(deg, 2)
                finally:
                    cf.CFRelease(p_val)
            finally:
                iokit.IOObjectRelease(svc)
    finally:
        if k_type:
            cf.CFRelease(k_type)
        if k_loc:
            cf.CFRelease(k_loc)
        if k_val:
            cf.CFRelease(k_val)
        iokit.IOObjectRelease(it.value)
    return vals


def read_temps():
    vals = _read_temps_iokit()
    if vals:
        return vals
    try:
        p = subprocess.Popen(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, _ = p.communicate()
        text = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
        vals = {}
        for blk in text.split("+-o IOHWSensor"):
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
        return vals
    except Exception:
        return {}


def compute_card_a_minus_b_c(temps):
    if not temps:
        return None
    card_a = [v for k, v in temps.items() if "CPU A" in k.upper()]
    card_b = [v for k, v in temps.items() if "CPU B" in k.upper()]
    if not card_a or not card_b:
        return None
    return round(max(card_a) - max(card_b), 2)


def classify_process_tag(cmd_s, has_plugin_container=True):
    """Return (role, affinity_tag) or (None, 0). Strict basename match for ffmpeg.

    When e10s is active (has_plugin_container=True), keep parent UI chrome on
    Card A (tag=1) and web content/media on cooler Card B (tag=2).
    When running single-process (has_plugin_container=False), put the whole
    browser (OFC-Net or PowerFox) on cooler Card B (tag=2) so it never stalls
    on 1-core hot Card A alongside WindowServer/IRQs!
    """
    if not cmd_s:
        return None, 0
    parts = cmd_s.split()
    exe = parts[0] if parts else ""
    base = os.path.basename(exe)
    if "plugin-container" in cmd_s and "OFC-Net" in cmd_s:
        return "content", 2
    if "OFC-Net.app/Contents/MacOS/ofc-net" in cmd_s:
        return ("parent", 1) if has_plugin_container else ("browser_sp", 2)
    if "PowerFox.app/Contents/MacOS/powerfox" in cmd_s or "PowerFox.app/Contents/MacOS/firefox" in cmd_s:
        return ("browser_sp", 2)
    if "ofc_yt_bridge.py" in cmd_s:
        return "media", 2
    if base == "ofc-vidplay" or base == "ffmpeg":
        return "media", 2
    return None, 0


def set_cpu_slot_online(slot, online, libc=None, ncpu_override=None, min_delta_c=None, temps=None):
    global _CPU1_PARKED_BY_US
    ncpu = ncpu_override if ncpu_override is not None else get_ncpu(libc=libc)
    if not online and ncpu != 4:
        return {"ok": True, "noop": True, "hw_ncpu": ncpu, "slot": slot, "reason": "requires_4_core_quad"}
    if not online and min_delta_c is not None and min_delta_c > 0.0:
        cur_temps = temps if temps is not None else read_temps()
        delta_c = compute_card_a_minus_b_c(cur_temps)
        if delta_c is None or delta_c < min_delta_c:
            return {
                "ok": True,
                "noop": True,
                "hw_ncpu": ncpu,
                "slot": slot,
                "card_a_minus_b_c": delta_c,
                "min_delta_c": min_delta_c,
                "reason": "thermal_delta_below_threshold",
            }
    lib = libc if libc is not None else _get_libc()
    if lib is None:
        return {"ok": False, "err": "libc_unavailable", "slot": slot}
    ports = get_processor_ports(libc=lib)
    try:
        info = get_basic_info(libc=lib)
        target = None
        for row in info:
            if row["slot_num"] == slot:
                target = row
                break
        if not target:
            return {"ok": False, "err": "slot_not_found", "slot": slot}
        if target["is_master"] == 1 and not online:
            return {"ok": False, "err": "refusing_to_exit_master_cpu0"}
        idx = target["index"]
        if idx >= len(ports):
            return {"ok": False, "err": "port_index_oob"}
        if bool(target["running"]) == bool(online):
            return {"ok": True, "already": True, "slot": slot, "online": online}
        fn = lib.processor_start if online else lib.processor_exit
        rc = fn(ports[idx])
        if rc == 0 and slot == 1:
            _CPU1_PARKED_BY_US = (not online)
        time.sleep(0.35)
        return {"ok": rc == 0, "rc": int(rc), "slot": slot, "online": online, "hw_availcpu": get_availcpu(libc=lib)}
    finally:
        release_processor_ports(ports, libc=lib)


def tag_process_threads(pid, affinity_tag, importance=None, libc=None):
    lib = libc if libc is not None else _get_libc()
    if lib is None:
        return {"ok": False, "pid": pid, "err": "libc_unavailable"}
    self_task = lib.mach_task_self()
    task = ctypes.c_uint32(0)
    rc = lib.task_for_pid(self_task, int(pid), ctypes.byref(task))
    if rc != 0:
        return {"ok": False, "pid": pid, "task_for_pid_rc": int(rc)}
    tlist = ctypes.c_void_p(0)
    tcnt = ctypes.c_uint32(0)
    try:
        rc2 = lib.task_threads(task.value, ctypes.byref(tlist), ctypes.byref(tcnt))
        if rc2 != 0:
            return {"ok": False, "pid": pid, "task_threads_rc": int(rc2)}
        tagged = 0
        try:
            threads = (ctypes.c_uint32 * tcnt.value).from_address(tlist.value)
            for i in range(tcnt.value):
                th = int(threads[i])
                try:
                    pol = ctypes.c_int(int(affinity_tag))
                    r3 = lib.thread_policy_set(th, THREAD_AFFINITY_POLICY, ctypes.byref(pol), 1)
                    if r3 == 0:
                        tagged += 1
                    if importance is not None:
                        imp = ctypes.c_int(int(importance))
                        lib.thread_policy_set(th, THREAD_PRECEDENCE_POLICY, ctypes.byref(imp), 1)
                finally:
                    try:
                        lib.mach_port_deallocate(self_task, th)
                    except Exception:
                        pass
        finally:
            try:
                lib.vm_deallocate(self_task, tlist, tcnt.value * 4)
            except Exception:
                pass
        return {"ok": True, "pid": pid, "threads": int(tcnt.value), "tagged": tagged, "tag": affinity_tag}
    finally:
        try:
            lib.mach_port_deallocate(self_task, task.value)
        except Exception:
            pass


def _scan_tagged_processes():
    p = subprocess.Popen(["ps", "auxww"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, _ = p.communicate()
    text = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
    lines = text.splitlines()[1:]
    has_pc = any(("plugin-container" in ln and "OFC-Net" in ln) for ln in lines)
    found = []
    for ln in lines:
        parts = ln.split()
        if len(parts) < 11:
            continue
        try:
            pid = int(parts[1])
        except ValueError:
            continue
        cmd_s = " ".join(parts[10:])
        role, tag = classify_process_tag(cmd_s, has_plugin_container=has_pc)
        if tag:
            found.append((pid, role, tag))
    return found


def apply_process_tags():
    results = []
    for pid, role, tag in _scan_tagged_processes():
        results.append((role, tag_process_threads(pid, tag)))
    return results


def _handle_stop_signal(signum, _frame):
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def _run_daemon(min_delta_c=None, pid_file=DEFAULT_PID_FILE):
    global _STOP_REQUESTED
    _STOP_REQUESTED = False
    signal.signal(signal.SIGTERM, _handle_stop_signal)
    signal.signal(signal.SIGINT, _handle_stop_signal)

    fh = open(pid_file, "w")
    try:
        fh.write(str(os.getpid()) + "\n")
    finally:
        fh.close()

    # Cache: pid -> (tag, last_thread_count, last_refresh_ts)
    seen = {}
    try:
        while not _STOP_REQUESTED:
            temps = read_temps()
            delta_c = compute_card_a_minus_b_c(temps)
            if not _CPU1_PARKED_BY_US:
                if min_delta_c is None or min_delta_c <= 0.0 or (delta_c is not None and delta_c >= min_delta_c):
                    set_cpu_slot_online(1, False, min_delta_c=min_delta_c, temps=temps)

            now = time.time()
            alive = set()
            for pid, _role, tag in _scan_tagged_processes():
                alive.add(pid)
                prev = seen.get(pid)
                if prev is not None and prev[0] == tag and (now - prev[2]) < 15.0:
                    continue
                res = tag_process_threads(pid, tag)
                seen[pid] = (tag, res.get("threads", 0), now)
            for k in list(seen.keys()):
                if k not in alive:
                    del seen[k]
            time.sleep(2.0)
    finally:
        if _CPU1_PARKED_BY_US:
            try:
                set_cpu_slot_online(1, True)
            except Exception:
                pass
        try:
            os.unlink(pid_file)
        except Exception:
            pass
    return 0


def _build_status(sample_secs=1.0):
    t0 = get_load_ticks()
    time.sleep(max(0.2, sample_secs))
    t1 = get_load_ticks()
    procs = get_basic_info()
    temps = read_temps()
    slot1_running = True
    for row in procs:
        if row.get("slot_num") == 1:
            slot1_running = bool(row.get("running"))
            break
    return {
        "version": VERSION,
        "hw_ncpu": get_ncpu(),
        "hw_availcpu": get_availcpu(),
        "card_affinity_active": (not slot1_running) if procs else False,
        "card_a_minus_b_c": compute_card_a_minus_b_c(temps),
        "processors": procs,
        "load": load_delta(t0, t1),
        "temps": temps,
    }


def run_selftest():
    # 1. load_delta math check
    ld = load_delta(
        {0: (100, 50, 850, 0), 1: (100, 0, 900, 0), 2: (400, 100, 500, 0), 3: (300, 0, 700, 0)},
        {0: (200, 100, 1700, 0), 1: (100, 0, 1900, 0), 2: (800, 200, 1000, 0), 3: (600, 0, 1400, 0)},
    )
    assert ld["card_b_share_pct"] > ld["card_a_busy_pct"], ld

    # 2. Card A-B delta helper
    assert compute_card_a_minus_b_c({"CPU A0 DIODE TEMP": 75.9, "CPU B0 DIODE TEMP": 40.6}) == 35.3
    assert compute_card_a_minus_b_c({"CPU A0 DIODE TEMP": 75.9}) is None

    # 3. hw.ncpu != 4 safe noop
    r_sc = set_cpu_slot_online(1, False, ncpu_override=1)
    assert r_sc.get("ok") is True and r_sc.get("noop") is True
    r_dc = set_cpu_slot_online(1, False, ncpu_override=2)
    assert r_dc.get("ok") is True and r_dc.get("noop") is True

    # 4. --min-delta-c gate
    r_cool = set_cpu_slot_online(
        1, False, ncpu_override=4, min_delta_c=15.0,
        temps={"CPU A0 DIODE TEMP": 50.0, "CPU B0 DIODE TEMP": 45.0},
    )
    assert r_cool.get("noop") is True and r_cool.get("reason") == "thermal_delta_below_threshold"

    # 5. Tightened ffmpeg matcher
    assert classify_process_tag("/opt/local/bin/ffmpeg -i a.mp4 b.mp4") == ("media", 2)
    assert classify_process_tag("/usr/bin/grep ffmpeg_notes.txt") == (None, 0)
    assert classify_process_tag("/usr/bin/python /tmp/check_ffmpeg.py") == (None, 0)
    assert classify_process_tag("/Applications/OFC-Net.app/Contents/MacOS/plugin-container -appdir OFC-Net") == ("content", 2)
    assert classify_process_tag("/Applications/OFC-Net.app/Contents/MacOS/ofc-net -P default", has_plugin_container=True) == ("parent", 1)
    assert classify_process_tag("/Applications/OFC-Net.app/Contents/MacOS/ofc-net -P default", has_plugin_container=False) == ("browser_sp", 2)
    assert classify_process_tag("/Applications/PowerFox.app/Contents/MacOS/powerfox", has_plugin_container=False) == ("browser_sp", 2)

    # 6. Mocked task_threads error still releases task port (zero leak)
    class _FakeLib(object):
        def __init__(self):
            self.deallocs = []

        def mach_task_self(self):
            return 99

        def task_for_pid(self, _self, _pid, task_ref):
            task_ref._obj.value = 777
            return 0

        def task_threads(self, _task, _tlist, _tcnt):
            return 5  # KERN_FAILURE

        def mach_port_deallocate(self, self_t, port):
            self.deallocs.append((self_t, int(port)))
            return 0

    fake = _FakeLib()
    res = tag_process_threads(1234, 2, libc=fake)
    assert res.get("ok") is False and (99, 777) in fake.deallocs, fake.deallocs

    print("PASS: ofc_card_affinity_balancer v%s --selftest" % VERSION)
    return 0


def main(argv=None):
    op = optparse.OptionParser()
    op.add_option("--status", action="store_true", dest="status")
    op.add_option("--enable-card-b-inversion", action="store_true", dest="invert")
    op.add_option("--restore", action="store_true", dest="restore")
    op.add_option("--tag-once", action="store_true", dest="tag_once")
    op.add_option("--daemon", action="store_true", dest="daemon")
    op.add_option("--sample-secs", type="float", dest="sample_secs", default=1.0)
    op.add_option("--min-delta-c", type="float", dest="min_delta_c", default=0.0)
    op.add_option("--selftest", action="store_true", dest="selftest")
    opts, _ = op.parse_args(argv)

    if opts.selftest:
        return run_selftest()

    if opts.invert or opts.restore or opts.tag_once or opts.daemon:
        ncpu = get_ncpu()
        if opts.invert or opts.daemon:
            if ncpu != 4:
                action = "enable_card_b_inversion" if opts.invert else "daemon"
                print(json.dumps({"version": VERSION, "action": action, "noop": True, "hw_ncpu": ncpu, "reason": "requires_4_core_quad"}))
                return 0
        elif ncpu < 2:
            action = "restore" if opts.restore else "tag_once"
            print(json.dumps({"version": VERSION, "action": action, "noop": True, "hw_ncpu": ncpu, "reason": "single_core_no_card_affinity"}))
            return 0

    if opts.invert:
        temps = read_temps()
        r_exit = set_cpu_slot_online(1, False, min_delta_c=opts.min_delta_c, temps=temps)
        tags = apply_process_tags()
        print(json.dumps({"version": VERSION, "action": "enable_card_b_inversion", "cpu1_exit": r_exit, "tags": tags, "temps": temps}))
        return 0 if r_exit.get("ok") else 1

    if opts.restore:
        r_start = set_cpu_slot_online(1, True)
        print(json.dumps({"version": VERSION, "action": "restore", "cpu1_start": r_start, "temps": read_temps()}))
        return 0 if r_start.get("ok") else 1

    if opts.tag_once:
        print(json.dumps({"version": VERSION, "action": "tag_once", "tags": apply_process_tags()}))
        return 0

    if opts.daemon:
        return _run_daemon(min_delta_c=opts.min_delta_c)

    print(json.dumps(_build_status(sample_secs=opts.sample_secs), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
