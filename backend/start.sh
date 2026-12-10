#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="$SCRIPT_DIR/myenv/bin/python"
APP_FILE="$SCRIPT_DIR/app.py"
PORT="${PORT:-${FLASK_PORT:-5001}}"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Error: Python virtualenv not found at $PYTHON_BIN" >&2
  exit 1
fi

# Stop any stale server already listening on the target port
EXISTING_PIDS="$(lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null || true)"
if [[ -n "$EXISTING_PIDS" ]]; then
  echo "Stopping existing process on port $PORT (PID: $EXISTING_PIDS)..."
  echo "$EXISTING_PIDS" | xargs kill 2>/dev/null || true
  sleep 0.5
  REMAINING_PIDS="$(lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "$REMAINING_PIDS" ]]; then
    echo "$REMAINING_PIDS" | xargs kill -9 2>/dev/null || true
  fi
fi

export FLASK_DEBUG="${FLASK_DEBUG:-true}"
export FLASK_PORT="$PORT"

echo "Starting Flask backend on http://127.0.0.1:$PORT (FLASK_DEBUG=$FLASK_DEBUG)..."
exec "$PYTHON_BIN" "$APP_FILE" "$@"
