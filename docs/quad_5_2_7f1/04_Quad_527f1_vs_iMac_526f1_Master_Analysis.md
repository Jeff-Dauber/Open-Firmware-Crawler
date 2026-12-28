# Power Mac G5 Quad (`PowerMac11,2` / `Q63`) BootROM `5.2.7f1` vs. iMac G5 (`PowerMac12,1` / `M33`) `5.2.6f1` — Master Technical Analysis

**Target Capture:** `g5_quad_11_2_20261220_033717`  
**BootROM:** `quad_bootrom_1mb.bin` (`1,048,576` B, SHA-256 `92bbe8bdd95d22b3e67dfbce481fec7fc7d7129cc5523ce99f9002452ba6d86e`), version **`5.2.7f1` (`0x000527F1`)**, built **`2005-09-30 15:31:03`** (`POST:21-SEP-2005`)  
**Comparison Baseline:** iMac G5 iSight (`PowerMac12,1`, `M23`/`M33`) `bootrom_full_1mb.bin` (`1,048,576` B, SHA-256 `17c995154fadd57da339d985145072fb47a7890c7493bd25369ae6f411cd8bd0`), version **`5.2.6f1` (`0x000526F1`)**, built **`2005-10-05 18:02:54`** (`POST:06-SEP-2005`)  
**Live OF RAM:** `quad_of_ram.bin` (`2,363,392` B @ `0xFF800000..0xFFA41000`), **`7,989` symbols** (`7,042` named FirmWorks words + `947` headerless colon words) + **`193` Device Tree nodes**  
**Reusable Analyzer:** [of_quad_527f1_analyzer.py](../../devtools/host/of_quad_527f1_analyzer.py)  
**Generated Artifacts:**
- ELF32 BE PPC: `quad_of_ram.elf` (`2,605,752` B, `7,989` disambiguated symbols)
- Ghidra Symbol Table: `quad_of_symbols.sym` (`293,992` B, `8,182` lines = `7,989` words + `193` DT phandles)
- Unpacked Entry 2 Parcels (`47` parcels + `detokenized/*.fth`): `parcels_manifest.json`
- Broadcom `BCM5714` & HT/PCI-X: `01_quad_bcom5714_and_ht_pcix.fth` (`293,967` B)
- Relocated `NVDA` GeForce 6600 & U4 PCIe: `02_quad_nvda_geforce6600_and_pcie.fth` (`291,541` B)
- SMU, Liquid Pumps, 4-Way `PPC970MP` SMP, Timers & Credits: `03_quad_smu_pumps_and_4way_smp.fth` (`132,844` B)
- Machine-readable Analysis Summary: `quad_analysis_summary.json`

---

## 1. Physical `1 MiB` BootROM Map & Bank Integrity (`5.2.7f1` vs. `5.2.6f1`)

Both platforms share Apple's identical dual-bank A/B flash geometry (`Bank 0` @ `0xFFF08000..0xFFF7FFFF`, `Bank 1` @ `0xFFF80000..0xFFFFFFFF`, shared `boot-beep` chime @ `0xFFFF1B20`). Surprisingly, Quad `5.2.7f1` carries an **earlier BootROM build timestamp** (`2005-09-30`) than iMac `5.2.6f1` (`2005-10-05`), yet a **newer POST build** (`21-SEP-2005` vs. `06-SEP-2005`).

