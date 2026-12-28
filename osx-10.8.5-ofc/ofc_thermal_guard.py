#!/usr/bin/python
"""
ofc_thermal_guard.py v2.2.0 -- Zero-fork adaptive IOKit thermal guard + air-fan
floor controller for OFC ML-PPC 10.8.5-OFC1 (Python 2.6 compatible).

Uses direct IOKit IOPMSetAggressiveness(fb, kPMSetProcessorSpeed=5, val) because
Intel-era 10.8.5 `pmset` removed PowerPC `dps`/`reduce` CLI verbs, direct
IOServiceGetMatchingServices + IORegistryEntryCreateCFProperties on IOHWSensor
nodes for zero-fork CPU temperature polling (`/usr/sbin/ioreg` fallback ONLY
if ctypes/IOKit fails), and direct IORegistryEntrySetCFProperties on air-fan
IOHWControl nodes ONLY (strictly skipping Delphi LCS pump controls #6/#7 and
any "PUMP" location).

  - Default (adaptive + debounced + cooldown hold):
      * Immediate fail-safe to 1.25 GHz (0x1) whenever `temp_c is None`.
      * Immediate (0-debounce) panic throttle to 1.25 GHz (0x1) at >= 86.0 C.
      * Debounced throttle to 1.25 GHz (0x1) after 2 consecutive 1.5 s polls
        at CPU A/B >= 80.0 C.
      * Enforces a minimum 20.0 s cooldown hold (MIN_REDUCED_HOLD_SEC) AND
        requires CPU A/B <= 64.0 C before restoring 2.50 GHz DPS (0x80000000),
        eliminating rapid bang-bang clock sawtoothing.
      * Air-fan floor: raises non-pump air-fan target-value to 100% max-value
        when temp >= 55.0 C or reduced mode is active, and keeps a >= 85%
        baseline floor otherwise (never dips to 75% at 63 C). NEVER touches pumps (#6/#7).
  - Optional safe lock: create /etc/ofc_lock_125ghz (or /tmp/ofc_lock_125ghz)
    to hold 1.25 GHz continuously on machines with aged LCS loops.
"""
import ctypes
import os
import re
import signal
import subprocess
import sys
import time

VERSION = "2.2.0"
POLL_SEC = 1.5
HIGH_C = 80.0
HIGH_DEBOUNCE_SAMPLES = 2
PANIC_C = 86.0
LOW_C = 64.0
MIN_REDUCED_HOLD_SEC = 20.0
SHUTDOWN_SAFE_C = 62.0
SHUTDOWN_COOL_MAX_SEC = 18.0
SHUTDOWN_POLL_SEC = 0.5
POISONED_NVRAM_KEYS = ("load-size", "aapl,debug-mb", "ram-size")
RAMDISK_MOUNT = "/private/var/run/ofc_ram"
AIR_FAN_BOOST_C = 55.0
AIR_FAN_RELEASE_C = 48.0
AIR_FAN_BASE_FRAC = 0.85
AIR_FAN_ASSERT_SEC = 10.0
AIR_FAN_LOG_SEC = 60.0
PUMP_CONTROL_IDS = (6, 7)
LCS_TOWER_MODELS = ("PowerMac11,2", "PowerMac7,3")
LOCK_FILES = ("/etc/ofc_lock_125ghz", "/tmp/ofc_lock_125ghz")
AFTERMARKET_CONF = "/etc/ofc_aftermarket_cooling.conf"
KPM_SET_PROCESSOR_SPEED = 5
VAL_REDUCED = 0x1
VAL_NORMAL = 0x80000000


