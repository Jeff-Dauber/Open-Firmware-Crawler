# Power Mac G5 Quad (`5.2.7f1`) — `"### Dumpster ###"` DDR2 `SPD` Validator & `3-Beep` Rules

> [!IMPORTANT]
> **Preliminary Heuristic Correction (Superseded by `39_`):** In Section 3.1 below, the `lbz rX, 12(rY)` (`0xFFF0EC74..0xFFF0F154`) and `lbz rX, 18(rY)` (`0xFFF0F9CC`) hits read **Flash HWI/VPD** (`0xFFF03F00+12/+18`), **NOT** DDR2 SPD bytes. For the exact disassembly of the true U4 SPD validator (`0xFFF125B8..0xFFF13A64`) and the `0xFFF15518` March test `3-beep` path, see [39_Quad_EDGE_4x1GB_Post_Test_Disassembly_Slot_Pairing_and_4_5GB_Rescue.md](39_Quad_EDGE_4x1GB_Post_Test_Disassembly_Slot_Pairing_and_4_5GB_Rescue.md).

*Generated automatically by `audit_dumpster_spd_validator.py` from `quad_bootrom_1mb.bin` (`0x08000..0x156a0 (VA 0xfff08000..0xfff156a0)`).*

- **Machine-readable JSON:** `dumpster_spd_validator_summary.json`
- **BootROM SHA-256:** `92bbe8bdd95d22b3e67dfbce481fec7fc7d7129cc5523ce99f9002452ba6d86e`

---

## 1. Fatal Beep Stub (`0xFFF08850` = `3 Beeps`, `0xFFF08858` = `4 Beeps`, `0xFFF08860` = `5 Beeps`)

```asm
0xfff08850: 0x38200003   li r1, 3
0xfff08854: 0x48000010   b 0xfff08864
0xfff08858: 0x38200004   li r1, 4
0xfff0885c: 0x48000008   b 0xfff08864
0xfff08860: 0x38200005   li r1, 5
0xfff08864: 0x3c40f200   lis r2, 0xf200
0xfff08868: 0x60420800   ori r2, r2, 0x0800
0xfff0886c: 0x78420020   .long 0x78420020
0xfff08870: 0x80620000   lwz r3, 0(r2)
```

---

## 2. All Callers / Branches to Fatal Beep Stubs (`3` Found)

### `0xfff0b9d4` -> `0xfff08850` (**`3_BEEPS`**)
```asm
0xfff0b9bc: .long 0x7c007830
0xfff0b9c0: .long 0x7c000839
0xfff0b9c4: bc 12,2, 0xfff0b9e4
0xfff0b9c8: addi r15, r15, 2
0xfff0b9cc: cmplwi cr0, r15, 0x8
0xfff0b9d0: bc 12,0, 0xfff0b9a4
0xfff0b9d4: b 0xfff08850
```

### `0xfff0b9e0` -> `0xfff08850` (**`3_BEEPS`**)
```asm
0xfff0b9c8: addi r15, r15, 2
0xfff0b9cc: cmplwi cr0, r15, 0x8
0xfff0b9d0: bc 12,0, 0xfff0b9a4
0xfff0b9d4: b 0xfff08850
0xfff0b9d8: .long 0x7a80c602
0xfff0b9dc: cmplwi cr0, r0, 0x0
0xfff0b9e0: bc 12,2, 0xfff08850
```

### `0xfff15518` -> `0xfff08850` (**`3_BEEPS`**)
```asm
0xfff15500: lwz r13, 8752(r21)
0xfff15504: or r10, r10, r11
0xfff15508: or r10, r10, r12
0xfff1550c: or r10, r10, r13
0xfff15510: cmplwi cr0, r10, 0x0
0xfff15514: bc 4,2, 0xfff1551c
0xfff15518: b 0xfff08850
```

---

## 3. U4 I2C `SPD` Reader Callers (`7` Calls Into `0xFFF0E7A8..0xFFF0EC50`)

### 3.1 `lbz` Offsets Matching JEDEC DDR2 `SPD` Bytes (`0xFFF0A500..0xFFF15530`)

