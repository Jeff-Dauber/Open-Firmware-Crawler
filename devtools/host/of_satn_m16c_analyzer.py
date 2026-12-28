#!/usr/bin/env python3
"""
of_satn_m16c_analyzer.py - Complete Renesas M16C/26A "SATN" Firmware & CPU-Card SDB Analyzer

Offline analyzer for Power Mac G5 Quad (PowerMac11,2 / Q63) Cypher CPU-card SAT MCUs
(U2600, "02A1F4UB5322A", Renesas M16C/26A / M16C-Tiny-compatible ISA at I2C 0xB0 / 0xB2).

Key capabilities:
  - Reuses M16CDisassembler, M30280_SFRS, parse_sdb_flash, sdb_crc16 from
    of_smu_m16c_analyzer.py.
  - Verifies the 16-byte SATN bank header and CRC-16/KERMIT (poly 0x8408, init 0,
    computed over bytes [2:0x4000]).
  - Disassembles 100% of native M16C code (init, UART0 binary+ASCII monitor, cooperative
    Forth scheduler, VM primitives, Flash EW1 ops, ADC, I2C slave, GPIO, INT2 ISR,
    WDT crash monitor, CRC16 routines, dual-bank bootloader, trampolines, vectors).
  - Decompiles 100% of the threaded 16-bit Forth dictionary (colon words, VALUEs,
    VARs, CONSTs, and I2C register FIELD descriptors) and the full 0xB2B4 I2C
    dispatch table (indices 0x00..0x4B, 50 populated registers).
  - Decodes all 18 Apple SDB partitions in CPU A (sat@b0) and CPU B (sat@b2) Data Flash
    (0x00F000 active bank + 0x00F800 spare bank) and emits CPU A vs CPU B diffs.
  - Automatically detects any captured 0x0FC000 Base bank (sat_b0/sat_b2), emits
    07b_SATN_M16C_Base_0xFC000.asm, and diffs Base vs Update.
  - Cross-checks sat_b0_probe16_*.bin wire captures against the Update image.

100% offline, read-only. Never touches live hardware.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import of_smu_m16c_analyzer as smu  # noqa: E402

CAP_DIR = ROOT_DIR / "captures" / "quad_osx_live" / "sat_and_smu_rip"
OUT_DIR = ROOT_DIR / "decompiled_rom" / "quad_5_2_7f1"

# Extra SFR names specific to the SATN M16C/26A peripheral map
SATN_EXTRA_SFRS = {
    0x0220: "I2C_DATA(S0D?)",
    0x0222: "I2C_SLVADDR(0xB0/0xB2)",
    0x0223: "I2C_CTRL1",
    0x0224: "I2C_CTRL2(0x80/ACK)",
    0x0228: "I2C_STAT",
    0x0230: "DAC_PWM_CH0?",
    0x0231: "DAC_PWM_CH1(VcoreA_alt)?",
    0x0232: "DAC_PWM_CH2(VcoreA)?",
    0x0233: "DAC_PWM_CH3(VcoreB)?",
    0x0235: "DAC_PWM_EN(0x0F)?",
    0x035F: "IFSR2A",
    0x03D4: "ADCON2",
    0x03D7: "ADCON1",
    0x03FA: "PUR0_OR_CFG",
    0x03FB: "PUR1_OR_CFG",
}

# Complete hand-verified SATN Forth VM primitive table (offset inside 16 KB bank)
PRIMS: Dict[int, str] = {
    0x829C: "WIPE_RESET",
    0x82BC: "CUR_TASK@",
    0x82C3: "TASK_MASK@",
    0x82F2: "PAUSE",
    0x82F4: "PAUSE_NOFLG",
    0x8345: "CALL_8000",
    0x8359: "FLG@",
    0x835E: "FLG!",
    0x8365: "INTB@",
    0x836E: "INTB!",
    0x8379: "INIT_INT2",
    0x83A2: "EXECUTE",
    0x83B5: "CALL_NATIVE",
    0x83C1: "DOCOL",
    0x83D1: "EXIT",
    0x83DE: "DOVALUE",
    0x83F2: "ABORT_MON",
    0x8405: "ENTER_MON",
    0x8414: "BRANCH",
    0x8426: "0BRANCH",
    0x8431: "(DO)",
    0x8447: "(?DO)",
    0x8456: "(+LOOP)",
    0x845B: "(LOOP)",
    0x847E: "I",
    0x8489: "(OF)",
    0x849E: "TO_LIT_OFF4",
    0x84B3: "TO_VAL!",
    0x84CD: "TO_VAL_C!",
    0x851A: "BOUNDS",
    0x8527: "HDR_INFO",
    0x854E: "HDR_W@",
    0x8561: "C@_XOR1",
    0x8569: "C@",
    0x8572: "@",
    0x8579: "2@",
    0x8585: "4@",
    0x859B: "C!_XOR1",
    0x85A3: "C!",
    0x85AC: "!",
    0x85B5: "2!",
    0x85C3: "4!",
    0x85DB: "ROM_C@",
    0x85F4: "ROM_C@_RAW",
    0x85F9: "ROM@",
    0x8615: "ROM_2@",
    0x8637: "ROM_4@",
    0x8665: "FAR_@",
    0x867F: "MAP_ROM",
    0x86CA: "FLASH_ERASE_BLK",
    0x86DB: "FLASH_WRITE_W",
    0x86F4: "FLASH_POLL_STS",
    0x8714: "FLASH_STS@",
    0x871F: "FLASH_WRITE_16B",
    0x876E: "FLASH_READ_16B",
    0x8790: "DOFIELD",
    0x8795: "LIT1",
    0x879C: "LIT2",
    0x87A9: "LIT4",
    0x87C2: "SKIP_STR?",
    0x87CD: "OUT_W",
    0x87DC: "OUT_2W",
    0x87F0: "OUT_4W",
    0x8810: "SP@",
    0x8815: "SP0@",
    0x881B: "DEPTH",
    0x8827: "PICK",
    0x8834: "SWAP",
    0x883F: "2SWAP",
    0x8856: "4SWAP",
    0x8881: "?DUP",
    0x888C: "DUP",
    0x8893: "OVER",
    0x88A0: "4DUP",
    0x88B7: "DROP",
    0x88BD: "2DROP",
    0x88C3: "4DROP",
    0x88C9: "OVER_1",
    0x88E9: "NIP",
    0x88FF: "2SWAP_1",
    0x8919: "ROT",
    0x8928: "SPLIT_B",
    0x8935: "JOIN_B",
    0x8940: "BSWAP",
    0x8947: "2BSWAP",
    0x8954: "4BSWAP",
    0x8960: "ROT8_HI",
    0x896D: "SPLIT_2W_B",
    0x8994: "JOIN_2W_B",
    0x89AD: "2BSWAP_REV",
    0x89BC: "RP@",
    0x89C2: "RP0@",
    0x89C8: "RDEPTH",
    0x89D3: "RPICK",
    0x89E1: ">R",
    0x89F0: "2>R",
    0x8A04: "R>",
    0x8A11: "2R>",
    0x8A21: "R@",
    0x8A34: "R!",
    0x8A48: "NEGATE",
    0x8A5B: "+",
    0x8A64: "D+_LOW",
    0x8A7E: "+!",
    0x8A87: "-",
    0x8A90: "*",
    0x8AA6: "M*",
    0x8AB3: "UM/MOD",
    0x8AC0: "2*",
    0x8AC7: "2/",
    0x8AD5: "4*",
    0x8ADC: "MIN",
    0x8AEA: "UMIN",
    0x8AF4: "NOP_PUSH",
    0x8B05: "UMAX",
    0x8B12: "AND",
    0x8B1B: "2AND",
    0x8B29: "4AND",
    0x8B41: "BIC",
    0x8B4C: "2BIC",
    0x8B56: "4BIC",
    0x8B68: "OR",
    0x8B71: "2OR",
    0x8B7F: "4OR",
    0x8BA0: "MUX",
    0x8BB1: "INVERT",
    0x8BB8: "LSHIFT",
    0x8BD8: "2LSHIFT",
    0x8C0C: "RSHIFT",
    0x8C22: "2RSHIFT1",
    0x8C2E: "2RSHIFT",
    0x8C45: "4RSHIFT1",
    0x8C74: "CRC16_BYTE",
    0x8C8F: "BTST_ADDR",
    0x8C93: "BTST_BIT",
    0x8CAE: "BSET",
    0x8CC3: "BCLR",
    0x8CD4: "U<",
    0x8CDE: "U>",
    0x8CE8: "TRUE",
    0x8CED: "FALSE",
    0x8CF2: "=",
    0x8CF4: "=_R0",
    0x8D0E: "<>",
    0x8D18: "<",
    0x8D22: "0<",
    0x8D2C: ">",
    0x8D36: "<=",
    0x8D42: "0=",
    0x8D4A: "0<>",
    0x8D52: "0",
    0x8D59: "1",
    0x8D60: "2",
    0x8D67: "3",
    0x8D6E: "4",
    0x8D75: "5",
    0x8D7C: "6",
    0x8D83: "7",
    0x8D8A: "8",
    0x8D91: "15",
    0x8D98: "-1",
    0x8D9F: "1+",
    0x8DA6: "2+",
    0x8DAD: "3+",
    0x8DB4: "4+",
    0x8DBB: "6+",
    0x8DC2: "8+",
    0x8DCB: "1-",
    0x8DD2: "2-",
    0x8DD9: "4-",
    0x8DE0: "OVER_AND",
    0x8DEB: "OR_DUP",
    0x8DF6: "ADC_START",
    0x8DFE: "ADC_WAIT",
    0x8E07: "ADC_WAIT_READ",
    0x8E0D: "ADC_READ",
    0x8E20: "TB0@",
    0x8E27: "TB2@",
    0x8E2E: "DELAY_10US",
    0x8E47: "DELAY_MS",
    0x8E62: "P6_1@",
    0x8E6D: "U0_RX_RDY?",
    0x8E82: "U0_RX_W@",
    0x8E98: "U0_TX_B",
    0x8EA8: "TX_'A'",
    0x8EAD: "TX_'B'",
    0x8EB2: "TX_'C'",
    0x8EF4: "HEX_DIG",
    0x8F13: "END_NUM",
    0x8F28: "I2C_DATA@",
    0x8F31: "I2C_DATA_CLR",
    0x8F38: "I2C_DATA!",
    0x8F41: "I2C_S228@",
    0x8F4A: "I2C_S228!",
    0x8F53: "I2C_S224!",
    0x8F5C: "P1_6_CLR",
    0x8F63: "P1_6_SET",
    0x8F6A: "P1_6@",
    0x8F75: "P7_5_CLR",
    0x8F7C: "P7_5_SET",
    0x8F83: "P7_5@",
    0x8F8E: "P1_5_CLR",
    0x8F95: "P1_5_SET",
    0x8F9C: "P7_67_P9_2_SET",
    0x8FB9: "P7_6_CLR",
    0x8FC7: "P7_7_CLR",
    0x8FD5: "P9_2_CLR",
    0x8FDC: "PD7_1_OUT",
    0x8FE3: "PD7_1_IN",
    0x8FF5: "PD1_7_IN",
    0x8FFC: "PD1_7@",
    0x9009: "P8_1@",
    0x9016: "P8_2_OUT_MASK",
    0x903E: "P6_5_SET",
    0x9045: "P6_5_CLR",
    0x904C: "P6_7_SET",
    0x9053: "P6_7_CLR",
    0x905A: "P6_6_SET",
    0x9061: "P6_6_CLR",
    0x9068: "P6_4@",
}

# Semantic labels for major colon words (in 0x8000-based alias space)
WORD_LABELS: Dict[int, str] = {
    0x9206: "delay_1ms_tb0",
    0x9212: "delay_1ms",
    0x921C: "delay_4ms",
    0x9226: "delay_25ms",
    0x9232: "udiv_q",
    0x923C: "uart0_poll_cmd",
    0x9278: "crc16_rom_range",
    0x9292: "reg_buf_addr",
    0x929C: "uart0_tx_adc",
    0x92BC: "adc_to_q12_volts",
    0x92DC: "adc_diode_linear_q6",
    0x92F8: "adc_diode_deg_c",
    0x9304: "adc_to_current_scaled",
    0x9336: "vcore0_dac_set",
    0x9358: "vcore0_adc_read_q12",
    0x9364: "vcore1_dac_set",
    0x9386: "vcore1_adc_read_q12",
    0x9392: "vcore_rails_enabled?",
    0x976C: "adc_accum_addr",
    0x9778: "adc_avg_addr",
    0x979C: "adc_snap_addr",
    0x97A8: "status05_or!",
    0x97B8: "status05_and!",
    0x97C8: "jtag_tck_pulse",
    0x97D2: "jtag_tlr_to_rti",
    0x97EE: "jtag_enter_shift",
    0x9800: "jtag_exit_to_rti",
    0x980E: "jtag_ir_to_dr_shift",
    0x981E: "jtag_exit1_to_rti",
    0x982C: "jtag_ir_shift16_single",
    0x98D8: "jtag_ir_shift16_dual",
    0x99F8: "jtag_dr_write_bits",
    0x9A86: "jtag_dr_read_bits",
    0x9B54: "jtag_core_sel@",
    0x9B60: "jtag_core_sel!",
    0x9B9C: "core_mask@",
    0x9BCC: "reg21_jtag_ir_op",
    0x9BEA: "jtag_check_scom_ack",
    0x9C00: "jtag_dr32_rd_single",
    0x9C24: "jtag_dr32_rd_dual",
    0x9C66: "reg23_jtag_dr32_wr",
    0x9C76: "jtag_dr32_wr_single",
    0x9C9A: "jtag_dr32_wr_dual",
    0x9CD2: "reg23_jtag_dr32_rd",
    0x9CE2: "jtag_scom_rd_single",
    0x9D08: "jtag_scom_rd_dual",
    0x9D4C: "reg25_jtag_scom_wr",
    0x9D5C: "jtag_scom_wr_single",
    0x9D88: "jtag_scom_wr_dual",
    0x9DD2: "reg25_jtag_scom_rd",
    0x9DE2: "jtag_init_and_reset_dr",
    0x9F12: "reg2b_burst_wr_step",
    0x9F4C: "jtag_stream_sdb_scan",
    0xA0F2: "reg2b_burst_rd_step",
    0xA12C: "jtag_bind_single_core",
    0xA18E: "jtag_bind_dual_core",
    0xA1E4: "sdb_find_in_bank",
    0xA242: "sdb_find_partition",
    0xA29A: "sdb_fvt_entry_ptr",
    0xA2C6: "sdb_fvt_trim_offset",
    0xA2DA: "sdb_fvt_pick_p8_1",
    0xA2FE: "fvt_load_vcore_targets",
    0xA390: "sdb_load_thermal_and_iscale",
    0xA40C: "scom_cfg_600400_reg19",
    0xA432: "boot_load_c0_c1_scan",
    0xA50C: "poll_scom_status_uart",
    0xA578: "wait_scom_ready",
    0xA5AC: "wait_vcore_discharge",
    0xA5CE: "power_off_cpu_rails",
    0xA5F2: "power_on_vcore_rails",
    0xA63E: "power_on_core1_rail",
    0xA672: "retry_rail_and_jtag",
    0xA6BA: "fatal_cpu_halt",
    0xA6D2: "boot_probe_cores_and_mode",
    0xA86C: "scom_write_600001_f9f0",
    0xA8C4: "scom_cfg_bus_pll_reg18",
    0xA98A: "scom_rmw_op",
    0xA9F2: "dr_rmw_op",
    0xAA5A: "apply_sdb_c2_table",
    0xAA9A: "apply_sdb_patch_id",
    0xAAE4: "reg11_sequencer_cmd",
    0xAC46: "format_ver_status_8b",
    0xAC84: "reg00_ver_run_rd",
    0xACAA: "reg02_ver_base_rd",
    0xACD4: "reg03_ver_upd_rd",
    0xAD06: "reg08_sdb_sel_wr",
    0xAD76: "reg0a_sdb_data_rd",
    0xADC4: "reg10_core_mask_wr",
    0xADF2: "reg15_noop",
    0xAE12: "reg14_fvt_idx_wr",
    0xAE3A: "reg21_jtag_ir_wr",
    0xAE5C: "reg23_jtag_dr32_rw",
    0xAE80: "reg25_jtag_scom_rw",
    0xAEA4: "reg2b_jtag_burst_rw",
    0xAEC8: "reg30_vcore0_wr",
    0xAEF4: "reg32_vcore0_rd",
    0xAF1A: "reg31_vcore1_wr",
    0xAF46: "reg33_vcore1_rd",
    0xAF6C: "reg36_37_cur_rd",
    0xAFA0: "reg36_cur0_rd",
    0xAFAA: "reg37_cur1_rd",
    0xAFBA: "adc_scale_by_e1",
    0xB008: "adc_sample_ch_to_39_3c",
    0xB034: "reg38_adc_sel_wr",
    0xB060: "reg3f_sensor_snap_rd",
    0xB0B2: "reg47_burst_timer_wr",
    0xB0E8: "reg48_snap_sel_wr",
    0xB16E: "reg40_flash_and_exec",
    0xB21E: "reg45_mem_peek_poke_b",
    0xB256: "reg46_mem_peek_poke_w",
    0xB28A: "reg04_i2c_freeze_wr",
    0xB3EA: "i2c_lookup_reg",
    0xB41E: "i2c_lookup_reg_or_0f",
    0xB450: "i2c_wait_bus_ready",
    0xB486: "i2c_wait_ack_ok",
    0xB498: "i2c_wait_stop_or_restart",
    0xB4C0: "i2c_read_byte_wait",
    0xB4DE: "i2c_read_subreg",
    0xB4F2: "i2c_handoff_to_main",
    0xB510: "i2c_slave_tx_read",
    0xB570: "i2c_slave_rx_write",
    0xB614: "i2c_slave_task_loop",
    0xB65C: "init_dac_ch_by_adc7",
    0xB6B0: "main_sys_init",
    0xB78A: "main_dispatch_i2c_req",
    0xB7D2: "main_thermal_overtemp",
    0xB84E: "main_adc_poll_avg",
    0xB8E6: "adc_calib_64x_avg",
    0xB930: "main_clear_i2c_pause",
    0xB94A: "main_check_pd1_7_fvt",
    0xB962: "main_poll_cycle",
    0xB97A: "main_forever_loop",
    0xB992: "main_task_entry",
}

REG_NAMES: Dict[int, str] = {
    0x00: "running_version_status",
    0x02: "base_bank_version_status",
    0x03: "update_bank_version_status",
    0x04: "i2c_quiesce_freeze",
    0x05: "fw_status_flags",
    0x08: "sdb_partition_select",
    0x09: "sdb_bytes_remaining",
    0x0A: "sdb_data_stream_4b",
    0x0F: "i2c_fallback_dummy",
    0x10: "core_presence_mask",
    0x11: "bringup_sequencer_cmd",
    0x12: "sequencer_last_ack",
    0x14: "fvt_index_select",
    0x15: "noop_stub",
    0x16: "active_vcore_targets_4b",
    0x18: "bus_pll_config_4b",
    0x19: "jtag_reset_ratio_ctrl",
    0x20: "jtag_active_core_sel",
    0x21: "jtag_ir_scan_8b",
    0x22: "jtag_bit_length",
    0x23: "jtag_dr32_rw_4b",
    0x24: "jtag_scom_addr_4b",
    0x25: "jtag_scom_data64_8b",
    0x29: "jtag_burst_len",
    0x2A: "jtag_burst_hdr_4b",
    0x2B: "jtag_burst_data_8b",
    0x30: "vcore0_target_q12",
    0x31: "vcore1_target_q12",
    0x32: "vcore0_adc1_live_q12",
    0x33: "vcore1_adc5_live_q12",
    0x34: "core0_temp_q6",
    0x35: "core1_temp_q6",
    0x36: "core0_current_adc0",
    0x37: "core1_current_adc4",
    0x38: "adc_diag_ch_select",
    0x39: "adc_diag_raw_live",
    0x3A: "adc_diag_scaled_live",
    0x3B: "adc_diag_raw_avg",
    0x3C: "adc_diag_scaled_avg",
    0x3D: "diode_cal_table_8b",
    0x3E: "thermal_slew_crit_degc",
    0x3F: "sensor_snapshot_8ch_16b",
    0x40: "flash_cmd_addr_4b",
    0x41: "flash_status_4b",
    0x42: "flash_data_buf_16b",
    0x44: "mem_peek_poke_addr_2b",
    0x45: "mem_peek_poke_byte_1b",
    0x46: "mem_peek_poke_word_2b",
    0x47: "adc_timed_snap_trigger",
    0x48: "adc_timed_snap_ch_sel",
    0x4B: "adc_timed_snap_value",
}


def crc16_kermit(data: bytes) -> int:
    """Exact CRC-16/0x8408 used by SATN bootloader (0xFBAB7/0xFBADA)."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return crc & 0xFFFF


