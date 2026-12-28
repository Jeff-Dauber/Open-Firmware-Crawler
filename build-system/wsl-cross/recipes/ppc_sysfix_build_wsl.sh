#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CC="/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc"

SDK="${OFC_PPC_SDK:-}"
if [ -z "$SDK" ]; then
    for cand in \
        "/root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk" \
        "/root/ofc_ppc_cross/SDKs/MacOSX10.5.sdk" \
        "/root/ofc_ppc_cross/powerpc-apple-darwin10/SDKs/MacOSX10.5.sdk" \
        "/root/MacOSX10.5.sdk" \
        "/root/sdk/MacOSX10.5.sdk" \
        "/opt/osxcross/SDK/MacOSX10.5.sdk" \
        "/root/ofc_sdk/MacOSX10.5.sdk"; do
        if [ -d "$cand" ]; then
            SDK="$cand"
            break
        fi
    done
fi

if [ -z "$SDK" ] || [ ! -d "$SDK" ]; then
    echo "ERROR: MacOSX10.5.sdk not found; set OFC_PPC_SDK" >&2
    exit 1
fi

echo "Building ofc_ppc_sysfix.dylib with CC=$CC SDK=$SDK"
"$CC" \
    -isysroot "$SDK" \
    -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 \
    -O2 -Wall -Wextra \
    -dynamiclib \
    -compatibility_version 1.0.0 -current_version 1.0.0 \
    -install_name /usr/local/ofc/ofc_ppc_sysfix.dylib \
    -o "$SCRIPT_DIR/ofc_ppc_sysfix.dylib" \
    "$SCRIPT_DIR/ofc_ppc_sysfix.c"

ls -la "$SCRIPT_DIR/ofc_ppc_sysfix.dylib"
