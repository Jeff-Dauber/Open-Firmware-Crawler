# `OFC-BIOS v2.0` — Frozen Master Work Packages, Task Decomposition & Checkpoints

> **Status:** **FROZEN (`CP-0` Active — 3 Peer Workers Dispatched)**
> **Target Hardware:** Apple Power Mac G5 Quad (`PowerMac11,2`, `4× PPC970MP`, BootROM `5.2.7f1`)
> **Base Spec:** [49_OFC_BIOS_v2_0_Architecture_Sketch_and_Feature_Shortlist.md](49_OFC_BIOS_v2_0_Architecture_Sketch_and_Feature_Shortlist.md)

---

## 1. Frozen User-Approved Requirements

1. **Split-Pane Layout Preserved (`1280×800` 8-bpp CLUT):** Keep the proven `OFC-Boot v1.2` split-pane layout — **Left Pane** = persistent `[1..7]` visual Bootpicker cards + countdown bar (with `[7]` Stock Apple ROM Telnet fallback); **Right Pane** = 5 BIOS Setup/Inspector tabs (`[A/F1]` Thermal & LCS, `[B/F2]` Memory & SPD, `[C/F3]` CPU, OC & Cooling, `[D/F4]` PCIe, GPU & NVMe, `[E/F5]` Net, Coredumps & Diag). Rename title everywhere from `OFC-BOOT v1.0` -> **`OFC-BIOS v2.0`**.
2. **`[C/F3]` Experimental OC / Vcore / Cooling Gate:** Display live read-only `PCR`/`Pulsar2 0xD4`, `SATN reg 0x30/0x31` Vcore, and `SMU 0x4A` fan/pump controls visibly **dimmed, `[UNTESTED — LOCKED]`, and uninteractable (`0` hardware writes in `v2.0`)** behind an unchecked `[ ] Might break your computer` warning checkbox.
3. **Simultaneous `UDP :4242` + Non-Blanking `Telnet :23` on One Cable:** Cooperative Ethernet frame demuxer inside `_ob_net_poll` (`ARP` + `UDP :4242` `OFC-Link` + RFC 793 micro-TCP `:23` Telnet) running alongside the local `1280×800` GUI without closing `screen`, plus `_nm_ssh_vec` hook on `TCP :22` for `/ofc_ssh.elf`.
4. **Zero-Corruption `"OFCV"` Coredump Vault + Browser:** Pre-allocated contiguous `16 MB` `/ofc_dumps.vault` (`64 KB` `"OFCV"` header/directory + `8 × ~2 MB` slots), verified by `"OFCV"` magic + CRC-32 + instance nonce before any `write-blocks`, browsable and symbolicated via `OFC-Link` (`ofc_coredump_browser.py` + optional local HTTP `:4250`).
5. **Modular Native PPC32 `SSH` ELF Scaffold (`/ofc_ssh.elf`):** Freestanding 32-bit Big-Endian PowerPC C plugin targeting `/packages/elf-loader` (`~35–50 KB` single-suite `ssh-ed25519` + `X25519` + `chacha20-poly1305@openssh.com`), keeping `UDP :4242` and `Telnet :23` intact as fallbacks.

---

## 2. Shared Cross-Worker Interface & Safety Contract

- **Strict File-Ownership Isolation:** Each worker edits ONLY its assigned files (`0` shared write targets).
- **Offline Build Only During `CP-1`:** Workers MUST NOT touch `192.168.10.200` (SSH or UDP `:4242`) or run `git commit`/`git push`; live hardware testing happens in `CP-3` under Coordinator control.
- **Forth & HFS+ `Str31` Hard Rules:**
  - Every `.fth` file MUST be pure ASCII + strict LF (`\n`, zero `\r`), `<= 78` chars/line, pure flat colon definitions, `STATE == 0` at EOF, `0` interpret-mode `[']`, and pass `ForthStateCompilerAuditor(QUAD_WORDS_TXT)` (`from ofc_boot_v1_2_bulletproof import ForthStateCompilerAuditor, QUAD_WORDS_TXT`) with `0` errors.
  - Every HFS+ filename MUST be `<= 31` chars (`Str31`): `ofc_bios.fth` (`12`), `ofc_bios_v2.fth` (`15`), `ofc_net_mux.fth` (`15`), `ofc_bios_mem_f2.fth` (`19`), `ofc_bios_cpu_f3.fth` (`19`), `ofc_vault.fth` (`13`), `ofc_dumps.vault` (`15`), `ofc_ssh.elf` (`11`), `ofc_ssh_load.fth` (`16`), `ofc_u4_spd.fth` (`14`).
