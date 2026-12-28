#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
LD_CROSS="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-ld"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
NM="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-nm"
ROOT64_SDK="/tmp/root64_sdk"
WORK="/tmp/ofc_appstore_mdfix_build"

rm -rf "$WORK"
mkdir -p "$WORK"

if [ ! -f "$ROOT64_SDK/usr/lib/libSystem.B.dylib" ]; then
  echo "ERROR: missing $ROOT64_SDK/usr/lib/libSystem.B.dylib (extract root64_link_libs.tar first)" >&2
  exit 1
fi

clang -target x86_64-apple-darwin12 -O2 -Wall -fno-common -fPIC -fno-stack-protector \
  -c -o "$WORK/ofc_commerce_mdfix.o" "$SRC_DIR/ofc_commerce_mdfix.c"

"$LD_CROSS" -arch x86_64 -dylib -macosx_version_min 10.8 \
  -syslibroot "$ROOT64_SDK" \
  -install_name /usr/local/ofc/ofc_commerce_mdfix.dylib \
  -compatibility_version 1.0.0 -current_version 1.0.0 \
  -o "$WORK/ofc_commerce_mdfix.dylib" \
  "$WORK/ofc_commerce_mdfix.o" \
  -L"$ROOT64_SDK/usr/lib" -L"$ROOT64_SDK/usr/lib/system" \
  -lobjc.A -lSystem.B -undefined dynamic_lookup

echo "=== ofc_commerce_mdfix.dylib (x86_64) ==="
"$OTOOL" -hv "$WORK/ofc_commerce_mdfix.dylib"
"$OTOOL" -L "$WORK/ofc_commerce_mdfix.dylib"
"$NM" -U "$WORK/ofc_commerce_mdfix.dylib" | head -n 20

cp -f "$WORK/ofc_commerce_mdfix.dylib" "$SRC_DIR/ofc_commerce_mdfix.dylib"
ls -la "$SRC_DIR/ofc_commerce_mdfix.dylib"
echo "GATE PASS: ofc_commerce_mdfix.dylib (x86_64) built cleanly"
