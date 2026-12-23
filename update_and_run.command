#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo "=== BazaarSense — Update & Run (macOS) ==="

# 1. Pull latest updates from GitHub (if this folder is a git clone)
if [ -d "$DIR/.git" ]; then
  echo "Pulling latest updates from origin/main..."
  git pull --ff-only origin main || echo "Warning: git pull skipped (offline or local edits present)."
fi

# 2. Ensure Python dependencies are installed
if ! python3 -c "import fastapi, uvicorn, numpy, pandas, scipy, sklearn, openpyxl, websockets, ta, backtrader, breeze_connect" 2>/dev/null; then
  echo "Installing Python dependencies..."
  python3 -m pip install --user -r "$DIR/backend/requirements.txt"
fi

# 3. Build frontend only if pre-built dist/ is missing
if [ ! -f "$DIR/frontend/dist/index.html" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Building frontend..."
    (cd "$DIR/frontend" && npm install && npm run build)
  else
    echo "Error: frontend/dist is missing and npm is not installed."
    exit 1
  fi
fi

URL="http://127.0.0.1:8000"
echo ""
echo "Starting BazaarSense on $URL"
echo "(Close this Terminal window to stop the server.)"
echo ""

# Open browser after server starts (uses http://127.0.0.1 to avoid Chrome's HTTPS redirect on localhost)
(sleep 2 && (command -v open >/dev/null 2>&1 && open "$URL" || true)) &

cd "$DIR/backend"
exec python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