def load_aftermarket_conf(path=AFTERMARKET_CONF):
    """Read optional CPU-complex-only overrides from /etc/ofc_aftermarket_cooling.conf.

    Strictly preserves NB (U4), SB (Shasta), and all other board health monitoring;
    only adjusts CPU thermal guard thresholds (and ignores CPU pump tach) when
    AFTERMARKET_LOOP=1 is explicitly set.
    """
    cfg = {
        "aftermarket_loop": False,
        "cpu_complex_only": True,
        "preserve_nb_sb_monitoring": True,
        "ignore_pump_tach": False,
        "high_c": HIGH_C,
        "panic_c": PANIC_C,
        "low_c": LOW_C,
    }
    if not path or not os.path.exists(path):
        return cfg
    raw = {}
    try:
        f = open(path, "r")
        try:
            for line in f:
                s = line.strip()
                if (not s) or s.startswith("#") or ("=" not in s):
                    continue
                k, v = s.split("=", 1)
                raw[k.strip().upper()] = v.strip()
        finally:
            f.close()
    except Exception:
        return cfg
    if raw.get("AFTERMARKET_LOOP", "0") != "1":
        return cfg
    cfg["aftermarket_loop"] = True
    cfg["cpu_complex_only"] = True
    cfg["preserve_nb_sb_monitoring"] = True
    cfg["ignore_pump_tach"] = (raw.get("IGNORE_PUMP_TACH", "0") == "1")
    for src_k, dst_k, lo, hi in (
        ("LOW_C", "low_c", 40.0, 85.0),
        ("HIGH_C", "high_c", 50.0, 95.0),
        ("PANIC_C", "panic_c", 60.0, 98.0),
    ):
        if src_k in raw:
            try:
                val = float(raw[src_k])
                if lo <= val <= hi:
                    cfg[dst_k] = val
            except Exception:
                pass
    if cfg["low_c"] >= cfg["high_c"] or cfg["high_c"] >= cfg["panic_c"]:
        cfg["low_c"], cfg["high_c"], cfg["panic_c"] = LOW_C, HIGH_C, PANIC_C
    return cfg


def get_sysctl_str(name, default=""):
    try:
        proc = subprocess.Popen(
            ["/usr/sbin/sysctl", "-n", name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, _ = proc.communicate()
        val = out.strip()
        if isinstance(val, bytes):
            val = val.decode("ascii", "replace")
        return val if proc.returncode == 0 and val else default
    except Exception:
        return default


def get_hw_profile():
    model = get_sysctl_str("hw.model", "unknown")
    is_lcs_tower = any(model.startswith(m) for m in LCS_TOWER_MODELS)
    raw_hz = get_sysctl_str("hw.cpufrequency_max", "")
    if not raw_hz:
        raw_hz = get_sysctl_str("hw.cpufrequency", "")
    try:
        max_ghz = float(int(raw_hz)) / 1000000000.0 if raw_hz else 2.50
    except Exception:
        max_ghz = 2.50
    if max_ghz < 0.5 or max_ghz > 10.0:
        max_ghz = 2.50
    return {
        "model": model,
        "is_lcs_tower": is_lcs_tower,
        "max_ghz": max_ghz,
        "red_ghz": max_ghz / 2.0,
        "air_base_frac": AIR_FAN_BASE_FRAC if is_lcs_tower else 0.55,
    }


def log(msg):
    ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    line = "%s %s\n" % (ts, msg)
    try:
        sys_f = open("/var/log/ofc_thermal_guard.log", "a")
        sys_f.write(line)
        sys_f.close()
    except Exception:
        pass


def open_pm():
    iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    iokit.IOPMFindPowerManagement.argtypes = [ctypes.c_uint32]
    iokit.IOPMFindPowerManagement.restype = ctypes.c_uint32
    iokit.IOPMSetAggressiveness.argtypes = [ctypes.c_uint32, ctypes.c_ulong, ctypes.c_ulong]
    iokit.IOPMSetAggressiveness.restype = ctypes.c_int32
    fb = iokit.IOPMFindPowerManagement(0)
    return iokit, fb


def open_fan_iokit():
    try:
        iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFNumberCreate.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_void_p]
        cf.CFNumberCreate.restype = ctypes.c_void_p
        cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_void_p]
        cf.CFNumberGetValue.restype = ctypes.c_ubyte
        cf.CFDictionaryCreateMutable.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFDictionaryCreateMutable.restype = ctypes.c_void_p
        cf.CFDictionarySetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFDictionaryGetValue.restype = ctypes.c_void_p
        cf.CFGetTypeID.argtypes = [ctypes.c_void_p]
        cf.CFGetTypeID.restype = ctypes.c_ulong
        cf.CFStringGetTypeID.argtypes = []
        cf.CFStringGetTypeID.restype = ctypes.c_ulong
        cf.CFNumberGetTypeID.argtypes = []
        cf.CFNumberGetTypeID.restype = ctypes.c_ulong
        cf.CFRelease.argtypes = [ctypes.c_void_p]

        iokit.IOServiceMatching.argtypes = [ctypes.c_char_p]
        iokit.IOServiceMatching.restype = ctypes.c_void_p
        iokit.IOServiceGetMatchingServices.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        iokit.IOServiceGetMatchingServices.restype = ctypes.c_int32
        iokit.IOIteratorNext.argtypes = [ctypes.c_uint32]
        iokit.IOIteratorNext.restype = ctypes.c_uint32
        iokit.IORegistryEntryCreateCFProperty.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        iokit.IORegistryEntryCreateCFProperty.restype = ctypes.c_void_p
        iokit.IORegistryEntryCreateCFProperties.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_uint32]
        iokit.IORegistryEntryCreateCFProperties.restype = ctypes.c_int32
        iokit.IORegistryEntrySetCFProperties.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        iokit.IORegistryEntrySetCFProperties.restype = ctypes.c_int32
        iokit.IOObjectRelease.argtypes = [ctypes.c_uint32]
        return iokit, cf
    except Exception:
        return None, None


