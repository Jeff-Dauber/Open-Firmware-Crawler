# 160 — Original Apple OS X on Original `PowerMac11,2` (`PPC970MP` + `OFC-BIOS`): Max Ceiling & BE-Recompile Stack

> **Product Requirement:** **Original Apple software on original Apple hardware (`PowerMac11,2`, `PPC970MP` + `OFC-BIOS`)** is the core product target and community "wow" factor. Linux is an optional lab tool only.  
> **Upcoming Hardware Upgrades:** (1) **Better PCIe GPU** (soon), (2) **8 GB RAM** physically installed (`~5 GB` currently visible due to `DIMM0/1` — troubleshooting later).  
> **Synthesized By:** Lead Synthesizer (`79feac85`) with independent inputs from **Reviewer A** (`f2dfba30`, Toolchain/`reroute64`/GPU) and **Reviewer B** (`b68b9b41`, Darwin ABI/`XNU`/kexts).  
> **Constraints:** Zero heavy builds, zero GPU usage, `OFC-Net` untouched.

---

## Executive Summary

Yes — **recompiling Apple's open-source layers natively for Big-Endian (`ppc32`/`ppc64`)** and pairing them with **original Apple Intel (`x86_64`) GUI frameworks** via an upgraded `reroute`/`reroute64` translator gives us a clear, high-"wow" climb up authentic Apple OS X releases on original `PPC970MP`:

- **Lowest-risk Apple leap:** **`OS X 10.9.5` Mavericks** (last open-source `PID 1` `launchd-842.92.1`, pre-`SkyLight`, `JHFS+`, `Firefox 78.15 ESR` floor).
- **Sweet-spot Milestone #1:** **`OS X 10.11.6` El Capitan** (strictly dominates `10.10.5`, last pre-`SkyLight` `CoreGraphics` OpenGL compositor, `JHFS+`, `OpenSSH 6.9p1` `Ed25519`, ATS, only `csrctl 0x7F` stub needed).
- **True hard non-Metal ceiling (ultimate "wow" goal):** **`macOS 10.13.6` High Sierra on `JHFS+`** (last 32-bit `i386` + last non-Metal `SkyLight` OpenGL fallback, system `LibreSSL`, `OpenSSH 7.6p1`, `Firefox 115 ESR` floor — requires `SSE4.1`/`SSE4.2`/`POPCNT` in `reroute64` and `xnu` syscall expansion to `~532`).
- **Hard wall:** **`macOS 10.14+` Mojave+** remains **blocked** (`metal_only_windowserver`), **even with 8 GB RAM and a faster PCIe GPU**.

---

## 1. Version-by-Version Ceiling on Original `PowerMac11,2`

| OS X / macOS | Darwin / XNU | `_nsysent` | `launchd` (`PID 1`) | `dyld` | Key Compositor / FS / ISA Requirements | Verdict (+8 GB RAM, Better PCIe GPU, `reroute64` SSE4) |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **`10.8.5-OFC1/2`** | `12.5.0` / `xnu-ml-ppc-kt` | `440` | **Open (`442.26.2`)** | `210.2.3` | `CoreGraphics` GL, `JHFS+`, `SSE3`/`SSSE3` | **Live baseline.** Add `OpenSSL 3.6.5` AltiVec, `ffmpeg 6.1.2`, `OFC-Net`. |
| **`10.9.5` Mavericks** | `13.4.0` / `xnu-2422` | `~449` | **Open (`842.92.1` — LAST!)** | `239.4` | `CoreGraphics` GL, `JHFS+`, `vm_compressor=off` | **Best low-risk Apple leap.** 100% native OSS `PID 1`, real Mavericks desktop. |
| **`10.10.5` Yosemite** | `14.5.0` / `xnu-2782` | — | **CLOSED** (`xpcproxy`) | — | Same `closed_launchd` cliff as `10.11.6` | **Skip** — strictly dominated by `10.11.6`. |
| **`10.11.6` El Capitan** | `15.6.0` / `xnu-3248` | — | **CLOSED** (or extended `10.9.5` compat) | — | **Pre-`SkyLight`** `CoreGraphics` GL, `JHFS+`, `csrctl=0x7F` stub, `kevent_qos`, `getattrlistbulk`, `COALITION` stub | **Sweet-spot Milestone #1.** Last pre-`SkyLight`, `OpenSSH 6.9p1` (`Ed25519`), ATS. |
| **`10.12.6` Sierra** | `16.7.0` / `xnu-3789` | — | **CLOSED** | — | **`SkyLight` split**, **`SSE4.1`/`SSE4.2` required** | **Stepping stone** (validate `SkyLight` GL + `reroute64` SSE4.1/4.2). |
| **`10.13.6` High Sierra** | `17.7.0` / `xnu-4570` | **`~532`** (`+92`!) | **CLOSED** | **`551.4`** (`LC_BUILD_VERSION`, `LC_MAIN`) | **`SkyLight` GL fallback**, **`APFS` default (force `JHFS+`)**, **`SSE4.1`/`SSE4.2`/`POPCNT`**, `ulock`/`kevent_id`/vouchers | **Hard Non-Metal Ceiling.** Test via **`chroot` lab on `10.8.5`** first before cold boot! |
| **`10.14+` Mojave+** | `18+` / `xnu-4903+` | — | **CLOSED** | — | **`metal_only_windowserver`** | **Hard wall.** Zero PPC Metal kexts/compiler stack. |

