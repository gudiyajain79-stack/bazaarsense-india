#!/usr/bin/env bash
# One-time setup: installs a macOS LaunchAgent so BazaarSense starts on login
# and automatically pulls + restarts whenever updates are pushed to GitHub main.
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$PLIST_DIR/com.bazaarsense.autoupdate.plist"
LABEL="com.bazaarsense.autoupdate"
LOG_FILE="/tmp/bazaarsense.log"

chmod +x "$DIR/auto_runner.sh"
mkdir -p "$PLIST_DIR"

# Unload old instance if re-running setup
if launchctl list 2>/dev/null | grep -q "$LABEL"; then
  launchctl unload "$PLIST_PATH" 2>/dev/null || true
fi

# Stop any manually started BazaarSense server on port 8000 so LaunchAgent owns it cleanly
pkill -f "uvicorn app.main:app" 2>/dev/null || true
sleep 0.5

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${DIR}/auto_runner.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${DIR}</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${LOG_FILE}</string>
  <key>StandardErrorPath</key>
  <string>${LOG_FILE}</string>
</dict>
</plist>
EOF

launchctl load -w "$PLIST_PATH"

echo "=== BazaarSense Auto-Updater Installed ==="
echo "Waiting for http://127.0.0.1:8000 to come online..."
for _ in $(seq 1 20); do
  if curl -sf "http://127.0.0.1:8000/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo ""
echo "Done! BazaarSense will now:"
echo "  - Start automatically every time you log in to your Mac"
echo "  - Auto-check GitHub every 2 minutes, pull new updates & restart"
echo "  - Always stay live at http://127.0.0.1:8000"
echo "  - Logs: $LOG_FILE"
echo ""
echo "(To stop/remove auto-run later, run ./uninstall_auto_runner.command)"

if command -v open >/dev/null 2>&1; then
  open "http://127.0.0.1:8000"
fi
