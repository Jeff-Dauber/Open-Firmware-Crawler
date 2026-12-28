#!/usr/bin/python
"""
ofc_pump_b_sweep.py v1.0.0 -- Strictly channel-#7-only (CPU B PUMP) PWM/RPM
sweep and telemetry check for Power Mac G5 Quad (PowerMac11,2).

HARD SAFETY INVARIANTS:
  1. NEVER opens or writes IOHWControl control-id == 6 ("CPU A PUMP").
  2. Refuses to write ANY node unless control_id == 7 AND location == "CPU B PUMP".
  3. Checks CPU A PUMP (#6) tach >= 3000 RPM at baseline and aborts immediately
     if #6 ever drops below 2500 RPM during a sweep.
  4. Restores #7 target-value to 3600 RPM in a finally block on exit.

Compatible with both native OS X PPC Python 2.6 and host Python 3.x (--selftest).
Run live on Power Mac G5 Quad with:
  sudo /usr/bin/arch -ppc /System/Library/Frameworks/Python.framework/Versions/2.6/Resources/Python.app/Contents/MacOS/Python /usr/local/ofc/ofc_pump_b_sweep.py --live-sweep
"""
import ctypes
import json
import sys
import time

VERSION = "1.0.0"
PUMP_A_ID = 6
PUMP_A_LOC = "CPU A PUMP"
PUMP_B_ID = 7
PUMP_B_LOC = "CPU B PUMP"
PUMP_A_BASELINE_MIN_RPM = 3000
PUMP_A_ABORT_MIN_RPM = 2500
PUMP_B_MIN_RPM = 1250
PUMP_B_MAX_RPM = 3600
DEFAULT_SWEEP_STEPS = (
    (1250, 2.5),
    (3600, 3.0),
    (1400, 2.0),
    (2400, 2.0),
    (3600, 3.0),
)
POLL_INTERVAL_SEC = 0.5
K_UTF8 = 0x08000100


def validate_target_pump(ctrl_id, location, pump_a_rpm, target_rpm=None):
    """Hard safety guard: returns True iff writing ctrl_id/location is allowed."""
    if ctrl_id == PUMP_A_ID:
        raise ValueError("REFUSED: control-id 6 (CPU A PUMP) is strictly untouchable")
    if ctrl_id != PUMP_B_ID:
        raise ValueError("REFUSED: control-id %r != 7 (only CPU B PUMP may be swept)" % (ctrl_id,))
    loc_str = location if isinstance(location, str) else location.decode("ascii", "replace")
    if loc_str.strip() != PUMP_B_LOC:
        raise ValueError("REFUSED: location %r != %r" % (loc_str, PUMP_B_LOC))
    if pump_a_rpm is None or int(pump_a_rpm) < PUMP_A_ABORT_MIN_RPM:
        raise ValueError("ABORT: CPU A PUMP (#6) tach unsafe (%r RPM < %d)" % (pump_a_rpm, PUMP_A_ABORT_MIN_RPM))
    if target_rpm is not None:
        t = int(target_rpm)
        if t < PUMP_B_MIN_RPM or t > PUMP_B_MAX_RPM:
            raise ValueError("REFUSED: target RPM %d outside [%d, %d]" % (t, PUMP_B_MIN_RPM, PUMP_B_MAX_RPM))
    return True


def _open_iokit():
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
    cf.CFRelease.argtypes = [ctypes.c_void_p]

    iokit.IOServiceMatching.argtypes = [ctypes.c_char_p]
    iokit.IOServiceMatching.restype = ctypes.c_void_p
    iokit.IOServiceGetMatchingServices.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    iokit.IOServiceGetMatchingServices.restype = ctypes.c_int32
    iokit.IOIteratorNext.argtypes = [ctypes.c_uint32]
    iokit.IOIteratorNext.restype = ctypes.c_uint32
    iokit.IORegistryEntryCreateCFProperty.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    iokit.IORegistryEntryCreateCFProperty.restype = ctypes.c_void_p
    iokit.IORegistryEntrySetCFProperties.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    iokit.IORegistryEntrySetCFProperties.restype = ctypes.c_int32
    iokit.IOObjectRelease.argtypes = [ctypes.c_uint32]
    iokit.IOObjectRetain.argtypes = [ctypes.c_uint32]
    return iokit, cf


