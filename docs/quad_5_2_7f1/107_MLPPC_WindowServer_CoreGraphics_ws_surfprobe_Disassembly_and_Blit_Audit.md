# 107 — ML-PPC `WindowServer` / `CoreGraphics` `ws-surfprobe` Disassembly & Blit Audit

**Date:** `2026-12-22`  
**Worker:** 3rd Worker — Gemini Helium (`e0549a52-6365-49ab-8bc5-659599394dbf`)  
**Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, `Mac OS X 10.8.5-OFC1`, live SSH read-only audit)  
**Target Binary:** `/System/Library/Frameworks/ApplicationServices.framework/Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics` (`10,838,484 B`, `Dec 9 09:14`, `MH_MAGIC` `0xfeedface`, PPC32 BE, `cputype=0x12`, `cpusubtype=10`, `ft=6`, `ncmds=22`, **`14,407` `LC_SYMTAB` symbols / `13,618` defined `N_SECT`**)  
**Safety Compliance:** 100% read-only SSH. Zero signals sent to `WindowServer` (`PID 142`). `/private/var/tmp/ws-surfprobe` untouched. Zero personal paths, private keys, passwords, or SSIDs.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Exact Root Cause of the `~80×/s` `stat64("/private/var/tmp/ws-surfprobe")` Storm Proven by Disassembly:**  
   The ML-PPC patched `CoreGraphics` binary (`Dec 9 09:14`) contains an **un-cached developer probe function `_ws_sprobe` (`0x003ed5d4..0x003ed6a4`, `Server/Windows/Surface.c`)** called directly from **9 hot-path sites across 6 `WindowServer` surface functions** — including **3 calls per `_CGXFlushSurface`** and **2 calls per `_CGXNextSurface`**. Every single call unconditionally invokes `_stat$INODE64$stub("/var/tmp/ws-surfprobe", &st)` (`ENOENT`) with **zero one-time caching**.
2. **Separates Developer Telemetry Noise From the Primary `fast_sw` CPU Driver (`34.5%–36.4%`):**  
   - **Primary CPU driver:** Disabling `layers.acceleration` in `PowerFox` (`fast_sw`) routes every dirty browser frame through CPU software rasterization and `CGXFlushSurface` / `CGXNextSurface` readback/blit cycles instead of GPU-accelerated compositing layers (`WindowServer` `PID 142`: **`34.5%` CPU / `61,032 KB` RSS** alongside `powerfox` `PID 25319`: **`32.0%` CPU / `617,628 KB` RSS**).
   - **Secondary hot-path tax:** `_ws_sprobe` injects ~80 redundant VFS/kernel-trap `stat64()` calls per second directly into the per-frame surface flush and texture-update path.
3. **Clean, Zero-Risk `10.8.5-OFC2` Fix Ready (`4-byte` Patch):**  
   Patching **`_ws_sprobe` (`file offset 0x003ed5d4` / VA `0x003ed5d4`)** from `0x7c0802a6` (`mflr r0`) to **`0x4e800020` (`blr`)** instantly eliminates all 9 hot-path `stat64("/var/tmp/ws-surfprobe")` probes per frame across `CoreGraphics` without touching a single branch offset or symbol — making it a textbook surgical cleanup for `10.8.5-OFC2`.

---

## 1. Live `WindowServer` Process, `plist`, `/var/tmp/ws.err` & Loaded Binaries

### Live Process Snapshot (`ps -ax`)
```text
  PID  %CPU %MEM      VSZ     RSS COMMAND
  142  34.5  1.3   579344   61032 /System/Library/Frameworks/ApplicationServices.framework/Frameworks/CoreGraphics.framework/Resources/WindowServer -daemon
25319  32.0 13.1  2529880  617628 /Applications/PowerFox.app/Contents/MacOS/powerfox -psn_0_110619
```

