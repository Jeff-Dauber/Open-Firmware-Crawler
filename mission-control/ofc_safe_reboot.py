#!/usr/bin/env python3
"""
ofc_safe_reboot.py — Thermal-Safe Warm-Reboot Gate for PowerMac11,2 (G5 Quad).

Why this exists:
  On a PowerMac11,2 with an aged Delphi LCS upper block (Card A air pocket),
  `CPU A0/A1` climb ~+6.5 C/s at 2.50 GHz. Issuing `shutdown -r now` while
  CPU A is at 85-91 C sends a hot die directly into BootROM 5.2.7f1's
  pre-nvramrc 2.50 GHz POST (~1.5 s margin to SATN 99.0 C Vcore kill /
  CHECKSTOP* red LED, requiring a manual cold power-cycle).

What this tool does before `shutdown -r now`:
  1. Verifies live `sysctl -n hw.model` matches `--expect-model` (default `PowerMac11,2`).
  2. Touches `/tmp/ofc_lock_125ghz` on target (via stdin `sh -s`) so the thermal
     governor holds 1.25 GHz for rapid cool-down (replacing unsupported `pmset -a reduce 1`),
     and removes it automatically if `--execute` aborts before reboot.
  3. Polls `ioreg -c IOHWSensor -r` until max CPU diode <= `--max-temp-c` (default 62.0 C)
     for `--stable-samples` consecutive reads (default 2), or aborts safely on timeout!
  4. Scrubs poisoned NVRAM keys (`load-size`, `aapl,debug-mb`) if present.
  5. Runs `sync; sync; shutdown -r now` (strictly skipped unless `--execute` is passed).
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional, Tuple

VERSION = "2.2.0"
LOCK_FILE = "/tmp/ofc_lock_125ghz"
POISONED_NVRAM_KEYS = ("load-size", "aapl,debug-mb", "ram-size")

CPU_TEMP_RE = re.compile(
    r'"current-value"\s*=\s*(\d+)\s+.*?"location"\s*=\s*"(CPU\s+[AB][01]\s+DIODE\s+TEMP)"',
    re.I,
)


def parse_cpu_temps_c(ioreg_text: str) -> Dict[str, float]:
    """Parse pasted `"current-value" ... "location" ...` lines from `ioreg -c IOHWSensor -r`."""
    temps: Dict[str, float] = {}
    for line in ioreg_text.splitlines():
        m = CPU_TEMP_RE.search(line)
        if m:
            raw_q16 = int(m.group(1))
            label = m.group(2).strip().upper()
            temps[label] = round(raw_q16 / 65536.0, 2)
    return temps


def evaluate_thermal_gate(
    temps_c: Dict[str, float],
    max_temp_c: float = 62.0,
) -> Tuple[bool, Optional[float], str]:
    if not temps_c:
        return False, None, "NO_CPU_TEMP_SENSORS"
    peak = max(temps_c.values())
    hot_label = max(temps_c, key=lambda k: temps_c[k])
    if peak <= max_temp_c:
        return True, peak, f"COOL ({hot_label}={peak:.2f}C <= {max_temp_c:.1f}C)"
    return False, peak, f"HOT ({hot_label}={peak:.2f}C > {max_temp_c:.1f}C)"


def decide_reboot_action(
    *,
    live_model: str,
    expect_model: str,
    samples: List[Dict[str, float]],
    max_temp_c: float = 62.0,
    stable_samples: int = 2,
) -> Tuple[bool, str]:
    got = (live_model or "").strip()
    if got != expect_model:
        return False, f"ABORT_MODEL_MISMATCH: expected {expect_model!r}, got {got!r}"
    if stable_samples < 1:
        raise ValueError("stable_samples must be >= 1")
    streak = 0
    last_msg = "NO_SAMPLES"
    for temps in samples:
        ok, _peak, msg = evaluate_thermal_gate(temps, max_temp_c=max_temp_c)
        last_msg = msg
        if ok:
            streak += 1
            if streak >= stable_samples:
                return True, f"ALLOW_REBOOT after {streak} cool sample(s): {msg}"
        else:
            streak = 0
    return False, f"BLOCK_REBOOT_TIMEOUT (streak={streak}/{stable_samples}): {last_msg}"


def build_lock_script(action: str, lock_path: str = LOCK_FILE) -> str:
    if action == "acquire":
        return f"touch {lock_path}\n"
    if action == "release":
        return f"rm -f {lock_path}\n"
    raise ValueError(f"Unknown lock action: {action!r}")


def _ssh_exec(
    host: str,
    ssh_key: str,
    cmd: str,
    timeout: int = 15,
    stdin_text: Optional[str] = None,
) -> Tuple[int, str, str]:
    ssh_opts = [
        "-i", ssh_key,
        "-o", "BatchMode=yes",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "StrictHostKeyChecking=no",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
        "-o", "ConnectTimeout=10",
    ]
    p = subprocess.run(
        ["ssh"] + ssh_opts + [host, cmd],
        input=(stdin_text.replace("\r\n", "\n").encode("utf-8") if stdin_text is not None else None),
        capture_output=True,
        timeout=timeout,
    )
    return (
        p.returncode,
        (p.stdout or b"").decode("utf-8", "replace"),
        (p.stderr or b"").decode("utf-8", "replace"),
    )


def run_live(
    args: argparse.Namespace,
    ssh_fn: Callable[..., Tuple[int, str, str]] = _ssh_exec,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    rc, out, err = ssh_fn(args.host, args.ssh_key, "sysctl -n hw.model")
    if rc != 0:
        print(f"[!] SSH failed: {err.strip()}", file=sys.stderr)
        return 2
    model = out.strip()
    if model != args.expect_model:
        print(f"[!] ABORT: expected hw.model={args.expect_model!r}, got {model!r}", file=sys.stderr)
        return 3
    print(f"[+] Verified target model: {model} @ {args.host}")

    lock_acquired = False
    reboot_dispatched = False
    if args.execute:
        lrc, _lout, lerr = ssh_fn(
            args.host,
            args.ssh_key,
            "sh -s",
            stdin_text=build_lock_script("acquire"),
        )
        if lrc != 0:
            print(f"[!] ABORT: failed to touch {LOCK_FILE} (rc={lrc}): {lerr.strip()}", file=sys.stderr)
            return 5
        lock_acquired = True
        print(f"[+] Touched {LOCK_FILE} via sh -s (1.25 GHz cool-down hold)")

    try:
        t0 = time.time()
        streak = 0
        while time.time() - t0 < args.timeout_s:
            rc, out, _ = ssh_fn(
                args.host,
                args.ssh_key,
                'ioreg -c IOHWSensor -r | grep -E \'"location"|"current-value"\' | paste - -',
            )
            temps = parse_cpu_temps_c(out) if rc == 0 else {}
            ok, _peak, msg = evaluate_thermal_gate(temps, max_temp_c=args.max_temp_c)
            print(f"  [t+{time.time()-t0:4.1f}s] {msg} (streak={streak + (1 if ok else -streak)}/{args.stable_samples})")
            if ok:
                streak += 1
                if streak >= args.stable_samples:
                    if not args.execute:
                        print("[DRY-RUN] Gate PASSED — pass --execute to scrub NVRAM poison & reboot.")
                        return 0
                    scrub_cmd = (
                        "(/usr/sbin/nvram -d load-size 2>/dev/null || true); "
                        "(/usr/sbin/nvram -d aapl,debug-mb 2>/dev/null || true); "
                        "(/usr/sbin/nvram -d ram-size 2>/dev/null || true); "
                        "(/usr/sbin/diskutil unmount /private/var/run/ofc_ram 2>/dev/null || true); "
                        "sync; sync; nohup sh -c 'sleep 1; /sbin/shutdown -r now' >/dev/null 2>&1 &"
                    )
                    rrc, _rout, rerr = ssh_fn(args.host, args.ssh_key, scrub_cmd)
                    if rrc != 0:
                        print(f"[!] ABORT: reboot dispatch failed (rc={rrc}): {rerr.strip()}", file=sys.stderr)
                        return 6
                    reboot_dispatched = True
                    print("[+] Thermal gate passed; NVRAM scrubbed and reboot dispatched.")
                    return 0
            else:
                streak = 0
            sleep_fn(args.poll_s)

        print(f"[!] ABORT: CPU did not cool below {args.max_temp_c:.1f}C within {args.timeout_s:.0f}s (zero reboot issued).", file=sys.stderr)
        return 4
    finally:
        if lock_acquired and not reboot_dispatched:
            try:
                rl_rc, _rl_out, rl_err = ssh_fn(
                    args.host,
                    args.ssh_key,
                    "sh -s",
                    stdin_text=build_lock_script("release"),
                )
                if rl_rc == 0:
                    print(f"[+] Removed {LOCK_FILE} after abort before reboot.")
                else:
                    print(
                        f"[!] WARN: failed to remove {LOCK_FILE} (rc={rl_rc}): {rl_err.strip()}",
                        file=sys.stderr,
                    )
            except Exception as exc:
                print(f"[!] WARN: failed to remove {LOCK_FILE}: {exc}", file=sys.stderr)


def _run_selftest() -> int:
    # Real Q16.16 fixtures modeled directly on live 2026-12-24 Quad output
    hot_ioreg = "\n".join([
        '      "current-value" = 5192704\t      "location" = "CPU A0 DIODE TEMP"',
        '      "current-value" = 5221376\t      "location" = "CPU A1 DIODE TEMP"',
        '      "current-value" = 2723840\t      "location" = "CPU B0 DIODE TEMP"',
        '      "current-value" = 2748416\t      "location" = "CPU B1 DIODE TEMP"',
    ])
    cool_ioreg = "\n".join([
        '      "current-value" = 3735552\t      "location" = "CPU A0 DIODE TEMP"',  # 57.00 C
        '      "current-value" = 3801088\t      "location" = "CPU A1 DIODE TEMP"',  # 58.00 C
        '      "current-value" = 2621440\t      "location" = "CPU B0 DIODE TEMP"',  # 40.00 C
        '      "current-value" = 2686976\t      "location" = "CPU B1 DIODE TEMP"',  # 41.00 C
    ])
    th = parse_cpu_temps_c(hot_ioreg)
    tc = parse_cpu_temps_c(cool_ioreg)
    assert abs(th["CPU A1 DIODE TEMP"] - 79.67) < 0.02
    assert abs(tc["CPU A1 DIODE TEMP"] - 58.00) < 0.02

    # 1. Hot reboot blocked
    ok, msg = decide_reboot_action(live_model="PowerMac11,2", expect_model="PowerMac11,2", samples=[th, th], max_temp_c=62.0)
    assert not ok and "BLOCK_REBOOT_TIMEOUT" in msg

    # 2. Single cool dip is NOT enough when stable_samples=2
    ok2, _ = decide_reboot_action(live_model="PowerMac11,2", expect_model="PowerMac11,2", samples=[th, tc, th], max_temp_c=62.0, stable_samples=2)
    assert not ok2

    # 3. Cooling to 2 consecutive cool samples allows reboot
    ok3, msg3 = decide_reboot_action(live_model="PowerMac11,2", expect_model="PowerMac11,2", samples=[th, tc, tc], max_temp_c=62.0, stable_samples=2)
    assert ok3 and "ALLOW_REBOOT" in msg3

    # 4. Wrong model blocked immediately
    ok4, msg4 = decide_reboot_action(live_model="PowerMac12,1", expect_model="PowerMac11,2", samples=[tc, tc])
    assert not ok4 and "MODEL_MISMATCH" in msg4

    # 5. Missing sensors blocked (fail-closed!)
    ok5, msg5 = decide_reboot_action(live_model="PowerMac11,2", expect_model="PowerMac11,2", samples=[{}, {}])
    assert not ok5 and "NO_CPU_TEMP_SENSORS" in msg5

    # 6. Lock file acquired via stdin `sh -s` and released on timeout abort (zero `pmset -a reduce 1`)
    calls_abort: List[Tuple[str, Optional[str]]] = []

    def _mock_abort(host, key, cmd, timeout=15, stdin_text=None):
        calls_abort.append((cmd, stdin_text))
        if cmd == "sysctl -n hw.model":
            return 0, "PowerMac11,2\n", ""
        if cmd.startswith("ioreg "):
            return 0, hot_ioreg, ""
        return 0, "", ""

    ns_abort = argparse.Namespace(
        host="mock", ssh_key="mock", expect_model="PowerMac11,2",
        max_temp_c=62.0, stable_samples=2, poll_s=0.0, timeout_s=0.05, execute=True,
    )
    rc_abort = run_live(ns_abort, ssh_fn=_mock_abort, sleep_fn=lambda _s: time.sleep(0.02))
    assert rc_abort == 4
    assert calls_abort[1] == ("sh -s", f"touch {LOCK_FILE}\n")
    assert calls_abort[-1] == ("sh -s", f"rm -f {LOCK_FILE}\n")
    assert not any("pmset" in c[0] for c in calls_abort)

    # 7. Lock file acquired & kept when cool-down succeeds and reboot is dispatched
    calls_ok: List[Tuple[str, Optional[str]]] = []

    def _mock_ok(host, key, cmd, timeout=15, stdin_text=None):
        calls_ok.append((cmd, stdin_text))
        if cmd == "sysctl -n hw.model":
            return 0, "PowerMac11,2\n", ""
        if cmd.startswith("ioreg "):
            return 0, cool_ioreg, ""
        return 0, "", ""

    ns_ok = argparse.Namespace(
        host="mock", ssh_key="mock", expect_model="PowerMac11,2",
        max_temp_c=62.0, stable_samples=2, poll_s=0.0, timeout_s=5.0, execute=True,
    )
    rc_ok = run_live(ns_ok, ssh_fn=_mock_ok, sleep_fn=lambda _s: None)
    assert rc_ok == 0
    assert calls_ok[1] == ("sh -s", f"touch {LOCK_FILE}\n")
    assert not any(c[1] == f"rm -f {LOCK_FILE}\n" for c in calls_ok)
    assert any("shutdown -r now" in c[0] for c in calls_ok)
    assert any("nvram -d ram-size" in c[0] for c in calls_ok)
    assert any("diskutil unmount /private/var/run/ofc_ram" in c[0] for c in calls_ok)

    # 8. Dry-run never touches lock file or reboots
    calls_dry: List[Tuple[str, Optional[str]]] = []

    def _mock_dry(host, key, cmd, timeout=15, stdin_text=None):
        calls_dry.append((cmd, stdin_text))
        if cmd == "sysctl -n hw.model":
            return 0, "PowerMac11,2\n", ""
        if cmd.startswith("ioreg "):
            return 0, cool_ioreg, ""
        return 0, "", ""

    ns_dry = argparse.Namespace(
        host="mock", ssh_key="mock", expect_model="PowerMac11,2",
        max_temp_c=62.0, stable_samples=2, poll_s=0.0, timeout_s=5.0, execute=False,
    )
    assert run_live(ns_dry, ssh_fn=_mock_dry, sleep_fn=lambda _s: None) == 0
    assert not any(c[0] == "sh -s" for c in calls_dry)
    assert not any("shutdown" in c[0] for c in calls_dry)

    # 9. Zero pmset calls anywhere in active code; lock release on reboot-dispatch failure
    calls_rfail: List[Tuple[str, Optional[str]]] = []

    def _mock_rfail(host, key, cmd, timeout=15, stdin_text=None):
        calls_rfail.append((cmd, stdin_text))
        if cmd == "sysctl -n hw.model":
            return 0, "PowerMac11,2\n", ""
        if cmd.startswith("ioreg "):
            return 0, cool_ioreg, ""
        if "shutdown -r now" in cmd:
            return 1, "", "dispatch failed"
        return 0, "", ""

    assert run_live(ns_ok, ssh_fn=_mock_rfail, sleep_fn=lambda _s: None) == 6
    assert calls_rfail[-1] == ("sh -s", f"rm -f {LOCK_FILE}\n")
    assert "\r" not in build_lock_script("acquire") and "\r" not in build_lock_script("release")

    print(f"[PASS] ofc_safe_reboot.py v{VERSION} selftest: 9/9 checks OK (hot block, debounce, cool allow, model guard, fail-closed, lock sh -s LF-only acquire/release/keep/dry-run)")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Thermal-safe warm-reboot gate for PowerMac11,2")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--host", default="root@192.168.10.200")
    ap.add_argument("--ssh-key", default=r"<HOST_USER_PATH>")
    ap.add_argument("--expect-model", default="PowerMac11,2")
    ap.add_argument("--max-temp-c", type=float, default=62.0)
    ap.add_argument("--stable-samples", type=int, default=2)
    ap.add_argument("--poll-s", type=float, default=2.0)
    ap.add_argument("--timeout-s", type=float, default=90.0)
    ap.add_argument("--execute", action="store_true", help="Actually touch /tmp/ofc_lock_125ghz, scrub NVRAM & reboot (default dry-run)")
    args = ap.parse_args(argv)
    if args.selftest:
        return _run_selftest()
    return run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
