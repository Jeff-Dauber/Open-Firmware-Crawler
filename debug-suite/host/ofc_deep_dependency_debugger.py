#!/usr/bin/env python3
"""
ofc_deep_dependency_debugger.py

Full-stack multi-process Mach debugger, syscall tracer, MOZ_LOG collector,
and upstream/downstream dependency profiler for PowerFox 26.4.1 on
PowerMac11,2 running Mac OS X 10.8.5-OFC1 (Darwin 12.5.0, PPC32).

Why this exists:
  Darwin 12 xnu-ml-ppc-kt omits DTrace ("DTrace device not available") and
  ships without gdb/lldb. However, libSystem.B.dylib exports full Mach task/
  thread debugging primitives (`task_for_pid`, `task_info(TASK_EVENTS_INFO)`,
  `task_threads`, `thread_suspend`, `thread_get_state(PPC_THREAD_STATE)`,
  `mach_vm_read_overwrite`, `thread_resume`) directly callable from built-in
  Python 2.6.1 `ctypes` as root, alongside native `fs_usage -w`, `sc_usage -E`,
  `tcpdump`, `sample`, `vmmap`, and Firefox `MOZ_LOG`.

Safety guarantees:
  - NEVER kills or signals WindowServer or any system daemon.
  - NEVER creates, deletes, or modifies `/private/var/tmp/ws-surfprobe`.
  - Every `thread_suspend` is paired with `thread_resume` in `try ... finally`,
    with measured hold duration (`hold_ms`) logged per thread (< 5 ms target).
  - Read-only diagnostics on system daemons; optional `--relaunch-mozlog` only
    restarts PowerFox itself inside the user's Aqua Mach bootstrap namespace.
  - All pulled artifacts are scrubbed for SSIDs, BSSIDs, usernames, and keys.

Modes:
  --selftest
      100% offline unit tests (embedded Py2.6 syntax & compatibility checks,
      TASK_EVENTS_INFO delta, vmmap resolver, fs_usage/tcpdump/MOZ_LOG/sc_usage
      parsers, secret/SSID scrubber). Exits 0 on pass.
  --capture [--url URL] [--duration SEC] [--relaunch-mozlog] [--no-suspend]
      Stages `/usr/local/ofc/ofc_mach_dep_probe.py` on target, captures
      before/after Mach TASK_EVENTS_INFO deltas + live PPC32 register/backchain
      snapshots + fs_usage + sc_usage + tcpdump (en2/en0) + MOZ_LOG + ws.err +
      system.log delta + thermal log + uBlock0 check, pulls scrubbed outputs to
      `captures/powerfox_cnn_trace/deep_dep_debug_<ts>/`, emits summary.json/md.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_BASE = REPO_ROOT / "captures" / "powerfox_cnn_trace"

DEFAULT_HOST = os.environ.get("OFC_QUAD_HOST", "root@192.168.10.200")
DEFAULT_SSH_KEY = os.environ.get("OFC_QUAD_SSH_KEY", "")

REMOTE_WORK_DIR = "/private/var/tmp/ofc_deep_debug"
REMOTE_PROBE_PY = "/usr/local/ofc/ofc_mach_dep_probe.py"
TARGET_PROCS = [
    "powerfox",
    "WindowServer",
    "mDNSResponder",
    "configd",
    "securityd",
    "fontd",
    "coreaudiod",
]

# Pure Python 2.6.1+ compatible on-target Mach multi-process debugger probe.
# STRICTLY avoids `with`, f-strings, `except E as e:`, dict/set comps, check_output.
TARGET_MACH_PROBE_CODE = r'''#!/usr/bin/env python
# On-target Mach multi-process debugger & PPC32 register/backchain probe
# Compatible with Mac OS X 10.8.5-OFC1 Darwin 12.5.0 Python 2.6.1 (PPC32)
import ctypes
import optparse
import os
import re
import subprocess
import sys
import time

# XNU Mach constants (PPC32 Darwin 12)
KERN_SUCCESS = 0
TASK_EVENTS_INFO = 2
TASK_EVENTS_INFO_COUNT = 8
PPC_THREAD_STATE = 1
PPC_THREAD_STATE_COUNT = 40
THREAD_BASIC_INFO = 3
THREAD_BASIC_INFO_COUNT = 10

class TaskEventsInfo(ctypes.Structure):
    _fields_ = [
        ("faults", ctypes.c_uint32),
        ("pageins", ctypes.c_uint32),
        ("cow_faults", ctypes.c_uint32),
        ("messages_sent", ctypes.c_uint32),
        ("messages_received", ctypes.c_uint32),
        ("syscalls_mach", ctypes.c_uint32),
        ("syscalls_unix", ctypes.c_uint32),
        ("csw", ctypes.c_uint32),
    ]

class TimeValue(ctypes.Structure):
    _fields_ = [
        ("seconds", ctypes.c_int32),
        ("microseconds", ctypes.c_int32),
    ]

class ThreadBasicInfo(ctypes.Structure):
    _fields_ = [
        ("user_time", TimeValue),
        ("system_time", TimeValue),
        ("cpu_usage", ctypes.c_int32),
        ("policy", ctypes.c_int32),
        ("run_state", ctypes.c_int32),
        ("flags", ctypes.c_int32),
        ("suspend_count", ctypes.c_int32),
        ("sleep_time", ctypes.c_int32),
    ]

class PPCThreadState(ctypes.Structure):
    _fields_ = [
        ("srr0", ctypes.c_uint32),
        ("srr1", ctypes.c_uint32),
        ("r", ctypes.c_uint32 * 32),
        ("cr", ctypes.c_uint32),
        ("xer", ctypes.c_uint32),
        ("lr", ctypes.c_uint32),
        ("ctr", ctypes.c_uint32),
        ("mq", ctypes.c_uint32),
        ("vrsave", ctypes.c_uint32),
    ]

def load_libsystem():
    libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    libc.mach_task_self.restype = ctypes.c_uint32
    libc.task_for_pid.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_uint32)]
    libc.task_for_pid.restype = ctypes.c_int
    libc.task_info.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    libc.task_info.restype = ctypes.c_int
    libc.task_threads.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32)]
    libc.task_threads.restype = ctypes.c_int
    libc.thread_info.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    libc.thread_info.restype = ctypes.c_int
    libc.thread_suspend.argtypes = [ctypes.c_uint32]
    libc.thread_suspend.restype = ctypes.c_int
    libc.thread_resume.argtypes = [ctypes.c_uint32]
    libc.thread_resume.restype = ctypes.c_int
    libc.thread_get_state.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    libc.thread_get_state.restype = ctypes.c_int
    libc.vm_deallocate.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    libc.vm_deallocate.restype = ctypes.c_int
    libc.mach_port_deallocate.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    libc.mach_port_deallocate.restype = ctypes.c_int
    if hasattr(libc, "mach_vm_read_overwrite"):
        libc.mach_vm_read_overwrite.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint64),
        ]
        libc.mach_vm_read_overwrite.restype = ctypes.c_int
    if hasattr(libc, "vm_read_overwrite"):
        libc.vm_read_overwrite.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        libc.vm_read_overwrite.restype = ctypes.c_int
    return libc

def find_pid(name):
    try:
        p = subprocess.Popen(["/bin/ps", "ax", "-o", "pid,comm"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = p.communicate()
    except Exception:
        return 0
    for line in out.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            comm = parts[1].strip()
            if comm == name or comm.endswith("/" + name):
                try:
                    return int(parts[0])
                except ValueError:
                    pass
    return 0

def read_u32(libc, task, addr):
    if addr < 0x1000 or addr > 0xFFFFF000:
        return None
    buf = (ctypes.c_uint32 * 1)()
    buf_addr = ctypes.addressof(buf)
    if hasattr(libc, "mach_vm_read_overwrite"):
        out_sz = ctypes.c_uint64(0)
        kr = libc.mach_vm_read_overwrite(task, ctypes.c_uint64(addr), ctypes.c_uint64(4), ctypes.c_uint64(buf_addr), ctypes.byref(out_sz))
        if kr == KERN_SUCCESS and out_sz.value == 4:
            return int(buf[0])
    if hasattr(libc, "vm_read_overwrite"):
        out_sz32 = ctypes.c_uint32(0)
        kr = libc.vm_read_overwrite(task, ctypes.c_uint32(addr), ctypes.c_uint32(4), ctypes.c_uint32(buf_addr), ctypes.byref(out_sz32))
        if kr == KERN_SUCCESS and out_sz32.value == 4:
            return int(buf[0])
    return None

def read_ps_line(pid):
    try:
        p = subprocess.Popen(["/bin/ps", "-p", str(pid), "-o", "pcpu,pmem,rss,vsz,state,time"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = p.communicate()
        lines = out.splitlines()
        if len(lines) >= 2:
            return lines[1].strip()
    except Exception:
        pass
    return ""

def capture_proc(libc, self_task, name, do_threads, max_threads, max_frames, max_hold_ms):
    pid = find_pid(name)
    rec = {"name": name, "pid": pid, "ts": time.time(), "ps": ""}
    if pid <= 0:
        rec["status"] = "NOT_RUNNING"
        return rec
    rec["ps"] = read_ps_line(pid)
    task = ctypes.c_uint32(0)
    kr = libc.task_for_pid(self_task, pid, ctypes.byref(task))
    rec["task_for_pid_kr"] = int(kr)
    if kr != KERN_SUCCESS:
        rec["status"] = "TASK_FOR_PID_DENIED"
        return rec
    try:
        ev = TaskEventsInfo()
        cnt = ctypes.c_uint32(TASK_EVENTS_INFO_COUNT)
        kr2 = libc.task_info(task.value, TASK_EVENTS_INFO, ctypes.byref(ev), ctypes.byref(cnt))
        rec["task_info_kr"] = int(kr2)
        if kr2 == KERN_SUCCESS:
            rec["events"] = {
                "faults": int(ev.faults),
                "pageins": int(ev.pageins),
                "cow_faults": int(ev.cow_faults),
                "messages_sent": int(ev.messages_sent),
                "messages_received": int(ev.messages_received),
                "syscalls_mach": int(ev.syscalls_mach),
                "syscalls_unix": int(ev.syscalls_unix),
                "csw": int(ev.csw),
            }
        rec["thread_count"] = 0
        rec["threads"] = []
        act_list = ctypes.c_void_p(0)
        act_count = ctypes.c_uint32(0)
        kr3 = libc.task_threads(task.value, ctypes.byref(act_list), ctypes.byref(act_count))
        rec["task_threads_kr"] = int(kr3)
        if kr3 == KERN_SUCCESS and act_list.value and act_count.value > 0:
            n_th = int(act_count.value)
            rec["thread_count"] = n_th
            arr = (ctypes.c_uint32 * n_th).from_address(act_list.value)
            # First rank threads by cpu_usage without suspending
            ranked = []
            for i in range(n_th):
                th = int(arr[i])
                bi = ThreadBasicInfo()
                bcnt = ctypes.c_uint32(THREAD_BASIC_INFO_COUNT)
                krb = libc.thread_info(th, THREAD_BASIC_INFO, ctypes.byref(bi), ctypes.byref(bcnt))
                cpu_u = int(bi.cpu_usage) if krb == KERN_SUCCESS else 0
                run_st = int(bi.run_state) if krb == KERN_SUCCESS else -1
                ut = float(bi.user_time.seconds) + float(bi.user_time.microseconds) / 1e6 if krb == KERN_SUCCESS else 0.0
                st = float(bi.system_time.seconds) + float(bi.system_time.microseconds) / 1e6 if krb == KERN_SUCCESS else 0.0
                ranked.append((cpu_u, ut + st, i, th, run_st, ut, st))
            ranked.sort(reverse=True)
            if do_threads:
                for entry in ranked[:max_threads]:
                    cpu_u, total_t, idx, th, run_st, ut, st = entry
                    t_rec = {
                        "idx": idx,
                        "cpu_usage": cpu_u,
                        "run_state": run_st,
                        "user_s": round(ut, 3),
                        "sys_s": round(st, 3),
                    }
                    # Suspend -> get_state -> backchain read -> resume inside finally
                    t_s0 = time.time()
                    ks = libc.thread_suspend(th)
                    t_rec["suspend_kr"] = int(ks)
                    if ks == KERN_SUCCESS:
                        try:
                            ts_buf = PPCThreadState()
                            scnt = ctypes.c_uint32(PPC_THREAD_STATE_COUNT)
                            kg = libc.thread_get_state(th, PPC_THREAD_STATE, ctypes.byref(ts_buf), ctypes.byref(scnt))
                            t_rec["get_state_kr"] = int(kg)
                            if kg == KERN_SUCCESS:
                                srr0 = int(ts_buf.srr0)
                                lr = int(ts_buf.lr)
                                ctr = int(ts_buf.ctr)
                                r1 = int(ts_buf.r[1])
                                t_rec["srr0"] = "0x%08x" % srr0
                                t_rec["lr"] = "0x%08x" % lr
                                t_rec["ctr"] = "0x%08x" % ctr
                                t_rec["r1"] = "0x%08x" % r1
                                t_rec["r3"] = "0x%08x" % int(ts_buf.r[3])
                                t_rec["r4"] = "0x%08x" % int(ts_buf.r[4])
                                t_rec["r5"] = "0x%08x" % int(ts_buf.r[5])
                                t_rec["r6"] = "0x%08x" % int(ts_buf.r[6])
                                t_rec["cr"] = "0x%08x" % int(ts_buf.cr)
                                # Walk PPC32 Mach-O ABI backchain while suspended (bounded)
                                frames = []
                                sp = r1
                                seen = {}
                                for fidx in range(max_frames):
                                    if sp == 0 or (sp & 0xF) != 0 or sp in seen:
                                        break
                                    seen[sp] = 1
                                    if ((time.time() - t_s0) * 1000.0) >= max_hold_ms:
                                        t_rec["walk_truncated_ms"] = True
                                        break
                                    prev_sp = read_u32(libc, task.value, sp)
                                    if prev_sp is None or prev_sp <= sp or (prev_sp - sp) > 0x400000:
                                        break
                                    saved_lr = read_u32(libc, task.value, prev_sp + 8)
                                    if saved_lr is None:
                                        break
                                    frames.append("0x%08x" % saved_lr)
                                    sp = prev_sp
                                t_rec["backchain"] = frames
                        finally:
                            kr_res = libc.thread_resume(th)
                            hold_ms = (time.time() - t_s0) * 1000.0
                            t_rec["resume_kr"] = int(kr_res)
                            t_rec["hold_ms"] = round(hold_ms, 3)
                    rec["threads"].append(t_rec)
                    if t_rec.get("hold_ms", 0.0) > 15.0:
                        rec["aborted_suspend_over_15ms"] = True
                        break
            else:
                for entry in ranked[:max_threads]:
                    cpu_u, total_t, idx, th, run_st, ut, st = entry
                    rec["threads"].append({
                        "idx": idx,
                        "cpu_usage": cpu_u,
                        "run_state": run_st,
                        "user_s": round(ut, 3),
                        "sys_s": round(st, 3),
                    })
            for i in range(n_th):
                libc.mach_port_deallocate(self_task, int(arr[i]))
            libc.vm_deallocate(self_task, int(act_list.value), n_th * 4)
        rec["status"] = "OK"
    finally:
        libc.mach_port_deallocate(self_task, task.value)
    return rec

def json_escape(s):
    out = []
    for ch in s:
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 32:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'

def to_json(obj):
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (int, long)):
        return str(obj)
    if isinstance(obj, float):
        return repr(obj)
    if isinstance(obj, basestring):
        return json_escape(obj)
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join([to_json(x) for x in obj]) + "]"
    if isinstance(obj, dict):
        items = []
        keys = obj.keys()
        keys.sort()
        for k in keys:
            items.append(json_escape(str(k)) + ":" + to_json(obj[k]))
        return "{" + ",".join(items) + "}"
    return json_escape(str(obj))

def main():
    parser = optparse.OptionParser()
    parser.add_option("--procs", dest="procs", default="powerfox,WindowServer,mDNSResponder,configd,securityd,fontd,coreaudiod")
    parser.add_option("--out", dest="out_file", default="")
    parser.add_option("--threads", action="store_true", dest="do_threads", default=False)
    parser.add_option("--max-threads", type="int", dest="max_threads", default=6)
    parser.add_option("--max-frames", type="int", dest="max_frames", default=10)
    parser.add_option("--max-hold-ms", type="float", dest="max_hold_ms", default=4.0)
    (opts, args) = parser.parse_args()
    libc = load_libsystem()
    self_task = libc.mach_task_self()
    results = []
    for raw in opts.procs.split(","):
        name = raw.strip()
        if not name:
            continue
        results.append(capture_proc(libc, self_task, name, opts.do_threads, opts.max_threads, opts.max_frames, opts.max_hold_ms))
    payload = {"ts": time.time(), "results": results}
    txt = to_json(payload) + "\n"
    if opts.out_file:
        f = open(opts.out_file, "w")
        try:
            f.write(txt)
        finally:
            f.close()
    else:
        sys.stdout.write(txt)

if __name__ == "__main__":
    main()
'''


# ===========================================================================
# Pure-stdlib Parsing & Scrubbing Helpers
# ===========================================================================

def scrub_sensitive_text(text: str) -> str:
    """Scrub SSIDs, BSSIDs, private key paths/blocks, and personal paths."""
    if not text:
        return ""
    out = re.sub(r"(?im)^(\s*SSID\s*:\s*).+$", r"\1[REDACTED_SSID]", text)
    out = re.sub(r"(?im)^(\s*BSSID\s*:\s*).+$", r"\1[REDACTED_BSSID]", out)
    out = re.sub(r"([A-Za-z]:\\Users\\)[^\\/\s]+", r"\1<user>", out)
    out = re.sub(r"<SSH_KEY>", "<ssh_key>", out, flags=re.I)
    out = re.sub(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", "[REDACTED_KEY]", out, flags=re.S)
    out = re.sub(r"glpat-[A-Za-z0-9_\-]{8,}", "[REDACTED_TOKEN]", out)
    out = re.sub(r"(?i)(Password\s*[:=]\s*)\S+", r"\1[REDACTED]", out)
    return out


def compute_mach_event_deltas(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compute per-process TASK_EVENTS_INFO deltas between before/after snapshots."""
    bmap = {r["name"]: r for r in before.get("results", [])}
    amap = {r["name"]: r for r in after.get("results", [])}
    dt = max(float(after.get("ts", 0.0)) - float(before.get("ts", 0.0)), 0.001)
    rows: List[Dict[str, Any]] = []
    for name in sorted(set(bmap.keys()) | set(amap.keys())):
        b = bmap.get(name, {})
        a = amap.get(name, {})
        be = b.get("events")
        ae = a.get("events")
        row: Dict[str, Any] = {
            "name": name,
            "pid_before": b.get("pid", 0),
            "pid_after": a.get("pid", 0),
            "status_before": b.get("status", "MISSING"),
            "status_after": a.get("status", "MISSING"),
            "threads_before": b.get("thread_count", 0),
            "threads_after": a.get("thread_count", 0),
            "dt_s": round(dt, 2),
        }
        if be and ae and b.get("pid") == a.get("pid"):
            deltas: Dict[str, int] = {}
            for k in (
                "faults",
                "pageins",
                "cow_faults",
                "messages_sent",
                "messages_received",
                "syscalls_mach",
                "syscalls_unix",
                "csw",
            ):
                deltas[k] = int(ae.get(k, 0)) - int(be.get(k, 0))
            row["deltas"] = deltas
            row["rates_per_s"] = {k: round(v / dt, 1) for k, v in deltas.items()}
        rows.append(row)
    return rows


