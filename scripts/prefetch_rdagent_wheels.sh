#!/usr/bin/env bash
# Prefetch rdagent + deps wheels on the host for offline Docker installs.
# IMPORTANT: download linux/aarch64 (OrbStack default on Apple Silicon) — not macOS wheels.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p _wheels docker/wheels

if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

# HTTP Aliyun avoids intermittent SSL EOF behind local proxies.
INDEX_URL="${PIP_INDEX_URL:-http://mirrors.aliyun.com/pypi/simple/}"
TRUSTED="${PIP_TRUSTED_HOST:-mirrors.aliyun.com}"
# Match Dockerfile.rdagent base (python:3.10-slim-bookworm on linux/arm64|amd64).
PLATFORM="${DOCKER_PIP_PLATFORM:-manylinux2014_aarch64}"
PY_VER="${DOCKER_PIP_PYTHON:-310}"

rm -rf _wheels
mkdir -p _wheels

pip download -d _wheels \
  -i "$INDEX_URL" \
  --trusted-host "$TRUSTED" \
  --retries 5 --timeout 120 \
  --platform "$PLATFORM" \
  --python-version "$PY_VER" \
  --only-binary=:all: \
  'openai>=1.40,<2' \
  'pyyaml>=6,<7' \
  'pydantic>=2,<3' \
  'pydantic-settings>=2,<3' \
  'python-dotenv>=1,<2' \
  'fire>=0.5,<1' \
  'typer>=0.12,<1' \
  'rich>=13,<14' \
  'tqdm>=4,<5' \
  'loguru>=0.7,<1' \
  'filelock>=3,<4' \
  'numpy>=1.23,<2.3' \
  'pandas>=1.5,<2.3' \
  'pyarrow>=14,<19' \
  'scikit-learn>=1.3,<1.6' \
  'matplotlib>=3.7,<3.10' \
  'docker>=7,<8' \
  'litellm>=1.73,<1.80' \
  'rdagent==1.0.0' || {
    echo "Binary-only prefetch failed for platform=${PLATFORM}; falling back without --only-binary"
    pip download -d _wheels \
      -i "$INDEX_URL" \
      --trusted-host "$TRUSTED" \
      --retries 5 --timeout 120 \
      --platform "$PLATFORM" \
      --python-version "$PY_VER" \
      'litellm>=1.73,<1.80' 'rdagent==1.0.0' || true
  }

# Dockerfile COPYs docker/wheels — replace with fresh linux wheels only
find docker/wheels -name '*.whl' -delete 2>/dev/null || true
cp -f _wheels/* docker/wheels/ 2>/dev/null || true
touch docker/wheels/.keep
echo "Wheels ready: $(ls docker/wheels/*.whl 2>/dev/null | wc -l | tr -d ' ') files in docker/wheels/ (platform=${PLATFORM})"
du -sh docker/wheels
