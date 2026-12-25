#!/usr/bin/env bash
set -euo pipefail

for port in 8080 5173; do
  pids=$(lsof -ti :"$port" 2>/dev/null || true)
  if [ -n "$pids" ]; then
    for pid in $pids; do
      kill "$pid"
    done
    echo "Stopped $port"
  else
    echo "Port $port already stopped"
  fi
done
