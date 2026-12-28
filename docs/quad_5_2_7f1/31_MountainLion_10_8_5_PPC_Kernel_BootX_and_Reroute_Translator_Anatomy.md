# Mountain Lion `10.8.5` for PowerPC (`ML-PPC-alpha-r3c.dmg`) — `Darwin 12.5.0` (`xnu-ml-ppc-kt`) Kernel, `BootX`, `Reroute`/`reroute64` Reverse-Rosetta Architecture & Power Mac G5 Quad Stability Root-Cause Analysis

**Analyzed Image:** `ML-PPC-alpha-r3c.dmg` (`5,559,524,227 B`, APM + HFS+ `338,256` files / `84,564` folders, `10.8.5` build `12F45` by Person132)  
**Extraction Tool:** `live_session/extract_ml_ppc_dmg_core.py` (`--selftest` PASS; full catalog `catalog_manifest.json` `5.87 MB`)  
**Audit & Verification Tool:** `live_session/audit_ml_ppc_kernel_and_reroute.py` (`--selftest`: **5/5 groups PASS 100%**)  
**Structured Machine-Readable Summary:** `ml_ppc_kernel_and_reroute_summary.json`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Genuine Native `Darwin 12.5.0` (`10.8.5`) PowerPC Kernel Already Exists & Boots on `PowerMac11,2` — Massive Shortcut for OFC Stage 2 OS Modernization:**  
   `ML-PPC-alpha-r3c.dmg` is **NOT** a reskinned `10.5.8` or `10.6.8` — it ships a genuine, custom-compiled **`Darwin Kernel Version 12.5.0` (`xnu-ml-ppc-kt`, `7,401,144 B`, `76,288` symbols)** paired with native `ppc` **`dyld-210.2.3`** and **`launchd-442.26.2`** (`10.8.5` `12F45`), plus all `12` `PowerMac11,2` platform/SMU/thermal/PCIe/GPU kexts (`AppleMacRISC4PE 2.0.4d9`, `AppleMacRiscPCI 3.4.0`, `AppleSMU 1.2.1d1`, `IOI2CSMUSat 1.8d1`, `PowerMac11_2_PlatformPlugin 3.3.0d0`, `SMU_Neo2_PlatformPlugin 3.3.0d0`, `IOPCIFamily 2.8`, `GeForcePPC/NVDAResmanPPC 5.4.8`, `AppleBCM5701Ethernet 2.2.3b1`). **OFC leverage:** We can deploy `ML-PPC` directly onto a dedicated `30+ GB` HFS+ partition on the G5 Quad's `1.7 TiB` SSD (`/dev/disk0s5` / `hd:5`) via `OFC-Boot` (`" hd:5,\\:tbxi" $boot`) alongside stock `10.5.8` (`hd:3`) — immediately jumping our G5 Quad to a native `10.8.5` Darwin `12.5.0` kernel + `x86_64` app execution!
2. **Exact Kernel-Level Reverse-Rosetta (`Reroute` / `reroute64`) Blueprint Uncovered:**  
   `xnu-ml-ppc-kt` embeds `33` custom `reroute` symbols directly inside `bsd/kern/kern_exec.c` (`_exec_mach_imgact` / `_exec_fat_imgact` -> `_exec_reroute_redirect_to`), transparently redirecting Intel `i386` -> `/usr/libexec/reroute/reroute` (`ppc` 32-bit) and Intel `x86_64` -> **`/usr/libexec/reroute/reroute64` (`ppc64` 64-bit STATIC executable, NO `dyld`, `441.58 MB` static `__DATA` JIT/guest arena)** — which in turn spawns **`x64glhelper` (`ppc` 32-bit)** over shared memory (`shm fd`) to proxy OpenGL/CGL into the 32-bit `ppc` `OpenGL.framework`! **OFC leverage:** This `ppc64`-static + 32-bit SHM helper architecture explains how 64-bit `x86_64` apps run on a 32-bit `ppc` GUI stack on G5 (`PPC970MP`) while staying crossed-out on 32-bit G4s.
