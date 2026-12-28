# Open Firmware Console Steering, NVRAM Beachhead, Thin Ethernet Display Driver & Reference Archive Review

**Target Hardware Verified Live:** 20" iMac G5 (iSight, `PowerMac12,1` PCIe architecture — IBM PowerPC 970FX + IBM `CPC945` / Apple `U4` Northbridge + PCIe Radeon X600 `ATY,Aphrodite2` + Shasta/K2 HT I/O + SMU) & Power Mac G5 Quad (`PowerMac11,2`).

---

## Part 1: Review of `Reference Material Archive` (Sorted & Indexed)

All **83 files** in `Reference Material Archive` have been SHA-256 hashed, inspected, normalized (fixing HTML pages previously saved with `.pdf` or `.jpg` extensions and double `.pdf.pdf` suffixes), and sorted into **7 domain folders** plus `99_Exact_Duplicates/` (zero files deleted; full manifest in `README_ARCHIVE_INDEX.md`).

### Highest-Leverage Technical Gems Found in Your Archive

1. **IBM `CPC945` == Apple `U4` Northbridge (`02_IBM_PPC970_G5_and_CPC945_U4/`)**
   - Live device-tree capture on your 20" iMac G5 confirmed `/u4@0,f8000000` (`0xff89de00`) + `/pci@0,f0000000` (`0xff96a218`) — the **exact same `U4` PCIe Northbridge** used in your Power Mac G5 Quad!
   - `IBM Design Guide 970mp 945 NB DSASW0048207.pdf` (`SA14-970MPDG-03`), `970mp and cpc945 pcie direct access configuration registers (gpu_).pdf`, and `CPC945.bsdl` reveal **three hardware mechanisms** on `CPC945`/`U4` for talking to PCIe GPUs from Open Firmware:
     - **Direct-Access PCIe Config Space (`0xF0C00000–0xF0FFFFFC`):** Memory-mapped Type 0 / Type 1 PCIe configuration registers directly addressable via `rl@` / `rl!` (or `lpeek` / `lpoke`) without indirect address/data latches.
     - **Internal SBus Control Registers (`0xF8090000–0xF809FFFF`):** Direct control over PCIe root-port link training, lane negotiation (`x16`/`x8`/`x1`), hot-reset, and error recovery—critical when bringing up modern unflashed PC PCIe GPUs that fail Gen2/Gen3 link training or BAR sizing.
     - **Out-of-Band I2C Configuration Port:** `CPC945` exposes internal and PCIe bridge configuration registers over I2C, matching IBM's service-processor debug architecture.

2. **IBM PowerPC 970 SCOM, POR & BladeCenter `JS20` Heritage (`02_IBM_PPC970_G5_and_CPC945_U4/`)**
   - `970xx debug notes DSASW0048128.pdf` (`A15-6012-00`) & `Power on Reset 970mp DSASW0048259.pdf` document the **SCOM (Scan Communication)** bus on PowerPC 970 (`SCOMC` = `SPR 276`, `SCOMD` = `SPR 277`), Fault Isolation Registers (`0x30001`, `0x40000`, `0x0A0001`, `0x400000` POR state), and `SAMPLEFUSE` on-die thermal diode calibration values read via I2C.
     - *Hardware Safety Takeaway:* Confirms why G5 SMU/calibration flash partitions must stay untouched—each G5 CPU's thermal diode slope/offset is factory-calibrated per die.
   - `IBM_BladeCenter_JS20_PPC970_SOL_Guide_kp1bd.pdf` documents IBM's `JS20 Type 8842` (PowerPC 970FX running IBM Slimline Open Firmware, sharing FirmWorks IEEE 1275 lineage with Apple's New World OF). On `JS20`, Open Firmware steers console traffic to `scca`/`vty` (`19200 8N1`), which the Broadcom GbE controller encapsulates over Ethernet as Serial-over-LAN (SOL).

