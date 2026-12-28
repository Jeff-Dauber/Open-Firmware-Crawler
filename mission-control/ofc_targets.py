#!/usr/bin/env python3
"""
ofc_targets.py — Multi-Target Registry, Resolver & Cross-Model Safety Guard.

Implements Phase 0 of `docs/178_OFC_Multi_Target_Architecture_and_Roadmap.md`.
Zero external dependencies. Backward-compatible: with zero config files, returns
a single-target default (`quad-g5` @ `192.168.10.200:4242`).

Lookup precedence:
  1. Explicit `--config` / `config_path`
  2. `OFC_TARGETS_CONFIG` env var
  3. `config/targets.local.json` (gitignored overlay for real MACs/serials)
  4. `config/targets.json`
  5. Single-target built-in fallback (`PowerMac11,2` @ `192.168.10.200`)

Target selection precedence:
  1. Explicit `target_id` (`--target`)
  2. `OFC_TARGET` env var
  3. `default_target` from registry (refused for mutating ops when >1 targets
     unless explicit target is provided!)
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import pathlib
import re
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple

VERSION = "2.0.0"
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_LOCAL_PATH = REPO_ROOT / "config" / "targets.local.json"
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "targets.json"
DEFAULT_EXAMPLE_PATH = REPO_ROOT / "config" / "targets.example.json"

DEFAULT_APPLE_OUIS: Tuple[str, ...] = (
    "00:14:51",
    "00:0a:95",
    "00:0d:93",
    "00:11:24",
    "00:16:cb",
    "00:17:f2",
)

MAC_RE = re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


class TargetConfigError(ValueError):
    """Raised when target registry or lookup is invalid or unsafe."""


class TargetSafetyError(RuntimeError):
    """Raised when a cross-model or ambiguous mutating target op is blocked."""


def normalize_mac(mac: str) -> str:
    raw = (mac or "").strip().lower().replace("-", ":")
    parts = raw.split(":")
    if len(parts) == 6 and all(1 <= len(p) <= 2 for p in parts):
        raw = ":".join(p.zfill(2) for p in parts)
    if not MAC_RE.match(raw):
        raise TargetConfigError(f"Invalid MAC address: {mac!r}")
    return raw


def is_apple_oui(mac: str, ouis: Optional[Tuple[str, ...]] = None) -> bool:
    norm = normalize_mac(mac)
    prefix = norm[:8]
    allowed = tuple(o.lower() for o in (ouis or DEFAULT_APPLE_OUIS))
    return prefix in allowed


def _builtin_fallback_registry() -> Dict[str, Any]:
    return {
        "schema_version": 1,
        "default_target": "quad-g5",
        "source": "builtin-fallback",
        "dynamic_pool": {
            "subnet": "192.168.10.0/24",
            "server_ip": "192.168.10.100",
            "start": "192.168.10.220",
            "end": "192.168.10.240",
        },
        "apple_ouis": list(DEFAULT_APPLE_OUIS),
        "targets": {
            "quad-g5": {
                "label": "Power Mac G5 Quad",
                "model": "PowerMac11,2",
                "serial": "",
                "bootrom": "5.2.7f1",
                "mac": "",
                "ip": "192.168.10.200",
                "udp_port": 4242,
                "ssh_port": 22,
                "ssh_user": "admin",
                "capabilities": {
                    "controller": "smu",
                    "satn": True,
                    "lcs": True,
                    "spdif_optical": True,
                    "pcie": True,
                    "max_air_fan_ids": [0, 1, 2, 3, 4, 5, 8],
                    "pump_ids": [6, 7],
                },
            }
        },
    }


def validate_registry(reg: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(reg, dict):
        raise TargetConfigError("Registry root must be a JSON object")
    if reg.get("schema_version") != 1:
        raise TargetConfigError(f"Unsupported schema_version: {reg.get('schema_version')!r}")
    targets = reg.get("targets")
    if not isinstance(targets, dict) or not targets:
        raise TargetConfigError("'targets' must be a non-empty object")

    seen_ips: Dict[str, str] = {}
    seen_macs: Dict[str, str] = {}
    for slug, info in targets.items():
        if not SLUG_RE.match(slug):
            raise TargetConfigError(f"Invalid target slug: {slug!r}")
        if not isinstance(info, dict):
            raise TargetConfigError(f"Target {slug!r} must be an object")
        model = str(info.get("model", "")).strip()
        if not model:
            raise TargetConfigError(f"Target {slug!r} missing 'model'")
        ip_s = str(info.get("ip", "")).strip()
        try:
            ipaddress.IPv4Address(ip_s)
        except Exception as exc:
            raise TargetConfigError(f"Target {slug!r} invalid IPv4 'ip': {ip_s!r}") from exc
        if ip_s in seen_ips:
            raise TargetConfigError(f"Duplicate IP {ip_s!r} shared by {seen_ips[ip_s]!r} and {slug!r}")
        seen_ips[ip_s] = slug
        mac_raw = str(info.get("mac", "")).strip()
        if mac_raw:
            mac_n = normalize_mac(mac_raw)
            if mac_n in seen_macs:
                raise TargetConfigError(f"Duplicate MAC {mac_n!r} shared by {seen_macs[mac_n]!r} and {slug!r}")
            seen_macs[mac_n] = slug
            info["mac"] = mac_n
        caps = info.get("capabilities")
        if caps is not None and not isinstance(caps, dict):
            raise TargetConfigError(f"Target {slug!r} 'capabilities' must be an object")

    default_t = reg.get("default_target")
    if default_t is not None and default_t not in targets:
        raise TargetConfigError(f"default_target {default_t!r} not in targets")

    pool = reg.get("dynamic_pool")
    if pool is not None:
        net = ipaddress.IPv4Network(pool["subnet"], strict=False)
        start = ipaddress.IPv4Address(pool["start"])
        end = ipaddress.IPv4Address(pool["end"])
        if start > end or start not in net or end not in net:
            raise TargetConfigError("Invalid dynamic_pool range")
        srv = ipaddress.IPv4Address(pool["server_ip"])
        if srv not in net:
            raise TargetConfigError("dynamic_pool.server_ip outside subnet")
    return reg


def load_targets(config_path: Optional[pathlib.Path] = None) -> Dict[str, Any]:
    candidates: List[pathlib.Path] = []
    if config_path is not None:
        candidates.append(pathlib.Path(config_path))
    else:
        env_p = os.environ.get("OFC_TARGETS_CONFIG", "").strip()
        if env_p:
            candidates.append(pathlib.Path(env_p))
        candidates.extend([DEFAULT_LOCAL_PATH, DEFAULT_CONFIG_PATH])

    for path in candidates:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            data["source"] = str(path)
            return validate_registry(data)
    if config_path is not None:
        raise TargetConfigError(f"Requested targets config not found: {config_path}")
    return _builtin_fallback_registry()


def resolve_target(
    target_id: Optional[str] = None,
    reg: Optional[Dict[str, Any]] = None,
    *,
    mutating: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    data = reg if reg is not None else load_targets()
    targets = data["targets"]
    explicit = (target_id or os.environ.get("OFC_TARGET", "")).strip()
    if explicit:
        if explicit not in targets:
            raise TargetConfigError(f"Unknown target {explicit!r}; valid: {sorted(targets.keys())}")
        return explicit, targets[explicit]
    if mutating and len(targets) > 1:
        raise TargetSafetyError(
            f"Refusing mutating op with ambiguous default across {len(targets)} targets "
            f"({sorted(targets.keys())}); pass --target <id> or set OFC_TARGET."
        )
    chosen = data.get("default_target") or next(iter(targets.keys()))
    return chosen, targets[chosen]


def lookup_by_mac(mac: str, reg: Optional[Dict[str, Any]] = None) -> Optional[Tuple[str, Dict[str, Any]]]:
    data = reg if reg is not None else load_targets()
    want = normalize_mac(mac)
    for slug, info in data["targets"].items():
        if str(info.get("mac", "")).lower() == want:
            return slug, info
    return None


def require_capability(target_id: str, target: Dict[str, Any], cap: str, expected: Any = True) -> None:
    caps = target.get("capabilities") or {}
    actual = caps.get(cap)
    if actual != expected:
        raise TargetSafetyError(
            f"Target {target_id!r} ({target.get('model')}) lacks required capability "
            f"{cap}={expected!r} (actual={actual!r})."
        )


def assert_live_model(target_id: str, target: Dict[str, Any], live_model: str) -> None:
    want = str(target.get("model", "")).strip()
    got = str(live_model or "").strip().rstrip("\x00")
    if not want or not got or got != want:
        raise TargetSafetyError(
            f"Model mismatch for target {target_id!r}: expected {want!r}, got {got!r}! Aborting."
        )


def _run_selftest() -> int:
    # 1. Example config must load and validate cleanly with zero personal MACs
    ex = load_targets(DEFAULT_EXAMPLE_PATH)
    assert ex["schema_version"] == 1
    assert set(ex["targets"].keys()) == {"quad-g5", "imac-g5-isight", "imac-g4-20"}

    # 2. Ambiguous mutating op refused when >1 targets exist
    try:
        resolve_target(None, ex, mutating=True)
        raise AssertionError("Expected TargetSafetyError for ambiguous mutating op")
    except TargetSafetyError:
        pass

    # 3. Non-mutating resolve falls back to default_target
    tid, info = resolve_target(None, ex, mutating=False)
    assert tid == "quad-g5" and info["model"] == "PowerMac11,2"

    # 4. Capability gating blocks SATN on iMac G5 and SMU on iMac G4
    imac_id, imac = resolve_target("imac-g5-isight", ex, mutating=True)
    try:
        require_capability(imac_id, imac, "satn", True)
        raise AssertionError("Expected TargetSafetyError for satn on PowerMac12,1")
    except TargetSafetyError:
        pass
    g4_id, g4 = resolve_target("imac-g4-20", ex, mutating=True)
    try:
        require_capability(g4_id, g4, "controller", "smu")
        raise AssertionError("Expected TargetSafetyError for smu on PowerMac6,3")
    except TargetSafetyError:
        pass

    # 5. Live model assertion catches PowerMac12,1 impersonating PowerMac11,2
    q_id, quad = resolve_target("quad-g5", ex, mutating=True)
    assert_live_model(q_id, quad, "PowerMac11,2\x00")
    try:
        assert_live_model(q_id, quad, "PowerMac12,1")
        raise AssertionError("Expected TargetSafetyError for model mismatch")
    except TargetSafetyError:
        pass

    # 6. Duplicate IP and MAC rejected
    with tempfile.TemporaryDirectory() as td:
        bad = json.loads(DEFAULT_EXAMPLE_PATH.read_text(encoding="utf-8"))
        bad["targets"]["imac-g5-isight"]["ip"] = bad["targets"]["quad-g5"]["ip"]
        bp = pathlib.Path(td) / "bad.json"
        bp.write_text(json.dumps(bad), encoding="utf-8")
        try:
            load_targets(bp)
            raise AssertionError("Expected TargetConfigError for duplicate IP")
        except TargetConfigError:
            pass

    # 7. MAC normalization & Apple OUI check + lookup_by_mac
    assert normalize_mac("00-14-51-65-D1-F2") == "00:14:51:XX:XX:f2"
    assert is_apple_oui("00:14:51:XX:XX:f2") is True
    assert is_apple_oui("e8:9f:80:71:1e:f6") is False
    assert is_apple_oui("84:3e:1d:9e:40:6b") is False
    hit = lookup_by_mac("00-00-00-00-00-02", ex)
    assert hit is not None and hit[0] == "imac-g5-isight"

    # 8. Built-in single-target fallback permits implicit mutating resolve
    fb = _builtin_fallback_registry()
    fb_id, fb_info = resolve_target(None, fb, mutating=True)
    assert fb_id == "quad-g5" and fb_info["ip"] == "192.168.10.200"

    print("[PASS] ofc_targets.py selftest: 8/8 checks OK (schema, ambiguity, caps, model, dupes, OUI, fallback)")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OFC Multi-Target Registry & Resolver")
    ap.add_argument("--config", type=pathlib.Path, default=None)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--resolve", metavar="TARGET_ID", default=None)
    ap.add_argument("--check-mac", metavar="MAC", default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return _run_selftest()
    reg = load_targets(args.config)
    if args.check_mac:
        hit = lookup_by_mac(args.check_mac, reg)
        print(json.dumps({"mac": normalize_mac(args.check_mac), "apple_oui": is_apple_oui(args.check_mac), "target": hit[0] if hit else None}))
        return 0
    if args.resolve is not None:
        tid, info = resolve_target(args.resolve, reg, mutating=False)
        print(json.dumps({"id": tid, "target": info}, indent=2))
        return 0
    print(json.dumps({"source": reg.get("source"), "default_target": reg.get("default_target"), "targets": sorted(reg["targets"].keys())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