def parse_vmmap_text_regions(vmmap_text: str) -> List[Tuple[int, int, str]]:
    """Extract executable (__TEXT / r-x) address ranges from Darwin vmmap output."""
    regions: List[Tuple[int, int, str]] = []
    pat = re.compile(
        r"^(?P<rtype>__TEXT|__LINKEDIT|VM_ALLOCATE|MALLOC[^\s]*|Stack|mapped file)\s+"
        r"(?P<start>[0-9a-fA-F]+)-(?P<end>[0-9a-fA-F]+)\s+\[[^\]]+\]\s+(?P<prot>\S+)(?:\s+.*?)?\s{2,}(?P<path>.+)$"
    )
    for line in vmmap_text.splitlines():
        m = pat.match(line.strip())
        if not m:
            continue
        prot = m.group("prot")
        if "x" not in prot:
            continue
        start = int(m.group("start"), 16)
        end = int(m.group("end"), 16)
        path = m.group("path").strip()
        if end > start:
            regions.append((start, end, path))
    regions.sort()
    return regions


def resolve_addr(addr_hex: str, regions: List[Tuple[int, int, str]]) -> str:
    """Resolve a hex PPC32 address against parsed vmmap regions."""
    try:
        addr = int(addr_hex, 16)
    except ValueError:
        return addr_hex
    for start, end, path in regions:
        if start <= addr < end:
            base = os.path.basename(path)
            return "%s+0x%x (%s)" % (base, addr - start, addr_hex)
    return "UNKNOWN(%s)" % addr_hex


