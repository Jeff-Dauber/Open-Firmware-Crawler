# 181 — `OFC-BIOS v2.1.5` Regression Post-Mortem, Thermal-Safe Warm Reboot, `6.0 GB` Golden `U4` Capture & Multi-Target Phase 0

**Date:** `2026-12-24`  
**Target Hardware:** Power Mac G5 Quad (`PowerMac11,2`, `Q63`, MLB `820-1628-A`, BootROM `5.2.7f1`, `10.8.5-OFC1` `12F45-OFC1`, `6,144 MB` DDR2)  
**Cross-References:** [178_OFC_Multi_Target_Architecture_and_Roadmap.md](178_OFC_Multi_Target_Architecture_and_Roadmap.md) | [180_OFC_Troubleshooting_Playbook_and_OFCLink_vs_BIOS_Architecture.md](180_OFC_Troubleshooting_Playbook_and_OFCLink_vs_BIOS_Architecture.md) | [08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md](quad_5_2_7f1/08_Quad_OF_Hang_RootCause_and_42Byte_PowerTune_Fix.md) | [13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md](quad_5_2_7f1/13_Quad_Dumpster_POST_Diff_and_OF_ROMTool_Repacker.md)

---

## 1. Executive Summary

During live `6.000 GB` bring-up and automated regression testing on `PowerMac11,2`, we:
1. **Isolated the exact `OFC-BIOS` regression chain** across `234a26e` → `bak_pre_mouse` → `4374cef` (live `v2.1.3`) → `3694acc` (repo `v2.1.4`), plus confirmed live `nvramrc` did *not* lose the `42 B` `1.25 GHz` SCOM cure (`hex 0 0 aa001 scom! 80035469 0 aa001 scom!`).
2. **Built, statically audited, and staged `OFC-BIOS v2.1.5`** ([ofc_bios_v2.fth](../ofc-bios/ofc_bios_v2.fth), `44,622 B`, `SHA-256: 575e8c6c76fde799...`) from a single canonical generator ([build_ofc_bios_v2_shell.py](../ofc-bios/build_ofc_bios_v2_shell.py)), restoring all `v2.1.3` features with zero drift, fixing stack/redraw bugs, making USB mouse opt-in (`[P]`), and restoring `_w` `5× 190 ms` cold-SATA retry in `STAGE0_NVRAMRC_LINES` (`450 B`).
3. **Verified Reboot #1 live on `PowerMac11,2`:** `OFC-BIOS v2.1.5` came up on `UDP :4242` at `+48.8s` with **`HERE=0xFFA4F350`, `depth=0`** (`raw=0x00000000` — curing `v2.1.3`'s `depth=-4 → -161`), and auto-booted straight back into **`10.8.5-OFC1` (`6,442,450,944 B` = `6.000 GB`)**.
4. **Reproduced Reboot #2 hang (awaiting cold power-cycle):** issuing `shutdown -r now` at `uptime=24s` — immediately after `ofc_thermal_guard.py` logged **`STARTUP restore 2.50GHz DPS (temp=None)` → `CPU PANIC 90.92C` in 15s** — left the Quad off the network (no ping, ARP, UDP `:4242`, or SSH `:22`). We fixed that startup bug in `ofc_thermal_guard.py` (both copies!) and built `tools/ofc_safe_reboot.py` to gate warm reboots on `CPU A <= 62.0 °C`.
5. **Captured the golden `6.0 GB` `dimm-info` (`1,024 B`)**, completed the `512 MB` / `4.5 GB` / `6.0 GB` `U4` (`CPC945`) register comparison, implemented **Multi-Target Phase 0** (`config/targets.example.json` + `live_session/ofc_targets.py`), added an **Apple-OUI / `AAPLBSDPC` filter** to `ofc_headless_netboot.py`, and built a **real static Forth stack-arity & `catch`-drop auditor** (`live_session/audit_forth_stack_balance.py`).

---

## 2. `OFC-BIOS` Regression Timeline & Fixes (`v2.1.3` → `v2.1.4` → `v2.1.5`)