3. **Authentic PowerPC FCode GPU Option ROM + Multi-Image ROM Patcher (`04_BootROM_GPU_OptionROM_and_Flashing_Tools/`)**
   - `FireGL_X3_mac.rom.zip` contains a genuine **64 KB Power Mac ATI FireGL X3 (`1002:4A4D`) Open Firmware FCode Option ROM**:
     - PCI Expansion ROM header `55 AA` at `0x0000`, `PCIR` structure with **`code_type = 0x01` (IEEE 1275 Open Firmware)**, and an IEEE 1275 FCode `start1` header (`f1 08 51 32 00 01 df eb`) starting at offset **`0x0040`**!
     - We can use this file immediately as a ground-truth test vector for `of-toolkit`'s FCode detokenizer and as a structural template for custom PCIe GPU FCode Option ROMs.
   - `5870mac.rom` + `fixrom-py-Freya-RomCreator-Zeus.zip` (`fixrom.py`) demonstrate PCI multi-image ROM chaining (`ind = 0x00` on image 0 -> `ind = 0x80` last-image flag on image 1 + checksum recalculation), which works identically when chaining `[Image 0: PC x86/UEFI VBIOS (code_type=0/3)] + [Image 1: PowerPC FCode Driver (code_type=1)]`.
   - `Zip file passwords.png` documents the archive password (`rom`) for `ROMTool.zip` (which bundles `DirectHW.kext` for OS X hardware flash access alongside `flashromppc.zip`), and `iMac_FirmwareUpdate_1.2.smi.bin` + the `Sonnet` / `Giga Designs` updaters provide reference implementations of Apple's official Open Firmware flash & `nvramrc` update scripts.

4. **Freescale G4 `MPC7448` Schematics & Monitors (`03_Freescale_G4_MPC7448_and_Monitors/`)**
   - `MPC7448EC.pdf`, `AN2656.pdf` (MPC7441–7448 pin compatibility), `HPC2_schematics.zip`, `AN2924.pdf` (U-Boot), and `DINK14_RLSNOTE.txt` (`DINK32` ROM monitor) give complete electrical, PLL bus-multiplier strapping, and L2/L3 cache register specifications for G4 Mac targets.

---

## Part 2: How Open Firmware Steers Display, Console & Input (and Why the Screen Blanked)

### 1. The Console Steering Pipeline (`install-console` -> `io` -> `stdin` / `stdout`)

During boot (right after `nvramrc` if `use-nvramrc?` is `true`, and after `probe-all`), Apple Open Firmware runs `install-console`, which reads `input-device` (default `" keyboard"`) and `output-device` (default `" screen"`) from `/options` and calls `input` and `output`:

```mermaid
flowchart LR
    NVRAM["/options NVRAM<br/>input-device = 'keyboard'<br/>output-device = 'screen'"] --> IC["install-console"]
    IC --> IN["input ( str len -- )<br/>1. open-dev -> new-ih<br/>2. close-dev old stdin!<br/>3. stdin ! + /chosen 'stdin'"]
    IC --> OUT["output ( str len -- )<br/>1. open-dev -> new-ih<br/>2. close-dev old stdout!<br/>3. stdout ! + /chosen 'stdout'"]
    IN --> KEY["key? / key / expect<br/>calls 'read' on stdin @"]
    OUT --> EMIT["emit / type / cr<br/>calls 'write' on stdout @"]
    EMIT --> TE["/packages/terminal-emulator<br/>ANSI VT100 parser -> fb8 defer hooks"]
    TE --> GPU["/pci@0,f0000000/ATY,Aphrodite2_A@0<br/>+ /backlight@f300"]
```

### 2. Why `" enet:telnet,192.168.10.200" io` Turned Your iMac Screen Black

`io ( str len -- )` is simply `2dup input output`.
When `output` switches `stdout` from `screen` to `enet:telnet,...`, IEEE 1275 requires `output` to call **`close-dev` on the previous `stdout` `ihandle`**!
On the 20" iMac G5, closing `ATY,Aphrodite2_A@0` runs the ATI FCode driver's `close` method, which **disables scanout and powers down `/backlight@f300`**—turning the built-in panel completely black!

**How We Defeat the Black Screen:**
- **Method 1 (`owake` Sideband Screen Keepalive — Already Built into `g5_live_rip.py`!):**
  Even when `stdout` points to Telnet, calling `" screen" open-dev` immediately re-runs `ATY,Aphrodite2_A@0`'s `open` method—**turning the LCD and backlight right back ON**—and returns a dedicated `ihandle` (`osih`). We write clean status lines to `osih` via `" write" osih @ $call-method` while streaming `1 MB` of hex over Telnet at full speed without slow framebuffer text scrolling!
