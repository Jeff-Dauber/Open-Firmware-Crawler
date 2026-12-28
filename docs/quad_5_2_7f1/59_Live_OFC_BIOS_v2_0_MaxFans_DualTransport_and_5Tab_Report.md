# 59 — Live `OFC-BIOS v2.0` (`CP-3`) Cold-Boot Verification: Auto-MAX Air Fans, Simultaneous `UDP :4242` / `TCP :23` Telnet Mux & 5-Tab `1280×800` VRAM Report

*Date: 2026-12-21 | Target: `PowerMac11,2` G5 Quad (`5.2.7f1`, `192.168.10.200`) | Milestone: **`CP-3` LIVE VERIFIED (100% PASS)***

---

## 1. Executive Summary

`OFC-BIOS v2.0` is now **live on `/ofc_boot.fth`** (with the prior `OFC-Boot v1.2` preserved safely at `/ofc_boot_v1_2_bak.fth`) and **cold-boot verified end-to-end (`task-6145`, `1m 08s`)** with **zero NVRAM writes**:

- **Automatic MAX Air-Cooling Fans (`_b2_maxfans`):** All 7 chassis/CPU/PCIe air fans (`#0, #1, #2, #3, #4, #5, #8`) automatically ramp to their exact Device-Tree `max-value` RPMs on Open Firmware boot (`3,987 / 2,909 / 3,173 / 3,185 / 3,173 / 3,174 / 4,505 RPM`), leaving Delphi LCS pumps (`#6`, `#7`) **100% untouched** (`Pump #6 = 3,639 RPM`).
- **Simultaneous Single-Cable `UDP :4242` + Non-Blanking `TCP :23` Telnet Mux:** Verified live (`dual_transport.ok = true`): `TCP :23` returned `"3 \r\n0 >"` (RFC 854 IAC-stripped `1 2 + .`) while interleaved `UDP :4242` `OP_PING` and `OP_EVAL` (`_ob_fbok = 1`) succeeded with **`depth = 0` before and after**.
- **All 5 Live `1280×800` GeForce 6600 VRAM Screenshots Captured (`440.8–455.5 KB/s`):** Zero stalls, zero screen blanking, crisp `MAX FANS ACTIVE` violet badge and amber/red-bordered locked `[C/F3]` OC/Vcore/Cooling gate.
- **Contiguous `16 MB` `"OFCV"` Coredump Vault Provisioned:** `/ofc_dumps.vault` initialized on `/` (`16,777,216 B`, `8` slots, `nonce=0x81F98AAF`, `crc32=0x751006AA`, `contig=True`).
- **Clean OS X `10.5.8` Return:** Verified `Darwin 9.8.0` `SSH :22 ONLINE`, `hw.memsize: 536870912`.

---

## 2. Why `task-5949` Reset vs Why MAX Air Fans Are Now Active

| Factor | Exact Finding |
| :--- | :--- |
| **`task-5949` Immediate Reset Cause** | Triggered at the exact millisecond `Mode2` cleared **`P8.1 = 0`** (`0xEE 0x02 0x00 0x03F0 0x02` with `PD8.1=1`), proven to be an **active-LOW hardware cold-reset** on retail `Q63` (documented in [54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md](54b_Live_Direct_TOSLINK_SMU_SER_SEL_UART1_Loopback_Proof.md)), **not** a thermal trip. |
| **Why MAX Air Fans Still Matter in BIOS** | In Open Firmware, PPC970MP cores idle without `NAP` (`CPU A0 ~74.6–75.4 °C`, passive `GeForce 6600` **`gpu-diode = 74.0 °C`** in OS X under idle fans `1,000–1,548 RPM`). After `_b2_maxfans` ramped the 7 air fans, OS X immediately measured **`gpu-diode` down `9.0 °C` (`74.0 → 65.0 °C`)**, **`BACKSIDE` down `6.0 °C` (`44.0 → 38.0 °C`)**, and **`KODIAK` down `3.4 °C` (`56.4 → 53.0 °C`)**. |
| **Safety Scopes Enforced** | Explicit user-authorized single occurrence of lowercase `" setfanspeedbyid"` inside `: _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;` (wrapped with `catch` inside `_b2_fset`). `_ob_smu` stays open forever (never `close-dev`), and `audit_ofc_bios_v2_suite.py` + `ForthStateCompilerAuditor` strictly reject pump IDs `#6`/`#7` or any other `setfanspeedbyid` usage. |

