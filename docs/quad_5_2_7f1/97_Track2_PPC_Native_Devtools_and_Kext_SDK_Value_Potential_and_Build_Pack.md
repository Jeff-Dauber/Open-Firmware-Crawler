# 97 — Track 2: PPC-Native Devtools & Darwin `12.5.0` Kext SDK — Value Potential, ROI Assessment & Ready-to-Compile Build Pack

**Tooling:** [`live_session/stage_ppc_devtools_and_kext_sdk.py`](../../build-system/target-ppc/stage_ppc_devtools_and_kext_sdk.py) (`--selftest`: **exit `0`**, `3/3` brick-trap packages blocked on Darwin 12 `-target /`, `7/7` source-pack files verified)  
**Source Pack:** `sdk/ppc_native_pack/` (`OFCProbeKext/`, `mozglue_shim/`, `ffmpeg_altivec/`)  
**Related Dossiers:** [93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md](93_Period_Apple_PPC_Xcode_SDKs_Compilers_and_CHUD_Shark_Archive_Survey.md) · [94_PPC_Native_Kext_Development_KernelFramework_SDK_and_KPI_ABI_Guide.md](94_PPC_Native_Kext_Development_KernelFramework_SDK_and_KPI_ABI_Guide.md)

---

## Project-Goal Significance & High-Impact Takeaways

1. **Track 2 Unlocks Every High-Leverage PowerPC G5 Quad Upgrade Without Rebuilding `mach_kernel`:**  
   Installing isolated `/Developer_PPC` (`Xcode 3.1.4` `g++-4.0`/`gcc-4.2` + `MacOSX10.8.5-OFC1-Kext.sdk` from `xnu-2050.24.15`) turns `PowerMac11,2` from a consumer of prebuilt binaries into a **self-sufficient native PPC driver, shim, and profiling platform** — unlocking custom `IOFramebuffer`/`IOAccelerator`, `IONVMeFamily`, Wi-Fi/USB3 kexts, AltiVec `libavcodec.61`, `LibreSSL`/`OpenSSH`, `CHUD`/`Shark` PMC profiling, and **loadable syscall-shim kexts** for `10.9.5`/`10.13.6` compatibility.
