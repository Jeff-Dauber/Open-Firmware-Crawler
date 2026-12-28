#!/usr/bin/env python3
"""Test suite for tools/ofc_optical_loopback (CLI --help, --probe schema, offline fixtures)."""
from __future__ import print_function

import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BIN = os.environ.get("OFC_OPTICAL_BIN", os.path.join(SCRIPT_DIR, "ofc_optical_loopback"))
DEFAULT_TARGET_BIN = "/usr/local/ofc/ofc_optical_loopback"

REQUIRED_PROBE_KEYS = ("ok", "version", "mode", "default_output_id", "default_input_id", "devices")
REQUIRED_DEVICE_KEYS = (
    "id", "name", "dir", "input_channels", "output_channels",
    "sample_rate", "available_rates", "data_sources", "clock_sources",
    "jack_connected", "running_somewhere", "volume", "mute",
)
REQUIRED_LOOPBACK_KEYS = (
    "ok", "loopback_detected", "rate", "clock_source",
    "rx_rms_l", "rx_rms_r", "rx_peak_l", "rx_peak_r",
    "lr_separation_db", "corr_snr_db", "roundtrip_samples", "roundtrip_latency_ms",
    "dropouts", "sample_slips", "dc_offset_l", "dc_offset_r", "mSampleTime_gaps",
)
REQUIRED_AVSYNC_KEYS = (
    "ok", "flash_count", "pip_count", "paired_count", "offsets_ms",
    "av_sync_mean_ms", "av_sync_min_ms", "av_sync_max_ms", "av_sync_stddev_ms",
    "drift_ms_per_min", "loopback_detected",
)
REQUIRED_MONITOR_SAMPLE_KEYS = (
    "t_s", "rx_rms_l", "rx_rms_r", "rx_peak", "active",
    "dropouts", "mSampleTime_delta", "sample_rate_actual",
)


def validate_probe_json(obj):
    assert isinstance(obj, dict), "probe JSON must be an object"
    for k in REQUIRED_PROBE_KEYS:
        assert k in obj, "missing probe key: " + k
    assert obj["ok"] is True
    assert obj["mode"] == "probe"
    assert isinstance(obj["devices"], list) and len(obj["devices"]) >= 1
    for dev in obj["devices"]:
        for k in REQUIRED_DEVICE_KEYS:
            assert k in dev, "missing device key: " + k
        assert dev["dir"] in ("IN", "OUT", "INOUT", "NONE")
        assert isinstance(dev["available_rates"], list)
        assert isinstance(dev["data_sources"], list)
        assert isinstance(dev["clock_sources"], list)
        for src in dev["data_sources"] + dev["clock_sources"]:
            assert "id" in src and "fourcc" in src and "name" in src and "active" in src
            assert isinstance(src["active"], bool)
    return True


def validate_loopback_json(obj):
    assert isinstance(obj, dict)
    for k in REQUIRED_LOOPBACK_KEYS:
        assert k in obj, "missing loopback key: " + k
    assert isinstance(obj["loopback_detected"], bool)
    assert isinstance(obj["dropouts"], int)
    assert isinstance(obj["mSampleTime_gaps"], int)
    return True


def validate_avsync_json(obj):
    assert isinstance(obj, dict)
    for k in REQUIRED_AVSYNC_KEYS:
        assert k in obj, "missing av-sync key: " + k
    assert isinstance(obj["offsets_ms"], list)
    assert obj["paired_count"] == len(obj["offsets_ms"])
    assert isinstance(obj["loopback_detected"], bool)
    return True


def validate_monitor_json(obj):
    assert isinstance(obj, dict)
    assert obj.get("ok") is True and obj.get("mode") == "monitor"
    assert isinstance(obj.get("samples"), list)
    for s in obj["samples"]:
        for k in REQUIRED_MONITOR_SAMPLE_KEYS:
            assert k in s, "missing monitor sample key: " + k
        assert isinstance(s["active"], bool)
    return True


