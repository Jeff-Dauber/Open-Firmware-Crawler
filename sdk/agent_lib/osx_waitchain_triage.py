#!/usr/bin/env python3
"""Offline OS X [OFC_LAG]/thermal/sample waitchain triage & Py2.6 PPC32 Mach watcher.

Promoted and unified from archived Mach waitchain analyzer and live Mach watcher.
Pure Python 3 stdlib on host; emits Python 2.6.1-safe PPC32 target probe script.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

REMOTE_MACH_WATCHER_PY26 = r'''#!/usr/bin/env python
# OFC Live PPC32 Mach Task/Thread Watcher (Python 2.6.1 compatible, zero UI hold)
import ctypes, json, subprocess, time

KERN_SUCCESS = 0
TASK_EVENTS_INFO = 2
TASK_EVENTS_INFO_COUNT = 8
THREAD_BASIC_INFO = 3
THREAD_BASIC_INFO_COUNT = 10
PPC_THREAD_STATE = 1
PPC_THREAD_STATE_COUNT = 40

class TaskEventsInfo(ctypes.Structure):
    _fields_ = [("faults", ctypes.c_uint32), ("pageins", ctypes.c_uint32),
                ("cow_faults", ctypes.c_uint32), ("messages_sent", ctypes.c_uint32),
                ("messages_received", ctypes.c_uint32), ("syscalls_mach", ctypes.c_uint32),
                ("syscalls_unix", ctypes.c_uint32), ("csw", ctypes.c_uint32)]

class TimeValue(ctypes.Structure):
    _fields_ = [("seconds", ctypes.c_int32), ("microseconds", ctypes.c_int32)]

class ThreadBasicInfo(ctypes.Structure):
    _fields_ = [("user_time", TimeValue), ("system_time", TimeValue),
                ("cpu_usage", ctypes.c_int32), ("policy", ctypes.c_int32),
                ("run_state", ctypes.c_int32), ("flags", ctypes.c_int32),
                ("suspend_count", ctypes.c_int32), ("sleep_time", ctypes.c_int32)]

class PPCThreadState(ctypes.Structure):
    _fields_ = [("srr0", ctypes.c_uint32), ("srr1", ctypes.c_uint32),
                ("r", ctypes.c_uint32 * 32), ("cr", ctypes.c_uint32),
                ("xer", ctypes.c_uint32), ("lr", ctypes.c_uint32),
                ("ctr", ctypes.c_uint32), ("mq", ctypes.c_uint32),
                ("vrsave", ctypes.c_uint32)]

def poll_pid_events(pid):
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_task_self.restype = ctypes.c_uint32
    task = ctypes.c_uint32(0)
    if lib.task_for_pid(lib.mach_task_self(), int(pid), ctypes.byref(task)) != KERN_SUCCESS:
        return None
    info = TaskEventsInfo()
    cnt = ctypes.c_uint32(TASK_EVENTS_INFO_COUNT)
    kr = lib.task_info(task, TASK_EVENTS_INFO, ctypes.byref(info), ctypes.byref(cnt))
    lib.mach_port_deallocate(lib.mach_task_self(), task)
    if kr != KERN_SUCCESS:
        return None
    return {"ts": time.time(), "pid": int(pid), "faults": int(info.faults),
            "pageins": int(info.pageins), "sys_mach": int(info.syscalls_mach),
            "sys_unix": int(info.syscalls_unix), "csw": int(info.csw)}

if __name__ == "__main__":
    import sys
    pid = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    print(json.dumps(poll_pid_events(pid)))
'''


def get_remote_mach_watcher_py26_script() -> str:
    """Return the self-contained Python 2.6.1 PPC32 Mach watcher probe script."""
    return REMOTE_MACH_WATCHER_PY26


def summarize_ofc_lag_text(text: str) -> Dict[str, Any]:
    """Parse `[OFC_LAG]` lines from browser stdout into per-URL stall & beachball stats."""
    by_url: Dict[str, Dict[str, Any]] = {}
    total_stall_ms = 0
    total_beachballs = 0
    for line in text.splitlines():
        if "[OFC_LAG]" not in line:
            continue
        m = re.search(r"epoch_ms=(\d+)\s+stall_ms=(\d+)\s+tag=(\S+)\s+blocked=(\d+)\s+url=(\S+)", line)
        if not m:
            continue
        ep, st, tag, _blk, url = int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4)), m.group(5)
        key = url.split("?")[0]
        rec = by_url.setdefault(key, {"count": 0, "sum_ms": 0, "max_ms": 0, "first_ep": ep, "last_ep": ep, "beachballs": 0})
        rec["count"] += 1
        rec["sum_ms"] += st
        rec["max_ms"] = max(rec["max_ms"], st)
        rec["first_ep"] = min(rec["first_ep"], ep)
        rec["last_ep"] = max(rec["last_ep"], ep)
        if tag == "BEACHBALL":
            rec["beachballs"] += 1
            total_beachballs += 1
        total_stall_ms += st
    ranked = sorted(
        [{"url": u, **r, "span_s": round((r["last_ep"] - r["first_ep"]) / 1000.0, 2)} for u, r in by_url.items()],
        key=lambda x: -x["sum_ms"],
    )
    return {"total_stall_ms": total_stall_ms, "total_beachballs": total_beachballs, "by_url": ranked}


def summarize_thermal_timeline_text(text: str) -> Dict[str, Any]:
    """Parse thermal throttle/recover transitions, max temp, WindowServer CSW, and pageins."""
    th_high = th_cool = ws_max = pageins_sum = 0
    max_temp = 0.0
    t_min: Optional[float] = None
    t_max: Optional[float] = None
    for line in text.splitlines():
        m = re.search(r"\[T\+([\d.]+)s", line)
        if m:
            t = float(m.group(1))
            t_min = t if t_min is None else min(t_min, t)
            t_max = t if t_max is None else max(t_max, t)
        if "THERMAL:" in line and "-> 1.25GHz" in line:
            th_high += 1
        if "THERMAL:" in line and "-> 2.50GHz" in line:
            th_cool += 1
        mt = re.search(r"temp=([\d.]+)C", line)
        if mt:
            max_temp = max(max_temp, float(mt.group(1)))
        mw = re.search(r"ws_csw=(\d+)", line)
        if mw:
            ws_max = max(ws_max, int(mw.group(1)))
        mp = re.search(r"pageins=(\d+)", line)
        if mp:
            pageins_sum += int(mp.group(1))
    return {
        "span_s": None if (t_min is None or t_max is None) else round(t_max - t_min, 2),
        "thermal_throttle_count": th_high,
        "thermal_recover_count": th_cool,
        "max_temp_c": round(max_temp, 1),
        "max_ws_csw": ws_max,
        "pageins_sum": pageins_sum,
    }


def summarize_sample_waitchains(sample_texts: List[str], top_n: int = 12) -> Dict[str, Any]:
    """Aggregate macOS `/usr/bin/sample` `Main Thread` frame counts into hot-symbol percentages."""
    top: Dict[str, int] = {}
    total_ms = 0
    for txt in sample_texts:
        in_main = False
        for line in txt.splitlines():
            if "Main Thread" in line:
                in_main = True
                m = re.search(r"^\s+(\d+)\s+Thread_", line)
                if m:
                    total_ms += int(m.group(1))
                continue
            if in_main and re.match(r"^\s+\d+\s+Thread_", line):
                break
            if in_main:
                m = re.match(r"^\s{6,}(\d+)\s+(.+)$", line)
                if m:
                    cnt, sym = int(m.group(1)), m.group(2).strip()
                    top[sym] = top.get(sym, 0) + cnt
    ranked = [
        {"symbol": sym, "count": cnt, "pct": round((100.0 * cnt / total_ms), 2) if total_ms else 0.0}
        for sym, cnt in sorted(top.items(), key=lambda kv: -kv[1])[:top_n]
    ]
    return {"sample_files": len(sample_texts), "total_main_thread_ms": total_ms, "hot_symbols": ranked}


def summarize_capture_dir(dir_path: Path) -> Dict[str, Any]:
    """Summarize `pf_stdout.log`, `timeline.log`, and `hang_*.sample.txt` in a capture directory."""
    pf_p = dir_path / "pf_stdout.log"
    tl_p = dir_path / "timeline.log"
    samples = [Path(p).read_text(encoding="utf-8", errors="replace") for p in sorted(glob.glob(os.path.join(str(dir_path), "hang_*.sample.txt")))]
    return {
        "capture_dir": str(dir_path),
        "lag": summarize_ofc_lag_text(pf_p.read_text(encoding="utf-8", errors="replace")) if pf_p.is_file() else None,
        "thermal": summarize_thermal_timeline_text(tl_p.read_text(encoding="utf-8", errors="replace")) if tl_p.is_file() else None,
        "waitchains": summarize_sample_waitchains(samples),
    }


def selftest() -> Dict[str, Any]:
    lag_txt = (
        "[OFC_LAG] epoch_ms=1000 stall_ms=450 tag=LAG blocked=1 url=https://www.cnn.com/?a=1\n"
        "[OFC_LAG] epoch_ms=2500 stall_ms=1250 tag=BEACHBALL blocked=1 url=https://www.cnn.com/?a=2\n"
        "[OFC_LAG] epoch_ms=4000 stall_ms=300 tag=LAG blocked=1 url=https://example.org/\n"
    )
    lag = summarize_ofc_lag_text(lag_txt)
    assert lag["total_stall_ms"] == 2000 and lag["total_beachballs"] == 1 and lag["by_url"][0]["url"] == "https://www.cnn.com/", lag

    tl_txt = (
        "[T+0.0s] temp=62.5C ws_csw=120 pageins=4\n"
        "[T+10.5s] THERMAL: CPU A -> 1.25GHz temp=84.2C ws_csw=450 pageins=12\n"
        "[T+25.0s] THERMAL: CPU A -> 2.50GHz temp=63.1C ws_csw=180 pageins=2\n"
    )
    th = summarize_thermal_timeline_text(tl_txt)
    assert th["thermal_throttle_count"] == 1 and th["thermal_recover_count"] == 1 and th["max_temp_c"] == 84.2 and th["pageins_sum"] == 18, th

    sample_txt = (
        "    1000 Thread_12345   DispatchQueue_1: Main Thread\n"
        "          800 mach_msg_trap\n"
        "          200 CSSParser::parse\n"
        "    1000 Thread_99999   Worker\n"
        "          1000 ignored_worker_frame\n"
    )
    wc = summarize_sample_waitchains([sample_txt])
    assert wc["total_main_thread_ms"] == 1000 and wc["hot_symbols"][0]["symbol"] == "mach_msg_trap" and wc["hot_symbols"][0]["pct"] == 80.0, wc

    probe = get_remote_mach_watcher_py26_script()
    assert "TaskEventsInfo" in probe and "f\"" not in probe, "probe must remain Python 2.6 compatible"
    return {"ok": True, "lag_ms": lag["total_stall_ms"], "beachballs": lag["total_beachballs"], "top_sym": wc["hot_symbols"][0]}


def main() -> int:
    ap = argparse.ArgumentParser(description="OS X [OFC_LAG]/thermal/sample waitchain triage")
    ap.add_argument("--capture-dir", type=Path)
    ap.add_argument("--emit-remote-probe", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        res = selftest()
        print(json.dumps(res, indent=2) if args.json else f"[PASS] osx_waitchain_triage: {res}")
        return 0
    if args.emit_remote_probe:
        print(get_remote_mach_watcher_py26_script())
        return 0
    if args.capture_dir:
        res = summarize_capture_dir(args.capture_dir)
        print(json.dumps(res, indent=2))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
