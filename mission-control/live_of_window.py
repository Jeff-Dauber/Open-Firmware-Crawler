#!/usr/bin/env python3
r"""
OFC Mission Control v2.2 (`live_of_window.py`) — Retro Demoscene HUD, Zero-Conflict
Multi-Transport Awareness, Dynamic Open Firmware Telemetry, Scalable `stdout` +
VRAM Display-over-Ethernet (with Pop-Out Window), and 970FX Chiptune Deck!

Key Upgrades in v2.2:
  - **Bulletproof Desktop Launch:** Safe `pythonw.exe` stdio redirection to
    `mission_control.log`, top-level crash logging, local HTTP control API on
    `127.0.0.1:4249` (`/status`, `/focus`, `/shutdown`) + `mission_control_status.json`,
    and idempotent single-instance focus handoff (never blind `taskkill` on PIDs!).
  - **Zero-Conflict Multi-Transport Awareness:**
      1. Flight Recorder / Ripper Live Mirror (`hud_pause.lock` active -> reads
         `summary_latest.json` with 0 network packets!)
      2. OFC-Link UDP `:4242` (full interactive Forth console, SPRs, fans, VRAM)
      3. Mac OS X 10.5.8 SSH `:22` (passive banner probe + `BatchMode` `ioreg`
         telemetry with legacy `ssh-rsa` & SHA1 KEX flags + `CREATE_NO_WINDOW`)
      4. Vanilla OF Telnet `:23` (strictly **on-demand** via `[Attach Telnet :23]`
         button — NEVER auto-probed so OF's single-client session is never closed!)
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import ctypes
import datetime as dt
import http.server
import json
import math
import os
import pathlib
from pathlib import Path
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import messagebox, scrolledtext
import urllib.error
import urllib.request
import webbrowser
from typing import Any, Callable, Collection, Dict, List, Optional, Tuple

HERE_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = HERE_DIR.parent
LOG_FILE = HERE_DIR / "mission_control.log"
_LOG_STREAM: Optional[Any] = None


def _ensure_stdio_streams(log_path: pathlib.Path = LOG_FILE) -> bool:
    """Redirect None/unwritable stdout & stderr (common under pythonw.exe) to mission_control.log."""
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
                    f"\n--- OFC Mission Control launch @ {dt.datetime.now().isoformat(timespec='seconds')} (pid={os.getpid()}) ---\n"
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

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore

sys.path.insert(0, str(HERE_DIR))

import g5_live_rip as legacy_telnet
import ofc_chiptune_synth
import ofc_link

SYNTH_WAV = HERE_DIR / "chiptune_970fx_synth.wav"
VOL_WAV = HERE_DIR / "chiptune_970fx_vol.wav"
SEG_A_WAV = HERE_DIR / "chiptune_seg_a.wav"
SEG_B_WAV = HERE_DIR / "chiptune_seg_b.wav"
ICON_ICO = HERE_DIR / "ofc_icon.ico"
PID_FILE = HERE_DIR / "mission_control.pid"
STATUS_JSON_FILE = HERE_DIR / "mission_control_status.json"
PAUSE_LOCK_FILE = HERE_DIR / "hud_pause.lock"
DEFAULT_SNAP_DIR = ROOT_DIR / "captures" / "udp_rom"
DEFAULT_CAPTURES_DIR = ROOT_DIR / "captures"
DEFAULT_SSH_KEY = pathlib.Path(r"<HOST_USER_PATH>")

APP_VERSION = "v2.4"
CTRL_HOST = "127.0.0.1"
CTRL_PORT = 4249
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
OTLM2_MAGIC = 0x4F544C32  # "OTL2" (20 uint32s = 80 bytes: adds fan channels 0..7)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
HEX_TOK_RE = re.compile(r"^[0-9a-fA-F]+$")

_PAL_CACHE: Optional[Tuple[List[bytes], List[int]]] = None


def _log_file_msg(msg: str) -> None:
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _get_apple_palette() -> Tuple[List[bytes], List[int]]:
    global _PAL_CACHE
    if _PAL_CACHE is None:
        pal_bgra = legacy_telnet.build_apple_of_8bpp_palette()
        pal_rgb = [bytes((pal_bgra[i * 4 + 2], pal_bgra[i * 4 + 1], pal_bgra[i * 4])) for i in range(256)]
        pal_lum = [pal_rgb[i][0] + pal_rgb[i][1] + pal_rgb[i][2] for i in range(256)]
        _PAL_CACHE = (pal_rgb, pal_lum)
    return _PAL_CACHE


def _http_json(url: str, method: str = "GET", timeout: float = 0.6) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(url, method=method, data=(b"{}" if method == "POST" else None))
    if method == "POST":
        req.add_header("Content-Type", "application/json")
    # Bypass system/environment HTTP proxies for strictly local 127.0.0.1 control handoff!
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def try_handoff_existing_instance(restart: bool = False, ctrl_port: int = CTRL_PORT) -> bool:
    """
    Safe single-instance coordination over loopback HTTP (`127.0.0.1:4249`).
    Never blindly `taskkill`s a PID (Windows reuses PIDs!).
    Returns True if caller should exit cleanly because an existing window was focused.
    """
    base = f"http://{CTRL_HOST}:{ctrl_port}"
    status = _http_json(f"{base}/status", method="GET", timeout=0.6)
    if not isinstance(status, dict) or status.get("app") != "ofc_mission_control":
        return False
    if restart:
        _http_json(f"{base}/shutdown", method="POST", timeout=1.0)
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if _http_json(f"{base}/status", method="GET", timeout=0.25) is None:
                break
            time.sleep(0.1)
        return False
    res = _http_json(f"{base}/focus", method="POST", timeout=0.8)
    _log_file_msg(f"Focused existing Mission Control pid={status.get('pid')} via {base}/focus (ok={bool(res)})")
    return True


def write_status_json(payload: Dict[str, Any], path: pathlib.Path = STATUS_JSON_FILE) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


class ControlHTTPServer(http.server.ThreadingHTTPServer):
    # On Windows SO_REUSEADDR allows dual-binding the same port; disable it so
    # restarting Mission Control cannot silently spawn two servers on :4249.
    allow_reuse_address = (sys.platform != "win32")
    daemon_threads = True

    def __init__(
        self,
        addr: Tuple[str, int],
        get_status: Callable[[], Dict[str, Any]],
        on_focus: Callable[[], None],
        on_shutdown: Callable[[], None],
        on_eval: Optional[Callable[[str], None]] = None,
        on_telnet: Optional[Callable[[bool], None]] = None,
        on_target: Optional[Callable[[str], None]] = None,
        on_companion_hb: Optional[Callable[[Dict[str, Any], str], Dict[str, Any]]] = None,
    ) -> None:
        self.get_status = get_status
        self.on_focus = on_focus
        self.on_shutdown = on_shutdown
        self.on_eval = on_eval
        self.on_telnet = on_telnet
        self.on_target = on_target
        self.on_companion_hb = on_companion_hb
        super().__init__(addr, _ControlHTTPHandler)


class _ControlHTTPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _is_loopback_client(self) -> bool:
        try:
            ip = str(self.client_address[0])
            return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")
        except Exception:
            return False

    def _is_lan_client(self) -> bool:
        try:
            ip = str(self.client_address[0])
            if ip.startswith("::ffff:"):
                ip = ip[7:]
            if ip in ("127.0.0.1", "::1"):
                return True
            parts = [int(x) for x in ip.split(".")]
            if len(parts) != 4:
                return False
            a, b = parts[0], parts[1]
            return (
                a == 127
                or a == 10
                or (a == 192 and b == 168)
                or (a == 172 and 16 <= b <= 31)
                or (a == 169 and b == 254)
            )
        except Exception:
            return False

    def _send_json(self, code: int, obj: Dict[str, Any]) -> None:
        body = (json.dumps(obj) + "\n").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        route = self.path.split("?", 1)[0].rstrip("/")
        if route == "/companion/ping":
            if not self._is_lan_client():
                self._send_json(403, {"ok": False, "error": "lan_only"})
                return
            self._send_json(200, {
                "ok": True,
                "app": "ofc_mission_control",
                "version": APP_VERSION,
                "ofc_link_port": 4242,
                "ofc_link_state": "osx_standby",
                "netboot_up": False,
                "tls_proxy_up": False,
                "server_ts": time.time(),
            })
        elif route == "/status":
            if not self._is_loopback_client():
                self._send_json(403, {"ok": False, "error": "loopback_only"})
                return
            self._send_json(200, self.server.get_status())  # type: ignore[attr-defined]
        elif route == "/mach/status":
            if not self._is_loopback_client():
                self._send_json(403, {"ok": False, "error": "loopback_only"})
                return
            try:
                import ofc_mach_debugger

                st = self.server.get_status()  # type: ignore[attr-defined]
                host = str(st.get("host") or "192.168.10.200")
                key_s = str(DEFAULT_SSH_KEY) if DEFAULT_SSH_KEY.exists() else ""
                res = ofc_mach_debugger.query_status(host=host, transport="auto", ssh_key=key_s)
                self._send_json(200 if res.get("ok") else 503, res)
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        route = self.path.split("?", 1)[0].rstrip("/")
        if route == "/companion/heartbeat":
            if not self._is_lan_client():
                self._send_json(403, {"ok": False, "error": "lan_only"})
                return
            clen = min(int(self.headers.get("Content-Length", "0") or "0"), 8192)
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
                if not isinstance(body, dict):
                    body = {}
            except Exception:
                body = {}
            cb = getattr(self.server, "on_companion_hb", None)
            if cb is not None:
                resp = cb(body, str(self.client_address[0]))
            else:
                resp = {"ok": True, "app": "ofc_mission_control", "version": APP_VERSION, "hb_ack": True}
            self._send_json(200, resp)
            return
        if not self._is_loopback_client():
            self._send_json(403, {"ok": False, "error": "loopback_only"})
            return
        if route == "/focus":
            self.server.on_focus()  # type: ignore[attr-defined]
            self._send_json(200, {"ok": True, "action": "focus"})
        elif route == "/shutdown":
            self._send_json(200, {"ok": True, "action": "shutdown"})
            self.server.on_shutdown()  # type: ignore[attr-defined]
        elif route == "/mach/snapshot":
            clen = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
            except Exception:
                body = {}
            try:
                import ofc_mach_debugger

                st = self.server.get_status()  # type: ignore[attr-defined]
                host = str(body.get("host") or st.get("host") or "192.168.10.200")
                procs = body.get("procs") or ["WindowServer", "OFC-Net", "coreaudiod"]
                if isinstance(procs, str):
                    procs = [x.strip() for x in procs.split(",") if x.strip()]
                key_s = str(DEFAULT_SSH_KEY) if DEFAULT_SSH_KEY.exists() else ""
                res = ofc_mach_debugger.take_snapshot(
                    host=host,
                    procs=procs,
                    threads=bool(body.get("threads", True)),
                    resolve_syms=bool(body.get("resolve_syms", False)),
                    transport=str(body.get("transport") or "auto"),
                    ssh_key=key_s,
                    pause_hud=bool(body.get("pause_hud", True)),
                )
                self._send_json(200 if res.get("ok") else 503, res)
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
        elif route == "/eval" and getattr(self.server, "on_eval", None) is not None:
            clen = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
                cmd_s = str(body.get("cmd", "")).strip()
            except Exception:
                cmd_s = ""
            if not cmd_s:
                self._send_json(400, {"ok": False, "error": "missing_cmd"})
            else:
                self.server.on_eval(cmd_s)  # type: ignore[attr-defined]
                self._send_json(200, {"ok": True, "action": "eval", "cmd": cmd_s})
        elif route == "/telnet" and getattr(self.server, "on_telnet", None) is not None:
            clen = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
                act = str(body.get("action", "attach")).strip().lower()
            except Exception:
                act = "attach"
            if act not in ("attach", "detach"):
                self._send_json(400, {"ok": False, "error": "invalid_action"})
            else:
                want = act == "attach"
                self.server.on_telnet(want)  # type: ignore[attr-defined]
                self._send_json(200, {"ok": True, "action": act, "telnet_attach": want})
        elif route == "/target" and getattr(self.server, "on_target", None) is not None:
            clen = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
                tid = str(body.get("target_id", "")).strip()
            except Exception:
                tid = ""
            if not tid:
                self._send_json(400, {"ok": False, "error": "missing_target_id"})
            else:
                self.server.on_target(tid)  # type: ignore[attr-defined]
                self._send_json(200, {"ok": True, "action": "target_switch", "target_id": tid})
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})


def find_latest_flight_recorder_summary(captures_dir: pathlib.Path, max_age_s: float = 120.0) -> Optional[Tuple[pathlib.Path, Dict[str, Any]]]:
    """Return newest `quad_of_flight_recorder_*/summary_latest.json` if fresh enough."""
    if not captures_dir.exists():
        return None
    best: Optional[Tuple[float, pathlib.Path]] = None
    try:
        for child in captures_dir.iterdir():
            if not child.is_dir() or not child.name.startswith("quad_of_flight_recorder"):
                continue
            sp = child / "summary_latest.json"
            if not sp.exists():
                continue
            mt = sp.stat().st_mtime
            if best is None or mt > best[0]:
                best = (mt, sp)
    except OSError:
        return None
    if best is None:
        return None
    mt, sp = best
    if max_age_s > 0 and (time.time() - mt) > max_age_s:
        return None
    try:
        return sp, json.loads(sp.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def extract_fr_temps_c(summary: Dict[str, Any]) -> Dict[str, float]:
    temps: Dict[str, float] = {}
    ls = summary.get("last_slow") or {}
    for label, key in (("A", "sat_a"), ("B", "sat_b")):
        card = ls.get(key)
        if isinstance(card, dict):
            for ci in (0, 1):
                cobj = card.get(f"core{ci}")
                if isinstance(cobj, dict) and isinstance(cobj.get("temp_c"), (int, float)):
                    temps[f"{label}{ci}"] = float(cobj["temp_c"])
    return temps


def find_ssh_key_path() -> Optional[pathlib.Path]:
    env_k = os.environ.get("OFC_SSH_KEY")
    candidates = []
    if env_k:
        candidates.append(pathlib.Path(env_k))
    candidates.append(DEFAULT_SSH_KEY)
    candidates.append(pathlib.Path.home() / ".ssh" / "id_rsa")
    for p in candidates:
        try:
            if p.exists() and p.is_file():
                return p
        except OSError:
            pass
    return None


def parse_osx_ioreg_telemetry(raw_text: str) -> Dict[str, Any]:
    """
    Parse `ioreg -lw0` / `IOHWSensor` / `IOHWControl` output from Mac OS X 10.5.8 PowerMac11,2.
    Handles both full `ioreg -lw0` dumps and compact sectioned output (`__OFC_NVRAM__` /
    `__OFC_IOREG__` / `__OFC_CTRL__`).
    """
    res: Dict[str, Any] = {
        "uptime": "",
        "boot_device": "",
        "use_nvramrc": "",
        "os_name": "",
        "os_version": "",
        "os_build": "",
        "hw_model": "",
        "hw_ncpu": 0,
        "cpu_ghz": 0.0,
        "bus_ghz": 0.0,
        "ram_mb": 0,
        "pvr_hex": "",
        "temps_c": {},
        "vcore_v": {},
        "current_a": {},
        "fans_rpm": {},
        "fans_target_rpm": {},
    }
    if "__OFC_NVRAM__" in raw_text:
        head, rest = raw_text.split("__OFC_NVRAM__", 1)
        for hln in head.strip().splitlines():
            hln = hln.strip()
            if not hln:
                continue
            if hln.startswith("ProductName:"):
                res["os_name"] = hln.split(":", 1)[1].strip()
            elif hln.startswith("ProductVersion:"):
                res["os_version"] = hln.split(":", 1)[1].strip()
            elif hln.startswith("BuildVersion:"):
                res["os_build"] = hln.split(":", 1)[1].strip()
            elif not res["uptime"] and ("load average" in hln or " up " in hln):
                res["uptime"] = hln
            elif hln.startswith("hw.model:"):
                res["hw_model"] = hln.split(":", 1)[1].strip()
            elif hln.startswith("hw.ncpu:"):
                try:
                    res["hw_ncpu"] = int(hln.split(":", 1)[1].strip())
                except ValueError:
                    pass
            elif hln.startswith("hw.cpufrequency:"):
                try:
                    res["cpu_ghz"] = round(int(hln.split(":", 1)[1].strip()) / 1e9, 2)
                except ValueError:
                    pass
            elif hln.startswith("hw.busfrequency:"):
                try:
                    res["bus_ghz"] = round(int(hln.split(":", 1)[1].strip()) / 1e9, 2)
                except ValueError:
                    pass
            elif hln.startswith("hw.memsize:"):
                try:
                    res["ram_mb"] = int(hln.split(":", 1)[1].strip()) // (1024 * 1024)
                except ValueError:
                    pass
            elif '"cpu-version"' in hln and not res["pvr_hex"]:
                pm = re.search(r"<([0-9a-fA-F]{8})>", hln)
                if pm:
                    res["pvr_hex"] = f"0x{pm.group(1).upper()}"
        if not res["uptime"] and head.strip():
            res["uptime"] = head.strip().splitlines()[0].strip()
        if "__OFC_IOREG__" in rest:
            nv_part, ioreg_part = rest.split("__OFC_IOREG__", 1)
        else:
            nv_part, ioreg_part = rest, ""
        for ln in nv_part.splitlines():
            if "boot-device" in ln:
                res["boot_device"] = ln.split(None, 1)[1].strip() if len(ln.split(None, 1)) > 1 else ln.strip()
            elif "use-nvramrc?" in ln:
                res["use_nvramrc"] = ln.split(None, 1)[1].strip() if len(ln.split(None, 1)) > 1 else ""
    else:
        ioreg_part = raw_text

    # Split on ioreg node headers (`+-o ...`) so nested `{...}` dicts (IOPropertyMatch,
    # IOPowerManagement) inside an IOHWSensor/IOHWControl block are kept together!
    chunks = re.split(r"(?m)^[| ]*\+-o\s+", ioreg_part)
    for blk in chunks:
        if '"IOClass"' not in blk or '"current-value"' not in blk:
            continue
        ioc_m = re.search(r'"IOClass"\s*=\s*"([^"]+)"', blk)
        if not ioc_m:
            continue
        ioc = ioc_m.group(1)
        if ioc not in ("IOHWSensor", "IOHWControl"):
            continue
        loc_m = re.search(r'"location"\s*=\s*"([^"]+)"', blk)
        typ_m = re.search(r'"type"\s*=\s*"([^"]+)"', blk)
        val_m = re.search(r'"current-value"\s*=\s*(\d+)', blk)
        if not (loc_m and typ_m and val_m):
            continue
        loc = loc_m.group(1).strip()
        typ = typ_m.group(1).strip()
        val_int = int(val_m.group(1))
        if ioc == "IOHWSensor" and typ in ("temp", "temperature"):
            temp_c = val_int / 65536.0
            if 0.0 < temp_c < 150.0:
                res["temps_c"][loc] = round(temp_c, 1)
        elif ioc == "IOHWSensor" and typ == "voltage":
            v = val_int / 65536.0
            if 0.1 < v < 20.0:
                res["vcore_v"][loc] = round(v, 3)
        elif ioc == "IOHWSensor" and typ == "current":
            a = val_int / 65536.0
            if 0.0 <= a < 200.0:
                res["current_a"][loc] = round(a, 1)
        elif ioc == "IOHWControl" and typ == "fan-rpm":
            if 0 <= val_int < 20000:
                res["fans_rpm"][loc] = val_int
                tgt_m = re.search(r'"target-value"\s*=\s*(\d+)', blk)
                if tgt_m:
                    tgt_int = int(tgt_m.group(1))
                    if 0 <= tgt_int < 20000:
                        res["fans_target_rpm"][loc] = tgt_int

    return res


def _pump_card_letter(name: str) -> Optional[str]:
    up = name.upper()
    if "CPU A" in up:
        return "A"
    if "CPU B" in up:
        return "B"
    return None


def _format_pump_topology_label(topo: Dict[str, Any]) -> str:
    mode = str(topo.get("mode") or "unknown")
    if mode == "none":
        return "Air / No Pump"
    if mode == "single":
        return "1-Pump" if topo.get("source") != "override_single" else "1-Pump (manual)"
    if mode == "single_inferred":
        unpop = list(topo.get("unpopulated_pumps") or [])
        if unpop:
            short = unpop[0].replace("CPU ", "").replace(" PUMP", "")
            return f"1-Pump (auto: {short} tach 0)"
        return "1-Pump (auto)"
    if mode == "dual":
        if topo.get("source") == "override_dual":
            return "2-Pump (manual)"
        if topo.get("source") == "zero_pump_unverified":
            return "2-Pump? (fault/unverified)"
        return "2-Pump"
    return mode


def detect_pump_topology(
    info: Dict[str, Any],
    seen_nonzero_pumps: Optional[Collection[str]] = None,
    pump_mode_override: str = "auto",
) -> Dict[str, Any]:
    """
    Classify 0-, 1-, or 2-pump G5 cooling topology from `ioreg` / SMU fan data.

    Apple shipped both single-pump and dual-pump Delphi LCS assemblies in
    PowerMac11,2. BootROM `fix-pumps` prunes absent pump nodes only when the
    i2c-bus@b 0x30 probe returns 0xF; some single-pump units still expose
    `CPU B PUMP` with `current-value = 0` while `target-value` mirrors Pump A.
    """
    override = str(pump_mode_override or "auto").strip().lower()
    if override not in ("auto", "single", "dual"):
        override = "auto"

    temps = dict(info.get("temps_c") or {})
    fans = dict(info.get("fans_rpm") or {})
    targets = dict(info.get("fans_target_rpm") or {})

    a_temps = [v for k, v in temps.items() if "CPU A" in k and isinstance(v, (int, float))]
    b_temps = [v for k, v in temps.items() if "CPU B" in k and isinstance(v, (int, float))]
    card_max_c: Dict[Optional[str], Optional[float]] = {
        "A": max(a_temps) if a_temps else None,
        "B": max(b_temps) if b_temps else None,
    }

    pump_fans: Dict[str, float] = {
        nm: float(rpm)
        for nm, rpm in sorted(fans.items())
        if "PUMP" in nm.upper() and isinstance(rpm, (int, float))
    }
    all_channels = list(pump_fans.keys())
    active_pumps = [nm for nm, rpm in pump_fans.items() if rpm > 0]
    zero_pumps = [nm for nm, rpm in pump_fans.items() if rpm <= 0]
    seen_set = {nm for nm in (seen_nonzero_pumps or ()) if nm in pump_fans} | set(active_pumps)

    def _wants_spin(nm: str) -> bool:
        tgt = targets.get(nm)
        return tgt is None or tgt > 0

    monitored_pumps: List[str] = []
    unpopulated_pumps: List[str] = []
    fault_pumps: List[str] = []
    ambiguous = False

    if not pump_fans:
        mode = "none"
        expected_pumps = 0
        source = "ioreg_absent"
    elif override == "single":
        mode = "single"
        expected_pumps = 1
        source = "override_single"
        if active_pumps:
            primary = active_pumps[0]
            monitored_pumps = [primary]
            unpopulated_pumps = [nm for nm in zero_pumps if nm != primary]
            fault_pumps = []
        else:
            primary = "CPU A PUMP" if "CPU A PUMP" in pump_fans else all_channels[0]
            monitored_pumps = [primary]
            unpopulated_pumps = [nm for nm in all_channels if nm != primary]
            fault_pumps = [primary] if _wants_spin(primary) else []
    elif override == "dual":
        mode = "dual"
        expected_pumps = max(2, len(pump_fans))
        source = "override_dual"
        monitored_pumps = list(all_channels)
        fault_pumps = [nm for nm in zero_pumps if _wants_spin(nm)]
    elif len(pump_fans) == 1:
        mode = "single"
        expected_pumps = 1
        source = "ioreg_single"
        monitored_pumps = list(all_channels)
        fault_pumps = [nm for nm in zero_pumps if _wants_spin(nm)]
    elif len(seen_set) >= 2:
        mode = "dual"
        expected_pumps = len(pump_fans)
        source = "tach_dual_seen"
        monitored_pumps = list(all_channels)
        fault_pumps = [nm for nm in zero_pumps if _wants_spin(nm)]
    elif not active_pumps:
        mode = "dual"
        expected_pumps = len(pump_fans)
        source = "all_pumps_zero"
        monitored_pumps = list(all_channels)
        fault_pumps = [nm for nm in zero_pumps if _wants_spin(nm)]
    else:
        active_nm = active_pumps[0]
        active_healthy = pump_fans[active_nm] >= 1200.0
        primary_missing = "CPU A PUMP" in zero_pumps
        zero_cards_cool = all(
            (card_max_c.get(_pump_card_letter(nm)) is None or float(card_max_c[_pump_card_letter(nm)]) < 75.0)  # type: ignore[arg-type]
            for nm in zero_pumps
        )
        if active_healthy and (not primary_missing) and zero_cards_cool:
            mode = "single_inferred"
            expected_pumps = 1
            source = "single_tach_cool_card"
            ambiguous = True
            monitored_pumps = list(active_pumps)
            unpopulated_pumps = list(zero_pumps)
            fault_pumps = []
        else:
            mode = "dual"
            expected_pumps = len(pump_fans)
            source = "zero_pump_unverified"
            ambiguous = True
            monitored_pumps = list(all_channels)
            fault_pumps = [nm for nm in zero_pumps if _wants_spin(nm)]

    topo: Dict[str, Any] = {
        "mode": mode,
        "override": override,
        "expected_pumps": expected_pumps,
        "detected_channels": all_channels,
        "active_pumps": active_pumps,
        "seen_nonzero_pumps": sorted(seen_set),
        "monitored_pumps": monitored_pumps,
        "unpopulated_pumps": unpopulated_pumps,
        "fault_pumps": fault_pumps,
        "source": source,
        "ambiguous": ambiguous,
    }
    topo["label"] = _format_pump_topology_label(topo)
    return topo


def analyze_thermal_alerts(
    info: Dict[str, Any],
    seen_nonzero_pumps: Optional[Collection[str]] = None,
    pump_mode: str = "auto",
) -> Dict[str, Any]:
    """Compute Card A vs B delta, per-core power (W), pump topology, stall & leakage alerts."""
    temps = dict(info.get("temps_c") or {})
    vcore = dict(info.get("vcore_v") or {})
    curr = dict(info.get("current_a") or {})
    targets = dict(info.get("fans_target_rpm") or {})

    a_temps = [v for k, v in temps.items() if "CPU A" in k and isinstance(v, (int, float))]
    b_temps = [v for k, v in temps.items() if "CPU B" in k and isinstance(v, (int, float))]
    cpu_a_max = max(a_temps) if a_temps else None
    cpu_b_max = max(b_temps) if b_temps else None
    delta_ab = round(cpu_a_max - cpu_b_max, 1) if (cpu_a_max is not None and cpu_b_max is not None) else None

    power_w: Dict[str, float] = {}
    for core in ("CPU A0", "CPU A1", "CPU B0", "CPU B1"):
        v = vcore.get(f"{core} VCORE")
        a = curr.get(f"{core} CORE CURRENT")
        if isinstance(v, (int, float)) and isinstance(a, (int, float)):
            power_w[core] = round(v * a, 1)
    # Single-CPU / iMac G5 aliases (e.g. PowerMac12,1 "CPU T-Diode" / "CPU Voltage" / "CPU Current")
    sc_v = vcore.get("CPU Voltage") or vcore.get("CPU VCORE")
    sc_a = curr.get("CPU Current") or curr.get("CPU CORE CURRENT")
    if isinstance(sc_v, (int, float)) and isinstance(sc_a, (int, float)):
        power_w["CPU 0"] = round(sc_v * sc_a, 1)

    pump_topo = detect_pump_topology(
        info,
        seen_nonzero_pumps=seen_nonzero_pumps,
        pump_mode_override=pump_mode,
    )

    alerts: List[Dict[str, str]] = []
    for nm in pump_topo["fault_pumps"]:
        tgt = targets.get(nm)
        tgt_txt = f" (tgt {tgt} RPM)" if tgt is not None else ""
        if pump_topo["source"] == "tach_dual_seen":
            detail = "dual-pump unit lost tach/stall"
        elif pump_topo["source"] == "zero_pump_unverified":
            detail = "verify pump stall/tach (use --pump-mode single if 1-pump)"
        else:
            detail = "verify pump stall/tach"
        alerts.append({
            "level": "crit",
            "code": "PUMP_ZERO",
            "channel": nm,
            "msg": f"{nm}: 0 RPM{tgt_txt} — {detail}",
        })

    if cpu_a_max is not None and cpu_a_max >= 85.0:
        alerts.append({"level": "crit", "code": "CPU_A_HOT", "msg": f"CPU A hot: {cpu_a_max:.1f}°C (>= 85°C)"})
    elif cpu_a_max is not None and cpu_a_max >= 75.0:
        alerts.append({"level": "warn", "code": "CPU_A_WARM", "msg": f"CPU A warm: {cpu_a_max:.1f}°C (>= 75°C)"})

    if cpu_b_max is not None and cpu_b_max >= 85.0:
        alerts.append({"level": "crit", "code": "CPU_B_HOT", "msg": f"CPU B hot: {cpu_b_max:.1f}°C (>= 85°C)"})

    if delta_ab is not None and abs(delta_ab) >= 15.0:
        hot_card, cold_card = ("A", "B") if delta_ab > 0 else ("B", "A")
        alerts.append({
            "level": "warn",
            "code": "CARD_IMBALANCE",
            "msg": f"Card {hot_card}−{cold_card} ΔT={abs(delta_ab):.1f}°C (TIM/contact/flow imbalance)",
        })

    if len(curr) >= 2 and len(vcore) >= 2:
        max_c_k = max(curr, key=lambda k: curr[k])
        min_c_k = min(curr, key=lambda k: curr[k])
        min_c = curr[min_c_k]
        max_c = curr[max_c_k]
        v_vals = list(vcore.values())
        if min_c > 0.5 and (max_c / min_c) >= 1.35 and (max(v_vals) - min(v_vals)) < 0.05:
            ratio_pct = round(((max_c / min_c) - 1.0) * 100.0)
            alerts.append({
                "level": "warn",
                "code": "LEAKAGE_ASYM",
                "msg": (
                    f"{max_c_k.replace(' CORE CURRENT', '')} {max_c:.1f}A vs "
                    f"{min_c_k.replace(' CORE CURRENT', '')} {min_c:.1f}A (+{ratio_pct}% at ~same Vcore; thermal leakage)"
                ),
            })

    return {
        "cpu_a_max_c": cpu_a_max,
        "cpu_b_max_c": cpu_b_max,
        "delta_ab_c": delta_ab,
        "power_w": power_w,
        "pump_topology": pump_topo,
        "alerts": alerts,
    }


parse_osx_ssh_telemetry = parse_osx_ioreg_telemetry


def _format_osx_label(osx_info: Optional[Dict[str, Any]], short: bool = False) -> str:
    info = osx_info or {}
    ver = str(info.get("os_version") or "").strip()
    bld = str(info.get("os_build") or "").strip()
    prefix = "OS X" if short else "MAC OS X"
    if ver and bld:
        return f"{prefix} {ver} [{bld}]"
    if ver:
        return f"{prefix} {ver}"
    return prefix


def decode_pvr(pvr: int) -> Tuple[str, str]:
    """Decode PowerPC 970-family PVR into (family_name, dd_revision)."""
    fam_id = (pvr >> 16) & 0xFFFF
    fam_map = {
        0x0039: "PPC970",
        0x003C: "PPC970FX",
        0x0044: "PPC970MP",
        0x0045: "PPC970GX",
    }
    fam = fam_map.get(fam_id, f"PPC(0x{fam_id:04X})")
    dd_maj = (pvr >> 8) & 0xFF
    dd_min = pvr & 0xFF
    return fam, f"DD{dd_maj}.{dd_min}"


def _sample_background_byte(fb_bytes: bytes, width: int, height: int, stride: int) -> Tuple[int, float]:
    """Estimate dominant background byte index and its uniform coverage fraction."""
    if not fb_bytes or width <= 0 or height <= 0:
        return 0x0F, 1.0
    counts: Dict[int, int] = {}
    step_y = max(1, height // 64)
    step_x = max(1, width // 64)
    max_len = len(fb_bytes)
    total = 0
    for y in range(0, height, step_y):
        base = y * stride
        if base >= max_len:
            break
        row_end = min(base + width, max_len)
        for idx in range(base, row_end, step_x):
            b = fb_bytes[idx]
            counts[b] = counts.get(b, 0) + 1
            total += 1
    if not counts or total == 0:
        return 0x0F, 1.0
    bg_px, bg_cnt = max(counts.items(), key=lambda kv: kv[1])
    return bg_px, bg_cnt / float(total)


def fb_uniform_ratio(fb_bytes: bytes, width: int, height: int, stride: int) -> float:
    """Return fraction [0.0..1.0] of sampled framebuffer covered by its single dominant color."""
    _, ratio = _sample_background_byte(fb_bytes, width, height, stride)
    return ratio


def _indexed_to_ppm_pooled(
    buf: bytes,
    width: int,
    height: int,
    stride: int,
    pal_rgb: List[bytes],
    pal_lum: List[int],
    max_w: int = 580,
    max_h: int = 0,
    top_down: bool = True,
) -> Tuple[bytes, int, int]:
    """
    Convert 8bpp indexed framebuffer pixels to P6 PPM with luminance pooling:
      - Light backgrounds (`pal_lum[bg] >= 384`): min-luminance pooling per block so
        1px black/dark Open Firmware font strokes survive downscaling.
      - Dark backgrounds: max-luminance pooling so bright strokes survive.
      - Supports scaling up (nearest-neighbor) when `max_w > width` (e.g. maximized pop-out).
    """
    if width <= 0 or height <= 0 or not buf:
        empty = b"P6\n1 1\n255\n\x00\x00\x00"
        return empty, 1, 1

    max_w = max(16, int(max_w))
    scale_w = max_w / float(width)
    if max_h > 0:
        scale = min(scale_w, max(16, int(max_h)) / float(height))
    else:
        scale = scale_w

    # Cap extreme upscale allocations to keep Tkinter snappy
    scale = min(scale, 3.0)
    out_w = max(1, int(round(width * scale)))
    out_h = max(1, int(round(height * scale)))

    # When downscaling with near-integer step, compute exact tile bounds per output pixel
    bg_px, _ = _sample_background_byte(buf, width, height, stride)
    bg_is_light = pal_lum[bg_px] >= 384
    bg_rgb = pal_rgb[bg_px]
    max_len = len(buf)

    ppm = bytearray(f"P6\n{out_w} {out_h}\n255\n".encode("ascii"))

    # Fast path: upscaling or 1:1 -> nearest neighbor
    if out_w >= width and out_h >= height:
        x_map = [(ox * width) // out_w for ox in range(out_w)]
        for oy in range(out_h):
            sy = (oy * height) // out_h
            src_row = sy if top_down else (height - 1 - sy)
            base = src_row * stride
            if base < 0 or base >= max_len:
                ppm.extend(bg_rgb * out_w)
                continue
            for sx in x_map:
                idx = base + sx
                ppm.extend(pal_rgb[buf[idx]] if idx < max_len else bg_rgb)
        return bytes(ppm), out_w, out_h

    # Downscaling path: luminance pooling with C-speed uniform-span shortcut
    x_ranges: List[Tuple[int, int, bytes]] = []
    pat_cache: Dict[int, bytes] = {}
    for ox in range(out_w):
        sx0 = (ox * width) // out_w
        sx1 = max(sx0 + 1, ((ox + 1) * width) // out_w)
        if sx1 > width:
            sx1 = width
        span = sx1 - sx0
        pat = pat_cache.get(span)
        if pat is None:
            pat = bytes([bg_px]) * span
            pat_cache[span] = pat
        x_ranges.append((sx0, sx1, pat))

    for oy in range(out_h):
        sy0 = (oy * height) // out_h
        sy1 = max(sy0 + 1, ((oy + 1) * height) // out_h)
        if sy1 > height:
            sy1 = height
        row_bases: List[int] = []
        for sy in range(sy0, sy1):
            src_row = sy if top_down else (height - 1 - sy)
            b = src_row * stride
            if 0 <= b < max_len:
                row_bases.append(b)
        if not row_bases:
            ppm.extend(bg_rgb * out_w)
            continue

        for sx0, sx1, pat in x_ranges:
            all_bg = True
            for rb in row_bases:
                p0 = rb + sx0
                p1 = rb + sx1
                if p1 > max_len or buf[p0:p1] != pat:
                    all_bg = False
                    break
            if all_bg:
                ppm.extend(bg_rgb)
                continue

            best_px = bg_px
            best_lum = pal_lum[bg_px]
            if bg_is_light:
                for rb in row_bases:
                    p0 = rb + sx0
                    p1 = min(rb + sx1, max_len)
                    for px in buf[p0:p1]:
                        lm = pal_lum[px]
                        if lm < best_lum:
                            best_lum = lm
                            best_px = px
                            if best_lum == 0:
                                break
                    if best_lum == 0:
                        break
            else:
                for rb in row_bases:
                    p0 = rb + sx0
                    p1 = min(rb + sx1, max_len)
                    for px in buf[p0:p1]:
                        lm = pal_lum[px]
                        if lm > best_lum:
                            best_lum = lm
                            best_px = px
                            if best_lum == 765:
                                break
                    if best_lum == 765:
                        break
            ppm.extend(pal_rgb[best_px])
    return bytes(ppm), out_w, out_h


def fb_8bpp_to_ppm_downsampled(
    fb_bytes: bytes,
    width: int,
    height: int,
    stride: int,
    max_w: int = 580,
    max_h: int = 0,
) -> Tuple[bytes, int, int]:
    """Convert raw 8bpp Apple OF framebuffer bytes directly to P6 PPM with luminance pooling."""
    pal_rgb, pal_lum = _get_apple_palette()
    return _indexed_to_ppm_pooled(
        fb_bytes, width, height, stride, pal_rgb, pal_lum, max_w=max_w, max_h=max_h, top_down=True
    )


def bmp_8bpp_to_ppm_downsampled(bmp_path: pathlib.Path, max_w: int = 580, max_h: int = 0) -> bytes:
    raw = bmp_path.read_bytes()
    if raw[:2] != b"BM":
        raise ValueError("Not a BMP file")
    pixel_off = struct.unpack_from("<I", raw, 10)[0]
    hdr_sz, width, height_signed, _, bpp = struct.unpack_from("<IiiHH", raw, 14)
    if bpp != 8:
        raise ValueError(f"Expected 8bpp BMP, got {bpp}bpp")
    height = abs(height_signed)
    top_down = height_signed < 0
    pal_off = 14 + hdr_sz
    pal_rgb = [bytes((raw[pal_off + i * 4 + 2], raw[pal_off + i * 4 + 1], raw[pal_off + i * 4])) for i in range(256)]
    pal_lum = [pal_rgb[i][0] + pal_rgb[i][1] + pal_rgb[i][2] for i in range(256)]
    row_stride = (width + 3) & ~3
    ppm, _, _ = _indexed_to_ppm_pooled(
        raw[pixel_off:], width, height, row_stride, pal_rgb, pal_lum, max_w=max_w, max_h=max_h, top_down=top_down
    )
    return ppm


class OFScreenBuffer:
    """Fast in-memory Open Firmware character-grid emulator (`cols x rows`, zero network cost)."""

    def __init__(self, cols: int = 100, rows: int = 34) -> None:
        self.cols = cols
        self.rows = rows
        self.lines: List[List[str]] = [[" "] * cols for _ in range(rows)]
        self.cx = 0
        self.cy = 0
        self.dirty = True

    def clear(self) -> None:
        self.lines = [[" "] * self.cols for _ in range(self.rows)]
        self.cx = 0
        self.cy = 0
        self.dirty = True

    def _newline(self) -> None:
        self.cx = 0
        if self.cy + 1 < self.rows:
            self.cy += 1
        else:
            self.lines.pop(0)
            self.lines.append([" "] * self.cols)

    def write(self, text: str) -> None:
        if not text:
            return
        cleaned = ANSI_RE.sub("", text).replace("\r\n", "\n")
        for ch in cleaned:
            if ch == "\n":
                self._newline()
            elif ch == "\r":
                self.cx = 0
            elif ch == "\x08":
                if self.cx > 0:
                    self.cx -= 1
            elif ch == "\x0c":
                self.clear()
            elif ch == "\t":
                nxt = min(self.cols - 1, ((self.cx // 8) + 1) * 8)
                self.cx = nxt
            elif ord(ch) >= 32 or ch == " ":
                if self.cx >= self.cols:
                    self._newline()
                self.lines[self.cy][self.cx] = ch
                self.cx += 1
        self.dirty = True

    def get_text_lines(self) -> List[str]:
        return ["".join(row).rstrip() for row in self.lines]

    def full_text(self) -> str:
        return "\n".join(self.get_text_lines())


class ChiptuneDeck:
    """Zero-dependency 10-movement double-buffered async chiptune player (~42.8 min cycle).

    Never pre-renders a giant WAV synchronously on startup!
    Synthesizes one ~4.2-minute movement segment at a time on a background daemon
    thread into double-buffered `chiptune_seg_a.wav` / `chiptune_seg_b.wav`, playing
    Movement N while pre-rendering Movement N+1 seamlessly across all 10 movements.
    """

    TRACK_NAME = "970FX 10-Mvt Chiptune Suite"

    def __init__(
        self,
        start_muted: bool = True,
        volume_pct: int = 50,
        start_movement: int = 0,
        enable_playback: bool = True,
    ) -> None:
        self.muted: bool = bool(start_muted)
        self.volume_pct: int = max(0, min(100, int(volume_pct)))
        self.enable_playback: bool = bool(enable_playback)
        self.last_waveout_mmr: int = -1
        self.using_pcm_fallback: bool = False
        self._winmm: Any = None
        if sys.platform == "win32":
            try:
                w = ctypes.windll.winmm
                w.waveOutSetVolume.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                w.waveOutSetVolume.restype = ctypes.c_uint32
                w.waveOutGetVolume.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
                w.waveOutGetVolume.restype = ctypes.c_uint32
                self._winmm = w
            except Exception:
                self._winmm = None

        self._lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._gen: int = 0
        self.movements = ofc_chiptune_synth.list_movements()
        self.segment_count: int = len(self.movements)
        self.total_duration_sec: float = float(ofc_chiptune_synth.TOTAL_SUITE_DURATION_SEC)
        self.current_mvt_idx: int = int(start_movement) % self.segment_count
        self.slot_paths: Tuple[pathlib.Path, pathlib.Path] = (SEG_A_WAV, SEG_B_WAV)
        self._slot_idx: int = 0
        self.wav_path: Optional[pathlib.Path] = None
        self._rendered_mvt: Dict[int, pathlib.Path] = {}
        self._slot_owner: Dict[int, int] = {}
        self._slot_vol: Dict[int, int] = {}
        self._slot_locks: Tuple[threading.Lock, threading.Lock] = (threading.Lock(), threading.Lock())
        self._slot_gen: List[int] = [0, 0]
        self._rendering_mvt: set[int] = set()
        self._fast_intro_path: pathlib.Path = HERE_DIR / "chiptune_intro_fast.wav"
        self._scale_gen: int = 0
        self._mvt_started_mono: Optional[float] = None
        self._mvt_duration_sec: float = self.movements[self.current_mvt_idx].duration_sec
        self.is_rendering: bool = False
        self._on_mvt_change: Optional[Any] = None
        self.set_volume(self.volume_pct, replay_if_fallback=False)
        # Pre-render Movement 0 asynchronously right away (even while muted!) so first Unmute is instant.
        if self.enable_playback:
            self._start_background_warmup()

    def _start_background_warmup(self) -> None:
        mvt0 = self.current_mvt_idx
        slot0 = self._slot_idx

        def _fast_intro_worker() -> None:
            try:
                if self._stop_ev.is_set() or self._fast_intro_path.exists():
                    return
                ofc_chiptune_synth.synthesize_movement_wav(
                    mvt0,
                    self._fast_intro_path,
                    sample_rate=ofc_chiptune_synth.SAMPLE_RATE,
                    bars_override=8,
                    volume_pct=self.volume_pct if self.using_pcm_fallback else 100,
                )
            except Exception:
                pass

        threading.Thread(target=_fast_intro_worker, daemon=True, name="chiptune-fast-intro").start()
        self._schedule_render(mvt0, slot0, auto_play_gen=None)

    def _invalidate_slot_unlocked(self, slot: int, out_path: pathlib.Path) -> None:
        old_owner = self._slot_owner.pop(slot, None)
        if old_owner is not None:
            self._rendered_mvt.pop(old_owner, None)
        for k in [k for k, v in self._rendered_mvt.items() if v == out_path]:
            self._rendered_mvt.pop(k, None)

    def movement_label(self) -> str:
        return ofc_chiptune_synth.format_movement_label(self.current_mvt_idx)

    @property
    def current_spec(self) -> Any:
        return self.movements[self.current_mvt_idx]

    def _slot_path_for(self, slot: int) -> pathlib.Path:
        return self.slot_paths[slot % 2]

    def _schedule_render(self, mvt_idx: int, slot: int, auto_play_gen: Optional[int] = None) -> None:
        mvt_idx %= self.segment_count
        slot %= 2
        out_path = self._slot_path_for(slot)
        with self._lock:
            if mvt_idx in self._rendering_mvt:
                return
            self._rendering_mvt.add(mvt_idx)
            self._slot_gen[slot] += 1
            my_slot_gen = self._slot_gen[slot]
            # Invalidate any previous movement mapped to this buffer slot BEFORE overwriting
            self._invalidate_slot_unlocked(slot, out_path)
            if auto_play_gen is not None:
                self.is_rendering = True

        def _worker() -> None:
            ok = False
            stale = False
            render_vol = self.volume_pct if self.using_pcm_fallback else 100
            try:
                with self._slot_locks[slot]:
                    with self._lock:
                        if my_slot_gen != self._slot_gen[slot] or self._stop_ev.is_set():
                            stale = True
                    if not stale:
                        ofc_chiptune_synth.synthesize_movement_wav(
                            mvt_idx,
                            out_path,
                            sample_rate=ofc_chiptune_synth.SAMPLE_RATE,
                            volume_pct=render_vol,
                        )
                        ok = out_path.exists()
            except Exception:
                ok = False
            finally:
                with self._lock:
                    self._rendering_mvt.discard(mvt_idx)
                    if ok and not stale and my_slot_gen == self._slot_gen[slot]:
                        self._invalidate_slot_unlocked(slot, out_path)
                        self._slot_owner[slot] = mvt_idx
                        self._slot_vol[slot] = render_vol
                        self._rendered_mvt[mvt_idx] = out_path
                        if mvt_idx == self.current_mvt_idx:
                            self.wav_path = out_path
                    if auto_play_gen is not None and auto_play_gen == self._gen:
                        self.is_rendering = False
                if ok and not stale and auto_play_gen is not None and not self._stop_ev.is_set():
                    with self._lock:
                        still_valid = (
                            auto_play_gen == self._gen
                            and my_slot_gen == self._slot_gen[slot]
                            and (not self.muted)
                            and (mvt_idx == self.current_mvt_idx)
                        )
                    if still_valid:
                        self._play_file(out_path, mvt_idx)
                        # Pre-render the next movement into the alternate buffer slot!
                        self._schedule_render((mvt_idx + 1) % self.segment_count, slot ^ 1, auto_play_gen=None)

        threading.Thread(target=_worker, daemon=True, name=f"chiptune-mvt-{mvt_idx + 1}").start()

    def _scale_and_play_async(self, src_path: pathlib.Path, mvt_idx: int, target_vol: int, my_gen: int) -> None:
        """Scale a cached WAV off the Tkinter GUI thread and start playback immediately."""
        with self._lock:
            self._scale_gen += 1
            my_scale_gen = self._scale_gen

        def _worker() -> None:
            out_p = src_path
            try:
                out_p = ofc_chiptune_synth.write_scaled_wav(src_path, VOL_WAV, target_vol)
            except Exception:
                out_p = src_path
            with self._lock:
                still_ok = (
                    (not self._stop_ev.is_set())
                    and (not self.muted)
                    and my_gen == self._gen
                    and my_scale_gen == self._scale_gen
                    and mvt_idx == self.current_mvt_idx
                )
            if still_ok:
                self._play_file(out_p, mvt_idx)

        threading.Thread(target=_worker, daemon=True, name="chiptune-vol-scale").start()

    def _play_file(self, path: pathlib.Path, mvt_idx: int) -> None:
        with self._lock:
            self.wav_path = path
            self._mvt_started_mono = time.monotonic()
            self._mvt_duration_sec = self.movements[mvt_idx].duration_sec
        if not self.enable_playback or winsound is None:
            return
        try:
            self._apply_winmm_volume(self.volume_pct)
            winsound.PlaySound(
                str(path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            pass

    def _apply_winmm_volume(self, pct: int) -> int:
        if self._winmm is None:
            return -1
        try:
            vol16 = int(round((max(0, min(100, pct)) / 100.0) * 0xFFFF))
            packed = ((vol16 & 0xFFFF) << 16) | (vol16 & 0xFFFF)
            return int(self._winmm.waveOutSetVolume(None, ctypes.c_uint32(packed)))
        except Exception:
            return -1

    def _playback_path(self) -> Optional[pathlib.Path]:
        if self.wav_path is None:
            return None
        if self.using_pcm_fallback:
            try:
                return ofc_chiptune_synth.write_scaled_wav(self.wav_path, VOL_WAV, self.volume_pct)
            except Exception:
                return self.wav_path
        return self.wav_path

    def set_volume(self, pct: int, replay_if_fallback: bool = True) -> int:
        self.volume_pct = max(0, min(100, int(pct)))
        mmr = self._apply_winmm_volume(self.volume_pct)
        self.last_waveout_mmr = mmr
        self.using_pcm_fallback = (mmr != 0)
        if self.using_pcm_fallback and replay_if_fallback and not self.muted:
            self.apply()
        return self.volume_pct

    def apply(self) -> None:
        if self.muted:
            with self._lock:
                self._gen += 1
                self._mvt_started_mono = None
                self.is_rendering = False
            if winsound is not None and self.enable_playback:
                try:
                    winsound.PlaySound(None, winsound.SND_PURGE)
                except Exception:
                    pass
            return
        self._stop_ev.clear()
        with self._lock:
            self._gen += 1
            my_gen = self._gen
            mvt_idx = self.current_mvt_idx
            cached = self._rendered_mvt.get(mvt_idx)
            slot = self._slot_idx
            cached_slot = next((s for s, m in self._slot_owner.items() if m == mvt_idx), slot)
            cached_vol = self._slot_vol.get(cached_slot)
            need_scale = bool(self.using_pcm_fallback and cached_vol != self.volume_pct)
            fast_intro = self._fast_intro_path if (mvt_idx == 0 and self._fast_intro_path.exists()) else None
        if cached is not None and cached.exists():
            if need_scale:
                self._scale_and_play_async(cached, mvt_idx, self.volume_pct, my_gen)
            else:
                self._play_file(cached, mvt_idx)
            self._schedule_render((mvt_idx + 1) % self.segment_count, cached_slot ^ 1, auto_play_gen=None)
        else:
            if fast_intro is not None and not self.using_pcm_fallback:
                self._play_file(fast_intro, mvt_idx)
            self._schedule_render(mvt_idx, slot, auto_play_gen=my_gen)

    def next_movement(self, play_now: bool = True) -> str:
        with self._lock:
            self._gen += 1
            prev = self.current_mvt_idx
            nxt = (prev + 1) % self.segment_count
            self.current_mvt_idx = nxt
            self._slot_idx ^= 1
            self._mvt_started_mono = None
            cached = self._rendered_mvt.get(nxt)
            self.wav_path = cached if (cached is not None and cached.exists()) else None
        if play_now and not self.muted:
            self.apply()
        lbl = self.movement_label()
        if self._on_mvt_change is not None:
            try:
                self._on_mvt_change(lbl)
            except Exception:
                pass
        return lbl

    def tick_advance(self, now_mono: Optional[float] = None) -> bool:
        """Advance seamlessly when the current movement finishes playing."""
        if self.muted:
            return False
        now = time.monotonic() if now_mono is None else float(now_mono)
        with self._lock:
            started = self._mvt_started_mono
            dur = self._mvt_duration_sec
        if started is not None and (now - started) >= max(1.0, dur - 0.35):
            self.next_movement(play_now=True)
            return True
        return False

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        self.apply()
        return self.muted

    def stop(self) -> None:
        self._stop_ev.set()
        with self._lock:
            self._gen += 1
            self._mvt_started_mono = None
            self.is_rendering = False
        if winsound is not None and self.enable_playback:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass


def _parse_kv_lines(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for ln in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        s = ln.strip().strip("\x00")
        if "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip("\x00")
    return out


def _parse_hex_int(val: str, default: int = 0) -> int:
    for tok in val.strip().split():
        clean = tok.strip("\x00")
        if HEX_TOK_RE.match(clean):
            return int(clean, 16)
    return default


def _format_ram_mb(ram_mb: int) -> str:
    if ram_mb <= 0:
        return "---"
    return f"{ram_mb:,} MB"


def _compact_bootrom_str(raw: str) -> str:
    """Compact verbose Apple BootROM strings (e.g. 'Apple PowerMac11,2 5.2.7f1 BootROM built on 09/30/05 at 15:31:03') -> '5.2.7f1 (09/30/05)'."""
    s = " ".join((raw or "").replace("\x00", " ").split()).strip()
    if not s:
        return "---"
    ver_m = re.search(r"\b(\d+\.\d+\.\d+[a-z]\d+)\b", s, re.IGNORECASE)
    date_m = re.search(r"\b(\d{2}/\d{2}/\d{2,4})\b", s)
    if ver_m and date_m:
        return f"{ver_m.group(1)} ({date_m.group(1)})"
    if ver_m:
        return ver_m.group(1)
    return s[:22]


class OFCMissionControlWindow:
    def __init__(
        self,
        root: tk.Tk,
        host: str = "192.168.10.200",
        port: int = 4242,
        start_muted: bool = True,
        start_volume: int = 50,
        ctrl_port: Optional[int] = CTRL_PORT,
        ssh_port: int = 22,
        captures_dir: pathlib.Path = DEFAULT_CAPTURES_DIR,
        pause_lock_path: pathlib.Path = PAUSE_LOCK_FILE,
        enable_ssh_exec: bool = True,
        write_status_file: bool = True,
        pump_mode: str = "auto",
        target_id: str = "",
        targets_registry: Optional[Dict[str, Any]] = None,
        targets_config_path: Optional[pathlib.Path] = None,
    ) -> None:
        self.root = root
        self.targets_config_path = targets_config_path
        self._reboot_in_progress = False
        self.targets_registry: Dict[str, Any] = {}
        try:
            import ofc_targets
            self.targets_registry = targets_registry if targets_registry is not None else ofc_targets.load_targets()
        except Exception:
            self.targets_registry = {"targets": {}}
        reg_targets = self.targets_registry.get("targets") if isinstance(self.targets_registry, dict) else {}
        if not isinstance(reg_targets, dict):
            reg_targets = {}
        self.target_id = target_id or str(self.targets_registry.get("default_target") or next(iter(reg_targets.keys()), ""))
        self.host = host
        self.port = port
        self.ssh_port = ssh_port
        self.ctrl_port_req = ctrl_port
        self.captures_dir = captures_dir
        self.pause_lock_path = pause_lock_path
        self.enable_ssh_exec = enable_ssh_exec
        self.write_status_file = write_status_file
        self.pump_mode = pump_mode if pump_mode in ("auto", "single", "dual") else "auto"
        self.running = True
        self.transport_mode = "offline"  # "offline" | "flight_recorder" | "udp" | "osx_ssh" | "telnet"
        self.auto_telnet_probes = 0
        self.focus_count = 0
        self.last_fr_summary: Dict[str, Any] = {}
        self.last_osx_info: Dict[str, Any] = {}
        self.last_ssh_banner: str = ""
        self._last_good_ssh_user: str = "admin"
        self._seen_nonzero_pumps: set[str] = set()
        self._seen_nonzero_udp_pumps: set[str] = set()
        self._seen_hw_model: str = ""
        self._fr_last_sig: str = ""
        self._status_last_write: float = 0.0
        self.worker_hb_ts: float = time.time()
        self.ui_hb_ts: float = time.time()
        self._state_lock = threading.RLock()
        self._ctrl_server: Optional[ControlHTTPServer] = None
        self.ctrl_port: Optional[int] = None
        self._telnet_attached = False
        self._telnet_stop_ev = threading.Event()
        self._telnet_cmd_queue: "queue.Queue[str]" = queue.Queue()
        self._telnet_thread: Optional[threading.Thread] = None

        self.root.title(f"OFC Mission Control {APP_VERSION} — Waiting for Target @ {host}:{port}")
        self.root.geometry("1460x890")
        self.root.minsize(1240, 760)
        self.root.configure(bg="#090d16")
        if ICON_ICO.exists():
            try:
                self.root.iconbitmap(str(ICON_ICO))
            except Exception:
                pass

        self.deck = ChiptuneDeck(start_muted=start_muted, volume_pct=start_volume)
        self.cmd_queue: "queue.Queue[Tuple[str, object]]" = queue.Queue()
        self.ui_queue: "queue.Queue[Tuple[str, object]]" = queue.Queue()
        self.auto_vram_var = tk.BooleanVar(value=False)
        self.display_mode_var = tk.StringVar(value="auto")
        self.volume_var = tk.IntVar(value=self.deck.volume_pct)
        self.volume_lbl_var = tk.StringVar(value=f"Vol: {self.deck.volume_pct:3d}%")

        self.cmd_history: List[str] = []
        self.hist_idx = 0
        self.anim_phase = 0.0
        self.scroll_px = 0.0
        self.pkt_total = 0
        self.poll_count = 0
        self.poll_ok_count = 0
        self.last_vram_ts = 0.0
        self.last_fb: Optional[Tuple[bytes, int, int, int, int, float, int, float]] = None
        # (fb_bytes, width, height, stride, fb_addr, ms, rle_sz, uniform_ratio)

        self.photo_embed: Optional[tk.PhotoImage] = None
        self.photo_popout: Optional[tk.PhotoImage] = None
        self.popout_win: Optional[tk.Toplevel] = None
        self.community_win: Optional[tk.Toplevel] = None
        self.console_expanded: bool = False
        self.display_mirror_expanded: bool = False
        self._ofc_live_badge: bool = False
        self._ops_probe_busy: bool = False
        self._ops_last_probe_mono: float = 0.0
        self._ops_tguard_locked: bool = False
        self.companion_state: Dict[str, Any] = {}
        self.companion_last_rx_ts: float = 0.0
        self.companion_last_poll_ts: float = 0.0
        self.companion_rtt_ms: int = -1
        self._companion_logged_up: bool = False
        self._event_feed: List[Tuple[str, str, str]] = []  # (ts, kind, line)
        self._event_filter_var: Optional[tk.StringVar] = None
        self._last_alert_sig: str = ""
        self._active_alert_levels: Dict[str, str] = {}
        self._alert_last_logged_ts: Dict[str, float] = {}
        self._alert_cooldown_s: float = 60.0
        self._pump_info_logged_sig: str = ""
        self._last_connected_model: str = ""
        self._last_telnet_output: str = ""
        self.popout_canvas: Optional[tk.Canvas] = None
        self.popout_meta_var: Optional[tk.StringVar] = None
        self._embed_resize_after: Optional[str] = None
        self._popout_resize_after: Optional[str] = None
        self._vol_debounce_after: Optional[str] = None
        self._anim_after: Optional[str] = None
        self._drain_after: Optional[str] = None

        self.of_screen = OFScreenBuffer(cols=100, rows=34)
        self.online = False
        self.target_profile: Dict[str, Any] = self._empty_profile()
        self._tb_addr: Optional[int] = None
        self._helpers_here: int = 0
        self._discovered_session = False
        self._last_pvr_seen: Optional[int] = None
        self._last_msecs_seen: int = 0

        self._build_ui()
        self.root.bind("<F9>", lambda _e: self._on_toggle_mute())
        self.root.bind("<F5>", lambda _e: self._on_restart_app())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        if not start_muted:
            self.deck.apply()
        self._refresh_audio_buttons()

        # Populate authentic offline stdout mirror banner at frame 0 (zero stale cached BMPs!)
        self.of_screen.write(
            f"Apple Open Firmware — OFC Mission Control {APP_VERSION} Display Mirror\n"
            f"Waiting for OFC-Link UDP target @ {self.host}:{self.port} ...\n"
            f"Mode: Auto (stdout + VRAM) | 0 extra UDP packets | Auto-Stream VRAM: OFF\n\n"
        )
        self._render_displays(force=True)

        self.worker_thread = threading.Thread(target=self._udp_worker_loop, daemon=True)
        self.worker_thread.start()

        if self.ctrl_port_req is not None:
            self._start_control_server(self.ctrl_port_req)
        self._publish_status_json(force=True)

        self._anim_after = self.root.after(45, self._animate_demoscene_banner)
        self._drain_after = self.root.after(100, self._drain_ui_queue)

    @staticmethod
    def _empty_profile() -> Dict[str, Any]:
        return {
            "model": "",
            "bus_hz": 0,
            "rom_model": "",
            "of_ver": "",
            "bootrom_ver": "",
            "cpu_count": 0,
            "cpu_name": "",
            "cpu_hz": 0,
            "pvr": 0,
            "cpu_family": "",
            "cpu_dd": "",
            "ram_mb": 0,
            "ram_banks_active": 0,
            "ram_banks_total": 0,
            "addr_cells": 2,
            "size_cells": 1,
            "fb_adr": 0,
            "stdout_ph": 0,
            "gpu_name": "",
            "width": 0,
            "height": 0,
            "depth": 0,
            "linebytes": 0,
            "headless": True,
            "smu_present": False,
            "fan_channels": [],  # List[Tuple[int, str]]
        }

    # ------------------------------------------------------------------
    # Dynamic Scroller & Title Helpers
    # ------------------------------------------------------------------
    def _scroller_message(self) -> str:
        if self.transport_mode == "flight_recorder":
            fr = self.last_fr_summary
            phase = fr.get("phase", "active")
            temps = extract_fr_temps_c(fr)
            t_str = " ".join(f"{k}:{v:.1f}C" for k, v in sorted(temps.items())) or "temps:--"
            return (
                f"   *** OFC MISSION CONTROL {APP_VERSION} :: FLIGHT RECORDER LIVE MIRROR ({phase}) "
                f"*** {t_str} | FAST={fr.get('fast_samples', 0)} SLOW={fr.get('slow_samples', 0)} OFHB={fr.get('ofhb_packets', 0)} "
                f"*** 0 NETWORK PACKETS FROM HUD | PRESS [F9] TO TOGGLE AUDIO ***   "
            )
        if self.transport_mode == "osx_ssh":
            up = self.last_osx_info.get("uptime") or "SSH banner live"
            os_lbl = _format_osx_label(self.last_osx_info)
            hw_mod = str(self.last_osx_info.get("hw_model") or "").strip()
            ram_mb = int(self.last_osx_info.get("ram_mb") or 0)
            info_parts = [p for p in (hw_mod, f"{_format_ram_mb(ram_mb)} RAM" if ram_mb > 0 else "") if p]
            hw_tag = (" | ".join(info_parts) + " | ") if info_parts else ""
            return (
                f"   *** OFC MISSION CONTROL {APP_VERSION} :: {os_lbl} (SSH :{self.ssh_port} ONLINE) "
                f"*** {hw_tag}{self.last_ssh_banner or 'OpenSSH'} | {up} "
                f"*** ZERO OF INTERFERENCE | PRESS [F9] TO TOGGLE AUDIO ***   "
            )
        if self.transport_mode == "telnet":
            return (
                f"   *** OFC MISSION CONTROL {APP_VERSION} :: ON-DEMAND OF TELNET :23 ATTACHED @ {self.host}:23 "
                "*** SINGLE-CLIENT SESSION | CLICK [DETACH TELNET] WHEN DONE ***   "
            )
        if not self.online or not self.target_profile.get("model"):
            return (
                f"   *** OFC MISSION CONTROL {APP_VERSION} :: WAITING FOR TARGET @ {self.host}:{self.port} "
                "*** FLIGHT RECORDER MIRROR | UDP :4242 | OS X SSH :22 | ON-DEMAND TELNET :23 "
                "*** PRESS [F9] TO TOGGLE AUDIO ***   "
            )
        p = self.target_profile
        cpu_txt = f"{p['cpu_count']}x {p['cpu_family']} {p['cpu_dd']}" if p.get("cpu_count") else p.get("cpu_family", "PowerPC")
        if p.get("cpu_hz"):
            cpu_txt += f" @ {p['cpu_hz'] / 1e9:.2f} GHz"
        disp_txt = "HEADLESS (fb=0)" if p.get("headless") else f"{p.get('gpu_name') or 'FB'} {p['width']}x{p['height']}x{p['depth']}bpp"
        rom_txt = p.get("bootrom_ver") or p.get("rom_model") or p.get("of_ver") or "Unknown ROM"
        return (
            f"   *** OFC MISSION CONTROL {APP_VERSION} :: LIVE ON {p['model']} "
            f"*** {cpu_txt} | {_format_ram_mb(int(p.get('ram_mb') or 0))} RAM | {rom_txt} | {disp_txt} "
            f"*** UDP {self.host}:{self.port} | PRESS [F9] TO TOGGLE AUDIO ***   "
        )

    def _window_title(self) -> str:
        if self.transport_mode == "flight_recorder":
            phase = self.last_fr_summary.get("phase", "active")
            return f"OFC Mission Control {APP_VERSION} — FLIGHT RECORDER MIRROR ({phase}) [0 pkt passive]"
        if self.transport_mode == "osx_ssh":
            return f"OFC Mission Control {APP_VERSION} — {_format_osx_label(self.last_osx_info)} (SSH :{self.ssh_port} ONLINE) @ {self.host}"
        if self.transport_mode == "telnet":
            return f"OFC Mission Control {APP_VERSION} — OF TELNET :23 ATTACHED @ {self.host}:23"
        if not self.online or not self.target_profile.get("model"):
            return f"OFC Mission Control {APP_VERSION} — Waiting for Target @ {self.host}:{self.port}"
        p = self.target_profile
        cpu_part = f"{p['cpu_count']}x {p['cpu_family']}" if p.get("cpu_count") and p.get("cpu_family") else p.get("cpu_family", "")
        if cpu_part:
            return f"OFC Mission Control {APP_VERSION} — {p['model']} ({cpu_part}) @ {self.host}:{self.port}"
        return f"OFC Mission Control {APP_VERSION} — {p['model']} @ {self.host}:{self.port}"

    def _display_header_text(self) -> str:
        if self.transport_mode == "flight_recorder":
            return "Display Mirror — FLIGHT RECORDER LIVE (0 UDP pkts)"
        if self.transport_mode == "osx_ssh":
            return f"Display Mirror — {_format_osx_label(self.last_osx_info)} (SSH :{self.ssh_port})"
        if self.transport_mode == "telnet":
            return "Display Mirror — OF TELNET :23 (On-Demand)"
        if not self.online:
            return "Display-over-Ethernet — OFFLINE (stdout Mirror)"
        p = self.target_profile
        if p.get("headless"):
            return "Display-over-Ethernet — HEADLESS (frame-buffer-adr=0)"
        gname = p.get("gpu_name") or "Framebuffer"
        return f"Display-over-Ethernet ({p['width']}×{p['height']}×{p['depth']}bpp {gname})"

    # ------------------------------------------------------------------
    # UI Layout Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        # 1. Top Retro Demoscene Canvas (Scroller + Spectrum + Audio Controls)
        hdr_frame = tk.Frame(self.root, bg="#0d1321", bd=1, relief=tk.RIDGE)
        hdr_frame.pack(fill=tk.X, padx=8, pady=(6, 4))

        self.banner_canvas = tk.Canvas(hdr_frame, height=58, bg="#070a12", highlightthickness=0)
        self.banner_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 8), pady=4)

        audio_box = tk.Frame(hdr_frame, bg="#0d1321")
        audio_box.pack(side=tk.RIGHT, padx=8, pady=4)

        audio_row = tk.Frame(audio_box, bg="#0d1321")
        audio_row.pack(side=tk.TOP, pady=(0, 3))

        self.btn_mute = tk.Button(
            audio_row,
            text="♫ MUTED (Unmute)",
            command=self._on_toggle_mute,
            bg="#3d1e28",
            fg="#ff6b6b",
            activebackground="#5c2839",
            activeforeground="#ffffff",
            font=("Consolas", 9, "bold"),
            width=16,
            relief=tk.RAISED,
            cursor="hand2",
        )
        self.btn_mute.pack(side=tk.LEFT, padx=(0, 4))

        tk.Button(
            audio_row,
            text="↻ Restart",
            command=self._on_restart_app,
            bg="#3a2449",
            fg="#e0aaff",
            activebackground="#5a189a",
            activeforeground="#ffffff",
            font=("Consolas", 9, "bold"),
            width=10,
            relief=tk.RAISED,
            cursor="hand2",
        ).pack(side=tk.LEFT)

        tk.Button(
            audio_row,
            text="⏭ Next Mvt",
            command=self._on_next_movement,
            bg="#1b2a41",
            fg="#ffd166",
            activebackground="#2d4366",
            activeforeground="#ffffff",
            font=("Consolas", 9, "bold"),
            width=10,
            relief=tk.RAISED,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(4, 0))

        tk.Button(
            audio_row,
            text="Modules / Links",
            command=self.open_community_modules_window,
            bg="#12303c",
            fg="#7dd3fc",
            activebackground="#1d4d61",
            activeforeground="#ffffff",
            font=("Consolas", 9, "bold"),
            width=15,
            relief=tk.RAISED,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(4, 0))

        self._target_choices: Dict[str, str] = {}
        reg_t = (self.targets_registry.get("targets") or {}) if isinstance(self.targets_registry, dict) else {}
        for slug, info in reg_t.items():
            if isinstance(info, dict):
                lbl = f"{slug} ({info.get('ip', '')})"
                self._target_choices[lbl] = str(slug)
        if not self._target_choices:
            self._target_choices[f"default ({self.host})"] = self.target_id or "default"
        cur_lbl = next((lbl for lbl, slug in self._target_choices.items() if slug == self.target_id), next(iter(self._target_choices.keys())))
        self.target_var = tk.StringVar(value=cur_lbl)
        if len(self._target_choices) > 1:
            t_menu = tk.OptionMenu(
                audio_row,
                self.target_var,
                *self._target_choices.keys(),
                command=lambda lbl: self.switch_target(self._target_choices.get(lbl, "")),
            )
            t_menu.configure(
                bg="#1b2a41",
                fg="#66fcf1",
                activebackground="#2d4366",
                activeforeground="#ffffff",
                highlightthickness=0,
                font=("Consolas", 8, "bold"),
                relief=tk.RAISED,
            )
            t_menu["menu"].configure(bg="#0d1321", fg="#66fcf1", font=("Consolas", 8))
            t_menu.pack(side=tk.LEFT, padx=(4, 0))

        self.mvt_var = tk.StringVar(value=self.deck.movement_label())
        tk.Label(
            audio_box,
            textvariable=self.mvt_var,
            bg="#0d1321",
            fg="#ffd166",
            font=("Consolas", 8, "bold"),
            anchor="w",
        ).pack(side=tk.TOP, fill=tk.X, pady=(0, 2))

        vol_row = tk.Frame(audio_box, bg="#0d1321")
        vol_row.pack(side=tk.BOTTOM, fill=tk.X)

        tk.Label(
            vol_row,
            textvariable=self.volume_lbl_var,
            bg="#0d1321",
            fg="#66fcf1",
            font=("Consolas", 8, "bold"),
            width=9,
            anchor="w",
        ).pack(side=tk.LEFT)

        self.vol_scale = tk.Scale(
            vol_row,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            variable=self.volume_var,
            command=self._on_volume_change,
            showvalue=False,
            length=150,
            sliderlength=14,
            width=10,
            bg="#0d1321",
            fg="#66fcf1",
            troughcolor="#1b263b",
            activebackground="#39ff14",
            highlightthickness=0,
            bd=0,
        )
        self.vol_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 2. Dynamic Telemetry & Circular Worker Status Strip
        telem_strip = tk.Frame(self.root, bg="#0f1726", bd=1, relief=tk.GROOVE, padx=10, pady=6)
        telem_strip.pack(fill=tk.X, padx=8, pady=(0, 4))

        # Left sub-box: 4 Circular Status LEDs
        led_box = tk.LabelFrame(
            telem_strip, text=" Subsystem Status ", bg="#0f1726", fg="#66fcf1", font=("Consolas", 9, "bold"), padx=6, pady=4
        )
        led_box.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))

        self.leds: Dict[str, Tuple[tk.Label, tk.StringVar]] = {}
        init_leds = [
            ("udp", f"OFC-Link UDP :{self.port}: OFFLINE (Waiting...)"),
            ("cpu", "CPU: Waiting for OF target..."),
            ("smu", "SMU: Offline (No telemetry)"),
            ("gpu", "Display: Offline / Waiting"),
        ]
        for row_i, (key, text) in enumerate(init_leds):
            dot = tk.Label(led_box, text="●", bg="#0f1726", fg="#ffd166", font=("Segoe UI", 12, "bold"))
            dot.grid(row=row_i, column=0, sticky="w")
            sv = tk.StringVar(value=text)
            lbl = tk.Label(led_box, textvariable=sv, bg="#0f1726", fg="#d8e2dc", font=("Consolas", 9))
            lbl.grid(row=row_i, column=1, sticky="w", padx=(4, 0))
            self.leds[key] = (dot, sv)

        # Center sub-box: Dynamic SMU Fan RPM Bars (supports up to 8 channels!) + ADC/LCS Readouts
        self.fan_box = tk.LabelFrame(
            telem_strip, text=" Live SMU Fans & Cooling / ADCs ", bg="#0f1726", fg="#ff9f1c", font=("Consolas", 9, "bold"), padx=6, pady=4
        )
        self.fan_box.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))

        self.fan_grid_frame = tk.Frame(self.fan_box, bg="#0f1726")
        self.fan_grid_frame.pack(side=tk.TOP, fill=tk.X)

        self.fan_bars: Dict[int, Tuple[tk.Label, tk.Canvas, int, tk.Label, tk.StringVar, int]] = {}
        self.fan_palette = ["#39ff14", "#66fcf1", "#ffd166", "#ff9f1c", "#b892ff", "#ff6b6b", "#4cc9f0", "#80ed99"]
        self._active_fan_layout: List[Tuple[int, str]] = []
        self._rebuild_fan_rows([(0, "Fan #0"), (1, "Fan #1"), (2, "Fan #2")], offline=True)

        self.adc_var = tk.StringVar(value="T-Diode: ---  |  Vcore ADC: ---  |  Icore ADC: ---")
        self.adc_label = tk.Label(self.fan_box, textvariable=self.adc_var, bg="#0f1726", fg="#6c757d", font=("Consolas", 9, "bold"))
        self.adc_label.pack(side=tk.BOTTOM, anchor="w", pady=(4, 0))

        # Right sub-box: Dynamic PowerPC SPRs, Memory, Target Profile & Poll Counter
        spr_box = tk.LabelFrame(
            telem_strip, text=" Live Target Profile, PowerPC SPRs & Telemetry Poll ", bg="#0f1726", fg="#b892ff", font=("Consolas", 9, "bold"), padx=8, pady=4
        )
        spr_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.spr_vars: Dict[str, tk.StringVar] = {}
        spr_grid = [
            ("model", "Target  : OFFLINE — Waiting for OF target..."),
            ("rom",   "BootROM : ---"),
            ("here",  "HERE    : 0x--------   Depth: -"),
            ("rtt",   "Poll #0 (OFFLINE — No UDP reply)"),
            ("pvr",   "PVR     : 0x--------   MSR  : 0x--------"),
            ("hid0",  "HID0    : 0x--------   HID1 : 0x--------"),
            ("sdr1",  "SDR1    : 0x--------   HID4 : 0x--------"),
            ("dec",   "DEC     : 0x--------   RAM  : ---"),
        ]
        self.spr_labels: Dict[str, tk.Label] = {}
        for idx_s, (sk, init_txt) in enumerate(spr_grid):
            sv = tk.StringVar(value=init_txt)
            self.spr_vars[sk] = sv
            lbl = tk.Label(
                spr_box,
                textvariable=sv,
                bg="#0f1726",
                fg="#e0fbfc" if idx_s < 4 else "#a9def9",
                font=("Consolas", 9),
                anchor="w",
            )
            lbl.grid(row=idx_s % 4, column=idx_s // 4, sticky="w", padx=(0, 10))
            self.spr_labels[sk] = lbl

        # 3. Main Split Workspace
        paned = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, bg="#090d16", sashwidth=6, sashrelief=tk.RAISED)
        paned.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # --- Left Pane: Telemetry Dashboard (Default) + Collapsible Raw Console Mirror ---
        left_pane = tk.Frame(paned, bg="#0b101b", padx=6, pady=6)
        paned.add(left_pane, width=740)

        console_hdr_frame = tk.Frame(left_pane, bg="#0b101b")
        console_hdr_frame.pack(fill=tk.X)

        # Pack right-side action buttons FIRST so Tkinter always reserves their full width
        # even at narrow window sizes (prevents clipping "Show Console Mirror").
        self.btn_telnet = tk.Button(
            console_hdr_frame,
            text="Attach Telnet :23",
            command=self._on_toggle_telnet,
            bg="#263238",
            fg="#ffd166",
            activebackground="#37474f",
            activeforeground="#ffffff",
            font=("Consolas", 8, "bold"),
            padx=8,
            pady=1,
            cursor="hand2",
        )
        self.btn_telnet.pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_toggle_console = tk.Button(
            console_hdr_frame,
            text="▸ Show Console Mirror",
            command=self._on_toggle_console_mirror,
            bg="#16243a",
            fg="#7dd3fc",
            activebackground="#274060",
            activeforeground="#ffffff",
            font=("Consolas", 8, "bold"),
            padx=8,
            pady=1,
            cursor="hand2",
        )
        self.btn_toggle_console.pack(side=tk.RIGHT, padx=(4, 0))

        self.console_hdr_var = tk.StringVar(value=f"Live Telemetry & Diagnostics (UDP :{self.port} | SSH :22 | Telnet :23)")
        tk.Label(
            console_hdr_frame,
            textvariable=self.console_hdr_var,
            bg="#0b101b",
            fg="#39ff14",
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Default visible Telemetry & Diagnostics Deck (reclaims console mirror space!)
        self.telemetry_panel_frame = tk.Frame(left_pane, bg="#0b101b")
        self.telemetry_panel_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 2))

        self.alert_banner_var = tk.StringVar(value="Waiting for live target telemetry (SSH / OFC-Link UDP / Flight Recorder)...")
        self.alert_banner_lbl = tk.Label(
            self.telemetry_panel_frame,
            textvariable=self.alert_banner_var,
            bg="#182235",
            fg="#ffd166",
            font=("Consolas", 9, "bold"),
            anchor="w",
            padx=8,
            pady=5,
            wraplength=690,
            justify=tk.LEFT,
            bd=1,
            relief=tk.GROOVE,
        )
        self.alert_banner_lbl.pack(fill=tk.X, pady=(0, 6))

        # Per-Core Thermal / Vcore / Current / Power Matrix
        matrix_box = tk.LabelFrame(
            self.telemetry_panel_frame,
            text=" Per-Core Silicon Telemetry (Temp · Vcore · Current · Est. Power) ",
            bg="#0f1726",
            fg="#66fcf1",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        matrix_box.pack(fill=tk.X, pady=(0, 6))
        self.core_matrix_vars: Dict[str, tk.StringVar] = {}
        self.core_row_label_vars: List[tk.StringVar] = []
        hdr_cols = ("Core", "Temp", "Vcore", "Current", "Est. W", "Cooling / Status")
        for ci, htxt in enumerate(hdr_cols):
            tk.Label(
                matrix_box, text=htxt, bg="#0f1726", fg="#8d99ae",
                font=("Consolas", 8, "bold"), anchor="w", padx=6,
            ).grid(row=0, column=ci, sticky="w")
        for ri, core_key in enumerate(("CPU A0", "CPU A1", "CPU B0", "CPU B1"), start=1):
            lsv = tk.StringVar(value=core_key)
            self.core_row_label_vars.append(lsv)
            tk.Label(
                matrix_box, textvariable=lsv, bg="#0f1726", fg="#e0fbfc",
                font=("Consolas", 9, "bold"), anchor="w", padx=6,
            ).grid(row=ri, column=0, sticky="w", pady=1)
            for ci, field in enumerate(("temp", "vcore", "curr", "watts", "note"), start=1):
                sv = tk.StringVar(value="---")
                self.core_matrix_vars[f"{core_key}:{field}"] = sv
                tk.Label(
                    matrix_box, textvariable=sv, bg="#0f1726",
                    fg="#cbd5e1" if field != "note" else "#94a3b8",
                    font=("Consolas", 9), anchor="w", padx=6,
                ).grid(row=ri, column=ci, sticky="w", pady=1)
        self.card_delta_var = tk.StringVar(value="Card A−B ΔT: ---  |  CPU A Pump: ---  |  CPU B Pump: ---")
        tk.Label(
            matrix_box, textvariable=self.card_delta_var, bg="#0f1726", fg="#ffd166",
            font=("Consolas", 8, "bold"), anchor="w", padx=6,
        ).grid(row=5, column=0, columnspan=6, sticky="w", pady=(5, 0))

        # Active Services & Quick Diagnostics Strip
        svc_box = tk.LabelFrame(
            self.telemetry_panel_frame,
            text=" Active Services, System Health & Quick Actions ",
            bg="#0f1726",
            fg="#b892ff",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        svc_box.pack(fill=tk.X, pady=(0, 6))
        self.svc_summary_var = tk.StringVar(value="OS: ---  |  Load/Uptime: ---  |  RAM: ---  |  Sensors: 0")
        tk.Label(
            svc_box, textvariable=self.svc_summary_var, bg="#0f1726", fg="#e2e8f0",
            font=("Consolas", 8), anchor="w", wraplength=680, justify=tk.LEFT,
        ).pack(fill=tk.X, pady=(0, 4))
        svc_btns = tk.Frame(svc_box, bg="#0f1726")
        svc_btns.pack(fill=tk.X)
        for lbl_t, cmd_cb, bg_c, fg_c in [
            ("Scripts / Modules", self.open_community_modules_window, "#12303c", "#7dd3fc"),
            ("Snap VRAM", lambda: self.cmd_queue.put(("snap_vram", True)), "#1d3557", "#a8dadc"),
            ("Pop Out Display", self.open_popout_display, "#2c3e50", "#ffffff"),
            ("Clear Alerts Feed", self._on_clear_event_feed, "#263238", "#e0fbfc"),
            ("Show Raw Console", self._on_toggle_console_mirror, "#16243a", "#98f5e1"),
        ]:
            tk.Button(
                svc_btns, text=lbl_t, command=cmd_cb, bg=bg_c, fg=fg_c,
                font=("Consolas", 8, "bold"), padx=8, pady=2, cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 4))

        # Filterable Compact Event / Telemetry Feed
        feed_box = tk.LabelFrame(
            self.telemetry_panel_frame,
            text=" Live Event & Alert Feed (Console Mirror Collapsed Above) ",
            bg="#0f1726",
            fg="#98f5e1",
            font=("Consolas", 9, "bold"),
            padx=6,
            pady=4,
        )
        feed_box.pack(fill=tk.BOTH, expand=True)
        filter_row = tk.Frame(feed_box, bg="#0f1726")
        filter_row.pack(fill=tk.X, pady=(0, 3))
        tk.Label(filter_row, text="Filter:", bg="#0f1726", fg="#8d99ae", font=("Consolas", 8, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self._event_filter_var = tk.StringVar(value="all")
        for fval, flbl in (("all", "All"), ("alert", "Alerts"), ("telemetry", "Telemetry"), ("cmd", "Commands"), ("sys", "System")):
            tk.Radiobutton(
                filter_row, text=flbl, value=fval, variable=self._event_filter_var,
                command=self._refresh_event_feed_view, indicatoron=0,
                bg="#16243a", fg="#d8e2dc", selectcolor="#1b4332",
                activebackground="#274060", activeforeground="#39ff14",
                font=("Consolas", 8, "bold"), padx=6, pady=1, cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 3))

        self.event_feed_text = scrolledtext.ScrolledText(
            feed_box,
            bg="#05070c",
            fg="#cbd5e1",
            font=("Consolas", 8),
            wrap=tk.WORD,
            height=9,
            relief=tk.SUNKEN,
            bd=1,
            state=tk.DISABLED,
        )
        self.event_feed_text.pack(fill=tk.BOTH, expand=True)
        self.event_feed_text.tag_config("alert", foreground="#ff6b6b")
        self.event_feed_text.tag_config("warn", foreground="#ffd166")
        self.event_feed_text.tag_config("telemetry", foreground="#66fcf1")
        self.event_feed_text.tag_config("cmd", foreground="#39ff14")
        self.event_feed_text.tag_config("sys", foreground="#94a3b8")

        # Collapsible Raw Console Mirror Container (starts COLLAPSED!)
        self.console_mirror_frame = tk.Frame(left_pane, bg="#0b101b")

        self.term = scrolledtext.ScrolledText(
            self.console_mirror_frame,
            bg="#05070c",
            fg="#39ff14",
            insertbackground="#66fcf1",
            font=("Consolas", 9),
            wrap=tk.WORD,
            relief=tk.SUNKEN,
            bd=2,
        )
        self.term.pack(fill=tk.BOTH, expand=True, pady=(4, 6))
        self.term.tag_config("cmd", foreground="#66fcf1")
        self.term.tag_config("out", foreground="#39ff14")
        self.term.tag_config("sys", foreground="#ffd166")
        self.term.tag_config("err", foreground="#ff4d6d")

        # Quick-Action Hardware Sleuth Bar
        quick_bar = tk.Frame(self.console_mirror_frame, bg="#0b101b")
        quick_bar.pack(fill=tk.X, pady=(0, 6))
        quick_cmds = [
            ("dev / ls", "dev / ls device-end"),
            ("printenv", "printenv"),
            (".registers", ".registers"),
            ("CPU/Clock", 'dev /cpus ls device-end hex : _ocpu " /cpus" find-package if child ?dup if " clock-frequency" rot get-package-property 0= if 4 = if " Clock Hz=" type l@ u. else drop then then then then cr ; _ocpu'),
            ("PCI Tree", "dev / ls device-end"),
            ("Wink LED!", '_smi if " wink" _smi $call-method " [LED Winked!]" type cr else " [No SMU handle]" type cr then'),
            ("LCD Banner", f'" \\r\\n*** HELLO FROM OFC MISSION CONTROL {APP_VERSION} OVER UDP! ***\\r\\n" _lcd " [Banner sent]" type cr'),
            ("Clear Scr", "__CLEAR_SCR__"),
            ("Reboot Mac", "__REBOOT__"),
        ]
        for b_lbl, f_cmd in quick_cmds:
            if f_cmd == "__REBOOT__":
                cb = self._on_reboot_click
                bg_c, fg_c, ab_c = "#590d22", "#ffccd5", "#800f2f"
            elif f_cmd == "__CLEAR_SCR__":
                cb = self._on_clear_screen
                bg_c, fg_c, ab_c = "#263238", "#e0fbfc", "#37474f"
            else:
                cb = lambda c=f_cmd: self._send_forth(c)
                bg_c, fg_c, ab_c = "#16243a", "#98f5e1", "#274060"
            tk.Button(
                quick_bar,
                text=b_lbl,
                command=cb,
                bg=bg_c,
                fg=fg_c,
                activebackground=ab_c,
                font=("Consolas", 8, "bold"),
                padx=5,
                pady=2,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 3))

        # Manual Command Input Bar
        entry_bar = tk.Frame(self.console_mirror_frame, bg="#111a2b", bd=1, relief=tk.GROOVE, padx=6, pady=4)
        entry_bar.pack(fill=tk.X)
        tk.Label(entry_bar, text="OFC >", bg="#111a2b", fg="#66fcf1", font=("Consolas", 10, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        self.cmd_entry = tk.Entry(
            entry_bar,
            bg="#060911",
            fg="#ffffff",
            insertbackground="#39ff14",
            font=("Consolas", 10),
            relief=tk.FLAT,
        )
        self.cmd_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 6))
        self.cmd_entry.bind("<Return>", lambda _e: self._on_entry_send())
        self.cmd_entry.bind("<Up>", self._on_hist_up)
        self.cmd_entry.bind("<Down>", self._on_hist_down)

        tk.Button(
            entry_bar,
            text="Send UDP",
            command=self._on_entry_send,
            bg="#1b4332",
            fg="#39ff14",
            font=("Consolas", 9, "bold"),
            padx=12,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        # --- Right Pane: Collapsible OF Display Mirror + Remote Debugger & Live Ops Deck ---
        right_pane = tk.Frame(paned, bg="#101828", padx=8, pady=6)
        paned.add(right_pane, width=680)

        # Always-visible toggle header bar for the OF Display Mirror (collapsed by default!)
        mirror_bar = tk.Frame(right_pane, bg="#101828")
        mirror_bar.pack(fill=tk.X, pady=(0, 4))

        self.btn_toggle_display_mirror = tk.Button(
            mirror_bar,
            text="▸ Show OF Display Mirror",
            command=self.toggle_display_mirror,
            bg="#16243a",
            fg="#66fcf1",
            activebackground="#274060",
            activeforeground="#39ff14",
            font=("Consolas", 9, "bold"),
            anchor="w",
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.btn_toggle_display_mirror.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.btn_popout = tk.Button(
            mirror_bar,
            text="⤢ Pop Out",
            command=self.open_popout_display,
            bg="#2c3e50",
            fg="#ffffff",
            activebackground="#3b5998",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        self.btn_popout.pack(side=tk.RIGHT, padx=(4, 0))

        # Collapsible Display Mirror container (NOT packed by default!)
        self.display_mirror_frame = tk.Frame(right_pane, bg="#101828")

        vram_top = tk.Frame(self.display_mirror_frame, bg="#101828")
        vram_top.pack(fill=tk.X)

        self.display_hdr_var = tk.StringVar(value=self._display_header_text())
        tk.Label(
            vram_top,
            textvariable=self.display_hdr_var,
            bg="#101828",
            fg="#66fcf1",
            font=("Consolas", 9, "bold"),
        ).pack(side=tk.LEFT)

        self.btn_snap_vram = tk.Button(
            vram_top,
            text="⟳ Snap VRAM",
            command=lambda: self.cmd_queue.put(("snap_vram", True)),
            bg="#1d3557",
            fg="#a8dadc",
            font=("Consolas", 8, "bold"),
            padx=7,
            cursor="hand2",
        )
        self.btn_snap_vram.pack(side=tk.RIGHT, padx=(4, 0))

        # Mode Selector & Auto-Stream row
        mode_row = tk.Frame(self.display_mirror_frame, bg="#101828")
        mode_row.pack(fill=tk.X, pady=(3, 2))

        tk.Label(mode_row, text="Mode:", bg="#101828", fg="#8d99ae", font=("Consolas", 8, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        for val, lbl in [
            ("auto", "Auto (stdout + VRAM)"),
            ("stdout", "OF Screen (stdout)"),
            ("vram", "Hardware VRAM Only"),
        ]:
            tk.Radiobutton(
                mode_row,
                text=lbl,
                value=val,
                variable=self.display_mode_var,
                command=self._on_display_mode_change,
                indicatoron=0,
                bg="#16243a",
                fg="#d8e2dc",
                selectcolor="#1b4332",
                activebackground="#274060",
                activeforeground="#39ff14",
                font=("Consolas", 8, "bold"),
                padx=7,
                pady=2,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 3))

        tk.Checkbutton(
            mode_row,
            text="Auto-Stream VRAM (4s)",
            variable=self.auto_vram_var,
            bg="#101828",
            fg="#ffd166",
            selectcolor="#090d16",
            activebackground="#101828",
            activeforeground="#ffd166",
            font=("Consolas", 8, "bold"),
        ).pack(side=tk.RIGHT)

        self.vram_meta_var = tk.StringVar(value="Mode: Auto -> stdout Mirror (0 extra UDP pkts) | VRAM: Offline")
        tk.Label(self.display_mirror_frame, textvariable=self.vram_meta_var, bg="#101828", fg="#8d99ae", font=("Consolas", 8), anchor="w").pack(fill=tk.X, pady=(1, 4))

        self.display_canvas = tk.Canvas(
            self.display_mirror_frame,
            bg="#F2F4EE",
            highlightthickness=2,
            highlightbackground="#3a506b",
            height=240,
        )
        self.display_canvas.pack(fill=tk.BOTH, expand=True)
        self.display_canvas.bind("<Configure>", self._on_embed_configure)

        # Remote Debugger & Live Operations Deck (visible by default!)
        self.ops_deck_frame = tk.Frame(right_pane, bg="#101828")
        self.ops_deck_frame.pack(fill=tk.BOTH, expand=True, pady=(2, 0))

        # Card 1: Remote Debugger & Profiler
        dbg_card = tk.LabelFrame(
            self.ops_deck_frame,
            text=" Remote Debugger & Profiler ",
            bg="#0f1726",
            fg="#66fcf1",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        dbg_card.pack(fill=tk.X, pady=(0, 6))

        dbg_btns = tk.Frame(dbg_card, bg="#0f1726")
        dbg_btns.pack(fill=tk.X, pady=(0, 4))
        for txt, bg_c, fg_c, cmd_fn in [
            ("Mach Debugger", "#1d3557", "#a8dadc", lambda: self._launch_ops_script("live_session/ofc_mach_debugger.py", "Mach Debugger")),
            ("15s Fast Mach Flamegraph", "#1b4332", "#39ff14", self._run_fast_mach_capture_async),
            ("KDP Kernel Debugger", "#3a2449", "#e0aaff", lambda: self._launch_ops_script("live_session/ofc_kdp_debugger.py", "KDP Kernel Debugger")),
            ("Core Dump Browser", "#2c3e50", "#ffd166", lambda: self._launch_ops_script("live_session/ofc_coredump_browser.py", "Core Dump Browser")),
        ]:
            tk.Button(
                dbg_btns,
                text=txt,
                command=cmd_fn,
                bg=bg_c,
                fg=fg_c,
                font=("Consolas", 8, "bold"),
                padx=6,
                pady=2,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 4))

        self.dbg_summary_text = tk.Text(
            dbg_card,
            height=6,
            bg="#05070c",
            fg="#cbd5e1",
            font=("Consolas", 8),
            wrap=tk.WORD,
            bd=1,
            relief=tk.SUNKEN,
        )
        self.dbg_summary_text.pack(fill=tk.X)
        self.dbg_summary_text.insert(
            tk.END,
            "Debugger idle. Click '15s Fast Mach Flamegraph' to sample live hot symbols (SRR0/LR) "
            "or launch Mach / KDP / Core Dump tools.\n",
        )
        self.dbg_summary_text.configure(state=tk.DISABLED)

        # Card 2: OFC-Net v2.29 Native MSE & Automation (:4256)
        net_card = tk.LabelFrame(
            self.ops_deck_frame,
            text=" OFC-Net v2.29 Native MSE & Automation (:4256) ",
            bg="#0f1726",
            fg="#98f5e1",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        net_card.pack(fill=tk.X, pady=(0, 6))

        self.ofcnet_status_var = tk.StringVar(value="OFC-Net: not polled yet (PID/CPU/RSS/Mach ports)")
        self.bridge_status_var = tk.StringVar(value="OFC-Net :4256/status: standby")
        tk.Label(net_card, textvariable=self.ofcnet_status_var, bg="#0f1726", fg="#e2e8f0", font=("Consolas", 8), anchor="w").pack(fill=tk.X)
        tk.Label(net_card, textvariable=self.bridge_status_var, bg="#0f1726", fg="#94a3b8", font=("Consolas", 8), anchor="w").pack(fill=tk.X, pady=(1, 4))

        net_btns = tk.Frame(net_card, bg="#0f1726")
        net_btns.pack(fill=tk.X)
        tk.Button(
            net_btns,
            text="Launch / Focus OFC-Net",
            command=lambda: self._run_ops_ssh_action(
                "Launch / Focus OFC-Net",
                "su - user -c 'open -a /Applications/OFC-Net.app' 2>&1 || true; sleep 1.5; "
                "curl -s -m 2 http://127.0.0.1:4256/status || echo OFFLINE",
            ),
            bg="#12303c",
            fg="#7dd3fc",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(
            net_btns,
            text="Clear Browser Cache",
            command=lambda: self._run_ops_ssh_action(
                "Clear Browser Cache",
                "rm -rf /Users/user/Library/Caches/OFC-Net/Profiles/*/cache2/* /private/var/run/ofc_ram/ofc_net_cache/* 2>/dev/null || true; echo CACHE_CLEARED",
            ),
            bg="#3b2611",
            fg="#ffd166",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(
            net_btns,
            text="↻ Refresh Ops",
            command=self._refresh_ops_deck_async,
            bg="#1e293b",
            fg="#cbd5e1",
            font=("Consolas", 8),
            padx=7,
            pady=2,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        # Card 3: Thermal Guard & Cooling Control
        tg_card = tk.LabelFrame(
            self.ops_deck_frame,
            text=" Thermal Guard & Cooling Control ",
            bg="#0f1726",
            fg="#ff9f1c",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        tg_card.pack(fill=tk.X, pady=(0, 6))

        self.tguard_status_var = tk.StringVar(value="Thermal Guard: awaiting SSH telemetry (high=80C / panic=86C / low=64C / hold=20s)")
        tk.Label(tg_card, textvariable=self.tguard_status_var, bg="#0f1726", fg="#e2e8f0", font=("Consolas", 8), anchor="w", wraplength=620, justify=tk.LEFT).pack(fill=tk.X, pady=(0, 4))

        tg_btns = tk.Frame(tg_card, bg="#0f1726")
        tg_btns.pack(fill=tk.X)
        self.btn_tguard_lock = tk.Button(
            tg_btns,
            text="Toggle 1.25 GHz Safe Lock",
            command=self._on_toggle_125ghz_lock,
            bg="#4a1521",
            fg="#ff8fa3",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        self.btn_tguard_lock.pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(
            tg_btns,
            text="Tail Thermal Guard Log",
            command=lambda: self._run_ops_ssh_action(
                "Thermal Guard Log",
                "tail -n 12 /var/log/ofc_thermal_guard.log 2>&1",
            ),
            bg="#263238",
            fg="#ffd166",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 4))
        self.btn_reboot_safe = tk.Button(
            tg_btns,
            text="Reboot Mac (Safe)",
            command=self._on_reboot_click,
            bg="#590d22",
            fg="#ffccd5",
            activebackground="#800f2f",
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        self.btn_reboot_safe.pack(side=tk.RIGHT)

        # Card 4: Target Services Matrix
        svc_card = tk.LabelFrame(
            self.ops_deck_frame,
            text=" Target Services Matrix ",
            bg="#0f1726",
            fg="#7dd3fc",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=6,
        )
        svc_card.pack(fill=tk.X, pady=(0, 2))

        svc_row = tk.Frame(svc_card, bg="#0f1726")
        svc_row.pack(fill=tk.X)
        for col_i in range(3):
            svc_row.columnconfigure(col_i, weight=1, uniform="svc_col")
        self.svc_pills: Dict[str, tk.Label] = {}
        for idx_svc, (skey, slbl) in enumerate([
            ("ssh", "SSH :22"),
            ("ofclink", "OFC-Link :4242"),
            ("telnet", "Telnet :23"),
            ("companion", "Companion :4250"),
            ("netboot", "Host NetBoot :67/:69"),
            ("tls_proxy", "TLS 1.3 Proxy :8443"),
        ]):
            pill = tk.Label(
                svc_row,
                text=f"● {slbl}: --",
                bg="#1b263b",
                fg="#94a3b8",
                font=("Consolas", 8, "bold"),
                padx=8,
                pady=4,
                relief=tk.GROOVE,
                bd=1,
            )
            pill.grid(row=idx_svc // 3, column=idx_svc % 3, sticky="ew", padx=3, pady=2)
            self.svc_pills[skey] = pill

        # Bottom Status Bar
        bot_bar = tk.Frame(self.root, bg="#0d1321", padx=10, pady=3)
        bot_bar.pack(fill=tk.X)
        self.status_var = tk.StringVar(value=f"Status: OFFLINE — Waiting for OFC-Link UDP target @ {self.host}:{self.port} ...")
        tk.Label(bot_bar, textvariable=self.status_var, bg="#0d1321", fg="#98f5e1", font=("Consolas", 9), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_bot_music = tk.Button(
            bot_bar,
            text="♫",
            command=self._on_toggle_mute,
            bg="#1d2d44",
            fg="#6c757d",
            font=("Segoe UI", 9, "bold"),
            width=3,
            cursor="hand2",
        )
        self.btn_bot_music.pack(side=tk.RIGHT)

        self._log_term(
            f"=== OFC MISSION CONTROL {APP_VERSION} INITIALIZED ===\n"
            f"Target: {self.host}:{self.port} (Zero-Touch OFC-Link Gigabit UDP)\n"
            f"Audio: {ChiptuneDeck.TRACK_NAME} | {'MUTED' if self.deck.muted else 'ON'} | Vol {self.deck.volume_pct}%\n"
            "Display: Auto (stdout + VRAM) | Auto-Stream VRAM: OFF (0 ms console overhead)\n\n",
            "sys",
            mirror_screen=False,
        )

    def _rebuild_fan_rows(self, channels: List[Tuple[int, str]], offline: bool = False) -> None:
        if channels == self._active_fan_layout and len(self.fan_bars) == len(channels):
            if offline:
                self._reset_fan_bars_offline()
            return
        for child in self.fan_grid_frame.winfo_children():
            child.destroy()
        self.fan_bars.clear()
        self._active_fan_layout = list(channels)

        use_two_cols = len(channels) > 4
        bar_w = 64 if use_two_cols else 108
        for idx, (fid, flabel) in enumerate(channels[:8]):
            col_blk = (idx // 4) * 3 if use_two_cols else 0
            row_i = idx % 4 if use_two_cols else idx
            fcol = self.fan_palette[idx % len(self.fan_palette)]
            short_lbl = flabel[:10] if use_two_cols else flabel[:11]
            lbl = tk.Label(self.fan_grid_frame, text=f"{short_lbl}:", bg="#0f1726", fg="#6c757d" if offline else "#c5c6c7", font=("Consolas", 8))
            lbl.grid(row=row_i, column=col_blk, sticky="w", padx=(6 if col_blk else 0, 0))
            cv = tk.Canvas(self.fan_grid_frame, width=bar_w, height=11, bg="#1b263b", highlightthickness=1, highlightbackground="#415a77")
            cv.grid(row=row_i, column=col_blk + 1, padx=3, pady=2)
            rect_id = cv.create_rectangle(0, 0, 0, 11, fill=fcol, width=0)
            fsv = tk.StringVar(value="--- RPM")
            rlbl = tk.Label(self.fan_grid_frame, textvariable=fsv, bg="#0f1726", fg="#6c757d" if offline else fcol, font=("Consolas", 8, "bold"), width=8, anchor="e")
            rlbl.grid(row=row_i, column=col_blk + 2, sticky="e")
            self.fan_bars[fid] = (lbl, cv, rect_id, rlbl, fsv, bar_w)

    def _reset_fan_bars_offline(self) -> None:
        for _fid, (lbl, cv, rect_id, rlbl, fsv, _bw) in self.fan_bars.items():
            lbl.configure(fg="#6c757d")
            rlbl.configure(fg="#6c757d")
            cv.coords(rect_id, 0, 0, 0, 11)
            fsv.set("--- RPM")

    # ------------------------------------------------------------------
    # Audio & Demoscene Banner Animation
    # ------------------------------------------------------------------
    def _refresh_audio_buttons(self) -> None:
        if self.deck.muted:
            self.btn_mute.configure(text="♫ MUTED (Unmute)", bg="#3d1e28", fg="#ff6b6b")
            self.btn_bot_music.configure(fg="#6c757d")
        else:
            self.btn_mute.configure(text="♫ CHIPTUNE: ON", bg="#1b4332", fg="#39ff14")
            self.btn_bot_music.configure(fg="#39ff14")
        self.volume_lbl_var.set(f"Vol: {self.deck.volume_pct:3d}%")

    def _on_toggle_mute(self) -> None:
        self.deck.toggle_mute()
        self._refresh_audio_buttons()

    def _on_next_movement(self) -> None:
        lbl = self.deck.next_movement(play_now=not self.deck.muted)
        if hasattr(self, "mvt_var"):
            self.mvt_var.set(lbl)
        self._refresh_audio_buttons()

    def _set_dbg_summary(self, text: str) -> None:
        if not hasattr(self, "dbg_summary_text"):
            return
        try:
            self.dbg_summary_text.configure(state=tk.NORMAL)
            self.dbg_summary_text.delete("1.0", tk.END)
            self.dbg_summary_text.insert(tk.END, text.rstrip() + "\n")
            self.dbg_summary_text.configure(state=tk.DISABLED)
        except Exception:
            pass

    def toggle_display_mirror(self, expand: Optional[bool] = None) -> bool:
        target = (not self.display_mirror_expanded) if expand is None else bool(expand)
        self.display_mirror_expanded = target
        if target:
            self._ofc_live_badge = False
            self.display_mirror_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 6), before=self.ops_deck_frame)
            self.btn_toggle_display_mirror.configure(text="▾ Hide OF Display Mirror", fg="#39ff14")
            self.of_screen.dirty = True
            self._render_displays(force=True)
        else:
            self.display_mirror_frame.pack_forget()
            self._update_display_mirror_toggle_text()
        self._publish_status_json(force=True)
        return self.display_mirror_expanded

    def _update_display_mirror_toggle_text(self) -> None:
        if self.display_mirror_expanded:
            self.btn_toggle_display_mirror.configure(text="▾ Hide OF Display Mirror", fg="#39ff14")
        elif self._ofc_live_badge:
            self.btn_toggle_display_mirror.configure(text="▸ Show OF Display Mirror  [● LIVE :4242]", fg="#39ff14")
        else:
            self.btn_toggle_display_mirror.configure(text="▸ Show OF Display Mirror", fg="#66fcf1")

    def _launch_ops_script(self, rel_path: str, label: str) -> None:
        fpath = ROOT_DIR / rel_path
        if not fpath.is_file():
            self._set_dbg_summary(f"[!] {label} not found: {rel_path}")
            return
        try:
            subprocess.Popen([sys.executable, str(fpath)], cwd=str(ROOT_DIR))
            self._set_dbg_summary(f"[+] Launched {label}: {rel_path}")
            self._record_event("sys", f"[OPS] Launched {label} ({rel_path})")
        except Exception as exc:
            self._set_dbg_summary(f"[!] Failed to launch {label}: {exc}")

    def _ssh_exec_quick(self, remote_cmd: str, timeout: float = 12.0) -> Tuple[int, str]:
        ssh_exe = shutil.which("ssh")
        key_path = find_ssh_key_path()
        if not ssh_exe or key_path is None:
            return -1, "No SSH key / ssh binary found"
        null_hosts = "NUL" if sys.platform == "win32" else "/dev/null"
        users: List[str] = []
        for cand in ("root", self._last_good_ssh_user, "admin"):
            if cand and cand not in users:
                users.append(cand)
        last_rc, last_out = -1, "ssh failed"
        for ssh_user in users:
            cmd = [
                ssh_exe,
                "-i", str(key_path),
                "-p", str(self.ssh_port),
                "-o", "BatchMode=yes",
                "-o", "ConnectTimeout=3",
                "-o", "StrictHostKeyChecking=no",
                "-o", f"UserKnownHostsFile={null_hosts}",
                "-o", "LogLevel=ERROR",
                "-o", "HostKeyAlgorithms=+ssh-rsa",
                "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
                "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
                f"{ssh_user}@{self.host}",
                remote_cmd,
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
                out = (proc.stdout or b"").decode("latin1", errors="replace").strip()
                err = (proc.stderr or b"").decode("latin1", errors="replace").strip()
                if proc.returncode == 0:
                    self._last_good_ssh_user = ssh_user
                    return 0, (out or err)
                last_rc, last_out = proc.returncode, (out or err)
            except Exception as exc:
                last_rc, last_out = -2, str(exc)
        return last_rc, last_out

    def _run_ops_ssh_action(self, label: str, remote_cmd: str) -> None:
        self._set_dbg_summary(f"[*] Running {label} on {self.host}...")

        def _worker() -> None:
            rc, out = self._ssh_exec_quick(remote_cmd, timeout=20.0)
            msg = f"[{label} rc={rc}]\n{out[:900]}"
            self.root.after(0, lambda m=msg: self._set_dbg_summary(m))
            self.root.after(0, lambda: self._record_event("sys", f"[OPS] {label} rc={rc}"))

        threading.Thread(target=_worker, daemon=True, name=f"ops-{label[:12]}").start()

    def _run_fast_mach_capture_async(self) -> None:
        self._set_dbg_summary("[*] Running 15s Fast Mach Flamegraph capture on target...")

        def _worker() -> None:
            rc, out = self._ssh_exec_quick(
                "/usr/bin/python /usr/local/ofc/ofc_fast_mach_hist.py --duration 15 --interval 0.05 --depth 6",
                timeout=35.0,
            )
            if rc == 0 and out:
                lines = [ln for ln in out.splitlines() if ln.strip()][:14]
                summary = "[15s Fast Mach Hist OK]\n" + "\n".join(lines)
            else:
                summary = f"[15s Fast Mach Hist rc={rc}]\n{out[:600]}"
            self.root.after(0, lambda s=summary: self._set_dbg_summary(s))

        threading.Thread(target=_worker, daemon=True, name="ops-fast-mach").start()

    def _on_toggle_125ghz_lock(self) -> None:
        want_lock = not self._ops_tguard_locked
        cmd = (
            "touch /etc/ofc_lock_125ghz && echo LOCK_ON"
            if want_lock
            else "rm -f /etc/ofc_lock_125ghz /tmp/ofc_lock_125ghz && echo LOCK_OFF"
        )
        self._set_dbg_summary(f"[*] Setting 1.25 GHz Safe Lock -> {'ON' if want_lock else 'OFF'} on {self.host}...")

        def _worker() -> None:
            rc, out = self._ssh_exec_quick(cmd, timeout=12.0)
            msg = f"[1.25 GHz Safe Lock rc={rc}]\n{out[:300]}"
            def _done() -> None:
                if rc == 0:
                    if "LOCK_ON" in out:
                        self._ops_tguard_locked = True
                    elif "LOCK_OFF" in out:
                        self._ops_tguard_locked = False
                    if hasattr(self, "btn_tguard_lock"):
                        self.btn_tguard_lock.configure(
                            text="Unlock 1.25 GHz Safe Lock" if self._ops_tguard_locked else "Toggle 1.25 GHz Safe Lock"
                        )
                self._set_dbg_summary(msg)
                self._record_event("sys", f"[OPS] 1.25 GHz Safe Lock rc={rc} ({out.strip()[:40]})")
                self._refresh_ops_deck_async()
            self.root.after(0, _done)

        threading.Thread(target=_worker, daemon=True, name="ops-tg-lock").start()

    @staticmethod
    def _format_bridge_status(raw: str) -> str:
        txt = (raw or "").strip()
        if not txt or txt == "OFFLINE":
            return "OFC-Net :4256/status: standby (browser closed)"
        try:
            obj = json.loads(txt)
            if isinstance(obj, dict):
                if obj.get("app") == "OFC-Net" or "multiProcess" in obj or "tabs" in obj:
                    e10s = "ON" if obj.get("multiProcess") else "OFF"
                    tabs = obj.get("tabs")
                    ntabs = len(tabs) if isinstance(tabs, list) else 0
                    sh = obj.get("shield") if isinstance(obj.get("shield"), dict) else {}
                    al = sh.get("allowed", 0)
                    bl = sh.get("blocked", 0)
                    return f"OFC-Net :4256: UP | e10s={e10s} | tabs={ntabs} | shield={al}/{bl}"
                st = str(obj.get("status") or "unknown")
                title = str(obj.get("title") or "").strip()
                vpid = obj.get("vidplay_pid")
                parts = [f"ofc_yt_bridge :4255: {st}"]
                if title:
                    parts.append(f"title={title[:36]}")
                if vpid:
                    parts.append(f"vidplay_pid={vpid}")
                if obj.get("last_error"):
                    parts.append(f"err={str(obj['last_error'])[:32]}")
                return " | ".join(parts)
        except Exception:
            pass
        return f"OFC-Net :4256/status: {' '.join(txt.split())[:95]}"

    @staticmethod
    def _parse_tguard_state(tg_raw: str) -> Tuple[bool, str, str]:
        """Return (locked, mode_str, summary_line) from target probe __TG__ block."""
        lines = [l.strip() for l in (tg_raw or "").splitlines() if l.strip()]
        if not lines:
            return False, "unknown", "Thermal Guard: no log data"
        locked = ("LOCK=1" in lines[0])
        panics = "?"
        log_start = 1
        if len(lines) > 1 and lines[1].startswith("PANICS="):
            panics = lines[1].split("=", 1)[1].strip() or "0"
            log_start = 2
        ev_lines = lines[log_start:]
        state_ev = ""
        for ln in reversed(ev_lines):
            if any(tok in ln for tok in ("CPU high", "CPU PANIC", "CPU cooled", "LOCK 1.25GHz", "STARTUP restore")):
                state_ev = ln
                break
        last_ev = state_ev or (ev_lines[-1] if ev_lines else "running")
        if locked:
            mode_s = "LOCK 1.25 GHz"
        elif any(tok in state_ev for tok in ("CPU high", "CPU PANIC", "LOCK 1.25GHz")):
            mode_s = "1.25 GHz hold"
        else:
            mode_s = "2.50 GHz DPS"
        return locked, mode_s, f"Mode: {mode_s}  |  Panics: {panics}  |  Last: {last_ev[:92]}"

    @staticmethod
    def _probe_local_netboot_detail(hb_path: Optional[Path] = None) -> Tuple[Optional[bool], str, int, int]:
        p = hb_path if hb_path is not None else (Path(__file__).resolve().parent / "netboot_heartbeat.json")
        if not p.is_file():
            return None, "", 0, 0
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            age = time.time() - float(data.get("hb_ts") or 0.0)
            if 0.0 <= age < 30.0:
                reqs = int(data.get("bootp_requests") or 0)
                tftp = int(data.get("tftp_transfers") or 0)
                return True, f"req={reqs}", tftp, reqs
            return False, "stale", 0, 0
        except Exception:
            return None, "", 0, 0

    @classmethod
    def _probe_local_netboot(cls, hb_path: Optional[Path] = None) -> Tuple[Optional[bool], str]:
        ok, det, _tftp, _reqs = cls._probe_local_netboot_detail(hb_path)
        return ok, det

    def _set_svc_pill(
        self,
        key: str,
        label: str,
        ok: Optional[bool],
        detail: str = "",
        standby: bool = False,
    ) -> None:
        pill = self.svc_pills.get(key) if hasattr(self, "svc_pills") else None
        if pill is None:
            return
        if standby:
            state_txt = "STANDBY"
            fg_c = "#66fcf1"
            bg_c = "#162a3a"
        else:
            state_txt = "UP" if ok is True else ("DOWN" if ok is False else "--")
            fg_c = "#39ff14" if ok is True else ("#ff6b6b" if ok is False else "#94a3b8")
            bg_c = "#113322" if ok is True else ("#3d1e28" if ok is False else "#1b263b")
        suffix = f" ({detail})" if detail else ""
        pill.configure(text=f"● {label}: {state_txt}{suffix}", fg=fg_c, bg=bg_c)

    def _refresh_ops_deck_async(self) -> None:
        if not self.enable_ssh_exec or self._ops_probe_busy:
            return
        self._ops_probe_busy = True
        self._ops_last_probe_mono = time.monotonic()

        def _tcp_up(host: str, port: int, timeout: float = 0.6) -> bool:
            try:
                with socket.create_connection((host, port), timeout=timeout):
                    return True
            except OSError:
                return False

        def _worker() -> None:
            ssh_up: Optional[bool] = None
            tls_up: Optional[bool] = None
            netboot_up: Optional[bool] = None
            netboot_det = ""
            netboot_tftp = 0
            netboot_reqs = 0
            ofclink_up = False
            comp_up: Optional[bool] = None
            comp_det = ""
            browser_line = "OFC-Net: not running"
            bridge_line = "OFC-Net :4256/status: standby (browser closed)"
            tguard_line = "Thermal Guard: SSH unreachable"
            locked = self._ops_tguard_locked
            try:
                hud_paused = self._is_hud_paused()
                if hud_paused:
                    ssh_up = None
                    tguard_line = "Thermal Guard: SSH probes paused (hud_pause.lock)"
                else:
                    # Reuse _udp_worker_loop's polite, backed-off banner probe instead of raw TCP open/close on :22
                    ssh_up = bool(self.transport_mode == "osx_ssh")
                tls_up = _tcp_up(self.host, 8443, 0.5) or _tcp_up("127.0.0.1", 8443, 0.4)
                netboot_up, netboot_det, netboot_tftp, netboot_reqs = self._probe_local_netboot_detail()
                ofclink_up = (self.transport_mode == "udp" and self.online) or self._ofc_live_badge
                comp_direct_ok = self._poll_companion_heartbeat_once()

                if ssh_up and not hud_paused:
                    try:
                        mc_ip = "192.168.10.100" if str(self.host).startswith("192.168.10.") else CTRL_HOST
                        probe = (
                            "echo __BR__; ps auxww | grep '/Applications/OFC-Net.app/Contents/MacOS/ofc-net' | grep -v grep | head -n 1; "
                            "echo __TOP__; BPID=$(ps auxww | grep '/Applications/OFC-Net.app/Contents/MacOS/ofc-net' | grep -v grep | awk '{print $2}' | head -n 1); "
                            "[ -n \"$BPID\" ] && /usr/bin/top -l 1 -pid $BPID -stats pid,cpu,rsize,ports,threads | tail -n 1; "
                            "echo __YD__; curl -s -m 2 http://127.0.0.1:4256/status || curl -s -m 2 http://127.0.0.1:4255/status || echo OFFLINE; "
                            f"echo __CP__; curl -s -m 1 'http://127.0.0.1:4250/heartbeat?mc_host={mc_ip}&mc_ver={APP_VERSION}' || echo OFFLINE; "
                            "echo __TG__; [ -f /etc/ofc_lock_125ghz -o -f /tmp/ofc_lock_125ghz ] && echo LOCK=1 || echo LOCK=0; "
                            "PCNT=$(grep -c 'CPU PANIC' /var/log/ofc_thermal_guard.log 2>/dev/null); echo \"PANICS=${PCNT:-0}\"; "
                            "tail -n 40 /var/log/ofc_thermal_guard.log 2>/dev/null"
                        )
                        rc, out = self._ssh_exec_quick(probe, timeout=8.0)
                        if rc == 0 and out:
                            sections = re.split(r"__(BR|TOP|YD|CP|TG)__", out)
                            sec_map = {}
                            for i in range(1, len(sections) - 1, 2):
                                sec_map[sections[i]] = sections[i + 1].strip()
                            top_ln = sec_map.get("TOP", "").strip()
                            if top_ln:
                                browser_line = f"OFC-Net (pid cpu rss ports th): {top_ln}"
                            elif sec_map.get("BR", "").strip():
                                browser_line = f"OFC-Net running: {sec_map['BR'].splitlines()[0][:80]}"
                            bridge_line = self._format_bridge_status(sec_map.get("YD", "OFFLINE"))
                            if not comp_direct_ok:
                                cp_raw = sec_map.get("CP", "OFFLINE").strip()
                                if cp_raw and cp_raw != "OFFLINE":
                                    try:
                                        cp_obj = json.loads(cp_raw)
                                        if isinstance(cp_obj, dict) and cp_obj.get("app") == "OFC-Companion":
                                            self._record_companion_state(cp_obj, source="ssh_hb", rtt_ms=-1)
                                    except Exception:
                                        pass
                            locked, _mode_s, tguard_line = self._parse_tguard_state(sec_map.get("TG", ""))
                        else:
                            tguard_line = f"Thermal Guard: SSH probe rc={rc}"
                    except Exception as exc_ssh:
                        tguard_line = f"Thermal Guard: probe error ({exc_ssh})"
                        _log_file_msg(f"ops-deck SSH probe error: {exc_ssh}")
                comp_sum = self._companion_summary()
                comp_up = bool(comp_sum["connected"])
                if comp_up:
                    cver = str(comp_sum.get("version") or "")
                    bver = str(comp_sum.get("ofc_bios_version") or "").replace("OFC-BIOS ", "")
                    mode = str(comp_sum.get("link_mode") or "")
                    parts_c = [x for x in (f"v{cver}" if cver else "", bver, mode) if x]
                    comp_det = " · ".join(parts_c)
            except Exception as exc:
                _log_file_msg(f"ops-deck worker error: {exc}")
            finally:
                ofc_standby = bool((not ofclink_up) and ssh_up)

                def _apply() -> None:
                    self._ops_ofclink_up = bool(ofclink_up)
                    self._ops_netboot_up = bool(netboot_up)
                    self._ops_tls_up = bool(tls_up)
                    self._ops_tguard_locked = locked
                    if hasattr(self, "btn_tguard_lock"):
                        self.btn_tguard_lock.configure(
                            text="Unlock 1.25 GHz Safe Lock" if locked else "Toggle 1.25 GHz Safe Lock"
                        )
                    self.ofcnet_status_var.set(browser_line)
                    self.bridge_status_var.set(bridge_line)
                    self.tguard_status_var.set(tguard_line)
                    self._set_svc_pill("ssh", "SSH :22", ssh_up)
                    self._set_svc_pill(
                        "ofclink",
                        "OFC-Link :4242",
                        ofclink_up,
                        detail="in OS X" if ofc_standby else "",
                        standby=ofc_standby,
                    )
                    self._set_svc_pill(
                        "telnet",
                        "Telnet :23",
                        bool(self._telnet_attached),
                        detail="attached" if self._telnet_attached else "on-demand",
                        standby=not self._telnet_attached,
                    )
                    self._set_svc_pill("companion", "Companion :4250", comp_up, comp_det)
                    if netboot_up is True and netboot_tftp == 0:
                        self._set_svc_pill(
                            "netboot",
                            "Host NetBoot :67/:69",
                            True,
                            detail=f"listening · req={netboot_reqs}",
                            standby=True,
                        )
                    elif netboot_up is True:
                        self._set_svc_pill(
                            "netboot",
                            "Host NetBoot :67/:69",
                            True,
                            detail=f"served={netboot_tftp} · req={netboot_reqs}",
                            standby=False,
                        )
                    else:
                        self._set_svc_pill("netboot", "Host NetBoot :67/:69", netboot_up, netboot_det)
                    self._set_svc_pill("tls_proxy", "TLS 1.3 Proxy :8443", tls_up)

                try:
                    self.root.after(0, _apply)
                except Exception:
                    pass
                self._ops_probe_busy = False

        threading.Thread(target=_worker, daemon=True, name="ops-deck-probe").start()

    def _on_volume_change(self, val_str: str) -> None:
        try:
            pct = max(0, min(100, int(float(val_str))))
        except ValueError:
            return
        self.volume_lbl_var.set(f"Vol: {pct:3d}%")
        if self.deck.using_pcm_fallback:
            # Debounce PCM WAV rewrite during slider drag
            self.deck.volume_pct = pct
            if self._vol_debounce_after is not None:
                try:
                    self.root.after_cancel(self._vol_debounce_after)
                except Exception:
                    pass
            self._vol_debounce_after = self.root.after(120, lambda p=pct: self.deck.set_volume(p, replay_if_fallback=True))
        else:
            self.deck.set_volume(pct, replay_if_fallback=False)

    def _animate_demoscene_banner(self) -> None:
        if not self.running:
            return
        try:
            c = self.banner_canvas
            w = max(c.winfo_width(), 680)
            h = 58
            c.delete("all")
            self.anim_phase += 0.16
            msg = self._scroller_message()
            self.scroll_px = (self.scroll_px + 2.8) % max(len(msg) * 8, 8)

            for y_line, col in [(6, "#141e30"), (28, "#1b2845"), (52, "#102542")]:
                c.create_line(0, y_line, w, y_line, fill=col)

            # 22-Bar Spectrum Visualizer scaled by live volume level!
            spec_w = 220
            bars = 22
            bw = 8
            vol_gain = max(0.05, self.deck.volume_pct / 100.0)
            for bi in range(bars):
                if self.deck.muted or self.deck.volume_pct == 0:
                    amp = 0.09 + 0.04 * math.sin(self.anim_phase * 0.6 + bi * 0.4)
                else:
                    raw_amp = (
                        0.42
                        + 0.30 * math.sin(self.anim_phase * 1.9 + bi * 0.55)
                        + 0.22 * math.cos(self.anim_phase * 3.1 - bi * 0.9)
                    )
                    amp = max(0.08, min(0.96, abs(raw_amp) * (0.35 + 0.65 * vol_gain)))
                bh = int(amp * (h - 10))
                bx = 8 + bi * (bw + 2)
                bcol = "#ff2a85" if amp > 0.76 else ("#66fcf1" if amp > 0.45 else "#39ff14")
                c.create_rectangle(bx, h - 4 - bh, bx + bw, h - 4, fill=bcol, outline="")

            char_idx = int(self.scroll_px // 8)
            sub_x = int(self.scroll_px % 8)
            vis_chars = max(20, (w - spec_w - 20) // 8 + 4)
            doubled = msg + msg
            slice_txt = doubled[char_idx % len(msg) : (char_idx % len(msg)) + vis_chars]
            y_wave = 18 + int(3.0 * math.sin(self.anim_phase * 0.8))
            c.create_text(
                spec_w + 18 - sub_x,
                y_wave,
                text=slice_txt,
                anchor="w",
                fill="#66fcf1",
                font=("Consolas", 10, "bold"),
            )
            mode_upper = self.transport_mode.upper().replace("_", " ")
            disp_state = (
                "PASSIVE MIRROR" if self.transport_mode == "flight_recorder"
                else ("SSH :22" if self.transport_mode == "osx_ssh"
                      else ("TELNET :23" if self.transport_mode == "telnet"
                            else ("HEADLESS" if (self.online and self.target_profile.get("headless"))
                                  else ("LOCAL LCD" if self.online else "WAITING"))))
            )
            self.deck.tick_advance()
            cur_mvt = self.deck.movement_label()
            if hasattr(self, "mvt_var") and self.mvt_var.get() != cur_mvt:
                self.mvt_var.set(cur_mvt)
            # Periodic lightweight Ops Deck refresh (every 15s when live SSH exec is enabled)
            if self.enable_ssh_exec and (not self._ops_probe_busy):
                now_m = time.monotonic()
                if (now_m - self._ops_last_probe_mono) >= (1.5 if self._ops_last_probe_mono == 0.0 else 15.0):
                    self._refresh_ops_deck_async()
            active_port = self.ssh_port if self.transport_mode == "osx_ssh" else (23 if self.transport_mode == "telnet" else self.port)
            c.create_text(
                spec_w + 18,
                42,
                text=f"AUDIO: {'MUTED' if self.deck.muted else f'ON {self.deck.volume_pct}%'} [{cur_mvt}]  |  {mode_upper} @ {self.host}:{active_port}  |  {disp_state}",
                anchor="w",
                fill="#ffd166" if not self.deck.muted else "#8d99ae",
                font=("Consolas", 8, "bold"),
            )
        except Exception:
            pass
        self._anim_after = self.root.after(45, self._animate_demoscene_banner)

    # ------------------------------------------------------------------
    # Community Endpoints & Builder Module Registry Panel
    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_ofc_config_path(filename: str, repo_root: Path = ROOT_DIR) -> Optional[Path]:
        parent_root = Path(__file__).resolve().parent.parent
        for base in (repo_root, parent_root):
            for sub in ("config", "sdk"):
                cand = base / sub / filename
                if cand.is_file():
                    return cand
        return None

    @staticmethod
    def load_community_endpoints(repo_root: Path = ROOT_DIR) -> Dict[str, Any]:
        cfg_path = OFCMissionControlWindow._resolve_ofc_config_path("community_endpoints.json", repo_root)
        data: Dict[str, Any] = {}
        if cfg_path is not None:
            try:
                loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except Exception:
                data = {}
        defaults = {
            "github": {
                "url": "https://github.com/Jeff-Dauber/Open-Firmware-Crawler",
                "status": "live",
                "label": "GitHub Repository & SDK",
            },
            "landing_page": {
                "url": "https://jeff-dauber.github.io/Open-Firmware-Crawler/",
                "status": "live",
                "label": "Interactive Landing Page & BIOS Explorer",
            },
            "community_dmg": {
                "url": "https://archive.org/details/ofc-ml-ppc-10.8.5-ofc-2-rc-1",
                "status": "live",
                "label": "10.8.5 OFC (v2 RC1) DMG (Internet Archive)",
            },
            "patreon": {
                "url": "https://www.patreon.com/c/OpenFirmwareCrawler",
                "status": "live",
                "label": "Support Open Firmware Crawler on Patreon",
            },
        }
        for key, def_val in defaults.items():
            if not isinstance(data.get(key), dict):
                data[key] = dict(def_val)
            else:
                data[key].setdefault("url", def_val["url"])
                data[key].setdefault("status", def_val["status"])
                data[key].setdefault("label", def_val["label"])
        return data

    @staticmethod
    def load_mission_control_modules(repo_root: Path = ROOT_DIR) -> List[Dict[str, Any]]:
        cfg_path = OFCMissionControlWindow._resolve_ofc_config_path("mission_control_modules.json", repo_root)
        if cfg_path is None:
            return []
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            mods = data.get("modules", []) if isinstance(data, dict) else []
            return [m for m in mods if isinstance(m, dict)]
        except Exception:
            return []

    def close_community_modules_window(self) -> None:
        win = self.community_win
        self.community_win = None
        if win is not None:
            try:
                if win.winfo_exists():
                    win.destroy()
            except Exception:
                pass

    def open_community_modules_window(self, repo_root: Path = ROOT_DIR) -> tk.Toplevel:
        if self.community_win is not None and self.community_win.winfo_exists():
            self.community_win.deiconify()
            self.community_win.lift()
            self.community_win.focus_force()
            return self.community_win

        endpoints = self.load_community_endpoints(repo_root)
        modules = self.load_mission_control_modules(repo_root)
        pkg_repo = endpoints.get("package_repo") or {}
        bundle_ver = "2.4.0"
        schema_ver = 1
        try:
            mod_cfg_path = self._resolve_ofc_config_path("mission_control_modules.json", repo_root)
            raw_mod_cfg = json.loads(mod_cfg_path.read_text(encoding="utf-8")) if mod_cfg_path else {}
            if isinstance(raw_mod_cfg, dict):
                bundle_ver = str(raw_mod_cfg.get("bundle_version") or bundle_ver)
                schema_ver = int(raw_mod_cfg.get("schema_version") or schema_ver)
        except Exception:
            pass

        win = tk.Toplevel(self.root)
        win.title(f"OFC Mission Control — Scripts & Builder Modules (Bundle v{bundle_ver})")
        win.geometry("940x680")
        win.minsize(680, 480)
        win.configure(bg="#0b1120")
        win.protocol("WM_DELETE_WINDOW", self.close_community_modules_window)

        # Header + distribution model banner
        hdr = tk.Frame(win, bg="#111a2e", bd=1, relief=tk.GROOVE, padx=10, pady=6)
        hdr.pack(fill=tk.X, padx=10, pady=(10, 6))
        tk.Label(
            hdr,
            text=f"OFC Scripts & Builder Modules — Bundle v{bundle_ver} (schema v{schema_ver}, {len(modules)} categories)",
            bg="#111a2e", fg="#66fcf1", font=("Consolas", 10, "bold"), anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            hdr,
            text=(
                f"Mode: {pkg_repo.get('mode', 'local_bundle_until_live')}  |  "
                f"Package Repo: {pkg_repo.get('status', 'stub').upper()} ({pkg_repo.get('manifest_url', 'unconfigured')})\n"
                "Click any category to expand its scripts. Select individual scripts or click 'Select All' per category. "
                "Re-aim endpoints before launch (see docs/165_MC_Package_Hosting_and_ReAim_Requirements.md)."
            ),
            bg="#111a2e", fg="#fbbf24", font=("Consolas", 8), anchor="w", justify=tk.LEFT,
        ).pack(fill=tk.X, pady=(2, 0))

        # Scrollable Categories Container
        mods_outer = tk.LabelFrame(
            win,
            text=f" Script Categories ({len(modules)}) — Click header to expand/collapse ",
            bg="#0b1120", fg="#66fcf1", font=("Consolas", 9, "bold"), padx=6, pady=4,
        )
        mods_outer.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))

        canvas = tk.Canvas(mods_outer, bg="#0b1120", highlightthickness=0)
        vsb = tk.Scrollbar(mods_outer, orient=tk.VERTICAL, command=canvas.yview)
        inner = tk.Frame(canvas, bg="#0b1120")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(canvas_win, width=e.width))
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # Output log pane for script runs / inspections
        out_box = tk.LabelFrame(
            win,
            text=" Script Runner Output ",
            bg="#0b1120", fg="#98f5e1", font=("Consolas", 9, "bold"), padx=6, pady=4,
        )
        out_box.pack(fill=tk.X, padx=10, pady=(0, 6))
        out_text = scrolledtext.ScrolledText(
            out_box, height=7, bg="#05070c", fg="#cbd5e1", font=("Consolas", 8), wrap=tk.WORD,
        )
        out_text.pack(fill=tk.X)

        def _append_out(msg: str) -> None:
            def _do() -> None:
                if out_text.winfo_exists():
                    out_text.insert(tk.END, msg + "\n")
                    out_text.see(tk.END)
            try:
                win.after(0, _do)
            except Exception:
                pass

        # State tracking for selections & expandable frames
        script_vars: Dict[str, tk.BooleanVar] = {}
        cat_script_vars: Dict[str, List[tk.BooleanVar]] = {}
        dry_run_var = tk.BooleanVar(value=True)
        run_btn_var = tk.StringVar(value="Run Selected (0)")

        def _refresh_count() -> None:
            n = sum(1 for v in script_vars.values() if v.get())
            run_btn_var.set(f"Run Selected ({n})")

        def _set_cat(mod_id: str, val: bool) -> None:
            for v in cat_script_vars.get(mod_id, []):
                v.set(val)
            _refresh_count()

        def _inspect_one(rel: str) -> None:
            fpath = repo_root / rel
            if not fpath.is_file():
                _append_out(f"[STUB/MISSING] {rel} — requires live package repo ({pkg_repo.get('manifest_url', 'placeholder')})")
                return
            sz = fpath.stat().st_size
            _append_out(f"[LOCAL] {rel} ({sz:,} B) — ready")

        for m in modules:
            mod_id = str(m.get("id", m.get("name", "?")))
            raw_items = m.get("items") or []
            if isinstance(raw_items, list) and raw_items:
                items = [it for it in raw_items if isinstance(it, dict) and it.get("path")]
            else:
                items = [{"path": str(s), "title": Path(str(s)).name, "version": "v2.0", "summary": "", "role": "primary"} for s in (m.get("scripts") or [])]
            scripts = [str(it["path"]) for it in items]
            present = sum(1 for rel in scripts if (repo_root / rel).is_file())
            card = tk.Frame(inner, bg="#111a2e", bd=1, relief=tk.GROOVE, padx=6, pady=4)
            card.pack(fill=tk.X, pady=3)

            hdr_row = tk.Frame(card, bg="#111a2e")
            hdr_row.pack(fill=tk.X)
            expanded_state = {"open": False}
            body_frame = tk.Frame(card, bg="#0d1526", padx=12, pady=4)
            toggle_btn_txt = tk.StringVar(
                value=f"▸ {m.get('name', mod_id)}  [{present}/{len(scripts)} local scripts]"
            )

            def _make_toggle(bf: tk.Frame, st: Dict[str, bool], tv: tk.StringVar, title_s: str, cnt_s: str):
                def _toggle() -> None:
                    st["open"] = not st["open"]
                    if st["open"]:
                        bf.pack(fill=tk.X, pady=(4, 0))
                        tv.set(f"▾ {title_s}  {cnt_s}")
                    else:
                        bf.pack_forget()
                        tv.set(f"▸ {title_s}  {cnt_s}")
                return _toggle

            tk.Button(
                hdr_row,
                textvariable=toggle_btn_txt,
                command=_make_toggle(body_frame, expanded_state, toggle_btn_txt, str(m.get("name", mod_id)), f"[{present}/{len(scripts)} local scripts]"),
                bg="#111a2e", fg="#e2e8f0", activebackground="#1b2b48", activeforeground="#66fcf1",
                font=("Consolas", 9, "bold"), bd=0, anchor="w", cursor="hand2",
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

            tk.Button(
                hdr_row, text="Select All", command=lambda mid=mod_id: _set_cat(mid, True),
                bg="#1b4332", fg="#98f5e1", font=("Consolas", 8, "bold"), padx=6, pady=1, cursor="hand2",
            ).pack(side=tk.RIGHT, padx=(3, 0))
            tk.Button(
                hdr_row, text="Clear", command=lambda mid=mod_id: _set_cat(mid, False),
                bg="#263238", fg="#cbd5e1", font=("Consolas", 8), padx=6, pady=1, cursor="hand2",
            ).pack(side=tk.RIGHT)

            tk.Label(
                card, text=str(m.get("description", "")),
                bg="#111a2e", fg="#94a3b8", font=("Consolas", 8),
                anchor="w", wraplength=860, justify=tk.LEFT,
            ).pack(fill=tk.X)

            c_vars: List[tk.BooleanVar] = []
            primary_items = [it for it in items if str(it.get("role", "primary")) != "advanced"]
            adv_items = [it for it in items if str(it.get("role", "primary")) == "advanced"]

            def _render_item_row(parent: tk.Frame, it: Dict[str, Any]) -> None:
                rel = str(it["path"])
                title = str(it.get("title") or Path(rel).name)
                ver = str(it.get("version") or "v2.0")
                summary = str(it.get("summary") or "").strip()
                role = str(it.get("role") or "primary")
                exists = (repo_root / rel).is_file()
                bv = tk.BooleanVar(value=False)
                bv.trace_add("write", lambda *_a: _refresh_count())
                script_vars[rel] = bv
                c_vars.append(bv)
                disp_txt = f"{title} [{ver}]" + (f" — {summary}" if summary else "")
                srow = tk.Frame(parent, bg="#0d1526")
                srow.pack(fill=tk.X, pady=2)
                left_col = tk.Frame(srow, bg="#0d1526")
                left_col.pack(side=tk.LEFT, fill=tk.X, expand=True)
                tk.Checkbutton(
                    left_col, text=disp_txt, variable=bv,
                    bg="#0d1526", fg="#e2e8f0" if exists else "#fbbf24",
                    selectcolor="#05070c", activebackground="#0d1526", activeforeground="#66fcf1",
                    font=("Consolas", 8), anchor="w", justify=tk.LEFT, wraplength=660,
                ).pack(fill=tk.X, anchor="w")
                tk.Label(
                    left_col, text=f"    {rel}", bg="#0d1526", fg="#64748b",
                    font=("Consolas", 7), anchor="w",
                ).pack(fill=tk.X, anchor="w")
                tk.Label(
                    srow, text="LOCAL" if exists else "STUB",
                    bg="#12303c" if exists else "#4a2511",
                    fg="#66fcf1" if exists else "#fbbf24",
                    font=("Consolas", 7, "bold"), padx=5, pady=1,
                ).pack(side=tk.RIGHT, padx=(4, 0))
                tk.Label(
                    srow, text="ADV" if role == "advanced" else "PRI",
                    bg="#2b213a" if role == "advanced" else "#1b3a2f",
                    fg="#d8b4fe" if role == "advanced" else "#6ee7b7",
                    font=("Consolas", 7, "bold"), padx=5, pady=1,
                ).pack(side=tk.RIGHT, padx=(4, 0))
                tk.Button(
                    srow, text="Inspect", command=lambda r=rel: _inspect_one(r),
                    bg="#1e293b", fg="#cbd5e1", font=("Consolas", 7), padx=5, pady=0, cursor="hand2",
                ).pack(side=tk.RIGHT)

            for it in primary_items:
                _render_item_row(body_frame, it)
            if adv_items:
                adv_state = {"open": False}
                adv_frame = tk.Frame(body_frame, bg="#0d1526", padx=8, pady=2)
                adv_var = tk.StringVar(value=f"▸ Show {len(adv_items)} advanced/helper script(s)")

                def _make_adv_toggle(af: tk.Frame, st: Dict[str, bool], av: tk.StringVar, n: int):
                    def _t() -> None:
                        st["open"] = not st["open"]
                        if st["open"]:
                            af.pack(fill=tk.X, pady=(2, 0))
                            av.set(f"▾ Hide {n} advanced/helper script(s)")
                        else:
                            af.pack_forget()
                            av.set(f"▸ Show {n} advanced/helper script(s)")
                    return _t

                tk.Button(
                    body_frame, textvariable=adv_var,
                    command=_make_adv_toggle(adv_frame, adv_state, adv_var, len(adv_items)),
                    bg="#162033", fg="#d8b4fe", font=("Consolas", 7, "bold"),
                    anchor="w", bd=0, padx=6, pady=2, cursor="hand2",
                ).pack(fill=tk.X, pady=(3, 1))
                for it in adv_items:
                    _render_item_row(adv_frame, it)
            cat_script_vars[mod_id] = c_vars

        def _run_selected() -> None:
            chosen = [rel for rel, bv in script_vars.items() if bv.get()]
            if not chosen:
                _append_out("[!] No scripts selected. Expand a category and check scripts (or click 'Select All').")
                return
            dry = dry_run_var.get()
            _append_out(f"=== Running {len(chosen)} selected script(s) [{'DRY-RUN / --help' if dry else 'EXECUTE'}] ===")

            def _worker() -> None:
                for rel in chosen:
                    fpath = repo_root / rel
                    if not fpath.is_file():
                        _append_out(f"[SKIP STUB] {rel} — missing locally; live package repo not configured yet.")
                        continue
                    try:
                        if dry:
                            if fpath.suffix == ".py":
                                proc = subprocess.run(
                                    [sys.executable, "-m", "py_compile", str(fpath)],
                                    capture_output=True, text=True, timeout=15, creationflags=CREATE_NO_WINDOW,
                                )
                                st_s = "OK (py_compile)" if proc.returncode == 0 else f"ERR rc={proc.returncode}"
                                _append_out(f"[DRY-RUN] {rel} -> {st_s}")
                                if proc.stderr.strip():
                                    _append_out("  " + proc.stderr.strip()[:240])
                            else:
                                _append_out(f"[DRY-RUN] {rel} -> shell script verified ({fpath.stat().st_size:,} B)")
                        else:
                            if fpath.suffix == ".py":
                                proc = subprocess.run(
                                    [sys.executable, str(fpath), "--help"],
                                    capture_output=True, text=True, timeout=20, creationflags=CREATE_NO_WINDOW,
                                )
                                snippet = (proc.stdout or proc.stderr).strip().splitlines()[:3]
                                _append_out(f"[RUN --help] {rel} -> rc={proc.returncode}")
                                for ln in snippet:
                                    _append_out("  " + ln[:140])
                            else:
                                _append_out(f"[SKIP] {rel} — run shell scripts manually in WSL2/bash to protect host.")
                    except Exception as exc:
                        _append_out(f"[ERROR] {rel}: {exc}")
                _append_out("=== Batch complete ===")

            threading.Thread(target=_worker, daemon=True).start()

        # Bottom Action & Endpoints Bar
        act_bar = tk.Frame(win, bg="#0b1120")
        act_bar.pack(fill=tk.X, padx=10, pady=(0, 6))
        tk.Checkbutton(
            act_bar, text="Dry-Run / Safe Inspect (default ON)", variable=dry_run_var,
            bg="#0b1120", fg="#ffd166", selectcolor="#05070c",
            activebackground="#0b1120", activeforeground="#ffd166",
            font=("Consolas", 8, "bold"),
        ).pack(side=tk.LEFT)
        tk.Button(
            act_bar, textvariable=run_btn_var, command=_run_selected,
            bg="#1b4332", fg="#39ff14", font=("Consolas", 9, "bold"), padx=12, pady=3, cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(6, 0))
        gh = endpoints.get("github") or {}
        gh_url = str(gh.get("url") or "https://github.com/Jeff-Dauber/Open-Firmware-Crawler")
        gh_status = str(gh.get("status") or "live")

        lp = endpoints.get("landing_page") or {}
        lp_url = str(lp.get("url") or "https://jeff-dauber.github.io/Open-Firmware-Crawler/")
        lp_status = str(lp.get("status") or "live")

        dmg = endpoints.get("community_dmg") or {}
        dmg_url = str(dmg.get("url") or "https://archive.org/details/ofc-ml-ppc-10.8.5-ofc-2-rc-1")
        dmg_status = str(dmg.get("status") or "live")

        tk.Button(
            act_bar, text="GitHub & Docs",
            command=lambda u=gh_url: webbrowser.open(u),
            bg="#16243a", fg="#7dd3fc", font=("Consolas", 8, "bold"), padx=8, pady=3, cursor="hand2",
        ).pack(side=tk.RIGHT)

        patreon = endpoints.get("patreon") or {}
        patreon_url = str(patreon.get("url") or "https://www.patreon.com/c/OpenFirmwareCrawler")
        patreon_status = str(patreon.get("status") or "live")

        tk.Button(
            act_bar, text="Patreon (Hardware Lab)",
            command=lambda u=patreon_url: webbrowser.open(u),
            bg="#16243a", fg="#38bdf8", font=("Consolas", 8, "bold"), padx=8, pady=3, cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(0, 6))

        links_box = tk.LabelFrame(
            win,
            text=" Community Support & Project Links ",
            bg="#0b1120", fg="#fbbf24", font=("Consolas", 9, "bold"), padx=8, pady=4,
        )
        links_box.pack(fill=tk.X, padx=10, pady=(0, 8))
        bug = endpoints.get("bug_report") or {}
        rom = endpoints.get("rom_upload") or {}
        for label, val, url in [
            ("GitHub Repo", f"{gh_url} ({gh_status} — click to open)", gh_url),
            ("Web & Docs", f"{lp_url} ({lp_status} — click to open)", lp_url),
            ("RC1 DMG", f"{dmg_url} ({dmg_status} — click to open)", dmg_url),
            ("Patreon", f"{patreon_url} ({patreon_status} — click to open)", patreon_url),
        ]:
            l_lbl = tk.Label(
                links_box, text=f"{label:<11}: {val}",
                bg="#0b1120", fg="#38bdf8", font=("Consolas", 8, "underline"), anchor="w", cursor="hand2",
            )
            l_lbl.bind("<Button-1>", lambda _e, u=url: webbrowser.open(u))
            l_lbl.pack(fill=tk.X, pady=0)
        bug_dir = str(bug.get("fallback_local_dir") or "~/Desktop/OFC_BugReports")
        rom_dir = str(rom.get("fallback_local_dir") or "~/Desktop/OFC_ROM_Staged")
        tk.Label(
            links_box,
            text=f"{'Local Stage':<11}: Bug Reports ({bug_dir}) · ROM Stage ({rom_dir}) · Cloud sync planned for RC2",
            bg="#0b1120", fg="#94a3b8", font=("Consolas", 8), anchor="w",
        ).pack(fill=tk.X, pady=0)

        self.community_win = win
        return win

    # ------------------------------------------------------------------
    # Pop-Out Display Window & Scalable Canvas Renderer
    # ------------------------------------------------------------------
    def open_popout_display(self) -> tk.Toplevel:
        if self.popout_win is not None and self.popout_win.winfo_exists():
            self.popout_win.deiconify()
            self.popout_win.lift()
            self.popout_win.focus_force()
            return self.popout_win

        win = tk.Toplevel(self.root)
        win.title(f"OFC Display — Live Open Firmware Screen / VRAM ({self.target_profile.get('model') or 'Waiting'})")
        win.geometry("1120x720")
        win.minsize(640, 420)
        win.resizable(True, True)
        win.configure(bg="#090d16")
        if ICON_ICO.exists():
            try:
                win.iconbitmap(str(ICON_ICO))
            except Exception:
                pass
        win.protocol("WM_DELETE_WINDOW", self.close_popout_display)

        tb = tk.Frame(win, bg="#101828", padx=8, pady=5)
        tb.pack(fill=tk.X)

        for val, lbl in [
            ("auto", "Auto (stdout + VRAM)"),
            ("stdout", "OF Screen (stdout)"),
            ("vram", "Hardware VRAM Only"),
        ]:
            tk.Radiobutton(
                tb,
                text=lbl,
                value=val,
                variable=self.display_mode_var,
                command=self._on_display_mode_change,
                indicatoron=0,
                bg="#16243a",
                fg="#d8e2dc",
                selectcolor="#1b4332",
                activebackground="#274060",
                activeforeground="#39ff14",
                font=("Consolas", 8, "bold"),
                padx=8,
                pady=2,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 4))

        tk.Checkbutton(
            tb,
            text="Auto-Stream VRAM (4s)",
            variable=self.auto_vram_var,
            bg="#101828",
            fg="#ffd166",
            selectcolor="#090d16",
            font=("Consolas", 8, "bold"),
        ).pack(side=tk.LEFT, padx=8)

        tk.Button(
            tb,
            text="⤡ Dock / Close",
            command=self.close_popout_display,
            bg="#3a2449",
            fg="#e0aaff",
            font=("Consolas", 8, "bold"),
            padx=8,
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(4, 0))

        tk.Button(
            tb,
            text="⟳ Snap VRAM",
            command=lambda: self.cmd_queue.put(("snap_vram", True)),
            bg="#1d3557",
            fg="#a8dadc",
            font=("Consolas", 8, "bold"),
            padx=8,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        self.popout_meta_var = tk.StringVar(value=self.vram_meta_var.get())
        tk.Label(win, textvariable=self.popout_meta_var, bg="#0d1321", fg="#8d99ae", font=("Consolas", 8), anchor="w", padx=8, pady=2).pack(fill=tk.X)

        cv = tk.Canvas(win, bg="#F2F4EE", highlightthickness=0)
        cv.pack(fill=tk.BOTH, expand=True)
        cv.bind("<Configure>", self._on_popout_configure)

        self.popout_win = win
        self.popout_canvas = cv
        self._render_canvas(cv, is_popout=True)
        return win

    def close_popout_display(self) -> None:
        if self._popout_resize_after is not None:
            try:
                self.root.after_cancel(self._popout_resize_after)
            except Exception:
                pass
            self._popout_resize_after = None
        win = self.popout_win
        self.popout_win = None
        self.popout_canvas = None
        self.popout_meta_var = None
        self.photo_popout = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def _on_embed_configure(self, _e: object) -> None:
        if self._embed_resize_after is not None:
            try:
                self.root.after_cancel(self._embed_resize_after)
            except Exception:
                pass
        self._embed_resize_after = self.root.after(80, lambda: self._render_canvas(self.display_canvas, is_popout=False))

    def _on_popout_configure(self, _e: object) -> None:
        if self._popout_resize_after is not None:
            try:
                self.root.after_cancel(self._popout_resize_after)
            except Exception:
                pass
        self._popout_resize_after = self.root.after(
            80, lambda: self._render_canvas(self.popout_canvas, is_popout=True) if self.popout_canvas is not None else None
        )

    def _on_display_mode_change(self) -> None:
        self.of_screen.dirty = True
        self._render_displays(force=True)

    def _effective_display_source(self) -> Tuple[str, str]:
        """Return (`'stdout'` | `'vram'` | `'vram_empty'`, meta_description)."""
        mode = self.display_mode_var.get()
        p = self.target_profile
        fb_info = self.last_fb

        if mode == "stdout":
            return "stdout", "Mode: OF Screen (stdout) | 0 extra UDP pkts"

        if mode == "vram":
            if self.online and p.get("headless"):
                return "vram_empty", "Mode: VRAM Only | Target is HEADLESS (frame-buffer-adr=0)"
            if fb_info is None:
                msg = "Waiting for VRAM snap — click [⟳ Snap VRAM]" if self.online else "Target OFFLINE — no live VRAM frame"
                return "vram_empty", f"Mode: VRAM Only | {msg}"
            fb_b, w, h, _stride, fb_adr, ms, rle_sz, u_ratio = fb_info
            ratio = (w * h) / max(rle_sz, 1)
            return (
                "vram",
                f"Mode: VRAM Only | 0x{fb_adr:08X} {w}×{h}×8bpp | {ms:.0f} ms ({rle_sz/1024:.1f} KB RLE, {ratio:.1f}×, {u_ratio*100:.1f}% uniform)",
            )

        # Auto (stdout + VRAM): use VRAM only when live non-headless & rich graphics (< 95% uniform single color)
        if not self.online:
            return "stdout", "Mode: Auto -> stdout Mirror (0 extra UDP pkts) | VRAM: OFFLINE"
        if p.get("headless"):
            return "stdout", "Mode: Auto -> stdout Mirror | VRAM: HEADLESS (frame-buffer-adr=0)"
        if fb_info is None:
            return "stdout", "Mode: Auto -> stdout Mirror (0 extra UDP pkts) | VRAM: Not snapped yet"
        _fb_b, w, h, _stride, fb_adr, ms, rle_sz, u_ratio = fb_info
        if u_ratio < 0.95:
            ratio = (w * h) / max(rle_sz, 1)
            return (
                "vram",
                f"Mode: Auto -> LIVE VRAM @ 0x{fb_adr:08X} {w}×{h} | {ms:.0f} ms ({rle_sz/1024:.1f} KB RLE, {ratio:.1f}×, {(1-u_ratio)*100:.1f}% active)",
            )
        return (
            "stdout",
            f"Mode: Auto -> stdout Mirror | VRAM mostly blank ({u_ratio*100:.1f}% uniform — switch to VRAM to inspect)",
        )

    def _render_displays(self, force: bool = False) -> None:
        source, meta = self._effective_display_source()
        self.vram_meta_var.set(meta)
        if self.popout_meta_var is not None:
            self.popout_meta_var.set(meta)
        if source == "stdout" and not force and not self.of_screen.dirty:
            return
        self._render_canvas(self.display_canvas, is_popout=False, precomputed=(source, meta))
        if self.popout_canvas is not None and self.popout_win is not None and self.popout_win.winfo_exists():
            self._render_canvas(self.popout_canvas, is_popout=True, precomputed=(source, meta))
        self.of_screen.dirty = False

    def _render_canvas(
        self,
        canvas: Optional[tk.Canvas],
        is_popout: bool = False,
        precomputed: Optional[Tuple[str, str]] = None,
    ) -> None:
        if canvas is None:
            return
        try:
            if not canvas.winfo_exists():
                return
            w = canvas.winfo_width()
            h = canvas.winfo_height()
            if w < 40 or h < 40:
                w = 1100 if is_popout else 640
                h = 660 if is_popout else 440

            source, _meta = precomputed if precomputed is not None else self._effective_display_source()
            canvas.delete("all")

            if source == "vram" and self.last_fb is not None:
                canvas.configure(bg="#05070c")
                fb_b, fw, fh, stride, _fb_adr, _ms, _rle, _ur = self.last_fb
                ppm, ow, oh = fb_8bpp_to_ppm_downsampled(fb_b, fw, fh, stride, max_w=max(64, w - 8), max_h=max(64, h - 8))
                photo = tk.PhotoImage(data=ppm)
                if is_popout:
                    self.photo_popout = photo
                else:
                    self.photo_embed = photo
                canvas.create_image(w // 2, h // 2, image=photo, anchor=tk.CENTER)
                return

            if source == "vram_empty":
                canvas.configure(bg="#0b101b")
                p = self.target_profile
                if self.online and p.get("headless"):
                    msg = (
                        "HEADLESS OPEN FIRMWARE TARGET\n\n"
                        f"Model: {p.get('model') or 'Unknown'} | frame-buffer-adr = 0x0\n"
                        "PCIe MMIO VRAM reads disabled for safety.\n"
                        "Switch to [OF Screen (stdout)] or [Auto] to view live output."
                    )
                elif self.online:
                    msg = (
                        f"Hardware VRAM Ready ({p['width']}×{p['height']}×{p['depth']}bpp)\n\n"
                        "Auto-Stream VRAM is OFF by default for 0 ms console latency.\n"
                        "Click [⟳ Snap VRAM] or check [Auto-Stream VRAM (4s)]."
                    )
                else:
                    msg = f"Target OFFLINE — Waiting for OFC-Link UDP @ {self.host}:{self.port}"
                canvas.create_text(w // 2, h // 2, text=msg, fill="#66fcf1", font=("Consolas", 11 if is_popout else 9, "bold"), justify=tk.CENTER)
                return

            # Render authentic Apple Open Firmware `stdout` Terminal Screen!
            canvas.configure(bg="#F2F4EE")
            hdr_h = max(22, min(30, h // 20))
            canvas.create_rectangle(0, 0, w, hdr_h, fill="#11151C", outline="")

            if self.transport_mode == "flight_recorder":
                rhs = f"FLIGHT RECORDER ({self.last_fr_summary.get('phase', 'active')}) | 0 PKT"
                rhs_col = "#66fcf1"
            elif self.transport_mode == "osx_ssh":
                rhs = f"{_format_osx_label(self.last_osx_info, short=True)} (SSH :{self.ssh_port}) | LIVE"
                rhs_col = "#39ff14"
            elif self.transport_mode == "telnet":
                rhs = f"OF TELNET :23 | ATTACHED"
                rhs_col = "#ffd166"
            elif self.online:
                p = self.target_profile
                mode_tag = "HEADLESS" if p.get("headless") else f"{p.get('width', 0)}x{p.get('height', 0)}"
                rhs = f"{p.get('model', 'OF')} | {mode_tag} | LIVE"
                rhs_col = "#39ff14"
            else:
                rhs = f"OFFLINE @ {self.host}:{self.port}"
                rhs_col = "#ffd166"

            hdr_pt = max(8, min(11, hdr_h // 2 - 2))
            canvas.create_text(10, hdr_h // 2, text="Apple Open Firmware — OFC stdout Mirror", anchor="w", fill="#F2F4EE", font=("Consolas", hdr_pt, "bold"))
            canvas.create_text(w - 10, hdr_h // 2, text=rhs, anchor="e", fill=rhs_col, font=("Consolas", hdr_pt, "bold"))

            pad_x = 10
            pad_y = 8
            avail_w = max(120, w - 2 * pad_x)
            avail_h = max(80, h - hdr_h - 2 * pad_y)
            # Compute crisp monospace font size in pixels (negative size in Tk = exact pixels!)
            px_by_w = avail_w / (self.of_screen.cols * 0.62)
            px_by_h = avail_h / (self.of_screen.rows * 1.24)
            font_px = max(8, min(22, int(min(px_by_w, px_by_h))))
            line_h = max(font_px + 2, int(avail_h / self.of_screen.rows))
            font_spec = ("Consolas", -font_px)

            # Save scaled geometry metrics for selftest inspection
            if is_popout:
                self._popout_last_font_px = font_px
            else:
                self._embed_last_font_px = font_px

            text_lines = self.of_screen.get_text_lines()
            y0 = hdr_h + pad_y
            for ri, ln in enumerate(text_lines):
                if ln:
                    canvas.create_text(pad_x, y0 + ri * line_h, text=ln, anchor="nw", fill="#11151C", font=font_spec)

            # Classic solid block cursor `█`
            char_w = font_px * 0.60
            cur_x = pad_x + self.of_screen.cx * char_w
            cur_y = y0 + self.of_screen.cy * line_h
            canvas.create_rectangle(cur_x, cur_y + 1, cur_x + max(5, char_w), cur_y + font_px + 1, fill="#11151C", outline="")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Console & Command Helpers
    # ------------------------------------------------------------------
    def _on_toggle_console_mirror(self) -> None:
        self.console_expanded = not self.console_expanded
        if self.console_expanded:
            self.telemetry_panel_frame.pack_forget()
            self.console_mirror_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 2))
            self.btn_toggle_console.configure(text="▾ Hide Console Mirror", bg="#1b4332", fg="#98f5e1")
        else:
            self.console_mirror_frame.pack_forget()
            self.telemetry_panel_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 2))
            self.btn_toggle_console.configure(text="▸ Show Console Mirror", bg="#16243a", fg="#7dd3fc")

    def _record_event(self, kind: str, msg: str) -> None:
        ts = dt.datetime.now().strftime("%H:%M:%S")
        clean = msg.strip().replace("\r", "")
        if not clean:
            return
        for ln in clean.splitlines()[:4]:
            self._event_feed.append((ts, kind, ln[:180]))
        if len(self._event_feed) > 250:
            self._event_feed = self._event_feed[-200:]
        self._refresh_event_feed_view()

    def _refresh_event_feed_view(self) -> None:
        if not hasattr(self, "event_feed_text") or not self.event_feed_text.winfo_exists():
            return
        flt = self._event_filter_var.get() if self._event_filter_var else "all"
        self.event_feed_text.configure(state=tk.NORMAL)
        self.event_feed_text.delete("1.0", tk.END)
        for ts, kind, ln in self._event_feed[-120:]:
            if flt != "all" and kind != flt:
                continue
            tag = "alert" if kind == "alert" else ("warn" if "[!]" in ln else kind)
            self.event_feed_text.insert(tk.END, f"[{ts}] [{kind.upper():<9}] {ln}\n", tag)
        self.event_feed_text.see(tk.END)
        self.event_feed_text.configure(state=tk.DISABLED)

    def _on_clear_event_feed(self) -> None:
        self._event_feed.clear()
        self._refresh_event_feed_view()

    def _clear_stale_target_telemetry(self, reason: str, clear_alerts_from_feed: bool = False) -> None:
        """Reset all per-core silicon telemetry, OS summary, and alert banner cleanly on disconnect or model switch."""
        with self._state_lock:
            self.last_osx_info = {}
            self._seen_nonzero_pumps.clear()
            self._seen_nonzero_udp_pumps.clear()
            self._active_alert_levels = {}
            self._last_alert_sig = ""
            self._pump_info_logged_sig = ""
        if clear_alerts_from_feed:
            self._event_feed = [e for e in self._event_feed if e[1] != "alert"]
            self._refresh_event_feed_view()
        default_labels = ("CPU A0", "CPU A1", "CPU B0", "CPU B1")
        for idx, core_key in enumerate(default_labels):
            if idx < len(self.core_row_label_vars):
                self.core_row_label_vars[idx].set(core_key)
            for field in ("temp", "vcore", "curr", "watts", "note"):
                if f"{core_key}:{field}" in self.core_matrix_vars:
                    self.core_matrix_vars[f"{core_key}:{field}"].set("---")
        if hasattr(self, "card_delta_var"):
            self.card_delta_var.set(reason)
        if hasattr(self, "alert_banner_lbl") and hasattr(self, "alert_banner_var"):
            self.alert_banner_lbl.configure(bg="#1b263b", fg="#94a3b8")
            self.alert_banner_var.set(reason)
        if hasattr(self, "svc_summary_var"):
            self.svc_summary_var.set(f"OS: Offline (no SSH :22 session)  |  {reason}")

    def _update_telemetry_dashboard(self, osx_info: Dict[str, Any], os_lbl: str, banner: str) -> None:
        temps = dict(osx_info.get("temps_c") or {})
        vcore = dict(osx_info.get("vcore_v") or {})
        curr = dict(osx_info.get("current_a") or {})
        fans = dict(osx_info.get("fans_rpm") or {})
        targets = dict(osx_info.get("fans_target_rpm") or {})
        hw_model = str(osx_info.get("hw_model") or self.target_profile.get("model") or "")
        hw_ncpu = int(osx_info.get("hw_ncpu") or self.target_profile.get("cpu_count") or 0)
        is_quad_layout = any(k.startswith("CPU B") for k in temps) or any(k.startswith("CPU B") for k in vcore) or hw_ncpu >= 4
        if hw_model and self._last_connected_model and hw_model != self._last_connected_model:
            self._clear_stale_target_telemetry(f"Switched target to {hw_model}", clear_alerts_from_feed=True)
        if hw_model:
            self._last_connected_model = hw_model
        with self._state_lock:
            for nm, rpm in fans.items():
                if "PUMP" in nm.upper() and isinstance(rpm, (int, float)) and rpm > 0:
                    self._seen_nonzero_pumps.add(nm)
            seen_snap = set(self._seen_nonzero_pumps)
        analysis = analyze_thermal_alerts(
            osx_info,
            seen_nonzero_pumps=seen_snap,
            pump_mode=self.pump_mode,
        )
        power_w = analysis["power_w"]
        pump_topo = analysis["pump_topology"]
        unpop_set = set(pump_topo["unpopulated_pumps"])
        fault_set = set(pump_topo["fault_pumps"])
        alerts = analysis["alerts"]

        pump_a = fans.get("CPU A PUMP")
        pump_a_t = targets.get("CPU A PUMP")
        pump_b = fans.get("CPU B PUMP")
        pump_b_t = targets.get("CPU B PUMP")

        def _format_pump_note(label: str, name: str, rpm_val: Any, tgt_val: Any) -> str:
            if name in unpop_set:
                return f"{label}: unpop/0 (1P)"
            if rpm_val is None:
                if pump_topo["expected_pumps"] == 1 and name == "CPU B PUMP":
                    return f"{label}: N/A (1-pump)"
                if pump_topo["expected_pumps"] == 0:
                    return f"{label}: N/A (air)"
                return f"{label}: ---"
            note_s = f"{label}: {rpm_val} RPM"
            if tgt_val:
                note_s += f"/{tgt_val}"
            if name in fault_set:
                note_s += " [0!]"
            return note_s

        slot_keys = ("CPU A0", "CPU A1", "CPU B0", "CPU B1")
        if is_quad_layout:
            for idx, core_key in enumerate(slot_keys):
                if idx < len(self.core_row_label_vars):
                    self.core_row_label_vars[idx].set(core_key)
                t = temps.get(f"{core_key} DIODE TEMP")
                v = vcore.get(f"{core_key} VCORE")
                a = curr.get(f"{core_key} CORE CURRENT")
                w = power_w.get(core_key)
                self.core_matrix_vars[f"{core_key}:temp"].set(f"{t:.1f}°C" if isinstance(t, (int, float)) else "---")
                self.core_matrix_vars[f"{core_key}:vcore"].set(f"{v:.3f}V" if isinstance(v, (int, float)) else "---")
                self.core_matrix_vars[f"{core_key}:curr"].set(f"{a:.1f}A" if isinstance(a, (int, float)) else "---")
                self.core_matrix_vars[f"{core_key}:watts"].set(f"{w:.1f}W" if isinstance(w, (int, float)) else "---")
                if core_key.startswith("CPU A"):
                    note = _format_pump_note("Pump A", "CPU A PUMP", pump_a, pump_a_t)
                else:
                    note = _format_pump_note("Pump B", "CPU B PUMP", pump_b, pump_b_t)
                self.core_matrix_vars[f"{core_key}:note"].set(note)
        else:
            # Unified 1-core / 2-core layout (iMac G5 PowerMac12,1 / 8,1 / 8,2, AGP G5, G4)
            t0 = (
                temps.get("CPU T-Diode")
                or temps.get("CPU A AD7417")
                or temps.get("CPU Temp")
                or next((val for k, val in temps.items() if "CPU" in k.upper()), None)
            )
            v0 = vcore.get("CPU Voltage") or vcore.get("CPU VCORE") or next((val for k, val in vcore.items() if "CPU" in k.upper()), None)
            a0 = curr.get("CPU Current") or curr.get("CPU CORE CURRENT") or next((val for k, val in curr.items() if "CPU" in k.upper()), None)
            w0 = round(v0 * a0, 1) if isinstance(v0, (int, float)) and isinstance(a0, (int, float)) else power_w.get("CPU 0")
            fan_note = "  |  ".join(f"{k}: {int(v)}" for k, v in list(fans.items())[:3]) or "Air-cooled (no pump)"
            if self.core_row_label_vars:
                self.core_row_label_vars[0].set("CPU 0")
            self.core_matrix_vars["CPU A0:temp"].set(f"{t0:.1f}°C" if isinstance(t0, (int, float)) else "---")
            self.core_matrix_vars["CPU A0:vcore"].set(f"{v0:.3f}V" if isinstance(v0, (int, float)) else "---")
            self.core_matrix_vars["CPU A0:curr"].set(f"{a0:.1f}A" if isinstance(a0, (int, float)) else "---")
            self.core_matrix_vars["CPU A0:watts"].set(f"{w0:.1f}W" if isinstance(w0, (int, float)) else "---")
            self.core_matrix_vars["CPU A0:note"].set(fan_note[:42])
            for idx in range(1, 4):
                sk = slot_keys[idx]
                if idx < len(self.core_row_label_vars):
                    self.core_row_label_vars[idx].set("—")
                for field in ("temp", "vcore", "curr", "watts"):
                    self.core_matrix_vars[f"{sk}:{field}"].set("—")
                self.core_matrix_vars[f"{sk}:note"].set(f"1-core {hw_model}" if (idx == 1 and hw_model) else "")

        if is_quad_layout:
            d_ab = analysis["delta_ab_c"]
            d_txt = f"{d_ab:+.1f}°C" if d_ab is not None else "---"
            parts = [f"Card A−B ΔT: {d_txt}", f"LCS: {pump_topo['label']}"]
            if pump_a is not None:
                parts.append(f"CPU A Pump: {pump_a} RPM")
            if pump_b is not None and "CPU B PUMP" not in unpop_set:
                b_txt = f"CPU B Pump: {pump_b} RPM"
                if pump_b_t is not None:
                    b_txt += f" (tgt {pump_b_t})"
                parts.append(b_txt)
            elif "CPU B PUMP" in unpop_set:
                parts.append("CPU B Pump: unpop/0")
            self.card_delta_var.set("  |  ".join(parts))
        else:
            fan_sum = "  |  ".join(f"{k}: {int(v)} RPM" for k, v in list(fans.items())[:4])
            self.card_delta_var.set(
                f"Single-CPU Air-Cooled ({hw_model or 'PPC'})  |  {fan_sum or 'No fan RPM reported'}"
            )

        topo_sig = f"{pump_topo['mode']}:{pump_topo['source']}:{','.join(pump_topo['unpopulated_pumps'])}"
        if topo_sig != self._pump_info_logged_sig:
            self._pump_info_logged_sig = topo_sig
            extra = (
                " (unpopulated/0 RPM while CPU B cool; pass --pump-mode dual to enforce 2-pump alarm)"
                if pump_topo["mode"] == "single_inferred"
                else ""
            )
            self._record_event("sys", f"[PUMP_TOPOLOGY] {pump_topo['label']} [{pump_topo['source']}]{extra}")

        now_m = time.monotonic()
        if alerts:
            has_crit = any(a["level"] == "crit" for a in alerts)
            self.alert_banner_lbl.configure(
                bg="#4a1521" if has_crit else "#3d2f0e",
                fg="#ff8fa3" if has_crit else "#ffd166",
            )
            self.alert_banner_var.set(("CRITICAL: " if has_crit else "ALERT: ") + " | ".join(a["msg"] for a in alerts[:3]))
            self._last_alert_sig = "|".join(f"{a['code']}:{a.get('channel', '')}:{a['level']}" for a in alerts)
            new_active: Dict[str, str] = {}
            for a in alerts:
                akey = f"{a['code']}:{a['channel']}" if a.get("channel") else a["code"]
                lvl = a["level"]
                new_active[akey] = lvl
                prev_lvl = self._active_alert_levels.get(akey)
                escalated = (prev_lvl == "warn" and lvl == "crit")
                last_ts = self._alert_last_logged_ts.get(akey, -1e9)
                if escalated or (prev_lvl is None and (now_m - last_ts) >= self._alert_cooldown_s):
                    self._alert_last_logged_ts[akey] = now_m
                    self._record_event("alert", f"[{a['code']}] {a['msg']}")
            self._active_alert_levels = new_active
        else:
            self.alert_banner_lbl.configure(bg="#113322", fg="#39ff14")
            self.alert_banner_var.set("NOMINAL — All reported CPU temps, Vcore, current & pumps within bounds.")
            self._last_alert_sig = ""
            self._active_alert_levels = {}

        ram_m = osx_info.get("ram_mb")
        up_s = str(osx_info.get("uptime") or "---")[:38]
        self.svc_summary_var.set(
            f"OS: {os_lbl}  |  {up_s}  |  RAM: {f'{ram_m} MB' if ram_m else '---'}  |  "
            f"Sensors: {len(temps)}T/{len(vcore)}V/{len(curr)}I/{len(fans)}F  |  {banner}"
        )

    def _log_term(self, text: str, tag: str = "out", mirror_screen: bool = True) -> None:
        self.term.insert(tk.END, text, tag)
        line_cnt = int(self.term.index("end-1c").split(".")[0])
        if line_cnt > 800:
            self.term.delete("1.0", f"{line_cnt - 600}.0")
        self.term.see(tk.END)
        if mirror_screen:
            self.of_screen.write(text)
        ev_kind = "alert" if tag == "err" else ("cmd" if tag == "cmd" else ("sys" if tag == "sys" else "telemetry"))
        self._record_event(ev_kind, text)

    def _on_clear_screen(self) -> None:
        self.of_screen.clear()
        self._render_displays(force=True)

    def _on_entry_send(self) -> None:
        cmd = self.cmd_entry.get().strip()
        if not cmd:
            return
        self.cmd_history.append(cmd)
        self.hist_idx = len(self.cmd_history)
        self.cmd_entry.delete(0, tk.END)
        self._send_forth(cmd)

    def _on_hist_up(self, _e: object) -> None:
        if self.cmd_history and self.hist_idx > 0:
            self.hist_idx -= 1
            self.cmd_entry.delete(0, tk.END)
            self.cmd_entry.insert(0, self.cmd_history[self.hist_idx])

    def _on_hist_down(self, _e: object) -> None:
        if self.cmd_history and self.hist_idx < len(self.cmd_history) - 1:
            self.hist_idx += 1
            self.cmd_entry.delete(0, tk.END)
            self.cmd_entry.insert(0, self.cmd_history[self.hist_idx])

    def _send_forth(self, cmd: str) -> None:
        if self.transport_mode == "flight_recorder":
            self._log_term(f"[!] Flight Recorder holds hud_pause.lock — command `{cmd}` blocked to prevent UDP conflict.\n", "err")
            return
        if self.transport_mode == "osx_ssh":
            self._log_term(f"[!] Mac OS X is booted (SSH :{self.ssh_port}) — Open Firmware Forth prompt not active.\n", "err")
            return
        self._log_term(f"OFC > {cmd}\n", "cmd", mirror_screen=False)
        self.of_screen.write(f"0 > {cmd}\n")
        self._render_displays()
        if self._telnet_attached:
            self._telnet_cmd_queue.put(cmd)
        else:
            self.cmd_queue.put(("forth", cmd))

    # ------------------------------------------------------------------
    # Control HTTP Server (127.0.0.1:4249) & Multi-Transport Helpers
    # ------------------------------------------------------------------
    def _is_hud_paused(self) -> bool:
        try:
            if not self.pause_lock_path.exists():
                return False
            age = time.time() - self.pause_lock_path.stat().st_mtime
            return 0.0 <= age < 35.0
        except OSError:
            return False

    def switch_target(self, target_id: str) -> bool:
        """Switch active target cleanly, detaching Telnet and clearing stale telemetry."""
        reg_t = (self.targets_registry.get("targets") or {}) if isinstance(self.targets_registry, dict) else {}
        info = reg_t.get(target_id)
        if not isinstance(info, dict):
            return False
        if self._telnet_attached:
            self._detach_telnet()
        with self._state_lock:
            self.target_id = str(target_id)
            self.host = str(info.get("ip") or self.host)
            self.port = int(info.get("udp_port") or self.port)
            self.ssh_port = int(info.get("ssh_port") or self.ssh_port)
            self._last_good_ssh_user = str(info.get("ssh_user") or self._last_good_ssh_user or "admin")
            self.online = False
            self.transport_mode = "offline"
            self.last_osx_info = {}
            self.last_ssh_banner = ""
            self.target_profile = {}
            self._seen_hw_model = ""
        lbl = next((k for k, v in getattr(self, "_target_choices", {}).items() if v == target_id), None)
        if lbl and hasattr(self, "target_var"):
            self.target_var.set(lbl)
        self._clear_stale_target_telemetry(f"Switched to {target_id} ({self.host}:{self.port}) — awaiting link", clear_alerts_from_feed=True)
        try:
            self.root.title(self._window_title())
        except Exception:
            pass
        if hasattr(self, "banner_var"):
            self.banner_var.set(self._banner_text())
        self._record_event("sys", f"Switched target -> {target_id} ({info.get('model', '')} @ {self.host}:{self.port})")
        return True

    def _build_status_payload(self) -> Dict[str, Any]:
        with self._state_lock:
            temps_c: Dict[str, float] = {}
            fans_out: Dict[str, Any] = {}
            last_ofhb = None
            os_ver = ""
            os_bld = ""
            if self.transport_mode == "flight_recorder" and self.last_fr_summary:
                temps_c = extract_fr_temps_c(self.last_fr_summary)
                ls_fans = (self.last_fr_summary.get("last_slow") or {}).get("fans") or {}
                fans_out = {k: v.get("rpm") for k, v in ls_fans.items() if isinstance(v, dict) and v.get("rpm")}
                last_ofhb = self.last_fr_summary.get("last_ofhb")
            elif self.transport_mode == "osx_ssh" and self.last_osx_info:
                temps_c = dict(self.last_osx_info.get("temps_c") or {})
                fans_out = dict(self.last_osx_info.get("fans_rpm") or {})
                os_ver = str(self.last_osx_info.get("os_version") or "")
                os_bld = str(self.last_osx_info.get("os_build") or "")
            osx_d = self.last_osx_info if (self.transport_mode == "osx_ssh" and self.last_osx_info) else {}
            seen_snap = set(self._seen_nonzero_pumps)
            thermal_meta = (
                analyze_thermal_alerts(osx_d, seen_nonzero_pumps=seen_snap, pump_mode=self.pump_mode)
                if osx_d
                else {
                    "cpu_a_max_c": None,
                    "cpu_b_max_c": None,
                    "delta_ab_c": None,
                    "power_w": {},
                    "pump_topology": None,
                    "alerts": [],
                }
            )
            return {
                "app": "ofc_mission_control",
                "version": APP_VERSION,
                "pid": os.getpid(),
                "ctrl_port": self.ctrl_port,
                "mode": self.transport_mode,
                "online": self.online or self.transport_mode in ("flight_recorder", "osx_ssh", "telnet"),
                "hud_paused": self._is_hud_paused(),
                "worker_hb_ts": self.worker_hb_ts,
                "ui_hb_ts": self.ui_hb_ts,
                "host": self.host,
                "port": self.port,
                "ssh_port": self.ssh_port,
                "target_id": self.target_id,
                "available_targets": sorted(list(((self.targets_registry.get("targets") or {}) if isinstance(self.targets_registry, dict) else {}).keys())),
                "ssh_banner": self.last_ssh_banner,
                "os_version": os_ver,
                "os_build": os_bld,
                "telnet_attached": self._telnet_attached,
                "auto_telnet_probes": self.auto_telnet_probes,
                "target_model": self.target_profile.get("model") or (self.last_osx_info.get("hw_model", "") if self.transport_mode == "osx_ssh" else ""),
                "ram_mb": int((self.last_osx_info.get("ram_mb") if self.transport_mode == "osx_ssh" else self.target_profile.get("ram_mb")) or 0),
                "poll_count": self.poll_count,
                "poll_ok_count": self.poll_ok_count,
                "focus_count": self.focus_count,
                "muted": self.deck.muted,
                "volume_pct": self.deck.volume_pct,
                "temps_c": temps_c,
                "vcore_v": dict(osx_d.get("vcore_v") or {}),
                "current_a": dict(osx_d.get("current_a") or {}),
                "fans_rpm": fans_out,
                "fans_target_rpm": dict(osx_d.get("fans_target_rpm") or {}),
                "pump_topology": thermal_meta["pump_topology"],
                "thermal_alerts": thermal_meta["alerts"],
                "console_mirror_expanded": self.console_expanded,
                "display_mirror_expanded": self.display_mirror_expanded,
                "last_ofhb": last_ofhb,
                "console_tail": [ln for ln in self.of_screen.get_text_lines() if ln][-60:],
                "last_telnet_output": self._last_telnet_output[-4096:],
                "companion": self._companion_summary(),
                "updated_ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            }

    def _record_companion_state(self, payload: Dict[str, Any], source: str, rtt_ms: int = -1) -> None:
        now = time.time()
        with self._state_lock:
            self.companion_state = dict(payload)
            self.companion_state["_source"] = source
            if source == "companion_push":
                self.companion_last_rx_ts = now
            else:
                self.companion_last_poll_ts = now
            if rtt_ms >= 0:
                self.companion_rtt_ms = rtt_ms
            already = self._companion_logged_up
            self._companion_logged_up = True
        if not already:
            _log_file_msg(
                f"OFC-Companion LINK UP via {source}: ver={payload.get('version')} "
                f"bios={payload.get('ofc_bios_version')} mode={payload.get('mc_link_mode')}"
            )

    def _companion_summary(self) -> Dict[str, Any]:
        now = time.time()
        with self._state_lock:
            st = dict(self.companion_state)
            last_any = max(self.companion_last_rx_ts, self.companion_last_poll_ts)
            age_s = round(now - last_any, 1) if last_any > 0 else None
            connected = bool(last_any > 0 and (now - last_any) <= 20.0)
            rx_fresh = bool(self.companion_last_rx_ts > 0 and (now - self.companion_last_rx_ts) <= 20.0)
            poll_fresh = bool(self.companion_last_poll_ts > 0 and (now - self.companion_last_poll_ts) <= 20.0)
            mode = "2-way" if (rx_fresh and poll_fresh) else ("push" if rx_fresh else ("poll" if poll_fresh else "offline"))
            rtt = self.companion_rtt_ms
        return {
            "connected": connected,
            "age_s": age_s,
            "link_mode": mode,
            "rtt_ms": rtt,
            "version": st.get("version", ""),
            "model": st.get("model", ""),
            "ofc_bios_version": st.get("ofc_bios_version", ""),
            "ofc_bios_installed": bool(st.get("ofc_bios_installed", False)),
            "thermal_guard_running": bool(st.get("thermal_guard_running", False)),
            "mc_link_mode_reported": st.get("mc_link_mode", ""),
        }

    def _on_companion_heartbeat(self, body: Dict[str, Any], client_ip: str) -> Dict[str, Any]:
        if isinstance(body, dict) and body.get("app") == "OFC-Companion":
            self._record_companion_state(body, source="companion_push")
        ofc_up = bool(getattr(self, "_ops_ofclink_up", False)) or (getattr(self, "transport_mode", "") == "udp_of")
        return {
            "ok": True,
            "app": "ofc_mission_control",
            "version": APP_VERSION,
            "hb_ack": True,
            "client_ip": client_ip,
            "ofc_link_port": 4242,
            "ofc_link_state": "of_live" if ofc_up else "osx_standby",
            "netboot_up": bool(getattr(self, "_ops_netboot_up", False)),
            "tls_proxy_up": bool(getattr(self, "_ops_tls_up", False)),
            "server_ts": time.time(),
        }

    def _poll_companion_heartbeat_once(self) -> bool:
        if self.ctrl_port is None or self.ctrl_port != CTRL_PORT:
            return False
        mc_ip = "192.168.10.100" if str(self.host).startswith("192.168.10.") else CTRL_HOST
        url = f"http://{self.host}:4250/heartbeat?mc_host={mc_ip}&mc_ver={APP_VERSION}"
        t0 = time.monotonic()
        data = _http_json(url, method="GET", timeout=0.8)
        rtt = int((time.monotonic() - t0) * 1000)
        if isinstance(data, dict) and data.get("app") == "OFC-Companion":
            self._record_companion_state(data, source="mc_poll", rtt_ms=rtt)
            return True
        return False

    def _publish_status_json(self, force: bool = False) -> None:
        if not self.write_status_file:
            return
        now = time.monotonic()
        if not force and (now - self._status_last_write) < 1.5:
            return
        self._status_last_write = now
        write_status_json(self._build_status_payload())

    def _start_control_server(self, port: int) -> None:
        bind_host = "0.0.0.0" if port == CTRL_PORT else CTRL_HOST
        try:
            srv = ControlHTTPServer(
                (bind_host, port),
                get_status=self._build_status_payload,
                on_focus=lambda: self.ui_queue.put(("focus_window", None)),
                on_shutdown=lambda: self.ui_queue.put(("shutdown", None)),
                on_eval=lambda c: self.ui_queue.put(("remote_eval", c)),
                on_telnet=lambda want: self.ui_queue.put(("telnet_ctl", want)),
                on_target=lambda tid: self.ui_queue.put(("target_switch", tid)),
                on_companion_hb=self._on_companion_heartbeat,
            )
            self._ctrl_server = srv
            self.ctrl_port = int(srv.server_address[1])
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            _log_file_msg(f"Control HTTP server listening on http://{bind_host}:{self.ctrl_port}/status (LAN: /companion/*)")
        except Exception as exc:
            _log_file_msg(f"WARN: Control HTTP server failed on {bind_host}:{port}: {exc}")

    def _stop_control_server(self) -> None:
        srv = self._ctrl_server
        self._ctrl_server = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass

    def _focus_window(self) -> None:
        self.focus_count += 1
        try:
            self.root.deiconify()
            self.root.state("normal")
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(150, lambda: self.root.attributes("-topmost", False) if self.running else None)
            self.root.focus_force()
        except Exception:
            pass

    def _probe_ssh_banner(self) -> Optional[str]:
        """Passive banner probe on `self.ssh_port` (default 22). NEVER connects to port 23!"""
        assert self.ssh_port != 23, "Refusing to auto-probe Telnet port 23"
        try:
            with socket.create_connection((self.host, self.ssh_port), timeout=1.5) as sock:
                try:
                    sock.settimeout(1.5)
                    raw = sock.recv(128)
                    try:
                        # Polite client banner helps OpenSSH 5.2 reap pre-auth child immediately
                        sock.sendall(b"SSH-2.0-OFC_MC\r\n")
                    except OSError:
                        pass
                    banner = raw.decode("latin1", errors="replace").splitlines()[0].strip() if raw else ""
                    if banner.startswith("SSH-"):
                        return banner
                finally:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
        except Exception:
            return None
        return None

    def _poll_osx_ssh_telemetry(self) -> Dict[str, Any]:
        """Fetch lightweight OS X telemetry over SSH with BatchMode + legacy RSA/SHA1 flags and admin->root fallback."""
        if not self.enable_ssh_exec:
            return {"key_found": False, "error": "ssh exec disabled"}
        ssh_exe = shutil.which("ssh")
        key_path = find_ssh_key_path()
        if not ssh_exe or key_path is None:
            return {"key_found": False, "error": "No SSH key found (banner-only mode)"}
        env_user = os.environ.get("OFC_SSH_USER", "").strip()
        if env_user:
            candidates = [env_user]
        else:
            candidates = []
            for cand in (self._last_good_ssh_user, "root", "admin"):
                if cand and cand not in candidates:
                    candidates.append(cand)
        null_hosts = "NUL" if sys.platform == "win32" else "/dev/null"
        remote_cmd = (
            "sw_vers 2>/dev/null; uptime; sysctl hw.model hw.ncpu hw.cpufrequency hw.busfrequency hw.memsize 2>/dev/null; "
            "ioreg -r -p IODeviceTree -n PowerPC,970@0 -lw0 2>/dev/null | grep cpu-version | head -n 1; "
            "echo __OFC_NVRAM__; nvram boot-device 2>/dev/null; nvram use-nvramrc? 2>/dev/null; "
            "echo __OFC_IOREG__; ioreg -lw0 -r -c IOHWSensor; ioreg -lw0 -r -c IOHWControl"
        )
        last_err = ""
        for ssh_user in candidates:
            cmd = [
                ssh_exe,
                "-i", str(key_path),
                "-p", str(self.ssh_port),
                "-o", "BatchMode=yes",
                "-o", "ConnectTimeout=3",
                "-o", "StrictHostKeyChecking=no",
                "-o", f"UserKnownHostsFile={null_hosts}",
                "-o", "LogLevel=ERROR",
                "-o", "HostKeyAlgorithms=+ssh-rsa",
                "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
                "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
                f"{ssh_user}@{self.host}",
                remote_cmd,
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    timeout=6.0,
                    creationflags=CREATE_NO_WINDOW,
                )
                if proc.returncode == 0:
                    self._last_good_ssh_user = ssh_user
                    out_txt = proc.stdout.decode("latin1", errors="replace")
                    parsed = parse_osx_ioreg_telemetry(out_txt)
                    parsed["key_found"] = True
                    parsed["ok"] = True
                    parsed["ssh_user"] = ssh_user
                    return parsed
                err_txt = proc.stderr.decode("latin1", errors="replace").strip()
                last_err = err_txt[:120] or f"{ssh_user}@ ssh rc={proc.returncode}"
            except Exception as exc:
                last_err = str(exc)[:120]
        return {"key_found": True, "ok": False, "error": last_err or "ssh failed"}

    def _on_toggle_telnet(self) -> None:
        if self._telnet_attached:
            self._detach_telnet()
            return
        if self.pause_lock_path.exists():
            try:
                if (time.time() - self.pause_lock_path.stat().st_mtime) < 35.0:
                    self._log_term("[!] Cannot attach Telnet :23 while Flight Recorder / Ripper holds hud_pause.lock.\n", "err")
                    return
            except OSError:
                pass
        self._telnet_stop_ev.clear()
        while not self._telnet_cmd_queue.empty():
            try:
                self._telnet_cmd_queue.get_nowait()
            except queue.Empty:
                break
        self._telnet_attached = True
        self.btn_telnet.configure(text="Detach Telnet :23", bg="#590d22", fg="#ffccd5")
        self._telnet_thread = threading.Thread(target=self._telnet_worker_loop, daemon=True)
        self._telnet_thread.start()
        self.ui_queue.put(("telnet_state", (True, f"Connecting on-demand Telnet to {self.host}:23...")))

    def _detach_telnet(self) -> None:
        self._telnet_stop_ev.set()
        self._telnet_attached = False
        try:
            self.btn_telnet.configure(text="Attach Telnet :23", bg="#263238", fg="#ffd166")
        except Exception:
            pass
        self.ui_queue.put(("telnet_state", (False, "Detached Telnet :23 (auto-probe stays disabled)")))

    def _telnet_worker_loop(self) -> None:
        async def _run() -> None:
            client = legacy_telnet.OFTelnetClient(self.host, 23)
            try:
                await client.connect(timeout=5.0, wait_seconds=10.0)
                self.ui_queue.put(("telnet_state", (True, f"CONNECTED to OF Telnet {self.host}:23 (depth={client.last_stack_depth})")))
                self.ui_queue.put(("log", (f"[+] On-demand Telnet :23 attached @ {self.host}:23 (single-client session).\n", "sys")))
                try:
                    id_out = await client.cmd(
                        'device-end hex : _ti " /" find-package if " model" rot get-package-property 0= if " M=" type type cr then then " PVR=" type pvr@ u. cr ; _ti',
                        timeout=6.0,
                    )
                    if id_out:
                        self._last_telnet_output = id_out
                        self.ui_queue.put(("log", (id_out + ("" if id_out.endswith("\n") else "\n"), "out")))
                        kv = _parse_kv_lines(id_out.replace("\x00", ""))
                        if kv.get("M"):
                            self.target_profile["model"] = kv["M"]
                            self.ui_queue.put(("status", f"Target : {kv['M']} (Telnet :23)"))
                except Exception:
                    pass
                while self.running and not self._telnet_stop_ev.is_set():
                    try:
                        cmd = self._telnet_cmd_queue.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(0.08)
                        continue
                    t0 = time.monotonic()
                    out = await client.cmd(cmd, timeout=15.0)
                    dt_ms = (time.monotonic() - t0) * 1000.0
                    self._last_telnet_output = out or ""
                    if out:
                        self.ui_queue.put(("log", (out + ("" if out.endswith("\n") else "\n"), "out")))
                    self.ui_queue.put(("status", f"[Telnet :23] `{cmd}` completed in {dt_ms:.0f} ms"))
            except Exception as exc:
                err_s = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                self.ui_queue.put(("log", (f"[!] Telnet :23 session ended: {err_s}\n", "err")))
            finally:
                try:
                    await client.close()
                except Exception:
                    pass
                self._telnet_attached = False
                self.ui_queue.put(("telnet_state", (False, "Telnet :23 closed (never auto-probed)")))

        asyncio.run(_run())

    def _build_osx_safe_reboot_cmd(self, key_path: pathlib.Path) -> List[str]:
        script = ROOT_DIR / "tools" / "ofc_safe_reboot.py"
        return [
            sys.executable,
            str(script),
            "--host", f"root@{self.host}",
            "--ssh-key", str(key_path),
            "--max-temp-c", "62.0",
            "--timeout-s", "75",
            "--execute",
        ]

    def _run_osx_safe_reboot(self, runner: Optional[Callable[..., Any]] = None) -> None:
        key_path = find_ssh_key_path()
        if key_path is None:
            self._reboot_in_progress = False
            msg = "[!] Safe Reboot aborted: no SSH key found for root@" + self.host
            self._log_term(msg + "\n", "err")
            self._set_dbg_summary(msg)
            self._record_event("sys", msg)
            return
        cmd = self._build_osx_safe_reboot_cmd(key_path)
        self._log_term(f"[*] OS X Safe Reboot started -> cooling CPU <= 62.0C @ 1.25 GHz before restart ({self.host})...\n", "sys")
        self._set_dbg_summary(f"[*] Safe Reboot active on {self.host}: cooling <= 62.0C & scrubbing NVRAM...")
        self._record_event("sys", f"[REBOOT] Started thermal-safe OS X reboot on {self.host}")

        def _worker() -> None:
            run_fn = runner or subprocess.run
            try:
                proc = run_fn(
                    cmd,
                    cwd=str(ROOT_DIR),
                    capture_output=True,
                    text=True,
                    timeout=110,
                    creationflags=CREATE_NO_WINDOW,
                )
                out_s = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                rc = int(getattr(proc, "returncode", -1))
                tail = "\n".join(ln for ln in out_s.splitlines() if ln.strip())[-600:]
                tag = "sys" if rc == 0 else "err"
                hdr = f"[+] Safe Reboot dispatched (rc={rc})" if rc == 0 else f"[!] Safe Reboot aborted (rc={rc})"
                self.root.after(0, lambda: self._log_term(f"{hdr}\n{tail}\n", tag))
                self.root.after(0, lambda: self._set_dbg_summary(f"{hdr}\n{tail[:450]}"))
                self.root.after(0, lambda: self._record_event("sys", f"[REBOOT] {hdr}"))
            except Exception as exc:
                self.root.after(0, lambda e=exc: self._log_term(f"[!] Safe Reboot error: {e}\n", "err"))
                self.root.after(0, lambda e=exc: self._set_dbg_summary(f"[!] Safe Reboot error: {e}"))
            finally:
                self._reboot_in_progress = False

        threading.Thread(target=_worker, daemon=True, name="osx-safe-reboot").start()

    def _on_reboot_click(self) -> None:
        if self._reboot_in_progress:
            self._log_term("[*] Safe Reboot already in progress — waiting for cooldown/reboot.\n", "sys")
            return
        if self.transport_mode == "osx_ssh":
            self._reboot_in_progress = True
            self._run_osx_safe_reboot()
            return
        if self.transport_mode == "telnet":
            self._log_term("[*] Sending `reset-all` over Telnet :23 and detaching...\n", "sys")
            self._telnet_cmd_queue.put("reset-all")
            self.root.after(400, self._detach_telnet)
            return
        if self.transport_mode == "udp" or self.online:
            self._log_term("[*] Triggering unattended `reset-all` reboot over UDP -> waiting for autonomous reconnect...\n", "sys")
            self.cmd_queue.put(("reboot", None))
            return
        self._log_term(f"[!] Target OFFLINE ({self.host}) — cannot reboot until UDP :4242, SSH :22, or Telnet :23 connects.\n", "err")

    # ------------------------------------------------------------------
    # Dynamic Hardware Discovery & Safe Stack-Neutral Forth Helpers
    # ------------------------------------------------------------------
    def _ensure_smu_and_helpers(self, cli: ofc_link.OFCLinkClient, current_here: int = 0) -> Optional[int]:
        """Install `_smi`, `_fspd`, `_sad`, `_otlm2` (`OTL2`, 80B w/ fans 0..7), `_lcd`, and `_ufb` once per boot."""
        if self._tb_addr is not None and (current_here == 0 or current_here >= self._helpers_here):
            ec, res = cli.eval_forth("hex _otlm2", silent=True)
            if ec == 0:
                toks = [t for t in res.strip().split() if HEX_TOK_RE.match(t)]
                if toks:
                    self._tb_addr = int(toks[-1], 16)
                    return self._tb_addr
            self._tb_addr = None

        # Check/open `_smi` safely (ALWAYS `device-end` first so `value` never compiles `(v-val)`!)
        _, chk_s = cli.eval_forth('device-end hex : _oqs2 " _smi" $find if drop 1 else 2drop 0 then ; _oqs2 u.', silent=True)
        if "1" not in chk_s.split():
            cli.eval_forth(
                'device-end hex : _osmuo " /smu@0,0" open-dev dup 0= if drop " /smu" open-dev then ; '
                '_osmuo value _smi '
                ': _fspd1 " getfanspeedbyid" _smi $call-method if ffff and else drop 0 then ; '
                ': _fspd _smi if [\'] _fspd1 catch if drop 0 then else drop 0 then ; '
                ': _sad1 " smu-read-ad" _smi $call-method if ffff and else drop 0 then ; '
                ': _sad _smi if [\'] _sad1 catch if drop 0 then else drop 0 then ;',
                silent=True,
            )

        # Install 80-byte OTL2 telemetry word (start with active_fans only so unpopulated IDs never timeout!)
        fan_polls = " ".join(
            f"{fid:x} _fspd _tb2 {0x24 + idx * 4:x} + !"
            for idx, (fid, _lbl) in enumerate((self.target_profile.get("fan_channels") or [])[:8])
        )
        otlm2_def = (
            f"device-end hex : _otlm2 {OTLM2_MAGIC:x} _tb2 ! get-msecs _tb2 4 + ! pvr@ _tb2 8 + ! msr@ _tb2 c + ! "
            "hid0@ nip _tb2 10 + ! hid1@ nip _tb2 14 + ! hid4@ nip _tb2 18 + ! sdr1@ _tb2 1c + ! dec@ _tb2 20 + ! "
            f"_tb2 24 + 2c erase {fan_polls} _tb2 u. ;"
        )
        _, chk_t = cli.eval_forth('device-end hex : _oqt2 " _otlm2" $find if drop 1 else 2drop 0 then ; _oqt2 u.', silent=True)
        if "1" not in chk_t.split():
            cli.eval_forth("device-end hex 60 alloc-mem value _tb2", silent=True)
            cli.eval_forth(otlm2_def, silent=True)
        else:
            # Verify stack neutrality of existing `_otlm2`
            _, d0_s = cli.eval_forth("device-end hex depth u.", silent=True)
            ec_t, res_t = cli.eval_forth("device-end hex _otlm2 depth u.", silent=True)
            d0 = _parse_hex_int(d0_s.strip().split()[-1], 0) if d0_s.strip() else 0
            parts_t = res_t.strip().split()
            d1 = _parse_hex_int(parts_t[-1], d0) if ec_t == 0 and parts_t else d0
            if d1 != d0:
                if d1 > d0:
                    cli.eval_forth(f"device-end hex {d1 - d0:x} 0 ?do drop loop", silent=True)
                cli.eval_forth(otlm2_def, silent=True)

        # Install `_lcd` and `_ufb` once per boot (clean newline banner, zero background spam!)
        _, chk_u = cli.eval_forth('device-end hex : _oqu2 " _ufb" $find if drop 1 else 2drop 0 then ; _oqu2 u.', silent=True)
        if "1" not in chk_u.split():
            cli.eval_forth(
                'device-end : _lcd stdout @ ?dup if " write" rot $call-method drop else 2drop then ;',
                silent=True,
            )
            cli.eval_forth(
                f'device-end stdout @ if cr " === OFC MISSION CONTROL {APP_VERSION} :: LIVE UDP :{self.port} CONNECTED ===" type cr then',
                silent=False,
            )
            cli.eval_forth(
                "device-end hex 8000 alloc-mem value _urb 0 value _url "
                ": _ur+ _url 7ff0 < if _urb _url + ! _url 4 + to _url else drop then ; "
                ": _ufb 0 to _url over l@ 1 rot 1 ?do 2 pick i 4 * + l@ 2 pick = over ffff < and "
                "if 1+ else swap >r ffff and 10 lshift _ur+ r> _ur+ dup i 4 * + l@ 1 then loop "
                "swap >r ffff and 10 lshift _ur+ r> _ur+ drop _urb u. _url u. ;",
                silent=True,
            )

        h_after, _ = cli.ping()
        self._helpers_here = h_after
        _, res = cli.eval_forth("hex _otlm2", silent=True)
        toks = [t for t in res.strip().split() if HEX_TOK_RE.match(t)]
        self._tb_addr = int(toks[-1], 16) if toks else None
        return self._tb_addr

    def _discover_target_profile(self, cli: ofc_link.OFCLinkClient, pvr_hint: int = 0) -> Dict[str, Any]:
        """Run compact, stack-neutral IEEE 1275 queries to build truthful live target profile."""
        prof = self._empty_profile()

        # 1. Root model, bus clock, #address-cells, #size-cells (compiled word = IEEE 1275 safe)
        ec, txt = cli.eval_forth(
            'device-end hex : _od1 " /" find-package if >r '
            '" model" r@ get-package-property 0= if " M=" type type then cr '
            '" clock-frequency" r@ get-package-property 0= if 4 = if " B=" type l@ u. else drop then then cr '
            '" #address-cells" r@ get-package-property 0= if 4 = if " AC=" type l@ u. else drop then then cr '
            '" #size-cells" r> get-package-property 0= if 4 = if " SC=" type l@ u. else drop then then then ; _od1',
            silent=True,
        )
        if ec == 0:
            kv = _parse_kv_lines(txt)
            prof["model"] = kv.get("M", "")
            prof["bus_hz"] = _parse_hex_int(kv.get("B", ""), 0)
            ac = _parse_hex_int(kv.get("AC", ""), 2)
            sc = _parse_hex_int(kv.get("SC", ""), 1)
            prof["addr_cells"] = ac if ac in (1, 2, 3) else 2
            prof["size_cells"] = sc if sc in (1, 2) else 1

        # 2. BootROM & OpenPROM version
        ec, txt = cli.eval_forth(
            'device-end hex : _od2 " /rom/boot-rom" find-package if " model" rot get-package-property 0= if " RM=" type type then then cr '
            '" /openprom" find-package if >r '
            '" model" r@ get-package-property 0= if " OP=" type type then cr '
            '" BootROM-version" r> get-package-property 0= if " BV=" type type then then ; _od2',
            silent=True,
        )
        if ec == 0:
            kv = _parse_kv_lines(txt)
            prof["rom_model"] = kv.get("RM", "")
            prof["of_ver"] = kv.get("OP", "")
            prof["bootrom_ver"] = kv.get("BV", "")

        # 3. CPU count, node name, clock, PVR
        ec, txt = cli.eval_forth(
            'device-end hex : _od3 0 " /cpus" find-package if child begin ?dup while swap 1+ swap peer repeat then " CC=" type u. cr '
            '" /cpus" find-package if child ?dup if >r '
            '" name" r@ get-package-property 0= if " CN=" type type then cr '
            '" clock-frequency" r> get-package-property 0= if 4 = if " CF=" type l@ u. else drop then then then then cr '
            '" PVR=" type pvr@ u. ; _od3',
            silent=True,
        )
        if ec == 0:
            kv = _parse_kv_lines(txt)
            prof["cpu_count"] = _parse_hex_int(kv.get("CC", ""), 0)
            prof["cpu_name"] = kv.get("CN", "")
            prof["cpu_hz"] = _parse_hex_int(kv.get("CF", ""), 0)
            pvr = _parse_hex_int(kv.get("PVR", ""), pvr_hint)
            prof["pvr"] = pvr
        else:
            prof["pvr"] = pvr_hint
        if prof["pvr"]:
            prof["cpu_family"], prof["cpu_dd"] = decode_pvr(prof["pvr"])

        # 4. Physical installed RAM via `/memory` `reg` (counts active vs total DIMM bank pairs)
        ec, txt = cli.eval_forth(
            'device-end hex : _od4 " /memory" find-package if " reg" rot get-package-property 0= if '
            '" MR=" type 2 rshift 0 ?do dup i 4 * + l@ u. loop drop then then ; _od4',
            silent=True,
        )
        if ec == 0:
            kv = _parse_kv_lines(txt)
            mr = kv.get("MR", "")
            cells = [int(t, 16) for t in mr.split() if HEX_TOK_RE.match(t)]
            stride_c = prof["addr_cells"] + prof["size_cells"]
            total_bytes = 0
            active_banks = 0
            total_banks = 0
            if stride_c > 0 and len(cells) >= stride_c:
                for i in range(0, len(cells) - stride_c + 1, stride_c):
                    sz_cells = cells[i + prof["addr_cells"] : i + stride_c]
                    sz = 0
                    for c in sz_cells:
                        sz = (sz << 32) | c
                    total_banks += 1
                    if sz > 0:
                        active_banks += 1
                        total_bytes += sz
            if total_bytes > 0:
                prof["ram_mb"] = total_bytes // (1024 * 1024)
            prof["ram_banks_active"] = active_banks
            prof["ram_banks_total"] = total_banks

        # 5. Display / GPU / Framebuffer (SAFE: never assumes 0x98008000!)
        ec, txt = cli.eval_forth(
            'device-end hex : _od5 " frame-buffer-adr" $find if execute else 2drop 0 then " FB=" type u. cr '
            '" ihandle>phandle" $find if stdout @ ?dup if swap execute else drop 0 then else 2drop 0 then '
            'dup " SP=" type u. cr ?dup if >r '
            '" name" r@ get-package-property 0= if " GN=" type type then cr '
            '" width" r@ get-package-property 0= if 4 = if " GW=" type l@ u. else drop then then cr '
            '" height" r@ get-package-property 0= if 4 = if " GH=" type l@ u. else drop then then cr '
            '" depth" r@ get-package-property 0= if 4 = if " GD=" type l@ u. else drop then then cr '
            '" linebytes" r> get-package-property 0= if 4 = if " GL=" type l@ u. else drop then then then ; _od5',
            silent=True,
        )
        if ec == 0:
            kv = _parse_kv_lines(txt)
            fb_adr = _parse_hex_int(kv.get("FB", ""), 0)
            stdout_ph = _parse_hex_int(kv.get("SP", ""), 0)
            gw = _parse_hex_int(kv.get("GW", ""), 0)
            gh = _parse_hex_int(kv.get("GH", ""), 0)
            gd = _parse_hex_int(kv.get("GD", ""), 0)
            gl = _parse_hex_int(kv.get("GL", ""), gw)
            prof["fb_adr"] = fb_adr
            prof["stdout_ph"] = stdout_ph
            prof["gpu_name"] = kv.get("GN", "")
            prof["width"] = gw
            prof["height"] = gh
            prof["depth"] = gd
            prof["linebytes"] = gl if gl >= gw else gw
            prof["headless"] = (fb_adr < 0x80000000 or stdout_ph == 0 or gw <= 0 or gh <= 0)
        else:
            prof["headless"] = True

        # 6. Dynamic SMU Fan Channels (0..7) & Optional Child Node Location Names
        fan_names: Dict[int, str] = {}
        ec, txt = cli.eval_forth(
            'device-end hex : _od6 " /smu@0,0/fans" find-package dup 0= if drop " /smu@0,0/rpm-fans" find-package then '
            'if child begin ?dup while >r '
            '" reg" r@ get-package-property 0= if 4 = if " #" type l@ u. " =" type else drop then then '
            '" location" r@ get-package-property 0= if type then cr r> peer repeat then ; _od6',
            silent=True,
        )
        if ec == 0:
            for ln in txt.replace("\r\n", "\n").splitlines():
                m = re.match(r"^\s*#([0-9a-fA-F]+)\s*=\s*(.+?)\s*$", ln.strip("\x00"))
                if m:
                    fan_names[int(m.group(1), 16)] = m.group(2).strip()

        ec_s, res_s = cli.eval_forth("device-end hex _smi u.", silent=True)
        smu_h = _parse_hex_int(res_s, 0) if ec_s == 0 else 0
        prof["smu_present"] = smu_h != 0
        active_channels: List[Tuple[int, str]] = []
        if smu_h != 0:
            # If child nodes exist, only probe those exact IDs (avoids 1.0s SMU timeouts on unused channels!); otherwise probe 0..3
            candidate_ids = sorted(fan_names.keys())[:8] if fan_names else [0, 1, 2, 3]
            imac_defaults = {0: "ODD Fan", 1: "CPU Fan", 2: "HDD Fan"}
            for fid in candidate_ids:
                ec_f, res_f = cli.eval_forth(f"device-end hex {fid:x} _fspd u.", silent=True)
                if ec_f == 0:
                    rpm = _parse_hex_int(res_f, 0)
                    if 0 < rpm < 15000:
                        if fid in fan_names:
                            lbl = fan_names[fid]
                        elif prof["model"] == "PowerMac12,1" and fid in imac_defaults:
                            lbl = imac_defaults[fid]
                        else:
                            lbl = f"Fan #{fid}"
                        active_channels.append((fid, lbl))
        prof["fan_channels"] = active_channels
        # Recompile `_otlm2` with ONLY the discovered active fan channels (+ ADCs if PowerMac12,1)!
        if active_channels:
            fan_polls = " ".join(
                f"{fid:x} _fspd _tb2 {0x24 + idx * 4:x} + !"
                for idx, (fid, _lbl) in enumerate(active_channels[:8])
            )
            adc_polls = "8 _sad _tb2 44 + ! 9 _sad _tb2 48 + ! a _sad _tb2 4c + !" if prof["model"] == "PowerMac12,1" else ""
            cli.eval_forth(
                f"device-end hex : _otlm2 {OTLM2_MAGIC:x} _tb2 ! get-msecs _tb2 4 + ! pvr@ _tb2 8 + ! msr@ _tb2 c + ! "
                "hid0@ nip _tb2 10 + ! hid1@ nip _tb2 14 + ! hid4@ nip _tb2 18 + ! sdr1@ _tb2 1c + ! dec@ _tb2 20 + ! "
                f"_tb2 24 + 2c erase {fan_polls} {adc_polls} _tb2 u. ;",
                silent=True,
            )
        return prof

    def _pull_fast_rle_vram(self, cli: ofc_link.OFCLinkClient, save_disk: bool = False) -> Tuple[bytes, float, int, int, int, int, int]:
        """Safely pull hardware VRAM ONLY when target reports valid mapped 8bpp framebuffer."""
        p = self.target_profile
        fb_adr = int(p.get("fb_adr") or 0)
        width = int(p.get("width") or 0)
        height = int(p.get("height") or 0)
        depth = int(p.get("depth") or 0)
        stride = int(p.get("linebytes") or width)
        if p.get("headless") or fb_adr < 0x80000000 or width <= 0 or height <= 0 or stride < width:
            raise RuntimeError("Target is HEADLESS (frame-buffer-adr=0) — VRAM read skipped safely")
        if depth != 8:
            raise RuntimeError(f"Unsupported framebuffer depth={depth}bpp (RLE reader expects 8bpp)")

        t0 = time.monotonic()
        raw_fb = bytearray()
        total_rle = 0
        chunk_h = max(1, min(175, height))
        for y in range(0, height, chunk_h):
            cur_h = min(chunk_h, height - y)
            adr = (fb_adr + y * stride) & 0xFFFFFFFF
            words = (cur_h * stride) // 4
            ec, res = cli.eval_forth(f"hex {adr:x} {words:x} _ufb", silent=True)
            if ec != 0:
                raise RuntimeError(f"_ufb throw 0x{ec:08X}")
            parts = res.strip().split()
            urb, url = int(parts[-2], 16), int(parts[-1], 16)
            if url > 0x8000:
                raise RuntimeError(f"_ufb overflow ({url} > 32768)")
            total_rle += url
            rle_b = bytearray(url)
            off = 0
            while off < url:
                ch = min(1024, url - off)
                _, _, _, pay = cli.rpc(ofc_link.OP_READ_MEM, arg0=(urb + off) & 0xFFFFFFFF, arg1=ch, retries=4)
                rle_b[off : off + ch] = pay[:ch]
                off += ch
                self.pkt_total += 1
            for q in range(0, len(rle_b) - 7, 8):
                c_hi, px = struct.unpack_from(">II", rle_b, q)
                raw_fb.extend(struct.pack(">I", px) * ((c_hi >> 16) & 0xFFFF))

        fb_bytes = bytes(raw_fb[: stride * height])
        dt_ms = (time.monotonic() - t0) * 1000.0
        if save_disk:
            DEFAULT_SNAP_DIR.mkdir(parents=True, exist_ok=True)
            stamp = dt.datetime.now().strftime("%H%M%S")
            png_p = DEFAULT_SNAP_DIR / f"hud_snap_{stamp}.png"
            bmp_p = DEFAULT_SNAP_DIR / "live_udp_screen.bmp"
            legacy_telnet.write_8bpp_bmp(bmp_p, fb_bytes, width, height, stride)
            ofc_link._write_8bpp_png(png_p, fb_bytes, width, height, stride)
            self.ui_queue.put(("log", (f"[+] Saved full-res {width}×{height} PNG -> {png_p} ({dt_ms:.0f} ms, {total_rle:,} B RLE)\n", "sys")))
        return fb_bytes, dt_ms, total_rle, width, height, stride, fb_adr

    # ------------------------------------------------------------------
    # Background Non-Blocking UDP Telemetry & Optional VRAM Worker
    # ------------------------------------------------------------------
    def _udp_worker_loop(self) -> None:
        cli = ofc_link.OFCLinkClient(self.host, self.port, timeout=0.65)
        last_telem = 0.0
        last_ssh_probe = 0.0
        last_ssh_poll = 0.0
        last_fr_poll = 0.0
        was_online = False
        ssh_banner_cached: Optional[str] = None
        ssh_probe_fail_streak = 0
        ssh_poll_fail_streak = 0

        try:
            while self.running:
                self.worker_hb_ts = time.time()
                try:
                    # 1. Mode 1: Flight Recorder / Ripper Live Mirror (`hud_pause.lock` active & fresh)
                    if self.pause_lock_path.exists():
                        try:
                            lock_age = max(0.0, time.time() - self.pause_lock_path.stat().st_mtime)
                        except OSError:
                            lock_age = 0.0
                        if lock_age > 35.0:
                            try:
                                self.pause_lock_path.unlink()
                            except OSError:
                                pass
                        else:
                            was_online = False
                            self._discovered_session = False
                            self._tb_addr = None
                            ssh_banner_cached = None
                            now_fr = time.monotonic()
                            if now_fr - last_fr_poll >= 0.45:
                                last_fr_poll = now_fr
                                try:
                                    lock_txt = self.pause_lock_path.read_text(encoding="utf-8", errors="replace").strip()
                                except Exception:
                                    lock_txt = "exclusive process"
                                found_fr = find_latest_flight_recorder_summary(self.captures_dir, max_age_s=120.0)
                                if found_fr is not None:
                                    fr_path, fr_sum = found_fr
                                    self.ui_queue.put(("flight_recorder", (str(fr_path), fr_sum, lock_txt)))
                                else:
                                    self.ui_queue.put(("paused", (dt.datetime.now().strftime("%H:%M:%S"), lock_txt)))
                            time.sleep(0.15)
                            continue

                    # 2. Mode 4: On-Demand Vanilla OF Telnet `:23` attached (yield UDP completely)
                    if self._telnet_attached:
                        was_online = False
                        self._discovered_session = False
                        while not self.cmd_queue.empty():
                            k, pl = self.cmd_queue.get_nowait()
                            if k == "forth":
                                self._telnet_cmd_queue.put(str(pl))
                        time.sleep(0.15)
                        continue

                    # 1. Drain interactive user commands first!
                    while not self.cmd_queue.empty():
                        kind, payload = self.cmd_queue.get_nowait()
                        if not was_online and kind in ("forth", "snap_vram", "reboot"):
                            # Fast probe before stalling on offline socket
                            cli.sock.settimeout(0.45)
                            try:
                                cli.rpc(ofc_link.OP_PING, retries=1)
                            except Exception:
                                self.ui_queue.put(("log", (f"[!] Target OFFLINE — skipped `{kind}` while disconnected.\n", "err")))
                                continue
                            finally:
                                cli.sock.settimeout(0.65)
                        if kind == "forth":
                            t0 = time.monotonic()
                            err, out = cli.eval_forth(str(payload))
                            dt_ms = (time.monotonic() - t0) * 1000.0
                            self.pkt_total += 1
                            if out:
                                self.ui_queue.put(("log", (out + ("" if out.endswith("\n") else "\n"), "out")))
                            if err != 0:
                                self.ui_queue.put(("log", (f"[THROW 0x{err:08X} ({dt_ms:.1f} ms)]\n", "err")))
                            else:
                                self.ui_queue.put(("status", f"Executed `{payload}` in {dt_ms:.1f} ms (ok)"))
                            if self.auto_vram_var.get():
                                self.last_vram_ts = 0.0
                        elif kind == "snap_vram":
                            if not was_online:
                                self.ui_queue.put(("log", ("[!] Cannot snap VRAM while target is OFFLINE.\n", "err")))
                            elif self.target_profile.get("headless"):
                                self.ui_queue.put(("log", ("[!] Target is HEADLESS (frame-buffer-adr=0) — VRAM read refused safely.\n", "sys")))
                            else:
                                try:
                                    self._ensure_smu_and_helpers(cli)
                                    fb_b, ms, rle_sz, w, h, stride, fb_adr = self._pull_fast_rle_vram(cli, save_disk=bool(payload))
                                    u_ratio = fb_uniform_ratio(fb_b, w, h, stride)
                                    self.ui_queue.put(("vram", (fb_b, w, h, stride, fb_adr, ms, rle_sz, u_ratio)))
                                    self.last_vram_ts = time.monotonic()
                                except Exception as exc:
                                    self.ui_queue.put(("log", (f"[!] VRAM snap skipped: {exc}\n", "err")))
                        elif kind == "reboot":
                            h2, d2 = cli.reboot_and_wait(wait_timeout=45.0)
                            self._tb_addr = None
                            self._discovered_session = False
                            self._ensure_smu_and_helpers(cli, h2)
                            prof = self._discover_target_profile(cli)
                            self.target_profile = prof
                            self._discovered_session = True
                            self.ui_queue.put(("profile", prof))
                            self.ui_queue.put(("log", (f"[+] TARGET RECONNECTED! {prof.get('model') or 'OF'} HERE=0x{h2:08X}, depth={d2}\n", "sys")))
                            self.last_vram_ts = 0.0

                    now = time.monotonic()
                    # 2. Periodic Silicon & SMU Telemetry (`every 1.2s`, fast 2-try ping -> ~1.0s offline detection!)
                    if now - last_telem >= 1.2:
                        self.poll_count += 1
                        t_ping = time.monotonic()
                        cli.sock.settimeout(0.50)
                        try:
                            rop_p, here_v, depth_v, _ = cli.rpc(ofc_link.OP_PING, retries=2)
                            assert rop_p == ofc_link.OP_PONG
                        finally:
                            cli.sock.settimeout(0.65)
                        rtt_ms = (time.monotonic() - t_ping) * 1000.0
                        self.pkt_total += 1

                        tb_addr = self._ensure_smu_and_helpers(cli, here_v)
                        if tb_addr:
                            _, _, _, raw = cli.rpc(ofc_link.OP_READ_MEM, arg0=tb_addr, arg1=80, retries=3)
                            self.pkt_total += 1
                            if len(raw) >= 80:
                                vals = struct.unpack(">20I", raw[:80])
                                if vals[0] == OTLM2_MAGIC:
                                    msecs_v, pvr_v = vals[1], vals[2]
                                    rebooted_or_new = (
                                        not was_online
                                        or not self._discovered_session
                                        or (self._last_pvr_seen is not None and pvr_v != self._last_pvr_seen)
                                        or (self._last_msecs_seen > 0 and msecs_v < self._last_msecs_seen)
                                    )
                                    if rebooted_or_new:
                                        prof = self._discover_target_profile(cli, pvr_hint=pvr_v)
                                        self.target_profile = prof
                                        self._discovered_session = True
                                        self.ui_queue.put(("profile", prof))
                                        disp_tag = "HEADLESS" if prof.get("headless") else f"{prof.get('gpu_name') or 'FB'} {prof['width']}×{prof['height']}"
                                        bank_s = (
                                            f" ({prof['ram_banks_active']}/{prof['ram_banks_total']} banks)"
                                            if prof.get("ram_banks_total", 0) > 1
                                            else ""
                                        )
                                        self.ui_queue.put((
                                            "log",
                                            (
                                                f"[+] Connected: {prof.get('model') or 'Unknown'} | "
                                                f"{prof.get('cpu_count', 0)}× {prof.get('cpu_family', '?')} {prof.get('cpu_dd', '')} | "
                                                f"{_format_ram_mb(int(prof.get('ram_mb') or 0))} RAM{bank_s} | {disp_tag} | "
                                                f"{len(prof.get('fan_channels') or [])} active fan(s)\n",
                                                "sys",
                                            ),
                                        ))
                                    self._last_pvr_seen = pvr_v
                                    self._last_msecs_seen = msecs_v
                                    was_online = True
                                    self.poll_ok_count += 1
                                    telem_dict = {
                                        "online": True,
                                        "poll_num": self.poll_count,
                                        "poll_ok": self.poll_ok_count,
                                        "ts": dt.datetime.now().strftime("%H:%M:%S"),
                                        "rtt_ms": rtt_ms,
                                        "here": here_v,
                                        "depth": depth_v,
                                        "msecs": vals[1],
                                        "pvr": vals[2],
                                        "msr": vals[3],
                                        "hid0": vals[4],
                                        "hid1": vals[5],
                                        "hid4": vals[6],
                                        "sdr1": vals[7],
                                        "dec": vals[8],
                                        "fans": list(vals[9:17]),
                                        "adc_curr": vals[17],
                                        "adc_volt": vals[18],
                                        "adc_temp": vals[19],
                                    }
                                    self.ui_queue.put(("telem", telem_dict))
                        last_telem = time.monotonic()

                    # 3. Optional Auto-Stream VRAM (ONLY when user enabled checkbox & non-headless!)
                    if (
                        was_online
                        and self.auto_vram_var.get()
                        and not self.target_profile.get("headless")
                        and int(self.target_profile.get("depth") or 0) == 8
                        and (time.monotonic() - self.last_vram_ts >= 4.0)
                    ):
                        try:
                            fb_b, ms, rle_sz, w, h, stride, fb_adr = self._pull_fast_rle_vram(cli, save_disk=False)
                            u_ratio = fb_uniform_ratio(fb_b, w, h, stride)
                            self.ui_queue.put(("vram", (fb_b, w, h, stride, fb_adr, ms, rle_sz, u_ratio)))
                        except Exception:
                            pass
                        self.last_vram_ts = time.monotonic()

                    time.sleep(0.05)
                except Exception as exc:
                    self.worker_hb_ts = time.time()
                    if self._telnet_attached:
                        time.sleep(0.25)
                        continue
                    was_prev_online = was_online
                    was_online = False
                    self._discovered_session = False
                    self._tb_addr = None
                    # Only clear queued commands if we weren't just online (avoid dropping user reboot/forth clicks on a single transient timeout)
                    if not was_prev_online:
                        while not self.cmd_queue.empty():
                            try:
                                self.cmd_queue.get_nowait()
                            except queue.Empty:
                                break
                    # Mode 3: Passive Mac OS X SSH `:22` check when UDP `:4242` is offline (never probes `:23`!)
                    now_s = time.monotonic()
                    probe_interval = (
                        30.0
                        if ssh_banner_cached is not None
                        else min(30.0, 4.0 * (2 ** min(ssh_probe_fail_streak, 3)))
                    )
                    if now_s - last_ssh_probe >= probe_interval:
                        last_ssh_probe = now_s
                        new_banner = self._probe_ssh_banner()
                        if new_banner is not None:
                            ssh_probe_fail_streak = 0
                            ssh_banner_cached = new_banner
                            last_ssh_poll = 0.0  # trigger immediate telemetry check
                        else:
                            ssh_probe_fail_streak = min(ssh_probe_fail_streak + 1, 10)
                            ssh_banner_cached = None
                    if ssh_banner_cached is not None:
                        if now_s - last_ssh_poll >= 5.0:
                            last_ssh_poll = now_s
                            osx_info = self._poll_osx_ssh_telemetry()
                            if osx_info.get("ok") or osx_info.get("uname") or osx_info.get("temps_c"):
                                ssh_poll_fail_streak = 0
                                self.ui_queue.put(("osx_ssh", (ssh_banner_cached, osx_info, dt.datetime.now().strftime("%H:%M:%S"))))
                            else:
                                ssh_poll_fail_streak += 1
                                if ssh_poll_fail_streak >= 2:
                                    ssh_banner_cached = None
                                    ssh_poll_fail_streak = 0
                                    self.ui_queue.put(("offline", (self.poll_count, dt.datetime.now().strftime("%H:%M:%S"), osx_info.get("error") or "ssh poll failed")))
                                else:
                                    self.ui_queue.put(("osx_ssh", (ssh_banner_cached, osx_info, dt.datetime.now().strftime("%H:%M:%S"))))
                    else:
                        self.ui_queue.put(("offline", (self.poll_count, dt.datetime.now().strftime("%H:%M:%S"), str(exc))))
                    last_telem = time.monotonic()
                    time.sleep(0.5)
        finally:
            cli.close()

    # ------------------------------------------------------------------
    # UI Queue Drain
    # ------------------------------------------------------------------
    def _drain_ui_queue(self) -> None:
        if not self.running:
            return
        self.ui_hb_ts = time.time()
        redraw_needed = False
        try:
            while not self.ui_queue.empty():
                kind, data = self.ui_queue.get_nowait()
                if kind == "log":
                    txt, tag = data  # type: ignore
                    self._log_term(txt, tag)
                    redraw_needed = True
                elif kind == "status":
                    self.status_var.set(f"Status: {data}")
                elif kind == "profile":
                    prof = data  # type: ignore
                    self.target_profile = prof
                    self.online = True
                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())
                    if self.popout_win is not None and self.popout_win.winfo_exists():
                        pop_tag = "HEADLESS" if prof.get("headless") else f"{prof.get('width', 0)}x{prof.get('height', 0)}"
                        self.popout_win.title(f"OFC Display — {prof.get('model') or 'Target'} ({pop_tag})")

                    # Rebuild fan bars dynamically for discovered channels (or show clean placeholder if none)
                    fch: List[Tuple[int, str]] = list(prof.get("fan_channels") or [])
                    if fch:
                        self._rebuild_fan_rows(fch, offline=False)
                    else:
                        self._rebuild_fan_rows([(0, "Fan #0")], offline=True)

                    model_s = prof.get("model") or "Unknown Mac"
                    if model_s and self._last_connected_model and model_s != self._last_connected_model:
                        self._clear_stale_target_telemetry(
                            f"Connected Open Firmware: {model_s} (previous target telemetry cleared)",
                            clear_alerts_from_feed=True,
                        )
                    if model_s:
                        self._last_connected_model = model_s
                    bus_s = f" ({prof['bus_hz']/1e9:.2f}G Bus)" if prof.get("bus_hz") else ""
                    self.spr_vars["model"].set(f"Target  : {model_s}{bus_s}"[:35])
                    rom_s = _compact_bootrom_str(
                        prof.get("bootrom_ver") or prof.get("rom_model") or prof.get("of_ver") or "---"
                    )
                    self.spr_vars["rom"].set(f"BootROM : {rom_s}")
                    if prof.get("headless"):
                        self.console_hdr_var.set(f"Live Open Firmware UDP :{self.port} Console (HEADLESS — Mirrored in OF Screen)")
                    else:
                        self.console_hdr_var.set(f"Live Open Firmware UDP :{self.port} Console (Dual-Echoed to Local Mac LCD)")
                    redraw_needed = True
                elif kind == "focus_window":
                    self._focus_window()
                elif kind == "remote_eval":
                    self._send_forth(str(data))
                elif kind == "telnet_ctl":
                    want_attach = bool(data)
                    if want_attach and not self._telnet_attached:
                        self._on_toggle_telnet()
                    elif (not want_attach) and self._telnet_attached:
                        self._detach_telnet()
                elif kind == "target_switch":
                    self.switch_target(str(data))
                elif kind == "shutdown":
                    self._on_close()
                    return
                elif kind == "telnet_state":
                    attached, msg = data  # type: ignore
                    if attached:
                        self.transport_mode = "telnet"
                        self.online = True
                        self.leds["udp"][0].configure(fg="#ffd166")
                        self.leds["udp"][1].set(f"Telnet :23: {msg[:36]}")
                        self.console_hdr_var.set(f"Live On-Demand OF Telnet @ {self.host}:23 (Single-Client)")
                        self._set_svc_pill("telnet", "Telnet :23", True, detail="attached", standby=False)
                    else:
                        if self.transport_mode == "telnet":
                            self.transport_mode = "offline"
                            self.online = False
                        self.btn_telnet.configure(text="Attach Telnet :23", bg="#263238", fg="#ffd166")
                        self.console_hdr_var.set(f"Live Multi-Transport Console (UDP :{self.port} | Mirror | Telnet :23 on-demand)")
                        self._set_svc_pill("telnet", "Telnet :23", False, detail="on-demand", standby=True)
                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())
                    self.status_var.set(f"Status: {msg}")
                    redraw_needed = True
                elif kind == "flight_recorder":
                    fr_path_s, fr_sum, lock_txt = data  # type: ignore
                    with self._state_lock:
                        self.transport_mode = "flight_recorder"
                        self.last_fr_summary = fr_sum
                        self.online = False
                    phase = fr_sum.get("phase", "active")
                    temps = extract_fr_temps_c(fr_sum)
                    t_str = " ".join(f"{k}={v:.1f}°C" for k, v in sorted(temps.items())) if temps else "temps=--"
                    lf = fr_sum.get("last_fast") or {}
                    ls = fr_sum.get("last_slow") or {}
                    hb = fr_sum.get("last_ofhb") or {}
                    pcr_hex = ((lf.get("scom") or {}).get("cpu0_pcr") or {}).get("value_hex", "--")
                    pcr_short = pcr_hex[-8:] if isinstance(pcr_hex, str) else "--"
                    alm = hb.get("alarms_fired") if hb.get("alarms_fired") is not None else lf.get("alarms_fired", "--")
                    srr0_sym = hb.get("srr0_sym") or "waiting..."
                    sat_ms = ls.get("smu_sat_ms", "--")
                    fan_ms = ls.get("smu_fans_ms", "--")

                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())
                    self.console_hdr_var.set("FLIGHT RECORDER MIRROR (hud_pause.lock active — 0 UDP packets sent by HUD)")
                    self.leds["udp"][0].configure(fg="#66fcf1")
                    self.leds["udp"][1].set(f"UDP :{self.port}: FLIGHT RECORDER ACTIVE ({phase})")
                    self.leds["cpu"][0].configure(fg="#39ff14" if temps else "#ffd166")
                    self.leds["cpu"][1].set(f"Cores: {t_str}"[:42])
                    self.leds["smu"][0].configure(fg="#39ff14" if ls.get("fans") else "#ffd166")
                    self.leds["smu"][1].set(f"SMU sat={sat_ms}ms fan={fan_ms}ms")
                    self.leds["gpu"][0].configure(fg="#66fcf1")
                    self.leds["gpu"][1].set(f"OFHB SRR0: {str(srr0_sym)[:28]}")

                    # Populate live pump/fan bars from Flight Recorder `last_slow.fans`
                    fr_fans = ls.get("fans") or {}
                    active_fr: List[Tuple[int, str, int]] = []
                    priority = ("CPU A PUMP", "CPU B PUMP", "CPU A INTAKE", "CPU B INTAKE", "CPU A EXHAUST", "CPU B EXHAUST", "DRIVE BAY", "BACKSIDE")
                    for name in priority:
                        fobj = fr_fans.get(name)
                        if isinstance(fobj, dict) and isinstance(fobj.get("rpm"), int):
                            active_fr.append((int(fobj.get("id", len(active_fr))), name, int(fobj["rpm"])))
                    for name, fobj in fr_fans.items():
                        if len(active_fr) >= 8:
                            break
                        if name not in priority and isinstance(fobj, dict) and isinstance(fobj.get("rpm"), int):
                            active_fr.append((int(fobj.get("id", len(active_fr))), name, int(fobj["rpm"])))
                    if active_fr:
                        layout = [(fid, nm) for fid, nm, _ in active_fr]
                        self._rebuild_fan_rows(layout, offline=False)
                        for idx_f, (fid, _nm, rpm) in enumerate(active_fr):
                            if fid in self.fan_bars:
                                lbl, cv, rect_id, rlbl, fsv, bar_w = self.fan_bars[fid]
                                fmax = max(3600, rpm + 400) if rpm > 3200 else 4500
                                fill_w = 0 if rpm <= 0 else max(4, min(bar_w, int((rpm / float(fmax)) * bar_w)))
                                lbl.configure(fg="#c5c6c7")
                                rlbl.configure(fg=self.fan_palette[idx_f % len(self.fan_palette)])
                                cv.coords(rect_id, 0, 0, fill_w, 11)
                                fsv.set(f"{rpm:4d} RPM")
                    self.adc_label.configure(fg="#ff6b6b" if temps else "#6c757d")
                    max_t = fr_sum.get("max_temp_c")
                    self.adc_var.set(f"Temps: {t_str}  |  Max: {f'{max_t:.1f}°C' if isinstance(max_t, (int, float)) else '---'}")
                    self.spr_vars["model"].set(f"Mode    : FR Mirror ({pathlib.Path(fr_path_s).parent.name[-15:]})"[:38])
                    self.spr_vars["rom"].set(f"Phase   : {phase}"[:35])
                    self.spr_vars["here"].set(f"HERE    : {lf.get('here_hex', '0x--------')}   Depth: {lf.get('depth', '-')}")
                    self.spr_vars["rtt"].set(f"Fast={fr_sum.get('fast_samples', 0)} Slow={fr_sum.get('slow_samples', 0)} OFHB={fr_sum.get('ofhb_packets', 0)}")
                    self.spr_vars["pvr"].set(f"PCR     : 0x{pcr_short}   MSR: {lf.get('msr_hex', '0x--------')}")
                    self.spr_vars["hid0"].set(f"HID0    : {str(lf.get('hid0_hex', '0x--------'))[-10:]}  DEC: {lf.get('dec_hex', '0x--------')}")
                    self.spr_vars["sdr1"].set(f"#Alarms : {alm}   Stall={fr_sum.get('ofhb_stall_alerts', 0)} Frz={fr_sum.get('ofhb_freeze_alerts', 0)}")
                    self.spr_vars["dec"].set(f"SRR0    : {str(srr0_sym)[:24]}")
                    self.status_var.set(
                        f"Status: FLIGHT RECORDER ACTIVE ({phase}) | {t_str} | #alm={alm} | "
                        f"TO={fr_sum.get('timeouts', 0)} | 0 HUD pkts | Telnet :23 on-demand only"
                    )
                    sig = f"{phase}|{fr_sum.get('slow_samples', 0)}|{hb.get('seq', 0)}|{srr0_sym}"
                    if sig != self._fr_last_sig:
                        self._fr_last_sig = sig
                        self.of_screen.write(
                            f"[FR {phase}] {t_str} | PCR=0x{pcr_short} #alm={alm} | OFHB#{hb.get('seq', 0)} SRR0={srr0_sym}\n"
                        )
                        redraw_needed = True
                    self._publish_status_json()
                elif kind == "osx_ssh":
                    banner, osx_info, ts_s = data  # type: ignore
                    with self._state_lock:
                        prev_mode = self.transport_mode
                        new_hw = str(osx_info.get("hw_model") or "")
                        if prev_mode != "osx_ssh" or (new_hw and self._seen_hw_model and new_hw != self._seen_hw_model):
                            self._seen_nonzero_pumps.clear()
                            self._pump_info_logged_sig = ""
                            self._active_alert_levels.clear()
                            self._alert_last_logged_ts.clear()
                        if new_hw:
                            self._seen_hw_model = new_hw
                        self.transport_mode = "osx_ssh"
                        self.online = False
                        self.last_ssh_banner = banner
                        self.last_osx_info = osx_info
                    if self._ofc_live_badge:
                        self._ofc_live_badge = False
                        self._update_display_mirror_toggle_text()
                    os_lbl = _format_osx_label(osx_info)
                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())
                    self.console_hdr_var.set(f"{os_lbl} (SSH :{self.ssh_port} ONLINE — Zero OF Interference)")
                    self.leds["udp"][0].configure(fg="#39ff14")
                    self.leds["udp"][1].set(f"{os_lbl} (SSH :{self.ssh_port} ONLINE)")
                    temps_d: Dict[str, float] = dict(osx_info.get("temps_c") or {})
                    cpu_t = [f"{k.replace('CPU ', '').replace(' DIODE TEMP', '')}={v:.1f}°C" for k, v in sorted(temps_d.items()) if "CPU" in k and "DIODE" in k]
                    t_disp = " ".join(cpu_t[:4]) if cpu_t else (f"{banner[:28]}" if not osx_info.get("ok") else "Temps parsed")
                    self.leds["cpu"][0].configure(fg="#39ff14" if cpu_t else "#ffd166")
                    self.leds["cpu"][1].set(t_disp[:42])
                    fans_d: Dict[str, int] = dict(osx_info.get("fans_rpm") or {})
                    if fans_d:
                        active_cnt = sum(1 for r in fans_d.values() if r > 0)
                        self.leds["smu"][0].configure(fg="#39ff14")
                        self.leds["smu"][1].set(f"OS X IOHWControl ({active_cnt}/{len(fans_d)} active motors)")
                        # Show active (>0 RPM) motors first so unpopulated CPU B PUMP (0 RPM) never hides SLOTS INTAKE!
                        ordered_fans = sorted(fans_d.items(), key=lambda kv: (kv[1] <= 0, kv[0]))[:8]
                        f_items = [(i, nm, rpm) for i, (nm, rpm) in enumerate(ordered_fans)]
                        self._rebuild_fan_rows([(i, nm) for i, nm, _ in f_items], offline=False)
                        for idx_f, (fid, _nm, rpm) in enumerate(f_items):
                            if fid in self.fan_bars:
                                lbl, cv, rect_id, rlbl, fsv, bar_w = self.fan_bars[fid]
                                fmax = max(3600, rpm + 400) if rpm > 3200 else 4500
                                fill_w = 0 if rpm <= 0 else max(4, min(bar_w, int((rpm / float(fmax)) * bar_w)))
                                lbl.configure(fg="#c5c6c7")
                                rlbl.configure(fg=self.fan_palette[idx_f % len(self.fan_palette)])
                                cv.coords(rect_id, 0, 0, fill_w, 11)
                                fsv.set(f"{rpm:4d} RPM")
                    else:
                        self.leds["smu"][0].configure(fg="#66fcf1")
                        self.leds["smu"][1].set(osx_info.get("error", "SSH banner-only")[:36])
                    self.leds["gpu"][0].configure(fg="#66fcf1")
                    self.leds["gpu"][1].set(f"Banner: {banner[:30]}")
                    self.adc_label.configure(fg="#ff6b6b" if cpu_t else "#6c757d")
                    self.adc_var.set(" | ".join(cpu_t[:4]) if cpu_t else f"SSH Banner: {banner}")
                    hw_mod = osx_info.get("hw_model") or os_lbl
                    bus_g = osx_info.get("bus_ghz")
                    bus_lbl = f" ({bus_g:.2f}G Bus)" if bus_g else " (SSH :22)"
                    nv_rc_s = f" [nvramrc={osx_info['use_nvramrc']}]" if osx_info.get("use_nvramrc") else ""
                    pvr_s = osx_info.get("pvr_hex") or "0x00440101"
                    ncpu_v = osx_info.get("hw_ncpu") or 4
                    cghz_v = osx_info.get("cpu_ghz") or 2.50
                    vc_d: Dict[str, float] = dict(osx_info.get("vcore_v") or {})
                    id_d: Dict[str, float] = dict(osx_info.get("current_a") or {})
                    va0 = vc_d.get("CPU A0 VCORE")
                    va1 = vc_d.get("CPU A1 VCORE")
                    vb0 = vc_d.get("CPU B0 VCORE")
                    ia0 = id_d.get("CPU A0 CORE CURRENT")
                    ia1 = id_d.get("CPU A1 CORE CURRENT")
                    ib0 = id_d.get("CPU B0 CORE CURRENT")
                    u4_t = temps_d.get("KODIAK DIODE")
                    gpu_t = temps_d.get("gpu-diode")
                    ram_m = osx_info.get("ram_mb")
                    self.spr_vars["model"].set(f"Target  : {hw_mod}{bus_lbl}"[:48])
                    self.spr_vars["rom"].set(f"BootDev : {str(osx_info.get('boot_device') or '---')}{nv_rc_s}"[:48])
                    self.spr_vars["rtt"].set(f"SSH Poll @ {ts_s} ({'OK' if osx_info.get('ok') else 'banner'})")
                    self.spr_vars["here"].set(f"Uptime  : {str(osx_info.get('uptime') or '---')[:38]}")
                    self.spr_vars["pvr"].set(f"PVR     : {pvr_s} ({ncpu_v}x{cghz_v:.2f}G)"[:48])
                    self.spr_vars["hid0"].set(
                        (f"Vcore   : A={va0:.2f}/{va1:.2f}V  B={vb0:.2f}V" if (va0 and va1 and vb0) else "Vcore   : (OS X Dynamic Slew)")[:48]
                    )
                    self.spr_vars["sdr1"].set(
                        (f"Current : A={ia0:.1f}/{ia1:.1f}A  B={ib0:.1f}A" if (ia0 is not None and ia1 is not None and ib0 is not None) else "Current : ---")[:48]
                    )
                    self.spr_vars["dec"].set(
                        f"U4={f'{u4_t:.0f}C' if u4_t else '--'} GPU={f'{gpu_t:.0f}C' if gpu_t else '--'} | RAM: {f'{ram_m} MB' if ram_m else '---'}"[:48]
                    )
                    self.status_var.set(
                        f"Status: {os_lbl} ONLINE @ {self.host}:{self.ssh_port} ({banner}) | "
                        "Telnet :23 is on-demand so OF single-client sessions are never closed"
                    )
                    if prev_mode != "osx_ssh":
                        self.of_screen.write(f"[{os_lbl} ONLINE @ {self.host}:{self.ssh_port}] {banner}\n")
                        if osx_info.get("uptime"):
                            self.of_screen.write(f"  {osx_info['uptime']}\n")
                        self._record_event("sys", f"{os_lbl} ONLINE @ {self.host}:{self.ssh_port} ({banner})")
                        redraw_needed = True
                        self._refresh_ops_deck_async()
                    self._update_telemetry_dashboard(osx_info, os_lbl, banner)
                    self._publish_status_json()
                elif kind == "paused":
                    ts_s, lock_txt = data if isinstance(data, tuple) else (str(data), "ripper")
                    with self._state_lock:
                        self.transport_mode = "flight_recorder"
                        self.online = False
                    self.leds["udp"][0].configure(fg="#ffd166")
                    self.leds["udp"][1].set(f"UDP :{self.port}: PAUSED ({str(lock_txt)[:22]})")
                    self.status_var.set(f"Status: PAUSED @ {ts_s} — Yielding UDP :{self.port} ({lock_txt})")
                    self._publish_status_json()
                elif kind == "offline":
                    pnum, ts_s, err_s = data  # type: ignore
                    with self._state_lock:
                        self.transport_mode = "offline"
                        self.online = False
                        self.last_ssh_banner = ""
                    if self._ofc_live_badge:
                        self._ofc_live_badge = False
                        self._update_display_mirror_toggle_text()
                    self.last_fb = None
                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())
                    self.leds["udp"][0].configure(fg="#ff4d6d")
                    self.leds["udp"][1].set(f"OFC-Link UDP :{self.port}: OFFLINE (Waiting...)")
                    self.leds["cpu"][0].configure(fg="#ffd166")
                    self.leds["cpu"][1].set("CPU: Waiting for OF target...")
                    self.leds["smu"][0].configure(fg="#6c757d")
                    self.leds["smu"][1].set("SMU: Offline (No telemetry)")
                    self.leds["gpu"][0].configure(fg="#6c757d")
                    self.leds["gpu"][1].set("Display: Offline / Waiting")
                    self._reset_fan_bars_offline()
                    self._clear_stale_target_telemetry("No target connected — awaiting Open Firmware (:4242) or OS X SSH (:22)")
                    self.adc_var.set("T-Diode: ---  |  Vcore ADC: ---  |  Icore ADC: ---")
                    self.adc_label.configure(fg="#6c757d")
                    self.spr_vars["model"].set(f"Target  : OFFLINE — No reply from {self.host}:{self.port}")
                    self.spr_vars["rom"].set("BootROM : ---")
                    self.spr_vars["here"].set("HERE    : 0x--------   Depth: -")
                    self.spr_vars["rtt"].set(f"Poll #{pnum} (TIMEOUT @ {ts_s})")
                    self.spr_vars["pvr"].set("PVR     : 0x--------   MSR  : 0x--------")
                    self.spr_vars["hid0"].set("HID0    : 0x--------   HID1 : 0x--------")
                    self.spr_vars["sdr1"].set("SDR1    : 0x--------   HID4 : 0x--------")
                    self.spr_vars["dec"].set("DEC     : 0x--------   RAM  : ---")
                    self.status_var.set(
                        f"Status: OFFLINE @ {self.host}:{self.port} | Poll #{pnum} @ {ts_s} | "
                        "Telnet :23 is on-demand so auto-probing never closes OF's single-client session"
                    )
                    redraw_needed = True
                    self._publish_status_json()
                elif kind == "telem":
                    d = data  # type: ignore
                    p = self.target_profile
                    with self._state_lock:
                        self.transport_mode = "udp"
                        self.online = True
                    if not self.display_mirror_expanded:
                        self._ofc_live_badge = True
                        self._update_display_mirror_toggle_text()
                    self.root.title(self._window_title())
                    self.display_hdr_var.set(self._display_header_text())

                    self.leds["udp"][0].configure(fg="#39ff14")
                    self.leds["udp"][1].set(f"UDP :{self.port} ONLINE ({d['rtt_ms']:.1f} ms | {self.pkt_total} pkts)")

                    fam, dd = decode_pvr(int(d["pvr"]))
                    cnt = int(p.get("cpu_count") or 1)
                    ghz_s = f" @ {p['cpu_hz']/1e9:.2f} GHz" if p.get("cpu_hz") else ""
                    vec_s = "ON" if (d["msr"] & 0x2000000) else "OFF"
                    self.leds["cpu"][0].configure(fg="#39ff14")
                    self.leds["cpu"][1].set(f"{cnt}x {fam} {dd}{ghz_s} (AltiVec={vec_s})")

                    fans_all: List[int] = list(d["fans"])
                    fch = list(p.get("fan_channels") or [])
                    pump_rpms: Dict[str, int] = {}
                    if fch:
                        self.leds["smu"][0].configure(fg="#39ff14")
                        rpms_str = "/".join(str(fans_all[i]) for i in range(min(4, len(fch), len(fans_all))))
                        self.leds["smu"][1].set(f"SMU Active ({len(fch)} ch: {rpms_str} RPM)")
                        for idx_f, (fid, fl_name) in enumerate(fch[:8]):
                            if fid in self.fan_bars and idx_f < len(fans_all):
                                lbl, cv, rect_id, rlbl, fsv, bar_w = self.fan_bars[fid]
                                rpm = int(fans_all[idx_f])
                                if "PUMP" in fl_name.upper():
                                    pump_rpms[fl_name] = rpm
                                    if rpm > 0:
                                        self._seen_nonzero_udp_pumps.add(fl_name)
                                fmax = max(3600, rpm + 400) if rpm > 3200 else 4500
                                fill_w = 0 if rpm <= 0 else max(4, min(bar_w, int((rpm / float(fmax)) * bar_w)))
                                lbl.configure(fg="#c5c6c7")
                                rlbl.configure(fg=self.fan_palette[idx_f % len(self.fan_palette)])
                                cv.coords(rect_id, 0, 0, fill_w, 11)
                                fsv.set(f"{rpm:4d} RPM" if rpm > 0 else "   0 RPM")
                    else:
                        self.leds["smu"][0].configure(fg="#ffd166")
                        self.leds["smu"][1].set("SMU: No active fan channels" if p.get("smu_present") else "SMU: Not detected")

                    if p.get("headless"):
                        self.leds["gpu"][0].configure(fg="#ffd166")
                        self.leds["gpu"][1].set("Display: HEADLESS (frame-buffer-adr=0)")
                    else:
                        self.leds["gpu"][0].configure(fg="#39ff14")
                        self.leds["gpu"][1].set(f"{p.get('gpu_name') or 'FB'} {p['width']}×{p['height']}@{p['depth']}bpp")

                    if p.get("model") == "PowerMac12,1" or d["adc_temp"] or d["adc_volt"] or d["adc_curr"]:
                        self.adc_label.configure(fg="#ff6b6b")
                        self.adc_var.set(
                            f"T-Diode ADC: 0x{d['adc_temp']:03X} ({d['adc_temp']})  |  "
                            f"Vcore ADC: 0x{d['adc_volt']:03X}  |  Icore ADC: 0x{d['adc_curr']:03X}"
                        )
                    elif pump_rpms:
                        udp_topo = detect_pump_topology(
                            {"fans_rpm": pump_rpms},
                            seen_nonzero_pumps=self._seen_nonzero_udp_pumps,
                            pump_mode_override=self.pump_mode,
                        )
                        mon_rpms = [pump_rpms[nm] for nm in udp_topo["monitored_pumps"] if nm in pump_rpms]
                        ok_pump = (not udp_topo["fault_pumps"]) and bool(mon_rpms) and all(r >= 1200 for r in mon_rpms)
                        self.adc_label.configure(fg="#66fcf1" if ok_pump else "#ff4d6d")
                        if udp_topo["mode"] in ("single", "single_inferred"):
                            p_disp = f"{mon_rpms[0]} RPM" if mon_rpms else "0 RPM"
                            self.adc_var.set(
                                f"Delphi LCS {udp_topo['label']}: {p_disp} ({'FLOW OK' if ok_pump else 'LOW FLOW!'})  |  "
                                f"{len(fch)} Active SMU Tachs"
                            )
                        else:
                            p_disp = " / ".join(f"{nm.replace('CPU ', '').replace(' PUMP', '')}={pump_rpms[nm]}" for nm in udp_topo["monitored_pumps"])
                            self.adc_var.set(
                                f"Delphi LCS {udp_topo['label']}: {p_disp} RPM ({'FLOW OK' if ok_pump else 'FAULT/LOW FLOW!'})  |  "
                                f"{len(fch)} Active SMU Tachs"
                            )
                    else:
                        self.adc_label.configure(fg="#8d99ae")
                        self.adc_var.set(f"SMU Cooling Active: {len(fch)} Tachometer Channel(s) Monitored")

                    up_s = int(d["msecs"]) // 1000
                    mm, ss = divmod(up_s, 60)
                    ram_mb = int(p.get("ram_mb") or 0)
                    if ram_mb <= 0 and d["sdr1"]:
                        ram_mb = ((d["sdr1"] & 0xFFFF0000) + 0x00080000) // (1024 * 1024)
                    ram_disp = _format_ram_mb(ram_mb)
                    if p.get("ram_banks_total", 0) > 1:
                        ram_disp += f" ({p['ram_banks_active']}/{p['ram_banks_total']}b)"
                    self.spr_vars["here"].set(f"HERE    : 0x{d['here']:08X}  Depth:{d['depth']}")
                    self.spr_vars["rtt"].set(f"Poll #{d['poll_num']} ({d['rtt_ms']:.1f}ms @{d['ts']}) Up {mm:02d}:{ss:02d}")
                    self.spr_vars["pvr"].set(f"PVR     : 0x{d['pvr']:08X}  MSR : 0x{d['msr']:08X}")
                    self.spr_vars["hid0"].set(f"HID0    : 0x{d['hid0']:08X}  HID1: 0x{d['hid1']:08X}")
                    self.spr_vars["sdr1"].set(f"SDR1    : 0x{d['sdr1']:08X}  HID4: 0x{d['hid4']:08X}")
                    self.spr_vars["dec"].set(f"DEC     : 0x{d['dec']:08X}  RAM : {ram_disp}")
                    self.status_var.set(
                        f"Status: ONLINE [{p.get('model') or 'OF'}] @ {self.host}:{self.port}  |  "
                        f"Poll #{d['poll_num']} ({d['rtt_ms']:.2f} ms @ {d['ts']})  |  Press [F9] to toggle Chiptune"
                    )
                    self._publish_status_json()
                elif kind == "vram":
                    self.last_fb = data  # type: ignore
                    redraw_needed = True
        except Exception as exc:
            print(f"[UI queue warn] {exc}", file=sys.stderr)

        if redraw_needed or self.of_screen.dirty:
            self._render_displays(force=redraw_needed)
        self._drain_after = self.root.after(100, self._drain_ui_queue)

    def _cancel_timers(self) -> None:
        for attr in ("_anim_after", "_drain_after", "_embed_resize_after", "_popout_resize_after", "_vol_debounce_after"):
            tid = getattr(self, attr, None)
            if tid is not None:
                try:
                    self.root.after_cancel(tid)
                except Exception:
                    pass
                setattr(self, attr, None)

    @staticmethod
    def _resolve_pythonw_exe() -> str:
        cands: List[pathlib.Path] = []
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            cands.append(pathlib.Path(local_app) / "Python" / "bin" / "pythonw.exe")
        cur = pathlib.Path(sys.executable)
        cands.append(cur.with_name("pythonw.exe"))
        for c in cands:
            if c.exists() and "windowsapps" not in str(c).lower():
                return str(c)
        return sys.executable

    def _build_restart_argv(self) -> List[str]:
        exe = self._resolve_pythonw_exe()
        argv = [
            exe,
            str(pathlib.Path(__file__).resolve()),
            "--host", self.host,
            "--port", str(self.port),
            "--ctrl-port", str(self.ctrl_port if self.ctrl_port is not None else (self.ctrl_port_req or CTRL_PORT)),
            "--pump-mode", self.pump_mode,
        ]
        if self.target_id:
            argv.extend(["--target", self.target_id])
        if self.targets_config_path is not None:
            argv.extend(["--targets-config", str(self.targets_config_path)])
        argv.append("--restart")
        argv.append("--mute" if self.deck.muted else "--unmute")
        argv.extend(["--volume", str(self.deck.volume_pct)])
        return argv

    def _on_restart_app(self) -> None:
        """Cleanly stops audio/control server/worker and spawns a fresh OFC Mission Control window (`F5`)."""
        self.running = False
        self._cancel_timers()
        self._detach_telnet()
        argv = self._build_restart_argv()
        self._stop_control_server()
        self.deck.stop()
        # Give Windows TCP stack a brief beat to release the listening socket before child binds.
        time.sleep(0.15)
        try:
            subprocess.Popen(
                argv,
                cwd=str(HERE_DIR),
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            _log_file_msg(f"WARN: _on_restart_app Popen failed: {exc} (argv={argv})")
        try:
            if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except Exception:
            pass
        self.close_popout_display()
        self.root.destroy()

    def _on_close(self) -> None:
        self.running = False
        self._cancel_timers()
        self._detach_telnet()
        self._stop_control_server()
        self.deck.stop()
        try:
            if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except Exception:
            pass
        self.close_popout_display()
        self.root.destroy()


# ----------------------------------------------------------------------
# Comprehensive Headless Loopback Self-Test (`--selftest`)
# ----------------------------------------------------------------------
class _MockQuadOFServer:
    """Simulates a headless PowerMac11,2 G5 Quad (`4x PPC970MP @ 2.50 GHz`, 4 GB RAM, 4 fans) over UDP."""

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.running = True
        self.start_ts = time.monotonic()
        self.here = 0xFF820000
        self.depth = 0
        self.stack_drift_events: List[str] = []
        self.forbidden_mmio_reads: List[int] = []
        self.eval_count = 0
        self.tb_addr = 0x10000000
        self.mem = bytearray(96)
        self.has_smi = False
        self.has_otlm2 = False
        self.has_ufb = False
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        self.thread.join(timeout=1.0)
        self.sock.close()

    def _update_tb(self) -> None:
        msecs = int((time.monotonic() - self.start_ts) * 1000) + 5000
        pvr = 0x00440101  # PPC970MP DD1.1
        msr = 0x02003030  # AltiVec ON
        hid0 = 0x00110C81
        hid1 = 0xFD3C2000
        hid4 = 0x00000000
        sdr1 = 0xFFFF0003
        dec = 0x12345678
        fans = [1120, 1180, 960, 1450, 0, 0, 0, 0]
        adcs = [0x142, 0x285, 0x1C9]
        struct.pack_into(">20I", self.mem, 0, OTLM2_MAGIC, msecs, pvr, msr, hid0, hid1, hid4, sdr1, dec, *fans, *adcs)

    def _handle_eval(self, cmd: str) -> Tuple[int, str]:
        self.eval_count += 1
        s = cmd.strip()
        if "_oqs2" in s:
            return 0, "1 " if self.has_smi else "0 "
        if "value _smi" in s:
            self.has_smi = True
            self.here += 0x100
            return 0, ""
        if "_oqt2" in s:
            return 0, "1 " if self.has_otlm2 else "0 "
        if "value _tb2" in s:
            self.here += 0x60
            return 0, ""
        if ": _otlm2" in s:
            self.has_otlm2 = True
            self.here += 0x100
            return 0, ""
        if s in ("hex _otlm2", "device-end hex _otlm2"):
            self._update_tb()
            return 0, f"{self.tb_addr:x} "
        if s in ("hex depth u.", "device-end hex depth u."):
            return 0, f"{self.depth:x} "
        if s in ("hex _otlm2 depth u.", "device-end hex _otlm2 depth u."):
            self._update_tb()
            return 0, f"{self.tb_addr:x} {self.depth:x} "
        if "_oqu2" in s:
            return 0, "1 " if self.has_ufb else "0 "
        if ": _ufb" in s:
            self.has_ufb = True
            self.here += 0x100
            return 0, ""
        if ": _lcd" in s:
            self.here += 0x80
            return 0, ""
        if '" /" find-package' in s and "AC=" in s:
            # PowerMac11,2: 1.25 GHz bus, #address-cells=2, #size-cells=1
            return 0, "M=PowerMac11,2\nB=4a817c80\nAC=2\nSC=1\n"
        if '"/rom/boot-rom"' in s or "/rom/boot-rom" in s:
            return 0, "RM=PowerMac11,2.5.2.7f1\nOP=Apple PowerMac11,2 5.2.7f1\nBV=5.2.7f1\n"
        if "/cpus" in s and "CC=" in s:
            # 4 cores, 2.50 GHz (0x9502F900), PPC970MP DD1.1
            return 0, "CC=4\nCN=PowerPC,G5\nCF=9502f900\nPVR=440101\n"
        if "/memory" in s and "MR=" in s:
            # 4x 1024 MB banks with addr_cells=2, size_cells=1
            return 0, "MR=0 0 40000000 0 40000000 40000000 0 80000000 40000000 0 c0000000 40000000\n"
        if "frame-buffer-adr" in s and "FB=" in s:
            # HEADLESS G5 Quad!
            return 0, "FB=0\nSP=0\n"
        if "/smu@0,0/fans" in s:
            return 0, "#0=CPU A INTAKE\n#1=CPU B INTAKE\n#2=DRIVE BAY\n#3=BACKSIDE\n"
        if s in ("hex _smi u.", "device-end hex _smi u."):
            return 0, "12345678 " if self.has_smi else "0 "
        m_fan = re.match(r"^(?:device-end\s+)?hex\s+([0-9a-fA-F]+)\s+_fspd\s+u\.$", s)
        if m_fan:
            fid = int(m_fan.group(1), 16)
            rpms = [0x460, 0x49C, 0x3C0, 0x5AA, 0, 0, 0, 0]
            return 0, f"{rpms[fid] if fid < 8 else 0:x} "
        if "hello quad" in s:
            return 0, "hello quad\n"
        return 0, f"ok ({s[:32]})\n"

    def _loop(self) -> None:
        while self.running:
            try:
                pkt, addr = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                op, _flags, seq, arg0, arg1, pay = ofc_link.parse_packet(pkt)
            except ValueError:
                continue
            if op == ofc_link.OP_PING:
                resp = ofc_link.build_packet(ofc_link.OP_PONG, seq, self.here, self.depth)
            elif op == ofc_link.OP_READ_MEM:
                if 0x98000000 <= arg0 <= 0x99000000:
                    self.forbidden_mmio_reads.append(arg0)
                if arg0 == self.tb_addr and arg1 <= len(self.mem):
                    resp = ofc_link.build_packet(ofc_link.OP_READ_MEM_RESP, seq, arg0, arg1, bytes(self.mem[:arg1]))
                else:
                    resp = ofc_link.build_packet(ofc_link.OP_READ_MEM_RESP, seq, arg0, arg1, b"\x00" * arg1)
            elif op == ofc_link.OP_EVAL:
                d_before = self.depth
                cmd = pay[:arg1].decode("latin1", errors="replace")
                ec, out_s = self._handle_eval(cmd)
                if self.depth != d_before:
                    self.stack_drift_events.append(f"{cmd}: {d_before} -> {self.depth}")
                out_b = out_s.encode("latin1")
                resp = ofc_link.build_packet(ofc_link.OP_EVAL_RESP, seq, ec, len(out_b), out_b)
            else:
                continue
            self.sock.sendto(resp, addr)


def _run_selftest() -> None:
    import tempfile

    print(f"[*] Running OFC Mission Control {APP_VERSION} headless --selftest ...")

    # 0. Verify pythonw stdio redirection helper safely restores None streams
    orig_out, orig_err = sys.stdout, sys.stderr
    with tempfile.TemporaryDirectory() as td_log:
        lp = pathlib.Path(td_log) / "mc_test.log"
        sys.stdout = None  # type: ignore[assignment]
        sys.stderr = None  # type: ignore[assignment]
        try:
            assert _ensure_stdio_streams(lp) is True
            print("stdio-redirect-ok")
            sys.stderr.write("stderr-redirect-ok\n")
            _LOG_STREAM.flush()  # type: ignore[union-attr]
        finally:
            if _LOG_STREAM is not None and not _LOG_STREAM.closed:
                _LOG_STREAM.close()
            sys.stdout, sys.stderr = orig_out, orig_err
        ltxt = lp.read_text(encoding="utf-8")
        assert "stdio-redirect-ok" in ltxt and "stderr-redirect-ok" in ltxt
    print("  [OK] pythonw None stdout/stderr redirection verified")

    # 1. Verify OG_WAV removal
    assert "OG_WAV" not in globals(), "OG_WAV must be removed"
    assert not (ROOT_DIR / "v143_Unpacked" / "chiptune.wav") in [SYNTH_WAV, VOL_WAV], "Must only use 970FX synth"

    # 2. Verify min-luminance pooling preserves 1px black strokes on light backgrounds!
    w, h = 1792, 1050
    for bg_name, bg_byte in [("0x0F (#E8E8E8 Apple OF)", 0x0F), ("0xE8 (#FFFFFF white)", 0xE8)]:
        fb = bytearray([bg_byte] * (w * h))
        for y in range(100, 300):
            fb[y * w + 101] = 0x00
        for x in range(100, 300):
            fb[101 * w + x] = 0x00
        ppm, ow, oh = fb_8bpp_to_ppm_downsampled(bytes(fb), w, h, w, max_w=600)
        hdr_end = ppm.index(b"\n255\n") + 5
        rgb = ppm[hdr_end:]
        black_px = sum(1 for i in range(0, len(rgb), 3) if rgb[i] == 0 and rgb[i + 1] == 0 and rgb[i + 2] == 0)
        assert black_px >= 60, f"1px black stroke lost on {bg_name}: black_px={black_px}"
        assert fb_uniform_ratio(bytes(fb), w, h, w) > 0.99
        print(f"  [OK] Min-luminance pooling preserved {black_px} black px on {bg_name} ({ow}x{oh})")

    real_bmp = DEFAULT_SNAP_DIR / "live_udp_screen.bmp"
    if real_bmp.exists():
        ppm_real = bmp_8bpp_to_ppm_downsampled(real_bmp, max_w=600)
        hdr_end = ppm_real.index(b"\n255\n") + 5
        rgb_r = ppm_real[hdr_end:]
        black_real = sum(1 for i in range(0, len(rgb_r), 3) if rgb_r[i] == 0 and rgb_r[i + 1] == 0 and rgb_r[i + 2] == 0)
        assert black_real > 500, f"Expected real G5 BMP strokes to survive pooling, got {black_real}"
        print(f"  [OK] Real captured BMP pooling preserved {black_real:,} black text pixels")

    # 2b. Verify OS X ioreg parser on real captured quad_ioreg_lw0.txt (if present)
    real_ioreg = ROOT_DIR / "captures" / "quad_osx_live" / "quad_ioreg_lw0.txt"
    if real_ioreg.exists():
        raw_io_b = real_ioreg.read_bytes()
        io_txt = raw_io_b.decode("utf-16") if raw_io_b[:2] in (b"\xff\xfe", b"\xfe\xff") else raw_io_b.decode("latin1", errors="replace")
        parsed_io = parse_osx_ioreg_telemetry(io_txt)
        assert "CPU A0 DIODE TEMP" in parsed_io["temps_c"], f"Missing CPU A0 temp in {parsed_io['temps_c']}"
        assert "CPU A PUMP" in parsed_io["fans_rpm"] and parsed_io["fans_rpm"]["CPU A PUMP"] > 0
        real_ana = analyze_thermal_alerts(parsed_io)
        assert real_ana["pump_topology"]["mode"] == "single_inferred", real_ana["pump_topology"]
        assert not any(a["code"] == "PUMP_ZERO" for a in real_ana["alerts"]), real_ana["alerts"]
        print(f"  [OK] OS X ioreg parser verified on real dump ({len(parsed_io['temps_c'])} temps, {len(parsed_io['fans_rpm'])} fans/pumps, topo={real_ana['pump_topology']['mode']})")

    # 2d. Verify 0/1/2-pump G5 topology detection across edge cases
    # (a) fix-pumps pruned second node -> exact single
    a_s1 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 3600}, "fans_target_rpm": {"CPU A PUMP": 3600}, "temps_c": {"CPU A0 DIODE TEMP": 55.0, "CPU B0 DIODE TEMP": 50.0}})
    assert a_s1["pump_topology"]["mode"] == "single" and a_s1["pump_topology"]["source"] == "ioreg_single"
    assert not any(a["code"] == "PUMP_ZERO" for a in a_s1["alerts"])
    # (b) single node at 0 RPM -> crit PUMP_ZERO
    a_s0 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600}})
    assert any(a["code"] == "PUMP_ZERO" and a["level"] == "crit" for a in a_s0["alerts"])
    # (c) dual nodes, both active -> exact dual
    a_d2 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3550}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}})
    assert a_d2["pump_topology"]["mode"] == "dual" and a_d2["pump_topology"]["source"] == "tach_dual_seen"
    assert not any(a["code"] == "PUMP_ZERO" for a in a_d2["alerts"])
    # (d) dual nodes, A=3615, B=0, CPU B cool -> single_inferred (no PUMP_ZERO, ambiguous=True)
    a_inf = analyze_thermal_alerts({
        "fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0},
        "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600},
        "temps_c": {"CPU A0 DIODE TEMP": 69.0, "CPU B0 DIODE TEMP": 39.0},
    })
    assert a_inf["pump_topology"]["mode"] == "single_inferred" and a_inf["pump_topology"]["ambiguous"] is True
    assert not any(a["code"] == "PUMP_ZERO" for a in a_inf["alerts"])
    # (e) dual nodes, A=3615, B=0, CPU B HOT (>=75C) -> escalates to crit PUMP_ZERO!
    a_hotb = analyze_thermal_alerts({
        "fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0},
        "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600},
        "temps_c": {"CPU A0 DIODE TEMP": 69.0, "CPU B0 DIODE TEMP": 78.0},
    })
    assert any(a["code"] == "PUMP_ZERO" and a.get("channel") == "CPU B PUMP" and a["level"] == "crit" for a in a_hotb["alerts"])
    # (f) previously dual (seen_nonzero_pumps has both), Pump B drops to 0 -> crit PUMP_ZERO!
    a_lost = analyze_thermal_alerts(
        {"fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}, "temps_c": {"CPU A0 DIODE TEMP": 45.0, "CPU B0 DIODE TEMP": 45.0}},
        seen_nonzero_pumps={"CPU A PUMP", "CPU B PUMP"},
    )
    assert a_lost["pump_topology"]["mode"] == "dual" and a_lost["pump_topology"]["source"] == "tach_dual_seen"
    assert any(a["code"] == "PUMP_ZERO" and a.get("channel") == "CPU B PUMP" for a in a_lost["alerts"])
    # (g) A=0 while B=3600 (primary missing) -> NEVER inferred as single; crit PUMP_ZERO on A!
    a_aprim = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 0, "CPU B PUMP": 3600}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}})
    assert any(a["code"] == "PUMP_ZERO" and a.get("channel") == "CPU A PUMP" for a in a_aprim["alerts"])
    # (h) both pumps 0 -> crit PUMP_ZERO on both
    a_all0 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 0, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}})
    assert {a.get("channel") for a in a_all0["alerts"] if a["code"] == "PUMP_ZERO"} == {"CPU A PUMP", "CPU B PUMP"}
    # (i) active pump struggling (<1200) + second 0 -> crit PUMP_ZERO
    a_low = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 800, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}})
    assert any(a["code"] == "PUMP_ZERO" and a.get("channel") == "CPU B PUMP" for a in a_low["alerts"])
    # (j) explicit override="dual" flags B=0 even when B cool
    a_od = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}, "temps_c": {"CPU B0 DIODE TEMP": 39.0}}, pump_mode="dual")
    assert any(a["code"] == "PUMP_ZERO" and a.get("channel") == "CPU B PUMP" for a in a_od["alerts"])
    # (k) explicit override="single" suppresses B=0 even when B hot, catches A=0&B=0, allows A=0&B=3600
    a_os1 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}, "temps_c": {"CPU B0 DIODE TEMP": 80.0}}, pump_mode="single")
    assert not any(a["code"] == "PUMP_ZERO" for a in a_os1["alerts"])
    a_os2 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 0, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}}, pump_mode="single")
    assert sum(1 for a in a_os2["alerts"] if a["code"] == "PUMP_ZERO") == 1
    a_os3 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 0, "CPU B PUMP": 3600}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600}}, pump_mode="single")
    assert not any(a["code"] == "PUMP_ZERO" for a in a_os3["alerts"])
    # (l) air-cooled G5 (0 pump channels) -> mode="none", 0 alerts
    a_air = analyze_thermal_alerts({"fans_rpm": {"CPU A INTAKE": 1200, "CPU A EXHAUST": 1300}})
    assert a_air["pump_topology"]["mode"] == "none" and not a_air["alerts"]
    # (m) explicit target=0 on zero pump -> no PUMP_ZERO even in dual mode
    a_t0 = analyze_thermal_alerts({"fans_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 0}, "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 0}}, pump_mode="dual")
    assert not any(a["code"] == "PUMP_ZERO" for a in a_t0["alerts"])
    print("  [OK] 0/1/2-pump G5 topology & alert classifier verified (13 cases)")

    # 2c. Verify dynamic sw_vers parsing (10.5.8 + 10.8.5-OFC1)
    for exp_v, exp_b in [("10.5.8", "9L31a"), ("10.8.5", "12F45-OFC1")]:
        sample = f"ProductName:\tMac OS X\nProductVersion:\t{exp_v}\nBuildVersion:\t{exp_b}\n12:00 up 1 min, 1 user, load averages: 0.1 0.1 0.1\nhw.model: PowerMac11,2\nhw.memsize: 4831838208\n__OFC_NVRAM__\n__OFC_IOREG__\n"
        p_sw = parse_osx_ssh_telemetry(sample)
        assert p_sw["os_version"] == exp_v and p_sw["os_build"] == exp_b and p_sw["ram_mb"] == 4608
        assert f"{exp_v} [{exp_b}]" in _format_osx_label(p_sw)
    print("  [OK] Dynamic sw_vers parser verified (10.5.8 [9L31a] & 10.8.5 [12F45-OFC1])")

    # Spy on socket.create_connection to prove ZERO automatic TCP connects to port 23!
    probed_ports: List[int] = []
    orig_create_conn = socket.create_connection

    def _spy_create_conn(address: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            probed_ports.append(int(address[1]))
        except Exception:
            pass
        return orig_create_conn(address, *args, **kwargs)

    socket.create_connection = _spy_create_conn  # type: ignore[assignment]
    try:
        with tempfile.TemporaryDirectory() as td_s:
            td = pathlib.Path(td_s)
            fake_lock = td / "hud_pause.lock"
            fake_caps = td / "captures"
            fake_caps.mkdir()

            # Unbound dead UDP & SSH ports for Phase A (Offline + Control HTTP Server)
            s_tmp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s_tmp.bind(("127.0.0.1", 0))
            dead_udp_port = s_tmp.getsockname()[1]
            s_tmp.close()

            t_tmp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            t_tmp.bind(("127.0.0.1", 0))
            dead_ssh_port = t_tmp.getsockname()[1]
            t_tmp.close()

            # 3. Verify offline state + Control HTTP server (`/status`, `/focus`, idempotent handoff)
            root = tk.Tk()
            app = OFCMissionControlWindow(
                root,
                host="127.0.0.1",
                port=dead_udp_port,
                start_muted=True,
                start_volume=50,
                ctrl_port=0,
                ssh_port=dead_ssh_port,
                captures_dir=fake_caps,
                pause_lock_path=fake_lock,
                enable_ssh_exec=False,
                write_status_file=False,
            )
            root.update_idletasks()
            root.update()
            assert app.deck.muted is True, "Default must be muted"
            assert app.deck.volume_pct == 50, f"Default volume must be 50, got {app.deck.volume_pct}"
            assert not hasattr(app, "btn_track"), "btn_track must be removed"
            assert app.display_mode_var.get() == "auto", "Default display mode must be 'auto'"
            assert app.auto_vram_var.get() is False, "Auto-Stream VRAM must default to False"
            assert "Waiting for Target" in root.title(), f"Unexpected offline title: {root.title()}"
            assert "OFFLINE" in app.leds["udp"][1].get()
            assert all(fsv.get() == "--- RPM" for (_, _, _, _, fsv, _) in app.fan_bars.values())
            assert app.deck.set_volume(0) == 0 and app.deck.set_volume(100) == 100 and app.deck.set_volume(50) == 50

            assert app.ctrl_port is not None and app.ctrl_port > 0
            # 3b. Verify alert feed deduplication + single-pump UI note + warn->crit escalation
            base_osx = {
                "os_version": "10.8.5",
                "os_build": "12F45-OFC1",
                "temps_c": {"CPU A0 DIODE TEMP": 76.0, "CPU B0 DIODE TEMP": 40.0},
                "vcore_v": {"CPU A0 VCORE": 1.16, "CPU B0 VCORE": 1.16},
                "current_a": {"CPU A0 CORE CURRENT": 10.0, "CPU B0 CORE CURRENT": 9.8},
                "fans_rpm": {"CPU A PUMP": 3615, "CPU B PUMP": 0},
                "fans_target_rpm": {"CPU A PUMP": 3600, "CPU B PUMP": 3600},
            }
            app._update_telemetry_dashboard(base_osx, "MAC OS X 10.8.5 [12F45-OFC1]", "SSH-2.0-OpenSSH_5.2")
            assert "[0!]" not in app.core_matrix_vars["CPU B0:note"].get()
            assert "1-Pump" in app.card_delta_var.get()
            n_warm_1 = sum(1 for _, k, ln in app._event_feed if k == "alert" and "[CPU_A_WARM]" in ln)
            n_imb_1 = sum(1 for _, k, ln in app._event_feed if k == "alert" and "[CARD_IMBALANCE]" in ln)
            n_pump_1 = sum(1 for _, k, ln in app._event_feed if k == "alert" and "[PUMP_ZERO]" in ln)
            assert n_warm_1 == 1 and n_imb_1 == 1 and n_pump_1 == 0
            # Flip CARD_IMBALANCE off and back on — CPU_A_WARM must NOT re-log, and CARD_IMBALANCE must stay cooldown-suppressed!
            cool_a = dict(base_osx, temps_c={"CPU A0 DIODE TEMP": 76.0, "CPU B0 DIODE TEMP": 65.0})
            app._update_telemetry_dashboard(cool_a, "MAC OS X 10.8.5 [12F45-OFC1]", "SSH-2.0-OpenSSH_5.2")
            app._update_telemetry_dashboard(base_osx, "MAC OS X 10.8.5 [12F45-OFC1]", "SSH-2.0-OpenSSH_5.2")
            assert sum(1 for _, k, ln in app._event_feed if k == "alert" and "[CPU_A_WARM]" in ln) == 1
            assert sum(1 for _, k, ln in app._event_feed if k == "alert" and "[CARD_IMBALANCE]" in ln) == 1
            # Escalate CPU B to 80C while Pump B=0 -> PUMP_ZERO fires immediately!
            hot_b = dict(base_osx, temps_c={"CPU A0 DIODE TEMP": 76.0, "CPU B0 DIODE TEMP": 80.0})
            app._update_telemetry_dashboard(hot_b, "MAC OS X 10.8.5 [12F45-OFC1]", "SSH-2.0-OpenSSH_5.2")
            assert sum(1 for _, k, ln in app._event_feed if k == "alert" and "[PUMP_ZERO]" in ln) == 1
            assert "[0!]" in app.core_matrix_vars["CPU B0:note"].get()
            print("  [OK] Alert deduplication, cooldown & single-pump UI escalation verified")
            st = _http_json(f"http://127.0.0.1:{app.ctrl_port}/status", method="GET", timeout=1.0)
            assert st is not None and st["app"] == "ofc_mission_control" and st["version"] == APP_VERSION
            assert st["hud_paused"] is False
            assert (time.time() - st["worker_hb_ts"]) < 5.0 and (time.time() - st["ui_hb_ts"]) < 5.0
            assert try_handoff_existing_instance(restart=False, ctrl_port=app.ctrl_port) is True
            t_foc = time.monotonic() + 2.0
            while time.monotonic() < t_foc and app.focus_count < 1:
                root.update()
                time.sleep(0.05)
            assert app.focus_count >= 1, "POST /focus did not focus window"
            print(f"  [OK] Offline UI + HTTP control (:{app.ctrl_port} /status + /focus handoff) + volume (mmr={app.deck.last_waveout_mmr})")

            # 4. Verify Flight Recorder Live Mirror mode while fake hud_pause.lock is held (0 UDP packets!)
            fr_dir = fake_caps / "quad_of_flight_recorder_20261220_selftest"
            fr_dir.mkdir()
            fr_sum = {
                "phase": "phase1_udp_soak",
                "fast_samples": 42,
                "slow_samples": 11,
                "ofhb_packets": 9,
                "timeouts": 0,
                "ofhb_stall_alerts": 0,
                "ofhb_freeze_alerts": 0,
                "max_temp_c": 61.5,
                "last_fast": {
                    "here_hex": "0xFF834000",
                    "depth": 0,
                    "msr_hex": "0x0200B030",
                    "hid0_hex": "0x0000000000110C81",
                    "dec_hex": "0x00F01234",
                    "alarms_fired": 77,
                    "scom": {"cpu0_pcr": {"value_hex": "0x000000001234ABCD"}},
                },
                "last_slow": {
                    "smu_sat_ms": 14,
                    "smu_fans_ms": 9,
                    "sat_a": {"core0": {"temp_c": 58.2}, "core1": {"temp_c": 59.1}},
                    "sat_b": {"core0": {"temp_c": 60.0}, "core1": {"temp_c": 61.5}},
                    "fans": {
                        "CPU A PUMP": {"id": 0, "ok": True, "rpm": 1680},
                        "CPU B PUMP": {"id": 1, "ok": True, "rpm": 1710},
                        "CPU A INTAKE": {"id": 2, "ok": True, "rpm": 1240},
                    },
                },
                "last_ofhb": {"seq": 9, "alarms_fired": 80, "srr0_sym": "expect+0x1c"},
            }
            (fr_dir / "summary_latest.json").write_text(json.dumps(fr_sum), encoding="utf-8")
            fake_lock.write_text("g5_quad_of_flight_recorder pid=99999 ts=test", encoding="utf-8")

            t_fr = time.monotonic() + 3.0
            while time.monotonic() < t_fr and app.transport_mode != "flight_recorder":
                root.update()
                time.sleep(0.05)
            assert app.transport_mode == "flight_recorder", f"Expected flight_recorder, got {app.transport_mode}"
            assert "FLIGHT RECORDER ACTIVE" in app.leds["udp"][1].get()
            assert "58.2°C" in app.leds["cpu"][1].get() and "61.5°C" in app.adc_var.get()
            assert "expect+0x1c" in app.spr_vars["dec"].get()
            assert "1680 RPM" in app.fan_bars[0][4].get() and "1710 RPM" in app.fan_bars[1][4].get()
            assert app.pkt_total == 0, f"Must send 0 UDP packets in flight_recorder mode, sent {app.pkt_total}"
            st_fr = _http_json(f"http://127.0.0.1:{app.ctrl_port}/status", method="GET", timeout=1.0)
            assert st_fr is not None and st_fr["hud_paused"] is True, f"Expected hud_paused=True during lock: {st_fr}"
            fake_lock.unlink()
            print("  [OK] Flight Recorder live mirror mode verified (temps, PCR, SRR0, pumps, 0 HUD UDP pkts)")
            app._on_close()

            # 5. Verify mock SSH :22 banner detection when UDP is unreachable
            ssh_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            ssh_srv.bind(("127.0.0.1", 0))
            ssh_srv.listen(4)
            ssh_srv.settimeout(0.3)
            mock_ssh_port = ssh_srv.getsockname()[1]
            ssh_running = True

            def _ssh_loop() -> None:
                while ssh_running:
                    try:
                        conn, _ = ssh_srv.accept()
                        conn.sendall(b"SSH-2.0-OpenSSH_5.2\r\n")
                        conn.close()
                    except socket.timeout:
                        continue
                    except OSError:
                        break

            ssh_thr = threading.Thread(target=_ssh_loop, daemon=True)
            ssh_thr.start()
            try:
                root_ssh = tk.Tk()
                app_ssh = OFCMissionControlWindow(
                    root_ssh,
                    host="127.0.0.1",
                    port=dead_udp_port,
                    start_muted=True,
                    start_volume=50,
                    ctrl_port=None,
                    ssh_port=mock_ssh_port,
                    captures_dir=fake_caps,
                    pause_lock_path=fake_lock,
                    enable_ssh_exec=False,
                    write_status_file=False,
                )
                t_ssh = time.monotonic() + 6.0
                while time.monotonic() < t_ssh and app_ssh.transport_mode != "osx_ssh":
                    root_ssh.update()
                    time.sleep(0.05)
                assert app_ssh.transport_mode == "osx_ssh", f"Expected osx_ssh mode, got {app_ssh.transport_mode}"
                assert "MAC OS X" in app_ssh.leds["udp"][1].get() and "10.5.8" not in app_ssh.leds["udp"][1].get()
                assert "SSH-2.0-OpenSSH_5.2" in app_ssh.last_ssh_banner
                print("  [OK] Mock SSH :22 banner detection verified (dynamic MAC OS X / SSH-2.0-OpenSSH_5.2)")
                app_ssh._on_close()
            finally:
                ssh_running = False
                ssh_srv.close()
                ssh_thr.join(timeout=1.0)

            # 6. Verify live connection & dynamic discovery against simulated headless PowerMac11,2 G5 Quad
            mock = _MockQuadOFServer()
            mock.start()
            try:
                root2 = tk.Tk()
                app2 = OFCMissionControlWindow(
                    root2,
                    host="127.0.0.1",
                    port=mock.port,
                    start_muted=True,
                    start_volume=50,
                    ctrl_port=0,
                    ssh_port=dead_ssh_port,
                    captures_dir=fake_caps,
                    pause_lock_path=fake_lock,
                    enable_ssh_exec=False,
                    write_status_file=False,
                )
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline and (app2.poll_ok_count < 2 or "PowerMac11,2" not in root2.title()):
                    root2.update()
                    time.sleep(0.05)

                assert app2.poll_ok_count >= 2, f"Expected >=2 live telemetry polls, got {app2.poll_ok_count}"
                assert "PowerMac11,2" in root2.title(), f"Title missing PowerMac11,2: {root2.title()}"
                assert "4x PPC970MP" in app2.leds["cpu"][1].get(), f"CPU LED wrong: {app2.leds['cpu'][1].get()}"
                assert "2.50 GHz" in app2.leds["cpu"][1].get(), f"CPU GHz missing: {app2.leds['cpu'][1].get()}"
                assert "1.25G Bus" in app2.spr_vars["model"].get(), f"Bus label ambiguous: {app2.spr_vars['model'].get()}"
                assert "4,096 MB" in app2.spr_vars["dec"].get(), f"RAM wrong: {app2.spr_vars['dec'].get()}"
                assert "HEADLESS" in app2.leds["gpu"][1].get(), f"GPU LED should say HEADLESS: {app2.leds['gpu'][1].get()}"
                assert len(app2.fan_bars) == 4, f"Expected 4 active fan bars, got {len(app2.fan_bars)}"
                assert "1120 RPM" in app2.fan_bars[0][4].get() and "1450 RPM" in app2.fan_bars[3][4].get()
                assert f"Poll #{app2.poll_ok_count}" in app2.spr_vars["rtt"].get() or "LIVE" in app2.spr_vars["rtt"].get()
                assert not mock.forbidden_mmio_reads, f"Forbidden MMIO reads occurred on headless target: {mock.forbidden_mmio_reads}"
                assert not mock.stack_drift_events, f"Forth stack drift detected: {mock.stack_drift_events}"
                print(f"  [OK] PowerMac11,2 Quad discovery + {app2.poll_ok_count} polls + 0 stack drift + 0 MMIO reads!")

                # 7. Send command and verify stdout screen mirror updates
                app2._send_forth('" hello quad" type')
                t_cmd = time.monotonic() + 3.0
                while time.monotonic() < t_cmd and "hello quad" not in app2.of_screen.full_text():
                    root2.update()
                    time.sleep(0.05)
                scr_txt = app2.of_screen.full_text()
                assert '0 > " hello quad" type' in scr_txt and "hello quad" in scr_txt, "stdout screen did not capture command & reply"
                print("  [OK] OF stdout screen mirror rendered command + reply live (0 extra UDP packets)")

                # 8. Test Pop-Out maximizable window open, resize & close
                pop = app2.open_popout_display()
                root2.update()
                assert pop.winfo_exists()
                pop.geometry("1280x800")
                root2.update()
                app2._render_canvas(app2.popout_canvas, is_popout=True)
                pop_font_px = getattr(app2, "_popout_last_font_px", 0)
                assert pop_font_px >= 12, f"Expected pop-out font scaling >= 12px, got {pop_font_px}"
                app2.close_popout_display()
                root2.update()
                assert app2.popout_win is None
                print(f"  [OK] Pop-Out Display created, scaled ({pop_font_px}px font @ 1280x800), and closed cleanly!")

                # 8b. Verify Community Endpoints & 7 Builder Modules wiring (v2 schema + versioned items)
                ce = app2.load_community_endpoints()
                assert "patreon" in ce and "bug_report" in ce and "rom_upload" in ce, f"Missing community endpoints keys: {ce.keys()}"
                assert ce["patreon"].get("status") == "live", f"Expected live patreon status, got: {ce['patreon']}"
                mods = app2.load_mission_control_modules()
                assert len(mods) == 7, f"Expected 7 builder modules, got {len(mods)}"
                mod_cfg = json.loads((ROOT_DIR / "config" / "mission_control_modules.json").read_text(encoding="utf-8"))
                assert mod_cfg.get("schema_version") == 2 and mod_cfg.get("bundle_version") == "2.4.0"
                rom_mod = next(m for m in mods if m.get("id") == "rom_ripper")
                rom_titles = {it["path"]: it["title"] for it in rom_mod.get("items", [])}
                assert "BootROM + OF RAM + DeviceTree Live Ripper" in rom_titles.get("live_session/g5_live_rip.py", "")
                assert "Board-Wide NVM & Sensor EEPROM Ripper" in rom_titles.get("live_session/g5_rip_all_nvm.py", "")
                cwin = app2.open_community_modules_window()
                root2.update()
                assert cwin.winfo_exists()
                app2.close_community_modules_window()
                root2.update()
                assert app2.community_win is None
                print(f"  [OK] Community Endpoints (3) & Versioned Builder Modules v2.4.0 ({len(mods)}) panel opened and closed cleanly!")

                # 8c. Verify collapsible Display Mirror (collapsed by default) + Ops Deck + status payload
                assert app2.display_mirror_expanded is False, "Display mirror must start collapsed"
                st_p = app2._build_status_payload()
                assert st_p.get("display_mirror_expanded") is False
                assert hasattr(app2, "ops_deck_frame") and app2.ops_deck_frame.winfo_ismapped() in (0, 1)
                assert set(app2.svc_pills.keys()) == {"ssh", "ofclink", "telnet", "companion", "netboot", "tls_proxy"}
                assert app2.toggle_display_mirror(True) is True
                assert app2._build_status_payload().get("display_mirror_expanded") is True
                assert app2.toggle_display_mirror(False) is False
                print("  [OK] Collapsible OF Display Mirror + Remote Debugger & Live Ops Deck verified!")

                # 8d. Verify 10-Movement ChiptuneDeck (>= 42 min total cycle, fast non-blocking init)
                t_deck0 = time.monotonic()
                test_deck = ChiptuneDeck(start_muted=True, volume_pct=50, enable_playback=False)
                dt_deck = time.monotonic() - t_deck0
                assert dt_deck < 0.5, f"ChiptuneDeck init too slow: {dt_deck:.3f}s"
                assert test_deck.segment_count == 10
                assert test_deck.total_duration_sec >= 42.0 * 60.0, f"Suite too short: {test_deck.total_duration_sec/60:.2f}m"
                assert test_deck.movement_label().startswith("Mvt 1/10:")
                # Verify double-buffer slot invalidation when slot 0 is reused by Mvt 3
                test_deck._rendered_mvt[0] = test_deck.slot_paths[0]
                test_deck._slot_owner[0] = 0
                test_deck._invalidate_slot_unlocked(0, test_deck.slot_paths[0])
                assert 0 not in test_deck._rendered_mvt, "Overwritten slot must invalidate stale movement cache"
                nxt_lbl = test_deck.next_movement(play_now=False)
                assert nxt_lbl.startswith("Mvt 2/10:")
                test_deck.stop()
                print(f"  [OK] Multi-movement ChiptuneDeck verified ({test_deck.segment_count} mvts, {test_deck.total_duration_sec/60.0:.2f} min, init={dt_deck*1000:.1f}ms, slot-invalidation OK)!")

                # 8e. Verify Ops Deck JSON/log/NetBoot parsers + thermal guard block parser
                b_fmt = app2._format_bridge_status('{\n  "status": "playing",\n  "title": "Styropyro",\n  "vidplay_pid": 1234\n}')
                assert "playing" in b_fmt and "Styropyro" in b_fmt and "vidplay_pid=1234" in b_fmt, b_fmt
                tg_lk, tg_md, tg_sm = app2._parse_tguard_state(
                    "LOCK=0\nPANICS=3\n2026-12-23T04:45:08 CPU high 83.02C >= 80.0C (2/2) -> 1.25GHz (rc=0, hold>=20s)\n"
                    "2026-12-23T04:45:15 AIR_FANS frac=1.00 applied=2: #0:3999/4000\n"
                )
                assert tg_lk is False and tg_md == "1.25 GHz hold" and "Panics: 3" in tg_sm, (tg_lk, tg_md, tg_sm)
                hb_tmp = td / "nb_hb.json"
                hb_tmp.write_text(json.dumps({"hb_ts": time.time(), "bootp_requests": 7}), encoding="utf-8")
                nb_ok, nb_det = app2._probe_local_netboot(hb_tmp)
                assert nb_ok is True and nb_det == "req=7", (nb_ok, nb_det)
                # Ensure default hb_path=None works without NameError (Path imported!)
                _nb_def_ok, _nb_def_det = app2._probe_local_netboot()
                assert _nb_def_ok in (True, False, None)
                app2._set_svc_pill("ofclink", "OFC-Link :4242", False, "in OS X", standby=True)
                assert "STANDBY (in OS X)" in app2.svc_pills["ofclink"].cget("text")
                # Ensure toggle_mute returns immediately (<150 ms) with zero main-thread freeze
                t_mut0 = time.monotonic()
                test_deck.toggle_mute()
                test_deck.toggle_mute()
                dt_mut = time.monotonic() - t_mut0
                assert dt_mut < 0.15, f"Chiptune toggle_mute blocked main thread: {dt_mut:.3f}s"
                test_deck.stop()
                import importlib.util
                tg_spec = importlib.util.spec_from_file_location("ofc_tg_test", str(ROOT_DIR / "captures" / "ml_ppc_ofc1_build" / "ofc_thermal_guard.py"))
                tg_mod = importlib.util.module_from_spec(tg_spec)  # type: ignore[arg-type]
                tg_spec.loader.exec_module(tg_mod)  # type: ignore[union-attr]
                ioreg_sample = (
                    '+-o IOHWSensor <class IOHWSensor>\n  {\n    "current-value" = 5111808\n    "location" = "CPU A0 DIODE TEMP"\n    "type" = "temp"\n  }\n'
                    '+-o IOHWSensor <class IOHWSensor>\n  {\n    "current-value" = 6225920\n    "location" = "CPU A0 CORE CURRENT"\n    "type" = "current"\n  }\n'
                )
                assert abs(tg_mod.parse_max_cpu_c_from_ioreg(ioreg_sample) - 78.0) < 0.01
                # 8f. Verify offline clear + 1-core PowerMac12,1 dynamic telemetry + NetBoot standby pill
                app2._update_telemetry_dashboard(
                    {
                        "hw_model": "PowerMac12,1",
                        "hw_ncpu": 1,
                        "ram_mb": 1536,
                        "temps_c": {"CPU T-Diode": 62.5},
                        "vcore_v": {"CPU Voltage": 1.185},
                        "current_a": {"CPU Current": 14.2},
                        "fans_rpm": {"CPU Fan": 1800, "HDD Fan": 1400, "ODD Fan": 1100},
                        "fans_target_rpm": {},
                    },
                    "MAC OS X 10.5.8",
                    "SSH-2.0-OpenSSH_5.2",
                )
                assert app2.core_row_label_vars[0].get() == "CPU 0"
                assert app2.core_matrix_vars["CPU A0:temp"].get() == "62.5°C"
                assert "Single-CPU Air-Cooled (PowerMac12,1)" in app2.card_delta_var.get()
                assert "Pump" not in app2.card_delta_var.get()
                app2._clear_stale_target_telemetry("Target offline — telemetry cleared", clear_alerts_from_feed=True)
                assert app2.core_matrix_vars["CPU A0:temp"].get() == "---"
                assert app2.alert_banner_var.get() == "Target offline — telemetry cleared"
                assert all(e[1] != "alert" for e in app2._event_feed)
                nb_ok2, nb_det2, nb_tftp2, nb_reqs2 = app2._probe_local_netboot_detail(hb_tmp)
                assert nb_ok2 is True and nb_det2 == "req=7" and nb_tftp2 == 0 and nb_reqs2 == 7
                app2._set_svc_pill("netboot", "Host NetBoot :67/:69", True, "listening · req=0", standby=True)
                assert "STANDBY (listening · req=0)" in app2.svc_pills["netboot"].cget("text")
                # Also verify log initialization line has no unformatted braces
                assert "{ChiptuneDeck" not in app2.term.get("1.0", tk.END)
                print("  [OK] Ops Deck parsers (bridge JSON, thermal hold w/ AIR_FANS, NetBoot hb) + IOHWSensor block parser verified!")

                # Verify multi-target switching clears stale telemetry cleanly
                import ofc_targets as _ot_chk
                app2.targets_registry = _ot_chk.load_targets(_ot_chk.DEFAULT_EXAMPLE_PATH)
                assert app2.switch_target("imac-g5-isight") is True
                assert app2.host == "192.168.10.201" and app2.target_id == "imac-g5-isight"
                assert app2.core_matrix_vars["CPU A0:temp"].get() == "---"
                assert app2.switch_target("no-such-target") is False

                # Verify Windows SO_REUSEADDR disabled, restart argv preservation, and osx_ssh safe reboot dispatch
                if sys.platform == "win32":
                    assert ControlHTTPServer.allow_reuse_address is False, "SO_REUSEADDR must be False on win32"
                r_argv = app2._build_restart_argv()
                for flag in ("--host", "--port", "--ctrl-port", "--pump-mode", "--restart", "--volume"):
                    assert flag in r_argv, f"Missing {flag} in _build_restart_argv(): {r_argv}"
                assert str(app2.ctrl_port) in r_argv and app2.pump_mode in r_argv
                assert app2.btn_reboot_safe is not None

                reboot_calls: List[List[str]] = []

                def _mock_reboot_run(cmd_arg, **_kw):
                    reboot_calls.append(list(cmd_arg))
                    class _FakeProc:
                        returncode = 0
                        stdout = "[+] Thermal gate passed; reboot dispatched.\n"
                        stderr = ""
                    return _FakeProc()

                app2.transport_mode = "osx_ssh"
                app2._reboot_in_progress = False
                orig_find_key = globals()["find_ssh_key_path"]
                globals()["find_ssh_key_path"] = lambda: pathlib.Path("mock_key")
                try:
                    app2._run_osx_safe_reboot(runner=_mock_reboot_run)
                    t_rb = time.monotonic() + 2.0
                    while time.monotonic() < t_rb and app2._reboot_in_progress:
                        root2.update()
                        time.sleep(0.02)
                finally:
                    globals()["find_ssh_key_path"] = orig_find_key
                assert len(reboot_calls) == 1, f"Expected 1 safe reboot call, got {reboot_calls}"
                assert "ofc_safe_reboot.py" in reboot_calls[0][1] and "--execute" in reboot_calls[0]
                assert "--timeout-s" in reboot_calls[0]
                assert app2.cmd_queue.empty(), "osx_ssh reboot must NOT queue UDP reboot"
                print("  [OK] ControlHTTPServer win32 reuse guard, _build_restart_argv(), and osx_ssh safe-reboot dispatch verified!")

                # Test POST /shutdown via control server
                shut = _http_json(f"http://127.0.0.1:{app2.ctrl_port}/shutdown", method="POST", timeout=1.0)
                assert shut is not None and shut.get("ok") is True
                t_sh = time.monotonic() + 2.0
                while time.monotonic() < t_sh and app2.running:
                    root2.update()
                    time.sleep(0.05)
                assert app2.running is False, "POST /shutdown did not stop app cleanly"
                print("  [OK] Control server POST /shutdown stopped window cleanly")
            finally:
                mock.stop()
    finally:
        socket.create_connection = orig_create_conn  # type: ignore[assignment]

    # 9. Confirm ZERO background TCP connects ever targeted Telnet port 23!
    assert 23 not in probed_ports, f"FORBIDDEN automatic probe to Telnet port 23 detected: {probed_ports}"
    print(f"  [OK] Zero auto-probes to Telnet :23 verified (probed ports seen: {sorted(set(probed_ports))})")

    print(f"[SELFTEST OK] OFC Mission Control {APP_VERSION} passed 100% of assertions!")


def main() -> None:
    _ensure_stdio_streams()
    ap = argparse.ArgumentParser(description=f"OFC Mission Control {APP_VERSION} Live Multi-Transport HUD & Chiptune Deck")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--target", default=None, help="Target slug from ofc_targets registry (e.g. quad-g5, imac-g5-isight)")
    ap.add_argument("--targets-config", type=pathlib.Path, default=None, help="Optional targets JSON path")
    ap.add_argument("--ctrl-port", type=int, default=CTRL_PORT, help="Local HTTP control port (default: 4249)")
    ap.add_argument("--restart", action="store_true", help="Shut down existing instance before launching")
    ap.add_argument("--unmute", action="store_true", help="Start with chiptune audio enabled")
    ap.add_argument("--mute", action="store_true", help="No-op alias (muted is now the default)")
    ap.add_argument("--volume", type=int, default=50, help="Starting volume 0..100 (default: 50)")
    ap.add_argument(
        "--pump-mode",
        choices=("auto", "single", "dual"),
        default="auto",
        help="Delphi LCS pump detection mode: auto (default), single (1-pump G5), or dual (2-pump G5)",
    )
    ap.add_argument("--selftest", action="store_true", help="Run headless loopback verification suite and exit")
    args = ap.parse_args()

    try:
        if args.selftest:
            _run_selftest()
            return

        if try_handoff_existing_instance(restart=args.restart, ctrl_port=args.ctrl_port):
            return

        try:
            PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
        except Exception:
            pass

        reg_cli: Dict[str, Any] = {}
        eff_tid = args.target or ""
        eff_host = args.host
        eff_port = args.port
        eff_ssh_port = 22
        try:
            import ofc_targets
            reg_cli = ofc_targets.load_targets(args.targets_config)
            rtid, rinfo = ofc_targets.resolve_target(args.target, reg_cli, mutating=False)
            eff_tid = rtid
            if eff_host is None:
                eff_host = str(rinfo.get("ip") or "192.168.10.200")
            if eff_port is None:
                eff_port = int(rinfo.get("udp_port") or 4242)
            eff_ssh_port = int(rinfo.get("ssh_port") or 22)
        except Exception:
            if args.target or args.targets_config is not None:
                raise
        eff_host = eff_host or "192.168.10.200"
        eff_port = int(eff_port or 4242)

        start_muted = True if (args.mute or not args.unmute) else False
        root = tk.Tk()
        OFCMissionControlWindow(
            root,
            host=eff_host,
            port=eff_port,
            start_muted=start_muted,
            start_volume=max(0, min(100, args.volume)),
            ctrl_port=args.ctrl_port,
            ssh_port=eff_ssh_port,
            pump_mode=args.pump_mode,
            target_id=eff_tid,
            targets_registry=reg_cli if reg_cli else None,
            targets_config_path=args.targets_config,
        )
        root.mainloop()
    except Exception:
        tb = traceback.format_exc()
        _log_file_msg("FATAL UNCAUGHT EXCEPTION:\n" + tb)
        if not args.selftest:
            try:
                err_root = tk.Tk()
                err_root.withdraw()
                messagebox.showerror(
                    f"OFC Mission Control {APP_VERSION} Error",
                    f"Startup/runtime failure logged to:\n{LOG_FILE}\n\n{tb[-600:]}",
                )
                err_root.destroy()
            except Exception:
                pass
        raise


if __name__ == "__main__":
    main()