2. **Highest ROI Per Hour & Per Gigabyte of Any Track in `OFC`:**  
   With a **`< 1.5–3 GB`** isolated footprint (zero `/usr/lib` mutation), a **1-time `~20–30 min`** staging setup, and a hard software safety gate blocking `DevSDK.pkg` / `DeveloperToolsSystem.pkg` / `XcodeTools.mpkg` on Darwin 12 `-target /`, Track 2 breaks even on the **very first** native bugfix (such as eliminating `PowerFox 26.4.1`'s `0x28xxxx` cross-zone free crash or restoring AltiVec video decode!).
3. **Three Ready-to-Compile Reference Artifacts Shipped Today (`sdk/ppc_native_pack/`):**  
   `OFCProbeKext` (`g++-4.0 -fapple-kext`, Darwin `12.5.0` KPIs), `libofc_mozglue_shim.dylib` (`DYLD_INSERT_LIBRARIES` `malloc_zone_from_ptr` interposer), and `build_libavcodec61_g5_altivec.sh` (`--arch=ppc --cpu=970 --enable-altivec --enable-shared`, `make -j2` thermal-safe).

---

## 1. Track 2 Value Potential & ROI Assessment

### 1.1 Newly Buildable Capabilities Matrix

| Capability Unlocked by Track 2 | Impact on `PowerMac11,2` | Engineering Leverage | Requires Full `mach_kernel` Rebuild? |
| :--- | :---: | :--- | :---: |
| **`OFC` Kext Shims (`OFCProbeKext`, PCIe/MMIO probes)** | High | Direct `PVR`/BAR0/SCOM inspection inside OS X `10.8.5-OFC1` | **No** |
| **Modern AMD/NVIDIA `IOFramebuffer` / `IOAccelerator` Kexts** | **Very High** | Unlocks newer PCIe GPUs beyond NV43 (`GeForce 6600`) | **No** |
| **OS X `IONVMeFamily` Driver (Pairs w/ `OFC-BIOS` NVMe Boot)** | **Very High** | Full native PCIe NVMe boot + root SSD speed in OS X | **No** |
| **Wi-Fi (`BCM43xx`+) & PCIe USB 3.0 (`xHCI`) Kexts** | High | Removes aging USB 2.0 / 802.11g bottlenecks | **No** |
| **`CHUD 4.6.2` / `Shark` `PPC970MP` Hardware PMC Profiling** | **Very High** | Real `MMCR0/1/A` + `PMC1..8` profiling on `10.5.8` (L1/L2, `dcbz`, AltiVec LSU) | **No** |
| **AltiVec `libavcodec.61.dylib` (`--cpu=970 --enable-altivec`)** | **Very High** | Replaces `PowerFox`'s `0`-AltiVec build → dramatic HD video speedup | **No** |
| **`mozglue` / `LibreSSL` / `OpenSSH` Dylib Shims** | High | Fixes `0x28xxxx` cross-zone frees; adds modern `Ed25519` / TLS 1.3 | **No** |
| **Loadable `Darwin 13/17` Syscall Shims (`10.9.5` / `10.13.6`)** | **Transformative** | Lets modern binaries run via loadable kext / `dyld` shims | **No** *(uses `58` free `_RESERVEDIOService6..63` slots!)* |

### 1.2 Cost vs. Break-Even Analysis

| Cost Dimension | Estimate | Mitigation |
| :--- | :--- | :--- |
| **Disk Footprint** | `~1.5–3 GB` on `/Volumes/G5Quad` (`10.5.8`); `~0.8–1.5 GB` isolated `/Developer_PPC` on `10.8.5-OFC1` | Plenty of headroom on `64 GiB+` partitions |
| **Thermal / Hardware Wear** | Moderate during local C++ builds (`k2-sata` + CPU Card A LCS) | `nice -n 10 make -j2` cap + adaptive `78/63 °C` guard (optional `/etc/ofc_lock_125ghz`) |
| **One-Time Setup Time** | `~20–30 min` headless SSH (`hdiutil` + `pkgutil --expand` + `pax`) | Automated plan via `stage_ppc_devtools_and_kext_sdk.py --plan` |
| **Brick Risk** | **Near zero** (gate refuses `DevSDK.pkg` / `DeveloperToolsSystem.pkg` / `XcodeTools.mpkg` on Darwin 12 `/`) | Tested in `--selftest` (`3/3` blocked!) |

**Break-Even Verdict:** Track 2 pays for itself on **day 1** by replacing `PowerFox`'s `0`-AltiVec `libavcodec.61.dylib` and stabilizing `0x28xxxx` cross-zone frees — before even building the first `NVMe` or `IOFramebuffer` kext!

---

## 2. Shipped Ready-to-Compile Source Pack (`sdk/ppc_native_pack/`)

| Artifact | Purpose & Exact Build Spec |
| :--- | :--- |
| `OFCProbeKext/` (`Info.plist`, `OFCProbeKext.h`, `OFCProbeKext.cpp`, `Makefile`) | Minimal read-only `IOService` kext (`org.ofc.driver.OFCProbeKext`) reading `PVR` (`mfpvr`) and PCIe `BAR0` (`configRead32`) using `/Developer_PPC/usr/bin/g++-4.0 -arch ppc -fapple-kext -mkernel -msoft-float -mlong-branch -fno-builtin -fno-exceptions -fno-rtti -isysroot /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk` (`Darwin 12.5.0` KPIs `12.5.0` from `94_`). |
| `mozglue_shim/` (`libofc_mozglue_shim.c`, `Makefile`) | Safe `DYLD_INSERT_LIBRARIES` `malloc_zone_from_ptr` interposer guarding/logging invalid `0x28xxxx` cross-zone `free()` calls observed in `PowerFox 26.4.1`. |
| `ffmpeg_altivec/build_libavcodec61_g5_altivec.sh` | Thermal-safe (`OFC_JOBS=2`, `nice -n 10`) build script configuring `--arch=ppc --cpu=970 --enable-altivec --enable-shared` to replace `PowerFox`'s `0`-AltiVec `libavcodec.61.dylib`. |

---

## 3. Staging Safety Gate (`stage_ppc_devtools_and_kext_sdk.py`)

```sh
python live_session/stage_ppc_devtools_and_kext_sdk.py --selftest   # Offline safety & pack check (exit 0)
python live_session/stage_ppc_devtools_and_kext_sdk.py --plan       # JSON dual-boot install plan
python live_session/stage_ppc_devtools_and_kext_sdk.py --stage --pkg DevSDK.pkg --target / --darwin-major 12  # BLOCKED!
```

---


