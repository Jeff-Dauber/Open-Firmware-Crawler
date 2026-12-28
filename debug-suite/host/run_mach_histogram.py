#!/usr/bin/env python3
"""
run_mach_histogram.py

Runs repeated ofc_mach_debugger.py --snapshot --threads --resolve-syms samples
for N seconds against powerfox (zero /usr/bin/sample, zero SIGBUS), and emits
top-15 srr0, top-15 lr caller, and top-15 (lr -> srr0) call-pair histograms.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import pathlib
import subprocess
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MACH_DBG = pathlib.Path(__file__).resolve().parent / "ofc_mach_debugger.py"

IDLE_MARKERS = (
    "___psynch_cvwait",
    "_mach_msg_trap",
    "_kevent",
    "___workq_kernreturn",
    "___select",
    "_poll",
    "__select",
)


def is_idle(sym: str) -> bool:
    return any(m in sym for m in IDLE_MARKERS)


def short_sym(sym: str) -> str:
    if not sym:
        return "(none)"
    parts = sym.split(" ", 1)
    name = parts[1] if len(parts) > 1 else parts[0]
    name = name.split(" (+", 1)[0]
    if len(name) > 95:
        name = name[:92] + "..."
    return name


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.10.200")
    ap.add_argument("--ssh-key", required=True)
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--proc", default="powerfox")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else (REPO_ROOT / "captures" / "powerfox_cnn_trace" / f"mach_hist_{stamp}")
    out_dir.mkdir(parents=True, exist_ok=True)

    srr0_all = collections.Counter()
    lr_all = collections.Counter()
    pair_all = collections.Counter()
    th0_srr0 = collections.Counter()
    th0_lr = collections.Counter()
    th0_pair = collections.Counter()
    bc_all = collections.Counter()
    samples_ok = 0
    th0_active = 0
    t0 = time.monotonic()
    deadline = t0 + args.duration

    cmd = [
        sys.executable, str(MACH_DBG),
        "--transport", "ssh",
        "--host", args.host,
        "--ssh-key", args.ssh_key,
        "--snapshot", "--threads", "--resolve-syms",
        "--procs", args.proc,
    ]

    while time.monotonic() < deadline:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        except subprocess.TimeoutExpired:
            continue
        if res.returncode != 0 or not res.stdout.strip():
            continue
        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError:
            continue
        results = data.get("results", [])
        if not results:
            continue
        p = results[0]
        if p.get("status") != "OK":
            continue
        samples_ok += 1
        for th in p.get("threads", []):
            s_raw = str(th.get("srr0_sym") or th.get("srr0") or "")
            l_raw = str(th.get("lr_sym") or th.get("lr") or "")
            if is_idle(s_raw):
                continue
            s = short_sym(s_raw)
            l = short_sym(l_raw)
            srr0_all[s] += 1
            lr_all[l] += 1
            pair_all[f"{l} -> {s}"] += 1
            if th.get("idx") == 0:
                th0_active += 1
                th0_srr0[s] += 1
                th0_lr[l] += 1
                th0_pair[f"{l} -> {s}"] += 1
                for frame in th.get("backchain_sym", []):
                    bc_all[short_sym(str(frame))] += 1

    total_active = sum(srr0_all.values()) or 1
    out = {
        "duration_s": round(time.monotonic() - t0, 1),
        "samples_ok": samples_ok,
        "total_active_thread_samples": sum(srr0_all.values()),
        "th0_active_samples": th0_active,
        "top_srr0": [{"sym": k, "count": v, "pct": round(100.0 * v / total_active, 1)} for k, v in srr0_all.most_common(15)],
        "top_lr": [{"sym": k, "count": v, "pct": round(100.0 * v / total_active, 1)} for k, v in lr_all.most_common(15)],
        "top_pairs": [{"pair": k, "count": v, "pct": round(100.0 * v / total_active, 1)} for k, v in pair_all.most_common(15)],
        "th0_top_srr0": [{"sym": k, "count": v} for k, v in th0_srr0.most_common(15)],
        "th0_top_lr": [{"sym": k, "count": v} for k, v in th0_lr.most_common(15)],
        "th0_top_pairs": [{"pair": k, "count": v} for k, v in th0_pair.most_common(15)],
        "th0_backchain_top": [{"sym": k, "count": v} for k, v in bc_all.most_common(15)],
    }
    (out_dir / "histogram.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"HIST_OUT={out_dir / 'histogram.json'}")
    print(f"SAMPLES_OK={samples_ok} ACTIVE={sum(srr0_all.values())} TH0_ACTIVE={th0_active}")
    print("=== TOP 15 SRR0 ===")
    for row in out["top_srr0"]:
        print(f"  {row['count']:3d} ({row['pct']:4.1f}%)  {row['sym']}")
    print("=== TOP 15 LR CALLERS ===")
    for row in out["top_lr"]:
        print(f"  {row['count']:3d} ({row['pct']:4.1f}%)  {row['sym']}")
    print("=== TOP 15 (LR -> SRR0) PAIRS ===")
    for row in out["top_pairs"]:
        print(f"  {row['count']:3d} ({row['pct']:4.1f}%)  {row['pair']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