3. **Actionable Root-Cause Diagnosis of Intermittent G5 Quad Freezes & Kernel Panics:**  
   Binary forensics pinpoint **4 concrete G5 Quad stability hazards** and exact mitigations we can control from `OFC-Boot` and `/usr/libexec/reroute/environment`:
   - **(a) `reroute64` 4-Core `PPC970MP` SMP JIT Coherency & `lock_dropped` Races (`icbi/dcbst = 56/56`, `ldarx = 7`, `lwarx = 51`, `-wdfault`):** Mitigable via `X64_JIT=0` (`-nojit`) or `X64_NO_PCACHE=1` when isolating hangs.
   - **(b) `PPC970MP` 128-Byte Cache-Line `dcbz` Hazard in `reroute` OpenGL Thunks:** `reroute` explicitly exposes **`REROUTE_GL_NO_DCBZ`** (and `REROUTE_CAREFUL=7` is already forced by default in `/usr/libexec/reroute/environment`).
   - **(c) Leopard `5.4.8` `GeForcePPC`/`NVDAResmanPPC` + `x64glhelper` SHM IPC on `10.8.5` `CoreGraphics`:** Unconverted OpenGL array thunks and `10.5.8` GPU drivers under `10.8.5` WindowServer can wedge GPU command submission.
   - **(d) Disabled G5 Sleep/Wake (`No sleep/wake on G5`) & `PowerMac11,2` `SMU`/`SATN` Watchdog:** Pairing `ML-PPC` with `OFC-Boot`'s `SATN` thermal safety and keeping sleep disabled prevents `U4`/`PPC970MP` `NAP`/`SLB` wake panics.

---

## 1. OS Identity, Userland Origins & `PowerMac11,2` Kext Matrix

| Component | Path in `ML-PPC-alpha-r3c.dmg` | Arch / Size | Verified Origin / Version |
|---|---|---|---|
| **OS Version** | `/System/Library/CoreServices/SystemVersion.plist` | plist | **Mac OS X `10.8.5` (`12F45`)** |
| **Dynamic Linker** | `/usr/lib/dyld` | `ppc` 32-bit (`399,236 B`) | **`dyld-210.2.3`** (Mountain Lion `10.8.5`) |
| **Init / PID 1** | `/sbin/launchd` | `ppc` 32-bit (`222,926 B`) | **`launchdd-442.26.2`** (Mountain Lion `10.8.5`) |
| **CoreGraphics / WindowServer** | `.../CoreGraphics.framework/Versions/A/{CoreGraphics,Resources/WindowServer}` | `ppc` 32-bit (`10.84 MB` / `12,951 B`) | Native `ppc` 32-bit Mountain Lion GUI stack |
| **Platform / PCIe / SMU Kexts** | `/System/Library/Extensions/` (+ `PlugIns/`) | `ppc` kexts | `IOPCIFamily 2.8` (10.8.5); `AppleMacRISC4PE 2.0.4d9`, `AppleMacRiscPCI 3.4.0`, `AppleSMU 1.2.1d1`, `IOI2CSMUSat 1.8d1`, `PowerMac11_2_PlatformPlugin 3.3.0d0`, `PowerMac11_2_ThermalProfile 3.3.0d0`, `SMU_Neo2_PlatformPlugin 3.3.0d0`, `AppleBCM5701Ethernet 2.2.3b1`, `AppleK2SATA 1.0.4f2`, `GeForcePPC/NVDAResmanPPC 5.4.8` |
| **First-Boot Repair** | `/usr/libexec/mlppc-ownership-repair` | shell script | Runs via `/etc/rc.server` before `launchd` jobs to fix `99:99` `_unknown` ownership if restored without `asr --erase` |

---

## 2. `mach_kernel` (`xnu-ml-ppc-kt` `Darwin 12.5.0`) vs `10.5.8` (`xnu-1228.15.4`)

| Property | `10.5.8` Leopard `mach_kernel` (PPC slice) | `ML-PPC 10.8.5` `mach_kernel` (`xnu-ml-ppc-kt`) |
|---|---|---|
| **Version String** | `Darwin Kernel Version 9.8.0` (`xnu-1228.15.4~1/RELEASE_PPC`) | **`Darwin Kernel Version 12.5.0: Mon Dec 7 23:26:09 -00 2026; root:objkt/RELEASE_PPC`** |
| **Format & Size** | Universal (`ppc` slice `5,287,988 B`) | Single-arch **`ppc`** (`0xFEEDFACE`, **`7,401,144 B`**, SHA-256 `6b70aa3c863b0f1d...`) |
| **Entry VA (`LC_UNIXTHREAD`)** | `0x00099120` | **`0x000B03C0`** |
| **Symbol Count** | `13,983` | **`76,288`** (unstripped with full debug/assert paths `/build/xnu/xnu-ml-ppc-kt/...`) |
| **Segments** | `__VECTORS` (`28 KB` @ `0x0`), `__HIB` (`20 KB` @ `0x7000`), `__TEXT`, `__DATA`, `__KLD` | `__VECTORS` (`28,672 B` @ `0x0`), `__HIB` (`20,480 B` @ `0x7000`), `__TEXT` (`5.40 MB` @ `0xE000`), `__DATA` (`626 KB` @ `0x535000`), `__KLD` (`8 KB` @ `0x5CE000`), `__PRELINK_*` |
| **PPC970MP / G5 Primitives** | `_cpu_start`, `_pmap_bootstrap`, `_ml_scom_read/write`, `_ml_enable_nap` | All preserved (`_cpu_start`, `_pmap_bootstrap`, `_ml_enable_nap`, `osfmk/ppc/vmachmon.c` `pmap_vmm_ext` + `HTAB` + `ppc64` userland task support for `reroute64`) |
| **Custom `Reroute` Kernel Hooks** | *(none)* | **`33` custom symbols** in `bsd/kern/kern_exec.c`: `_exec_reroute_redirect_to`, `_reroute_init`, `_reroute_enable`, `_reroute_prefer64`, `_reroute_count`, `_reroute_log`, `_reroute_markflag`, `_reroute_path_ok`, `_reroute64_translator_ok`, `_reroute_translator_present`, `_reroute64_translator_present`, `_sysctl_reroute_available`, `_sysctl_reroute_available64`, `_sysctl_reroute_guestview` |

