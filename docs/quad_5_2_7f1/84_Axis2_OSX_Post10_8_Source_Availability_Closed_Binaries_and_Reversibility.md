# 84 — Axis 2: Post-`10.8` OS X Source Availability, Closed-Binary Cliffs & Local Reversibility Audit

> **Scope:** Empirical Mach-O audit of `captures/ml_ppc_10_8_5_dissection/extracted_bins/` combined with Apple open-source distribution coverage (`opensource.apple.com` / `apple-oss-distributions` + KDK availability) from **Mountain Lion `10.8.5`** through **Mojave `10.14+`**. Zero personal paths, keys, or credentials.

---

## Project-Goal Significance & High-Impact Takeaways

- **`10.9.5` Mavericks Is the Last Open-Source `launchd` Target:** Because Apple closed-sourced `launchd` (`xpcproxy`/`libxpc` rewrite) in `10.10` Yosemite, **`10.9.5` (`launchd-842.92.1`)** is the final macOS release where a **native PowerPC `PID 1`** can be built from Apple source; `10.10+` requires either running closed `x86_64` `launchd` under `reroute64` or shimming `xpcproxy` onto `10.9.5`'s open-source `launchd`.
- **Empirical Reversibility Gap Inside `extracted_bins/`:** `mach_kernel` (`76,288` syms), `reroute` (`7,054` syms), `GeForcePPC` (`2,459` syms), and `AppleSMU` (`744` syms) all retain rich `LC_SYMTAB` symbols, whereas **`reroute64` (`1,017,088 B`, `MH_MAGIC_64` BE `0xFEEDFACF`, `cputype=0x01000012`) is completely stripped (`LC_SYMTAB nsyms=0`)** — making it the single hardest binary in the stack to reverse-engineer or patch.
- **Strong Practical Ceiling:** Combining open-source coverage + local reversibility puts **`10.8.5-OFC2` (`27/30`)** and **`10.9.5 Mavericks` (`24/30`)** far ahead of **`10.10.5` (`17/30`)**, **`10.11.6` (`15/30`)**, **`10.12.6` (`12/30`)**, **`10.13.6` (`10/30`)**, and **`10.14+` (`6/30`)**.

---

## 1. Apple Open-Source Package Coverage Matrix (`10.8.5` → `10.14+`)