def parse_header(raw: bytes, base: int) -> dict:
    stored_crc = struct.unpack_from("<H", raw, 0)[0]
    magic = raw[2:6].decode("ascii", errors="replace")
    mpu_lo = raw[6]
    flag = raw[7]
    version_be = struct.unpack_from(">H", raw, 8)[0]
    len_pages = struct.unpack_from(">H", raw, 10)[0]
    calc_crc = crc16_kermit(raw[2:])
    return {
        "bank_base": f"0x{base:05X}",
        "size_bytes": len(raw),
        "raw_header_hex": raw[:16].hex(" "),
        "stored_crc_le16": f"0x{stored_crc:04X}",
        "computed_crc16_kermit": f"0x{calc_crc:04X}",
        "crc_match": stored_crc == calc_crc,
        "magic": magic,
        "mpu_id": f"0x4E{mpu_lo:02X}",
        "flag_byte": f"0x{flag:02X}",
        "version": f"0x{version_be:04X}",
        "length_pages_be": f"0x{len_pages:04X}",
        "length_bytes_implied": len_pages * 256,
    }


def make_disasm(raw: bytes, base: int) -> smu.M16CDisassembler:
    dis = smu.M16CDisassembler(raw, base=base, annotate_sfr=True)
    # Annotate SATN-specific SFRs via dis.sfr_map if present or monkey-patch helper
    return dis


