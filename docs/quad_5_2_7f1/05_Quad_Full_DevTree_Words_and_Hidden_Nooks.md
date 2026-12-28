# Power Mac G5 Quad (`PowerMac11,2` / `Q63`) `5.2.7f1` — Full 193-Node Device Tree, Complete Word Diff, CPU Slewing & Hidden Nooks

**Capture:** `g5_quad_11_2_20261220_033717`  
**Crawler Tool:** `of_quad_ram_dt_and_nooks_crawler.py`  
**Generated Complete Artifacts:**
- Lossless 193-Node DT JSON (`1,961` raw properties + `8,599` per-package words): `quad_devicetree_complete.json` (`2,743,546` B)
- Human-Readable Full DT Tree: `quad_devicetree_tree.txt` (`310,590` B)
- Complete Named Word Catalog (`13,054` named instances / `9,572` unique names): `quad_all_7989_words.json` (`3,655,271` B) & `forth_words_quad_all.txt` (`730,524` B)
- Structured Nooks & Diff Dump: `quad_nooks_and_diff_summary.json` (`203,512` B)

---

## 1. Exact FirmWorks In-RAM Device Tree Struct (Reverse-Engineered From `quad_of_ram.bin`)

Walking `/` (`0xFF89A7A8`) directly inside `quad_of_ram.bin` (`0xFF800000..0xFFA41000`) recovered **all `193` nodes** with `diff=set()` against `quad_devicetree.jsonl` (and all `135` nodes on iMac `5.2.6f1` from `/` @ `0xFF898350`).

### `phandle` Node Struct (`+0x00..+0x27`)
| Offset | Field | Notes |
| :---: | :--- | :--- |
| `+0x04` | `parent` | Parent `phandle` (`0x00000000` for `/`) |
| `+0x08` | `child` | First child `phandle` (`0` for leaf) |
| `+0x0C` | `peer_next` | Circular doubly-linked sibling ring |
| `+0x10` | `peer_prev` | Circular doubly-linked sibling ring |
| `+0x14` | `props_head` | Head of singly-linked 16-byte property list |
| `+0x18` | `props_tail` | Tail of property list |
| `+0x1C` | `wordlist_tail` | Tail of package dictionary (signed 32-bit relative link at `hdr+0x00`) |
| `+0x20` | `instance_hdr_size` | `0x00000024` |

### Property Node Struct (`16` bytes)
- `+0x00`: `next_prop` (uint32 BE VA, `0` = end)
- `+0x04`: `name_ptr` (uint32 BE VA → NUL-terminated ASCII property name)
- `+0x08`: `val_ptr` (uint32 BE VA → raw binary value, or getter XT if dynamic)
- `+0x0C`: `val_len` (uint32 BE byte length; **`0xFFFFFFFF`** marks a dynamic getter XT such as `available` and `translations` on `/cpus/@0`!)

### Broad Header Scan Completeness
Accepting all valid FirmWorks dictionary flag bytes (`b5 >= 0x98`, including `0xB8`/`0xBA`/`0xBC`/`0xBD`/`0xBE` for `value`/`variable`/`constant`/`field`/`defer` plus `0xBB`/`0xDB`!) found:
- **Quad (`PowerMac11,2`, `5.2.7f1`):** **`13,054`** named word instances (**`9,572`** unique names), `193` DT nodes, **`1,961`** raw properties, **`8,599`** per-package word entries (**`0`** missed headers during DT link walk!).
- **iMac (`PowerMac12,1`, `5.2.6f1`):** **`10,995`** named word instances (**`8,892`** unique names), `135` DT nodes, **`1,273`** raw properties, **`6,761`** per-package word entries.

---

## 2. Apples-to-Apples Complete Word Diff (`PowerMac11,2` `5.2.7f1` vs. `PowerMac12,1` `5.2.6f1`)

Comparing full broad scans + DT walks + vocabulary chains on **both** machines eliminates false positives caused by the older `all_5471_named_words.json` flag filter (`5,353` apparent diffs → **`816` TRUE Quad-only** unique names, **`777`** excluding the `39` live `ofc-serve` capture stub words!).

