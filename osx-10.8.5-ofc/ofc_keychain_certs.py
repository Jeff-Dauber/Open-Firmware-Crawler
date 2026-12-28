#!/usr/bin/env python
"""
ofc_keychain_certs.py v2.0.1 - Strictly Additive OS X Modern Root CA Installer.

Safety invariant:
  NEVER deletes, modifies, or distrusts any existing certificate in
  /System/Library/Keychains/SystemRootCertificates.keychain or
  /Library/Keychains/System.keychain.
  Only adds missing non-expired Root CAs from the bundled Mozilla/OFC PEM
  bundle (and optionally target curl-ca-bundle.crt) into System.keychain,
  and appends missing certs additively into /etc/ssl/cert.pem.

Compatible with Python 2.6/2.7 and Python 3.x (pure stdlib).
"""
from __future__ import print_function

import base64
import datetime
import gc
import hashlib
import json
import optparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

VERSION = "2.0.1"

SYS_ROOT_KC = "/System/Library/Keychains/SystemRootCertificates.keychain"
SYS_KC = "/Library/Keychains/System.keychain"
BACKUP_DIR = "/var/db/ofc_keychain_backup"
BACKUP_KC = os.path.join(BACKUP_DIR, "System.keychain.bak")
DEFAULT_PEM_SOURCES = (
    "/usr/local/ofc/ofc_modern_roots.pem",
    "/opt/local/share/curl/curl-ca-bundle.crt",
)
ETC_SSL_CERT = "/etc/ssl/cert.pem"

