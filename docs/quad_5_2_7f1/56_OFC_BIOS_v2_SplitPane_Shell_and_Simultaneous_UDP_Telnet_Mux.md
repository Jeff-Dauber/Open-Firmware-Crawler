# Task 56 (`WP-2`): `OFC-BIOS v2.0` Split-Pane Shell & Simultaneous `UDP :4242` + Non-Blanking `Telnet :23` Mux (`PowerMac11,2 // 5.2.7f1`)

**Status:** `CP-1` Build & Offline Audit **100% PASS** (`exit 0`, zero live touches to `192.168.10.200`).  
**Owned Builders:**
- Task `56A`: [`live_session/build_ofc_bios_v2_shell.py`](../../ofc-bios/build_ofc_bios_v2_shell.py)
- Task `56B`: `live_session/build_ofc_bios_v2_net_mux.py`

**Built & Audited Artifacts (`captures/ofc_bios_v2_build/`):**
- [`ofc_bios_v2.fth`](../../ofc-bios/ofc_bios_v2.fth) (`620` lines, `6,994` tokens, `max_line = 78 <= 78`, strict LF, `0` errors, SHA-256 `bc751bfebffa15aa29c0331bfb77b9aa9a317a9f8f783d4799af150cc2befa4b`)
- [`ofc_net_mux.fth`](../../ofc-bios/ofc_net_mux.fth) (`118` lines, `max_line = 70 <= 78`, strict LF, `0` errors, SHA-256 `ea7f6b6803bddb48e309607a84608efecb7239fef8e0da273d880fcfc6cafc53`)
- 5 `1280×800` 8-bpp CLUT preview PNGs: `ofc_bios_v2_tab_a.png` (`15,261 B`), `ofc_bios_v2_tab_b.png` (`14,755 B`), `ofc_bios_v2_tab_c.png` (`14,527 B`), `ofc_bios_v2_tab_d.png` (`15,143 B`), `ofc_bios_v2_tab_e.png` (`14,036 B`).

---

## 1. Task `56A` — `OFC-BIOS v2.0` Split-Pane Shell (`ofc_bios_v2.fth`)

Preserves the user-approved `1280×800` 8-bpp CLUT split-pane layout from `OFC-Boot v1.2` while upgrading every title, Bootpicker card, and BIOS Setup tab to the frozen `OFC-BIOS v2.0` specification (`55_00`):

- **Unified Branding:** Replaced `OFC-BOOT v1.0` -> **`OFC-BIOS v2.0`** everywhere (both in the Forth `2×` header and in all 5 preview PNGs, enforced by automated assertions).
- **Compact `[1..7]` Left Bootpicker (`0x1EC × 0x224` panel, `7 × 0x46` pitch):**
  1. `[1] Mac OS X 10.5.8 (hd:3)` — Default production boot via `hd:,\\:tbxi`
  2. `[2] OS X 10.8.5 ML-PPC (hd:5)` — `hd:5,\System\Library\CoreServices\BootX` (`-v keepsyms=1`, `AAPL,debug-scc=1`)
  3. `[3] OS X 10.6.8 / PCIe NVMe` — Hooks `nvme_disk.fth` + `ofc_xnu_bridge.fth` + `nvme:` alias
  4. `[4] Dual-Display IOBootNDRV` — Safe `0x97F00000` / L0 GPU display injection
  5. `[5] Cycle BIOS Tab ([A..E])` — Cycles all 5 right-pane tabs (`_ob_tab 1+ 5 mod`)
  6. `[6] Open Firmware 0 > Console` — Clean teardown + `quit`
  7. `[7] Stock Apple ROM Telnet` — `_ob_teardown " enet:telnet,192.168.10.200" io` fallback