### Hardware Upgrade Reality Check (8 GB RAM + Better PCIe GPU)
- **8 GB RAM (`5 GB` → `8 GB`, `+3.0 GB`):** Drops `reroute64`'s `441.6 MB` (`~0.43 GiB`) static arena per translated process from **`~8.8%` of RAM to `~5.5%`**. Assuming `~1.0–1.5 GB` for kernel/WindowServer/caches, concurrent `reroute64` headroom jumps from **`~7–8` processes (`5 GB`) to `~14–16` processes (`8 GB`)** — roughly **`+6 to +7` extra concurrent `x86_64` Apple daemons/apps** before paging!
- **Better PCIe GPU — Critical Driver Distinction:**
  - **Does a modern Polaris (`RX 480/580`) or Kepler (`GTX 680/780`) break the `10.14+` Metal wall? NO.** Apple's Metal, AMD GCN/Polaris, and Kepler kexts are **`x86_64`-only** — they cannot run inside `reroute64` userspace, and `xnu-ml-ppc-kt` runs **native `ppc` kexts** only. Polaris/Kepler would only provide an **unaccelerated `IOBootNDRV` linear framebuffer** unless someone wrote a native PPC kernel GPU driver.
  - **What *does* give true hardware acceleration:** A PPC-driver-supported PCIe card such as **ATI Radeon `R5xx` (`X1900`/`X1950` via `ATIRadeonX1000`)** or **`R3xx`/`R4xx` (`ATIRadeon9700`)** delivers **native `ppc` Tier-A 3D Quartz Extreme + more VRAM** over `NV43` (`GeForce 6600`).

### Exact `reroute` / `reroute64` ISA Roadmap (`131_` / `132_` / `85_` / `86_`)
- **`10.8.5`–`10.11.6` (perf, non-blocking):** `SSE3`/`SSSE3` already present. Add **`AES-NI`**, **batched `128 B` `dcbst`/`icbi`**, **`dcbt`/`dcbz`**, and **`bctr` jump table** (`reroute64` is already `99.807%` disassembled!).
- **`10.12.6`–`10.13.6` (mandatory boot/framework gates):** Add **`SSE4.1`**, **`SSE4.2` (`crc32` Castagnoli, `pcmp*str*`)**, and **`POPCNT`** (use **branchless SWAR** on `PPC970MP` DD1.1 instead of assuming `popcntb`!), then advertise `CPUID.01H` `ECX` bits `19/20/23/25`. `AVX`/`MOVBE` are **not** required for `10.13.6`.

---

## 2. Concrete BE-Recompile Priority Stack vs Original Apple `x86_64` Binaries

