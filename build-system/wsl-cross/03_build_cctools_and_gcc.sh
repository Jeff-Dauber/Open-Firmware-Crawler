#!/usr/bin/env bash
# 03_build_cctools_and_gcc.sh
# Build tpoechtrager/cctools-port (ld64, as, ar, ranlib, nm, otool, strip, lipo)
# and a powerpc-apple-darwin10 cross-GCC (default GCC_VER=12.4.0, configurable
# e.g. GCC_VER=10.5.0) targeting MacOSX10.5.sdk in $HOME/ofc_ppc_cross/.
#
# Why default GCC_VER=12.4.0:
#   Tests whether GCC 12.x avoids GCC 10.5.0's -mcpu=970 TARGET_POWERPC64
#   codegen bug (emitting `li r4,0` for stack addresses at -O2/-O3). The
#   smoke test and mozconfig keep `-O2 -mcpu=7450 -mtune=970 -maltivec` as the
#   verified safe 32-bit PPC970MP baseline.

set -euo pipefail

TARGET="powerpc-apple-darwin10"
PREFIX="${PREFIX:-$HOME/ofc_ppc_cross}"
SYSROOT_BASE="${SYSROOT_BASE:-$HOME/ofc_ppc_sysroot}"
SDK_DIR="${SDK_DIR:-$SYSROOT_BASE/Developer_PPC/SDKs/MacOSX10.5.sdk}"
SRC_DIR="${SRC_DIR:-$HOME/ofc_ppc_src}"
BUILD_DIR="${BUILD_DIR:-$HOME/ofc_ppc_build}"

GCC_VER="${GCC_VER:-12.4.0}"
CCTOOLS_REPO="${CCTOOLS_REPO:-https://github.com/tpoechtrager/cctools-port.git}"
CCTOOLS_REF="${CCTOOLS_REF:-877.8-ld64-253.9-ppc}"
JOBS="${JOBS:-$(nproc)}"

if [[ ! -f "$SDK_DIR/usr/include/stdio.h" ]]; then
    echo "ERROR: MacOSX10.5.sdk not found at: $SDK_DIR" >&2
    echo "       Run ./02_pull_target_sysroot.sh <ssh-key> first." >&2
    exit 1
fi

mkdir -p "$PREFIX" "$SRC_DIR" "$BUILD_DIR"
export PATH="$PREFIX/bin:$PATH"
export MACOSX_DEPLOYMENT_TARGET="10.5"

# ==============================================================================
# Step 1: Build tpoechtrager/cctools-port (ld64 + Mach-O binutils)
# ==============================================================================
CCTOOLS_SRC="$SRC_DIR/cctools-port"
if [[ ! -d "$CCTOOLS_SRC/.git" ]] || [[ "$(git -C "$CCTOOLS_SRC" rev-parse --abbrev-ref HEAD 2>/dev/null)" != "$CCTOOLS_REF" ]]; then
    echo "[1/4] Cloning tpoechtrager/cctools-port ($CCTOOLS_REF)..."
    rm -rf "$CCTOOLS_SRC"
    git clone --depth=1 --branch "$CCTOOLS_REF" "$CCTOOLS_REPO" "$CCTOOLS_SRC"
else
    echo "[1/4] Reusing existing cctools-port ($CCTOOLS_REF) source at $CCTOOLS_SRC"
fi

echo "[2/4] Building cctools-port (ld64, as, ar, ranlib, nm, otool, strip, lipo) for $TARGET..."
pushd "$CCTOOLS_SRC/cctools" >/dev/null
if [[ ! -f "./configure" ]]; then
    ./autogen.sh
fi
popd >/dev/null

CCTOOLS_BUILD="$BUILD_DIR/cctools-port"
rm -rf "$CCTOOLS_BUILD"
mkdir -p "$CCTOOLS_BUILD"
pushd "$CCTOOLS_BUILD" >/dev/null