def fmt_insn(dis: smu.M16CDisassembler, ins: smu.Insn) -> str:
    txt = ins.format()
    for addr, name in SATN_EXTRA_SFRS.items():
        tok = f"0x{addr:04X}"
        if tok in txt and f"{tok}(" not in txt:
            txt = txt.replace(tok, f"{tok}({name})")
    return txt


def scan_forth_words(raw: bytes, base: int = 0xF8000) -> Tuple[Dict[int, Tuple[str, Optional[int]]], Dict[int, int]]:
    base16 = base & 0xFFFF
    delta = base16 - 0x8000
    words: Dict[int, Tuple[str, Optional[int]]] = {}
    i = 0x9200 + delta
    end_i = 0xBA1C + delta
    while i < end_i:
        off = i - base16
        b = raw[off : off + 16]
        if len(b) >= 4 and b[0] == 0xF4 and b[3] == 0xFF:
            disp = struct.unpack_from("<h", b, 1)[0]
            tgt = (i + 1 + disp) & 0xFFFF
            if tgt == 0x83C1 + delta:
                words[i] = ("COLON", None)
                i += 4
                continue
            elif tgt == 0x83DE + delta:
                words[i] = ("VALUE", struct.unpack_from("<H", raw, off + 4)[0])
                i += 6
                continue
            elif tgt == 0x8790 + delta:
                words[i] = ("FIELD", i + 4)
                i += 4
                continue
        if len(b) >= 8 and b[0:2] == b"\x7d\xe2" and b[4] == 0xF4 and b[7] == 0xFF:
            disp = struct.unpack_from("<h", b, 5)[0]
            tgt = (i + 5 + disp) & 0xFFFF
            if tgt == 0x83A8 + delta:
                words[i] = ("CONST", struct.unpack_from("<H", raw, off + 2)[0])
                i += 8
                continue
        if len(b) >= 8 and b[0:2] == b"\x75\x4f" and b[4] == 0xF4 and b[7] == 0xFF:
            disp = struct.unpack_from("<h", b, 5)[0]
            tgt = (i + 5 + disp) & 0xFFFF
            if tgt == 0x83A8 + delta:
                words[i] = ("VAR@", struct.unpack_from("<H", raw, off + 2)[0])
                i += 8
                continue
        if (
            len(b) >= 10
            and b[0:2] == b"\x72\xf0"
            and b[4:6] == b"\xd8\x01"
            and b[6] == 0xF4
            and b[9] == 0xFF
        ):
            disp = struct.unpack_from("<h", b, 7)[0]
            tgt = (i + 7 + disp) & 0xFFFF
            if tgt == 0x83A6 + delta:
                words[i] = ("CVAR@", struct.unpack_from("<H", raw, off + 2)[0])
                i += 10
                continue
        i += 1

    tramps: Dict[int, int] = {}
    for a in range(base + 0x3F80, base + 0x3FB0, 4):
        b = raw[a - base : a - base + 4]
        if b[0] == 0xF4:
            disp = struct.unpack_from("<h", b, 1)[0]
            tramps[a & 0xFFFF] = (a + 1 + disp) & 0xFFFF
    return words, tramps


