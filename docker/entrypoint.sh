#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-once}"
export PYTHONUNBUFFERED=1
export PYTHONPATH="/app/src${PYTHONPATH:+:$PYTHONPATH}"

case "$MODE" in
  once)
    exec python -m app.main daily-run --smoke
    ;;
  daemon)
    echo "daemon: APScheduler/cron placeholder — running once then sleeping"
    python -m app.main daily-run --smoke || true
    touch /tmp/healthy
    exec sleep infinity
    ;;
  smoke-qlib)
    exec python -m app.main smoke-qlib
    ;;
  backtest)
    exec python -m app.main backtest
    ;;
  *)
    exec "$@"
    ;;
esac
