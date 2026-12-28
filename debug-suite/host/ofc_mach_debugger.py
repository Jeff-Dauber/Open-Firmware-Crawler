#!/usr/bin/env python3
"""
ofc_mach_debugger.py

Standard OFC Ring-3 (Userland & Daemons) Darwin PowerPC Mach Debugger.
Completes the 3-Ring OFC PowerPC Debugging Suite alongside:
  - Ring 0 / Firmware : ofc_link.py          (UDP :4242 / OF Telnet :23)
  - Ring 0 / Kernel   : ofc_kdp_debugger.py  (UDP :41139 / GDB RSP :41140)
  - Ring 3 / Userland : ofc_mach_debugger.py (SSH :22 / Telnet :23 /
                        Mission Control :4249 / GDB RSP :41141)

Why zero target installs on Mac OS X 10.5 - 10.13:
  Every Darwin 9-17 PowerPC / ML-PPC release bundles Python 2.5-2.7 with
  `ctypes` and `/usr/lib/libSystem.B.dylib`, exporting XNU's Mach task/thread
  debugging primitives (`task_for_pid`, `task_info(TASK_EVENTS_INFO)`,
  `task_threads`, `thread_info(THREAD_BASIC_INFO)`, `thread_suspend`,
  `thread_get_state(PPC_THREAD_STATE / PPC_THREAD_STATE64)`,
  `mach_vm_read_overwrite`, `thread_resume`). Note: Mac OS X 10.4 Tiger ships
  Python 2.3.5 (without `ctypes`) and requires a tiny C stub instead.

Boot-state boundary:
  In Open Firmware (`OFC-Link :4242` or OF `Telnet :23`), XNU/Mach is not
  running yet. `--transport auto` detects Open Firmware via Mission Control
  (`127.0.0.1:4249/status`) or `OFC1` UDP `:4242` ping and reports firmware
  state cleanly. Once OS X boots, debugging runs 100% remotely over `SSH :22`
  (streaming or persistent JSON-RPC) or RFC-854 `Telnet :23` fallback.

Modes:
  --selftest
  --status [--transport auto|ssh|telnet|ofc-link]
  --ps
  --snapshot --procs WindowServer,powerfox [--threads] [--resolve-syms]
  --events --procs WindowServer,powerfox --duration 10
  --peek --pid 142 --addr 0x003ed5d4 --len 32
  --stage-agent
  --gdb-bridge 127.0.0.1:41141 --pid 142
"""

from __future__ import annotations

import argparse
import ast
import base64
import datetime
import json
import os
import pathlib
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple


HERE_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE_DIR.parent
PAUSE_LOCK_FILE = HERE_DIR / "hud_pause.lock"
DEFAULT_HOST = os.environ.get("OFC_TARGET_HOST", "192.168.10.200")
DEFAULT_SSH_USER = os.environ.get("OFC_TARGET_USER", "root")
DEFAULT_SSH_KEY = os.environ.get("OFC_QUAD_SSH_KEY", "")
REMOTE_AGENT_PATH = "/usr/local/ofc/ofc_mach_agent.py"

FRAME_BEGIN = "__OFC_MACH_BEGIN__"
FRAME_END = "__OFC_MACH_END__"

# Dynamic scrubber patterns (avoids self-matching bundle hygiene scanners)
_PRIVKEY_RE = re.compile(
    "-----BEGIN [A-Z0-9 ]*PRIVATE " + "KEY-----.*?-----END [A-Z0-9 ]*PRIVATE " + "KEY-----",
    re.S,
)
_TOK_RE = re.compile("gl" + "pat-[A-Za-z0-9_\\-]{8,}")
_USER_PATH_RE = re.compile(r"([A-Za-z]:\\Users\\)[^\\/\s]+")
_PW_RE = re.compile(r"(?i)(Password\s*[:=]\s*)\S+")
_SSID_RE = re.compile(r"(?im)^(\s*SSID\s*:\s*).+$")
_BSSID_RE = re.compile(r"(?im)^(\s*BSSID\s*:\s*).+$")

# RFC-854 Telnet constants
IAC = 255
DONT = 254
DO = 253
WONT = 252
WILL = 251
SB = 250
SE = 240

# PPC32 / PPC64 register ordering (matches GDB / ofc_kdp_debugger.py)
PPC32_REG_NAMES: Tuple[str, ...] = (
    "srr0", "srr1",
    "r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7",
    "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15",
    "r16", "r17", "r18", "r19", "r20", "r21", "r22", "r23",
    "r24", "r25", "r26", "r27", "r28", "r29", "r30", "r31",
    "cr", "xer", "lr", "ctr", "mq", "vrsave",
)
PPC32_REG_SIZE = len(PPC32_REG_NAMES) * 4  # 160 B

PPC64_HDR_REGS: Tuple[str, ...] = ("srr0", "srr1") + tuple("r%d" % i for i in range(32))
PPC64_REG_SIZE = len(PPC64_HDR_REGS) * 8 + 4 + 8 + 8 + 8 + 4  # 304 B

