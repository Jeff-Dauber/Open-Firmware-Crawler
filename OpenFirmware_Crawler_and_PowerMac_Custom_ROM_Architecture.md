# Open Firmware Crawler & Custom Power Mac (G4/G5) Firmware Engineering Guide

## 1. Executive Vision & Project Objective

The overarching goal of this project is to **extract ("rip"), reverse-engineer, extend, and redeploy custom IEEE 1275 Open Firmware (`BootROM`) and boot-time drivers for legacy Apple PowerPC systems (Power Mac G4 and Power Mac G5)** in order to:

1. **Automate Full Firmware & Device-Tree Extraction:** Dump the complete physical `BootROM` (`0xFFF00000–0xFFFFFFFF`), live Open Firmware RAM dictionary, FCode bytecode packages, NVRAM partitions, and hardware device-tree properties from running G4/G5 hardware.
2. **Enable Unflashed Modern GPUs at Boot & Runtime:** Bring up modern off-the-shelf PC graphics cards (PCI, AGP, and PCIe Radeon / GeForce cards that lack Apple-specific IEEE 1275 FCode Option ROMs on their onboard SPI flash) so they render the native Open Firmware console/boot picker and hand off a valid framebuffer + device-tree properties to the OS.
3. **Add Modern Boot Storage & I/O Drivers:** Inject new Open Firmware packages (such as PCIe M.2 **NVMe** block storage, high-speed USB, or network boot protocols) directly into firmware.
4. **Boot Custom, Community-Maintained Darwin / Mac OS X Builds:** Bridge Open Firmware's Client Interface (`cif`) and device-tree handoff (`BootX` → `XNU`) to boot modernized PowerPC Darwin/OS X kernels and driver stacks compiled from Apple's open-source releases (`xnu`, `BootX`, `AppleMacRISC2PE` / `AppleMacRISC4PE`, `IOGraphics`).

---

## 2. Historical Record: `Open Firmware Crawler` (`v113`–`v143`)

### 2.1 Preserved Artifacts on This Machine
- **Source & Self-Extracting Installers (`v113`–`v143`):** `<HOST_USER_PATH> of OF versions\` (latest build at `Temp\143\install-143.ps1`)
- **Installed Application (`v143`):** `C:\Program Files\Open Firmware Crawler\v143\`
- **Real Hardware Capture Logs:** `<HOST_USER_PATH>` (archived from your October 8–10, 2025 sessions) and `<HOST_USER_PATH>`

### 2.2 Target Hardware & Bootstrap Method Used
Captured session logs (`telnet_simple_dump_20251008_070950.log`) show your Windows workstation (`192.168.10.100`) connecting over Ethernet TCP port `23` to a **Power Mac G5** (`192.168.10.200:23`) booted into Open Firmware (`Cmd+Opt+O+F`) and running Apple's built-in `/packages/telnet` console (`" enet:telnet,192.168.10.200" io`):

```text
0 > dev / ls
ff89afc0: /cpus
ff89b250:   /PowerPC,G5@0
ff89b6f8:     /l2-cache
ff89c740: /chosen
ff89c8c0: /memory@0,0
ff89cac8: /openprom
ff89cc28:   /client-services
ff89de58: /rom@0,ff800000
ff89e018:   /boot-rom@fff00000
ff89e210:   /macos
ff89e2a0: /options
ff89e330: /packages
ff89e708:   /deblocker
ff89f058:   /disk-label
ff8a00c0:   /obp-tftp
ff8abbd8:   /telnet
ff8ac488:   /mac-parts
ff8afab0:   /mac-files
ff8b2c48:   /hfs-plus-files
```

### 2.3 Original `OFCrawler` Multi-Process PowerShell Architecture
Because the original app was built iteratively in browser chat sessions without a local AI agent or Python toolchain, it was designed as a **zero-dependency, single-file PowerShell 5.1 self-extracting suite**:

```mermaid
flowchart LR
    subgraph Installer["install-143.ps1 (Self-Contained Builder)"]
        I1["Embedded Here-Strings"] --> Files["5 .ps1/.psm1 Scripts"]
        I2["Generate-ChiptuneWav"] --> Wav["chiptune.wav (16-bit Stereo Synth)"]
    end

    subgraph Runtime["Runtime Processes (Windows PowerShell 5.1)"]
        GUI["OF_Main_Controller_v143.ps1\n(WinForms UI + 500ms Timer)"]
        IPC[("Shared_API_v143.psm1\nJSON Queue Files + Mutex")]
        TM["OF_Telnet_Manager\n(Start-Job: TCP :23 Socket)"]
        CM["OF_Crawler_Manager\n(Start-Job: Tree & Forth Walker)"]
        LM["OF_Log_Manager\n(Start-Job: Master Run Log)"]

        GUI <--> IPC
        CM <--> IPC
        TM <--> IPC
        LM <--> IPC
    end

    TM <-->|"TCP 192.168.10.200:23\n('0 > ' & 'More [...] ?')"| G5["Power Mac G5\nOpen Firmware (/packages/telnet)"]