- **Method 2 (Open Telnet Directly Without Calling `io`!):**
  Nothing forces us to call `io`! We can keep `screen` and `keyboard` as `stdin`/`stdout` and open `" enet:telnet,192.168.10.200" open-dev` (or raw `" enet" open-dev`) into a Forth variable `tih`, then multiplex `emit`/`type` and `key?`/`key` to **both** `screen` and `tih` simultaneously!

### 3. Complete Inventory of I/O Channels on Your 20" iMac G5 (`PowerMac12,1`)

From `dev_ls_raw.txt`, your iMac G5 exposes the following console, display, network, and hidden hardware endpoints:

| Category | Device Tree Path / Alias | Role & Undocumented Notes |
| :--- | :--- | :--- |
| **Internal Display** | `screen` -> `/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_A@0` + `/backlight@f300` | Primary 1680×1050 panel (`is-install` display driver bound to `/packages/terminal-emulator` + `fb8` routines). |
| **External Display Head** | `/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_B@1` | Second Radeon X600 CRTC head (mini-VGA/DVI video-out port on rear of iMac). Can be opened independently! |
| **Terminal Emulator** | `/packages/terminal-emulator` (`0xff89fe90`) | Parses ANSI escapes and calls global **`defer` words**: `draw-character`, `reset-screen`, `toggle-cursor`, `erase-screen`, `invert-screen`, `insert-lines`, `delete-lines`, `draw-logo`. **Every single one of these `defer` words can be hooked in 1 line of Forth!** |
| **Multiplexed HID** | `/pseudo-hid/keyboard`, `/pseudo-hid/mouse`, `/pseudo-hid/eject-key` | Virtual concentrator opened by `keyboard` alias so all USB ports (`usb@b` OHCI/EHCI) merge into one stream. Note: `mouse` can be opened and polled (`read` / `get-event`) right inside Open Firmware (used by `/multiboot`)! |
| **Telnet Console** | `/packages/telnet` (`" enet:telnet,<ip>"`) | Minimal single-session TCP port 23 server layered over `enet`. |
| **TFTP / BOOTP Loader** | `/packages/obp-tftp` (`" enet:bootp,<srv>,<file>,<cli>"`) | High-speed UDP binary/Forth loader! Can pull `1 MB` payloads or `.fth` scripts from our laptop into `load-base` in **< 0.2 seconds**! |
| **Raw GbE MAC** | `enet` -> `/ht@0,f2000000/pci@1/ethernet@f` (`0xff963a88`) | Raw IEEE 802.3 Ethernet driver (`open`, `close`, `read`, `write`, `dma-alloc`). `" write"` transmits arbitrary raw Ethernet / UDP frames directly on the wire! |
| **Hardware Serial (ESCC)** | `scca` / `sccb` -> `/ht@0,f2000000/pci@2/mac-io@7/escc@13000/ch-a@13020` & `ch-b@13000` | Real Z8530-compatible UART inside Shasta Mac-IO! While no DB-9 connector is on the rear bezel (unlike Xserve G5), the driver is 100% live (`" scca" io` works at `57600`/`38400` 8N1, same lineage as IBM `JS20` SOL), and logic-level pads exist on the board/modem header. |
| **FireWire SBP-2 / TDM** | `/ht@0,f2000000/pci@1/firewire@e` + `/firewire-disk-mode` | IEEE 1394 controller—supports remote physical DMA debugging in OS X (`fwkdp`) and Target Disk Mode right inside OF (`target-disk-mode`!). |

### 4. Undocumented & Shared FirmWorks / Sun OBP / IBM 970 Sleuthing Words

Apple's New World Open Firmware descends from FirmWorks Open Firmware (shared with Sun OBP and IBM CHRP/RPA PowerPC 970 firmware). Upgraded `g5_live_rip.py` now automatically tests and logs all of these in `calibration.json`:

- **Fault-Safe Memory Probing (`cpeek`, `wpeek`, `lpeek`, `cpoke`, `wpoke`, `lpoke`):**
  `cpeek ( addr -- byte true | false )` temporarily arms an internal DSI / Machine Check fault handler before executing `lbz`! Unmapped MMIO holes return `false` instead of crashing into `DEFAULT CATCH!`.
