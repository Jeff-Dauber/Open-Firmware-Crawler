#!/usr/bin/env python
"""
ofc_fast_mach_hist.py v2 (Python 2.6.1 + 3.x safe, PPC32 Darwin)

High-fidelity Mach thread sampler & wait-state/blocked-stack tracer:
  - Supports down to --interval=0.005 (5 ms / 200 Hz)
  - Emits 1.0s timeline buckets (timeline_1s) + 5.0s buckets (timeline_5s)
  - Records THREAD_BASIC_INFO run_state & sleep_time across ALL threads every tick
  - Periodically unwinds PPC32 r1 back-chains of WAITING/blocked non-th0 threads
    (--sample-waiting-every=5) to expose nanosleep, condvar, SyncRunnable, and
    tick-wait stalls
  - Captures Mach task_info(TASK_EVENTS_INFO=2) deltas (faults, pageins,
    cow_faults, messages_sent/received, syscalls_mach/unix, csw)
  - Counts signal/crash/malloc-break markers in logs and DiagnosticReports
"""

import bisect
import ctypes
import glob
import hashlib
import json
import optparse
import os
import signal
import struct
import subprocess
import sys
import time

KERN_SUCCESS = 0
PPC_THREAD_STATE = 1
PPC_THREAD_STATE_COUNT = 40
THREAD_BASIC_INFO = 3
THREAD_BASIC_INFO_COUNT = 10
TASK_EVENTS_INFO = 2
TASK_EVENTS_INFO_COUNT = 8
TASK_DYLD_INFO = 17
TASK_DYLD_INFO_COUNT = 5  # Darwin PPC32: 20 bytes (uint32 + uint32 + uint32 + uint64? -> read 32-bit safely)
VM_REGION_BASIC_INFO = 10
VM_PROT_EXECUTE = 0x4
XUL_SYMS_CACHE = "/usr/local/ofc/xul_v2271.syms"
XUL_SYMS_DIR = "/usr/local/ofc"

TH_STATE_RUNNING = 1
TH_STATE_STOPPED = 2
TH_STATE_WAITING = 3
TH_STATE_UNINTERRUPTIBLE = 4
TH_STATE_HALTED = 5

TH_STATE_NAMES = {
    TH_STATE_RUNNING: "RUNNING",
    TH_STATE_STOPPED: "STOPPED",
    TH_STATE_WAITING: "WAITING",
    TH_STATE_UNINTERRUPTIBLE: "UNINTERRUPTIBLE",
    TH_STATE_HALTED: "HALTED",
}

sys.path.insert(0, "/usr/local/ofc")
try:
    import ofc_mach_agent as agent
except ImportError:
    agent = None


class TimeValueT(ctypes.Structure):
    _fields_ = [("seconds", ctypes.c_int32), ("microseconds", ctypes.c_int32)]


class ThreadBasicInfo(ctypes.Structure):
    _fields_ = [
        ("user_time", TimeValueT),
        ("system_time", TimeValueT),
        ("cpu_usage", ctypes.c_int32),
        ("policy", ctypes.c_int32),
        ("run_state", ctypes.c_int32),
        ("flags", ctypes.c_int32),
        ("suspend_count", ctypes.c_int32),
        ("sleep_time", ctypes.c_int32),
    ]


class TaskEventsInfo(ctypes.Structure):
    _fields_ = [
        ("faults", ctypes.c_int32),
        ("pageins", ctypes.c_int32),
        ("cow_faults", ctypes.c_int32),
        ("messages_sent", ctypes.c_int32),
        ("messages_received", ctypes.c_int32),
        ("syscalls_mach", ctypes.c_int32),
        ("syscalls_unix", ctypes.c_int32),
        ("csw", ctypes.c_int32),
    ]


class PpcThreadState32(ctypes.Structure):
    _fields_ = [("srr0", ctypes.c_uint32), ("srr1", ctypes.c_uint32)] + [
        ("r%d" % i, ctypes.c_uint32) for i in range(32)
    ] + [
        ("cr", ctypes.c_uint32),
        ("xer", ctypes.c_uint32),
        ("lr", ctypes.c_uint32),
        ("ctr", ctypes.c_uint32),
        ("mq", ctypes.c_uint32),
        ("vrsave", ctypes.c_uint32),
    ]


def find_pid(name_substr):
    out = subprocess.Popen(
        ["ps", "auxww"], stdout=subprocess.PIPE
    ).communicate()[0]
    if not isinstance(out, str):
        out = out.decode("utf-8", "replace")
    for line in out.splitlines():
        if name_substr in line and "grep" not in line:
            parts = line.split()
            if len(parts) > 1:
                try:
                    return int(parts[1])
                except ValueError:
                    pass
    return 0


def short_sym(s):
    if not s:
        return "(none)"
    if " " in s:
        s = s.split(" ", 1)[1]
    if " (+" in s:
        s = s.split(" (+", 1)[0]
    if len(s) > 95:
        s = s[:92] + "..."
    return s


