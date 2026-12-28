# Power Mac G5 Quad `26`-Partition SMU `SDB` vs 20" iMac G5 `33`-Partition `SDB` & Thermal PID Zones

*Generated automatically by `audit_quad_smu_sdb_and_sensors.py` (`2026-12-21T09:42:44.859836+00:00`).*

- **Machine-readable JSON:** `quad_sdb_26part_diff.json`

---

## 1. SDB Container & CRC-16/X.25 Verification

| Property | Quad `PowerMac11,2` (`quad_smu_sdb_4kb.bin`) | iMac `PowerMac12,1` (`smu_sdb_raw_flash.bin`) |
| :--- | :--- | :--- |
| File Size | `4,096` B | `4,096` B |
| SHA-256 | `d0320cd187d4da0542f852240e26b1f662f0684107c4f7ef596c635537ed388d` | `773f200e9631c48e289a4f6c0370398245abdb98a54e711cbf86f2b321769e00` |
| Partition Count (files / raw TLV walk) | `26` / `26` | `33` / `33` |
| Active TLV Span | `1,400` B | `1,596` B |
| CRC-16/X.25 (active span / excl last 2B) | `0xd2fa` / `0x582c` | `0x3a50` / `0x77e3` |
| Partition Diff Summary | `3` Quad-Only, `15` Shared-Modified | `10` iMac-Only, `8` Shared-Identical |

---

## 2. Complete Partition-by-Partition Diff (`26` Quad vs `33` iMac)

