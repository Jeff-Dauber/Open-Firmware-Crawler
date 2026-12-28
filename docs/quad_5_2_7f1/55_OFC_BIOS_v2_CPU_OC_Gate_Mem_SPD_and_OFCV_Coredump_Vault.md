# `OFC-BIOS v2.0` (`WP-1`) — Memory/SPD `[B/F2]`, CPU/SATN & Locked OC Gate `[C/F3]`, and Zero-Corruption `"OFCV"` Coredump Vault

**Master Spec:** [`55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md`](55_00_OFC_BIOS_v2_Master_Work_Packages_and_Checkpoints.md)  
**Builders & Selftests (All Exit `0`, Offline Only):**
- **Task 55A:** `live_session/build_ofc_bios_v2_mem_module.py` -> `ofc_bios_mem_f2.fth` + `ofc_u4_spd.fth`
- **Task 55B:** `live_session/build_ofc_bios_v2_cpu_oc_module.py` -> `ofc_bios_cpu_f3.fth`
- **Task 55C:** `live_session/build_ofc_bios_v2_coredump_vault.py` -> `ofc_vault.fth` + `osx_init_ofc_vault.py`

---

## Project-Goal Significance & High-Impact Takeaways

1. **All 3 `WP-1` Hardware Subsystems Ship Clean (`0` Forth Auditor Errors, `0` Cross-Module Collisions, Strict LF/ASCII/`Str31`):**  
   Every Forth artifact (`ofc_u4_spd.fth`, `ofc_bios_mem_f2.fth`, `ofc_bios_cpu_f3.fth`, `ofc_vault.fth`) passes `ForthStateCompilerAuditor(QUAD_WORDS_TXT)` with **`0` errors**, **`0` unknown/hidden words**, `<= 75` chars/line, strict LF (`\n`), isolated namespaces (`f2-*`, `f3-*`, `ofcv-*`), and `100%` of hardware safety red lines (`0` fan writes, `0` `close-dev` on `/smu@0`, `0` SATN/Pulsar2 writes, `0` `0xF900xxxx` / `SCOM 0x000F00` reads).
2. **`[C/F3]` Locked Experimental OC / Vcore / Cooling Gate Establishes Safe Hardware Governance:**  
   `ofc_bios_cpu_f3.fth` gives real-time read-only visibility into `PPC970MP` SPRs (`PVR`, `HID0/1/4`, `MSR`, `SDR1`), `SCOM 0x0AA001` (`PCR` 2.50 GHz / 1.25 GHz / 625 MHz), `SATN 0xB0/0xB2` (`v0068` + live `reg 0x3F` Vcore/Temp/Idd), and all 9 SMU fan/pump RPM channels, while keeping `f3-exp-chk = 0` (`[ ] Might break your computer [UNTESTED - LOCKED]`) hardcoded read-only with **zero hardware writes** in `v2.0`.
3. **Zero-HFS+-Corruption `"OFCV"` Coredump Vault — Binary-Verified Against `WP-3`'s Browser:**  
   `osx_init_ofc_vault.py` (strictly Python 2.5 compatible for OS X `10.5.8`) pre-allocates a single contiguous `16 MB` `/ofc_dumps.vault` via Darwin `F_PREALLOCATE` (`F_ALLOCATECONTIG | F_ALLOCATEALL`), stamping a `64 KB` `"OFCV"` header + random 32-bit `nonce` + IEEE CRC-32 over `hdr[0x000..0x200]`. `ofc_vault.fth` implements bit-exact IEEE CRC-32 (`0xEDB88320`) in pure Forth and **refuses ANY `write-blocks` call** unless `"OFCV"` magic, header CRC-32, and instance `nonce` all match at the target LBA. Cross-verified directly with `WP-3`'s `ofc_coredump_browser.parse_vault_bytes()` (`hdr_crc32_ok=True`, `8` slots)!
