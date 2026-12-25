#!/bin/sh
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON="${PROJECT_ROOT}/.venv/bin/python"
SYNCNET_ENV="${PROJECT_ROOT}/.venv-syncnet"

if [ ! -x "$PYTHON" ]; then
    echo "Project interpreter not found at ${PYTHON}" >&2
    exit 1
fi

"$PYTHON" -m venv --system-site-packages "$SYNCNET_ENV"
"${SYNCNET_ENV}/bin/python" -m pip install -r "${PROJECT_ROOT}/requirements-syncnet.txt"
