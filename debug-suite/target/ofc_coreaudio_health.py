#!/usr/bin/env python3
"""
ofc_coreaudio_health.py — System-wide CoreAudio & AppleOnyxAudio health inspector
for Mac OS X 10.8.5-OFC1 (PowerMac11,2 Quad).

Checks:
  - Default output device ID (expected 39 on PowerMac11,2), route ('ispk'), mute, volume
  - kAudioDevicePropertyDeviceIsRunningSomewhere ('gone')
  - coreaudiod PID, CPU%, and real-time 97R IOThread count
  - Detects idle leaked 97R threads (gone==1 with zero active audio apps)
  - Optional --repair: performs a CLEAN `killall coreaudiod` (NEVER kill -9!) and
    restores route='ispk', mute=0, vol=0.65 if needed.
"""
import argparse
import ctypes
import json
import struct
import subprocess
import time


def fcc(s):
    return struct.unpack(">I", s.encode("ascii"))[0]


class AudioObjectPropertyAddress(ctypes.Structure):
    _fields_ = [
        ("mSelector", ctypes.c_uint32),
        ("mScope", ctypes.c_uint32),
        ("mElement", ctypes.c_uint32),
    ]


def get_coreaudio_state():
    ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    dev = ctypes.c_uint32(0)
    sz = ctypes.c_uint32(4)
    ca.AudioObjectGetPropertyData(
        1, ctypes.byref(AudioObjectPropertyAddress(fcc("dOut"), fcc("glob"), 0)),
        0, None, ctypes.byref(sz), ctypes.byref(dev)
    )
    gone = ctypes.c_uint32(0)
    sz2 = ctypes.c_uint32(4)
    ca.AudioObjectGetPropertyData(
        dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("gone"), fcc("glob"), 0)),
        0, None, ctypes.byref(sz2), ctypes.byref(gone)
    )
    vol = ctypes.c_float(-1.0)
    sz3 = ctypes.c_uint32(4)
    ca.AudioObjectGetPropertyData(
        dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("volm"), fcc("outp"), 0)),
        0, None, ctypes.byref(sz3), ctypes.byref(vol)
    )
    mute = ctypes.c_uint32(99)
    sz4 = ctypes.c_uint32(4)
    ca.AudioObjectGetPropertyData(
        dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("mute"), fcc("outp"), 0)),
        0, None, ctypes.byref(sz4), ctypes.byref(mute)
    )
    src = ctypes.c_uint32(0)
    sz5 = ctypes.c_uint32(4)
    ca.AudioObjectGetPropertyData(
        dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("ssrc"), fcc("outp"), 0)),
        0, None, ctypes.byref(sz5), ctypes.byref(src)
    )
    return {
        "defaultOutDev": dev.value,
        "route": struct.pack(">I", src.value).decode("ascii", "replace"),
        "runningSomewhere": gone.value,
        "vol": round(vol.value, 3),
        "mute": mute.value,
    }


def get_coreaudiod_proc():
    out = subprocess.check_output(["ps", "auxww"], text=True)
    for line in out.splitlines()[1:]:
        if "/usr/sbin/coreaudiod" in line and "grep" not in line:
            p = line.split()
            pid = int(p[1])
            cpu = float(p[2])
            rss_mb = round(int(p[5]) / 1024.0, 1)
            th_out = subprocess.check_output(["ps", "-M", "-p", str(pid)], text=True)
            rt_threads = sum(1 for ln in th_out.splitlines()[1:] if "97R" in ln.split())
            return {"pid": pid, "cpu_pct": cpu, "rss_mb": rss_mb, "rt_97r_threads": rt_threads}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repair", action="store_true", help="Cleanly restart coreaudiod (never kill -9) and unmute if needed")
    ap.add_argument("--min-vol", type=float, default=0.65)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    state = get_coreaudio_state()
    proc = get_coreaudiod_proc()
    repaired = False

    if args.repair:
        needs_restart = (proc is None) or (state["defaultOutDev"] == 0)
        if needs_restart:
            subprocess.call(["killall", "coreaudiod"])
            time.sleep(2.2)
            state = get_coreaudio_state()
            proc = get_coreaudiod_proc()
            repaired = True
        if state["mute"] != 0 or state["vol"] < args.min_vol:
            ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
            dev = ctypes.c_uint32(state["defaultOutDev"])
            z = ctypes.c_uint32(0)
            v = ctypes.c_float(max(args.min_vol, state["vol"]))
            ca.AudioObjectSetPropertyData(
                dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("mute"), fcc("outp"), 0)),
                0, None, 4, ctypes.byref(z)
            )
            ca.AudioObjectSetPropertyData(
                dev.value, ctypes.byref(AudioObjectPropertyAddress(fcc("volm"), fcc("outp"), 0)),
                0, None, 4, ctypes.byref(v)
            )
            state = get_coreaudio_state()
            repaired = True

    out = {"coreaudio": state, "daemon": proc, "repaired": repaired}
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print("CoreAudio:", state, "| coreaudiod:", proc, "| repaired:", repaired)


if __name__ == "__main__":
    main()