| Version / Commit | Bytes | Live on Quad? | Key Delta & Verified Defects |
| :--- | :---: | :---: | :--- |
| `234a26e` (`bak_pre108default`) | `42,511` | Backup | Clean `v2.1.3`: `_ob_net_poll 80`, 6-arg `_b2_3d_card`, `[1] 10.5.8` default, no mouse, no `oc_f5`. |
| `bak_pre_mouse` (`Dec 23 02:43`) | `42,671` | Backup | Changed `_ob_net_poll 80→10`, switched default to `[2] 10.8.5-OFC1`, added `_b2_lr`, **introduced 7-arg `_b2_3d_card` (`+1` stack leak: `e4 ed x y 14e 12e ea _card`)**. |
| `4374cef` (`Dec 23 05:20`) | `44,315` | Was live (`de3a3d50...`), now `*.bak_v213` | Direct-patched `ofc_bios_mouse.fth` (`_b2_ms_init` / `_b2_ms_tick`) + `ofc_bios_oc_f5.fth` without backporting to `build_ofc_bios_v2_shell.py`. Hit **`depth=-4 → -161`** live and froze `<Space>`. Also had `_om_save_px` (`ofc_bios_mouse.fth:60`) dropping 7 of 8 items on `catch`. |
| `3694acc` (`Dec 24 09:11`) | `42,760` | Repo only (never staged) | Added `_b2_isq` `PowerMac11,2` fan guard + PVR-guarded `STAGE0_NVRAMRC_LINES`, **but** generator drift wiped out `oc_f5`, `mouse`, `_b2_lr`, `[2] 10.8.5-OFC1` default, nested Tab `[F2]` `_ob_sel` redraw inside `_ob_tab _ob_l2 <>`, and **dropped `_obopen`'s `5× 190 ms` cold-SATA retry loop**. |
| `v2.1.5` (staged on Quad) | `44,622` | Staged (6/6 SHA-256 OK, Reboot #1 PASS) | Single canonical generator: keeps `_b2_isq` guard + PVR-guarded `STAGE0_NVRAMRC_LINES` (with `_w` `5× 190 ms` retry restored, `450 B`), fixes `_b2_3d_card` (6 args), fixes `_om_save_px` (8 drops), fixes Tab `[F2]` `_ob_sel` redraw nesting, moves `_b2_3d_tick _b2_ms_tick` inside the loop, restores `oc_f5` lazy-load (`[F5]`, `oc5-unlocked=0`), `_b2_lr`, `_ob_net_poll 80`, `[2] 10.8.5-OFC1` (`hd:N,\\:tbxi`, no double-`$boot`), and makes `ofc_bios_mouse.fth` opt-in via `[P]` hotkey. |
| **`v2.1.6` (repo, NOT staged yet)** | **`47,243`** | **Offline only** | Adds dynamic `_b2_tstr` / `_b2_go_tel` IPv4 formatter (zero hardcoded `192.168.10.200`), `[F2]` boot-args toggle (`[A]`: Verbose / Normal / `-s` / Safe `-v -x fn=1`) & timeout toggle (`[T]`: `12s`/`30s`/`OFF`), cooperative `UDP :4243` (`0x1093`) `OFC1` `op=0x8600` ring-buffer log emitter (`_b2_lb`, `_b2_ltx`, `_b2_log`), plus byte-exact generator-drift guard in `audit_ofc_bios_v2_suite.py`. **Bugs caught & fixed during v2.1.6 audit:** (1) moved `" GO_108" _b2_log` *before* `_b2_teardown` (previously silenced because `enet:` & `_b2_lb` were closed/freed first); (2) replaced hardcoded `c` in `ob-main` countdown with `_b2_tmax` and added `_b2_tmax 0>` guard so `30s` and `OFF` actually work; (3) replaced userland env var `REROUTE_GL_NO_DCBZ=1` in XNU `boot-args` option 3 with real Safe Mode `-v -x fn=1`. *(Note: `_ob_draw_ftr` progress bar still uses `c` as denominator, safely clamped by `_hbar`; `_b2_tb` 64 B is only allocated on `[7] Telnet` right before `io` exits OF.)* `SHA-256: 2dc3cd4e974b074ad662f65a07407e0c832d4ad3e31a7aa95ce412701ce9c30c`. |

### Static Stack-Balance Auditor (`audit_forth_stack_balance.py`)
Existing `audit_ofc_bios_v2_suite.py` checks `STATE`/CF balance, unknown words, `Str31`, line lengths, and hardware safety red lines, **not** runtime stack arity. Upgraded [audit_forth_stack_balance.py](../ofc-bios/audit_forth_stack_balance.py) adds operand-consuming tracking (`to`/`[']`/`'`/`is`), branch-merging (`if`/`else`/`then`/`case`/`of`/`endof`/`endcase`), fixed-arity UI underflow checks, and `;` net stack-leak checks across void UI words. It catches both real bugs in `4374cef` plus synthetic `+1`/underflow faults, and passes `12/12` `v2.1.6` modules:
- `4374cef:ofc_bios_v2.fth:596 (_b2_3d_card): _card called with depth=7, expected 6`
- `4374cef:ofc_bios_mouse.fth:60 (_om_save_px): STR:"read-rectangle" ['] $call-method catch if drops 7, expected 8`
- `Current OFC-BIOS v2.1.6 suite: 12/12 modules checked, 0 static stack-balance errors!`

---

## 3. Why Reboot #2 Likely Hung — Thermal Guard Bug & Safe Warm-Reboot Gate

Live evidence from the Quad immediately before Reboot #2 (`2026-12-24`):
- `dmesg`: `AppleSMU -- shutdown cause = 3` (prior forced power-off).
- `/var/log/ofc_thermal_guard.log`:
  ```text
  2026-12-24T14:02:36 STARTUP restore 2.50GHz DPS (temp=None)
  2026-12-24T14:02:51 CPU PANIC 90.92C >= 86.0C -> immediate 1.25GHz (rc=0, hold>=20s)
  2026-12-24T14:03:53 CPU cooled 63.92C <= 64.0C (held=61.9s) -> 2.50GHz DPS (rc=0)
  2026-12-24T14:04:07 CPU PANIC 87.80C >= 86.0C -> immediate 1.25GHz (rc=0, hold>=20s)
  ```
- **Exact bug found in `ofc_thermal_guard.py` (L294):**
  ```python
  if (not any(os.path.exists(lp) for lp in LOCK_FILES)) and (t0 is None or t0 < HIGH_C):
      set_speed(iokit, fb, VAL_NORMAL)
  ```
  When `read_max_cpu_c()` returned `None` during early boot (before `IOI2CSMUSat` published diode sensors), it **blindly restored `2.50 GHz`**, spiking `CPU A` to `90.92 °C` in 15 seconds. Calling `shutdown -r now` at `uptime=24s` sends a hot `CPU A` directly into BootROM `5.2.7f1`'s pre-`nvramrc` `2.50 GHz` POST (`+6.5 °C/s` = `~1.5 s` margin to `SATN` `99.0 °C` Vcore kill / `CHECKSTOP*` red LED).
- **Fixes implemented offline (deploy `ofc_thermal_guard.py` to `/usr/local/ofc/` on next boot!):**
  1. [ofc_thermal_guard.py](../osx-10.8.5-ofc/ofc_thermal_guard.py) (synced byte-for-byte to [community_payload/ofc_thermal_guard.py](../osx-10.8.5-ofc/ofc_thermal_guard.py), `SHA-256: DD90AE27...`): now **fails safe** to `VAL_REDUCED` (`1.25 GHz`, `reduced=True`) at startup unless a valid sensor sample confirms `t0 is not None and t0 < LOW_C` (`64.0 °C`).
  2. [ofc_safe_reboot.py](../mission-control/ofc_safe_reboot.py): checks `hw.model`, engages `pmset -a reduce 1`, waits for 2 consecutive `CPU A/B` diode reads `<= 62.0 °C` (fail-closed on timeout or missing sensors), scrubs `load-size` / `aapl,debug-mb`, and only reboots with `--execute`. (`5/5` `--selftest` PASS.)

*(Honest caveat: Reboot #2's hang is **unconfirmed** until we inspect the chassis LED/screen in person — it fits a `CHECKSTOP*` latch, not proven without visual check.)*

---

## 4. Golden `6.000 GB` `U4` (`CPC945`) & `dimm-info` Archive Comparison

Artifacts saved in `captures/quad_ddr2_6gb_golden/`:
- `u4_ddr2_f8002000_4kb_6gb_live.bin` (`4,096 B`)
- `dimm_info_6gb_1024b.bin` (`1,024 B`, `hw.memsize: 6442450944`, `hw.physmem: 2147483648`)

### `U4` (`CPC945`) Register Progression (`LE32` `rl@` vs `BE32` `lwz`)
*Note: `ofc_u4_spd.fth` reads `0xF8002200..2230` via byte-swapped `rl@` (`LE32`), whereas `13_` documents `0xF8002280`/`22A0`/`22C0` in raw `BE32` (`lwz`). Both match our raw `4 KB` dumps byte-for-byte.*

| `U4` Offset | `512 MB` (`2×256MB 1R`) | `4.5 GB` (`2×256MB + 4×1GB`) | `6.0 GB` Golden (`4×1GB + 4×512MB`) | Observed Pattern |
| :--- | :---: | :---: | :---: | :--- |
| `0xF8002040` (`LE32`) | `0x30E1C222` | *(n/a)* | `0x20E1C022` | Timing/mode delta (`xor=0x10000200`) |
| `0xF8002200` Pair 0 (`LE32`) | `0x03100808` | `0x83110808` | `0x01500810` | `0x015x...` = `2 GB 2R`; `0xx3xx...` = `1R` |
| `0xF8002210` Pair 1 (`LE32`) | `0x00000000` | `0x01510808` | `0x01500810` | `2 GB 2R` (`EDGE` pair) |
| `0xF8002220` Pair 2 (`LE32`) | `0x00000000` | `0x01500808` | `0x83510808` | `1 GB 1R` (`Micron 53EB9` pair) |
| `0xF8002230` Pair 3 (`LE32`) | `0x00000000` | `0x00000000` | `0x83510808` | `1 GB 1R` (`Micron 53EB9` pair) |
| `0xF8002280` (`BE32`) | `0x50000000` | — | `0x50000000` | Unchanged (matches `13_`) |
| `0xF8002290` (`BE32` / `LE32`) | `0x00000000` | — | `0xA5000000` / `0x000000A5` | 4-pair active mask (`1010_0101b`!) |
| `0xF80022A0` / `22C0` (`BE32`) | `0x20082080` / `0x30413CC8` | — | unchanged | Matches `13_` |
| `0xF80028F0..28FC` (`LE32`) | `0x2F5F / 2F60 / 2F5F / 2F60` | — | `0x3060 / 3061 / 3061 / 3061` | Per-rank DQS / gate-delay taps (`+1` shift @ 4 pairs) |

### `dimm-info` Notes
- `DIMM0..3` (`J6700..J7000`): 4× `1 GB` `EDGE` (`mfg=7f7fb5...`, `ck=0x84 OK`, serials `82006296 / 81006666 / 83005269 / 82006280`). `DIMM0` differs from archived `spd_slot_a4_1gb_edge.bin` only in 8 serial/date bytes (`95,97,98,103..107`).
- `DIMM4..7` (`J7100..J7400`): 4× `512 MB` `Micron 8HTF6464AY-53EB9` (`mfg=2c...`, `ck=0xf6 OK`) — **0 diffs across all 4 slots (`DIMM4 == DIMM5 == DIMM6 == DIMM7`)** in Apple's `dimm-info` (identical lot/SPD or cached copy).

---

## 5. Multi-Target Phase 0 & NetBoot LAN Hygiene

Per [178_OFC_Multi_Target_Architecture_and_Roadmap.md](178_OFC_Multi_Target_Architecture_and_Roadmap.md) (after `PowerMac12,1` held `192.168.10.200` and `netboot_daemon.log` showed `DHCPOFFER`s sent to 3 unrelated LAN MACs `e8:9f:80:71:1e:f6`, `d8:ec:5e:13:ee:1f`, `84:3e:1d:9e:40:6b`):
- **[config/targets.example.json](../sdk/targets.example.json):** public schema for `quad-g5` (`PowerMac11,2`), `imac-g5-isight` (`PowerMac12,1`), and `imac-g4-20` (`PowerMac6,3`) with capability flags (`controller`, `satn`, `lcs`, `spdif_optical`, `max_air_fan_ids`, `pump_ids`) and zero personal MACs/serials.
- **[live_session/ofc_targets.py](../mission-control/ofc_targets.py):** zero-dependency registry loader, validator, MAC normalizer, Apple OUI matcher, `require_capability()`, `assert_live_model()`, and ambiguous-target refusal for mutating ops (`8/8` `--selftest` PASS).
- **[live_session/ofc_headless_netboot.py](../mission-control/ofc_headless_netboot.py):** added default Apple-OUI / `AAPLBSDPC` / `--client-mac` filtering (`--allow-non-apple` opt-in) so unrelated LAN/Wi-Fi devices never receive `DHCPOFFER`s. Verified with new rogue-MAC test (`e8:9f:80:71:1e:f6 udhcp ignored`).

---

## 6. Offline Verification Record (All Green)

| Tool / Test | Result |
| :--- | :--- |
| `live_session/build_ofc_bios_v2_shell.py --selftest` | **PASS** (`v2.1.6`: `851` lines, `8,930` tokens, `47,243 B < 52,000 B`, `max_line=78`, `0` errors, `0` collisions, 7/7 PNGs) |
| `live_session/audit_ofc_bios_v2_suite.py --selftest` | **PASS** (`PASS=13 FAIL=0 PENDING=0 collisions=0 traps_ok=True`, incl. byte-exact generator-drift guard) |
| `live_session/audit_forth_stack_balance.py --selftest` | **PASS** (caught both `4374cef` bugs; `12/12` `v2.1.6` modules `0` errors) |
| `tools/test_ofc_bios_v216_features.py` | **PASS** (`4/4`: `OFC1 op=0x8600` `UDP :4243` RFC 1071 checksums, `_b2_tstr` boundaries, `v2.1.6` invariants, synthetic stack traps) |
| `tools/test_ofc_thermal_guard.py` | **PASS** (`8/8`, run prior to v2.1.6 edit; file unchanged) |
| `live_session/test_bios_v2_1_multi_mac_dt_sim.py` | **PASS** (`8/8` Mac profiles exact) |
| `live_session/stage_and_verify_ofc_bios_v2.py --selftest` | **PASS** (`12/12` Forth modules, Py2.5 `True`, `dry_stage_only=True`) |
| `live_session/ofc_boot_stage1.py --selftest` | **PASS** (`450 B < 512 B`, `5/5` stack-neutrality paths, `0` errors) |
| `live_session/ofc_boot_v1_2_bulletproof.py --selftest` | **PASS** (`v1.2`, `nvme_disk`, `ofc_xnu_bridge`, `ml_10_8_5_hook`) |
| `live_session/ofc_headless_netboot.py --selftest` | **PASS** (incl. non-Apple OUI filter `e8:9f:80:71:1e:f6` ignored) |
| `live_session/live_of_window.py --selftest` | **PASS** (100% assertions green; no edits needed) |
| `live_session/ofc_targets.py --selftest` | **PASS** (`8/8` checks) |
| `tools/ofc_safe_reboot.py --selftest` | **PASS** (`5/5` checks) |
| `captures/ml_ppc_ofc1_build/ofc_thermal_guard.py` | `py_compile` **PASS**; `community_payload/` synced (`SHA-256: DD90AE27...`) |

---

## 7. Next Steps When Back at the Quad
1. Check chassis LED / screen; cold power-cycle once (~10s off to clear any latched `CHECKSTOP*`).
2. Deploy updated [ofc_thermal_guard.py](../osx-10.8.5-ofc/ofc_thermal_guard.py) to `/usr/local/ofc/ofc_thermal_guard.py` on `10.8.5-OFC1` (so early boot holds `1.25 GHz` until a valid `< 64 °C` sensor sample arrives).
3. Use [ofc_safe_reboot.py](../mission-control/ofc_safe_reboot.py) (`--execute`) for warm reboots, catch `OFC-BIOS v2.1.5` on `UDP :4242`, run the remaining live stack probes (`_b2_fkeys`, `_b2_gkm`, `mouse open-dev`/`read`, opt-in `[P]` `_b2_ms_init`, `[F5]` lazy-load `oc5-unlocked=0`), and confirm `2/2` clean consecutive restarts.
4. *(Optional)* Populate gitignored `config/targets.local.json` with real Quad & iMac G5 MACs/serials to kick off Multi-Target Phase 1, and review working-tree diff before committing.