def _cf_get_int(iokit, cf, svc, key_ref):
    ref = iokit.IORegistryEntryCreateCFProperty(svc, key_ref, None, 0)
    if not ref:
        return None
    v = ctypes.c_int32(0)
    ok = cf.CFNumberGetValue(ref, 3, ctypes.byref(v))  # kCFNumberSInt32Type = 3
    cf.CFRelease(ref)
    return int(v.value) if ok else None


def _cf_get_str(iokit, cf, svc, key_ref):
    ref = iokit.IORegistryEntryCreateCFProperty(svc, key_ref, None, 0)
    if not ref:
        return ""
    buf = ctypes.create_string_buffer(128)
    ok = cf.CFStringGetCString(ref, buf, 128, 0x08000100)  # UTF-8
    cf.CFRelease(ref)
    return buf.value if ok else ""


def set_air_fan_targets(iokit, cf, frac, is_lcs_tower=True):
    """Raise ONLY non-pump air-fan IOHWControl targets to >= frac * max_rpm.
    STRICT SAFETY: ALWAYS skips any node whose location contains PUMP, and skips
    control-id 6, 7 by numeric ID on liquid-cooled tower models (PowerMac11,2,
    PowerMac7,3). Air-cooled iMac G5s (PowerMac8,1/8,2/12,1) keep numeric IDs
    active unless location contains PUMP.
    Returns (applied_count, summary_str).
    """
    if not iokit or not cf:
        return 0, "iokit-unavailable"
    frac = max(0.0, min(1.0, float(frac)))
    k_utf8 = 0x08000100
    k_cid = cf.CFStringCreateWithCString(None, "control-id", k_utf8)
    k_loc = cf.CFStringCreateWithCString(None, "location", k_utf8)
    k_type = cf.CFStringCreateWithCString(None, "type", k_utf8)
    k_tgt = cf.CFStringCreateWithCString(None, "target-value", k_utf8)
    k_min = cf.CFStringCreateWithCString(None, "min-value", k_utf8)
    k_max = cf.CFStringCreateWithCString(None, "max-value", k_utf8)
    k_cur = cf.CFStringCreateWithCString(None, "current-value", k_utf8)
    key_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")
    val_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryValueCallBacks")

    applied = 0
    parts = []
    it = ctypes.c_uint32(0)
    try:
        kr = iokit.IOServiceGetMatchingServices(0, iokit.IOServiceMatching("IOHWControl"), ctypes.byref(it))
        if kr != 0 or not it.value:
            return 0, "match-failed=%d" % kr
        while True:
            svc = iokit.IOIteratorNext(it.value)
            if not svc:
                break
            try:
                cid = _cf_get_int(iokit, cf, svc, k_cid)
                loc = _cf_get_str(iokit, cf, svc, k_loc)
                ctype = _cf_get_str(iokit, cf, svc, k_type)
                # HARD SAFETY GUARD: NEVER touch pumps (always by location; by ID #6/#7 on LCS towers only)
                if "PUMP" in loc.upper() or (is_lcs_tower and cid in PUMP_CONTROL_IDS):
                    continue
                if ctype and ctype != "fan-rpm":
                    continue
                mx = _cf_get_int(iokit, cf, svc, k_max)
                mn = _cf_get_int(iokit, cf, svc, k_min) or 0
                cur = _cf_get_int(iokit, cf, svc, k_cur)
                tgt = _cf_get_int(iokit, cf, svc, k_tgt)
                if not mx or mx <= 0:
                    continue
                want = max(mn, min(mx, int(round(mx * frac))))
                if tgt is None or tgt < want:
                    cval = ctypes.c_int32(want)
                    num = cf.CFNumberCreate(None, 3, ctypes.byref(cval))
                    d = cf.CFDictionaryCreateMutable(None, 0, ctypes.byref(key_cb), ctypes.byref(val_cb))
                    cf.CFDictionarySetValue(d, k_tgt, num)
                    rc_set = iokit.IORegistryEntrySetCFProperties(svc, d)
                    cf.CFRelease(d)
                    cf.CFRelease(num)
                    if rc_set == 0:
                        applied += 1
                parts.append("#%s:%s/%s(tgt=%s)" % (cid, cur, mx, want))
            finally:
                iokit.IOObjectRelease(svc)
    except Exception:
        pass
    finally:
        if it.value:
            iokit.IOObjectRelease(it.value)
        for k in (k_cid, k_loc, k_type, k_tgt, k_min, k_max, k_cur):
            if k:
                cf.CFRelease(k)
    return applied, " ".join(parts)