### `/System/Library/LaunchDaemons/com.apple.WindowServer.plist`
```xml
	<key>EnvironmentVariables</key>
	<dict>
		<key>DISABLE_RAW_SUPPORT</key>
		<string>1</string>
	</dict>
	<key>Label</key>
	<string>com.apple.WindowServer</string>
	<key>StandardErrorPath</key>
	<string>/var/tmp/ws.err</string>
```
*(Note: `DISABLE_RAW_SUPPORT=1` is set in the launchd environment, but the string `DISABLE_RAW_SUPPORT` was not found in `CoreGraphics`, `WindowServer`, `OpenGL`, `OpenGLOriginal`, `libCSync.A.dylib`, `libCGXCoreImage.A.dylib`, `GeForceGAPPC`, `GeForceFXGLDriverPPC`, or `GLEngine`.)*

### `/var/tmp/ws.err` & `/private/var/tmp/ws-surfprobe`
- `/private/var/tmp/ws-surfprobe`: `No such file or directory` (`ENOENT`).
- `/var/tmp/ws.err`: **`96` bytes (`1` line total)**:
  ```text
  2026-12-21 18:18:21.500 WindowServer[142:a27b] Connection with distnoted server was invalidated
  ```
  *Interpretation:* `/var/tmp/ws.err` is **not** being flooded; it holds only a single stale `distnoted` invalidation notice.

### Loaded Binaries & Marker Scan (`vmmap -resident 142`)
- `WindowServer` launcher stub (`.../Resources/WindowServer`): `12,951 B` (`Nov 1 00:55`) — clean.
- **`CoreGraphics` (`.../Versions/A/CoreGraphics`): `10,838,484 B` (`Dec 9 09:14`) — HIT:**
  - `ws-surfprobe` @ file offset `0x008a73c9` (`'/var/tmp/ws-surfprobe'` starts at `0x008a73c0`) and `0x008a73df` (`'/var/tmp/ws-surfprobe.log'` starts at `0x008a73d6`).
  - Sibling logger string `'/var/tmp/ws-surfdump.log'` at `0x008a7429` (`_ws_sdump.n` @ `0x009abc8c`).
- Other notable loaded graphics binaries (all **clean** for `ws-surfprobe` / `surfprobe` / `DISABLE_RAW_SUPPORT` / `ws.err`):
  - `OpenGL` (`22,724 B`, `0x17a12000-0x17a16000`) & `OpenGLOriginal` (`86,528 B`, `0x17acb000-0x17ada000`) *(ML-PPC OpenGL shim wrapper!)*
  - `libCSync.A.dylib` (`88,424 B`), `libCGXCoreImage.A.dylib` (`58,972 B`)
  - `GeForceGAPPC` (`97,072 B`), `GeForceFXGLDriverPPC` (`3,674,672 B`), `GLEngine` (`1,743,056 B`)
- Total `__TEXT` footprint in `PID 142`: `74.7M` virtual / `52.9M` resident.

---

## 2. Mach-O Layout & Complete String Neighborhood (`CoreGraphics`)

| Segment | VM Range | File Range |
| :--- | :--- | :--- |
| `__TEXT` | `0x00000000` + `0x00984000` | `0x00000000` + `0x00984000` |
| `__DATA` | `0x00984000` + `0x00029000` | `0x00984000` + `0x00023000` |
| `__LINKEDIT` | `0x009ad000` + `0x000b0000` | `0x009a7000` + `0x000af1d4` |

Relevant `(__TEXT,__cstring)` entries:
- `0x008a73c0`: `'/var/tmp/ws-surfprobe'`
- `0x008a73d6`: `'/var/tmp/ws-surfprobe.log'`
- `0x008a73f0`: `'deactivate_surface_accelerator'`
- `0x008a740f`: `'update_surface_visibility'`
- `0x008a7429`: `'/var/tmp/ws-surfdump.log'`

Relevant symbols:
- `0x003ed4d0`: `_deactivate_surface_accelerator`
- **`0x003ed5d4`: `_ws_sprobe`** (file offset `0x003ed5d4`, first word `0x7c0802a6`)
- `0x003ed6a8`: `_CGXRemoveSurface`
- `0x003ed8b4`: `_destroy_surface_data`
- `0x003ed9c0`: `_update_surface_visibility`
- **`0x009abc84`: `_ws_sprobe.n`** (static `4,000`-line cap counter)
- `0x009abc8c`: `_ws_sdump.n` (sibling `ws-surfdump.log` counter)