def read_task_events(lib, task):
    info = TaskEventsInfo()
    cnt = ctypes.c_uint32(TASK_EVENTS_INFO_COUNT)
    kr = lib.task_info(task, TASK_EVENTS_INFO, ctypes.byref(info), ctypes.byref(cnt))
    if kr != KERN_SUCCESS:
        return None
    return {
        "faults": int(info.faults),
        "pageins": int(info.pageins),
        "cow_faults": int(info.cow_faults),
        "messages_sent": int(info.messages_sent),
        "messages_received": int(info.messages_received),
        "syscalls_mach": int(info.syscalls_mach),
        "syscalls_unix": int(info.syscalls_unix),
        "csw": int(info.csw),
    }


def delta_task_events(a, b):
    if not a or not b:
        return None
    out = {}
    for k in a.keys():
        out[k] = b[k] - a[k]
    return out


def scan_signal_markers(pid, extra_logs):
    markers = ("SIGBUS", "SIGSEGV", "SIGILL", "SIGABRT", "SIGPIPE", "EXC_BAD_ACCESS", "malloc_error_break")
    counts = {}
    for m in markers:
        counts[m] = 0
    files = []
    for p in extra_logs:
        if p and os.path.isfile(p):
            files.append(p)
    if not extra_logs:
        for pat in ("/Users/user/Library/Logs/DiagnosticReports/ofc-net*", "/Library/Logs/DiagnosticReports/ofc-net*"):
            for p in glob.glob(pat):
                if os.path.isfile(p) and p not in files:
                    files.append(p)
    files_scanned = []
    for p in files[:12]:
        try:
            st = os.stat(p)
            f = open(p, "rb")
            try:
                if st.st_size > 262144:
                    f.seek(st.st_size - 262144)
                data = f.read().decode("utf-8", "replace")
            finally:
                f.close()
            hit = False
            for m in markers:
                n = data.count(m)
                if n > 0:
                    counts[m] += n
                    hit = True
            if hit or ("ofc-net" in os.path.basename(p)):
                files_scanned.append(os.path.basename(p))
        except Exception:
            pass
    return {"pid": pid, "counts": counts, "files_with_hits_or_reports": files_scanned[:10]}


def unwind_ppc32_stack(lib, task, srr0, lr, r1, max_depth):
    """Walk Darwin PPC32 r1 back-chain via vm_read_overwrite (zero VM leak)."""
    frames = [int(srr0)]
    if lr and int(lr) >= 0x1000 and int(lr) != int(srr0):
        frames.append(int(lr))
    sp = int(r1)
    buf = ctypes.c_uint32(0)
    out_sz = ctypes.c_uint32(0)
    for _ in range(max_depth):
        if sp < 0x1000 or (sp & 0xF) != 0:
            break
        kr = lib.vm_read_overwrite(
            task,
            ctypes.c_uint32(sp),
            ctypes.c_uint32(4),
            ctypes.byref(buf),
            ctypes.byref(out_sz),
        )
        if kr != KERN_SUCCESS or out_sz.value != 4:
            break
        next_sp = int(buf.value)
        if next_sp <= sp or (next_sp - sp) > 0x00400000:
            break
        kr = lib.vm_read_overwrite(
            task,
            ctypes.c_uint32(next_sp + 8),
            ctypes.c_uint32(4),
            ctypes.byref(buf),
            ctypes.byref(out_sz),
        )
        if kr != KERN_SUCCESS or out_sz.value != 4:
            break
        caller_lr = int(buf.value)
        if caller_lr < 0x1000:
            break
        if caller_lr != frames[-1]:
            frames.append(caller_lr)
        sp = next_sp
    return tuple(frames)


