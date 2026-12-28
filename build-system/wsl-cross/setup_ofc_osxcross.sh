#!/usr/bin/env bash
# ==============================================================================
# setup_ofc_osxcross.sh
# Clean WSL2 / Linux host setup recipe for OFC Darwin cross-compilers:
#   - x86_64-apple-darwin12 (Mac OS X 10.8 SDK) via tpoechtrager/osxcross
#   - powerpc-apple-darwin  (Mac OS X 10.5 SDK) via tpoechtrager/cctools-port
#
# NOTE (Existing PPC Workflow): For full `powerpc-apple-darwin` sysroot + GCC
#       cross-building, prefer `tools/cross_ppc_wsl/` (01_..03_ + README.md).
#       Use this script specifically for `x86_64-apple-darwin12` (`osxcross`).
#
# LEGAL: Zero Apple SDKs are bundled or downloaded by this script.
#        Supply your own legally obtained SDK tarball via --sdk /path/to.tar.xz
#
# SAFE FLAGS:
#   --check     Inspect host prerequisites only (zero writes, zero network)
#   --dry-run   Print exact clone/configure/build commands without executing
#   --sdk PATH  Path to user-supplied MacOSX10.8.sdk.tar.xz (for osxcross)
#   --prefix P  Install prefix (default: $HOME/ofc_cross)
# ==============================================================================
set -euo pipefail

MODE="dry-run"
SDK_PATH=""
PREFIX="${HOME}/ofc_cross"

usage() {
    echo "Usage: $0 [--check | --dry-run] [--sdk /path/to/MacOSX10.8.sdk.tar.xz] [--prefix DIR]"
    exit 2
}

while [ $# -gt 0 ]; do
    case "$1" in
        --check)   MODE="check"; shift ;;
        --dry-run) MODE="dry-run"; shift ;;
        --sdk)     SDK_PATH="${2:-}"; shift 2 ;;
        --prefix)  PREFIX="${2:-}"; shift 2 ;;
        -h|--help) usage ;;
        *)         echo "Unknown option: $1"; usage ;;
    esac
done

echo "[setup_ofc_osxcross] mode=${MODE} prefix=${PREFIX}"

check_tool() {
    if command -v "$1" >/dev/null 2>&1; then
        printf "  [OK]      %s (%s)\n" "$1" "$(command -v "$1")"
    else
        printf "  [MISSING] %s\n" "$1"
    fi
}

echo "--- Host prerequisites ---"
for t in git cmake clang clang++ make autoconf automake libtool xz tar patch python3; do
    check_tool "$t"
done

if [ -n "$SDK_PATH" ]; then
    if [ -f "$SDK_PATH" ]; then
        echo "  [OK]      SDK tarball found: $SDK_PATH"
    else
        echo "  [MISSING] SDK tarball not found: $SDK_PATH"
    fi
else
    echo "  [NOTE]    No --sdk supplied (required only for osxcross x86_64-apple-darwin12 build)"
fi

if [ "$MODE" = "check" ]; then
    echo "[CHECK COMPLETE] Zero files modified."
    exit 0
fi

cat <<EOF

--- Dry-Run Plan (WSL2 / Ubuntu / Debian) ---
# 1. Install host packages:
sudo apt-get update && sudo apt-get install -y \\
    build-essential clang cmake git autoconf automake libtool \\
    libxml2-dev libssl-dev zlib1g-dev libbz2-dev xz-utils patch \\
    libgmp-dev libmpfr-dev libmpc-dev texinfo

# 2. Build x86_64-apple-darwin12 (osxcross):
mkdir -p "${PREFIX}/src"
git clone https://github.com/tpoechtrager/osxcross.git "${PREFIX}/src/osxcross"
cp "${SDK_PATH:-/path/to/MacOSX10.8.sdk.tar.xz}" "${PREFIX}/src/osxcross/tarballs/"
(cd "${PREFIX}/src/osxcross" && UNATTENDED=1 SDK_VERSION=10.8 ./build.sh)

# 3. Build powerpc-apple-darwin binutils (cctools-port):
git clone https://github.com/tpoechtrager/cctools-port.git "${PREFIX}/src/cctools-port"
(cd "${PREFIX}/src/cctools-port/cctools" && \\
    ./configure --prefix="${PREFIX}/ppc-darwin" --target=powerpc-apple-darwin && \\
    make -j"\$(nproc)" && make install)

# 4. Recommended PPC970MP AltiVec flags (for GCC / Clang targeting G5):
#    CFLAGS="-O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -Wall -Wextra"
EOF

echo "[DRY-RUN COMPLETE] Review commands above before running manually."
