#!/usr/bin/env bash
# Background auto-updater & runner for BazaarSense (macOS LaunchAgent).
# Keeps http://127.0.0.1:8000 running continuously and auto-pulls new commits from origin/main every 2 min.
set -u

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/Library/Python/3.12/bin:$HOME/Library/Python/3.11/bin:$HOME/Library/Python/3.9/bin:$PATH"

DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || echo /usr/bin/python3)"
POLL_SEC="${BAZAARSENSE_UPDATE_POLL_SEC:-120}"
PORT="${BAZAARSENSE_PORT:-8000}"
LOG_FILE="${BAZAARSENSE_LOG_FILE:-/tmp/bazaarsense.log}"
SERVER_PID=""

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

ensure_deps() {
  if ! "$PY" -c "import fastapi, uvicorn, numpy, pandas, scipy, sklearn, openpyxl, websockets, ta, backtrader, breeze_connect" >/dev/null 2>&1; then
    log "Installing/updating Python dependencies from backend/requirements.txt..."
    "$PY" -m pip install --user -q -r "$DIR/backend/requirements.txt" >> "$LOG_FILE" 2>&1 || true
  fi
}

stop_server() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    for _ in 1 2 3 4 5; do
      kill -0 "$SERVER_PID" 2>/dev/null || break
      sleep 0.5
    done
    kill -9 "$SERVER_PID" 2>/dev/null || true
  fi
  SERVER_PID=""
}

start_server() {
  stop_server
  ensure_deps
  cd "$DIR/backend" || exit 1
  log "Starting BazaarSense server on http://127.0.0.1:$PORT ..."
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >> "$LOG_FILE" 2>&1 &
  SERVER_PID=$!
  cd "$DIR" || true
}

check_for_update() {
  [ -d "$DIR/.git" ] || return 1
  cd "$DIR" || return 1
  git fetch --quiet origin main >> "$LOG_FILE" 2>&1 || return 1
  LOCAL="$(git rev-parse HEAD 2>/dev/null || echo '')"
  REMOTE="$(git rev-parse origin/main 2>/dev/null || echo '')"
  if [ -n "$LOCAL" ] && [ -n "$REMOTE" ] && [ "$LOCAL" != "$REMOTE" ]; then
    log "Update detected: $LOCAL -> $REMOTE. Pulling..."
    OLD_REQ="$(git show "$LOCAL:backend/requirements.txt" 2>/dev/null || echo '')"
    if git pull --ff-only origin main >> "$LOG_FILE" 2>&1; then
      NEW_REQ="$(git show "HEAD:backend/requirements.txt" 2>/dev/null || echo '')"
      if [ "$OLD_REQ" != "$NEW_REQ" ]; then
        log "requirements.txt changed — installing updated Python packages..."
        "$PY" -m pip install --user -q -r "$DIR/backend/requirements.txt" >> "$LOG_FILE" 2>&1 || true
      fi
      log "Updated successfully to $(git rev-parse --short HEAD). Restarting server..."
      return 0
    else
      log "Warning: git pull --ff-only skipped (local uncommitted edits?)."
    fi
  fi
  return 1
}

trap 'log "Shutting down BazaarSense auto-runner."; stop_server; exit 0' EXIT INT TERM

log "=== BazaarSense Auto-Runner Started (DIR=$DIR, PY=$PY, POLL=${POLL_SEC}s) ==="
# Pull latest immediately on startup before launching server
check_for_update || true
start_server

while true; do
  sleep "$POLL_SEC"
  if check_for_update; then
    start_server
  elif [ -z "$SERVER_PID" ] || ! kill -0 "$SERVER_PID" 2>/dev/null; then
    log "Server process stopped unexpectedly — restarting..."
    start_server
  fi
done
