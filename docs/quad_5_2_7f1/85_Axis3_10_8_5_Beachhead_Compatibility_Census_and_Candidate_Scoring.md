# 85 — Axis 3: `10.8.5-OFC1` Beachhead Compatibility Census & Deterministic Candidate Scoring

**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Script:** `audit_post_10_8_candidates.py` (`--selftest --analyze` exit `0`)  
**Output JSON:** `post_10_8_candidate_matrix.json`  
**Grounded Source:** `captures/ml_ppc_10_8_5_dissection/catalog_manifest.json` (`10,563` extracted files out of `338,256` total DMG files)  
**Date (UTC):** `2026-12-21`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Exact Empirical Proof of `10.8.5-OFC1`'s Hybrid Architecture (`45` `ppc` vs `41` `x86_64` + `5` `i386`):** Across the `91` extracted Mach-O binaries in `extracted_bins/`, **`0` binaries are fat (`ppc+intel` = `0`, `i386+x86_64` = `0`)**. The kernel, kexts (`22/23`), `/usr/lib` (`3/3`), `/sbin` (`1/1`), and Frameworks (`3/3`) are **100% thin `ppc`-only**, while the `41` `x86_64`-only and `4` `i386`-only binaries under `other` are targeted `reroute` / `reroute64` helpers and translated slices (plus `1` `i386`-only kext: `AirPortAtheros.kext`).
2. **`reroute64` Already Stops Exactly at `SSSE3` (`SSE4=0`, `POPCNT=0`, `AVX=0`):** Byte-scanning all `49` binaries in `usr/libexec/reroute/` proved **`dyld=1,489`, `shared cache=49`, `syscall=46`, `mmap=42`, `AES=23`, `SSE3=21`, `mach_trap=5`, `SSSE3=3`, `CPUID=2`, `DCBZ=1`**, and **`SSE4=0`, `POPCNT=0`, `AVX=0`**. That single measurement explains why `10.12.6+` and modern `Chromium` hit a hard ISA wall until `SSE4.1`/`SSE4.2`/`POPCNT` lowering is added.
3. **`10.9.5` (`83/100`) and `10.11.6` (`76/100`) Lead Post-`10.8` Strategy:** In the deterministic 100-point model, **`10.8.5-OFC2` (`89/100`)** maximizes immediate stability, **`10.9.5` (`83/100`)** is the lowest-risk next Darwin jump (zero new cliffs), and **`10.11.6` (`76/100`)** is the highest-ROI strategic **Milestone #1** (last pre-`SkyLight` `CoreGraphics` release, `JHFS+` native, modern TLS 1.2), while **`10.14+` collapses to `32/100`** on the mandatory `Metal` cliff.

---

## 1. Exact Mach-O Slice Census (`extracted_bins/`, `10,563` Files Scanned → `91` Mach-Os)

> *Scope note:* `extracted_bins/` is a targeted extraction subset (`10,563` files) from the `5.56 GB` `ML-PPC-alpha-r3c.dmg` (`338,256` total files). Directory buckets showing `0` simply had no Mach-O binaries extracted in this subset (their binaries live inside the DMG).

| Directory Bucket | `ppc_only` | `ppc+intel` | `i386_only` | `x86_64_only` | `i386+x86_64` | Total |
|---|---:|---:|---:|---:|---:|---:|
| `/System/Library/CoreServices` | `0` | `0` | `0` | `0` | `0` | `0` |
| `/System/Library/Frameworks` | `3` | `0` | `0` | `0` | `0` | `3` |
| `/System/Library/PrivateFrameworks` | `0` | `0` | `0` | `0` | `0` | `0` |
| `/System/Library/Extensions` | `22` | `0` | `1` | `0` | `0` | `23` |
| `/usr/lib` | `3` | `0` | `0` | `0` | `0` | `3` |
| `/usr/bin` | `0` | `0` | `0` | `0` | `0` | `0` |
| `/sbin` | `1` | `0` | `0` | `0` | `0` | `1` |
| `/Applications` | `0` | `0` | `0` | `0` | `0` | `0` |
| `other` *(incl. `mach_kernel`, `usr/libexec/reroute/`)* | `16` | `0` | `4` | `41` | `0` | `61` |
| **Total** | **`45`** | **`0`** | **`5`** | **`41`** | **`0`** | **`91`** |