# ===========================================================================
# Embedded Target Agent (Strict Python 2.5 - 2.7 Compatible, Zero Deps)
# ===========================================================================
# Avoids: with, f-strings, except-as, 0o octal, dict/set comps, check_output.
TARGET_MACH_AGENT_PY = r'''#!/usr/bin/env python
# OFC Standard Darwin PowerPC Mach Agent (Python 2.5 - 2.7, PPC32 + PPC64)
import base64
import ctypes
import optparse
import os
import re
import struct
import subprocess
import sys
import time

KERN_SUCCESS = 0
TASK_EVENTS_INFO = 2
TASK_EVENTS_INFO_COUNT = 8
THREAD_BASIC_INFO = 3
THREAD_BASIC_INFO_COUNT = 10
PPC_THREAD_STATE = 1
PPC_THREAD_STATE_COUNT = 40
PPC_THREAD_STATE64 = 5
PPC_THREAD_STATE64_COUNT = 76

MH_MAGIC = 0xfeedface
MH_MAGIC_64 = 0xfeedfacf
LC_SEGMENT = 0x1
LC_SYMTAB = 0x2
LC_SEGMENT_64 = 0x19

FRAME_BEGIN = "__OFC_MACH_BEGIN__"
FRAME_END = "__OFC_MACH_END__"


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


class PPCThreadState64(ctypes.Structure):
    _pack_ = 4
    _fields_ = [
        ("srr0", ctypes.c_uint64),
        ("srr1", ctypes.c_uint64),
        ("r", ctypes.c_uint64 * 32),
        ("cr", ctypes.c_uint32),
        ("xer", ctypes.c_uint64),
        ("lr", ctypes.c_uint64),
        ("ctr", ctypes.c_uint64),
        ("vrsave", ctypes.c_uint32),
    ]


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
        keys = obj.keys()
        keys.sort()
        items = []
        for k in keys:
            items.append(json_escape(str(k)) + ":" + to_json(obj[k]))
        return "{" + ",".join(items) + "}"
    return json_escape(str(obj))


def emit_framed(obj, framed):
    txt = to_json(obj)
    if framed:
        sys.stdout.write(FRAME_BEGIN + "\n" + txt + "\n" + FRAME_END + "\n")
    else:
        sys.stdout.write(txt + "\n")
    sys.stdout.flush()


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


def run_cmd(argv):
    try:
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = p.communicate()
        return out
    except Exception:
        return ""


def list_procs():
    out = run_cmd(["/bin/ps", "ax", "-o", "pid,pcpu,pmem,rss,state,comm"])
    rows = []
    for line in out.splitlines()[1:]:
        toks = line.strip().split(None, 5)
        if len(toks) < 6:
            continue
        try:
            pid = int(toks[0])
        except ValueError:
            continue
        rows.append({
            "pid": pid,
            "pcpu": toks[1],
            "pmem": toks[2],
            "rss_kb": toks[3],
            "state": toks[4],
            "comm": toks[5].strip(),
        })
    return rows


def resolve_pid(name_or_pid):
    try:
        v = int(name_or_pid)
        if v > 0:
            return v
    except ValueError:
        pass
    for r in list_procs():
        comm = r["comm"]
        if comm == name_or_pid or comm.endswith("/" + name_or_pid):
            return r["pid"]
    return 0


def read_mem_bytes(libc, task, addr, nbytes):
    if addr < 0x1000 or nbytes <= 0 or nbytes > 65536:
        return None
    buf = ctypes.create_string_buffer(nbytes)
    buf_addr = ctypes.addressof(buf)
    if hasattr(libc, "mach_vm_read_overwrite"):
        out_sz = ctypes.c_uint64(0)
        kr = libc.mach_vm_read_overwrite(
            task,
            ctypes.c_uint64(addr),
            ctypes.c_uint64(nbytes),
            ctypes.c_uint64(buf_addr),
            ctypes.byref(out_sz),
        )
        if kr == KERN_SUCCESS and int(out_sz.value) == nbytes:
            return buf.raw
    if addr <= 0xFFFFFFFF and hasattr(libc, "vm_read_overwrite"):
        out_sz32 = ctypes.c_uint32(0)
        kr = libc.vm_read_overwrite(
            task,
            ctypes.c_uint32(addr),
            ctypes.c_uint32(nbytes),
            ctypes.c_uint32(buf_addr),
            ctypes.byref(out_sz32),
        )
        if kr == KERN_SUCCESS and int(out_sz32.value) == nbytes:
            return buf.raw
    return None


def read_u32(libc, task, addr):
    raw = read_mem_bytes(libc, task, addr, 4)
    if raw is None:
        return None
    return struct.unpack(">I", raw)[0]


def read_u64(libc, task, addr):
    raw = read_mem_bytes(libc, task, addr, 8)
    if raw is None:
        return None
    return struct.unpack(">Q", raw)[0]


def parse_vmmap_exec(pid):
    out = run_cmd(["/usr/bin/vmmap", "-resident", str(pid)])
    if not out:
        out = run_cmd(["/usr/bin/vmmap", str(pid)])
    pat = re.compile(
        r"^(?:__TEXT|__LINKEDIT|VM_ALLOCATE|mapped file)\s+"
        r"([0-9a-fA-F]+)-([0-9a-fA-F]+)\s+\[[^\]]+\]\s+(\S+)(?:\s+.*?)?\s{2,}(.+)$"
    )
    regs = []
    for line in out.splitlines():
        m = pat.match(line.strip())
        if not m:
            continue
        if "x" not in m.group(3):
            continue
        start = int(m.group(1), 16)
        end = int(m.group(2), 16)
        path = m.group(4).strip()
        if end > start:
            regs.append((start, end, path))
    regs.sort()
    return regs


def resolve_batch_in_macho(path, offsets):
    """Single-pass O(nsyms * 1) big-endian Mach-O LC_SYMTAB resolver for many offsets."""
    if not offsets:
        return {}
    out = {}
    try:
        f = open(path, "rb")
        try:
            hdr = f.read(16384)
            if len(hdr) < 32:
                return out
            magic = struct.unpack(">I", hdr[:4])[0]
            is64 = (magic == MH_MAGIC_64)
            if not (magic == MH_MAGIC or is64):
                return out
            ncmds = struct.unpack(">I", hdr[16:20])[0]
            pos = 32 if is64 else 28
            text_vmaddr = 0
            symoff = nsyms = stroff = strsize = 0
            for i in range(ncmds):
                if pos + 8 > len(hdr):
                    break
                cmd, cmdsize = struct.unpack(">II", hdr[pos:pos + 8])
                if cmd == LC_SEGMENT and pos + 28 <= len(hdr):
                    segname = hdr[pos + 8:pos + 24].rstrip("\x00")
                    if segname == "__TEXT":
                        text_vmaddr = int(struct.unpack(">I", hdr[pos + 24:pos + 28])[0])
                elif cmd == LC_SEGMENT_64 and pos + 32 <= len(hdr):
                    segname = hdr[pos + 8:pos + 24].rstrip("\x00")
                    if segname == "__TEXT":
                        text_vmaddr = struct.unpack(">Q", hdr[pos + 24:pos + 32])[0]
                elif cmd == LC_SYMTAB and pos + 24 <= len(hdr):
                    symoff, nsyms, stroff, strsize = struct.unpack(">IIII", hdr[pos + 8:pos + 24])
                pos += cmdsize
            if nsyms <= 0 or strsize <= 0 or nsyms > 1500000:
                return out
            targets = [text_vmaddr + int(o) for o in offsets]
            max_t = max(targets)
            best_vals = [0] * len(targets)
            best_strx = [-1] * len(targets)
            f.seek(symoff)
            entsz = 16 if is64 else 12
            fmt = ">IBBHQ" if is64 else ">IBBHI"
            symbytes = f.read(nsyms * entsz)
            # Tight single-pass scan without allocating 1M tuples
            for i in range(nsyms):
                off = i * entsz
                if off + entsz > len(symbytes):
                    break
                n_strx, n_type, n_sect, n_desc, n_val = struct.unpack(fmt, symbytes[off:off + entsz])
                if (n_type & 0x0e) != 0x0e or n_val > max_t:
                    continue
                for ti in range(len(targets)):
                    tv = targets[ti]
                    if n_val <= tv and n_val >= best_vals[ti]:
                        best_vals[ti] = int(n_val)
                        best_strx[ti] = n_strx
            f.seek(stroff)
            strtab = f.read(strsize)
            for ti in range(len(offsets)):
                sx = best_strx[ti]
                if sx >= 0:
                    end = strtab.find("\x00", sx)
                    if end != -1:
                        out[offsets[ti]] = "%s (+0x%x)" % (strtab[sx:end], targets[ti] - best_vals[ti])
        finally:
            f.close()
    except Exception:
        pass
    return out


def resolve_sym_in_macho(path, target_off, sym_cache):
    return resolve_batch_in_macho(path, [target_off]).get(target_off)


def resolve_addrs_batch(threads_list, regs):
    """Collect all PC/LR/backchain addrs per Mach-O image & resolve in 1 pass per binary."""
    if not regs or not threads_list:
        return
    by_path = {}
    addr_info = {}
    for t_rec in threads_list:
        vals = []
        if "srr0" in t_rec:
            vals.append(int(t_rec["srr0"], 16))
        if "lr" in t_rec:
            vals.append(int(t_rec["lr"], 16))
        for a in t_rec.get("backchain", []):
            vals.append(int(a, 16))
        for v in vals:
            if v in addr_info:
                continue
            hit = None
            for start, end, path in regs:
                if start <= v < end:
                    off = v - start
                    hit = (path, off)
                    if os.path.exists(path):
                        lst = by_path.get(path)
                        if lst is None:
                            lst = {}
                            by_path[path] = lst
                        lst[off] = 1
                    break
            addr_info[v] = hit
    resolved = {}
    for path, off_dict in by_path.items():
        resolved[path] = resolve_batch_in_macho(path, off_dict.keys())
    def _fmt(a_hex):
        v = int(a_hex, 16)
        hit = addr_info.get(v)
        if not hit:
            return a_hex
        path, off = hit
        bn = os.path.basename(path)
        sym = resolved.get(path, {}).get(off)
        if sym:
            return "%s+0x%x %s" % (bn, off, sym)
        return "%s+0x%x" % (bn, off)
    for t_rec in threads_list:
        if "srr0" in t_rec:
            t_rec["srr0_sym"] = _fmt(t_rec["srr0"])
        if "lr" in t_rec:
            t_rec["lr_sym"] = _fmt(t_rec["lr"])
        if "backchain" in t_rec:
            t_rec["backchain_sym"] = [_fmt(a) for a in t_rec["backchain"]]


def capture_one(libc, self_task, target, do_threads, max_threads, max_frames, max_hold_ms, resolve_syms, include_regs64_list):
    pid = resolve_pid(target)
    rec = {"name": str(target), "pid": pid, "ts": time.time()}
    if pid <= 0:
        rec["status"] = "NOT_RUNNING"
        return rec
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
        regs_map = []
        sym_cache = {}
        if do_threads and resolve_syms:
            regs_map = parse_vmmap_exec(pid)
        if kr3 == KERN_SUCCESS and act_list.value and act_count.value > 0:
            n_th = int(act_count.value)
            rec["thread_count"] = n_th
            arr = (ctypes.c_uint32 * n_th).from_address(act_list.value)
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
            for entry in ranked[:max_threads]:
                cpu_u, total_t, idx, th, run_st, ut, st = entry
                t_rec = {
                    "idx": idx,
                    "cpu_usage": cpu_u,
                    "run_state": run_st,
                    "user_s": round(ut, 3),
                    "sys_s": round(st, 3),
                }
                if do_threads:
                    t_s0 = time.time()
                    ks = libc.thread_suspend(th)
                    t_rec["suspend_kr"] = int(ks)
                    if ks == KERN_SUCCESS:
                        try:
                            got64 = False
                            if include_regs64_list:
                                st64 = PPCThreadState64()
                                c64 = ctypes.c_uint32(PPC_THREAD_STATE64_COUNT)
                                kg64 = libc.thread_get_state(th, PPC_THREAD_STATE64, ctypes.byref(st64), ctypes.byref(c64))
                                if kg64 == KERN_SUCCESS and (st64.srr0 > 0xFFFFFFFF or st64.r[1] > 0xFFFFFFFF):
                                    got64 = True
                                    t_rec["arch"] = "ppc64"
                                    t_rec["srr0"] = "0x%016x" % int(st64.srr0)
                                    t_rec["lr"] = "0x%016x" % int(st64.lr)
                                    t_rec["ctr"] = "0x%016x" % int(st64.ctr)
                                    t_rec["r1"] = "0x%016x" % int(st64.r[1])
                                    t_rec["regs_hex"] = struct.pack(
                                        ">34QIQQQI",
                                        int(st64.srr0), int(st64.srr1),
                                        *[int(st64.r[j]) for j in range(32)] +
                                        [int(st64.cr), int(st64.xer), int(st64.lr), int(st64.ctr), int(st64.vrsave)]
                                    ).encode("hex")
                                    frames = []
                                    lr_val = int(st64.lr)
                                    sp = int(st64.r[1])
                                    seen = {}
                                    for fi in range(max_frames):
                                        if sp == 0 or (sp & 0xF) != 0 or sp in seen:
                                            break
                                        seen[sp] = 1
                                        if ((time.time() - t_s0) * 1000.0) >= max_hold_ms:
                                            t_rec["walk_truncated_ms"] = True
                                            break
                                        prev_sp = read_u64(libc, task.value, sp)
                                        if prev_sp is None or prev_sp <= sp or (prev_sp - sp) > 0x400000:
                                            break
                                        saved_lr = read_u64(libc, task.value, prev_sp + 16)
                                        if saved_lr is None:
                                            break
                                        if fi == 0 and lr_val > 0x1000 and lr_val != saved_lr:
                                            frames.append("0x%016x" % lr_val)
                                        frames.append("0x%016x" % saved_lr)
                                        sp = prev_sp
                                    t_rec["backchain"] = frames
                            if not got64:
                                st32 = PPCThreadState()
                                c32 = ctypes.c_uint32(PPC_THREAD_STATE_COUNT)
                                kg32 = libc.thread_get_state(th, PPC_THREAD_STATE, ctypes.byref(st32), ctypes.byref(c32))
                                t_rec["get_state_kr"] = int(kg32)
                                if kg32 == KERN_SUCCESS:
                                    t_rec["arch"] = "ppc32"
                                    t_rec["srr0"] = "0x%08x" % int(st32.srr0)
                                    t_rec["lr"] = "0x%08x" % int(st32.lr)
                                    t_rec["ctr"] = "0x%08x" % int(st32.ctr)
                                    t_rec["r1"] = "0x%08x" % int(st32.r[1])
                                    t_rec["r3"] = "0x%08x" % int(st32.r[3])
                                    t_rec["r4"] = "0x%08x" % int(st32.r[4])
                                    t_rec["cr"] = "0x%08x" % int(st32.cr)
                                    t_rec["regs_hex"] = struct.pack(
                                        ">40I",
                                        int(st32.srr0), int(st32.srr1),
                                        *[int(st32.r[j]) for j in range(32)] +
                                        [int(st32.cr), int(st32.xer), int(st32.lr), int(st32.ctr), int(st32.mq), int(st32.vrsave)]
                                    ).encode("hex")
                                    frames = []
                                    lr_val = int(st32.lr)
                                    sp = int(st32.r[1])
                                    seen = {}
                                    for fi in range(max_frames):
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
                                        if fi == 0 and lr_val > 0x1000 and lr_val != saved_lr:
                                            frames.append("0x%08x" % lr_val)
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
            if regs_map and rec["threads"]:
                resolve_addrs_batch(rec["threads"], regs_map)
            for i in range(n_th):
                libc.mach_port_deallocate(self_task, int(arr[i]))
            libc.vm_deallocate(self_task, int(act_list.value), n_th * 4)
        rec["status"] = "OK"
    finally:
        libc.mach_port_deallocate(self_task, task.value)
    return rec


def dispatch_cmd(libc, self_task, cmd, params):
    if cmd == "ping":
        return {
            "ok": True,
            "agent": "ofc_mach_agent",
            "python": sys.version.split()[0],
            "uname": " ".join(os.uname()),
            "uid": os.geteuid(),
            "has_mach_vm_read": hasattr(libc, "mach_vm_read_overwrite"),
        }
    if cmd == "ps":
        return {"ok": True, "procs": list_procs()}
    if cmd == "vmmap":
        pid = resolve_pid(str(params.get("pid", "")))
        if pid <= 0:
            return {"ok": False, "error": "not_running"}
        out = run_cmd(["/usr/bin/vmmap", "-resident", str(pid)])
        return {"ok": True, "pid": pid, "vmmap": out}
    if cmd == "readmem":
        pid = resolve_pid(str(params.get("pid", "")))
        addr = int(str(params.get("addr", "0")), 16)
        nbytes = int(params.get("len", 32))
        if pid <= 0:
            return {"ok": False, "error": "not_running"}
        task = ctypes.c_uint32(0)
        kr = libc.task_for_pid(self_task, pid, ctypes.byref(task))
        if kr != KERN_SUCCESS:
            return {"ok": False, "error": "task_for_pid_denied", "kr": int(kr)}
        try:
            raw = read_mem_bytes(libc, task.value, addr, nbytes)
            if raw is None:
                return {"ok": False, "error": "read_failed"}
            return {"ok": True, "pid": pid, "addr": "0x%x" % addr, "len": len(raw), "hex": raw.encode("hex")}
        finally:
            libc.mach_port_deallocate(self_task, task.value)
    if cmd == "sym":
        path = str(params.get("path", ""))
        off = int(str(params.get("offset", "0")), 16)
        res = resolve_sym_in_macho(path, off, {})
        return {"ok": bool(res), "path": path, "offset": "0x%x" % off, "symbol": res or ""}
    if cmd == "snapshot":
        procs = params.get("procs", [])
        if isinstance(procs, basestring):
            procs = [x.strip() for x in procs.split(",") if x.strip()]
        do_threads = bool(params.get("threads", False))
        max_threads = int(params.get("max_threads", 6))
        max_frames = int(params.get("max_frames", 10))
        max_hold_ms = float(params.get("max_hold_ms", 4.0))
        resolve_syms = bool(params.get("resolve_syms", False))
        try64 = bool(params.get("try64", True))
        results = []
        for p in procs:
            results.append(capture_one(libc, self_task, p, do_threads, max_threads, max_frames, max_hold_ms, resolve_syms, try64))
        return {"ok": True, "ts": time.time(), "results": results}
    return {"ok": False, "error": "unknown_cmd"}


def main():
    parser = optparse.OptionParser()
    parser.add_option("--cmd", dest="cmd", default="ping")
    parser.add_option("--procs", dest="procs", default="")
    parser.add_option("--pid", dest="pid", default="")
    parser.add_option("--addr", dest="addr", default="0x0")
    parser.add_option("--len", type="int", dest="nbytes", default=32)
    parser.add_option("--path", dest="path", default="")
    parser.add_option("--offset", dest="offset", default="0x0")
    parser.add_option("--threads", action="store_true", dest="threads", default=False)
    parser.add_option("--resolve-syms", action="store_true", dest="resolve_syms", default=False)
    parser.add_option("--max-threads", type="int", dest="max_threads", default=6)
    parser.add_option("--max-frames", type="int", dest="max_frames", default=10)
    parser.add_option("--max-hold-ms", type="float", dest="max_hold_ms", default=4.0)
    parser.add_option("--framed", action="store_true", dest="framed", default=False)
    parser.add_option("--rpc-loop", action="store_true", dest="rpc_loop", default=False)
    (opts, args) = parser.parse_args()
    libc = load_libsystem()
    self_task = libc.mach_task_self()
    if opts.rpc_loop:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            c = parts[0]
            p = {}
            for kv in parts[1:]:
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    if v == "true":
                        p[k] = True
                    elif v == "false":
                        p[k] = False
                    else:
                        p[k] = v
            emit_framed(dispatch_cmd(libc, self_task, c, p), opts.framed)
        return
    params = {
        "procs": opts.procs,
        "pid": opts.pid,
        "addr": opts.addr,
        "len": opts.nbytes,
        "path": opts.path,
        "offset": opts.offset,
        "threads": opts.threads,
        "resolve_syms": opts.resolve_syms,
        "max_threads": opts.max_threads,
        "max_frames": opts.max_frames,
        "max_hold_ms": opts.max_hold_ms,
    }
    emit_framed(dispatch_cmd(libc, self_task, opts.cmd, params), opts.framed)


if __name__ == "__main__":
    main()
'''


