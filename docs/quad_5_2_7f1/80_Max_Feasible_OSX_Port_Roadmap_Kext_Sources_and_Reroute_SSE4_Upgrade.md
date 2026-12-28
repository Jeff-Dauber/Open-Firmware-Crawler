# 80 — Maximum Feasible OS X / macOS Porting Roadmap (`10.9` → `10.13.6`), Installer/Kext Sources & `reroute`/`reroute64` SSE4 Upgrade

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Package:** `Package B` (Documentation & Architecture Only — `0` edits to `README.md`, `State.md`, `.git`, `live_session/`, or `192.168.10.200`)  
**Grounded Repo Sources:**
- `darwin12_to_darwin13_gap_report.json` *(stored under `captures/ml_ppc_10_8_5_dissection/`)*
- [75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md](75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md)
- [67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md)
- [70_Live_OFC_ML_10_8_5_OFC1_Boot_and_10_5_vs_10_8_Benchmark_Report.md](70_Live_OFC_ML_10_8_5_OFC1_Boot_and_10_5_vs_10_8_Benchmark_Report.md)  
**Date (UTC):** `2026-12-21`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Two Clear Strategic Milestones — `10.11.6` (El Capitan) and `10.13.6` (High Sierra):** `10.11.6` is the practical **first major jump** beyond `10.8.5-OFC1` (still pre-`APFS`, modest `xnu` syscall/CSR shims), while **`10.13.6` High Sierra (`Darwin 17` / `xnu-4570`)** is the **hard architectural ceiling** for PowerPC: it is the last macOS with a non-Metal `WindowServer` fallback AND the last with 32-bit `i386` support.
2. **`10.14+` Mojave / Catalina Hits a Hard `Metal`-Only Wall:** `10.14` removes OpenGL-only compositing in `WindowServer`, making `GeForce 6600 (NV43)` and legacy PCIe OpenGL stacks non-viable without a full software Metal backend or modern GPU driver stack.
3. **`SSE4.1` / `SSE4.2` / `POPCNT` Are the Exact `reroute64` Gatekeeper:** Our verified binary audit in [75_](75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md) proved `usr/libexec/reroute/` already ships **`49` binaries** and **`206` env toggles** (`AES=23`, `TLS=16`, `MMX=6`, `CPUID=2`, `DCBZ=1`), yet **`SSE4=0` and `AVX=0`**. Adding `SSE4.1`/`SSE4.2`/`POPCNT` JIT translation unlocks both `10.12`/`10.13` userland AND modern `Chromium`/Electron-class apps.
4. **PowerMac11,2 Hardware Kexts Are Already Proven Loadable:** With [67_](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md) updated to **`25` `KEEP_MLPPC_NATIVE` / `1` `SYNC_10_5_8_VERIFIED` / `0` `QUARANTINE`** (including live `kextutil`-verified `IO80211Family.kext 216.1` + `AppleAirPortBrcm4311.kext` for `pci14e4,4318`), plus **`58` free `_RESERVEDIOService*` slots (`6..63`)** and **`14` free `_RESERVEDIOUserClient*` slots (`2..15`)**, `PowerMac11,2` hardware support can ride forward cleanly into `10.9–10.13.6`.

---

## 1. Version-by-Version Feasibility Matrix (`10.9.5` → `10.14+`)