def set_speed(iokit, fb, val):
    if not fb:
        return -1
    return iokit.IOPMSetAggressiveness(fb, KPM_SET_PROCESSOR_SPEED, val)


def parse_cpu_sensor_temp_c(sensor_type, location, raw_value):
    """Validate and convert a single IOHWSensor reading (16.16 fixed-point) to C.

    Returns float degrees C for valid CPU temperature sensors (0 < C < 130),
    or None otherwise.
    """
    if not sensor_type or not location or raw_value is None:
        return None
    if isinstance(sensor_type, bytes):
        sensor_type = sensor_type.decode("ascii", "replace")
    if isinstance(location, bytes):
        location = location.decode("ascii", "replace")
    if sensor_type.lower() not in ("temp", "temperature"):
        return None
    if "CPU" not in location.upper():
        return None
    try:
        deg = float(int(raw_value)) / 65536.0
    except Exception:
        return None
    if 0.0 < deg < 130.0:
        return deg
    return None


def _cf_dict_get_str(cf, dref, key_ref, str_tid):
    ref = cf.CFDictionaryGetValue(dref, key_ref)
    if not ref:
        return ""
    if cf.CFGetTypeID(ref) != str_tid:
        return ""
    buf = ctypes.create_string_buffer(128)
    ok = cf.CFStringGetCString(ref, buf, 128, 0x08000100)
    return buf.value if ok else ""


def _cf_dict_get_int(cf, dref, key_ref, num_tid):
    ref = cf.CFDictionaryGetValue(dref, key_ref)
    if not ref:
        return None
    if cf.CFGetTypeID(ref) != num_tid:
        return None
    v = ctypes.c_int64(0)
    ok = cf.CFNumberGetValue(ref, 4, ctypes.byref(v))  # kCFNumberSInt64Type = 4
    if ok:
        return int(v.value)
    v32 = ctypes.c_int32(0)
    ok32 = cf.CFNumberGetValue(ref, 3, ctypes.byref(v32))  # kCFNumberSInt32Type = 3
    return int(v32.value) if ok32 else None


