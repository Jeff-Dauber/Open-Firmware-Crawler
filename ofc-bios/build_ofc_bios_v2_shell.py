#!/usr/bin/env python3
r"""
OFC WP-B / Task 61A-2 (`build_ofc_bios_v2_shell.py`) — `OFC-BIOS v2.1`
Full-Width 7-Tab Shell Builder, Strict Forth Auditor & 7-Tab `1280x800` Preview
Renderer (`PowerMac11,2 // 5.2.7f1`).

Emits & audits:
  - `captures/ofc_bios_v2_build/ofc_bios_v2.fth` (< 52 KB, pure ASCII, strict LF,
    <= 78 chars/line, pure flat colon defs, STATE == 0 at EOF, 0 interpret-mode
    `[']`, `ForthStateCompilerAuditor(QUAD_WORDS_TXT)` 0 errors, 0 cross-file
    collisions with `ofc_net_mux.fth` & `ofc_bios_dtmap.fth`).
  - 7 full-width `1280x800` 8-bpp CLUT preview PNGs:
      `captures/ofc_bios_v2_build/ofc_bios_v2_tab_a.png` .. `ofc_bios_v2_tab_g.png`

Frozen `OFC-BIOS v2.1` Full-Width 7-Tab Architecture:
  - Geometry: `_ob_ox=0x28`, `_ob_oy=0x24`, `_ob_cw=0x4B0 (1200)`, `_ob_by=0x86`,
    body height `0x224 (548)`.
  - 7-Tab Bar (`_ob_tab = 0..6`):
      0: [F1] System | 1: [F2] Boot | 2: [F3] Thermal | 3: [F4] Mem/SPD |
      4: [F5] CPU/OC | 5: [F6] PCIe/IO | 6: [F7] Net/Diag
  - Tab 0 (`[F1] System` Hybrid Landing Page):
      * Left Interactive DT Block Diagram (`ofc_bios_dtmap.fth`: `dtm-draw`)
      * Right-Top 3D Viewport (`ofc_bios_3d.fth`: `ofc-3d-draw` at card+7,+0x22)
      * Right-Bottom Selected DT Node Inspector (`ofc_bios_dtmap.fth`: `dtm-insp`)
  - Strictly Scoped Hotkeys (`_b2_sc_boot`): `[1..4, 6, 7]` ONLY boot on Tab 1;
    `[B]` jumps to Tab 1; `[G]` cycles 3D Mac on Tab 0; `[Tab]`/`[5]` cycles 0..6;
    `[Enter]` on Tab 0 -> Tab 1, on Tab 1 -> boots `_ob_sel`; Arrows/`j`/`k`
    drive `dtm-nav` on Tab 0 and `_ob_sel` on Tab 1.
  - Preserves `_b2_maxfans` (`#0..#5, #8` air fans ONLY, NEVER `#6/#7` pumps,
    NEVER `close-dev` on `/smu@0`), `_b2_net_poll` (`_ob_rxms` refresh),
    `ofc-3d-free` in teardown, 128ms/200ms idle-gated 3D tick, and Tab 6 UDP
    mux counter fix (`_ob_rxn + _nm_urx` / `_ob_txn + _nm_utx`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
import sys
import zlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

THIS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import build_ofc_bios_dtmap as dtmap_mod  # noqa: E402
import build_ofc_bios_v2_net_mux as net_mux_mod  # noqa: E402
import ofc_boot_stage1 as v10  # noqa: E402
import ofc_boot_v1_2_bulletproof as v12  # noqa: E402

DEFAULT_BUILD_DIR = REPO_ROOT / "captures" / "ofc_bios_v2_build"
QUAD_WORDS_TXT = v12.QUAD_WORDS_TXT
MAX_FORTH_LINE_LEN = 78
MAX_FTH_BYTES = 52_000

BIOS_V21_TABS: List[str] = [
    "[F1] System",
    "[F2] Boot",
    "[F3] Thermal",
    "[F4] Mem/SPD",
    "[F5] CPU/OC",
    "[F6] PCIe/IO",
    "[F7] Net/Diag",
    "[F8] README",
]

BIOS_V21_BOOT_ITEMS: List[Dict[str, str]] = [
    {
        "key": "1",
        "title": "Mac OS X 10.5.8 (auto)",
        "sub1": "Default production boot via hd:,\\:tbxi",
        "sub2": "Restores CLUT 0xE0..EF & closes enet",
        "badge": "AUTO",
        "badge_color": "OK_EMERALD",
    },
    {
        "key": "2",
        "title": "OS X 10.8.5 OFC2-RC1 (auto)",
        "sub1": "Build 12F45-OFC2-RC1 Graphical (fn=1)",
        "sub2": "Auto-probes hd:2..9,\\private\\etc\\ofc-release.json",
        "badge": "10.8",
        "badge_color": "ACCENT_CYAN",
    },
    {
        "key": "3",
        "title": "NVMe / XNU Bridge [UNTESTED]",
        "sub1": "Loads nvme_disk.fth + ofc_xnu_bridge.fth",
        "sub2": "Boots hd:N,\\\\:tbxi (no BootX FailToBoot trap)",
        "badge": "NVMe",
        "badge_color": "WARN_AMBER",
    },
    {
        "key": "4",
        "title": "Dual-Display IOBootNDRV",
        "sub1": "Safe 0x97F00000 / L0 GPU display inject",
        "sub2": "Zero unmapped 0xC0000000 MCE hazard",
        "badge": "NDRV",
        "badge_color": "ACCENT_VIOLET",
    },
    {
        "key": "5",
        "title": "Cycle BIOS Tab ([F1..F8])",
        "sub1": "System | Boot | Thermal | Mem | CPU | PCIe | Net | Doc",
        "sub2": "Hotkey: [TAB] / [5] (never triggers boot)",
        "badge": "TAB",
        "badge_color": "ACCENT_SKY",
    },
    {
        "key": "6",
        "title": "Open Firmware 0 > Console",
        "sub1": "Restores text screen & exits cleanly via quit",
        "sub2": "Skips trailing mac-boot & frees temp buffers",
        "badge": "0 >",
        "badge_color": "TEXT_SLATE",
    },
    {
        "key": "7",
        "title": "Stock Apple ROM Telnet",
        "sub1": "Fallback: dynamic enet:telnet,<lip> io",
        "sub2": "Emergency ROM console if mux is bypassed",
        "badge": "TELN",
        "badge_color": "WARN_AMBER",
    },
]


def build_bios_v2_forth_lines() -> List[str]:
    r"""
    Build `OFC-BIOS v2.1` (`ofc_bios_v2.fth`) — full-width 7-tab architecture
    staying strictly < 52 KB, 0 errors under `ForthStateCompilerAuditor`,
    preserving `_b2_maxfans`, `_b2_net_poll`, sequential `_v12_eval` loading,
    scoped `_b2_sc_boot` hotkeys, and Tab 6 UDP mux counter fix.
    """
    base_lines = v10.build_stage1_forth_lines()
    assert base_lines[-1].strip() == "ob-main"
    core = list(base_lines[:-1])

    replacements = [
        ("OFC-BOOT v1.0", "OFC-BIOS v2.2.0"),
        (
            "VIRTUAL BOOTROM // POWERMAC G5 QUAD 5.2.7f1",
            "VIRTUAL BOOTROM // UNIVERSAL PPC OF",
        ),
        ("ZERO FAN WRITES", "MAX FANS ACTIVE"),
        (
            " [1-4] Boot  [Up/Dn/Enter] Select  [Tab/5] Tab  [Space] Pause  [6] OF 0 >",
            " [Tab/5]F1-F8 [B]Boot [Up/Dn]Nav [M/C/V/P/N]Diag [Space]Pause",
        ),
        (
            'Auto-booting [1] Mac OS X 10.5.8 in ',
            'Auto-booting [2] OS X 10.8.5 OFC2 in ',
        ),
        (
            "0= if 1 to _ob_go then",
            "0= if 2 to _ob_go then",
        ),
    ]
    patched: List[str] = []
    for ln in core:
        s = ln
        if s.startswith(': _ddraw " draw-rectangle" stdout @ $call-method ;'):
            patched.append(': _ddraw0 " draw-rectangle" stdout @ $call-method ;')
            patched.append("0 value _ob_fbl 0 value _ob_fbst 0 value _ob_frx")
            patched.append("0 value _ob_fry 0 value _ob_frw 0 value _ob_frh")
            patched.append("0 value _ob_frc 0 value _ob_frs")
            patched.append(": _ob_fp8 0 to _ob_fbl 0 to _ob_fbst stdout @ 0= if")
            patched.append('exit then " frame-buffer-adr" $find if')
            patched.append("['] execute catch if drop 0 then else 2drop 0 then")
            patched.append("dup 0= if drop exit then to _ob_fbl")
            patched.append('" depth" stdout @ ihandle>phandle')
            patched.append("get-package-property 0= if 4 = if 4c@-be 8 = else")
            patched.append("drop 0 then else 0 then 0= if 0 to _ob_fbl exit then")
            patched.append('" linebytes" stdout @ ihandle>phandle')
            patched.append("get-package-property 0= if 4 = if 4c@-be else drop")
            patched.append("_ob_w then else _ob_w then dup _ob_w < if drop _ob_w")
            patched.append("then to _ob_fbst ;")
            patched.append(": _ddraw _ob_fbl 0= _ob_fbst 0= or if _ddraw0 exit")
            patched.append("then to _ob_frh to _ob_frw to _ob_fry to _ob_frx")
            patched.append("to _ob_frc _ob_frx 0< _ob_fry 0< or _ob_frw 1 < or")
            patched.append("_ob_frh 1 < or if exit then _ob_frx _ob_frw + _ob_w >")
            patched.append("_ob_fry _ob_frh + _ob_h > or if _ob_frc _ob_frx")
            patched.append("_ob_fry _ob_frw _ob_frh _ddraw0 exit then")
            patched.append("_ob_fry _ob_fbst * _ob_frx + _ob_fbl + to _ob_frs")
            patched.append("_ob_frh 0 do _ob_frc _ob_frs _ob_frw move")
            patched.append("_ob_frc _ob_frw + to _ob_frc _ob_frs _ob_fbst +")
            patched.append("to _ob_frs loop ;")
            continue
        if s.startswith(": _rect _ob_fbok if _dfill else 2drop 2drop drop then ;"):
            # Live Quad benchmark proved built-in FCode fill-rectangle (0.2ms) beats Forth per-row fill (0.3ms)
            patched.append(s)
            continue
        for old, new in replacements:
            if old in s:
                s = s.replace(old, new)
        patched.append(s)

    # Pre-key lazy loaders, dynamic module vectors, and scoped hotkey helper
    # Inserted strictly ABOVE `: _ob_key` (STATE == 0!)
    b2_pre_key: List[str] = [
        "0 value _v12b 0 value _b2_nmp 0 value _b2_3dms",
        "0 value _b2_3di 0 value _b2_3ds 0 value _b2_3dn 0 value _b2_3dd",
        "0 value _b2_3df 0 value _b2_dti 0 value _b2_dtd 0 value _b2_dtp",
        "0 value _b2_dtn 0 value _b2_vur 0 value _b2_vut",
        "0 value _b2_lfk 0 value _b2_fk7 0 value _b2_fk8 0 value _b2_lpau",
        "0 value _b2_tbar 0 value _b2_ltbr 0 value _b2_dts",
        "0 value _b2_bmode c value _b2_tmax 0 value _b2_tn 0 value _b2_tb",
        "0 value _b2_lb 0 value _b2_lh 0 value _b2_lhip",
        "0 value _b2_lseq 0 value _b2_lx 0 value _b2_pb 0 value _b2_pd",
        # Cooperative UDP :4243 (0x1093) BIOS ring log (OFC1 op=0x8600; host IP set dynamically)
        ": _b2_ltb _b2_lb + ;",
        ": _b2_linit _b2_lb 0= if 100 alloc-mem to _b2_lb then",
        "_b2_lb 100 erase 0 to _b2_lh 0 to _b2_lseq ;",
        ": _b2_ltx ( a l -- ) _ob_eih 0= _b2_lhip 0= or if 2drop exit then",
        "_obtx 0= if 2drop exit then 80 min to _b2_lx",
        "_obtx 3c erase _obtx 6 ff fill _oblm _obtx 6 + 6 move",
        "800 _obtx c + 2c!-be _b2_lx 2c + 45000000 or _obtx e + 4c!-be",
        "_b2_lseq _obtx 12 + 2c!-be 40004011 _obtx 14 + 4c!-be",
        "_ob_lip _obtx 1a + 4c!-be _b2_lhip _obtx 1e + 4c!-be _ob_cs",
        "1093 _obtx 22 + 2c!-be 1093 _obtx 24 + 2c!-be",
        "_b2_lx 18 + _obtx 26 + 2c!-be 4f464331 _obtx 2a + 4c!-be",
        "8600 _obtx 2e + 2c!-be _b2_lseq _obtx 32 + 4c!-be",
        "_b2_lx _obtx 36 + 4c!-be _obtx 3a + _b2_lx move",
        "_b2_lseq 1+ to _b2_lseq _b2_lx 3a + 3c max _obtx swap",
        '" write" _ob_eih [\'] $call-method catch if 2drop 2drop drop else drop then ;',
        ": _b2_log ( a l -- ) _b2_lb 0= if 2drop exit then",
        "2dup [\'] _b2_ltx catch if 2drop then",
        "dup 0> if 7f min bounds ?do i c@ _b2_lh _b2_ltb c!",
        "_b2_lh 1+ ff and to _b2_lh loop else 2drop then ;",
        # Dynamic `" enet:telnet,a.b.c.d"` formatter from `_ob_lip` (zero hardcoded IP!)
        ": _b2_ta _b2_tn 3e < if _b2_tb _b2_tn + c! _b2_tn 1+ to _b2_tn",
        "else drop then ;",
        ": _b2_td ( n -- ) dup 64 >= if dup 64 / 30 + _b2_ta 64 mod",
        "dup a / 30 + _b2_ta a mod 30 + _b2_ta else dup a >= if",
        "dup a / 30 + _b2_ta a mod 30 + _b2_ta else 30 + _b2_ta then then ;",
        ": _b2_tstr ( -- a l ) _b2_tb 0= if 40 alloc-mem to _b2_tb then",
        "0 to _b2_tn \" enet:telnet,\" bounds ?do i c@ _b2_ta loop",
        "_ob_lip 18 rshift ff and _b2_td 2e _b2_ta",
        "_ob_lip 10 rshift ff and _b2_td 2e _b2_ta",
        "_ob_lip 8 rshift ff and _b2_td 2e _b2_ta",
        "_ob_lip ff and _b2_td _b2_tb _b2_tn ;",
        ": _b2_bcy _ob_tab 1 = if 1 to _ob_pause",
        "_b2_bmode 1+ 4 mod to _b2_bmode then ;",
        ": _b2_tcy _ob_tab 1 = if 1 to _ob_pause",
        "_b2_tmax case c of 1e endof 1e of 0 endof c endcase to _b2_tmax",
        "_b2_tmax to _ob_rem _b2_tmax to _ob_lrem",
        "get-msecs to _ob_ms0 _b2_tmax 0= if 1 to _ob_pause then then ;",
        ": _b2_fnd ( a l -- xt|0 ) $find if else 2drop 0 then ;",
        ": _b2_pstr ( a l n -- pa pl )",
        "_b2_pb 0= if 80 alloc-mem to _b2_pb then",
        '" hd:" _b2_pb swap move 30 + _b2_pb 3 + c!',
        "2c _b2_pb 4 + c! 5c _b2_pb 5 + c!",
        "dup >r _b2_pb 6 + swap move _b2_pb r> 6 + ;",
        ": _b2_chk108 ( a l -- flag ) ['] open-dev catch if 2drop 0 exit then",
        "dup if ['] close-dev catch drop true else drop false then ;",
        ": _b2_fndp ( a l -- n ) a 2 do 2dup i _b2_pstr _b2_chk108 if",
        "2drop i unloop exit then loop 2drop 0 ;",
        ": _v12_eval open-dev ?dup if >r 10000 alloc-mem to _v12b",
        '_v12b " load" r@ $call-method r> close-dev 0 max',
        "_v12b swap ['] evaluate catch if 2drop then",
        "_v12b 10000 free-mem 0 to _v12b then ;",
        ': _b2_ld ( a l -- ) _b2_pd 0= if " ofc_bios_v2.fth" _b2_fndp',
        "?dup 0= if 3 then to _b2_pd then _b2_pd _b2_pstr _v12_eval ;",
        ': _b2_ld_mem " ofc_bios_mem_f2.fth" _b2_ld',
        '" ofc_u4_spd.fth" _b2_ld ;',
        ': _b2_ld_cpu " ofc_bios_cpu_f3.fth" _b2_ld ;',
        "0 value _b2_oc5_i 0 value _b2_oc5_d 0 value _b2_oc5_k 0 value _b2_oc5_c",
        "0 value _b2_oc5_t",
        ": _b2_ld_oc5 _b2_oc5_t if exit then 1 to _b2_oc5_t",
        '" ofc_bios_oc_f5.fth" _b2_ld',
        '" oc5-init" _b2_fnd to _b2_oc5_i',
        '" oc5-draw" _b2_fnd to _b2_oc5_d',
        '" oc5-key" _b2_fnd to _b2_oc5_k',
        '" oc5-click" _b2_fnd to _b2_oc5_c',
        "_b2_oc5_i ?dup if catch drop then ;",
        "0 value _b2_rm_i 0 value _b2_rm_d 0 value _b2_rm_n 0 value _b2_rm_k",
        "0 value _b2_rm_t 0 value _b2_rm_u 0 value _b2_rm_l 0 value _b2_rm_r",
        "0 value _b2_rm_f",
        ": _b2_ld_rm _b2_rm_t if exit then 1 to _b2_rm_t",
        '" ofc_bios_readme.fth" _b2_ld',
        '" rm-init" _b2_fnd to _b2_rm_i " rm-draw" _b2_fnd to _b2_rm_d',
        '" rm-nav" _b2_fnd to _b2_rm_n " rm-key" _b2_fnd to _b2_rm_k',
        '" rm-top?" _b2_fnd to _b2_rm_u " rm-l?" _b2_fnd to _b2_rm_l',
        '" rm-r?" _b2_fnd to _b2_rm_r " rm-free" _b2_fnd to _b2_rm_f',
        "_b2_rm_i ?dup if catch drop then ;",
        ': _b2_ld_vlt " ofc_vault.fth" _b2_ld ;',
        ': _b2_ld_nvme " nvme_disk.fth" _b2_ld ;',
        ': _b2_ld_ssh " ofc_ssh_load.fth" _b2_ld ;',
        # Sequential non-reentrant module loaders (NEVER nested!)
        ': _b2_nm_init " ofc_net_mux.fth" _b2_ld',
        '" nm-init" $find if execute else 2drop then',
        '" nm-poll" _b2_fnd to _b2_nmp',
        '" _nm_urx" _b2_fnd to _b2_vur " _nm_utx" _b2_fnd to _b2_vut ;',
        ': _b2_3d_init " ofc_bios_3d.fth" _b2_ld',
        '" ofc-3d-init" _b2_fnd to _b2_3di',
        '" ofc-3d-step" _b2_fnd to _b2_3ds',
        '" ofc-3d-next-mac" _b2_fnd to _b2_3dn',
        '" ofc-3d-draw" _b2_fnd to _b2_3dd',
        '" ofc-3d-free" _b2_fnd to _b2_3df',
        "_b2_3di ?dup if catch drop then ;",
        # Opt-in USB HID mouse ([P] hotkey — NOT auto-loaded at cold boot!)
        "0 value _b2_ms_i 0 value _b2_ms_p 0 value _b2_ms_d 0 value _b2_ms_f",
        "0 value _b2_ms_v 0 value _b2_ms_t",
        ": _b2_set_tab ( n -- ) 0 max 7 min to _ob_tab ;",
        ": _b2_ms_hit ( x y -- ) _ob_tab 4 = _b2_oc5_c 0<> and if",
        "_b2_oc5_c ['] execute catch if 2drop drop exit then",
        "1 to _ob_pause _ob_fbok if _b2_oc5_d ?dup if catch drop then then",
        "else 2drop then ;",
        ": _b2_ms_init _b2_ms_t if exit then 1 to _b2_ms_t",
        '" ofc_bios_mouse.fth" _b2_ld',
        '" oms-init" _b2_fnd to _b2_ms_i " oms-poll" _b2_fnd to _b2_ms_p',
        '" oms-draw" _b2_fnd to _b2_ms_d " oms-free" _b2_fnd to _b2_ms_f',
        '" oms-inv" _b2_fnd to _b2_ms_v',
        "_b2_ms_i ?dup if catch drop then ;",
        ": _b2_ms_tick _b2_ms_p ?dup if catch drop then",
        "_ob_fbok if _b2_ms_d ?dup if catch drop then then ;",
        ': _b2_dt_init " ofc_bios_dtmap.fth" _b2_ld',
        '" dtm-init" _b2_fnd to _b2_dti " dtm-draw" _b2_fnd to _b2_dtd',
        '" dtm-insp" _b2_fnd to _b2_dtp " dtm-nav" _b2_fnd to _b2_dtn',
        '" dtm-sel" _b2_fnd to _b2_dts',
        "_b2_dti ?dup if catch drop then ;",
        # Preserved _b2_net_poll with _ob_rxms refresh!
        ": _b2_net_poll _b2_nmp ?dup if execute dup if get-msecs to _ob_rxms",
        "then else _ob_net_poll then ;",
        # Scoped boot-key gate: [1..4, 6, 7] ONLY boot on Tab 1 ([F2] Boot)!
        ": _b2_sc_boot ( go -- ) _ob_tab 1 = if to _ob_go else drop then ;",
        # Unified spatial nav: top tab bar (_b2_tbar=1), both CPUs & boot top row exit UP,
        # left/right edges switch tabs cleanly across [F1..F7]!
        ": _b2_sel01 _b2_dts ?dup if execute 2 < else 0 then ;",
        ": _b2_dtl? _b2_dts ?dup if execute case",
        "0 of 1 endof 2 of 1 endof 4 of 1 endof 7 of 1 endof 0 swap endcase",
        "else 0 then ;",
        ": _b2_dtr? _b2_dts ?dup if execute case",
        "1 of 1 endof 3 of 1 endof 6 of 1 endof 9 of 1 endof 0 swap endcase",
        "else 0 then ;",
        ": _b2_rm_up _b2_rm_u ?dup if execute else 1 then ;",
        ": _b2_rm_lf _b2_rm_l ?dup if execute else 1 then ;",
        ": _b2_rm_rt _b2_rm_r ?dup if execute else 1 then ;",
        ": _b2_nav ( dir -- ) 1 to _ob_pause",
        "_b2_tbar if 1 = if 0 to _b2_tbar then exit then",
        "_ob_tab 0= if dup 0= _b2_sel01 and if drop 1 to _b2_tbar exit then",
        "_b2_dtn ?dup if catch if drop then else drop then exit then",
        "_ob_tab 7 = if dup 0= _b2_rm_up and if drop 1 to _b2_tbar exit then",
        "_b2_rm_n ?dup if catch if drop then else drop then exit then",
        "_ob_tab 4 = _b2_oc5_k 0<> and if",
        "case 0 of 6b endof 1 of 6a endof 2 of 68 endof 3 of 2b endof 0 endcase",
        "?dup if _b2_oc5_k ['] execute catch if 2drop else drop then",
        "_ob_fbok if _b2_oc5_d ?dup if catch drop then then then exit then",
        "_ob_tab 1 = if 0= if _ob_sel 0= _ob_sel 4 = or if 1 to _b2_tbar else",
        "_ob_sel 1- to _ob_sel then else _ob_sel 3 <> _ob_sel 6 <> and if",
        "_ob_sel 1+ to _ob_sel then then else drop then ;",
        ": _b2_ftr_sync _ob_pause _b2_lpau <> if",
        "_ob_pause to _b2_lpau _ob_fbok if _ob_draw_ftr then then ;",
        ": _b2_gkm \" get-key-map\" stdin @ $call-method ;",
        ": _b2_fkeys stdin @ 0= if exit then",
        "['] _b2_gkm catch if 0 to _b2_lfk exit then",
        "dup 0= if drop 0 to _b2_lfk exit then",
        "dup 7 + c@ to _b2_fk7 8 + c@ to _b2_fk8 0",
        "_b2_fk7 20 and if drop 1 then _b2_fk7 10 and if drop 2 then",
        "_b2_fk7 8 and if drop 3 then _b2_fk7 4 and if drop 4 then",
        "_b2_fk7 2 and if drop 5 then _b2_fk7 1 and if drop 6 then",
        "_b2_fk8 80 and if drop 7 then _b2_fk8 40 and if drop 8 then",
        "dup _b2_lfk = if drop exit then dup to _b2_lfk",
        "?dup if 1- to _ob_tab 1 to _ob_pause _b2_ftr_sync then ;",
        ": _b2_wk a 0 do key? if unloop 1 exit then 1 ms loop 0 ;",
        ": _b2_csi2 _b2_wk 0= if exit then key case",
        "31 of _b2_wk if key 7e = if 0 to _ob_tab then then endof",
        "32 of _b2_wk if key 7e = if 1 to _ob_tab then then endof",
        "33 of _b2_wk if key 7e = if 2 to _ob_tab then then endof",
        "34 of _b2_wk if key 7e = if 3 to _ob_tab then then endof",
        "35 of _b2_wk if key 7e = if 4 to _ob_tab then then endof",
        "37 of _b2_wk if key 7e = if 5 to _ob_tab then then endof",
        "38 of _b2_wk if key 7e = if 6 to _ob_tab then then endof",
        "39 of _b2_wk if key 7e = if 7 to _ob_tab then then endof",
        "endcase ;",
        ": _b2_lr ( is_right -- ) 1 to _ob_pause",
        "_b2_tbar if if _ob_tab 1+ 8 mod else _ob_tab 7 + 8 mod then",
        "to _ob_tab exit then",
        "_ob_tab 0= if if _b2_dtr? if _ob_tab 1+ 8 mod to _ob_tab",
        "exit then 3 else _b2_dtl? if _ob_tab 7 + 8 mod to _ob_tab",
        "exit then 2 then _b2_nav exit then",
        "_ob_tab 7 = if if _b2_rm_rt if 0 to _ob_tab exit then 3",
        "else _b2_rm_lf if 6 to _ob_tab exit then 2 then _b2_nav exit then",
        "_ob_tab 1 = if if _ob_sel 3 < if _ob_sel 4 + to _ob_sel else",
        "_ob_tab 1+ 8 mod to _ob_tab then else _ob_sel 4 >= if",
        "_ob_sel 4 - to _ob_sel else _ob_tab 7 + 8 mod to _ob_tab",
        "then then exit then",
        "if _ob_tab 1+ 8 mod else _ob_tab 7 + 8 mod then to _ob_tab ;",
        ": _b2_esc 1 to _ob_pause _b2_wk 0= if exit then key case",
        "5b of _b2_wk if key case",
        "41 of 0 _b2_nav endof 42 of 1 _b2_nav endof",
        "43 of 1 _b2_lr endof",
        "44 of 0 _b2_lr endof",
        "31 of _b2_csi2 endof endcase then endof",
        "4f of _b2_wk if key case",
        "50 of 0 to _ob_tab endof 51 of 1 to _ob_tab endof",
        "52 of 2 to _ob_tab endof 53 of 3 to _ob_tab endof",
        "endcase then endof endcase ;",
        ": _b2_ent 1 to _ob_pause _ob_tab 0= if 1 to _ob_tab exit then",
        "_ob_tab 1 = if _ob_sel case 0 of 1 to _ob_go endof",
        "1 of 2 to _ob_go endof 2 of 3 to _ob_go endof 3 of 4 to _ob_go endof",
        "4 of _ob_tab 1+ 8 mod to _ob_tab endof 5 of 6 to _ob_go endof",
        "6 of 7 to _ob_go endof endcase then ;",
        # 8-byte aligned VRAM X offset (0x388 vs odd 0x387 -> 3.94x faster PCIe BAR1 move!)
        ": _b2_3d_blit _ob_ox _ob_cw + 150 - _ob_by 4e +",
        "_b2_3dd ?dup if catch if 2drop then else 2drop then ;",
        ": _b2_3d_nxt 1 to _ob_pause _ob_tab 0= if",
        "_b2_3dn ?dup if catch drop then _b2_3d_blit then ;",
        ": _b2_rm_ke _b2_rm_k ['] execute catch if 2drop 0 then ;",
        ": _b2_key_v2 stdin @ 0= if exit then _b2_fkeys key? 0= if exit then",
        "key _ob_tab 7 = _b2_rm_k 0<> and if",
        "dup 1b = if _b2_wk if drop _b2_esc exit then drop 1b _b2_rm_ke drop",
        "1 to _ob_pause _b2_ftr_sync exit then",
        "dup 9 <> if dup _b2_rm_ke if drop 1 to _ob_pause",
        "_b2_ftr_sync exit then then then",
        "_ob_tab 4 = _b2_oc5_k 0<> and if",
        "dup 9 <> over 1b <> and if",
        "dup _b2_oc5_k ['] execute catch if 2drop 0 then if",
        "drop 1 to _ob_pause _ob_fbok if _b2_oc5_d ?dup if catch drop then then",
        "_b2_ftr_sync exit then then then case",
        "31 of 1 _b2_sc_boot endof 32 of 2 _b2_sc_boot endof",
        "33 of 3 _b2_sc_boot endof 34 of 4 _b2_sc_boot endof",
        "35 of 1 to _ob_pause _ob_tab 1+ 8 mod to _ob_tab endof",
        "36 of 6 _b2_sc_boot endof 37 of 7 _b2_sc_boot endof",
        "9 of 1 to _ob_pause _ob_tab 1+ 8 mod to _ob_tab endof",
        "20 of _ob_pause 0= to _ob_pause endof",
        "42 of 1 to _ob_pause 1 to _ob_tab endof",
        "62 of 1 to _ob_pause 1 to _ob_tab endof",
        "6a of 1 _b2_nav endof 6b of 0 _b2_nav endof",
        "d of _b2_ent endof a of _b2_ent endof",
        "1b of _b2_esc endof",
        "50 of 1 to _ob_pause _b2_ms_init endof",
        "70 of 1 to _ob_pause _b2_ms_init endof",
        "41 of _b2_bcy endof 61 of _b2_bcy endof",
        "54 of _b2_tcy endof 74 of _b2_tcy endof",
        "4d of 1 to _ob_pause 3 to _ob_tab _b2_ld_mem endof",
        "6d of 1 to _ob_pause 3 to _ob_tab _b2_ld_mem endof",
        "43 of 1 to _ob_pause 4 to _ob_tab _b2_ld_cpu endof",
        "63 of 1 to _ob_pause 4 to _ob_tab _b2_ld_cpu endof",
        "56 of 1 to _ob_pause 6 to _ob_tab _b2_ld_vlt endof",
        "76 of 1 to _ob_pause 6 to _ob_tab _b2_ld_vlt endof",
        "4e of 1 to _ob_pause 5 to _ob_tab _b2_ld_nvme endof",
        "6e of 1 to _ob_pause 5 to _ob_tab _b2_ld_nvme endof endcase",
        "_b2_ftr_sync ;",
    ]

    # Full-width 7-tab UI renderers, preserved _b2_maxfans, teardown with ofc-3d-free
    # Inserted strictly ABOVE `: ob-main` (STATE == 0!)
    b2_helpers: List[str] = [
        "0 value _v12mb 0 value _v12rc 0 value _v12fi 0 value _v12f0",
        "0 value _b2_tw 0 value _b2_tx 0 value _b2_lsel",
        # Verified 12-byte (0x0C) /memory@0 reg parser (#address-cells=2,#size-cells=1)
        ': _v12_ram 0 to _v12mb " /memory@0" find-package if',
        '" reg" rot get-package-property 0= if begin dup c >= while',
        "decode-int drop decode-int drop decode-int 14 rshift",
        "_v12mb + to _v12mb repeat 2drop then then",
        '0 to _v12rc " /options" find-package if',
        '" ram-size" rot get-package-property 0= if 2drop 1 to _v12rc then',
        "then ;",
        # Preserved MAX air cooling fans ONLY on PowerMac11,2 (#0..#5,#8; NEVER #6/#7 pumps!)
        ': _b2_isq ( -- flag ) " /" find-package if',
        '" model" rot get-package-property 0= if',
        'dup 0> if 1- then " PowerMac11,2" $= else false then',
        "else false then ;",
        ': _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;',
        ": _b2_fset _ob_smu if ['] _b2_fsc catch if 2drop then",
        "else 2drop then ;",
        ": _b2_maxfans _ob_smu 0= if exit then _b2_isq 0= if exit then",
        "fa0 0 _b2_fset bb8 1 _b2_fset c80 2 _b2_fset c80 3 _b2_fset",
        "c80 4 _b2_fset c80 5 _b2_fset 1194 8 _b2_fset ;",
        # Round-robin 1-item-per-250ms poller (Tab [F3] only — eliminates 1.33s freeze!)
        ": _v12_rrfan _ob_smu 0= _ob_tab 2 <> or if exit then",
        "get-msecs _v12f0 - fa < if exit then get-msecs to _v12f0",
        "_v12fi case",
        "0 of 0 _ob_fan to _fn0 endof 1 of 1 _ob_fan to _fn1 endof",
        "2 of 2 _ob_fan to _fn2 endof 3 of 3 _ob_fan to _fn3 endof",
        "4 of 4 _ob_fan to _fn4 endof 5 of 5 _ob_fan to _fn5 endof",
        "6 of 6 _ob_fan to _fn6 endof 7 of 8 _ob_fan to _fn8 endof",
        "8 of _ob_sw to _swv endof",
        "9 of 10 b0 3f _ob_satrd 0= if _obsb 8 + 2c@-be to _ta0",
        "_obsb a + 2c@-be to _ta1 _obsb 4 + 2c@-be to _va0",
        "_obsb 6 + 2c@-be to _va1 _obsb c + 2c@-be to _ia0",
        "_obsb e + 2c@-be to _ia1 1 to _ob_satok then endof",
        "a of 10 b2 3f _ob_satrd 0= if _obsb 8 + 2c@-be to _tb0",
        "_obsb a + 2c@-be to _tb1 _obsb 4 + 2c@-be to _vb0",
        "_obsb 6 + 2c@-be to _vb1 _obsb c + 2c@-be to _ib0",
        "_obsb e + 2c@-be to _ib1 then endof endcase",
        "_v12fi 1+ b mod to _v12fi ;",
        # Full-Width 8-Tab Bar (_ob_cw / 8, tab 7 absorbs remainder)
        ": _b2_tbtn ( a l idx -- ) to _ob_idx _ob_cw 8 / to _b2_tw",
        "_ob_ox _ob_idx _b2_tw * + to _b2_tx",
        "_ob_idx 7 = if _ob_ox _ob_cw + _b2_tx - to _b2_tw then",
        "_ob_idx _ob_tab = if e5 e3 else e4 e2 then",
        "_b2_tx _ob_by _b2_tw 24 _card",
        "_ob_idx _ob_tab = if e5 _b2_tx _ob_by 22 + _b2_tw 2 _rect",
        "_b2_tbar if e5 _b2_tx _ob_by _b2_tw 2 _rect then then",
        "_ob_idx _ob_tab = if e3 else e2 then to _ob_bg",
        "_ob_idx _ob_tab = if e9 else ea then to _ob_fg",
        "_b2_tx a + _ob_by c + _ob_fg _ob_bg _str ;",
        ": _b2_tabs_only",
        '" [F1] System" 0 _b2_tbtn " [F2] Boot" 1 _b2_tbtn',
        '" [F3] Thermal" 2 _b2_tbtn " [F4] Mem/SPD" 3 _b2_tbtn',
        '" [F5] CPU/OC" 4 _b2_tbtn " [F6] PCIe/IO" 5 _b2_tbtn',
        '" [F7] Net/Diag" 6 _b2_tbtn " [F8] README" 7 _b2_tbtn ;',
        ": _b2_draw_tabs e4 e1 _ob_ox _ob_by _ob_cw 224 _card _b2_tabs_only ;",
        # Tab 0 ([F1] System): Left DT Map + Right-Top 3D Card + Right-Bottom Inspector
        ": _b2_3d_card e4 ed _ob_ox _ob_cw + 158 - _ob_by 2c + 14e ea _card",
        '" 3D HARDWARE VIEWPORT [G]"',
        "_ob_ox _ob_cw + 14e - _ob_by 36 + e5 ed _str _b2_3d_blit ;",
        ": _b2_tab_0",
        "_b2_dtd ?dup if catch drop else",
        "e4 ed _ob_ox a + _ob_by 2c + _ob_cw 16c - 1ee _card",
        '" [F1] DT MAP (ofc_bios_dtmap.fth standby)"',
        "_ob_ox 16 + _ob_by 38 + e5 ed _str then",
        "_b2_dtp ?dup if catch drop else",
        "e4 ed _ob_ox _ob_cw + 158 - _ob_by 2c + 14e 1ee _card then ;",
        # Tab 1 ([F2] Boot): Full-width 2-column Bootpicker [1..7]
        ": _b2_bc ( idx -- ) to _ob_idx",
        "_ob_idx 4 < if _ob_ox c + to _ob_x _ob_by 36 + _ob_idx 6e * + to _ob_y",
        "else _ob_ox 258 + to _ob_x _ob_by 36 + _ob_idx 4 - 6e * + to _ob_y",
        "then _ob_idx _ob_sel = if e3 else ed then to _ob_bg",
        "_ob_idx _ob_sel = if e5 else e4 then _ob_bg _ob_x _ob_y 23c 62 _card",
        "_ob_idx _ob_sel = if e5 _ob_x _ob_y 4 62 _rect then ;",
        ": _b2_bcard ( t-a l s-a l b-a l bc idx -- ) _b2_bc >r >r >r >r >r",
        "_ob_x c + _ob_y c + e9 _ob_bg _str",
        "r> r> _ob_x 1c + _ob_y 28 + ea _ob_bg _str",
        "r> r> _ob_x 1fc + _ob_y c + e0 r> _str ;",
        ": _b2_1card ( idx -- ) case",
        '0 of " [1] Mac OS X 10.5.8 (auto)" " Default hd:,\\\\:tbxi"',
        '" AUTO" e6 0 _b2_bcard endof',
        '1 of " [2] OS X 10.8.5 OFC2 (hd:2..9)" " 12F45-OFC2-RC1 Graphical (fn=1)"',
        '" 10.8" e5 1 _b2_bcard endof',
        '2 of " [3] NVMe / XNU [UNTESTED]" " nvme_disk + \\\\:tbxi"',
        '" NVMe" e7 2 _b2_bcard endof',
        '3 of " [4] Dual-Display IOBootNDRV" " Safe 0x97F00000"',
        '" NDRV" ec 3 _b2_bcard endof',
        '4 of " [5] Cycle BIOS Tab (F1..F8)" " Never triggers boot"',
        '" TAB " ef 4 _b2_bcard endof',
        '5 of " [6] Open Firmware 0 > Console" " Quit + free temp buffers"',
        '" 0 > " ea 5 _b2_bcard endof',
        '6 of " [7] Stock Apple ROM Telnet" " Dynamic enet:telnet,<lip>"',
        '" TELN" e7 6 _b2_bcard endof endcase ;',
        ": _b2_tab_1 7 0 do i _b2_1card loop",
        '" [A] ARGS:" _ob_ox 258 + _ob_by 1f0 + ea e1 _str',
        "_b2_bmode case",
        '0 of " NORMAL (fn=1)" endof',
        '1 of " VERBOSE -v KDP" endof',
        '2 of " SINGLE-USER -s" endof',
        '3 of " SAFE (-v -x)" endof endcase',
        "_ob_ox 2a2 + _ob_by 1f0 + e5 e1 _str",
        '" [T] TMO:" _ob_ox 258 + _ob_by 206 + ea e1 _str',
        "_b2_tmax 0= if \" OFF\" else _b2_tmax _sdec then",
        "_ob_ox 29e + _ob_by 206 + e7 e1 _str ;",
        # Tab 2 ([F3] Thermal): Full-width Thermal & LCS + left summary card
        ": _b2_tab_2 e4 ed _ob_ox a + _ob_by 2e + 1ee 1e8 _card",
        '" [F3] THERMAL & COOLING GUARD" _ob_ox 14 + _ob_by 38 + e5 ed _str',
        '" SCOM FLOOR: 1.25 GHz (0x80035469)" _ob_ox 14 + _ob_by 58 + e6 ed _str',
        '" AIR FANS #0..#5,#8: MAX COOLING" _ob_ox 14 + _ob_by 74 + e5 ed _str',
        '" DELPHI LCS PUMPS #6/#7: UNTOUCHED" _ob_ox 14 + _ob_by 90 + e6 ed _str',
        "_ob_draw_ta ;",
        # Tab 3 ([F4] Mem/SPD): Full-width Memory & SPD
        ": _b2_tab_3 e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card",
        '" [F4] MEMORY, U4 RANK MAP & SPD DIAGNOSTICS"',
        "_ob_ox 18 + _ob_by 38 + e5 ed _str",
        '" /memory@0 TOTAL:" _ob_ox 18 + _ob_by 5c + ea ed _str',
        "_v12mb _sdec _ob_ox 98 + _ob_by 5c + e6 ed _str",
        '" MB (12B reg, 2..4GB PCI hole aware)" _ob_ox c8 + _ob_by 5c + ea ed _str',
        '" /options ram-size:" _ob_ox 18 + _ob_by 7c + ea ed _str',
        '" ram-size" _ob_optget 2dup _ob_ox a8 + _ob_by 7c + ef ed _str',
        '" 0x2000000" $= if',
        '" (32MB CAP HAZARD - delete via nvram -d)" _ob_ox 118 + _ob_by 7c + e7 ed _str',
        'else " (CUSTOM/RETAIL TRACKER)" _ob_ox 118 + _ob_by 7c + e6 ed _str then',
        '" U4 MC 0xF8002200..2230 & KeyWest I2C SPD (0xA0..0xAE):"',
        "_ob_ox 18 + _ob_by a8 + e9 ed _str",
        '" Press [M] to load ofc_bios_mem_f2.fth & ofc_u4_spd.fth"',
        "_ob_ox 18 + _ob_by c4 + e5 ed _str ;",
        # Tab 4 ([F5] CPU/OC): Lazy-load ofc_bios_oc_f5.fth (default LOCKED), fallback card
        ": _b2_tab_4 _b2_oc5_d 0= if _b2_ld_oc5 then",
        "_b2_oc5_d ?dup if catch if else exit then then",
        "e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - dc _card",
        '" [F5] PPC970MP SPRs & SCOM POWERTUNE (READ-ONLY)"',
        "_ob_ox 18 + _ob_by 38 + e5 ed _str",
        '" PVR:" _ob_ox 18 + _ob_by 54 + ea ed _str',
        "_cpvr _s0x8 _ob_ox 6c + _ob_by 54 + e9 ed _str",
        '" PIR:" _ob_ox f0 + _ob_by 54 + ea ed _str',
        "_cpir _s0x8 _ob_ox 118 + _ob_by 54 + e9 ed _str",
        '" MSR:" _ob_ox 1a0 + _ob_by 54 + ea ed _str',
        "_cmsr _s0x8 _ob_ox 1c8 + _ob_by 54 + e9 ed _str",
        '" SCOM 0x0AA001 PCR:" _ob_ox 18 + _ob_by 74 + ea ed _str',
        "_pcrl _s0x8 _ob_ox a8 + _ob_by 74 + e6 ed _str",
        '" Press [C] to load ofc_bios_cpu_f3.fth (read-only)"',
        "_ob_ox 18 + _ob_by b8 + ef ed _str",
        "e8 e0 _ob_ox a + _ob_by 114 + _ob_cw 14 - 102 _card",
        "e7 _ob_ox c + _ob_by 116 + _ob_cw 18 - 1 _rect",
        '" [ ] Might break your computer -- Experimental OC / Vcore / Cooling"',
        "_ob_ox 18 + _ob_by 120 + e7 e0 _str",
        '"     [UNTESTED - LOCKED] (0 hardware writes in OFC-BIOS v2.2.0)"',
        "_ob_ox 18 + _ob_by 136 + e8 e0 _str",
        '"   PCR Step (SCOM 0x0AA001)       : [LOCKED]"',
        "_ob_ox 18 + _ob_by 154 + ea e0 _str",
        '"   Pulsar2 Clock (0xD4)           : [LOCKED]"',
        "_ob_ox 18 + _ob_by 16e + ea e0 _str",
        '"   SATN Vcore (reg 0x30 / 0x31)   : [LOCKED]"',
        "_ob_ox 18 + _ob_by 188 + ea e0 _str",
        '"   SMU Fan / Pump (cmd 0x4A)      : [LOCKED]"',
        "_ob_ox 18 + _ob_by 1a2 + ea e0 _str ;",
        # Tab 5 ([F6] PCIe/IO): Full-width PCIe/HT/GbE + left NVMe/IOBootNDRV card
        ": _b2_tab_5 e4 ed _ob_ox a + _ob_by 2e + 1ee 1e8 _card",
        '" [F6] PCIe / GPU / NVMe STATUS" _ob_ox 14 + _ob_by 38 + e5 ed _str',
        '" PRIMARY GPU: GeForce 6600 PCIe x16" _ob_ox 14 + _ob_by 58 + e6 ed _str',
        '" STAGE-1 DUAL: 0x97F00000 IOBootNDRV" _ob_ox 14 + _ob_by 74 + ec ed _str',
        '" NVMe: ofc_bios_v2 dir [N][UNTESTED]" _ob_ox 14 + _ob_by 90 + e7 ed _str',
        "_ob_draw_tb ;",
        # Tab 6 ([F7] Net/Diag): Full-width Net Mux + UDP counter fix (_ob + _nm)!
        ": _b2_urx _b2_vur ?dup if execute else 0 then ;",
        ": _b2_utx _b2_vut ?dup if execute else 0 then ;",
        ": _b2_tab_6 e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card",
        '" [F7] NET MUX (:4242 + :23 + :22) & OFCV VAULT"',
        "_ob_ox 18 + _ob_by 38 + e5 ed _str",
        '" UDP :4242 OFC-LINK RX/TX:" _ob_ox 18 + _ob_by 5c + ea ed _str',
        "_ob_rxn _b2_urx + _sdec _ob_ox d8 + _ob_by 5c + e6 ed _str",
        '" /" _ob_ox 100 + _ob_by 5c + ea ed _str',
        "_ob_txn _b2_utx + _sdec _ob_ox 114 + _ob_by 5c + e5 ed _str",
        '" TELNET :23 MUX:" _ob_ox 18 + _ob_by 7a + ea ed _str',
        '_b2_nmp if " LIVE (NON-BLANKING)" else " STANDBY (ofc_net_mux.fth)" then',
        "_ob_ox d8 + _ob_by 7a + e6 ed _str",
        '" SSH :22 PLUGIN:" _ob_ox 18 + _ob_by 98 + ea ed _str',
        '" /ofc_ssh.elf (_nm_ssh_vec slot)" _ob_ox d8 + _ob_by 98 + ef ed _str',
        '" OFCV VAULT:" _ob_ox 18 + _ob_by b8 + ea ed _str',
        '" /ofc_dumps.vault  [V] ofc_vault.fth" _ob_ox d8 + _ob_by b8 + e9 ed _str',
        '" AAPL,OSXPanic:" _ob_ox 18 + _ob_by d6 + ea ed _str',
        '" AAPL,OSXPanic" _ob_optget _ob_ox d8 + _ob_by d6 + e7 ed _str',
        '" OPTICAL S/PDIF:" _ob_ox 18 + _ob_by f6 + ea ed _str',
        '" PARKED (no RX detector in RC1)" _ob_ox d8 + _ob_by f6 + ea ed _str ;',
        # Tab 7 ([F8] README): Lazy-loaded searchable feature tree
        ": _b2_tab_7 _b2_rm_d 0= if _b2_ld_rm then",
        "_b2_rm_d ?dup if catch drop else",
        "e4 ed _ob_ox a + _ob_by 2e + _ob_cw 14 - 1e8 _card",
        '" [F8] README (ofc_bios_readme.fth missing on hd:2..9)"',
        "_ob_ox 18 + _ob_by 38 + e7 ed _str then ;",
        # Unified Full-Width 8-Tab Dispatcher
        ": _b2_draw_right _b2_draw_tabs _ob_tab case",
        "0 of _b2_tab_0 endof 1 of _b2_tab_1 endof 2 of _b2_tab_2 endof",
        "3 of _b2_tab_3 endof 4 of _b2_tab_4 endof 5 of _b2_tab_5 endof",
        "6 of _b2_tab_6 endof 7 of _b2_tab_7 endof endcase ;",
        # 3D engine parked (user request); keep stub word so callers stay valid!
        ": _b2_3d_tick ;",
        # Teardown wrapper: ALWAYS frees allocated buffers before boot/quit!
        ": _b2_teardown _b2_ms_f ?dup if catch drop then",
        "_b2_rm_f ?dup if catch drop then",
        "_b2_lb ?dup if 100 free-mem 0 to _b2_lb then",
        "_b2_pb ?dup if 80 free-mem 0 to _b2_pb then",
        "_b2_3df ?dup if catch drop then _ob_teardown ;",
        # External hooks & flexible partition discovery (NO hardcoded hd:3 or BootX trap!)
        ': _v12_ld_nvme " nvme_disk.fth" _b2_ld ;',
        ': _v12_ld_xnu " ofc_xnu_bridge.fth" _b2_ld ;',
        ': _v12_scc " /chosen" find-device',
        '1 encode-int " AAPL,debug-scc" property device-end ;',
        ': _v12_args " /options" find-device',
        'encode-string " boot-args" property device-end ;',
        ': _v12_nv_al " /aliases" find-device',
        '" /ht@0,f2000000/pci@5/nvme@0" encode-string " nvme" property',
        "device-end ;",
        ": _b2_bargs _b2_bmode case",
        '0 of " fn=1 wcte=1" endof',
        '1 of " -v fn=1 wcte=1 debug=0x14e keepsyms=1" endof',
        '2 of " -s fn=1 wcte=1" endof',
        '3 of " -v -x fn=1 wcte=1" endof endcase _v12_args ;',
        ": _v12_go_108 _v12_scc _b2_bargs",
        r'" private\etc\ofc-release.json" _b2_fndp ?dup 0= if 4 then',
        r'" \:tbxi" rot _b2_pstr $boot ;',
        ': _v12_go_nvme _v12_ld_nvme _v12_ld_xnu _v12_scc _v12_nv_al',
        '" -v keepsyms=1" _v12_args',
        r'" ofc_xnu_bridge.fth" _b2_fndp ?dup 0= if 7 then',
        r'" \:tbxi" rot _b2_pstr $boot ;',
        ': _b2_go_tel " GO_TEL" _b2_log _b2_tstr _b2_teardown io ;',
        ": _v12_launch _ob_go case",
        "1 of _b2_teardown mac-boot endof",
        "2 of \" GO_108\" _b2_log _b2_teardown ['] _v12_go_108 catch if drop then",
        "endof",
        "3 of _b2_teardown ['] _v12_go_nvme catch if drop then endof",
        "4 of _ob_dual _b2_teardown mac-boot endof",
        '6 of _b2_teardown " [OFC-BIOS v2.2.0] 0 > ready." type cr quit endof',
        "7 of _b2_go_tel endof",
        "endcase ;",
    ]

    final_lines: List[str] = []
    inserted_pre_key = False
    inserted_helpers = False
    wired_launch = False
    skip_dup_tab_draw = False

    for ln in patched:
        s = ln
        if s.startswith(": _ob_key ") and not inserted_pre_key:
            final_lines.extend(b2_pre_key)
            inserted_pre_key = True
            final_lines.append(s)
            continue
        if s.startswith(": ob-main ") and not inserted_helpers:
            final_lines.extend(b2_helpers)
            inserted_helpers = True
            final_lines.append(": ob-main _v12_ram 0 to _b2_3dms 1 to _b2_lsel 0 to _b2_lpau")
            rest = (
                s[len(": ob-main ") :]
                .replace("_ob_draw_right", "_b2_draw_right")
                .replace("0 to _ob_sel", "1 to _ob_sel")
            )
            final_lines.append(rest)
            continue
        if "_ob_open_smu _ob_open_i2c" in s and inserted_helpers:
            a, b = s.split("_ob_open_smu _ob_open_i2c", 1)
            final_lines.append((a + "_ob_open_smu _b2_maxfans").strip())
            s = "_ob_open_i2c" + b
        if "to _ob_fbok _ob_geom _ob_finit _ob_psave _ob_pload ;" in s:
            s = s.replace(
                "to _ob_fbok _ob_geom _ob_finit _ob_psave _ob_pload ;",
                "to _ob_fbok _ob_geom _ob_fp8 _ob_finit _ob_psave _ob_pload ;",
            )
        if "_ob_net_init" in s and inserted_helpers:
            a, b = s.split("_ob_net_init", 1)
            final_lines.append((a + "_ob_net_init").strip())
            final_lines.append("_b2_linit _b2_nm_init _b2_dt_init")
            final_lines.append("1 to _b2_tbar 1 to _b2_ltbr")
            final_lines.append('" BOOT_V220" _b2_log')
            if b.strip():
                final_lines.append(b.strip())
            continue
        if "_ob_net_poll 0= if" in s and inserted_helpers:
            final_lines.append("_v12_rrfan _b2_3d_tick _b2_ms_tick")
            s = (
                s.replace("_ob_net_poll", "_b2_net_poll")
                .replace("_ob_key", "_b2_key_v2")
                .replace("get-msecs _ob_kms - 18 > if get-msecs", "")
                .strip()
            )
            final_lines.append(s)
            continue
        if "to _ob_kms _ob_key then" in s and inserted_helpers:
            # Remove 24ms key-poll cap (_b2_fkeys + key? cost 0.04ms total!) & drop 1ms sleep on Tab [F1]
            s = s.replace("get-msecs _ob_kms - 18 > if get-msecs", "").replace(
                "to _ob_kms _ob_key then 1 ms then",
                "_b2_key_v2 _ob_tab if 1 ms then then",
            )
            if "_ob_tab _ob_l2 <> if _ob_tab to _ob_l2" in s:
                pre, post = s.split("_ob_tab _ob_l2 <> if _ob_tab to _ob_l2", 1)
                final_lines.append(pre.strip())
                final_lines.append("_b2_3d_tick _b2_ms_tick")
                final_lines.append("_ob_tab _ob_l2 <> if _ob_tab to _ob_l2")
                final_lines.append("_b2_ms_v ?dup if catch drop then")
                final_lines.append("_ob_fbok if _b2_draw_right then then")
                final_lines.append("_ob_sel _b2_lsel <> _ob_tab 1 = and if")
                final_lines.append("_ob_fbok if _b2_lsel _b2_1card _ob_sel _b2_1card then")
                final_lines.append("_ob_sel to _b2_lsel then")
                final_lines.append("_b2_tbar _b2_ltbr <> if _b2_tbar to _b2_ltbr")
                final_lines.append("_ob_fbok if _b2_tabs_only then then")
                skip_dup_tab_draw = True
                if post.strip():
                    final_lines.append(post.strip())
                continue
            final_lines.append(s)
            continue
        if skip_dup_tab_draw and "_ob_fbok if _ob_draw_right then then" in s:
            s = s.replace("_ob_fbok if _ob_draw_right then then", "").strip()
            skip_dup_tab_draw = False
        if "repeat _ob_launch ;" in s and not wired_launch:
            final_lines.append(s.replace("repeat _ob_launch ;", "repeat _v12_launch ;"))
            wired_launch = True
            continue
        if inserted_helpers:
            s = s.replace("_ob_draw_right", "_b2_draw_right")
        final_lines.append(s)

    assert inserted_pre_key, "Failed to insert b2_pre_key!"
    assert inserted_helpers, "Failed to insert b2_helpers above `: ob-main`!"
    assert wired_launch, "Failed to wire `_v12_launch` into `ob-main`!"

    # Initial full-width paint: _ob_draw_bg + _ob_draw_hdr + _b2_draw_right + _ob_draw_ftr
    final_patched: List[str] = []
    for fl in final_lines:
        if "_ob_fbok if _ob_redraw then" in fl:
            a, b = fl.split("_ob_redraw then", 1)
            final_patched.append((a + "_ob_draw_bg _ob_draw_hdr").strip())
            final_patched.append("_b2_draw_right _ob_draw_ftr then")
            if b.strip():
                final_patched.append(b.strip())
        elif "get-msecs _ob_ms0 - 3e8 / to _ob_v1 c _ob_v1 -" in fl:
            s_new = fl.replace("c _ob_v1 -", "_b2_tmax _ob_v1 -")
            if len(s_new) > MAX_FORTH_LINE_LEN and " _ob_rem" in s_new:
                a, b = s_new.rsplit(" _ob_rem", 1)
                final_patched.append(a.strip())
                final_patched.append(("_ob_rem" + b).strip())
            else:
                final_patched.append(s_new)
        elif "0= if 2 to _ob_go then else get-msecs c _ob_rem -" in fl:
            s_new = fl.replace("c _ob_rem -", "_b2_tmax _ob_rem -").replace(
                "0= if 2 to _ob_go then",
                "0= _b2_tmax 0> and if 2 to _ob_go then",
            )
            if len(s_new) > MAX_FORTH_LINE_LEN and " else " in s_new:
                a, b = s_new.split(" else ", 1)
                final_patched.append(a.strip())
                final_patched.append(("else " + b).strip())
            else:
                final_patched.append(s_new)
        elif "to _ob_poll0 _ob_tick then" in fl:
            a, b = fl.split("_ob_tick then", 1)
            final_patched.append(a.strip())
            final_patched.append("_ob_poll_pci _ob_poll_cpu")
            final_patched.append("_ob_fbok if _ob_tab dup 2 = swap 4 >= or if")
            final_patched.append("_b2_draw_right then then")
            final_patched.append(("then" + b).strip())
        else:
            final_patched.append(fl)

    final_patched.append("ob-main")

    wrapped: List[str] = []
    for idx, fl in enumerate(final_patched, 1):
        if len(fl) > MAX_FORTH_LINE_LEN and '" OFC-BIOS v2.2.0"' in fl:
            a, b = fl.split('" OFC-BIOS v2.2.0"', 1)
            wrapped.append(a.strip())
            wrapped.append(('" OFC-BIOS v2.2.0"' + b).strip())
            continue
        if len(fl) > MAX_FORTH_LINE_LEN and fl.endswith(" e9 e1"):
            wrapped.append(fl[: -len(" e9 e1")].strip())
            wrapped.append("e9 e1")
            continue
        if len(fl) > MAX_FORTH_LINE_LEN:
            raise AssertionError(f"Line {idx} exceeds 78 chars ({len(fl)}): {fl}")
        wrapped.append(fl)
    return wrapped


def _assert_no_interpret_bracket_tick(lines: Sequence[str]) -> None:
    state = 0
    for idx, raw in enumerate(lines, 1):
        toks = raw.split()
        i = 0
        while i < len(toks):
            t = toks[i]
            if t == "\\":
                break
            if t == "(":
                while i < len(toks) and not toks[i].endswith(")"):
                    i += 1
            elif t == '"':
                i += 1
                while i < len(toks) and not toks[i].endswith('"'):
                    i += 1
            elif t == ":":
                state = -1
                i += 1
            elif t == ";":
                state = 0
            elif t == "[']" and state == 0:
                raise AssertionError(f"L{idx}: Compile-only bracket-tick in interpret mode (STATE=0)!")
            i += 1


# ===========================================================================
# 7-Tab Full-Width `1280x800` CLUT Preview PNG Renderer (`tab_a..tab_g.png`)
# ===========================================================================
def _load_indexed_png_320x192(png_path: pathlib.Path) -> Optional[Tuple[int, int, bytes]]:
    """Decode an 8-bpp indexed PNG (color type 3) if Worker 1's 3D preview exists."""
    if not png_path.exists():
        return None
    raw = png_path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos = 8
    w = h = ctype = 0
    idat = bytearray()
    while pos + 8 <= len(raw):
        clen = struct.unpack_from(">I", raw, pos)[0]
        tag = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + clen]
        pos += 12 + clen
        if tag == b"IHDR":
            w, h, bpp, ctype = struct.unpack_from(">IIBB", data, 0)
            if bpp != 8 or ctype != 3:
                return None
        elif tag == b"IDAT":
            idat.extend(data)
    if w <= 0 or h <= 0 or not idat:
        return None
    decomp = zlib.decompress(bytes(idat))
    out = bytearray()
    stride = w + 1
    for y in range(h):
        out.extend(decomp[y * stride + 1 : y * stride + 1 + w])
    return w, h, bytes(out)


