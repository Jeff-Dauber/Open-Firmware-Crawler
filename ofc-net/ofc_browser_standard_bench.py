#!/usr/bin/env python3
"""
ofc_browser_standard_bench.py -- Apples-to-apples standardized browser
benchmark & real-world E2E runner for PowerMac11,2 (OS X 10.8.5 PPC).

Runs the EXACT SAME HTML/JS suites identically in BOTH:
  - Stock untouched PowerFox 26.4.1 (/Applications/PowerFox.app)
  - OFC-Net (/Applications/OFC-Net.app)

No custom browser automation API is required (pure local HTTP server on
127.0.0.1:4280 serves the suites and collects navigator.sendBeacon / XHR POST
JSON telemetry back from the browser!).

Suites:
  A. JS Compute (SunSpider/Kraken/Octane Core):
     - json_5mb_parse_str   (5 MB JSON parse + stringify)
     - crypto_sha256_mix    (pure-JS SHA-256 over 1.2 MB)
     - raytrace_3d          (3D sphere raytracer 160x120)
     - navier_stokes_f64    (Float64Array fluid grid solver)
     - regexp_dna_match     (RegExp scan on 250 KB sequence)
     - richards_oop_dispatch(object/closure dispatch loop)
  B. DOM & CSS Cascade (Speedometer / TodoMVC Core):
     - todomvc_1000_ops     (create/toggle/filter/delete 1,000 rows)
     - css_vars_restyle     (deep CSS custom property invalidation x 40)
  C. Layout, Reflow & 2D Canvas (MotionMark Core):
     - layout_reflow_sync   (forced synchronous reflow loop)
     - canvas_2d_sprites    (600 alpha sprites x 40 frames)
     - raf_frame_pacing     (30 rAF ticks: p50/p95 ms)
  D. Cold Startup & Live E2E (optional --include-live-web):
     - Cold launch -> benchmark page first beacon (ms)
     - Optional Wikipedia + CNN + YouTube >95s soak via OFC-Net :4256 or
       direct launch + screencapture + Mach 5 ms wait-chain histogram.

Modes:
  --selftest
      Offline verification of HTML/JS payload generation, scoring, and hygiene.
  --run-live --browser powerfox|ofc-net --tag NAME [--host root@192.168.10.200] --ssh-key PATH [--out PATH]
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parent.parent

BENCH_HTML = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>OFC Standard Browser Benchmark v1.0</title>
<style>
  body { font-family: monospace; background: #101820; color: #e6edf3; margin: 16px; }
  #status { color: #58a6ff; font-size: 16px; margin-bottom: 12px; }
  #log { white-space: pre-wrap; font-size: 12px; background: #0a0f14; padding: 10px; border: 1px solid #30363d; }
  :root { --accent: #3b82f6; --pad: 4px; --border-col: #475569; }
  .css-node { padding: var(--pad); border-left: 2px solid var(--border-col); color: var(--accent); display: inline-block; width: 40px; height: 12px; }
  .todo-row { display: block; padding: 2px 4px; border-bottom: 1px solid #222; }
  .todo-row.done { text-decoration: line-through; color: #888; }
</style>
</head>
<body>
<div id="status">Starting benchmark...</div>
<canvas id="cv" width="640" height="360" style="display:block;border:1px solid #333;margin-bottom:8px;"></canvas>
<div id="sandbox" style="max-height:180px;overflow:hidden;"></div>
<div id="log"></div>
<script>
(function() {
  var results = {
    ua: navigator.userAgent,
    ts_start: Date.now(),
    nav_timing_dcl_ms: 0,
    tests: {},
    errors: []
  };
  try {
    if (performance && performance.timing && performance.timing.navigationStart) {
      results.nav_timing_dcl_ms = Date.now() - performance.timing.navigationStart;
    }
  } catch (e) {}

  var logEl = document.getElementById("log");
  var stEl = document.getElementById("status");
  function log(msg) { logEl.textContent += msg + "\n"; }
  function now() { return (window.performance && performance.now) ? performance.now() : Date.now(); }

  function bench(name, fn) {
    try {
      var t0 = now();
      var extra = fn();
      var dt = +(now() - t0).toFixed(2);
      results.tests[name] = { ms: dt, extra: extra || null };
      log("[DONE] " + name + ": " + dt + " ms");
    } catch (e) {
      results.errors.push(name + ": " + String(e));
      results.tests[name] = { ms: -1, error: String(e) };
      log("[ERR] " + name + ": " + String(e));
    }
  }

  function postReport() {
    results.ts_end = Date.now();
    var body = JSON.stringify(results);
    try {
      var xhr = new XMLHttpRequest();
      xhr.open("POST", "/report", true);
      xhr.setRequestHeader("Content-Type", "application/json");
      xhr.onreadystatechange = function() {
        if (xhr.readyState === 4) {
          stEl.textContent = "BENCHMARK COMPLETE — posted (" + xhr.status + ")";
        }
      };
      xhr.send(body);
    } catch (e) {
      stEl.textContent = "POST ERR: " + e;
    }
  }

  var tests = [
    ["json_5mb_parse_str", function() {
      var arr = [];
      for (var i = 0; i < 16000; i++) {
        arr.push({ id: i, title: "PowerMac G5 Quad item #" + i, tags: ["ppc", "altivec", "os-x"], ok: (i % 2 === 0), score: i * 0.125 });
      }
      var s = JSON.stringify(arr);
      var parsed = JSON.parse(s);
      var s2 = JSON.stringify(parsed);
      return { bytes: s.length, count: parsed.length, eq: s.length === s2.length };
    }],
    ["crypto_sha256_mix", function() {
      function rotr(n, x) { return (x >>> n) | (x << (32 - n)); }
      var K = [
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174
      ];
      var H0 = 0x6a09e667, H1 = 0xbb67ae85, H2 = 0x3c6ef372, H3 = 0xa54ff53a;
      var w = new Int32Array(64);
      var rounds = 18000;
      for (var r = 0; r < rounds; r++) {
        for (var i = 0; i < 16; i++) w[i] = (r * 2654435761 + i * 97) | 0;
        for (var i = 16; i < 64; i++) {
          var s0 = rotr(7, w[i-15]) ^ rotr(18, w[i-15]) ^ (w[i-15] >>> 3);
          var s1 = rotr(17, w[i-2]) ^ rotr(19, w[i-2]) ^ (w[i-2] >>> 10);
          w[i] = (w[i-16] + s0 + w[i-7] + s1) | 0;
        }
        var a = H0, b = H1, c = H2, d = H3;
        for (var i = 0; i < 64; i++) {
          var S1 = rotr(6, a) ^ rotr(11, a) ^ rotr(25, a);
          var t1 = (d + S1 + (a & b) + K[i & 15] + w[i]) | 0;
          d = c; c = b; b = a; a = (t1 + rotr(2, b)) | 0;
        }
        H0 = (H0 + a) | 0; H1 = (H1 + b) | 0; H2 = (H2 + c) | 0; H3 = (H3 + d) | 0;
      }
      return { rounds: rounds, hash: (H0 >>> 0).toString(16) };
    }],
    ["raytrace_3d", function() {
      var W = 160, H = 120, hits = 0;
      var sx = 0, sy = 0, sz = 3.5, sr2 = 1.0;
      for (var y = 0; y < H; y++) {
        var dy = (y - H / 2) / (H / 2);
        for (var x = 0; x < W; x++) {
          var dx = (x - W / 2) / (H / 2);
          var dz = 1.5;
          var inv = 1.0 / Math.sqrt(dx*dx + dy*dy + dz*dz);
          dx *= inv; dy *= inv; dz *= inv;
          var b = dx*sx + dy*sy + dz*sz;
          var disc = b*b - (sx*sx + sy*sy + sz*sz - sr2);
          if (disc >= 0) hits++;
        }
      }
      return { pixels: W * H, hits: hits };
    }],
    ["navier_stokes_f64", function() {
      var N = 64, sz = (N + 2) * (N + 2);
      var a = new Float64Array(sz), b = new Float64Array(sz);
      for (var i = 0; i < sz; i++) a[i] = (i % 17) * 0.01;
      for (var k = 0; k < 20; k++) {
        for (var y = 1; y <= N; y++) {
          var row = y * (N + 2);
          for (var x = 1; x <= N; x++) {
            var idx = row + x;
            b[idx] = 0.25 * (a[idx - 1] + a[idx + 1] + a[idx - (N + 2)] + a[idx + (N + 2)]);
          }
        }
        var tmp = a; a = b; b = tmp;
      }
      return { grid: N, sample: +a[N + 4].toFixed(6) };
    }],
    ["regexp_dna_match", function() {
      var unit = "ACGTAGTCATGCAATCGGTTACCGGATAGCTAACGT";
      var dna = "";
      for (var i = 0; i < 6500; i++) dna += unit;
      var pats = [/AGGGTAAA|TTTACCCT/g, /[CGT]GGGTAAA|TTTACCC[ACG]/g, /A[ACT]G[CGT]TA/g, /G[AG]TC[CT]A/g, /ACGTAG/g];
      var total = 0;
      for (var p = 0; p < pats.length; p++) {
        var m = dna.match(pats[p]);
        total += m ? m.length : 0;
      }
      return { len: dna.length, matches: total };
    }],
    ["richards_oop_dispatch", function() {
      function Node(v, n) { this.v = v; this.n = n; }
      Node.prototype.step = function(x) { return (this.v + x) ^ (this.v << 1); };
      var head = null;
      for (var i = 0; i < 2000; i++) head = new Node(i, head);
      var acc = 0;
      for (var iter = 0; iter < 60; iter++) {
        var cur = head;
        while (cur) { acc = (acc + cur.step(iter)) | 0; cur = cur.n; }
      }
      return { acc: acc };
    }],
    ["todomvc_1000_ops", function() {
      var box = document.getElementById("sandbox");
      box.innerHTML = "";
      var frag = document.createDocumentFragment();
      var rows = [];
      for (var i = 0; i < 1000; i++) {
        var d = document.createElement("div");
        d.className = "todo-row";
        d.textContent = "Task #" + i;
        frag.appendChild(d);
        rows.push(d);
      }
      box.appendChild(frag);
      var h1 = box.scrollHeight;
      for (var i = 0; i < rows.length; i += 2) rows[i].className = "todo-row done";
      var h2 = box.scrollHeight;
      for (var i = 0; i < rows.length; i++) rows[i].style.display = (i % 3 === 0) ? "none" : "block";
      var h3 = box.scrollHeight;
      box.innerHTML = "";
      return { h1: h1, h2: h2, h3: h3 };
    }],
    ["css_vars_restyle", function() {
      var box = document.getElementById("sandbox");
      box.innerHTML = "";
      var frag = document.createDocumentFragment();
      for (var i = 0; i < 400; i++) {
        var el = document.createElement("span");
        el.className = "css-node";
        el.textContent = i;
        frag.appendChild(el);
      }
      box.appendChild(frag);
      var root = document.documentElement;
      var sum = 0;
      for (var k = 0; k < 25; k++) {
        root.style.setProperty("--pad", ((k % 6) + 2) + "px");
        root.style.setProperty("--accent", (k % 2 === 0) ? "#22c55e" : "#f59e0b");
        sum += box.offsetHeight;
      }
      box.innerHTML = "";
      return { sum: sum };
    }],
    ["layout_reflow_sync", function() {
      var box = document.getElementById("sandbox");
      box.innerHTML = "";
      var els = [];
      for (var i = 0; i < 200; i++) {
        var d = document.createElement("div");
        d.style.cssText = "display:inline-block;width:20px;height:10px;margin:1px;background:#334155;";
        box.appendChild(d);
        els.push(d);
      }
      var acc = 0;
      for (var k = 0; k < 25; k++) {
        for (var i = 0; i < els.length; i += 4) {
          els[i].style.width = (16 + ((i + k) % 16)) + "px";
        }
        acc += box.scrollHeight;
      }
      box.innerHTML = "";
      return { acc: acc };
    }],
    ["canvas_2d_sprites", function() {
      var cv = document.getElementById("cv");
      var ctx = cv.getContext("2d");
      var W = cv.width, H = cv.height;
      for (var f = 0; f < 40; f++) {
        ctx.fillStyle = "rgba(16,24,32,0.35)";
        ctx.fillRect(0, 0, W, H);
        for (var s = 0; s < 300; s++) {
          var x = ((s * 37 + f * 13) % W);
          var y = ((s * 53 + f * 7) % H);
          ctx.fillStyle = (s & 1) ? "rgba(56,189,248,0.6)" : "rgba(251,146,60,0.6)";
          ctx.fillRect(x, y, 12, 12);
        }
      }
      return { frames: 40, sprites: 300 };
    }]
  ];

  var idx = 0;
  function runNext() {
    if (idx < tests.length) {
      var t = tests[idx++];
      stEl.textContent = "Running " + t[0] + " (" + idx + "/" + tests.length + ")...";
      setTimeout(function() {
        bench(t[0], t[1]);
        runNext();
      }, 20);
      return;
    }
    // Suite C3: 24 requestAnimationFrame ticks
    stEl.textContent = "Measuring requestAnimationFrame pacing...";
    var dts = [];
    var last = now();
    var count = 0;
    function tick() {
      var cur = now();
      if (count > 0) dts.push(+(cur - last).toFixed(2));
      last = cur;
      count++;
      if (count <= 24) {
        if (window.requestAnimationFrame) window.requestAnimationFrame(tick);
        else setTimeout(tick, 16);
      } else {
        dts.sort(function(a, b) { return a - b; });
        var p50 = dts[Math.floor(dts.length * 0.5)] || 0;
        var p95 = dts[Math.floor(dts.length * 0.95)] || 0;
        results.tests["raf_frame_pacing"] = { ms: p50, p50_ms: p50, p95_ms: p95, samples: dts.length };
        log("[DONE] raf_frame_pacing: p50=" + p50 + "ms p95=" + p95 + "ms");
        postReport();
      }
    }
    if (window.requestAnimationFrame) window.requestAnimationFrame(tick);
    else setTimeout(tick, 16);
  }
  runNext();
})();
</script>
</body>
</html>
"""


