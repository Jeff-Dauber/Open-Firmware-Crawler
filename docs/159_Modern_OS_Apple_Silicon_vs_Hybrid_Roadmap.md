# 159 — Whole-OS Leap Assessment: Apple Silicon / Modern macOS vs Hybrid `OFC-BIOS` Roadmap

> **Target:** Power Mac G5 Quad (`PowerMac11,2`, `PPC970MP`, big-endian PowerISA 2.01, AltiVec v1, `U4`/`CPC945`, `GeForce 6600` `NV43`, `SMU` + `SATN` thermal loop)  
> **Synthesized By:** Lead Synthesizer (`79feac85`) with independent inputs from **Reviewer A** (`f2dfba30`, Toolchain/Linux/Browser) and **Reviewer B** (`b68b9b41`, Darwin ABI/XNU/Thermals/Clean-Room)  
> **Related Docs:** [155_Rust_PPC32_Darwin_Port_Plan.md](155_Rust_PPC32_Darwin_Port_Plan.md), [156_Blind_Review_A_Rust_PPC64_OS.md](156_Blind_Review_A_Rust_PPC64_OS.md), [157_Blind_Review_B_Rust_PPC64_OS.md](157_Blind_Review_B_Rust_PPC64_OS.md), [158_PPC64_X86_Modern_Browser_OS_Roadmap.md](158_PPC64_X86_Modern_Browser_OS_Roadmap.md)  
> **Constraints:** Zero heavy builds, zero GPU usage, `OFC-Net` untouched.

---

## Executive Verdict

**No wholesale leap from modern Apple Silicon macOS (13/14/15) onto `PPC970MP` is feasible or worthwhile.** While `m1n1`/Asahi Linux offers a brilliant *methodology* analogy (**`OFC-BIOS` is our `m1n1`**), modern macOS userland and kernel assumptions (`LE`, `16 KB` pages, `arm64e` PAC/`APRR`, `Swift`/`SwiftUI`, `Metal`/AGX, closed `SkyLight`/`launchd` `10.10+`) fundamentally break on `PPC970MP`.

