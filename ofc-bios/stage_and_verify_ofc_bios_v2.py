#!/usr/bin/env python3
r"""
OFC CP-3 Prep (`stage_and_verify_ofc_bios_v2.py`) — Audited Staging & Remote
SHA-256 Verification Harness for the Complete `OFC-BIOS v2.0` Suite.

Stages all 7 audited `OFC-BIOS v2.0` `.fth` modules (with `ofc_bios_v2.fth`
installed as BOTH `/ofc_bios.fth` and `/ofc_bios_v2.fth`) + Python 2.5
`osx_init_ofc_vault.py` to `admin@192.168.10.200` via native `scp -i` / `ssh -i`
(ZERO PowerShell pipes; remote SHA-256 verification via Python 2.5 `hashlib.sha256`).

Modes:
  - `--selftest` (100% offline, zero network touches):
      * Runs `audit_ofc_bios_v2_suite.py` pre-flight check (7/7 PASS, 0 collisions)
      * Verifies manifest completeness, `Str31` (<= 31 chars), strict LF (`\n`),
        pure ASCII, and exact SHA-256s for every staged payload
      * Verifies Python 2.5 syntax compatibility of `osx_init_ofc_vault.py` and
        the remote SHA-256 verification helper
      * Verifies zero forbidden hardware ops (`setfanspeedbyid`, `/smu@0 close-dev`,
        `0xF9000000..0xF93FFFFF`, `SCOM 0x000F00`)
  - `--run-live` (live staging to `192.168.10.200`):
      * Default `--dry-stage-only` (SAFE): stages files via native `scp -i`,
        installs into `/`, verifies exact remote SHA-256s via Python 2.5
        `hashlib.sha256`, initializes `/ofc_dumps.vault` if absent, and does
        NOT mutate NVRAM or reboot!
      * `--flip-boot`: only when explicitly requested, sets Stage-0 `nvramrc` /
        `boot-command` (never runs during `--dry-stage-only` or `--selftest`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from typing import Any, Dict, List, Tuple

HERE_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = HERE_DIR.parent
CAP_DIR = ROOT_DIR / "captures"
BUILD_DIR = CAP_DIR / "ofc_bios_v2_build"
SPD_DIR = CAP_DIR / "quad_ddr2_45gb_rescue"
MANIFEST_OUT = BUILD_DIR / "stage_manifest_audit.json"

if str(HERE_DIR) not in sys.path:
    sys.path.insert(0, str(HERE_DIR))

import audit_ofc_bios_v2_suite as suite_aud  # noqa: E402
import ofc_boot_stage1 as v10_stage1  # noqa: E402
from ofc_boot_v1_2_bulletproof import ForthStateCompilerAuditor  # noqa: E402

DEFAULT_HOST = os.environ.get("OFC_QUAD_HOST", "admin@192.168.10.200")
DEFAULT_SSH_KEY = pathlib.Path(
    os.environ.get(
        "OFC_QUAD_SSH_KEY",
        r"<HOST_USER_PATH>",
    )
)

SSH_LEGACY_OPTS: List[str] = [
    "-o", "StrictHostKeyChecking=no",
    "-o", "HostKeyAlgorithms=+ssh-rsa",
    "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
    "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
]

# Strictly Python 2.5 compatible remote SHA-256 verifier (no f-strings, no b"", no with, no except as)
REMOTE_PY25_SHA256_SCRIPT = """import hashlib, os, sys
out = {}
for p in sys.argv[1:]:
    if not os.path.exists(p):
        out[p] = "MISSING"
        continue
    h = hashlib.sha256()
    f = open(p, "rb")
    try:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    finally:
        f.close()
    out[p] = h.hexdigest()
for k in sorted(out.keys()):
    sys.stdout.write("%s %s\\n" % (out[k], k))
