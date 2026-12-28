# Power Mac G5 Quad (`5.2.7f1`) — All 47 Entry 2 Parcels Detokenized Index

*Generated automatically by `detokenize_quad_47_parcels.py` using [of_fcode_tool.py](../../devtools/host/of_fcode_tool.py) (`2026-12-21T09:13:37.179622+00:00`).*

- **JSON Index:** `index.json`
- **Parcels Processed:** `47` (`44` FCode detokenized + `3` raw/token summaries)
- **Total Defined Words Recovered:** `733`
- **Unique `get-config` Hooks:** `0` | **`$find` Hooks:** `2` | **`property` Names:** `23` | **`platform-do-*` Refs:** `4`

---

## 1. Aggregate Hooks & Bindings Across All 47 Parcels

**`$find` Hooks:** `aapl,debug-enet`, `screen-#columns`

**`platform-do-*` Bindings:** `platform-do-modem`, `platform-do-slewing-done`, `platform-do-smodem`, `platform-do-usb-modem`

**`property` Names (23):** `AAPL,bus-id`, `AAPL,connector`, `\x1e\x022\x01\x11\x12\x09max-value`, `antenna-rx-diversity`, `antenna-tx`, `base-crc`, `category`, `control-id`, `crc`, `hwctrl-params-version`, `hwsensor-params-version`, `init-value`, `interrupts`, `location`, `min-value`, `network-type`, `removable`, `safe-value`, `sep-provides`, `unmanage-value`, `update-crc`, `version`, `zone`

---

## 2. Complete 47-Parcel Detokenized Index

