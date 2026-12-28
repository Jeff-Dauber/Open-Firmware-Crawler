# 94 — Native PowerPC XNU Kext Development: `Kernel.framework` SDK & KPI ABI Guide (`WP-PPC-KEXT-SDK`)

> **Related Docs:** [`67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md`](67_ML_PPC_10_8_5_kxld_Symbol_ABI_and_Showstopper_Audit.md) · [`75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md`](75_OFC_Darwin12_to_Darwin13_Mavericks_PPC_Porting_Blueprint.md) · [`live_session/ofc_kdp_debugger.py`](../../debug-suite/host/ofc_kdp_debugger.py)  
> **Hygiene:** Zero personal paths, usernames, keys, passwords, tokens, or private SSIDs.

---

## Project-Goal Significance & High-Impact Takeaways

- **Native G5 Quad Kext Engineering Unlocked:** Building `PowerMac11,2` kexts natively over SSH with **`g++-4.0`** and an isolated `/Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk` avoids touching `/usr/lib` or destabilizing the running `10.8.5-OFC1` (`xnu-ml-ppc-kt`, `Darwin 12.5.0`) host while keeping full `10.5.8` cross-check clarity.
- **Exact ABI Boundary Is Quantified:** `xnu-ml-ppc-kt` (`mach_kernel`, `0xFEEDFACE` PPC32 BE, `76,288` `LC_SYMTAB` entries) **consumed** `__ZN9IOService19_RESERVEDIOService5Ev` (leaving `58` slots `6..63`) and `__ZN12IOUserClient22_RESERVEDIOUserClient1Ev` (leaving `14` slots `2..15`). Any kext compiled against mismatched `IOService.h`/`IOUserClient.h` headers will fail `kxld` vtable resolution or silently shift virtual calls.
- **`OFCProbeKext` + `ofc_kdp_debugger.py` Forms a Tight Bring-Up Loop:** Validating with `kextlibs` and `kextutil -n -t` before loading—plus symbolizing panics against `mach_kernel` over Ethernet KDP (`UDP :41139`, `debug=0x14e`)—turns new `NVMe`, `IOFramebuffer`, `IOAudioEngine`, and `CHUD` PMC kext development into a fast, low-risk cycle.

---

## 1. Exact PowerPC XNU Kext ABI Rules

### 1.1 Why `g++-4.0` Is Mandatory on Both `10.5.8` and `10.8.5-OFC1`

Apple's PowerPC IOKit kernel C++ ABI is locked to the **GCC 4.0 Itanium-C++ derivative (`-fapple-kext`)** emitted by `g++-4.0` (Xcode 3.1.x toolchain). Modern compilers (`gcc-4.2+`, `clang`, GCC 7+) alter name-mangling edge cases, `OSMetaClass` static constructor emission, key-function vtable placement, and `__mod_init_func` / `__constructor` section layouts that `kxld` expects for `OSObject` / `IOService` subclasses.

Required compiler flags for **every** PowerPC kernel C++ translation unit (`.cpp`):

```sh
/usr/bin/g++-4.0 -arch ppc \
  -fapple-kext \
  -mkernel \
  -msoft-float \
  -mlong-branch \
  -fno-builtin \
  -fno-exceptions \
  -fno-rtti \
  -fno-common \
  -DKERNEL -DKERNEL_PRIVATE -DDRIVER_PRIVATE -DAPPLE -DNeXT \
  -nostdinc \
  -isysroot /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk \
  -I/Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers \
  -I/Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/PrivateHeaders
```

