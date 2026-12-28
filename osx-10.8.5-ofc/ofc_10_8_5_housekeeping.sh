#!/bin/sh
# ofc_10_8_5_housekeeping.sh
# Safe housekeeping, bloat cleanup, and rendering/speed tuning for OS X 10.8.5-OFC1.
# Defaults to --dry-run; pass --apply to make changes on target OS X 10.8.5-OFC1.

set -eu

MODE="dry-run"
if [ "${1:-}" = "--apply" ]; then
  MODE="apply"
fi

run_cmd() {
  if [ "$MODE" = "dry-run" ]; then
    echo "[DRY-RUN] $*"
  else
    echo "[APPLY] $*"
    "$@"
  fi
}

echo "=== OFC 10.8.5-OFC1 Housekeeping ($MODE) ==="

# 1. Disable Spotlight indexing on system/community volume if not already suppressed
if [ ! -f "/.metadata_never_index" ]; then
  run_cmd touch "/.metadata_never_index"
fi

# 2. Clean temporary build/cache/log residue (safe paths only)
for d in "/Library/Caches/com.apple.SoftwareUpdate" "/private/var/log/DiagnosticMessages" "/private/tmp"; do
  if [ -d "$d" ]; then
    echo "[CHECK] Cleaning stale entries under $d"
    if [ "$MODE" = "apply" ]; then
      find "$d" -mindepth 1 -maxdepth 2 -mtime +7 -exec rm -rf {} + 2>/dev/null || true
    fi
  fi
done

# 3. UI & Rendering speed defaults (run per logged-in console user if present)
CONSOLE_USER="$(stat -f '%Su' /dev/console 2>/dev/null || true)"
if [ -n "$CONSOLE_USER" ] && [ "$CONSOLE_USER" != "root" ]; then
  echo "[USER] Applying fast UI defaults for $CONSOLE_USER"
  run_cmd su - "$CONSOLE_USER" -c "defaults write -g AppleShowScrollBars -string Always"
  run_cmd su - "$CONSOLE_USER" -c "defaults write com.apple.dock mineffect -string scale"
  run_cmd su - "$CONSOLE_USER" -c "defaults write com.apple.dock launchanim -bool false"
  run_cmd su - "$CONSOLE_USER" -c "defaults write com.apple.dashboard mcx-disabled -bool true"
  run_cmd su - "$CONSOLE_USER" -c "defaults write NSGlobalDomain NSAutomaticWindowAnimationsEnabled -bool false"
  run_cmd su - "$CONSOLE_USER" -c "defaults write NSGlobalDomain NSWindowResizeTime -float 0.001"
  run_cmd su - "$CONSOLE_USER" -c "defaults write com.apple.desktopservices DSDontWriteNetworkStores -bool true"
fi

# 4. Verify quarantined CPU-storm LaunchDaemons directory exists
QDIR="/Library/OFC_Quarantine_10_8_5_Daemons"
if [ -d "$QDIR" ]; then
  echo "[OK] Quarantine dir present: $QDIR"
else
  echo "[WARN] Missing $QDIR (re-run build_ofc_ml_10_8_5_community_dmg.py or provisioner)"
fi

echo "=== Done ($MODE). Re-run with --apply on OS X 10.8.5-OFC1 target to commit. ==="
