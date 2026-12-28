#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SRC_DIR/../.." && pwd)"
SDK="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
CC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
INT="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-install_name_tool"
WORK="/tmp/ofc_bios_installer_build"
OUT_TGZ="$REPO_ROOT/captures/ml_ppc_ofc1_build/Install-OFC-BIOS.app.tar.gz"
PAY_TGZ="$REPO_ROOT/captures/ml_ppc_ofc1_build/community_payload/Install-OFC-BIOS.app.tar.gz"

rm -rf "$WORK"
mkdir -p "$WORK/Install OFC-BIOS.app/Contents/MacOS" "$WORK/Install OFC-BIOS.app/Contents/Resources"

cat > "$WORK/Install OFC-BIOS.app/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>OFCBiosInstaller</string>
  <key>CFBundleIdentifier</key><string>org.ofc.biosinstaller</string>
  <key>CFBundleName</key><string>Install OFC-BIOS</string>
  <key>CFBundleDisplayName</key><string>Install OFC-BIOS</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>2.2.0</string>
  <key>CFBundleShortVersionString</key><string>2.2.0</string>
  <key>LSMinimumSystemVersion</key><string>10.5</string>
</dict>
</plist>
EOF

"$CC" -arch ppc -mmacosx-version-min=10.5 -isysroot "$SDK" \
  -std=gnu99 -O2 -fno-common -fobjc-exceptions -static-libgcc \
  -o "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller" \
  "$SRC_DIR/OFCBiosInstaller.m" \
  -framework Cocoa -framework Security

if "$OTOOL" -L "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller" | grep -q '/root/ofc_ppc_cross/.*libgcc_s'; then
  LIBGCC_REF="$("$OTOOL" -L "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller" | awk '/\/root\/ofc_ppc_cross\/.*libgcc_s/{print $1; exit}')"
  "$INT" -change "$LIBGCC_REF" /usr/lib/libgcc_s.1.dylib "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller"
fi

echo "=== MACH-O HEADER ==="
"$OTOOL" -h "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller"
echo "=== DYLIBS ==="
"$OTOOL" -L "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller"
if "$OTOOL" -L "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller" | grep -q '/root/'; then
  echo "ERROR: stray /root/ dylib reference found!" >&2
  exit 1
fi

chmod 755 "$WORK/Install OFC-BIOS.app" "$WORK/Install OFC-BIOS.app/Contents" "$WORK/Install OFC-BIOS.app/Contents/MacOS" "$WORK/Install OFC-BIOS.app/Contents/Resources" "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller"
chmod 644 "$WORK/Install OFC-BIOS.app/Contents/Info.plist"

mkdir -p "$(dirname "$OUT_TGZ")" "$(dirname "$PAY_TGZ")"
tar -C "$WORK" -czf "$OUT_TGZ" "Install OFC-BIOS.app"
cp -f "$OUT_TGZ" "$PAY_TGZ"
ls -la "$WORK/Install OFC-BIOS.app/Contents/MacOS/OFCBiosInstaller" "$OUT_TGZ"
echo "GATE PASS: Install OFC-BIOS.app v2.2.0 PPC32 built, zero /root/ refs"