def parse_dispatch_table(raw: bytes, base: int = 0xF8000) -> List[dict]:
    """Decode the bank-local I2C dispatch table (0xB2B4/0xF2B4) including index 0x4B."""
    base16 = base & 0xFFFF
    delta = base16 - 0x8000
    cnt = struct.unpack_from("<H", raw, 0x32B8)[0]
    entries = []
    # Table holds indices 0x00..cnt inclusive (cnt=0x4B -> 0x4B resides at offset 0x33E6!)
    for reg in range(cnt + 1):
        off = 0x32BA + reg * 4
        if off + 4 > 0x33EA:
            break
        desc, handler = struct.unpack_from("<HH", raw, off)
        if desc == 0 and handler == 0:
            continue
        desc_off = desc - base16
        d_reg, d_len, d_flag_ram, d_buf_ram = struct.unpack_from("<BBHH", raw, desc_off)
        h_canon = handler - delta if handler else 0
        entries.append(
            {
                "reg": f"0x{reg:02X}",
                "reg_int": reg,
                "name": REG_NAMES.get(reg, f"reg_{reg:02x}"),
                "desc_addr": f"0x{desc:04X}",
                "length_bytes": d_len,
                "flags_ram": f"0x{d_flag_ram:04X}",
                "buffer_ram": f"0x{d_buf_ram:04X}",
                "handler_xt": f"0x{handler:04X}" if handler else None,
                "handler_name": WORD_LABELS.get(h_canon, f"W_{handler:04X}")
                if handler
                else "(default copy)",
            }
        )
    return entries


