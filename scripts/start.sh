#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$ROOT/backend/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
  python3 -m venv "$ROOT/backend/.venv"
fi

"$PYTHON" -m pip install -r "$ROOT/backend/requirements.txt"
(cd "$ROOT/frontend" && npm install)

"$PYTHON" -m uvicorn app.main:app --app-dir "$ROOT/backend" --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

(cd "$ROOT/frontend" && npm run dev)