| Subsystem Category | Unique Quad-Only Words | Key Highlights |
| :--- | ---: | :--- |
| **`bcom5714_dual_gbe`** | **`442`** | Full Broadcom `BCM5704`/`BCM5714` driver + ring/BD dumpers (`#rxrcb`, `#txbd`, `.rxbd`, `.txbdhost`, `.txbdnic`, `.coal`, `.intmb`, `.nvram`, `.phy`, `.hstats`, `.nstatus`, `+showreset`, `+mem-debug`, `alloc-bcom-mem`) |
| **`core_forth_platform`** | **`157`** | XModem helpers (`'check-packet`, `'get-check`, `'read-buf`, `'send-check`, `'write-buf`, `<ack>`, `<can>`, `<eof>`, `<eot>`, `<nak>`, `<soh>`, `<stx>`, `?canceled`, `?retry`, `?timer`, `/serdev`, `/serial`, `/serport`), `Platform-do-Q63` (`^chip-fault`, `^codec-clock-mux`, `^codec-error-irq`), `save-mem-sig`, `display-unlit`, `throwbadxt` |
| **`smu_enclosure_sdb`** | **`113`** | `Enclosure-Q63` & `Pulsar` (`(finish-my-enclosure)`, `(make-my-smu-tree)`, `fix-pumps`, `calc-fmin`, `calc-mdiv`, `clk-tables`, `clk-slewing-profile`, `clk-spreading-profile`, `create-clkgen-property`, `create-slewing-properties`, `do-clockspreading-property`, `eeprom@`, `eeprom@4`, `enable-spreading`, `get-clock-2-profile`, `get-clock-4-profile`) |
| **`ofc_capture_stub_ignore`** | `39` | Live capture stub words injected at `0xFFA3F0F0..0xFFA40130` (`boot-empty`, `arp!`, `arp?`, `ofc-serve`, `opl2`, etc. — not BootROM) |
| **`u4_kodiak_dart`** | **`32`** | `DS1631` / `DS1775` / `MAX6690` thermal monitors (`check-external-diode`, `connect-gettemp`, `create-pdf-set-high-limits`, `create-pdf-set-limits`, `create-pdf-suppress-alarm`, `read-high-limit`, `read-low-limit`, `read-temp`, `reg-dump`, `sign-extend-byte`) |
| **`smutnik_sat_b0_b2`** | **`12`** | `SMUtnik` CPU-card SAT MCU methods (`adcs-bufr`, `extract-versions`, `get-mpu-id`, `get-partition`, `make-smu-adcs`, `raw-read-sat-partition`, `read-reg-bytes`, `sat-delay-read-ad`, `sat-get-delayed-data`, `sat-read-ad`, `setup?`, `write-reg-bytes`) |
| **`pci_capabilities_pcie`** | **`10`** | `(parse-capabilitieslist)`, `parse-capabilitieslist`, `(enable-msi-interrupt)`, `enable-msi-interrupt`, `(limit-max-payload)`, `limit-max-payload`, `limit-device-payload`, `<max-payload`, `>max-payload`, `>pci0.capabilitiespointer` |
| **`xmodem_serial`** | **`5`** | `xmodem`, `xmodem-crc`, `xmodem-1k`, `(xreceive)`, `(xtransmit)` |
| **`cpus_ppc970mp_smp_ipc`** | **`2`** | `^cpus`, `finish-platform-do-cpu` |
| **`diagnostics_debug`** | **`2`** | `flg-debugging` (XModem), `i2-test-agp-dma?` |
| **`ht_pci_bridges_io`** | **`1`** | `brctrl` |
| **`nvda_geforce6600`** | **`1`** | `get-mode` (live GeForce 6600 Option ROM method name difference) |
| **Total Unique Quad-Only** | **`816`** | (`777` BootROM/OptionROM + `39` live capture stub) |

**TRUE iMac-only (`136` total, ~`90` excluding `o*` iMac capture stub):** `backlight-on`/`backlight-off`, `ddc2ci-monitor-on`/`off`, `set-contrast`, `combo-out-sense`, `internal-mic-id`, `internal-speaker-id`, `m23-control-sensor`, `hd-sensor`/`odd-sensor`/`gpu-1/2-sensor`/`nb-1/2-sensor`, `go-high-op-point`/`go-low-op-point`, `pulsar-spread-*`, `smu-pulsar-turn-on-spreading`, `spreading-2/3-*`, `prev-lang:kbd`.

