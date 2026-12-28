# Task 74 (`WP-LSI-FPROBE`): `LSI7104EP-LC` (`pci1000,646`) Slot 3 (`x8`) Cable-Free FCode Option ROM Ripper & Fusion-MPT Probe

**Status:** Offline Build & Audit **100% PASS** (`exit 0`, zero live touches to `192.168.10.200`).  
**Builder:** `build_ofc_lsi_7104ep_probe.py`  
**Built Forth Module:** [ofc_lsi_7104ep_probe.fth](../../ofc-bios/ofc_lsi_7104ep_probe.fth) (`116` lines, `691` tokens, `5,096 B`, `max_line = 71 <= 78`, strict LF, `0` errors, `0` cross-file collisions)  
**SHA-256:** `d59bde654ab6951e09907b0a94ef6953783d6d5eb3619da300ff17f1f1ec9075`  
**Audit Report:** `ofc_lsi_7104ep_probe_audit.json`

---

## Project-Goal Significance & High-Impact Takeaways

- **Native Mac OS X `10.8.5` Driver Match Confirmed:** Read-only inspection of `captures/ml_ppc_10_8_5_dissection/extracted_bins/System/Library/Extensions/AppleLSIFusionMPT.kext/Contents/Info.plist` confirms `AppleLSIFusionFC` (`com.apple.driver.AppleLSIFusionMPT`) natively matches **`pci1000,646`** (`LSIFC949E` / `LSI7104EP-LC`), alongside `pci1000,626` and `pci1000,622`.
- **Cable-Free Option ROM & FCode Extraction:** Allows immediate verification of whether an installed `LSI7104EP-LC` card carries an IEEE-1275 Open Firmware **FCode (`code_type = 0x01`)** boot ROM image (or only an `x86` BIOS `0x00` image) **before** attaching any Fibre Channel fabric or target enclosure.
- **100% Non-Destructive & Collision-Free:** Restores the original PCI `CMD` (`+0x04`) and Expansion ROM BAR (`+0x30`) registers on exit, performs zero onboard flash writes, isolates all internal names under `_lsi_*`, and has `0` collisions with `ofc_bios_v2.fth`, `ofc_net_mux.fth`, `ofc_bios_dtmap.fth`, and `ofc_bios_3d.fth`.

---

## 1. Forth Public Interface (`ofc_lsi_7104ep_probe.fth`)

| Word | Stack Effect | Description |
| :--- | :--- | :--- |
| **`lsi-find`** | `( -- found? )` | Probes HT2100 PCIe buses `0x06..0x0C` dev `0` fn `0` (covering Slot 3 `x8`) for `VEN=0x1000`, `DEV=0x0646` (also logs `0x0640`, `0x0642`, `0x0626`, `0x0622`). Prints `BAR0..BAR5` and Link Status (`+0x60`, `+0x88`). |
| **`lsi-rom-info`** | `( -- )` | Temporarily enables Expansion ROM BAR (`+0x30` bit `0`) and `CMD.MEM` (`+0x04` bit `1`), walks chained `0x55AA` / `PCIR` images up to `128 KB`, reports `offset`, `length`, `code_type` (`0x00` x86 / `0x01` FCode), and `last` flag, then restores `CMD` and `ROM BAR`. |
| **`lsi-rom-dump`** | `( dst len -- copied )` | Non-destructively maps Expansion ROM BAR, copies `len` bytes into caller RW RAM buffer `dst`, unmaps, and restores `CMD` and `ROM BAR`. |
| **`lsi-mpt-regs`** | `( -- )` | Maps the Fusion-MPT memory BAR (`BAR0` if MEM, else `BAR1`) and prints `Doorbell` (`+0x00`), `WriteSequence` (`+0x04`), `HostDiagnostic` (`+0x08`), `HostInterruptStatus` (`+0x30`), and `HostInterruptMask` (`+0x34`). |
| **`lsi-probe`** | `( -- )` | One-shot convenience wrapper: runs `lsi-find if lsi-rom-info lsi-mpt-regs then`. |

---

## 2. How to Stage & Run via `OFC-Link :4242` (Zero FC Cable Required)

1. Power down the G5 Quad and install the `LSI7104EP-LC` (`pci1000,646`) in **Slot 3 (`x8`)** with no Fibre Channel cable attached.
2. Stage `ofc_lsi_7104ep_probe.fth` to `/ofc_lsi_7104ep_probe.fth` (`hd:3,\ofc_lsi_7104ep_probe.fth`) on the `10.5.8` root slice.
3. Boot into `OFC-BIOS v2.1.3` and execute over `OFC-Link` (`UDP :4242`) or non-blanking `Telnet :23` (never use compile-only `[']` in interpret mode!):
   ```forth
   hex clear " hd:3,\ofc_lsi_7104ep_probe.fth" _v12_eval
   lsi-probe
   ```
4. To dump the full `128 KB` (`0x20000`) Expansion ROM into a scratch buffer and pull it over `UDP :4242` (`OP_READ_MEM`):
   ```forth
   hex 20000 alloc-mem dup 20000 lsi-rom-dump u. u.
   ```
   Pass the saved `.bin` directly into `parse_pci_expansion_rom()` inside `build_ofc_lsi_7104ep_probe.py` to inspect every chained `PCIR` image.

---

## 3. PCI Expansion ROM (`0x55AA` / `PCIR`) Multi-Image Layout

| Offset | Field | Format | Notes |
| :--- | :--- | :--- | :--- |
| `0x00` | ROM Signature | `uint16 LE` | Must equal `0xAA55` (bytes `55 AA`). |
| `0x18` | `PCIR` Pointer | `uint16 LE` | Byte offset from image start to `PCIR` data structure. |
| `PCIR+0x00` | `PCIR` Signature | `4 B ASCII` | `"PCIR"` (`0x50434952` BE). |
| `PCIR+0x04` | Vendor ID | `uint16 LE` | `0x1000` (LSI Logic / Symbios). |
| `PCIR+0x06` | Device ID | `uint16 LE` | `0x0646` (`LSIFC949E` / `LSI7104EP-LC`). |
| `PCIR+0x10` | Image Length | `uint16 LE` | Length in `512 B` blocks (`len * 512` = next image offset). |
| `PCIR+0x14` | `Code Type` | `uint8` | `0x00` = x86 BIOS, **`0x01` = IEEE-1275 Open Firmware FCode**, `0x03` = EFI. |
| `PCIR+0x15` | Indicator | `uint8` | Bit `7` (`0x80`) = last image in chain. |

## 4. Fusion-MPT System Interface Registers (BAR0/BAR1)

| Offset | Register | Width | Purpose |
| :--- | :--- | :--- | :--- |
| `+0x00` | `Doorbell` | `32-bit LE` | IOC state (`0x10000000` Ready, `0x20000000` Operational, `0x40000000` Fault). |
| `+0x04` | `WriteSequence` | `32-bit LE` | Diagnostic enable key sequence register (read-only here). |
| `+0x08` | `HostDiagnostic` | `32-bit LE` | Adapter reset / diagnostic state bits. |
| `+0x30` | `HostInterruptStatus` | `32-bit LE` | Reply / doorbell interrupt pending flags. |
| `+0x34` | `HostInterruptMask` | `32-bit LE` | Interrupt mask register (`1` = masked). |




---

## Graded Local-LLM (`qwen3:8b`) DPO Training Cases — Round A/B/C (`python_tooling` & `pcie_gpu`)







Training cases tagged (Round A/B/C): 3 (2 train, 1 eval)