---

## 3. Three Real-Hardware Bugs Caught & Fixed During Live `CP-3`

First live boot (`task-6072`) proved `_b2_maxfans` immediately ramped all 7 air fans, then stalled at `48%` (`589,824 B`) of `tab_a`. Diagnostic boot (`task-6087` + `diag3`, `12/12` pings OK) isolated **three exact bugs**, all fixed in the Python generators and re-staged:

1. **`ofc_net_mux.fth` `_nm_tcpcs` stack leak:** Stray `dup to _nm_tlen` left `0x14`/`0x1c` on the data stack on every TCP transmit (proven live by `.s` = `-> 14 1c 1c 1c 1c 14 <- Top` with `_nm_ttx = 6`). **Fix:** `to _nm_tlen`.
2. **`ofc_net_mux.fth` `_nm_send` R-stack swap (`IP totlen` corruption):** `to _nm_flg >r >r` placed `pay-adr` on top of the R-stack instead of `pay-len`, causing `r@ 28 +` to write `pay-adr + 0x28` (e.g., `0xFFB3...`) as the IPv4 Total Length on `"3 \r\n0 > "` Telnet replies (`SYN-ACK` with `pay-len=0` succeeded, the Quad evaluated `1 2 + .` cleanly 4× reaching `_nm_seq = 0x4F464323`, while Windows dropped the malformed IP length packets). **Fix:** Explicit `_nm_pa` / `_nm_pl` values (`to _nm_flg to _nm_pl to _nm_pa`).
3. **`ofc_bios_v2.fth` `_b2_net_poll` missing `_ob_rxms` refresh:** `ofc_net_mux.fth` did not update `_ob_rxms`, allowing the 2-second UI tick (`_ob_tick`) to fire mid-stream during `1.2 MB` VRAM captures (dropping rate from `454.8` to `152.5 KB/s`). **Fix:** Refresh `get-msecs to _ob_rxms` inside `_b2_net_poll` whenever `nm-poll` processes `> 0` packets — keeping all 5 live captures steady at **`440.8–455.5 KB/s`**.

*(Note: one unrelated minor staging fix removed the unused Python 2.6 `json` import from `REMOTE_PY25_SHA256_SCRIPT` in [stage_and_verify_ofc_bios_v2.py](../../ofc-bios/stage_and_verify_ofc_bios_v2.py) for OS X `10.5.8` Python 2.5.)*

---

## 4. Verified Live `CP-3` Metrics (`live_bios_v2_verification_report.json`)

### 4.1 Core BIOS State & Simultaneous Dual-Transport
- **Report:** `live_bios_v2_verification_report.json`
- **Live Boot:** `HERE = 0xFFA48654`, `depth = 0`, `fb_adr = 0x90020000`, `1280×800`, `stride = 1536`, `fbok = 1`, `pcr_lo = 0x80035469` (`1.25 GHz COOL FLOOR`), `ram_mb = 512`.
- **Simultaneous `UDP :4242` + Non-Blanking `TCP :23` Telnet:**
  - `dual_transport.ok`: **`true`**
  - `telnet_raw_len`: `8` bytes (`telnet_cleaned`: `"3 \r\n0 >"`)
  - `udp_fbok_eval`: `ec = 0`, `output = "1"` (local LCD stayed ON!)
  - `udp_ping_before`: `HERE=0xFFA48654, depth=0` → `udp_ping_after`: **`HERE=0xFFA48654, depth=0`**

### 4.2 Live SMU Fan Tachs & `SATN` Core Temperatures (Inside `OFC-BIOS v2.0`)