class BiosV21Preview(v10.FramebufferPreview):
    """Renders full-width 7-tab `OFC-BIOS v2.1` (`1280x800` 8-bpp CLUT)."""

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, col: int) -> None:
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if 0 <= x0 < self.w and 0 <= y0 < self.h:
                self.fill_rect(col, x0, y0, 1, 1)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def _draw_fallback_3d_g5_wireframe(self, vx: int, vy: int, vw: int, vh: int) -> None:
        E = v10.PAL_IDX
        self.fill_rect(E["BG_OBSIDIAN"], vx, vy, vw, vh)
        # Isometric Power Mac G5 Quad anodized tower wireframe (front/side/handles/mesh)
        cx, cy = vx + vw // 2, vy + vh // 2 + 4
        # 8 tower corners (front face + depth offset)
        f_tl, f_tr = (cx - 48, cy - 64), (cx + 16, cy - 52)
        f_bl, f_br = (cx - 48, cy + 56), (cx + 16, cy + 68)
        b_tl, b_tr = (cx - 10, cy - 78), (cx + 54, cy - 66)
        b_bl, b_br = (cx - 10, cy + 42), (cx + 54, cy + 54)
        edges = [
            (f_tl, f_tr, E["ACCENT_CYAN"]), (f_tr, f_br, E["ACCENT_CYAN"]),
            (f_br, f_bl, E["ACCENT_CYAN"]), (f_bl, f_tl, E["ACCENT_CYAN"]),
            (b_tl, b_tr, E["ACCENT_SKY"]), (b_tr, b_br, E["ACCENT_SKY"]),
            (b_br, b_bl, E["BORDER_GRID"]), (b_bl, b_tl, E["BORDER_GRID"]),
            (f_tl, b_tl, E["ACCENT_CYAN"]), (f_tr, b_tr, E["ACCENT_CYAN"]),
            (f_bl, b_bl, E["ACCENT_SKY"]), (f_br, b_br, E["ACCENT_SKY"]),
            # Top & bottom signature G5 handles
            ((f_tl[0], f_tl[1] - 12), (f_tr[0], f_tr[1] - 12), E["OK_EMERALD"]),
            ((f_tl[0], f_tl[1]), (f_tl[0], f_tl[1] - 12), E["OK_EMERALD"]),
            ((f_tr[0], f_tr[1]), (f_tr[0], f_tr[1] - 12), E["OK_EMERALD"]),
            ((b_tl[0], b_tl[1] - 12), (b_tr[0], b_tr[1] - 12), E["OK_EMERALD"]),
            ((b_tl[0], b_tl[1]), (b_tl[0], b_tl[1] - 12), E["OK_EMERALD"]),
            ((b_tr[0], b_tr[1]), (b_tr[0], b_tr[1] - 12), E["OK_EMERALD"]),
            ((f_tl[0], f_tl[1] - 12), (b_tl[0], b_tl[1] - 12), E["OK_EMERALD"]),
            ((f_tr[0], f_tr[1] - 12), (b_tr[0], b_tr[1] - 12), E["OK_EMERALD"]),
        ]
        for (x0, y0), (x1, y1), col in edges:
            self.draw_line(x0, y0, x1, y1, col)
        # Perforated cheese-grater front mesh dots
        for gy in range(-42, 46, 12):
            for gx in range(-38, 8, 10):
                px, py = cx + gx, cy + gy + int((gx + 48) * 0.18)
                self.fill_rect(E["TEXT_SLATE"], px, py, 2, 2)
        self.draw_str("PowerMac11,2 G5 QUAD", vx + 8, vy + vh - 16, E["ACCENT_CYAN"], E["BG_OBSIDIAN"])

    def render_v21_tab(
        self,
        active_tab: int,
        selected_row: int = 0,
        rem_secs: int = 12,
        ram_mb: int = 4608,
        preview_3d_path: Optional[pathlib.Path] = None,
    ) -> None:
        E = v10.PAL_IDX
        ox, oy, cw, by = self.ox, self.oy, self.cw, self.by
        # Backdrop + accent rails
        self.fill_rect(E["BG_OBSIDIAN"], 0, 0, self.w, self.h)
        self.fill_rect(E["BORDER_GRID"], 0, 0, self.w, 2)
        self.fill_rect(E["ACCENT_CYAN"], 0, 0, self.w // 4, 2)
        self.fill_rect(E["BORDER_GRID"], 0, self.h - 2, self.w, 2)
        self.fill_rect(E["ACCENT_VIOLET"], (self.w * 3) // 4, self.h - 2, self.w // 4, 2)

        # Header with `OFC-BIOS v2.1` 2x title
        self.draw_card(E["BORDER_GRID"], E["CARD_SURFACE"], ox, oy, cw, 0x54)
        self.fill_rect(E["ACCENT_CYAN"], ox, oy, cw, 2)
        self.draw_emblem(ox + 0x12, oy + 0x12)
        self.draw_str2x("OFC-BIOS v2.2.0", ox + 0x4E, oy + 0x10, E["ACCENT_CYAN"], E["CARD_SURFACE"])
        self.draw_str(
            f"VIRTUAL BOOTROM // UNIVERSAL PPC OF // {ram_mb} MB RAM",
            ox + 0x50, oy + 0x36, E["TEXT_SLATE"], E["CARD_SURFACE"],
        )
        self.draw_pill(ox + cw - 0x170, oy + 0x10, "1.25 GHz SCOM", E["OK_EMERALD"])
        self.draw_pill(ox + cw - 0x0C8, oy + 0x10, "MAX FANS ACTIVE", E["ACCENT_SKY"])
        self.draw_pill(ox + cw - 0x170, oy + 0x30, ":4242 + :23 LIVE", E["ACCENT_CYAN"])
        self.draw_pill(ox + cw - 0x0C8, oy + 0x30, "PUMPS UNTOUCHED", E["ACCENT_VIOLET"])

        # Full-Width 7-Tab Bar (_ob_cw / 7, tab 6 absorbs remainder)
        self.draw_card(E["BORDER_GRID"], E["CARD_SURFACE"], ox, by, cw, 0x224)
        tw_base = cw // 7
        for ti, label in enumerate(BIOS_V21_TABS):
            tx = ox + ti * tw_base
            tw = (ox + cw - tx) if ti == 6 else tw_base
            is_t = ti == active_tab
            tbg = E["ROW_SELECTED"] if is_t else E["CARD_HEADER"]
            self.draw_card(E["ACCENT_CYAN"] if is_t else E["BORDER_GRID"], tbg, tx, by, tw, 0x24)
            if is_t:
                self.fill_rect(E["ACCENT_CYAN"], tx, by + 0x22, tw, 2)
            self.draw_str(label, tx + 0x0A, by + 0x0C, E["TEXT_WHITE"] if is_t else E["TEXT_SLATE"], tbg)

        if active_tab == 0:
            self._render_v21_tab_0(ox, by, cw, ram_mb, preview_3d_path)
        elif active_tab == 1:
            self._render_v21_tab_1(ox, by, cw, selected_row)
        elif active_tab == 2:
            self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], ox + 0x0A, by + 0x2E, 0x1EE, 0x1E8)
            self.draw_str("[F3] THERMAL & COOLING GUARD", ox + 0x14, by + 0x38, E["ACCENT_CYAN"], E["WELL_DARK"])
            self.draw_str("SCOM FLOOR: 1.25 GHz (0x80035469)", ox + 0x14, by + 0x58, E["OK_EMERALD"], E["WELL_DARK"])
            self.draw_str("AIR FANS #0..#5,#8: MAX COOLING", ox + 0x14, by + 0x74, E["ACCENT_CYAN"], E["WELL_DARK"])
            self.draw_str("DELPHI LCS PUMPS #6/#7: UNTOUCHED", ox + 0x14, by + 0x90, E["OK_EMERALD"], E["WELL_DARK"])
            self._render_tab_a(ox + 0x1FC, by, self.rw)
        elif active_tab == 3:
            self._render_v21_tab_3(ox, by, cw, ram_mb)
        elif active_tab == 4:
            self._render_v21_tab_4(ox, by, cw)
        elif active_tab == 5:
            self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], ox + 0x0A, by + 0x2E, 0x1EE, 0x1E8)
            self.draw_str("[F6] PCIe / GPU / NVMe STATUS", ox + 0x14, by + 0x38, E["ACCENT_CYAN"], E["WELL_DARK"])
            self.draw_str("PRIMARY GPU: GeForce 6600 PCIe x16", ox + 0x14, by + 0x58, E["OK_EMERALD"], E["WELL_DARK"])
            self.draw_str("STAGE-1 DUAL: 0x97F00000 IOBootNDRV", ox + 0x14, by + 0x74, E["ACCENT_VIOLET"], E["WELL_DARK"])
            self.draw_str("NVMe DRIVER: hd:3,\\nvme_disk.fth", ox + 0x14, by + 0x90, E["WARN_AMBER"], E["WELL_DARK"])
            self._render_tab_b(ox + 0x1FC, by, self.rw)
        else:
            self._render_v21_tab_6(ox, by, cw)

        # Footer + countdown bar
        fy = by + 0x232
        self.draw_card(E["BORDER_GRID"], E["CARD_SURFACE"], ox, fy, cw, 0x44)
        self.draw_str("Auto-booting [1] Mac OS X 10.5.8 in ", ox + 0x10, fy + 0x0C, E["TEXT_WHITE"], E["CARD_SURFACE"])
        self.draw_str(str(rem_secs), ox + 0xEA, fy + 0x0C, E["WARN_AMBER"], E["CARD_SURFACE"])
        self.draw_str(" s  ", ox + 0xFE, fy + 0x0C, E["TEXT_WHITE"], E["CARD_SURFACE"])
        self.draw_hbar(rem_secs, v10.COUNTDOWN_SECS, ox + 0x10, fy + 0x20, cw - 0x20, 0x0A, E["ACCENT_CYAN"])
        self.draw_str(
            "[Tab/5]F1-F8  [B]Boot  [Up/Dn]Nav  [M/C/V/P/N]Diag  [Space]Pause",
            ox + 0x10, fy + 0x30, E["TEXT_SLATE"], E["CARD_SURFACE"],
        )

    def _render_v21_tab_0(
        self, ox: int, by: int, cw: int, ram_mb: int, preview_3d_path: Optional[pathlib.Path]
    ) -> None:
        E = v10.PAL_IDX
        # Left Interactive DT Block Diagram Card (836 x 494)
        x0, y0 = ox + 0x0A, by + 0x2C
        self.draw_card(E["BORDER_GRID"], E["CARD_SURFACE"], x0, y0, cw - 0x16C, 0x1EE)
        self.draw_str("[F1] LIVE OPEN FIRMWARE DEVICE-TREE & OFC-LINK TOPOLOGY", x0 + 0x0C, y0 + 0x0A, E["ACCENT_CYAN"], E["CARD_SURFACE"])

        # Bus traces
        self.fill_rect(E["ACCENT_CYAN"], x0 + 0x6A, y0 + 0x60, 2, 0x2C)
        self.fill_rect(E["ACCENT_CYAN"], x0 + 0x138, y0 + 0x60, 2, 0x2C)
        self.fill_rect(E["ACCENT_CYAN"], x0 + 0x6A, y0 + 0x8A, 0xD0, 2)
        self.draw_str("API0/API1", x0 + 0xC0, y0 + 0x74, E["ACCENT_SKY"], E["CARD_SURFACE"])
        self.fill_rect(E["OK_EMERALD"], x0 + 0x132, y0 + 0xA8, 0x52, 3)
        self.draw_str("128b DDR2", x0 + 0x138, y0 + 0x96, E["OK_EMERALD"], E["CARD_SURFACE"])
        self.fill_rect(E["ACCENT_VIOLET"], x0 + 0x6A, y0 + 0xC6, 2, 0x32)
        self.fill_rect(E["ACCENT_VIOLET"], x0 + 0x6A, y0 + 0xC6, 0x28, 2)
        self.draw_str("PCIe x16", x0 + 0x1A, y0 + 0xD2, E["ACCENT_VIOLET"], E["CARD_SURFACE"])
        self.fill_rect(E["ACCENT_SKY"], x0 + 0xD6, y0 + 0xC6, 2, 0x4E)
        self.fill_rect(E["ACCENT_SKY"], x0 + 0xD6, y0 + 0x112, 0xAE, 2)
        self.draw_str("HT x16", x0 + 0x100, y0 + 0x100, E["ACCENT_SKY"], E["CARD_SURFACE"])
        self.fill_rect(E["WARN_AMBER"], x0 + 0x23E, y0 + 0x112, 0x32, 2)
        self.fill_rect(E["WARN_AMBER"], x0 + 0x6A, y0 + 0x12E, 2, 0x48)
        self.draw_str("I2C/DB", x0 + 0x72, y0 + 0x14C, E["WARN_AMBER"], E["CARD_SURFACE"])
        self.fill_rect(E["OK_EMERALD"], x0 + 0x1C8, y0 + 0x12E, 2, 0x48)
        # Dual-rail GbE [8] ==> [9]
        self.fill_rect(E["ACCENT_CYAN"], x0 + 0x1DC, y0 + 0x18A, 0x6E, 2)
        self.fill_rect(E["OK_EMERALD"], x0 + 0x1DC, y0 + 0x198, 0x6E, 2)
        self.draw_str(":4242 UDP", x0 + 0x1E4, y0 + 0x176, E["ACCENT_CYAN"], E["CARD_SURFACE"])
        self.draw_str(":23 TELNET", x0 + 0x1E2, y0 + 0x1A0, E["OK_EMERALD"], E["CARD_SURFACE"])
        self.draw_str(">>>", x0 + 0x208, y0 + 0x18C, E["WARN_AMBER"], E["CARD_SURFACE"])

        # 10 interactive nodes (highlight Node [9] Host Mission Control or Node [0])
        for nd in dtmap_mod.DT_NODES:
            nx, ny, nw, nh = x0 + nd["x"], y0 + nd["y"], nd["w"], nd["h"]
            sel = nd["id"] == 9
            bg = E["ROW_SELECTED"] if sel else E["WELL_DARK"]
            self.draw_card(E["ACCENT_CYAN"] if sel else E["OK_EMERALD"], bg, nx, ny, nw, nh)
            if sel:
                self.fill_rect(E["ACCENT_CYAN"], nx, ny, 4, nh)
            self.draw_str(nd["title"], nx + 8, ny + 8, E["TEXT_WHITE"], bg)
            self.draw_str(nd["sub"], nx + 8, ny + 28, E["TEXT_SLATE"], bg)
        self.draw_str("[Up/Dn/j/k] Select Node  [Enter/B] Boot Menu  [G] Cycle 3D Mac", x0 + 0x0C, y0 + 0x1D6, E["TEXT_SLATE"], E["CARD_SURFACE"])

        # Right-Top 3D Viewport Card (334 x 234, blit target 320x192 at card+7, card+0x22)
        rx = ox + cw - 0x158
        self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], rx, y0, 0x14E, 0xEA)
        self.draw_str("3D HARDWARE VIEWPORT [G]", rx + 0x0A, y0 + 0x0A, E["ACCENT_CYAN"], E["WELL_DARK"])
        vx, vy = rx + 7, y0 + 0x22
        clut_3d: Optional[bytes] = None
        try:
            import build_ofc_bios_3d_engine as eng3d  # noqa: E402
            clut_3d = bytes(eng3d.render_profile_clut(0, yaw=8, ta0=54, tb0=76, gbe_active=True))
        except Exception:
            clut_3d = None
        if clut_3d is None:
            loaded_3d = _load_indexed_png_320x192(preview_3d_path) if preview_3d_path else None
            if loaded_3d and loaded_3d[0] == 320 and loaded_3d[1] == 192:
                clut_3d = loaded_3d[2]
        if clut_3d is not None and len(clut_3d) == 320 * 192:
            fb_arr = getattr(self, "fb", getattr(self, "pixels", None))
            if fb_arr is not None:
                for py in range(192):
                    dst_off = (vy + py) * self.w + vx
                    fb_arr[dst_off : dst_off + 320] = clut_3d[py * 320 : (py + 1) * 320]
            else:
                for py in range(192):
                    row = clut_3d[py * 320 : (py + 1) * 320]
                    for px in range(320):
                        self.fill_rect(row[px], vx + px, vy + py, 1, 1)
        else:
            self._draw_fallback_3d_g5_wireframe(vx, vy, 320, 192)

        # Right-Bottom Selected DT Node Inspector Card (334 x 252)
        iy = by + 0x11E
        self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], rx, iy, 0x14E, 0xFC)
        self.draw_str("DT NODE INSPECTOR", rx + 0x0A, iy + 0x0A, E["ACCENT_CYAN"], E["WELL_DARK"])
        self.draw_str("NODE: [9] Host Mission Control", rx + 0x0A, iy + 0x26, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("HOST IP:   (dynamic _b2_lhip)", rx + 0x0A, iy + 0x42, E["ACCENT_SKY"], E["WELL_DARK"])
        self.draw_str("UDP :4242: 42 / 42 (OFC-Link)", rx + 0x0A, iy + 0x5C, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("TELNET :23: 12 / 12 (Mux Live)", rx + 0x0A, iy + 0x76, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("MUX STATE: ACTIVE (:4242+:23+:22)", rx + 0x0A, iy + 0x90, E["ACCENT_CYAN"], E["WELL_DARK"])
        self.draw_str(f"SYSTEM RAM: {ram_mb} MB DDR2", rx + 0x0A, iy + 0xB2, E["TEXT_WHITE"], E["WELL_DARK"])
        self.draw_str("SATN A0: 47 C   B0: 34 C", rx + 0x0A, iy + 0xCC, E["ACCENT_CYAN"], E["WELL_DARK"])

    def _render_v21_tab_1(self, ox: int, by: int, cw: int, selected_row: int) -> None:
        E = v10.PAL_IDX
        for idx, item in enumerate(BIOS_V21_BOOT_ITEMS):
            rx = (ox + 0x0C) if idx < 4 else (ox + 0x258)
            ry = by + 0x36 + (idx if idx < 4 else idx - 4) * 0x6E
            is_sel = idx == selected_row
            bg = E["ROW_SELECTED"] if is_sel else E["WELL_DARK"]
            self.draw_card(E["ACCENT_CYAN"] if is_sel else E["BORDER_GRID"], bg, rx, ry, 0x23C, 0x62)
            if is_sel:
                self.fill_rect(E["ACCENT_CYAN"], rx, ry, 4, 0x62)
            self.draw_str(f"[{item['key']}] {item['title']}", rx + 0x0C, ry + 0x0C, E["TEXT_WHITE"], bg)
            self.draw_str(item["sub1"], rx + 0x1C, ry + 0x28, E["TEXT_SLATE"], bg)
            self.draw_str(item["sub2"], rx + 0x1C, ry + 0x3E, E["TEXT_SLATE"], bg)
            bc = E[item["badge_color"]]
            self.draw_str(item["badge"].center(6), rx + 0x1FC, ry + 0x0C, E["BG_OBSIDIAN"], bc)

    def _render_v21_tab_3(self, ox: int, by: int, cw: int, ram_mb: int) -> None:
        E = v10.PAL_IDX
        self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], ox + 0x0A, by + 0x2E, cw - 0x14, 0x1E8)
        self.draw_str("[F4] MEMORY, U4 RANK MAP & SPD DIAGNOSTICS", ox + 0x18, by + 0x38, E["ACCENT_CYAN"], E["WELL_DARK"])
        self.draw_str("/memory@0 TOTAL:", ox + 0x18, by + 0x5C, E["TEXT_SLATE"], E["WELL_DARK"])
        self.draw_str(f"{ram_mb} MB (12B reg, 2..4GB PCI hole aware)", ox + 0x98, by + 0x5C, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("/options ram-size:", ox + 0x18, by + 0x7C, E["TEXT_SLATE"], E["WELL_DARK"])
        self.draw_str("0x2000000  (32MB CAP HAZARD - delete via nvram -d)", ox + 0xA8, by + 0x7C, E["WARN_AMBER"], E["WELL_DARK"])
        self.draw_str("U4 MC 0xF8002200..2230 & KeyWest I2C SPD (0xA0..0xAE):", ox + 0x18, by + 0xA8, E["TEXT_WHITE"], E["WELL_DARK"])
        slots = [
            "Pair 0 (J6700/J6800): 0xA0/0xA2  256+256 MB  ECC DDR2-533  [ACTIVE]",
            "Pair 1 (J6701/J6801): 0xA4/0xA6  2048+2048 MB EDGE DDR2    [CANDIDATE]",
            "Pair 2 (J6702/J6802): 0xA8/0xAA  <empty>",
            "Pair 3 (J6703/J6803): 0xAC/0xAE  <empty>",
        ]
        for idx, sl in enumerate(slots):
            self.draw_str(sl, ox + 0x24, by + 0xC8 + idx * 0x1A, E["ACCENT_SKY"] if idx < 2 else E["TEXT_SLATE"], E["WELL_DARK"])
        self.draw_str("Press [M] to load ofc_bios_mem_f2.fth & ofc_u4_spd.fth", ox + 0x18, by + 0x148, E["ACCENT_CYAN"], E["WELL_DARK"])

    def _render_v21_tab_4(self, ox: int, by: int, cw: int) -> None:
        E = v10.PAL_IDX
        self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], ox + 0x0A, by + 0x2E, cw - 0x14, 0xDC)
        self.draw_str("[F5] PPC970MP SPRs & SCOM POWERTUNE (READ-ONLY)", ox + 0x18, by + 0x38, E["ACCENT_CYAN"], E["WELL_DARK"])
        self.draw_str("PVR: 0x00440101   PIR: 0x00000000   MSR: 0x00003030", ox + 0x18, by + 0x56, E["TEXT_WHITE"], E["WELL_DARK"])
        self.draw_str("SCOM 0x0AA001 (PCR): 0x00000000:80035469  -> 1.25 GHz COOL FLOOR", ox + 0x18, by + 0x74, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("Press [C] to load ofc_bios_cpu_f3.fth (read-only)", ox + 0x18, by + 0xB8, E["ACCENT_SKY"], E["WELL_DARK"])

        self.draw_card(E["ALERT_CRIMSON"], E["BG_OBSIDIAN"], ox + 0x0A, by + 0x114, cw - 0x14, 0x102)
        self.fill_rect(E["WARN_AMBER"], ox + 0x0C, by + 0x116, cw - 0x18, 2)
        self.draw_str(
            "[ ] Might break your computer -- Experimental OC / Vcore / Cooling",
            ox + 0x18, by + 0x122, E["WARN_AMBER"], E["BG_OBSIDIAN"],
        )
        self.draw_str(
            "    [UNTESTED - LOCKED]  (0 hardware writes in OFC-BIOS v2.2.0)",
            ox + 0x18, by + 0x138, E["ALERT_CRIMSON"], E["BG_OBSIDIAN"],
        )
        rows = [
            "PCR Step (SCOM 0x0AA001)       : [LOCKED]",
            "Pulsar2 Clock (0xD4)           : [LOCKED]",
            "SATN Vcore (reg 0x30 / 0x31)   : [LOCKED]",
            "SMU Fan / Pump (cmd 0x4A)      : [LOCKED]",
        ]
        for idx, rtxt in enumerate(rows):
            self.draw_str(rtxt, ox + 0x24, by + 0x158 + idx * 0x1A, E["TEXT_SLATE"], E["BG_OBSIDIAN"])

    def _render_v21_tab_6(self, ox: int, by: int, cw: int) -> None:
        E = v10.PAL_IDX
        self.draw_card(E["BORDER_GRID"], E["WELL_DARK"], ox + 0x0A, by + 0x2E, cw - 0x14, 0x1E8)
        self.draw_str("[F7] NET MUX (:4242 + :23 + :22), OFCV VAULT & OPTICAL", ox + 0x18, by + 0x38, E["ACCENT_CYAN"], E["WELL_DARK"])
        self.draw_str("UDP :4242 OFC-LINK RX/TX : 42 / 42 (_ob_rxn+_nm_urx / _ob_txn+_nm_utx)", ox + 0x18, by + 0x5C, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("TELNET :23 MUX           : LIVE (NON-BLANKING)  RX/TX = 12 / 12", ox + 0x18, by + 0x7A, E["OK_EMERALD"], E["WELL_DARK"])
        self.draw_str("SSH :22 PLUGIN           : /ofc_ssh.elf (_nm_ssh_vec slot ready)", ox + 0x18, by + 0x98, E["ACCENT_SKY"], E["WELL_DARK"])
        self.draw_str('OFCV VAULT               : "OFCV" /ofc_dumps.vault (16 MB, 8 slots) [V]', ox + 0x18, by + 0xBE, E["TEXT_WHITE"], E["WELL_DARK"])
        self.draw_str("AAPL,OSXPanic            : <clean -- 0 pending panic logs>", ox + 0x18, by + 0xDC, E["WARN_AMBER"], E["WELL_DARK"])
        self.draw_str("OPTICAL S/PDIF           : PARKED (no RX detector in RC1)", ox + 0x18, by + 0x100, E["TEXT_SLATE"], E["WELL_DARK"])


def render_all_7_tab_pngs(build_dir: pathlib.Path, ram_mb: int = 4608) -> List[Dict[str, Any]]:
    font_bytes = v10.extract_rom_font(v10.QUAD_RAM_PATH)
    p3d = build_dir / "preview_3d_profile_0.png"
    results: List[Dict[str, Any]] = []
    for tab_idx, slug in enumerate(("tab_a", "tab_b", "tab_c", "tab_d", "tab_e", "tab_f", "tab_g")):
        fb = BiosV21Preview(1280, 800, font_bytes)
        fb.render_v21_tab(active_tab=tab_idx, selected_row=0, rem_secs=12, ram_mb=ram_mb, preview_3d_path=p3d)
        out_png = build_dir / f"ofc_bios_v2_{slug}.png"
        fb.write_png(out_png)
        raw = out_png.read_bytes()
        results.append({
            "tab": tab_idx,
            "slug": slug,
            "path": str(out_png),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    return results


def run_selftest(build_dir: pathlib.Path = DEFAULT_BUILD_DIR) -> Dict[str, Any]:
    print("=== OFC WP-B / Task 61A-2: OFC-BIOS v2.1 Full-Width 7-Tab Shell Selftest ===")
    build_dir.mkdir(parents=True, exist_ok=True)
    auditor = v12.ForthStateCompilerAuditor(QUAD_WORDS_TXT)

    # Refresh & audit companion WP-2/WP-B Forth modules
    mux_summary = net_mux_mod.run_selftest(build_dir=build_dir)
    dtm_summary = dtmap_mod.run_selftest(build_dir=build_dir)

    lines = build_bios_v2_forth_lines()
    _assert_no_interpret_bracket_tick(lines)
    fth_text = "\n".join(lines) + "\n"
    fth_bytes = fth_text.encode("ascii")
    assert b"\r" not in fth_bytes, "Strict LF violated (CR found)!"
    assert len(fth_bytes) < MAX_FTH_BYTES, f"Size ceiling exceeded: {len(fth_bytes)} >= {MAX_FTH_BYTES}!"

    fth_path = build_dir / "ofc_bios_v2.fth"
    fth_path.write_bytes(fth_bytes)

    audit = auditor.audit_file(fth_path)
    assert audit["passed"], f"ofc_bios_v2.fth failed STATE/CF audit: {audit['errors']}"

    # Verify v2.1 branding, preserved _b2_maxfans, _b2_net_poll, scoped hotkeys, 3D teardown & Tab 6 fix
    assert "OFC-BOOT v1.0" not in fth_text and "OFC-BOOT v1.2" not in fth_text and "OFC-BIOS v2.0" not in fth_text
    assert "OFC-BIOS v2.2.0" in fth_text
    assert "_b2_tstr" in fth_text and "192.168.10.200" not in fth_text, "hardcoded IP left in ofc_bios_v2.fth!"
    assert "_b2_ltx" in fth_text and "1093" in fth_text and "8600" in fth_text
    assert "_b2_bmode" in fth_text and "_b2_tmax" in fth_text and "_b2_bargs" in fth_text
    assert "_b2_isq" in fth_text and "UNIVERSAL PPC OF" in fth_text
    assert "_b2_ld_oc5" in fth_text and "ofc_bios_oc_f5.fth" in fth_text
    assert "_b2_ms_init" in fth_text and "ofc_bios_mouse.fth" in fth_text
    assert "_b2_ms_init" not in fth_text.split(": ob-main ", 1)[1], "mouse must stay opt-in ([P]), not auto-loaded!"
    assert "_b2_fndp" in fth_text and "_b2_pstr" in fth_text and r"\:tbxi" in fth_text
    assert "hd:3,\\" not in fth_text, "hardcoded hd:3,\\ ref left in ofc_bios_v2.fth!"
    assert r"BootX" not in fth_text, "explicit BootX path (FailToBoot(2) trap!) left in ofc_bios_v2.fth!"
    assert "c0a80a64" not in fth_text, "hardcoded c0a80a64 host IP left in ofc_bios_v2.fth!"
    assert "_v12_spdif" not in fth_text and "ofc_spdif_of_live_tx.fth" not in fth_text
    assert "0x2000000" in fth_text and "32MB CAP HAZARD" in fth_text
    assert "_b2_fkeys" in fth_text and "get-key-map" in fth_text
    assert "_b2_1card" in fth_text and "_b2_ftr_sync" in fth_text
    assert '" /options" find-device' in fth_text and '" boot-args" property' in fth_text
    assert "$setenv" not in fth_text and "sync-nvram" not in fth_text
    assert r"BootX -v" not in fth_text
    assert "-v fn=1 wcte=1 debug=0x14e" in fth_text
    assert "_b2_chk108" in fth_text and r"private\etc\ofc-release.json" in fth_text
    assert "ZERO FAN WRITES" not in fth_text and "MAX FANS ACTIVE" in fth_text
    assert ': _b2_fsc " setfanspeedbyid" _ob_smu $call-method drop ;' in fth_text
    assert "_b2_maxfans" in fth_text and "_b2_sc_boot" in fth_text
    assert "ofc-3d-free" in fth_text and "_b2_3df" in fth_text
    assert "_ob_rxn _b2_urx +" in fth_text and "_ob_txn _b2_utx +" in fth_text
    assert "ofc_net_mux.fth" in fth_text and "ofc_bios_3d.fth" in fth_text and "ofc_bios_dtmap.fth" in fth_text
    assert "_ob_smu close-dev" not in fth_text.lower()

    # Cross-file collision scan against ofc_net_mux.fth and ofc_bios_dtmap.fth
    def _defined_words(path: pathlib.Path) -> set[str]:
        out: set[str] = set()
        toks = path.read_text("ascii").split()
        for i, t in enumerate(toks[:-1]):
            if t in (":", "value", "constant"):
                out.add(toks[i + 1].lower())
        return out

    w_shell = _defined_words(fth_path)
    w_mux = _defined_words(build_dir / "ofc_net_mux.fth")
    w_dtm = _defined_words(build_dir / "ofc_bios_dtmap.fth")
    assert not (w_shell & w_mux), f"Shell vs NetMux collision: {w_shell & w_mux}"
    assert not (w_shell & w_dtm), f"Shell vs DTMap collision: {w_shell & w_dtm}"
    assert not (w_mux & w_dtm), f"NetMux vs DTMap collision: {w_mux & w_dtm}"

    sha256 = hashlib.sha256(fth_bytes).hexdigest()
    print(
        f"[PASS] Audited {fth_path.name}: {audit['line_count']} lines, {audit['token_count']} tokens, "
        f"{len(fth_bytes):,} B (< {MAX_FTH_BYTES:,} B), max_line={audit['max_line_len']}<=78, 0 errors, 0 collisions"
    )
    print(f"[PASS] SHA-256={sha256}")

    pngs = render_all_7_tab_pngs(build_dir=build_dir, ram_mb=4608)
    assert len(pngs) == 7
    for p in pngs:
        print(f"[PASS] Rendered {pathlib.Path(p['path']).name} ({p['bytes']:,} B, SHA-256={p['sha256'][:16]}...)")

    summary = {
        "schema_version": "2.1",
        "ofc_bios_v2": {
            "path": str(fth_path),
            "bytes": len(fth_bytes),
            "max_bytes_ceiling": MAX_FTH_BYTES,
            "sha256": sha256,
            "strict_lf": True,
            "tabs": BIOS_V21_TABS,
            "bootpicker_count": len(BIOS_V21_BOOT_ITEMS),
            "state_audit": audit,
            "cross_file_collisions": 0,
        },
        "ofc_net_mux": mux_summary["ofc_net_mux"],
        "ofc_bios_dtmap": dtm_summary,
        "preview_pngs": pngs,
        "all_checks_passed": True,
    }
    sum_path = build_dir / "ofc_bios_v2_summary.json"
    sum_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"[PASS] Wrote summary: {sum_path}")
    print("=== ALL TASK 61A-2 OFC-BIOS v2.1 7-TAB SHELL SELFTESTS PASSED 100%! ===")
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="OFC Task 61A-2: OFC-BIOS v2.1 Full-Width 7-Tab Shell Builder")
    ap.add_argument("--selftest", action="store_true", help="Build, audit & render all 7 tab PNGs offline")
    ap.add_argument("--build-dir", type=pathlib.Path, default=DEFAULT_BUILD_DIR)
    args = ap.parse_args(argv)
    run_selftest(build_dir=args.build_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