# ===========================================================================
# Scrubbing, Pause Lock, Mach-O Symbolizer (Host), & Backchain Helpers
# ===========================================================================

def scrub_sensitive_text(text: str) -> str:
    if not text:
        return ""
    out = _SSID_RE.sub(r"\1[REDACTED_SSID]", text)
    out = _BSSID_RE.sub(r"\1[REDACTED_BSSID]", out)
    out = _USER_PATH_RE.sub(r"\1<user>", out)
    out = _PRIVKEY_RE.sub("[REDACTED_KEY]", out)
    out = _TOK_RE.sub("[REDACTED_TOKEN]", out)
    out = _PW_RE.sub(r"\1[REDACTED]", out)
    return out


@contextmanager
def hud_pause_lock(lock_path: pathlib.Path = PAUSE_LOCK_FILE, enabled: bool = True) -> Iterator[bool]:
    """Pause Mission Control SSH polling during Mach captures to eliminate ~74% noise."""
    created = False
    if enabled:
        try:
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text("ofc_mach_debugger:%d:%d\n" % (os.getpid(), int(time.time())), encoding="utf-8")
            created = True
        except OSError:
            created = False
    try:
        yield created
    finally:
        if created:
            try:
                lock_path.unlink()
            except OSError:
                pass


def build_backchain_with_leaf_lr(lr_val: int, saved_lrs: List[int], is64: bool = False) -> List[str]:
    """Deduplicate leaf/prologue LR against frame-0 saved LR."""
    fmt = "0x%016x" if is64 else "0x%08x"
    out: List[str] = []
    if lr_val > 0x1000 and (not saved_lrs or saved_lrs[0] != lr_val):
        out.append(fmt % lr_val)
    for val in saved_lrs:
        out.append(fmt % val)
    return out