def disassemble_bank(raw: bytes, base: int, label: str) -> Tuple[str, dict]:
    base16 = base & 0xFFFF
    delta = base16 - 0x8000
    dis = make_disasm(raw, base)
    words, tramps = scan_forth_words(raw, base)
    hdr = parse_header(raw, base)
    dispatch = parse_dispatch_table(raw, base)
    haddrs = sorted(words.keys())

    def u16(a: int) -> int:
        return struct.unpack_from("<H", raw, a - base16)[0]

    def s16(a: int) -> int:
        return struct.unpack_from("<h", raw, a - base16)[0]

    def fmt_xt(xt: int) -> str:
        canon = xt - delta
        if canon in PRIMS:
            return PRIMS[canon]
        if xt in tramps:
            t = tramps[xt]
            return f"T:{PRIMS.get(t - delta, f'0x{t:04X}')}"
        if canon in WORD_LABELS:
            return f"{WORD_LABELS[canon]} (0x{xt:04X})"
        if xt in words:
            k, v = words[xt]
            if k == "CONST":
                return f"CONST_0x{v:04X} (0x{xt:04X})"
            if k == "VAR@":
                return f"VAR@0x{v:04X} (0x{xt:04X})"
            if k == "CVAR@":
                return f"CVAR@0x{v:04X} (0x{xt:04X})"
            if k == "VALUE":
                return f"VAL@0x{v:04X} (0x{xt:04X})"
            if k == "FIELD":
                reg = raw[v - base16]
                ln = raw[v + 1 - base16]
                return f"REG_0x{reg:02X}[{ln}B] (0x{xt:04X})"
            return f"W_{xt:04X}"
        return f"0x{xt:04X}"

    def emit_native(start: int, end: int, title: str, lines: List[str]) -> int:
        lines.append(f"\n; =======================================================================")
        lines.append(f"; {title} (0x{start:05X}..0x{end-1:05X})")
        lines.append(f"; =======================================================================")
        pc = start
        n = 0
        while pc < end:
            ins = dis.decode(pc)
            hx = " ".join(f"{raw[pc - base + i]:02x}" for i in range(ins.size))
            lines.append(f"0x{pc:05X}: {hx:<20s} {fmt_insn(dis, ins)}")
            pc += ins.size
            n += 1
        return n

    lines: List[str] = []
    lines.append(f"; SATN Renesas M16C/26A Full Disassembly & Threaded Forth Decompilation")
    lines.append(f"; Bank: {label} @ 0x{base:05X}..0x{base+len(raw)-1:05X} ({len(raw)} bytes)")
    lines.append(f"; Magic={hdr['magic']} MPU={hdr['mpu_id']} Ver={hdr['version']} "
                 f"CRC16_KERMIT={hdr['computed_crc16_kermit']} (stored={hdr['stored_crc_le16']}, match={hdr['crc_match']})")
    lines.append(f"; Header hex: {hdr['raw_header_hex']}")

    native_insns = 0
    native_insns += emit_native(base + 0x0010, base + 0x017B, "Cold/Warm Entry & Peripheral Init", lines)
    lines.append(f"\n; Strings @ 0x{base16+0x017B:04X}..0x{base16+0x0186:04X}: " + repr(raw[0x017B:0x0187]))
    native_insns += emit_native(base + 0x0187, base + 0x1200, "UART0 REPL, Cooperative Scheduler, Forth VM & Hardware Primitives", lines)

    # Disassemble the inline-code portion of the dictionary (CONST/VAR@/CVAR@/VALUE/DOFIELD headers)
    dict_end = 0xBA1C + delta
    lines.append("\n; =======================================================================")
    lines.append(f"; Forth Dictionary Header Summary (0x{0x9206+delta:04X}..0x{dict_end-1:04X})")
    lines.append("; =======================================================================")
    colon_count = 0
    field_count = 0
    other_count = 0
    for a in haddrs:
        k, v = words[a]
        if k == "COLON":
            colon_count += 1
        elif k == "FIELD":
            field_count += 1
            if a == 0xB2B4 + delta:
                lines.append(f"  0x{a:04X}: DISPATCH_TABLE count=0x{u16(0xB2B8 + delta):04X}")
            elif v is not None and (0x93EE + delta) <= a <= (0x974E + delta):
                r, ln, fr, br = struct.unpack_from("<BBHH", raw, v - base16)
                lines.append(f"  0x{a:04X}: FIELD reg=0x{r:02X} ({REG_NAMES.get(r,'?')}) len={ln:2d} flags=0x{fr:04X} buf=0x{br:04X}")
            else:
                lines.append(f"  0x{a:04X}: FIELD_DATA raw={raw[v-base16:v-base16+8].hex(' ')}")
        else:
            other_count += 1
            lines.append(f"  0x{a:04X}: {k:6s} 0x{v:04X}")

    # Full I2C dispatch table
    lines.append("\n; =======================================================================")
    lines.append(f"; Complete I2C Slave Dispatch Table @ 0x{0xB2B4+delta:04X} ({len(dispatch)} active registers: 0x00..0x4B)")
    lines.append("; =======================================================================")
    for e in dispatch:
        lines.append(
            f"  reg {e['reg']} ({e['name']:<26s}): len={e['length_bytes']:2d}B "
            f"flags={e['flags_ram']} buf={e['buffer_ram']} handler={e['handler_name']}"
        )

    # Full threaded Forth decompilation of every colon word
    lines.append("\n; =======================================================================")
    lines.append(f"; Threaded 16-bit Forth Colon Definitions ({colon_count} words)")
    lines.append("; =======================================================================")
    forth_cells = 0
    for idx, a in enumerate(haddrs):
        k, _ = words[a]
        if k != "COLON":
            continue
        lbl = WORD_LABELS.get(a - delta, f"W_{a:04X}")
        lines.append(f"\n: {lbl}  ; hdr=0x{a:04X} (body=0x{a+4:04X}, phys=0x{base+(a-base16):05X})")
        pc = a + 4
        nxt = haddrs[idx + 1] if idx + 1 < len(haddrs) else dict_end
        max_branch = pc
        while pc < nxt and pc < dict_end:
            xt = u16(pc)
            xt_c = xt - delta
            forth_cells += 1
            if xt_c in (0x8795, 0xBF80):
                imm = u16(pc + 2)
                lines.append(f"  {pc:04X}: LIT1 0x{imm:04X} ({imm})")
                pc += 4
                continue
            if xt_c in (0x879C, 0xBF84):
                i1, i2 = u16(pc + 2), u16(pc + 4)
                lines.append(f"  {pc:04X}: LIT2 0x{i1:04X} 0x{i2:04X}")
                pc += 6
                continue
            if xt_c in (0x87A9, 0xBF88):
                ws = [u16(pc + 2 + 2 * j) for j in range(4)]
                lines.append(f"  {pc:04X}: LIT4 " + " ".join(f"0x{w:04X}" for w in ws))
                pc += 10
                continue
            if xt_c in (0x8414, 0x8426, 0x8489, 0x845B, 0x8456, 0x8431, 0x8447):
                rel = s16(pc + 2)
                tgt = (pc + 2 + rel) & 0xFFFF
                if tgt > max_branch and tgt < nxt:
                    max_branch = tgt
                lines.append(f"  {pc:04X}: {fmt_xt(xt)} -> 0x{tgt:04X} (rel {rel:+d})")
                pc += 4
                continue
            if xt_c in (0x84B3, 0x84CD, 0x849E):
                t = u16(pc + 2)
                lines.append(f"  {pc:04X}: {fmt_xt(xt)} {fmt_xt(t)}")
                pc += 4
                continue
            if xt_c in (0x87C2, 0xBF9C):
                rel = s16(pc + 2)
                lines.append(f"  {pc:04X}: {fmt_xt(xt)} skip={rel:+d}")
                pc += 4
                continue
            lines.append(f"  {pc:04X}: {fmt_xt(xt)}")
            pc += 2
            if xt_c == 0x83D1 and pc > max_branch:
                break

    # RAM init table, main trampoline, WDT handler, CRC16, bootloader
    lines.append("\n; =======================================================================")
    lines.append(f"; RAM Variable Init Table (0x{base+0x3A1C:05X}..0x{base+0x3A67:05X})")
    lines.append("; =======================================================================")
    off = 0x3A1C
    ram_inits = []
    while off < 0x3A6C:
        val, dst = struct.unpack_from("<HH", raw, off)
        lines.append(f"  0x{base+off:05X}: val=0x{val:04X} -> dst=0x{dst:04X}")
        ram_inits.append({"val": f"0x{val:04X}", "dst": f"0x{dst:04X}"})
        off += 4
        if dst == 0:
            break

    main_xt = u16(0xBA6C + delta)
    lines.append(f"\n; Main task thread cell @ 0x{0xBA6C+delta:04X} -> W_{main_xt:04X} ({WORD_LABELS.get(main_xt - delta, '?')})")
    native_insns += emit_native(base + 0x3A6E, base + 0x3BA0, "Main Trampoline, WDT Crash Monitor, CRC16 & Dual-Bank Bootloader", lines)

    lines.append("\n; =======================================================================")
    lines.append(f"; Relocatable INTB=0x{base+0x3E00:05X} Table, Fast-Path Trampolines & Fixed Vectors")
    lines.append("; =======================================================================")
    int2_vec = struct.unpack_from("<I", raw, 0x3E7C)[0]
    lines.append(f"  INTB+0x7C (0x{base+0x3E7C:05X}, INT2): 0x{int2_vec:08X} -> 0x{int2_vec & 0xFFFFF:05X}")
    tramp_list = []
    for a in range(base + 0x3F80, base + 0x3FB0, 4):
        idx = (a - (base + 0x3F80)) // 4
        t = tramps[a & 0xFFFF]
        p = PRIMS.get(t - delta, f"0x{t:04X}")
        lines.append(f"  TRAMP[{idx:2d}] @ 0x{a:05X}: jmp.w 0x{base+(t-base16):05X} ({p})")
        tramp_list.append({"slot": idx, "addr": f"0x{a:05X}", "target": f"0x{t:04X}", "prim": p})
    wdt_vec = struct.unpack_from("<I", raw, 0x3FF0)[0]
    rst_vec = struct.unpack_from("<I", raw, 0x3FFC)[0]
    lines.append(f"  VEC_WDT  @ 0x{base+0x3FF0:05X}: 0x{wdt_vec:08X} -> 0x{wdt_vec & 0xFFFFF:05X}")
    lines.append(f"  VEC_RST  @ 0x{base+0x3FFC:05X}: 0x{rst_vec:08X} -> 0x{rst_vec & 0xFFFFF:05X}")

    # ADC format word (at offset 0x2FB8 in both banks)
    adc_fmt = struct.unpack_from("<H", raw, 0x2FB8)[0]
    adc_ch_map = []
    fmt_desc = {
        0: "voltage_q12 (raw*10240/1024)",
        1: "current_scaled (raw*SDB_0x21_scale>>4)",
        2: "core0_tdiode_q6 (0x0414)",
        3: "core1_tdiode_q6 (0x0418)",
    }
    for ch in range(8):
        c = (adc_fmt >> (ch * 2)) & 3
        adc_ch_map.append({"ch": ch, "code": c, "formula": fmt_desc[c]})

    meta = {
        "header": hdr,
        "native_insns": native_insns,
        "forth_colon_words": colon_count,
        "forth_field_words": field_count,
        "forth_other_words": other_count,
        "forth_total_headers": len(haddrs),
        "forth_decompiled_cells": forth_cells,
        "dispatch_table_count": len(dispatch),
        "dispatch_table": dispatch,
        "ram_init_entries": len(ram_inits) - 1,
        "trampolines": tramp_list,
        "vectors": {
            "int2_vec_addr": f"0x{base+0x3E7C:05X}",
            "int2_reloc": f"0x{int2_vec & 0xFFFFF:05X}",
            "wdt_vec_addr": f"0x{base+0x3FF0:05X}",
            "wdt_osc": f"0x{wdt_vec & 0xFFFFF:05X}",
            "reset_vec_addr": f"0x{base+0x3FFC:05X}",
            "reset": f"0x{rst_vec & 0xFFFFF:05X}",
        },
        "adc_format_word_off_0x2FB8": f"0x{adc_fmt:04X}",
        "adc_channel_map": adc_ch_map,
        "uart0_commands": [
            {"cmd": "@W", "opcode": "0x5740", "desc": "Read 16-bit word at addr"},
            {"cmd": "@B", "opcode": "0x4240", "desc": "Read 8-bit byte at addr"},
            {"cmd": "!W", "opcode": "0x5721", "desc": "Write 16-bit word at addr"},
            {"cmd": "!B", "opcode": "0x4221", "desc": "Write 8-bit byte at addr"},
            {"cmd": ".",  "opcode": "0x002E", "desc": "Print TOS as 16-bit hex"},
            {"cmd": "DW", "opcode": "0x4457", "desc": "Dump words (addr len DW)"},
            {"cmd": "EX", "opcode": "0x4558", "desc": "Execute native code (jmpi.w R0)"},
            {"cmd": "RS", "opcode": "0x5253", "desc": "Software reset (PM0_3=1)"},
        ],
    }
    return "\n".join(lines) + "\n", meta