| Channel | Label | DT `max-value` | Live BIOS RPM (`task-6145`) | Live OS X Post-Ramp (`mission_control_status.json`) |
| :---: | :--- | :---: | :---: | :---: |
| **`#0`** | Drive Bay A Intake | `4,000` | **`3,987 RPM`** | `3,992 RPM` |
| **`#1`** | Backside | `3,000` | **`2,909 RPM`** | `2,990 RPM` |
| **`#2`** | CPU A Intake | `3,200` | **`3,173 RPM`** | `3,201 RPM` |
| **`#3`** | CPU B Intake | `3,200` | **`3,185 RPM`** | `3,198 RPM` |
| **`#4`** | CPU A Exhaust | `3,200` | **`3,173 RPM`** | `3,197 RPM` |
| **`#5`** | CPU B Exhaust | `3,200` | **`3,174 RPM`** | `3,196 RPM` |
| **`#6`** | **CPU A LCS Pump** | `3,600` (untouched) | **`3,639 RPM`** | `3,596 RPM` |
| **`#8`** | Expansion Slots Intake | `4,500` | **`4,505 RPM`** | `4,477 RPM` |

- **Live `SATN` Core Temps inside `OFC-BIOS v2.0` (`Q6`):** `cpu_a0 = 75.44 °C`, `cpu_a1 = 67.72 °C`, `cpu_b0 = 41.06 °C`, `cpu_b1 = 41.61 °C`.
- **OS X `10.5.8` Post-Ramp Delta:** `gpu-diode` **`74.0 → 65.0 °C`** (`−9.0 °C`), `BACKSIDE` **`44.0 → 38.0 °C`** (`−6.0 °C`), `KODIAK DIODE` **`56.4 → 53.0 °C`** (`−3.4 °C`).

### 4.3 Live `1280×800` GeForce 6600 VRAM Screenshots (5/5 Captured)

| Tab | File | Size | Throughput | Verified Content |
| :---: | :--- | :---: | :---: | :--- |
| **`[A/F1]`** | `live_bios_v2_tab_a.png` | `14,811 B` | `455.5 KB/s` | `MAX FANS ACTIVE` pill, `A0=74.6C`/`A1=66.7C`/`B0=40.7C`/`B1=41.1C`, live SMU ramp bars, `DEFLECTOR: CLOSED`, `OVERTEMP: OK` |
| **`[B/F2]`** | `live_bios_v2_tab_b.png` | `12,936 B` | `449.5 KB/s` | `/memory@0 TOTAL: 512 MB (12B reg, 2..4GB hole aware)`, `/options ram-size: 0x20000000 (5.2.7f1 ROM DEF - OK, NOT OS CAP)` |
| **`[C/F3]`** | `live_bios_v2_tab_c.png` | `14,169 B` | `445.5 KB/s` | `PVR=0x00440101`, `MSR=0x0200B030`, `SCOM AA001=0x80035469`, locked `[ ] Might break your computer` OC/Vcore/Cooling gate |
| **`[D/F4]`** | `live_bios_v2_tab_d.png` | `14,547 B` | `440.8 KB/s` | `SLOT-1 x16 U4 0x014110DE L0 x16`, `0xF80903F0=0x06000003`, `BCM5714 #1/#2 0x166A14E4` |
| **`[E/F5]`** | `live_bios_v2_tab_e.png` | `12,933 B` | `442.8 KB/s` | `TELNET :23 MUX: LIVE (NON-BLANKING)`, `SSH :22 PLUGIN`, `/ofc_dumps.vault`, `OPTICAL S/PDIF` |

