#!/usr/bin/env bash
# Build runner image and run once (smoke). Prefers OrbStack or Docker Desktop socket.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

pick_docker_host() {
  for sock in "${DOCKER_HOST:-}" \
      "unix:///Users/jiang/.orbstack/run/docker.sock" \
      "unix:///Users/${USER}/.orbstack/run/docker.sock" \
      "unix://${HOME}/.orbstack/run/docker.sock" \
      "unix://${HOME}/.docker/run/docker.sock" \
      "unix:///var/run/docker.sock"; do
    [[ -z "$sock" || "$sock" == unix:// ]] && continue
    path="${sock#unix://}"
    if [[ -S "$path" ]] && DOCKER_HOST="$sock" docker info >/dev/null 2>&1; then
      export DOCKER_HOST="$sock"
      echo "Using DOCKER_HOST=$DOCKER_HOST"
      return 0
    fi
  done
  echo "No running Docker engine found. Start OrbStack or Docker Desktop, then retry." >&2
  return 1
}

pick_docker_host

docker compose -f docker/docker-compose.yml build runner
docker compose -f docker/docker-compose.yml run --rm \
  -e QLIB_PROVIDER_URI=/data/qlib/cn_data \
  -e LEDGER_DB=/data/ledger/paper.sqlite3 \
  runner /app/docker/entrypoint.sh once

test -f artifacts/latest/daily_report.md -o -f artifacts/*/daily_report.md
echo "docker smoke ok"
