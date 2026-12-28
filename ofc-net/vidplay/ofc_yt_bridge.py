#!/usr/bin/env python3
"""
ofc_yt_bridge.py v2.2.0 — Universal External Video Bridge for OFC-Net (Wave 16/17).

Primary YouTube resolver: /usr/local/bin/yt-dlp (2026.12.12) + local-file
/usr/local/bin/ffmpeg (6.1.2) `-nostdin -c copy -movflags +faststart` fast-mux
into /private/var/run/ofc_ram/yt_mux (when mounted with >= 380 MB free; else
stages .part/.f* in /private/var/tmp/ofc_yt_stage and moves finished .mp4 into
RAM_MUX_DIR if it fits or serves from /private/var/tmp/ofc_yt_mux).

IMPORTANT: On the Power Mac G5 / 10.8.5 target, /usr/local/bin/ffmpeg is built WITHOUT HTTPS
protocol support, so Python urllib.request (OpenSSL 3.6.5 TLS 1.3) downloads
streams into local temp .part files first and ffmpeg ONLY ever receives local paths.

Falls back to resolve_youtube_innertube() only if yt-dlp fails.
"""
from __future__ import annotations

import atexit
import errno
import glob
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import socketserver
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

VERSION = "2.3.0"

HOST = "127.0.0.1"
PORT = 4255
VIDPLAY_BIN = os.environ.get(
    "OFC_VIDPLAY_BIN", "/Applications/OFC-Net.app/Contents/MacOS/ofc-vidplay"
)
YTDLP_BIN = os.environ.get("OFC_YTDLP_BIN", "/usr/local/bin/yt-dlp")
FFMPEG_BIN = os.environ.get("OFC_FFMPEG_BIN", "/usr/local/bin/ffmpeg")
PROFILE_GLOB = os.path.expanduser("~/Library/Application Support/OFC-Net/Profiles/*/cookies.sqlite")
PROFILE_GLOB_FALLBACK = "/Users/*/Library/Application Support/OFC-Net/Profiles/*/cookies.sqlite"
YTDLP_CANDIDATES = (
    "/usr/local/bin/yt-dlp",
    "/opt/ofc_ports/bin/yt-dlp",
)
UA_DEFAULT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

RAMDISK_MOUNT = "/private/var/run/ofc_ram"
RAM_MUX_DIR = "/private/var/run/ofc_ram/yt_mux"
RAM_CK_DIR = "/private/var/run/ofc_ram/ck_tmp"
DISK_STAGE_DIR = "/private/var/tmp/ofc_yt_stage"
DISK_MUX_DIR = "/private/var/tmp/ofc_yt_mux"
ALLOWED_SAMPLE_PATH = "/tmp/ofc_test_sample.mp4"

MIN_MUX_FREE_BYTES = 128 * 1024 * 1024  # 128 MB
STAGE_FREE_THRESHOLD_BYTES = 380 * 1024 * 1024  # 380 MB
DISK_MUX_FALLBACK_MAX_BYTES = 1024 * 1024 * 1024  # 1 GB cap on disk fallback
YTDLP_MUX_TIMEOUT_S = 600
MUX_MAX_TOTAL_BYTES = 220 * 1024 * 1024  # Dynamically updated below via compute_mux_max_total_bytes()

MUX_FILENAME_RE = re.compile(r"^ofc_yt_[A-Za-z0-9_-]+_\d+\.mp4$")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

ALLOWED_CORS_ORIGINS = (
    "https://www.youtube.com",
    "https://m.youtube.com",
    "http://127.0.0.1",
)

_STATE_LOCK = threading.Lock()
_STATE: Dict[str, Any] = {
    "status": "idle",
    "source_url": None,
    "video_id": None,
    "title": None,
    "resolver": None,
    "mime": None,
    "width": None,
    "height": None,
    "started_at": None,
    "last_error": None,
    "vidplay_pid": None,
    "bytes_piped": 0,
    "last_stderr": [],
    "fallback_count": 0,
    "last_resolver": None,
}
_YTDLP_PROBE: Dict[str, Any] = {
    "ytdlp_ok": False,
    "ytdlp_bin": None,
    "ytdlp_version": None,
}
_WARM_YTDLP_LOCK = threading.Lock()
_WARM_YTDLP_OBJ: Any = None
_WARM_YTDLP_READY = False
_WARM_YTDLP_ERR: Optional[str] = None
_PREPARE_EVENTS_LOCK = threading.Lock()
_PREPARE_EVENTS: Dict[str, threading.Event] = {}


def _resolve_ytdlp_zipapp(ytdlp_path: Optional[str] = None) -> Optional[str]:
    """Return the actual yt-dlp zipapp path even when YTDLP_BIN is a #!/bin/sh wrapper."""
    import zipfile
    cands: List[str] = []
    for c in (ytdlp_path, YTDLP_BIN, "/usr/local/ofc/yt-dlp", *YTDLP_CANDIDATES):
        if c and c not in cands:
            cands.append(c)
    for cand in cands:
        if not os.path.isfile(cand):
            continue
        if zipfile.is_zipfile(cand):
            return cand
        try:
            if os.path.getsize(cand) < 4096:
                with open(cand, "r", encoding="utf-8", errors="ignore") as _fh:
                    txt = _fh.read()
                m = re.search(r"((?:/|[A-Za-z]:[\\/])\S*yt-dlp\S*)", txt)
                if m:
                    target = m.group(1).strip().strip('"').strip("'")
                    if os.path.isfile(target) and zipfile.is_zipfile(target):
                        return target
        except Exception:
            pass
    return None


def init_warm_ytdlp(ytdlp_path: Optional[str] = None) -> bool:
    """Import yt_dlp from the zipapp (/usr/local/ofc/yt-dlp) and cache a reusable YoutubeDL instance."""
    global _WARM_YTDLP_OBJ, _WARM_YTDLP_READY, _WARM_YTDLP_ERR
    cand = _resolve_ytdlp_zipapp(ytdlp_path)
    with _WARM_YTDLP_LOCK:
        if _WARM_YTDLP_READY and _WARM_YTDLP_OBJ is not None:
            return True
        try:
            if cand and cand not in sys.path:
                sys.path.insert(0, cand)
            import yt_dlp  # type: ignore
            _WARM_YTDLP_OBJ = yt_dlp.YoutubeDL({
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "skip_download": True,
                "socket_timeout": 15,
            })
            _WARM_YTDLP_READY = True
            _WARM_YTDLP_ERR = None
            return True
        except Exception as exc:
            _WARM_YTDLP_ERR = f"{cand or ytdlp_path or YTDLP_BIN}: {exc}"
            return False


def build_live_fmp4_cmd(
    v_input: str,
    a_input: str,
    ffmpeg_bin: str = FFMPEG_BIN,
) -> List[str]:
    """Build local-FIFO live fragmented MP4 remux command for instant <1s in-box streaming."""
    if v_input.startswith(("http://", "https://")) or a_input.startswith(("http://", "https://")):
        raise ValueError("Refusing to pass remote URL to ffmpeg (built without HTTPS)")
    return [
        ffmpeg_bin,
        "-nostdin",
        "-loglevel", "error",
        "-fflags", "+genpts",
        "-i", v_input,
        "-i", a_input,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c", "copy",
        "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "-f", "mp4",
        "pipe:1",
    ]


def pick_best_av_formats(
    info: dict,
    max_height: int = 480,
) -> Tuple[Optional[str], Optional[str], str, dict, Optional[str]]:
    """Select best <= max_height H.264 MP4 + AAC M4A (or progressive 18) from yt_dlp info dict."""
    title = str(info.get("title") or info.get("id") or "video")
    fmts = info.get("formats") or []
    prog = []
    vids = []
    auds = []
    for f in fmts:
        u = f.get("url")
        if not u or not str(u).startswith(("http://", "https://")):
            continue
        proto = str(f.get("protocol") or "").lower()
        if "m3u8" in proto or "dash" in proto:
            continue
        ext = str(f.get("ext") or "").lower()
        vc = str(f.get("vcodec") or "").lower()
        ac = str(f.get("acodec") or "").lower()
        h = int(f.get("height") or 0)
        if vc not in ("", "none") and ac not in ("", "none"):
            if ext == "mp4" and h <= max_height:
                prog.append(f)
        elif vc not in ("", "none") and ac == "none":
            if ext == "mp4" and ("avc1" in vc or "h264" in vc) and 0 < h <= max_height:
                vids.append(f)
        elif vc == "none" and ac not in ("", "none"):
            if ext in ("m4a", "mp4") and "mp4a" in ac:
                auds.append(f)

    def _ua(fobj: dict) -> str:
        hdrs = fobj.get("http_headers") or {}
        return str(hdrs.get("User-Agent") or UA_DEFAULT)

    vids.sort(key=lambda f: (int(f.get("height") or 0), int(f.get("tbr") or 0)), reverse=True)
    auds.sort(key=lambda f: (
        1 if "drc" in str(f.get("format_id") or "").lower() else 0,
        0 if str(f.get("format_id") or "") == "140" else (1 if str(f.get("format_id") or "") == "139" else 2),
        -int(f.get("abr") or f.get("tbr") or 0),
    ))
    prog.sort(key=lambda f: (int(f.get("height") or 0), 1 if str(f.get("format_id") or "") == "18" else 0), reverse=True)

    # Prefer split H.264 135/134 + AAC 140/139 (always gives 480p on modern YT) and fallback to progressive 18.
    if vids and auds:
        v = _pick_working_url(vids[:3], _ua(vids[0]))
        a = _pick_working_url(auds[:3], _ua(auds[0]))
        if v and a:
            return v["url"], a["url"], title, {
                "extractor": "ytdlp_warm",
                "itag": f"{v.get('format_id')}+{a.get('format_id')}",
                "mimeType": "video/mp4+audio/mp4",
                "width": v.get("width"),
                "height": v.get("height") or max_height,
                "ua": _ua(v),
                "audio_ua": _ua(a),
                "streamable_full": True,
            }, None
    if prog:
        p = _pick_working_url(prog[:3], _ua(prog[0]))
        if p:
            return p["url"], None, title, {
                "extractor": "ytdlp_warm",
                "itag": str(p.get("format_id")),
                "mimeType": "video/mp4",
                "width": p.get("width"),
                "height": p.get("height") or max_height,
                "ua": _ua(p),
                "streamable_full": True,
            }, None
    return None, None, title, {}, "no_working_h264_aac_format"


def resolve_fast_stream_urls(
    target_url: str,
    yt_id: Optional[str],
    max_height: int = 480,
) -> Tuple[Optional[str], Optional[str], Optional[str], dict, Optional[str]]:
    """Fast (~3s) URL-only resolver: warm in-process yt_dlp -> CLI yt-dlp -g -> InnerTube."""
    if _WARM_YTDLP_READY or init_warm_ytdlp():
        try:
            with _WARM_YTDLP_LOCK:
                ydl = _WARM_YTDLP_OBJ
                info = ydl.extract_info(target_url, download=False)
            if isinstance(info, dict):
                v_url, a_url, title, meta, err = pick_best_av_formats(info, max_height=max_height)
                if v_url:
                    with _STATE_LOCK:
                        _STATE["last_resolver"] = meta.get("extractor", "ytdlp_warm")
                    return v_url, a_url, title, meta, None
                last_err = err
            else:
                last_err = "warm_ytdlp_empty_info"
        except Exception as exc:
            last_err = f"warm_ytdlp:{exc}"
    else:
        last_err = _WARM_YTDLP_ERR or "warm_ytdlp_unavailable"

    s2, a2, t2, m2, e2 = resolve_video_with_fallback(target_url, yt_id, max_height=max_height)
    if s2:
        m2.setdefault("streamable_full", True)
        return s2, a2, t2, m2, None
    return None, None, None, {}, f"{last_err}; {e2}" if (last_err and e2) else (e2 or last_err)