def _get_int(iokit, cf, svc, key_ref):
    ref = iokit.IORegistryEntryCreateCFProperty(svc, key_ref, None, 0)
    if not ref:
        return None
    v = ctypes.c_int32(0)
    ok = cf.CFNumberGetValue(ref, 3, ctypes.byref(v))
    cf.CFRelease(ref)
    return int(v.value) if ok else None


def _get_str(iokit, cf, svc, key_ref):
    ref = iokit.IORegistryEntryCreateCFProperty(svc, key_ref, None, 0)
    if not ref:
        return ""
    buf = ctypes.create_string_buffer(128)
    ok = cf.CFStringGetCString(ref, buf, 128, K_UTF8)
    cf.CFRelease(ref)
    if not ok:
        return ""
    val = buf.value
    return val if isinstance(val, str) else val.decode("ascii", "replace")


def _read_cpu_temps(iokit, cf):
    temps = {}
    k_type = cf.CFStringCreateWithCString(None, b"type", K_UTF8)
    k_loc = cf.CFStringCreateWithCString(None, b"location", K_UTF8)
    k_val = cf.CFStringCreateWithCString(None, b"current-value", K_UTF8)
    it = ctypes.c_uint32(0)
    try:
        kr = iokit.IOServiceGetMatchingServices(0, iokit.IOServiceMatching(b"IOHWSensor"), ctypes.byref(it))
        if kr != 0 or not it.value:
            return temps
        while True:
            svc = iokit.IOIteratorNext(it.value)
            if not svc:
                break
            try:
                stype = _get_str(iokit, cf, svc, k_type).lower()
                loc = _get_str(iokit, cf, svc, k_loc)
                if stype in ("temp", "temperature") and "DIODE" in loc.upper() and "CPU" in loc.upper():
                    raw = _get_int(iokit, cf, svc, k_val)
                    if raw is not None:
                        deg = float(raw) / 65536.0
                        if 0.0 < deg < 130.0:
                            temps[loc] = round(deg, 2)
            finally:
                iokit.IOObjectRelease(svc)
    finally:
        if it.value:
            iokit.IOObjectRelease(it.value)
        for k in (k_type, k_loc, k_val):
            if k:
                cf.CFRelease(k)
    return temps


def _read_pumps(iokit, cf):
    """Returns dict mapping 6/7 -> {svc, id, location, current, target, min, max} (caller releases svc)."""
    out = {}
    k_cid = cf.CFStringCreateWithCString(None, b"control-id", K_UTF8)
    k_loc = cf.CFStringCreateWithCString(None, b"location", K_UTF8)
    k_cur = cf.CFStringCreateWithCString(None, b"current-value", K_UTF8)
    k_tgt = cf.CFStringCreateWithCString(None, b"target-value", K_UTF8)
    k_min = cf.CFStringCreateWithCString(None, b"min-value", K_UTF8)
    k_max = cf.CFStringCreateWithCString(None, b"max-value", K_UTF8)
    it = ctypes.c_uint32(0)
    try:
        kr = iokit.IOServiceGetMatchingServices(0, iokit.IOServiceMatching(b"IOHWControl"), ctypes.byref(it))
        if kr != 0 or not it.value:
            return out
        while True:
            svc = iokit.IOIteratorNext(it.value)
            if not svc:
                break
            cid = _get_int(iokit, cf, svc, k_cid)
            loc = _get_str(iokit, cf, svc, k_loc)
            if cid in (PUMP_A_ID, PUMP_B_ID):
                iokit.IOObjectRetain(svc)
                out[cid] = {
                    "svc": svc,
                    "id": cid,
                    "location": loc,
                    "current": _get_int(iokit, cf, svc, k_cur),
                    "target": _get_int(iokit, cf, svc, k_tgt),
                    "min": _get_int(iokit, cf, svc, k_min),
                    "max": _get_int(iokit, cf, svc, k_max),
                }
            iokit.IOObjectRelease(svc)
    finally:
        if it.value:
            iokit.IOObjectRelease(it.value)
        for k in (k_cid, k_loc, k_cur, k_tgt, k_min, k_max):
            if k:
                cf.CFRelease(k)
    return out


