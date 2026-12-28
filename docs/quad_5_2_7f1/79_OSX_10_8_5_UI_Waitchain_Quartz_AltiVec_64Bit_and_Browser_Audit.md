# 79 — Live `OS X 10.8.5-OFC1` UI Waitchain, Quartz/AltiVec/64-Bit Audit, Wi-Fi/TLS 1.2 Proof & Browser Matrix

**Target:** Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP` @ `2.50 GHz` / `1.25 GHz` FSB, `4,608 MB` RAM, `OS X 10.8.5` Build `12F45-OFC1` / `Darwin 12.5.0`)  
**Live Evidence:**
- `live_10_8_5_ui_waitchain_and_ssl_capture.txt`
- `live_10_8_5_wifi_internet_and_tls_verified.txt`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Full Hardware Acceleration Confirmed Live on `10.8.5-OFC1` — Sluggishness Is NOT Missing Quartz/AltiVec/64-Bit:**  
   Live `sysctl` and `ioreg` confirm **`hw.optional.altivec = 1`**, **`hw.cpu64bit_capable = 1`** (`ppc64` `reroute64`), **`hw.memsize = 4,831,838,208 B` (`4.5 GiB`)**, and active **Quartz Extreme** (`NVKernel` / `GeForceFXGLDriverPPC` `1.5.48.6`, `AccelCaps = 3`, `NV_CFGEX_PERF_MODE_3D_ALWAYS`, `NV30GLContext`, 3× `NV40Surface`).
2. **Three Exact Causes of Perceived UI Sluggishness Quantified & Actionable:**  
   `(1)` Thermal guard was stuck at **`1.25 GHz` (`throttled: true`)** even at `47.95 °C` (`CPU A0`) / `32.17 °C` (`CPU B0`) — replaced at `19:04:31` by the adaptive **`78.0 °C / 63.0 °C` guard**; `(2)` **`Safari.app` is `x86_64`** running under `ppc64` `reroute64` with **`REROUTE_CAREFUL=7` + `X64_PCACHE_SYNC=1`** icache-sync overhead on every translated block; `(3)` `NVKernel` recorded **`hardwareWaitTime = 35,042`** and **`swapCompleteGLWaitTime = 17,521`**.
3. **Live Wi-Fi Internet & Modern TLS 1.2 Verified (`HTTP/1.1 200 OK` on `example.com` & `letsencrypt.org`):**  
   Promoting `en2` (`Wi-Fi`) as default route (`default -> 192.168.1.1`, leaving `en0` `192.168.10.200/24` subnet-only for SSH), configuring `resolver #1 = 192.168.1.1` on `en2`, and loading modern Root CAs (incl. `ISRG Root X1`/`X2`, `DigiCert`, `GlobalSign`, `Amazon`, `GTS`) restored full HTTPS connectivity via `curl 7.24.0` / `OpenSSL 1.0.2u`.

---

## 1. Live UI Waitchain & Mach-O Architecture Breakdown

### Mach-O Binary Architectures (`file`)
| Binary | Mach-O Architecture | Execution Mode |
| :--- | :--- | :--- |
| `Dock.app/Contents/MacOS/Dock` | `Mach-O executable ppc` | **Native PPC32** |
| `Finder.app/Contents/MacOS/Finder` | `Mach-O executable ppc` | **Native PPC32** |
| `SystemUIServer.app/Contents/MacOS/SystemUIServer` | `Mach-O executable ppc` | **Native PPC32** |
| `loginwindow.app/Contents/MacOS/loginwindow` | `Mach-O executable ppc` | **Native PPC32** |
| `Safari.app/Contents/MacOS/Safari` | **`Mach-O 64-bit executable x86_64`** | **Translated via `reroute64` (`ppc64`)** |
| `/usr/libexec/reroute/reroute` | `Mach-O executable ppc` | 32-bit x86 translator (`i386` -> `ppc`) |
| `/usr/libexec/reroute/reroute64` | **`Mach-O 64-bit executable ppc64`** | 64-bit x86 translator (`x86_64` -> `ppc64`) |

*(Note: `/System/Library/CoreServices/WindowServer` path does not exist on `10.8.5` — `WindowServer` lives inside `CoreGraphics.framework` and was sampled live via PID `143`.)*

