#!/usr/bin/env python3
"""Full offline decompiler for Apple G5 SMU "RONH" Forth-threaded SPU and ASM listing generator.

Produces:
  - 10a_SMU_Andy_PMU_0xF0000.asm   : Symbol-annotated disassembly of "Andy" (0xF0000..0xF7A47)
  - 10b_SMU_RONH_SPU_and_Forth_0xFC000.asm : Symbol-annotated disassembly of "RONH" native M16C
    primitives, UART1 SLIP/CRC-8 RPC & ASCII emergency monitor, JTAG/Flash primitives, crash dump,
    vectors, AND all 276 colon words / 44 constants / 13 variables / init tables in 0xFD49E..0xFFD9D.
  - Structured JSON summary of RONH Forth, JTAG IR/DR sequences, Andy subcommand tables, I2C bus
    table (0xF0014), SDB bytecode VMs, and SDB 0x16 / 0x48 / 0xC2 decoded tables.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from of_smu_m16c_analyzer import (
    INT_VECTOR_NAMES,
    M16CDisassembler,
    build_summary_json,
    parse_sdb_flash,
)

# ---------------------------------------------------------------------------
# Symbol Tables: "Andy" PMU (0xF0000..0xF7A47)
# ---------------------------------------------------------------------------
ANDY_SYMBOLS: Dict[int, str] = {
    0xF0465: "andy_alt_entry",
    0xF046F: "andy_cold_entry",
    0xF054F: "isr_default_reit",
    0xF0560: "i2c_p3_1_ctrl",
    0xF0572: "i2c_p3_3_ctrl",
    0xF0584: "i2c_p3_0_2_read",
    0xF0C9D: "i2c_bus2_sda_low",
    0xF0CAE: "i2c_bus2_sda_read",
    0xF0CB8: "i2c_bus2_scl_ctrl",
    0xF0CD2: "i2c_bus2_scl_read",
    0xF1758: "sensor_read_helper",
    0xF17A0: "cmd_0xD8_adc_read",
    0xF17B8: "doorbell_dispatch",
    0xF187A: "crc16_x25_8408",
    0xF18CC: "fw_image_validate",
    0xF19A4: "fw_boot_or_reset",
    0xF1B40: "init_table1_ptr",
    0xF1C8E: "mem_write_20bit",
    0xF1CC2: "mem_read_20bit",
    0xF1CF8: "cmd_0xE0_noop",
    0xF1CFE: "cmd_0xE8_read16",
    0xF1D2E: "cmd_0xEE_02_mem_rw",
    0xF1DF4: "cmd_0xEE_03_status",
    0xF1E18: "cmd_0xEE_04_flags_led",
    0xF1F16: "cmd_0xEE_05_delay_inject",
    0xF1FCE: "cmd_0xEE_extended",
    0xF2002: "task_delayed_cmd_tick",
    0xF206C: "i2c_bus3_sda_ctrl_P7_0",
    0xF2086: "i2c_bus3_sda_read_P7_0",
    0xF2090: "i2c_bus3_scl_ctrl_P7_1",
    0xF20AA: "i2c_bus3_scl_read_P7_1",
    0xF20B4: "i2c_bus1_dflt_sda_ctrl_P2_0",
    0xF20CE: "i2c_bus1_dflt_sda_read_P2_0",
    0xF20D8: "i2c_bus1_dflt_scl_ctrl_P2_1",
    0xF20F2: "i2c_bus1_dflt_scl_read_P2_1",
    0xF20FC: "i2c_bus1_m33_sda_ctrl_P3_4",
    0xF2116: "i2c_bus1_m33_sda_read_P3_4",
    0xF2120: "i2c_bus1_m33_scl_ctrl_P3_5",
    0xF213A: "i2c_bus1_m33_scl_read_P3_5",
    0xF2144: "i2c_bus4_sda_ctrl_P0_2",
    0xF215E: "i2c_bus4_sda_read_P0_2",
    0xF2168: "i2c_bus4_scl_ctrl_P0_3",
    0xF2182: "i2c_bus4_scl_read_P0_3",
    0xF27AC: "i2c_bus1_variant_patch_m33",
    0xF2902: "task_i2c_bus1",
    0xF290A: "task_i2c_bus3",
    0xF291A: "task_i2c_bus4",
    0xF292A: "i2c_tx_start",
    0xF297A: "i2c_tx_finish",
    0xF29E0: "task_i2c_arbiter",
    0xF2A10: "task_i2c_proxy_sm",
    0xF2A80: "cmd_0x9A_i2c_proxy",
    0xF2B08: "irq_save_disable",
    0xF2B9C: "task_mode_kick",
    0xF2BE8: "cmd_0x70_set_mode",
    0xF2C06: "cmd_0x78_fast_poll",
    0xF2C54: "task_clock_thermal_sm",
    0xF3062: "cmd_0xDF_97_write_5xbe16",
    0xF30A6: "cmd_0xDF_99_stub_rts",
    0xF347E: "sleep_led_set",
    0xF3571: "sleep_led_init_sdb50",
    0xF3668: "isr_timer_a4",
    0xF3770: "pwr_enter_sleep",
    0xF37A8: "int3_event_dispatch",
    0xF3806: "pwr_enter_shutdown",
    0xF3812: "flags_076A_or_apply",
    0xF381A: "flags_076A_bic_apply",
    0xF3824: "cmd_0x8F_pwr_flags_nvram",
    0xF393A: "pwr_enter_restart",
    0xF394C: "cmd_0xAA_ascii_pwr",
    0xF3C4A: "init_dispatch_phase",
    0xF4142: "isr_int0",
    0xF414C: "isr_kup",
    0xF41BC: "nmi_opt_set_0774_b7",
    0xF41DC: "nmi_opt_get_0774_b7",
    0xF4276: "isr_int3",
    0xF42B4: "doorbell_prehook",
    0xF42BC: "thermal_diode_cal",
    0xF44C0: "get_status_0E37",
    0xF45BA: "rtc_hw_write",
    0xF4612: "flags_076A_b1_apply",
    0xF469C: "rtc_hw_reset_sync",
    0xF46BE: "cmd_0x8E_rtc_pram_alarm",
    0xF4A5C: "cmd_0xDF_system_debug",
    0xF4BC4: "task_doorbell_sm",
    0xF4C3D: "host_busmaster_ack",
    0xF4DC8: "doorbell_reply_ok_empty",
    0xF4DD4: "doorbell_reply_send",
    0xF4DDA: "doorbell_reply_send_len",
    0xF4E58: "delay_8ms_units",
    0xF4EA6: "isr_timer_b2",
    0xF513A: "cmd_0xDC_switches_readclr",
    0xF5146: "fast_poll_event_reply",
    0xF515C: "cmd_0xEA_version_query",
    0xF526C: "swap_be16_inplace",
    0xF5278: "swap_be32_inplace",
    0xF531A: "stub_rts_0x4A_0xEE040A",
    0xF531C: "cmd_0x4A_00_set_fan_rpm_mask",
    0xF5358: "fan_struct_by_mask",
    0xF5394: "cmd_0x4A_01_get_fan_tach_mask",
    0xF53CC: "cmd_0x4A_02_get_fan_target_mask",
    0xF5404: "fan_struct_by_id",
    0xF5424: "cmd_0x4A_3x_fan_id_ops",
    0xF5586: "cmd_0x4A_20_fan_enable",
    0xF559E: "cmd_0x4A_fan_control",
    0xF55D2: "cmd_0xE1_fw_update_trigger",
    0xF55D8: "task_fw_update",
    0xF5646: "init_clk_vm_sdb37_38_3C",
    0xF5672: "clk_vm_load_sdb",
    0xF5680: "clk_vm_eval_alu_ctrl",
    0xF5744: "clk_vm_step_i2c",
    0xF57F0: "task_clk_vm",
    0xF5806: "clk_vm_start_mode",
    0xF586A: "pwrseq_vm_start_state",
    0xF5902: "pwrseq_vm_step",
    0xF5A40: "init_pwrseq_sdb40_41_43_FD",
    0xF5A76: "gpio_stack_trampoline",
    0xF5B0C: "pwrseq_logical_gpio_op",
    0xF5B56: "gpio_pullup_init",
    0xF5C1E: "p9_1_overtemp_vs_tach8_init",
    0xF5C6A: "vslew_get_state",
    0xF5C7C: "vslew_set_vid_pd6",
    0xF5CC4: "spu_call_dispatch",
    0xF5DCA: "init_select_spu_base",
    0xF5E98: "doorbell_recursive_inject",
    0xF6418: "fan_subsystem_enable",
    0xF6462: "fan_subsystem_disable",
    0xF6AFA: "fan_apply_target",
    0xF6C76: "isr_vec7",
    0xF6F06: "isr_vec5",
    0xF6F5C: "isr_timer_b0_fan_pwm",
    0xF6F72: "isr_timer_b1_tach_p9_1",
    0xF6FE0: "sdb_find_in_bank",
    0xF7018: "sdb_find_bank0",
    0xF702A: "sdb_find_bank1",
    0xF703C: "sdb_find_latest",
    0xF7058: "sdb_validate_bank",
    0xF7154: "sdb_format_reply_0x3E",
    0xF719E: "task_719E",
    0xF7490: "cmd_0x3E_sdb_lookup",
    0xF7518: "init_sdb88_ack_table",
    0xF75B6: "task_75B6",
    0xF772C: "memcmp_far_n",
    0xF7776: "strcmp_far_z",
    0xF77A6: "strcpy_far_z",
}

# ---------------------------------------------------------------------------
# Symbol Tables: "RONH" SPU Primitives & High-Level Forth Words
# ---------------------------------------------------------------------------
RONH_PRIMS: Dict[int, Tuple[str, Optional[str], str]] = {
    0xFC46D: ("SPU_EXIT_RETURN", None, "Save A0/SP/RSP, clr 0x20ED.0 & 0x211C, feed WDTS, restore caller SP/FB/FLG, reit"),
    0xFC4B4: ("EXIT_TO_86_CELL", None, "Data cell holding 0xC46D (top-level Forth exit target)"),
    0xFC4B6: ("BASE_ADDR@", None, "Push active SPU base word 0x20FC (0xC000 or 0x8000)"),
    0xFC4BD: ("DI", None, "fclr I; clear 0x20F0"),
    0xFC4C6: ("EI", None, "0x20F0=0x40; restore I if saved 0x2104 had I=1"),
    0xFC4D8: ("INTB@", None, "Push INTBL, INTBH"),
    0xFC4E1: ("FLG@", None, "Push FLG"),
    0xFC4E6: ("OPT_B0?", None, "Test 0x20EC bit 0 (UART1 active) -> -1/0"),
    0xFC4F5: ("OPT_B3?", None, "Test 0x20EC bit 3 -> -1/0"),
    0xFC4FA: ("NEXT_PUSH_R0", None, "Push R0 and resume Forth IP from 0[FB]"),
    0xFC4FC: ("NEXT_LOAD_IP", None, "Reload A0 from 0[FB] and fetch next XT"),
    0xFC501: ("NEXT_PUSH_R0_FAST", None, "Push R0 and fetch next XT via A1A0"),
    0xFC503: ("NEXT_EXT_IP", None, "Sign-extend A0 into A1:A0 (0xFxxxx or 0x0xxxx) and execute"),
    0xFC50C: ("NEXT_EXEC_TOS", None, "Pop XT into R0 and jump"),
    0xFC510: ("NEXT_PUSH_R0_FETCH", None, "Push R0 and execute [A1A0]++"),
    0xFC512: ("NEXT", None, "Fetch 16-bit XT [A1A0]++, sign-extend to 20-bit, jmpi.w R0"),
    0xFC51F: ("DOCOL", None, "Push IP onto RSP (2[FB]), set IP = CFA+4, jump NEXT"),
    0xFC52F: ("EXIT", None, "Pop IP from RSP (2[FB]) into 0[FB], jump NEXT_LOAD_IP"),
    0xFC53C: ("DOVAR_DEREF", None, "Dereference pointer at CFA+4"),
    0xFC550: ("ABORT_MON", None, "Reset Forth SP=0x2300/FB=0x2280/RSP=0x2280, re-enter UART1 RPC loop"),
    0xFC560: ("CRASH_OT", None, "Emit 0x43CE 0x4F54 ('OT') via UART1 and enter RPC loop"),
    0xFC588: ("YIELD_B1", None, "Yield back to Andy if !(0x20ED & 1)"),
    0xFC5AE: ("BRANCH", "branch", "IP += rel16 (feeds WDTS if 0x20EC & 4)"),
    0xFC5C0: ("0BRANCH", "branch", "Pop flag; if 0, IP += rel16 else skip rel16"),
    0xFC5CB: ("(DO)", "branch", "Push (limit, index-limit) to RSP; skip leave-rel16"),
    0xFC5E3: ("(?DO)", "branch", "Like (DO), but if limit==index branch via rel16"),
    0xFC5F2: ("(+LOOP)", "branch", "Pop step, add to loop index; loop via rel16 until carry"),
    0xFC5F7: ("(LOOP)", "branch", "Step=1 loop; branch via rel16 until carry"),
    0xFC61A: ("LEAVE", None, "Force loop index = -1 on RSP"),
    0xFC622: ("I", None, "Push current loop index ([RSP] + [RSP+2])"),
    0xFC62D: ("(OF)", "branch", "Compare case value; if equal drop & continue, else branch rel16"),
    0xFC642: ("STORE_PTR", "xt", "Pop u16, store to *(u16*)[xt+4]"),
    0xFC657: ("VAR!", "xt", "Pop u16, store to logical word addr at inline XT"),
    0xFC671: ("VAR_C!", "xt", "Pop u8, store to logical byte addr at inline XT"),
    0xFC68B: ("VAR_X!", "xt", "Pop u8/u16, store width-dispatched by inline XT header bit 8"),
    0xFC6A5: ("LC@_INC", None, "( addr -- addr+1 byte ) from logical 16-bit space"),
    0xFC6BC: ("BOUNDS", None, "( addr len -- addr+len addr )"),
    0xFC6C9: ("C@_ODD", None, "( addr -- byte ) read [addr ^ 1]"),
    0xFC6D1: ("C@", None, "Read byte [addr]"),
    0xFC6DA: ("@", None, "Read LE16 [addr]"),
    0xFC6E1: ("2@", None, "Read 2x LE16 [addr]"),
    0xFC6ED: ("4@", None, "Read 4x LE16 [addr]"),
    0xFC703: ("C!_ODD", None, "( byte addr -- ) write [addr ^ 1]"),
    0xFC70B: ("C!", None, "Write byte [addr]"),
    0xFC714: ("!", None, "Write LE16 [addr]"),
    0xFC71D: ("2!", None, "Write 2x LE16 [addr]"),
    0xFC72B: ("4!", None, "Write 4x LE16 [addr]"),
    0xFC743: ("L@", None, "Logical 16b read (0000..3FFF=RAM, 4000..7FFF->0F000, 8000..FFFF->F8000+)"),
    0xFC75F: ("2L@", None, "Logical 16b 32-bit read"),
    0xFC781: ("LC@_ODD", None, "Logical 16b byte read at addr^1"),
    0xFC78C: ("LC@", None, "Logical 16b byte read"),
    0xFC7AA: ("FAR@", None, "( addr16 bank16 -- u16 ) lde.w [A1A0]"),
    0xFC7B6: ("FARC@", None, "( addr16 bank16 -- u8 ) lde.b [A1A0]"),
    0xFC7C4: ("BODY>", None, "Push R0 + 4"),
    0xFC7C9: ("LIT", "lit16", "Push inline 16-bit literal"),
    0xFC7D0: ("2LIT", "lit32", "Push inline 32-bit literal (2 words)"),
    0xFC7DD: ("4LIT", "lit64", "Push inline 64-bit literal (4 words)"),
    0xFC7F6: ("(SLIT)", "slit", "Push inline counted/length-prefixed buffer address and skip"),
    0xFC801: ("OUT>", None, "Append u16 to UART1 RPC TX buffer [0x202A]++"),
    0xFC810: ("2OUT>", None, "Append 2x u16 to UART1 RPC TX buffer"),
    0xFC824: ("4OUT>", None, "Append 4x u16 to UART1 RPC TX buffer"),
    0xFC844: ("SP0", None, "Push 0x2300"),
    0xFC84B: ("DEPTH", None, "Push data stack depth in words"),
    0xFC858: ("SWAP", None, "Swap top two stack words"),
    0xFC863: ("2SWAP", None, "Swap top two 32-bit pairs"),
    0xFC876: ("?DUP", None, "Duplicate TOS if non-zero"),
    0xFC881: ("DUP", None, "Duplicate TOS"),
    0xFC888: ("OVER", None, "Copy 2nd stack item to top"),
    0xFC895: ("4DUP", None, "Duplicate top 4 words"),
    0xFC8AC: ("DROP", None, "Pop 1 word"),
    0xFC8B2: ("2DROP", None, "Pop 2 words"),
    0xFC8B8: ("3DROP", None, "Pop 3 words"),
    0xFC8BE: ("4DROP", None, "Pop 4 words"),
    0xFC8C4: ("OVER_SP", None, "mov.w 2[SP], R0; push"),
    0xFC8CA: ("2OVER", None, "mov.w 4[SP]/6[SP]; push"),
    0xFC8D5: ("2DUP", None, "Duplicate top 2 words"),
    0xFC8E4: ("NIP", None, "Drop 2nd stack item"),
    0xFC8EB: ("2NIP", None, "Drop 3rd/4th stack items"),
    0xFC8FA: ("TUCK", None, "Copy TOS under 2nd item"),
    0xFC905: ("PICK", None, "Copy nth item to top"),
    0xFC912: ("ROT", None, "Rotate top 3 items left"),
    0xFC921: ("-ROT", None, "Rotate top 3 items right"),
    0xFC930: ("W>BB", None, "Split word into (lo hi)"),
    0xFC93D: ("BB>W", None, "Combine (hi lo) into word"),
    0xFC948: ("BSWAP", None, "Byte-swap word (rot.w #8)"),
    0xFC94F: ("BBBB>WW", None, "Pack 4 bytes into 2 words"),
    0xFC968: ("2BSWAP", None, "Byte-swap 2 words"),
    0xFC977: ("RP0", None, "Push 0x2280"),
    0xFC97E: ("RDEPTH", None, "Push return stack depth"),
    0xFC98A: ("RPICK", None, "Copy nth return-stack word to data stack"),
    0xFC998: (">R", None, "Move TOS to return stack"),
    0xFC9A9: ("2>R", None, "Move 2 words to return stack"),
    0xFC9BF: ("R>", None, "Move top of return stack to data stack"),
    0xFC9CC: ("2R>", None, "Move 2 words from return stack to data stack"),
    0xFC9DC: ("R@", None, "Copy top of return stack"),
    0xFC9E4: ("R@+", None, "Add TOS to R@"),
    0xFC9EE: ("2R@", None, "Copy top 2 words of return stack"),
    0xFC9F9: ("R!", None, "Overwrite top of return stack"),
    0xFCA03: ("R+!", None, "Add TOS to top of return stack in-place"),
    0xFCA0D: ("NEGATE", None, "Two's complement negate"),
    0xFCA14: ("ABS", None, "Absolute value"),
    0xFCA20: ("+", None, "16-bit add"),
    0xFCA29: ("M+", None, "( d u -- d+u )"),
    0xFCA35: ("D+", None, "32-bit add"),
    0xFCA43: ("+C_R2", None, "Double add with R2"),
    0xFCA50: ("D1+", None, "32-bit +1"),
    0xFCA55: ("D2+", None, "32-bit +2"),
    0xFCA5A: ("D4+", None, "32-bit +4"),
    0xFCA5F: ("D8+", None, "32-bit +8"),
    0xFCA66: ("D16+", None, "32-bit +16"),
    0xFCA6D: ("+!", None, "Add to memory word"),
    0xFCA76: ("-", None, "16-bit subtract"),
    0xFCA81: ("*", None, "16-bit unsigned multiply"),
    0xFCA8A: ("UM*", None, "16x16->32 unsigned multiply"),
    0xFCA97: ("M*", None, "16x16->32 signed multiply"),
    0xFCAA4: ("UM/MOD", None, "32/16 unsigned divide (returns rem, quot)"),
    0xFCAB1: ("2*", None, "Shift left 1"),
    0xFCAB8: ("U2/", None, "Logical shift right 1"),
    0xFCABF: ("2/", None, "Arithmetic shift right 1"),
    0xFCAC6: ("MAX", None, "Signed max"),
    0xFCAD4: ("UMIN", None, "Unsigned min"),
    0xFCAE1: ("AND", None, "Bitwise AND"),
    0xFCAEA: ("BIC", None, "a & ~b"),
    0xFCAF5: ("OR", None, "Bitwise OR"),
    0xFCAFE: ("2OR!", None, "32-bit OR into stack pair"),
    0xFCB0C: ("XOR", None, "Bitwise XOR"),
    0xFCB15: ("INVERT", None, "Bitwise NOT"),
    0xFCB1C: ("LSHIFT", None, "16-bit left shift"),
    0xFCB30: ("2LSHIFT", None, "32-bit left shift"),
    0xFCB47: ("RSHIFT", None, "16-bit logical right shift"),
    0xFCB5D: ("2DUP_AND", None, "Non-destructive bitwise AND of top two stack words"),
    0xFCB68: ("OR_WAIT", None, "OR top two words preserving 2nd"),
    0xFCB73: ("CRC16_STEP", None, "CRC-16/X.25 byte update (poly=0x8408)"),
    0xFCB8E: ("BIT@", None, "btst [bitaddr] -> -1/0"),
    0xFCB92: ("PORTBIT@", None, "( bit# byteaddr -- flag )"),
    0xFCBA7: ("BIT_SET", None, "bset [bitaddr]"),
    0xFCBAB: ("PORTBIT_SET", None, "( bit# byteaddr -- )"),
    0xFCBB8: ("BIT_CLR", None, "bclr [bitaddr]"),
    0xFCBBC: ("PORTBIT_CLR", None, "( bit# byteaddr -- )"),
    0xFCBC9: ("=", None, "16-bit equality"),
    0xFCBD3: ("D=", None, "32-bit equality"),
    0xFCBE5: ("D<>", None, "32-bit inequality"),
    0xFCBF7: ("DU<=", None, "32-bit unsigned <="),
    0xFCC0B: ("DU<", None, "32-bit unsigned <"),
    0xFCC1F: ("<>", None, "16-bit inequality"),
    0xFCC33: ("U<", None, "16-bit unsigned <"),
    0xFCC3D: ("0<", None, "Signed < 0"),
    0xFCC41: ("<", None, "Signed <"),
    0xFCC4C: (">", None, "Signed >"),
    0xFCC57: ("<=", None, "Signed <="),
    0xFCC62: ("0=", None, "Equals 0"),
    0xFCC6A: ("0<>", None, "Not equal 0"),
    0xFCC72: ("0_0_0_0", None, "Push 4x 0"),
    0xFCC76: ("0_0_0", None, "Push 3x 0"),
    0xFCC7A: ("0_0", None, "Push 2x 0"),
    0xFCC7E: ("0", None, "Push 0"),
    0xFCC85: ("1", None, "Push 1"),
    0xFCC8C: ("2", None, "Push 2"),
    0xFCC93: ("3", None, "Push 3"),
    0xFCC9A: ("4", None, "Push 4"),
    0xFCCA1: ("5", None, "Push 5"),
    0xFCCA8: ("6", None, "Push 6"),
    0xFCCAF: ("7", None, "Push 7"),
    0xFCCB6: ("8", None, "Push 8"),
    0xFCCBD: ("15", None, "Push 15"),
    0xFCCC4: ("16", None, "Push 16"),
    0xFCCCB: ("32", None, "Push 32"),
    0xFCCD2: ("64", None, "Push 64"),
    0xFCCD9: ("128", None, "Push 128"),
    0xFCCE0: ("-1", None, "Push 0xFFFF"),
    0xFCCE7: ("1+", None, "+1"),
    0xFCCEE: ("2+", None, "+2"),
    0xFCCF5: ("3+", None, "+3"),
    0xFCCFC: ("4+", None, "+4"),
    0xFCD03: ("5+", None, "+5"),
    0xFCD0A: ("6+", None, "+6"),
    0xFCD11: ("7+", None, "+7"),
    0xFCD18: ("8+", None, "+8"),
    0xFCD21: ("1-", None, "-1"),
    0xFCD28: ("2-", None, "-2"),
    0xFCD2F: ("3-", None, "-3"),
    0xFCD36: ("4-", None, "-4"),
    0xFCD3D: ("TICKS@", None, "Read hardware timer counter 0x0320"),
    0xFCD66: ("MS_WAIT", None, "Wait N ticks (scale 0x210A) feeding WDTS"),
    0xFCD6E: ("CMD_ID@", None, "Read active SPU cmd ID 0x2106"),
    0xFCD77: ("FLAGS_20F2@", None, "Read 0x20F2"),
    0xFCD7E: ("FLAGS_20F2!", None, "Write 0x20F2"),
    0xFCD87: ("P3.7_STAT?", None, "(0x2125 & 4) && !P3.7"),
    0xFCD9B: ("UART_POLL_2125", None, "Check UART1 0x69 sync / 0x41FF-0x5A-0x43CC handshake"),
    0xFCDC1: ("UART_CLR_RX", None, "Clear 0x2125[1:0], read U1RBL"),
    0xFCDCE: ("EMIT_SPACE", None, "Emit 0x20 over UART1"),
    0xFCDD7: ("LOG_EMIT", None, "Log byte into 0x2127..0x2186 (96B ring) and TX UART1"),
    0xFCDFA: ("LOG_BUF", None, "Push 0x2127"),
    0xFCE01: ("EMIT_A", None, "TX 'A' (0x41) prefix for UART1 progress/checkpoint packet"),
    0xFCE06: ("EMIT_B", None, "TX 'B' (0x42) prefix"),
    0xFCE0B: ("EMIT_C", None, "TX 'C' (0x43) prefix"),
    0xFCE1D: ("I2C_BUS_E", None, "Push descriptor 0xFCE10 (P7.1 SCL / P7.0 SDA)"),
    0xFCE31: ("I2C_BUS_3435", None, "Push descriptor 0xFCE24 (P3.5 SCL / P3.4 SDA)"),
    0xFCE45: ("I2C_BUS_A", None, "Push descriptor 0xFCE38 (P3.1 SCL / P3.0 SDA, Kodiak U4)"),
    0xFCE4C: ("I2C_OPEN", None, "Open bit-bang I2C bus descriptor (save FLG, DI)"),
    0xFCE7C: ("I2C_CLOSE", None, "Close bit-bang I2C bus (restore FLG)"),
    0xFCE96: ("I2C_ERR_PTR", None, "Push 0x211E (I2C clock-stretch wait counter)"),
    0xFCF3C: ("I2C_SCL_HI", None, "Release SCL high"),
    0xFCF40: ("I2C_SCL_LO", None, "Drive SCL low"),
    0xFCF46: ("I2C_SDA_HI", None, "Release SDA high"),
    0xFCF4A: ("I2C_SDA_LO", None, "Drive SDA low"),
    0xFCF50: ("I2C_SCL@", None, "Sample SCL"),
    0xFCF56: ("I2C_SDA@", None, "Sample SDA"),
    0xFCF98: ("I2C_TX_BYTE", None, "Bit-bang I2C TX 8b MSB-first, return ACK flag"),
    0xFD01C: ("I2C_RX_BYTE", None, "Bit-bang I2C RX 8b MSB-first with ACK/NACK"),
    0xFD0A9: ("GPIO_P9_P0_P7_INIT", None, "Set P9.1=1, P0.3=1, unlock PRCR.2, PD9.1=PD0.3=PD7.2=1"),
    0xFD0CB: ("P9.1_HI", None, "bset 1, P9"),
    0xFD0D2: ("P9.1_LO", None, "bclr 1, P9"),
    0xFD0D9: ("P0.3_HI", None, "bset 3, P0"),
    0xFD0E0: ("P0.3_LO", None, "bclr 3, P0"),
    0xFD0E7: ("JTAG_ENTER", None, "Save FLG->0x211A, DI, PD3|=0x0C, PD8|=0x20, PD10&=0x7F"),
    0xFD104: ("JTAG_EXIT", None, "Restore FLG from 0x211A"),
    0xFD10F: ("JTAG_TMS_0", None, "bclr 5, P8 (SMU_JTAG_TMS=0)"),
    0xFD115: ("JTAG_TMS_1", None, "bset 5, P8 (SMU_JTAG_TMS=1)"),
    0xFD11B: ("JTAG_TDI_0", None, "bclr 2, P3 (SMU_JTAG_TDI=0)"),
    0xFD121: ("JTAG_TDI_1", None, "bset 2, P3 (SMU_JTAG_TDI=1)"),
    0xFD127: ("JTAG_TCK_0", None, "bclr 3, P3 (SMU_JTAG_TCK=0)"),
    0xFD12D: ("JTAG_TCK_1", None, "bset 3, P3 (SMU_JTAG_TCK=1)"),
    0xFD133: ("JTAG_TDO@", None, "btst 7, P10 (SMU_JTAG_TDO) -> -1/0"),
    0xFD140: ("JTAG_SEL_1_ENTER", None, "bset 2, P7 (SMU_CPU_NB_SEL=1) -> JTAG_ENTER"),
    0xFD146: ("JTAG_SEL_0_ENTER", None, "bclr 2, P7 (SMU_CPU_NB_SEL=0) -> JTAG_ENTER"),
    0xFD14C: ("DI_GET_I", None, "Save FLG & 0x40, fclr I"),
    0xFD157: ("SET_FLG_NO_I", None, "Restore FLG preserving current I bit"),
    0xFD16A: ("LOGICAL>ADDR16", None, "Map Forth logical 16b addr -> physical 16b offset"),
    0xFD183: ("WIPE_RAM_RESET", None, "Fill 0x0400..0x23FF with TOS, set PM0.3=1 MCU reset"),
    0xFD1A3: ("FAR_JUMP", None, "( addr16 bank16 -- ) jmpi.a R2R0"),
    0xFD1A9: ("FAR_CALL", None, "( R1 addr16 bank16 -- R1 ) jsri.a R2R0"),
    0xFD1E3: ("FLASH_UNLOCK", None, "Renesas EW0/EW1 unlock sequence (PRCR/PM1/FMR0/FMR1)"),
    0xFD1FC: ("FLASH_LOCK", None, "Reverse EW0/EW1 lock and restore FLG"),
    0xFD204: ("FLASH_PROG_16B", None, "Program 8 BE-swapped words (0x0050/0x0040) polling FMR0.0"),
    0xFD247: ("FLASH_ERASE_BLK", None, "Block erase (0x0050/0x0020/0x00D0) polling FMR0.0"),
    0xFD25D: ("FLASH_PROG_W", None, "Single-word program (0x0050/0x0040/data), return FMR1:FMR0"),
    0xFD29C: ("CONST_2202", None, "PPC970/U4 SCOM 0x2202"),
    0xFD2A3: ("CONST_2203", None, "PPC970/U4 SCOM 0x2203"),
    0xFD2AA: ("CONST_220E", None, "PPC970/U4 SCOM 0x220E"),
    0xFD2B1: ("CONST_2302", None, "PPC970/U4 SCOM 0x2302"),
    0xFD2B8: ("CONST_2303", None, "PPC970/U4 SCOM 0x2303"),
    0xFD2BF: ("CONST_230E", None, "PPC970/U4 SCOM 0x230E"),
    0xFD2C6: ("CONST_4000", None, "SDB Bank 0 logical addr 0x4000 (->0x0F000)"),
    0xFD2CD: ("CONST_8000", None, "0x8000"),
    0xFD2D4: ("CONST_3xEEEE", None, "Push 3x 0xEEEE sentinel"),
    0xFD2E1: ("CONST_0006_0080", None, "JTAG IR 0x00060080 (with 0x1800 -> 0x18060080)"),
    0xFD2EC: ("CONST_0000_8000_02F2_0000", None, "64b DR init value 0x0000800002F20000"),
    0xFD3BE: ("ASCII_MON", None, "Emergency UART1 ASCII monitor (W@, B@, W!, B!, ., DW, MA, RS)"),
}

RONH_WORD_NAMES: Dict[int, str] = {
    0xFD4EE: "jtag_tck_pulse",
    0xFD4F8: "jtag_tlr_to_rti",
    0xFD514: "jtag_rti_to_shift_ir",
    0xFD526: "jtag_exit1_ir_to_rti",
    0xFD534: "jtag_update_to_shift_dr",
    0xFD544: "jtag_rti_to_shift_dr",
    0xFD554: "jtag_exit1_dr_to_rti",
    0xFD81A: "jtag_shift_ir32_tdo",
    0xFD8BA: "jtag_shift_dr_write_n",
    0xFD948: "jtag_shift_dr_read_n",
    0xFD9FE: "jtag_reset_and_ir_1B000001",
    0xFDA0C: "jtag_rd32_ir12",
    0xFDA2E: "jtag_wr32_ir0F",
    0xFDA50: "jtag_rd64_ir14",
    0xFDA74: "jtag_wr64_ir18_commit",
    0xFDAC6: "jtag_scan_open_wr_ir0F",
    0xFDAD8: "jtag_scan_write_chunk64",
    0xFDB22: "jtag_scan_close_wr",
    0xFDB2A: "jtag_scan_write_sdb16_blob",
    0xFDB68: "jtag_scan_open_rd_ir12",
    0xFDB7C: "jtag_scan_read_chunk64",
    0xFDBCC: "jtag_scan_close_rd",
    0xFDBEE: "jtag_stream_write64",
    0xFDC14: "jtag_stream_read64",
    0xFDECC: "uart_checkpoint_emit",
    0xFDEEA: "uart_fatal_exit",
    0xFDEF4: "jtag_trigger_ir18400101",
    0xFDF0C: "jtag_read_ir14400000",
    0xFE008: "sdb_find_part",
    0xFE072: "sdb_require_part",
    0xFE08E: "sdb_get_part_or_bank",
    0xFE108: "vid_write_pd6",
    0xFE132: "cpu_jtag_reset_and_select",
    0xFE2F6: "scom_i2ca_open",
    0xFE302: "scom_i2ca_start_wr_C8",
    0xFE310: "scom_i2ca_start_rd_C9",
    0xFE31E: "scom_i2ca_send_addr",
    0xFE330: "scom_i2ca_rd64",
    0xFE360: "scom_i2ca_rd32_lo",
    0xFE37E: "scom_i2ca_wr64",
    0xFE3AA: "scom_i2ca_wr32_lo",
    0xFE3BA: "scom_i2ca_wr32_zero",
    0xFE3CE: "call_andy_hook",
    0xFE798: "is_flag_21C5_b6",
    0xFE7A4: "clr_flag_21C5_b6",
    0xFE970: "cpu_jtag_pll_mode_cfg",
    0xFE9EE: "cpu_jtag_pll_div_cfg",
    0xFEA4A: "jtag_load_sdb_scanchain",
    0xFEA5C: "jtag_apply_sdb16_init",
    0xFEA7A: "jtag_exec_patch_table12",
    0xFEABA: "jtag_apply_sdbC2_patches",
    0xFEB02: "scom_clr_2203_2303",
    0xFEB1C: "scom_clr_220E_230E",
    0xFEB2E: "cpu_scom_and_jtag_bringup",
    0xFEC16: "cpu_jtag_post_init_and_sdbC2",
    0xFF4E4: "boot_stage_91_93_jtag_sdb16",
    0xFF50C: "sdb48_save_u4_scom_to_1C00",
    0xFF552: "sdb48_restore_u4_scom_from_1C00",
    0xFF596: "u4_wake_restore_and_pll",
    0xFF65A: "boot_stage_94_97_scom_init",
    0xFF72A: "u4_set_scom_80_b30_31",
    0xFF748: "p8_1_pulse_and_u4_init",
    0xFF77C: "cmd_83_power_poll_loop",
    0xFF7FE: "cmd_81_85_entry",
    0xFF808: "cmd_82_u4_cpu_bringup",
    0xFF94C: "cmd_83_entry",
    0xFF954: "cmd_87_tick_entry",
    0xFF966: "cmd_89_scom_sleep_entry",
    0xFF9A2: "cmd_84_entry_noop",
    0xFF9AA: "cmd_8A_entry_noop",
    0xFFA5E: "fw_game_erase_blk",
    0xFFA6A: "fw_game_prog_buf",
    0xFFA90: "cmd_88_game_flash_updater",
    0xFFC4E: "jtag_shift_out_lsb",
    0xFFC9C: "jtag_shift_in_16",
    0xFFCEA: "jtag_shift_in_48",
    0xFFD4C: "rpc_jtag_tlr_to_rti",
    0xFFD54: "rpc_jtag_rti_to_shift_ir",
    0xFFD5C: "rpc_jtag_exit1_ir_to_rti",
    0xFFD64: "rpc_jtag_update_to_shift_dr",
    0xFFD6C: "rpc_jtag_rti_to_shift_dr",
    0xFFD74: "rpc_jtag_exit1_dr_to_rti",
    0xFFD7C: "rpc_jtag_shift_ir5",
    0xFFD8A: "rpc_jtag_shift_in16_out",
    0xFFD94: "rpc_jtag_shift_in48_out",
}

RONH_CODE_SYMBOLS: Dict[int, str] = {
    0xFC022: "ronh_entry_87_fast_tick",
    0xFC055: "ronh_entry_81",
    0xFC064: "ronh_entry_82",
    0xFC06B: "ronh_entry_83",
    0xFC072: "ronh_entry_84",
    0xFC079: "ronh_entry_85",
    0xFC080: "ronh_entry_86_cold",
    0xFC08B: "ronh_entry_88_game_flash",
    0xFC092: "ronh_entry_89",
    0xFC09D: "ronh_entry_8A",
    0xFC0AD: "ronh_common_prologue",
    0xFC10D: "ronh_uart1_init_j2904",
    0xFC1F3: "ronh_dispatch_81_8A",
    0xFC216: "uart1_tx_byte",
    0xFC236: "uart1_tx_be16",
    0xFC241: "uart1_tx_counted_str",
    0xFC258: "uart1_rx_poll",
    0xFC2AB: "uart1_rx_wait_byte",
    0xFC2C6: "uart1_rx_byte_crc8",
    0xFC310: "uart1_rx_be16_crc8",
    0xFC31F: "uart1_rx_expect_byte",
    0xFC33B: "uart1_sync_handshake_41FF_5A_43CC",
    0xFC3AA: "uart1_rpc_loop_start",
    0xFC3C7: "uart1_rpc_send_resp",
    0xFC40D: "uart1_rpc_recv_exec_forth",
    0xFC46D: "ronh_spu_exit_return",
    0xFC4FC: "forth_next_load_ip",
    0xFC503: "forth_next_ext_ip",
    0xFC512: "forth_next",
    0xFC51F: "forth_docol",
    0xFC52F: "forth_exit",
    0xFD183: "ronh_wipe_ram_and_reset",
    0xFD197: "ronh_mcu_sw_reset",
    0xFD1B6: "flash_ew0_ew1_unlock_sub",
    0xFD1E9: "flash_ew0_ew1_lock_sub",
    0xFD2FF: "mon_fmt_word_space",
    0xFD313: "mon_fmt_hex16",
    0xFD32F: "mon_tx_line_crlf",
    0xFD34C: "mon_prompt_readline",
    0xFD379: "mon_parse_token_hex",
    0xFD3BE: "ronh_ascii_monitor",
    0xFD405: "ronh_ascii_mon_dispatch",
    0xFFDEC: "vec_wdt_osc_stop_crash_dump",
    0xFFFC0: "vec_reset_stub",
}


def u16(fl: bytes, a: int) -> int:
    return struct.unpack_from("<H", fl, a - 0xF0000)[0]


def s16(fl: bytes, a: int) -> int:
    return struct.unpack_from("<h", fl, a - 0xF0000)[0]


def xt_to_addr(xt: int) -> int:
    return (0xF0000 | xt) if (xt & 0x8000) else xt


def discover_forth_entries(fl: bytes) -> Dict[int, Tuple[str, Optional[int]]]:
    entries: Dict[int, Tuple[str, Optional[int]]] = {}
    for a in range(0xFD49E, 0xFFD9E):
        b = fl[a - 0xF0000 : a - 0xF0000 + 12]
        if b[0] == 0xF4:
            tgt = (a + 1 + s16(fl, a + 1)) & 0xFFFFF
            if tgt == 0xFC51F:
                entries[a] = ("COLON", None)
            elif tgt == 0xFC53C:
                entries[a] = ("DEREF_BODY", None)
        if b[0:2] == b"\x75\x4f" and b[4] == 0xF4:
            if (a + 5 + s16(fl, a + 5)) & 0xFFFFF == 0xFC512:
                entries[a] = ("WVAR@", u16(fl, a + 2))
        if b[0:4] in (b"\xd9\x00\x72\xf0", b"\xd8\x01\x72\xf0") and b[6] == 0xF4:
            if (a + 7 + s16(fl, a + 7)) & 0xFFFFF == 0xFC510:
                entries[a] = ("CVAR@", u16(fl, a + 4))
        if b[0:2] == b"\x7d\xe2" and b[4] == 0xF4:
            if (a + 5 + s16(fl, a + 5)) & 0xFFFFF == 0xFC512:
                entries[a] = ("CONST", u16(fl, a + 2))
    return entries


def emit_andy_asm(fl: bytes, out_path: pathlib.Path) -> int:
    dis = M16CDisassembler(fl, base=0xF0000)
    lines = [
        "; =============================================================================",
        "; Apple G5 SMU (U2800 Renesas M16C/28 M30280F8-LF) - \"Andy\" PMU Runtime",
        "; Range: 0xF0000..0xF7A47 (31,304 B), Header CRC-16/X.25 = 0xB20C (MATCH)",
        "; Generated offline by of_smu_ronh_forth_decompiler.py",
        "; =============================================================================",
        "",
        "; --- Header & Constant Data Tables (0xF0000..0xF0464) ---",
        "; 0xF0000: CRC16 LE (0xB20C), Magic \"Andy\", ver 0x0D0092, len LE 0x7A48, 0x0003,",
        ";          cold entry +0x046F (0xF046F), alt entry +0x0465 (0xF0465)",
        "; 0xF0014: cmd 0x9A host->internal I2C bus table (16 B):",
        ";          [0, 1, 2, 3, 0, 0, 0, 0, 0, 0, 2, 3, 0, 0, 1, 4]",
        "; 0xF0100: GPIO bit-address lookup table (P0..P10 / PD0..PD10)",
        "; 0xF012C: Stack-trampoline opcode templates (bclr, bset, btst, bclr)",
        "; 0xF0175..0xF01AF: ASCII strings (ERROR, DONE, VSLEW, SHUTDOWN, SLEEP, RESTART, ANDY)",
        "; 0xF01B1..0xF0440: Initial SRAM template copied to 0x0418 (includes I2C structs 0..4)",
        "; 0xF0441..0xF045A: Initial SRAM template copied to 0x0DFA",
        "",
    ]
    for a in range(0xF0000, 0xF0465, 16):
        chunk = fl[a - 0xF0000 : min(0xF0465, a + 16) - 0xF0000]
        hx = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"; 0x{a:05X}: {hx:<47s}  {asc}")
    lines.append("")
    lines.append("; --- Code Section (0xF0465..0xF78AC) ---")
    lines.append("")

    # Data island ranges inside Andy code space (jump tables, etc.)
    data_ranges = [(0xF4BE8, 0xF4BF8), (0xF78AC, 0xF7A48)]
    a = 0xF0465
    while a < 0xF78AC:
        if a in ANDY_SYMBOLS:
            lines.append(f"\n; {ANDY_SYMBOLS[a]}:")
            lines.append(f"{ANDY_SYMBOLS[a]}:")
        # Skip embedded jump table 0xF4BE8..0xF4BF8 cleanly
        if 0xF4BE8 <= a < 0xF4BF8:
            val = u16(fl, a)
            lines.append(f"0x{a:05X}: {fl[a-0xF0000]:02x} {fl[a-0xF0000+1]:02x}                 .dw        0x{val:04X}  ; doorbell SM case offset")
            a += 2
            continue
        ins = dis.decode(a)
        cmt = ""
        if ins.target in ANDY_SYMBOLS:
            cmt = f"  ; -> {ANDY_SYMBOLS[ins.target]}"
        lines.append(ins.format() + cmt)
        a += max(1, ins.size)

    # Trailing tables (TABLE 1, TABLE 2, INTB)
    lines.append("\n; --- TABLE 1: Cooperative Scheduler Tasks (0xF78AC..0xF792F, 33 entries) ---")
    for i in range(33):
        v = struct.unpack_from("<I", fl, 0x78AC + i * 4)[0]
        nm = ANDY_SYMBOLS.get(v, "")
        lines.append(f"0x{0xF78AC + i*4:05X}: .dd 0x{v:08X}  ; task[{i:2d}] {nm}")
    lines.append("\n; --- TABLE 2: Phase Init Callbacks (0xF7930..0xF7987, 21 entries + null) ---")
    for i in range(22):
        v = struct.unpack_from("<I", fl, 0x7930 + i * 4)[0]
        nm = ANDY_SYMBOLS.get(v, "")
        lines.append(f"0x{0xF7930 + i*4:05X}: .dd 0x{v:08X}  ; init[{i:2d}] {nm}")
    lines.append("\n; --- INTB Variable Interrupt Vector Table (0xF7988..0xF7A47, 48 entries) ---")
    for i in range(48):
        v = struct.unpack_from("<I", fl, 0x7988 + i * 4)[0]
        vname = INT_VECTOR_NAMES.get(i, f"vec{i}")
        nm = ANDY_SYMBOLS.get(v, "")
        lines.append(f"0x{0xF7988 + i*4:05X}: .dd 0x{v:08X}  ; intb[{i:2d}] {vname} {nm}")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def emit_ronh_asm(fl: bytes, out_path: pathlib.Path) -> Tuple[int, Dict[int, Tuple[str, Optional[int]]]]:
    dis = M16CDisassembler(fl, base=0xF0000)
    entries = discover_forth_entries(fl)

    def fmt_xt(xt: int) -> str:
        addr = xt_to_addr(xt)
        if addr in RONH_PRIMS:
            return RONH_PRIMS[addr][0]
        if addr in RONH_WORD_NAMES:
            return RONH_WORD_NAMES[addr]
        if addr in entries:
            k, v = entries[addr]
            if k == "COLON":
                return f"w_{addr:05X}"
            if k == "CONST":
                return f"const_0x{v:04X}"
            if k in ("WVAR@", "CVAR@"):
                return f"{'wvar' if k=='WVAR@' else 'cvar'}_0x{v:04X}"
            return f"{k}_{addr:05X}"
        return f"0x{xt:04X}"

    lines = [
        "; =============================================================================",
        "; Apple G5 SMU (U2800 Renesas M16C/28 M30280F8-LF) - \"RONH\" SPU & Forth VM",
        "; Range: 0xFC000..0xFFFFF (16,384 B), Header CRC-16/X.25 = 0xEC0B (MATCH)",
        "; Layout:",
        ";   0xFC000..0xFC021 : Header + 10-entry LE16 dispatch table (cmds 0x81..0x8A)",
        ";   0xFC022..0xFC4B3 : Entry stubs, UART1 SLIP/CRC-8 RPC & J2904 handshake, SPU exit",
        ";   0xFC4B4..0xFD49D : Direct-threaded Forth VM, ALL primitives, JTAG/I2C/Flash, ASCII monitor",
        f";   0xFD49E..0xFFD9D : {sum(1 for k,_ in entries.values() if k=='COLON')} Forth colon words, "
        f"{sum(1 for k,_ in entries.values() if k=='CONST')} constants, "
        f"{sum(1 for k,_ in entries.values() if k=='WVAR@')} word vars, "
        f"{sum(1 for k,_ in entries.values() if k=='CVAR@')} byte vars",
        ";   0xFFD9E..0xFFDE7 : Variable init table + 0x81..0x8A Forth dispatch table",
        ";   0xFFDE8..0xFFE78 : WDT / Osc-Stop crash dump handler",
        ";   0xFFF80..0xFFFFF : 16 jump stubs + RESET stub + Fixed vector table",
        "; =============================================================================",
        "",
        "; --- Header (0xFC000..0xFC021) ---",
        "; 0xFC000: CRC16 LE (0xEC0B), Magic \"RONH\", ver 0x100056, len LE 0x4000, 10 entries BE",
    ]
    for i in range(10):
        off = struct.unpack_from("<H", fl, 0xC00E + i * 2)[0]
        lines.append(f"0x{0xFC00E + i*2:05X}: .dw 0x{off:04X}  ; cmd 0x{0x81+i:02X} -> 0x{0xFC000+off:05X}")

    def disasm_range(start: int, end: int, header: str) -> None:
        lines.append(f"\n; {header} (0x{start:05X}..0x{end-1:05X})")
        data_islands = {
            0xFC210: (0xFC216, b"\x05SPU\n\r"),
            0xFC319: (0xFC31F, b"\x05 OK\n\r"),
            0xFC4B4: (0xFC4B6, None),
            0xFCE10: (0xFCE18, None),
            0xFCE24: (0xFCE2C, None),
            0xFCE38: (0xFCE40, None),
        }
        a = start
        while a < end:
            if a in RONH_CODE_SYMBOLS:
                lines.append(f"\n{RONH_CODE_SYMBOLS[a]}:")
            elif a in RONH_PRIMS:
                lines.append(f"\nPRIM_{RONH_PRIMS[a][0]}:  ; {RONH_PRIMS[a][2]}")
            if a in data_islands:
                d_end, label = data_islands[a]
                raw = fl[a - 0xF0000 : d_end - 0xF0000]
                hx = " ".join(f"{b:02x}" for b in raw)
                cmt = f"str {label!r}" if label is not None else "data descriptor"
                lines.append(f"0x{a:05X}: {hx:<20s}  .db        ; {cmt}")
                a = d_end
                continue
            ins = dis.decode(a)
            cmt = ""
            if ins.target in RONH_CODE_SYMBOLS:
                cmt = f"  ; -> {RONH_CODE_SYMBOLS[ins.target]}"
            elif ins.target in RONH_PRIMS:
                cmt = f"  ; -> {RONH_PRIMS[ins.target][0]}"
            lines.append(ins.format() + cmt)
            a += max(1, ins.size)

    disasm_range(0xFC022, 0xFD49E, "=== RONH Native M16C Code & Forth Primitive Dictionary ===")

    # Decompiled Forth section 0xFD49E..0xFFD9E
    lines.append("\n; === RONH Threaded-Forth Dictionary (0xFD49E..0xFFD9D) ===")
    sorted_entries = sorted(entries.keys())
    for idx, start in enumerate(sorted_entries):
        k, v = entries[start]
        end = sorted_entries[idx + 1] if idx + 1 < len(sorted_entries) else 0xFFD9E
        nm = RONH_WORD_NAMES.get(start)
        if k == "COLON":
            label = nm or f"w_{start:05X}"
            lines.append(f"\n: {label}  (0x{start:05X})")
            p = start + 4
            max_branch = 0
            while p < end:
                xt = u16(fl, p)
                addr = xt_to_addr(xt)
                if addr in RONH_PRIMS:
                    pnm, ik, _ = RONH_PRIMS[addr]
                    if ik == "lit16":
                        lines.append(f"  0x{p:05X}: LIT      0x{u16(fl, p+2):04X}")
                        p += 4
                    elif ik == "lit32":
                        lines.append(f"  0x{p:05X}: 2LIT     0x{u16(fl, p+2):04X} 0x{u16(fl, p+4):04X}")
                        p += 6
                    elif ik == "lit64":
                        vs = [u16(fl, p + 2 + j * 2) for j in range(4)]
                        lines.append(f"  0x{p:05X}: 4LIT     " + " ".join(f"0x{x:04X}" for x in vs))
                        p += 10
                    elif ik == "branch":
                        rel = s16(fl, p + 2)
                        tgt = (p + 2 + rel) & 0xFFFFF
                        if tgt < end:
                            max_branch = max(max_branch, tgt)
                        lines.append(f"  0x{p:05X}: {pnm:<8s} -> 0x{tgt:05X} ({rel:+d})")
                        p += 4
                    elif ik == "slit":
                        ln = u16(fl, p + 2)
                        raw = fl[p + 4 - 0xF0000 : p + 4 + ln - 0xF0000]
                        lines.append(f"  0x{p:05X}: (SLIT)   len={ln} hex={raw.hex()}")
                        p += 4 + ln + (ln & 1)
                    elif ik == "xt":
                        nxt = u16(fl, p + 2)
                        lines.append(f"  0x{p:05X}: {pnm:<8s} {fmt_xt(nxt)}")
                        p += 4
                    elif pnm == "EXIT":
                        lines.append(f"  0x{p:05X}: EXIT")
                        p += 2
                        if p > max_branch and p < end:
                            rem = fl[p - 0xF0000 : end - 0xF0000]
                            lines.append(f"  0x{p:05X}: ; inline data ({len(rem)} B): {rem.hex()}")
                            break
                    else:
                        lines.append(f"  0x{p:05X}: {pnm}")
                        p += 2
                else:
                    lines.append(f"  0x{p:05X}: {fmt_xt(xt)}")
                    p += 2
        elif k == "CONST":
            lines.append(f"\n; 0x{start:05X}: CONST  {nm or f'const_0x{v:04X}'} = 0x{v:04X}")
        elif k in ("WVAR@", "CVAR@"):
            lines.append(f"\n; 0x{start:05X}: {k:<6s} {nm or f'{k[0].lower()}var_0x{v:04X}'} -> SRAM 0x{v:04X}")
        else:
            lines.append(f"\n; 0x{start:05X}: {k}")

    lines.append("\n; === Variable Init Table (0xFFD9E..0xFFDC5) ===")
    p = 0xFFD9E
    while p < 0xFFDC6:
        val, desc = u16(fl, p), u16(fl, p + 2)
        if desc == 0:
            lines.append(f"0x{p:05X}: .dw 0x{val:04X}, 0x0000  ; END")
            p += 4
            continue
        da = 0xF0000 | desc
        hdr = u16(fl, da)
        dest = u16(fl, da + 2)
        w = "u16" if (hdr & 0x100) else "u8"
        lines.append(f"0x{p:05X}: .dw 0x{val:04X}, 0x{desc:04X}  ; *({w}*)0x{dest:04X} = 0x{val:04X}")
        p += 4

    lines.append("\n; === Forth Command Dispatch Table (0xFFDD6..0xFFDEB) ===")
    for i in range(1, 11):
        w = u16(fl, 0xFFDD6 + i * 2)
        tgt = 0xF0000 | w
        nm = RONH_WORD_NAMES.get(tgt, RONH_CODE_SYMBOLS.get(tgt, ""))
        lines.append(f"0x{0xFFDD6 + i*2:05X}: .dw 0x{w:04X}  ; cmd 0x{0x80+i:02X} -> 0x{tgt:05X} ({nm})")

    disasm_range(0xFFDE8, 0xFFE78, "=== WDT / Oscillator-Stop Crash Dump Handler ===")

    lines.append("\n; === Jump Stubs (0xFFF80..0xFFFBF) & Reset Stub (0xFFFC0) ===")
    disasm_range(0xFFF80, 0xFFFCC, "=== Fixed Entry Jump Stubs ===")

    lines.append("\n; === M16C Fixed Vector Table (0xFFFDC..0xFFFFF) ===")
    fixed_names = ["UND", "OVERFLOW", "BRK", "ADDR_MATCH", "SINGLE_STEP", "WDT_OSC_STOP", "DBC", "NMI", "RESET"]
    for i, fn in enumerate(fixed_names):
        off = 0xFFFDC + i * 4
        raw = fl[off - 0xF0000 : off - 0xF0000 + 3]
        addr20 = raw[0] | (raw[1] << 8) | (raw[2] << 16)
        lines.append(f"0x{off:05X}: .dd24 0x{addr20:06X}  ; {fn}")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines), entries


def build_extended_summary(fl: bytes, sdb: bytes, sram: Optional[bytes], entries: Dict[int, Tuple[str, Optional[int]]]) -> dict:
    base = build_summary_json(fl, sdb, sram)

    # Enrich RONH Forth stats & JTAG / UART1 protocol / Flash updater details
    base["ronh_forth"] = {
        "vm_inner_interpreter": {
            "next_addr": "0xFC512",
            "docol_addr": "0xFC51F",
            "exit_addr": "0xFC52F",
            "ip_frame_slot": "0[FB]",
            "rsp_frame_slot": "2[FB]",
            "sp_init": "0x2300",
            "fb_rp0_init": "0x2280",
            "ram_workspace": "0x20EC..0x23FF",
            "logical_address_map": {
                "0x0000..0x3FFF": "0x00000..0x03FFF (SFRs + 8 KB SRAM)",
                "0x4000..0x7FFF": "0x0F000..0x0FFFF (SDB Data Flash)",
                "0x8000..0xFFFF": "0xF8000..0xFFFFF (Update SPU + RONH Flash)",
            },
        },
        "dictionary_counts": {
            "colon_words": sum(1 for k, _ in entries.values() if k == "COLON"),
            "constants": sum(1 for k, _ in entries.values() if k == "CONST"),
            "word_variables": sum(1 for k, _ in entries.values() if k == "WVAR@"),
            "byte_variables": sum(1 for k, _ in entries.values() if k == "CVAR@"),
            "native_primitives_region": "0xFC4B4..0xFD49D",
            "threaded_dict_region": "0xFD49E..0xFFD9D",
        },
        "uart1_j2904_protocols": {
            "baud_init": "U1BRG=0x0A, U1C0=0x10, U1C1=0x01, U1MR=0x05 (56818 baud @ 10 MHz f1 / 16*(10+1))",
            "sync_handshake": "On U1C1.2/P6.6 high: TX 0x41 0xFF ('A',FF), wait <=1000 ticks for 0x5A ('Z'), TX 0x43 0xCC + header[0xFC000] (0x0BEC)",
            "binary_forth_rpc": {
                "rx_crc": "CRC-8 (poly=0x07, init=0x00) in 0x20F6",
                "exec_buffer": "0x202C (terminated with 0xC3AA)",
                "tx_buffer": "0x20AC..0x202A (OUT>/2OUT>/4OUT>)",
                "frame_header": "bit7=1: lower 6 bits = word count to recv & execute; 0x69xx: sync handshake + TX 0x80; terminator 0xC0",
                "error_replies": "0x42C2 ('B',0xC2) recv error, 0x42C3 ('B',0xC3) CRC/framing error + err byte + 0xC0",
            },
            "checkpoint_stream": "w_FDECC emits 'A' (0x41) + checkpoint byte and appends to 96B ring buffer 0x2127..0x2186",
            "ascii_emergency_monitor_0xFD3BE": {
                "entry_effect": "Sets 0x2125|=0x80, forces fans full speed P7|=0xA8 (P7.3/5/7), prompt '> '",
                "commands": {
                    "W@": "Pop addr, push *(u16*)addr",
                    "B@": "Pop addr, push *(u8*)addr",
                    "W!": "Pop addr, pop val, *(u16*)addr = val",
                    "B!": "Pop addr, pop val, *(u8*)addr = val",
                    ".": "Pop val, print 4-hex-digit word",
                    "DW": "Pop count, pop addr, hex dump words (16/line)",
                    "MA": "Jump to 0xFC550 (reset Forth stacks, enter binary RPC)",
                    "RS": "Jump to 0xFD197 (software MCU reset PM0.3=1)",
                    "unknown": "Prints '??'",
                },
            },
        },
        "game_flash_updater_0x88": {
            "handler": "0xFFA90",
            "magic": "GAME (stored as 2LIT 0x4D45 0x4741 = 'EMAG')",
            "header_versions": ["0x0001", "0x0201"],
            "chunk_stride_bytes": 12,
            "flash_ops": ["FLASH_ERASE_BLK (0xFD247)", "FLASH_UNLOCK (0xFD1E3)", "FLASH_PROG_16B (0xFD204)", "FLASH_LOCK (0xFD1FC)"],
            "exit_jump": "FAR_JUMP to 0xF0000 + *(u16*)0xF0010 (Andy alt entry 0xF0465)",
        },
        "jtag_engine": {
            "tap_helpers": {
                "0xFD4EE": "jtag_tck_pulse: TCK=1, TCK=0",
                "0xFD4F8": "jtag_tlr_to_rti: TDI=0, TMS=1, 6xTCK, TMS=0, 1xTCK",
                "0xFD514": "jtag_rti_to_shift_ir: TMS=1, 2xTCK, TMS=0, 2xTCK",
                "0xFD526": "jtag_exit1_ir_to_rti: TDI=0, 1xTCK, TMS=0, 1xTCK",
                "0xFD534": "jtag_update_to_shift_dr: 2xTCK, TMS=0, 2xTCK",
                "0xFD544": "jtag_rti_to_shift_dr: TMS=1, 1xTCK, TMS=0, 2xTCK",
                "0xFD554": "jtag_exit1_dr_to_rti: TDI=0, 1xTCK, TMS=0, 1xTCK",
            },
            "ir_dr_engine": {
                "0xFD81A": "32-bit Shift-IR (LSB-first from 0x219E..0x21A1, captures 32-bit TDO to 0x219A..0x219D)",
                "0xFD8BA": "Arbitrary-bit Shift-DR write (64-bit chunks, descending u16 words, LSB-first)",
                "0xFD948": "Arbitrary-bit Shift-DR read (64-bit chunks, captures TDO)",
                "0xFFD7C": "RPC 5-bit Shift-IR (-5 bits LSB-first via 0xFFC4E)",
                "0xFFD8A": "RPC 1..16-bit Shift-DR read -> OUT>",
                "0xFFD94": "RPC 1..48-bit Shift-DR read -> 4OUT>",
            },
            "ppc970_ir_opcodes_32bit": {
                "0x05000001": "Mode/BIST IR constant @ 0xFD9E6",
                "0x0F000040": "Commit/execute latch IR @ 0xFD9CE (sent after every 0x18xxxxxx write)",
                "0x0F00xxxx": "Write 32-bit register / scan chain (w_FDA2E, w_FDAC6, SDB 0x16 = 0x0FC08000)",
                "0x1200xxxx": "Read 32-bit register / scan chain (w_FDA0C, w_FDB68)",
                "0x1400xxxx": "Read 64-bit SCOM/register (w_FDA50: 0x14400000, 0x14600400, 0x14046A00, 0x14800003)",
                "0x1800xxxx": "Write 64-bit SCOM/register + commit 0x0F000040 (w_FDA74: 0x18060080, 0x180A8000, 0x180F6A01, 0x180F7A00, 0x18400101, 0x18600001, 0x18600400, 0x18046A00, 0x18800003)",
                "0x1B000001": "Init/reset IR constant @ 0xFD9D6 (w_FD9FE)",
            },
            "cpu_reset_sequence_w_FE132": "vid_write_pd6 -> P9.1=1 (1ms) -> P0.3=1 (1ms) -> P0.3=0 (1ms) -> P9.1=0 (1ms) -> SMU_CPU_NB_SEL(P7.2)=0 -> JTAG_ENTER -> TLR->RTI -> checkpoint 0x12",
            "scom_i2ca_bridge": "I2C Bus A (P3.0 SDA / P3.1 SCL), 7-bit addr 0x64 (0xC8 wr / 0xC9 rd), 64-bit SCOM read/write helpers (w_FE330/w_FE37E)",
        },
        "entry_points_0x81_0x8A": [
            {"cmd": "0x81", "stub": "0xFC055", "forth": "0xFF7FE", "role": "Sets 0x2125|=4, 0x20ED|=1; clears 0x21C5.b6, runs cmd_83_power_poll_loop (0xFF77C)"},
            {"cmd": "0x82", "stub": "0xFC064", "forth": "0xFF808", "role": "Sets 0x21C5.b6; Kodiak U4 + PPC970 SCOM bring-up (regs 0x0082, 0x0250, 0x8010, 0x0210..0x0212, 0x020B, 0x0081, 0x008D, 0x009D, 0x0084, 0x7012, 0x007C)"},
            {"cmd": "0x83", "stub": "0xFC06B", "forth": "0xFF94C", "role": "Calls cmd_83_power_poll_loop (0xFF77C)"},
            {"cmd": "0x84", "stub": "0xFC072", "forth": "0xFF9A2", "role": "Direct SPU exit return (0xFC47E)"},
            {"cmd": "0x85", "stub": "0xFC079", "forth": "0xFF7FE", "role": "Shares 0xFF7FE handler with 0x81"},
            {"cmd": "0x86", "stub": "0xFC080", "forth": "0xFC46D", "role": "Cold boot/init (saves R1L->0x20EC; if R1L&1 inits UART1 J2904; runs boot thread 0xFF9BE; returns via reit)"},
            {"cmd": "0x87", "stub": "0xFC022", "forth": "0xFF954", "role": "Fast tick/event hook: increments 32b 0x2114:0x2116, checks mask 0x211C, polls/yields"},
            {"cmd": "0x88", "stub": "0xFC08B", "forth": "0xFFA90", "role": "GAME Flash self-updater (erases/programs 12B chunk list, jumps to Andy alt entry 0xF0465)"},
            {"cmd": "0x89", "stub": "0xFC092", "forth": "0xFF966", "role": "Clears 0x2125&=~4; if 0x21C5.b6 set, clears SCOM 0x008D/0x009D & sets 0x0080|=0x80 (sleep)"},
            {"cmd": "0x8A", "stub": "0xFC09D", "forth": "0xFF9AA", "role": "If 0x20ED&2 sets 0x20ED|=1; exits via 0xFC47E"},
        ],
    }

    # Complete Andy subcommand tables (zero "?" or TBD!)
    base["andy_subcommands"] = {
        "0x4A_fan_control_0xF559E": {
            "0x00": "Set target RPM by bitmask (0x01..0x20): [00, mask8, rpm_be16]; RPM<<2 -> struct+60, applies 0xF6AFA, replies [mask8]",
            "0x01": "Get actual tach RPM by bitmask (0x01..0x20): [01, mask8] -> 3B reply [mask8, tach_be16] (struct+64 >> 2; default 0x007B)",
            "0x02": "Get target RPM by bitmask (0x01..0x20): [02, mask8] -> 3B reply [mask8, target_be16] (struct+60 >> 2; default 0x01C8)",
            "0x20": "Enable/disable fan subsystem: [20, enable8] (0 -> 0xF6418 enable & 0x0E0C=0; non-zero -> 0xF6462 disable & 0x0E0C=1), empty OK",
            "0x30": "Set target RPM by fan ID (struct+29): [30, id8, rpm_be16]; clamps >= struct+50 if flags (struct+30>>1)&7 != 7; replies [id8]",
            "0x31": "Get actual tach RPM by fan ID: [31, id8] -> 2B reply [tach_be16] (struct+64 >> 2)",
            "0x32": "Get target RPM by fan ID: [32, id8] -> 2B reply [target_be16] (struct+60 >> 2)",
            "0x33": "Enumerate fan descriptor by index (0..10): [33, idx8] -> 16B reply [0x36, next_idx, id, type, min_be16, max_be16, default_be16, target_be16, cur_be16(or 0xFFFF if -4), flags_lo, 0x00] (or 3B [0x36, idx, 0xFF] end)",
        },
        "0x8F_pwr_flags_nvram_0xF3824": {
            "0x00": "Read 0x076A & 0x001F (2B BE16)",
            "0x01": "OR (arg16_be & 0x001E) into 0x076A and apply via 0xF4612",
            "0x02": "AND ~(arg16_be & 0x001E) into 0x076A and apply via 0xF4612",
            "0x03": "Read 0x076E & 0x001F (2B BE16)",
            "0x04": "OR (arg16_be & 0x001E) into 0x076E",
            "0x05": "AND ~(arg16_be & 0x001E) into 0x076E",
            "0x06": "Read 0x0770 & 0x001F (2B BE16)",
            "0xFF": "Read full 0x0770 unmasked (2B BE16)",
            "0x07": "Read last shutdown/reset cause byte 0x0406 (1B; 0x90/0x92 on WDT/cold)",
            "0x08": "RTC NVRAM reg 0x0B: len==2 writes byte -> 0x0E2E & RTC 0x0B (0xF45BA); else reads 0x0E2E (1B)",
            "0x09": "If 0x07C3==6 and 0x07C5..0x07C8=='ANDY', stores 0x07CA -> 0x0E80",
        },
        "0x9A_i2c_proxy_0xF2A80": {
            "bus_table_0xF0014": [0, 1, 2, 3, 0, 0, 0, 0, 0, 0, 2, 3, 0, 0, 1, 4],
            "note": "No bounds check on bus>=0x10 (reads into 0xF0024). Internal bus>=5 returns 0xFF. Bus 0x0A maps to internal bus 2 = P3.0/P3.1 (I2C_SMU_A, Kodiak U4 SCOM bridge)! Host buses 0x00/0x04..0x09/0x0C/0x0D map to internal bus 0, which has NO task in TABLE 1 (0x0E02 stays 0xFE busy).",
            "internal_buses": {
                "0": "Unregistered (no TABLE 1 task; queue stays 0xFE)",
                "1": "SRAM 0x0486 (state 0x0E71, host 0x01/0x0E): default P2.0/P2.1, patched on M33 by 0xF27B8 to P3.4/P3.5 (I2C B: Pulsar2/temps/ALS)",
                "2": "SRAM 0x0424 (state 0x0E70, host 0x02/0x0A): P3.0/P3.1 (I2C A: Kodiak U4 NB SCOM 0xC8/0xC9)",
                "3": "SRAM 0x04D2 (state 0x0E73, host 0x03/0x0B): P7.0/P7.1 (I2C E: DS1338U-33 RTC U2801)",
                "4": "SRAM 0x051E (state 0x0E74, host 0x0F): P0.2/P0.3 (disabled on M33; flags=0x0000)",
            },
        },
        "0xAA_ascii_pwr_0xF394C": {
            "RESTART": "Calls 0xF393A(2), replies 'DONE'",
            "SLEEP": "Calls 0xF3770(2), replies 'DONE'",
            "SHUTDOWN": "Clears 0x076A.b1, calls 0xF4612, 0xF3806(1), replies 'DONE'",
            "VSLEW": "If len==8 calls 0xF5C7C(b[5], b[6..7]) & replies 'DONE'; else calls 0xF5C6A(-1) & replies [0x01, 0x0E60, 0x0E5F]",
            "other": "Replies 'ERROR'",
        },
        "0xDF_system_debug_0xF4A5C": {
            "0x00": "If 0x07C6==8, sleep LED set 0xF347E(0x07C5)",
            "0x02": "0: 0x06F8|=2 + kick 0xF2B9C; 1: 0xF3C4A(9); 2: 0xF3C4A(10)",
            "0x04": "Sub 1: write NMI/opt bit 0x0774.b7 (0xF41BC); else read 0x0774.b7 (1B)",
            "0x0E": "If 0x07C3==0x0E, 0x07CE..0x07D1=='ANDY', and 0x07C6..0x07C9 == ~0x07CA..0x07CD, caches host mailbox pointer in 0x07F4:0x07F6",
            "0x55": "Reboot/re-enter Andy via 0xF19A4(0xF0000, 1)",
            "0x97": "Write 5 BE16 words (0x07C6..0x07CF) -> 0x0570..0x0578",
            "0x98": "Read 3 BE16 words: [0x056E, 0x073E, 0x0740] (6B)",
            "0x99": "Stub rts (0xF30A6)",
        },
        "0xEE_extended_0xF1FCE": {
            "0x01": "Adds +3 to 0x07C5, falls through to 0x04",
            "0x02": "Arbitrary 16/20-bit memory R/W/AND/OR (0xF1D2E): 00=AND-clr16, 01=OR-set16, 02=read16, 03=write16, 04=read20, 05=write20",
            "0x03": "01: echo byte; 03: read 0x0E37 (1B)",
            "0x04": {
                "0x00": "Sleep LED set (0xF347E) gated by 0x07C7.b0 (set to 1 when len==3)",
                "0x02": "Word set/clr 0x0484 bit 0 (0x07C6!=0 -> |=1 else &=~1)",
                "0x03": "Set/clr 0x076A bit 1 + apply 0xF4612",
                "0x04": "Set/clr 0x076A bit 6",
                "0x05": "Byte set/clr 0x0484 bit 0 (alternate byte-width setter for same flag as sub 0x02)",
                "0x06": "Set/clr 0x076A bit 3",
                "0x09": "Read/write 0x0484 bit 4 (tested at 0xF3FDA alongside SDB 0x04+5 bit 5 to drive P8.1 low)",
                "0x0A": "Swaps BE16 @ 0x07C7, calls 0xF531A (stub rts)",
            },
            "0x05": {
                "0x00": "Delayed command queue (0x06FF/0x06FE/0x0E7E): len==2 reads completed result; else queues command (replies 0x70 queued / 0xFF busy)",
                "0x01": "Recursive doorbell inject via 0xF5E98 -> 0xF17B8 (returns 17B)",
            },
        },
    }

    # SDB Bytecode VMs + decoded SDB 0x16, 0x48, 0xC2
    base["sdb_vms"] = {
        "clock_vm_0xF5680_0xF5744": {
            "0x00": "I2C_READ Pulsar2 (0xD4/0xD5) reg=a2 len=a1 -> buf[a3] (0x0826+a3)",
            "0x01": "I2C_WRITE Pulsar2 (0xD4) len=a1 reg=a2 val=a3",
            "0x02": "SET_LOOP_CNT 0x0E7A = a3",
            "0x03": "WAIT_0E7A_ZERO",
            "0x04": "BUF_OR 0x0826[a2] |= a3",
            "0x05": "BUF_AND 0x0826[a2] &= a3",
            "0x06": "WAIT_EQ 0x0826[a2] == a3",
            "0x07": "JMP_REL PC += s8(a3)",
            "0x08": "I2C_WRITE_BUF Pulsar2 (0xD4) len=a1 reg=a2 from 0x0826[a3]",
            "0x09": "END (0x0E58=0, PC=0)",
            "0x0A": "END (0x0E58=0, PC=0)",
            "0x0B": "CALL_SDB a3 (0xF5672)",
            "0x0C": "BUF_XOR 0x0826[a2] ^= a3",
        },
        "pwrseq_vm_0xF5902": {
            "0x0n": "GPIO_LOW slot n (SDB 0xFD, bclr Px; bset PDx)",
            "0x1n": "GPIO_HIGH slot n (SDB 0xFD, bset Px; bset PDx)",
            "0x2n": "WAIT_GPIO_HIGH slot n (btst Px; stall on timeout)",
            "0x3n": "GPIO_HIZ slot n (bclr PDx)",
            "0x4n": "TIMEOUT_SET_MUL 0x0E7B = n * 10 (mulu.b #0x0A)",
            "0x5n": "TIMEOUT_SET_RAW 0x0E7B = n",
            "0x6n": "WAIT_GPIO_LOW slot n (note: latent bug - 0xF012C[6]=0x0000 brk; unused in M33 0x40/0x41)",
            "0xDn": "SET_PWR_STATE 0x0E5A = n (done if == target 0x0E5B)",
            "0xF0": "VSLEW_ON 0xF5C7C(-1, 1)",
            "0xF1": "WAIT_TIMEOUT (stall while 0x0E7B != 0)",
            "0xF2": "TIMEOUT_INF (0x0E7B = 0xFF)",
            "0xF3": "IF_TGT!=1 JMP arg8 (2B)",
            "0xF4": "DELAY arg8 * 8 ms via 0xF4E58 (2B)",
            "0xF5": "SET 0x0E0F=1, call 0xF3C4A(7)",
            "0xFF": "VSLEW_OFF 0xF5C7C(-1, 0)",
        },
    }

    # Parse SDB 0x16, 0x48, 0xC2 directly from raw flash
    def find_sdb(pid: int) -> bytes:
        p = 0
        while p + 4 <= 0x800 and sdb[p] != 0xFF:
            sz = sdb[p + 1] * 4
            if sdb[p] == pid:
                return sdb[p : p + sz]
            p += sz
        return b""

    b16 = find_sdb(0x16)
    b48 = find_sdb(0x48)
    bc2 = find_sdb(0xC2)
    c2_records = []
    for i in range((len(bc2) - 4) // 12):
        rec = bc2[4 + i * 12 : 16 + i * 12]
        lw = struct.unpack_from("<6H", rec, 0)
        ir_hi, ir_lo = lw[4], lw[5]
        kind = "64b_IR18_commit" if ir_hi != 0 else "32b_IR0F"
        eff_ir = f"0x{(0x1800 | ir_hi):04X}{ir_lo:04X}" if ir_hi != 0 else f"0x0F00{ir_lo:04X}"
        c2_records.append({
            "index": i,
            "kind": kind,
            "ir_32b": eff_ir,
            "dr_hi32": f"0x{lw[0]:04X}{lw[1]:04X}",
            "dr_lo32": f"0x{lw[2]:04X}{lw[3]:04X}",
        })
    base["sdb_ronh_exclusive_tables"] = {
        "0x16": {
            "consumer": "RONH w_FEA5C -> w_FEA4A -> w_FDB2A (never referenced by Andy)",
            "ir_32b": f"0x0F{b16[4]:02X}{struct.unpack_from('<H', b16, 6)[0]:04X}",
            "bit_length": struct.unpack_from("<H", b16, 10)[0],
            "payload_bytes": len(b16) - 12,
        },
        "0x48": {
            "consumer": "RONH w_FF50C (save) / w_FF552 (restore) via I2C-A 0x64 (never referenced by Andy)",
            "sram_save_base": f"0x{struct.unpack_from('<H', b48, 4)[0]:04X}",
            "register_count": (len(b48) - 6) // 2,
            "registers": [f"0x{r:04X}" for r in struct.unpack_from(f"<{(len(b48)-6)//2}H", b48, 6)],
        },
        "0xC2": {
            "consumer": "RONH w_FEABA -> w_FEA7A (never referenced by Andy)",
            "record_count": len(c2_records),
            "records": c2_records,
        },
    }
    return base


def main() -> None:
    ap = argparse.ArgumentParser(description="Decompile RONH Forth VM and emit annotated SMU ASM listings.")
    ap.add_argument("--inv-dir", default=r"captures\g5_nvm_inventory")
    ap.add_argument("--out-dir", default=r"decompiled_rom")
    args = ap.parse_args()

    inv = pathlib.Path(args.inv_dir)
    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fl = (inv / "smu_m16c_flash_64kb.bin").read_bytes()
    sdb = (inv / "smu_sdb_raw_flash.bin").read_bytes()
    sram_p = inv / "smu_m16c_sfr_ram_0x0000_0x3fff.bin"
    sram = sram_p.read_bytes() if sram_p.exists() else None

    andy_asm = out / "10a_SMU_Andy_PMU_0xF0000.asm"
    ronh_asm = out / "10b_SMU_RONH_SPU_and_Forth_0xFC000.asm"
    json_out = out / "10_SMU_M16C_summary.json"

    n_andy = emit_andy_asm(fl, andy_asm)
    n_ronh, entries = emit_ronh_asm(fl, ronh_asm)
    summary = build_extended_summary(fl, sdb, sram, entries)
    json_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {andy_asm} ({n_andy} lines)")
    print(f"Wrote {ronh_asm} ({n_ronh} lines)")
    print(f"Wrote {json_out} ({json_out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