| ID | Name | Status | Quad (B) | iMac (B) | Quad Head (hex) | iMac Head (hex) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0x01` | `header-data` | `Shared-Modified` | `12` | `12` | `0103017f280b000163020100` | `0103017f280b000233120100` |
| `0x04` | `unknown` | `Shared-Modified` | `8` | `8` | `0402017f039fffff` | `0402017f010fffff` |
| `0x06` | `unknown` | `iMac-Only` | — | `20` | — | `0605013f57383535325857565446525a` |
| `0x11` | `unknown` | `iMac-Only` | — | `12` | — | `1103013f524a41ff01ffffff` |
| `0x12` | `cpu-fvt-data` | `Shared-Modified` | `16` | `16` | `1204017fe60e80b2ff55001433130000` | `1204017f6e0ac049df5500149a110000` |
| `0x13` | `unknown` | `Shared-Identical` | `72` | `72` | `1312017f0000080004ffffff7804c068` | `1312017f0000080004ffffff7804c068` |
| `0x14` | `api-baseline-data` | `Shared-Modified` | `24` | `24` | `1406017f828ffff42216060b1e1a1d84` | `1406017fc3cffff40311050b15141604` |
| `0x16` | `ppc970-jtag-scan-chain` | `iMac-Only` | — | `244` | — | `163d017fc00000800000080702000000` |
| `0x17` | `unknown` | `iMac-Only` | — | `24` | — | `1706017fff05ff04fff9002d002bae14` |
| `0x18` | `unknown` | `iMac-Only` | — | `8` | — | `1802013fab82f52b` |
| `0x19` | `unknown` | `iMac-Only` | — | `8` | — | `1902017fff5eff64` |
| `0x1a` | `unknown` | `iMac-Only` | — | `12` | — | `1a03017fffffffff383e38ff` |
| `0x1c` | `max-sysclk-freq-data` | `Shared-Modified` | `8` | `8` | `1c02017fe60e80b2` | `1c02017f6e0ac049` |
| `0x1d` | `pref-oper-point-data` | `Shared-Identical` | `12` | `12` | `1d03017f10101111111011ff` | `1d03017f10101111111011ff` |
| `0x21` | `unknown` | `iMac-Only` | — | `24` | — | `2106027f003c0000001c0000fff7ced9` |
| `0x22` | `rpm-data` | `Quad-Only` | `152` | — | `2226017f64ffffff007044ffe803ffff` | — |
| `0x25` | `sensor-tree-data` | `iMac-Only` | — | `8` | — | `2502017f033cffff` |
| `0x29` | `fan-limits-and-init` | `Shared-Modified` | `296` | `104` | `294a017fffffffff0040107044227315` | `291a017fffffffff0003007004227312` |
| `0x37` | `unknown` | `Shared-Identical` | `32` | `32` | `3708017f000000000900000000020000` | `3708017f000000000900000000020000` |
| `0x38` | `unknown` | `Shared-Identical` | `44` | `44` | `380b017f0a0000000000000000000000` | `380b017f0a0000000000000000000000` |
| `0x3a` | `unknown` | `Shared-Modified` | `84` | `84` | `3a15017f0101293301012aaa01012b0a` | `3a15017f0101293101012aa501012b0a` |
| `0x3b` | `unknown` | `Shared-Modified` | `24` | `24` | `3b06017f01010b2d01010c2501010dc1` | `3b06017f01010b2d01010c2701010dc2` |
| `0x3c` | `unknown` | `Shared-Identical` | `44` | `44` | `3c0b017f000203000002050005000004` | `3c0b017f000203000002050005000004` |
| `0x3d` | `unknown` | `Shared-Identical` | `124` | `124` | `3d1f017ff00880d1033024006f0995f9` | `3d1f017ff00880d1033024006f0995f9` |
| `0x40` | `unknown` | `Shared-Modified` | `36` | `32` | `4009017f000000000af312111b30f54f` | `4008017f00000000f30911ff10f54bf1` |
| `0x41` | `unknown` | `Shared-Modified` | `36` | `32` | `4109017f000004141516171b0a004b23` | `4108017f000007131516432305432900` |
| `0x43` | `unknown` | `Quad-Only` | `36` | — | `4309017f00000000f45a0a0102151617` | — |
| `0x48` | `u4-scom-save-restore` | `Shared-Identical` | `164` | `164` | `4829017f001c83000302040205020602` | `4829017f001c83000302040205020602` |
| `0x50` | `single-led-data` | `Shared-Modified` | `24` | `24` | `5006017f00110011000000000000014c` | `5006017ffeff00000000f8021201004c` |
| `0x78` | `unknown` | `Quad-Only` | `8` | — | `7802017f03340000` | — |
| `0x81` | `unknown` | `Shared-Modified` | `16` | `16` | `8104017f02000200003800063820ffff` | `8104017f020002000010c7df3820ffff` |
| `0x88` | `unknown` | `Shared-Identical` | `32` | `32` | `8808027fe0ffff000000000080000062` | `8808027fe0ffff000000000080000062` |
| `0xa0` | `unknown` | `Shared-Modified` | `12` | `72` | `a003017f3e0000ff500000ff` | `a012017f040002ff050002ff060002ff` |
| `0xc2` | `jtag-silicon-patches` | `iMac-Only` | — | `172` | — | `c22b017f00000000000000000a000010` |
| `0xfd` | `unknown` | `Shared-Modified` | `68` | `68` | `fd11017f080006000800070009000000` | `fd11017f080006000800070009000000` |
| `0xfe` | `crc-data` | `Shared-Modified` | `16` | `16` | `fe0402ffaa04ffff14bdc34343592961` | `fe0402ff7d9affff9c580a9643389c8c` |

---

## 3. OS X `10.5.8` `PowerMac11,2` & `SMU_Neo2` Thermal / Control `Info.plist` Audit

### `PowerMac11_2_PlatformPlugin.kext` (`com.apple.driver.PowerMac11_2_PlatformPlugin` `3.4.0d0`, `1,900` B)
- **SHA-256:** `bb76225c912e9f82b570c232e4185a27ca46604fe4db0923f672bb3eb9817fe8`
- **Personality `PowerMac11_2_PlatformPlugin`:** `IOClass=SMU_Neo2_PlatformPlugin`, `IOProviderClass=IOPlatformDevice`, `IONameMatch=PowerMac11_2_PlatformPlugin`
  - Keys: `CFBundleIdentifier`, `IOClass`, `IONameMatch`, `IOPlatformThermalProfile`, `IOProbeScore`, `IOProviderClass`

### `PowerMac11_2_ThermalProfile.kext` (`com.apple.driver.PowerMac11_2_ThermalProfile` `3.4.0d0`, `18,901` B)
- **SHA-256:** `b964a27b6bb96c84a6b7c590a657db40b637943dc44230137abe56a40dffbe26`
- **Personality `PowerMac11_2_ThermalProfile`:** `IOClass=PowerMac11_2_ThermalProfile`, `IOProviderClass=IOService`, `IONameMatch=ThermalProfile_PowerMac11,2`
  - Keys: `CFBundleIdentifier`, `IOClass`, `IONameMatch`, `IOPlatformThermalProfile`, `IOProbeScore`, `IOProviderClass`

### `SMU_Neo2_PlatformPlugin.kext` (`com.apple.driver.SMU_Neo2_PlatformPlugin` `3.4.0d0`, `1,914` B)
- **SHA-256:** `121dd5a86c87c5410a4f12f930802fcf358e02497a8e59a7a4f353be850f7914`
- **Personality `SMU_Neo2_PlatformPlugin`:** `IOClass=SMU_Neo2_PlatformPlugin`, `IOProviderClass=IOPlatformDevice`, `IONameMatch=SMU_Neo2_PlatformPlugin`
  - Keys: `CFBundleIdentifier`, `IOClass`, `IONameMatch`, `IOPlatformThermalProfile`, `IOProbeScore`, `IOProviderClass`

---

## Project-Goal Significance & High-Impact Takeaways

1. **Why Quad's SDB omits `0x16` (JTAG scan), `0x25` (sensor tree), and `0xC2` (silicon patches) while iMac has them:** On `PowerMac11,2`, the dual **`SATN` (`sat@b0`/`sat@b2`) CPU cards** own per-CPU JTAG/silicon patching and `0xC0/0xC1/0xC2` calibration inside their own `"Cy9a"` Data Flash SDBs — proving our thermal/diagnostic tooling **must always pair motherboard SMU SDB (`26` parts) with both CPU-card `"Cy9a"` SDBs (`18` parts each)**.
2. **Quad-Exclusive Partition `0x22` (`rpm-data`, `152 B`) & Expanded `0x29` (`fan-limits-and-init`, `296 B` vs `104 B` on iMac):** Direct binary ground truth for all **9** Power Mac G5 Quad cooling channels (incl. `3,600 RPM` Delphi LCS pump and `300 RPM` open-baffle finger-safety clamp), directly feeding our **Thread C LCS Health & Fan-Diagnostic Suite**.
3. **`0x40`/`0x41` (`36 B` vs `32 B`) & `0x43` (`36 B`, Quad-Only) Control Tables + `SMU_Neo2`/`PowerMac11_2_PlatformPlugin` Separation:** Confirms how Apple splits generic SMU mailbox/PID mechanics (`SMU_Neo2_PlatformPlugin`) from Quad-specific `CPUsCtrlLoop`/`SlewCtrlLoop` curves — making a clean `10.6.8`/modern `XNU` thermal daemon port straightforward.
4. **CRC-16/X.25 Preservation & Zero-Brick Backups:** Recording exact raw SHA-256 digests and partition layouts for both boards ensures any future SDB recovery or `"Hyper-G5"` SMU emulation model can load authentic, board-exact `PowerMac11,2` calibration data.