PEM_RE = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S)
SHA1_RE = re.compile(r"SHA-1 hash:\s*([0-9A-Fa-f]{40})")
OSSL_SHA1_RE = re.compile(r"SHA1 Fingerprint=([0-9A-Fa-f:]+)")
OSSL_NOT_AFTER_RE = re.compile(r"notAfter=(.+)")
MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def _to_str(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", "replace")
    return data


def _to_bytes(data):
    if isinstance(data, bytes):
        return data
    return data.encode("utf-8")


def _run_cmd(argv, stdin_bytes=None):
    gc_was_enabled = gc.isenabled()
    try:
        if gc_was_enabled:
            gc.disable()
        proc = subprocess.Popen(
            list(argv),
            stdin=subprocess.PIPE if stdin_bytes is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out, err = proc.communicate(stdin_bytes)
        return proc.returncode, _to_str(out or b""), _to_str(err or b"")
    except Exception:
        return 127, "", str(sys.exc_info()[1])
    finally:
        if gc_was_enabled:
            gc.enable()


def _b(buf, idx):
    v = buf[idx]
    if isinstance(v, int):
        return v
    return ord(v)


def _der_read_tlv(buf, pos, end):
    """Read one ASN.1 DER TLV -> (tag, val_start, val_end, next_pos) or None."""
    if pos + 2 > end:
        return None
    tag = _b(buf, pos)
    lb = _b(buf, pos + 1)
    pos += 2
    if lb < 0x80:
        length = lb
    else:
        nbytes = lb & 0x7F
        if nbytes == 0 or nbytes > 4 or pos + nbytes > end:
            return None
        length = 0
        for i in range(nbytes):
            length = (length << 8) | _b(buf, pos + i)
        pos += nbytes
    val_end = pos + length
    if val_end > end:
        return None
    return tag, pos, val_end, val_end


def _der_decode_oid(buf, start, end):
    if start >= end:
        return ""
    first = _b(buf, start)
    parts = [str(first // 40), str(first % 40)]
    val = 0
    for i in range(start + 1, end):
        byte = _b(buf, i)
        val = (val << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            parts.append(str(val))
            val = 0
    return ".".join(parts)


def _der_parse_time(tag, raw_bytes):
    s = _to_str(raw_bytes).strip()
    if s.endswith("Z"):
        s = s[:-1]
    try:
        if tag == 0x17 and len(s) >= 12:
            yy = int(s[0:2])
            year = 1900 + yy if yy >= 50 else 2000 + yy
            return datetime.datetime(year, int(s[2:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]))
        if tag == 0x18 and len(s) >= 14:
            return datetime.datetime(int(s[0:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]), int(s[12:14]))
    except Exception:
        return None
    return None


_OID_LABELS = {
    "2.5.4.3": "CN",
    "2.5.4.6": "C",
    "2.5.4.10": "O",
    "2.5.4.11": "OU",
}


def _inspect_pem_der(pem_text):
    """Pure-Python ASN.1 DER X.509 parser (zero subprocess forks, Py2.5-safe)."""
    lines = []
    in_body = False
    for line in pem_text.splitlines():
        s = line.strip()
        if s.startswith("-----BEGIN CERTIFICATE-----"):
            in_body = True
            continue
        if s.startswith("-----END CERTIFICATE-----"):
            break
        if in_body and s:
            lines.append(s)
    if not lines:
        return None
    try:
        der = base64.b64decode(_to_bytes("".join(lines)))
    except Exception:
        return None
    if len(der) < 32:
        return None
    sha1 = hashlib.sha1(der).hexdigest().upper()
    outer = _der_read_tlv(der, 0, len(der))
    if not outer or outer[0] != 0x30:
        return None
    tbs = _der_read_tlv(der, outer[1], outer[2])
    if not tbs or tbs[0] != 0x30:
        return None
    pos, tbs_end = tbs[1], tbs[2]
    # Optional explicit [0] version
    first = _der_read_tlv(der, pos, tbs_end)
    if not first:
        return None
    if first[0] == 0xA0:
        pos = first[3]
    # Skip serialNumber (0x02), signature (0x30), issuer (0x30)
    for _ in range(3):
        item = _der_read_tlv(der, pos, tbs_end)
        if not item:
            return None
        pos = item[3]
    # Validity SEQUENCE { notBefore, notAfter }
    validity = _der_read_tlv(der, pos, tbs_end)
    if not validity or validity[0] != 0x30:
        return None
    nb = _der_read_tlv(der, validity[1], validity[2])
    if not nb:
        return None
    na = _der_read_tlv(der, nb[3], validity[2])
    if not na or na[0] not in (0x17, 0x18):
        return None
    exp_dt = _der_parse_time(na[0], der[na[1]:na[2]])
    if exp_dt is None:
        return None
    pos = validity[3]
    # Subject Name SEQUENCE of SET of SEQUENCE { OID, value }
    subj_parts = []
    subj_seq = _der_read_tlv(der, pos, tbs_end)
    if subj_seq and subj_seq[0] == 0x30:
        sp = subj_seq[1]
        while sp < subj_seq[2]:
            rdn = _der_read_tlv(der, sp, subj_seq[2])
            if not rdn:
                break
            sp = rdn[3]
            if rdn[0] != 0x31:
                continue
            attr = _der_read_tlv(der, rdn[1], rdn[2])
            if not attr or attr[0] != 0x30:
                continue
            oid_tlv = _der_read_tlv(der, attr[1], attr[2])
            if not oid_tlv or oid_tlv[0] != 0x06:
                continue
            val_tlv = _der_read_tlv(der, oid_tlv[3], attr[2])
            if not val_tlv:
                continue
            label = _OID_LABELS.get(_der_decode_oid(der, oid_tlv[1], oid_tlv[2]))
            if label:
                raw_val = _to_str(der[val_tlv[1]:val_tlv[2]])
                if not isinstance(raw_val, type(u"")):
                    raw_val = raw_val.decode("utf-8", "replace")
                subj_parts.append(u"{0}={1}".format(label, raw_val))
    now_utc = datetime.datetime.utcnow()
    return {
        "sha1": sha1,
        "subject": (u"/" + u"/".join(subj_parts)) if subj_parts else u"",
        "not_after": exp_dt.strftime("%Y-%m-%d"),
        "is_expired": (exp_dt < now_utc),
        "pem": pem_text.strip() + "\n",
    }


def _parse_not_after(text):
    """Parse OpenSSL x509 -enddate string like 'Jun 22 00:00:00 2036 GMT'."""
    m = OSSL_NOT_AFTER_RE.search(text or "")
    if not m:
        return None
    raw = m.group(1).strip()
    parts = raw.split()
    if len(parts) < 4:
        return None
    mon = MONTHS.get(parts[0])
    if not mon:
        return None
    try:
        day = int(parts[1])
        hms = parts[2].split(":")
        hour, minute, second = int(hms[0]), int(hms[1]), int(hms[2])
        year = int(parts[3])
        return datetime.datetime(year, mon, day, hour, minute, second)
    except Exception:
        return None


def find_openssl_bin():
    for cand in ("/usr/bin/openssl", "/opt/local/bin/openssl", "/opt/ofc_ports/bin/openssl"):
        if os.path.isfile(cand):
            return cand
    return "openssl"


def inspect_pem_cert(pem_text, openssl_bin=None, runner=_run_cmd):
    """Return dict {sha1, subject, not_after, is_expired, pem} or None."""
    if runner is _run_cmd:
        der_info = _inspect_pem_der(pem_text)
        if der_info is not None:
            return der_info
    if openssl_bin is None:
        openssl_bin = find_openssl_bin()
    rc, out, _ = runner(
        [openssl_bin, "x509", "-noout", "-fingerprint", "-sha1", "-subject", "-enddate"],
        stdin_bytes=_to_bytes(pem_text),
    )
    if rc != 0 or not out:
        return None
    m_sha = OSSL_SHA1_RE.search(out)
    if not m_sha:
        return None
    sha1 = m_sha.group(1).replace(":", "").upper()
    subj = ""
    for line in out.splitlines():
        if line.startswith("subject="):
            subj = line[len("subject="):].strip()
            break
    exp_dt = _parse_not_after(out)
    now_utc = datetime.datetime.utcnow()
    is_expired = (exp_dt is not None and exp_dt < now_utc)
    return {
        "sha1": sha1,
        "subject": subj,
        "not_after": exp_dt.strftime("%Y-%m-%d") if exp_dt else "",
        "is_expired": is_expired,
        "pem": pem_text.strip() + "\n",
    }


def extract_pems_from_file(path):
    if not path or not os.path.isfile(path):
        return []
    fh = open(path, "rb")
    try:
        raw = _to_str(fh.read())
    finally:
        fh.close()
    return PEM_RE.findall(raw)


def read_keychain_sha1s(kc_path, runner=_run_cmd):
    rc, out, err = runner(["/usr/bin/security", "find-certificate", "-a", "-Z", kc_path])
    if rc != 0:
        return None, err.strip() or ("security exited %d" % rc)
    shas = set()
    for m in SHA1_RE.findall(out):
        shas.add(m.upper())
    return shas, ""


def collect_candidate_roots(pem_sources, openssl_bin=None, runner=_run_cmd):
    """Deduplicate PEM certs across pem_sources by SHA-1; keep non-expired."""
    by_sha = {}
    skipped_expired = 0
    invalid = 0
    for src in pem_sources:
        if not src or not os.path.isfile(src):
            continue
        for pem in extract_pems_from_file(src):
            info = inspect_pem_cert(pem, openssl_bin=openssl_bin, runner=runner)
            if not info:
                invalid += 1
                continue
            if info["is_expired"]:
                skipped_expired += 1
                continue
            if info["sha1"] not in by_sha:
                info["source"] = src
                by_sha[info["sha1"]] = info
    return by_sha, skipped_expired, invalid


def audit_keychains(
    pem_sources=DEFAULT_PEM_SOURCES,
    sys_root_kc=SYS_ROOT_KC,
    sys_kc=SYS_KC,
    runner=_run_cmd,
    openssl_bin=None,
):
    root_shas, err1 = read_keychain_sha1s(sys_root_kc, runner=runner)
    sys_shas, err2 = read_keychain_sha1s(sys_kc, runner=runner)
    if root_shas is None or sys_shas is None:
        return {
            "ok": False,
            "error": err1 or err2 or "keychain_read_failed",
        }
    all_kc_shas = root_shas | sys_shas
    candidates, skipped_expired, invalid = collect_candidate_roots(
        pem_sources, openssl_bin=openssl_bin, runner=runner
    )
    missing = []
    for sha in sorted(candidates.keys()):
        if sha not in all_kc_shas:
            item = candidates[sha]
            missing.append({
                "sha1": sha,
                "subject": item["subject"],
                "not_after": item["not_after"],
                "source": item["source"],
            })
    return {
        "ok": True,
        "version": VERSION,
        "sys_root_count": len(root_shas),
        "sys_kc_count": len(sys_shas),
        "total_unique_kc_count": len(all_kc_shas),
        "candidate_valid_count": len(candidates),
        "skipped_expired": skipped_expired,
        "invalid_pem_count": invalid,
        "missing_count": len(missing),
        "missing": missing,
        "sources_used": [s for s in pem_sources if s and os.path.isfile(s)],
    }


def merge_etc_ssl_cert_additive(cert_pem_path, candidates, openssl_bin=None, runner=_run_cmd):
    """Additively append missing non-expired certs into /etc/ssl/cert.pem (never removes old certs)."""
    existing_shas = set()
    existing_raw = b""
    if os.path.isfile(cert_pem_path):
        bak_path = cert_pem_path + ".ofc_pre_additive_bak"
        if not os.path.isfile(bak_path):
            shutil.copyfile(cert_pem_path, bak_path)
        fh = open(cert_pem_path, "rb")
        try:
            existing_raw = fh.read()
        finally:
            fh.close()
        for pem in PEM_RE.findall(_to_str(existing_raw)):
            info = inspect_pem_cert(pem, openssl_bin=openssl_bin, runner=runner)
            if info:
                existing_shas.add(info["sha1"])
    to_append = []
    for sha in sorted(candidates.keys()):
        if sha not in existing_shas:
            to_append.append(candidates[sha]["pem"])
    if not to_append:
        return {"updated": False, "existing_count": len(existing_shas), "added": 0}
    parent = os.path.dirname(os.path.abspath(cert_pem_path))
    if not os.path.isdir(parent):
        os.makedirs(parent)
    new_bytes = existing_raw
    if new_bytes and not new_bytes.endswith(b"\n"):
        new_bytes += b"\n"
    new_bytes += b"# OFC ADDITIVE MODERN ROOTS\n"
    new_bytes += _to_bytes("\n".join(to_append))
    fd, tmp_p = tempfile.mkstemp(prefix=".ofc_ca_", dir=parent)
    try:
        try:
            pos = 0
            while pos < len(new_bytes):
                n = os.write(fd, new_bytes[pos:])
                if n <= 0:
                    raise IOError("short write")
                pos += n
        finally:
            os.close(fd)
        os.chmod(tmp_p, 0o644)
        if os.name == "nt" and os.path.exists(cert_pem_path):
            os.unlink(cert_pem_path)
        os.rename(tmp_p, cert_pem_path)
    except Exception:
        if os.path.exists(tmp_p):
            try:
                os.unlink(tmp_p)
            except OSError:
                pass
        raise
    return {"updated": True, "existing_count": len(existing_shas), "added": len(to_append)}


def apply_additive_roots(
    pem_sources=DEFAULT_PEM_SOURCES,
    sys_root_kc=SYS_ROOT_KC,
    sys_kc=SYS_KC,
    backup_kc=BACKUP_KC,
    etc_ssl_cert=ETC_SSL_CERT,
    update_etc_ssl=True,
    runner=_run_cmd,
    openssl_bin=None,
    dry_run=False,
):
    pre_root_shas, err1 = read_keychain_sha1s(sys_root_kc, runner=runner)
    pre_sys_shas, err2 = read_keychain_sha1s(sys_kc, runner=runner)
    if pre_root_shas is None or pre_sys_shas is None:
        return {"ok": False, "error": err1 or err2 or "keychain_read_failed"}
    pre_all = pre_root_shas | pre_sys_shas

    candidates, skipped_expired, invalid = collect_candidate_roots(
        pem_sources, openssl_bin=openssl_bin, runner=runner
    )
    missing_shas = [s for s in sorted(candidates.keys()) if s not in pre_all]

    if not dry_run and missing_shas and os.path.isfile(sys_kc) and not os.path.isfile(backup_kc):
        bdir = os.path.dirname(os.path.abspath(backup_kc))
        if not os.path.isdir(bdir):
            os.makedirs(bdir)
        shutil.copyfile(sys_kc, backup_kc)
        os.chmod(backup_kc, 0o600)

    added_ok = []
    add_failed = []
    td = tempfile.mkdtemp(prefix="ofc_kc_add_")
    try:
        for idx, sha in enumerate(missing_shas):
            info = candidates[sha]
            cpath = os.path.join(td, "root_{0:03d}_{1}.pem".format(idx + 1, sha[:8]))
            fh = open(cpath, "wb")
            try:
                fh.write(_to_bytes(info["pem"]))
            finally:
                fh.close()
            if dry_run:
                added_ok.append({"sha1": sha, "subject": info["subject"], "dry_run": True})
                continue
            rc, out, err = runner([
                "/usr/bin/security", "add-trusted-cert",
                "-d", "-r", "trustRoot",
                "-k", sys_kc,
                cpath,
            ])
            if rc == 0:
                added_ok.append({"sha1": sha, "subject": info["subject"]})
            else:
                add_failed.append({
                    "sha1": sha,
                    "subject": info["subject"],
                    "rc": rc,
                    "err": (err or out).strip()[:200],
                })
    finally:
        shutil.rmtree(td)

    etc_res = None
    if update_etc_ssl and not dry_run:
        etc_res = merge_etc_ssl_cert_additive(
            etc_ssl_cert, candidates, openssl_bin=openssl_bin, runner=runner
        )

    post_root_shas, _ = read_keychain_sha1s(sys_root_kc, runner=runner)
    post_sys_shas, _ = read_keychain_sha1s(sys_kc, runner=runner)
    if post_root_shas is None or post_sys_shas is None:
        return {"ok": False, "error": "post_keychain_read_failed"}
    post_all = post_root_shas | post_sys_shas
    removed = sorted(list(pre_all - post_all))
    still_missing = [s for s in sorted(candidates.keys()) if s not in post_all]

    ok = (len(removed) == 0) and (len(add_failed) == 0)
    if not dry_run:
        ok = ok and (len(still_missing) == 0)

    return {
        "ok": ok,
        "version": VERSION,
        "dry_run": dry_run,
        "pre_sys_root_count": len(pre_root_shas),
        "pre_sys_kc_count": len(pre_sys_shas),
        "post_sys_root_count": len(post_root_shas),
        "post_sys_kc_count": len(post_sys_shas),
        "removed_count": len(removed),
        "removed": removed,
        "added_count": len(added_ok),
        "add_failed_count": len(add_failed),
        "add_failed": add_failed,
        "still_missing_count": len(still_missing),
        "skipped_expired": skipped_expired,
        "invalid_pem_count": invalid,
        "etc_ssl_cert": etc_res,
        "backup_kc_exists": os.path.isfile(backup_kc),
    }


def _run_selftest():
    td = tempfile.mkdtemp(prefix="ofc_kc_self_")
    try:
        pem_file = os.path.join(td, "roots.pem")
        cert_a = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
        cert_b = "-----BEGIN CERTIFICATE-----\nBBBB\n-----END CERTIFICATE-----\n"
        cert_old = "-----BEGIN CERTIFICATE-----\nCCCC\n-----END CERTIFICATE-----\n"
        fh = open(pem_file, "wb")
        fh.write(_to_bytes(cert_a + cert_b + cert_old))
        fh.close()
        etc_cert = os.path.join(td, "cert.pem")
        fh2 = open(etc_cert, "wb")
        fh2.write(_to_bytes(cert_a))
        fh2.close()

        sha_a = "A" * 40
        sha_b = "B" * 40
        sha_old = "C" * 40
        sha_legacy = "D" * 40
        kc_store = {
            SYS_ROOT_KC: set([sha_a, sha_legacy]),
            SYS_KC: set([]),
        }

        def fake_runner(argv, stdin_bytes=None):
            if argv[0] == "/usr/bin/security" and argv[1] == "find-certificate":
                kc = argv[4]
                lines = ["SHA-1 hash: {0}".format(s) for s in sorted(kc_store.get(kc, set()))]
                return 0, "\n".join(lines) + "\n", ""
            if argv[0] == "/usr/bin/security" and argv[1] == "add-trusted-cert":
                kc_store[argv[6]].add(sha_b)
                return 0, "", ""
            if "x509" in argv:
                txt = _to_str(stdin_bytes or b"")
                if "AAAA" in txt:
                    return 0, "SHA1 Fingerprint={0}\nsubject= /CN=A\nnotAfter=Jun 22 00:00:00 2036 GMT\n".format(":".join([sha_a[i:i+2] for i in range(0, 40, 2)])), ""
                if "BBBB" in txt:
                    return 0, "SHA1 Fingerprint={0}\nsubject= /CN=B\nnotAfter=Jun 22 00:00:00 2040 GMT\n".format(":".join([sha_b[i:i+2] for i in range(0, 40, 2)])), ""
                if "CCCC" in txt:
                    return 0, "SHA1 Fingerprint={0}\nsubject= /CN=OLD\nnotAfter=Jun 22 00:00:00 2020 GMT\n".format(":".join([sha_old[i:i+2] for i in range(0, 40, 2)])), ""
            return 1, "", "unexpected"

        aud = audit_keychains(pem_sources=(pem_file,), runner=fake_runner, openssl_bin="openssl")
        assert aud["ok"] is True and aud["missing_count"] == 1 and aud["skipped_expired"] == 1, aud
        res = apply_additive_roots(
            pem_sources=(pem_file,),
            backup_kc=os.path.join(td, "bak"),
            etc_ssl_cert=etc_cert,
            runner=fake_runner,
            openssl_bin="openssl",
        )
        assert res["ok"] is True, res
        assert res["removed_count"] == 0, res
        assert res["added_count"] == 1, res
        assert sha_legacy in kc_store[SYS_ROOT_KC]
        assert sha_b in kc_store[SYS_KC]
        assert res["etc_ssl_cert"]["added"] == 1
        print("[PASS] ofc_keychain_certs.py --selftest OK")
        return 0
    finally:
        shutil.rmtree(td)


def main(argv=None):
    parser = optparse.OptionParser(version="ofc_keychain_certs {0}".format(VERSION))
    parser.add_option("--audit", action="store_true", dest="do_audit", default=False)
    parser.add_option("--apply", action="store_true", dest="do_apply", default=False)
    parser.add_option("--dry-run", action="store_true", dest="dry_run", default=False)
    parser.add_option("--no-etc-ssl", action="store_true", dest="no_etc_ssl", default=False)
    parser.add_option("--selftest", action="store_true", dest="do_selftest", default=False)
    parser.add_option("--pem", action="append", dest="pems", default=None)
    opts, _ = parser.parse_args(argv)

    if opts.do_selftest:
        return _run_selftest()
    sources = tuple(opts.pems) if opts.pems else DEFAULT_PEM_SOURCES
    if opts.do_apply:
        res = apply_additive_roots(
            pem_sources=sources,
            update_etc_ssl=(not opts.no_etc_ssl),
            dry_run=opts.dry_run,
        )
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res.get("ok") else 1
    res = audit_keychains(pem_sources=sources)
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