---

## 3. `BootX` (`XCOFF32`) Diff: `ML-PPC` vs `10.5.8`

| Property | `10.5.8` `BootX` | `ML-PPC` `BootX` |
|---|---|---|
| **File Size** | `174,276 B` | **`153,796 B`** (`-20,480 B`) |
| **SHA-256** | `1bc1c82ec7b7e1cad0e454ae9f787c4faee087a73a9b7e6d284b73ed0cadbe03` | `6fc466f19815b29c7045e14a4060294f9d69d5610300a630546442c400071dc8` |
| **Container / XCOFF32 Offset** | `<CHRP-BOOT>` + `XCOFF32` @ `0x7F0` | `<CHRP-BOOT>` + `XCOFF32` @ `0x7F0` (identical `<COMPATIBLE> MacRISC MacRISC3 MacRISC4`) |
| **Sections & Code Entry** | `.text 0x06600000`, `.data 0x06628000`, desc `0x06612708` -> **`0x06602A40`** | `.text 0x06600000 (143,360 B)`, `.data 0x06623000 (8,192 B)`, `.bss 0x06625000 (241,664 B)`, desc `0x06624864` -> **`0x0660B408`** |
| **Kernel Handoff Contract** | `OF_quiesce()`, `508 B` `Boot_Args` (`Version=2`), `MSR=0x1000`, `r4='MOSX'` | Identical `OF_quiesce()` + `Boot_Args` + `r4=0x4D4F5358` (`'MOSX'`) handoff contract (`BootXCacheHits/Misses/Evicts` cache logic intact) |

---

## 4. Deep Anatomy of `Reroute`, `reroute64` & `x64glhelper` ("Reverse Rosetta")

```mermaid
flowchart LR
    EXEC["execve / posix_spawn<br/>(Intel i386 or x86_64 Mach-O)"] --> KERN["mach_kernel (xnu-ml-ppc-kt)<br/>_exec_mach_imgact / _exec_fat_imgact<br/>-> _exec_reroute_redirect_to"]
    KERN -->|"i386"| R32["/usr/libexec/reroute/reroute<br/>(ppc 32-bit, 1.65 MB, 7,054 syms)<br/>lwbrx=8,655, stwbrx=1,322, VMX=1,035"]
    KERN -->|"x86_64 (G5 only:<br/>_reroute64_translator_ok)"| R64["/usr/libexec/reroute/reroute64<br/>(ppc64 64-bit STATIC, 1.02 MB, NO dyld)<br/>441.6 MB __DATA arena, icbi/dcbst=56/56"]
    R32 --> ROOT32["/usr/libexec/reroute/root/<br/>(32-bit Intel libs) + native host<br/>OpenGL / CoreAudio / CGS thunks"]
    R64 --> ROOT64["/usr/libexec/reroute/root64/<br/>(64-bit Intel 10.8.5 rootfs)<br/>+ libreroute_tls.dylib"]
    R64 -->|"SHM IPC (shm fd)"| GLH["/usr/libexec/reroute/x64glhelper<br/>(ppc 32-bit, 460 KB)<br/>-> /System/.../OpenGL.framework"]
```

### 4.1 Key Technical Mechanics Verified from Disassembly & Opcode Histograms