| SPD Byte | JEDEC Field | `lbz` Count in DDR2 Region |
| :--- | :--- | :--- |
| `2` | `MemoryType (0x08=DDR2)` | `3` |
| `3` | `RowAddrBits` | `2` |
| `4` | `ColAddrBits` | `2` |
| `5` | `Ranks_Minus1 (bits 2:0)` | `2` |
| `6` | `ModuleDataWidth (64/72)` | `2` |
| `9` | `tCK_MaxCL` | `2` |
| `11` | `DIMM_ConfigType (0x00=NonECC, 0x02=ECC)` | `2` |
| `13` | `PrimarySDRAMWidth (x4/x8/x16)` | `5` |
| `17` | `NumBanks` | `1` |
| `18` | `CAS_Latencies_Mask` | `13` |
| `20` | `DIMM_Type (0x02=UDIMM, 0x01=RDIMM, 0x04=SO-DIMM)` | `1` |
| `21` | `ModuleAttrs` | `1` |
| `23` | `tCK_CL_minus1` | `1` |
| `25` | `tCK_CL_minus2` | `1` |
| `27` | `tRP (0.25ns)` | `1` |
| `28` | `tRRD (0.25ns)` | `1` |
| `29` | `tRCD (0.25ns)` | `1` |
| `30` | `tRAS (1ns)` | `1` |
| `31` | `RankDensityBitmap (0x40=256M,0x80=512M,0x01=1G)` | `1` |
| `40` | `tRC_tRFC_Ext` | `1` |
| `41` | `tRC` | `1` |
| `42` | `tRFC` | `1` |

### 3.2 `0xFFF0B980..0xFFF0B9C0` Disassembly Window
```asm
0xfff0b980: 0x480037c9   bl 0xfff0f148
0xfff0b984: 0x7c0000a6   .long 0x7c0000a6
0xfff0b988: 0x78000040   .long 0x78000040
0xfff0b98c: 0x7c000164   .long 0x7c000164
0xfff0b990: 0x4c00012c   .long 0x4c00012c
0xfff0b994: 0x4bffd379   bl 0xfff08d0c
0xfff0b998: 0x4bffd335   bl 0xfff08ccc
0xfff0b99c: 0x4088003c   bc 4,8, 0xfff0b9d8
0xfff0b9a0: 0x39e00000   li r15, 0
0xfff0b9a4: 0x7de17b78   mr r1, r15
0xfff0b9a8: 0x48006251   bl 0xfff11bf8
0xfff0b9ac: 0x54218017   .long 0x54218017
0xfff0b9b0: 0x41820018   bc 12,2, 0xfff0b9c8
0xfff0b9b4: 0x5641463e   .long 0x5641463e
0xfff0b9b8: 0x38000003   li r0, 3
0xfff0b9bc: 0x7c007830   .long 0x7c007830
0xfff0b9c0: 0x7c000839   .long 0x7c000839
```

---

## 4. Safe Out-of-Band `EDGE O42634-48` `SPD` Read Procedure (**Never Hot-Plug RAM!**)

1. **Option A (Simplest):** Install 1 or 2 `EDGE` sticks into any **other DDR2 desktop PC** and run Linux `sudo modprobe eeprom && decode-dimms` (or `i2cdump -y <bus> 0x50`) to save exact bytes `0..255`.
2. **Option B (Bench SMBus Reader):** Power **only** the `SPD` EEPROM rails (`VDDSPD = 3.3V` + `GND`, `SCL`/`SDA` on DDR2 pins `195`/`197`, `SA0..SA2 = GND -> 0x50`) using a `3.3V` Arduino, Raspberry Pi, or Bus Pirate (`i2cdump`). **Do NOT hot-plug DIMMs into a powered G5 Quad!**
3. **What to Check First:** `byte[2]` (`0x08` = DDR2), `byte[11]` (`0x00` Non-ECC vs `0x02` ECC), `byte[13]` (chip width `x4`/`x8`/`x16`), `byte[20]` (`0x02` UDIMM vs `0x01` RDIMM), `byte[31]` (`0x01` = 1 GB/rank), and `byte[63]` (checksum).

---

## Project-Goal Significance & High-Impact Takeaways

1. **Exact Binary Map of `5.2.7f1` `3-Beep` Fatal Branches:** Every single branch targeting `0xFFF08850` (`3 beeps`), `0xFFF08858` (`4 beeps`), and `0xFFF08860` (`5 beeps`) is now pinned to an exact virtual address in `quad_bootrom_1mb.bin` — turning RAM upgrade debugging from guesswork into exact disassembly.
2. **Enables Targeted Bank-1 `of_romtool.py` Fixes (If Electrically Compatible):** Once out-of-band `SPD` bytes confirm the `EDGE` sticks are `1.8V` **Unbuffered** DDR2 (`byte[20] & 0x02`), these exact branch addresses tell us whether relaxing a single software check in Bank 1 unlocks **`4.5 GB` (`4,608 MB`)** — curing `ML-PPC` `reroute64`'s `441.58 MB` arena starvation!
3. **Direct Value for `"Hyper-G5"` Emulation & Community Preservation:** Documenting `"### Dumpster ###"`'s `U4` I2C `SPD` reader callers and fatal beep stubs closes another undocumented layer of Apple's pre-OF POST monitor.