---

## 3. Proof: CPU `1.25 GHz` vs. `2.50 GHz` Frequency & PowerTune Slewing on `PowerMac11,2`

> **Bottom line:** The 4× `PPC970MP` cores **boot and run at full `2.50 GHz` (`0x9502F900`)** inside Open Firmware! The **`1.25 GHz` (`0x4A817C80`)** value seen on `/` (`clock-frequency`), `/cpus/@0..@3` (`bus-frequency`, `config-bus-frequency`), and `VPD[0x14]` is the **`2:1` Elastic Bus / Front-Side Bus (FSB) clock**, NOT a half-speed CPU boot clock.

### Verified Evidence Chain From `quad_of_ram.bin`
1. **CPU Device Tree Clocks (`/cpus/@0..@3`):**
   - `clock-frequency` = **`0x9502F900` (`2,500,000,000` Hz = `2.50 GHz`)** on all 4 cores (`cpu-version = 0x00440101`).
   - `bus-frequency` = `config-bus-frequency` = **`0x4A817C80` (`1,250,000,000` Hz = `1.25 GHz`)** — exact `2:1` FSB ratio.
   - `timebase-frequency` = `0x01FCA055` (`33,333,333` Hz).
   - `soft-reset` GPIOs: `0x89`, `0x8A`, `0x8B`, `0x8C` (`~sresets` @ `0xFF852830` → `0x80000089..0x8000008C`).
2. **SDB `0x14` (`api-baseline-data`) → `smu-get-mode-data` (`0xFF99D7B8`) → `power-mode-data`:**
   - Raw `sdb-partition-14`: `1406017f 828ffff4` + **2 operating points** (`8` B each):
     - Point 0 (`i=0`): `22 16 06 0B | 1E 1A 1D 84` → packed with `shift = 9` (`0xFF84D670 = 9`) into `(0 << 17) | 0x80010000 | ((0x22 << 9) & 0x6000) | (0x16 << 8) | (0x06 << 4) | 0x0B` = **`0x8001566B`** (**Step 1 = `2.50 GHz`, full speed!**)
     - Point 1 (`i=1`): `21 14 06 09 | 1D 18 1B 84` → `(1 << 17) | 0x80010000 | ((0x21 << 9) & 0x6000) | (0x14 << 8) | (0x06 << 4) | 0x09` = **`0x80035469`** (**Step 2 = `1.25 GHz`, half speed!**)
   - Matches `/cpus/@0` live property verbatim: `power-mode-data = <0x8001566B 0x80035469>`.
3. **PowerTune Hardware Registers (`SCOM`):**
   - `powertune@` (`0xFF99DA88`): reads PPC970MP **`PSR`** via **`SCOM 0x408001`**.
   - `powertune!` (`0xFF99DAC0`): writes **`0x00000000 <mode_word>`** to PPC970MP **`PCR`** via **`SCOM 0x0AA001`**.
   - `smu-power-tune` (`0xFF99DB08`) handles steps `1` (`smu-powertune-hi`), `2` (`smu-powertune-low`), and `4` (`smu-get-powertune-step-4`), updating `/smu` property `"powertune-step-point"`.
4. **SDB `0x1D` (`pref-oper-point-data`) → `get-oper-set-points` (`0xFF99DD70`):**
   - Raw `sdb-partition-1d`: `1d03017f 10101111 11 10 11 ff`
   - `+8` (`smu-normal-os-cpu-point`) = **`0x11`** (slew point `1`, PowerTune step `1`)
   - `+9` (`smu-restore-os-cpu-point`) = **`0x10`** (slew point `1`, PowerTune step `0`)
   - `+10` (`smu-normal-of-cpu-point`) = **`0x11`** (slew point `1`, PowerTune step `1`)
   - Live `/smu` properties confirm **`frequency-slew-point = 1`** and **`powertune-step-point = 1`**.
   - `(smu-slew-or-tune)` (`0xFF99DE20`) checks `(1 << (val & 0xF)) > 2`; for `0x11`, `1 << 1 = 2` (NOT `> 2`), so **no down-clocking occurs** in Open Firmware! And `smu-reduce-power` (`0xFF99DFF8`) is bypassed completely if NVRAM **`fmax-override`** is set (which also writes `fmax-override = 1` to `/`).