4. **Dossier `54_` Empty-Stdout Fix Closed (`ofc_u4_spd.fth`):**  
   Appended `ofc-u4-dimm-status` and `ofc-spd-scan-all` at EOF of `captures/quad_ddr2_45gb_rescue/ofc_u4_spd.fth` (LF-only, `0` auditor errors), so evaluating it via `_v12_eval` immediately prints the full read-only U4 MC + 8-slot SPD summary.

---

## 1. Delivered Artifacts, Exact SHA-256s & Audit Summary

| Artifact (`Str31` len) | Size | LF Only | `ForthStateCompilerAuditor` | Safety / Compat Gate | SHA-256 |
|---|---:|:---:|---|---|---|
| `captures/quad_ddr2_45gb_rescue/ofc_u4_spd.fth` (`14`) | `4,551 B` | Yes | `passed=True`, `0` err, max `75` | Auto-EOF `ofc-u4-dimm-status` + `ofc-spd-scan-all` | `9ccfe562dd999233fec70717ddc322d76fc4c866e39a70793078cebd43c96473` |
| `captures/ofc_bios_v2_build/ofc_bios_mem_f2.fth` (`19`) | `9,019 B` | Yes | `passed=True`, `0` err, `330` ln, max `69` | `22/22` PASS (`f2-pop-mask`, `f2-fail-mask`, `f2-tot-mb`, `SPD-WP=RO`) | `a54064181e65166b5f0b38db17533d346cee6af727f74352e0504b5cc3b44a10` |
| `captures/ofc_bios_v2_build/ofc_bios_cpu_f3.fth` (`19`) | `4,372 B` | Yes | `passed=True`, `0` err, `142` ln, max `69` | `19/19` PASS (`0` writes, `f3-exp-chk=0` locked) | `d5a267ef79d3750f2c2f8444f6cbd0655f431e89a0478a35c61becc956b3bc31` |
| `captures/ofc_bios_v2_build/ofc_vault.fth` (`13`) | `7,467 B` | Yes | `passed=True`, `0` err, `254` ln, max `69` | `19/19` PASS (`OFCV` + CRC-32 + nonce guard) | `88c8305086ffa63ad1fbf252a8c0805d0827dda8484a3d73efac959affb421e6` |
| `captures/ofc_bios_v2_build/osx_init_ofc_vault.py` | `5,296 B` | Yes | N/A (Python 2.5) | `9/9` Py2.5 checks + `WP-3` `parse_vault_bytes` PASS | `9648f4d36f3f2886deb66e1ab73126b115489f177869b373b13cdb1070c648b6` |

---

## 2. Task-by-Task Technical Design

### 2.1 Task `55A` — `ofc_u4_spd.fth` EOF Fix & `[B/F2]` UI State Cache
- **`ofc_u4_spd.fth`:** Fixed the empty-stdout behavior observed in dossier `54_` when loaded via `_v12_eval` by appending `ofc-u4-dimm-status` and `ofc-spd-scan-all` at EOF. Normalized line endings to strict LF (`\n`).
- **`ofc_bios_mem_f2.fth` (`f2-*`, public `ofc-bios-f2`):** Added cached `[B/F2]` UI summary values:
  - `f2-tot-mb`: total usable RAM in MB decoded from 12-byte `/memory@0` `" reg"` tuples across the `2..4 GB` PCI/MMIO hole.
  - `f2-fail-mask`: 8-bit last-POST failed-DIMM slot bitmask from `SMU PRAM[12]` (`0xFFF0EEA0` / `0xFFF0F270` -> `/smu@0` `" smu-read-pram"`).
  - `f2-pop-mask`: 8-bit populated DIMM slot bitmask (`0xA0..0xAE`) accumulated during `ofc-f2-spd`.
  - `f2-wp-ro = 1`: read-only SPD write-protect status indicator (`SPD-WP=RO (read-only)`), guaranteeing zero SPD writes.