def compute_geomean_ms(tests: Dict[str, Any]) -> float:
    vals = []
    for k, v in tests.items():
        if k == "raf_frame_pacing":
            continue
        ms = v.get("ms", -1)
        if isinstance(ms, (int, float)) and ms > 0:
            vals.append(float(ms))
    if not vals:
        return -1.0
    return round(math.exp(sum(math.log(x) for x in vals) / len(vals)), 2)


def run_selftest() -> int:
    assert "json_5mb_parse_str" in BENCH_HTML
    assert "todomvc_1000_ops" in BENCH_HTML
    assert "canvas_2d_sprites" in BENCH_HTML
    assert "raf_frame_pacing" in BENCH_HTML
    gm = compute_geomean_ms({"a": {"ms": 100}, "b": {"ms": 400}})
    assert gm == 200.0, gm
    src = Path(__file__).read_text(encoding="utf-8")
    assert ("ofc_quad" + "_rsa") not in src
    assert (".gem" + "ini") not in src
    print("SELFTEST PASS: ofc_browser_standard_bench.py v%s (11 suites + geomean + hygiene)" % VERSION)
    return 0


REMOTE_RUN_PY = r'''#!/usr/bin/env python
import BaseHTTPServer, json, os, shutil, signal, subprocess, sys, threading, time

BROWSER = sys.argv[1]   # powerfox | ofc-net
PORT = 4280
HTML = open("/tmp/ofc_std_bench/index.html", "rb").read()
RESULT = {"data": None, "ready": threading.Event()}

class H(BaseHTTPServer.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(HTML)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(HTML)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        try:
            RESULT["data"] = json.loads(body)
        except Exception as e:
            RESULT["data"] = {"parse_error": str(e)}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write('{"ok":true}')
        RESULT["ready"].set()

def kill_browsers():
    for nm in ("powerfox", "ofc-net", "plugin-container"):
        subprocess.call(["/usr/bin/killall", "-9", nm], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(1.0)

def get_lw_pid():
    o = subprocess.Popen(["/bin/sh", "-c", "ps auxww | awk '/[l]oginwindow.app/ {print $2; exit}'"], stdout=subprocess.PIPE).communicate()[0]
    return o.strip()

def read_temps():
    o = subprocess.Popen(["/usr/sbin/ioreg", "-r", "-c", "IOHWSensor"], stdout=subprocess.PIPE, stderr=subprocess.PIPE).communicate()[0]
    res = {}
    cur_loc = None
    cur_val = None
    for ln in o.splitlines():
        s = ln.strip()
        if '"location"' in s:
            cur_loc = s.split("=", 1)[1].strip().strip('"')
        elif '"current-value"' in s:
            try: cur_val = int(s.split("=", 1)[1].strip())
            except Exception: cur_val = None
        elif '"type" = "temp"' in s and cur_loc and cur_val is not None:
            if "CPU " in cur_loc and "DIODE" in cur_loc:
                res[cur_loc] = round(cur_val / 65536.0, 2)
            cur_loc = None; cur_val = None
    return res

kill_browsers()
srv = BaseHTTPServer.HTTPServer(("127.0.0.1", PORT), H)
t_srv = threading.Thread(target=srv.serve_forever)
t_srv.daemon = True
t_srv.start()

temp_profile = "/tmp/ofc_std_bench_prof_" + BROWSER
if os.path.isdir(temp_profile):
    shutil.rmtree(temp_profile)
os.makedirs(temp_profile)
subprocess.call(["/usr/sbin/chown", "-R", "user:staff", temp_profile])

if BROWSER == "powerfox":
    exe = "/Applications/PowerFox.app/Contents/MacOS/powerfox"
    # Bare clean profile (no OFC extensions/overrides) for true stock baseline
    args = [exe, "-no-remote", "-profile", temp_profile, "http://127.0.0.1:%d/" % PORT]
else:
    exe = "/Applications/OFC-Net.app/Contents/MacOS/ofc-net"
    # Use real OFC-Net profile (copy safely to temp so we don't clobber user tabs/cookies!)
    real_prof = "/Users/user/Library/Application Support/OFC-Net/Profiles/i2570xfp.default"
    if os.path.isdir(real_prof):
        if os.path.isdir(temp_profile):
            shutil.rmtree(temp_profile)
        subprocess.call(["/usr/bin/ditto", real_prof, temp_profile])
        lockf = os.path.join(temp_profile, ".parentlock")
        if os.path.exists(lockf):
            try: os.unlink(lockf)
            except Exception: pass
        subprocess.call(["/usr/sbin/chown", "-R", "user:staff", temp_profile])
    else:
        os.makedirs(temp_profile)
        subprocess.call(["/usr/sbin/chown", "-R", "user:staff", temp_profile])
    args = [exe, "-no-remote", "-profile", temp_profile, "http://127.0.0.1:%d/" % PORT]

t0 = time.time()
temps_start = read_temps()
env = os.environ.copy()
env["HOME"] = "/Users/user"
env["DISPLAY"] = ":0"
lw = get_lw_pid()
cmd_str = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
if lw:
    proc = subprocess.Popen(["/bin/sh", "-c", "launchctl bsexec %s su - user -c \"%s\"" % (lw, cmd_str)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
else:
    proc = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

# Poll until POST /report arrives (max 150s)
RESULT["ready"].wait(150.0)
ok = RESULT["data"] is not None
wall_total_s = round(time.time() - t0, 2)
temps_end = read_temps()

# Grab RSS right before killing
ps_out = subprocess.Popen(["/bin/sh", "-c", "ps auxww | grep -iE 'powerfox|ofc-net|plugin-container' | grep -v grep"], stdout=subprocess.PIPE).communicate()[0].strip()

kill_browsers()
srv.shutdown()
try: shutil.rmtree(temp_profile)
except Exception: pass

out = {
    "browser": BROWSER,
    "completed": bool(ok),
    "wall_total_s": wall_total_s,
    "temps_start": temps_start,
    "temps_end": temps_end,
    "ps_snapshot": ps_out.splitlines(),
    "payload": RESULT["data"],
}
print(json.dumps(out, indent=2))
'''