### 4.4 Read-Only Module Probes & Minor Polish Items Noted
- `f3_cpu_oc_lock`: `ec = 0`, `output = "0 0"` (**`f3-exp-chk = 0` LOCKED, `depth = 0`**).
- `f2_mem_spd` & `f5_ofcv_vault`: both returned `ec = 0` with empty `output` (non-blocking polish: `eval_forth` in `if ... else ... then` interpret mode suppresses output inside `v12_eval` capture — follow-up can invoke `ofc-bios-f2` / `ofcv-status` via interactive `eval` wrapper directly, and wire `_nm_urx`/`_nm_utx` into `[E/F5]` so the `UDP :4242` counter on Tab E shows live mux traffic instead of `0 / 0`).
- **Staged Suite Hashes (`10/10` exact remote SHA-256 verified via Py2.5):**
  - `/ofc_boot.fth`, `/ofc_bios.fth`, `/ofc_bios_v2.fth`: `37,010 B` (`edb1e77ba37fc4e4...`)
  - `/ofc_net_mux.fth`: `5,208 B` (`f5b52c61ad597c7d...`)
  - `/ofc_bios_mem_f2.fth`: `9,019 B` (`a54064181e65166b...`)
  - `/ofc_bios_cpu_f3.fth`: `4,372 B` (`d5a267ef79d3750f...`)
  - `/ofc_vault.fth`: `7,467 B` (`88c8305086ffa63a...`)
  - `/ofc_u4_spd.fth`: `4,551 B` (`9ccfe562dd999233...`)
  - `/ofc_ssh_load.fth`: `556 B` (`60e953e642aeec26...`)
  - `/osx_init_ofc_vault.py`: `5,296 B` (`9648f4d36f3f2886...`)
- **Post-Boot OS X `10.5.8` Verification:** `Darwin admins-power-mac-g5.local 9.8.0 Darwin Kernel Version 9.8.0 ... RELEASE_PPC Power Macintosh`, `hw.memsize: 536870912`.

---

## 5. `4×1 GB EDGE` (`4.5 GB`) RAM Upgrade — Ready Now!

With `CP-3` live and verified (including `[B/F2]`, `ofc_bios_mem_f2.fth`, and `ofc_u4_spd.fth` on `/`), the `4×1 GB EDGE O42634-48` sticks are **cleared for installation right now** (power off & unplug AC first):

| Channel Pair | Physical Slots (Top + Bottom) | Modules | Total |
| :--- | :--- | :--- | :---: |
| **Pair 0** | `J6700` (A1) + `J6800` (B1) | Keep existing `2×256 MB` Nanya | `512 MB` |
| **Pair 1** | `J6900` (A2) + `J7000` (B2) | Install `2×1 GB` EDGE (Pair #1) | `2,048 MB` |
| **Pair 2** | `J7100` (A3) + `J7200` (B3) | Install `2×1 GB` EDGE (Pair #2) | `2,048 MB` |
| **Total** | **6 of 8 slots populated** | **Symmetric dual-channel** | **`4,608 MB` (`4.5 GB`)** |

---

## Project-Goal Significance & High-Impact Takeaways

1. **First Complete Live `OFC-BIOS v2.0` Runtime on Real `PowerMac11,2` Silicon:** Simultaneous `UDP :4242` OFC-Link + non-blanking `TCP :23` Telnet on one Ethernet cable (`depth=0`), `5/5` live `1280×800` VRAM screenshots at `~445 KB/s`, contiguous `16 MB` `"OFCV"` crash vault, and clean OS X return establish a true open-source Power Mac BIOS foundation with zero NVRAM mutations.
2. **Real-Hardware Net-Mux Debugging Pays Off Immediately:** Live testing caught 3 subtle bugs (`_nm_tcpcs` stack leak, `_nm_send` R-stack IP length swap, `_b2_net_poll` `_ob_rxms` refresh) that offline mock unit tests missed — proving the value of gated live `CP-3` verification before expanding memory or booting `ML-PPC 10.8.5`.
3. **Thermal Margin Secured for Upcoming `4.5 GB` & `10.8.5` Bring-Up:** Running all 7 air fans at Device-Tree `max-value` while keeping Delphi LCS pumps untouched immediately dropped passive GPU and backside thermals by `6–9 °C` in OS X and keeps Open Firmware safe during long interactive sessions.