# Apply OFC PPC32 branch-island fix (merges GCC 12 __text_cold/__text_hot into __text,
# resets caller kindAddAddend on island redirects, and adds _finalTarget.offset in PPCBranchIslandAtom).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BI_PATCH="$SCRIPT_DIR/ld64_253_9_ppc_branch_island.patch"
if [[ -f "$BI_PATCH" ]] && ! grep -q 'OFC-Net PPC32 fix: merge GCC 12' "$CCTOOLS_SRC/cctools/ld64/src/ld/passes/branch_island.cpp"; then
    echo "Applying $BI_PATCH..."
    git -C "$CCTOOLS_SRC" apply "$BI_PATCH"
fi

# Work around clang-21 strictness on ld64's unused Blob::clone() (BlobCore has no clone())
python3 - "$CCTOOLS_SRC/cctools/ld64/src/ld/code-sign-blobs/blob.h" << 'PY'
import sys
p = sys.argv[1]
s = open(p).read()
for old in [
    "return specific(this->BlobCore::clone());",
    "return specific(static_cast<const BlobCore *>(this)->clone());",
]:
    if old in s:
        s = s.replace(old, "return NULL;")
open(p, "w").write(s)
PY

# clang/clang++ builds ld64 cleanly on Ubuntu; fall back to gcc/g++ if desired.
CC="${HOST_CCTOOLS_CC:-clang}" \
CXX="${HOST_CCTOOLS_CXX:-clang++}" \
"$CCTOOLS_SRC/cctools/configure" \
    --prefix="$PREFIX" \
    --target="$TARGET"

make -j"$JOBS"
make install
popd >/dev/null

# Ensure $PREFIX/$TARGET/bin has unprefixed tool symlinks expected by GCC/ld
mkdir -p "$PREFIX/$TARGET/bin"
for tool in ar as ld lipo nm otool ranlib strip libtool; do
    if [[ -x "$PREFIX/bin/${TARGET}-${tool}" ]]; then
        ln -sf "../../bin/${TARGET}-${tool}" "$PREFIX/$TARGET/bin/${tool}"
    fi
done

# No-op dsymutil stub (Linux has no macOS dsymutil; collect2 invokes it on -g links)
for ds in dsymutil "${TARGET}-dsymutil"; do
    cat > "$PREFIX/bin/$ds" <<'EOS'
#!/bin/sh
exit 0
EOS
    chmod +x "$PREFIX/bin/$ds"
done

for req_tool in ld as ar ranlib nm otool strip lipo; do
    if [[ ! -x "$PREFIX/bin/${TARGET}-${req_tool}" ]]; then
        echo "ERROR: Missing expected cctools binary: $PREFIX/bin/${TARGET}-${req_tool}" >&2
        exit 1
    fi
done

# ==============================================================================
# Step 2: Fetch & Build Cross-GCC targeting powerpc-apple-darwin10
# ==============================================================================
GCC_TARBALL="$SRC_DIR/gcc-${GCC_VER}.tar.xz"
GCC_SRC="$SRC_DIR/gcc-${GCC_VER}"
GCC_URL="https://ftpmirror.gnu.org/gnu/gcc/gcc-${GCC_VER}/gcc-${GCC_VER}.tar.xz"

if [[ ! -f "$GCC_TARBALL" ]]; then
    echo "[3/4] Downloading GCC ${GCC_VER} from $GCC_URL..."
    curl -fL --retry 3 -o "$GCC_TARBALL" "$GCC_URL"
fi

if [[ ! -d "$GCC_SRC" ]]; then
    echo "Extracting gcc-${GCC_VER}.tar.xz..."
    tar -xf "$GCC_TARBALL" -C "$SRC_DIR"
fi

GCC_BUILD="$BUILD_DIR/gcc-${GCC_VER}-${TARGET}"
rm -rf "$GCC_BUILD"
mkdir -p "$GCC_BUILD"
pushd "$GCC_BUILD" >/dev/null

