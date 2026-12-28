#!/usr/bin/env python3
r"""
OFC Self-Contained Supervisor & Heartbeat Watchdog (`ofc_supervisor.py`)
------------------------------------------------------------------------
Pure-stdlib Windows/cross-platform daemon that launches and supervises BOTH:
  1. `live_of_window.py`       (OFC Mission Control v2.4 GUI, `http://127.0.0.1:4249/status`)
  2. `ofc_headless_netboot.py` (RAM-only BOOTP/DHCP/BSDP + TFTP on `192.168.10.100:67/69`)

Features:
  - Single-instance HTTP health endpoint on `http://127.0.0.1:4250/health`
    (if already running, calls `POST http://127.0.0.1:4249/focus` and exits 0).
  - Classifies each daemon as `ok`, `yielded` (`hud_pause.lock` fresh < 35s —
    NEVER treated as stalled!), `stalled` (heartbeat stale > 20s), or `stopped`.
  - Adopts already-running healthy instances instead of respawning them.
  - Auto-restarts stopped/stalled daemons with exponential backoff (`2s..30s`),
    preserving Mission Control's last known `muted` and `volume_pct` state.
  - Logs all state transitions to `live_session/ofc_supervisor.log` and fires
    non-blocking Windows balloon/toast notification + optional `--webhook <url>`.
  - Supports `--selftest`, `--once`, `--webhook <url>`, `--no-toast`, and
    safe `pythonw.exe` stdio redirection to `ofc_supervisor.log`.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import http.server
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

HERE_DIR = pathlib.Path(__file__).resolve().parent
LOG_FILE = HERE_DIR / "ofc_supervisor.log"
NETBOOT_LOG_FILE = HERE_DIR / "netboot_daemon.log"
STATUS_FILE = HERE_DIR / "ofc_supervisor_status.json"
PAUSE_LOCK_FILE = HERE_DIR / "hud_pause.lock"
NETBOOT_HB_FILE = HERE_DIR / "netboot_heartbeat.json"
MC_SCRIPT = HERE_DIR / "live_of_window.py"
NETBOOT_SCRIPT = HERE_DIR / "ofc_headless_netboot.py"

SUP_HOST = "127.0.0.1"
SUP_PORT = 4250
MC_PORT = 4249
DEFAULT_SERVER_IP = "192.168.10.100"
DEFAULT_CLIENT_IP = "192.168.10.200"
STALE_SEC = 20.0
LOCK_FRESH_SEC = 35.0
BACKOFF_INIT = 2.0
BACKOFF_MAX = 30.0
HEALTHY_RESET_SEC = 10.0
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
DETACHED_PROCESS = 0x00000008 if sys.platform == "win32" else 0

_LOG_STREAM: Optional[Any] = None


def _ensure_stdio_streams(log_path: pathlib.Path = LOG_FILE) -> bool:
    """Redirect None/unwritable stdout & stderr (under pythonw.exe) to log_path."""
    global _LOG_STREAM
    redirected = False
    need_out = sys.stdout is None
    need_err = sys.stderr is None
    if not need_out:
        try:
            sys.stdout.write("")
        except Exception:
            need_out = True
    if not need_err:
        try:
            sys.stderr.write("")
        except Exception:
            need_err = True
    if need_out or need_err:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if _LOG_STREAM is None or _LOG_STREAM.closed:
                _LOG_STREAM = log_path.open("a", encoding="utf-8", buffering=1)
                _LOG_STREAM.write(
                    f"\n--- OFC Supervisor launch @ {dt.datetime.now().isoformat(timespec='seconds')} (pid={os.getpid()}) ---\n"
                )
            if need_out:
                sys.stdout = _LOG_STREAM  # type: ignore[assignment]
                redirected = True
            if need_err:
                sys.stderr = _LOG_STREAM  # type: ignore[assignment]
                redirected = True
        except Exception:
            pass
    return redirected


_ensure_stdio_streams()


def log_msg(msg: str, log_path: pathlib.Path = LOG_FILE) -> None:
    line = f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def _http_json(
    url: str,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 1.2,
) -> Optional[Dict[str, Any]]:
    data = json.dumps(payload if payload is not None else {}).encode("utf-8") if method == "POST" else None
    req = urllib.request.Request(url, method=method, data=data)
    if method == "POST":
        req.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            if not (200 <= resp.status < 300):
                return None
            raw = resp.read().decode("utf-8", errors="replace").strip()
            return json.loads(raw) if raw else {"ok": True}
    except Exception:
        return None


def _is_windows_apps_stub(p: pathlib.Path) -> bool:
    return "windowsapps" in str(p).lower()


def find_python_executables() -> Tuple[pathlib.Path, pathlib.Path]:
    """Return `(python_exe, pythonw_exe)` preferring real installs outside WindowsApps."""
    cands_py: List[pathlib.Path] = []
    cands_pyw: List[pathlib.Path] = []
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        cands_py.append(pathlib.Path(local_app) / "Python" / "bin" / "python.exe")
        cands_pyw.append(pathlib.Path(local_app) / "Python" / "bin" / "pythonw.exe")
    cands_py.append(pathlib.Path(r"<HOST_USER_PATH>"))
    cands_pyw.append(pathlib.Path(r"<HOST_USER_PATH>"))
    cur = pathlib.Path(sys.executable)
    cands_py.append(cur.with_name("python.exe"))
    cands_pyw.append(cur.with_name("pythonw.exe"))
    w_py = shutil.which("python")
    w_pyw = shutil.which("pythonw")
    if w_py:
        cands_py.append(pathlib.Path(w_py))
    if w_pyw:
        cands_pyw.append(pathlib.Path(w_pyw))

    py_exe = next((p for p in cands_py if p.exists() and not _is_windows_apps_stub(p)), cur)
    pyw_exe = next((p for p in cands_pyw if p.exists() and not _is_windows_apps_stub(p)), py_exe)
    return py_exe, pyw_exe


def is_pid_alive(pid: Optional[int]) -> bool:
    if not pid or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            if k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return False
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def terminate_pid(pid: Optional[int]) -> None:
    if not pid or pid <= 0 or pid == os.getpid():
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                timeout=4,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            os.kill(pid, 15)
    except Exception:
        pass


def is_pause_lock_fresh(lock_path: pathlib.Path = PAUSE_LOCK_FILE, max_age_s: float = LOCK_FRESH_SEC, now: Optional[float] = None) -> bool:
    try:
        if not lock_path.exists():
            return False
        ts_now = time.time() if now is None else now
        age = ts_now - lock_path.stat().st_mtime
        return 0.0 <= age < max_age_s
    except OSError:
        return False


def classify_mission_control(
    status: Optional[Dict[str, Any]],
    pause_lock_fresh: bool = False,
    stale_sec: float = STALE_SEC,
    now: Optional[float] = None,
) -> Tuple[str, Dict[str, Any]]:
    """Classify Mission Control as `ok`, `yielded`, `stalled`, or `stopped`."""
    ts_now = time.time() if now is None else now
    if not isinstance(status, dict) or status.get("app") != "ofc_mission_control":
        return "stopped", {"pid": None, "worker_hb_age_s": None, "ui_hb_age_s": None}

    w_ts = status.get("worker_hb_ts")
    u_ts = status.get("ui_hb_ts")
    w_age = round(ts_now - float(w_ts), 2) if isinstance(w_ts, (int, float)) else None
    u_age = round(ts_now - float(u_ts), 2) if isinstance(u_ts, (int, float)) else None

    detail = {
        "pid": status.get("pid"),
        "version": status.get("version"),
        "mode": status.get("mode"),
        "online": status.get("online"),
        "target_model": status.get("target_model"),
        "ram_mb": status.get("ram_mb"),
        "os_version": status.get("os_version"),
        "os_build": status.get("os_build"),
        "worker_hb_age_s": w_age,
        "ui_hb_age_s": u_age,
    }
    if pause_lock_fresh or bool(status.get("hud_paused")):
        return "yielded", detail

    # If v2.3+ heartbeat timestamps exist, both must be fresh!
    if w_age is not None or u_age is not None:
        if (w_age is not None and w_age > stale_sec) or (u_age is not None and u_age > stale_sec):
            return "stalled", detail
        return "ok", detail

    # Legacy v2.2 fallback using updated_ts ISO string
    upd_s = status.get("updated_ts")
    if isinstance(upd_s, str):
        try:
            upd_dt = dt.datetime.fromisoformat(upd_s.replace("Z", "+00:00"))
            age = (dt.datetime.now(dt.timezone.utc) - upd_dt).total_seconds()
            detail["worker_hb_age_s"] = round(age, 2)
            if age > stale_sec:
                return "stalled", detail
        except Exception:
            pass
    return "ok", detail


def classify_netboot(
    hb_doc: Optional[Dict[str, Any]],
    stale_sec: float = STALE_SEC,
    now: Optional[float] = None,
    pid_alive_fn: Callable[[Optional[int]], bool] = is_pid_alive,
) -> Tuple[str, Dict[str, Any]]:
    """Classify `ofc_headless_netboot.py` as `ok`, `stalled`, or `stopped`."""
    ts_now = time.time() if now is None else now
    if not isinstance(hb_doc, dict) or hb_doc.get("app") != "ofc_headless_netboot":
        return "stopped", {"pid": None, "hb_age_s": None}

    pid = hb_doc.get("pid")
    hb_ts = hb_doc.get("hb_ts")
    hb_age = round(ts_now - float(hb_ts), 2) if isinstance(hb_ts, (int, float)) else None
    detail = {
        "pid": pid,
        "server_ip": hb_doc.get("server_ip"),
        "client_ip": hb_doc.get("client_ip"),
        "dhcp_port": hb_doc.get("dhcp_port"),
        "tftp_port": hb_doc.get("tftp_port"),
        "bootp_requests": hb_doc.get("bootp_requests", 0),
        "tftp_transfers": hb_doc.get("tftp_transfers", 0),
        "hb_age_s": hb_age,
    }
    if not pid_alive_fn(pid):
        return "stopped", detail
    if hb_age is None or hb_age > stale_sec:
        return "stalled", detail
    return "ok", detail


def next_backoff_sec(current: float) -> float:
    if current <= 0:
        return BACKOFF_INIT
    return min(BACKOFF_MAX, max(BACKOFF_INIT, current * 2.0))


def _send_windows_toast(title: str, body: str) -> None:
    """Non-blocking Windows balloon notification via PowerShell NotifyIcon (no external deps)."""
    if sys.platform != "win32":
        return
    t_esc = title.replace("'", "''")[:64]
    b_esc = body.replace("'", "''")[:200]
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$n = New-Object System.Windows.Forms.NotifyIcon; "
        "$n.Icon = [System.Drawing.SystemIcons]::Information; "
        "$n.BalloonTipTitle = '" + t_esc + "'; "
        "$n.BalloonTipText = '" + b_esc + "'; "
        "$n.Visible = $true; "
        "$n.ShowBalloonTip(4000); "
        "Start-Sleep -Milliseconds 4200; "
        "$n.Dispose()"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def fire_transition_callback(
    daemon: str,
    prev_state: Optional[str],
    new_state: str,
    detail: Dict[str, Any],
    webhook_url: Optional[str] = None,
    enable_toast: bool = True,
    log_path: pathlib.Path = LOG_FILE,
) -> None:
    event = {
        "source": "ofc_supervisor",
        "daemon": daemon,
        "prev_state": prev_state,
        "state": new_state,
        "detail": detail,
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    log_msg(f"STATE {daemon}: {prev_state} -> {new_state} ({json.dumps(detail, separators=(',', ':'))})", log_path)

    if enable_toast and new_state in ("stalled", "stopped", "ok") and prev_state is not None:
        _send_windows_toast(
            f"OFC Supervisor: {daemon}",
            f"{prev_state} -> {new_state} (pid={detail.get('pid')})",
        )

    if webhook_url:
        def _post() -> None:
            _http_json(webhook_url, method="POST", payload=event, timeout=3.0)

        threading.Thread(target=_post, daemon=True).start()


class _HealthHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, code: int, obj: Dict[str, Any]) -> None:
        body = (json.dumps(obj, indent=2) + "\n").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") in ("", "/health", "/status"):
            self._send_json(200, self.server.get_health())  # type: ignore[attr-defined]
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        route = self.path.rstrip("/")
        if route == "/focus":
            res = self.server.on_focus()  # type: ignore[attr-defined]
            self._send_json(200, {"ok": bool(res), "action": "focus"})
        elif route == "/shutdown":
            self._send_json(200, {"ok": True, "action": "shutdown"})
            self.server.on_shutdown()  # type: ignore[attr-defined]
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})


class _SupervisorHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        addr: Tuple[str, int],
        get_health: Callable[[], Dict[str, Any]],
        on_focus: Callable[[], bool],
        on_shutdown: Callable[[], None],
    ) -> None:
        self.get_health = get_health
        self.on_focus = on_focus
        self.on_shutdown = on_shutdown
        super().__init__(addr, _HealthHandler)


class OFCSupervisor:
    def __init__(
        self,
        mc_port: int = MC_PORT,
        sup_port: int = SUP_PORT,
        server_ip: str = DEFAULT_SERVER_IP,
        client_ip: str = DEFAULT_CLIENT_IP,
        stale_sec: float = STALE_SEC,
        poll_sec: float = 2.0,
        webhook_url: Optional[str] = None,
        enable_toast: bool = True,
        netboot_hb_path: pathlib.Path = NETBOOT_HB_FILE,
        pause_lock_path: pathlib.Path = PAUSE_LOCK_FILE,
        status_file: Optional[pathlib.Path] = STATUS_FILE,
        log_path: pathlib.Path = LOG_FILE,
        auto_restart: bool = True,
        write_status: bool = True,
    ) -> None:
        self.mc_port = mc_port
        self.sup_port_req = sup_port
        self.sup_port: Optional[int] = None
        self.server_ip = server_ip
        self.client_ip = client_ip
        self.stale_sec = stale_sec
        self.poll_sec = poll_sec
        self.webhook_url = webhook_url
        self.enable_toast = enable_toast
        self.netboot_hb_path = netboot_hb_path
        self.pause_lock_path = pause_lock_path
        self.status_file = status_file
        self.log_path = log_path
        self.auto_restart = auto_restart
        self.write_status = write_status

        self.running = True
        self.stop_event = threading.Event()
        self._lock = threading.Lock()
        self._srv: Optional[_SupervisorHTTPServer] = None
        self.py_exe, self.pyw_exe = find_python_executables()

        self.last_muted: bool = True
        self.last_volume_pct: int = 50

        self._daemons: Dict[str, Dict[str, Any]] = {
            "mission_control": {
                "state": None,
                "detail": {},
                "restarts": 0,
                "backoff_s": 0.0,
                "next_restart_at": 0.0,
                "healthy_since": None,
                "last_change_ts": None,
                "last_spawn_at": 0.0,
                "fail_streak": 0,
                "proc": None,
            },
            "netboot": {
                "state": None,
                "detail": {},
                "restarts": 0,
                "backoff_s": 0.0,
                "next_restart_at": 0.0,
                "healthy_since": None,
                "last_change_ts": None,
                "last_spawn_at": 0.0,
                "fail_streak": 0,
                "proc": None,
            },
        }
        self._last_nb_doc: Optional[Dict[str, Any]] = None

    def _read_netboot_hb(self) -> Optional[Dict[str, Any]]:
        for attempt in range(4):
            try:
                if not self.netboot_hb_path.exists():
                    if attempt < 3 and self._last_nb_doc is not None:
                        time.sleep(0.03)
                        continue
                    return None
                doc = json.loads(self.netboot_hb_path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(doc, dict) and doc.get("app") == "ofc_headless_netboot":
                    self._last_nb_doc = doc
                return doc
            except (OSError, json.JSONDecodeError):
                if attempt < 3:
                    time.sleep(0.03)
                    continue
        return self._last_nb_doc

    def _record_state(self, name: str, new_state: str, detail: Dict[str, Any], now_mono: float) -> None:
        info = self._daemons[name]
        prev = info["state"]
        info["detail"] = detail
        if new_state in ("ok", "yielded"):
            if info["healthy_since"] is None:
                info["healthy_since"] = now_mono
            elif (now_mono - info["healthy_since"]) >= HEALTHY_RESET_SEC and info["backoff_s"] > 0:
                info["backoff_s"] = 0.0
        else:
            info["healthy_since"] = None

        if prev != new_state:
            info["state"] = new_state
            info["last_change_ts"] = dt.datetime.now(dt.timezone.utc).isoformat()
            fire_transition_callback(
                name,
                prev,
                new_state,
                detail,
                webhook_url=self.webhook_url,
                enable_toast=self.enable_toast,
                log_path=self.log_path,
            )

    def _spawn_mission_control(self) -> None:
        args = [
            str(self.pyw_exe),
            str(MC_SCRIPT),
            "--host", self.client_ip,
            "--ctrl-port", str(self.mc_port),
            "--mute" if self.last_muted else "--unmute",
            "--volume", str(max(0, min(100, int(self.last_volume_pct)))),
        ]
        log_msg(f"Starting Mission Control: {' '.join(args)}", self.log_path)
        proc = subprocess.Popen(
            args,
            cwd=str(HERE_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
        self._daemons["mission_control"]["proc"] = proc
        self._daemons["mission_control"]["last_spawn_at"] = time.monotonic()

    def _spawn_netboot(self) -> None:
        args = [
            str(self.py_exe),
            str(NETBOOT_SCRIPT),
            "--server-ip", self.server_ip,
            "--client-ip", self.client_ip,
            "--no-probe",
            "--heartbeat-file", str(self.netboot_hb_path),
        ]
        log_msg(f"Starting NetBoot daemon: {' '.join(args)}", self.log_path)
        nb_log = NETBOOT_LOG_FILE.open("a", encoding="utf-8", buffering=1)
        nb_log.write(f"\n--- OFC NetBoot launch @ {dt.datetime.now().isoformat(timespec='seconds')} ---\n")
        proc = subprocess.Popen(
            args,
            cwd=str(HERE_DIR),
            stdout=nb_log,
            stderr=nb_log,
            creationflags=CREATE_NO_WINDOW,
        )
        self._daemons["netboot"]["proc"] = proc
        self._daemons["netboot"]["last_spawn_at"] = time.monotonic()

    def _maybe_restart(self, name: str, state: str, detail: Dict[str, Any], now_mono: float) -> None:
        if not self.auto_restart:
            return
        info = self._daemons[name]
        if state in ("ok", "yielded"):
            info["fail_streak"] = 0
            return
        info["fail_streak"] += 1
        # Startup grace: never double-spawn while our own child is still initializing!
        proc = info.get("proc")
        if state == "stopped" and proc is not None and proc.poll() is None and (now_mono - info["last_spawn_at"]) < 10.0:
            return
        # Debounce transient blips when a daemon was previously healthy
        if info["restarts"] > 0 and info["fail_streak"] < 2:
            return
        if now_mono < info["next_restart_at"]:
            return
        if state == "stalled":
            pid = detail.get("pid")
            log_msg(f"Killing stalled {name} pid={pid}", self.log_path)
            terminate_pid(pid)
            time.sleep(0.5)
        try:
            if name == "mission_control":
                self._spawn_mission_control()
            else:
                self._spawn_netboot()
            info["restarts"] += 1
        except Exception as exc:
            log_msg(f"ERROR spawning {name}: {exc}", self.log_path)
        b_next = next_backoff_sec(info["backoff_s"])
        info["backoff_s"] = b_next
        info["next_restart_at"] = now_mono + b_next

    def check_once(self, allow_restart: bool = True) -> Dict[str, Any]:
        now_ts = time.time()
        now_mono = time.monotonic()
        paused = is_pause_lock_fresh(self.pause_lock_path, LOCK_FRESH_SEC, now=now_ts)

        mc_status = _http_json(f"http://{SUP_HOST}:{self.mc_port}/status", method="GET", timeout=1.5)
        if isinstance(mc_status, dict) and mc_status.get("app") == "ofc_mission_control":
            if isinstance(mc_status.get("muted"), bool):
                self.last_muted = mc_status["muted"]
            if isinstance(mc_status.get("volume_pct"), (int, float)):
                self.last_volume_pct = max(0, min(100, int(mc_status["volume_pct"])))
        mc_state, mc_detail = classify_mission_control(mc_status, pause_lock_fresh=paused, stale_sec=self.stale_sec, now=now_ts)

        nb_doc = self._read_netboot_hb()
        nb_state, nb_detail = classify_netboot(nb_doc, stale_sec=self.stale_sec, now=now_ts)

        with self._lock:
            self._record_state("mission_control", mc_state, mc_detail, now_mono)
            self._record_state("netboot", nb_state, nb_detail, now_mono)
            if allow_restart:
                self._maybe_restart("mission_control", mc_state, mc_detail, now_mono)
                self._maybe_restart("netboot", nb_state, nb_detail, now_mono)

        health = self.get_health()
        if self.write_status and self.status_file is not None:
            try:
                tmp = self.status_file.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(health, indent=2) + "\n", encoding="utf-8")
                os.replace(tmp, self.status_file)
            except OSError:
                pass
        return health

    def get_health(self) -> Dict[str, Any]:
        with self._lock:
            mc = self._daemons["mission_control"]
            nb = self._daemons["netboot"]
            mc_state = mc["state"] or "unknown"
            nb_state = nb["state"] or "unknown"
            all_ok = (mc_state in ("ok", "yielded")) and (nb_state == "ok")
            return {
                "app": "ofc_supervisor",
                "pid": os.getpid(),
                "sup_port": self.sup_port,
                "mc_port": self.mc_port,
                "all_ok": all_ok,
                "hud_paused": is_pause_lock_fresh(self.pause_lock_path, LOCK_FRESH_SEC),
                "mission_control": {
                    "state": mc_state,
                    "restarts": mc["restarts"],
                    "backoff_s": mc["backoff_s"],
                    "last_change_ts": mc["last_change_ts"],
                    **mc["detail"],
                },
                "netboot": {
                    "state": nb_state,
                    "restarts": nb["restarts"],
                    "backoff_s": nb["backoff_s"],
                    "last_change_ts": nb["last_change_ts"],
                    **nb["detail"],
                },
                "last_audio": {"muted": self.last_muted, "volume_pct": self.last_volume_pct},
                "webhook_configured": bool(self.webhook_url),
                "updated_ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            }

    def start_http(self) -> int:
        srv = _SupervisorHTTPServer(
            (SUP_HOST, self.sup_port_req),
            get_health=self.get_health,
            on_focus=lambda: bool(_http_json(f"http://{SUP_HOST}:{self.mc_port}/focus", method="POST", timeout=1.0)),
            on_shutdown=self.request_stop,
        )
        self._srv = srv
        self.sup_port = int(srv.server_address[1])
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        log_msg(f"Supervisor HTTP listening on http://{SUP_HOST}:{self.sup_port}/health", self.log_path)
        return self.sup_port

    def request_stop(self) -> None:
        self.running = False
        self.stop_event.set()

    def stop_http(self) -> None:
        srv = self._srv
        self._srv = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass

    def run_forever(self) -> None:
        self.start_http()
        try:
            while self.running and not self.stop_event.is_set():
                self.check_once(allow_restart=True)
                self.stop_event.wait(self.poll_sec)
        finally:
            self.stop_http()


def try_handoff_existing_supervisor(sup_port: int = SUP_PORT, mc_port: int = MC_PORT) -> bool:
    """If supervisor is already running on `:4250`, focus Mission Control on `:4249` and return True."""
    h = _http_json(f"http://{SUP_HOST}:{sup_port}/health", method="GET", timeout=0.6)
    if isinstance(h, dict) and h.get("app") == "ofc_supervisor":
        foc = _http_json(f"http://{SUP_HOST}:{mc_port}/focus", method="POST", timeout=0.8)
        log_msg(f"Existing supervisor pid={h.get('pid')} detected on :{sup_port}; focused Mission Control (ok={bool(foc)})")
        return True
    return False


def run_selftest() -> None:
    print("[*] Running ofc_supervisor.py headless --selftest ...")
    now = time.time()

    # 1. Pure classifier checks
    s_ok, _ = classify_mission_control({"app": "ofc_mission_control", "pid": 1, "worker_hb_ts": now - 1, "ui_hb_ts": now - 1, "hud_paused": False}, False, 20.0, now)
    s_y1, _ = classify_mission_control({"app": "ofc_mission_control", "pid": 1, "worker_hb_ts": now - 99, "ui_hb_ts": now - 99, "hud_paused": True}, False, 20.0, now)
    s_y2, _ = classify_mission_control({"app": "ofc_mission_control", "pid": 1, "worker_hb_ts": now - 99, "ui_hb_ts": now - 99, "hud_paused": False}, True, 20.0, now)
    s_st, _ = classify_mission_control({"app": "ofc_mission_control", "pid": 1, "worker_hb_ts": now - 25, "ui_hb_ts": now - 1, "hud_paused": False}, False, 20.0, now)
    s_sp, _ = classify_mission_control(None, False, 20.0, now)
    assert (s_ok, s_y1, s_y2, s_st, s_sp) == ("ok", "yielded", "yielded", "stalled", "stopped")

    nb_ok, _ = classify_netboot({"app": "ofc_headless_netboot", "pid": 42, "hb_ts": now - 1}, 20.0, now, lambda _p: True)
    nb_st, _ = classify_netboot({"app": "ofc_headless_netboot", "pid": 42, "hb_ts": now - 25}, 20.0, now, lambda _p: True)
    nb_sp, _ = classify_netboot({"app": "ofc_headless_netboot", "pid": 42, "hb_ts": now - 1}, 20.0, now, lambda _p: False)
    assert (nb_ok, nb_st, nb_sp) == ("ok", "stalled", "stopped")

    assert [next_backoff_sec(x) for x in (0, 2, 4, 8, 16, 30)] == [2.0, 4.0, 8.0, 16.0, 30.0, 30.0]
    print("  [OK] State classifiers (ok/yielded/stalled/stopped) + exponential backoff verified")

    # 2. Live mock Mission Control (:0) + Webhook (:0) + NetBoot heartbeat + Supervisor HTTP (:0)
    webhook_events: List[Dict[str, Any]] = []
    focus_hits = {"n": 0}
    mc_state_mock = {"hud_paused": False, "worker_hb_ts": time.time(), "ui_hb_ts": time.time()}

    class _MockMC(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/status":
                body = json.dumps({
                    "app": "ofc_mission_control",
                    "version": "v2.4",
                    "pid": os.getpid(),
                    "mode": "osx_ssh",
                    "online": True,
                    "muted": False,
                    "volume_pct": 12,
                    **mc_state_mock,
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            if self.path == "/focus":
                focus_hits["n"] += 1
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

    class _MockWH(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            n = int(self.headers.get("Content-Length", "0") or "0")
            webhook_events.append(json.loads(self.rfile.read(n).decode("utf-8")))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

    mc_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockMC)
    wh_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockWH)
    threading.Thread(target=mc_srv.serve_forever, daemon=True).start()
    threading.Thread(target=wh_srv.serve_forever, daemon=True).start()

    with tempfile.TemporaryDirectory() as td_s:
        td = pathlib.Path(td_s)
        nb_hb = td / "netboot_heartbeat.json"
        lock_f = td / "hud_pause.lock"
        sup_log = td / "sup.log"
        sup_st = td / "sup_status.json"
        nb_hb.write_text(json.dumps({
            "app": "ofc_headless_netboot",
            "pid": os.getpid(),
            "server_ip": "127.0.0.1",
            "client_ip": "127.0.0.1",
            "dhcp_port": 67,
            "tftp_port": 69,
            "bootp_requests": 2,
            "tftp_transfers": 1,
            "hb_ts": time.time(),
        }), encoding="utf-8")

        sup = OFCSupervisor(
            mc_port=mc_srv.server_address[1],
            sup_port=0,
            webhook_url=f"http://127.0.0.1:{wh_srv.server_address[1]}/hook",
            enable_toast=False,
            netboot_hb_path=nb_hb,
            pause_lock_path=lock_f,
            status_file=sup_st,
            log_path=sup_log,
            auto_restart=False,
        )
        sup_port = sup.start_http()
        try:
            h1 = sup.check_once(allow_restart=False)
            assert h1["all_ok"] is True
            assert h1["mission_control"]["state"] == "ok"
            assert h1["netboot"]["state"] == "ok"
            assert h1["last_audio"] == {"muted": False, "volume_pct": 12}

            # Single-instance handoff forwards /focus to mock MC
            assert try_handoff_existing_supervisor(sup_port=sup_port, mc_port=mc_srv.server_address[1]) is True
            assert focus_hits["n"] == 1

            # Fresh hud_pause.lock -> yielded (still all_ok=True, NEVER stalled!)
            mc_state_mock["worker_hb_ts"] = time.time() - 60
            lock_f.write_text("ripper pid=123", encoding="utf-8")
            h2 = sup.check_once(allow_restart=False)
            assert h2["mission_control"]["state"] == "yielded" and h2["all_ok"] is True

            # Remove lock with stale heartbeat -> stalled (all_ok=False) + webhook fired!
            lock_f.unlink()
            h3 = sup.check_once(allow_restart=False)
            assert h3["mission_control"]["state"] == "stalled" and h3["all_ok"] is False

            t_wh = time.monotonic() + 2.0
            while time.monotonic() < t_wh and len(webhook_events) < 3:
                time.sleep(0.05)
            assert len(webhook_events) >= 3, f"Expected webhook events, got {webhook_events}"
            assert _http_json(f"http://127.0.0.1:{sup_port}/health")["app"] == "ofc_supervisor"
            print(f"  [OK] HTTP /health, /focus handoff, yielded vs stalled, audio capture & webhook ({len(webhook_events)} events) verified")
        finally:
            sup.stop_http()
            mc_srv.shutdown()
            mc_srv.server_close()
            wh_srv.shutdown()
            wh_srv.server_close()

    print("[SELFTEST OK] ofc_supervisor.py passed 100% of assertions!")


def main() -> None:
    _ensure_stdio_streams()
    ap = argparse.ArgumentParser(description="OFC Self-Contained Supervisor & Heartbeat Watchdog")
    ap.add_argument("--selftest", action="store_true", help="Run offline unit & HTTP selftest")
    ap.add_argument("--once", action="store_true", help="Check daemon health once, print JSON, exit 0 if all_ok else 1")
    ap.add_argument("--webhook", default=None, help="Optional HTTP webhook URL for state-transition POST callbacks")
    ap.add_argument("--no-toast", action="store_true", help="Disable Windows balloon notifications")
    ap.add_argument("--sup-port", type=int, default=SUP_PORT)
    ap.add_argument("--mc-port", type=int, default=MC_PORT)
    ap.add_argument("--server-ip", default=DEFAULT_SERVER_IP)
    ap.add_argument("--client-ip", default=DEFAULT_CLIENT_IP)
    ap.add_argument("--stale-sec", type=float, default=STALE_SEC)
    ap.add_argument("--poll-sec", type=float, default=2.0)
    args = ap.parse_args()

    try:
        if args.selftest:
            run_selftest()
            return

        if args.once:
            sup = OFCSupervisor(
                mc_port=args.mc_port,
                sup_port=args.sup_port,
                server_ip=args.server_ip,
                client_ip=args.client_ip,
                stale_sec=args.stale_sec,
                poll_sec=args.poll_sec,
                webhook_url=args.webhook,
                enable_toast=False,
                auto_restart=False,
                write_status=False,
            )
            health = sup.check_once(allow_restart=False)
            print(json.dumps(health, indent=2))
            sys.exit(0 if health["all_ok"] else 1)

        if try_handoff_existing_supervisor(sup_port=args.sup_port, mc_port=args.mc_port):
            return

        sup = OFCSupervisor(
            mc_port=args.mc_port,
            sup_port=args.sup_port,
            server_ip=args.server_ip,
            client_ip=args.client_ip,
            stale_sec=args.stale_sec,
            poll_sec=args.poll_sec,
            webhook_url=args.webhook,
            enable_toast=not args.no_toast,
            auto_restart=True,
            write_status=True,
        )
        sup.run_forever()
    except Exception:
        tb = traceback.format_exc()
        log_msg("FATAL UNCAUGHT EXCEPTION:\n" + tb)
        raise


if __name__ == "__main__":
    main()