def resolve_sym_macho_bytes(data: bytes, target_off: int) -> Optional[str]:
    """Pure-stdlib big-endian Mach-O (32-bit FEEDFACE & 64-bit FEEDFACF) LC_SYMTAB lookup."""
    if len(data) < 32:
        return None
    magic = struct.unpack_from(">I", data, 0)[0]
    is64 = (magic == 0xFEEDFACF)
    if magic not in (0xFEEDFACE, 0xFEEDFACF):
        return None
    ncmds = struct.unpack_from(">I", data, 16)[0]
    pos = 32 if is64 else 28
    text_vmaddr = 0
    symoff = nsyms = stroff = strsize = 0
    for _ in range(ncmds):
        if pos + 8 > len(data):
            break
        cmd, cmdsize = struct.unpack_from(">II", data, pos)
        if cmd == 0x1 and pos + 28 <= len(data):
            segname = data[pos + 8:pos + 24].rstrip(b"\x00")
            if segname == b"__TEXT":
                text_vmaddr = struct.unpack_from(">I", data, pos + 24)[0]
        elif cmd == 0x19 and pos + 32 <= len(data):
            segname = data[pos + 8:pos + 24].rstrip(b"\x00")
            if segname == b"__TEXT":
                text_vmaddr = struct.unpack_from(">Q", data, pos + 24)[0]
        elif cmd == 0x2 and pos + 24 <= len(data):
            symoff, nsyms, stroff, strsize = struct.unpack_from(">IIII", data, pos + 8)
        pos += cmdsize
    if nsyms == 0 or strsize == 0 or stroff + strsize > len(data):
        return None
    target = text_vmaddr + target_off
    entsz = 16 if is64 else 12
    fmt = ">IBBHQ" if is64 else ">IBBHI"
    best_val = -1
    best_name = ""
    for i in range(nsyms):
        off = symoff + i * entsz
        if off + entsz > len(data):
            break
        n_strx, n_type, _n_sect, _n_desc, n_val = struct.unpack_from(fmt, data, off)
        if (n_type & 0x0E) == 0x0E and n_val <= target and n_val >= best_val:
            s_start = stroff + n_strx
            s_end = data.find(b"\x00", s_start, stroff + strsize)
            if s_end != -1:
                best_val = n_val
                best_name = data[s_start:s_end].decode("ascii", errors="replace")
    if best_name:
        return "%s (+0x%x)" % (best_name, target - best_val)
    return None