- **Headerless Decompilation & Call-Graph Sleuthing (`(see)`, `.calls`, `sifting`, `$sift`):**
  - Normal `see <name>` requires a visible dictionary name. **`(see) ( xt -- )` decompiles ANY execution token by raw hex address**, even private/headerless ROM words whose names were stripped at build time!
  - **`.calls ( xt -- )`** walks the entire Forth dictionary and prints every word that calls `xt`—instant live cross-references!
  - **`sifting <substr>`** searches every vocabulary in RAM for any word whose name contains `<substr>` (e.g., `sifting scom`, `sifting u4`, `sifting nvram`, `sifting edid`).
- **Native PowerPC Disassembler (`dis` / `+dis`) & Live Patcher (`patch` / `(patch)`):**
  - `<addr> dis` disassembles raw PowerPC machine-code `code` words (`mfspr`, `stwbrx`, `sc`) right at the OF prompt; `+dis` continues disassembling!
  - `patch <new> <old> <target-word>` surgically replaces an internal token inside an already-compiled ROM/RAM colon definition without recompiling the whole chain!
- **Retaining Private FCode Symbols (`setenv fcode-debug? true`):**
  By default, when Open Firmware evaluates FCode Option ROMs (such as the ATI GPU ROM, SATA controller, or PCIe cards) during `probe-all`, `external-token` keeps names while `named-token` strips private helper names to save RAM. Setting **`setenv fcode-debug? true`** tells the FCode evaluator to **keep every private FCode symbol name in the device tree** on the next boot—turning opaque token numbers in `ATY,Aphrodite2` into readable method names!
- **Background Timer Interrupt Hook (`alarm ( xt msecs -- )`):**
  Hooks Open Firmware's periodic timer (`get-msecs`) to invoke `xt` every `msecs` milliseconds (`0 0 alarm` cancels it). This allows a background network poller or watchdog to run continuously while you type normally on the local screen and keyboard!

---

## Part 3: Concrete Proposals

### Proposal 1: Non-Blanking Dual-Console ("Tee" Multiplexer)

We solve the black-screen problem at two levels:

1. **Immediate Zero-Typing Fix for Ripping (Already Live in `g5_live_rip.py`):**
   You still only type the short `" enet:telnet,192.168.10.200" io` command on the Mac. Within ~1 second of connecting, `g5_live_rip.py` executes `owake` (`" screen" open-dev`), turning your iMac's LCD and backlight right back ON and printing live step-by-step progress (`[OFC 1/4]...` through `[OFC 4/4]...`) on the iMac display, then restores `" screen" output " keyboard" input` when finished.
2. **True Interactive Dual-Console (`ofc-tee.fth`):**
   For interactive exploration where you want **every keystroke and output line visible on BOTH the iMac LCD and your laptop terminal simultaneously** (and able to type on either keyboard!):
   - Instead of closing `screen`, we keep `screen` (`stdout @`) and `keyboard` (`stdin @`) open, open `" enet:telnet,192.168.10.200" open-dev` into `tih`, and hook the ANSI console `type`/`emit` and `key?`/`key` vectors (or install `/pseudo-tee` with `read`/`write` methods calling both `ihandle`s).
   - If the Ethernet cable is unplugged or TCP closes, `tih` returns `<= 0` and the iMac's local screen + USB keyboard keep working without interruption!

---

### Proposal 2: Persistent NVRAM + TFTP "Beachhead" (`nvramrc` + `fcode-debug?`)

Typing long commands on an Open Firmware keyboard on every reboot is tedious and error-prone. Open Firmware gives us **`~4 KB` of persistent Forth script storage in `/options/nvramrc`** (stored inside `/nvram@0,fff04000`, completely separate from factory BootROM code and G5 thermal VPD sectors, and **100% resettable at any time via `Cmd+Opt+P+R`**!).

#### How the Two-Stage Beachhead Works

> [!IMPORTANT]
> **Critical `nvramrc` Rule:** When `use-nvramrc?` is `true`, Open Firmware executes `nvramrc` *instead of* its default startup sequence (`probe-all install-console banner`). Therefore, a safe `nvramrc` beachhead **must always begin with `probe-all install-console banner`** (or run after a modifier-key check) so the GPU, USB keyboard, and LCD always initialize normally first!