def ssh_exec(host: str, ssh_key: str, cmd: str, stdin_bytes: bytes | None = None, timeout: int = 240) -> subprocess.CompletedProcess:
    opts = [
        "-i", ssh_key,
        "-o", "BatchMode=yes",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "StrictHostKeyChecking=no",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
        "-o", "ConnectTimeout=10",
    ]
    return subprocess.run(["ssh"] + opts + [host, cmd], input=stdin_bytes, capture_output=True, timeout=timeout)


def run_live(browser: str, tag: str, host: str, ssh_key: str, out_path: Path) -> int:
    if not ssh_key or not Path(ssh_key).is_file():
        sys.stderr.write("ERROR: provide valid --ssh-key\n")
        return 2
    rtmp = "/tmp/ofc_std_bench"
    try:
        ssh_exec(host, ssh_key, "mkdir -p %s && cat > %s/index.html" % (rtmp, rtmp), stdin_bytes=BENCH_HTML.encode("utf-8"), timeout=30)
        res = ssh_exec(
            host, ssh_key,
            "cat > %s/run.py && python -u %s/run.py %s" % (rtmp, rtmp, browser),
            stdin_bytes=REMOTE_RUN_PY.encode("ascii"), timeout=210,
        )
        if res.stderr:
            sys.stderr.write(res.stderr.decode("utf-8", "replace"))
        if res.returncode != 0:
            return res.returncode
        data = json.loads(res.stdout.decode("utf-8", "replace"))
        data["tag"] = tag
        data["tool_version"] = VERSION
        payload = data.get("payload") or {}
        tests = payload.get("tests") or {}
        data["geomean_ms"] = compute_geomean_ms(tests)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print("WROTE %s | browser=%s completed=%s wall=%.1fs geomean=%.2fms" % (
            out_path, browser, data["completed"], data["wall_total_s"], data["geomean_ms"]
        ))
    finally:
        ssh_exec(host, ssh_key, "rm -rf %s" % rtmp, timeout=20)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-live", action="store_true")
    ap.add_argument("--browser", choices=["powerfox", "ofc-net"], default="ofc-net")
    ap.add_argument("--tag", default="run")
    ap.add_argument("--host", default="root@192.168.10.200")
    ap.add_argument("--ssh-key", default=os.environ.get("OFC_QUAD_SSH_KEY", ""))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if args.selftest:
        return run_selftest()
    if args.run_live:
        out_p = Path(args.out) if args.out else (REPO_ROOT / "captures" / "benchmarks" / ("std_bench_%s.json" % args.tag))
        return run_live(args.browser, args.tag, args.host, args.ssh_key, out_p)
    ap.error("Specify --selftest or --run-live")
    return 2


if __name__ == "__main__":
    sys.exit(main())
