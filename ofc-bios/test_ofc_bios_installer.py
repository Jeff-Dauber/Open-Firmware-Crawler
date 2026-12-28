#!/usr/bin/env python3
"""Offline unit tests for tools/ofc_bios_nvram_helper.py."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ofc_bios_nvram_helper as h


def main():
    for good in (
        "PowerMac7,2", "PowerMac7,3", "PowerMac8,1", "PowerMac8,2",
        "PowerMac9,1", "PowerMac11,2", "PowerMac12,1",
    ):
        assert h.is_supported_g5_model(good) is True, good

    for bad in (
        "", "unknown", "MacPro5,1", "PowerMac3,6", "PowerBook6,7",
        "Macmini1,1", "Xserve1,1", "iMac14,2", "PowerMac11,3",
    ):
        assert h.is_supported_g5_model(bad) is False, bad

    # Quad SCOM cure preservation (install & restore-stock)
    assert h.merge_quad_scom_nvramrc("PowerMac11,2", "") == h.QUAD_SCOM_CURE
    merged = h.merge_quad_scom_nvramrc("PowerMac11,2", "devalias foo /pci")
    assert h.QUAD_SCOM_CURE in merged and "devalias foo /pci" in merged
    assert merged.count(h.QUAD_SCOM_CURE) == 1
    assert h.merge_quad_scom_nvramrc("PowerMac11,2", merged).count(h.QUAD_SCOM_CURE) == 1
    # Non-Quad G5 should not receive PowerMac11,2 SCOM op
    assert h.QUAD_SCOM_CURE not in h.merge_quad_scom_nvramrc("PowerMac12,1", "")

    # Blank-PRAM-safe dynamic hd:2..9 nvramrc builder checks
    q_nv = h.build_ofc_boot_nvramrc("PowerMac11,2")
    assert q_nv.startswith(h.QUAD_SCOM_CURE), q_nv
    assert ": ofc-boot" in q_nv and "hd:2,\\ofc_boot.fth" in q_nv and "hd:,\\ofc_boot.fth" in q_nv
    assert "hd:3" not in q_nv and "hd:4" not in q_nv, "No hardcoded partition!"
    assert "10000 alloc-mem" in q_nv and len(q_nv) < 600, len(q_nv)

    i_nv = h.build_ofc_boot_nvramrc("PowerMac12,1")
    assert h.QUAD_SCOM_CURE not in i_nv and i_nv.startswith("hex\r")
    assert ": ofc-boot" in i_nv and "hd:2,\\ofc_boot.fth" in i_nv

    assert "_kdp_ipstr" in h.POISONED_KEYS
    assert h.QUIET_BOOT_ARGS == "fn=1 wcte=1"

    # Install must refuse without --accept-risk
    assert h.do_install(False) == 3

    # Verify Objective-C installer source contains the exact same allowlist & disclaimer
    m_src = (HERE / "ofc_bios_installer" / "OFCBiosInstaller.m").read_text(encoding="utf-8")
    for mdl in h.ALLOWED_G5_MODELS:
        assert mdl in m_src, f"Missing {mdl} in OFCBiosInstaller.m"
    assert "USE AT YOUR OWN RISK" in m_src
    assert "AuthorizationExecuteWithPrivileges" in m_src
    assert "--accept-risk" in m_src
    assert "--restore-stock" in m_src

    print("PASS: test_ofc_bios_installer (7 allowed G5/iMac models, 9 rejected, SCOM cure preserved, risk disclaimer verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
