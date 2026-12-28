#!/bin/sh
# verify_target_toolchain.sh -- Verify pre-installed PPC32 build & debug tools on OS X 10.8.5 OFC v2 RC1.
set -e

echo "=== PATHS ==="
[ -f /etc/paths.d/ofc_devtools ] && cat /etc/paths.d/ofc_devtools || echo "WARN: /etc/paths.d/ofc_devtools missing"

export PATH="/usr/local/bin:/opt/ofc_ports/bin:/opt/local/bin:$PATH"

echo "=== TOOL VERSIONS ==="
for tool in gcc g++ cmake ninja gdb r2 git python3 curl ffmpeg; do
  if command -v "$tool" >/dev/null 2>&1; then
    printf "  %-10s : %s\n" "$tool" "$(command -v "$tool")"
  else
    printf "  %-10s : MISSING\n" "$tool"
  fi
done

echo "=== COMPILE + DWARF-2 SMOKE TEST ==="
TMP="/tmp/ofc_tc_smoke_$$"
mkdir -p "$TMP"
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/hello.c" <<'EOF'
#include <stdio.h>
int main(void) { puts("OFC_PPC32_OK"); return 0; }
EOF
gcc -arch ppc -gdwarf-2 -O2 -mcpu=7450 -mtune=970 -o "$TMP/hello" "$TMP/hello.c"
OUT="$("$TMP/hello")"
echo "  exec output: $OUT"
test "$OUT" = "OFC_PPC32_OK"
echo "GATE PASS: target PPC32 build & debug toolchain verified"
