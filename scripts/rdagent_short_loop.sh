#!/usr/bin/env bash
# Controlled short RD-Agent loop (Phase 3). Does NOT replace daily-run.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f docker/rdagent.env ]]; then
  echo "Copy docker/rdagent.env.example → docker/rdagent.env and set MINIMAX_API_KEY" >&2
  exit 1
fi

# shellcheck disable=SC1091
set -a
source docker/rdagent.env
set +a

if [[ -z "${MINIMAX_API_KEY:-}${OPENAI_API_KEY:-}" ]]; then
  echo "MINIMAX_API_KEY (or OPENAI_API_KEY mapped to MiniMax) required" >&2
  exit 1
fi

export OPENAI_API_KEY="${OPENAI_API_KEY:-$MINIMAX_API_KEY}"
export OPENAI_API_BASE="${OPENAI_API_BASE:-https://api.minimax.cn/v1}"
export OPENAI_BASE_URL="${OPENAI_BASE_URL:-$OPENAI_API_BASE}"
export CHAT_MODEL="${CHAT_MODEL:-MiniMax-M4}"

CMD="${1:-fin_factor}"
echo "Running short RD-Agent command: rdagent $CMD"
echo "Reminder: keep rounds short; see README cost notes."

if docker compose -f docker/docker-compose.yml --profile rdagent config >/dev/null 2>&1; then
  docker compose -f docker/docker-compose.yml --profile rdagent build rdagent
  docker compose -f docker/docker-compose.yml --profile rdagent run --rm rdagent \
    bash -lc "rdagent $CMD"
else
  echo "Docker unavailable — install rdagent locally only for experiments." >&2
  exit 1
fi
