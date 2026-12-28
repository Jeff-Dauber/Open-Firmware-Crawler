#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SRC_DIR/../.." && pwd)"
SDK="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
CC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
INT="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-install_name_tool"
WORK="/tmp/ofc_companion_v2_build"

rm -rf "$WORK"
mkdir -p "$WORK/OFC-Companion.app/Contents/MacOS" "$WORK/OFC-Companion.app/Contents/Resources"

cat > "$WORK/OFC-Companion.app/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>OFCCompanion</string>
  <key>CFBundleIdentifier</key><string>org.ofc.companion</string>
  <key>CFBundleName</key><string>OFC-Companion</string>
  <key>CFBundleDisplayName</key><string>OFC-Companion</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>2.1.2</string>
  <key>CFBundleShortVersionString</key><string>2.1.2</string>
  <key>LSUIElement</key><true/>
  <key>LSMinimumSystemVersion</key><string>10.5</string>
</dict>
</plist>
EOF

"$CC" -arch ppc -mmacosx-version-min=10.5 -isysroot "$SDK" \
  -std=gnu99 -O2 -fno-common -fobjc-exceptions -static-libgcc \
  -o "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion" \
  "$SRC_DIR/OFCCompanion.m" \
  -framework Cocoa -framework IOKit -lpthread

if "$OTOOL" -L "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion" | grep -q '/root/ofc_ppc_cross/.*libgcc_s'; then
  LIBGCC_REF="$("$OTOOL" -L "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion" | awk '/\/root\/ofc_ppc_cross\/.*libgcc_s/{print $1; exit}')"
  "$INT" -change "$LIBGCC_REF" /usr/lib/libgcc_s.1.dylib "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion"
fi

echo "=== MACH-O HEADER ==="
"$OTOOL" -h "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion"
echo "=== DYLIBS ==="
"$OTOOL" -L "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion"
if "$OTOOL" -L "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion" | grep -q '/root/'; then
  echo "ERROR: stray /root/ dylib reference found!" >&2
  exit 1
fi

chmod 755 "$WORK/OFC-Companion.app" "$WORK/OFC-Companion.app/Contents" "$WORK/OFC-Companion.app/Contents/MacOS" "$WORK/OFC-Companion.app/Contents/Resources" "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion"
chmod 644 "$WORK/OFC-Companion.app/Contents/Info.plist"

tar -C "$WORK" -czf "$SRC_DIR/OFC-Companion.app.tar.gz" OFC-Companion.app
cp -f "$SRC_DIR/OFC-Companion.app.tar.gz" "$REPO_ROOT/captures/ml_ppc_ofc1_build/OFC-Companion.app.tar.gz"
cp -f "$SRC_DIR/OFC-Companion.app.tar.gz" "$REPO_ROOT/captures/ml_ppc_ofc1_build/community_payload/OFC-Companion.app.tar.gz"
ls -la "$WORK/OFC-Companion.app/Contents/MacOS/OFCCompanion" "$SRC_DIR/OFC-Companion.app.tar.gz"
echo "GATE PASS: OFC-Companion v2.1.2 PPC32 built, zero /root/ refs"