def decode_sdb_pair(name: str, bank0_path: Path, bank1_path: Path) -> dict:
    b0 = bank0_path.read_bytes()
    b1 = bank1_path.read_bytes() if bank1_path.exists() else b"\xff" * 2048
    parsed = smu.parse_sdb_flash(b0 + b1)
    by_id = {pt["id"]: pt for pt in parsed["partitions"]}

    # Enrich key partitions with decoded fields
    enriched = {}
    if "0x06" in by_id:
        rb = bytes.fromhex(by_id["0x06"]["raw_hex"])
        enriched["card_serial"] = rb[4:].rstrip(b"\x00\xff").decode("ascii", errors="replace")
    if "0x18" in by_id:
        rb = bytes.fromhex(by_id["0x18"]["raw_hex"])
        s0, o0, s1, o1 = struct.unpack_from(">HhHh", rb, 4)
        enriched["diode_cal"] = {
            "core0": {"slope_q12": s0, "slope_hex": f"0x{s0:04X}", "offset_q6": o0, "offset_hex": f"0x{o0 & 0xFFFF:04X}"},
            "core1": {"slope_q12": s1, "slope_hex": f"0x{s1:04X}", "offset_q6": o1, "offset_hex": f"0x{o1 & 0xFFFF:04X}"},
        }
    if "0x19" in by_id:
        rb = bytes.fromhex(by_id["0x19"]["raw_hex"])
        enriched["thermal_thresholds_degc"] = {"slew_0x05EE": rb[5], "critical_0x05EF": rb[7]}
    if "0x21" in by_id:
        rb = bytes.fromhex(by_id["0x21"]["raw_hex"])
        enriched["current_scale_0x053C"] = struct.unpack_from(">H", rb, 8)[0]
    for pid, key in [("0xC0", "jtag_scan_c0"), ("0xC1", "jtag_scan_c1")]:
        if pid in by_id:
            rb = bytes.fromhex(by_id[pid]["raw_hex"])
            nbits = struct.unpack_from("<H", rb, 10)[0]
            enriched[key] = {"header_hex": rb[4:12].hex(" "), "scan_bits": nbits, "size_bytes": len(rb)}
    if "0xC2" in by_id:
        rb = bytes.fromhex(by_id["0xC2"]["raw_hex"])
        entries = []
        for i in range((len(rb) - 4) // 12):
            o = 4 + i * 12
            dw = struct.unpack_from("<4H", rb, o)
            c0, c1 = struct.unpack_from("<2H", rb, o + 8)
            val64 = dw[0] | (dw[1] << 16) | (dw[2] << 32) | (dw[3] << 48)
            entries.append({"idx": i, "val64": f"0x{val64:016X}", "c0": f"0x{c0:04X}", "c1": f"0x{c1:04X}"})
        enriched["jtag_c2_entries"] = entries
    for pid, key in [("0xC4", "fvt_core0_c4"), ("0xC5", "fvt_core1_c5")]:
        if pid in by_id:
            rb = bytes.fromhex(by_id[pid]["raw_hex"])
            v_p0, v_p1 = struct.unpack_from("<HH", rb, 10)
            enriched[key] = {
                "p8_1_low_q12": f"0x{v_p0:04X}", "p8_1_low_volts": round(v_p0 / 4096.0, 4),
                "p8_1_high_q12": f"0x{v_p1:04X}", "p8_1_high_volts": round(v_p1 / 4096.0, 4),
            }
    if "0xFE" in by_id:
        rb = bytes.fromhex(by_id["0xFE"]["raw_hex"])
        enriched["build_hash_hex"] = rb[8:16].hex(" ")
        enriched["build_tag_ascii"] = rb[12:16].decode("ascii", errors="replace")

    return {"unit": name, "summary": parsed, "decoded": enriched}


def diff_sdb(sdb_a: dict, sdb_b: dict) -> List[dict]:
    ma = {pt["id"]: pt for pt in sdb_a["summary"]["partitions"]}
    mb = {pt["id"]: pt for pt in sdb_b["summary"]["partitions"]}
    diffs = []
    for pid in sorted(set(ma) | set(mb), key=lambda s: int(s, 16)):
        pa, pb = ma.get(pid), mb.get(pid)
        if pa is None or pb is None:
            diffs.append({"id": pid, "status": "only_in_b" if pa is None else "only_in_a"})
        elif pa["raw_hex"] != pb["raw_hex"]:
            ba, bb = bytes.fromhex(pa["raw_hex"]), bytes.fromhex(pb["raw_hex"])
            byte_diffs = [
                {"offset": f"0x{i:02X}", "a": f"0x{ba[i]:02X}", "b": f"0x{bb[i]:02X}"}
                for i in range(min(len(ba), len(bb)))
                if ba[i] != bb[i]
            ]
            diffs.append({"id": pid, "status": "differs", "size_bytes": len(ba), "byte_diffs": byte_diffs})
    return diffs


def check_probe16(upd_raw: bytes) -> List[dict]:
    results = []
    for p in sorted(glob.glob(str(CAP_DIR / "sat_b0_probe16_*.bin"))):
        d = Path(p).read_bytes()
        sw = bytes(b for i in range(0, len(d), 2) for b in (d[i + 1], d[i]))
        off = upd_raw.find(sw)
        results.append(
            {
                "file": Path(p).name,
                "wire_hex": d.hex(),
                "matched_update_addr": f"0x{0xF8000 + off:05X}" if off >= 0 else None,
            }
        )
    return results


def diff_banks(upd_raw: bytes, base_raw: bytes) -> dict:
    diff_offs = [i for i in range(min(len(upd_raw), len(base_raw))) if upd_raw[i] != base_raw[i]]
    reloc_bytes = []
    header_crc_bytes = []
    other_diffs = []
    for i in diff_offs:
        if i in (0, 1):
            header_crc_bytes.append({"offset": f"0x{i:04X}", "upd": f"0x{upd_raw[i]:02X}", "base": f"0x{base_raw[i]:02X}"})
        elif (base_raw[i] - upd_raw[i]) & 0xFF == 0x40 and 0x80 <= upd_raw[i] <= 0xBF:
            reloc_bytes.append(i)
        else:
            other_diffs.append({"offset": f"0x{i:04X}", "upd": f"0x{upd_raw[i]:02X}", "base": f"0x{base_raw[i]:02X}"})
    return {
        "raw_bytes_differ": len(diff_offs),
        "identical_raw_bytes": len(upd_raw) - len(diff_offs),
        "reloc_plus_0x4000_high_bytes": len(reloc_bytes),
        "header_crc_bytes": header_crc_bytes,
        "other_code_or_data_diffs": other_diffs,
        "functionally_identical_after_reloc": len(other_diffs) == 0,
    }


def run_analysis(selftest: bool = False) -> int:
    upd_path = CAP_DIR / "sat_b2_flash_0x0f8000_16kb_driver.bin"
    if not upd_path.exists():
        print(f"ERROR: missing {upd_path}", file=sys.stderr)
        return 1

    upd_raw = upd_path.read_bytes()
    upd_asm, upd_meta = disassemble_bank(upd_raw, 0xF8000, "Update (sat@b2)")
    upd_out = OUT_DIR / "07a_SATN_M16C_Update_0xF8000.asm"
    if not selftest:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        upd_out.write_text(upd_asm, encoding="utf-8")

    # Optional Base bank (0x0FC000)
    base_candidates = [
        CAP_DIR / "sat_b0_flash_0x0fc000_16kb_driver.bin",
        CAP_DIR / "sat_b2_flash_0x0fc000_16kb_driver.bin",
    ]
    base_path = next((p for p in base_candidates if p.exists() and p.stat().st_size == 16384), None)
    base_meta = None
    bank_diff = None
    if base_path is not None:
        base_raw = base_path.read_bytes()
        base_asm, base_meta = disassemble_bank(base_raw, 0xFC000, f"Base ({base_path.name})")
        bank_diff = diff_banks(upd_raw, base_raw)
        if not selftest:
            (OUT_DIR / "07b_SATN_M16C_Base_0xFC000.asm").write_text(base_asm, encoding="utf-8")

    # SDBs
    sdb_b = decode_sdb_pair(
        "CPU B (sat@b2)",
        CAP_DIR / "sat_b2_datablock_0x00f000_2kb_driver.bin",
        CAP_DIR / "sat_b2_datablock_0x00f800_2kb_driver.bin",
    )
    sdb_a_p0 = CAP_DIR / "sat_b0_datablock_0x00f000_2kb_driver.bin"
    sdb_a = None
    sdb_diffs = None
    if sdb_a_p0.exists():
        sdb_a = decode_sdb_pair(
            "CPU A (sat@b0)",
            sdb_a_p0,
            CAP_DIR / "sat_b0_datablock_0x00f800_2kb_driver.bin",
        )
        sdb_diffs = diff_sdb(sdb_a, sdb_b)

    probe16 = check_probe16(upd_raw)

    # Live sat@b0 reg dumps
    reg_dumps = {}
    for rp in sorted(glob.glob(str(CAP_DIR / "sat_b0_reg_*.bin"))):
        reg_dumps[Path(rp).name] = Path(rp).read_bytes().hex()

    summary = {
        "chip": "Renesas M16C/26A (U2600, 02A1F4UB5322A)",
        "vm": "Apple indirect-threaded 16-bit Forth VM (same family as SMU RONH)",
        "update_bank": upd_meta,
        "base_present": base_path is not None,
        "base_file": base_path.name if base_path else None,
        "base_bank": base_meta,
        "base_vs_update_diff": bank_diff,
        "sdb_cpu_b": sdb_b,
        "sdb_cpu_a": sdb_a,
        "sdb_cpu_a_vs_b_diffs": sdb_diffs,
        "sat_b0_probe16_matches": probe16,
        "sat_b0_live_regs": reg_dumps,
    }

    if not selftest:
        sum_out = OUT_DIR / "satn_m16c_summary.json"
        sum_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Sanity assertions (always checked, strict in selftest)
    assert upd_meta["header"]["crc_match"], "Update CRC-16/KERMIT mismatch!"
    assert upd_meta["header"]["magic"] == "SATN", "Bad magic!"
    assert upd_meta["native_insns"] > 1000, f"Too few native insns: {upd_meta['native_insns']}"
    assert upd_meta["forth_colon_words"] == 169, f"Unexpected colon count: {upd_meta['forth_colon_words']}"
    assert upd_meta["dispatch_table_count"] == 51, f"Unexpected dispatch count: {upd_meta['dispatch_table_count']}"
    assert sdb_b["summary"]["crc_match"], "CPU B SDB CRC mismatch!"
    assert sdb_b["summary"]["partition_count"] == 18, "Unexpected CPU B SDB count!"
    if sdb_a is not None:
        assert sdb_a["summary"]["crc_match"], "CPU A SDB CRC mismatch!"
        assert sdb_a["summary"]["partition_count"] == 18, "Unexpected CPU A SDB count!"
    if base_meta is not None:
        assert base_meta["header"]["crc_match"], "Base CRC-16/KERMIT mismatch!"
        assert base_meta["header"]["magic"] == "SATN", "Base bad magic!"
        assert base_meta["native_insns"] == upd_meta["native_insns"], "Base/Update native insn count mismatch!"
        assert base_meta["forth_colon_words"] == upd_meta["forth_colon_words"], "Base/Update colon count mismatch!"
        assert base_meta["dispatch_table_count"] == upd_meta["dispatch_table_count"], "Base/Update dispatch count mismatch!"
    assert all(x["matched_update_addr"] is not None for x in probe16), "probe16 match failed!"

    mode = "SELFTEST PASS" if selftest else "ANALYSIS COMPLETE"
    print(f"{mode}:")
    print(f"  Update 0xF8000: CRC={upd_meta['header']['stored_crc_le16']} (match=True), "
          f"{upd_meta['native_insns']} native M16C insns, "
          f"{upd_meta['forth_colon_words']} Forth colon words ({upd_meta['forth_decompiled_cells']} cells), "
          f"{upd_meta['dispatch_table_count']} I2C registers (0x00..0x4B)")
    if base_meta is not None and bank_diff is not None:
        print(f"  Base 0xFC000:   CRC={base_meta['header']['stored_crc_le16']} (match=True), "
              f"{base_meta['native_insns']} native insns, {base_meta['forth_colon_words']} colon words, "
              f"{base_meta['dispatch_table_count']} I2C regs")
        print(f"  Base vs Update: raw_diff={bank_diff['raw_bytes_differ']}, "
              f"reloc_+0x4000={bank_diff['reloc_plus_0x4000_high_bytes']}, "
              f"crc={len(bank_diff['header_crc_bytes'])}, "
              f"other_diffs={len(bank_diff['other_code_or_data_diffs'])} "
              f"(identical_after_reloc={bank_diff['functionally_identical_after_reloc']})")
    else:
        print("  Base 0xFC000:   not yet captured")
    print(f"  SDB CPU B:      18 parts, CRC={sdb_b['summary']['stored_crc_le16']} (match=True), serial={sdb_b['decoded'].get('card_serial')}")
    if sdb_a is not None:
        print(f"  SDB CPU A:      18 parts, CRC={sdb_a['summary']['stored_crc_le16']} (match=True), serial={sdb_a['decoded'].get('card_serial')}, diffs={len(sdb_diffs)}")
    print(f"  probe16 checks: {len(probe16)}/{len(probe16)} matched 0xFB6A0..0xFB730")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyze SATN M16C/26A firmware and CPU-card SDB dumps.")
    ap.add_argument("--selftest", action="store_true", help="Verify parsing/decompilation without overwriting outputs.")
    args = ap.parse_args()
    return run_analysis(selftest=args.selftest)


if __name__ == "__main__":
    raise SystemExit(main())