| # | Parcel | Type | Size (B) | FCode Chk | Words | `get-config` / `$find` | `scom` | Output File |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `00` | `PCI-CARDBUS` | `fcode_v1` | `6,740` | `0x6434` OK | `146` | — | `0` | `00_PCI-CARDBUS.fth` |
| `01` | `PCI-PCI` | `fcode_v1` | `2,002` | `0xA7D9` OK | `40` | — | `0` | `01_PCI-PCI.fth` |
| `02` | `usb-openhci` | `fcode_v1` | `16,595` | `0xE612` OK | `201` | — | `0` | `02_usb-openhci.fth` |
| `03` | `firewire-OHCI` | `fcode_v1` | `24,417` | `0x9C5E` OK | `56` | — | `0` | `03_firewire-OHCI.fth` |
| `04` | `uata` | `fcode_v1` | `7,136` | `0x92ED` OK | `4` | — | `0` | `04_uata.fth` |
| `05` | `k2-gmac` | `fcode_v1` | `8,688` | `0x4A84` OK | `6` | `aapl,debug-enet`, `screen-#columns` | `0` | `05_k2-gmac.fth` |
| `06` | `sata` | `fcode_v1` | `1,682` | `0x0F8A` OK | `0` | — | `0` | `06_sata.fth` |
| `07` | `pci80211` | `fcode_v1` | `1,072` | `0x3D67` OK | `21` | — | `0` | `07_pci80211.fth` |
| `08` | `BCOM` | `fcode_v1` | `24,584` | `0xB9A0` OK | `0` | — | `0` | `08_BCOM.fth` |
| `09` | `XModem` | `fcode_v1` | `4,781` | `0xD20F` OK | `76` | — | `0` | `09_XModem.fth` |
| `10` | `Device-Channel` | `fcode_v1` | `397` | `0x771F` OK | `1` | — | `0` | `10_Device-Channel.fth` |
| `11` | `scc` | `fcode_v1` | `1,054` | `0x227E` OK | `5` | — | `0` | `11_scc.fth` |
| `12` | `VSP` | `fcode_v1` | `642` | `0xC0CA` OK | `0` | — | `0` | `12_VSP.fth` |
| `13` | `sb-mpic` | `fcode_v1` | `180` | `0x32A1` ERR | `0` | — | `0` | `13_sb-mpic.fth` |
| `14` | `PCI-Capabilities` | `fcode_v1` | `1,743` | `0x6CE9` OK | `1` | — | `0` | `14_PCI-Capabilities.fth` |
| `15` | `i2c-bus-legacy` | `tokens` | `324` | raw | `0` | — | `0` | `15_i2c-bus-legacy.fth` |
| `16` | `Pulsar` | `fcode_v1` | `7,570` | `0x8F29` OK | `21` | — | `0` | `16_Pulsar.fth` |
| `17` | `Pulsar-sys-clock` | `fcode_v1` | `329` | `0x6253` OK | `7` | — | `0` | `17_Pulsar-sys-clock.fth` |
| `18` | `smu` | `fcode_v1` | `17,417` | `0x18D3` OK | `55` | — | `0` | `18_smu.fth` |
| `19` | `smu-fans` | `fcode_v1` | `752` | `0xF46A` OK | `3` | — | `0` | `19_smu-fans.fth` |
| `20` | `smu-motor` | `fcode_v1` | `382` | `0x6BDC` OK | `0` | — | `0` | `20_smu-motor.fth` |
| `21` | `smu-umotor-control` | `fcode_v1` | `307` | `0x6440` OK | `6` | — | `0` | `21_smu-umotor-control.fth` |
| `22` | `smu-umotor` | `fcode_v1` | `1,210` | `0x3224` OK | `4` | — | `0` | `22_smu-umotor.fth` |
| `23` | `smu-i2c-controller` | `fcode_v1` | `431` | `0x8833` OK | `13` | — | `0` | `23_smu-i2c-controller.fth` |
| `24` | `smu-i2c-bus` | `fcode_v1` | `445` | `0x98BC` OK | `13` | — | `0` | `24_smu-i2c-bus.fth` |
| `25` | `smu-motors` | `fcode_v1` | `278` | `0x4F44` OK | `6` | — | `0` | `25_smu-motors.fth` |
| `26` | `smu-sensors` | `fcode_v1` | `418` | `0x86E3` OK | `4` | — | `0` | `26_smu-sensors.fth` |
| `27` | `smu-switches` | `fcode_v1` | `251` | `0x52E4` OK | `5` | — | `0` | `27_smu-switches.fth` |
| `28` | `SMUtnik` | `fcode_v1` | `1,375` | `0xAFEF` ERR | `10` | — | `0` | `28_SMUtnik.fth` |
| `29` | `Table00` | `fcode_v1` | `5,285` | `0x8BD0` OK | `0` | — | `0` | `29_Table00.fth` |
| `30` | `Table30` | `fcode_v1` | `5,885` | `0xE3F8` OK | `0` | — | `0` | `30_Table30.fth` |
| `31` | `Table35` | `fcode_v1` | `6,089` | `0x0B8A` OK | `0` | — | `0` | `31_Table35.fth` |
| `32` | `Table60` | `fcode_v1` | `7,085` | `0xC988` OK | `0` | — | `0` | `32_Table60.fth` |
| `33` | `Table70` | `fcode_v1` | `7,181` | `0xE5CB` OK | `0` | — | `0` | `33_Table70.fth` |
| `34` | `Table75` | `fcode_v1` | `7,181` | `0xE067` OK | `0` | — | `0` | `34_Table75.fth` |
| `35` | `PCI50` | `fcode_v1` | `5,693` | `0xC476` OK | `0` | — | `0` | `35_PCI50.fth` |
| `36` | `PCI100` | `fcode_v1` | `6,689` | `0x8948` OK | `0` | — | `0` | `36_PCI100.fth` |
| `37` | `PCIE50` | `fcode_v1` | `6,677` | `0x8A71` OK | `0` | — | `0` | `37_PCIE50.fth` |
| `38` | `sata-disk` | `fcode_v1` | `6,305` | `0xDBB9` OK | `1` | — | `0` | `38_sata-disk.fth` |
| `39` | `HT-BRIDGE` | `fcode_v1` | `2,527` | `0x4176` OK | `5` | — | `0` | `39_HT-BRIDGE.fth` |
| `40` | `K2-BRIDGE` | `fcode_v1` | `2,417` | `0x1C9D` OK | `5` | — | `0` | `40_K2-BRIDGE.fth` |
| `41` | `DS1631` | `fcode_v1` | `576` | `0xB2B2` OK | `7` | — | `0` | `41_DS1631.fth` |
| `42` | `DS1775` | `fcode_v1` | `856` | `0x2260` OK | `8` | — | `0` | `42_DS1775.fth` |
| `43` | `MAX6690` | `fcode_v1` | `3,042` | `0x8400` OK | `1` | — | `0` | `43_MAX6690.fth` |
| `44` | `Q63` | `tokens` | `1,399` | raw | `0` | — | `0` | `44_Q63.fth` |
| `45` | `Platform-do-Q63` | `tokens` | `4,221` | raw | `0` | — | `0` | `45_Platform-do-Q63.fth` |
| `46` | `Enclosure-Q63` | `fcode_v1` | `6,014` | `0xB37E` OK | `2` | — | `0` | `46_Enclosure-Q63.fth` |

