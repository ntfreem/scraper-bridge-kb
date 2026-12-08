#!/usr/bin/env bash
# Build the UI and start the crawler on http://127.0.0.1:8001 (UI + API from one process).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-8001}"

cd "$ROOT/backend"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.min.txt
  .venv/bin/python -m playwright install chromium || echo "Chromium not installed: JavaScript rendering disabled"
fi
[ -f .env ] || cp .env.example .env

cd "$ROOT/frontend"
[ -d node_modules ] || yarn install --frozen-lockfile
# Empty REACT_APP_BACKEND_URL makes the UI call /api on the same origin.
REACT_APP_BACKEND_URL= yarn build

cd "$ROOT/backend"
exec .venv/bin/uvicorn server:app --host 127.0.0.1 --port "$PORT"