| Region / Metric | Quad `PowerMac11,2` (`5.2.7f1`) | iMac `PowerMac12,1` (`5.2.6f1`) | Notes |
| :--- | :--- | :--- | :--- |
| Low Header Version (`+0x04`) | `0x000527F1` | `0x000526F1` | BCD build date: `20050930` vs. `20051005` |
| VPD HWI Board ID (`Entry 1`) | `Q63Proto` (`0x22C2`) / `Q63` (`0x30C1`) | `M23` (`0x1081`) / `M33R1.2` (`0x0301`) | `VPD[0x00..0x03]` = `c03c 22c2` (Quad), `c03c 0301` (iMac) |
| VPD SysClk / Bus / Aux Clocks | `1,250 MHz` / `66.67 MHz` / `400 MHz` | `1,000 MHz` / `66.67 MHz` / `400 MHz` | `VPD[0x14] = 0x4A817C80` vs. `0x3B9ACA00` |
| VPD HWI Flags (`+0x0C..+0x0F`) | `80 60 21 05` | `81 c0 01 00` | Governs early button GPIO, U4 DDR2, PLL flags |
| VPD MLB Serial (`+0xC0`) | `<REDACTED_MLB>` | `<REDACTED_IMAC_SERIAL>` | `VPD[0xE8]` is `0x00 × 8` on Quad vs. `"M33R1.2` on iMac |
| VPD Ethernet Bytes (`+0x80`) | `ea 001451xxxx7c 2715a82001 fffeffff` | `ea 001451xxxx0c f6fffffffffffeffff` | Note: live `bcom5714` DT MACs are `00:14:51:XX:XX:F2` / `:F3` (from Broadcom SEEPROM/NVRAM) |
| Bank 0 Whole-Bank Adler-32 | `0xBECA915E` (OK) | `0x08F3BC4E` (OK) | Over `0xFFF08000..0xFFF7FFFC` |
| Bank 1 Whole-Bank Adler-32 | `0xEEEC8109` (OK) | `0x4642AD43` (OK) | Over `0xFFF80000..0xFFFFFFFC` |
| Bank 0 vs. Bank 1 Byte Diff | **5 bytes** (over `0x71B20` B) | **6 bytes** (over `0x71B20` B) | Only `+0x29..+0x2A` (`boot-beep` offset `0x0E9B20` vs `0x071B20`) and `+0xD688..+0xD68B` (Entry 0 Adler-32: `0x30B6D9F4` vs `0x1E7ED96D`) |
| Entry 0 (POST + Dumpster) | `0x0000D68C` (`54,924` B incl. hdr) | `0x0000D6E8` (`55,016` B incl. hdr) | Quad is `92` B shorter overall |
| Entry 1 (Compressed OF Core) | `0x08D6A0`, `285,844` B (`0x45C94`) | `0x08D700`, `285,668` B (`0x45BE4`) | Bounded unpack: **`497,005` B** (SHA-256 `7a511312…11f4`) vs. `496,732` B |
| Entry 1 `version1` FCode | `+0xC600`, `446,234` B, ck **`0xDD61` (OK)** | `+0xC630`, `445,933` B, ck `0xA843` (OK) | Unbounded `unpacked_bootrom/bank1_entry1_unpacked.bin` (`941,524` B) ran past `0x45C94` |
| Entry 2 (Driver Parcels) | `0x0D3340`, `110,152` B (`0x1AE44` + 4B), **47 parcels** | `0x0D3300`, `89,552` B (`0x15DCC` + 4B), **37 parcels** | Alloc hint `0x000AF8C0` (`719,040` B) vs. `0x0009E6E0` (`648,928` B); Bank 0 == Bank 1 identical |
| Free Flash (Bank 0 / Bank 1) | **`40,564` B / `14,744` B** | `61,228` B / `35,408` B | Tighter Bank 1 headroom (`14.4 KiB`) due to 47 parcels |
| `boot-beep` Chime (`0xFFFF1B20`) | `58,568` B (`0xE4C8`) | `58,568` B (`0xE4C8`) | **Byte-identical** (`True`) between Quad and iMac |

### Low `16 KiB` Diff (`0xFFF00000..0xFFF03EFF`)

Across the entire `16,128`-byte low reset/vector/ESCC/Adler-32 block, **only 6 bytes differ** between `5.2.7f1` and `5.2.6f1`:
- `0xFFF00006`: `0x27` vs `0x26` (version byte `5.2.7f1` vs `5.2.6f1`)
- `0xFFF0000A..0xFFF0000B`: `0x0930` vs `0x1005` (build date `09/30` vs `10/05`)
- `0xFFF03EFC..0xFFF03EFD`: `0xF64C` vs `0xDCF2` (header checksum/tail)
- `0xFFF03EFF`: `0x26` vs `0x01` (checksum/config byte)

Everything else — PPC970 vectors, ESCC `scca` (`0x80013020` @ `57,600 8N2`), 5-second power/programmer's button dual-bank failover, and Adler-32 verifier — is **100% byte-identical**.

---

## 2. Bare-Metal POST (`POST:21-SEP-2005`) & `"### Dumpster ###"` Monitor Diff