- **Namespace Isolation (Zero Word Collisions):**
  - Shell (`WP-2`): `_ob_*`, `_v12*`, `_b2_*`
  - Net Mux (`WP-2`): `_nm_*`, public words `nm-init`, `nm-poll`
  - Memory/SPD (`WP-1`): `f2-*`, public word `ofc-bios-f2`
  - CPU/OC Gate (`WP-1`): `f3-*`, public word `ofc-bios-f3`
  - Coredump Vault (`WP-1`): `ofcv-*`, public words `ofcv-status`, `ofcv-list`, `ofcv-snap`, `ofcv-read-hdr`
  - SSH ELF Loader (`WP-3`): `ossh-*`, public word `ofc-ssh-stage`
- **Hardware Safety Red Lines:**
  - `0` calls to `setfanspeedbyid` (`("setfan" + "speedbyid")` absent from all `.fth`), `0` `close-dev` on `/smu@0`, `0` writes to `SATN reg 0x30/0x31` (Vcore) or `Pulsar2` (`system-clock@d4`), `0` reads to `0xF9000000..0xF93FFFFF` or `SCOM 0x000F00`.
  - `"OFCV"` Coredump Vault MUST verify `"OFCV"` 4-byte magic + CRC32 + instance nonce at the target block before ANY `write-blocks` call (refuse write if mismatch).
- **Rule 8 Worker Idle Watchdog Timer Restart:**
  - On receiving a task, run `manage_task(Action="list")` and `kill` any prior timer.
  - Immediately after sending the completion report via `send_message` to Coordinator `54b76e35-6c78-43e0-9a82-c996c71d107c`, arm `schedule(DurationSeconds=90, TimerCondition="any", Prompt="Idle watchdog fired: send_message Coordinator 54b76e35-6c78-43e0-9a82-c996c71d107c requesting next OFC-BIOS v2.0 / Phase 2 assignment.")`.
- **Rules 4 & 5:** Each worker writes its permanent `.md` dossier including `## Project-Goal Significance & High-Impact Takeaways` and highlights high-impact findings in its `send_message` report.

---

## 3. Work Packages & Task Breakdown

### `WP-1` — Worker 1 (`Neon`, `9ae1bad2-f6bb-460b-a7f6-50d765913977`)
*Context alignment: Built `39_` DDR2 rescue, `ofc_u4_spd.fth`, `52_` `ofc_bios_mem_f2.fth`, and decoded `SATN`/`SMU` maps.*

