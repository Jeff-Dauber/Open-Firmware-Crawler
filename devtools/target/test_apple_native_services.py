#!/usr/bin/env python
# -*- coding: ascii -*-
"""
tools/test_apple_native_services.py -- OFC v2.0.0
Initial read-only diagnostic pass for Apple native services on 10.8.5 OFC (v2 RC1):
  - App Store (storeagent / CommerceKit)
  - iCloud / Apple ID (gsa.apple.com / setup.icloud.com / identity.apple.com)
  - Push / APNS (apsd / courier.push.apple.com)
  - Software Update (swscan.apple.com -> public catalog; OFC-Store parked for RC2)

Pure stdlib (Python 2.6/2.7 and 3.x compatible).
Default mode is --dry-run (zero network traffic, prints exact proxy/bypass
policy and Anisette/AuthKit gap matrix). Pass --live to execute read-only
TCP/TLS HEAD probes (never sends credentials, tokens, or POST bodies).
"""

import json
import optparse
import socket
import ssl
import sys
import time

VERSION = "2.1.0"

# Endpoints classified by TLS pinning / proxy eligibility & known auth gate.
ENDPOINTS = [
    {
        "id": "swscan",
        "service": "Software Update",
        "host": "swscan.apple.com",
        "port": 443,
        "path": "/content/catalogs/others/index-mountainlion-lion-snowleopard-leopard.merged-1.sucatalog",
        "proxy_policy": "allow_tls_proxy",
        "pinned": False,
        "auth_gate": "none (public catalog)",
        "rc1_status": "candidate_for_local_tls13_direct_swscan",
    },
    {
        "id": "appstore_bag",
        "service": "App Store Bag",
        "host": "init.itunes.apple.com",
        "port": 443,
        "path": "/bag.xml?ix=6",
        "proxy_policy": "bypass_pinned_or_observe",
        "pinned": True,
        "auth_gate": "CommerceKit + Apple Root G3 + legacy client UA gate",
        "rc1_status": "partial_bag_only_no_checkout_without_authkit",
    },
    {
        "id": "storeagent_buy",
        "service": "App Store Auth/Buy",
        "host": "buy.itunes.apple.com",
        "port": 443,
        "path": "/WebObjects/MZBuy.woa/wa/authenticate",
        "proxy_policy": "bypass_pinned",
        "pinned": True,
        "auth_gate": "Anisette (X-Apple-I-MD*) + SAP/FairPlay + 2FA + CommerceKit",
        "rc1_status": "blocked_use_manual_or_macports_rc2_store_parked",
    },
    {
        "id": "gsa_apple_id",
        "service": "Apple ID (GSA)",
        "host": "gsa.apple.com",
        "port": 443,
        "path": "/",
        "proxy_policy": "bypass_pinned",
        "pinned": True,
        "auth_gate": "SRP-6a + Anisette (X-Apple-I-MD/-M) + AuthKit (10.12+)",
        "rc1_status": "blocked_transport_only",
    },
    {
        "id": "icloud_setup",
        "service": "iCloud Setup",
        "host": "setup.icloud.com",
        "port": 443,
        "path": "/setup/ws/1/validate",
        "proxy_policy": "bypass_pinned",
        "pinned": True,
        "auth_gate": "AuthKit/Accounts/iCloud daemon + 2FA + modern plist APIs",
        "rc1_status": "blocked_transport_only",
    },
    {
        "id": "apns_courier",
        "service": "APNS / Push (apsd)",
        "host": "courier.push.apple.com",
        "port": 5223,
        "path": "",
        "proxy_policy": "bypass_pinned",
        "pinned": True,
        "auth_gate": "Mutual client cert (activation/push token) + pinned Apple Root",
        "rc1_status": "bypass_pf_redirect_required",
    },
]


def build_pf_bypass_hosts(endpoints=None):
    """Return sorted hosts that MUST be excluded from pf :443 -> :8443 redirect."""
    eps = ENDPOINTS if endpoints is None else endpoints
    out = []
    seen = set()
    for ep in eps:
        if ep.get("pinned") or ep.get("proxy_policy", "").startswith("bypass"):
            h = ep["host"]
            if h not in seen:
                seen.add(h)
                out.append(h)
    out.sort()
    return out


def build_pf_bypass_rules(endpoints=None):
    """Emit ready-to-review pf bypass rules excluding pinned Apple domains from :8443."""
    hosts = build_pf_bypass_hosts(endpoints)
    lines = [
        "# OFC 10.8.5 (v2 RC1) pf bypass rules for pinned Apple native services",
        "table <ofc_apple_bypass> persist { " + ", ".join(hosts) + " }",
        "pass out quick inet proto tcp to <ofc_apple_bypass> port { 443, 5223 } keep state",
        "# Redirect rule MUST come after the bypass above (and skip user _ofctls):",
        "# rdr pass on en0 inet proto tcp from any to !<ofc_apple_bypass> port 443 -> 127.0.0.1 port 8443",
    ]
    return "\n".join(lines) + "\n"


