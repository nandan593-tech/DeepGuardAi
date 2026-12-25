#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if lsof -nP -iTCP:8080 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port 8080 is already in use"
  curl -fsS http://127.0.0.1:8080/health
else
  PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8080
fi