echo "[4/4] Configuring & building GCC ${GCC_VER} for $TARGET (-j$JOBS)..."
# Languages include objc,obj-c++ because OFC-Net compiles Cocoa .mm widget sources.
# --disable-multilib keeps the build strictly 32-bit ppc ABI.
# Do NOT pass --with-cpu=970 so GCC 10.5.0 cannot miscompile target runtime libs.
"$GCC_SRC/configure" \
    --target="$TARGET" \
    --prefix="$PREFIX" \
    --with-sysroot="$SDK_DIR" \
    --with-build-sysroot="$SDK_DIR" \
    --with-as="$PREFIX/bin/${TARGET}-as" \
    --with-ld="$PREFIX/bin/${TARGET}-ld" \
    --enable-languages=c,c++,objc,obj-c++ \
    --enable-libatomic \
    --disable-multilib \
    --disable-nls \
    --disable-werror \
    --disable-bootstrap \
    --enable-checking=release \
    AR_FOR_TARGET="$PREFIX/bin/${TARGET}-ar" \
    RANLIB_FOR_TARGET="$PREFIX/bin/${TARGET}-ranlib" \
    NM_FOR_TARGET="$PREFIX/bin/${TARGET}-nm" \
    STRIP_FOR_TARGET="$PREFIX/bin/${TARGET}-strip" \
    LIPO_FOR_TARGET="$PREFIX/bin/${TARGET}-lipo" \
    OTOOL_FOR_TARGET="$PREFIX/bin/${TARGET}-otool"

make -j"$JOBS" all-gcc
make install-gcc

make -j"$JOBS" all-target-libgcc
make install-target-libgcc

make -j"$JOBS" all-target-libstdc++-v3
make install-target-libstdc++-v3

make -j"$JOBS" all-target-libatomic
make install-target-libatomic

# Build Objective-C runtime if enabled
make -j"$JOBS" all-target-libobjc
make install-target-libobjc

popd >/dev/null

# ==============================================================================
# Step 3: Smoke Test (C + C++ + std::atomic + MacOSX10.5.sdk + Mach-O ppc header)
# ==============================================================================
echo ""
echo "=== Running cross-toolchain smoke test ==="
SMOKE_DIR="$BUILD_DIR/smoke_test"
rm -rf "$SMOKE_DIR"
mkdir -p "$SMOKE_DIR"

COMMON_FLAGS=(
    -O2
    -mcpu=7450
    -mtune=970
    -maltivec
    -isysroot "$SDK_DIR"
    -mmacosx-version-min=10.5
)

cat > "$SMOKE_DIR/hello_c.c" <<'EOF'
#include <stdio.h>
#include <AvailabilityMacros.h>

int main(void) {
    printf("OFC-Net WSL2 PPC C smoke test OK (MAC_OS_X_VERSION_MAX_ALLOWED=%d)\n",
           MAC_OS_X_VERSION_MAX_ALLOWED);
    return 0;
}
EOF

cat > "$SMOKE_DIR/hello_cpp.cpp" <<'EOF'
#include <atomic>
#include <cstdint>
#include <iostream>

int main() {
    std::atomic<uint64_t> counter(0x1122334455667788ULL);
    counter.fetch_add(1);
    std::cout << "OFC-Net WSL2 PPC C++ smoke test OK: " << std::hex << counter.load() << "\n";
    return 0;
}
EOF

"$PREFIX/bin/${TARGET}-gcc" "${COMMON_FLAGS[@]}" \
    "$SMOKE_DIR/hello_c.c" -o "$SMOKE_DIR/hello_c"

"$PREFIX/bin/${TARGET}-g++" "${COMMON_FLAGS[@]}" \
    "$SMOKE_DIR/hello_cpp.cpp" -latomic -o "$SMOKE_DIR/hello_cpp"

for bin in "$SMOKE_DIR/hello_c" "$SMOKE_DIR/hello_cpp"; do
    echo "--- Verifying $bin ---"
    file "$bin"
    OTOOL_OUT="$("$PREFIX/bin/${TARGET}-otool" -hv "$bin")"
    echo "$OTOOL_OUT"
    if ! echo "$OTOOL_OUT" | grep -q "PPC"; then
        echo "ERROR: $bin is not a Mach-O PPC binary!" >&2
        exit 1
    fi
    "$PREFIX/bin/${TARGET}-otool" -L "$bin"
done

echo ""
echo "SUCCESS: powerpc-apple-darwin10 cross-toolchain (GCC $GCC_VER + cctools-port) installed to:"
echo "  $PREFIX"
echo "Smoke test binaries passed Mach-O PPC header & MacOSX10.5.sdk link checks."