def probe_ytdlp(candidates: Optional[List[str]] = None) -> Dict[str, Any]:
    """Probe candidate yt-dlp executables with `--version` and select the first working one."""
    global YTDLP_BIN
    raw_cands = candidates if candidates is not None else [YTDLP_BIN, *YTDLP_CANDIDATES]
    seen: Set[str] = set()
    ordered: List[str] = []
    for c in raw_cands:
        if not c or c in seen:
            continue
        seen.add(c)
        ordered.append(c)

    for cand in ordered:
        if not os.path.isfile(cand):
            continue
        try:
            proc = subprocess.run(
                [cand, "--version"],
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception:
            continue
        ver = (proc.stdout or "").strip().splitlines()
        if proc.returncode == 0 and ver and ver[0].strip():
            result = {
                "ytdlp_ok": True,
                "ytdlp_bin": cand,
                "ytdlp_version": ver[0].strip(),
            }
            _YTDLP_PROBE.update(result)
            YTDLP_BIN = cand
            return dict(result)

    result = {"ytdlp_ok": False, "ytdlp_bin": None, "ytdlp_version": None}
    _YTDLP_PROBE.update(result)
    return dict(result)


def build_health_payload() -> Dict[str, Any]:
    mux_dir = select_mux_dir()
    mux_cap = _refresh_mux_cap()
    with _STATE_LOCK:
        fallback_count = int(_STATE.get("fallback_count", 0))
        last_resolver = _STATE.get("last_resolver")
    return {
        "ok": True,
        "version": VERSION,
        "mode": "universal_all_sites_fastmux",
        "vidplay_exists": os.path.isfile(VIDPLAY_BIN),
        "ytdlp_exists": os.path.isfile(YTDLP_BIN),
        "ffmpeg_exists": os.path.isfile(FFMPEG_BIN),
        "ytdlp_ok": bool(_YTDLP_PROBE.get("ytdlp_ok", False)),
        "ytdlp_warm_ready": bool(_WARM_YTDLP_READY),
        "ytdlp_bin": _YTDLP_PROBE.get("ytdlp_bin") or YTDLP_BIN,
        "ytdlp_version": _YTDLP_PROBE.get("ytdlp_version"),
        "fallback_count": fallback_count,
        "last_resolver": last_resolver,
        "ffmpeg_bin": FFMPEG_BIN,
        "mux_dir": mux_dir,
        "disk_stage_dir": DISK_STAGE_DIR,
        "disk_mux_dir": DISK_MUX_DIR,
        "mux_max_total_bytes": mux_cap,
        "mux_timeout_s": YTDLP_MUX_TIMEOUT_S,
        "ramdisk_mounted": os.path.ismount(RAMDISK_MOUNT),
        "python": sys.version.split()[0],
    }


def build_status_payload() -> Dict[str, Any]:
    with _STATE_LOCK:
        snap = dict(_STATE)
    snap["ytdlp_ok"] = bool(_YTDLP_PROBE.get("ytdlp_ok", False))
    snap["ytdlp_bin"] = _YTDLP_PROBE.get("ytdlp_bin")
    snap["ytdlp_version"] = _YTDLP_PROBE.get("ytdlp_version")
    snap.setdefault("fallback_count", 0)
    snap.setdefault("last_resolver", None)
    return snap
_ACTIVE_PROC: Optional[subprocess.Popen] = None
_ACTIVE_STOP_EVENT: Optional[threading.Event] = None
# Per-session temp file tracking (keyed by session token id) — avoids cross-session unlink races.
_SESSION_TMP_FILES: Dict[int, Set[str]] = {}
_STREAM_CACHE: Dict[str, Dict[str, Any]] = {}
_STREAM_CACHE_TTL_S = 1200
FAILED_CACHE_TTL_S = 15
DEFAULT_YTDLP_CLIENTS = ""  # Live-verified HTTP 206 winner on yt-dlp 2026.12.12 (cookie-less default client).
FALLBACK_YTDLP_CLIENTS = "android_vr,web_safari"
_MUX_LOCKS_GUARD = threading.Lock()
_MUX_LOCKS: Dict[str, threading.Lock] = {}

MEDIA_EXTS = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".ogv", ".ogg", ".mp3")
SEEKABLE_EXTS = (".mp4", ".mov", ".m4v")
_safe_max = 512 * 1024 * 1024
try:
    MAX_BUFFER_BYTES = max(1024 * 1024, int(os.environ.get("OFC_MAX_BUFFER_BYTES", str(_safe_max))))
except (TypeError, ValueError):
    MAX_BUFFER_BYTES = _safe_max


def _get_mux_lock(path: str) -> threading.Lock:
    with _MUX_LOCKS_GUARD:
        lk = _MUX_LOCKS.get(path)
        if lk is None:
            lk = threading.Lock()
            _MUX_LOCKS[path] = lk
        return lk


def _register_session_tmp(session_id: int, path: str) -> None:
    with _STATE_LOCK:
        _SESSION_TMP_FILES.setdefault(session_id, set()).add(path)


def _cleanup_session_tmp(session_id: int, path: Optional[str] = None) -> None:
    paths: List[str] = []
    with _STATE_LOCK:
        bucket = _SESSION_TMP_FILES.get(session_id)
        if bucket is None:
            return
        if path is not None:
            bucket.discard(path)
            paths.append(path)
            if not bucket:
                _SESSION_TMP_FILES.pop(session_id, None)
        else:
            paths = list(bucket)
            _SESSION_TMP_FILES.pop(session_id, None)
    for p in paths:
        if p and os.path.exists(p):
            try:
                os.unlink(p)
            except OSError:
                pass


def _cleanup_all_session_tmps_locked() -> List[str]:
    all_paths: List[str] = []
    for bucket in _SESSION_TMP_FILES.values():
        all_paths.extend(bucket)
    _SESSION_TMP_FILES.clear()
    return all_paths


def allowed_cors_origin(origin: Optional[str]) -> Optional[str]:
    """Return origin if it matches the strict CORS allowlist, else None."""
    if not origin:
        return None
    o = origin.strip()
    if o in ALLOWED_CORS_ORIGINS:
        return o
    try:
        p = urllib.parse.urlparse(o)
    except Exception:
        return None
    if p.scheme == "http" and p.hostname == "127.0.0.1" and p.path in ("", "/"):
        try:
            port = p.port
        except ValueError:
            return None
        if port is None or (1 <= port <= 65535):
            if (f"http://127.0.0.1:{port}" == o) if port is not None else ("http://127.0.0.1" == o):
                return o
    return None


def normalize_video_key(vid: str, raw_url: str) -> str:
    v = (vid or "").strip()
    if v:
        return v
    u = (raw_url or "").strip()
    yt_id = extract_youtube_id(u)
    return yt_id or u


def make_cache_key(key: str, max_height: int) -> str:
    return f"{key}|{int(max_height)}"


def make_mux_filename(vid_or_url: str, max_height: int) -> str:
    raw = (vid_or_url or "").strip()
    if YOUTUBE_ID_RE.match(raw):
        safe_id = raw
    else:
        safe_id = hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:12]
    return f"ofc_yt_{safe_id}_{int(max_height)}.mp4"


def _evict_expired_stream_cache_locked(now_t: Optional[float] = None) -> int:
    if now_t is None:
        now_t = time.time()
    expired = []
    for k, v in _STREAM_CACHE.items():
        age = now_t - float(v.get("ts") or 0.0)
        is_failed = (not v.get("ready")) and (not v.get("pending")) and bool(v.get("error"))
        ttl = FAILED_CACHE_TTL_S if is_failed else _STREAM_CACHE_TTL_S
        if age >= ttl:
            expired.append(k)
    for k in expired:
        _STREAM_CACHE.pop(k, None)
    return len(expired)


def _lookup_stream_cache(
    key: str,
    max_height: int,
    allow_any_height: bool = False,
) -> Optional[Tuple[str, Dict[str, Any]]]:
    ck = make_cache_key(key, max_height)
    now_t = time.time()
    with _STATE_LOCK:
        _evict_expired_stream_cache_locked(now_t)
        ent = _STREAM_CACHE.get(ck)
        if ent is not None:
            return ck, dict(ent)
        if allow_any_height:
            prefix = f"{key}|"
            best_k = None
            best_ent = None
            best_ts = -1.0
            for k, v in _STREAM_CACHE.items():
                if k.startswith(prefix) and v.get("ready"):
                    ts = float(v.get("ts") or 0.0)
                    if ts > best_ts:
                        best_ts = ts
                        best_k = k
                        best_ent = dict(v)
            if best_k is not None and best_ent is not None:
                return best_k, best_ent
    return None


def _dir_free_bytes(path: str) -> int:
    try:
        st = os.statvfs(path)
        return int(st.f_bavail) * int(st.f_frsize)
    except Exception:
        return 0


def _dir_total_bytes(path: str) -> int:
    try:
        st = os.statvfs(path)
        return int(st.f_blocks) * int(st.f_frsize)
    except Exception:
        return 0


def compute_mux_max_total_bytes(
    mux_dir: str = RAM_MUX_DIR,
    ramdisk_total_override: Optional[int] = None,
) -> int:
    """Compute LRU cap: max(220 MB, 72% of ramdisk total) on ofc_ram, else capped on disk."""
    if ramdisk_total_override is not None:
        return max(220 * 1024 * 1024, int(ramdisk_total_override * 0.72))
    try:
        real_mux = os.path.realpath(mux_dir)
        real_ram = os.path.realpath(RAMDISK_MOUNT)
        on_ram = (real_mux == real_ram or real_mux.startswith(real_ram + os.sep)) and os.path.ismount(RAMDISK_MOUNT)
    except Exception:
        on_ram = False
    if on_ram:
        ramdisk_total = _dir_total_bytes(mux_dir)
        return max(220 * 1024 * 1024, int(ramdisk_total * 0.72))
    disk_total = _dir_total_bytes(mux_dir)
    if disk_total > 0:
        return max(220 * 1024 * 1024, min(DISK_MUX_FALLBACK_MAX_BYTES, int(disk_total * 0.10)))
    return 220 * 1024 * 1024


def _move_file_safe(src: str, dst: str) -> None:
    """Move file across filesystems safely via temp copy + atomic replace."""
    try:
        os.replace(src, dst)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    dst_dir = os.path.dirname(os.path.abspath(dst))
    os.makedirs(dst_dir, exist_ok=True)
    fd, tmp_dst = tempfile.mkstemp(prefix=".ofc_mv_", dir=dst_dir)
    os.close(fd)
    try:
        shutil.copy2(src, tmp_dst)
        os.replace(tmp_dst, dst)
        tmp_dst = None
    finally:
        if tmp_dst and os.path.exists(tmp_dst):
            try:
                os.unlink(tmp_dst)
            except OSError:
                pass
    try:
        os.unlink(src)
    except OSError:
        pass


def choose_stage_and_dest_dirs(
    ram_mux_dir: str = RAM_MUX_DIR,
    disk_stage_dir: str = DISK_STAGE_DIR,
    disk_mux_dir: str = DISK_MUX_DIR,
    threshold_bytes: int = STAGE_FREE_THRESHOLD_BYTES,
    ram_free_override: Optional[int] = None,
) -> Tuple[str, str, bool]:
    """Return (stage_dir, primary_dest_dir, used_disk_stage)."""
    ram_ok = False
    ram_free = 0
    if ram_free_override is not None:
        ram_ok = True
        ram_free = ram_free_override
    elif os.path.isdir(ram_mux_dir) and (ram_mux_dir != RAM_MUX_DIR or os.path.ismount(RAMDISK_MOUNT)):
        ram_ok = True
        ram_free = _dir_free_bytes(ram_mux_dir)
    if ram_ok and ram_free >= threshold_bytes:
        return ram_mux_dir, ram_mux_dir, False
    if ram_ok:
        return disk_stage_dir, ram_mux_dir, True
    return disk_stage_dir, disk_mux_dir, True


def _refresh_mux_cap() -> int:
    global MUX_MAX_TOTAL_BYTES
    MUX_MAX_TOTAL_BYTES = compute_mux_max_total_bytes(RAM_MUX_DIR)
    return MUX_MAX_TOTAL_BYTES


_refresh_mux_cap()