def detect_tls_runtime():
    """Report Python/OpenSSL capability; flag OpenSSL < 1.1 (e.g. stock OS X 10.8.5 0.9.8y)."""
    ov = getattr(ssl, "OPENSSL_VERSION", "unknown")
    ov_info = getattr(ssl, "OPENSSL_VERSION_INFO", None)
    modern_tls = False
    if ov_info is not None and len(ov_info) >= 2:
        modern_tls = (ov_info[0], ov_info[1]) >= (1, 1)
    elif hasattr(ssl, "PROTOCOL_TLSv1_2"):
        modern_tls = True
    warning = None
    if not modern_tls:
        warning = (
            "Local Python OpenSSL (%s) lacks modern TLS 1.2/1.3; use /opt/local/bin/openssl-3 "
            "or local ofc_tls_proxy_daemon for --live HTTPS checks." % ov
        )
    return {
        "python": sys.version.split()[0],
        "openssl_version": ov,
        "supports_modern_tls": modern_tls,
        "supports_sni_context": hasattr(ssl, "create_default_context"),
        "warning": warning,
    }


def _parse_proxy(proxy_str):
    if not proxy_str:
        return None
    p = proxy_str.strip()
    if p.startswith("http://"):
        p = p[len("http://"):]
    p = p.split("/", 1)[0]
    if ":" not in p:
        raise ValueError("Expected host:port for --proxy, got: %r" % (proxy_str,))
    host, port_s = p.rsplit(":", 1)
    port = int(port_s)
    if not host or port <= 0 or port > 65535:
        raise ValueError("Invalid --proxy endpoint: %r" % (proxy_str,))
    return (host, port)


def _open_tcp_or_proxy(host, port, timeout, proxy_addr):
    if proxy_addr is None:
        return socket.create_connection((host, port), timeout=timeout)
    px_host, px_port = proxy_addr
    sock = socket.create_connection((px_host, px_port), timeout=timeout)
    req = "CONNECT %s:%d HTTP/1.1\r\nHost: %s:%d\r\n\r\n" % (host, port, host, port)
    sock.sendall(req.encode("ascii"))
    buf = b""
    while b"\r\n\r\n" not in buf and len(buf) < 8192:
        chunk = sock.recv(1024)
        if not chunk:
            break
        buf += chunk
    first = buf.split(b"\r\n", 1)[0].decode("latin-1", "replace")
    if " 200 " not in first and not first.endswith(" 200"):
        sock.close()
        raise RuntimeError("Proxy CONNECT rejected: %s" % first[:120])
    return sock


def probe_endpoint_live(ep, timeout=6.0, ca_file=None, proxy=None, allow_pinned_proxy=False):
    """Read-only TCP + TLS handshake + optional HTTP HEAD (no credentials)."""
    if timeout <= 0 or timeout != timeout:
        raise ValueError("timeout must be a positive finite number, got %r" % (timeout,))
    host = ep["host"]
    port = ep["port"]
    proxy_addr = _parse_proxy(proxy)
    use_proxy = proxy_addr is not None and (not ep["pinned"] or allow_pinned_proxy)
    res = {
        "id": ep["id"],
        "service": ep["service"],
        "host": host,
        "port": port,
        "proxy_policy": ep["proxy_policy"],
        "pinned": ep["pinned"],
        "via_proxy": bool(use_proxy),
        "proxy_skipped_pinned": bool(proxy_addr is not None and ep["pinned"] and not allow_pinned_proxy),
        "auth_gate": ep["auth_gate"],
        "tcp_ok": False,
        "tls_version": None,
        "cipher": None,
        "http_status": None,
        "apple_headers": {},
        "error": None,
        "latency_ms": None,
    }
    t0 = time.time()
    raw = None
    sock = None
    try:
        raw = _open_tcp_or_proxy(host, port, timeout, proxy_addr if use_proxy else None)
        res["tcp_ok"] = True
        if hasattr(ssl, "create_default_context"):
            if ca_file:
                ctx = ssl.create_default_context(cafile=ca_file)
            else:
                ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(raw, server_hostname=host)
        else:
            if ca_file:
                sock = ssl.wrap_socket(raw, ca_certs=ca_file, cert_reqs=ssl.CERT_REQUIRED)
            else:
                sock = ssl.wrap_socket(raw)
        if hasattr(sock, "version"):
            res["tls_version"] = sock.version()
        if hasattr(sock, "cipher"):
            c = sock.cipher()
            if c:
                res["cipher"] = c[0]
        if ep.get("path"):
            req = "HEAD %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\nUser-Agent: OFC-Probe/%s\r\n\r\n" % (
                ep["path"],
                host,
                VERSION,
            )
            sock.sendall(req.encode("ascii"))
            data = sock.recv(4096)
            text = data.decode("latin-1", "replace")
            if text:
                lines = text.split("\r\n")
                first_ln = lines[0].strip()
                res["http_status"] = first_ln[:80] if first_ln else None
                for ln in lines[1:]:
                    if ":" in ln:
                        k, v = ln.split(":", 1)
                        kl = k.strip().lower()
                        if kl.startswith("x-apple") or kl in ("server", "location", "www-authenticate"):
                            res["apple_headers"][kl] = v.strip()[:120]
    except Exception as exc:
        res["error"] = "%s: %s" % (exc.__class__.__name__, str(exc)[:160])
    finally:
        res["latency_ms"] = int((time.time() - t0) * 1000.0)
        for s in (sock, raw):
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
    return res