| Layer / Component | Strategy | Why (Performance, RAM & Authenticity) |
| :--- | :--- | :--- |
| **`Libc`/`libsystem` + `libdispatch` + `libpthread`** | **Recompile Native BE (`ppc32`)** | Eliminates translation overhead on *every* syscall, mutex, and GCD queue; closes the `10.5.sdk` `libdispatch`/GCD gap. |
| **`launchd-842.92.1` (`10.9.5`)** | **Recompile Native BE (`ppc32`)** | Keeps **`PID 1` 100% native `ppc32`** — zero `reroute64` crash risk or `441.6 MB` arena on `PID 1`. |
| **`dyld` (`239.4` / `551.4`)** | **Recompile Native BE (`ppc32`)** | Native Mach-O loader for `LC_FUNCTION_STARTS`, `LC_MAIN`, `LC_BUILD_VERSION` without stalling `x86_64` launch paths. |
| **`OpenSSL 3.6.5` (AltiVec) / `LibreSSL` / `Security` / `OpenSSH` / `mDNSResponder`** | **Recompile Native BE (`ppc32`)** | Kills the **`4.1×–12.6×` `reroute64` crypto tax** (`191 MB/s` native AltiVec vs `76.6 MB/s` scalar!). |
| **`CoreFoundation` / `zlib` / `zstd` / `brotli` / `libxml2` / `sqlite3` / `curl` / `nghttp2` / `ICU` / `ffmpeg 6.1.2`** | **Recompile Native BE (`ppc32`)** | High-frequency shared libs called by *both* native and translated apps; native BE + AltiVec accelerates the whole system. |
| **`OFC-Net` (browser) + `w2c2` Rust codecs** | **Native BE (`ppc32`)** | Zero `reroute64` arena tax, native Quartz acceleration, safe `-O2 -mcpu=7450 -mtune=970 -maltivec` + patched `ld64-253.9` (`136_`). |
| **`reroute64` itself** | **Native `ppc64` static** | Already `99.807%` disassembled (`131_`/`132_`). Upgrade with `SSE4.1`/`4.2`/`POPCNT` + AltiVec + `bctr` jump table. |
| **`AppKit`, `Foundation`, `CoreText`, `SkyLight` (`10.13.6`), `Finder`, `Safari`, `Preview`, `System Preferences`** | **Keep Original Apple `x86_64` under `reroute64`** | Closed-source (no source to recompile); delivers **genuine original Apple software & UI** on original `PPC970MP`! |

> **Safe toolchain rule (from `155_` / `156_` / `157_`):** Always build native `ppc32` with **`-O2 -mcpu=7450 -mtune=970 -maltivec`**, **`MACOSX_DEPLOYMENT_TARGET=10.5`**, and our **patched `ld64-253.9`** (`ld64_253_9_ppc_branch_island.patch`, `136_`). Never use `-mcpu=970` until a GCC fork passes `descriptor_database.cc`.

---

## 3. Reality Check: The `POWER9` / `POWER10` Bridge Wildcard (10 Lines)

1. A `POWER9`/`POWER10` bridge is a **completely different PCB/platform** (not `PowerMac11,2`, requiring custom FPGA/PCIe interposer or non-Apple board, power/cooling redesign, and SMU rewrite).
2. It **destroys the core product "wow" factor** — *"original Apple software running on original Apple hardware (`PowerMac11,2`)."*
3. Modern `POWER9`/`POWER10` ecosystems run **`ppc64le` (little-endian) Linux**, not big-endian Darwin.
4. Even with 10× faster CPUs, you **still hit the exact same closed-source Apple `SkyLight`/`Metal`/`AMFI` wall** — zero PPC Metal kexts exist for `10.14+`.
5. **It solves the wrong bottleneck:** `PowerMac11,2` with **8 GB RAM + PPC-supported PCIe GPU (`R5xx`+) + native BE OSS recompiles + `reroute64` `SSE4`** already maximizes what Apple's `10.8.5`–`10.13.6` OS stack can run.
6. Engineering effort for a CPU bridge is **orders of magnitude higher** than upgrading `xnu-ml-ppc-kt` + `reroute64` + GCC `12.4.0` BE OSS packages.
7. **Thermal/PMU safety** on real `PowerMac11,2` is already understood and solved (`SMU`/`SATN` + `78/63 °C` guard).
8. **Community reproducibility:** Anyone with a real G5 Quad can flash/boot our `OFC-BIOS` + `OFC` OS image — virtually nobody can buy or build a `POWER9` interposer.
9. **Optional lab complement:** Use `ppc64` BE Linux *only* as a secondary test/build environment if ever needed, never as a replacement for `PowerMac11,2` OS X.
10. **Bottom line:** Stay on **original `PPC970MP` `PowerMac11,2`** and climb **`10.8.5-OFC2` → `10.9.5` → `10.11.6` → `10.13.6` (`JHFS+`)**.
