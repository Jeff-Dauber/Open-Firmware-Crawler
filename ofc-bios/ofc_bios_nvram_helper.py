#!/usr/bin/python
"""
ofc_bios_nvram_helper.py v2.2.1 -- Hardware-checked persistent NVRAM installer
and stock-boot restorer for OFC-BIOS v2.2.0.

ONLY supports Power Mac G5 desktops (PowerMac7,2 / 7,3 / 9,1 / 11,2) and
iMac G5s (PowerMac8,1 / 8,2 / 12,1). Strictly preserves the 42-byte PowerMac11,2
1.25 GHz SCOM cure inside nvramrc on BOTH --install AND --restore-stock!
Safe from a completely blank PRAM-reset NVRAM: writes a self-contained,
hd:2..9-scanning : ofc-boot ... ; loader and quiet boot-args="fn=1 wcte=1".

Python 2.6 and Python 3.x compatible.
"""
import json
import os
import shutil
import subprocess
import sys

VERSION = "2.2.1"
ALLOWED_G5_MODELS = (
    "PowerMac7,2",
    "PowerMac7,3",
    "PowerMac8,1",
    "PowerMac8,2",
    "PowerMac9,1",
    "PowerMac11,2",
    "PowerMac12,1",
)
QUAD_MODEL_PREFIX = "PowerMac11,2"
QUAD_SCOM_CURE = "hex 0 0 aa001 scom! 80035469 0 aa001 scom!"
POISONED_KEYS = ("load-size", "aapl,debug-mb", "_kdp_ipstr")
QUIET_BOOT_ARGS = "fn=1 wcte=1"
BIOS_STAGE_DIR = "/Users/Shared/OFC Tools/BIOS"

OFC_BOOT_LOADER_LINES = (
    "0 value _l 0 value _b",
    ": _o 20 alloc-mem to _b 0 a 2 do drop",
    '" hd:2,\\ofc_boot.fth" dup >r _b swap move',
    "i 30 + _b 3 + c! _b r> ['] open-dev catch if 2drop 0 then",
    "?dup if _b 20 free-mem 0 to _b unloop exit then 0 loop",
    "_b 20 free-mem 0 to _b",
    "dup 0= if drop \" hd:,\\ofc_boot.fth\" ['] open-dev catch if 2drop 0 then then ;",
    ": _w 0 5 0 do drop _o ?dup if unloop exit then 190 ms 0 loop ;",
    ": ofc-boot _w ?dup if >r 10000 alloc-mem to _l",
    '_l " load" r@ $call-method r> close-dev 0 max',
    "_l swap ['] evaluate catch if 2drop then",
    "_l 10000 free-mem then mac-boot ;",
)


def build_ofc_boot_nvramrc(model):
    """Build a self-contained, blank-PRAM-safe nvramrc with dynamic hd:2..9 discovery."""
    lines = []
    if model and model.strip().startswith(QUAD_MODEL_PREFIX):
        lines.append(QUAD_SCOM_CURE)
    else:
        lines.append("hex")
    lines.extend(OFC_BOOT_LOADER_LINES)
    return "\r".join(lines)


def is_supported_g5_model(model):
    if not model:
        return False
    m = model.strip()
    return m in ALLOWED_G5_MODELS


def merge_quad_scom_nvramrc(model, existing_nvramrc):
    """Ensure PowerMac11,2 keeps the 42-byte 1.25 GHz SCOM cure in nvramrc."""
    cur = (existing_nvramrc or "").strip()
    if not model or not model.strip().startswith(QUAD_MODEL_PREFIX):
        return cur
    if QUAD_SCOM_CURE in cur:
        return cur
    if not cur:
        return QUAD_SCOM_CURE
    return QUAD_SCOM_CURE + "\r" + cur


def _run(argv):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    if not isinstance(out, str):
        out = out.decode("utf-8", "replace")
    if not isinstance(err, str):
        err = err.decode("utf-8", "replace")
    return p.returncode, out, err


def get_hw_model():
    rc, out, _ = _run(["/usr/sbin/sysctl", "-n", "hw.model"])
    return out.strip() if rc == 0 else "unknown"


def _nvram_get(key):
    rc, out, _ = _run(["/usr/sbin/nvram", key])
    if rc != 0:
        return ""
    if "\t" in out:
        return out.split("\t", 1)[1].strip()
    return out.strip()


def _nvram_set(key, val):
    rc, out, err = _run(["/usr/sbin/nvram", "%s=%s" % (key, val)])
    if rc != 0:
        raise RuntimeError("nvram set %s failed (rc=%d): %s %s" % (key, rc, out, err))


def _nvram_del(key):
    _run(["/usr/sbin/nvram", "-d", key])