def read_dyld_images_inproc(lib, task, pid):
    """Zero-fork Mach TASK_DYLD_INFO reader for PPC32 Darwin (avoids hanging vmmap)."""
    regions = []
    try:
        # task_dyld_info_data_t on 32-bit Darwin PPC:
        #   uint32_t all_image_info_addr; (or uint64 on 64-bit)
        #   uint32_t all_image_info_size;
        #   int32_t  all_image_info_format;
        raw = (ctypes.c_uint32 * 8)()
        cnt = ctypes.c_uint32(8)
        kr = lib.task_info(task, TASK_DYLD_INFO, ctypes.byref(raw), ctypes.byref(cnt))
        if kr != KERN_SUCCESS:
            return []
        # Darwin 10.8.5 PPC32 uses 64-bit big-endian mach_vm_address_t in task_dyld_info_data_t:
        #   raw[0..1] = all_image_info_addr (low word at raw[1] when high word raw[0]==0)
        #   raw[2..3] = all_image_info_size
        #   raw[4]    = all_image_info_format
        all_addr = int(raw[1]) if (int(raw[0]) == 0 and int(raw[1]) >= 0x1000) else int(raw[0])
        if all_addr < 0x1000:
            return []
        # Read version (u32), infoArrayCount (u32), infoArray (u32)
        hdr_buf = (ctypes.c_uint32 * 3)()
        out_sz = ctypes.c_uint32(0)
        kr = lib.vm_read_overwrite(
            task, ctypes.c_uint32(all_addr), ctypes.c_uint32(12),
            ctypes.byref(hdr_buf), ctypes.byref(out_sz)
        )
        if kr != KERN_SUCCESS or out_sz.value != 12:
            return []
        info_count = int(hdr_buf[1])
        info_array = int(hdr_buf[2])
        if info_count <= 0 or info_count > 1024 or info_array < 0x1000:
            return []
        # dyld_image_info on 32-bit: 3 * u32 = 12 bytes (loadAddr, filePath, fileModDate)
        arr_bytes = ctypes.create_string_buffer(info_count * 12)
        kr = lib.vm_read_overwrite(
            task, ctypes.c_uint32(info_array), ctypes.c_uint32(info_count * 12),
            ctypes.byref(arr_bytes), ctypes.byref(out_sz)
        )
        if kr != KERN_SUCCESS or out_sz.value < 12:
            return []
        n_items = int(out_sz.value) // 12
        data = arr_bytes.raw
        path_buf = ctypes.create_string_buffer(512)
        loaded = []
        for i in range(n_items):
            load_addr, path_ptr, _mod = struct.unpack_from(">III", data, i * 12)
            if load_addr < 0x1000 or path_ptr < 0x1000:
                continue
            psz = ctypes.c_uint32(0)
            pkr = lib.vm_read_overwrite(
                task, ctypes.c_uint32(path_ptr), ctypes.c_uint32(512),
                ctypes.byref(path_buf), ctypes.byref(psz)
            )
            if pkr != KERN_SUCCESS or psz.value == 0:
                continue
            praw = path_buf.raw[:int(psz.value)]
            nul = praw.find(b"\x00")
            if nul >= 0:
                praw = praw[:nul]
            if not isinstance(praw, str):
                praw = praw.decode("utf-8", "replace")
            if praw:
                loaded.append((load_addr, praw))
        loaded.sort()
        # Estimate each image's __TEXT high bound from its Mach-O header (or next load_addr).
        for idx, (lo, pth) in enumerate(loaded):
            hi = loaded[idx + 1][0] if (idx + 1) < len(loaded) else (lo + 0x10000000)
            try:
                fh = open(pth, "rb")
                try:
                    mh = fh.read(4096)
                finally:
                    fh.close()
                if len(mh) >= 32 and struct.unpack(">I", mh[:4])[0] == 0xfeedface:
                    ncmds = struct.unpack(">I", mh[16:20])[0]
                    pos = 28
                    for _c in range(ncmds):
                        if pos + 32 > len(mh):
                            break
                        cmd, csz = struct.unpack(">II", mh[pos:pos + 8])
                        if cmd == 0x1:
                            sn = mh[pos + 8:pos + 24].rstrip(b"\x00")
                            if sn == b"__TEXT":
                                _vmaddr, vmsize = struct.unpack(">II", mh[pos + 24:pos + 32])
                                if vmsize > 0:
                                    hi = lo + int(vmsize)
                                break
                        pos += csz
            except Exception:
                pass
            if hi > lo:
                regions.append((lo, hi, pth))
    except Exception:
        return []
    return regions


def _file_quick_sig(path):
    """Fast size + first-64KB SHA-256 fingerprint (Py2.6 safe)."""
    try:
        sz = os.path.getsize(path)
        h = hashlib.sha256()
        f = open(path, "rb")
        try:
            h.update(f.read(65536))
        finally:
            f.close()
        return sz, h.hexdigest()[:16]
    except Exception:
        return -1, ""


def _find_syms_cache_path(path):
    """Resolve BuildID/SHA12-keyed syms cache before legacy xul_v2271.syms fallback."""
    sz, head16 = _file_quick_sig(path)
    if head16:
        for cand in (
            os.path.join(XUL_SYMS_DIR, "xul_%s.syms" % head16[:12]),
            os.path.join(XUL_SYMS_DIR, "xul_%s.syms" % head16),
        ):
            if os.path.isfile(cand):
                return cand, "buildid_hit", sz, head16
    if os.path.isfile(XUL_SYMS_CACHE):
        return XUL_SYMS_CACHE, "legacy_fallback", sz, head16
    return None, "missing", sz, head16


def load_syms_cache_for_path(path, offsets):
    """Fast lookup from BuildID-keyed or legacy sorted XUL syms cache (avoids 101 MB parse)."""
    if not offsets or os.path.basename(path) != "XUL":
        return None
    cache_path, cache_mode, cur_sz, cur_head = _find_syms_cache_path(path)
    if not cache_path:
        return None
    try:
        vals = []
        names = []
        hdr_size = None
        hdr_head = None
        fh = open(cache_path, "rb")
        try:
            for ln in fh:
                if not isinstance(ln, str):
                    ln = ln.decode("utf-8", "replace")
                ln = ln.strip()
                if not ln:
                    continue
                if ln.startswith("#"):
                    if "XUL_SIZE=" in ln:
                        try:
                            hdr_size = int(ln.split("XUL_SIZE=", 1)[1].split()[0])
                        except Exception:
                            pass
                    if "XUL_HEAD16=" in ln:
                        hdr_head = ln.split("XUL_HEAD16=", 1)[1].split()[0]
                    continue
                sp = ln.find(" ")
                if sp <= 0:
                    continue
                vals.append(int(ln[:sp], 16))
                names.append(ln[sp + 1:])
        finally:
            fh.close()
        if hdr_size is not None and cur_sz != hdr_size:
            return None
        if hdr_head is not None and cur_head != hdr_head:
            return None
        if len(vals) < 1000:
            return None
        out = {}
        for off in offsets:
            idx = bisect.bisect_right(vals, int(off)) - 1
            if idx >= 0:
                out[off] = "0x%x %s (+0x%x)" % (int(off), names[idx], int(off) - vals[idx])
        return out
    except Exception:
        return None


