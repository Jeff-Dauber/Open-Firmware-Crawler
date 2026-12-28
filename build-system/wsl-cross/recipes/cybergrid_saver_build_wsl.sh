#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
SDK="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
CC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
BUNDLE="$SRC_DIR/OFC_CyberGrid.saver"

rm -rf "$BUNDLE"
mkdir -p "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
cp "$SRC_DIR/Info.plist" "$BUNDLE/Contents/Info.plist"

"$CC" -arch ppc -mmacosx-version-min=10.5 -isysroot "$SDK" \
    -O2 -bundle -fno-common -fobjc-exceptions -static-libgcc \
    -o "$BUNDLE/Contents/MacOS/OFC_CyberGrid" \
    "$SRC_DIR/OFCCyberGridView.m" \
    -framework Cocoa -framework ScreenSaver -framework OpenGL \
    -lm

# Also rewrite any stray /root/ libgcc_s path to system /usr/lib/libgcc_s.1.dylib
INT="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-install_name_tool"
if "$OTOOL" -L "$BUNDLE/Contents/MacOS/OFC_CyberGrid" | grep -q '/root/ofc_ppc_cross/.*libgcc_s'; then
    LIBGCC_REF="$("$OTOOL" -L "$BUNDLE/Contents/MacOS/OFC_CyberGrid" | awk '/\/root\/ofc_ppc_cross\/.*libgcc_s/{print $1; exit}')"
    "$INT" -change "$LIBGCC_REF" /usr/lib/libgcc_s.1.dylib "$BUNDLE/Contents/MacOS/OFC_CyberGrid"
fi

echo "=== BUILT BUNDLE ==="
ls -la "$BUNDLE/Contents/MacOS/OFC_CyberGrid"
"$OTOOL" -L "$BUNDLE/Contents/MacOS/OFC_CyberGrid"
if "$OTOOL" -L "$BUNDLE/Contents/MacOS/OFC_CyberGrid" | grep -q '/root/'; then
    echo "ERROR: stray /root/ dylib reference found!" >&2
    exit 1
fi
echo "GATE PASS: zero /root/ refs"