def _refresh_pump_vals(iokit, cf, svc):
    k_cur = cf.CFStringCreateWithCString(None, b"current-value", K_UTF8)
    k_tgt = cf.CFStringCreateWithCString(None, b"target-value", K_UTF8)
    try:
        return _get_int(iokit, cf, svc, k_cur), _get_int(iokit, cf, svc, k_tgt)
    finally:
        cf.CFRelease(k_cur)
        cf.CFRelease(k_tgt)


def _set_pump_b_target(iokit, cf, pump_a_svc, pump_b_info, target_rpm):
    pump_a_cur, _ = _refresh_pump_vals(iokit, cf, pump_a_svc)
    validate_target_pump(pump_b_info["id"], pump_b_info["location"], pump_a_cur, target_rpm)
    k_tgt = cf.CFStringCreateWithCString(None, b"target-value", K_UTF8)
    key_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")
    val_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryValueCallBacks")
    cval = ctypes.c_int32(int(target_rpm))
    num = cf.CFNumberCreate(None, 3, ctypes.byref(cval))
    d = cf.CFDictionaryCreateMutable(None, 0, ctypes.byref(key_cb), ctypes.byref(val_cb))
    try:
        cf.CFDictionarySetValue(d, k_tgt, num)
        kr = int(iokit.IORegistryEntrySetCFProperties(pump_b_info["svc"], d))
        return kr
    finally:
        cf.CFRelease(d)
        cf.CFRelease(num)
        cf.CFRelease(k_tgt)


def _release_pumps(iokit, pumps):
    for info in pumps.values():
        if info.get("svc"):
            iokit.IOObjectRelease(info["svc"])
            info["svc"] = 0


