#!/usr/bin/env bash
# 01_setup_wsl_prereqs.sh
# Install Ubuntu/Debian build prerequisites in WSL2 for building the
# powerpc-apple-darwin10 cross-toolchain (cctools-port + cross-GCC) and OFC-Net.

set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "ERROR: This script is intended to run inside WSL2 Ubuntu/Debian Linux." >&2
    exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
    echo "ERROR: apt-get not found. Please run on Ubuntu/Debian inside WSL2." >&2
    exit 1
fi

PACKAGES=(
    build-essential
    git
    cmake
    clang
    autoconf2.13
    automake
    libtool
    pkg-config
    python3
    python3-venv
    libgmp-dev
    libmpfr-dev
    libmpc-dev
    libssl-dev
    zlib1g-dev
    libxml2-dev
    libuuid1
    uuid-dev
    bison
    flex
    texinfo
    yasm
    nasm
    gawk
    m4
    patch
    rsync
    distcc
    ccache
    curl
    ca-certificates
    xz-utils
    bzip2
    file
    zip
    unzip
)

echo "[1/3] Updating apt package index..."
sudo apt-get update

echo "[2/3] Installing WSL2 cross-compilation & OFC-Net prerequisites..."
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${PACKAGES[@]}"

echo "[3/3] Creating workspace directories under \$HOME..."
mkdir -p \
    "$HOME/ofc_ppc_src" \
    "$HOME/ofc_ppc_build" \
    "$HOME/ofc_ppc_sysroot" \
    "$HOME/ofc_ppc_cross"

echo ""
echo "=== Prerequisite check ==="
echo "CPU cores (nproc) : $(nproc)"
echo "gcc               : $(gcc --version | head -n1)"
echo "clang             : $(clang --version | head -n1)"
echo "autoconf2.13      : $(autoconf2.13 --version | head -n1)"
echo "cmake             : $(cmake --version | head -n1)"
echo "python3           : $(python3 --version)"
echo "pkg-config        : $(pkg-config --version)"
echo "ccache            : $(ccache --version | head -n1)"
echo "distccd           : $(distccd --version | head -n1)"
echo ""
echo "Done. Next step: run ./02_pull_target_sysroot.sh <path-to-ssh-private-key>"