| OS Release | Darwin / XNU | Strategic Status | Key New Kernel / Userland Requirements vs `10.8.5-OFC1` (`_nsysent=440`) | Graphics / ISA / FS Bottleneck |
|---|---|---|---|---|
| **`OS X 10.9.5` Mavericks** | `Darwin 13` / `xnu-2422` | **Stepping Stone** | `voucher_mach_msg` (optional stub initially), `vm_compressor` (keep OFF on `4.5–16 GB` RAM), `sfi` stub, App Nap / timer coalescing | OpenGL `WindowServer` OK; `JHFS+` boot OK; `SSE3` sufficient for most userland |
| **`OS X 10.10.5` Yosemite** | `Darwin 14` / `xnu-2782` | **Stepping Stone** | `getattrlistbulk`, `kevent_qos`, `COALITION` stub, `launchd` v2 (`xpcproxy`), Mach vouchers active | OpenGL `WindowServer` OK; `JHFS+` boot OK; growing `SSE4.1` usage |
| **`OS X 10.11.6` El Capitan** | `Darwin 15` / `xnu-3248` | **Milestone #1 (High ROI)** | `CSR` / `SIP` syscalls (`csrctl`, stub disabled `0x7F`), `workq_kernreturn` QoS extensions, `persona` stub | **Still OpenGL `WindowServer` & `JHFS+` native** (no APFS requirement); strong TLS 1.2 ecosystem |
| **`macOS 10.12.6` Sierra** | `Darwin 16` / `xnu-3789` | **Stepping Stone** | `ulock_wait`/`ulock_wake`, `os_log` / unified logging, `clonefile` (stub `ENOTSUP` on `JHFS+`), `thread_policy` updates | `JHFS+` still supported; **`SSE4.1`/`SSE4.2` required in key frameworks & apps** |
| **`macOS 10.13.6` High Sierra** | `Darwin 17` / `xnu-4570` | **Milestone #2 (Hard PPC Ceiling)** | `kevent_id`, `guarded_open_dprotected_np`, `persona`/container updates, modern `Security` / `libsystem` | **Last non-Metal `WindowServer` fallback & last 32-bit `i386` macOS**; keep `JHFS+` (skip `APFS`) |
| **`macOS 10.14+` Mojave / Catalina** | `Darwin 18/19` / `xnu-4903+` | **CLIFF (Infeasible on NV43)** | **Mandatory `Metal` `WindowServer`**, `10.15` drops 32-bit `i386` entirely, signed system volume (`10.15`/`11+`) | **Hard stop** without a software Metal backend or modern GPU driver stack |

---

## 2. Installer, Apple Open-Source (`opensource.apple.com`) & Kext Sources

### Retail / Recovery OS Installers to Acquire (Offline Legal Media)
- **`OS X 10.9.5` Mavericks** (`InstallESD.dmg` / `13F34`) — baseline `Darwin 13` userland & `dyld` diff target.
- **`OS X 10.11.6` El Capitan** (`InstallMacOSX.dmg` / `15G31`) — **Milestone #1** (`JHFS+`, OpenGL, modern TLS 1.2).
- **`macOS 10.12.6` Sierra** (`InstallOS.dmg` / `16G29`) — `ulock` / `os_log` userland reference.
- **`macOS 10.13.6` High Sierra** (`17G65` / `17G14042`) — **Milestone #2** (last non-Metal + last `i386` macOS).

### Apple Open-Source Tarballs (`opensource.apple.com/tarballs/` / GitHub `apple-oss-distributions`)
| Component | Key Purpose in `10.9` → `10.13.6` Porting |
|---|---|
| **`xnu`** (`2422`, `2782`, `3248`, `3789`, `4570`) | Exact BSD `syscalls.master`, Mach trap tables, `voucher_mach_msg`, `kevent_qos`, `ulock`, `csrctl` |
| **`dyld`** | Loader ABI, `@rpath`/`LC_RPATH`, weak imports, shared-cache layout diffs |
| **`Libc`** / **`libpthread`** / **`libplatform`** | `os_unfair_lock`, `ulock` wrappers, `pthread_qos`, atomic/barrier helpers for `PPC970` |
| **`libdispatch`** | `kevent_qos` / `workq_kernreturn` integration |
| **`Security`** | TLS 1.2/1.3 cipher glue, Keychain APIs |
| **`IOGraphics`** | Non-Metal `WindowServer` / `IOFramebuffer` / `IONDRVSupport` ABI diffs |
| **`IONetworkingFamily`** | Keeps `AppleBCM5701Ethernet` (`BCM5714`) & `IO80211Family` (`BCM4318`) parent exports aligned |

### Kext Bundles to Keep vs. Bridge on `PowerMac11,2`
- **Keep `ML-PPC` Native (`25` verified in [67_](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md)):** `IOPCIFamily`, `IOGraphicsFamily`, `IONDRVSupport 1.6`, `GeForcePPC`, `NVDAResmanPPC`, `NVDANV40HalPPC`, `IOPlatformPluginFamily 3.4.0a20`, `SMU_Neo2_PlatformPlugin 3.3.0d0`, `AppleSMU`, `IOI2C*`, `AppleBCM5701Ethernet`, `AppleK2SATA`, `AppleOnboardAudio`/`Onyx`/`Topaz`, **`IO80211Family 216.1` + `AppleAirPortBrcm4311.kext` (`pci14e4,4318`)**.
- **Sync `10.5.8` Verified (`1`):** `PowerMac11_2_PlatformPlugin.kext 3.4.0d0` (`u = 0` unresolved).
- **Avoid:** `AirPortAtheros.kext` (`i386`-only plugin inside `IO80211Family`) and raw `10.5.8` `IONDRVSupport 1.7.3` (`u = 6` unresolved).

---

