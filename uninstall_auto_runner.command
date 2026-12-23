#!/usr/bin/env bash
# Removes the BazaarSense macOS background auto-runner LaunchAgent.
set -e

PLIST_PATH="$HOME/Library/LaunchAgents/com.bazaarsense.autoupdate.plist"
if [ -f "$PLIST_PATH" ]; then
  launchctl unload -w "$PLIST_PATH" 2>/dev/null || true
  rm -f "$PLIST_PATH"
  echo "Removed BazaarSense auto-runner ($PLIST_PATH)."
else
  echo "BazaarSense auto-runner is not installed."
fi