| Flag | Why It Is Mandatory on PPC32 XNU |
| :--- | :--- |
| `-arch ppc` | Emits `0xFEEDFACE` PPC32 big-endian Mach-O (`CPU_TYPE_POWERPC`). |
| `-fapple-kext` | Emits Apple IOKit `OSMetaClass` vtable layout, `kmod_info` compatibility, and static ctor/dtor stubs (`_GLOBAL__I_`/`_GLOBAL__D_`) recognized by `kxld`. |
| `-mkernel` | Targets kernel-mode code generation (no userland TLS/PIC assumptions). |
| `-msoft-float` | **Critical:** prevents FPU/AltiVec register usage inside kernel context where FP state is not saved across traps/interrupts. |
| `-mlong-branch` | Avoids 24-bit relative branch (`±32 MB`) relocation overflows when `kxld` links a kext far from `mach_kernel` `TEXT` or dependency kexts. |
| `-fno-builtin` | Prevents implicit emission of libc intrinsics not exported by `com.apple.kpi.libkern`. |
| `-fno-exceptions -fno-rtti` | XNU has no C++ exception unwinder or standard RTTI; IOKit uses `OSMetaClass` / `OSDynamicCast`. |
| `-fno-common` | Places uninitialized globals in `__DATA,__bss` instead of tentative common symbols that complicate `kxld` relocation. |

**Link flags (Mach-O `MH_KEXT_BUNDLE` / `MH_OBJECT`):**

```sh
/usr/bin/g++-4.0 -arch ppc -Xlinker -kext -nostdlib -lkmodc++ -lkmod -lcc_kext \
  -o build/OFCProbeKext.kext/Contents/MacOS/OFCProbeKext build/OFCProbeKext.o build/kmod_info.o
```

*(Note: verify exact `-lkmod` / `-lcc_kext` archive paths inside the staged SDK on target; do **not** link against `/usr/lib/libSystem.B.dylib` or userland `libc++`.)*

### 1.2 `OSMetaClass` Vtable & `_RESERVED*` Slot Compatibility

As proven by Dossiers `67_` and `75_` against `captures/ml_ppc_10_8_5_dissection/extracted_bins/mach_kernel`:

- **`IOService`:** `xnu-ml-ppc-kt` (`Darwin 12.5.0`) **consumed** `_RESERVEDIOService0..5` (specifically breaking raw `10.5.8` kexts referencing `__ZN9IOService19_RESERVEDIOService5Ev`), leaving **`58` free reserved slots (`_RESERVEDIOService6..63`)**.
- **`IOUserClient`:** `xnu-ml-ppc-kt` consumed `__ZN12IOUserClient22_RESERVEDIOUserClient1Ev`, leaving **`14` free reserved slots (`_RESERVEDIOUserClient2..15`)**.
- **Consequence for SDK headers:** Never mix `10.5.8` `IOService.h` / `IOUserClient.h` declarations blindly with `10.8.5-OFC1` headers; `IOKit` class headers in the SDK **must** match the exact virtual-slot count of `xnu-ml-ppc-kt` (`58` `IOService` reserved slots starting at `6`, `14` `IOUserClient` reserved slots starting at `2`).

---

## 2. KPI Inventory on `10.8.5-OFC1` & `kxld` Runtime Resolution

### 2.1 `System.kext/PlugIns/` KPI Table (Empirically Verified Locally)

Read directly from `captures/ml_ppc_10_8_5_dissection/extracted_bins/System/Library/Extensions/System.kext/PlugIns/*/Info.plist`:

| PlugIn Bundle | `CFBundleIdentifier` | `CFBundleVersion` | `OSBundleCompatibleVersion` | Role |
| :--- | :--- | :---: | :---: | :--- |
| `System.kext` | `com.apple.kernel` | `12.5.0` | `12.5.0` | Umbrella kernel bundle |
| `BSDKernel.kext` | `com.apple.kpi.bsd` | `12.5.0` | `8.0.0b1` | BSD syscalls, VFS, sockets, `kauth` |
| `IOKit.kext` | `com.apple.kpi.iokit` | `12.5.0` | `7.0` | `IOService`, `OSObject`, `IOLock`, `IORegistryEntry` |
| `Libkern.kext` | `com.apple.kpi.libkern` | `12.5.0` | `8.0.0d0` | `OSMetaClass`, collections, `OSKext`, strings |
| `Mach.kext` | `com.apple.kpi.mach` | `12.5.0` | `8.0.0d0` | Mach tasks, threads, IPC, VM, `clock_get_uptime` |
| `MACFramework.kext` | `com.apple.kpi.dsep` | `12.5.0` | `8.0.0b1` | Mandatory Access Control / security policy KPI |
| `Private.kext` | `com.apple.kpi.private` | `12.5.0` | `8.0.0b1` | Apple-private internal KPIs (avoid in public kexts) |
| `Unsupported.kext` | `com.apple.kpi.unsupported` | `12.5.0` | `8.0.0b1` | Unsupported/legacy KPIs (avoid unless required) |
| `BSDKernel6.0.kext` | `com.apple.kernel.bsd` | `7.9.9` | `1.1` | Legacy Panther/Tiger BSD compat shim |
| `IOKit6.0.kext` | `com.apple.kernel.iokit` | `7.9.9` | `1.0.0b1` | Legacy IOKit compat shim |
| `Libkern6.0.kext` | `com.apple.kernel.libkern` | `7.9.9` | `1.0.0b1` | Legacy Libkern compat shim |
| `Mach6.0.kext` | `com.apple.kernel.mach` | `7.9.9` | `1.0.0b1` | Legacy Mach compat shim |
| `System6.0.kext` | `com.apple.kernel.6.0` | `7.9.9` | `7.9.9` | Legacy umbrella compat shim |
| `AppleNMI.kext` | `com.apple.driver.AppleNMI` | `12.5.0` | `—` | NMI helper plugin |
| `ApplePlatformFamily.kext` | `com.apple.iokit.ApplePlatformFamily` | `12.5.0` | `1.0` | Platform family exports |
| `IONVRAMFamily.kext` | `com.apple.iokit.IONVRAMFamily` | `12.5.0` | `1.1` | NVRAM family exports |
| `IOSystemManagement.kext` | `com.apple.iokit.IOSystemManagementFamily` | `12.5.0` | `1.0.0b1` | System management family exports |

### 2.2 How `kxld` Resolves Symbols & Unload Flags

Verified in `captures/ml_ppc_10_8_5_dissection/extracted_bins/mach_kernel` (`LC_SYMTAB`, `nsyms = 76,288`):

- **`_kxld_link_file @ 0x003fb78c`:** Performs runtime relocation, vtable patching (including `_RESERVED*` slot binding), and dependency symbol resolution against `System.kext` KPIs plus declared `OSBundleLibraries` parent kexts (e.g., `IOPCIFamily`, `IONetworkingFamily`, `IOATAFamily`, `IOGraphicsFamily`).
- **`__ZL18sAutounloadEnabled @ 0x00554bfc`** and **`__ZL14sUnloadEnabled @ 0x00554ca8`:** Present in `mach_kernel`. When either flag is `0` on `10.8.5-OFC1`, `kextunload` will refuse to unload loaded kexts (preventing runtime reload iteration without a reboot).
- **Local vs. Live Verification Boundary:**
  - *Empirically verified locally:* All `System.kext/PlugIns/` KPI versions/compat versions above, `_kxld_link_file`, `sAutounloadEnabled`, `sUnloadEnabled` symbols, and `IOService`/`IOUserClient` `_RESERVED*` headroom.
  - *Verify live on `192.168.10.200` once devtools are staged:* Exact runtime values of `sAutounloadEnabled`/`sUnloadEnabled` (`sysctl` or KDP read), `kextlibs` output for a sample `OFCProbeKext`, and exact `g++-4.0` build path + `-lkmod`/`-lcc_kext` archive locations inside `/Developer_PPC/`.

---

## 3. Step-by-Step Recipe: `/Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk`

Build an **isolated** kernel SDK tree so native G5 Quad builds over SSH never modify `/usr/lib` or `/System/Library/Frameworks`:

```sh
# 1. Create isolated SDK root (separate from OS /usr/lib)
sudo mkdir -p /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/{Headers,PrivateHeaders}
sudo mkdir -p /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/usr/lib

# 2. Seed base PPC kernel headers & static kmod glue from MacOSX10.5.sdk
#    (Xcode 3.1.x legal local media — do NOT redistribute Apple files)
cp -R /Developer/SDKs/MacOSX10.5.sdk/System/Library/Frameworks/Kernel.framework/Headers/* \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/
cp /Developer/SDKs/MacOSX10.5.sdk/usr/lib/libkmod*.a \
   /Developer/SDKs/MacOSX10.5.sdk/usr/lib/libcc_kext.a \
   /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/usr/lib/ 2>/dev/null || true

# 3. Overlay Darwin 12 (xnu-2050.24.15) APSL-2.0 IOKit / bsd / libkern headers
#    so virtual table declarations match xnu-ml-ppc-kt (Darwin 12.5.0)
cp -R /path/to/xnu-2050.24.15/iokit/IOKit/* \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/IOKit/
cp -R /path/to/xnu-2050.24.15/bsd/sys/* \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/sys/
cp -R /path/to/xnu-2050.24.15/libkern/libkern/* \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/libkern/

# 4. Re-apply PowerPC architecture headers from osfmk/ppc & bsd/ppc
#    (xnu-2050.24.15 dropped ppc; keep 10.5/Darwin-9 ppc machine headers)
cp -R /Developer/SDKs/MacOSX10.5.sdk/System/Library/Frameworks/Kernel.framework/Headers/ppc \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/
cp -R /Developer/SDKs/MacOSX10.5.sdk/System/Library/Frameworks/Kernel.framework/Headers/mach/ppc \
      /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/mach/

# 5. Sanity-check _RESERVEDIOService6 presence before compiling any kext
grep -n "_RESERVEDIOService5\|_RESERVEDIOService6" \
  /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk/System/Library/Frameworks/Kernel.framework/Headers/IOKit/IOService.h
```

**Important safety rules:**
- Keep `IOService.h` / `IOUserClient.h` aligned so the first remaining reserved slots are **`_RESERVEDIOService6`** and **`_RESERVEDIOUserClient2`**.
- Never copy `xnu-2050.24.15` headers into `/System/Library/Frameworks/Kernel.framework/` directly; keep everything under `/Developer_PPC/SDKs/`.

---

## 4. Minimal Skeleton Kext (`OFCProbeKext.kext`), Validation & Roadmap

### 4.1 Minimal `OFCProbeKext.cpp` (`IOService` Subclass)

```cpp
#include <IOKit/IOLib.h>
#include <IOKit/IOService.h>
#include <IOKit/pci/IOPCIDevice.h>

class OFCProbeKext : public IOService {
    OSDeclareDefaultStructors(OFCProbeKext)
public:
    virtual bool start(IOService *provider);
    virtual void stop(IOService *provider);
private:
    static UInt32 readPVR(void) {
        UInt32 pvr = 0;
        __asm__ volatile ("mfpvr %0" : "=r" (pvr));
        return pvr;
    }
};

OSDefineMetaClassAndStructors(OFCProbeKext, IOService)

bool OFCProbeKext::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    UInt32 pvr = readPVR();
    IOLog("OFCProbeKext: PVR=0x%08x (PPC970MP=0x0044xxxx)\n", (unsigned)pvr);

    if (IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider)) {
        UInt32 bar0 = pci->configRead32(kIOPCIConfigBaseAddress0);
        IOLog("OFCProbeKext: PCIe BAR0=0x%08x\n", (unsigned)bar0);
    }
    registerService();
    return true;
}

void OFCProbeKext::stop(IOService *provider) {
    IOLog("OFCProbeKext: stop()\n");
    IOService::stop(provider);
}
```