---

## 3. Non-FCode / Raw Token Parcel Summaries

### Parcel #15: `i2c-bus-legacy` (`tokens`, `324` B)
- **Bank 1 VA:** `0xFFFE38E4` | **Trailer:** `0x8FB55C63`
- **Sample ASCII Strings:** `i2c-bus`, `decode-unit`, `>legacy-i2c-addr`, `read-i2c`, `read-i2c-at`, `read-i2c-at2`, `write-i2c`, `write-i2c-at`, `open`, `close`

### Parcel #44: `Q63` (`tokens`, `1,399` B)
- **Bank 1 VA:** `0xFFFECFA0` | **Trailer:** `0xF97FFD5A`
- **Sample ASCII Strings:** `Enclosure-Q63`, `Platform-do-Q63`, `0,SLOT-1`, `2,BRIDGE-2`, `4,GIGE`, `0,SLOT-3`, `0,BRIDGE-E4`, `0,SLOT-2`, `0,SLOT-4`, `15,GEM`, `7,MAC-IO,1,WIRELESS,11,USB2`, ` 12,S-ATA,13,U-ATA,14,FW`, `DIMM0/J6700`, `DIMM1/J6800`, `DIMM2/J6900`, `DIMM3/J7000`

### Parcel #45: `Platform-do-Q63` (`tokens`, `4,221` B)
- **Bank 1 VA:** `0xFFFED250` | **Trailer:** `0x56D75CF0`
- **`platform-do-*` refs:** `platform-do-modem`, `platform-do-slewing-done`, `platform-do-smodem`, `platform-do-usb-modem`
- **Sample ASCII Strings:** `mac-io/gpio/modem-reset`, `^modem-reset`, `mac-io/gpio/modem-power`, `^modem-power`, `mac-io`, `^mac-io`, `pdf-modem-reset`, `pdf-modem-power`, `pdf-smodem-power`, `finish-platform-do-usb-modem`, `modem-reset`, `modem-power`, `finish-platform-do-smodem`, `finish-platform-do-modem`, `mac-io/gpio/slewing-done`, `^slewing-done`

---

## 4. Notable FCode Parcel MMIO & Word Highlights

- **`#00 PCI-CARDBUS`** (`146` words):
  - MMIO literals (`4` total): `0xabb60a61`, `0xabd3a5f4`, `0xad0401f4`, `0xad201000`
- **`#02 usb-openhci`** (`201` words):
  - MMIO literals (`22` total): `0x80000000`, `0x88c2a5b6`, `0x88c2b607`, `0x88c2b608`, `0x91100000`, `0x9113edb2`, `0x9a022708`, `0xab16dbf4`, `0xab16f2c2`, `0xabb60a70`
- **`#05 k2-gmac`** (`6` words):
  - `$find`: `aapl,debug-enet`, `screen-#columns`
  - MMIO literals (`1` total): `0xadf4143c`
- **`#09 XModem`** (`76` words):
  - MMIO literals (`13` total): `0xabb6053c`, `0xad080215`, `0xad27083f`, `0xad2725f4`, `0xad280802`, `0xada51707`, `0xada51708`, `0xada51714`, `0xaf082772`, `0xb1100000`
- **`#16 Pulsar`** (`21` words):
  - MMIO literals (`3` total): `0xab4a0804`, `0xad2724c3`, `0xb2b60969`
- **`#18 smu`** (`55` words):
  - MMIO literals (`9` total): `0x8000860c`, `0x92c2b608`, `0xab273124`, `0xabf4172e`, `0xad081875`, `0xaf100000`, `0xaf750830`, `0xaf754708`, `0xb2023526`
- **`#22 smu-umotor`** (`4` words):
  - MMIO literals (`4` total): `0xab1352b2`, `0xab1c0c12`, `0xab1e0232`, `0xad1e0232`
- **`#28 SMUtnik`** (`10` words):
  - MMIO literals (`10` total): `0xa71c046f`, `0xab1c046d`, `0xab1c0472`, `0xab1ea701`, `0xad100000`, `0xad110804`, `0xadb60961`, `0xaf32c4a6`, `0xaf71b2c2`, `0xaff419f7`
- **`#42 DS1775`** (`8` words):
  - MMIO literals (`3` total): `0xab0401b6`, `0xaba479c2`, `0xad2724c3`