### 2.2 Task `55B` — `[C/F3]` CPU, SATN, SMU RPM & Locked Experimental OC Gate
- **Namespace:** `f3-*`, public entry `ofc-bios-f3`.
- **Read-Only Telemetry:**
  - `f3-spr-dump`: reads `pvr@`, `hid0@`, `hid1@`, `hid4@`, `msr@`, `sdr1@`, and `aa001 scom@` (`PCR` decoded as `2.50 GHz Full` / `1.25 GHz Half` / `625 MHz Quarter`).
  - `f3-sat-dump`: opens `/smu@0/smu-i2c-control@0/i2c-bus@b` (cached in `f3-i2c-ih`, never `close-dev`), reads `reg 0x00` (`v0068` check) and `reg 0x3F` (`16 B` live Vcore/Temp/Idd) for both `SATN 0xB0` and `0xB2` into a `64 B` `alloc-mem`'d buffer (unconditionally freed in outer wrapper).
  - `f3-fan-dump`: reads SMU fan/pump RPMs for channels `0..8` via `" GetFanSpeedByID"` on cached `/smu@0` handle `f3-smu-ih`.
- **Locked Experimental Gate (`f3-oc-gate`):**
  - `0 constant f3-exp-chk` (hardcoded `0`, uninteractable `[ ] Might break your computer [UNTESTED - LOCKED]`).
  - Documents future register targets (`PCR SCOM 0x0AA001 + Pulsar2 0xD4 + SATN 0x18/0x19`, `SATN 0x30/0x31 Q12 <= 1.40V`, `SMU 0x4A Pump >= 3200 RPM`) with **zero** hardware writes (`0` `scom!`, `0` `write-i2c`, `0` fan writes).

### 2.3 Task `55C` — Zero-HFS+-Corruption `"OFCV"` Coredump Vault
- **Contiguous Layout (`16,777,216 B` = `16 MB`):**
  - `65,536 B` (`64 KB`) `"OFCV"` header/directory (`0x00: magic "OFCV"`, `0x04: ver=1`, `0x08: num_slots=8`, `0x0C: slot_size=2,088,960 B`, `0x10: nonce`, `0x14: used_count`, `0x18: hdr_crc32` over `hdr[0x000..0x200]` with `0x18..0x1B = 0`, `0x40 + i*24`: 8 slot entries).
  - `8 × 2,088,960 B` (`~2 MB` each = `4,080` 512-byte sectors/slot).
- **Python 2.5 Initializer (`osx_init_ofc_vault.py`):**
  - Zero Python 3 syntax (`no f""`, `no b""`, `no with`, `no except E as e`, no Py3-only ctypes). Uses Darwin `fcntl(fd, 42 /* F_PREALLOCATE */, ...)` with `F_ALLOCATECONTIG | F_ALLOCATEALL` and `os.urandom(4)` instance nonce.
- **Open Firmware Vault Driver (`ofc_vault.fth`, `ofcv-*`):**
  - Public words: `ofcv-read-hdr`, `ofcv-status`, `ofcv-list`, `ofcv-snap`.
  - **Hard Write Guard (`ofcv-verify-hdr`):** Before **any** `" write-blocks"` call, re-reads sector 0 at `ofcv-lba` and asserts `magic == 0x4F464356`, `ofcv-crc32(hdr[0..0x1FF]) == stored_crc32`, and `hdr_nonce == ofcv-nonce != 0`. Any mismatch aborts immediately with `[OFCV] REFUSE WRITE`.
  - **Snapshot Collectors (`ofcv-snap`):** Captures `"OFCD"` record (`SRR0`, `MSR`, `PVR`, `HID0`, `HID4`, `here`, `depth`, `SCOM 0x0AA001` `hi/lo`), `/options` `" AAPL,OSXPanic"`, SMU `"RONH"` `96 B` ring (`0x2127..0x2186` via `" get-smu-data-block-record"`), and `SATN 0xB0/0xB2 reg 0x3F` (`16 B` each) into a `4 KB` `alloc-mem`'d buffer (unconditionally freed in outer wrapper).