### 4.2 Minimal `Makefile`

```makefile
SDK      := /Developer_PPC/SDKs/MacOSX10.8.5-OFC1-Kext.sdk
CXX      := /usr/bin/g++-4.0
CXXFLAGS := -arch ppc -O2 -Wall -fapple-kext -mkernel -msoft-float -mlong-branch \
            -fno-builtin -fno-exceptions -fno-rtti -fno-common -nostdinc \
            -DKERNEL -DKERNEL_PRIVATE -DDRIVER_PRIVATE -DAPPLE -DNeXT \
            -isysroot $(SDK) \
            -I$(SDK)/System/Library/Frameworks/Kernel.framework/Headers \
            -I$(SDK)/System/Library/Frameworks/Kernel.framework/PrivateHeaders
BUNDLE   := build/OFCProbeKext.kext
BIN      := $(BUNDLE)/Contents/MacOS/OFCProbeKext

all: $(BIN)
$(BIN): OFCProbeKext.cpp Info.plist
	mkdir -p $(BUNDLE)/Contents/MacOS
	$(CXX) $(CXXFLAGS) -c OFCProbeKext.cpp -o build/OFCProbeKext.o
	$(CXX) -arch ppc -Xlinker -kext -nostdlib -L$(SDK)/usr/lib -lkmodc++ -lkmod -lcc_kext \
	       -o $(BIN) build/OFCProbeKext.o
	cp Info.plist $(BUNDLE)/Contents/Info.plist
```

### 4.3 Pre-Load Validation & KDP Symbolication Workflow

```sh
# 1. Verify permissions (root:wheel, 0755/0644) and print exact OSBundleLibraries KPIs
sudo chown -R root:wheel build/OFCProbeKext.kext
kextlibs -xml build/OFCProbeKext.kext

# 2. Dry-run link & dependency check against live running mach_kernel (zero load risk)
sudo kextutil -n -t -print-diagnostics build/OFCProbeKext.kext

# 3. Load for live test (note: rebuild Extensions.mkext only after proven stable!)
sudo kextutil -v build/OFCProbeKext.kext
```

**KDP crash debugging & symbolication** (via [`live_session/ofc_kdp_debugger.py`](../../debug-suite/host/ofc_kdp_debugger.py), booted with `debug=0x14e`):

```sh
python3 live_session/ofc_kdp_debugger.py --regs --host 192.168.10.200
python3 live_session/ofc_kdp_debugger.py --backtrace --host 192.168.10.200
python3 live_session/ofc_kdp_debugger.py --gdb-bridge 127.0.0.1:41140 --host 192.168.10.200
```

### 4.4 High-Value OFC Kext Roadmap

| Priority | Target Kext | KPI Dependencies | Payoff |
| :---: | :--- | :--- | :--- |
| **1** | **`OFCProbeKext.kext`** | `kpi.iokit`, `kpi.libkern`, `IOPCIFamily` | Validates SDK ABI, `PVR`/SCOM/PCIe BAR reads, KDP loop |
| **2** | **`IOAudioEngine` default-device shim** | `kpi.iokit`, `IOAudioFamily` | Reliable default output device selection & routing on `10.8.5-OFC1` |
| **3** | **`NVMe` storage kext (`OFCNVMe.kext`)** | `kpi.iokit`, `IOPCIFamily`, `IOStorageFamily` | Native PCIe NVMe boot/data drives beyond AHCI/SATA |
| **4** | **`IOFramebuffer` modern GPU driver** | `kpi.iokit`, `IOGraphicsFamily`, `IOPCIFamily` | Post-NV40/G70 modern PCIe GPU bring-up on G5 Quad |
| **5** | **`CHUD` / `PPC970MP` PMC profiler kext** | `kpi.iokit`, `kpi.mach`, `kpi.private` | Hardware performance counters (`MMCR0`/`PMC1..8`) for tuning |