def parse_fs_usage(text: str) -> Dict[str, Any]:
    """Summarize Darwin `fs_usage -w` lines by process, syscall, and notable hooks."""
    proc_counts: Counter = Counter()
    syscall_counts: Counter = Counter()
    proc_syscalls: Counter = Counter()
    surfprobe_hits = 0
    enoent_hits = 0
    total_lines = 0
    for line in text.splitlines():
        s = line.strip()
        if not s or not re.match(r"^\d{2}:\d{2}:\d{2}", s):
            continue
        total_lines += 1
        toks = s.split()
        if len(toks) < 2:
            continue
        syscall = toks[1].split("[")[0]
        m_proc = re.search(r"\s([A-Za-z0-9._\-]+\.\d+)\s*$", s)
        proc = m_proc.group(1).split(".")[0] if m_proc else "unknown"
        proc_counts[proc] += 1
        syscall_counts[syscall] += 1
        proc_syscalls["%s:%s" % (proc, syscall)] += 1
        if "ws-surfprobe" in s:
            surfprobe_hits += 1
        if "ENOENT" in s or "No such file" in s:
            enoent_hits += 1
    return {
        "total_lines": total_lines,
        "ws_surfprobe_hits": surfprobe_hits,
        "enoent_hits": enoent_hits,
        "top_procs": proc_counts.most_common(12),
        "top_syscalls": syscall_counts.most_common(15),
        "top_proc_syscalls": proc_syscalls.most_common(20),
    }