5. **External Clock Slewing (`Pulsar` + `Platform-do-Q63` + `no-slew-low`):**
   - `get-slew-point` (`0xFF9ACD88`) reads Pulsar `pll2-freq-slew-point-select & 7`; `write-slewing-profile` (`0xFF9AC870`) uploads Pulsar SRAM profiles (`Table00/30/35/60/70/75`, `PCI50`, `PCI100`, `PCIE50`).
   - `slew-high` (`0xFF9AE470`): `1 set-voltage slew-wait 0 set-frequency slew-wait`; `slew-low` (`0xFF9AE4B0`): `1 set-frequency slew-wait 0 set-voltage slew-wait`.
   - `finish-platform-do-slewing-done` (`0xFFA35568`) registers `slewing-done`, `set-vdnap0`, and `get-vdnap0` on `/` (`mac-io/gpio/slewing-done`, `mac-io/gpio/vdnap0`).
   - `set-of-slew-points` (`0xFF9ACEF0`) programs Pulsar `eeprom@4` mdiv dividers (`0x10`, `0x20`).

---

## 4. `SMUtnik` — Complete Anatomy of `sat@b0` & `sat@b2` (CPU-Card SAT MCUs)

Every Power Mac G5 Quad `PPC970MP` CPU card carries a dedicated **dual-bank, firmware-updatable SAT microcontroller** on `/smu@0/smu-i2c-control@0/i2c-bus@b/` (`sat@b0` = CPU A, `sat@b2` = CPU B), driven by Entry 2 parcel #28 **`SMUtnik`**. *(Note: OF RAM reports `mpu-id = 0x4E02` and does not embed a silicon vendor part-number string.)*

### Live Firmware & Identity Properties (Identical on Both `sat@b0` and `sat@b2`)
- `compatible = "smu-sat"`, `hwsensor-params-version = 2`
- **`mpu-id = 0x4E02`**, **`sat-version = 0x0068`** (`crc = 0x8731`)
- **Base bank:** `sat-base-version = 0x0068`, `base-crc = 0x8731`
- **Update bank:** `sat-update-version = 0x0068`, **`update-crc = 0xEBB6`**

### Complete Reverse-Engineered I2C Register Protocol (23 Methods)
| I2C Reg | R/W | Len | Method(s) | Purpose |
| :---: | :---: | :---: | :--- | :--- |
| `0x00` | R | `8` B | `extract-versions` | Running bank: `[crc(2), ?, mpu-id(2), ?, sat-version(2)]` |
| `0x02` | R | `8` B | `extract-versions` | Base bank: `[base-crc(2), ..., sat-base-version(2)]` |
| `0x03` | R | `8` B | `extract-versions` | Update bank: `[update-crc(2), ..., sat-update-version(2)]` |
| `0x08` | W | `2` B | `get-partition` | Select **SAT calibration/data partition ID** |
| `0x09` | R | `2` B | `get-partition` | Return partition byte length |
| `0x0A` | R | `4` B | `get-partition` | Read partition data 4 bytes at a time (each 16-bit half-word byte-swapped via `wbflip`) |
| `0x32`–`0x37` | **R/W** | `2` B | `read-raw` / **`write-raw`** | 6 core telemetry nodes per socket (`core-actual-vdd0/1`, `core-temp0/1`, `core-current0/1`) — all advertise **`sep-provides = "r/w", ...`**! |
| `0x38` / `0x39` | W/R | `1`/`2` B | `sat-read-ad` | Synchronous single-channel ADC read (`adc@0..7` = `CURR`, `VOLTS`, `TEMP`, `CORE REF`) |
| `0x47` / `0x48` / `0x4B` | W/R | `1`/`1`/`2` B | `sat-delay-read-ad`, `sat-get-delayed-data` | Batched/delayed read of up to 8 ADC channels (polls `0x47` up to `100 × 10 ms = 1 s`) |

**Flash/debug backdoors on SAT?** Unlike `/smu` (which exposes `smu-flash-sdb`, `flash-smu-pmu-cmd`, and debug opcodes), **OF's `SMUtnik` driver contains NO firmware-flashing commands** — only `extract-versions`, `get-partition` (read-only), ADC reads, and `write-raw` on `0x32..0x37`!