def select_cookie_tmp_dir(
    ram_ck_dir: str = RAM_CK_DIR,
    fallback_dir: Optional[str] = None,
) -> str:
    if os.path.isdir(ram_ck_dir):
        if ram_ck_dir != RAM_CK_DIR or os.path.ismount(RAMDISK_MOUNT):
            return ram_ck_dir
    return fallback_dir or tempfile.gettempdir()


def select_mux_dir(
    ram_mux_dir: str = RAM_MUX_DIR,
    fallback_dir: Optional[str] = None,
    min_free_bytes: int = MIN_MUX_FREE_BYTES,
) -> str:
    if os.path.isdir(ram_mux_dir):
        if ram_mux_dir != RAM_MUX_DIR or os.path.ismount(RAMDISK_MOUNT):
            if _dir_free_bytes(ram_mux_dir) >= min_free_bytes:
                return ram_mux_dir
    if fallback_dir:
        return fallback_dir
    return DISK_MUX_DIR


def lru_evict_mux_dir(
    mux_dir: str,
    max_total_bytes: Optional[int] = None,
    protect_paths: Optional[Set[str]] = None,
) -> List[str]:
    """Evict oldest ofc_yt_*.mp4 files until total size <= max_total_bytes."""
    if max_total_bytes is None:
        max_total_bytes = compute_mux_max_total_bytes(mux_dir)
    protected = {os.path.realpath(p) for p in (protect_paths or set()) if p}
    entries: List[Tuple[float, int, str]] = []
    total = 0
    try:
        names = os.listdir(mux_dir)
    except OSError:
        return []
    for name in names:
        if not MUX_FILENAME_RE.match(name):
            continue
        full = os.path.join(mux_dir, name)
        try:
            st = os.stat(full)
        except OSError:
            continue
        if not os.path.isfile(full):
            continue
        total += st.st_size
        entries.append((st.st_mtime, st.st_size, full))
    if total <= max_total_bytes:
        return []
    entries.sort(key=lambda item: item[0])  # oldest mtime first
    evicted: List[str] = []
    for _mtime, sz, full in entries:
        if total <= max_total_bytes:
            break
        if os.path.realpath(full) in protected:
            continue
        try:
            os.unlink(full)
            total -= sz
            evicted.append(full)
        except OSError:
            pass
    return evicted


def is_allowed_local_stream_path(
    path: str,
    extra_mux_dirs: Tuple[str, ...] = (),
) -> bool:
    """Allow ONLY /tmp/ofc_test_sample.mp4 and managed ofc_yt_*.mp4 mux files."""
    if not path:
        return False
    try:
        real = os.path.realpath(path)
    except Exception:
        return False
    if real == os.path.realpath(ALLOWED_SAMPLE_PATH):
        return True
    base = os.path.basename(real)
    if not MUX_FILENAME_RE.match(base):
        return False
    parent = os.path.realpath(os.path.dirname(real))
    allowed_dirs = {
        os.path.realpath(d)
        for d in (RAM_MUX_DIR, DISK_MUX_DIR, "/tmp", "/private/tmp", tempfile.gettempdir()) + tuple(extra_mux_dirs)
        if d
    }
    return parent in allowed_dirs


def parse_http_range(range_header: Optional[str], total_size: int) -> Tuple[int, int, int]:
    """Parse RFC-7233 single byte Range header -> (status_code, start, end).

    Supports:
      - bytes=A-B   (closed)
      - bytes=A-    (open-ended)
      - bytes=-N    (suffix)
    Returns (416, 0, -1) when unsatisfiable.
    """
    if total_size < 0:
        return 416, 0, -1
    if not range_header:
        if total_size == 0:
            return 200, 0, -1
        return 200, 0, total_size - 1
    rh = range_header.strip()
    if not rh.lower().startswith("bytes="):
        return (200, 0, total_size - 1) if total_size > 0 else (200, 0, -1)
    spec = rh[6:].strip()
    if "," in spec:
        # Multi-range unsupported; serve full entity per RFC 7233.
        return (200, 0, total_size - 1) if total_size > 0 else (200, 0, -1)
    m = re.match(r"^(\d*)-(\d*)$", spec)
    if not m:
        return 416, 0, -1
    s_s, e_s = m.group(1), m.group(2)
    if not s_s and not e_s:
        return 416, 0, -1
    if total_size == 0:
        return 416, 0, -1
    if not s_s and e_s:
        # Suffix range: bytes=-N
        suffix_len = int(e_s)
        if suffix_len <= 0:
            return 416, 0, -1
        start = max(0, total_size - suffix_len)
        end = total_size - 1
        return 206, start, end
    start = int(s_s)
    if start >= total_size:
        return 416, 0, -1
    if e_s:
        end = min(total_size - 1, int(e_s))
        if start > end:
            return 416, 0, -1
    else:
        end = total_size - 1
    return 206, start, end


def export_netscape_cookies(tmp_dir: Optional[str] = None) -> Optional[str]:
    """Read-only copy of OFC-Net cookies.sqlite -> temporary Netscape cookies.txt for yt-dlp."""
    matches = sorted(glob.glob(PROFILE_GLOB))
    if not matches:
        return None
    ck_dir = tmp_dir or select_cookie_tmp_dir()
    src = matches[0]
    tmp_db = None
    tmp_txt = None
    try:
        fd_db, tmp_db = tempfile.mkstemp(prefix="ofc_ck_", suffix=".sqlite", dir=ck_dir)
        os.close(fd_db)
        shutil.copy2(src, tmp_db)
        if os.path.isfile(src + "-wal"):
            shutil.copy2(src + "-wal", tmp_db + "-wal")
        if os.path.isfile(src + "-shm"):
            shutil.copy2(src + "-shm", tmp_db + "-shm")
        conn = sqlite3.connect(tmp_db)
        try:
            cur = conn.cursor()
            cur.execute("SELECT host, isDomain, path, isSecure, expiry, name, value FROM moz_cookies")
            rows = cur.fetchall()
        finally:
            conn.close()
        fd_txt, tmp_txt = tempfile.mkstemp(prefix="ofc_ck_", suffix=".txt", dir=ck_dir)
        with os.fdopen(fd_txt, "w", encoding="utf-8") as out:
            out.write("# Netscape HTTP Cookie File\n")
            for host, is_dom, path, is_sec, expiry, name, value in rows:
                out.write(
                    f"{host}\t{'TRUE' if is_dom else 'FALSE'}\t{path or '/'}\t"
                    f"{'TRUE' if is_sec else 'FALSE'}\t{int(expiry or 0)}\t{name}\t{value}\n"
                )
        return tmp_txt
    except Exception:
        if tmp_txt and os.path.exists(tmp_txt):
            try:
                os.unlink(tmp_txt)
            except OSError:
                pass
        return None
    finally:
        for p in (tmp_db, (tmp_db + "-wal") if tmp_db else None, (tmp_db + "-shm") if tmp_db else None):
            if p and os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass


def _safe_int(raw: str, default: int, lo: int, hi: int) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, val))


def is_direct_media_url(url: str) -> bool:
    if url.startswith("file://"):
        path = urllib.parse.unquote(urllib.parse.urlparse(url).path).lower()
        return any(path.endswith(ext) for ext in MEDIA_EXTS)
    if os.path.isfile(url):
        return url.lower().endswith(MEDIA_EXTS)
    path = urllib.parse.urlparse(url).path.lower()
    return any(path.endswith(ext) for ext in MEDIA_EXTS)


def extract_youtube_id(url: str) -> Optional[str]:
    try:
        p = urllib.parse.urlparse(url)
        host = (p.hostname or "").lower()
        if host.endswith("youtu.be"):
            vid = p.path.strip("/").split("/")[0]
            return vid if YOUTUBE_ID_RE.match(vid) else None
        if "youtube.com" in host:
            qs = urllib.parse.parse_qs(p.query)
            v = (qs.get("v") or [""])[0]
            if YOUTUBE_ID_RE.match(v):
                return v
            m = re.match(r"^/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})", p.path)
            if m:
                return m.group(1)
    except Exception:
        pass
    return None


