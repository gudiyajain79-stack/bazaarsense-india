#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Starting BazaarSense backend (FastAPI on http://127.0.0.1:8000)..."
cd "$DIR/backend"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 &
BACK_PID=$!

echo "Starting BazaarSense frontend (Vite on http://localhost:5173)..."
cd "$DIR/frontend"
npm run dev &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null || true" EXIT INT TERM
echo "BazaarSense is running! Open http://localhost:5173"
wait
