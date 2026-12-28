#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="/root/ofc_optical_build"
mkdir -p "$OUT_DIR"

CC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
SYSROOT="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"

"$CC" -std=gnu99 -O2 -Wall -Wextra -mcpu=7450 -mtune=970 -maltivec \
  -isysroot "$SYSROOT" \
  -mmacosx-version-min=10.5 \
  "$SCRIPT_DIR/ofc_optical_loopback.c" \
  -o "$OUT_DIR/ofc_optical_loopback" \
  -framework CoreAudio \
  -framework AudioToolbox \
  -framework ApplicationServices \
  -framework CoreFoundation \
  -lm \
  -Wl,-headerpad_max_install_names

echo "=== Binary info ==="
ls -lh "$OUT_DIR/ofc_optical_loopback"
"$OTOOL" -L "$OUT_DIR/ofc_optical_loopback"
if "$OTOOL" -L "$OUT_DIR/ofc_optical_loopback" | tail -n +2 | grep -qE '/root/|/opt/local/'; then
  echo "ERROR: forbidden /root/ or /opt/local/ dylib reference detected!" >&2
  exit 1
fi
cp "$OUT_DIR/ofc_optical_loopback" "$SCRIPT_DIR/ofc_optical_loopback"
sha256sum "$SCRIPT_DIR/ofc_optical_loopback"