def _run_vmmap_with_timeout(pid, timeout_s=8):
    """Bounded fallback ONLY if zero-fork TASK_DYLD_INFO returns empty."""
    if agent is None:
        return []
    try:
        p = subprocess.Popen(
            ["/usr/bin/vmmap", "-w", str(pid)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        t_end = time.time() + timeout_s
        while p.poll() is None and time.time() < t_end:
            time.sleep(0.1)
        if p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass
            return []
        out = p.stdout.read()
        if not isinstance(out, str):
            out = out.decode("utf-8", "replace")
        if hasattr(agent, "parse_vmmap_text"):
            return agent.parse_vmmap_text(out)
        # Lightweight inline parse of __TEXT lines: addr-addr ... /path
        regs = []
        for ln in out.splitlines():
            if "__TEXT" not in ln or "/" not in ln:
                continue
            parts = ln.split()
            for tok in parts:
                if "-" in tok:
                    ab = tok.split("-", 1)
                    try:
                        lo = int(ab[0], 16)
                        hi = int(ab[1], 16)
                        pth = ln[ln.index("/"):].strip()
                        if hi > lo:
                            regs.append((lo, hi, pth))
                        break
                    except ValueError:
                        continue
        return regs
    except Exception:
        return []


def fast_resolve_batch_in_macho(path, offsets):
    """Fast O(nsyms log nsyms + m log nsyms) big-endian Mach-O LC_SYMTAB resolver (Py2.6 safe)."""
    if not offsets:
        return {}
    out = {}
    MH_MAGIC = 0xfeedface
    MH_MAGIC_64 = 0xfeedfacf
    LC_SEGMENT = 0x1
    LC_SEGMENT_64 = 0x19
    LC_SYMTAB = 0x2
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
            for _ in range(ncmds):
                if pos + 8 > len(hdr):
                    break
                cmd, cmdsize = struct.unpack(">II", hdr[pos:pos + 8])
                if cmd == LC_SEGMENT and pos + 28 <= len(hdr):
                    segname = hdr[pos + 8:pos + 24].rstrip("\x00".encode("ascii"))
                    if segname == b"__TEXT":
                        text_vmaddr = int(struct.unpack(">I", hdr[pos + 24:pos + 28])[0])
                elif cmd == LC_SEGMENT_64 and pos + 32 <= len(hdr):
                    segname = hdr[pos + 8:pos + 24].rstrip("\x00".encode("ascii"))
                    if segname == b"__TEXT":
                        text_vmaddr = struct.unpack(">Q", hdr[pos + 24:pos + 32])[0]
                elif cmd == LC_SYMTAB and pos + 24 <= len(hdr):
                    symoff, nsyms, stroff, strsize = struct.unpack(">IIII", hdr[pos + 8:pos + 24])
                pos += cmdsize
            if nsyms <= 0 or strsize <= 0 or nsyms > 1500000:
                return out
            f.seek(symoff)
            entsz = 16 if is64 else 12
            unpack_entry = struct.Struct(">IBBHQ" if is64 else ">IBBHI").unpack_from
            symbytes = f.read(nsyms * entsz)
            nmax = min(nsyms, len(symbytes) // entsz)
            max_t = text_vmaddr + max(offsets)
            syms = []
            append = syms.append
            for i in range(nmax):
                n_strx, n_type, _n_sect, _n_desc, n_val = unpack_entry(symbytes, i * entsz)
                if (n_type & 0x0e) == 0x0e and 0 < n_val <= max_t:
                    append((n_val, n_strx))
            if not syms:
                return out
            syms.sort()
            vals = [s[0] for s in syms]
            f.seek(stroff)
            strtab = f.read(strsize)
            nul = b"\x00"
            for off in offsets:
                tv = text_vmaddr + int(off)
                idx = bisect.bisect_right(vals, tv) - 1
                if idx >= 0:
                    sx = syms[idx][1]
                    if 0 <= sx < len(strtab):
                        end = strtab.find(nul, sx)
                        if end < 0:
                            end = len(strtab)
                        nm = strtab[sx:end]
                        if not isinstance(nm, str):
                            nm = nm.decode("utf-8", "replace")
                        if nm:
                            out[off] = "0x%x %s (+0x%x)" % (tv, nm, tv - vals[idx])
        finally:
            f.close()
    except Exception:
        pass
    return out


def main():
    ap = optparse.OptionParser()
    ap.add_option("--duration", type="int", dest="duration", default=15)
    ap.add_option("--interval", type="float", dest="interval", default=0.005)
    ap.add_option("--sample-waiting-every", type="int", dest="sample_waiting_every", default=5)
    ap.add_option("--pid", type="int", dest="pid", default=0)
    ap.add_option("--depth", type="int", dest="depth", default=10)
    ap.add_option("--proc", type="string", dest="proc", default="OFC-Net.app/Contents/MacOS/ofc-net")
    ap.add_option("--out", type="string", dest="out", default="/private/var/tmp/ofc_fast_hist.json")
    ap.add_option("--folded", type="string", dest="folded", default="/private/var/tmp/ofc_fast_hist.folded")
    ap.add_option("--extra-log", type="string", dest="extra_log", default="")
    opts, _ = ap.parse_args()
    max_depth = max(0, min(int(opts.depth), 16))
    wait_every = max(0, int(opts.sample_waiting_every))

    pid = opts.pid or find_pid(opts.proc)
    if pid <= 0:
        sys.stderr.write("NO_PID_FOUND\n")
        return 1

    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    task_self = lib.mach_task_self()
    task = ctypes.c_uint32(0)
    kr = lib.task_for_pid(task_self, pid, ctypes.byref(task))
    if kr != KERN_SUCCESS:
        sys.stderr.write("task_for_pid failed kr=%d\n" % kr)
        return 2

    ev_start = read_task_events(lib, task)
    t0 = time.time()
    deadline = t0 + opts.duration
    samples_ok = 0
    th0_samples = 0
    threads_seen = 0
    threads_suspended = 0
    threads_skipped = 0
    blocked_threads_sampled = 0
    max_sleep_time = 0
    prev_cpu_us = {}
    srr0_counts = {}
    lr_counts = {}
    pair_counts = {}
    th0_srr0 = {}
    th0_lr = {}
    th0_pair = {}
    th0_stack_counts = {}
    active_stack_counts = {}
    blocked_stack_counts = {}
    blocked_srr0_counts = {}
    all_run_states = {
        "RUNNING": 0, "STOPPED": 0, "WAITING": 0, "UNINTERRUPTIBLE": 0, "HALTED": 0, "UNKNOWN": 0
    }
    th0_timeline_raw = {}
    th0_bucket_samples = {}
    active_bucket_samples = {}
    th0_timeline_1s_raw = {}
    th0_bucket_1s_samples = {}
    active_bucket_1s_samples = {}
    unique_addrs = set()
    tick = 0
    interval = max(0.005, float(opts.interval))

    while time.time() < deadline:
        now = time.time()
        elapsed = now - t0
        bucket_idx = int(elapsed // 5.0)
        bucket_1s = int(elapsed // 1.0)
        sample_waiting_now = (wait_every > 0 and (tick % wait_every) == 0)

        threads_ptr = ctypes.POINTER(ctypes.c_uint32)()
        tcount = ctypes.c_uint32(0)
        kr = lib.task_threads(task, ctypes.byref(threads_ptr), ctypes.byref(tcount))
        if kr != KERN_SUCCESS or tcount.value == 0:
            tick += 1
            next_tick = t0 + tick * interval
            rem = next_tick - time.time()
            if rem > 0:
                time.sleep(rem)
            elif rem < -interval:
                tick = int((time.time() - t0) / interval) + 1
            continue
        samples_ok += 1
        n = min(int(tcount.value), 64)
        live_ports = set()
        for idx in range(n):
            th = threads_ptr[idx]
            live_ports.add(th)
            threads_seen += 1
            should_sample = (idx == 0)
            is_waiting_sample = False
            tbi = ThreadBasicInfo()
            tbi_cnt = ctypes.c_uint32(THREAD_BASIC_INFO_COUNT)
            kr_info = lib.thread_info(
                th, THREAD_BASIC_INFO, ctypes.byref(tbi), ctypes.byref(tbi_cnt)
            )
            if kr_info == KERN_SUCCESS:
                st_key = TH_STATE_NAMES.get(int(tbi.run_state), "UNKNOWN")
                all_run_states[st_key] = all_run_states.get(st_key, 0) + 1
                if int(tbi.sleep_time) > max_sleep_time:
                    max_sleep_time = int(tbi.sleep_time)
                cpu_us = (
                    (int(tbi.user_time.seconds) + int(tbi.system_time.seconds)) * 1000000
                    + int(tbi.user_time.microseconds)
                    + int(tbi.system_time.microseconds)
                )
                prev_us = prev_cpu_us.get(th)
                prev_cpu_us[th] = cpu_us
                cpu_delta = (cpu_us - prev_us) if (prev_us is not None) else 0
                if idx != 0:
                    active_now = (tbi.run_state == TH_STATE_RUNNING) or (cpu_delta > 0)
                    if active_now:
                        should_sample = True
                    elif sample_waiting_now and tbi.run_state in (TH_STATE_WAITING, TH_STATE_UNINTERRUPTIBLE):
                        should_sample = True
                        is_waiting_sample = True
            else:
                all_run_states["UNKNOWN"] += 1
                should_sample = (idx == 0)
            if not should_sample:
                threads_skipped += 1
                continue
            if lib.thread_suspend(th) != KERN_SUCCESS:
                continue
            threads_suspended += 1
            try:
                st = PpcThreadState32()
                cnt = ctypes.c_uint32(PPC_THREAD_STATE_COUNT)
                kr_s = lib.thread_get_state(
                    th, PPC_THREAD_STATE, ctypes.byref(st), ctypes.byref(cnt)
                )
                if kr_s == KERN_SUCCESS:
                    s = int(st.srr0)
                    l = int(st.lr)
                    if max_depth > 0:
                        chain = unwind_ppc32_stack(lib, task, s, l, int(st.r1), max_depth)
                    else:
                        chain = (s, l)
                    if is_waiting_sample:
                        blocked_threads_sampled += 1
                        blocked_stack_counts[chain] = blocked_stack_counts.get(chain, 0) + 1
                        blocked_srr0_counts[s] = blocked_srr0_counts.get(s, 0) + 1
                    else:
                        if idx == 0:
                            th0_samples += 1
                            th0_srr0[s] = th0_srr0.get(s, 0) + 1
                            th0_lr[l] = th0_lr.get(l, 0) + 1
                            th0_pair[(l, s)] = th0_pair.get((l, s), 0) + 1
                            th0_stack_counts[chain] = th0_stack_counts.get(chain, 0) + 1
                            bs = th0_timeline_raw.setdefault(bucket_idx, {})
                            bs[s] = bs.get(s, 0) + 1
                            th0_bucket_samples[bucket_idx] = th0_bucket_samples.get(bucket_idx, 0) + 1
                            bs1 = th0_timeline_1s_raw.setdefault(bucket_1s, {})
                            bs1[s] = bs1.get(s, 0) + 1
                            th0_bucket_1s_samples[bucket_1s] = th0_bucket_1s_samples.get(bucket_1s, 0) + 1
                        else:
                            active_bucket_samples[bucket_idx] = active_bucket_samples.get(bucket_idx, 0) + 1
                            active_bucket_1s_samples[bucket_1s] = active_bucket_1s_samples.get(bucket_1s, 0) + 1
                        srr0_counts[s] = srr0_counts.get(s, 0) + 1
                        lr_counts[l] = lr_counts.get(l, 0) + 1
                        pair_counts[(l, s)] = pair_counts.get((l, s), 0) + 1
                        active_stack_counts[chain] = active_stack_counts.get(chain, 0) + 1
                    for a in chain:
                        unique_addrs.add(a)
            finally:
                lib.thread_resume(th)
        if len(prev_cpu_us) > 128:
            for old_p in list(prev_cpu_us.keys()):
                if old_p not in live_ports:
                    del prev_cpu_us[old_p]
        for idx in range(int(tcount.value)):
            lib.mach_port_deallocate(task_self, threads_ptr[idx])
        lib.vm_deallocate(task_self, threads_ptr, int(tcount.value) * 4)
        tick += 1
        next_tick = t0 + tick * interval
        rem = next_tick - time.time()
        if rem > 0:
            time.sleep(rem)
        elif rem < -interval:
            tick = int((time.time() - t0) / interval) + 1

    ev_end = read_task_events(lib, task)
    task_events_delta = delta_task_events(ev_start, ev_end)
    extra_logs = [x.strip() for x in (opts.extra_log or "").split(",") if x.strip()]
    signal_markers = scan_signal_markers(pid, extra_logs)

    sym_source = "none"
    syms_cache_status = "unknown"
    try:
        sym_map = {}
        vmmap_regions = read_dyld_images_inproc(lib, task, pid)
        if vmmap_regions and len(vmmap_regions) >= 5:
            sym_source = "task_dyld_info"
        else:
            fb_regions = _run_vmmap_with_timeout(pid, timeout_s=8)
            if fb_regions and len(fb_regions) >= len(vmmap_regions or []):
                vmmap_regions = fb_regions
                sym_source = "vmmap"
            elif vmmap_regions:
                sym_source = "task_dyld_info_partial"
        by_path = {}
        addr_meta = {}
        for a in unique_addrs:
            if a == 0:
                sym_map[a] = "0x00000000"
                continue
            hit = None
            for lo, hi, pth in vmmap_regions:
                if lo <= a < hi:
                    hit = (lo, pth)
                    break
            if hit:
                lo, pth = hit
                off = a - lo
                addr_meta[a] = (pth, off)
                by_path.setdefault(pth, []).append(off)
            else:
                sym_map[a] = "0x%08x" % a
        resolved_by_path = {}
        for pth, offs in by_path.items():
            uniq_offs = sorted(set(offs))
            if os.path.basename(pth) == "XUL":
                _, syms_cache_status, _, _ = _find_syms_cache_path(pth)
            resolved_by_path[pth] = fast_resolve_batch_in_macho(pth, uniq_offs)
        for a, (pth, off) in addr_meta.items():
            nm = resolved_by_path.get(pth, {}).get(off)
            if nm:
                sym_map[a] = short_sym(nm)
            else:
                sym_map[a] = "%s+0x%x" % (os.path.basename(pth), off)
    except Exception as exc:
        sys.stderr.write("SYM_RESOLVE_WARN: %r\n" % (exc,))
        sym_map = dict((a, "0x%08x" % a) for a in unique_addrs)

    poll_markers = ("_poll", "___select", "__select", "_select$", "_kevent")
    nanosleep_markers = ("___semwait_signal", "_nanosleep", "_usleep", "_mach_wait_until")
    cv_markers = (
        "___psynch_cvwait", "___psynch_mutexwait", "_pthread_cond_wait",
        "_semaphore_wait_trap", "_semaphore_wait_signal_trap",
        "_semaphore_timedwait_trap", "_semaphore_timedwait_signal_trap",
        "___ulock_wait", "___workq_kernreturn", "___sigwait",
    )
    mach_msg_markers = ("_mach_msg_trap", "_mach_msg_overwrite_trap", "_mach_msg")

    def classify_wait_state(name):
        if name == "_select":
            return "WAIT_POLL_SELECT"
        for m in poll_markers:
            if m in name:
                return "WAIT_POLL_SELECT"
        for m in nanosleep_markers:
            if m in name:
                return "WAIT_NANOSLEEP_SEM"
        for m in cv_markers:
            if m in name:
                return "WAIT_CV_LOCK"
        for m in mach_msg_markers:
            if m in name:
                return "WAIT_MACH_MSG"
        return "ON_CPU"

    def is_idle_sym(name):
        return classify_wait_state(name) != "ON_CPU"

    def agg_wait_states(raw_counts):
        ws = {
            "ON_CPU": 0,
            "WAIT_POLL_SELECT": 0,
            "WAIT_NANOSLEEP_SEM": 0,
            "WAIT_CV_LOCK": 0,
            "WAIT_MACH_MSG": 0,
        }
        for a, n in raw_counts.items():
            nm = sym_map.get(a, "0x%08x" % a)
            st_name = classify_wait_state(nm)
            ws[st_name] = ws.get(st_name, 0) + n
        total = sum(ws.values()) or 1
        out_ws = {}
        for k in ("ON_CPU", "WAIT_POLL_SELECT", "WAIT_NANOSLEEP_SEM", "WAIT_CV_LOCK", "WAIT_MACH_MSG"):
            out_ws[k] = {"count": ws[k], "pct": round(100.0 * ws[k] / total, 1)}
        return out_ws

    def build_timeline(raw_map, th0_cnt_map, act_cnt_map, step_s):
        buckets = []
        all_keys = sorted(set(raw_map.keys()) | set(act_cnt_map.keys()))
        for bidx in all_keys:
            raw_b = raw_map.get(bidx, {})
            ws = {
                "ON_CPU": 0,
                "WAIT_POLL_SELECT": 0,
                "WAIT_NANOSLEEP_SEM": 0,
                "WAIT_CV_LOCK": 0,
                "WAIT_MACH_MSG": 0,
            }
            sym_c = {}
            for a, n in raw_b.items():
                nm = sym_map.get(a, "0x%08x" % a)
                st_name = classify_wait_state(nm)
                ws[st_name] = ws.get(st_name, 0) + n
                sym_c[nm] = sym_c.get(nm, 0) + n
            top_b = sorted(sym_c.items(), key=lambda kv: -kv[1])[:5]
            buckets.append({
                "t_start_s": bidx * step_s,
                "t_end_s": (bidx + 1) * step_s,
                "th0_samples": th0_cnt_map.get(bidx, 0),
                "other_active_samples": act_cnt_map.get(bidx, 0),
                "th0_states": ws,
                "top_th0_syms": [{"sym": k, "count": v} for k, v in top_b],
            })
        return buckets

    def agg_single(raw_counts, skip_idle=True):
        c = {}
        for a, n in raw_counts.items():
            nm = sym_map.get(a, "0x%08x" % a)
            if skip_idle and is_idle_sym(nm):
                continue
            c[nm] = c.get(nm, 0) + n
        total = sum(c.values()) or 1
        items = sorted(c.items(), key=lambda kv: -kv[1])[:20]
        return [{"sym": k, "count": v, "pct": round(100.0 * v / total, 1)} for k, v in items], sum(c.values())

    def agg_pair(raw_pairs, skip_idle=True):
        c = {}
        for (la, sa), n in raw_pairs.items():
            sn = sym_map.get(sa, "0x%08x" % sa)
            ln = sym_map.get(la, "0x%08x" % la)
            if skip_idle and is_idle_sym(sn):
                continue
            key = "%s -> %s" % (ln, sn)
            c[key] = c.get(key, 0) + n
        total = sum(c.values()) or 1
        items = sorted(c.items(), key=lambda kv: -kv[1])[:20]
        return [{"pair": k, "count": v, "pct": round(100.0 * v / total, 1)} for k, v in items]

    def agg_folded(raw_stacks, skip_idle=True):
        c = {}
        for chain, n in raw_stacks.items():
            if not chain:
                continue
            leaf = sym_map.get(chain[0], "0x%08x" % chain[0])
            if skip_idle and is_idle_sym(leaf):
                continue
            rev_syms = []
            for a in reversed(chain):
                nm = sym_map.get(a, "0x%08x" % a).replace(";", "_")
                rev_syms.append(nm)
            key = ";".join(rev_syms)
            c[key] = c.get(key, 0) + n
        return sorted(c.items(), key=lambda kv: -kv[1])

    def agg_blocked_stacks(raw_stacks):
        c = {}
        for chain, n in raw_stacks.items():
            if not chain:
                continue
            leaf = sym_map.get(chain[0], "0x%08x" % chain[0])
            cls = classify_wait_state(leaf)
            rev_syms = []
            for a in reversed(chain):
                nm = sym_map.get(a, "0x%08x" % a).replace(";", "_")
                rev_syms.append(nm)
            key = "%s|%s" % (cls, ";".join(rev_syms))
            c[key] = c.get(key, 0) + n
        items = sorted(c.items(), key=lambda kv: -kv[1])[:20]
        out = []
        for k, v in items:
            cls, stack_s = k.split("|", 1)
            out.append({"wait_class": cls, "count": v, "stack": stack_s})
        return out

    top_srr0, active_total = agg_single(srr0_counts, skip_idle=True)
    top_lr, _ = agg_single(lr_counts, skip_idle=True)
    top_pairs = agg_pair(pair_counts, skip_idle=True)
    th0_top_srr0, th0_total = agg_single(th0_srr0, skip_idle=False)
    th0_top_lr, _ = agg_single(th0_lr, skip_idle=False)
    th0_top_pairs = agg_pair(th0_pair, skip_idle=False)
    th0_folded = agg_folded(th0_stack_counts, skip_idle=False)
    th0_wait_states = agg_wait_states(th0_srr0)
    blocked_wait_states = agg_wait_states(blocked_srr0_counts)
    top_blocked_stacks = agg_blocked_stacks(blocked_stack_counts)
    timeline_5s = build_timeline(th0_timeline_raw, th0_bucket_samples, active_bucket_samples, 5)
    timeline_1s = build_timeline(th0_timeline_1s_raw, th0_bucket_1s_samples, active_bucket_1s_samples, 1)

    if opts.folded:
        ff = open(opts.folded, "wb")
        try:
            for stack_str, cnt_val in th0_folded:
                ff.write(("%s %d\n" % (stack_str, cnt_val)).encode("utf-8"))
        finally:
            ff.close()

    malloc_err_count = 0
    if isinstance(signal_markers, dict):
        counts_m = signal_markers.get("counts") if isinstance(signal_markers.get("counts"), dict) else signal_markers
        try:
            malloc_err_count = int(counts_m.get("malloc_error_break", 0) or 0)
        except Exception:
            malloc_err_count = 0

    res = {
        "version": 2.2,
        "sym_source": sym_source,
        "syms_cache_status": syms_cache_status,
        "sym_regions_count": len(vmmap_regions),
        "malloc_error_break_count": malloc_err_count,
        "malloc_error_break_hits": bool(malloc_err_count > 0),
        "pid": pid,
        "duration_s": round(time.time() - t0, 1),
        "interval_s": interval,
        "sample_waiting_every": wait_every,
        "stack_depth": max_depth,
        "folded_path": opts.folded,
        "samples_ok": samples_ok,
        "th0_samples": th0_samples,
        "th0_total": th0_total,
        "blocked_threads_sampled": blocked_threads_sampled,
        "max_sleep_time_s": max_sleep_time,
        "threads_seen": threads_seen,
        "threads_suspended": threads_suspended,
        "threads_skipped": threads_skipped,
        "suspend_ratio_pct": round(100.0 * threads_suspended / (threads_seen or 1), 1),
        "active_thread_samples": active_total,
        "unique_addrs": len(unique_addrs),
        "all_threads_run_states": all_run_states,
        "task_events_delta": task_events_delta,
        "signal_markers": signal_markers,
        "th0_wait_states": th0_wait_states,
        "blocked_wait_states": blocked_wait_states,
        "top_blocked_stacks": top_blocked_stacks,
        "timeline_1s": timeline_1s,
        "timeline_5s": timeline_5s,
        "top_srr0": top_srr0,
        "top_lr": top_lr,
        "top_pairs": top_pairs,
        "th0_top_srr0": th0_top_srr0,
        "th0_top_lr": th0_top_lr,
        "th0_top_pairs": th0_top_pairs,
        "th0_top_folded": [{"stack": k, "count": v} for k, v in th0_folded[:25]],
    }
    f = open(opts.out, "wb")
    try:
        f.write(json.dumps(res, indent=2).encode("utf-8"))
    finally:
        f.close()

    print(
        "FAST_HIST_V2_DONE samples_ok=%d th0=%d active=%d blocked=%d uniq=%d suspended=%d/%d (%.1f%%) interval=%.3fs"
        % (
            samples_ok, th0_samples, active_total, blocked_threads_sampled, len(unique_addrs),
            threads_suspended, threads_seen, res["suspend_ratio_pct"], interval,
        )
    )
    if task_events_delta:
        print("TASK_EVENTS_DELTA: %s" % json.dumps(task_events_delta))
    print("SIGNAL_MARKERS: %s" % json.dumps(signal_markers["counts"]))
    print("=== TH0 WAIT STATES ===")
    for k in ("ON_CPU", "WAIT_POLL_SELECT", "WAIT_NANOSLEEP_SEM", "WAIT_CV_LOCK", "WAIT_MACH_MSG"):
        v = th0_wait_states[k]
        print("  %-20s %4d (%4.1f%%)" % (k, v["count"], v["pct"]))
    print("=== TOP BLOCKED STACKS ===")
    for r in top_blocked_stacks[:10]:
        print("  [%s] %4d  %s" % (r["wait_class"], r["count"], r["stack"][-140:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