def build_report(live=False, timeout=6.0, ca_file=None, proxy=None, allow_pinned_proxy=False):
    if timeout <= 0 or timeout != timeout:
        raise ValueError("timeout must be a positive finite number, got %r" % (timeout,))
    bypass_hosts = build_pf_bypass_hosts(ENDPOINTS)
    items = []
    for ep in ENDPOINTS:
        if live:
            items.append(probe_endpoint_live(
                ep,
                timeout=timeout,
                ca_file=ca_file,
                proxy=proxy,
                allow_pinned_proxy=allow_pinned_proxy,
            ))
        else:
            items.append({
                "id": ep["id"],
                "service": ep["service"],
                "host": ep["host"],
                "port": ep["port"],
                "proxy_policy": ep["proxy_policy"],
                "pinned": ep["pinned"],
                "auth_gate": ep["auth_gate"],
                "rc1_status": ep["rc1_status"],
                "mode": "dry_run",
            })
    return {
        "tool": "test_apple_native_services.py",
        "version": VERSION,
        "release": "10.8.5 OFC (v2 RC1)",
        "mode": "live_readonly" if live else "dry_run",
        "tls_runtime": detect_tls_runtime(),
        "pf_bypass_hosts": bypass_hosts,
        "pf_bypass_rules": build_pf_bypass_rules(ENDPOINTS),
        "summary": (
            "Local TLS 1.3 (OpenSSL 3.6.5 + ofc_tls_local_ca) solves transport only. "
            "Pinned Apple auth/push domains MUST bypass pf redirect; Anisette/SRP-6a/AuthKit/CommerceKit "
            "remain post-RC1 gaps. OFC-Store is parked for RC2; use manual/MacPorts installs in RC1."
        ),
        "endpoints": items,
    }


def _selftest():
    rep = build_report(live=False)
    assert rep["version"] == VERSION
    assert rep["mode"] == "dry_run"
    assert len(rep["endpoints"]) == 6
    assert "tls_runtime" in rep and "openssl_version" in rep["tls_runtime"]
    byp = rep["pf_bypass_hosts"]
    for must_bypass in (
        "gsa.apple.com",
        "setup.icloud.com",
        "buy.itunes.apple.com",
        "courier.push.apple.com",
        "init.itunes.apple.com",
    ):
        assert must_bypass in byp, "missing bypass host: " + must_bypass
    assert "swscan.apple.com" not in byp, "swscan should remain proxy-eligible"
    assert "table <ofc_apple_bypass>" in rep["pf_bypass_rules"]
    for h in byp:
        assert h in rep["pf_bypass_rules"]
    assert _parse_proxy("http://127.0.0.1:8443") == ("127.0.0.1", 8443)
    bad_proxy = False
    try:
        _parse_proxy("invalid-no-port")
    except ValueError:
        bad_proxy = True
    assert bad_proxy, "expected ValueError on bad --proxy"
    bad_to = False
    try:
        build_report(live=False, timeout=-1.0)
    except ValueError:
        bad_to = True
    assert bad_to, "expected ValueError on non-positive --timeout"
    for item in rep["endpoints"]:
        assert item["mode"] == "dry_run"
    print("APPLE_SERVICES_PROBE_SELFTEST: PASS (6 endpoints, %d pinned bypass hosts, pf rules + proxy/TLS checks OK, 0 network calls)" % len(byp))
    return 0


def main():
    op = optparse.OptionParser(usage="%prog [--dry-run | --live | --selftest] [--ca-file PEM] [--proxy HOST:PORT]")
    op.add_option("--live", action="store_true", default=False, help="Run read-only TCP/TLS/HEAD probes")
    op.add_option("--dry-run", action="store_true", default=False, help="Print policy matrix without network calls (default)")
    op.add_option("--timeout", type="float", default=6.0, help="Per-endpoint timeout seconds (>0)")
    op.add_option("--ca-file", default=None, help="Optional CA PEM bundle (e.g. /usr/local/ofc/ofc_modern_roots.pem)")
    op.add_option("--proxy", default=None, help="Optional local HTTP CONNECT proxy HOST:PORT (skips pinned hosts by default)")
    op.add_option("--allow-pinned-proxy", action="store_true", default=False, help="Diagnostic only: also tunnel pinned Apple hosts through --proxy")
    op.add_option("--selftest", action="store_true", default=False, help="Run offline self-test")
    opts, _args = op.parse_args()
    if opts.selftest:
        return _selftest()
    rep = build_report(
        live=bool(opts.live),
        timeout=opts.timeout,
        ca_file=opts.ca_file,
        proxy=opts.proxy,
        allow_pinned_proxy=bool(opts.allow_pinned_proxy),
    )
    sys.stdout.write(json.dumps(rep, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