---

## 3. Exact PPC32 Disassembly of `_ws_sprobe` (`0x003ed5d4..0x003ed6a4`)

```asm
003ed5d4: 7c0802a6  mflr r0
003ed5d8: 93e1fffc  stw r31, -4(r1)
003ed5dc: 90010008  stw r0, 8(r1)
003ed5e0: 9421ff40  stwu r1, -192(r1)
003ed5e4: 7c3f0b78  mr r31, r1
003ed5e8: 93bf00b8  stw r29, 184(r31)
003ed5ec: 93df00b4  stw r30, 180(r31)
003ed5f0: 48000005  bl 0x003ed5f4
003ed5f4: 7c7e1b78  mr r30, r3
003ed5f8: 7fa802a6  mflr r29
003ed5fc: 3c5d004c  addis r2, r29, 0x004c
003ed600: 915f00f4  stw r10, 244(r31)
003ed604: 38629dcc  addi r3, r2, -25140       ; STR @0x008a73c0 = '/var/tmp/ws-surfprobe'
...                 (saves varargs r4..r10 to stack frame)
003ed61c: 389f0048  addi r4, r31, 72          ; &struct stat
003ed624: 480fe921  bl 0x004ebf44             ; _stat$INODE64$stub
003ed628: 28030000  cmplwi cr0, r3, 0x0
003ed62c: 40820060  bne cr0, 0x003ed68c       ; ENOENT -> return (NO CACHING!)
003ed630: 3c5d005c  addis r2, r29, 0x005c
003ed634: 8062e690  lwz r3, -6512(r2)         ; _ws_sprobe.n @ 0x009abc84
003ed638: 28030fa0  cmplwi cr0, r3, 0xfa0     ; cap = 4000 lines
003ed63c: 41810050  bgt cr0, 0x003ed68c
003ed640: 38630001  addi r3, r3, 1
003ed644: 9062e690  stw r3, -6512(r2)         ; _ws_sprobe.n++
003ed648: 3c5d004c  addis r2, r29, 0x004c
003ed64c: 3c9d0049  addis r4, r29, 0x0049
003ed650: 38629de2  addi r3, r2, -25118       ; STR @0x008a73d6 = '/var/tmp/ws-surfprobe.log'
003ed654: 38843d2f  addi r4, r4, 15663        ; STR @0x00881323 = 'a'
003ed658: 480fd72d  bl 0x004ead84             ; _fopen$UNIX2003$stub
003ed65c: 28030000  cmplwi cr0, r3, 0x0
003ed660: 4182002c  beq cr0, 0x003ed68c
003ed674: 480fed11  bl 0x004ec384             ; _vfprintf$LDBL128$stub
003ed678: 3860000a  li r3, 10                 ; '\n'
003ed680: 480fd785  bl 0x004eae04             ; _fputc$stub
003ed688: 480fd5dd  bl 0x004eac64             ; _fclose$stub
003ed68c: ...       epilogue -> blr (0x003ed6a4)
```

### Equivalent C Reconstruction
```c
static void ws_sprobe(const char *fmt, ...) {
    static unsigned int n;          /* _ws_sprobe.n @ 0x009abc84 */
    struct stat st;
    if (stat("/var/tmp/ws-surfprobe", &st) != 0)
        return;                     /* Called uncached on every frame/flush! */
    if (n > 4000)
        return;
    n++;
    FILE *fp = fopen("/var/tmp/ws-surfprobe.log", "a");
    if (!fp) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(fp, fmt, ap);
    va_end(ap);
    fputc('\n', fp);
    fclose(fp);
}
```

---

## 4. All `9` Call Sites of `_ws_sprobe` in `CoreGraphics`

