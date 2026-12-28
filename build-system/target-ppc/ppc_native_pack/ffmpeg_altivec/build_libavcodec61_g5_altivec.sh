#!/bin/sh
# build_libavcodec61_g5_altivec.sh — Build AltiVec-accelerated libavcodec.61.dylib
# for PowerMac11,2 (PPC970MP) to replace PowerFox's 0-AltiVec build.
# Thermal guardrail: defaults to -j2 under active 78/63 C adaptive guard.
set -eu

SRC_DIR="${1:-./ffmpeg}"
PREFIX="${2:-/opt/ofc_ffmpeg_g5}"
JOBS="${OFC_JOBS:-2}"
CC_BIN="${CC:-/Developer_PPC/usr/bin/gcc-4.2}"

cd "$SRC_DIR"
./configure \
  --prefix="$PREFIX" \
  --arch=ppc \
  --cpu=970 \
  --enable-altivec \
  --enable-shared \
  --disable-static \
  --disable-doc \
  --disable-debug \
  --enable-pic \
  --cc="$CC_BIN" \
  --extra-cflags="-mcpu=970 -mtune=970 -maltivec -O2" \
  --extra-ldflags="-Wl,-headerpad_max_install_names"

nice -n 10 make -j"$JOBS"
make install
echo "[OFC] Installed AltiVec libavcodec.61.dylib under $PREFIX/lib"