## 3. Concrete `xnu-ml-ppc-kt` Kernel Upgrades

Starting from our verified `Darwin 12.5.0` baseline (`_nsysent = 440` @ `0x0054de68`, `_mach_trap_count = 128` @ `0x00535258`, `58` free `_RESERVEDIOService*` slots `6..63`, `14` free `_RESERVEDIOUserClient*` slots `2..15`):

1. **Expand BSD Syscall Table (`_nsysent`: `440` → `490+`):** Append `getattrlistbulk` (`10.10`), `csrctl` (`10.11`, returning disabled `0x7F` policy), `ulock_wait`/`ulock_wake` (`10.12`), `persona` stub (`10.11+`), `clonefile` (`ENOTSUP` on `JHFS+`), and `kevent_id`/`kevent_qos` (`10.10+`/`10.13`).
2. **Mach Vouchers & `libdispatch` Traps:** Add `host_create_mach_voucher_trap`, `mach_voucher_extract_attr_recipe_trap`, and extend existing `_workq_kernreturn` (`1/9` `Darwin 13+` primitives already present!) so modern `libdispatch` initializes cleanly without spinning.
3. **Lightweight `vm_compressor` / `SFI` / `COALITION` Policy:** Stub `sfi` and `COALITION` as no-ops; keep `vm_compressor` disabled on `4.5–16 GB` Quad RAM to avoid unnecessary PPC CPU overhead.
4. **Preserve `IOKit` `OSMetaClass` KPI Headroom:** Allocate any new `10.9–10.13` virtual methods strictly into `_RESERVEDIOService6+` (`58` free slots) and `_RESERVEDIOUserClient2+` (`14` free slots) so existing `PowerMac11,2` kexts remain binary-compatible.

---

## 4. `reroute` / `reroute64` ISA Upgrade Blueprint (`SSE4.1` / `SSE4.2` / `POPCNT` / `AES-NI`)

Our verified scan in `darwin12_to_darwin13_gap_report.json` shows `usr/libexec/reroute/` has **`49` binaries** and **`206` env toggles** (`AES=23`, `TLS=16`, `MMX=6`, `CPUID=2`, `DCBZ=1`), with **`AVX=0` and `SSE4=0`**. To unlock `10.12`/`10.13` userland AND modern `Chromium`/Electron workloads on `PPC970MP`:

| Extension | Key Opcodes / Instructions | `PPC970MP` Lowering Strategy | `CPUID` Bit to Advertise (After Verified) |
|---|---|---|---|
| **`SSE4.1`** | `pmovzx*`, `pmovsx*`, `pblendvb`/`pblendw`, `blendps`/`blendpd`, `ptest`, `roundps`/`roundpd`/`roundss`/`roundsd`, `dpps`, `pinsrb`/`pinsrd`/`pinsrq`, `pextrb`/`pextrd`/`pextrq`, `packusdw` | AltiVec `vec_perm`/`vec_sel`/`vec_cmp` sequences for integer blends/unpacks; scalar FP fallback for `round*` & `dpps` with exact IEEE-754 rounding flags | `ECX` bit `19` (`CPUID.01H`) |
| **`SSE4.2`** | `pcmpestri`, `pcmpestrm`, `pcmpistri`, `pcmpistrm`, `crc32` | Call out-of-line compact C/PPC helper for `pcmp*str*` (16-byte implicit/explicit string compare); 256-entry Castagnoli lookup table for `crc32` (`SSE4.2` uses `0x1EDC6F41`) | `ECX` bit `20` (`CPUID.01H`) |
| **`POPCNT`** | `popcnt r16/r32/r64` | Emit `popcntb` (available on POWER5/PPC970? **Note:** verify `popcntb` vs 6-op SWAR bit-count fallback on `PPC970MP` DD1.1 — use branchless SWAR shift-mask-mul fallback if `popcntb` faults with `0x700`!) | `ECX` bit `23` (`CPUID.01H`) |
| **`AES-NI`** | `aesenc`, `aesenclast`, `aesdec`, `aesdeclast`, `aesimc`, `aeskeygenassist` | Extend existing `AES` string hooks (`AES=23` hits present) with AltiVec/T-table AES round helper (constant-time or T-table per performance target) | `ECX` bit `25` (`CPUID.01H`) |

*Keep `REROUTE_GL_NO_DCBZ=1` and `REROUTE_CAREFUL=7` as safe defaults during bring-up so newly lowered `SSE4` handlers can be fault-isolated cleanly with `ofc_kdp_debugger.py` (`debug=0x14e`).*