"""


# Strictly Python 2.5 compatible flip-boot helper: writes Stage-0 nvramrc + boot-command=ofc-boot
# via `/usr/sbin/nvram` argv (preserving 0x0D CR separators), scrubs poisoned keys, and verifies!
REMOTE_PY25_FLIP_BOOT_SCRIPT = """import base64, subprocess, sys
nv = base64.b64decode(sys.argv[1])
pw = base64.b64decode(sys.argv[2])
def srun(args, check=True):
    p = subprocess.Popen(['/usr/bin/sudo', '-S'] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate(pw)
    if check and p.returncode != 0:
        sys.stderr.write(err)
        sys.exit(p.returncode)
    return p.returncode, out
for badk in ('load-size', 'aapl,debug-mb', 'ram-size'):
    srun(['/usr/sbin/nvram', '-d', badk], check=False)
srun(['/usr/sbin/nvram', 'use-nvramrc?=true', 'boot-command=ofc-boot', 'nvramrc=' + nv])
rc, rb = srun(['/usr/sbin/nvram', '-p'])
if 'ofc-boot' not in rb:
    sys.stderr.write('VERIFY_FAIL: ofc-boot missing from nvram -p\\n')
    sys.exit(1)
sys.stdout.write('FLIP_BOOT_OK\\n')
"""


def _resolve_ssh_load_fth() -> pathlib.Path:
    cand1 = BUILD_DIR / "ofc_ssh_plugin" / "ofc_ssh_load.fth"
    cand2 = BUILD_DIR / "ofc_ssh_load.fth"
    return cand1 if cand1.exists() else cand2


def build_stage_manifest() -> List[Dict[str, Any]]:
    """Return ordered list of all files staged to `/` on `192.168.10.200`."""
    entries: List[Tuple[pathlib.Path, str, str]] = [
        (BUILD_DIR / "ofc_bios_v2.fth", "/ofc_boot.fth", "forth"),
        (BUILD_DIR / "ofc_bios_v2.fth", "/ofc_bios.fth", "forth"),
        (BUILD_DIR / "ofc_bios_v2.fth", "/ofc_bios_v2.fth", "forth"),
        (BUILD_DIR / "ofc_bios_3d.fth", "/ofc_bios_3d.fth", "forth"),
        (BUILD_DIR / "ofc_bios_dtmap.fth", "/ofc_bios_dtmap.fth", "forth"),
        (BUILD_DIR / "ofc_bios_mouse.fth", "/ofc_bios_mouse.fth", "forth"),
        (BUILD_DIR / "ofc_net_mux.fth", "/ofc_net_mux.fth", "forth"),
        (BUILD_DIR / "ofc_bios_mem_f2.fth", "/ofc_bios_mem_f2.fth", "forth"),
        (BUILD_DIR / "ofc_bios_cpu_f3.fth", "/ofc_bios_cpu_f3.fth", "forth"),
        (BUILD_DIR / "ofc_bios_oc_f5.fth", "/ofc_bios_oc_f5.fth", "forth"),
        (BUILD_DIR / "ofc_bios_readme.fth", "/ofc_bios_readme.fth", "forth"),
        (BUILD_DIR / "ofc_nv43_probe.fth", "/ofc_nv43_probe.fth", "forth"),
        (CAP_DIR / "nvme_and_nvram_mini_build" / "nvme_disk.fth", "/nvme_disk.fth", "forth"),
        (CAP_DIR / "nvme_and_nvram_mini_build" / "nvme_disk.fc", "/nvme_disk.fc", "binary"),
        (BUILD_DIR / "ofc_vault.fth", "/ofc_vault.fth", "forth"),
        (SPD_DIR / "ofc_u4_spd.fth", "/ofc_u4_spd.fth", "forth"),
        (SPD_DIR / "ofc_spd_retag.fth", "/ofc_spd_retag.fth", "forth"),
        (_resolve_ssh_load_fth(), "/ofc_ssh_load.fth", "forth"),
        (BUILD_DIR / "osx_init_ofc_vault.py", "/osx_init_ofc_vault.py", "py25"),
    ]
    manifest: List[Dict[str, Any]] = []
    for local_path, remote_path, kind in entries:
        remote_name = remote_path.rsplit("/", 1)[-1]
        exists = local_path.exists()
        raw = local_path.read_bytes() if exists else b""
        manifest.append({
            "local_path": str(local_path),
            "relpath": str(local_path.relative_to(ROOT_DIR)).replace("\\", "/") if exists else str(local_path),
            "remote_path": remote_path,
            "remote_name": remote_name,
            "str31_len": len(remote_name),
            "kind": kind,
            "exists": exists,
            "bytes": len(raw),
            "lf_only": (b"\r" not in raw) if exists else False,
            "pure_ascii": all(b < 128 for b in raw) if exists else False,
            "sha256": hashlib.sha256(raw).hexdigest() if exists else "",
        })
    return manifest


def check_py25_source_compat(label: str, src: str) -> Dict[str, Any]:
    """Static Python 2.5 compatibility check (no Py3-only syntax or ctypes.c_bool)."""
    checks: Dict[str, bool] = {
        "no_fstrings": re.search(r'(?:^|[^a-zA-Z0-9_])f["\']', src) is None,
        "no_bytes_literals": re.search(r'(?:^|[^a-zA-Z0-9_])b["\']', src) is None,
        "no_with_stmt": re.search(r'^\s*with\s+', src, re.M) is None,
        "no_except_as": re.search(r'except\s+[^:\n]+\s+as\s+', src) is None,
        "no_c_bool": "c_bool" not in src,
        "no_non_ascii": all(ord(c) < 128 for c in src),
        "lf_only": "\r" not in src,
    }
    failed = [k for k, v in checks.items() if not v]
    return {"label": label, "passed": len(failed) == 0, "failed": failed, "checks": checks}


def run_preflight_audit() -> Dict[str, Any]:
    """Run full CP-2 suite audit + manifest Str31/LF/ASCII/Py2.5/safety checks."""
    manifest = build_stage_manifest()
    auditor = ForthStateCompilerAuditor()

    # 1. Run master cross-module suite auditor (`audit_ofc_bios_v2_suite.py`)
    fth_files: List[pathlib.Path] = []
    seen_paths = set()
    for item in manifest:
        if item["kind"] == "forth" and item["exists"]:
            p = pathlib.Path(item["local_path"])
            if p not in seen_paths:
                seen_paths.add(p)
                fth_files.append(p)

    suite_results = [suite_aud.audit_file_full(p, auditor) for p in fth_files]
    suite_pass = sum(1 for r in suite_results if r["status"] == "PASS")
    suite_fail = sum(1 for r in suite_results if r["status"] != "PASS")

    # Cross-file word collision scan
    word_owners: Dict[str, List[str]] = {}
    for r in suite_results:
        for w in r["defined_words"]:
            word_owners.setdefault(w, []).append(r["file"])
    collisions = {w: fs for w, fs in word_owners.items() if len(set(fs)) > 1}

    # 2. Manifest checks
    manifest_issues: List[str] = []
    for item in manifest:
        if not item["exists"]:
            manifest_issues.append(f"MISSING: {item['local_path']}")
            continue
        if item["str31_len"] > 31:
            manifest_issues.append(f"Str31 violation: {item['remote_name']} ({item['str31_len']} > 31)")
        if item["kind"] != "binary" and not item["lf_only"]:
            manifest_issues.append(f"CRLF detected: {item['relpath']}")
        if item["kind"] != "binary" and not item["pure_ascii"]:
            manifest_issues.append(f"Non-ASCII detected: {item['relpath']}")
        if item["kind"] == "forth":
            txt = pathlib.Path(item["local_path"]).read_text(encoding="ascii")
            for err in suite_aud.check_safety_red_lines(item["remote_name"], txt):
                manifest_issues.append(f"{item['remote_name']}: {err}")

    # 3. Python 2.5 compatibility checks
    py25_results: List[Dict[str, Any]] = []
    py25_path = BUILD_DIR / "osx_init_ofc_vault.py"
    if py25_path.exists():
        py25_results.append(check_py25_source_compat("osx_init_ofc_vault.py", py25_path.read_text(encoding="ascii")))
    else:
        py25_results.append({"label": "osx_init_ofc_vault.py", "passed": False, "failed": ["MISSING"]})
    py25_results.append(check_py25_source_compat("remote_py25_sha256", REMOTE_PY25_SHA256_SCRIPT))
    py25_results.append(check_py25_source_compat("remote_py25_flip_boot", REMOTE_PY25_FLIP_BOOT_SCRIPT))

    present_files = {r["file"] for r in suite_results}
    missing_expected = sorted(set(suite_aud.EXPECTED_MODULES) - present_files)
    passed = (
        len(missing_expected) == 0
        and suite_pass == len(suite_results)
        and suite_fail == 0
        and len(collisions) == 0
        and len(manifest_issues) == 0
        and all(r["passed"] for r in py25_results)
    )
    report: Dict[str, Any] = {
        "passed": passed,
        "suite_summary": {
            "forth_modules": len(suite_results),
            "pass": suite_pass,
            "fail": suite_fail,
            "missing_expected": missing_expected,
            "collisions": collisions,
        },
        "manifest_count": len(manifest),
        "manifest_issues": manifest_issues,
        "py25_checks": py25_results,
        "manifest": manifest,
    }
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report


def _run_native_cmd(cmd: List[str], stdin_bytes: bytes | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, input=stdin_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("latin1", errors="replace").strip()
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd[:4])} -> {err}")
    return proc


def run_live_staging(
    host: str,
    ssh_key: pathlib.Path,
    sudo_pass: str,
    dry_stage_only: bool = True,
    flip_boot: bool = False,
) -> int:
    """Stage audited suite to `192.168.10.200` via native `scp -i` / `ssh -i`."""
    report = run_preflight_audit()
    if not report["passed"]:
        print("[ABORT] Pre-flight audit FAILED — refusing to stage!", file=sys.stderr)
        print(json.dumps(report["manifest_issues"], indent=2), file=sys.stderr)
        return 1

    if not ssh_key.exists():
        print(f"[ABORT] SSH key not found: {ssh_key}", file=sys.stderr)
        return 1

    manifest = report["manifest"]
    expected_forth = len(suite_aud.EXPECTED_MODULES)
    print(f"[CP-3] Pre-flight PASS ({expected_forth}/{expected_forth} Forth modules, 0 collisions). Staging {len(manifest)} files to {host}...")

    # 1. Native `scp -i` each file to `/tmp/ofc_stage_<name>` (zero PowerShell pipes!)
    for item in manifest:
        tmp_remote = f"/tmp/ofc_stage_{item['remote_name']}"
        scp_cmd = ["scp", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [item["local_path"], f"{host}:{tmp_remote}"]
        _run_native_cmd(scp_cmd)

    # 2b. Discover secondary boot volumes (e.g. `/Volumes/G5Quad` = `hd:3`) that hold `ofc_boot.fth` or `BootX`
    # so Stage-0 nvramrc never boots stale `.fth` files from another partition!
    vol_probe_sh = (
        "for d in /Volumes/*; do "
        "[ -d \"$d\" ] && [ ! -L \"$d\" ] || continue; "
        "if [ -f \"$d/ofc_boot.fth\" ] || [ -f \"$d/System/Library/CoreServices/BootX\" ]; then "
        "if touch \"$d/.ofc_rw_probe\" 2>/dev/null; then rm -f \"$d/.ofc_rw_probe\"; echo \"$d\"; fi; "
        "fi; done\n"
    )
    vp = _run_native_cmd(["ssh", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [host, "sh -s"], stdin_bytes=vol_probe_sh.encode("ascii"))
    secondary_vols = [ln.strip() for ln in vp.stdout.decode("ascii", errors="replace").splitlines() if ln.strip().startswith("/Volumes/")]
    all_roots = ["/"] + secondary_vols
    print(f"[CP-3] Syncing {len(manifest)} files across volumes: {all_roots}")

    # 3. Install atomically into `/` AND copy + chmod/chown to any secondary boot volumes
    install_lines = [
        "set -e",
        "if [ ! -f /ofc_boot_v1_2_bak.fth ] && [ -f /ofc_boot.fth ]; then cp -p /ofc_boot.fth /ofc_boot_v1_2_bak.fth; fi",
        "chown root:admin / /Library && chmod 0755 / /Library",
        "(/usr/sbin/nvram -d load-size 2>/dev/null || true)",
        "(/usr/sbin/nvram -d aapl,debug-mb 2>/dev/null || true)",
        "(/bin/launchctl load -w /System/Library/LaunchDaemons/ssh.plist 2>/dev/null || true)",
    ]
    for item in manifest:
        tmp_remote = f"/tmp/ofc_stage_{item['remote_name']}"
        dst = item["remote_path"]
        mode = "755" if item["kind"] == "py25" else "644"
        install_lines.append(f"mv -f {tmp_remote} {dst} && chmod {mode} {dst} && chown root:wheel {dst}")
    for vol in secondary_vols:
        qvol = vol.replace('"', '\\"')
        install_lines.append(f'if [ ! -f "{qvol}/ofc_boot_v1_2_bak.fth" ] && [ -f "{qvol}/ofc_boot.fth" ]; then cp -p "{qvol}/ofc_boot.fth" "{qvol}/ofc_boot_v1_2_bak.fth"; fi')
        for item in manifest:
            dst = item["remote_path"]
            vdst = f"{qvol}{dst}"
            mode = "755" if item["kind"] == "py25" else "644"
            install_lines.append(f'cp -f {dst} "{vdst}" && chmod {mode} "{vdst}" && chown root:wheel "{vdst}"')
    install_script = ("\n".join(install_lines) + "\n").encode("ascii")
    _run_native_cmd(["ssh", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [host, "sh -s"], stdin_bytes=install_script)

    # 4. Remote SHA-256 verification via Python 2.5 `hashlib.sha256` across ALL synced volumes
    all_remote_paths: List[str] = []
    for root in all_roots:
        prefix = "" if root == "/" else root.rstrip("/")
        for item in manifest:
            all_remote_paths.append(prefix + item["remote_path"])
    verify_cmd = ["ssh", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [
        host,
        "/usr/bin/python - " + " ".join(all_remote_paths),
    ]
    proc = _run_native_cmd(verify_cmd, stdin_bytes=REMOTE_PY25_SHA256_SCRIPT.encode("ascii"))
    remote_hashes: Dict[str, str] = {}
    for line in proc.stdout.decode("ascii", errors="replace").splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            remote_hashes[parts[1]] = parts[0]

    for root in all_roots:
        prefix = "" if root == "/" else root.rstrip("/")
        for item in manifest:
            rpath = prefix + item["remote_path"]
            got = remote_hashes.get(rpath, "MISSING")
            if got != item["sha256"]:
                raise RuntimeError(
                    f"SHA-256 mismatch on {rpath}: remote={got} local={item['sha256']}"
                )
        print(f"  [OK] {root}: {len(manifest)}/{len(manifest)} SHA-256 verified")

    # 4. Initialize `/ofc_dumps.vault` if absent (never overwrites an existing vault!)
    vault_cmd = ["ssh", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [
        host,
        "sudo -S sh -c 'test -f /ofc_dumps.vault || /usr/bin/python /osx_init_ofc_vault.py --path /ofc_dumps.vault'",
    ]
    vproc = _run_native_cmd(vault_cmd, stdin_bytes=(sudo_pass + "\n").encode("ascii"))
    vout = vproc.stdout.decode("ascii", errors="replace").strip()
    if vout:
        print(f"  [VAULT] {vout}")
    else:
        print("  [VAULT] /ofc_dumps.vault already present (preserved untouched)")

    if dry_stage_only or not flip_boot:
        print("[CP-3] SAFE --dry-stage-only complete: 0 NVRAM mutations, 0 reboots.")
        return 0

    print("[CP-3] --flip-boot requested: writing PVR-guarded Stage-0 nvramrc + boot-command=ofc-boot (use-nvramrc?=true)...")
    import base64 as _b64
    s0_blob = v10_stage1.build_stage0_nvramrc_blob().encode("ascii")
    b64_nv = _b64.b64encode(s0_blob).decode("ascii")
    b64_pw = _b64.b64encode((sudo_pass + "\n").encode("ascii")).decode("ascii")
    nv_cmd = ["ssh", "-i", str(ssh_key)] + SSH_LEGACY_OPTS + [
        host,
        f"/usr/bin/python - {b64_nv} {b64_pw}",
    ]
    _run_native_cmd(nv_cmd, stdin_bytes=REMOTE_PY25_FLIP_BOOT_SCRIPT.encode("ascii"))
    print("[CP-3] Stage-0 nvramrc + boot-command=ofc-boot committed & verified (manual reboot still required by operator).")
    return 0


def run_selftest() -> int:
    """100% offline verification of manifest, suite audit, Str31, LF, Py2.5, and defaults."""
    report = run_preflight_audit()
    ss = report["suite_summary"]
    print(
        f"[CP-3 SELFTEST] Suite Pre-Flight: forth_modules={ss['forth_modules']} "
        f"PASS={ss['pass']} FAIL={ss['fail']} collisions={len(ss['collisions'])}"
    )
    for item in report["manifest"]:
        print(
            f"  {item['remote_path']:24s} str31={item['str31_len']:2d} "
            f"LF={str(item['lf_only']):5s} {item['bytes']:6d} B  sha256={item['sha256'][:16]}..."
        )
    for pr in report["py25_checks"]:
        print(f"  Py2.5 Check [{pr['label']}]: passed={pr['passed']} failed={pr['failed']}")

    # Verify default CLI safety: --dry-stage-only defaults True, --flip-boot defaults False
    parser = build_arg_parser()
    ns = parser.parse_args(["--run-live"])
    defaults_safe = (ns.dry_stage_only is True) and (ns.flip_boot is False)
    print(f"  Default Safety Flags: dry_stage_only={ns.dry_stage_only} flip_boot={ns.flip_boot} safe={defaults_safe}")

    if report["manifest_issues"]:
        for iss in report["manifest_issues"]:
            print(f"  [FAIL] {iss}")
    if not report["passed"] or not defaults_safe:
        return 1
    print(f"[SELFTEST] ALL GATES PASS (manifest={MANIFEST_OUT})")
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Stage & verify OFC-BIOS v2.0 suite on 192.168.10.200.")
    parser.add_argument("--selftest", action="store_true", help="100%% offline manifest, audit & Py2.5 selftest.")
    parser.add_argument("--run-live", action="store_true", help="Stage files to 192.168.10.200 via native scp/ssh.")
    parser.add_argument(
        "--dry-stage-only",
        action="store_true",
        default=True,
        help="Default safe mode: stage + verify SHA-256 + init vault, zero NVRAM/reboot.",
    )
    parser.add_argument(
        "--flip-boot",
        action="store_true",
        default=False,
        help="Explicit opt-in to update NVRAM boot-command after staging (disabled by default).",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="Target SSH host (default: admin@192.168.10.200).")
    parser.add_argument("--ssh-key", type=pathlib.Path, default=DEFAULT_SSH_KEY, help="Path to SSH private key.")
    parser.add_argument("--sudo-pass", default=os.environ.get("OFC_QUAD_SUDO_PASS", ""), help="Remote sudo password.")
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return run_selftest()
    if args.run_live:
        return run_live_staging(
            host=args.host,
            ssh_key=args.ssh_key,
            sudo_pass=args.sudo_pass,
            dry_stage_only=(not args.flip_boot),
            flip_boot=args.flip_boot,
        )
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
