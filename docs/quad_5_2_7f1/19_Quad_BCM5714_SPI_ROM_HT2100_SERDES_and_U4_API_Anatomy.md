# Power Mac G5 Quad (`PowerMac11,2`) — `BCM5714` `128 KB` SPI ROM, `HT2100` SERDES & `U4` `API0`/`API1`/`DART` Anatomy

*Generated automatically by `audit_quad_bcm5714_and_u4_captures.py` (`2026-12-21T09:29:11.283334+00:00`).*

- **Machine-readable JSON:** `quad_bcm5714_ht2100_u4_summary.json`

---

## 1. Broadcom `BCM5714` Dual GbE `128 KB` SPI NVRAM (`quad_bcm5714_nvm_128kb_unique.bin`)

| Field | Value |
| :--- | :--- |
| File Size / SHA-256 | `131,072` B / `ab1ad30963169d4177b376b4570ee33935e989407b1fd8d1bda563e1e042ee9c` |
| Non-Zero / Non-`0xFF` Bytes | `128,643` B / `8,008` B |
| Header Magic (`0x000`) | `0x669955aa` (OK=`True`) |
| Bootstrap Addr / Words / Offset | `0x08008000` / `797` (`0x31d`) / `0x000002f8` |
| Header CRC-32 (`0x010`) | Stored `0x573ca20f` (std `0x0fa23c57`, inv `0xf05dc3a8`) |
| Port 0 MAC (`0x07C`) | `00:14:51:XX:XX:f2` |
| Port 1 MAC (`0x0CC`) | `00:14:51:XX:XX:f3` |
| Part Number / Rev (`0x082`/`0x094`) | `BCM95780` / `A0` |
| PCI VID:DID / Subsys (`0x0A0`) | `14E4:166A` / `106B:0085` |
| Mfg CRC-32 (`0x0FC`) | Stored `0x641e98f3` (std `0xf3981e64`, inv `0x0c67e19b`) |
| Directory Entries (`0x018..0x074`) | `1` non-zero entries |

### PCI VPD-R / VPD-W Tags (`0x100..0x200`)
- **ID String (`0x82`):** `Broadcom NetXtreme Gigabit Ethernet Controller`
- **VPD-R (`0x90`):** `{'PN': 'BCM95780', 'EC': '106679-15', 'SN': '0123456789', 'MN': '14e4', 'RV': '0x2500000000000000000000000000000000000000000000000000000000'}`
- **VPD-W (`0x91`):** `{'YA': 'XYZ01234567', 'RW': '0x0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000'}`
- **End Tag Offset:** `0x1ff`

### Non-`0xFF` Regions (`256 B` Granularity)
- `0x00000..0x02000` (`8,192` B)

### Firmware / Bootcode Strings Sample (`>= 0x200`)
- `0x003dd`: `bp 0B`
- `0x003ed`: `bp$4B`
- `0x004ed`: ``0!%J`
- `0x00625`: `CH$5"`
- `0x006ca`: `Ke4BvT`
- `0x00e5f`: `05780-v3.13`

---

## 2. `HT2100` 4-Port Indirect SERDES (`0x880`/`0x884`) & `17` PCIe/HT Configs

- **SERDES Dump:** `quad_ht2100_indirect_serdes_4ports_1kb.bin` (`1024` B, SHA-256 `4d22907378146db3c0c71a86984dd2af7f6b37ffc4baf9d917fc46d892f4a71b`)
- **Distinct Register Values Across All 4 Ports (`256` dwords):** `['0x00004830']`
- **Port Differences vs `port_0`:** `None (all 4 ports read uniformly)`