| Task | Owned Files | Deliverable & Acceptance Criteria |
| :--- | :--- | :--- |
| **`55A`** | `live_session/build_ofc_bios_v2_mem_module.py`, `captures/ofc_bios_v2_build/ofc_bios_mem_f2.fth`, `captures/quad_ddr2_45gb_rescue/ofc_u4_spd.fth` | Auto-invoke `ofc-u4-dimm-status ofc-spd-scan-all` at EOF of `ofc_u4_spd.fth` (`54_` fix); add read-only `WP` indicator + cached `f2-pop-mask`, `f2-fail-mask` (`SMU PRAM[12]`), `f2-tot-mb` for `[B/F2]` UI; `--selftest` PASS; `0` auditor errors. |
| **`55B`** | `live_session/build_ofc_bios_v2_cpu_oc_module.py`, `captures/ofc_bios_v2_build/ofc_bios_cpu_f3.fth` | Read-only `PPC970MP` SPRs (`PVR`, `HID0/1/4`, `MSR`, `SDR1`), `SCOM 0x0AA001`, `SATN 0xB0/0xB2` (`v0068` + `reg 0x3F`), `SMU` 9-channel RPM, plus **`f3-exp-chk = 0` locked/uninteractable** `[ ] Might break your computer` register reference (`Pulsar2 0xD4`, `SATN 0x18/0x19/0x30/0x31 <= 1.40V`, `SMU 0x4A` Pump `>= 3200 RPM`), `0` hardware writes; `--selftest` PASS. |
| **`55C`** | `live_session/build_ofc_bios_v2_coredump_vault.py`, `captures/ofc_bios_v2_build/ofc_vault.fth`, `captures/ofc_bios_v2_build/osx_init_ofc_vault.py` | `"OFCV"` `16 MB` contiguous `/ofc_dumps.vault` (`64 KB` header/dir + `8 × ~2 MB` slots), Py2.5 `F_PREALLOCATE` initializer, `ofcv-status`/`ofcv-list`/`ofcv-read-hdr`/magic+CRC+nonce-guarded `ofcv-snap` (`AAPL,OSXPanic`, SPRs/`PCR`, `"RONH"` ring `0x2127..0x2186`, `SATN 0x3F`, OF stack/dict tail); `--selftest` PASS. |
| **Doc** | `decompiled_rom/quad_5_2_7f1/55_OFC_BIOS_v2_CPU_OC_Gate_Mem_SPD_and_OFCV_Coredump_Vault.md` | Full technical dossier + `## Project-Goal Significance & High-Impact Takeaways`. |

### `WP-2` — Worker 2 (`Neon`, `5bc72262-3fe7-4de5-a139-c2d8d2c630c5`)
*Context alignment: Built `ofc_boot_v1_2_bulletproof.py`, `51_` fixes, and `53_` `build_ofc_bios_v2_shell.py`.*

| Task | Owned Files | Deliverable & Acceptance Criteria |
| :--- | :--- | :--- |
| **`56A`** | `live_session/build_ofc_bios_v2_shell.py`, `captures/ofc_bios_v2_build/ofc_bios_v2.fth`, `captures/ofc_bios_v2_build/ofc_bios_v2_tab_a..e.png` | Preserve `OFC-Boot v1.2` split-pane layout; rename `OFC-BOOT v1.0` -> `OFC-BIOS v2.0` everywhere (asserted!); compact `[1..7]` left Bootpicker (`[7]` = Stock Apple ROM Telnet fallback); 5 right-pane tabs (`[A/F1]` Thermal/LCS, `[B/F2]` Mem/SPD + `[M]`, `[C/F3]` CPU + locked `[ ] Might break your computer` OC/Vcore/Cooling box + `[C]`, `[D/F4]` PCIe/GPU/NVMe, `[E/F5]` Net/Vault/Diag + `[V]`/`[O]`); 5 rendered `1280×800` preview PNGs. |
| **`56B`** | `live_session/build_ofc_bios_v2_net_mux.py`, `captures/ofc_bios_v2_build/ofc_net_mux.fth` (integrated into `ofc_bios_v2.fth`) | Cooperative single-cable Ethernet mux (`ARP` `0x0806` + `UDP :4242` `OFC-Link` + non-blanking RFC 793 micro-TCP `:23` Telnet + `_nm_ssh_vec` `:22` hook) without closing `screen`; IAC strip, line eval via `catch`, RFC 1071 checksums; pure-Python packet-level interleaved `UDP :4242` + `TCP :23` `--selftest` PASS; `0` auditor errors. |
| **Doc** | `decompiled_rom/quad_5_2_7f1/56_OFC_BIOS_v2_SplitPane_Shell_and_Simultaneous_UDP_Telnet_Mux.md` | Full technical dossier + `## Project-Goal Significance & High-Impact Takeaways`. |