def read_max_cpu_c_iokit(iokit, cf):
    """Zero-fork in-process IOHWSensor CPU temp reader via ctypes IOKit + CoreFoundation.

    Uses IOServiceGetMatchingServices("IOHWSensor") and
    IORegistryEntryCreateCFProperties(). Returns (ok, max_temp_c).
    If ok is False, caller should fall back to `/usr/sbin/ioreg`.
    """
    if not iokit or not cf:
        return False, None
    k_utf8 = 0x08000100
    k_type = None
    k_loc = None
    k_val = None
    it = ctypes.c_uint32(0)
    try:
        str_tid = cf.CFStringGetTypeID()
        num_tid = cf.CFNumberGetTypeID()
        k_type = cf.CFStringCreateWithCString(None, b"type", k_utf8)
        k_loc = cf.CFStringCreateWithCString(None, b"location", k_utf8)
        k_val = cf.CFStringCreateWithCString(None, b"current-value", k_utf8)
        match = iokit.IOServiceMatching(b"IOHWSensor")
        if not match or not k_type or not k_loc or not k_val:
            return False, None
        kr = iokit.IOServiceGetMatchingServices(0, match, ctypes.byref(it))
        if kr != 0 or not it.value:
            return False, None
        mx = None
        while True:
            svc = iokit.IOIteratorNext(it.value)
            if not svc:
                break
            props = ctypes.c_void_p(None)
            try:
                pk = iokit.IORegistryEntryCreateCFProperties(svc, ctypes.byref(props), None, 0)
                if pk == 0 and props.value:
                    stype = _cf_dict_get_str(cf, props, k_type, str_tid)
                    loc = _cf_dict_get_str(cf, props, k_loc, str_tid)
                    raw_val = _cf_dict_get_int(cf, props, k_val, num_tid)
                    deg = parse_cpu_sensor_temp_c(stype, loc, raw_val)
                    if deg is not None and (mx is None or deg > mx):
                        mx = deg
            finally:
                if props.value:
                    cf.CFRelease(props)
                iokit.IOObjectRelease(svc)
        return True, mx
    except Exception:
        return False, None
    finally:
        if it.value:
            iokit.IOObjectRelease(it.value)
        for k in (k_type, k_loc, k_val):
            if k:
                cf.CFRelease(k)