**Unanimous Recommended Path: Dual-Boot Hybrid via `OFC-BIOS` — `Option 1` + `Option 3` (Reject `Option 2`).**
- **Keep `Option 1` (`10.8.5-OFC1` + selective OSS backports + `OFC-Net`)** as the rock-solid native classic OS X desktop with full hardware kexts, `SMU`/`SATN` thermal safety, and immediate `GCC 12.4.0` + `w2c2` Rust velocity.
- **Pair `Option 3` (native upstream `ppc64` BE Linux, *without* Darling)** booted via `OFC-BIOS` as our modern **LLVM + Tier-2 `rustc` + Mesa/Nouveau + `>4 GB` RAM** lab and modern browser/server environment (with `windfarm_pm112` thermal guards verified for Card A's `+6.5 °C/s` spike).
- **Reject `Option 2` (modern `XNU`/`PureDarwin` on `PPC970MP`)** — worst ROI, zero PPC code left in `xnu` post-`10.5.8`, zero closed Apple GUI, and full thermal/IOMMU driver rewrite just to reach a headless BSD prompt.

---

## 1. Open-Source Ecosystem Reality Check

| Project | What It *Actually* Gives `PowerMac11,2` (`PPC970MP` BE) | Reusable Code? |
| :--- | :--- | :--- |
| **Asahi Linux / `m1n1`** | **Methodology blueprint:** **`OFC-BIOS` is our `m1n1`** (bare-metal bring-up, Device Tree control, thermal safety) → clean-room upstream kernel drivers + Mesa. | **No** (targets Apple Silicon RTKit/AGX, not `U4`/`PPC970MP`/`NV43`). |
| **Darling** | Primarily `x86_64` (expanding `arm64`); experimental `-DDARLING_PPC=ON` only runs legacy **32-bit `ppc` Darwin 8** slices on `x86_64` hosts. | **No** native `ppc64` BE macOS runtime/translation support. |
| **PureDarwin** | Modern community Darwin (`x86_64`/`arm64` only, Wayland desktop experiments). | **No** — PowerPC was dropped after Darwin 9 (`10.5`). |
| **`apple-oss-distributions` (macOS 13/14/15)** | All `__ppc__`/`ppc64` paths removed from `xnu` (after `10.5.8` `xnu-1228.15.4`), `dyld4`, `objc4`, and `libdispatch`. Modern code assumes LE `arm64e`/`x86_64`. | **Selective reference/backports only** (e.g., `Libc`/`Security`/POSIX ideas, `launchd-842.92.1` from `10.9.5` — last OSS release!). |

### Open-Source vs Closed-Source Clean-Room Boundary
- **Open-source (portable concepts / selective backports):** `xnu` core (PPC dropped post-`10.5.8`), `Libc`, `libdispatch`, `libpthread`, `objc4` (minus LE tagged-pointer/PAC assumptions), `dyld` core (minus `16 KB` LE signed shared caches), `Security` core, `WebKit` engine (**not** Safari UI), `launchd` (**≤ `10.9.5` `842.92.1`**), `IOPCIFamily`/`IOStorageFamily`, BSD userland.
- **Closed-source (proprietary — do NOT decompile or ship):** `SkyLight`/`WindowServer`, `AppKit`, `CoreGraphics`/`QuartzCore`, `Metal`/`AGX` GPU drivers, `AMFI`, `Safari.app` UI/extensions, `CoreText`/`CoreImage`/`CoreVideo`/`AVFoundation`, `TCC`/`Sandbox` kext, **`launchd` (`10.10+`)**, and signed `dyld` shared caches.

---

## 2. Apple Silicon Hardware & SIMD Reality Check (`NEON` ≠ Drop-In `AltiVec v1`)

### 2.1 Where `NEON → AltiVec v1` (PowerISA 2.01) *Does* Map Well
- **128-bit integer/DSP/media/crypto loops:** `vadduwm`/`vsubuwm`, `vperm`, `vand`/`vxor`/`vsel`, `vmsumuhm`, `vavgub`, `vcmpeq*` → pixel blits, YUV/VP9/WebP/zlib filters, ChaCha20/Poly1305, T-table/AltiVec AES rounds.

### 2.2 Hard Mismatches Blocking a Wholesale Apple Silicon Leap
| Modern Apple Silicon Assumption | `PowerMac11,2` (`PPC970MP` + `U4`) Reality |
| :--- | :--- |
| **Little-endian (`arm64e`/`x86_64`)** | **Big-endian** PowerISA 2.01 — every SIMD lane/unpack/`vperm`/shuffle constant flips; breaks LE Mach-O shared caches, IPC/MIG structs, Metal shaders, GPU command buffers. |
| **ARMv8 NEON/ASIMD extras** | **AltiVec v1 lacks:** `float64` (`double`) vectors, `i64`/`u64` SIMD ops (added in PowerISA 2.06/2.07 **VSX** on POWER7/8), `FP16`/`BF16`, `dot-prod`, and native `AES`/`SHA`/`PMULL` crypto instructions. |
| **`16 KB` VM pages** | **`4 KB` hardware pages** (`HTAB`/`SLB`) — breaks `arm64` alignment assumptions in `dyld`, JITs, and allocator arenas. |
| **`arm64e` PAC + `APRR`/`W^X`** | **None** — requires classic PTE shootdowns + `dcbst`/`icbi` `128 B` cache-line flushes. |
| **`Swift` / `SwiftUI` ABI** | Neither `Swift` nor closed `SwiftUI`/Combine exists for BE `ppc`/`ppc64` Darwin. |
| **Modern IOMMU (`SART`/`DART`)** | Legacy `U4`/`CPC945` `AppleDART` (limited 32-bit DMA table, no PCIe PASID). |
| **`Metal`-only compositor (`10.14+`)** | `GeForce 6600` (`NV43`) — **OpenGL 2.1 ceiling, zero Metal**. |
| **Thermal / PMU safety** | Top-mounted **CPU Card A spikes `+33.7 °C` in `5.0 s` (`+6.5 °C/s`)** at `2.50 GHz`. `SATN` (`sat@b0`/`sat@b2`) autonomously kills CPU Vcore (`power_off_cpu_rails 0xA5CE`) at **`99.0 °C` → instant `CHECKSTOP`**. Any OS **must** drive `SMU` + `SATN` PID fans + CPU throttling (`1.25 GHz` step). |

---

## 3. Strategic Comparison: Option 1 vs Option 2 vs Option 3

| Dimension | Option 1: Incremental `10.8.5-OFC1` → `10.9.5`/`10.11.6` Hybrid | Option 2: Modern `XNU`/`PureDarwin` via `OFC-BIOS` | Option 3: Upstream `ppc64` BE Linux via `OFC-BIOS` (No Darling) |
| :--- | :--- | :--- | :--- |
| **Kernel / Drivers** | **12 working `PowerMac11,2` kexts** (`AppleSMU`, `IOI2CSMUSat`, `SMU_Neo2`, `BCM5714`, `K2SATA`, `GeForcePPC 5.4.8`) | **Must resurrect `osfmk/ppc`** (deleted post-`10.5.8`) + rewrite `U4`/`SMU`/`SATN`/`NV43` drivers | **Upstream maintained:** `windfarm_pm112`, `windfarm_smu_sat`, `windfarm_cpufreq_clamp`, `tg3`/`sungem`, `sata_svw`, `nouveau` (plus modern PCIe AMD/NVIDIA GPUs!) |
| **Thermal Safety (`Card A` `+6.5 °C/s`)** | **Proven** (`78/63 °C` adaptive guard already running) | **High risk** — must rebuild from zero | Good upstream (`windfarm_pm112`), **must audit/tighten thresholds** for this Quad's Card A before sustained loads |
| **Compiler / Rust / Toolchain** | `GCC 12.4.0` + patched `ld64-253.9` + `w2c2` Rust now; `rustc_codegen_gcc` next (`155_`) | Same Darwin toolchain blockers, plus huge kernel port first | **Tier-2 LLVM + `rustc` (`powerpc64-unknown-linux-gnu`) + modern GCC/Mesa out of the box** |
| **Memory & Address Space** | `ppc32` GUI (`~3–3.5 GB` VA); optional `ppc64` CLI later | Theoretical `ppc64` after multi-year bring-up | **Full native `ppc64` BE (`>4 GB` RAM per process)** |
| **Browser Ceiling** | **`OFC-Net` (UXP)** + `OpenSSL 3.6.5` AltiVec + `w2c2` Rust codecs; **Quartz HW accel works** | None (no GUI stack) | **Much closer to modern browsers** (Mesa/OpenGL/Wayland; Firefox BE builds exist with JIT friction; Chromium/V8 remains hard on BE `ppc64`) |
| **Native OS X Apps** | **Yes** (`10.5`–`10.8` Cocoa/Carbon + `reroute64`) | **No** (no `AppKit`/`SkyLight`/`Metal`/`SwiftUI`) | **No** (Darling does NOT support `ppc64` BE) |
| **Clean-Room / Legal Hygiene** | Good when adding OSS backports (`OpenSSL`, `curl`, `git`, `libdispatch`, `launchd-842.92.1`) | High effort for minimal clean-room payoff | **100% clean-room open-source** |
| **Verdict** | **KEEP (Daily-Driver OS X)** | **REJECT (Worst ROI)** | **ADOPT AS DUAL-BOOT (Modern Dev/Browser Lab)** |

---

## 4. Recommended Execution Blueprint (Zero-Waste Dual-Boot)

1. **Daily Driver — `Option 1` (`10.8.5-OFC1` → `10.8.5-OFC2` → `10.9.5`):**
   - Ship immediate value with existing `/root/ofc_ppc_cross/` GCC `12.4.0` (`-O2 -mcpu=7450 -mtune=970 -maltivec`, patched `ld64-253.9`): native **`OpenSSL 3.6.5` AltiVec (`191 MB/s`)**, **`ffmpeg 6.1.2`**, `nghttp2`, `curl`, `dav1d`/`libwebp`/`zstd`/`brotli`, `OFC-Store` (`git`, `python 3.12+`, `sqlite3`, `openssh`), and **stable Rust → `w2c2`** non-hot parsers/codecs into `OFC-Net`.
   - Backport selective OSS Darwin pieces (`libdispatch`, last OSS `launchd-842.92.1` from `10.9.5`) while staying cleanly away from closed `10.10+` Apple binaries.
   - Use **`Browservice`** over `1 Gbps` `en0` as a zero-overhead bridge for sites exceeding `OFC-Net`'s engine.
2. **Modern Lab — `Option 3` (`ppc64` BE Linux via `OFC-BIOS`, Dual-Boot):**
   - Install Debian Ports / Gentoo / Void / Adélie **`ppc64` BE** on a separate partition/disk booted from `OFC-BIOS`.
   - **First safety check before heavy compiles:** verify `windfarm_pm112` + `windfarm_cpufreq_clamp` keeps Card A comfortably below `80 °C` (far from `SATN`'s `99.0 °C` trip).
   - Use this boot target for **native Tier-2 `rustc` + LLVM**, **Mesa/Nouveau + future modern PCIe GPU bring-up**, **`>4 GB` RAM workloads**, and **greenfield `Ladybird` / Firefox `ppc64` BE** experiments — **do NOT invest time trying to run Darling on `ppc64` BE**.
3. **Skip `Option 2` entirely:** Do not sink months resurrecting `osfmk/ppc` in macOS 13/14/15 `XNU` or chasing `NEON ≈ AltiVec` ports of Apple Silicon frameworks.