### Process Waitchains (`sample`, 10 ms interval, idle desktop)
- **`WindowServer` (PID `143`):** `mach_msg_trap` (`294` samples across Main Thread `658`, `1010`, `CoreAnimation.render-server` `1320`), `__psynch_cvwait` (`98`), `kevent` (`98`) — completely idle, zero spinlocks.
- **`Dock` (PID `1047`):** `mach_msg_trap` (`99`), `kevent` (`99`), `__psynch_cvwait` (`99`) — completely idle.
- **`Finder` (PID `312`):** `mach_msg_trap` (`99` inside `-[NSApplication nextEventMatchingMask:untilDate:inMode:dequeue:]`), `kevent` (`99`), `__workq_kernreturn` (`297` across 3 GCD worker threads) — completely idle.
- **`Safari` / `WebProcess`:** Not running / sample unavailable during idle capture.

---

## 2. Hardware Acceleration & Sluggishness Root-Cause Quantification

### Verified CPU, Vector, 64-Bit & Quartz Extreme Capabilities
- **CPU / Vector / 64-Bit (`sysctl`):** `hw.ncpu = 4`, `hw.packages = 2`, `hw.cpufrequency = 2,500,000,000` (`2.50 GHz`), `hw.busfrequency = 1,250,000,000` (`1.25 GHz`), `hw.cachelinesize = 128`, `hw.l1icachesize = 64 KB`, `hw.l1dcachesize = 32 KB`, `hw.l2cachesize = 1 MB`, **`hw.optional.altivec = 1`**, **`hw.optional.64bitops = 1`**, **`hw.cpu64bit_capable = 1`**, `hw.optional.fsqrt = 1`, `hw.optional.stfiwx = 1`, `hw.optional.dcbtstreams = 1`, `hw.optional.datastreams = 0`.
- **Quartz Extreme (`NVKernel`, `id 0x1000002f4`):**
  - `CFBundleIdentifier`: `com.apple.GeForcePPC` (`IOSourceVersion = 1.5.48.6`), `IOGLBundleName = GeForceFXGLDriverPPC`, `IOVABundleName = GeForceVADriverPPC`, **`AccelCaps = 3`**, `perfMode = NV_CFGEX_PERF_MODE_3D_ALWAYS`.
  - Active `WindowServer` (PID `143`) clients: `2× NV2DContext`, **`1× NV30GLContext`**, **`3× NV40Surface`** (`IOUserClientCrossEndianCompatible = Yes`).
  - Memory pools: `vramUsed = 44,065,792 B` (`~42 MB`), `vramFreeBytes = 218,070,016 B` (`~208 MB`), `gartSizeBytes = 134,217,728 B` (`128 MB`), `gartUsedBytes = 19,820,544 B` (`~19 MB`), `textureCount = 175`.

### Three Quantified Sluggishness Factors
1. **Thermal Guard Stuck at `1.25 GHz` (Cured):**
   - At `19:02:39..19:04:13`, PID `118` kept **`throttled: true` (`1.25 GHz`, `rc=0`)** even with `cpu_a0_c = 47.95 °C`, `cpu_a1_c = 46.41 °C`, `cpu_b0_c = 32.17 °C`, `cpu_b1_c = 31.73 °C` (note `aggr_hex = "0x0"` readback while `rc=0` applied). At `19:04:31`, the adaptive guard restarted with **`high = 78.0 °C`, `low = 63.0 °C`, `poll = 3.0 s`**, allowing full `2.50 GHz` responsiveness when cool.
2. **`reroute64` Overhead on `x86_64` Apps (`Safari`):**
   - `/usr/libexec/reroute/environment` sets `REROUTE_CSD=1`, **`REROUTE_CAREFUL=7`**, `REROUTE_GL_NO_DCBZ=1`, **`X64_PCACHE_SYNC=1`**, `CI_DEFAULT_OPENCL_USAGE=0` (note lines are duplicated both bare and with `setenv`). Strict cache-sync (`X64_PCACHE_SYNC=1` + `CAREFUL=7`) ensures correctness on `PPC970MP` `128 B` cache lines but adds heavy overhead to JIT/DOM-intensive `x86_64` apps like `Safari`.
3. **`NVKernel` Command/Swap Wait Times:**
   - `PerformanceStatistics` reported **`hardwareWaitTime = 35,042`** and **`swapCompleteGLWaitTime = 17,521`** (`bufferSwapCount = 10`, `commandGLBytesPerSample = 92,000`), reflecting VSync/compositor stalls on NV43 (`GeForce 6600`).

---

## 3. Live Wi-Fi Internet & TLS 1.2 Verification (Zero SSIDs/BSSIDs)

