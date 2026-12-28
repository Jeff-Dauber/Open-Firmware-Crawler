#!/usr/bin/env bash
# 02_pull_target_sysroot.sh
# Pull MacOSX10.5.sdk and minimal MacPorts target libraries/headers from the
# G5 Quad (root@192.168.10.200) into $HOME/ofc_ppc_sysroot/.
#
# Usage:
#   ./02_pull_target_sysroot.sh <ssh-private-key-path> [user@host]
#
# Security: Never hardcode SSH keys, passwords, or secrets in repo scripts.

set -euo pipefail

usage() {
    cat <<'EOF'
Usage: ./02_pull_target_sysroot.sh <ssh-private-key-path> [user@host]

Arguments:
  ssh-private-key-path   Path to SSH private key authorized on the G5 Quad
                         (recommended: ~/.ssh/id_ed25519 with chmod 600).
  user@host              Optional target SSH destination
                         (default: root@192.168.10.200, or $QUAD_HOST).

Environment overrides:
  SYSROOT_BASE           Destination directory (default: $HOME/ofc_ppc_sysroot)
  QUAD_HOST              Target user@host if $2 is omitted
  SSH_PORT               SSH port (default: 22)
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || $# -lt 1 ]]; then
    usage
    exit $([[ $# -lt 1 ]] && echo 1 || echo 0)
fi

SSH_KEY="$1"
QUAD_HOST="${2:-${QUAD_HOST:-root@192.168.10.200}}"
SSH_PORT="${SSH_PORT:-22}"
SYSROOT_BASE="${SYSROOT_BASE:-$HOME/ofc_ppc_sysroot}"

if [[ ! -f "$SSH_KEY" || ! -r "$SSH_KEY" ]]; then
    echo "ERROR: SSH key file not found or unreadable: $SSH_KEY" >&2
    exit 1
fi

KEY_PERMS="$(stat -c '%a' "$SSH_KEY" 2>/dev/null || echo 'unknown')"
if [[ "$KEY_PERMS" != "600" && "$KEY_PERMS" != "400" ]]; then
    echo "WARNING: SSH key permissions are $KEY_PERMS (OpenSSH requires 600 or 400)." >&2
    echo "         If your key is on /mnt/c/, copy it into ~/.ssh/ and run: chmod 600 ~/.ssh/<key>" >&2
fi

SSH_OPTS=(
    -i "$SSH_KEY"
    -p "$SSH_PORT"
    -o IdentitiesOnly=yes
    -o StrictHostKeyChecking=accept-new
    -o ConnectTimeout=15
    -o HostKeyAlgorithms=+ssh-rsa
    -o PubkeyAcceptedAlgorithms=+ssh-rsa
    -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1
)

RSYNC_SSH="ssh -i \"$SSH_KEY\" -p $SSH_PORT -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15 -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1"

mkdir -p \
    "$SYSROOT_BASE/Developer_PPC/SDKs/MacOSX10.5.sdk" \
    "$SYSROOT_BASE/opt/local/include" \
    "$SYSROOT_BASE/opt/local/lib/pkgconfig" \
    "$SYSROOT_BASE/opt/local/libexec/gcc10-bootstrap/lib" \
    "$SYSROOT_BASE/pkgconfig"

echo "[1/5] Verifying SSH connectivity to $QUAD_HOST..."
ssh "${SSH_OPTS[@]}" "$QUAD_HOST" \
    'test -d /Developer_PPC/SDKs/MacOSX10.5.sdk && uname -a'

echo "[2/5] Syncing /Developer_PPC/SDKs/MacOSX10.5.sdk..."
rsync -az --delete --info=progress2 -e "$RSYNC_SSH" \
    "$QUAD_HOST:/Developer_PPC/SDKs/MacOSX10.5.sdk/" \
    "$SYSROOT_BASE/Developer_PPC/SDKs/MacOSX10.5.sdk/"

echo "[3/5] Syncing MacPorts libffi headers & libraries (/opt/local/include/ffi*, /opt/local/lib/libffi*)..."
# Copy headers directly under /opt/local/include/ffi* and any versioned /opt/local/lib/libffi-* dir
rsync -az -e "$RSYNC_SSH" \
    "$QUAD_HOST:/opt/local/include/ffi*" \
    "$SYSROOT_BASE/opt/local/include/" || true

rsync -az -e "$RSYNC_SSH" \
    "$QUAD_HOST:/opt/local/lib/libffi*" \
    "$SYSROOT_BASE/opt/local/lib/" || true

rsync -az -e "$RSYNC_SSH" \
    "$QUAD_HOST:/opt/local/lib/pkgconfig/libffi.pc" \
    "$SYSROOT_BASE/opt/local/lib/pkgconfig/" || true

echo "[4/5] Syncing MacPorts gcc10-bootstrap libatomic (/opt/local/libexec/gcc10-bootstrap/lib/libatomic*)..."
rsync -az -e "$RSYNC_SSH" \
    "$QUAD_HOST:/opt/local/libexec/gcc10-bootstrap/lib/libatomic*" \
    "$SYSROOT_BASE/opt/local/libexec/gcc10-bootstrap/lib/" || true

echo "[5/5] Generating relocated pkgconfig/libffi.pc and verifying sysroot..."
SDK_DIR="$SYSROOT_BASE/Developer_PPC/SDKs/MacOSX10.5.sdk"
for req in \
    "$SDK_DIR/usr/include/stdio.h" \
    "$SDK_DIR/usr/lib/libSystem.B.dylib" \
    "$SDK_DIR/usr/lib/crt1.10.5.o" \
    "$SDK_DIR/System/Library/Frameworks/Cocoa.framework"; do
    if [[ ! -e "$req" ]]; then
        echo "ERROR: Required SDK path missing after sync: $req" >&2
        exit 1
    fi
done

# Locate ffi.h inside pulled sysroot (MacPorts places it in include/ or lib/libffi-*/include/)
FFI_INC_DIR=""
if [[ -f "$SYSROOT_BASE/opt/local/include/ffi.h" ]]; then
    FFI_INC_DIR="$SYSROOT_BASE/opt/local/include"
else
    FOUND_FFI_H="$(find "$SYSROOT_BASE/opt/local" -name 'ffi.h' -print -quit 2>/dev/null || true)"
    if [[ -n "$FOUND_FFI_H" ]]; then
        FFI_INC_DIR="$(dirname "$FOUND_FFI_H")"
    fi
fi

FFI_VER="3.4.6"
if [[ -f "$SYSROOT_BASE/opt/local/lib/pkgconfig/libffi.pc" ]]; then
    PARSED_VER="$(grep -E '^Version:' "$SYSROOT_BASE/opt/local/lib/pkgconfig/libffi.pc" | awk '{print $2}' || true)"
    if [[ -n "$PARSED_VER" ]]; then
        FFI_VER="$PARSED_VER"
    fi
fi

if [[ -n "$FFI_INC_DIR" ]]; then
    cat > "$SYSROOT_BASE/pkgconfig/libffi.pc" <<EOF
prefix=$SYSROOT_BASE/opt/local
exec_prefix=\${prefix}
libdir=\${prefix}/lib
includedir=$FFI_INC_DIR

Name: libffi
Description: Library supporting Foreign Function Interfaces (sysroot relocated)
Version: $FFI_VER
Libs: -L\${libdir} -lffi
Cflags: -I\${includedir}
EOF
    echo "Relocated pkg-config written: $SYSROOT_BASE/pkgconfig/libffi.pc (Version: $FFI_VER)"
else
    echo "WARNING: ffi.h not found in $SYSROOT_BASE/opt/local; OFC-Net --with-system-ffi will need libffi installed on Quad." >&2
fi

ABS_SYMLINKS="$(find "$SDK_DIR" -type l -lname '/*' 2>/dev/null | head -n 10 || true)"
if [[ -n "$ABS_SYMLINKS" ]]; then
    echo "NOTE: Found absolute symlinks inside MacOSX10.5.sdk (inspect if headers fail to resolve):"
    echo "$ABS_SYMLINKS"
fi

echo ""
echo "Sysroot pull complete:"
echo "  SDK       : $SDK_DIR"
echo "  libffi    : $(ls -1 "$SYSROOT_BASE/opt/local/lib"/libffi* 2>/dev/null | head -n 3 | tr '\n' ' ')"
echo "  libatomic : $(ls -1 "$SYSROOT_BASE/opt/local/libexec/gcc10-bootstrap/lib"/libatomic* 2>/dev/null | head -n 3 | tr '\n' ' ')"
echo ""
echo "Next step: run ./03_build_cctools_and_gcc.sh"