---

## 5. Exhaustive Sweep of Hidden Nooks, Debug Hooks & Quirks

| Feature / Gem | Address / Location | Technical Finding |
| :--- | :--- | :--- |
| **`XModem` Serial Loader** | `0xFF9787A8..0xFF979CE8` | Full built-in serial transfer engine (`xmodem`, `xmodem-crc`, `xmodem-1k`, `(xreceive)`, `(xtransmit)`, `flg-debugging`, 128 B & 1 KiB packets, `<ack>`/`<nak>`/`<eot>`/`<can>`). |
| **USB HID Secret Key Chord** | `0xFF860DBD` | Raw 5-byte sequence **`E0 E3 E2 12 09`** (USB HID LCtrl + LCmd + LOpt + `O` + `F`) checked directly inside console init! |
| **Per-PCI-ID NVRAM Debug Hook** | `id>config` @ `0xFF863D08` | Called by `byte-load-file` (`0xFF863DC0`); synthesizes **`"aapl,debug-<vid>,<did>"`** dynamically for every PCI Entry 2 parcel! |
| **`/ipc` Inter-Processor Console** | `0xFF86C2B8..0xFF86C348` | No `/ipc` DT node exists, yet core Forth implements `ipc-expect`, `ipc-cr`, `?ipc-write`, `?ipc-write#`, `cpu1-ipc`, `ipc[]` — hooked into `expect`/`cr` by `start-cpu#` so secondary cores can print over the monarch's console! |
| **`cidebug?`** | `0xFF8A0590` | Simple `0x10 dbg` flag — toggles Client Interface debug logging into OF's logger ring. |
| **`PCI-Capabilities`** | `0xFF979EE0..0xFF97A8E0` | Walks PCI/PCIe cap list (`>pci0.capabilitiespointer`), detects PM (`0x01`), AGP (`0x02`), MSI (`0x05`, `(enable-msi-interrupt)`), **Debug Port (`"Debug Capability Detected @ "`)**, and clamps PCIe Max Payload (`(limit-max-payload)`). |
| **`Device-Channel`** | Entry 2 #10 (`397` B) | Generic raw/scaled register helper (`dev-addr`, `read-raw`, `read-reg`, `scale`, `unscale`). |
| **`"Applying ATI hack"`** | `probe-slots` @ `0xFF982548` | If PCI vendor == `0x1002` (ATI), maps `0x10000` at `mem-addr-base`, temporarily assigns BAR `0x8018`, enables MEM (`0xFF000002`), ORs **`0x100000` into MMIO `+0x174`**, then restores config space! |
| **`crypt-password` vs. `sha1`** | `0xFF863270` / `0xFF88F078` | OF firmware password (`security-password`) is obfuscated with a trivial **single-byte `XOR 0xAA`** (`crypt-password`)! Meanwhile, Safe Sleep hibernation (`boot-signature` / `save-mem-sig`) implements a **full software SHA-1 stack** (`sha1@0xFF88F078`). |
| **`sidewindernapbug?` & `nt-hack?`** | `0xFF89AE41` / `0xFF855429` | Legacy PPC nap-bug flag (`" with Nap Bug"`) and Windows NT compatibility toggle (`nt-hack?`). |
| **Mfg / Factory / Rack Hooks** | `0xFF899B30`, `0xFF9B41D0`, `0xFF9B3DE0` | `mfg-serial-number` (`test-data-area +0x60`/`+0x128`), `mfg-customer-sw-config` (`+0x50`), `factory-rnin` (`RNIN`/`rnin`), and `do-rack-display` (checks Xserve bridge PCI **`3388:0026`**). |
| **`2 TB` Storage Guard** | `0xFF93D5D0` | `"WARNING: can't exceed 2 terabytes!"` in block storage/partition driver. |
| **Extra `aapl,debug-*` Hooks** | Various | `aapl,debug-cb` (CardBus), `aapl,debug-bps` (`bootpath-search`), `aapl,debug-<?>` (`delay`/`hide`), `aapl,debug-bcom` (BCM5714 reset trace). |
