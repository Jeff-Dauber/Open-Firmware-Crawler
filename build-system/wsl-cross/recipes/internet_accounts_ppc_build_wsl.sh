#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
SDK_PPC="/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk"
CC_PPC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"
OTOOL="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool"
INT="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-install_name_tool"
NM="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-nm"
WORK="/tmp/ofc_iaplugins_ppc_build"

rm -rf "$WORK"
mkdir -p "$WORK"

# 1. Link-time stub dylib (never shipped; records clean two-level Mach-O ref)
"$CC_PPC" -arch ppc -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 \
  -isysroot "$SDK_PPC" -O2 -Wall -fno-common -fobjc-gc \
  -dynamiclib \
  -install_name /System/Library/PrivateFrameworks/InternetAccounts.framework/Versions/A/InternetAccounts \
  -compatibility_version 1.0.0 -current_version 1.0.0 \
  -framework Foundation \
  -o "$WORK/InternetAccounts" \
  "$SRC_DIR/ia_stub.m"

build_bundle() {
  local name="$1"
  local macro="$2"
  local out="$WORK/$name"
  "$CC_PPC" -arch ppc -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 \
    -isysroot "$SDK_PPC" -O2 -Wall -fno-common -fobjc-gc \
    -bundle -D"$macro" \
    -framework Foundation \
    "$WORK/InternetAccounts" \
    -o "$out" \
    "$SRC_DIR/ofc_iaplugins.m"

  if "$OTOOL" -L "$out" | grep -q '/root/ofc_ppc_cross/.*libgcc_s'; then
    local ref
    ref="$("$OTOOL" -L "$out" | awk '/\/root\/ofc_ppc_cross\/.*libgcc_s/{print $1; exit}')"
    "$INT" -change "$ref" /usr/lib/libgcc_s.1.dylib "$out"
  fi

  echo "=== $name (ppc MH_BUNDLE) ==="
  "$OTOOL" -hv "$out" | tail -n 3
  "$OTOOL" -L "$out"
  "$OTOOL" -s __OBJC __image_info "$out" | tail -n 2
  "$NM" -gU "$out" | grep 'objc_class_name'

  if "$OTOOL" -L "$out" | tail -n +2 | grep -qE '/root/|/tmp/'; then
    echo "ERROR: stray /root/ or /tmp/ dylib ref in $name" >&2
    exit 1
  fi
  if ! "$OTOOL" -s __OBJC __image_info "$out" | grep -qE '00000002|00 00 00 02'; then
    echo "ERROR: missing OBJC_IMAGE_SUPPORTS_GC (0x2) in $name" >&2
    exit 1
  fi
  cp -f "$out" "$SRC_DIR/$name"
}

build_bundle "Mail" "IA_TARGET_MAIL"
build_bundle "AddressBook" "IA_TARGET_AB"
build_bundle "Notes" "IA_TARGET_NOTES"

ls -la "$SRC_DIR/Mail" "$SRC_DIR/AddressBook" "$SRC_DIR/Notes"
echo "GATE PASS: All 3 PPC32 dual-mode GC InternetAccounts plugins built cleanly"