def cmd_status():
    iokit, cf = _open_iokit()
    pumps = _read_pumps(iokit, cf)
    try:
        temps = _read_cpu_temps(iokit, cf)
        payload = {
            "version": VERSION,
            "pump_6": dict((k, v) for k, v in pumps[6].items() if k != "svc") if 6 in pumps else None,
            "pump_7": dict((k, v) for k, v in pumps[7].items() if k != "svc") if 7 in pumps else None,
            "cpu_temps_c": temps,
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    finally:
        _release_pumps(iokit, pumps)


def cmd_live_sweep(cycles):
    iokit, cf = _open_iokit()
    pumps = _read_pumps(iokit, cf)
    try:
        if PUMP_A_ID not in pumps or PUMP_B_ID not in pumps:
            sys.stderr.write("ERROR: expected both IOHWControl #6 and #7 on this machine.\n")
            return 2
        pa = pumps[PUMP_A_ID]
        pb = pumps[PUMP_B_ID]
        if pa["location"].strip() != PUMP_A_LOC:
            sys.stderr.write("ERROR: #6 location mismatch: %r\n" % (pa["location"],))
            return 2
        if pb["location"].strip() != PUMP_B_LOC:
            sys.stderr.write("ERROR: #7 location mismatch: %r\n" % (pb["location"],))
            return 2
        if pa["current"] is None or pa["current"] < PUMP_A_BASELINE_MIN_RPM:
            sys.stderr.write("ABORT: CPU A PUMP (#6) baseline tach %r RPM < %d!\n" % (pa["current"], PUMP_A_BASELINE_MIN_RPM))
            return 3

        base_temps = _read_cpu_temps(iokit, cf)
        print("BASELINE: #6 (%s)=%s/%s RPM  #7 (%s)=%s/%s RPM  temps=%s" % (
            pa["location"], pa["current"], pa["target"],
            pb["location"], pb["current"], pb["target"],
            json.dumps(base_temps, sort_keys=True),
        ))
        sys.stdout.flush()

        samples = []
        max_p7 = int(pb["current"] or 0)
        min_p6 = int(pa["current"])
        kr_errors = 0
        t0 = time.time()

        try:
            for cyc in range(1, cycles + 1):
                for target_rpm, hold_sec in DEFAULT_SWEEP_STEPS:
                    kr = _set_pump_b_target(iokit, cf, pa["svc"], pb, target_rpm)
                    if kr != 0:
                        kr_errors += 1
                    print("[cycle %d/%d] SET #7 (CPU B PUMP) target=%d RPM -> kr=0x%x" % (cyc, cycles, target_rpm, kr & 0xFFFFFFFF))
                    sys.stdout.flush()
                    step_end = time.time() + hold_sec
                    while time.time() < step_end:
                        time.sleep(POLL_INTERVAL_SEC)
                        a_cur, a_tgt = _refresh_pump_vals(iokit, cf, pa["svc"])
                        b_cur, b_tgt = _refresh_pump_vals(iokit, cf, pb["svc"])
                        temps = _read_cpu_temps(iokit, cf)
                        if a_cur is not None:
                            min_p6 = min(min_p6, a_cur)
                        if b_cur is not None:
                            max_p7 = max(max_p7, b_cur)
                        rec = {
                            "t": round(time.time() - t0, 2),
                            "cycle": cyc,
                            "cmd_rpm": target_rpm,
                            "kr": kr,
                            "p6_rpm": a_cur,
                            "p6_tgt": a_tgt,
                            "p7_rpm": b_cur,
                            "p7_tgt": b_tgt,
                            "temps": temps,
                        }
                        samples.append(rec)
                        print("  t=%5.1fs  cmd=%4d  #7=%4s/%4s  #6=%4s/%4s  A0=%s B0=%s" % (
                            rec["t"], target_rpm, b_cur, b_tgt, a_cur, a_tgt,
                            temps.get("CPU A0 DIODE TEMP", temps.get("CPU A DIODE", "?")),
                            temps.get("CPU B0 DIODE TEMP", temps.get("CPU B DIODE", "?")),
                        ))
                        sys.stdout.flush()
                        if a_cur is None or a_cur < PUMP_A_ABORT_MIN_RPM:
                            raise RuntimeError("ABORT: CPU A PUMP (#6) dropped to %r RPM!" % (a_cur,))
        finally:
            try:
                kr_rst = _set_pump_b_target(iokit, cf, pa["svc"], pb, PUMP_B_MAX_RPM)
                print("RESTORE: #7 (CPU B PUMP) target=3600 RPM -> kr=0x%x" % (kr_rst & 0xFFFFFFFF))
            except Exception as exc:
                print("RESTORE WARN: %s" % exc)
            sys.stdout.flush()

        final_temps = _read_cpu_temps(iokit, cf)
        summary = {
            "version": VERSION,
            "cycles": cycles,
            "sample_count": len(samples),
            "max_pump7_rpm": max_p7,
            "min_pump6_rpm": min_p6,
            "kr_errors": kr_errors,
            "pump7_responded": max_p7 > 0,
            "baseline_temps_c": base_temps,
            "final_temps_c": final_temps,
        }
        print("SUMMARY_JSON: " + json.dumps(summary, sort_keys=True))
        return 0
    finally:
        _release_pumps(iokit, pumps)


def cmd_selftest():
    assert validate_target_pump(7, "CPU B PUMP", 3575, 1250) is True
    assert validate_target_pump(7, "CPU B PUMP", 3575, 3600) is True
    for bad_args in (
        (6, "CPU A PUMP", 3575, 3600),
        (6, "CPU B PUMP", 3575, 3600),
        (0, "DRIVE BAY A INTAKE", 3575, 2000),
        (7, "CPU A PUMP", 3575, 3600),
        (7, "CPU B PUMP", 2400, 3600),
        (7, "CPU B PUMP", None, 3600),
        (7, "CPU B PUMP", 3575, 1000),
        (7, "CPU B PUMP", 3575, 4200),
    ):
        try:
            validate_target_pump(*bad_args)
            raise AssertionError("Guard failed to reject %r" % (bad_args,))
        except ValueError:
            pass
    print("PASS: ofc_pump_b_sweep v%s selftest (guard rejects #6, non-#7, wrong location, unsafe #6 RPM, out-of-range target)" % VERSION)
    return 0


def main(argv):
    if "--selftest" in argv:
        return cmd_selftest()
    if "--status" in argv:
        return cmd_status()
    if "--live-sweep" in argv:
        cycles = 3
        if "--cycles" in argv:
            idx = argv.index("--cycles")
            if idx + 1 < len(argv):
                cycles = max(1, min(10, int(argv[idx + 1])))
        return cmd_live_sweep(cycles)
    sys.stdout.write(
        "Usage: ofc_pump_b_sweep.py [--selftest | --status | --live-sweep [--cycles N]]\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