def _probe_stream_url(url: str, ua: str, clen: int = 0, timeout: int = 4) -> Tuple[bool, bool]:
    """Probe CDN URL at offset 0 and (if >2.2MB) offset 2MB to detect 1-2MB HTTP 403 caps."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": ua, "Range": "bytes=0-2047"},
        )
        total = int(clen or 0)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            cr = resp.headers.get("Content-Range") or ""
            resp.read(64)
            if status not in (200, 206):
                return False, False
            if total <= 0 and "/" in cr:
                tail = cr.rsplit("/", 1)[1].strip()
                if tail.isdigit():
                    total = int(tail)
        if total > 2200000:
            req2 = urllib.request.Request(
                url,
                headers={"User-Agent": ua, "Range": "bytes=2097152-2099199"},
            )
            try:
                with urllib.request.urlopen(req2, timeout=timeout) as resp2:
                    status2 = getattr(resp2, "status", 200)
                    resp2.read(64)
                    return True, (status2 in (200, 206))
            except Exception:
                return True, False
        return True, True
    except Exception:
        return False, False


def _pick_working_url(cands: List[dict], ua: str) -> Optional[dict]:
    fallback = None
    for f in cands:
        u = f.get("url")
        clen = int(f.get("contentLength") or 0)
        if not u:
            continue
        ok0, ok_full = _probe_stream_url(u, ua, clen=clen)
        if ok0 and ok_full:
            f["_streamable_full"] = True
            return f
        if ok0 and fallback is None:
            f["_streamable_full"] = False
            fallback = f
    return fallback


def _audio_sort_key(f: dict) -> tuple:
    at = f.get("audioTrack") or {}
    at_str = json.dumps(at).lower() if isinstance(at, dict) else str(at).lower()
    is_drc = bool(f.get("isDrc")) or ("drc" in at_str) or ("drc" in str(f.get("mimeType") or "").lower())
    is_orig = ("original" in at_str) or bool(at.get("audioIsDefault") if isinstance(at, dict) else False)
    itag = int(f.get("itag") or 0)
    itag_rank = 0 if itag == 140 else (1 if itag == 139 else 2)
    return (1 if is_drc else 0, 0 if is_orig else 1, itag_rank, -int(f.get("bitrate") or 0))


def build_ytdlp_mux_cmd(
    target_url: str,
    output_template: str,
    max_height: int = 480,
    cookie_file: Optional[str] = None,
    ytdlp_bin: str = YTDLP_BIN,
    ffmpeg_bin: str = FFMPEG_BIN,
    player_clients: Optional[str] = DEFAULT_YTDLP_CLIENTS,
) -> List[str]:
    """Build native yt-dlp download + local ffmpeg faststart merge command (zero HTTPS in ffmpeg, zero 403s)."""
    fmt = f"bestvideo[height<={int(max_height)}][vcodec^=avc1]+bestaudio[acodec^=mp4a]/135+140/134+140/18"
    cmd = [
        ytdlp_bin,
        "--no-warnings",
        "--no-playlist",
        "--no-mtime",
        "--ffmpeg-location", ffmpeg_bin,
        "-f", fmt,
        "--merge-output-format", "mp4",
        "--postprocessor-args", "Merger+ffmpeg_i1:-nostdin",
        "--postprocessor-args", "Merger+ffmpeg_o:-movflags +faststart",
        "-o", output_template,
    ]
    if player_clients and extract_youtube_id(target_url):
        cmd += ["--extractor-args", f"youtube:player_client={player_clients}"]
    if cookie_file:
        cmd += ["--cookies", cookie_file]
    cmd.append(target_url)
    return cmd


def download_and_mux_with_ytdlp(
    target_url: str,
    key: str,
    max_height: int = 480,
    mux_dir: Optional[str] = None,
    ytdlp_bin: str = YTDLP_BIN,
    ffmpeg_bin: str = FFMPEG_BIN,
    timeout: int = YTDLP_MUX_TIMEOUT_S,
) -> Tuple[Optional[str], Optional[str]]:
    """Primary path: yt-dlp downloads HTTPS streams natively + invokes local ffmpeg -nostdin +faststart.

    When RAM_MUX_DIR free space < 380 MB, temporary .part/.f* downloads are staged in
    /private/var/tmp/ofc_yt_stage and the finished faststart .mp4 is moved into RAM_MUX_DIR
    if it fits, else served cleanly from /private/var/tmp/ofc_yt_mux.
    """
    if not os.path.isfile(ytdlp_bin):
        return None, f"yt-dlp not found at {ytdlp_bin}"
    if not os.path.isfile(ffmpeg_bin):
        return None, f"ffmpeg not found at {ffmpeg_bin}"
    fname = make_mux_filename(key, max_height)
    if mux_dir is not None:
        stage_dir = mux_dir
        dest_dir = mux_dir
        used_disk_stage = False
    else:
        stage_dir, dest_dir, used_disk_stage = choose_stage_and_dest_dirs()
        # Reuse existing finished mux in either RAM_MUX_DIR or DISK_MUX_DIR
        for check_dir in (RAM_MUX_DIR, DISK_MUX_DIR):
            cand = os.path.join(check_dir, fname)
            if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                try:
                    os.utime(cand, None)
                except OSError:
                    pass
                return cand, None

    os.makedirs(stage_dir, exist_ok=True)
    os.makedirs(dest_dir, exist_ok=True)
    lock_key = os.path.join(dest_dir, fname)
    lk = _get_mux_lock(lock_key)
    with lk:
        existing_dest = os.path.join(dest_dir, fname)
        if os.path.isfile(existing_dest) and os.path.getsize(existing_dest) > 0:
            try:
                os.utime(existing_dest, None)
            except OSError:
                pass
            return existing_dest, None

        sess_token = object()
        sess_id = id(sess_token)
        stamp = f"{os.getpid()}_{int(time.time() * 1000)}"
        tmp_prefix = f".{fname}.{stamp}"
        out_tmpl = os.path.join(stage_dir, f"{tmp_prefix}.%(ext)s")
        tmp_mp4 = os.path.join(stage_dir, f"{tmp_prefix}.mp4")
        cookie_file = export_netscape_cookies()
        if cookie_file:
            _register_session_tmp(sess_id, cookie_file)
        _register_session_tmp(sess_id, tmp_mp4)
        is_yt = bool(extract_youtube_id(target_url))
        # Cookie-less android_vr/tv/web_safari first for YouTube (avoids SABR/PO-token 403 from visitor cookies).
        attempts: List[Tuple[Optional[str], Optional[str]]] = (
            [
                (DEFAULT_YTDLP_CLIENTS, None),
                (FALLBACK_YTDLP_CLIENTS, None),
                (DEFAULT_YTDLP_CLIENTS, cookie_file),
            ]
            if is_yt
            else [(None, cookie_file)]
        )
        if is_yt and not cookie_file:
            attempts = attempts[:2]
        try:
            last_err = ""
            ok_rc = False
            for clients_arg, ck_arg in attempts:
                cmd = build_ytdlp_mux_cmd(
                    target_url,
                    out_tmpl,
                    max_height=max_height,
                    cookie_file=ck_arg,
                    ytdlp_bin=ytdlp_bin,
                    ffmpeg_bin=ffmpeg_bin,
                    player_clients=clients_arg,
                )
                p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
                if p.returncode == 0:
                    ok_rc = True
                    break
                last_err = (p.stderr or p.stdout or f"yt-dlp rc={p.returncode}").strip()[-400:]
            if not ok_rc:
                return None, last_err or "yt-dlp mux failed"
            if not (os.path.isfile(tmp_mp4) and os.path.getsize(tmp_mp4) > 0):
                # Look for any single completed media file matching prefix (exclude .part/.ytdl)
                candidates = [
                    fp for fp in glob.glob(os.path.join(stage_dir, f"{tmp_prefix}.*"))
                    if os.path.isfile(fp)
                    and fp.lower().endswith(MEDIA_EXTS)
                    and os.path.getsize(fp) > 0
                ]
                if not candidates:
                    return None, "yt-dlp produced no output mp4"
                tmp_mp4 = candidates[0]
            try:
                os.utime(tmp_mp4, None)
            except OSError:
                pass

            final_dir = dest_dir
            if mux_dir is None and used_disk_stage:
                mp4_sz = os.path.getsize(tmp_mp4)
                ram_cap = compute_mux_max_total_bytes(RAM_MUX_DIR)
                if mp4_sz <= ram_cap and os.path.isdir(RAM_MUX_DIR) and os.path.ismount(RAMDISK_MOUNT):
                    # Try making room via LRU eviction only when the file actually fits in ram_cap
                    if _dir_free_bytes(RAM_MUX_DIR) < mp4_sz + 16 * 1024 * 1024:
                        lru_evict_mux_dir(RAM_MUX_DIR, max_total_bytes=max(0, ram_cap - mp4_sz))
                    if _dir_free_bytes(RAM_MUX_DIR) >= mp4_sz + 16 * 1024 * 1024:
                        final_dir = RAM_MUX_DIR
                    else:
                        final_dir = DISK_MUX_DIR
                else:
                    final_dir = DISK_MUX_DIR

            os.makedirs(final_dir, exist_ok=True)
            final_path = os.path.join(final_dir, fname)
            try:
                _move_file_safe(tmp_mp4, final_path)
            except OSError as mv_exc:
                if mv_exc.errno == errno.ENOSPC and mux_dir is None and final_dir == RAM_MUX_DIR:
                    final_dir = DISK_MUX_DIR
                    os.makedirs(final_dir, exist_ok=True)
                    final_path = os.path.join(final_dir, fname)
                    _move_file_safe(tmp_mp4, final_path)
                else:
                    raise
            lru_evict_mux_dir(final_dir, max_total_bytes=compute_mux_max_total_bytes(final_dir), protect_paths={final_path})
            return final_path, None
        except Exception as exc:
            return None, str(exc)
        finally:
            for leftover in glob.glob(os.path.join(stage_dir, f"{tmp_prefix}.*")):
                if os.path.isfile(leftover):
                    try:
                        os.unlink(leftover)
                    except OSError:
                        pass
            _cleanup_session_tmp(sess_id)


def build_ytdlp_cmd(
    target_url: str,
    max_height: int = 480,
    cookie_file: Optional[str] = None,
    ytdlp_bin: str = YTDLP_BIN,
    player_clients: Optional[str] = DEFAULT_YTDLP_CLIENTS,
) -> List[str]:
    fmt = f"bestvideo[height<={int(max_height)}][vcodec^=avc1]+bestaudio[acodec^=mp4a]/135+140/134+140/18"
    cmd = [ytdlp_bin, "--no-warnings", "--no-playlist", "-f", fmt, "-g"]
    if player_clients and extract_youtube_id(target_url):
        cmd += ["--extractor-args", f"youtube:player_client={player_clients}"]
    if cookie_file:
        cmd += ["--cookies", cookie_file]
    cmd.append(target_url)
    return cmd


def resolve_with_ytdlp(
    target_url: str,
    max_height: int = 480,
    ytdlp_bin: str = YTDLP_BIN,
) -> Tuple[Optional[str], Optional[str], Optional[str], dict, Optional[str]]:
    """Primary resolver via /usr/local/bin/yt-dlp `-g` -> (v_url, a_url, title, meta, err)."""
    if not os.path.isfile(ytdlp_bin):
        return None, None, None, {}, f"yt-dlp not found at {ytdlp_bin}"
    cookie_file = export_netscape_cookies()
    is_yt = bool(extract_youtube_id(target_url))
    attempts: List[Tuple[Optional[str], Optional[str]]] = (
        [
            (DEFAULT_YTDLP_CLIENTS, None),
            (FALLBACK_YTDLP_CLIENTS, None),
            (DEFAULT_YTDLP_CLIENTS, cookie_file),
        ]
        if is_yt
        else [(None, cookie_file)]
    )
    if is_yt and not cookie_file:
        attempts = attempts[:2]
    try:
        last_err = ""
        urls: List[str] = []
        for clients_arg, ck_arg in attempts:
            cmd = build_ytdlp_cmd(
                target_url,
                max_height=max_height,
                cookie_file=ck_arg,
                ytdlp_bin=ytdlp_bin,
                player_clients=clients_arg,
            )
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=45)
            if p.returncode == 0:
                cand_urls = [ln.strip() for ln in (p.stdout or "").splitlines() if ln.strip().startswith(("http://", "https://"))]
                if cand_urls:
                    urls = cand_urls
                    break
                last_err = "yt-dlp returned no direct stream URL"
            else:
                last_err = (p.stderr or p.stdout or f"yt-dlp rc={p.returncode}").strip()[-400:]
        if not urls:
            return None, None, None, {}, last_err or "yt-dlp returned no direct stream URL"
        yt_id = extract_youtube_id(target_url)
        title = yt_id or target_url
        if len(urls) == 1:
            return urls[0], None, title, {
                "extractor": "yt-dlp",
                "mimeType": "video/mp4",
                "height": max_height,
                "ua": UA_DEFAULT,
                "streamable_full": True,
            }, None
        return urls[0], urls[1], title, {
            "extractor": "yt-dlp",
            "mimeType": "video/mp4+audio/mp4",
            "height": max_height,
            "ua": UA_DEFAULT,
            "audio_ua": UA_DEFAULT,
            "streamable_full": True,
        }, None
    except Exception as exc:
        return None, None, None, {}, str(exc)
    finally:
        if cookie_file and os.path.exists(cookie_file):
            try:
                os.unlink(cookie_file)
            except OSError:
                pass


def resolve_youtube_innertube(
    video_id: str,
    max_height: int = 480,
) -> Tuple[Optional[str], Optional[str], Optional[str], dict, Optional[str]]:
    """Fallback direct InnerTube resolution (ANDROID_VR first, then IOS) if yt-dlp fails."""
    clients = [
        (
            "innertube_android_vr",
            {
                "clientName": "ANDROID_VR",
                "clientVersion": "1.60.19",
                "deviceMake": "Oculus",
                "deviceModel": "Quest 3",
                "osName": "Android",
                "osVersion": "12",
                "hl": "en",
                "gl": "US",
            },
            "com.google.android.apps.youtube.vr.oculus/1.60.19 (Linux; U; Android 12; en_US; Quest 3; Build/SQ3A.220605.009.A1)",
        ),
        (
            "innertube_ios",
            {
                "clientName": "IOS",
                "clientVersion": "20.10.4",
                "deviceMake": "Apple",
                "deviceModel": "iPhone16,2",
                "osName": "iOS",
                "osVersion": "18.3.2.22D82",
                "hl": "en",
                "gl": "US",
            },
            "com.google.ios.youtube/20.10.4 (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)",
        ),
    ]
    last_err = None
    for tag, client, ua in clients:
        try:
            body = json.dumps(
                {
                    "context": {"client": client},
                    "videoId": video_id,
                    "contentCheckOk": True,
                    "racyCheckOk": True,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                "https://www.youtube.com/youtubei/v1/player?prettyPrint=false",
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": ua},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            ps = data.get("playabilityStatus") or {}
            if ps.get("status") != "OK":
                last_err = f"{tag}: {ps.get('status')} {ps.get('reason') or ''}".strip()
                continue
            title = (data.get("videoDetails") or {}).get("title") or video_id
            sd = data.get("streamingData") or {}
            prog = [
                f for f in (sd.get("formats") or [])
                if f.get("url") and "video/mp4" in str(f.get("mimeType") or "")
                and int(f.get("height") or 0) <= max_height
            ]
            prog.sort(key=lambda f: int(f.get("height") or 0), reverse=True)
            if prog:
                f = _pick_working_url(prog, ua)
                if f:
                    return f["url"], None, title, {
                        "itag": str(f.get("itag")),
                        "mimeType": f.get("mimeType"),
                        "width": f.get("width"),
                        "height": f.get("height"),
                        "extractor": tag,
                        "ua": ua,
                        "streamable_full": bool(f.get("_streamable_full", False)),
                    }, None
            afmts = sd.get("adaptiveFormats") or []
            vids = [
                f for f in afmts
                if f.get("url") and "video/mp4" in str(f.get("mimeType") or "")
                and "avc1" in str(f.get("mimeType") or "")
                and int(f.get("height") or 0) <= max_height
            ]
            vids.sort(key=lambda f: int(f.get("height") or 0), reverse=True)
            auds = [
                f for f in afmts
                if f.get("url") and "audio/mp4" in str(f.get("mimeType") or "")
            ]
            auds.sort(key=_audio_sort_key)
            if vids and auds:
                v = _pick_working_url(vids, ua)
                a = _pick_working_url(auds, ua)
                if v and a:
                    return v["url"], a["url"], title, {
                        "itag": f"{v.get('itag')}+{a.get('itag')}",
                        "mimeType": "video/mp4+audio/mp4",
                        "width": v.get("width"),
                        "height": v.get("height"),
                        "extractor": tag,
                        "ua": ua,
                        "audio_ua": ua,
                        "streamable_full": bool(v.get("_streamable_full", False) and a.get("_streamable_full", False)),
                    }, None
                last_err = f"{tag}: candidate probe failed (v={bool(v)}, a={bool(a)})"
                continue
            last_err = f"{tag}: no matching H.264/AAC stream <= {max_height}p"
        except Exception as exc:
            last_err = f"{tag}: {exc}"
    return None, None, None, {}, last_err or "innertube failed"


def resolve_video_with_fallback(
    target_url: str,
    yt_id: Optional[str],
    max_height: int = 480,
) -> Tuple[Optional[str], Optional[str], Optional[str], dict, Optional[str]]:
    """Primary: yt-dlp; fallback: InnerTube only when yt-dlp is healthy but returned no URL."""
    if not _YTDLP_PROBE.get("ytdlp_ok", False):
        return (
            None,
            None,
            None,
            {},
            "yt-dlp unavailable or broken interpreter (refusing silent innertube_ios fallback)",
        )
    s_url, a_url, title, meta, err = resolve_with_ytdlp(target_url, max_height=max_height)
    if s_url:
        with _STATE_LOCK:
            _STATE["last_resolver"] = meta.get("extractor", "yt-dlp")
        return s_url, a_url, title, meta, None
    if yt_id:
        with _STATE_LOCK:
            _STATE["fallback_count"] = int(_STATE.get("fallback_count", 0)) + 1
        s2, a2, t2, m2, e2 = resolve_youtube_innertube(yt_id, max_height=max_height)
        if s2:
            with _STATE_LOCK:
                _STATE["last_resolver"] = m2.get("extractor", "innertube_ios")
            return s2, a2, t2, m2, None
        err = f"{err}; {e2}" if err else e2
    return None, None, None, {}, err or "resolution failed"


def build_ffmpeg_mux_cmd(
    local_video_path: str,
    local_audio_path: Optional[str],
    output_part_path: str,
    ffmpeg_bin: str = FFMPEG_BIN,
) -> List[str]:
    """Build local-file-only ffmpeg `-nostdin -c copy -movflags +faststart` command."""
    if local_video_path.startswith(("http://", "https://")):
        raise ValueError("Refusing to pass remote URL to ffmpeg (built without HTTPS)")
    if local_audio_path and local_audio_path.startswith(("http://", "https://")):
        raise ValueError("Refusing to pass remote audio URL to ffmpeg (built without HTTPS)")
    cmd = [ffmpeg_bin, "-nostdin", "-y", "-i", local_video_path]
    if local_audio_path:
        cmd += ["-i", local_audio_path]
    cmd += ["-c", "copy", "-movflags", "+faststart", output_part_path]
    return cmd


def _url_media_ext(url: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in MEDIA_EXTS:
        if path.endswith(ext):
            return ext
    return ""


def _local_media_path(url: str) -> str:
    if url.startswith("file://"):
        return urllib.parse.unquote(urllib.parse.urlparse(url).path)
    return url


def _terminate_proc(proc: Optional[subprocess.Popen]) -> None:
    if proc and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def _emergency_cleanup() -> None:
    """Best-effort cleanup for atexit/signal context without deadlocking on _STATE_LOCK."""
    acquired = _STATE_LOCK.acquire(timeout=1.0)
    try:
        ev = _ACTIVE_STOP_EVENT
        proc = _ACTIVE_PROC
        tmp_paths = _cleanup_all_session_tmps_locked()
    finally:
        if acquired:
            _STATE_LOCK.release()
    if ev is not None:
        ev.set()
    _terminate_proc(proc)
    for p in tmp_paths:
        if p and os.path.exists(p):
            try:
                os.unlink(p)
            except OSError:
                pass


def stop_active_player(cleanup_tmp: bool = False) -> None:
    global _ACTIVE_PROC, _ACTIVE_STOP_EVENT
    with _STATE_LOCK:
        ev = _ACTIVE_STOP_EVENT
        proc = _ACTIVE_PROC
        _ACTIVE_PROC = None
        _ACTIVE_STOP_EVENT = None
    if ev is not None:
        ev.set()
    _terminate_proc(proc)
    if cleanup_tmp:
        with _STATE_LOCK:
            tmp_paths = _cleanup_all_session_tmps_locked()
        for p in tmp_paths:
            if p and os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass
    with _STATE_LOCK:
        _STATE["status"] = "stopped"
        _STATE["vidplay_pid"] = None


def _stream_url_range_chunks(
    url: str,
    ua: str,
    write_fn,
    stop_event: Optional[threading.Event] = None,
    chunk_size: int = 1024 * 1024,
    read_size: int = 65536,
    timeout: int = 20,
    max_bytes: Optional[int] = None,
) -> int:
    """Fetch media using HTTP Range requests (avoids YouTube IOS CDN 403 on bare GET)."""
    offset = 0
    total_size: Optional[int] = None
    expected_200_len: Optional[int] = None
    hit_max_bytes = False
    stopped = False
    while True:
        if stop_event is not None and stop_event.is_set():
            stopped = True
            break
        if max_bytes is not None and offset >= max_bytes:
            hit_max_bytes = True
            break
        if total_size is not None and offset >= total_size:
            break
        end = offset + chunk_size - 1
        if total_size is not None and end >= total_size:
            end = total_size - 1
        req = urllib.request.Request(
            url,
            headers={"User-Agent": ua, "Range": f"bytes={offset}-{end}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                cr = resp.headers.get("Content-Range") or ""
                if "/" in cr:
                    range_part, tail = cr.rsplit("/", 1)
                    tail = tail.strip()
                    if tail.isdigit():
                        total_size = int(tail)
                    if status == 206 and range_part.lower().startswith("bytes "):
                        bounds = range_part[6:].strip()
                        if "-" in bounds:
                            start_s = bounds.split("-", 1)[0].strip()
                            if start_s.isdigit() and int(start_s) != offset:
                                raise IOError(
                                    f"unexpected Content-Range start {start_s} (expected {offset})"
                                )
                if status == 200:
                    cl = (resp.headers.get("Content-Length") or "").strip()
                    if cl.isdigit():
                        expected_200_len = int(cl)
                got_this_req = 0
                while True:
                    if stop_event is not None and stop_event.is_set():
                        stopped = True
                        break
                    to_read = read_size
                    if max_bytes is not None:
                        rem = max_bytes - offset
                        if rem <= 0:
                            hit_max_bytes = True
                            break
                        if rem < to_read:
                            to_read = rem
                    data = resp.read(to_read)
                    if not data:
                        break
                    write_fn(data)
                    got_this_req += len(data)
                    offset += len(data)
                    if max_bytes is not None and offset >= max_bytes:
                        hit_max_bytes = True
                        break
                if stopped or hit_max_bytes:
                    break
                if status == 200:
                    break
                if got_this_req == 0:
                    break
        except urllib.error.HTTPError as exc:
            if exc.code == 416:
                break
            raise
    if not stopped and not hit_max_bytes:
        if total_size is not None and offset < total_size:
            raise IOError(f"incomplete HTTP range download: got {offset} of {total_size} bytes")
        if expected_200_len is not None and offset < expected_200_len:
            raise IOError(f"incomplete HTTP download: got {offset} of {expected_200_len} bytes")
    return offset


def fast_mux_to_local_mp4(
    key: str,
    max_height: int,
    v_url: str,
    a_url: Optional[str],
    ua: str,
    audio_ua: Optional[str] = None,
    mux_dir: Optional[str] = None,
    ffmpeg_bin: str = FFMPEG_BIN,
    max_bytes: int = MAX_BUFFER_BYTES,
    stop_event: Optional[threading.Event] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Download via Python urllib.request (TLS 1.3) to local .part files, then fast-mux with ffmpeg."""
    target_dir = mux_dir or select_mux_dir()
    os.makedirs(target_dir, exist_ok=True)
    fname = make_mux_filename(key, max_height)
    final_path = os.path.join(target_dir, fname)
    lk = _get_mux_lock(final_path)
    with lk:
        if os.path.isfile(final_path) and os.path.getsize(final_path) > 0:
            try:
                os.utime(final_path, None)
            except OSError:
                pass
            return final_path, None

        sess_id = id(stop_event) if stop_event is not None else threading.get_ident()
        stamp = f"{os.getpid()}_{int(time.time() * 1000)}"
        v_part = os.path.join(target_dir, f".{fname}.{stamp}.v.part")
        a_part = os.path.join(target_dir, f".{fname}.{stamp}.a.part") if a_url else None
        out_part = os.path.join(target_dir, f".{fname}.{stamp}.out.part")
        _register_session_tmp(sess_id, v_part)
        if a_part:
            _register_session_tmp(sess_id, a_part)
        _register_session_tmp(sess_id, out_part)

        try:
            with open(v_part, "wb") as fv:
                v_bytes = _stream_url_range_chunks(
                    v_url,
                    ua or UA_DEFAULT,
                    fv.write,
                    stop_event=stop_event,
                    max_bytes=max_bytes + 1,
                )
            if v_bytes <= 0:
                return None, "downloaded 0 bytes for video stream"
            if v_bytes > max_bytes:
                return None, f"video stream exceeds limit ({max_bytes} bytes)"

            if a_url and a_part:
                with open(a_part, "wb") as fa:
                    a_bytes = _stream_url_range_chunks(
                        a_url,
                        audio_ua or ua or UA_DEFAULT,
                        fa.write,
                        stop_event=stop_event,
                        max_bytes=max_bytes + 1,
                    )
                if a_bytes <= 0:
                    return None, "downloaded 0 bytes for audio stream"
                if a_bytes > max_bytes:
                    return None, f"audio stream exceeds limit ({max_bytes} bytes)"

            if os.path.isfile(ffmpeg_bin):
                cmd = build_ffmpeg_mux_cmd(v_part, a_part, out_part, ffmpeg_bin=ffmpeg_bin)
                p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
                if p.returncode == 0 and os.path.isfile(out_part) and os.path.getsize(out_part) > 0:
                    os.replace(out_part, final_path)
                    lru_evict_mux_dir(target_dir, protect_paths={final_path})
                    return final_path, None
                if a_part:
                    err_msg = (p.stderr or p.stdout or f"ffmpeg rc={p.returncode}").strip()[-300:]
                    return None, f"ffmpeg mux failed: {err_msg}"
            elif a_part:
                return None, f"ffmpeg not found at {ffmpeg_bin} for split A/V mux"

            # Single progressive MP4 fallback when ffmpeg is absent or failed faststart rewrite.
            os.replace(v_part, final_path)
            lru_evict_mux_dir(target_dir, protect_paths={final_path})
            return final_path, None
        except Exception as exc:
            return None, str(exc)
        finally:
            _cleanup_session_tmp(sess_id, v_part)
            if a_part:
                _cleanup_session_tmp(sess_id, a_part)
            _cleanup_session_tmp(sess_id, out_part)