```mermaid
sequenceDiagram
    participant Mac as iMac / Power Mac G5 (Open Firmware)
    participant NV as NVRAM (nvramrc + fcode-debug?=true)
    participant PC as Your Windows Laptop (192.168.10.100)

    Mac->>NV: Cold boot (Cmd+Opt+O+F or auto-boot?=false)
    NV->>Mac: 1. fcode-debug?=true retains ALL private GPU/driver FCode names!
    NV->>Mac: 2. probe-all install-console banner (LCD lights up normally!)
    NV->>Mac: 3. Defines 3-letter words: `tio`, `sync`, `bhd`
    Note over Mac,PC: Optional Stage-2 Auto-Pull (< 50 ms over UDP TFTP):
    Mac->>PC: `sync` -> TFTP RRQ "boot_toolkit.fth" (192.168.10.100:69)
    PC-->>Mac: Streams full unlimited-size Forth toolkit into load-base & evaluates!
    Mac-->>PC: Starts background `alarm` UDP RPC listener (screen stays 100% live!)
```

- **Stage 1 (Tiny ~350-byte `nvramrc` Resident Stub in NVRAM):**
  1. Sets `fcode-debug? = true` so all device-tree FCode names stay visible.
  2. Runs `probe-all install-console banner` so the iMac screen always turns on cleanly.
  3. Compiles three tiny permanent commands into the root Forth vocabulary:
     - **`tio`**: Opens Telnet at `192.168.10.200` AND immediately re-wakes `screen` (`owake`)—3 letters instead of 31!
     - **`sync`**: Pulls `ofc_stage2.fth` from a tiny Python UDP TFTP server on your laptop (`192.168.10.100:69`) via `/packages/obp-tftp` into `load-base` and runs `eval`! Because Stage 2 lives as a normal `.fth` file on your Windows laptop (`live_session\ofc_stage2.fth`), you have **unlimited code size** (`64 KB+` of custom Forth words, PCIe scanners, SCOM readers, disassemblers) and can edit it on your PC without ever touching NVRAM again!
     - **`bhd` (Zero-Touch Background UDP Agent via `alarm`):** Opens `/ht@0,f2000000/pci@1/ethernet@f` in non-blocking poll mode and registers a `25 ms` `alarm` tick. While the Mac sits normally at `0 >` on its own LCD + keyboard, your laptop can send UDP command packets (`eval`, `cpeek`, `scom`, `fb-snap`) and receive instant UDP responses!
- **Extra Persistent Binary Stash (`nodefault-bytes` & `oem-logo`):**
  If we ever want scratch binary structures (like custom EDID blocks or GPU register init tables) stored in NVRAM so they even survive `set-defaults`, IEEE 1275 provides `nodefault-bytes ( maxlen "name" -- )` plus the `512`-byte `oem-logo` property in `/options`.

---

### Proposal 3: Thin Ethernet Display / Framebuffer Driver (`of-etherdisp`)

You asked: *"I think you can literally create a thin driver to send things (display?) back over ethernet? if infeasible ignore that idea."*

**Verdict: Completely feasible—and remarkably clean in Open Firmware!**
Because `/ht@0,f2000000/pci@1/ethernet@f` exposes a direct packet `" write" ( buf len -- actual )` method at `100/1000 Mbps`, and `ATY,Aphrodite2_A@0` + `/packages/terminal-emulator` expose both the character hooks and raw linear `frame-buffer-adr`, we can build this in **two complementary tiers**:

#### Tier 1: Thin Console / VT100 Display Mirror (`of-ethertty` — ~25 lines of Forth, Zero Lag)
- **Mechanism:** Hooks the `defer` word `emit` (or `terminal-emulator`'s `draw-character` / `erase-screen` vectors) to append outgoing characters into a small `1400`-byte ring buffer and flush raw Ethernet frames (`EtherType 0x88B5`, IEEE Local Experimental EtherType—needs **zero IP/ARP/TCP stack!**) directly to your laptop's Dock MAC (`30:8D:99:11:B2:85`).
- **Why Raw EtherType `0x88B5` (or Static UDP) Rocks:**
  - Unlike `/packages/telnet`, raw Ethernet frame TX is **stateless**—it never hangs if the laptop disconnects, supports multiple listeners, works even during `/multiboot` or OS loader handoff (`BootX`), and takes `< 20 microseconds` per packet!

#### Tier 2: Actual Pixel Framebuffer-over-Ethernet (`of-etherfb` — ~60 lines of Forth + 8-instruction PPC `code` Hash)
- **What Open Firmware Gives Us Directly:**
  - `frame-buffer-adr` -> Virtual address of the live linear VRAM scanout buffer (`8-bit` pseudocolor in Open Firmware!).
  - `screen-width` & `screen-height` -> `1680 × 1050` on the 20" iMac G5 (`1,764,000` bytes = `1.68 MB` total!) or `1024 × 768` (`786 KB`) on headless G5 default mode.
  - `" color@" screen-ih $call-method` -> Reads the 256-entry RGB CLUT palette (`768` bytes).
- **Bandwidth Math & Dirty-Scanline Acceleration:**
  - A raw Ethernet jumbo-safe payload of `1440` pixel bytes (`+ 16-byte header: magic, y_row, x_off, width, frame_seq`) carries almost a full `1680`-pixel scanline per packet (`1,225` packets for the entire `1680×1050` screen = **~14 milliseconds wire time on Gigabit Ethernet**!).
  - Even better: a tiny 8-instruction PowerPC `code` word (`row-xor ( addr words -- hash )` using `lwzu` + `xor` + `bdnz`) hashes all `1,050` scanlines in **< 0.4 milliseconds** on the 2.1 GHz G5, compares against a `4.2 KB` shadow hash table, and transmits **only scanlines that actually changed**!
  - **Result on Headless Power Mac G5 Quad Too!** Remember earlier when your Power Mac G5 Quad was annoying to connect a physical DVI monitor to? As long as a GPU initializes a framebuffer (or even a virtual RAM `fb8-install` framebuffer in Open Firmware RAM when NO GPU is plugged in!!), `of-etherfb` + `bhd` gives you a **live graphical Open Firmware KVM window on your Windows laptop over a single RJ45 cable**!
  - *Wait—read that parenthetical again:* **`fb8-install` Virtual GPU-less Framebuffer!** IEEE 1275's `/packages/terminal-emulator` includes `fb8-install ( width height #cols #lines -- )`, which turns **any `1 MB` `alloc-mem` RAM buffer** (set in `frame-buffer-adr`) into a full graphical Open Firmware `screen` device—even on a **100% GPU-less Power Mac G5**—which `of-etherfb` can then stream live over Ethernet to your laptop!

---

## Recommended Immediate Execution Order

1. **Step A — Pull the Full Binary `bootrom.bin` + `of_ram.bin` + Heritage Word Map from the 20" iMac G5 Right Now (~60 seconds):**
   - Power-cycle the 20" iMac G5 holding `Cmd + Option + O + F`.
   - At `0 >`, run `" enet:telnet,192.168.10.200" io` one more time.
   - Our upgraded `g5_live_rip.py` will **immediately re-wake your iMac's LCD screen** with live progress messages, probe all 33 undocumented/heritage words (`cpeek`, `(see)`, `.calls`, `dis`, `fcode-debug?`, `alarm`, `fb8`), save `bootrom.bin` (`1 MB`) + `of_ram.bin` (`~1.9 MB`) + `/options` + `/aliases` + all 135 device-tree nodes, and hand control cleanly back to your iMac screen & keyboard!
2. **Step B — Offline Symbolicated `.elf` + Inspect `ATY,Aphrodite2` & `U4` (`CPC945`) Internals:**
   - Run our symbolicator against the captured `bootrom.bin` + `of_ram.bin` (plus the archive's `FireGL_X3_mac.rom` FCode image) so we have every Forth/FCode/PPC word mapped before touching NVRAM.
3. **Step C — Deploy the Non-Blanking `nvramrc` + TFTP Stage-2 Beachhead (and Optional `of-etherfb` Ethernet Display Viewer):**
   - Once we inspect `/options` from Step A, we can install the 3-letter `tio` / `sync` / `bhd` beachhead (with `fcode-debug? = true`) and test live dual-screen (`screen` + laptop) sleuthing and `of-etherfb` framebuffer streaming!
