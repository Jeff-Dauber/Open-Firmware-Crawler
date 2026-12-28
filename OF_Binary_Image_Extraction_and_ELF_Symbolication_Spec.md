# Open Firmware Binary Image Extraction, Offline Decompilation & ELF Symbolication Specification

> **Audience:** Autonomous Engineering Agent / Developer Implementing `of-toolkit`  
> **Workspace Root:** ``  
> **Companion Architecture Doc:** `OpenFirmware_Crawler_and_PowerMac_Custom_ROM_Architecture.md`  
> **Target Project Directory:** `of-toolkit` (keep `OFCrawler\` and `v143_Unpacked\` intact as read-only historical references and test fixtures)

---

## 1. Executive Summary & Architectural Decision

### 1.1 Why We Are Replacing Interactive Text-Crawling (`words` / `see` / `dump`)
The legacy PowerShell suite (`v113`–`v143` in `v143_Unpacked\`) attempted to document Apple PowerPC Open Firmware by iterating over every device-tree node via Telnet and running human-readable CLI commands (`.properties`, `words`, `' <word> see`, `' <word> dump`).

**Architectural Decision:**
1. **Retire bulk text-scraping (`words` / `see` / `dump` loops)** as the primary extraction method:
   - Interactive text scraping takes 20–45 minutes over Telnet, triggers `More [<space>,<cr>,q,a] ?` pagination stalls, corrupts binary property blobs (EDIDs, `reg` arrays, interrupt maps), and **completely misses `headerless` FCode tokens** (whose string names were stripped at tokenization time, causing `' <word>` to fail).
2. **Make Open Firmware emit its own raw binary images + a compact ground-truth manifest:**
   - Have Open Firmware stream **two raw memory images** (`~3 MB` total on the target Power Mac G5) plus a **structured calibration & device-tree manifest** over the existing Ethernet connection in seconds:
     - **`bootrom.bin` (`1.0 MB`, physical `0xFFF00000–0xFFFFFFFF`):** Exact motherboard flash image (early PPC64/PPC32 reset assembly, ROM directory, `lzss`-compressed OF segments, NVRAM, and critical per-unit G5 thermal calibration VPD).
     - **`of_ram.bin` (`~2.0 MB`, virtual `0xFF800000` to `HERE`):** Live, decompressed, relocated Open Firmware Forth kernel, dictionary, evaluated PCI/PCIe Option ROMs (including GPU FCode), and live `phandle` device-tree structures.
3. **Retain `see` *only* as a 10-word calibration oracle:**
   - Capture `see <word>` output for ~10 representative built-in words (`dup`, `2dup`, `dev`, `ls`, `.properties`, etc.) once during extraction so the offline Python Forth decompiler can automatically self-test against Apple's own `see` output.
4. **Map all Forth words, `headerless` routines, and `phandle` structs into SQLite + Symbolicated `.elf` files:**
   - Parse `of_ram.bin` and `bootrom.bin` offline to produce:
     - A queryable **SQLite database** + human-readable Forth/ASM dumps, AND
     - **Synthetic symbolicated ELF binaries (`of_ram.elf` and `bootrom.elf`)** + a **Ghidra annotation script** so reverse-engineering tools (`Ghidra`, `Binary Ninja`, `IDA`, `llvm-objdump`) load raw firmware with named functions, structs, and cross-references out of the box.

---

## 2. Verified Hardware Baseline & Host Environment

### 2.1 Available Host Tools (Verified on Workstation)
- **OS:** Windows (`PowerShell 5.1` shell)
- **Python & Packaging:** `python` (`<HOST_USER_PATH>`) and `uv` (`<HOST_USER_PATH>`)
- **Version Control:** `git` (`C:\Program Files\Git\cmd\git.exe`)
- **Note:** `qemu-system-ppc` / `qemu-system-ppc64` is **not** currently installed; Phase 1 & Phase 2 offline tests must run deterministically via `pytest` using a built-in **Mock G5 Telnet/TFTP Server** seeded from the real hardware logs below.

### 2.2 Target Hardware Facts (from `OFCrawler\Captured_Logs\`)
Real captures (`telnet_simple_dump_20251008_065449.log` and `telnet_simple_dump_20251008_070950.log`) establish exact ground truth for the primary target machine:

- **Machine:** Late 2005 PCIe Power Mac G5 (`PowerMac11,2` family; `U4` Northbridge + `SMU`)
- **Network Link:** Host `192.168.10.100` ↔ G5 `192.168.10.200:23` (`" enet:telnet,192.168.10.200" io`)
- **Built-in ROM Network Packages:** `/packages/telnet` (`phandle 0xff8abbd8`) and `/packages/obp-tftp` (`phandle 0xff8a00c0`) over `/ht@0,f2000000/pci@1/ethernet@f`
- **Verified Virtual / Physical Addresses on Target G5:**
  - **OF RAM Base (`/rom@0,ff800000`):** `0xFF800000`
  - **BootROM Node (`/rom@0,ff800000/boot-rom@fff00000`):** `0xFFF00000` (`1 MB` = `0x100000` bytes through `0xFFFFFFFF`)
  - **NVRAM Node (`/nvram@0,fff04000`):** `0xFFF04000`
  - **Observed `phandle` Range:** `0xFF89AFC0` (`/cpus`) through `0xFF9E65B8` (`/pci@0,f0000000/ATY,Aphrodite2Parent@0/ATY,Aphrodite2_A@0/i2c`)
  - **Observed Dictionary `HERE` Pointer:** `0xFF9E972C` (`1,910,572` bytes above `0xFF800000` — the entire live OF workspace is `< 2 MB`!)

### 2.3 Wire-Level Quirks Your Transport MUST Handle
1. **Silent TCP Connect:** Apple's `/packages/telnet` does **not** emit a prompt upon TCP `SYN/ACK`. The client must transmit an initial `\r` to receive ` ok\r\n0 > `.
2. **ANSI/VT100 Line-Editor Escapes:** Prompts and echoed input contain cursor-forward and erase-to-EOL sequences:
   ```text
   0 > \r\x1b[4C\x1b[K
   ```
   And every echoed character redraws the line (`\r\x1b[4Cd\x1b[K\r\x1b[5C...`). Strip ANSI CSI sequences (`\x1b\[[0-9;]*[A-Za-z]`) and `\r` redraws cleanly when parsing text responses.
3. **Interactive Pager (`More [<space>,<cr>,q,a] ? `):** Commands like `ls` and `words` pause every ~20 lines. Either respond with `a\r` automatically or avoid human-paginated words by running custom Forth loops.
4. **Terminal Input Buffer (`tib`) Line Limit:** Never send Forth lines longer than **80 characters** per `\r`. Open Firmware's `tib` buffer is small (typically 128–256 bytes); long single-line definitions silently truncate or error.
5. **Telnet Binary Transparency Hazard:** Do **not** stream raw unencoded binary bytes directly over `/packages/telnet` `emit`/`type`, because `0x0A` (`LF` → `CRLF`) and `0xFF` (Telnet `IAC`) can be mutated. Always use ASCII framing (Hex or Ascii85/Base64) over Telnet, or raw UDP frames if using `/ht/pci@1/ethernet@f` directly.

---

## 3. Stage-0 & Stage-1 Extraction Protocol ("Spitting Out the Images")

### 3.1 Safety Rule #1: Inspect MMU `translations` Before Reading Memory
Open Firmware runs with PowerPC address translation enabled (`MSR[IR]=1, MSR[DR]=1`). Reading an unmapped virtual page inside `0xFF800000–0xFFFFFFFF` triggers a **DSI (`0x300`) exception** and aborts execution.

Before dumping a single byte of RAM or ROM, the extractor **must**:
1. Query `/cpus` child `#address-cells` and read `/chosen` property `"mmu"` (`ihandle`), convert `ihandle>phandle` (or navigate directly to the MMU node), and extract the raw binary `"translations"` property.
2. Parse `"translations"` on the Python host (or in Forth) to build the exact table of mapped `(virt_base, length, phys_addr, mode)` regions:
   - Note: On 32-bit G4, `translations` entries are typically 4 cells `(virt, size, phys, mode)`; on 64-bit G5 (`PPC970`), `phys` may be 2 cells (`phys.hi`, `phys.lo`), making each entry 5 cells (`20` bytes). Detect stride automatically from `len(translations_bytes)` and alignment of known virtual bases (`0xFF800000`, `0xF8000000`, `0xFFF00000`).
3. **For `of_ram.bin`:** Read **only** the mapped virtual sub-ranges within `[0xFF800000, align_up(HERE, 0x1000)]` (plus any additional mapped OF heap/stack regions in `0xFF000000–0xFFEFFFFF` reported in `translations`). Store a companion `memory_map.json` recording exact virtual-to-file-offset segments.
4. **For `bootrom.bin` (`0xFFF00000`, `0x100000` bytes):**
   - Check if `0xFFF00000` (`len = 0x100000`) is already present in `translations`.
   - If already mapped 1:1, dump directly from virtual `0xFFF00000`.
   - If not mapped, invoke the root/MMU mapping word (`" map-in" $call-parent` on `/rom@0,ff800000` or MMU `map` method for physical `0xFFF00000`, size `0x100000`, cache-inhibited `mode`) to obtain a valid virtual window, dump `0x100000` bytes, and `map-out` cleanly afterward.

### 3.2 Two Supported Bootstrap Mechanisms
Implement both in `of-toolkit` (selectable via CLI flag, defaulting to Telnet-only zero-config):
1. **Pure Telnet Bootstrap (Zero extra firewall/port setup):**
   - Python connects to `192.168.10.200:23`, syncs prompt, switches Forth `hex`, and uploads the compact Forth extraction words in `<= 72`-char lines, waiting for ` ok` on each line.
2. **TFTP + Telnet Fast Bootstrap (Optional high-speed Stage 0):**
   - Python starts an `asyncio` read-only UDP TFTP server (`RRQ` on port `69`, or custom port if supported) serving `of_agent.fth`.
   - Over Telnet, Python tells OF to load and evaluate the script via `/packages/obp-tftp`.

### 3.3 Framed ASCII Streaming Protocol + IEEE CRC32
Define a tiny, deterministic line-oriented frame format emitted by Forth over the Telnet stream so Python can validate every chunk and automatically re-request any corrupted block:

```text
@B <addr_hex8> <len_hex4> <crc32_hex8>
<64-byte-per-line hex or 64-raw-byte Base64/Ascii85 lines>
@E <addr_hex8>
```

**Reference Compact ANS/IEEE-1275 Forth Bit-Serial CRC32 (`<= 72` chars/line, `hex` mode):**
```forth
hex
: crc1 ( c -- c' ) 8 0 do dup 1 and if 1 rshift edb88320 xor
  else 1 rshift then loop ;
: crc-buf ( addr len -- crc ) ffffffff -rot 0 ?do
  over i + c@ xor crc1 loop nip ffffffff xor ;
```
*(Tip: For Base85/Hex encoding, Base16 hex emits 2 chars/byte (`~6 MB` wire text for `3 MB` binary = `~1.5–4s` on 100Mbps TCP) with trivial Forth code, or Ascii85 (`5` chars per `4`-byte `l@` big-endian cell = `3.75 MB` wire text) for 37% higher throughput. Supporting Ascii85 for `4`-byte aligned blocks with hex fallback for odd-sized properties is ideal.)*

### 3.4 The 4 Required Capture Outputs per Session
Every `of-toolkit dump` run must write a timestamped, SHA-256-manifested session directory containing:

1. **`calibration.json` — Ground-Truth Forth Runtime Anchors:**
   Query Open Firmware directly so the offline decompiler never guesses internal pointers:
   - `here` (`HERE` pointer), `cell_size` (`1 cells`), `of_version` (`/openprom` `model` & `version` properties).
   - **Runtime Anchor XTs & Their Code Fields:** For each probe word `w` in `['dup', 'drop', 'swap', 'over', ':', ';', 'constant', 'variable', 'value', 'defer', 'create', ' literal', '2literal', 'dev', 'ls', '.properties', 'words', 'see']`:
     - Execute `' <w> dup . l@ . dup cell+ l@ .` to record:
       - `xt`: Execution Token address (`0xFF8xxxxx`)
       - `cf0`: First 32-bit word at `xt` (identifies the code-field jump/handler for `CODE` vs `docolon` vs `doconst` vs `dovar` vs `dovalue` vs `dodefer`!)
       - `cf1`: First body cell at `xt + 4`
   - **Controlled Colon Probe:** Define a temporary one-line test word in Forth:
     ```forth
     : _ofc_probe 12345678 dup if drop " hello" type then ;
     ```
     Dump `64` bytes starting at `' _ofc_probe - 32` (`header` + `code field` + `(lit)` + `12345678` + `dup` + `(?branch)` + offset + `drop` + `(")` + `"hello"` + `type` + `(;)`).
     - **Why this is a superpower:** Inspecting those exact 64 bytes automatically calibrates **100% of Apple Open Firmware's internal token encodings** (`docolon`, `(lit)`, `(?branch)` branch-offset math, `(")` string-literal layout, `(;)` unnest token, and header flag/link layout) on *any* G3, G4, or G5 ROM version with zero hardcoded magic addresses!
   - **10 Oracle `see` Transcripts:** Save raw `see` output for 10 words (`dup`, `dev`, `pwd`, `_ofc_probe`, etc.) to verify the offline decompiler.

2. **`devicetree_manifest.jsonl` — Lossless Binary Device Tree + Package Methods:**
   Walk the live tree in Forth starting at `0 peer` (root `phandle`) using `child` and `peer` recursion:
   - Emit each node's `phandle`, `parent_phandle`, canonical path (`package-to-path`), and **raw unformatted property bytes** via `next-property` + `get-package-property` (never `.properties`, which truncates long byte arrays!).
   - Also record the node's private wordlist head / method `(xt, name)` entries so package-scoped methods (`open`, `close`, `read`, `write`, `draw-character`, `map-in`) are tied to their owning `phandle`.

3. **`of_ram.bin` + `memory_map.json`:**
   - Verified binary dump of all mapped Open Firmware RAM segments (`0xFF800000..align_up(HERE, 0x1000)` + any extra OF dictionary/tree segments).

4. **`bootrom.bin` + `g5_factory_vpd_backup.bin`:**
   - Verified `1,048,576`-byte (`1 MB`) physical flash image from `0xFFF00000–0xFFFFFFFF`, hashed with SHA-256 immediately upon receipt.

---

## 4. Mapping Forth Words & Device Tree to `.bin` and `.elf`

### 4.1 How Entities Live Inside `of_ram.bin`
Neither `of_ram.bin` nor `bootrom.bin` is a native ELF file. `of_ram.bin` is a flat memory snapshot rooted at virtual address `0xFF800000` (`file_offset = vaddr - 0xFF800000` for contiguous regions, or resolved via `memory_map.json`).

Inside `of_ram.bin` (FirmWorks / Apple PowerPC Open Firmware architecture):
1. **Execution Token (`xt`):** Every Forth word or package method is addressed by its 32-bit big-endian virtual `xt` (`0xFF8xxxxx`–`0xFF9xxxxx`).
2. **Dictionary Header (immediately preceding `xt` for headered words):**
   - Contains the ASCII word name, length/flags byte (`immediate`, `alias`, `smudge`), and vocabulary link pointer to the previous word in that hash thread / package wordlist.
   - Calibrate exact link-offset & flag bitmasks automatically using the `_ofc_probe` header dump in `calibration.json`!
3. **Code Field (at `xt`) & Parameter Body (`xt + 4`..):**
   Using the code-field signatures captured in `calibration.json`:
   - **`CODE` Primitive (Native PowerPC Assembly):** Contains raw big-endian PowerPC 32-bit instructions starting at `xt` (or `xt + 4` depending on indirect vs direct threading; `_ofc_probe` + `' dup` immediately tells you which!) ending in the Forth inner-interpreter dispatch sequence (`NEXT`). Disassemble with `capstone` (`CS_ARCH_PPC`, `CS_MODE_32 | CS_MODE_BIG_ENDIAN`).
   - **Colon Definition (`:` Word / Compiled FCode Method):** Code field dispatches to `docolon`. Subsequent cells are 32-bit big-endian tokens/XTs (or token-table offsets if token-threaded; again, `_ofc_probe` reveals the exact representation because `12345678`, `' dup`, and `' type` are known!) terminated by `(;)` (`unnest`).
   - **`constant` / `value` / `variable` / `defer` / `create..does>`:** Classified directly by matching their code field against `calibration.json` anchors.
4. **Recovering `headerless` Words Automatically:**
   - When walking every colon definition and package method body, any referenced target `xt` inside `of_ram.bin` that lacks a dictionary name header is **automatically created in the symbol table** as `hl_sub_<hex_addr>` (or `pkg_<node_name>_hl_<hex_addr>` if only referenced inside one device-tree package, such as `ATY,Aphrodite2`!).
   - Recursively queue newly discovered `headerless` XTs for disassembly/decompilation until closure is reached.
5. **Device-Tree `phandle` Structs (`0xFF89xxxx`–`0xFF9Exxxx`):**
   - Every `phandle` (`e.g., 0xFF9D31D0` for `/pci@0,f0000000/ATY,Aphrodite2Parent@0`) is the literal virtual address of that node's in-memory `device-node` structure inside `of_ram.bin` (`offset 0x1D31D0`).
   - Cross-referencing `devicetree_manifest.jsonl` labels both the `phandle` struct itself and every property buffer / private method chain inside `of_ram.bin`.

### 4.2 Generating Synthetic Symbolicated `.elf` Files (`of_ram.elf` & `bootrom.elf`)
Build a pure-Python ELF writer (`src/of_toolkit/elf_builder.py` — zero external linker required; standard `ELF32` / `ELF64` big-endian structs via Python `struct.pack`) that wraps the raw `.bin` files into valid, loadable ELF executables with full `.symtab` + `.strtab`:

1. **`of_ram.elf` Specification:**
   - **ELF Header:** `ELFCLASS32`, `ELFDATA2MSB` (Big-Endian), `ET_EXEC`, `e_machine = EM_PPC (20)`, `e_entry = 0xFF800000` (Why `ELF32` `EM_PPC` even for G5? Because Apple's G5 Open Firmware runs a 32-bit virtual cell/pointer Forth environment in `0xFF800000–0xFFFFFFFF`!).
   - **Program Headers (`PT_LOAD`):** One `PT_LOAD` segment (`PF_R | PF_W | PF_X`) per mapped contiguous region from `memory_map.json` at its exact `p_vaddr` (`e.g., 0xFF800000`).
   - **Section Headers:** `.text_of_ram` (`SHT_PROGBITS`, `SHF_ALLOC | SHF_EXECINSTR | SHF_WRITE`), `.symtab` (`SHT_SYMTAB`), `.strtab` (`SHT_STRTAB`), `.shstrtab` (`SHT_STRTAB`).
   - **Symbol Naming & Typing Rules:**
     - Sanitize Forth punctuation into readable C/Ghidra-friendly symbol names while preserving exact Forth names in a sidecar `symbols.json` (and Ghidra plate comments):
       - e.g. `@` → `fetch__at`, `!` → `store__bang`, `c@` → `c_fetch`, `.properties` → `dot_properties`, `/pci@0,f0000000/ATY,Aphrodite2_A@0:open` → `pkg_ATY_Aphrodite2_A_0__open`.
     - `CODE` primitives → `STT_FUNC`, `STB_GLOBAL`, `st_value = xt`, `st_size = asm_end - xt`.
     - Colon (`:`) words & FCode methods → `STT_FUNC` (or `STT_OBJECT` when `--colon-as-data` flag is passed so Ghidra doesn't try to disassemble Forth cell pointers as PPC opcodes!), `st_value = xt`, `st_size = body_end - xt`. *(Default recommendation: emit `CODE` words as `STT_FUNC` and Colon token arrays as `STT_OBJECT` in `.symtab`, plus emit `ghidra_import_of.py` which marks the 4-byte code-field branch at `xt` and creates `Data` pointer references on every body cell so Ghidra renders a complete call-graph across Forth and Assembly!)*
     - `constant` / `variable` / `value` / `phandle` nodes → `STT_OBJECT`, `STB_GLOBAL`, `st_value = addr`.

2. **`bootrom.elf` Specification:**
   - Wraps the `1 MB` `bootrom.bin` at `p_vaddr = 0xFFF00000`, `e_entry = 0xFFF00100` (PowerPC hardware reset vector).
   - Support `--arch ppc64` (`ELFCLASS64`, `EM_PPC64 = 21` for G5 `PPC970` SCOM/HID early init assembly) and `--arch ppc32` (`ELFCLASS32`, `EM_PPC = 20` for G4 `74xx`).
   - Populate `.symtab` with reset/exception vectors (`vec_reset_0xfff00100`, `vec_machine_check_0xfff00200`, `vec_dsi_0xfff00300`, `vec_isi_0xfff00400`, etc.), NVRAM partition boundaries (`nvram_0xfff04000`), ROM parcel directory entries, LZSS payload headers, and factory VPD regions.

---

## 5. `bootrom.bin` Unpacker & Mandatory G5 Thermal VPD Guardrail

Implement `src/of_toolkit/rom_unpacker.py` to dissect `bootrom.bin`:
1. **CHRP / Apple NVRAM Parser (`0xFFF04000`+):**
   - Parse `16`-byte CHRP partition headers (`signature` byte, `checksum`, `length` in `16`-byte blocks, `12`-byte ASCII `name`: `common` `0x70`, `APL,MacOS75` `0x52`, `of-config`, free space, etc.).
   - Extract NVRAM key-value strings (`boot-device`, `boot-args`, `nvramrc`, `use-nvramrc?`, `auto-boot?`, `input-device`, `output-device`).
2. **ROM Parcel Directory & `lzss` Decompressor:**
   - Scan and parse Apple's BootROM directory structures and `lzss`-compressed Open Firmware / FCode segments; decompress each segment to `unpacked_rom/segments/` and identify embedded IEEE 1275 FCode headers (`0xF1` `start1` / `0xFD` `version1` + format `0x08` + big-endian checksum + length).
3. **CRITICAL HARDWARE SAFETY REQUIREMENT (Power Mac G5 Factory VPD / Thermal Calibration):**
   - Power Mac G5 motherboards store **per-CPU diode/current thermal calibration data** and board VPD inside dedicated flash sectors of the `1 MB` BootROM. Overwriting or losing those sectors causes the SMU to run all fans at 100% emergency RPM permanently.
   - Whenever `bootrom.bin` is ingested, automatically carve out all non-code/non-LZSS calibration/VPD/NVRAM sectors into `g5_factory_vpd_DO_NOT_LOSE.bin` with an accompanying `.sha256` manifest, and enforce in any future repacker that factory VPD sectors are **never** overwritten without explicit `--allow-vpd-override` confirmation.

---

## 6. Project Layout, CLI Design & Phased Execution Plan

### 6.1 Target Repository Structure
Create `of-toolkit\` using `uv`:

```text
of-toolkit\
├── pyproject.toml                 # Python >=3.12; deps: typer/click, rich, capstone, aiosqlite/sqlite3, pytest, pytest-asyncio
├── README.md
├── forth/
│   └── of_agent.fth               # Modular <=72-char/line Forth agent (CRC32, Ascii85/Hex framer, MMU reader, tree walker)
├── scripts/
│   └── ghidra_import_of.py        # Ghidra post-import script for Forth XT pointer XREFs & plate comments
├── src/
│   └── of_toolkit/
│       ├── __init__.py
│       ├── cli.py                 # CLI entry point (`of-toolkit ...`)
│       ├── telnet_transport.py    # Asyncio OF Telnet client (\r wake, ANSI strip, More pager, <=72-char sender, frame rx)
│       ├── tftp_server.py         # Lightweight asyncio read-only UDP TFTP server (RRQ) for Stage-0 loading
│       ├── extractor.py           # Orchestrates calibration -> MMU check -> DT manifest -> of_ram.bin -> bootrom.bin
│       ├── calibration.py         # Parses _ofc_probe 64-byte dump to auto-detect docolon/(lit)/(?branch)/(;)/header layout
│       ├── decompiler.py          # Offline Forth colon-word decompiler + Capstone PPC CODE disassembler + oracle verifier
│       ├── devicetree.py          # Lossless binary DT decoder (reg, ranges, interrupts, compatible, EDID, stringlists)
│       ├── store_sqlite.py        # SQLite schema & writer (runs, nodes, properties, words, xrefs, memory_segments)
│       ├── elf_builder.py         # Pure-Python symbolicated ELF32/ELF64 generator (of_ram.elf, bootrom.elf)
│       ├── rom_unpacker.py        # 1 MB BootROM splitter, CHRP NVRAM parser, LZSS decompressor, G5 VPD backup
│       ├── diff.py                # Differential comparison between two SQLite crawl/ROM snapshots
│       └── mock_g5.py             # Deterministic asyncio Mock G5 Telnet+Forth server built from Captured_Logs
└── tests/
    ├── test_telnet_ansi_and_sync.py
    ├── test_mmu_and_framer.py
    ├── test_calibration_and_decompiler.py
    ├── test_elf_builder.py
    ├── test_rom_unpacker.py
    └── test_end_to_end_mock_g5.py
```

### 6.2 Required CLI Subcommands (`of-toolkit`)
- `of-toolkit probe --host 192.168.10.200 --port 23`
  Connects, syncs `0 > `, prints Open Firmware version, model, `HERE`, and parsed MMU `translations` table without dumping full images.
- `of-toolkit dump --host 192.168.10.200 --port 23 --out ./captures/<run_id>`
  Executes the full safe pipeline: `calibration.json` → `devicetree_manifest.jsonl` → `of_ram.bin` → `bootrom.bin` → `g5_factory_vpd_DO_NOT_LOSE.bin` → SHA-256 verification.
- `of-toolkit analyze ./captures/<run_id>`
  Runs offline calibration, recovers all headered + `headerless` Forth words and PPC `CODE` primitives, verifies decompiler output against the 10 oracle `see` samples, populates `of_knowledge.sqlite`, exports Markdown/Forth summaries (`_Device_Tree_Map.md`, `_Word_Index.md`, `decompiled/`), and generates `of_ram.elf` + `bootrom.elf`.
- `of-toolkit unpack-rom <bootrom.bin> --out ./unpacked`
  Splits BootROM regions, parses CHRP NVRAM, decompresses `lzss` payloads, extracts FCode blobs, and backs up VPD sectors.
- `of-toolkit diff <run_a.sqlite> <run_b.sqlite>`
  Produces a diff report of added/removed/changed device-tree nodes, properties, and Forth words.
- `of-toolkit mock-g5 --port 2323`
  Starts the local simulated Late 2005 Power Mac G5 Open Firmware Telnet server for offline testing.

---

## 7. Ordered Implementation Milestones & Acceptance Criteria

Execute in the following strict order, running `uv run pytest` at the end of every milestone:

### Milestone 1: Scaffold + Transport + Mock G5 Server
- Initialize `of-toolkit` with `uv`.
- Build `mock_g5.py` reproducing the exact wire behavior of `OFCrawler\Captured_Logs\telnet_simple_dump_20251008_065449.log` (silent connect until `\r`, `\r\x1b[4C\x1b[K` ANSI prompt redraws, `More [<space>,<cr>,q,a] ? ` pagination, `HERE= ff9e972c`, synthetic mapped `0xFF800000` RAM dictionary with real PPC instructions + Forth colon words + `_ofc_probe` compilation, and synthetic `1 MB` `0xFFF00000` BootROM with CHRP NVRAM + LZSS test segment).
- Build `telnet_transport.py` and `tftp_server.py`.
- **Acceptance:** `pytest` proves clean connection, ANSI stripping, pagination handling, `<=72`-char line chunking, and CRC32-verified frame transfer with simulated corrupt-frame retry.

### Milestone 2: Safe MMU-Aware Binary Dumper (`probe` & `dump`)
- Implement `forth/of_agent.fth` and `extractor.py`.
- Enforce MMU `translations` inspection before any memory read (`32-bit` 4-cell and `64-bit` G5 5-cell `translations` layouts both tested).
- **Acceptance:** End-to-end `of-toolkit dump` against `mock_g5` produces bit-exact `of_ram.bin`, `bootrom.bin`, `calibration.json`, `devicetree_manifest.jsonl`, and `g5_factory_vpd_DO_NOT_LOSE.bin` with 100% matching SHA-256 and CRC32 checksums.

### Milestone 3: Auto-Calibrating Offline Decompiler + SQLite Knowledge Base
- Implement `calibration.py`, `decompiler.py`, `devicetree.py`, and `store_sqlite.py`.
- Auto-derive `docolon`, `(lit)`, `(?branch)`, `(")`, `(;)`, and header structure from `_ofc_probe` in `calibration.json` (zero hardcoded magic XT addresses).
- Disassemble `CODE` words with `capstone` (PPC big-endian) and decompile `:` words + `headerless` routines (`hl_sub_<addr>`).
- **Acceptance:** Decompiled output for test colon words matches oracle `see` control/token sequences; all 90+ nodes from `telnet_simple_dump_20251008_065449.log` parse cleanly with hierarchy and `phandle` links intact in `of_knowledge.sqlite`.

### Milestone 4: Symbolicated `.elf` Builder + BootROM Unpacker + Ghidra Script
- Implement `elf_builder.py`, `rom_unpacker.py`, `diff.py`, and `scripts/ghidra_import_of.py`.
- Validate generated `of_ram.elf` (`ELF32` `EM_PPC` MSB) and `bootrom.elf` (`ELF64` `EM_PPC64` / `ELF32` `EM_PPC` MSB) headers, `PT_LOAD` virtual addresses, and `.symtab` symbol bounds (`st_value`, `st_size`, `st_info`) in unit tests.
- **Acceptance:** All unit + end-to-end tests pass (`uv run pytest`), CLI `--help` and subcommands run cleanly, and generated `.elf` files contain non-overlapping, valid big-endian ELF program/section/symbol tables ready for Ghidra and real G5 capture at `192.168.10.200:23`.