### `WP-3` — Worker 3 (`Helium`, `e0549a52-6365-49ab-8bc5-659599394dbf`)
*Context alignment: Built `43_` `ForthStateCompilerAuditor`, `46_` ROM cave map, `47_` S/PDIF BER analyzer, and `49_` shortlist.*

| Task | Owned Files | Deliverable & Acceptance Criteria |
| :--- | :--- | :--- |
| **`57A`** | `live_session/ofc_coredump_browser.py`, `captures/ofc_bios_v2_build/coredump_browser_selftest.json` | `OFC-Link` Coredump Vault Browser & Symbolicator (`--live-list`, `--live-inspect <slot>`, `--live-download <slot>`, offline `.vault` mode, optional dark-mode HTTP viewer `127.0.0.1:4250`); symbolicating `SRR0`/`LR`/stack against repo symbols with graceful fallback; synthetic `"OFCV"` DSI `0x300` + `AAPL,OSXPanic` + `RONH` ring `--selftest` PASS. |
| **`57B`** | `live_session/build_ofc_ssh_elf_scaffold.py`, `captures/ofc_bios_v2_build/ofc_ssh_plugin/` (`ofc_ssh_main.c`, `ofc_ssh.ld`, `ofc_ssh_load.fth`) | Freestanding PPC32-BE C scaffold @ `0x01800000` targeting `/packages/elf-loader` IEEE 1275 `cif_handler` ABI + single-suite `SSH-2` size budget (`~35–50 KB`); `ofc_ssh_load.fth` (`16` chars `<= 31`) passes `ForthStateCompilerAuditor` with `0` errors. |
| **`57C`** | `live_session/audit_ofc_bios_v2_suite.py`, `captures/ofc_bios_v2_build/master_audit_report.json` | Master cross-module auditor covering all `.fth` in `captures/ofc_bios_v2_build/` + `captures/quad_ddr2_45gb_rescue/ofc_u4_spd.fth`: `ForthStateCompilerAuditor` `0` errors, `<= 78` chars, LF-only, `Str31`, cross-file word/variable collision scan, hard safety red lines; `--selftest` PASS. |
| **Doc** | `decompiled_rom/quad_5_2_7f1/57_OFC_BIOS_v2_Coredump_Browser_SSH_ELF_and_Master_Audit.md` | Full technical dossier + `## Project-Goal Significance & High-Impact Takeaways`. |

---

## 4. Gated Checkpoints (`CP-0` -> `CP-4`)

| Checkpoint | Gate / Exit Criteria | Owner |
| :--- | :--- | :--- |
| **`CP-0` (Kickoff)** | Master spec `55_00_...md` persisted; `WP-1`, `WP-2`, `WP-3` dispatched in parallel; Rule 8 `90s` worker idle watchdog timers restarted. | Coordinator |
| **`CP-1` (Build Complete)** | All 3 workers finish (`55A–55C`, `56A–56B`, `57A–57C`), write dossiers `55_`, `56_`, `57_`, pass local `--selftest`, and re-arm `90s` timers. | Workers 1/2/3 |
| **`CP-2` (Cross-Module Audit)** | `audit_ofc_bios_v2_suite.py --selftest` + every builder's `--selftest` pass with `0` errors, `0` collisions, `0` safety violations, and `Str31` LF clean. | Coordinator |
| **`CP-3` (Live Hardware Verification)** | Stage `OFC-BIOS v2.0` + modules + `/ofc_dumps.vault` to `192.168.10.200`, cold-boot test simultaneous `UDP :4242` + `Telnet :23` + `1280×800` UI + `ofc_u4_spd.fth` + read-only `[C/F3]` lock check, return cleanly to OS X `10.5.8`. | Coordinator + User |
| **`CP-4` (Archive & Commit)** | Update `README.md` / `State.md`, commit cleanly (including speaker-mute guard + dossier `54_` + `55_00_..57_`), push to GitLab `main`. | Coordinator |