| Component | `10.8.5` | `10.9.5` | `10.10.5` | `10.11.6` | `10.12.6` | `10.13.6` | `10.14+` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`xnu`** *(no `osfmk/ppc` since `10.7` `xnu-1699`)* | `xnu-2050.48.11` | `xnu-2422.115.4` | `xnu-2782.40.9` | `xnu-3248.60.10` | `xnu-3789.70.16` | `xnu-4570.71.2` | `xnu-4903+` |
| **`launchd` (`PID 1`)** | **Open (`442.26.2`)** | **Open (`842.92.1`)** | **CLOSED** (`xpcproxy`) | **CLOSED** | **CLOSED** | **CLOSED** | **CLOSED** |
| **`dyld`** | Open (`210.2.3`) | Open (`239.4`) | Open (`353.2.3`) | Open (`360.22`) | Open (`433.5`) | Open (`551.4`) | Open (`625+`) |
| **`Libc`** | Open (`825.40.1`) | Open (`997.90.3`) | Open (`1044.40.1`) | Open (`1082.50.1`) | Open (`1158.50.2`) | Open (`1244.50.9`) | Open (`1272+`) |
| **`libpthread`** | *(in Libc/libsystem)* | Open (`53.1.4`) | Open (`105.40.1`) | Open (`138.104.3`) | Open (`218.60.3`) | Open (`301.50.1`) | Open (`330+`) |
| **`libplatform`** | *(in Libc/libsystem)* | Open (`24.90.1`) | Open (`63`) | Open (`74.40.2`) | Open (`126.50.8`) | Open (`161.50.1`) | Open (`177+`) |
| **`libdispatch`** | Open (`228.33`) | Open (`339.92.1`) | Open (`442.1.4`) | Open (`500.40.10`) | Open (`703.60.5`) | Open (`913.60.2`) | Open (`1008+`) |
| **`libmalloc`** | *(in Libc)* | Open (`23.1.10`) | Open (`53.3.1`) | Open (`67.40.1`) | Open (`116.50.8`) | Open (`140.50.6`) | Open (`166+`) |
| **`Security`** | Open (`55179.13`) | Open (`55471.14.18`) | Open (`57031.40.6`) | Open (`57337.60.2`) | Open (`57740.60.18`) | Open (`58286.70.7`) | Open (`58286.200+`) |
| **`CF` (CoreFoundation)** | Open (`744.19`) | Open (`855.17`) | Open (`1153.18`) | Open (`1259`) | Open (`1349.81`) | Open (`1452.23`) | Open (`1556+`) |
| **`IOKitUser`** | Open (`755.42.1`) | Open (`907.100.13`) | Open (`1050.20.2`) | Open (`1179.50.2`) | Open (`1324.60.3`) | Open (`1445.71.1`) | Open (`1483+`) |
| **`IOGraphics`** | Open (`354`) | Open (`473`) | Open (`487.60.1`) | Open (`495.50.2`) | Open (`513.1`) | Open (`519.20`) | Open (`524+`) |
| **`IONetworkingFamily`** | Open (`47`) | Open (`59`) | Open (`70`) | Open (`77`) | Open (`86`) | Open (`103`) | Open (`113+`) |
| **`IOStorageFamily`** | Open (`151`) | Open (`172`) | Open (`201`) | Open (`208`) | Open (`215`) | Open (`229`) | Open (`237+`) |
| **`hfs`** | Open (`189`) | Open (`226.1.1`) | Open (`285`) | Open (`305.10.1`) | Open (`366.70.1`) | Open (`407.50.6`) | Open (`450+`) |
| **`OpenSSH`** | Open (`175`) | Open (`180`) | Open (`186`) | Open (`192`) | Open (`195`) | Open (`199`) | Open (`200+`) |
| **`curl`** | Open (`75`) | Open (`78`) | Open (`87`) | Open (`91`) | Open (`98`) | Open (`105`) | Open (`106+`) |
| **`WebKit`** | Open (`536.30.1`) | Open (`537.78.2`) | Open (`600.8.9`) | Open (`601.7.8`) | Open (`603.3.8`) | Open (`605.1.33`) | Open (`606+`) |
| **`CoreGraphics` / `SkyLight`** | **Closed** (`CG`) | **Closed** (`CG`) | **Closed** (`CG`) | **Closed** (`CG`) | **Closed (`SkyLight`)** | **Closed (`SkyLight`)** | **Closed (`SkyLight` + Metal)** |
| **Apple KDK (`mach_kernel.dSYM` / `kernel.dSYM`)** | **Yes** (`mach_kernel`) | **Yes** (`mach_kernel`) | **Yes** (`kernel` moved) | **Yes** (`kernel.dSYM`) | **Yes** (`kernel.dSYM`) | **Yes** (`kernel.dSYM`) | **Yes** (`kernel.dSYM`) |

---

## 2. Two Giant Open-vs-Closed Cliffs (+ Window Server & KDK Notes)

### Cliff #1 — Apple Deleted `osfmk/ppc` From Upstream `xnu` in `10.7` (`xnu-1699`)
- Every post-`10.6.8` `xnu` tarball (`2050`, `2422`, `2782`, `3248`, `3789`, `4570+`) ships **zero** `osfmk/ppc`, `pmap`, or `DART` PowerPC code.
- **Strategy Comparison:**
  - *Option A — Forward-port `xnu-ml-ppc-kt` PPC `osfmk`/`pmap`/`DART` onto newer `xnu`:* Massive merge surface (VM, `ipc`, `kqueue`, `mach_voucher`, `SIP`/`CSR`) — weeks/months of bring-up per major release.
  - *Option B — Keep `xnu-ml-ppc-kt` (`Darwin 12.5.0`) and shim new syscalls / traps / `sysctl`s:* Dramatically faster and lower risk for **`10.9.5`** and **`10.10.5`** (especially `10.9.5`, whose ABI delta over `10.8.5` is small and well-documented).

### Cliff #2 — `launchd` Went Closed Source in `10.10` Yosemite (`launchd-842.92.1` → `xpcproxy`/`libxpc`)
- **`10.8.5` & `10.9.5`:** `launchd` (`442.26.2` / `842.92.1`) is **100% open source** — native PPC `PID 1` compiles cleanly without binary translation.
- **`10.10+`:** Apple rewrote `launchd` as closed-source **`libxpc` + `xpcproxy`**, removing `launchd` from `opensource.apple.com`.
  - Running closed `10.10+` `x86_64` `launchd` under `reroute64` as `PID 1` incurs translation overhead on *every* Mach/XPC IPC message, `posix_spawn`, and daemon lifecycle event.
  - Keeping `10.9.5`'s open-source native PPC `launchd` avoids `PID 1` translation overhead but requires shimming `xpcproxy` and private `libxpc` bootstrap protocols.