| Subsystem | `reroute` (`i386` -> `ppc` 32-bit) | `reroute64` (`x86_64` -> `ppc64` 64-bit Static) |
|---|---|---|
| **Binary Architecture** | `ppc` 32-bit (`1,649,612 B`), links `/usr/lib/libSystem.B.dylib` (`7,054` syms) | **`ppc64` 64-bit STATIC (`1,017,088 B`, `ncmds=4`, `flags=0x1`, ZERO dylibs)**, **`441.58 MB` `__DATA` BSS/JIT arena** |
| **Execution Engine** | Dynamic binary translator (JIT) with `REROUTE_CAREFUL=7` (default in `/usr/libexec/reroute/environment`), `REROUTE_NO_FUSION`, `REROUTE_NO_NARROW`, `REROUTE_NO_PIC`, `REROUTE_CACHE_FILE` | Custom **x86_64 -> PPC64 JIT** + **persistent block cache** (`X64_PCACHE_DIR`, `X64_PCACHE_SYNC=1`) + **interpreter fallback** (`-nojit` / `X64_JIT=0`), SSE/SSE2/SSE3/SSSE3 (`X64_CPUID_NOSSE3`, `X64_CPUID_NOSSSE3`), disables OpenCL & JSC JIT (`CI_DEFAULT_OPENCL_USAGE=0`, `JavaScriptCoreUseJIT`) |
| **I-Cache / D-Cache Coherency** | `icbi = 8`, `dcbst = 14` | **`icbi = 56`, `dcbst = 56`** (exact 1:1 pairing for JIT block emission) |
| **Little-Endian <-> Big-Endian** | **Hardware byte-reversed loads/stores (`lwbrx = 8,655`, `stwbrx = 1,322`)** + `_swap_spec` struct converters | **Hardware byte-reversed loads/stores (`lwbrx = 459`, `stwbrx = 208`)** + `ldarx = 7` / `lwarx = 51` atomics + **AltiVec/VMX (`op4 = 176`)** |
| **Syscalls, Mach IPC & Graphics** | Direct host framework thunks (`_gl_x_*` OpenGL, `REROUTE_GL_NO_DCBZ`, `REROUTE_CA_NATIVE` CoreAudio, `REROUTE_CGS_LOG`) | Intercepts raw BSD syscalls, `mac_syscall("Sandbox")`, and **`mach_msg`** with per-MIG-ID byte-swap programs (`AECSD_*`, CoreAnimation `40003` OOL streams); proxies OpenGL/CGL over **SHM (`shm fd`)** to **`x64glhelper`** (`ppc` 32-bit, `459,912 B`) |

---

## 5. Root-Cause Analysis: Intermittent Freezes & Kernel Panics on Power Mac G5 Quad

1. **4-Core `PPC970MP` SMP JIT Coherency & `lock_dropped` Faults (`reroute64`):**  
   `reroute64` explicitly instruments `[host fault: srr0=... dar=...]` with `(in_jit %u, lock_dropped %u, jit_rip %#llx, block generation %u)` and `-wdfault` (watchdog fault). Under heavy 4-core multi-threaded `x86_64` workloads (Safari/WebKit, Messages, App Store), cross-core JIT block invalidation (`block generation`) and `dcbst`/`icbi` cache-line propagation across two physical `PPC970MP` sockets can trigger transient `SIGSEGV`/`SIGBUS` or spinlock livelocks.
2. **128-Byte Cache-Line `dcbz` Mismatch on G5 vs G4 (`REROUTE_GL_NO_DCBZ`):**  
   `PPC970MP` zeroes **128 bytes** per `dcbz` instruction (vs 32 bytes on G4 `PPC74xx`). Unaligned or G4-sized `dcbz` paths in `reroute`'s OpenGL array conversion (`REROUTE_GL_NO_DCBZ`) can corrupt adjacent vertex/texture buffers.
3. **`10.5.8` `GeForcePPC` (`5.4.8`) + `x64glhelper` SHM IPC Under `10.8.5` WindowServer:**  
   Running Leopard-era `NVDAResmanPPC`/`GeForcePPC 5.4.8` beneath Mountain Lion `CoreGraphics`/`WindowServer` plus cross-process `x64glhelper` OpenGL FBO/RGBA readbacks (`_h_cgl.tmpfbo`, `_h_cgl.rgba`) can stall the GPU command ring without recovery.
4. **32-Bit `ppc` `xnu-ml-ppc-kt` Running `ppc64` Userland (`441.6 MB`+ Arenas) + Disabled G5 Sleep/Wake:**  
   Heavy `ppc64` `SLB`/`HTAB` pressure on `PPC970MP` alongside `U4` `AppleDART` (`AppleMacRiscPCI 3.4.0`) and unimplemented G5 sleep/wake (`README-alpha-r3c.txt`) requires keeping `pmset sleep 0` and verifying `SMU_Neo2`/`SATN` thermal heartbeats stay active during `ML-PPC` testing.