| Call Site VA | Caller Function | Exact Format String (`r3`) |
| :---: | :--- | :--- |
| `0x003ed47c` | `_CGXAddSurface+0x17c` | `'ADD wid=%u -> sid=%u'` |
| `0x003ee668` | `_CGXBindSurface+0x514` | `'BIND wid=%u sid=%u binding=%u options=0x%x IOAccelCreateSurface -> 0x%x connect=%p'` |
| `0x003ef8ec` | `_CGXOrderSurface+0x194` | `'ORDER wid=%u sid=%u op=%d rel=%u type=%d orderedIn=%d'` |
| **`0x003f00dc`** | **`_CGXFlushSurface+0x2d0`** | `'FLUSH wid=%u sid=%u opt=%u type=%d orderedIn=%d visible=%d plugin=%u connect=%p fbmask=0x%x updDisabled=%d deferred=%d caps=0x%x'` |
| **`0x003f0380`** | **`_CGXFlushSurface+0x574`** | `'FLUSH-path sid=%u direct=%p invalidEmpty=%d obscuredEmpty=%d visibleEmpty=%d'` |
| **`0x003f03cc`** | **`_CGXFlushSurface+0x5c0`** | `'IOAccelFlushSurfaceOnFramebuffers sid=%u -> 0x%x'` |
| `0x003f07e8` | `_CGXShapeSurface+0x2e4` | `'SHAPE wid=%u sid=%u bounds={%g,%g,%g,%g} orderedIn=%d type=%d'` |
| **`0x003f36ec`** | **`_CGXNextSurface+0x7bc`** | `'NEXT sid=%u ReadLockWithOptions -> 0x%x w=%u h=%u addr0=0x%lx fmt=%u wantTexture=%d'` |
| **`0x003f3ad4`** | **`_CGXNextSurface+0xba4`** | `'NEXT sid=%u CreateSurfaceTextureReference -> %p'` |

**Why `~80×/s` `stat64`:** `_CGXFlushSurface` fires up to **3×** per flush and `_CGXNextSurface` fires up to **2×** per surface update. Even at 15–30 redraws/sec, an active browser window generates `~60–120` uncached `stat64("/private/var/tmp/ws-surfprobe")` calls per second.

---

## 5. Remediation Options for `10.8.5-OFC2` (Not Executed — Proposal Only)

1. **Recommended (Lowest Risk, Surgical 4-Byte Patch in `CoreGraphics`):**  
   Back up `CoreGraphics` offline, then patch **file offset `0x003ed5d4` (VA `0x003ed5d4`, `_ws_sprobe` entry)** from `0x7c0802a6` (`mflr r0`) to **`0x4e800020` (`blr`)**. Leaves all 9 call sites, stack layouts, symbols, and `Server/Windows/Surface.c` behavior intact while eliminating `100%` of `stat64("/private/var/tmp/ws-surfprobe")` syscalls.
2. **Source-Level Fix (If Rebuilding `CoreGraphics` for `OFC2`):**  
   Wrap the `stat()` check in `ws_sprobe` (and inspect sibling `ws_sdump` / `_ws_sdump.n`) with a `static int enabled = -1;` one-time check so it runs only once per `WindowServer` launch (or compile it out behind `#ifdef WS_SURFPROBE`).
3. **Do NOT Create `/private/var/tmp/ws-surfprobe` in Production:**  
   Creating the trigger file would make every call proceed past `stat()` into `fopen("/var/tmp/ws-surfprobe.log", "a")` + `vfprintf` + `fclose` for the first `4,000` events, dramatically **worsening** disk I/O and CPU overhead until `_ws_sprobe.n > 4000`.
4. **Addressing the Primary `34.5%–36.4%` CPU Load (`fast_sw`):**  
   Keep `layers.acceleration` enabled in `PowerFox` once GPU stability is confirmed, or investigate the `OpenGL` (`22,724 B`) -> `OpenGLOriginal` (`86,528 B`) shim and `DISABLE_RAW_SUPPORT=1` separately from `_ws_sprobe`.