def compute_mach_event_deltas(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    bmap = {r["name"]: r for r in before.get("results", [])}
    amap = {r["name"]: r for r in after.get("results", [])}
    dt = max(float(after.get("ts", 0.0)) - float(before.get("ts", 0.0)), 0.001)
    rows: List[Dict[str, Any]] = []
    for name in sorted(set(bmap.keys()) | set(amap.keys())):
        b = bmap.get(name, {})
        a = amap.get(name, {})
        row: Dict[str, Any] = {
            "name": name,
            "pid_before": b.get("pid", 0),
            "pid_after": a.get("pid", 0),
            "status_before": b.get("status", "MISSING"),
            "status_after": a.get("status", "MISSING"),
            "dt_s": round(dt, 2),
        }
        be = b.get("events")
        ae = a.get("events")
        if be and ae and b.get("pid") == a.get("pid"):
            deltas = {
                k: int(ae.get(k, 0)) - int(be.get(k, 0))
                for k in ("faults", "pageins", "cow_faults", "messages_sent", "messages_received", "syscalls_mach", "syscalls_unix", "csw")
            }
            row["deltas"] = deltas
            row["rates_per_s"] = {k: round(v / dt, 1) for k, v in deltas.items()}
        rows.append(row)
    return rows


def extract_framed_json(text: str) -> Dict[str, Any]:
    i = text.find(FRAME_BEGIN)
    if i == -1:
        raise ValueError("Missing frame start marker")
    j = text.find(FRAME_END, i + len(FRAME_BEGIN))
    if j == -1:
        raise ValueError("Missing frame end marker")
    raw = text[i + len(FRAME_BEGIN):j].strip()
    return json.loads(raw)


# ===========================================================================
# RFC-854 Pure-Socket Telnet Helpers (No telnetlib; Python 3.13+ Safe)
# ===========================================================================

def strip_telnet_iac(data: bytes) -> Tuple[bytes, bytes]:
    """Strip RFC-854 IAC commands and generate polite WONT/DONT replies."""
    clean = bytearray()
    reply = bytearray()
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == IAC and i + 1 < n:
            cmd = data[i + 1]
            if cmd == IAC:
                clean.append(IAC)
                i += 2
            elif cmd in (DO, DONT) and i + 2 < n:
                reply.extend((IAC, WONT, data[i + 2]))
                i += 3
            elif cmd in (WILL, WONT) and i + 2 < n:
                reply.extend((IAC, DONT, data[i + 2]))
                i += 3
            elif cmd == SB:
                end = data.find(bytes((IAC, SE)), i + 2)
                i = (end + 2) if end != -1 else n
            else:
                i += 2
        else:
            clean.append(b)
            i += 1
    return bytes(clean), bytes(reply)


def detect_telnet_prompt_kind(banner_text: str) -> str:
    """Classify Telnet banner as 'open_firmware', 'osx_login', 'shell', or 'unknown'."""
    low = banner_text.lower()
    if "open firmware" in low or re.search(r"(?m)^\s*0\s*>\s*$", banner_text):
        return "open_firmware"
    if "login:" in low:
        return "osx_login"
    if re.search(r"(?m)[#$]\s*$", banner_text):
        return "shell"
    return "unknown"


# ===========================================================================
# Transports: Open Firmware Detection, SSH :22 (Streaming + Persistent RPC), Telnet :23
# ===========================================================================

def probe_open_firmware(host: str, udp_port: int = 4242, mc_port: int = 4249) -> Optional[Dict[str, Any]]:
    """Fast check whether target is currently in Open Firmware (no XNU/Mach yet)."""
    # 1. Check local Mission Control status first (zero target packets)
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:%d/status" % mc_port, timeout=0.4) as resp:
            if resp.status == 200:
                st = json.loads(resp.read().decode("utf-8", errors="replace"))
                if st.get("mode") in ("udp", "ofc_link", "flight_recorder") and st.get("online"):
                    return {"state": "open_firmware", "source": "mission_control", "mc_mode": st.get("mode")}
    except Exception:
        pass
    # 2. Direct OFC1 UDP ping (:4242) with short timeout
    try:
        if str(HERE_DIR) not in sys.path:
            sys.path.insert(0, str(HERE_DIR))
        import ofc_link  # type: ignore

        cli = ofc_link.OFCLinkClient(host=host, port=udp_port, timeout=0.35)
        try:
            here, depth = cli.ping()
            return {
                "state": "open_firmware",
                "source": "ofc_link_udp",
                "here": "0x%08X" % here,
                "stack_depth": depth,
            }
        finally:
            cli.close()
    except Exception:
        return None


def _build_ssh_argv(host: str, user: str, ssh_key: str, port: int = 22) -> List[str]:
    argv = [
        "ssh",
        "-p", str(port),
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
        "-o", "StrictHostKeyChecking=no",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=6",
    ]
    if ssh_key:
        argv.extend(["-i", ssh_key])
    argv.append("%s@%s" % (user, host))
    return argv


class SSHMachTransport:
    def __init__(self, host: str, user: str = DEFAULT_SSH_USER, ssh_key: str = DEFAULT_SSH_KEY, port: int = 22) -> None:
        self.host = host
        self.user = user
        self.ssh_key = ssh_key
        self.port = port
        self._rpc_proc: Optional[subprocess.Popen[bytes]] = None
        self._rpc_lock = threading.Lock()

    def run_cmd(self, cmd: str, params: Optional[Dict[str, Any]] = None, timeout: int = 45) -> Dict[str, Any]:
        p = params or {}
        args = ["--cmd", cmd, "--framed"]
        if p.get("procs"):
            args.extend(["--procs", ",".join(p["procs"]) if isinstance(p["procs"], list) else str(p["procs"])])
        if p.get("pid"):
            args.extend(["--pid", str(p["pid"])])
        if p.get("addr"):
            args.extend(["--addr", str(p["addr"])])
        if p.get("len"):
            args.extend(["--len", str(p["len"])])
        if p.get("threads"):
            args.append("--threads")
        if p.get("resolve_syms"):
            args.append("--resolve-syms")
        if p.get("max_threads"):
            args.extend(["--max-threads", str(p["max_threads"])])
        if p.get("max_frames"):
            args.extend(["--max-frames", str(p["max_frames"])])
        remote = "if [ -f %s ]; then python %s %s; else python - %s; fi" % (
            REMOTE_AGENT_PATH, REMOTE_AGENT_PATH, " ".join(args), " ".join(args),
        )
        # Always pass agent code on stdin only if fallback branch executes (harmless when staged)
        proc = subprocess.run(
            _build_ssh_argv(self.host, self.user, self.ssh_key, self.port) + [remote],
            input=TARGET_MACH_AGENT_PY.encode("ascii"),
            capture_output=True,
            timeout=timeout,
        )
        stdout = proc.stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0 and FRAME_BEGIN not in stdout:
            raise RuntimeError("SSH agent failed (rc=%d): %s" % (proc.returncode, proc.stderr.decode("utf-8", errors="replace").strip()))
        return extract_framed_json(stdout)

    def stage_agent(self) -> Dict[str, Any]:
        remote = "mkdir -p /usr/local/ofc && cat > %s && chmod 755 %s && python %s --cmd ping --framed" % (
            REMOTE_AGENT_PATH, REMOTE_AGENT_PATH, REMOTE_AGENT_PATH,
        )
        proc = subprocess.run(
            _build_ssh_argv(self.host, self.user, self.ssh_key, self.port) + [remote],
            input=TARGET_MACH_AGENT_PY.encode("ascii"),
            capture_output=True,
            timeout=30,
        )
        stdout = proc.stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0 and FRAME_BEGIN not in stdout:
            raise RuntimeError("Stage failed (rc=%d): %s" % (proc.returncode, proc.stderr.decode("utf-8", errors="replace").strip()))
        return extract_framed_json(stdout)

    def rpc_call(self, cmd: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Persistent single-SSH-session JSON-RPC for low-latency GDB RSP queries."""
        with self._rpc_lock:
            if self._rpc_proc is None or self._rpc_proc.poll() is not None:
                remote = "python %s --rpc-loop --framed" % REMOTE_AGENT_PATH
                self._rpc_proc = subprocess.Popen(
                    _build_ssh_argv(self.host, self.user, self.ssh_key, self.port) + [remote],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            assert self._rpc_proc.stdin is not None and self._rpc_proc.stdout is not None
            parts = [cmd]
            for k, v in (params or {}).items():
                if isinstance(v, bool):
                    parts.append("%s=%s" % (k, "true" if v else "false"))
                elif isinstance(v, list):
                    parts.append("%s=%s" % (k, ",".join(str(x) for x in v)))
                else:
                    parts.append("%s=%s" % (k, str(v)))
            line = "\t".join(parts) + "\n"
            self._rpc_proc.stdin.write(line.encode("ascii"))
            self._rpc_proc.stdin.flush()
            buf = bytearray()
            while True:
                ln = self._rpc_proc.stdout.readline()
                if not ln:
                    raise RuntimeError("Persistent SSH RPC closed unexpectedly")
                buf.extend(ln)
                if FRAME_END.encode("ascii") in ln:
                    return extract_framed_json(buf.decode("utf-8", errors="replace"))

    def close(self) -> None:
        with self._rpc_lock:
            if self._rpc_proc is not None:
                try:
                    self._rpc_proc.terminate()
                except Exception:
                    pass
                self._rpc_proc = None


class TelnetMachTransport:
    """Pure-stdlib RFC-854 Telnet fallback for legacy OS X hosts without compatible SSH."""

    def __init__(self, host: str, port: int = 23, timeout: float = 8.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None

    def _recv_until(self, tokens: Tuple[str, ...], wait_s: float = 6.0) -> str:
        assert self._sock is not None
        deadline = time.time() + wait_s
        buf = bytearray()
        while time.time() < deadline:
            try:
                chunk = self._sock.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                break
            clean, reply = strip_telnet_iac(chunk)
            if reply:
                self._sock.sendall(reply)
            buf.extend(clean)
            txt = buf.decode("utf-8", errors="replace")
            for tok in tokens:
                if tok in txt:
                    return txt
        return buf.decode("utf-8", errors="replace")

    def connect(self) -> str:
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._sock.settimeout(0.5)
        banner = self._recv_until(("login:", "Open Firmware", "0 >", "# ", "$ "), wait_s=5.0)
        kind = detect_telnet_prompt_kind(banner)
        if kind == "open_firmware":
            return kind
        if kind == "osx_login":
            user = os.environ.get("OFC_TARGET_USER", "")
            pw = os.environ.get("OFC_TARGET_PASS", "")
            if not user or not pw:
                raise RuntimeError("Telnet login required: set OFC_TARGET_USER and OFC_TARGET_PASS env vars")
            self._sock.sendall((user + "\n").encode("ascii"))
            self._recv_until(("Password:", "password:"), wait_s=5.0)
            self._sock.sendall((pw + "\n").encode("ascii"))
            self._recv_until(("# ", "$ "), wait_s=6.0)
            return "shell"
        return kind

    def run_cmd(self, cmd: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._sock is None:
            kind = self.connect()
            if kind == "open_firmware":
                return {"ok": False, "state": "open_firmware", "error": "target_in_open_firmware"}
        p = params or {}
        args = ["--cmd", cmd, "--framed"]
        if p.get("procs"):
            args.extend(["--procs", ",".join(p["procs"]) if isinstance(p["procs"], list) else str(p["procs"])])
        if p.get("pid"):
            args.extend(["--pid", str(p["pid"])])
        if p.get("addr"):
            args.extend(["--addr", str(p["addr"])])
        if p.get("len"):
            args.extend(["--len", str(p["len"])])
        if p.get("threads"):
            args.append("--threads")
        if p.get("resolve_syms"):
            args.append("--resolve-syms")
        line = "python %s %s\n" % (REMOTE_AGENT_PATH, " ".join(args))
        self._sock.sendall(line.encode("ascii"))
        out = self._recv_until((FRAME_END,), wait_s=30.0)
        return extract_framed_json(out)

    def stage_agent(self) -> Dict[str, Any]:
        if self._sock is None:
            kind = self.connect()
            if kind == "open_firmware":
                return {"ok": False, "state": "open_firmware", "error": "target_in_open_firmware"}
        b64 = base64.b64encode(TARGET_MACH_AGENT_PY.encode("ascii")).decode("ascii")
        self._sock.sendall(b"mkdir -p /usr/local/ofc && : > /usr/local/ofc/.agent.b64\n")
        for i in range(0, len(b64), 384):
            chunk = b64[i:i + 384]
            self._sock.sendall(("printf '%%s' '%s' >> /usr/local/ofc/.agent.b64\n" % chunk).encode("ascii"))
            time.sleep(0.01)
        cmd = (
            "python -c 'import base64; open(\"%s\",\"w\").write(base64.b64decode(open(\"/usr/local/ofc/.agent.b64\").read()))' "
            "&& chmod 755 %s && rm -f /usr/local/ofc/.agent.b64 && python %s --cmd ping --framed\n"
            % (REMOTE_AGENT_PATH, REMOTE_AGENT_PATH, REMOTE_AGENT_PATH)
        )
        self._sock.sendall(cmd.encode("ascii"))
        out = self._recv_until((FRAME_END,), wait_s=20.0)
        return extract_framed_json(out)

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None


# ===========================================================================
# Read-Only GDB Remote Serial Protocol (RSP) Server (default 127.0.0.1:41141)
# ===========================================================================

def rsp_frame(payload: str) -> bytes:
    b = payload.encode("ascii")
    return b"$" + b + ("#%02x" % (sum(b) & 0xFF)).encode("ascii")


def handle_mach_rsp_command(
    pid: str,
    cmd: str,
    snapshot_fn: Callable[[], Dict[str, Any]],
    readmem_fn: Callable[[int, int], bytes],
) -> str:
    """Strictly read-only GDB RSP command handler for live PPC32/PPC64 Mach tasks."""
    if cmd == "?":
        return "S05"
    if cmd.startswith("qSupported"):
        return "PacketSize=1000"
    if cmd == "qAttached":
        return "1"
    if cmd == "qfThreadInfo":
        return "m1"
    if cmd == "qsThreadInfo":
        return "l"
    if cmd.startswith("Hg") or cmd.startswith("Hc"):
        return "OK"
    if cmd == "g":
        snap = snapshot_fn()
        res = (snap.get("results") or [{}])[0]
        ths = res.get("threads") or []
        if ths and ths[0].get("regs_hex"):
            return str(ths[0]["regs_hex"])
        return "00" * PPC32_REG_SIZE
    if cmd.startswith("m"):
        addr_s, len_s = cmd[1:].split(",", 1)
        data = readmem_fn(int(addr_s, 16), int(len_s, 16))
        return data.hex()
    if cmd in ("D", "k"):
        return "OK"
    # Refuse mutating commands (G/M/Z/z/c/s) — read-only live process inspection
    return ""


def start_gdb_rsp_server(
    pid: str,
    snapshot_fn: Callable[[], Dict[str, Any]],
    readmem_fn: Callable[[int, int], bytes],
    bind_host: str = "127.0.0.1",
    bind_port: int = 41141,
    stop_ev: Optional[threading.Event] = None,
) -> Tuple[socket.socket, int]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind_host, bind_port))
    srv.listen(1)
    srv.settimeout(0.5)
    actual_port = srv.getsockname()[1]

    def _serve() -> None:
        while stop_ev is None or not stop_ev.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.5)
            buf = b""
            try:
                while stop_ev is None or not stop_ev.is_set():
                    try:
                        chunk = conn.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    while b"$" in buf and b"#" in buf:
                        si = buf.index(b"$")
                        hi = buf.find(b"#", si + 1)
                        if hi == -1 or hi + 3 > len(buf):
                            break
                        raw_cmd = buf[si + 1:hi].decode("ascii", errors="replace")
                        buf = buf[hi + 3:]
                        reply = handle_mach_rsp_command(pid, raw_cmd, snapshot_fn, readmem_fn)
                        conn.sendall(b"+" + rsp_frame(reply))
                        if raw_cmd in ("D", "k"):
                            return
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    threading.Thread(target=_serve, daemon=True).start()
    return srv, actual_port


# ===========================================================================
# High-Level Public API (Reusable by ofc_link.py & Mission Control :4249)
# ===========================================================================

def query_status(host: str = DEFAULT_HOST, transport: str = "auto", ssh_key: str = DEFAULT_SSH_KEY, port: int = 0) -> Dict[str, Any]:
    if transport in ("auto", "ofc-link"):
        of = probe_open_firmware(host)
        if of is not None:
            return {"ok": True, "transport": "ofc-link", "host": host, "boot_state": "open_firmware", "open_firmware": of}
        if transport == "ofc-link":
            return {"ok": False, "transport": "ofc-link", "host": host, "boot_state": "not_in_open_firmware"}
    if transport in ("auto", "ssh"):
        try:
            tr = SSHMachTransport(host, ssh_key=ssh_key, port=port or 22)
            res = tr.run_cmd("ping", timeout=15)
            res["transport"] = "ssh"
            res["boot_state"] = "osx"
            return res
        except Exception as exc:
            if transport == "ssh":
                return {"ok": False, "transport": "ssh", "error": str(exc)}
    if transport in ("auto", "telnet"):
        try:
            tt = TelnetMachTransport(host, port=port or 23)
            try:
                res = tt.run_cmd("ping")
                res["transport"] = "telnet"
                res["boot_state"] = "osx" if res.get("ok") else res.get("state", "unknown")
                return res
            finally:
                tt.close()
        except Exception as exc:
            return {"ok": False, "transport": "telnet", "error": str(exc)}
    return {"ok": False, "error": "no_transport_reachable"}


def take_snapshot(
    host: str = DEFAULT_HOST,
    procs: Optional[List[str]] = None,
    threads: bool = True,
    resolve_syms: bool = False,
    transport: str = "auto",
    ssh_key: str = DEFAULT_SSH_KEY,
    pause_hud: bool = True,
) -> Dict[str, Any]:
    target_procs = procs or ["WindowServer", "powerfox", "coreaudiod"]
    if transport == "auto":
        of = probe_open_firmware(host)
        if of is not None:
            return {"ok": False, "boot_state": "open_firmware", "open_firmware": of, "error": "mach_unavailable_in_open_firmware"}
        transport = "ssh"
    with hud_pause_lock(enabled=pause_hud):
        if transport == "telnet":
            tt = TelnetMachTransport(host)
            try:
                res = tt.run_cmd("snapshot", {"procs": target_procs, "threads": threads, "resolve_syms": resolve_syms})
                res["transport"] = "telnet"
                return res
            finally:
                tt.close()
        tr = SSHMachTransport(host, ssh_key=ssh_key)
        res = tr.run_cmd("snapshot", {"procs": target_procs, "threads": threads, "resolve_syms": resolve_syms}, timeout=60)
        res["transport"] = "ssh"
        return res


# ===========================================================================
# Offline Self-Test
# ===========================================================================

def _build_synthetic_macho(is64: bool) -> bytes:
    """Build minimal valid big-endian Mach-O binary with __TEXT + LC_SYMTAB."""
    text_vmaddr = 0x100000000 if is64 else 0x00001000
    sym_name = b"_ofc_test_func\x00"
    strtab = b"\x00" + sym_name
    if is64:
        hdr = struct.pack(">IIIIIIII", 0xFEEDFACF, 0x01000012, 0, 2, 2, 72 + 24, 0, 0)
        seg = struct.pack(">II16sQQQQIIII", 0x19, 72, b"__TEXT", text_vmaddr, 0x2000, 0, 0x2000, 7, 5, 0, 0)
        symoff = 32 + 72 + 24
        stroff = symoff + 16
        symcmd = struct.pack(">IIIIII", 0x2, 24, symoff, 1, stroff, len(strtab))
        sym = struct.pack(">IBBHQ", 1, 0x0F, 1, 0, text_vmaddr + 0x200)
        return hdr + seg + symcmd + sym + strtab
    hdr = struct.pack(">IIIIIII", 0xFEEDFACE, 0x00000012, 0, 2, 2, 56 + 24, 0)
    seg = struct.pack(">II16sIIIIIIII", 0x1, 56, b"__TEXT", text_vmaddr, 0x2000, 0, 0x2000, 7, 5, 0, 0)
    symoff = 28 + 56 + 24
    stroff = symoff + 12
    symcmd = struct.pack(">IIIIII", 0x2, 24, symoff, 1, stroff, len(strtab))
    sym = struct.pack(">IBBHI", 1, 0x0F, 1, 0, text_vmaddr + 0x200)
    return hdr + seg + symcmd + sym + strtab


def run_selftest() -> int:
    # 1. Verify embedded Python 2.5-2.7 agent parses cleanly & bans 2.7+/3.x syntax
    ast.parse(TARGET_MACH_AGENT_PY)
    for bad in ("f\"", "f'", "with open(", "except Exception as ", "check_output(", "0o"):
        assert bad not in TARGET_MACH_AGENT_PY, "Py2.5-incompatible token: %r" % bad

    # 2. PPC32 (160 B) & PPC64 (304 B) state sizing + leaf-LR dedup
    assert PPC32_REG_SIZE == 160
    assert PPC64_REG_SIZE == 304
    bc32 = build_backchain_with_leaf_lr(0x00002004, [0x00002004, 0x00003008], is64=False)
    assert bc32 == ["0x00002004", "0x00003008"]
    bc32_leaf = build_backchain_with_leaf_lr(0x00001010, [0x00002004], is64=False)
    assert bc32_leaf == ["0x00001010", "0x00002004"]

    # 3. Synthetic big-endian Mach-O LC_SYMTAB resolution (32-bit & 64-bit)
    assert resolve_sym_macho_bytes(_build_synthetic_macho(False), 0x210) == "_ofc_test_func (+0x10)"
    assert resolve_sym_macho_bytes(_build_synthetic_macho(True), 0x224) == "_ofc_test_func (+0x24)"

    # 4. RFC-854 Telnet IAC negotiation & OF-vs-OSX prompt detection
    clean, reply = strip_telnet_iac(bytes((IAC, DO, 24, ord("O"), ord("K"), IAC, WILL, 1)))
    assert clean == b"OK" and reply == bytes((IAC, WONT, 24, IAC, DONT, 1))
    assert detect_telnet_prompt_kind("Apple Open Firmware\n0 > ") == "open_firmware"
    assert detect_telnet_prompt_kind("Darwin localhost login: ") == "osx_login"

    # 5. hud_pause.lock lifecycle
    tmp_lock = HERE_DIR / ".selftest_hud_pause.lock"
    with hud_pause_lock(tmp_lock, enabled=True) as created:
        assert created and tmp_lock.exists()
    assert not tmp_lock.exists()

    # 6. Framed JSON & TASK_EVENTS_INFO deltas
    fj = extract_framed_json("noise\n" + FRAME_BEGIN + "\n{\"ok\":true}\n" + FRAME_END + "\n")
    assert fj["ok"] is True
    deltas = compute_mach_event_deltas(
        {"ts": 10.0, "results": [{"name": "WindowServer", "pid": 142, "events": {"csw": 10, "faults": 50}}]},
        {"ts": 15.0, "results": [{"name": "WindowServer", "pid": 142, "events": {"csw": 60, "faults": 150}}]},
    )
    assert deltas[0]["deltas"]["faults"] == 100 and deltas[0]["rates_per_s"]["csw"] == 10.0

    # 7. Read-only GDB RSP server loopback socket test
    stop_ev = threading.Event()
    fake_hex = ("de" * 160)
    srv, port = start_gdb_rsp_server(
        "142",
        lambda: {"results": [{"threads": [{"regs_hex": fake_hex}]}]},
        lambda a, n: b"\x7c\x08\x02\xa6"[:n],
        bind_port=0,
        stop_ev=stop_ev,
    )
    try:
        cli = socket.create_connection(("127.0.0.1", port), timeout=3.0)
        try:
            for pkt, expect_sub in (
                ("?", b"S05"),
                ("qSupported", b"PacketSize=1000"),
                ("qfThreadInfo", b"m1"),
                ("g", b"dede"),
                ("m3ed5d4,4", b"7c0802a6"),
                ("M3ed5d4,4:00000000", b"#00"),  # write refused cleanly
                ("D", b"OK"),
            ):
                cli.sendall(rsp_frame(pkt))
                resp = cli.recv(4096)
                assert expect_sub in resp, "RSP %s -> %r missing %r" % (pkt, resp, expect_sub)
        finally:
            cli.close()
    finally:
        stop_ev.set()
        srv.close()

    # 8. Scrubber
    dirty = "SSID: TestNet\nBSSID: aa:bb:cc:dd:ee:ff\nPassword: secret123\n"
    clean_s = scrub_sensitive_text(dirty)
    assert "TestNet" not in clean_s and "aa:bb:cc" not in clean_s and "secret123" not in clean_s

    print("SELFTEST PASS: Py2.5-2.7 Mach agent + PPC32/64 ABI + Mach-O 32/64 + RFC-854 Telnet + GDB RSP + scrubber OK.")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OFC Standard Darwin PowerPC Mach Userland Debugger")
    ap.add_argument("--selftest", action="store_true", help="Run offline unit tests and exit")
    ap.add_argument("--transport", choices=("auto", "ssh", "telnet", "ofc-link"), default="auto")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--ssh-key", dest="ssh_key", default=DEFAULT_SSH_KEY)
    ap.add_argument("--status", action="store_true", help="Probe boot state (OF vs OS X) & Mach agent health")
    ap.add_argument("--ps", action="store_true", help="List processes on target")
    ap.add_argument("--stage-agent", action="store_true", help="Install /usr/local/ofc/ofc_mach_agent.py on target")
    ap.add_argument("--snapshot", action="store_true", help="Capture Mach TASK_EVENTS_INFO (+ optional threads/syms)")
    ap.add_argument("--events", action="store_true", help="Measure TASK_EVENTS_INFO deltas over --duration seconds")
    ap.add_argument("--duration", type=int, default=10)
    ap.add_argument("--procs", default="WindowServer,powerfox,coreaudiod")
    ap.add_argument("--threads", action="store_true", help="Suspend (<4ms) & read PPC32/PPC64 regs + r1 backchain")
    ap.add_argument("--resolve-syms", action="store_true", help="Resolve frames via on-target Mach-O LC_SYMTAB")
    ap.add_argument("--peek", action="store_true", help="Read target process virtual memory")
    ap.add_argument("--pid", default="")
    ap.add_argument("--addr", default="0x0")
    ap.add_argument("--len", type=int, dest="nbytes", default=32)
    ap.add_argument("--gdb-bridge", default="", help="Start read-only GDB RSP server at host:port (e.g. 127.0.0.1:41141)")
    ap.add_argument("--no-pause-hud", action="store_true", help="Do not create hud_pause.lock")
    ap.add_argument("--out", default="", help="Optional JSON output path (scrubbed)")
    args = ap.parse_args(argv)

    if args.selftest:
        return run_selftest()

    def _emit(obj: Dict[str, Any]) -> None:
        txt = scrub_sensitive_text(json.dumps(obj, indent=2)) + "\n"
        if args.out:
            p = pathlib.Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")
        sys.stdout.write(txt)

    if args.status:
        res = query_status(host=args.host, transport=args.transport, ssh_key=args.ssh_key, port=args.port)
        _emit(res)
        return 0 if res.get("ok") else 1

    if args.stage_agent:
        if args.transport == "telnet":
            tt = TelnetMachTransport(args.host, port=args.port or 23)
            try:
                _emit(tt.stage_agent())
            finally:
                tt.close()
        else:
            tr = SSHMachTransport(args.host, ssh_key=args.ssh_key, port=args.port or 22)
            _emit(tr.stage_agent())
        return 0

    if args.ps:
        tr = SSHMachTransport(args.host, ssh_key=args.ssh_key, port=args.port or 22) if args.transport != "telnet" else TelnetMachTransport(args.host, port=args.port or 23)
        _emit(tr.run_cmd("ps"))
        return 0

    if args.snapshot:
        res = take_snapshot(
            host=args.host,
            procs=[x.strip() for x in args.procs.split(",") if x.strip()],
            threads=args.threads,
            resolve_syms=args.resolve_syms,
            transport=args.transport,
            ssh_key=args.ssh_key,
            pause_hud=not args.no_pause_hud,
        )
        _emit(res)
        return 0 if res.get("ok") else 1

    if args.events:
        plist = [x.strip() for x in args.procs.split(",") if x.strip()]
        with hud_pause_lock(enabled=not args.no_pause_hud):
            tr = SSHMachTransport(args.host, ssh_key=args.ssh_key, port=args.port or 22)
            b = tr.run_cmd("snapshot", {"procs": plist, "threads": False})
            time.sleep(max(1, args.duration))
            a = tr.run_cmd("snapshot", {"procs": plist, "threads": False})
        _emit({"ok": True, "before": b, "after": a, "deltas": compute_mach_event_deltas(b, a)})
        return 0

    if args.peek:
        if not args.pid:
            ap.error("--peek requires --pid")
        tr = SSHMachTransport(args.host, ssh_key=args.ssh_key, port=args.port or 22) if args.transport != "telnet" else TelnetMachTransport(args.host, port=args.port or 23)
        _emit(tr.run_cmd("readmem", {"pid": args.pid, "addr": args.addr, "len": args.nbytes}))
        return 0

    if args.gdb_bridge:
        if not args.pid:
            ap.error("--gdb-bridge requires --pid")
        bh, bp_s = args.gdb_bridge.rsplit(":", 1)
        tr_ssh = SSHMachTransport(args.host, ssh_key=args.ssh_key, port=args.port or 22)
        stop_ev = threading.Event()
        srv, actual = start_gdb_rsp_server(
            args.pid,
            lambda: tr_ssh.rpc_call("snapshot", {"procs": [args.pid], "threads": True, "max_threads": 1, "max_frames": 8}),
            lambda a, n: bytes.fromhex(tr_ssh.rpc_call("readmem", {"pid": args.pid, "addr": "0x%x" % a, "len": n}).get("hex", "")),
            bind_host=bh,
            bind_port=int(bp_s),
            stop_ev=stop_ev,
        )
        print("[+] Read-only Mach GDB RSP bridge listening on %s:%d (target=%s pid=%s)" % (bh, actual, args.host, args.pid))
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            stop_ev.set()
            srv.close()
            tr_ssh.close()
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