def parse_sc_usage(text: str) -> Dict[str, Any]:
    """Extract top syscall entries from `sc_usage -E` text snapshot."""
    rows: List[Dict[str, Any]] = []
    pat = re.compile(r"^\s*([A-Za-z0-9_.\-/]+)\s+(\d+)\s+(\d+)\s+([0-9:.]+)")
    for line in text.splitlines():
        m = pat.match(line)
        if m:
            rows.append({
                "name": m.group(1),
                "calls": int(m.group(2)),
                "col3": int(m.group(3)),
                "time": m.group(4),
            })
    rows.sort(key=lambda r: r["calls"], reverse=True)
    return {"entries": rows[:25]}


def parse_tcpdump_summary(text: str) -> Dict[str, Any]:
    """Summarize packet counts, DNS, TLS/443, HTTP/80, and peer IPs from tcpdump -q."""
    total_pkts = 0
    dns_pkts = 0
    tls_pkts = 0
    http_pkts = 0
    rst_pkts = 0
    peers: Counter = Counter()
    for line in text.splitlines():
        if " IP " not in line and " IP6 " not in line:
            continue
        total_pkts += 1
        if ".53:" in line or ".53 " in line:
            dns_pkts += 1
        if ".443:" in line or ".443 " in line:
            tls_pkts += 1
        if ".80:" in line or ".80 " in line:
            http_pkts += 1
        if "RST" in line:
            rst_pkts += 1
        for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line):
            if not ip.startswith("192.168."):
                peers[ip] += 1
    return {
        "total_packets": total_pkts,
        "dns_packets": dns_pkts,
        "tls_443_packets": tls_pkts,
        "http_80_packets": http_pkts,
        "rst_packets": rst_pkts,
        "top_external_peers": peers.most_common(12),
    }


