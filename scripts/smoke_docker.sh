#!/usr/bin/env bash
# Phase 2 smoke: local daily-run --smoke, optionally compose build+once
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1

if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

# Ensure libomp for LightGBM if needed later; not required for smoke broker
python -m app.main daily-run --smoke --date 2024-01-02

REPORT="$(ls -1d "$ROOT"/artifacts/2024-01-02/daily_report.md 2>/dev/null | head -1 || true)"
if [[ -z "$REPORT" ]]; then
  echo "missing artifacts/.../daily_report.md" >&2
  exit 1
fi

export LEDGER_DB="${LEDGER_DB:-$ROOT/data/ledger/paper.sqlite3}"
python - <<'PY'
import os
import sqlite3

db = os.environ["LEDGER_DB"]
con = sqlite3.connect(db)
row = con.execute(
    "SELECT trade_date, cash_available, nav FROM cash_ledger ORDER BY trade_date DESC LIMIT 1"
).fetchone()
assert row is not None, "cash_ledger empty"
print("ledger_ok", row)
PY

echo "smoke local ok: $REPORT"

if [[ "${SMOKE_COMPOSE:-0}" == "1" ]]; then
  docker compose -f docker/docker-compose.yml build
  docker compose -f docker/docker-compose.yml run --rm runner /app/docker/entrypoint.sh once
fi

echo "smoke_docker.sh done"