---

## 2. `usr/libexec/reroute/` Capability Scan (`49` Binaries, `206` Env Toggles)

| Keyword / Capability | Hit Count | Engineering Interpretation |
|---|---:|---|
| `dyld` | `1,489` | Deep `dyld` loader interception & integration |
| `shared cache` | `49` | Aware of dyld shared-cache mapping |
| `syscall` | `46` | Intercepts BSD syscalls for translated processes |
| `mmap` | `42` | Manages guest/host memory mappings |
| `AES` | `23` | Existing AES cipher hooks present |
| `SSE3` | `21` | Baseline x86_64 `SSE3` lowering supported |
| `mach_trap` | `5` | Minimal Mach trap interception hooks |
| `SSSE3` | `3` | Initial `SSSE3` hooks present |
| `CPUID` | `2` | Feature-bit advertising hooks present |
| `DCBZ` | `1` | Paired with `REROUTE_GL_NO_DCBZ=1` safety toggle |
| **`SSE4`** | **`0`** | **Missing — blocks `10.12.6+` frameworks & `Chromium`** |
| **`POPCNT`** | **`0`** | **Missing — needed alongside `SSE4.2`** |
| **`AVX`** | **`0`** | **Missing — optional for `10.13.6`, major effort** |

---

## 3. `CoreGraphics` (`10.8–10.11`) vs. `SkyLight` (`10.12+`) WindowServer Impact

- **`10.8.5` – `10.11.6` (`CoreGraphics` + OpenGL):** WindowServer compositing stays inside `CoreGraphics`, closely aligned with `10.8.5-OFC1`'s working `IOGraphicsFamily 2.3.7` / `IONDRVSupport 1.6` / `NV43` OpenGL stack.
- **`10.12.6` – `10.13.6` (`SkyLight` + OpenGL fallback):** Apple splits WindowServer out into private `SkyLight.framework`, adding new private MIG/CoreAnimation dependencies, though OpenGL compositing still works as a fallback.
- **`10.14+` (`SkyLight` Metal-ONLY):** Removes OpenGL-only WindowServer compositing entirely — hard cliff on `PowerMac11,2` `GeForce 6600 (NV43)`.

---

## 4. Deterministic 100-Point Candidate Scoring Matrix (`Relevance 35` + `Code_Availability 30` + `Beachhead_Compatibility 35`)

| Rank | OS Candidate | Darwin / XNU | WindowServer | Rel (`35`) | Code (`30`) | **Beachhead (`35`)** | **Total (`100`)** | Hard Cliff Flags |
|---:|---|---|---|---:|---:|---:|---:|---|
| `1` | **`10.8.5-OFC2`** | `12.5.0` / `xnu-ml-ppc-kt` | `CoreGraphics (OpenGL)` | `24` | `30` | **`35`** | **`89`** | *(none)* |
| `2` | **`10.9.5`** | `13.4.0` / `xnu-2422` | `CoreGraphics (OpenGL)` | `26` | `27` | **`30`** | **`83`** | *(none)* |
| `3` | **`10.11.6`** | `15.6.0` / `xnu-3248` | `CoreGraphics (OpenGL)` | `33` | `21` | **`22`** | **`76`** | `closed_launchd` |
| `4` | **`10.10.5`** | `14.5.0` / `xnu-2782` | `CoreGraphics (OpenGL)` | `28` | `22` | **`23`** | **`73`** | `closed_launchd` |
| `5` | **`10.12.6`** | `16.7.0` / `xnu-3789` | `SkyLight (OpenGL)` | `34` | `18` | **`14`** | **`66`** | `closed_launchd`, `requires_sse41` |
| `6` | **`10.13.6`** | `17.7.0` / `xnu-4570` | `SkyLight (OpenGL fallback)` | `35` | `16` | **`11`** | **`62`** | `closed_launchd`, `requires_sse41`, `apfs_default` |
| `7` | **`10.14+`** | `18+` / `xnu-4903+` | `SkyLight (Metal-ONLY)` | `20` | `10` | **`2`** | **`32`** | `metal_only_windowserver`, `closed_launchd`, `requires_sse41`, `apfs_default` |



