#!/bin/bash
set -e
cp "/mnt/c/Gemini Projects/OFC/tools/ofc_vidplay/ofc_vidplay.m" /root/ofc_vidplay_build/ofc_vidplay.m
/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-gcc \
  -std=gnu99 -O3 -mcpu=7450 -mtune=970 -maltivec \
  -isysroot /root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk \
  -mmacosx-version-min=10.5 \
  -I/root/ofc_ppc_ffmpeg_out/include \
  -L/root/ofc_ppc_ffmpeg_out/lib \
  -L/root/ofc_ppc_cross/powerpc-apple-darwin10/lib \
  /root/ofc_vidplay_build/ofc_vidplay.m \
  -o /root/ofc_vidplay_build/ofc-vidplay \
  -framework Cocoa -framework ApplicationServices -framework AudioToolbox -framework CoreVideo \
  -lavformat -lavcodec -lavutil -lpthread -lm \
  -Wl,-headerpad_max_install_names
ls -lh /root/ofc_vidplay_build/ofc-vidplay
/root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool -L /root/ofc_vidplay_build/ofc-vidplay
if /root/ofc_ppc_cross/bin/powerpc-apple-darwin10-otool -L /root/ofc_vidplay_build/ofc-vidplay | tail -n +2 | grep -q '/root/'; then
  echo "ERROR: found /root/ dylib reference!" >&2
  exit 1
fi
cp /root/ofc_vidplay_build/ofc-vidplay "/mnt/c/Gemini Projects/OFC/tools/ofc_vidplay/ofc-vidplay"
sha256sum /root/ofc_vidplay_build/ofc-vidplay "/mnt/c/Gemini Projects/OFC/tools/ofc_vidplay/ofc-vidplay"
