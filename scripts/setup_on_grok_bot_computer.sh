#!/usr/bin/env bash
# One-shot paper-trading bootstrap for the Grok Bot shared cloud computer.
# Research paper only: always forces LIVE_TRADING=false.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export LIVE_TRADING=false
export PATH="${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3.12 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3.12)"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
  else
    echo "python3 not found" >&2
    exit 1
  fi
fi

REQ="docker/requirements-smoke.txt"
MARKER=".grok-bot-smoke-ok"
DEPS="_deps"

echo "== paper root: $ROOT"
echo "== python: $PYTHON_BIN ($("$PYTHON_BIN" -V 2>&1))"

imports_ok() {
  "$PYTHON_BIN" - <<'PY'
import importlib
for m in ("pandas", "yaml", "pyarrow", "numpy", "baostock"):
    importlib.import_module(m)
print("imports_ok")
PY
}

if [[ -x .venv/bin/python ]]; then
  PYTHON_BIN="$(cd "$ROOT" && pwd)/.venv/bin/python"
fi

if ! LIVE_TRADING=false PYTHONPATH="src:${DEPS}:${PYTHONPATH:-}" imports_ok >/dev/null 2>&1; then
  echo "== installing smoke deps"
  if "$PYTHON_BIN" -m venv .venv 2>/tmp/aspaper-venv.err; then
    # shellcheck disable=SC1091
    source .venv/bin/activate
    PYTHON_BIN="$(command -v python)"
    python -m pip install -U pip
    python -m pip install -r "$REQ"
  else
    echo "venv unavailable; falling back to pip -t ${DEPS}"
    mkdir -p "$DEPS"
    if "$PYTHON_BIN" -m pip install -r "$REQ" -t "$DEPS"; then
      :
    else
      pip3 install -r "$REQ" -t "$DEPS"
    fi
  fi
fi

export PYTHONPATH="src:${ROOT}/${DEPS}:${PYTHONPATH:-}"
if [[ -x .venv/bin/python ]]; then
  PYTHON_BIN="$(cd "$ROOT" && pwd)/.venv/bin/python"
  export PYTHONPATH="src:${PYTHONPATH:-}"
fi

LIVE_TRADING=false PYTHONPATH="$PYTHONPATH" imports_ok
touch "$MARKER"

echo "== status"
LIVE_TRADING=false PYTHONPATH="$PYTHONPATH" "$PYTHON_BIN" -m app.main status
echo "== snapshot"
LIVE_TRADING=false PYTHONPATH="$PYTHONPATH" "$PYTHON_BIN" -m app.main snapshot

cat <<EOF

Ready on this Grok Bot computer.
Ask in chat: 看交易日、现金、净值和持仓只数
Ops card: docs/GROK_BOT_OPS.md
CLI:
  LIVE_TRADING=false PYTHONPATH=src${DEPS:+:$DEPS} $PYTHON_BIN -m app.main status
  LIVE_TRADING=false PYTHONPATH=src${DEPS:+:$DEPS} $PYTHON_BIN -m app.main snapshot
  # After user confirms reset: open-book --yes
  # After user confirms daily ring: paper-day  (prefer after 18:30)
Writes (paper-day / open-book / daily-run / set cash / reset) only after an explicit confirmation.
EOF