| Config File | VID:DID | Class | Rev | Cmd / Status | Non-Zero `0x40..0xFF` | `HT2100 0x48` / `0x74` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `bcm5714_gbe0_05_04_0.bin` | `14E4:166A` | `0x020000` | `0x03` | `0x0006/0x02b8` | `24` | — |
| `bcm5714_gbe1_05_04_1.bin` | `14E4:166A` | `0x020000` | `0x03` | `0x0006/0x02b0` | `22` | — |
| `ht2100_pci1_bridge2_00_01_0.bin` | `1166:0130` | `0x060400` | `0xa3` | `0x0107/0x0010` | `23` | `0x20000000` / `0x00000320` |
| `ht2100_pci2_gige_00_02_0.bin` | `1166:0130` | `0x060400` | `0xa3` | `0x0107/0x0010` | `19` | `0x20000000` / `0x00000120` |
| `ht2100_pci3_slot3_x8_00_03_0.bin` | `1166:0132` | `0x060400` | `0xa3` | `0x0107/0x0010` | `20` | `0x20000000` / `0x00003484` |
| `ht2100_pci4_bridge_e4_00_04_0.bin` | `1166:0132` | `0x060400` | `0xa3` | `0x0107/0x0010` | `20` | `0x20000000` / `0x00003484` |
| `ht2100_pci5_slot2_x4_00_05_0.bin` | `1166:0132` | `0x060400` | `0xa3` | `0x0107/0x0010` | `20` | `0x20040000` / `0x00103484` |
| `ht2100_pci6_slot4_x4_00_06_0.bin` | `1166:0132` | `0x060400` | `0xa3` | `0x0107/0x0010` | `20` | `0x20000000` / `0x00003484` |
| `shasta_ata6_03_0d_0.bin` | `106B:0050` | `0xff0000` | `0x00` | `0x0004/0x8200` | `0` | — |
| `shasta_fw_ohci_03_0e_0.bin` | `106B:0052` | `0x0c0010` | `0x00` | `0x0006/0x0290` | `5` | — |
| `shasta_k2_sata_03_0c_0.bin` | `1166:0240` | `0x01018f` | `0x00` | `0x0006/0x0220` | `0` | — |
| `shasta_pci7_00_07_0.bin` | `106B:0053` | `0x060400` | `0x00` | `0x0107/0x0010` | `11` | — |
| `shasta_pci8_macio_usb_00_08_0.bin` | `106B:0054` | `0x060400` | `0x00` | `0x0007/0x0010` | `3` | — |
| `shasta_pci9_sata_fw_00_09_0.bin` | `106B:0055` | `0x060400` | `0x00` | `0x0007/0x0010` | `3` | — |
| `slot1_geforce6600_0a_00_0.bin` | `10DE:0141` | `0x030000` | `0xa2` | `0x0006/0x0010` | `12` | — |
| `u4_ht_host_00_00_0.bin` | `106B:0074` | `0x060000` | `0x00` | `0x0006/0x2010` | `13` | — |
| `u4_pcie_rc_00_00_0.bin` | `FFFF:FFFF` | `0xffffff` | `0xff` | `0xffff/0xffff` | `0` | — |

---

## 3. `U4` `API0`/`API1`, `DART`, `Shasta` & `DS1338` Decode

### 3.1 `U4` `API0` (Socket A `0xF8022000`) vs `API1` (Socket B `0xF8023000`)
- Non-zero dwords: `API0 = 54`, `API1 = 54`, Diff count: **`2`**

| Offset | `API0` (Socket A) | `API1` (Socket B) |
| :--- | :--- | :--- |
| `0x050` | `0x20002100` | `0x00002100` |
| `0x058` | `0x20002100` | `0x00002100` |

### 3.2 `U4` API Arbiter / Ratio (`0xF8030000`)
- **`0x10`:** `0x88880000` | **`0x90`:** `0x841b6d62` | Non-zero regs sampled: `32`

### 3.3 `U4` `DART` IOMMU (`0xF8033000`) & Table (`0x00200000`)
- Non-zero control regs: `8` | Non-zero table PTEs (first `4 KB`): **`827`**
  - `0xf8033000` (`0x000`): `0x08000000`
  - `0xf8033004` (`0x004`): `0x08000000`
  - `0xf8033008` (`0x008`): `0x08000000`
  - `0xf803300c` (`0x00c`): `0x08000000`
  - `0xf8033030` (`0x030`): `0xffdfe357`
  - `0xf8033034` (`0x034`): `0xffdfe357`
  - `0xf8033038` (`0x038`): `0xffdfe357`
  - `0xf803303c` (`0x03c`): `0xffdfe357`
- First active PTEs: `[0]=0x7d6802a6`, `[1]=0x4800027d`, `[6]=0x00200000`, `[7]=0x0007956d`, `[8]=0x00279580`, `[12]=0x0000c600`, `[13]=0x00000900`, `[14]=0x00002ed8`, `[15]=0x00002eb0`, `[16]=0x00000a80`, `[33]=0x0000c600`, `[34]=0x00079520`

### 3.4 `Shasta` FCR / GPIO (`0x00..0x8F`)
- `144` B (SHA-256 `0d364f4eed763c083661e89db13e842701fcaa4db48c690d93acb9464f0fa86d`), `23` non-zero dwords:
- `0x24=0x3a203820`, `0x28=0x001000e0`, `0x38=0x56000008`, `0x3c=0x1ab7435b`, `0x40=0x008000e7`, `0x44=0x07d60072`, `0x4c=0x01010101`, `0x50=0x81df7f4f`, `0x54=0x3ff87f00`, `0x58=0x06040404`, `0x5c=0x04040002`, `0x60=0x02020707`, `0x64=0x07000207`, `0x68=0x07020202`, `0x6c=0x02020200`, `0x70=0x02020202`, `0x74=0x04000200`, `0x78=0x82028202`, `0x7c=0x82020404`, `0x80=0x04048002`, `0x84=0x02020202`, `0x88=0x02020202`, `0x8c=0x02020200`

### 3.5 `DS1338` RTC & `56 B` NVSRAM (`quad_ds1338_rtc_nvsram_64b.bin`)
- **Timestamp (BCD):** `2026-12-21T09:22:07` (DOW `7`, 12h=`False`, CH=`False`, ctrl=`0x10`)
- **NVSRAM (`0x08..0x3F`):** `19/56` non-zero bytes
- **NVSRAM Hex:** `d8d9a87676f8890e248f0000000086987030152b4e560000000000000000000000000000000000000000000000000000000000000000000b`
