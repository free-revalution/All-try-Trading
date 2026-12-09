#!/usr/bin/env bash
# Refresh Baostock CSI300 day bars into data/market/baostock.
# Research paper only: LIVE_TRADING stays false.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export LIVE_TRADING=false
export PATH="${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if [[ -x .venv/bin/python ]]; then
    PYTHON_BIN="$(pwd)/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
  else
    echo "python3 not found" >&2
    exit 1
  fi
fi

export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"
if [[ -d _deps ]]; then
  export PYTHONPATH="${PYTHONPATH}:_deps"
fi

DAYS="${1:-60}"
exec "$PYTHON_BIN" -m app.main sync-quotes --days "$DAYS"