def _stage_bios_files_to_root():
    copied = []
    if not os.path.exists("/ofc_bios_v2.fth") and os.path.isdir(BIOS_STAGE_DIR):
        for fn in sorted(os.listdir(BIOS_STAGE_DIR)):
            if fn.endswith(".fth"):
                src = os.path.join(BIOS_STAGE_DIR, fn)
                dst = "/" + fn
                shutil.copyfile(src, dst)
                os.chown(dst, 0, 0)
                os.chmod(dst, int("644", 8))
                copied.append(dst)
    if os.path.exists("/ofc_bios_v2.fth"):
        for alias in ("/ofc_boot.fth", "/ofc_bios.fth"):
            if not os.path.exists(alias):
                shutil.copyfile("/ofc_bios_v2.fth", alias)
                os.chown(alias, 0, 0)
                os.chmod(alias, int("644", 8))
                copied.append(alias)
    return copied


def build_status_dict(model=None):
    m = model if model is not None else get_hw_model()
    nvrc = _nvram_get("nvramrc")
    return {
        "version": VERSION,
        "supported": is_supported_g5_model(m),
        "model": m,
        "allowed_models": list(ALLOWED_G5_MODELS),
        "bios_files_present": os.path.exists("/ofc_boot.fth") and os.path.exists("/ofc_bios_v2.fth"),
        "stage_dir_present": os.path.exists(os.path.join(BIOS_STAGE_DIR, "ofc_bios_v2.fth")),
        "boot_command": _nvram_get("boot-command"),
        "use_nvramrc": _nvram_get("use-nvramrc?"),
        "has_quad_scom_cure": (QUAD_SCOM_CURE in nvrc),
    }


def do_install(accept_risk):
    if not accept_risk:
        sys.stderr.write("REFUSED: --accept-risk is required to acknowledge hardware risk disclaimer.\n")
        return 3
    model = get_hw_model()
    if not is_supported_g5_model(model):
        sys.stderr.write(
            "REFUSED: Unsupported model %r. OFC-BIOS v%s supports ONLY Power Mac G5 desktops and iMac G5s: %s\n"
            % (model, VERSION, ", ".join(ALLOWED_G5_MODELS))
        )
        return 2
    copied = _stage_bios_files_to_root()
    if not os.path.exists("/ofc_boot.fth") or not os.path.exists("/ofc_bios_v2.fth"):
        sys.stderr.write("ERROR: /ofc_boot.fth or /ofc_bios_v2.fth not found (and missing from %s).\n" % BIOS_STAGE_DIR)
        return 4
    for pk in POISONED_KEYS:
        _nvram_del(pk)
    ram_sz = _nvram_get("ram-size").lower()
    if ram_sz in ("0x2000000", "2000000", "33554432", "0x20000000"):
        _nvram_del("ram-size")
    nvrc = build_ofc_boot_nvramrc(model)
    _nvram_set("nvramrc", nvrc)
    _nvram_set("use-nvramrc?", "true")
    _nvram_set("boot-command", "ofc-boot")
    cur_bargs = _nvram_get("boot-args")
    if (not cur_bargs) or ("-v" in cur_bargs.split()) or ("debug=" in cur_bargs):
        _nvram_set("boot-args", QUIET_BOOT_ARGS)
    sys.stdout.write(
        "OK: Installed OFC-BIOS v%s persistent boot-command=ofc-boot on %s (staged=%d files, nvramrc=%dB, SCOM_guard=%s).\n"
        % (VERSION, model, len(copied), len(nvrc), model.startswith(QUAD_MODEL_PREFIX))
    )
    return 0


def do_restore_stock():
    model = get_hw_model()
    if not is_supported_g5_model(model):
        sys.stderr.write("REFUSED: Unsupported model %r.\n" % (model,))
        return 2
    if model.startswith(QUAD_MODEL_PREFIX):
        raw_lines = [ln for ln in _nvram_get("nvramrc").replace("\r\n", "\r").replace("\n", "\r").split("\r") if ln.strip()]
        kept = [
            ln for ln in raw_lines
            if ("ofc-boot" not in ln and "ofc_boot.fth" not in ln and ": _o " not in ln and ": _w " not in ln and "0 value _l" not in ln)
        ]
        merged = merge_quad_scom_nvramrc(model, "\r".join(kept))
        _nvram_set("nvramrc", merged)
        _nvram_set("use-nvramrc?", "true")
    _nvram_set("boot-command", "mac-boot")
    if not _nvram_get("boot-args"):
        _nvram_set("boot-args", QUIET_BOOT_ARGS)
    sys.stdout.write(
        "OK: Restored stock Apple boot (boot-command=mac-boot) on %s (PowerMac11,2 SCOM cure preserved=%s).\n"
        % (model, model.startswith(QUAD_MODEL_PREFIX))
    )
    return 0


def main(argv):
    if "--check-json" in argv:
        sys.stdout.write(json.dumps(build_status_dict(), indent=2, sort_keys=True) + "\n")
        return 0
    if "--install" in argv:
        return do_install("--accept-risk" in argv)
    if "--restore-stock" in argv:
        return do_restore_stock()
    sys.stdout.write("Usage: ofc_bios_nvram_helper.py [--check-json | --install --accept-risk | --restore-stock]\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