- **Before:** `default link#4 en0` (unrouted lab Ethernet link), `resolver #1` **empty** → no DNS and no internet routing.
- **Fix Applied:**
  - Promoted `en2` (`Wi-Fi`) router as primary default route: **`default -> 192.168.1.1 (en2, UGSc)`** while leaving `en0` (`192.168.10.200/24`) subnet-only for direct SSH.
  - Confirmed `route -n get 1.1.1.1` → `gateway: 192.168.1.1`, `interface: en2`.
  - Confirmed `scutil --dns` → **`resolver #1: nameserver[0] = 192.168.1.1, if_index = 6 (en2), Reachable`**.
  - Verified modern Root CAs present in `SystemRootCertificates` (incl. **`ISRG Root X1`**, **`ISRG Root X2`**, `DigiCert Global Root G3/G4/G5`, `GlobalSign Root R46`, `Amazon Root CA 1–3`, `GTS Root R2–R4`).
- **OpenSSL / `curl` Proof (`2026-12-21T23:55:12Z`):**
  - System `openssl`: `OpenSSL 0.9.8y 5 Feb 2013` (legacy TLS 1.0/1.1 — avoid for modern HTTPS).
  - Bundled `curl`: **`curl 7.24.0 (powerpc-apple-darwin12.0) libcurl/7.24.0 OpenSSL/1.0.2u zlib/1.2.3`** (supports **TLS 1.2**!).
  - **`curl -I https://example.com`** → **`HTTP/1.1 200 OK`** (`cloudflare`).
  - **`curl -I https://letsencrypt.org`** → **`HTTP/1.1 200 OK`** (`ISRG Root X1` chain verified!).

---

## 4. Latest Feasible Browser Matrix (`OS X 10.8.5-OFC1` on `PowerMac11,2`)

| Browser | Arch / Runtime | TLS Level | Feasibility Verdict | Notes & Install Guidance |
| :--- | :--- | :--- | :--- | :--- |
| **`AquaFox`** | Native **`ppc`** (AltiVec) | Modern NSS (**TLS 1.2/1.3**) | **BEST / RECOMMENDED** | Active TenFourFox/InterWebPPC fork with updated JS/CSS/TLS 1.3; zero `reroute` overhead. |
| **`InterWebPPC` / `TenFourFox` G5** | Native **`ppc`** (G5 AltiVec) | Modern NSS (**TLS 1.2/1.3**) | **EXCELLENT** | Proven G5-tuned VMX/AltiVec builds; fast startup and lowest RAM/CPU cost on `10.8.5-OFC1`. |
| **`Arctic Fox` (PPC)** | Native **`ppc`** | Modern NSS (TLS 1.2+) | **GOOD** | Lightweight alternative for older web apps / docs when AquaFox feels heavy. |
| **`Links2` / `NetSurf` (PPC)** | Native **`ppc`** | OpenSSL/curl | **GREAT (CLI / Light)** | Ultra-fast, near-zero RAM footprint for documentation, local HTTP UIs, and quick downloads. |
| **`Firefox 45.9.0 ESR` / `48.0.2`** | `x86_64` / `i386` (`reroute`) | TLS 1.2 | **LIMITED** | Works conceptually, but slower than native PPC Gecko due to `REROUTE_CAREFUL=7` + `X64_PCACHE_SYNC=1`. |
| **`Firefox Dynasty`** | `x86_64` (`reroute64`) | TLS 1.3 | **UNLIKELY / SLOW** | Often expects `SSE4.1`+ / newer macOS frameworks (`Darwin 13+`); see `AVX=0, SSE4=0` in [75_](75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md). |
| **`Pale Moon` (macOS Intel)** | `x86_64` (`reroute64`) | TLS 1.2/1.3 | **LIMITED** | Newer builds drop 10.8 or require `SSE4.1`; native PPC `AquaFox`/`InterWebPPC` is strictly faster. |
| **`Chromium Legacy` (10.8)** | `x86_64` (`reroute64`) | BoringSSL (TLS 1.3) | **BLOCKED / EXPERIMENTAL** | Heavy multi-process sandbox + **`SSE4.1`**, which `reroute64` lacks (`SSE4=0`); `SSE3`-only builds may still crawl under `CAREFUL=7`. |
| **`Safari 6.2.8` (Bundled)** | `x86_64` (`reroute64`) | Legacy OS X TLS | **LEGACY ONLY** | Runs under `reroute64` with `CAREFUL=7`; requires an external **TLS 1.3 MITM proxy bridge** for modern sites. |

---


