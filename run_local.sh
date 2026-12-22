#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== BazaarSense Local Launcher (No venv) ==="

# 1. Ensure Python dependencies are installed directly in system/user Python
if ! python3 -c "import fastapi, uvicorn, numpy, pandas, scipy, sklearn, openpyxl, websockets" 2>/dev/null; then
  echo "Installing Python dependencies (no venv)..."
  python3 -m pip install --user -r "$DIR/backend/requirements.txt"
fi

# 2. Build frontend only if dist/ doesn't exist yet
if [ ! -f "$DIR/frontend/dist/index.html" ]; then
  echo "Building frontend..."
  cd "$DIR/frontend" && npm install && npm run build
fi

# 3. Start single-origin FastAPI server (dual-stack IPv4 + IPv6 for localhost & 127.0.0.1!)
echo ""
echo "Starting BazaarSense on:"
echo "  -> http://localhost:8000"
echo "  -> http://127.0.0.1:8000"
echo ""
cd "$DIR/backend"
exec python3 -m uvicorn app.main:app --host :: --port 8000
