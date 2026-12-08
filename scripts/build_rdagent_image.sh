#!/usr/bin/env bash
# Build full Phase-3 RD-Agent image (does NOT replace daily-run).
# Requires Docker engine Running (OrbStack/Docker Desktop).
#
# Default: online install via HTTP Aliyun index (avoids container PyPI SSL EOF).
# Optional offline: PREFETCH=1 ./scripts/build_rdagent_image.sh
#   or manually: ./scripts/prefetch_rdagent_wheels.sh then rebuild.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -S "${HOME}/.orbstack/run/docker.sock" ]]; then
  export DOCKER_HOST="unix://${HOME}/.orbstack/run/docker.sock"
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker engine not reachable."
  echo "  1) Open OrbStack.app (GUI should show Containers, not a crash loop)"
  echo "  2) If VM log shows 'using proxy: socks ... 7897', turn OFF Clash 系统代理"
  echo "  3) Run: orb start && docker info"
  exit 1
fi

mkdir -p docker/wheels
touch docker/wheels/.keep

if [[ "${PREFETCH:-0}" == "1" ]] && ! ls docker/wheels/*.whl >/dev/null 2>&1; then
  echo "PREFETCH=1 and no wheels; prefetching on host..."
  ./scripts/prefetch_rdagent_wheels.sh
fi

PIP_INDEX_URL="${PIP_INDEX_URL:-http://mirrors.aliyun.com/pypi/simple/}"
PIP_TRUSTED_HOST="${PIP_TRUSTED_HOST:-mirrors.aliyun.com}"

echo "Building a-share-paper-trading-rdagent:local ..."
echo "  index=${PIP_INDEX_URL}  wheels=$(ls docker/wheels/*.whl 2>/dev/null | wc -l | tr -d ' ')"
# Prefer host network; Dockerfile uses wheels when present, else online HTTP index.
docker build --network=host \
  --build-arg "PIP_INDEX_URL=${PIP_INDEX_URL}" \
  --build-arg "PIP_TRUSTED_HOST=${PIP_TRUSTED_HOST}" \
  -f docker/Dockerfile.rdagent \
  -t a-share-paper-trading-rdagent:local \
  "$@" \
  .
echo "OK. Smoke: docker run --rm a-share-paper-trading-rdagent:local bash -lc 'python -c \"import rdagent; print(rdagent)\"'"