def _run_stream_worker(
    stream_url: str,
    audio_url: Optional[str],
    title: str,
    source_url: str,
    meta: dict,
    max_width: int,
    max_height: int,
    auto_quit: bool,
    stop_event: threading.Event,
) -> None:
    global _ACTIVE_PROC, _ACTIVE_STOP_EVENT

    session_id = id(stop_event)
    if meta.get("_lazy_resolve") and not stream_url:
        mux_key = meta.get("_mux_key") or source_url
        with _STATE_LOCK:
            if _ACTIVE_STOP_EVENT is not stop_event:
                return
            _STATE["status"] = "resolving"
            _STATE["source_url"] = source_url
            _STATE["title"] = title
            _STATE["resolver"] = "ytdlp_warm_pipe"
            _STATE["started_at"] = time.time()
            _STATE["last_error"] = None
            _STATE["vidplay_pid"] = None
            _STATE["bytes_piped"] = 0
            _STATE["last_stderr"] = []
        yt_id = extract_youtube_id(source_url)
        s2, a2, t2, m2, e2 = resolve_fast_stream_urls(source_url, yt_id, max_height=max_height)
        if stop_event.is_set():
            return
        if not s2:
            with _STATE_LOCK:
                if _ACTIVE_STOP_EVENT is stop_event:
                    _STATE["status"] = "error"
                    _STATE["last_error"] = e2 or "resolve failed"
            return
        stream_url, audio_url, meta = s2, a2, m2
        if t2:
            title = t2
        ck = make_cache_key(mux_key, max_height)
        with _STATE_LOCK:
            _evict_expired_stream_cache_locked()
            _STREAM_CACHE[ck] = {
                "ts": time.time(),
                "ready": True,
                "pending": False,
                "stream_url": stream_url,
                "audio_url": audio_url,
                "local_mux_path": None,
                "title": title,
                "ua": meta.get("ua") or UA_DEFAULT,
                "audio_ua": meta.get("audio_ua"),
                "resolver": meta.get("extractor") or "ytdlp_warm",
                "streamable_full": True,
                "error": None,
            }
    elif meta.get("_lazy_mux") and not stream_url:
        mux_key = meta.get("_mux_key") or source_url
        with _STATE_LOCK:
            if _ACTIVE_STOP_EVENT is not stop_event:
                return
            _STATE["status"] = "buffering"
            _STATE["source_url"] = source_url
            _STATE["title"] = title
            _STATE["resolver"] = "yt-dlp+ffmpeg_fastmux"
            _STATE["started_at"] = time.time()
            _STATE["last_error"] = None
            _STATE["vidplay_pid"] = None
            _STATE["bytes_piped"] = 0
            _STATE["last_stderr"] = []
        mux_p, mux_err = download_and_mux_with_ytdlp(
            target_url=source_url,
            key=mux_key,
            max_height=max_height,
        )
        if stop_event.is_set():
            return
        if mux_p:
            stream_url = mux_p
            audio_url = None
            meta = {
                "extractor": "yt-dlp+ffmpeg_fastmux",
                "mimeType": "video/mp4",
                "height": max_height,
                "ua": UA_DEFAULT,
                "streamable_full": True,
            }
            ck = make_cache_key(mux_key, max_height)
            with _STATE_LOCK:
                _evict_expired_stream_cache_locked()
                _STREAM_CACHE[ck] = {
                    "ts": time.time(),
                    "ready": True,
                    "stream_url": None,
                    "audio_url": None,
                    "local_mux_path": mux_p,
                    "title": title,
                    "ua": UA_DEFAULT,
                    "audio_ua": None,
                    "resolver": "yt-dlp+ffmpeg_fastmux",
                    "streamable_full": True,
                    "error": None,
                }
        else:
            yt_id = extract_youtube_id(source_url)
            s2, a2, t2, m2, e2 = resolve_youtube_innertube(yt_id, max_height=max_height) if yt_id else (None, None, None, {}, mux_err)
            if not s2:
                with _STATE_LOCK:
                    if _ACTIVE_STOP_EVENT is stop_event:
                        _STATE["status"] = "error"
                        _STATE["last_error"] = f"{mux_err}; {e2}" if (mux_err and e2 and e2 != mux_err) else (mux_err or e2 or "resolve failed")
                return
            stream_url, audio_url, meta = s2, a2, m2
            if t2:
                title = t2

    is_local = stream_url.startswith("file://") or os.path.isfile(stream_url)
    local_path = _local_media_path(stream_url)

    with _STATE_LOCK:
        if _ACTIVE_STOP_EVENT is not stop_event:
            return
        _STATE["status"] = "buffering" if audio_url else "starting"
        _STATE["source_url"] = source_url
        _STATE["title"] = title
        _STATE["resolver"] = meta.get("extractor") or "direct"
        _STATE["mime"] = meta.get("mimeType")
        _STATE["width"] = meta.get("width")
        _STATE["height"] = meta.get("height")
        _STATE["started_at"] = time.time()
        _STATE["last_error"] = None
        _STATE["vidplay_pid"] = None
        _STATE["bytes_piped"] = 0
        _STATE["last_stderr"] = []

    cmd = [VIDPLAY_BIN, "--title", title, "--max-width", str(max_width)]
    if auto_quit:
        cmd.append("--auto-quit")
    ua = meta.get("ua") or UA_DEFAULT
    audio_ua = meta.get("audio_ua") or ua
    tmp_audio_file = None
    audio_err = None
    ytdlp_retried = False

    def _retry_with_ytdlp_on_403(cur_exc: Exception) -> bool:
        nonlocal stream_url, audio_url, title, meta, ua, audio_ua, ytdlp_retried
        if ytdlp_retried or not str(meta.get("extractor") or "").startswith("innertube_"):
            return False
        if not (isinstance(cur_exc, urllib.error.HTTPError) and cur_exc.code == 403):
            return False
        ytdlp_retried = True
        v2, a2, t2, m2, _e2 = resolve_with_ytdlp(source_url, max_height=max_height)
        if not v2:
            return False
        stream_url, audio_url, meta = v2, a2, m2
        if t2:
            title = t2
        ua = meta.get("ua") or UA_DEFAULT
        audio_ua = meta.get("audio_ua") or ua
        return True

    use_pipe_audio = bool(audio_url)
    r_aud = w_aud = None
    aud_th = None
    pass_fds: Tuple[int, ...] = ()
    if use_pipe_audio:
        r_aud, w_aud = os.pipe()
        cmd += ["--audio-fd", str(r_aud)]
        pass_fds = (r_aud,)

    if stop_event.is_set():
        if r_aud is not None:
            os.close(r_aud)
        if w_aud is not None:
            os.close(w_aud)
        _cleanup_session_tmp(session_id)
        return

    use_file_input = is_local
    input_arg = local_path if is_local else "-"
    cmd.append(input_arg)

    try:
        proc = subprocess.Popen(
            cmd,
            stdin=None if use_file_input else subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            pass_fds=pass_fds,
            env=dict(os.environ),
        )
    except Exception as exc:
        if r_aud is not None:
            os.close(r_aud)
        if w_aud is not None:
            os.close(w_aud)
        _cleanup_session_tmp(session_id)
        with _STATE_LOCK:
            if _ACTIVE_STOP_EVENT is stop_event:
                _STATE["status"] = "error"
                _STATE["last_error"] = f"spawn ofc-vidplay failed: {exc}"
        return
    if r_aud is not None:
        try:
            os.close(r_aud)
        except OSError:
            pass
        r_aud = None

    with _STATE_LOCK:
        if _ACTIVE_STOP_EVENT is not stop_event:
            try:
                proc.terminate()
            except Exception:
                pass
            if w_aud is not None:
                try:
                    os.close(w_aud)
                except OSError:
                    pass
            _cleanup_session_tmp(session_id)
            return
        _ACTIVE_PROC = proc
        _STATE["status"] = "playing"
        _STATE["last_error"] = audio_err
        _STATE["vidplay_pid"] = proc.pid
        _STATE["bytes_piped"] = 0

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        for raw in iter(proc.stderr.readline, b""):
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            with _STATE_LOCK:
                if _ACTIVE_STOP_EVENT is stop_event or _ACTIVE_PROC is proc:
                    buf = _STATE["last_stderr"]
                    buf.append(line)
                    if len(buf) > 40:
                        del buf[:-40]

    err_th = threading.Thread(target=_drain_stderr, daemon=True)
    err_th.start()

    if use_pipe_audio and w_aud is not None and audio_url:
        def _feed_audio(fd_w: int, a_u: str, a_ua: str) -> None:
            try:
                with os.fdopen(fd_w, "wb") as fa:
                    _stream_url_range_chunks(a_u, a_ua, fa.write, stop_event=stop_event)
            except (BrokenPipeError, OSError):
                pass
            except Exception as exc_a:
                with _STATE_LOCK:
                    if _ACTIVE_STOP_EVENT is stop_event:
                        _STATE["last_error"] = f"audio pipe: {exc_a}"

        aud_th = threading.Thread(target=_feed_audio, args=(w_aud, audio_url, audio_ua), daemon=True)
        w_aud = None
        aud_th.start()

    try:
        if not use_file_input and proc.stdin is not None:
            def _write_video(chunk: bytes) -> None:
                proc.stdin.write(chunk)
                with _STATE_LOCK:
                    if _ACTIVE_STOP_EVENT is stop_event:
                        _STATE["bytes_piped"] += len(chunk)

            _stream_url_range_chunks(stream_url, ua, _write_video, stop_event=stop_event)
            proc.stdin.close()
    except BrokenPipeError:
        pass
    except OSError as exc:
        if exc.errno != errno.EPIPE:
            with _STATE_LOCK:
                if _ACTIVE_STOP_EVENT is stop_event:
                    _STATE["last_error"] = f"{audio_err}; video: {exc}" if audio_err else str(exc)
    except Exception as exc:
        with _STATE_LOCK:
            if _ACTIVE_STOP_EVENT is stop_event:
                _STATE["last_error"] = f"{audio_err}; video: {exc}" if audio_err else str(exc)
    finally:
        rc = None
        try:
            if proc.poll() is None:
                try:
                    rc = proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                        rc = proc.wait(timeout=5)
                    except Exception:
                        rc = -9
            else:
                rc = proc.returncode
            err_th.join(timeout=2)
            if aud_th is not None:
                aud_th.join(timeout=2)
        finally:
            if w_aud is not None:
                try:
                    os.close(w_aud)
                except OSError:
                    pass
            _cleanup_session_tmp(session_id)
            with _STATE_LOCK:
                if _ACTIVE_PROC is proc:
                    _ACTIVE_PROC = None
                    _ACTIVE_STOP_EVENT = None
                    _STATE["vidplay_pid"] = None
                    if _STATE["status"] == "playing":
                        _STATE["status"] = f"done (rc={rc})"