- **5 Right-Pane BIOS Tabs (`[A/F1]`..`[E/F5]`):**
  - **`[A/F1] Thermal & LCS`:** 4-core SATN die temps/Vcore/Idd + 9 read-only SMU fans/pumps (`_ob_draw_ta`).
  - **`[B/F2] Memory & SPD`:** Verified 12-byte `/memory@0` `reg` sum (`_v12mb`), actual `/options/ram-size` string display annotating `0x2000000` as `(5.2.7f1 ROM DEF - OK, NOT OS CAP)`, plus `[M]` hook for `ofc_bios_mem_f2.fth` + `ofc_u4_spd.fth`.
  - **`[C/F3] CPU, OC & Cooling`:** Live read-only PPC970MP SPRs (`PVR`, `PIR`, `MSR`, `SCOM 0x0AA001` `PCR`) + dimmed red/amber-bordered **`[ ] Might break your computer -- Experimental OC / Vcore / Cooling [UNTESTED - LOCKED]`** panel listing `PCR`, `Pulsar2 0xD4`, `SATN 0x30/0x31 Vcore`, and `SMU 0x4A Fan` as **`[LOCKED]`** (`0` hardware writes), plus `[C]` hook for `ofc_bios_cpu_f3.fth`.
  - **`[D/F4] PCIe, GPU & NVMe`:** U4 + HT2100 PCIe slot fabric, U4 apertures, BCM5714 Dual GbE (`_ob_draw_tb`), and `nvme_disk.fth` hook.
  - **`[E/F5] Net, Coredumps & Diag`:** Live `UDP :4242` + `Telnet :23` simultaneous status & RX/TX counters, `:22 /ofc_ssh.elf` plugin slot (`_nm_ssh_vec`), `"OFCV"` `/ofc_dumps.vault` + `[V]` hook for `ofc_vault.fth`, `AAPL,OSXPanic` NVRAM check, and `[O]` hook for Shasta/CS8416 Optical S/PDIF (`ofc_spdif_of_live_tx.fth`).

---

## 2. Task `56B` — Cooperative Single-Cable Ethernet Mux (`ofc_net_mux.fth`)

Replaces Apple's screen-blanking `/packages/telnet` with a cooperative single-cable demuxer running inside the 60 Hz UI loop on shared `_ob_eih` (`192.168.10.200`) WITHOUT closing `screen`:

- **Protocol Multiplexing (`nm-poll`):**
  - `ARP (0x0806)` -> delegates to `_nm_arp_v` (`_ob_arp!`)
  - `UDP :4242` (`OFC1`) -> delegates to `_nm_udp_v` (`_ob_dsp`)
  - `TCP :23` (Telnet) -> single-session RFC 793 micro-TCP (`SYN` -> `SYN+ACK`, `ACK`, `PSH/ACK` with 3-byte `0xFF <FB..FE> <opt>` Telnet IAC stripping, line buffer evaluated via `['] evaluate catch` with `emit`/`type` captured into `PSH+ACK` reply + `0 > ` prompt, `FIN`/`RST` clean close, exact RFC 1071 IPv4 & TCP pseudo-header checksums)
  - `TCP :22` (SSH plugin slot) -> dispatches to `_nm_ssh_vec` when `/ofc_ssh.elf` is loaded
- **Zero-Collision Runtime Binding (`nm-init`):**
  - `ofc_net_mux.fth` defines strictly `_nm_*` + `nm-init`/`nm-poll` and dynamically discovers `_ob_eih`, `_obrx`, `_oblm`, `_ob_arp!`, `_ob_dsp` via `$find` inside `_nm_bind`.
  - `ofc_bios_v2.fth` lazy-loads `hd:3,\ofc_net_mux.fth` via `_b2_nm_init`, caches `nm-poll` in `_b2_nmp`, and automatically falls back to `_ob_net_poll` if `ofc_net_mux.fth` is absent.
  - Result: **0 cross-file word/variable collisions** and 100% standalone `ForthStateCompilerAuditor` pass on BOTH files!
- **Packet-Level Interleaved Selftest (`--selftest`):** Verified simultaneous `ARP`, `UDP :4242` (`OP_PING` + `OP_EVAL`), `TCP :23` Telnet (`SYN`/`SYN+ACK`/IAC-laden `PSH+ACK` eval/`FIN+ACK`), and `TCP :22` dispatch on one simulated wire with 100% valid RFC 1071 IPv4 & TCP checksums and zero interference.

---

## Project-Goal Significance & High-Impact Takeaways

- **True Single-Cable Dual-Protocol Firmware Console Without Screen Blanking:** Operators and automation can now run high-speed `UDP :4242` `OFC-Link` telemetry/VRAM rips AND interactive `TCP :23` Telnet Forth sessions **simultaneously** while the `1280×800` `OFC-BIOS v2.0` GUI remains live on the Quad's display—with `[7]` still preserving Apple's stock ROM Telnet as an emergency fallback.
- **Zero-Collision Modularity Ready for `CP-2` Master Audit & `CP-3` Live Boot:** Dynamic `$find` binding between `ofc_bios_v2.fth` (`_ob_*`/`_v12*`/`_b2_*`) and `ofc_net_mux.fth` (`_nm_*`/`nm-init`/`nm-poll`) guarantees zero symbol collisions with WP-1 (`f2-*`, `f3-*`, `ofcv-*`) and WP-3 (`ossh-*`), while locking all experimental OC/Vcore/Cooling controls strictly read-only (`0` hardware writes).
