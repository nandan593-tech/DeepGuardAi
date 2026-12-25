#!/usr/bin/env bash
set -euo pipefail
echo "Backend:"
curl -fsS http://127.0.0.1:8080/health || echo "offline"
echo "Frontend:"
curl -fsS http://127.0.0.1:5173/ >/dev/null && echo "online" || echo "offline"