def _start_stream_worker(
    stream_url: str,
    audio_url: Optional[str],
    title: str,
    source_url: str,
    meta: dict,
    max_width: int,
    max_height: int,
    auto_quit: bool,
) -> None:
    global _ACTIVE_PROC, _ACTIVE_STOP_EVENT
    worker_stop = threading.Event()
    with _STATE_LOCK:
        prev_ev = _ACTIVE_STOP_EVENT
        prev_proc = _ACTIVE_PROC
        _ACTIVE_STOP_EVENT = worker_stop
        _ACTIVE_PROC = None
        _STATE["status"] = "starting"
        _STATE["source_url"] = source_url
        _STATE["title"] = title
        _STATE["resolver"] = meta.get("extractor") or "direct"
        _STATE["mime"] = meta.get("mimeType")
        _STATE["width"] = meta.get("width")
        _STATE["height"] = meta.get("height")
        _STATE["started_at"] = time.time()
        _STATE["last_error"] = None
        _STATE["vidplay_pid"] = None
        _STATE["bytes_piped"] = 0
        _STATE["last_stderr"] = []
    if prev_ev is not None:
        prev_ev.set()
    _terminate_proc(prev_proc)
    threading.Thread(
        target=_run_stream_worker,
        args=(stream_url, audio_url, title, source_url, meta, max_width, max_height, auto_quit, worker_stop),
        daemon=True,
    ).start()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"[OFC-VIDEO-BRIDGE] {fmt % args}\n")
        sys.stderr.flush()

    def _apply_cors_headers(self) -> None:
        self.send_header("Vary", "Origin")
        origin = allowed_cors_origin(self.headers.get("Origin"))
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length, Accept-Ranges")

    def _send_json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._apply_cors_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_local_file_range(self, lpath: str, rng: Optional[str]) -> None:
        if not os.path.isfile(lpath):
            self._send_json(404, {"ok": False, "error": "file_not_found"})
            return
        try:
            os.utime(lpath, None)
        except OSError:
            pass
        total = os.path.getsize(lpath)
        code, start, end = parse_http_range(rng, total)
        if code == 416:
            self.send_response(416)
            self._apply_cors_headers()
            self.send_header("Content-Range", f"bytes */{total}")
            self.end_headers()
            return
        length = (end - start) + 1 if total > 0 else 0
        self.send_response(code)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self._apply_cors_headers()
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()
        if length <= 0:
            return
        with open(lpath, "rb") as f:
            f.seek(start)
            rem = length
            while rem > 0:
                chunk = f.read(min(65536, rem))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    break
                rem -= len(chunk)

    def _stream_live_fmp4(self, v_url: str, a_url: str, ua: str, audio_ua: str) -> None:
        """Remux split H.264 + AAC streams live via named FIFOs into fragmented MP4 (<1s TTFB)."""
        if not os.path.isfile(FFMPEG_BIN):
            self._send_json(502, {"ok": False, "error": "ffmpeg_missing"})
            return
        tmp_dir = tempfile.mkdtemp(prefix="ofc_fmp4_")
        v_fifo = os.path.join(tmp_dir, "v.mp4")
        a_fifo = os.path.join(tmp_dir, "a.m4a")
        os.mkfifo(v_fifo)
        os.mkfifo(a_fifo)
        stop_ev = threading.Event()
        cmd = build_live_fmp4_cmd(v_fifo, a_fifo, ffmpeg_bin=FFMPEG_BIN)
        ff_proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def _pump(fifo_path: str, src_url: str, src_ua: str) -> None:
            try:
                with open(fifo_path, "wb") as fp:
                    _stream_url_range_chunks(src_url, src_ua, fp.write, stop_event=stop_ev)
            except (BrokenPipeError, OSError):
                pass
            except Exception:
                pass

        t_v = threading.Thread(target=_pump, args=(v_fifo, v_url, ua), daemon=True)
        t_a = threading.Thread(target=_pump, args=(a_fifo, a_url, audio_ua), daemon=True)
        t_v.start()
        t_a.start()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self._apply_cors_headers()
            self.end_headers()
            assert ff_proc.stdout is not None
            while True:
                chunk = ff_proc.stdout.read(65536)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    break
        finally:
            stop_ev.set()
            _terminate_proc(ff_proc)
            for fp_unblk in (v_fifo, a_fifo):
                try:
                    fd_u = os.open(fp_unblk, os.O_RDONLY | os.O_NONBLOCK)
                    os.close(fd_u)
                except OSError:
                    pass
            t_v.join(timeout=1.5)
            t_a.join(timeout=1.5)
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._apply_cors_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Range, Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/health":
            self._send_json(200, build_health_payload())
            return

        if parsed.path == "/status":
            self._send_json(200, build_status_payload())
            return

        if parsed.path == "/stop":
            stop_active_player()
            self._send_json(200, {"ok": True, "status": "stopped"})
            return

        if parsed.path == "/prepare":
            max_height = _safe_int((qs.get("max_height") or ["480"])[0], 480, 120, 1080)
            vid = (qs.get("v") or [""])[0].strip()
            raw_url = (qs.get("url") or [""])[0].strip()
            key = normalize_video_key(vid, raw_url)
            if not key:
                self._send_json(400, {"ok": False, "error": "Provide ?v=<id> or ?url=<url>"})
                return
            ck = make_cache_key(key, max_height)
            now_t = time.time()
            with _STATE_LOCK:
                _evict_expired_stream_cache_locked(now_t)
                ent = _STREAM_CACHE.get(ck)
                if ent:
                    mux_p = ent.get("local_mux_path")
                    mux_ok = bool(mux_p and os.path.isfile(mux_p))
                    if ent.get("ready") and mux_p and not mux_ok and not ent.get("stream_url"):
                        # Evicted by LRU — drop stale entry and re-prepare
                        _STREAM_CACHE.pop(ck, None)
                    else:
                        self._send_json(200, {
                            "ok": True,
                            "ready": bool(mux_ok or ent.get("ready")),
                            "pending": bool(ent.get("pending", False)),
                            "streamable_full": bool(mux_ok or ent.get("streamable_full")),
                            "resolver": ent.get("resolver"),
                            "has_audio_split": bool(ent.get("audio_url")),
                            "local_mux_ready": mux_ok,
                            "error": ent.get("error"),
                        })
                        return
                _STREAM_CACHE[ck] = {"ts": now_t, "ready": False, "pending": True, "streamable_full": False, "error": None}

            def _bg_resolve() -> None:
                target = f"https://www.youtube.com/watch?v={vid}" if vid else raw_url
                s_url = a_url = title = err = local_mux_path = None
                meta: dict = {}
                if is_direct_media_url(target):
                    local_p = _local_media_path(target)
                    is_loc = target.startswith("file://") or os.path.isfile(local_p)
                    if is_loc:
                        if is_allowed_local_stream_path(local_p):
                            s_url = target
                            local_mux_path = local_p
                            title = os.path.basename(local_p) or "direct"
                            meta = {"extractor": "direct_local", "streamable_full": True}
                        else:
                            err = "file_access_denied"
                    else:
                        s_url = target
                        title = os.path.basename(local_p) or "direct"
                        meta = {"extractor": "direct_http", "streamable_full": True}
                else:
                    yt_id = vid or extract_youtube_id(target)
                    # Instant URL-only resolution (~3s warm yt_dlp) -- zero 116 MB pre-download!
                    s_url, a_url, title, meta, err = resolve_fast_stream_urls(target, yt_id, max_height=max_height)
                with _STATE_LOCK:
                    _evict_expired_stream_cache_locked()
                    _STREAM_CACHE[ck] = {
                        "ts": time.time(),
                        "ready": bool(local_mux_path or s_url),
                        "pending": False,
                        "stream_url": s_url,
                        "audio_url": a_url,
                        "local_mux_path": local_mux_path,
                        "title": title,
                        "ua": meta.get("ua") or UA_DEFAULT,
                        "audio_ua": meta.get("audio_ua"),
                        "resolver": meta.get("extractor"),
                        "streamable_full": bool(local_mux_path or s_url),
                        "error": err,
                    }
                with _PREPARE_EVENTS_LOCK:
                    ev_done = _PREPARE_EVENTS.pop(ck, None)
                    if ev_done:
                        ev_done.set()

            with _PREPARE_EVENTS_LOCK:
                _PREPARE_EVENTS[ck] = threading.Event()
            threading.Thread(target=_bg_resolve, daemon=True).start()
            self._send_json(200, {"ok": True, "ready": False, "pending": True, "key": key, "max_height": max_height})
            return

        if parsed.path == "/stream":
            vid = (qs.get("v") or [""])[0].strip()
            raw_url = (qs.get("url") or [""])[0].strip()
            has_explicit_max_h = "max_height" in qs
            max_height = _safe_int((qs.get("max_height") or ["480"])[0], 480, 120, 1080)
            key = normalize_video_key(vid, raw_url)
            if not key:
                self._send_json(400, {"ok": False, "error": "Provide ?v=<id> or ?url=<url>"})
                return
            rng = self.headers.get("Range")
            if raw_url and (raw_url.startswith("file://") or os.path.isfile(_local_media_path(raw_url))):
                lpath = _local_media_path(raw_url)
                if not is_allowed_local_stream_path(lpath):
                    self._send_json(403, {"ok": False, "error": "file_access_denied"})
                    return
                self._serve_local_file_range(lpath, rng)
                return

            found = _lookup_stream_cache(key, max_height, allow_any_height=not has_explicit_max_h)
            ck = found[0] if found else make_cache_key(key, max_height)
            ent = found[1] if found else {}

            mux_path = ent.get("local_mux_path")
            if mux_path and is_allowed_local_stream_path(mux_path) and os.path.isfile(mux_path):
                self._serve_local_file_range(mux_path, rng)
                return

            s_url = ent.get("stream_url")
            a_url = ent.get("audio_url")
            ua = ent.get("ua") or UA_DEFAULT
            audio_ua = ent.get("audio_ua") or ua
            if not s_url:
                if raw_url.startswith(("http://", "https://")) and is_direct_media_url(raw_url):
                    s_url = raw_url
                else:
                    target = f"https://www.youtube.com/watch?v={vid}" if vid else raw_url
                    yt_id = vid or extract_youtube_id(target)
                    s_url, a_url, title, meta, err = resolve_fast_stream_urls(target, yt_id, max_height=max_height)
                    if not s_url:
                        self._send_json(502, {"ok": False, "error": err or "stream_unavailable"})
                        return
                    ua = meta.get("ua") or ua
                    audio_ua = meta.get("audio_ua") or ua
                    with _STATE_LOCK:
                        _evict_expired_stream_cache_locked()
                        _STREAM_CACHE[ck] = {
                            "ts": time.time(),
                            "ready": True,
                            "pending": False,
                            "stream_url": s_url,
                            "audio_url": a_url,
                            "local_mux_path": None,
                            "title": title,
                            "ua": ua,
                            "audio_ua": audio_ua,
                            "resolver": meta.get("extractor"),
                            "streamable_full": True,
                            "error": None,
                        }
            if a_url and s_url:
                self._stream_live_fmp4(s_url, a_url, ua, audio_ua)
                return

            if not s_url:
                self._send_json(502, {"ok": False, "error": "stream_unavailable"})
                return

            hdrs = {"User-Agent": ua}
            if rng:
                hdrs["Range"] = rng
            try:
                rq = urllib.request.Request(s_url, headers=hdrs)
                with urllib.request.urlopen(rq, timeout=20) as resp:
                    self.send_response(getattr(resp, "status", 200))
                    for hk in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                        hv = resp.headers.get(hk)
                        if hv:
                            self.send_header(hk, hv)
                    self._apply_cors_headers()
                    self.end_headers()
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except (BrokenPipeError, ConnectionResetError, OSError):
                            break
            except urllib.error.HTTPError as he:
                self._send_json(he.code, {"ok": False, "error": f"upstream_http_{he.code}"})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
            return

        if parsed.path == "/play":
            max_width = _safe_int((qs.get("max_width") or ["640"])[0], 640, 160, 1280)
            max_height = _safe_int((qs.get("max_height") or ["480"])[0], 480, 120, 1080)
            auto_quit = (qs.get("auto_quit") or ["0"])[0] == "1"
            vid = (qs.get("v") or [""])[0].strip()
            raw_url = (qs.get("url") or [""])[0].strip()
            if vid and not YOUTUBE_ID_RE.match(vid):
                self._send_json(400, {"ok": False, "error": "Invalid YouTube video id"})
                return
            if vid and not raw_url:
                raw_url = f"https://www.youtube.com/watch?v={vid}"
            if not raw_url:
                self._send_json(400, {"ok": False, "error": "Provide ?v=<id> or ?url=<any_video_url>"})
                return
            if not (raw_url.startswith(("http://", "https://", "file://")) or os.path.isfile(raw_url)):
                self._send_json(400, {"ok": False, "error": "Unsupported URL scheme"})
                return
            if (raw_url.startswith("file://") or os.path.isfile(raw_url)) and not is_direct_media_url(raw_url):
                self._send_json(400, {"ok": False, "error": "Local path must be a supported media file"})
                return

            key = normalize_video_key(vid, raw_url)
            if is_direct_media_url(raw_url):
                stream_url, audio_url = raw_url, None
                title = (qs.get("title") or [os.path.basename(urllib.parse.urlparse(raw_url).path) or "OFC-Video"])[0]
                meta = {"extractor": "direct", "mimeType": "direct"}
            else:
                cached = _lookup_stream_cache(key, max_height, allow_any_height=False)
                stream_url = audio_url = title = err = None
                meta = {}
                if cached:
                    _ck, ent = cached
                    mux_p = ent.get("local_mux_path")
                    if mux_p and os.path.isfile(mux_p) and is_allowed_local_stream_path(mux_p):
                        stream_url = mux_p
                        audio_url = None
                        title = ent.get("title") or key
                        meta = {
                            "extractor": f"{ent.get('resolver') or 'cache'}+mux_cache",
                            "mimeType": "video/mp4",
                            "height": max_height,
                        }
                    elif ent.get("stream_url"):
                        stream_url = ent["stream_url"]
                        audio_url = ent.get("audio_url")
                        title = ent.get("title") or key
                        meta = {
                            "extractor": f"{ent.get('resolver') or 'cache'}_cache",
                            "mimeType": "video/mp4+audio/mp4" if audio_url else "video/mp4",
                            "height": max_height,
                            "ua": ent.get("ua") or UA_DEFAULT,
                            "audio_ua": ent.get("audio_ua"),
                        }
                if not stream_url:
                    yt_id = vid or extract_youtube_id(raw_url)
                    title = (qs.get("title") or [yt_id or raw_url])[0]
                    meta = {
                        "extractor": "ytdlp_warm_pipe",
                        "mimeType": "video/mp4",
                        "height": max_height,
                        "_lazy_resolve": True,
                        "_mux_key": key,
                    }

            _start_stream_worker(stream_url, audio_url, title, raw_url, meta, max_width, max_height, auto_quit)
            self._send_json(
                200,
                {
                    "ok": True,
                    "title": title,
                    "resolver": meta.get("extractor") or "direct",
                    "width": meta.get("width"),
                    "height": meta.get("height"),
                },
            )
            return

        self._send_json(404, {"ok": False, "error": f"Unknown path: {parsed.path}"})


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _run_selftest() -> int:
    # 1. Suffix Range & full RFC-7233 parsing
    assert parse_http_range(None, 1000) == (200, 0, 999)
    assert parse_http_range("bytes=0-99", 1000) == (206, 0, 99)
    assert parse_http_range("bytes=500-", 1000) == (206, 500, 999)
    assert parse_http_range("bytes=-100", 1000) == (206, 900, 999)
    assert parse_http_range("bytes=-5000", 1000) == (206, 0, 999)
    assert parse_http_range("bytes=-0", 1000) == (416, 0, -1)
    assert parse_http_range("bytes=-", 1000) == (416, 0, -1)
    assert parse_http_range("bytes=1000-1005", 1000) == (416, 0, -1)
    assert parse_http_range("bytes=200-100", 1000) == (416, 0, -1)
    assert parse_http_range("bytes=0-1,2-3", 1000) == (200, 0, 999)

    # 2. Strict Origin CORS allowlist
    assert allowed_cors_origin("https://www.youtube.com") == "https://www.youtube.com"
    assert allowed_cors_origin("https://m.youtube.com") == "https://m.youtube.com"
    assert allowed_cors_origin("http://127.0.0.1") == "http://127.0.0.1"
    assert allowed_cors_origin("http://127.0.0.1:4255") == "http://127.0.0.1:4255"
    assert allowed_cors_origin("http://127.0.0.1:99999") is None
    assert allowed_cors_origin("http://127.0.0.1:0") is None
    assert allowed_cors_origin("http://www.youtube.com") is None
    assert allowed_cors_origin("https://www.youtube.com.evil.com") is None
    assert allowed_cors_origin("http://127.0.0.1.evil.com") is None
    assert allowed_cors_origin("https://evil.example") is None
    assert allowed_cors_origin("null") is None
    assert allowed_cors_origin(None) is None

    # 3. file:// allowlist
    td = tempfile.mkdtemp(prefix="ofc_yt_st_")
    try:
        good_mux = os.path.join(td, "ofc_yt_dQw4w9WgXcQ_480.mp4")
        bad_name = os.path.join(td, "evil.mp4")
        assert is_allowed_local_stream_path("/tmp/ofc_test_sample.mp4")
        assert is_allowed_local_stream_path(good_mux, extra_mux_dirs=(td,))
        assert not is_allowed_local_stream_path(bad_name, extra_mux_dirs=(td,))
        assert not is_allowed_local_stream_path("/etc/passwd", extra_mux_dirs=(td,))
        assert not is_allowed_local_stream_path("/tmp/../etc/passwd", extra_mux_dirs=(td,))
        assert not is_allowed_local_stream_path("/tmp/ofc_yt_bad.mp4")

        # 4. LRU eviction
        f1 = os.path.join(td, "ofc_yt_aaaaaaaaaaa_360.mp4")
        f2 = os.path.join(td, "ofc_yt_bbbbbbbbbbb_480.mp4")
        f3 = os.path.join(td, "ofc_yt_ccccccccccc_480.mp4")
        f_part = os.path.join(td, ".ofc_yt_ddddddddddd_480.mp4.v.part")
        for idx, fp in enumerate((f1, f2, f3)):
            with open(fp, "wb") as fh:
                fh.write(b"x" * 100)
            os.utime(fp, (1000 + idx * 10, 1000 + idx * 10))
        with open(f_part, "wb") as fh:
            fh.write(b"y" * 100)
        evicted = lru_evict_mux_dir(td, max_total_bytes=200, protect_paths={f1})
        assert evicted == [f2], f"Expected f2 evicted (f1 protected), got {evicted}"
        assert os.path.isfile(f1) and os.path.isfile(f3) and os.path.isfile(f_part)
        assert not os.path.isfile(f2)

        # 5. Mux cache key logic & filename generation
        assert make_cache_key("dQw4w9WgXcQ", 480) != make_cache_key("dQw4w9WgXcQ", 360)
        assert make_mux_filename("dQw4w9WgXcQ", 480) == "ofc_yt_dQw4w9WgXcQ_480.mp4"
        assert normalize_video_key("", "https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
        assert normalize_video_key("dQw4w9WgXcQ", "") == "dQw4w9WgXcQ"
        u_name = make_mux_filename("https://vimeo.com/12345", 360)
        assert MUX_FILENAME_RE.match(u_name)

        # 6. Local-only ffmpeg & yt-dlp command builders
        cmd_yt = build_ytdlp_cmd("https://www.youtube.com/watch?v=dQw4w9WgXcQ", max_height=480, cookie_file="/tmp/ck.txt")
        assert cmd_yt[0] == YTDLP_BIN and "--no-warnings" in cmd_yt and "-g" in cmd_yt
        assert "height<=480" in cmd_yt[cmd_yt.index("-f") + 1]
        cmd_yt_mux = build_ytdlp_mux_cmd(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "/tmp/ofc_yt_dQw4w9WgXcQ_480.%(ext)s",
            max_height=480,
            cookie_file="/tmp/ck.txt",
        )
        assert cmd_yt_mux[0] == YTDLP_BIN
        assert "--no-mtime" in cmd_yt_mux
        assert "--ffmpeg-location" in cmd_yt_mux and FFMPEG_BIN in cmd_yt_mux
        assert "--merge-output-format" in cmd_yt_mux and "mp4" in cmd_yt_mux
        assert "Merger+ffmpeg_i1:-nostdin" in cmd_yt_mux
        assert "Merger+ffmpeg_o:-movflags +faststart" in cmd_yt_mux
        cmd_ff = build_ffmpeg_mux_cmd("/tmp/v.part", "/tmp/a.part", "/tmp/out.part")
        assert "-nostdin" in cmd_ff and "-c" in cmd_ff and "copy" in cmd_ff and "+faststart" in cmd_ff
        assert not any(arg.startswith(("http://", "https://")) for arg in cmd_ff)
        try:
            build_ffmpeg_mux_cmd("https://example.com/v.mp4", None, "/tmp/out.part")
            raise AssertionError("ffmpeg must reject https:// inputs!")
        except ValueError:
            pass

        # 7. Per-session temp file isolation
        _register_session_tmp(101, f1)
        _register_session_tmp(202, f3)
        _cleanup_session_tmp(101)
        assert not os.path.exists(f1)
        assert os.path.exists(f3), "Session 101 cleanup must NOT delete session 202's file!"
        _cleanup_session_tmp(202)
        assert not os.path.exists(f3)

        # 8. Cache expiration eviction
        with _STATE_LOCK:
            _STREAM_CACHE.clear()
            _STREAM_CACHE["old|480"] = {"ts": time.time() - _STREAM_CACHE_TTL_S - 5, "ready": True}
            _STREAM_CACHE["fresh|480"] = {"ts": time.time(), "ready": True}
            n = _evict_expired_stream_cache_locked()
            assert n == 1 and "old|480" not in _STREAM_CACHE and "fresh|480" in _STREAM_CACHE
            _STREAM_CACHE.clear()
    finally:
        shutil.rmtree(td, ignore_errors=True)

    # 9. v2.2.0 >30-min scaling checks (timeout, dynamic LRU cap, stage dir, disk mux allowlist, cross-move)
    import inspect as _inspect
    sig = _inspect.signature(download_and_mux_with_ytdlp)
    assert sig.parameters["timeout"].default == 600, f"Expected timeout=600, got {sig.parameters['timeout'].default}"
    assert compute_mux_max_total_bytes(ramdisk_total_override=1024 * 1024 * 1024) == int(1024 * 1024 * 1024 * 0.72)
    assert compute_mux_max_total_bytes(ramdisk_total_override=200 * 1024 * 1024) == 220 * 1024 * 1024
    assert is_allowed_local_stream_path(os.path.join(DISK_MUX_DIR, "ofc_yt_dQw4w9WgXcQ_480.mp4"))
    assert not is_allowed_local_stream_path(os.path.join(DISK_MUX_DIR, "not_managed.mp4"))
    assert not is_allowed_local_stream_path(os.path.join(DISK_STAGE_DIR, "ofc_yt_dQw4w9WgXcQ_480.mp4"))
    assert choose_stage_and_dest_dirs(ram_free_override=400 * 1024 * 1024) == (RAM_MUX_DIR, RAM_MUX_DIR, False)
    assert choose_stage_and_dest_dirs(ram_free_override=200 * 1024 * 1024) == (DISK_STAGE_DIR, RAM_MUX_DIR, True)
    td_mv = tempfile.mkdtemp(prefix="ofc_yt_mv_")
    try:
        src_mv = os.path.join(td_mv, "src.mp4")
        dst_mv = os.path.join(td_mv, "sub", "dst.mp4")
        with open(src_mv, "wb") as fh:
            fh.write(b"faststart-test")
        os.makedirs(os.path.dirname(dst_mv), exist_ok=True)
        _move_file_safe(src_mv, dst_mv)
        assert not os.path.exists(src_mv) and os.path.isfile(dst_mv)
    finally:
        shutil.rmtree(td_mv, ignore_errors=True)

    # Ensure zero wildcard ACAO headers remain in implementation source
    with open(__file__, "r", encoding="utf-8") as fh:
        impl_src = fh.read().split("def _run_selftest")[0]
    assert 'Access-Control-Allow-Origin", "*"' not in impl_src
    # Verify oversized file guard precedes LRU eviction in disk-stage path
    idx_cap_guard = impl_src.find("if mp4_sz <= ram_cap and os.path.isdir(RAM_MUX_DIR)")
    idx_lru_evict = impl_src.find("lru_evict_mux_dir(RAM_MUX_DIR, max_total_bytes=max(0, ram_cap - mp4_sz))")
    assert idx_cap_guard != -1 and idx_lru_evict != -1 and idx_cap_guard < idx_lru_evict, (
        "Oversized mp4_sz guard must run before RAM_MUX_DIR LRU eviction!"
    )

    print("[PASS] ofc_yt_bridge.py v2.2.0 selftest: 9/9 checks OK (Range, CORS, file://, LRU, cache key, local ffmpeg, sessions, expiry, >30min scaling)")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if "--selftest" in argv:
        return _run_selftest()
    probe = probe_ytdlp()
    sys.stderr.write(
        f"[OFC-VIDEO-BRIDGE] yt-dlp probe: ok={probe['ytdlp_ok']} bin={probe['ytdlp_bin']} ver={probe['ytdlp_version']}\n"
    )
    sys.stderr.flush()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    threading.Thread(target=init_warm_ytdlp, daemon=True).start()
    atexit.register(_emergency_cleanup)

    def _on_signal(_signum: int, _frame: Any) -> None:
        _emergency_cleanup()
        os._exit(0)

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    sys.stderr.write(f"[OFC-VIDEO-BRIDGE] v{VERSION} listening on http://{HOST}:{PORT}\n")
    sys.stderr.flush()
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