def _read_max_cpu_c_ioreg_fallback():
    try:
        proc = subprocess.Popen(
            ["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IOHWSensor"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, _ = proc.communicate()
    except Exception:
        return None
    if isinstance(out, bytes):
        out = out.decode("latin1", "replace")
    return parse_max_cpu_c_from_ioreg(out)


def parse_max_cpu_c_from_ioreg(out):
    """Parse max CPU temperature (C) from `ioreg -lw0 -r -c IOHWSensor` output.

    Splits strictly per `+-o IOHWSensor` block because OS X emits
    `"current-value"` BEFORE `"location"` and `"type"` inside each block.
    Only accepts `"type" = "temp"` sensors whose location mentions CPU.
    """
    mx = None
    for blk in out.split("+-o IOHWSensor"):
        if not blk.strip():
            continue
        m_type = re.search(r'"type"\s*=\s*"([^"]+)"', blk)
        m_loc = re.search(r'"location"\s*=\s*"([^"]+)"', blk)
        m_val = re.search(r'"current-value"\s*=\s*(-?\d+)', blk)
        if not m_type or not m_loc or not m_val:
            continue
        deg = parse_cpu_sensor_temp_c(m_type.group(1), m_loc.group(1), m_val.group(1))
        if deg is not None and (mx is None or deg > mx):
            mx = deg
    return mx


def read_max_cpu_c(iokit=None, cf=None):
    """Read max CPU temperature (C) via zero-fork ctypes IOKit first.

    Falls back to `/usr/sbin/ioreg` ONLY if ctypes/IOKit fails.
    """
    if iokit is not None and cf is not None:
        ok, val = read_max_cpu_c_iokit(iokit, cf)
        if ok:
            return val
    return _read_max_cpu_c_ioreg_fallback()


def _run_cmd_bounded(argv, timeout_sec=3.0):
    """Run subprocess with bounded wait (Python 2.6 compatible)."""
    try:
        proc = subprocess.Popen(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except Exception:
        return -1
    deadline = time.time() + float(timeout_sec)
    while proc.poll() is None and time.time() < deadline:
        time.sleep(0.1)
    if proc.poll() is None:
        try:
            os.kill(proc.pid, signal.SIGTERM)
        except Exception:
            pass
        time.sleep(0.15)
        if proc.poll() is None:
            try:
                os.kill(proc.pid, signal.SIGKILL)
            except Exception:
                pass
        return -2
    return proc.returncode


def scrub_poisoned_nvram(keys=POISONED_NVRAM_KEYS, run_fn=_run_cmd_bounded):
    """Best-effort delete poisoned NVRAM keys that break warm reset / BootROM RAM init."""
    scrubbed = []
    if not os.path.exists("/usr/sbin/nvram") and run_fn is _run_cmd_bounded:
        return scrubbed
    for k in keys:
        rc = run_fn(["/usr/sbin/nvram", "-d", k], 2.0)
        if rc == 0:
            scrubbed.append(k)
    return scrubbed


def unmount_ofc_ram_best_effort(mount_path=RAMDISK_MOUNT, run_fn=_run_cmd_bounded):
    """Best-effort clean unmount of idle ofc_ram RAM disk so OS X shutdown never stalls."""
    try:
        if run_fn is _run_cmd_bounded and not os.path.ismount(mount_path):
            return "absent"
    except Exception:
        pass
    rc = run_fn(["/usr/sbin/diskutil", "unmount", mount_path], 3.0)
    return "ok" if rc == 0 else ("rc=%d" % rc)


def run_shutdown_cooldown(
    iokit,
    fb,
    fan_iokit,
    fan_cf,
    is_lcs,
    red_lbl,
    safe_c=SHUTDOWN_SAFE_C,
    max_wait_sec=SHUTDOWN_COOL_MAX_SEC,
    poll_sec=SHUTDOWN_POLL_SEC,
    read_temp_fn=read_max_cpu_c,
    set_speed_fn=set_speed,
    set_fans_fn=set_air_fan_targets,
    sleep_fn=time.sleep,
    nvram_scrub_fn=scrub_poisoned_nvram,
    unmount_ram_fn=unmount_ofc_ram_best_effort,
):
    """Cool CPU A to <= safe_c at 1.25 GHz before AppleSMU asserts warm reset.

    Called from SIGTERM handler when the user clicks Apple Menu -> Restart.
    Strictly leaves LCS pumps (#6/#7) untouched.
    """
    rc_spd = set_speed_fn(iokit, fb, VAL_REDUCED)
    n_app, _fsum = set_fans_fn(fan_iokit, fan_cf, 1.0, is_lcs_tower=is_lcs)
    scrubbed = nvram_scrub_fn()
    um_stat = unmount_ram_fn()
    t_start = time.time()
    last_reassert = t_start
    streak = 0
    last_temp = None
    while (time.time() - t_start) < max_wait_sec:
        last_temp = read_temp_fn(fan_iokit, fan_cf)
        if last_temp is not None and last_temp <= safe_c:
            streak += 1
            if streak >= 2:
                break
        else:
            streak = 0
        now = time.time()
        if (now - last_reassert) >= 2.0:
            set_speed_fn(iokit, fb, VAL_REDUCED)
            set_fans_fn(fan_iokit, fan_cf, 1.0, is_lcs_tower=is_lcs)
            last_reassert = now
        sleep_fn(poll_sec)
    elapsed = time.time() - t_start
    log(
        "SIGTERM shutdown cool-down done (v%s, %s rc=%s, fans_applied=%s, final_temp=%s, safe=%.1fC, streak=%d, elapsed=%.1fs, nvram_scrub=%s, ofc_ram=%s)"
        % (VERSION, red_lbl, str(rc_spd), str(n_app), str(last_temp), safe_c, streak, elapsed, str(scrubbed), str(um_stat))
    )
    return {
        "final_temp": last_temp,
        "streak": streak,
        "elapsed": elapsed,
        "scrubbed": scrubbed,
        "um_stat": um_stat,
    }


def main():
    hw = get_hw_profile()
    am = load_aftermarket_conf()
    high_c = am["high_c"]
    panic_c = am["panic_c"]
    low_c = am["low_c"]
    is_lcs = hw["is_lcs_tower"]
    max_lbl = "%.2fGHz" % hw["max_ghz"]
    red_lbl = "%.2fGHz" % hw["red_ghz"]
    iokit, fb = open_pm()
    fan_iokit, fan_cf = open_fan_iokit()
    stop_flag = [False]
    stop_sig = [0]

    def _on_stop_signal(signum, _frame):
        stop_flag[0] = True
        stop_sig[0] = signum

    try:
        signal.signal(signal.SIGTERM, _on_stop_signal)
        signal.signal(signal.SIGINT, _on_stop_signal)
    except Exception:
        pass
    reduced = False
    reduced_since = 0.0
    high_streak = 0
    last_assert = 0.0
    last_fan_assert = 0.0
    last_fan_log = 0.0
    last_fan_frac = -1.0
    t0 = read_max_cpu_c(fan_iokit, fan_cf)
    lock_init = any(os.path.exists(lp) for lp in LOCK_FILES)
    if (not lock_init) and (t0 is not None) and (t0 < low_c):
        set_speed(iokit, fb, VAL_NORMAL)
        log("STARTUP restore %s DPS (v%s, model=%s, temp=%.2fC < %.1fC, aftermarket=%s)" % (max_lbl, VERSION, hw["model"], t0, low_c, str(am["aftermarket_loop"])))
    else:
        # Fail-safe: stay/drop to reduced speed until a valid sensor confirms cool!
        rc0 = set_speed(iokit, fb, VAL_REDUCED)
        reduced = True
        reduced_since = time.time()
        last_assert = reduced_since
        log("STARTUP hold %s fail-safe (v%s, model=%s, lock=%s, temp=%s, rc=%d, aftermarket=%s)" % (red_lbl, VERSION, hw["model"], str(lock_init), str(t0), rc0, str(am["aftermarket_loop"])))
    init_frac = 1.0 if (t0 is None or t0 >= AIR_FAN_BOOST_C) else hw["air_base_frac"]
    n_app, fsum = set_air_fan_targets(fan_iokit, fan_cf, init_frac, is_lcs_tower=is_lcs)
    last_fan_assert = time.time()
    last_fan_log = last_fan_assert
    last_fan_frac = init_frac
    pump_note = "pumps #6/#7+PUMP untouched" if is_lcs else "air-cooled (PUMP loc guarded)"
    if am["aftermarket_loop"]:
        pump_note += ", aftermarket CPU-only (NB/SB monitoring preserved)"
    log("AIR_FANS init model=%s frac=%.2f applied=%d (%s): %s" % (hw["model"], init_frac, n_app, pump_note, fsum))
    reader_mode = "ctypes-iokit" if (fan_iokit and fan_cf) else "ioreg-fallback"
    log(
        "OFC adaptive thermal guard v%s started (reader=%s model=%s max=%s red=%s high=%.1fC debounce=%d panic=%.1fC low=%.1fC hold=%.1fs poll=%.1fs fan_boost=%.1fC fan_rel=%.1fC aftermarket=%s)"
        % (VERSION, reader_mode, hw["model"], max_lbl, red_lbl, high_c, HIGH_DEBOUNCE_SAMPLES, panic_c, low_c, MIN_REDUCED_HOLD_SEC, POLL_SEC, AIR_FAN_BOOST_C, AIR_FAN_RELEASE_C, str(am["aftermarket_loop"]))
    )
    while not stop_flag[0]:
        try:
            lock_on = any(os.path.exists(p) for p in LOCK_FILES)
            temp_c = read_max_cpu_c(fan_iokit, fan_cf)
            now = time.time()
            # Hysteresis on air-fan target boost avoids 74C <-> 73.9C log/target chatter
            base_frac = hw["air_base_frac"]
            if lock_on or reduced or temp_c is None or temp_c >= AIR_FAN_BOOST_C:
                want_fan_frac = 1.0
            elif temp_c <= AIR_FAN_RELEASE_C:
                want_fan_frac = base_frac
            else:
                want_fan_frac = last_fan_frac if last_fan_frac > 0.0 else base_frac
            if want_fan_frac != last_fan_frac or (now - last_fan_assert) >= AIR_FAN_ASSERT_SEC:
                n_app, fsum = set_air_fan_targets(fan_iokit, fan_cf, want_fan_frac, is_lcs_tower=is_lcs)
                if want_fan_frac != last_fan_frac or (n_app > 0 and (now - last_fan_log) >= AIR_FAN_LOG_SEC):
                    log("AIR_FANS frac=%.2f applied=%d: %s" % (want_fan_frac, n_app, fsum))
                    last_fan_log = now
                last_fan_frac = want_fan_frac
                last_fan_assert = now

            if lock_on:
                high_streak = 0
                if (not reduced) or (now - last_assert >= 30.0):
                    rc = set_speed(iokit, fb, VAL_REDUCED)
                    if not reduced:
                        reduced_since = now
                        log("LOCK %s ON (rc=%d, max_cpu=%s)" % (red_lbl, rc, str(temp_c)))
                    reduced = True
                    last_assert = now
            elif temp_c is None:
                # Fail-safe: any missing/failed sensor reading MUST drop to 1.25 GHz
                high_streak = 0
                if (not reduced) or (now - last_assert >= 30.0):
                    rc = set_speed(iokit, fb, VAL_REDUCED)
                    if not reduced:
                        reduced_since = now
                        log("SENSOR UNAVAILABLE (temp=None) -> fail-safe %s (rc=%d)" % (red_lbl, rc))
                    reduced = True
                    last_assert = now
            elif temp_c is not None:
                if not reduced:
                    if temp_c >= panic_c:
                        rc = set_speed(iokit, fb, VAL_REDUCED)
                        log("CPU PANIC %.2fC >= %.1fC -> immediate %s (rc=%d, hold>=%.0fs)" % (temp_c, panic_c, red_lbl, rc, MIN_REDUCED_HOLD_SEC))
                        reduced = True
                        reduced_since = now
                        high_streak = 0
                        last_assert = now
                    elif temp_c >= high_c:
                        high_streak += 1
                        if high_streak >= HIGH_DEBOUNCE_SAMPLES:
                            rc = set_speed(iokit, fb, VAL_REDUCED)
                            log(
                                "CPU high %.2fC >= %.1fC (%d/%d) -> %s (rc=%d, hold>=%.0fs)"
                                % (temp_c, high_c, high_streak, HIGH_DEBOUNCE_SAMPLES, red_lbl, rc, MIN_REDUCED_HOLD_SEC)
                            )
                            reduced = True
                            reduced_since = now
                            high_streak = 0
                            last_assert = now
                    else:
                        high_streak = 0
                else:
                    high_streak = 0
                    held = now - reduced_since
                    if temp_c <= low_c and held >= MIN_REDUCED_HOLD_SEC:
                        rc = set_speed(iokit, fb, VAL_NORMAL)
                        log("CPU cooled %.2fC <= %.1fC (held=%.1fs) -> %s DPS (rc=%d)" % (temp_c, low_c, held, max_lbl, rc))
                        reduced = False
                        last_assert = now
        except Exception:
            pass
        if stop_flag[0]:
            break
        time.sleep(POLL_SEC)
    if stop_flag[0]:
        if stop_sig[0] == signal.SIGTERM:
            try:
                run_shutdown_cooldown(iokit, fb, fan_iokit, fan_cf, is_lcs, red_lbl)
            except Exception:
                set_speed(iokit, fb, VAL_REDUCED)
        else:
            log("SIGINT exit (v%s)" % VERSION)
        sys.exit(0)


if __name__ == "__main__":
    main()