```

- **`install-XXX.ps1`:** Elevated itself via UAC, wrote all 5 scripts into `C:\Program Files\Open Firmware Crawler\vXXX`, synthesized a 32-second 140-BPM stereo chiptune/dubstep `.wav` file from pure math (`Generate-ChiptuneWav`), and created a Desktop shortcut.
- **`OF_Main_Controller_vXXX.ps1`:** WinForms UI supporting Light/Dark/Auto themes, live circular status LEDs for the three background jobs, speed slider (`0–10` scaling TCP read/paging delays), Deep Inspect checkboxes (`Use 'see'`, `Use 'dump'`), Device Info panel (`Model`, `Serial`, `Version`, `CPU`, `RAM`), filterable RichTextBox console, manual Forth command input, and one-click `.zip` archiving.
- **`Shared_API_vXXX.psm1` (`ApiManager`):** File-backed JSON IPC queues (`api_cmd_queue.json`, `api_resp_queue.json`, `api_log_queue.json`, `api_telnet_queue.txt`, `api_status.json`, `api_progress.json`).
- **`OF_Telnet_Manager_vXXX.ps1`:** Raw `System.Net.Sockets.TcpClient` stream reader that watched for Open Firmware's `0 > ` prompt and automatically answered `More [<space>,<cr>,q,a] ?` pagination prompts with `a\r`.
- **`OF_Crawler_Manager_vXXX.ps1`:** Walked device-tree paths, ran `dev "<path>" .properties` (`properties.txt`) and `dev "<path>" words` (`words.txt`), optionally ran Forth decompilation (`' <word> ' see`) and memory dumps (`' <word> ' dump`) into per-word `.md` files, and generated `_Device_Tree_Map.md` and `_Word_Index.md`.

### 2.4 Development History & Post-Mortem of the 3 Bugs Blocking `v128`–`v143`
- **`Pre-v120` → `v125`:** Transitioned from loose scripts and fragile Base64 payloads to here-string single-file installers.
- **`v126` → `v131`:** Fixed `Stop-Job` crashes, replaced `Console.Beep` with mathematical `.wav` synthesis, and added Dark Mode.
- **`v132` → `v141`:** Battled PowerShell 5.1 `Start-Job` parser quirks (`Export-ModuleMember -Class` missing in PS 5.1, `[ApiManager]::new()` vs `New-Object`, `[PSCustomObject]` vs `[hashtable]` constructor casting).
- **`v142` → `v143`:** Stabilized the `TableLayoutPanel` UI, while temporarily disabling crawl logic to isolate why automated Telnet crawls weren't starting/completing.

**Code Forensics — The 3 Exact Bugs That Stalled `v128`–`v143`:**
1. **Per-Process Random Mutex Name (`Shared_API_v143.psm1` lines 1122 & 1138):**
   Both the main controller constructor and the worker re-hydration constructor created `New-Object System.Threading.Mutex($false, "Global\OFCrawlerApiMutex_$(Get-Random)")`. Because every worker rolled its own random suffix, **no two processes shared the same mutex**, causing silent race conditions and lost commands/responses when multiple jobs read/wrote `api_cmd_queue.json` and `api_status.json` simultaneously.
2. **Silent Initial Telnet Handshake & ANSI Cursor Prompt (`OF_Telnet_Manager_v143.ps1`):**
   Apple Open Firmware's `/packages/telnet` server does not emit a fresh `0 > ` banner upon TCP `SYN/ACK` until the client sends an initial carriage return (`\r`), and it appends VT100/ANSI cursor-forward + erase-line escapes (`0 > \r\x1b[4C\x1b[K`) as seen in `telnet_simple_dump_20251008_070950.log` line 11. Waiting passively for literal `"0 > "` on connect caused timeouts.
3. **`phandle` Prefix & Indented Hierarchy in `dev / ls` (`OF_Main_Controller_v143.ps1` line 451):**
   The tree parser regex `(?m)^/.*$` expected lines starting at column 0 with `/`. On a real Power Mac G5, `dev / ls` prefixes every line with the node's 32-bit hex `phandle` and indents children by depth (`ff89b250:   /PowerPC,G5@0`), causing `^/.*$` to match `0` paths!

---

## 3. Next-Generation Architecture (Local AI + Python Toolkit + High-Speed Hardware Links)

Now that you have a full local Python 3.12–3.14 + `uv` + AI agent environment, there is zero reason to fight PowerShell 5.1 `Start-Job` serialization or scrape human-readable CLI text at 2 KB/s.

### 3.1 Replacing CLI Text-Scraping with a 2-Stage Bootstrap
Telnet (`" enet:telnet,192.168.10.200" io`) remains an **awesome zero-hardware bootstrap**, because every Ethernet-equipped New World G4 and G5 has `/packages/telnet` and `/packages/obp-tftp` baked into ROM. Instead of sending thousands of slow interactive `see` and `dump` text commands over Telnet:

1. **Stage 0 (Telnet or TFTP Bootstrap — `< 1 second`):**
   Python connects to `192.168.10.200:23` (or Open Firmware runs `boot enet:192.168.10.100,of_agent.of` over `/packages/obp-tftp`) and loads a compact (~80-line) **Forth Extraction & RPC Agent** directly into Open Firmware RAM.
2. **Stage 1 (Native Forth Binary Streaming over Gigabit/Fast Ethernet — `< 2 seconds` for the entire ROM & Device Tree):**
   Because Open Firmware gives Forth direct access to physical/virtual memory, PCI configuration space, and the internal device-tree linked list (`peer`, `child`, `next-property`, `get-package-property`), the Forth agent streams structured binary frames with CRC32 checksums straight back to Python:
   - **Full `1 MB` Physical `BootROM` Dump (`0xFFF00000`, `0x100000` bytes)** in `< 0.5s`!
   - **Complete Device Tree + Raw Binary Property Blobs** (exact byte arrays, EDIDs, interrupt maps, `reg` ranges, FCode token pointers) into a local **SQLite + Flattened Device Tree (`.dtb` / JSON)** database in `< 1s`!
   - **Live Open Firmware RAM Dictionary (`0xFF800000–0xFFFFFFFF`)** for full offline Forth/FCode decompilation!

### 3.2 Evaluating Alternative Hardware Links: FireWire DMA, Custom OF USB Drivers & Serial

| Link Method | Speed | Pre-Boot / Hang Visibility | Engineering Assessment for Power Mac G4 & G5 |
| :--- | :--- | :--- | :--- |
| **1. Ethernet (`telnet` + `obp-tftp` Forth Binary Agent)** | `10–40 MB/s` | Once OF prompt / `nvramrc` starts | **Best primary workflow.** Zero extra cables/adapters beyond standard Cat5e/Cat6 Ethernet; `obp-tftp` can also boot custom OF overlays/kernels straight into RAM. |
| **2. FireWire 400/800 (`IEEE 1394a/b` OHCI Hardware DMA)** | **`40–80 MB/s`** | **Works even if CPU/OS hangs!** | **Your FireWire DMA instinct is 100% spot-on.** Neither G4 (`UniNorth` OHCI) nor G5 (`K2` / Agere / TI 1394b OHCI) has an Intel VT-d-style IOMMU blocking inbound IEEE 1394 OHCI **Physical Response Unit** DMA (`U3`/`U4` `DART` only translates outbound 32-bit PCI scatter-gather into `>4 GB` RAM). Once OHCI `PhysicalUpperBound` is open (enabled in OF / Target Disk Mode, or forced via 3 lines of Forth in `nvramrc`), OHCI silicon services remote `Read/Write Block` requests across the lower `4 GB` physical space (`0x00000000` RAM + `0xFFF00000` memory-mapped BootROM + MMIO!) **in hardware without the PowerPC CPU executing a single instruction**. Ideal for live XNU kernel debugging and post-hang forensics via `forensic1394` / `PCILeech` + a Thunderbolt/PCIe FireWire card. |
| **3. Custom Open Firmware USB Driver (`FTDI` / `CDC` in `nvramrc`)** | `1–12 Mbps` | Very early in OF `nvramrc` | **Great early-boot console.** Open Firmware already enumerates `/pci/usb` (OHCI/EHCI) and exposes USB pipe primitives. A ~60-line Forth driver stored in `nvramrc` (`input-device` / `output-device` bound to a \$10 FTDI USB-Serial dongle) gives you a persistent serial console from cold boot without typing `" enet:telnet..." io` blindly when testing an unflashed GPU! |
| **4. External SPI / Parallel Flash Clip (`Pico` / `TL866`)** | Direct Chip | Dead-board recovery | **Essential safety net** before flashing a physical `BootROM` IC (most G4/G5 boards use a `1 MB` `8 Mbit` parallel flash TSOP/PLCC at `0xFFF00000`; clip/socket backup guarantees unbrickability). |

---

## 4. Ripping, Reversing & Rebuilding Apple G4/G5 `BootROM`

### 4.1 Anatomy of Apple's `1 MB` New World `BootROM` (`0xFFF00000–0xFFFFFFFF`)
When dumped from `0xFFF00000` (`1,048,576` bytes), a Power Mac G4 or G5 `BootROM` has distinct functional regions:

1. **Hardware Reset & Early PowerPC Init (`0xFFF00000` / Reset Vector `0xFFF00100`):**
   Pure 32-bit (`G4` `74xx`) or 64-bit (`G5` `PPC970` / `970FX` / `970MP` SCOM + `U3`/`U4` Northbridge) PowerPC assembly that trains DDR/SDRAM, initializes CPU HID registers & caches, relocates Open Firmware into upper RAM (`0xFF800000`), and jumps to the Forth inner interpreter.
2. **ROM Directory & LZSS-Compressed Open Firmware Payloads:**
   Apple stores the Open Firmware Forth kernel and built-in `/packages/*` + PCI/ATA/FireWire/USB FCode drivers as **LZSS-compressed** (`lzss`) named segments indexed by an Apple ROM directory header.
3. **NVRAM Sectors (`8 KB` / `16 KB` Flash Partition):**
   Contains CHRP/Apple NVRAM partitions (`0x70` `common` env vars including `boot-device`, `boot-args`, `nvramrc`, `use-nvramrc?`; `0x52` `APL,MacOS75`; panic logs).
4. **Per-Unit Factory Calibration / VPD Block (CRITICAL ON POWER MAC G5!):**
   > **CRITICAL WARNING FOR G5 REDEPLOYMENT:** Power Mac G5 boards store **per-CPU diode/current thermal calibration data** (`cpuid` / SMU / Neo2 thermal tables) and MLB serial/MAC data in dedicated flash sectors. If erased or overwritten with another G5's raw dump, OS X and the SMU/PMU will spin every fan to 100% jet-engine RPM! Any custom ROM repacker **must** preserve and transplant the target machine's factory VPD/calibration sectors byte-for-byte.

### 4.2 Local AI + Python Reverse-Engineering Pipeline

```mermaid
flowchart TD
    Dump["1 MB Raw BootROM + Live OF RAM Dump\n(via TFTP Forth Agent or FireWire DMA)"] --> Split["Python ROM Parser\n(Partition Table + VPD/NVRAM Extractor)"]
    Split --> Asm["Early PPC/PPC64 Init Assembly\n(Capstone + Ghidra Headless)"]
    Split --> LZSS["LZSS Segment Decompressor"]
    LZSS --> FCode["IEEE 1275 FCode Bytecode\n(detok -> Readable Forth Source)"]
    LZSS --> Dict["Open Firmware Forth Kernel Dictionary\n(XT / Colon-Def Decompiler)"]
    Asm & FCode & Dict --> DB[("Local SQLite + Markdown Knowledge Base\n(Queryable by Local AI Agent)")]
    DB --> Build["toke (FCode Tokenizer) + Custom ROM Repacker\n(Preserves Factory G5 Thermal VPD)"]
```

---

## 5. Solving Unflashed Modern Video Cards on G4 & G5

### 5.1 Why Standard PC GPUs Show a Black Screen on Power Macs
When Open Firmware probes the AGP / PCI / PCIe bus (`probe-all`), it checks each card's PCI Expansion ROM BAR (`0x30`) for an image header with **Code Type `0x01` (IEEE 1275 Open Firmware FCode)**.
- Off-the-shelf PC graphics cards only contain **Code Type `0x00` (x86 Legacy VBIOS)** and/or **Code Type `0x03` (x86-64 UEFI GOP)**.
- Historically, Mac enthusiasts had to desolder SPI EEPROMs on specific GPUs to flash rare/hacked Mac FCode ROMs — which fails completely on newer GPUs whose EEPROMs are too small or cryptographically signed (AMD Polaris/Vega/RDNA, NVIDIA Maxwell+).
- Without an FCode driver executing at boot:
  1. The GPU's VRAM controller, PLLs, and CRTC/DisplayPort/HDMI encoders are never initialized (black screen until OS X loads full kexts — if OS X can even boot without panicking!).
  2. Open Firmware never populates the `/pci@.../display` device-tree node properties (`device_type = "display"`, `width`, `height`, `depth`, `linebytes`, `address`, `EDID`, `ATY,*` / `NVDA,*`) that `BootX` and `IOFramebuffer` require.

### 5.2 Breakthrough Solution: Host-Side GPU Initialization *Inside* Open Firmware
Instead of modifying the GPU card's flash chip, **move GPU initialization into the Mac's own Open Firmware** (either in a custom `BootROM` build OR loaded zero-risk from disk/TFTP via a stage-1 Open Firmware boot script before `BootX`!):

1. **Strategy A — Native AtomBIOS Interpreter in Open Firmware (Best for AMD Radeon HD 4000 through RX 400/500 Polaris & Vega):**
   - Every PC AMD Radeon VBIOS contains **AtomBIOS** — a compact, architecture-neutral **bytecode command & data table** designed by ATI/AMD specifically so non-x86 firmware can initialize the GPU!
   - The open-sourceAtomBIOS interpreter (`atom.c` from Linux `radeon`/`amdgpu` or Coreboot) is only **~4,000 lines of portable C**.
   - Compiled to a tiny standalone PowerPC binary (`~40 KB` XCOFF/ELF) invoked by an Open Firmware wrapper package:
     1. Reads the PC Radeon card's unmodified PCI Expansion ROM into RAM.
     2. Executes `ASIC_Init` + AtomBIOS transmitter/encoder/CRTC bytecode tables to bring up clocks, VRAM, and DisplayPort/HDMI/DVI at native monitor EDID resolution.
     3. Maps the PCI BAR0 linear aperture and registers a standard IEEE 1275 `display` package (`draw-character`, `fill-rectangle`, `color!`) + injects required `ATY,*` properties into the Open Firmware device tree.
   - **Result:** Full Open Firmware `0 >` console, `Alt/Option` boot picker, happy `BootX` grey Apple spinner, and clean OS X handoff on **completely unmodified, off-the-shelf PC Radeon GPUs**!

2. **Strategy B — Embedded `x86emu` VESA Option ROM Runner (Universal Fallback for Older NVIDIA / ATI PCI/AGP/PCIe Cards):**
   - Coreboot and Yaboot already proved that a lightweight `x86` real-mode CPU + PCI I/O emulator (`x86emu` / `biosemu`, ~`25 KB` compiled for PowerPC) can execute *any* PC graphics card's standard x86 VBIOS `INT 10h` VESA VBE 3.0 initialization inside Open Firmware, set a `32-bit` linear framebuffer mode, and wrap it in a generic Open Firmware `frame-buffer` package!

---

## 6. Booting Custom Community Darwin / Mac OS X Builds

### 6.1 How Open Firmware Hands Off to Mac OS X (`BootX` → `XNU`)
1. Open Firmware locates the blessed `tbxi` file (`\System\Library\CoreServices\BootX`), verifies its CHRP XML header + ELF/XCOFF payload, and jumps into `BootX` passing the **Open Firmware Client Interface (`cif`)** entry pointer in register `r5`.
2. `BootX` calls back into Open Firmware (`peer`, `child`, `getprop`, `claim`, `open`, `read`) to:
   - Copy the entire Open Firmware device tree into a contiguous flattened Apple `DeviceTree` structure in RAM (which becomes `IODeviceTree:/` in OS X `ioreg`!).
   - Load `mach_kernel` and `Extensions.mkext` (using Open Firmware's block/filesystem drivers — meaning **any storage device Open Firmware can read, `BootX` can boot OS X from, even before XNU loads its own storage kext if an `mkext` driver is present!**).
   - Capture the active Open Firmware display framebuffer (`Boot_Video` struct inside `boot_args`) for early kernel panic/console rendering until `IOGraphics` takes over.

### 6.2 High-Impact Firmware Enablers for Custom OS X / Darwin Builds
- **Dynamic Device-Tree Overlay Engine (Open Firmware Equivalent of Hackintosh `OpenCore`):**
  A modular Forth/C pre-boot stage (loaded before `BootX`) that patches `compatible`, `model`, CPU clock/bus properties, PCI bridge BAR allocations (`64-bit` BAR relocation for large-VRAM PCIe GPUs on G5 `U4`!), and injects synthetic `ATY,*` / `NVDA,*` / audio / SATA / USB3 properties expected by customized Darwin/OS X kernels (e.g., open-source `xnu-1228` Leopard, `xnu-1456`/`1504` Snow Leopard PPC ports, or modern Darwin-PPC builds).
- **Open Firmware PCIe NVMe Boot Package (`nvme-disk.fc`):**
  Adding a ~400-line IEEE 1275 NVMe Admin + I/O Queue block package to Open Firmware allows PCIe G5s (and PCI-to-PCIe bridge G4s) to boot `BootX` + `mach_kernel` + `Extensions.mkext` **directly off fast M.2 NVMe SSDs** as native first-class boot drives!

---

## 7. Recommended Zero-Brick Development Roadmap

Because desoldering a bricked `BootROM` on a Power Mac G5 motherboard is tedious, **never flash physical ROM until a feature is 100% proven in RAM**:

1. **Phase 1 — Build the Python `of-toolkit` (`asyncio` Telnet/TFTP + Forth Agent):**
   - Replace the PowerShell crawler with a clean Python CLI/TUI (`of-toolkit`) in a dedicated repo.
   - Implement the 80-line Forth extraction agent to pull a verified, bit-exact `1 MB` `BootROM` image + complete binary device-tree snapshot (`g5_devicetree.sqlite` / `.json`) from your G5 at `192.168.10.200` in under 2 seconds.
2. **Phase 2 — Offline ROM Unpacker & `QEMU` Digital Twin:**
   - Build the Python ROM splitter + LZSS decompressor + `detok`/`toke` FCode toolchain to decompile every package in your G5's `BootROM`.
   - Stand up `qemu-system-ppc` (`mac99` G4) and `qemu-system-ppc64` (`mac99` / G5970) locally for instant sub-second testing of custom FCode packages and `BootX` overlays.
3. **Phase 3 — Zero-Brick RAM-Loaded "OpenCore for PowerPC" Stage-1 Loader:**
   - Configure the G4/G5 to load a custom CHRP/XCOFF stage-1 firmware overlay over TFTP (`boot enet:192.168.10.100,of_opencore.xcf`) or from a tiny HFS bootstrap partition.
   - Because this runs **entirely in Open Firmware RAM** before chaining into `BootX` (and `Cmd+Opt+P+R` resets NVRAM instantly), there is **zero risk of bricking the motherboard**.
   - Optional: Add the `nvramrc` FTDI USB-Serial console + FireWire OHCI DMA debug enabler so you always have live telemetry even with no screen attached.
4. **Phase 4 — Unflashed PC GPU Bring-Up (`AtomBIOS` / `x86emu` OF Package) & NVMe Boot:**
   - Build and test the PowerPC AtomBIOS GPU initializer inside the TFTP stage-1 loader against an off-the-shelf PC Radeon card in the G5 PCIe slot until both Open Firmware console and OS X `BootX` render natively.
5. **Phase 5 — Hardware Flash Backup & Custom `BootROM` Deployment (Optional Final Step):**
   - Once proven in the stage-1 loader, verify a hardware flash backup (`BootROM` dump + preserved G5 factory thermal calibration VPD block) and repackage selected drivers (`AtomBIOS` / `nvme`) directly into a custom `BootROM` image if standalone ROM-resident support is desired.

---

## 8. Updated Plan: End-to-End `BootROM` Pulling, Unpacking, Re-Checksumming & Safe Deployment

### 8.1 First: The Good News About "Re-Signing" on New World Macs
**New World PowerPC Macs (`G3 B&W`, `G4`, and `G5`) have NO cryptographic Secure Boot signature check.**
- Unlike modern Intel Boot Guard, T2, or Apple Silicon (`iBoot`), neither the PowerPC `74xx` (`G4`) nor the IBM PowerPC `970/970FX/970MP` (`G5`) verifies an RSA/ECDSA signature on `0xFFF00100` at reset.
- What will refuse to boot (or brick a board) if wrong are **deterministic integrity checksums** at three layers:
  1. **Apple BootROM Parcel / Segment Headers:** Length + **Adler-32 / CRC-32 / 32-bit additive checksums** verified by the early assembly bootstrapper (`0xFFF00100`) before decompressing Open Firmware into RAM (`0xFF800000`), and checked by Apple's flash updater before erasing sectors.
  2. **IEEE 1275 FCode Headers:** Standard 16-bit big-endian `fcode-checksum` (computed automatically by `toke`).
  3. **CHRP NVRAM Partition Headers:** 8-bit ones'-complement header checksum on the 12-byte partition header (`0x70` `common`, `of-config`, etc.).
- That means **no private keys are needed** — once our Python packer recalculates those exact header checksums, the hardware accepts the custom ROM as native factory firmware.

### 8.2 Step 1 — Pulling the `1 MB` `BootROM` Cleanly & Fast (`< 1 Second`)

Your G5 capture log already confirmed the exact physical mapping: `/rom@0,ff800000/boot-rom@fff00000` (`1,048,576` bytes at `0xFFF00000–0xFFFFFFFF`). Skip slow text `dump` scraping and use one of these two bit-exact methods:

1. **From Open Firmware (`0 >`) via TFTP + Raw TCP (`obp-tftp`, no OS needed):**
   - Host a 30-line Python TFTP + TCP receiver on your PC (`192.168.10.100`).
   - At the Mac's `0 >` prompt (or over Telnet), run `boot enet:192.168.10.100,dump_rom.chrp`.
   - That tiny `<CHRP-BOOT>` Forth payload reads `0xFFF00000` (`0x100000` bytes) in `4 KB` chunks, computes a `CRC-32` per chunk, and streams raw binary back over Ethernet in **under 1 second** (dump it twice and compare `SHA-256` to guarantee `0` bit errors).
2. **From Booted Linux / OS X (if an OS is running on the Mac):**
   - On Linux PPC: `dd if=/dev/mem bs=64k skip=65520 count=16 of=g5_bootrom.bin` grabs the exact `1 MB` window instantaneously.

*(Also have the Forth script dump the **live decompressed Open Firmware RAM image** at `0xFF800000–0xFFFFFFFF` at the same time — having both the raw flash image and the already-decompressed RAM image makes reversing 10x easier.)*

### 8.3 Step 2 — Unpacking & Making All 3 Layers Readable

A New World `1 MB` `BootROM` is a compound container (similar to what community scripts like `DumpMacRom` parse). Build a Python unpacker (`of_romtool.py`) that splits it into a clean directory manifest (`manifest.json` + extracted segments):

```mermaid
flowchart LR
    ROM["g5_bootrom.bin (1,048,576 bytes)"] --> Split["1. Partition & Parcel Splitter (of_romtool.py)"]
    Split --> Boot["Early PPC/PPC64 Init (0xFFF00100 Reset + RAM Train) -> Ghidra Headless / Capstone"]
    Split --> LZSS["LZSS Compressed Parcels -> Apple LZSS Decompressor"]
    Split --> VPD["NVRAM & G5 Thermal VPD -> Preserved Untouched!"]
    LZSS --> FCode["FCode Bytecode Packages (0xF1 / 0xFD headers) -> detok -> Readable .fs Forth"]
    LZSS --> OFKern["OF Forth Kernel Dictionary -> Cross-referenced with live 'see' dump"]
```

1. **Early PowerPC Bootstrap (`0xFFF00000`):** Disassemble with **Ghidra Headless** (`PowerPC:BE:64` for G5, `32` for G4). Crucially, this tiny assembly block contains the **exact parcel header parser, `LZSS` decompressor, and checksum verification function** — decompiling those ~50 instructions in Ghidra gives us the 100% ground-truth header layout and checksum algorithm for that exact Mac model.
2. **Compressed Parcels (`LZSS`):** Decompress using Apple's standard `4096`-byte ring-buffer `LZSS` algorithm (identical to `lzss.c` in Apple's open-source `BootX` repository).
3. **FCode Drivers → Forth Source:** Run **`detok`** (from OpenBIOS `fcode-utils`) on every extracted `0xF1`/`0xFD` FCode block to produce human-readable Forth (`.fs`) source files.
4. **Kernel Dictionary Words:** Pair static unpacking with an automated dump of Open Firmware's built-in `see <word>` decompiler from the live Telnet/TCP agent so every internal execution token (`XT`) has symbolicated Forth source.

### 8.4 Step 3 — Building, Repacking & "Re-Checksumming"

1. **Compile Custom Drivers:** Write new Forth/FCode packages (e.g., display init, NVMe block I/O, device-tree fixups) in clean `.fs` files and tokenize them into IEEE 1275 bytecode with **`toke`** (`fcode-utils`), which automatically calculates the FCode 16-bit checksum.
2. **Mandatory Round-Trip Gate (`Zero-Diff Test`):**
   Before modifying a single line of code, verify the Python packer passes:
   ```text
   repack(unpack(g5_bootrom.bin)) == g5_bootrom.bin   (exact byte/checksum match)
   ```
3. **Preserve Per-Board Factory Sectors (Critical on G5):**
   Have `of_romtool.py` treat the target machine's **VPD / CPU thermal diode calibration sectors** and MAC/serial block as **read-only donor regions** transplanted straight from that exact board's original dump (overwriting G5 thermal calibration causes 100% runaway fan speeds).

### 8.5 Step 4 — Safe Deployment Strategy (Don't Touch Flash Until Last!)

You can achieve **95% of your goals without ever risking a bricked motherboard** by using New World Open Firmware's built-in extension hooks first:

1. **Stage A — `nvramrc` Early Hook (Runs *Before* PCI/GPU `probe-all`, 100% `Cmd+Opt+P+R` Recoverable):**
   - Setting `nvramrc` + `setenv use-nvramrc? true` lets you override how Open Firmware probes PCI/PCIe slots, inject custom FCode drivers before video init, or open a USB-Serial/Telnet console automatically on cold boot. If a bug hangs boot, holding `Cmd+Opt+P+R` wipes `nvramrc` instantly.
2. **Stage B — `<CHRP-BOOT>` Stage-1 Loader ("OpenCore for PowerPC" via TFTP or HFS `tbxi`):**
   - Boot a custom `<CHRP-BOOT>` script + PowerPC ELF/XCOFF payload over Ethernet (`boot enet:192.168.10.100,of_loader.chrp`) or from an HFS bootstrap partition.
   - It runs in RAM with full Open Firmware supervisor access: it can execute an **AtomBIOS / `x86emu` PC GPU initializer** to light up an unflashed Radeon/GeForce card, mount an **NVMe** drive, patch the Open Firmware device tree for your custom Darwin/OS X build, and chain-load `BootX`. **Zero flash wear, zero brick risk.**
3. **Stage C — Flashing Physical `BootROM` (Final Standalone Deployment):**
   - **How Apple's Official Updater Flashes:** Download Apple's official updater (`Power Mac G4 Firmware Update 4.2.8` or `Power Mac G5 Firmware Update 5.1.8f7`) and extract its `<CHRP-BOOT>` flasher binary — it already contains Apple's tested flash-chip driver (`AMD`/`SST`/`Sharp` CFI erase/program routines for `/rom/boot-rom@fff00000`) and shows the exact image wrapper/checksum it expects.
   - **Hardware Safety Net:** Before your very first physical flash write on a board, clip or socket the `1 MB` flash IC (`TL866` / `XGecu` / Raspberry Pi Pico programmer) so you can always recover in 30 seconds even if an early-boot edit fails prior to NVRAM init.
