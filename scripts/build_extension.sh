#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -f extension/build/manifest.json
python3 -m json.tool extension/build/manifest.json >/dev/null
echo "$(pwd)/extension/build"