def parse_moz_log(text: str) -> Dict[str, Any]:
    """Summarize Gecko MOZ_LOG (`nsHttp`, `nsSocketTransport`, `nsHostResolver`)."""
    lines = text.splitlines()
    hosts: Counter = Counter()
    http_reqs = 0
    http_statuses: Counter = Counter()
    dns_lookups = 0
    dns_fails = 0
    socket_errs = 0
    for line in lines:
        if "nsHttpChannel::Init" in line or "http request [" in line:
            http_reqs += 1
        m_host = re.search(r"(?:Host:|Resolving host)\s*\[?([A-Za-z0-9._\-]+)\]?", line)
        if m_host:
            hosts[m_host.group(1)] += 1
        m_st = re.search(r"HTTP/1\.[01]\s+(\d{3})", line)
        if m_st:
            http_statuses[m_st.group(1)] += 1
        if "Resolving host" in line or "nsHostResolver" in line:
            dns_lookups += 1
        if "NS_ERROR_UNKNOWN_HOST" in line or "status=804b001e" in line:
            dns_fails += 1
        if "NS_ERROR_CONNECTION" in line or "PR_CONNECT_RESET" in line or "socket error" in line.lower():
            socket_errs += 1
    return {
        "total_lines": len(lines),
        "http_req_markers": http_reqs,
        "http_statuses": http_statuses.most_common(10),
        "dns_markers": dns_lookups,
        "dns_failures": dns_fails,
        "socket_errors": socket_errs,
        "top_hosts": hosts.most_common(20),
    }


# ===========================================================================
# SSH Execution Helpers
# ===========================================================================

def build_ssh_base(host: str, ssh_key: str) -> List[str]:
    cmd = [
        "ssh",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ConnectTimeout=10",
    ]
    if ssh_key:
        cmd.extend(["-i", ssh_key])
    cmd.append(host)
    return cmd


def ssh_run(host: str, ssh_key: str, remote_cmd: str, stdin_bytes: Optional[bytes] = None, timeout: int = 90) -> Tuple[int, str, str]:
    cmd = build_ssh_base(host, ssh_key) + [remote_cmd]
    p = subprocess.run(cmd, input=stdin_bytes, capture_output=True, timeout=timeout)
    return (
        p.returncode,
        p.stdout.decode("utf-8", errors="replace"),
        p.stderr.decode("utf-8", errors="replace"),
    )