- **Retail Bypass Patch:** **Identical.** `0xFFF0994C` (Bank 0) / `0xFFF8194C` (Bank 1) holds `0x48000160` (`b 0xFFF09AAC`), short-circuiting the 5-second `scca` Carriage Return (`0x0D`) poll at `0xFFF09950` (`bl 0xFFF09AB8`).
- **Command Dispatch Table:** **Identical.** Located at `0xFFF0B668` (Bank 0) / `0xFFF83668` (Bank 1) with the exact same **77 commands** (`?`, `s`, `t`, `g`, `x`, `dm`, `sb`, `sw`, `sl`, `si`, `db`, `dw`, `dl`, `rdlf`, `wrlf`, `w64`, `r64`, `fill`, `con`, `coff`, `td`, `r0`–`r31`, `cr`, `lr`, `ctr`, `srr0`, `srr1`, `pir`, `msr`, `br`, `brc`, `dms`, `dmt`, `gtdy`, `t0`–`t6`, `t8`, `t9`, `tb`, `a`, `q`) and identical handler offsets.
- **SCOM in Entry 0:** None (`0` references to `SPR 276`/`277` in Entry 0, identical to `5.2.6f1`).
- **Key Functional Change in Entry 0 (`0xFFF0B99C`):** Quad `5.2.7f1` (`POST:21-SEP-2005`) inserts a **`0x3C`-byte (60-byte) 4-pair DIMM bank failure scan loop** (matching `PowerMac11,2`'s 8-slot / 4-pair `Bank0..Bank7` DDR2 layout):
  ```asm
  0xFFF0B99C: bge  cr2, 0xFFF0B9D8     ; U4 path check
  0xFFF0B9A0: li   r15, 0              ; pair index: 0, 2, 4, 6
  0xFFF0B9A4: mr   r1, r15
  0xFFF0B9A8: bl   0xFFF11BF8          ; query bank mask
  0xFFF0B9AC: rlwinm. r1, r1, 16, 0, 11 ; mask 0xFFF00000
  0xFFF0B9B0: beq  0xFFF0B9C8
  0xFFF0B9B4: srwi r1, r18, 24         ; failing-bank bitmap
  0xFFF0B9B8: li   r0, 3               ; 2-bit pair mask
  0xFFF0B9BC: slw  r0, r0, r15
  0xFFF0B9C0: and. r0, r0, r1
  0xFFF0B9C4: beq  0xFFF0B9E4
  0xFFF0B9C8: addi r15, r15, 2
  0xFFF0B9CC: cmplwi r15, 8
  0xFFF0B9D0: blt  0xFFF0B9A4
  0xFFF0B9D4: b    0xFFF08850          ; blink failure code
  ```
- **Code Alignment Shift:** Over `0xFFF0EF28..0xFFF12600` (`14,040` B), **`13,999` bytes match identically at a `+0x4C` shift** in Quad (`0xFFF08038..0xFFF0807C` call targets all shift `+0x4C`, e.g., `0xFFF122C0` vs `0xFFF12274`). Near the tail (`0xFFF137E0..0xFFF1568C`), `5.2.7f1` trims `0xA8` bytes for a net `-92` B size.

---

## 3. Bounded Entry 1 Diff & `get-config` NVRAM Hooks

Comparing bounded Entry 1 (`497,005` B vs `496,732` B) shows nearly identical core FirmWorks code plus **surgical `5.2.7f1` additions**:
- **New PCI/PCIe Capability Engine:** `PCI-Capabilities`, `>pci0.capabilitiespointer`, `parse-capabilitieslist`, `limit-max-payload`, `enable-msi-interrupt`.
- **Safe Sleep / Hibernation SHA-1 Hook:** `save-mem-sig` (plus full software SHA-1 stack: `sha1@0xFF88F078`, `sha1-calculate-temp-for-i`, etc. used in `(init-program)` when `boot-signature` is set).
- **Diagnostics / Video / Safety Guards:** `display-unlit`, `EXECUTE/DEFER error; xt=0` (`throwbadxt`), `i2-test-agp-dma?`.
- **Entry 1 Build Identity:** `5.2.7f1` / `09/30/05` / `15:31:03` vs. `5.2.6f1` / `10/05/05` / `18:02:54`.

### Complete `get-config` (36 Call Sites) & `get-config?` (1 Call Site) NVRAM Hooks in `quad_of_ram.bin`

Every `get-config` key checked during cold boot, probing, thermal calibration, networking, display setup, and MultiBoot:

| Subsystem | NVRAM Variable(s) | Caller Word(s) | Effect |
| :--- | :--- | :--- | :--- |
| Core Boot / Env | `boot-command`, `gmt-offset`, `use-nvramrc?`, `nvramrc`, `ram-size` | `bye`, `local-time&date`, `_cold-init`, `set-config-changed` | Boot command fallback, TZ offset (`×3600` s), NVRAM script eval, RAM-size change flag |
| Banner / Diagnostics | `oem-banner?`, `oem-banner`, `diag-switch?`, `diag-device`, `diag-file`, `aapl,debug-<?>` | `banner`, `diagnostic-boot`, `diagnostic-mode?`, `(<?>)`, `obp-tftp:open` | Custom banner, diag boot, `delay` (`500 ms`) or `hide` debug breakpoint mode |
| Logging & Disk/TDM | `aapl,debug-logger`, `aapl,debug-disk-load`, `aapl,debug-tdm`, `favor-shadow-partitions?` | `(set-logger-runtime)`, `probe-pci`, `target-mode`, `use-shadows?` | Logger bitmask, early `hd:` probe print, Target Disk Mode trace/no-icon, shadow partitions |
| Safe Sleep / Hibernation | `boot-signature`, `mem-sig` (+ `save-mem-sig`, `boot-image`, `boot-image-key`) | `(init-program)`, `init-fast-boot` | SHA-1 verification of `<CHRP-BOOT>` hibernation image & memory-signature tracking |
| Network / Broadcom | `default-server-ip`, `about-path`, `save-k2-gmac`, **`BCOM-size`**, `aapl,debug-bcom` | `enet>pad`, `about`, `finish-init-sb`, `alloc-bcom-mem` (×2), `BCOM` | Default TFTP server, `about\serverside.of`, keep K2 GMAC, override `0x200000` (2 MB) BCM5714 DMA heap |
| MultiBoot | `aapl,debug-mb`, `skip-netboot?`, `aapl,debug-mbv`, `bootable-devices`, `aapl,save-devices` | `init-show-search`, `init-skip-enet`, `init-show-version`, `get-saved-devices`, `(multi-boot)` | `no-boot` dry-run, skip netboot, print version, reuse saved device list |
| Display / Factory | `factory-rnin`, `display-overrides` | `kbd:open`, `scan-for-factory-rnin`, `scan-for-display-overrides` | `RNIN`/`rnin` factory override, per-connector EDID/no-hotplug/`dont-save-nvram` flags |
| Power / Clocks / Calibration | **`fmax-override`**, `no-slew-low`, `remove-slewing-interrupts`, `set-flush-on-lock`, `ignore-calibration-check` | `set-normal-os-cpu-point`, `smu-reduce-power`, `finish-clock-generation`, `finish-misc`, `check-calibration`, `get-spreading-percentage` | Skip SMU slew/power reduction (sets `fmax-override=1` on `/`), keep CPUs high, strip `slewing-done` IRQ, set `flush-on-lock` on `cpu0`, skip MLB calibration check |
| Serial | `AAPL,debug-scc` | `(scc-quiesce)` | Skip quiescing SCC clocks/GPIOs on exit to OS X |
| Netboot Retries (`get-config?`) | `BOOTP-RETRIES`, `BSDP-RETRIES`, `TFTP-RETRIES`, `default-client-ip`, `default-gateway-ip`, `default-router-ip`, `default-bootp-vexts` | `obp-tftp:open` | Retry counts & static fallback network configuration |

---

## 4. Complete Entry 2 Archive Audit — All 47 Quad Parcels vs. 37 iMac Parcels

Unpacked into `unpacked_parcels` (`NEW=30`, `CHANGED=17`, `IDENTICAL=0`, `IMAC_ONLY=20`). Note that all 17 shared parcels show small FirmWorks token-offset shifts (e.g., `PCI-PCI` is `2,002` B on both machines with 122 bytes shifted by a small constant token-base delta plus header checksum `0xA7D9` vs `0xA58D`), indicating recompilation against a slightly larger dictionary rather than wholesale driver rewrites.

| # | Parcel Name | Bank 1 VA | Comp B | Unp B | PCI Match / Class | FCode / Checksum | vs. `5.2.6f1` |
| ---: | :--- | :---: | ---: | ---: | :--- | :--- | :--- |
| 0 | **`PCI-CARDBUS`** | `0xFFFD3340` | `4,476` | `6,740` | Class `0x00060700` | `0xFD/0x08`, `6,723` B, `0x6434` (OK) | **NEW** |
| 1 | `PCI-PCI` | `0xFFFD44DC` | `1,484` | `2,002` | Class `0x00060400` | `0xFD/0x08`, `1,985` B, `0xA7D9` (OK) | CHANGED |
| 2 | `usb-openhci` | `0xFFFD4AC8` | `10,568` | `16,595` | Class `0x000C0310` | `0xFD/0x08`, `16,578` B, `0xE612` (OK) | CHANGED |
| 3 | `firewire-OHCI` | `0xFFFD7430` | `16,484` | `24,417` | Class `0x000C0010` | `0xFD/0x08`, `24,400` B, `0x9C5E` (OK) | CHANGED |
| 4 | `uata` | `0xFFFDB4B4` | `4,888` | `7,136` | `106b:0043`, `106b:0050` | `0xFD/0x08`, `7,102` B, `0x92ED` (OK) | CHANGED |
| 5 | `k2-gmac` | `0xFFFDC7EC` | `5,592` | `8,688` | `106b:004c`, `106b:0051` | `0xFD/0x08`, `8,649` B, `0x4A84` (OK) | CHANGED |
| 6 | `sata` | `0xFFFDDDE4` | `1,332` | `1,682` | `1166:0240` | `0xFD/0x08`, `1,665` B, `0x0F8A` (OK) | CHANGED |
| 7 | `pci80211` | `0xFFFDE338` | `900` | `1,072` | `14e4:4301`, `14e4:4320` | `0xFD/0x08`, `1,037` B, `0x3D67` (OK) | CHANGED |
| 8 | **`BCOM`** | `0xFFFDE6DC` | `14,596` | `24,584` | **`14e4:1648`, `14e4:166a`** | `0xFD/0x08`, `24,513` B, `0xB9A0` (OK) | **NEW** |
| 9 | **`XModem`** | `0xFFFE2000` | `3,244` | `4,781` | — | `0xFD/0x08`, `4,764` B, `0xD20F` (OK) | **NEW** |
| 10 | **`Device-Channel`** | `0xFFFE2CCC` | `312` | `397` | — | `0xFD/0x08`, `380` B, `0x771F` (OK) | **NEW** |
| 11 | `scc` | `0xFFFE2E24` | `904` | `1,054` | — | `0xFD/0x08`, `1,037` B, `0x227E` (OK) | CHANGED |
| 12 | `VSP` | `0xFFFE31CC` | `556` | `642` | — | `0xFD/0x08`, `625` B, `0xC0CA` (OK) | CHANGED |
| 13 | `sb-mpic` | `0xFFFE3418` | `176` | `180` | — | `0xFD/0x08`, `163` B, `0x32A1` (Δ=`0x0020`)* | CHANGED |
| 14 | **`PCI-Capabilities`** | `0xFFFE34E8` | `988` | `1,743` | — | `0xFD/0x08`, `1,726` B, `0x6CE9` (OK) | **NEW** |
| 15 | **`i2c-bus-legacy`** | `0xFFFE38E4` | `236` | `324` | — | Headerless tokens | **NEW** |
| 16 | **`Pulsar`** | `0xFFFE39F0` | `3,964` | `7,570` | — | `0xFD/0x08`, `7,553` B, `0x8F29` (OK) | **NEW** |
| 17 | **`Pulsar-sys-clock`** | `0xFFFE498C` | `284` | `329` | — | `0xFD/0x08`, `312` B, `0x6253` (OK) | **NEW** |
| 18 | `smu` | `0xFFFE4AC8` | `10,116` | `17,417` | — | `0xFD/0x08`, `17,400` B, `0x18D3` (OK) | CHANGED |
| 19 | **`smu-fans`** | `0xFFFE726C` | `520` | `752` | — | `0xFD/0x08`, `735` B, `0xF46A` (OK) | **NEW** |
| 20 | **`smu-motor`** | `0xFFFE7494` | `316` | `382` | — | `0xFD/0x08`, `365` B, `0x6BDC` (OK) | **NEW** |
| 21 | `smu-umotor-control` | `0xFFFE75F0` | `292` | `307` | — | `0xFD/0x08`, `290` B, `0x6440` (OK) | CHANGED |
| 22 | `smu-umotor` | `0xFFFE7734` | `836` | `1,210` | — | `0xFD/0x08`, `1,193` B, `0x3224` (OK) | CHANGED |
| 23 | `smu-i2c-controller` | `0xFFFE7A98` | `372` | `431` | — | `0xFD/0x08`, `414` B, `0x8833` (OK) | CHANGED |
| 24 | **`smu-i2c-bus`** | `0xFFFE7C2C` | `312` | `445` | — | `0xFD/0x08`, `428` B, `0x98BC` (OK) | **NEW** |
| 25 | **`smu-motors`** | `0xFFFE7D84` | `252` | `278` | — | `0xFD/0x08`, `261` B, `0x4F44` (OK) | **NEW** |
| 26 | **`smu-sensors`** | `0xFFFE7EA0` | `292` | `418` | — | `0xFD/0x08`, `401` B, `0x86E3` (OK) | **NEW** |
| 27 | **`smu-switches`** | `0xFFFE7FE4` | `252` | `251` | — | `0xFD/0x08`, `234` B, `0x52E4` (OK) | **NEW** |
| 28 | **`SMUtnik`** | `0xFFFE8100` | `1,076` | `1,375` | — | `0xFD/0x08`, `1,358` B, `0xAFEF` (Δ=`0x0080`)* | **NEW** |
| 29–34 | **`Table00/30/35/60/70/75`** | `0xFFFE8554..` | `752..1,016` | `5,285..7,181` | — | 6 Pulsar slew/spread tables (all OK) | **NEW** |
| 35–37 | **`PCI50` / `PCI100` / `PCIE50`** | `0xFFFE9B88..` | `824..960` | `5,693..6,689` | — | 3 PCI/PCIe spread tables (all OK) | **NEW** |
| 38 | `sata-disk` | `0xFFFEA68C` | `4,288` | `6,305` | — | `0xFD/0x08`, `6,288` B, `0xDBB9` (OK) | CHANGED |
| 39 | `HT-BRIDGE` | `0xFFFEB76C` | `1,836` | `2,527` | — | `0xFD/0x08`, `2,510` B, `0x4176` (OK) | CHANGED |
| 40 | `K2-BRIDGE` | `0xFFFEBEB8` | `1,724` | `2,417` | — | `0xFD/0x08`, `2,400` B, `0x1C9D` (OK) | CHANGED |
| 41 | **`DS1631`** | `0xFFFEC594` | `504` | `576` | — | `0xFD/0x08`, `559` B, `0xB2B2` (OK) | **NEW** |
| 42 | **`DS1775`** | `0xFFFEC7AC` | `704` | `856` | — | `0xFD/0x08`, `839` B, `0x2260` (OK) | **NEW** |
| 43 | **`MAX6690`** | `0xFFFECA8C` | `1,268` | `3,042` | — | `0xFD/0x08`, `3,025` B, `0x8400` (OK) | **NEW** |
| 44 | **`Q63`** | `0xFFFECFA0` | `656` | `1,399` | — | Headerless board slot & 8-DIMM map | **NEW** |
| 45 | **`Platform-do-Q63`** | `0xFFFED250` | `1,580` | `4,221` | — | Headerless GPIO/clock/ECC/CPU `platform-do` | **NEW** |
| 46 | **`Enclosure-Q63`** | `0xFFFED89C` | `2,248` | `6,014` | — | `0xFD/0x08`, `5,997` B, `0xB37E` (OK) | **NEW** |

*\*Note: `sb-mpic` (Δ=`0x0020`, same build-pipeline artifact as `5.2.6f1`) and `SMUtnik` (Δ=`0x0080`) carry tiny post-checksum header deltas.*  
*`iMac`-only parcels (`20` removed from Quad): `ATI-RV370Apollo` (no embedded GPU ROM — Quad uses discrete PCIe GeForce 6600!), `M23`, `Platform-do-M23`, `i2c-temp-monitor`, `i2c-temp-sensor`, `pulsar-slew2-tbl`, `pulsar-spread2-tbl{25,30,55,60,65}`, `pulsar-spread3-pci{50,100}`, `smu-attached-sensor`, `smu-pulsar-sysclk-control`, `smu-pulsar2`, `smu-sensor-monitor`, `u4-i2c`, `u4-i2c-bus`, `u4-i2c-sensors`.*

### Highlights of New Quad-Exclusive Parcels
- **`SMUtnik` (`sat` / `smu-sat`):** Driver for the two **CPU-card SAT microcontrollers** (`sat@b0` on CPU A, `sat@b2` on CPU B, hanging off `/smu/smu-i2c-control/i2c-bus@0b`). Exposes `sat-version`, `sat-base-version`, `sat-update-version`, `base-crc`, `update-crc`, `mpu-id`, `core-actual-vdd0/1`, `core-temp0/1`, `core-current0/1`, and `adc@0..7`.
- **`XModem`:** Full serial XModem transfer engine (`(xreceive)`, `(xtransmit)`, `<ack>`, `"Cancelled by user"`, `"Cancelled by remote"`, trace flags).
- **`BCOM`:** Dual-device Broadcom Gigabit Ethernet driver matching both **`14e4:1648` (BCM5704)** and **`14e4:166a` (BCM5714)**. Contains full 4-step hardware reset diagnostics (`aapl,debug-bcom`), `BCOM-size` DMA heap override (default `0x200000` = 2 MB), and ring/BD dumpers (`.rxbd`, `.txbdhost`, `.txbdnic`, `.coal`, `.intmb`, `.nvram`, `.phy`, `.hstats`, `.nstatus`).
- **`Device-Channel`:** Generic raw/scaled register reader (`dev-addr`, `read-raw`, `read-reg`, `scale`, `unscale`). *(Caveat: in `unpacked_parcels/detokenized/10_Device-Channel.fth`, local token `0x0801` collides with `fix-pumps`'s token in the live table — `fix-pumps` actually resides in `Enclosure-Q63`.)*
- **`Q63` Board Topology:** Maps PCI slots (`0,SLOT-1`, `2,BRIDGE-2`, `4,GIGE`, `0,SLOT-3`, `0,BRIDGE-E4`, `0,SLOT-2`, `0,SLOT-4`), K2 (`15,GEM`, `7,MAC-IO,1,WIRELESS,11,USB2`, `12,S-ATA,13,U-ATA,14,FW`), and all 8 DIMM slots / 8 banks (`DIMM0/J6700`..`DIMM7/J7400`).

---

## 5. `finish-bcom`, Live `NVDA` GeForce 6600 & `U4` PCIe Architecture

- **`finish-bcom` (`0xFF9BC290`, called by `(finish-the-tree)` @ `0xFF9BC3F8`):**
  - On `pci2` (PCI-X bridge above BCM5714), deletes `"interrupt-map"` and `"interrupt-map-mask"`.
  - On `pci2/@4` (port 0, `05:04.0`): sets `"location"="1"`, fetches MAC from VPD/NVRAM slot **`0x42`** (or `0x36` on alt board flag `^0xff855f10`), calls `set-mac-address`.
  - On `pci2/@4,1` (port 1, `05:04.1`): sets `"location"="2"`, fetches MAC from slot **`0x43`** (or `0x39`), calls `set-mac-address`.
  - Live `bcom5714` packages occupy `0xFF9F2950..0xFF9FE418` and `0xFF9FE418..0xFFA0A080` (~48 KiB each).
- **Live Relocated `NVDA` GeForce 6600 (`10de:0141`, rev `0xA2`, PCIe ×16 @ `2.5 GT/s`):**
  - Evaluated from the card's own Option ROM into `0xFFA0A000..0xFFA32637`: **`41` named methods + `743` headerless colon words** across 5 DT nodes:
    - `/pci/NVDA,Parent` (`0xFFA0A080..0xFFA304B8`)
    - `/pci/NVDA,Parent/NVDA,Display-B` (`0xFFA304B8..0xFFA312C8`)
    - `/pci/NVDA,Parent/NVDA,Display-A` (`0xFFA312C8..0xFFA31EE8`)
    - `/pci/NVDA,Parent/sensor-parent` (`0xFFA31EE8..0xFFA32088`)
    - `/pci/NVDA,Parent/sensor-parent/gpu-diode-temperature` (`0xFFA32088..0xFFA323F0`)
  - *Boundary Note:* `0xFFA32638..0xFFA3F0EF` holds USB/ADB HID (`get-key-map`, `get-event`) + `Platform-do-Q63` (`finish-platform-do-slewing-done`, `-sound-gpioa/c`, `-clock`, `-ecc`, `-cpu`), and `0xFFA3F0F0..0xFFA40130` holds the live `ofc-serve` capture stub.

---

## 6. Liquid-Cooling Pumps, `Enclosure-Q63`, `4-Way PPC970MP` SMP, SCOM & SMU Watchdog/Timers

### A. Dynamic Pump Auto-Detection (`fix-pumps` @ `0xFF8958B0`)
Called by `(finish-my-enclosure)` (`0xFF895A40`):
1. Opens `/smu/smu-i2c-control/i2c-bus@b`.
2. Writes `0x00` to I2C slave **`0x30`**, register **`0x02`** (`write-i2c-at`), then reads 1 byte from slave **`0x30`**, register **`0x00`** (`read-i2c-at`).
3. Computes `byte 0x10 /mod` (leaves `( low_nibble high_nibble )` on stack):
   - If **high nibble** (`quot`) == `0x0F`, deletes the node matching `location = "CPU B PUMP"`.
   - If **low nibble** (`rem`) == `0x0F`, deletes the node matching `location = "CPU A PUMP"`.

*(Note: `Enclosure-Q63` populates 9 RPM fans/pumps under `/smu/rpm-fans`, 4 U4 I2C thermal monitors `@94/@96/@98/@9C`, `power-sensor@17` `Slots Power`, and 8 GPI switches incl. `air-deflector-signal` @ 0 and `overtemp-signal` @ 5.)*

### B. 4-Way `PPC970MP` SMP Bring-Up (`start-cpu#` @ `0xFF86CD28`) & `SCOM`
- **4 Core Phandles (`cpu#-phandles` @ `0xFF852800`):** `0xFF89D680`, `0xFF89EB70`, `0xFF89F248`, `0xFF89F920`.
- **4 Soft-Reset GPIOs (`~sresets` @ `0xFF852830`):** **`0x80000089`** (CPU A0), **`0x8000008A`** (CPU A1), **`0x8000008B`** (CPU B0), **`0x8000008C`** (CPU B1).
- **Trampoline & Handshake:** `start-cpu#` writes `cpu1-startup-xfer` (`lis r0, 0x1FF7; ori r0, r0, 0xFA00; mtctr r0; bctrl`) to `0xFFF00` / low vector, writes `real_base >> 4` to `0x88`, startvec args to `0x84`/`0x90`/`0x94`/`0x98`, clears `0x8C`, flushes caches, writes `0x04` to `~sresets[cpu#]`, and polls `^0xff853aa0` for **`0xDEADBEEF`** (`5,000 ms` timeout, `"CPU didn't start"`). `(cpu1-startup-code)` (`0xFF86CA40`) sets `HID1 |= (0x0020 << 32)`, clears `HID4 &= ~(0x0100 << 32)`, clears `HIOR = 0`, and posts `0xCAFE...`.
- **`PPC970MP` Check in `scom@` (`0xFF8476A8`):** Reads `PVR`; if `(PVR >> 16)` is **`0x44` (`PPC970MP`)** or **`0x3C` (`PPC970FX`)**, or `(PVR & 0xFFFF) == 0x1100`, skips the legacy `rldicr r20, r20, 1, 62` 1-bit `SCOMD` alignment shift.

### C. Pre-OS SMU Watchdog / Boot Timer Audit & `get-smu-data-block-record`
- **`get-smu-data-block-record-cmd` (`0xFF99B408`)**: Sends 9-byte SMU command `[0xEE, 0x07, 0x02, 0x04, addr32_be, len8]`, polled in `0x0E`-byte (14-byte) chunks by `move-smu-data-block` (`0xFF99B4D0`).
- **Pre-OS SMU Watchdog / Timer Words:** `/smu` defines `set-pwrup-timer-cmd` (`0xFF999E80`), `get-pwrup-timer-cmd` (`0xFF999EB8`), `disable-pwrup-timer-cmd` (`0xFF999EF0`), `smu-set-timer` (`0xFF99A290`), `smu-get-timer` (`0xFF99A2C0`), `smu-disable-timer` (`0xFF99A308`), `disableboottimer` (`0xFF99A340`), `smu-set-shutdown-timer` (`0xFF99AA68`), `smu-get-shutdown-timer` (`0xFF99AAD8`), and `shutdowntimer` (`0xFF99AB08`). **Exhaustive caller scan across all compiled colon words in `quad_of_ram.bin` found zero callers** for `disableboottimer`, `smu-set-timer`, `smu-get-timer`, `smu-set-shutdown-timer`, `shutdowntimer`, `set-pwrup-timer-cmd`, or `disable-pwrup-timer-cmd` — Open Firmware **does not arm any pre-OS SMU watchdog or boot timer** during cold boot.

---

## 7. SMU SDB Partition Diff: `26` Quad vs. `33` iMac

Quad SDB Bank 0 uses `1,400` B (Bank 1 erased, CRC-16 `0x04AA` verified). Complete comparison across all `36` union IDs (`3` Quad-only, `10` iMac-only, `23` shared: `8` identical, `11` same-len diff data, `4` diff len):

| ID | Name | Status | Quad B | iMac B | Notable Data / Diff |
| :---: | :--- | :--- | ---: | ---: | :--- |
| `0x01` | `header-data` | DIFF DATA | `12` | `12` | Config ID **`0x63020100`** (`Q63`) vs. **`0x33120100`** (`M33`)! |
| `0x04` | unknown | DIFF DATA | `8` | `8` | `039fffff` vs. `010fffff` |
| `0x06` | unknown | **IMAC_ONLY** | — | `20` | Flags `0x3F`; ASCII MLB serial `<REDACTED_IMAC_SERIAL>` |
| `0x11` | unknown | **IMAC_ONLY** | — | `12` | Flags `0x3F`; ASCII `RJA` |
| `0x12` | `cpu-fvt-data` | DIFF DATA | `16` | `16` | `e60e80b2 ff550014 33130000` vs. `6e0ac049 df550014 9a110000` |
| `0x13` | unknown | IDENTICAL | `72` | `72` | Identical V/F table |
| `0x14` | `api-baseline-data` | DIFF DATA | `24` | `24` | Platform baseline params |
| `0x16`–`0x1A` | unknown | **IMAC_ONLY** | — | `244/24/8/8/12` | iMac thermal/display/fan-curve blocks |
| `0x1C` | `max-sysclk-freq-data` | DIFF DATA | `8` | `8` | `e60e80b2` vs. `6e0ac049` (matches `0x12` bytes `+4..+7` and entries in `0x3D`!) |
| `0x1D` | `pref-oper-point-data` | IDENTICAL | `12` | `12` | `10101111111011ff` |
| `0x21` | unknown | **IMAC_ONLY** | — | `24` | Ver 2 (`003c0000 001c0000 ...`) |
| **`0x22`** | **`rpm-data`** | **QUAD_ONLY** | **`152`** | — | **9 fan/pump RPM specs (`0x00..0x08`, `0x64` header)** |
| `0x25` | `sensor-tree-data` | **IMAC_ONLY** | — | `8` | `033cffff` |
| **`0x29`** | unknown (fan PID/tbl) | **DIFF LEN** | **`296`** | `104` | **9 fan/pump entries (`0x00..0x08`) vs. 3 (`0x00..0x02`)** |
| `0x37`, `0x38`, `0x3C`, `0x3D`, `0x48`, `0x88` | unknown | IDENTICAL | `32/44/44/124/164/32` | same | Identical shared SMU control/sensor tables |
| `0x3A`, `0x3B` | unknown | DIFF DATA | `84/24` | `84/24` | Platform calibration/tuning bytes |
| `0x40`, `0x41` | unknown | DIFF LEN | `36/36` | `32/32` | Cooling-zone / fan-group mappings |
| **`0x43`** | unknown | **QUAD_ONLY** | **`36`** | — | Extra cooling-zone / fan-group mapping (`f45a0a010215161730d0...`) |
| `0x50` | `single-led-data` | DIFF DATA | `24` | `24` | Front LED/PWM curve |
| **`0x78`** | unknown | **QUAD_ONLY** | **`8`** | — | `7802017f 03340000` |
| `0x81` | unknown | DIFF DATA | `16` | `16` | `00380006` vs. `0010c7df` |
| **`0xA0`** | unknown | **DIFF LEN** | **`12`** | `72` | **2 entries (`3e`, `50`) vs. 17 entries** |
| `0xC2` | unknown | **IMAC_ONLY** | — | `172` | iMac thermal/power block |
| `0xFD` | unknown | DIFF DATA | `68` | `68` | Swapped tail entries (`09000600 06000000 09000500` vs. `09000500 09000600`) |
| `0xFE` | `crc-data` | DIFF DATA | `16` | `16` | CRC-16 `0x04AA` (stored `aa04`) vs. `0x9A7D` (stored `7d9a`) |

---

## 8. `kudos` Full Developer Credits (`0xFF9BC4E8`)

Unredacted output extracted verbatim from `kudos` in `quad_of_ram.bin`:

```text
This BootROM is brought to you by:

Hardware Init:
  Derrick Carty, Al Kossow,
  Cameron Esfahani

Open Firmware:
  Dave Carlton, Martin Gross, John Hall
  Ron Hochsprung, Jim Huffman, Fiona Jensen
  Dennis Ruffer

Diagnostics:
  Larry Lam, Todd Rudin, David Zheng
  Bill Weigel
```




