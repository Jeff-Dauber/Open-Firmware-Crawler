#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
SDK_PPC="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
CC_PPC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
LD_CROSS="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-ld"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
INT="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-install_name_tool"
NM="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-nm"
ROOT64_SDK="/tmp/root64_sdk"
WORK="/tmp/ofc_icloud_nac_build"

rm -rf "$WORK"
mkdir -p "$WORK"

# 1. PPC32 ofc_aos_nac_shim.dylib
"$CC_PPC" -arch ppc -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 \
  -isysroot "$SDK_PPC" -O2 -Wall -fno-common -fobjc-exceptions \
  -dynamiclib \
  -install_name /usr/local/ofc/ofc_aos_nac_shim.dylib \
  -compatibility_version 1.0.0 -current_version 1.0.0 \
  -framework Foundation \
  -o "$WORK/ofc_aos_nac_shim.dylib" \
  "$SRC_DIR/ofc_aos_nac_shim.m"

if "$OTOOL" -L "$WORK/ofc_aos_nac_shim.dylib" | grep -q '/root/ofc_ppc_cross/.*libgcc_s'; then
  REF="$("$OTOOL" -L "$WORK/ofc_aos_nac_shim.dylib" | awk '/\/root\/ofc_ppc_cross\/.*libgcc_s/{print $1; exit}')"
  "$INT" -change "$REF" /usr/lib/libgcc_s.1.dylib "$WORK/ofc_aos_nac_shim.dylib"
fi

echo "=== ofc_aos_nac_shim.dylib (ppc) ==="
"$OTOOL" -L "$WORK/ofc_aos_nac_shim.dylib"
if "$OTOOL" -L "$WORK/ofc_aos_nac_shim.dylib" | grep -q '/root/'; then
  echo "ERROR: stray /root/ dylib ref in ofc_aos_nac_shim.dylib" >&2
  exit 1
fi
"$NM" -gU "$WORK/ofc_aos_nac_shim.dylib" | grep -E 'KxmB0CKvgWt|nDYmeMqvWb|t1BoNctgaUu66'

# 2. x86_64 ofc_aos_nac_x64 (runs under reroute64)
if [ ! -f "$ROOT64_SDK/usr/lib/libSystem.B.dylib" ]; then
  echo "ERROR: missing $ROOT64_SDK/usr/lib/libSystem.B.dylib (extract root64_link_libs.tar first)" >&2
  exit 1
fi

clang -target x86_64-apple-darwin12 -O2 -Wall -fno-common -fPIC -fno-stack-protector \
  -c -o "$WORK/ofc_aos_nac_x64.o" "$SRC_DIR/ofc_aos_nac_x64.c"

"$LD_CROSS" -arch x86_64 -macosx_version_min 10.8 \
  -syslibroot "$ROOT64_SDK" \
  -e _main \
  -o "$WORK/ofc_aos_nac_x64" \
  "$WORK/ofc_aos_nac_x64.o" \
  -L"$ROOT64_SDK/usr/lib" -L"$ROOT64_SDK/usr/lib/system" \
  -lobjc.A -lSystem.B -undefined dynamic_lookup

echo "=== ofc_aos_nac_x64 (x86_64) ==="
"$OTOOL" -hv "$WORK/ofc_aos_nac_x64"
"$OTOOL" -L "$WORK/ofc_aos_nac_x64"

cp -f "$WORK/ofc_aos_nac_shim.dylib" "$SRC_DIR/ofc_aos_nac_shim.dylib"
cp -f "$WORK/ofc_aos_nac_x64" "$SRC_DIR/ofc_aos_nac_x64"
ls -la "$SRC_DIR/ofc_aos_nac_shim.dylib" "$SRC_DIR/ofc_aos_nac_x64"
echo "GATE PASS: iCloud NAC PPC32 shim + x86_64 helper built cleanly"
