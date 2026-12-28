#!/usr/bin/env python3
"""
stage_macports_ppc_binary_pkgs.py

Safe recursive fetcher & validator for prebuilt MacPorts PowerPC `.darwin_10.ppc.tbz2`
binary archives from `https://macos-powerpc.org/packages/`.

HARD SAFETY GATE (enforced & tested in `--selftest`):
  - Every archive entry MUST reside strictly under `./opt/local/` or metadata (`+CONTENTS`, etc.).
  - Rejects path traversal (`..`), absolute paths, or any target touching `/usr`, `/System`,
    `/Library`, `/bin`, `/sbin`, or `/etc` — keeping Darwin 12.5.0 (`10.8.5-OFC1`) completely
    isolated under `/opt/local`.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
import tarfile
import urllib.request
from typing import Dict, List, Set, Tuple

DEFAULT_BASE_URL = "https://macos-powerpc.org/packages/"
ALLOWED_EXTRACT_ROOTS = ("/opt/local", "/Developer_PPC")
METADATA_NAMES = {"+CONTENTS", "+COMMENT", "+DESC", "+DISPLAY", "+PORTFILE", "+STATE"}


def validate_extract_root(root: str) -> str:
    norm = "/" + root.strip().strip("/")
    if norm not in ALLOWED_EXTRACT_ROOTS:
        raise RuntimeError(
            "SAFETY GATE BLOCKED: refusing extraction root %r (allowed: %s)"
            % (root, ", ".join(ALLOWED_EXTRACT_ROOTS))
        )
    return norm


def validate_archive_member(name: str) -> str:
    """Ensure every tar entry stays strictly inside `./opt/local/...` or package metadata."""
    cleaned = name.replace("\\", "/")
    if cleaned.startswith("/"):
        raise RuntimeError("SAFETY GATE BLOCKED: absolute tar member %r" % name)
    parts = [p for p in cleaned.split("/") if p not in ("", ".")]
    if not parts:
        return "dir"
    if ".." in parts:
        raise RuntimeError("SAFETY GATE BLOCKED: path traversal in tar member %r" % name)
    if len(parts) == 1 and (parts[0] in METADATA_NAMES or (parts[0].startswith("._") and parts[0][2:] in METADATA_NAMES)):
        return "meta"
    if len(parts) == 1 and parts[0] == "opt":
        return "dir"
    if parts[0] == "opt" and (len(parts) == 1 or parts[1] == "local"):
        return "payload"
    raise RuntimeError("SAFETY GATE BLOCKED: tar member escapes opt/local: %r" % name)


def list_port_archives(port_name: str, base_url: str = DEFAULT_BASE_URL, timeout: int = 15) -> List[str]:
    url = base_url.rstrip("/") + "/" + port_name.strip("/") + "/"
    req = urllib.request.Request(url, headers={"User-Agent": "OFC-PPC-Stager/1.0"})
    html = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
    hrefs = re.findall(r'href="([^"]+\.tbz2)"', html)
    return [h for h in hrefs if not h.endswith(".rmd160")]


def pick_best_archive(archives: List[str], preferred_substr: str = "") -> str:
    ppc = [a for a in archives if ".darwin_10.ppc.tbz2" in a or ".any_any.noarch.tbz2" in a or ".darwin_any.noarch.tbz2" in a]
    pool = ppc if ppc else archives
    if not pool:
        raise RuntimeError("No matching .tbz2 archive found")
    if preferred_substr:
        sub = [a for a in pool if preferred_substr in a]
        if sub:
            pool = sub
    return sorted(pool)[-1]


def parse_contents_pkgdeps(contents_text: str) -> Tuple[str, List[str]]:
    name = ""
    deps: List[str] = []
    for line in contents_text.splitlines():
        line = line.strip()
        if line.startswith("@name "):
            name = line.split(" ", 1)[1].strip()
        elif line.startswith("@pkgdep "):
            deps.append(line.split(" ", 1)[1].strip())
    return name, deps


def pkgdep_to_port_hint(pkgdep: str) -> str:
    """Convert MacPorts `@pkgdep foo-bar-1.2.3_0+variant` -> port directory hint `foo-bar`."""
    m = re.match(r"^([A-Za-z0-9._+\-]+?)-\d", pkgdep)
    if m:
        return m.group(1)
    return pkgdep.split("_", 1)[0]


def validate_tarball_file(tbz2_path: pathlib.Path) -> Dict[str, object]:
    meta_text = ""
    payload_count = 0
    with tarfile.open(tbz2_path, "r:bz2") as tf:
        for m in tf.getmembers():
            kind = validate_archive_member(m.name)
            if kind == "payload":
                payload_count += 1
            elif kind == "meta" and m.name.lstrip("./") == "+CONTENTS":
                ef = tf.extractfile(m)
                if ef:
                    meta_text = ef.read().decode("utf-8", "replace")
    pkg_name, deps = parse_contents_pkgdeps(meta_text)
    return {
        "file": tbz2_path.name,
        "pkg_name": pkg_name,
        "deps": deps,
        "payload_count": payload_count,
    }


def download_with_deps(
    roots: List[str],
    cache_dir: pathlib.Path,
    max_packages: int = 24,
    base_url: str = DEFAULT_BASE_URL,
) -> List[Dict[str, object]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    visited_ports: Set[str] = set()
    queue: List[Tuple[str, str]] = []
    for r in roots:
        if "/" in r and r.endswith(".tbz2"):
            port = r.split("/", 1)[0]
            queue.append((port, r.split("/", 1)[1]))
        else:
            queue.append((r, ""))

    results: List[Dict[str, object]] = []
    while queue:
        if len(results) >= max_packages:
            raise RuntimeError("Exceeded --max-packages=%d" % max_packages)
        port, exact = queue.pop(0)
        if port in visited_ports:
            continue
        visited_ports.add(port)
        if exact:
            fname = exact
        else:
            archives = list_port_archives(port, base_url=base_url)
            fname = pick_best_archive(archives)
        url = base_url.rstrip("/") + "/" + port + "/" + fname
        dst = cache_dir / fname
        if not dst.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "OFC-PPC-Stager/1.0"})
            data = urllib.request.urlopen(req, timeout=180).read()
            dst.write_bytes(data)
        info = validate_tarball_file(dst)
        info["port"] = port
        info["bytes"] = dst.stat().st_size
        results.append(info)
        for dep in info["deps"]:
            hint = pkgdep_to_port_hint(dep)
            if hint not in visited_ports:
                queue.append((hint, ""))
    return results


def run_selftest() -> int:
    # 1. Extract root gate
    validate_extract_root("/opt/local")
    validate_extract_root("/Developer_PPC")
    for bad in ("/", "/usr", "/usr/local", "/System/Library"):
        try:
            validate_extract_root(bad)
            print("[FAIL] Did not block extract root:", bad)
            return 1
        except RuntimeError:
            pass

    # 2. Tar member gate
    assert validate_archive_member("./+CONTENTS") == "meta"
    assert validate_archive_member("./opt/local/lib/libcrypto.3.dylib") == "payload"
    for bad_m in ("/usr/lib/libSystem.B.dylib", "./usr/lib/foo.dylib", "./opt/local/../../etc/hosts", "./System/Library/x"):
        try:
            validate_archive_member(bad_m)
            print("[FAIL] Did not block tar member:", bad_m)
            return 1
        except RuntimeError:
            pass

    # 3. pkgdep parser
    name, deps = parse_contents_pkgdeps("@name openssl3-3.6.5_0\n@pkgdep zlib-1.3.2_0\n@pkgdep libgcc10-runtime-10.5.0_0\n")
    assert name == "openssl3-3.6.5_0"
    assert deps == ["zlib-1.3.2_0", "libgcc10-runtime-10.5.0_0"]
    assert pkgdep_to_port_hint("zlib-1.3.2_0") == "zlib"
    assert pkgdep_to_port_hint("libgcc10-runtime-10.5.0_0") == "libgcc10-runtime"
    assert pkgdep_to_port_hint("sqlite3-3.54.1_1") == "sqlite3"
    assert pick_best_archive(["a-1.0_0.darwin_10.ppc.tbz2", "a-1.1_0.darwin_10.ppc.tbz2"]) == "a-1.1_0.darwin_10.ppc.tbz2"

    print("[SELFTEST] PASS: extract-root gate(4/4 blocked), member gate(4/4 blocked), +CONTENTS/pkgdep parser OK")
    return 0


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Safe MacPorts PPC binary package fetcher/validator.")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--fetch", nargs="+", help="Port names or port/archive.tbz2 specs to fetch with deps.")
    ap.add_argument("--cache-dir", default="macports_ppc_cache")
    ap.add_argument("--max-packages", type=int, default=24)
    args = ap.parse_args(argv)
    if args.selftest:
        return run_selftest()
    if args.fetch:
        res = download_with_deps(args.fetch, pathlib.Path(args.cache_dir), max_packages=args.max_packages)
        for item in res:
            print("%s (%d KB, %d payload files) deps=%s" % (item["file"], int(item["bytes"]) // 1024, item["payload_count"], item["deps"]))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