def test_offline_fixtures():
    probe_fixture = {
        "ok": True,
        "version": "1.0.0",
        "mode": "probe",
        "default_output_id": 39,
        "default_input_id": 39,
        "devices": [
            {
                "id": 39,
                "name": "Built-in Audio",
                "dir": "INOUT",
                "input_channels": 2,
                "output_channels": 2,
                "is_default_output": True,
                "is_default_input": True,
                "sample_rate": 48000.0,
                "actual_sample_rate": 48000.0,
                "available_rates": [32000, 44100, 48000, 64000, 88200, 96000],
                "data_sources": [
                    {"id": 1936745574, "fourcc": "spdf", "name": "spdf", "scope": "out", "active": False},
                    {"id": 1769173099, "fourcc": "ispk", "name": "ispk", "scope": "out", "active": True},
                ],
                "clock_sources": [
                    {"id": 1768846368, "fourcc": "int ", "name": "int ", "scope": "glob", "active": True},
                    {"id": 1702392864, "fourcc": "ext ", "name": "ext ", "scope": "glob", "active": False},
                ],
                "jack_connected": False,
                "running_somewhere": False,
                "volume": 0.4375,
                "mute": False,
            },
            {
                "id": 33,
                "name": "DeviceName3",
                "dir": "IN",
                "input_channels": 2,
                "output_channels": 0,
                "is_default_output": False,
                "is_default_input": False,
                "sample_rate": 48000.0,
                "actual_sample_rate": 48000.0,
                "available_rates": [32000, 44100, 48000, 64000, 88200, 96000],
                "data_sources": [
                    {"id": 1936745574, "fourcc": "spdf", "name": "spdf", "scope": "in", "active": True},
                ],
                "clock_sources": [],
                "jack_connected": False,
                "running_somewhere": False,
                "volume": None,
                "mute": None,
            },
        ],
    }
    validate_probe_json(probe_fixture)

    loop_fixture = {
        "ok": True,
        "loopback_detected": True,
        "rate": 48000,
        "clock_source": "InternalClock (device-default)",
        "rx_rms_l": 0.162017,
        "rx_rms_r": 0.162017,
        "rx_peak_l": 0.649994,
        "rx_peak_r": 0.649994,
        "lr_separation_db": 148.04,
        "corr_snr_db": 33.85,
        "roundtrip_samples": 4,
        "roundtrip_latency_ms": 0.083,
        "dropouts": 0,
        "sample_slips": 14.81,
        "dc_offset_l": 0.0,
        "dc_offset_r": 0.0,
        "mSampleTime_gaps": 0,
    }
    validate_loopback_json(loop_fixture)

    av_fixture = {
        "ok": True,
        "flash_count": 5,
        "pip_count": 5,
        "paired_count": 5,
        "offsets_ms": [1.0, 2.0, 1.5, 2.5, 1.8],
        "av_sync_mean_ms": 1.76,
        "av_sync_min_ms": 1.0,
        "av_sync_max_ms": 2.5,
        "av_sync_stddev_ms": 0.50,
        "drift_ms_per_min": 0.12,
        "loopback_detected": True,
    }
    validate_avsync_json(av_fixture)

    mon_fixture = {
        "ok": True,
        "mode": "monitor",
        "samples": [
            {
                "t_s": 10.0,
                "rx_rms_l": 0.12,
                "rx_rms_r": 0.12,
                "rx_peak": 0.55,
                "active": True,
                "dropouts": 0,
                "mSampleTime_delta": 480000.0,
                "sample_rate_actual": 48000.0,
            }
        ],
    }
    validate_monitor_json(mon_fixture)

    # Negative validation checks
    try:
        validate_probe_json({"ok": False})
        raise AssertionError("Should reject invalid probe JSON")
    except AssertionError:
        pass
    try:
        validate_avsync_json({"ok": True, "flash_count": 1, "pip_count": 1, "paired_count": 2,
                              "offsets_ms": [1.0], "av_sync_mean_ms": 1.0, "av_sync_min_ms": 1.0,
                              "av_sync_max_ms": 1.0, "av_sync_stddev_ms": 0.0,
                              "drift_ms_per_min": 0.0, "loopback_detected": True})
        raise AssertionError("Should reject mismatched paired_count")
    except AssertionError:
        pass


def test_source_and_binary_presence():
    src = os.path.join(SCRIPT_DIR, "ofc_optical_loopback.c")
    if os.path.isfile(src):
        fh = open(src, "r")
        try:
            txt = fh.read()
        finally:
            fh.close()
        for flag in ("--probe", "--loopback-test", "--av-sync", "--monitor", "--screen-hash", "--help"):
            assert flag in txt, "Missing mode flag in source: " + flag
        assert "CGDisplayCreateImageForRect" in txt
        assert "AudioDeviceCreateIOProcID" in txt
        assert "mHostTime" in txt
    elif sys.platform != "darwin":
        raise AssertionError("Missing C source on non-Darwin host: " + src)


def test_live_binary_if_darwin():
    if sys.platform != "darwin":
        return False
    bin_path = DEFAULT_TARGET_BIN if os.path.isfile(DEFAULT_TARGET_BIN) else DEFAULT_BIN
    assert os.path.isfile(bin_path), "Missing binary: " + bin_path

    p_help = subprocess.Popen([bin_path, "--help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out_h, _ = p_help.communicate()
    assert p_help.returncode == 0
    out_h_s = out_h.decode("utf-8", "replace")
    for flag in ("--probe", "--loopback-test", "--av-sync", "--monitor", "--screen-hash"):
        assert flag in out_h_s, "Missing flag in --help output: " + flag

    p_probe = subprocess.Popen([bin_path, "--probe"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out_p, err_p = p_probe.communicate()
    assert p_probe.returncode == 0, "probe failed: " + err_p.decode("utf-8", "replace")
    data = json.loads(out_p.decode("utf-8", "replace"))
    validate_probe_json(data)
    return True


def run_all():
    test_offline_fixtures()
    test_source_and_binary_presence()
    ran_live = test_live_binary_if_darwin()
    label = "offline + live Darwin --help/--probe" if ran_live else "offline fixtures + source contract (non-Darwin host)"
    print("[PASS] test_ofc_optical_loopback.py: ALL OK ({0})".format(label))
    return 0


if __name__ == "__main__":
    sys.exit(run_all())