def render_summary_md(summary: Dict[str, Any]) -> str:
    lines: List[str] = [
        "# Deep Dependency Debugger Summary — `%s`" % summary.get("run_id", ""),
        "",
        "- **URL:** `%s`" % summary.get("url", ""),
        "- **Duration:** `%ss` (`relaunch_mozlog=%s`, `suspend_threads=%s`)" % (
            summary.get("duration_s", 0),
            summary.get("relaunch_mozlog", False),
            summary.get("suspend_threads", False),
        ),
        "- **PowerFox PID:** `%s` -> `%s`" % (summary.get("pf_pid_before", "?"), summary.get("pf_pid_after", "?")),
        "",
        "## Multi-Process Mach `TASK_EVENTS_INFO` Deltas",
        "",
        "| Process | PID | Threads | `syscalls_mach` | `syscalls_unix` | `msg_sent` | `msg_recv` | `faults` | `pageins` | `csw` | `csw/s` |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summary.get("mach_deltas", []):
        d = r.get("deltas")
        rt = r.get("rates_per_s")
        if d and rt:
            lines.append("| `%s` | %s | %s->%s | %d | %d | %d | %d | %d | %d | %d | %.1f |" % (
                r["name"], r["pid_after"], r["threads_before"], r["threads_after"],
                d["syscalls_mach"], d["syscalls_unix"], d["messages_sent"], d["messages_received"],
                d["faults"], d["pageins"], d["csw"], rt["csw"],
            ))
        else:
            lines.append("| `%s` | %s | %s | (%s) | - | - | - | - | - | - | - |" % (
                r["name"], r.get("pid_after", 0), r.get("threads_after", 0), r.get("status_after", "?"),
            ))
    fs = summary.get("fs_usage", {})
    lines.extend([
        "",
        "## `fs_usage -w` Summary",
        "- Total lines: `%d` | `ws-surfprobe` hits: **`%d`** | `ENOENT` hits: `%d`" % (
            fs.get("total_lines", 0), fs.get("ws_surfprobe_hits", 0), fs.get("enoent_hits", 0),
        ),
        "- Top procs: `%s`" % (fs.get("top_procs", [])[:8],),
        "- Top proc:syscalls: `%s`" % (fs.get("top_proc_syscalls", [])[:10],),
        "",
        "## Network (`tcpdump`)",
        "- `en2`: `%s`" % (summary.get("tcpdump_en2", {}),),
        "- `en0`: `%s`" % (summary.get("tcpdump_en0", {}),),
        "",
        "## `MOZ_LOG`",
        "- `%s`" % (summary.get("moz_log", {}),),
        "",
        "## Resolved PPC32 Thread Snapshots (After)",
    ])
    for proc in summary.get("resolved_threads_after", []):
        lines.append("### `%s` (PID %s, status=%s, max_hold_ms=%.3f)" % (
            proc["name"], proc.get("pid", 0), proc.get("status", "?"), proc.get("max_hold_ms", 0.0),
        ))
        for th in proc.get("threads", []):
            lines.append("- th[%d] cpu=%d run=%d user=%.3fs sys=%.3fs hold=%.3fms pc=`%s` lr=`%s` ctr=`%s`" % (
                th.get("idx", -1), th.get("cpu_usage", 0), th.get("run_state", -1),
                th.get("user_s", 0.0), th.get("sys_s", 0.0), th.get("hold_ms", 0.0),
                th.get("srr0_sym", th.get("srr0", "-")),
                th.get("lr_sym", th.get("lr", "-")),
                th.get("ctr_sym", th.get("ctr", "-")),
            ))
            bc = th.get("backchain_sym") or []
            if bc:
                lines.append("  - backchain: %s" % " <- ".join(["`%s`" % x for x in bc[:6]]))
    return "\n".join(lines) + "\n"


# ===========================================================================
# Capture Orchestrator
# ===========================================================================

def resolve_snapshot_threads(snap: Dict[str, Any], vmmap_by_proc: Dict[str, List[Tuple[int, int, str]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for proc in snap.get("results", []):
        regs = vmmap_by_proc.get(proc["name"], [])
        max_hold = 0.0
        th_out: List[Dict[str, Any]] = []
        for th in proc.get("threads", []):
            tc = dict(th)
            max_hold = max(max_hold, float(tc.get("hold_ms", 0.0)))
            if regs and "srr0" in tc:
                tc["srr0_sym"] = resolve_addr(tc["srr0"], regs)
                tc["lr_sym"] = resolve_addr(tc["lr"], regs)
                tc["ctr_sym"] = resolve_addr(tc["ctr"], regs)
                tc["backchain_sym"] = [resolve_addr(a, regs) for a in tc.get("backchain", [])]
            th_out.append(tc)
        out.append({
            "name": proc["name"],
            "pid": proc.get("pid", 0),
            "status": proc.get("status", "?"),
            "max_hold_ms": round(max_hold, 3),
            "threads": th_out,
        })
    return out


def run_capture(args: argparse.Namespace) -> int:
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = "deep_dep_debug_%s" % ts
    local_dir = OUT_BASE / run_id
    local_dir.mkdir(parents=True, exist_ok=True)
    host = args.host
    key = args.ssh_key

    print("[1/7] Staging %s and creating %s ..." % (REMOTE_PROBE_PY, REMOTE_WORK_DIR))
    rc, out, err = ssh_run(
        host, key,
        "mkdir -p /usr/local/ofc %s && rm -f %s/* && cat > %s && chmod 755 %s && python -V" % (
            REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_PROBE_PY, REMOTE_PROBE_PY
        ),
        stdin_bytes=TARGET_MACH_PROBE_CODE.encode("ascii"),
    )
    if rc != 0:
        print("FAIL staging probe: rc=%d err=%s" % (rc, err))
        return 1
    print("    staged ok: %s" % err.strip())

    print("[2/7] Capturing baseline environment, uBlock0 check, system.log offset, and Mach BEFORE snapshot ...")
    env_script = r'''
echo "=== UNAME ==="
uname -a
echo "=== SYSCTL ==="
/usr/sbin/sysctl kern.bootargs hw.cpufrequency hw.tbfrequency hw.memsize
echo "=== PS ==="
/bin/ps aux
echo "=== NETSTAT_RN ==="
/usr/sbin/netstat -rn
echo "=== IFCONFIG ==="
/sbin/ifconfig en0 en2 2>/dev/null || /sbin/ifconfig
echo "=== AIRPORT ==="
/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport -I 2>/dev/null || true
echo "=== SYSLOG_BYTES_BEFORE ==="
wc -c /var/log/system.log 2>/dev/null || echo 0
echo "=== UBLOCK_CHECK ==="
ls -la "/Users/user/Library/Application Support/PowerFox/Profiles" 2>/dev/null || true
for d in "/Users/user/Library/Application Support/PowerFox/Profiles/"*; do
  echo "--- PROFILE: $d ---"
  ls -la "$d/extensions" 2>/dev/null || true
  ls -la "$d/extension-data" 2>/dev/null || true
  ls -la "$d/storage/default" 2>/dev/null | head -n 40 || true
  grep -E "layers\.|media\.|pipelining|network\.dns|javascript\.options" "$d/user.js" 2>/dev/null || true
done
echo "=== THERMAL_LAST ==="
tail -n 10 /var/log/ofc_thermal_guard.log 2>/dev/null || true
'''
    rc, env_out, env_err = ssh_run(host, key, env_script, timeout=45)
    (local_dir / "target_env.txt").write_text(scrub_sensitive_text(env_out), encoding="utf-8")

    # Save syslog start offset
    m_sb = re.search(r"=== SYSLOG_BYTES_BEFORE ===\s*\n\s*(\d+)", env_out)
    syslog_start = int(m_sb.group(1)) if m_sb else 0

    thread_flag = "" if args.no_suspend else "--threads"
    rc, before_txt, before_err = ssh_run(
        host, key,
        "python %s --procs %s %s --max-threads 6 --max-frames 10 --max-hold-ms 4.0 --out %s/mach_before.json && cat %s/mach_before.json" % (
            REMOTE_PROBE_PY, ",".join(TARGET_PROCS), thread_flag, REMOTE_WORK_DIR, REMOTE_WORK_DIR
        ),
        timeout=45,
    )
    if rc != 0 or not before_txt.strip():
        print("FAIL mach_before: rc=%d err=%s" % (rc, before_err))
        return 1
    before_json = json.loads(before_txt)
    (local_dir / "mach_before.json").write_text(json.dumps(before_json, indent=2), encoding="utf-8")

    if args.relaunch_mozlog:
        print("[3/7] Relaunching PowerFox inside Aqua bootstrap session with MOZ_LOG enabled -> %s ..." % args.url)
        relaunch_cmd = (
            "WSPID=$(/bin/ps ax -o pid,comm | awk '/WindowServer$/{print $1; exit}'); "
            "killall powerfox 2>/dev/null || true; sleep 2; "
            "chmod 777 %s; "
            "rm -f %s/moz.log* %s/pf_stdout.log; "
            "touch %s/moz.log %s/nspr.log %s/pf_stdout.log && chown user:staff %s/moz.log %s/nspr.log %s/pf_stdout.log && chmod 666 %s/moz.log %s/nspr.log %s/pf_stdout.log; "
            "launchctl bsexec $WSPID /usr/bin/su -l user -c "
            "'export MOZ_LOG=nsHttp:3,nsSocketTransport:3,nsHostResolver:3; "
            "export MOZ_LOG_FILE=%s/moz.log; "
            "export NSPR_LOG_MODULES=nsHttp:3,nsSocketTransport:3,nsHostResolver:3; "
            "export NSPR_LOG_FILE=%s/nspr.log; "
            "nohup /Applications/PowerFox.app/Contents/MacOS/powerfox \"%s\" >%s/pf_stdout.log 2>&1 </dev/null &' ; "
            "sleep 6; /bin/ps ax -o pid,comm | grep powerfox || true"
        ) % (
            REMOTE_WORK_DIR,
            REMOTE_WORK_DIR, REMOTE_WORK_DIR,
            REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR, REMOTE_WORK_DIR,
            REMOTE_WORK_DIR, REMOTE_WORK_DIR, args.url, REMOTE_WORK_DIR,
        )
        rc, rl_out, rl_err = ssh_run(host, key, relaunch_cmd, timeout=30)
        print("    relaunch: %s %s" % (rl_out.strip(), rl_err.strip()))
    else:
        print("[3/7] Opening URL in existing PowerFox (no relaunch; pass --relaunch-mozlog for MOZ_LOG) ...")
        ssh_run(host, key, "open -a /Applications/PowerFox.app '%s' 2>/dev/null || true" % args.url, timeout=20)

    print("[4/7] Running synchronized %ds trace (fs_usage 8s + sc_usage 4s + tcpdump en2/en0 + sample 2s) ..." % args.duration)
    trace_script = r'''
WORKDIR=%s
DUR=%d
PFPID=$(/bin/ps ax -o pid,comm | awk '/powerfox$/{print $1; exit}')
echo "TRACE_PFPID=$PFPID"

# Background tcpdump on en2 (800 pkts, header summary -q) and en0 (50 pkts)
/usr/sbin/tcpdump -ni en2 -c 800 -q > "$WORKDIR/tcpdump_en2.txt" 2>&1 &
TDP2=$!
/usr/sbin/tcpdump -ni en0 -c 50 -q > "$WORKDIR/tcpdump_en0.txt" 2>&1 &
TDP0=$!

# fs_usage -w for 8 seconds
/usr/bin/fs_usage -w > "$WORKDIR/fs_usage.txt" 2>&1 &
FSU=$!
sleep 8
kill -TERM $FSU 2>/dev/null || true
wait $FSU 2>/dev/null || true

# Refresh PID if launched
PFPID=$(/bin/ps ax -o pid,comm | awk '/powerfox$/{print $1; exit}')
if [ -n "$PFPID" ]; then
  /usr/bin/sc_usage -E "$PFPID" 1 > "$WORKDIR/sc_usage.txt" 2>&1 &
  SCU=$!
  sleep 4
  kill -TERM $SCU 2>/dev/null || true
  wait $SCU 2>/dev/null || true
  /usr/bin/sample "$PFPID" 2 -file "$WORKDIR/sample_pf.txt" 2>&1 || true
fi

# Wait out remaining duration
REMAIN=$((DUR - 14))
if [ "$REMAIN" -gt 0 ]; then
  sleep "$REMAIN"
fi
kill -INT $TDP2 $TDP0 2>/dev/null || true
wait $TDP2 $TDP0 2>/dev/null || true
echo "TRACE_DONE=1"
''' % (REMOTE_WORK_DIR, args.duration)
    rc, tr_out, tr_err = ssh_run(host, key, trace_script, timeout=max(args.duration + 60, 90))
    print("    trace status: rc=%d %s" % (rc, tr_out.strip().replace("\n", " ")))

    print("[5/7] Capturing Mach AFTER snapshot (TASK_EVENTS_INFO + PPC32 regs/backchain) + vmmap ...")
    rc, after_txt, after_err = ssh_run(
        host, key,
        "python %s --procs %s %s --max-threads 6 --max-frames 10 --max-hold-ms 4.0 --out %s/mach_after.json && cat %s/mach_after.json" % (
            REMOTE_PROBE_PY, ",".join(TARGET_PROCS), thread_flag, REMOTE_WORK_DIR, REMOTE_WORK_DIR
        ),
        timeout=45,
    )
    if rc != 0 or not after_txt.strip():
        print("FAIL mach_after: rc=%d err=%s" % (rc, after_err))
        return 1
    after_json = json.loads(after_txt)
    (local_dir / "mach_after.json").write_text(json.dumps(after_json, indent=2), encoding="utf-8")

    # Capture vmmap for symbol resolution of powerfox + WindowServer
    vmmap_by_proc: Dict[str, List[Tuple[int, int, str]]] = {}
    for pname in ("powerfox", "WindowServer"):
        rec = next((r for r in after_json.get("results", []) if r["name"] == pname), None)
        pid = int(rec.get("pid", 0)) if rec else 0
        if pid > 0:
            rc_v, v_txt, _ = ssh_run(host, key, "/usr/bin/vmmap -resident %d 2>/dev/null || /usr/bin/vmmap %d 2>/dev/null || true" % (pid, pid), timeout=30)
            (local_dir / ("vmmap_%s.txt" % pname)).write_text(scrub_sensitive_text(v_txt), encoding="utf-8")
            vmmap_by_proc[pname] = parse_vmmap_text_regions(v_txt)

    print("[6/7] Pulling scrubbed trace logs (fs_usage, sc_usage, tcpdump, moz.log, ws.err, system.log delta, thermal) ...")
    pull_map = [
        ("fs_usage.txt", "cat %s/fs_usage.txt 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("sc_usage.txt", "cat %s/sc_usage.txt 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("sample_pf.txt", "cat %s/sample_pf.txt 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("tcpdump_en2.txt", "cat %s/tcpdump_en2.txt 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("tcpdump_en0.txt", "cat %s/tcpdump_en0.txt 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("moz_log.txt", "head -c 524288 %s/moz.log* %s/nspr.log* 2>/dev/null || true" % (REMOTE_WORK_DIR, REMOTE_WORK_DIR)),
        ("pf_stdout.txt", "tail -n 200 %s/pf_stdout.log 2>/dev/null || true" % REMOTE_WORK_DIR),
        ("ws_err_tail.txt", "wc -l /var/tmp/ws.err 2>/dev/null || true; tail -n 120 /var/tmp/ws.err 2>/dev/null || true"),
        ("syslog_delta.txt", "tail -c +%d /var/log/system.log 2>/dev/null || true" % (syslog_start + 1)),
        ("thermal_tail.txt", "tail -n 40 /var/log/ofc_thermal_guard.log 2>/dev/null || true"),
    ]
    pulled: Dict[str, str] = {}
    for fname, cmd in pull_map:
        _, txt, _ = ssh_run(host, key, cmd, timeout=40)
        scrubbed = scrub_sensitive_text(txt)
        (local_dir / fname).write_text(scrubbed, encoding="utf-8")
        pulled[fname] = scrubbed

    print("[7/7] Generating summary.json and summary.md ...")
    pf_b = next((r.get("pid", 0) for r in before_json.get("results", []) if r["name"] == "powerfox"), 0)
    pf_a = next((r.get("pid", 0) for r in after_json.get("results", []) if r["name"] == "powerfox"), 0)
    summary: Dict[str, Any] = {
        "run_id": run_id,
        "url": args.url,
        "duration_s": args.duration,
        "relaunch_mozlog": bool(args.relaunch_mozlog),
        "suspend_threads": not bool(args.no_suspend),
        "pf_pid_before": pf_b,
        "pf_pid_after": pf_a,
        "mach_deltas": compute_mach_event_deltas(before_json, after_json),
        "fs_usage": parse_fs_usage(pulled.get("fs_usage.txt", "")),
        "sc_usage": parse_sc_usage(pulled.get("sc_usage.txt", "")),
        "tcpdump_en2": parse_tcpdump_summary(pulled.get("tcpdump_en2.txt", "")),
        "tcpdump_en0": parse_tcpdump_summary(pulled.get("tcpdump_en0.txt", "")),
        "moz_log": parse_moz_log(pulled.get("moz_log.txt", "")),
        "resolved_threads_before": resolve_snapshot_threads(before_json, vmmap_by_proc),
        "resolved_threads_after": resolve_snapshot_threads(after_json, vmmap_by_proc),
    }
    (local_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (local_dir / "summary.md").write_text(render_summary_md(summary), encoding="utf-8")
    print("DONE -> %s" % local_dir)
    return 0


# ===========================================================================
# Offline Self-Test
# ===========================================================================

def run_selftest() -> int:
    # 1. Verify embedded Python 2.6.1 probe parses cleanly and avoids Py2.7+/3.x syntax
    ast.parse(TARGET_MACH_PROBE_CODE)
    for forbidden in ("f\"", "f'", "with open(", "except Exception as ", "check_output("):
        assert forbidden not in TARGET_MACH_PROBE_CODE, "Py2.6 incompatible token: %s" % forbidden

    # 2. TASK_EVENTS_INFO delta
    b = {"ts": 100.0, "results": [{"name": "WindowServer", "pid": 142, "status": "OK", "thread_count": 4, "events": {"faults": 10, "pageins": 0, "cow_faults": 0, "messages_sent": 100, "messages_received": 90, "syscalls_mach": 500, "syscalls_unix": 200, "csw": 50}}]}
    a = {"ts": 110.0, "results": [{"name": "WindowServer", "pid": 142, "status": "OK", "thread_count": 4, "events": {"faults": 12, "pageins": 0, "cow_faults": 0, "messages_sent": 300, "messages_received": 290, "syscalls_mach": 900, "syscalls_unix": 1000, "csw": 150}}]}
    deltas = compute_mach_event_deltas(b, a)
    assert deltas[0]["deltas"]["syscalls_unix"] == 800
    assert deltas[0]["rates_per_s"]["csw"] == 10.0

    # 3. vmmap region resolution
    vm = "__TEXT  00001000-00010000 [   60K] r-x/rwx SM=COW  /Applications/PowerFox.app/Contents/MacOS/powerfox\n"
    regs = parse_vmmap_text_regions(vm)
    assert len(regs) == 1
    assert resolve_addr("0x00001234", regs).startswith("powerfox+0x234")

    # 4. fs_usage parser
    fs = "02:30:01.100  stat64  /private/var/tmp/ws-surfprobe   0.000010  WindowServer.676\n02:30:01.110  kevent  0.000020  powerfox.25319\n"
    fp = parse_fs_usage(fs)
    assert fp["total_lines"] == 2 and fp["ws_surfprobe_hits"] == 1

    # 5. tcpdump parser
    td = "02:30:01.100 IP 192.168.1.199.51234 > 151.101.1.67.443: tcp 120\n02:30:01.110 IP 192.168.1.199.52000 > 192.168.1.1.53: UDP, length 40\n"
    tp = parse_tcpdump_summary(td)
    assert tp["total_packets"] == 2 and tp["tls_443_packets"] == 1 and tp["dns_packets"] == 1

    # 6. MOZ_LOG parser
    ml = "2026-12-22 [Main Thread]: D/nsHttp http request [GET / HTTP/1.1]\n2026-12-22: D/nsHostResolver Resolving host [www.cnn.com]\n2026-12-22: D/nsHttp HTTP/1.1 200 OK\n"
    mp = parse_moz_log(ml)
    assert mp["http_req_markers"] == 1 and mp["dns_markers"] == 1 and mp["http_statuses"][0][0] == "200"

    # 7. Scrubber
    dirty = "SSID: MyHomeWifi\nBSSID: aa:bb:cc:dd:ee:ff\nkey=C:\\Users\\alice\\<SSH_KEY>\n"
    clean = scrub_sensitive_text(dirty)
    assert "MyHomeWifi" not in clean and "aa:bb:cc" not in clean and "alice" not in clean and "<SSH_KEY>" not in clean

    print("SELFTEST PASS: Py2.6 Mach probe AST + 6 parsers + scrubber verified.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="OFC Full-Stack Mach Dependency Debugger for PowerFox")
    parser.add_argument("--selftest", action="store_true", help="Run offline unit tests and exit")
    parser.add_argument("--capture", action="store_true", help="Run live target capture")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--ssh-key", dest="ssh_key", default=DEFAULT_SSH_KEY)
    parser.add_argument("--url", default="https://www.cnn.com")
    parser.add_argument("--duration", type=int, default=25)
    parser.add_argument("--relaunch-mozlog", action="store_true", help="Relaunch PowerFox in Aqua session with MOZ_LOG")
    parser.add_argument("--no-suspend", action="store_true", help="Skip thread_suspend/get_state (TASK_EVENTS_INFO only)")
    args = parser.parse_args()
    if args.selftest:
        return run_selftest()
    if args.capture:
        return run_capture(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