### Additional Cliffs
- **`CoreGraphics` → `SkyLight.framework` (`10.12+` Sierra):** Closed-source window server refactored into `SkyLight`, adding `Metal` / `CoreAnimation` dependencies (`10.14+` Mojave removes OpenGL deprecation safety net and accelerates `Metal`-only compositor paths).
- **KDK Availability:** Apple shipped KDKs with `mach_kernel.dSYM` (`10.8–10.9`) and `kernel.dSYM` (`10.10+`, noting the kernel path moved from `/mach_kernel` to `/System/Library/Kernels/kernel`), which helps reconstruct closed-API signatures and struct layouts.

---

## 3. Empirical Reversibility Audit of `captures/ml_ppc_10_8_5_dissection/extracted_bins/`

Measured directly with a read-only Python Mach-O parser:

| Binary (`extracted_bins/...`) | Size (B) | Magic / Arch | `filetype` | `ncmds` | `LC_SYMTAB` `nsyms` | `strsize` (B) | Sections | Reversibility |
| :--- | ---: | :--- | :---: | :---: | ---: | ---: | :---: | :--- |
| **`mach_kernel`** | `7,401,144` | `0xFEEDFACE` (PPC32 BE, sub `11` PPC970) | `2` (`MH_EXECUTE`) | `13` | **`76,288`** | `788,152` | `31` | **Excellent (Full Syms)** |
| **`usr/libexec/reroute/reroute`** | `1,649,612` | `0xFEEDFACE` (PPC32 BE, sub `0`) | `2` (`MH_EXECUTE`) | `13` | **`7,054`** | `98,168` | `12` | **High (Symbolicated)** |
| **`usr/libexec/reroute/reroute64`** | `1,017,088` | **`0xFEEDFACF` (PPC64 BE, `0x01000012`)** | `2` (`MH_EXECUTE`) | `4` | **`0` (STRIPPED)** | `0` | `8` | **Low (Binary-Only)** |
| **`GeForcePPC.kext/.../GeForcePPC`** | `1,060,120` | `0xFEEDFACE` (PPC32 BE, sub `0`) | `1` (`MH_OBJECT`) | `4` | **`2,459`** | `107,248` | `10` | **High (Symbolicated)** |
| **`AppleSMU.kext/.../AppleSMU`** | `181,812` | `0xFEEDFACE` (PPC32 BE, sub `0`) | `1` (`MH_OBJECT`) | `4` | **`744`** | `29,076` | `8` | **High (Symbolicated)** |
| `IOGraphicsFamily` / `IO80211Family` | *(not extracted)* | — | — | — | — | — | — | *(Present in DMG, not in `extracted_bins/`)* |

---

## 4. Axis 2 Code Availability Score Table (`0–30` pts)

| Target OS | Score (`0–30`) | Key Drivers |
| :--- | :---: | :--- |
| **`10.8.5-OFC2`** | **`27 / 30`** | Working `xnu-ml-ppc-kt` (`76,288` syms), open `launchd-442`, symbolicated `reroute` (`7,054` syms); only `reroute64` (`0` syms) and closed frameworks are blind spots. |
| **`10.9.5 Mavericks`** | **`24 / 30`** | **Last open-source `launchd` (`842.92.1`)**, small `xnu-2050 → 2422` syscall delta, full `Libc`/`libpthread`/`libplatform`/`Security`/`WebKit` OSS + KDK. |
| **`10.10.5 Yosemite`** | **`17 / 30`** | `launchd` goes **closed source** (`xpcproxy`/`libxpc`); `xnu-2782` adds vouchers/IPC changes; still pre-`SkyLight`. |
| **`10.11.6 El Capitan`** | **`15 / 30`** | Closed `launchd`, `SIP`/`CSR` changes across `xnu-3248` & `dyld-360`, growing `libxpc` coupling. |
| **`10.12.6 Sierra`** | **`12 / 30`** | `CoreGraphics` → closed **`SkyLight.framework`** transition; heavier `x86_64` ABI divergence. |
| **`10.13.6 High Sierra`** | **`10 / 30`** | `APFS` introduction, deeper `SkyLight`/Metal push, `xnu-4570` syscall gap. |
| **`10.14+ Mojave+`** | **`6 / 30`** | Closed `launchd` + `SkyLight` + **`Metal`-only** compositor pressure + rapid removal of OpenGL/32-bit infrastructure. |



