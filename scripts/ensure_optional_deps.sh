#!/usr/bin/env bash
# Install Phase-4 optional extras. Prefers .venv; falls back to repo `_deps/`.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

pkgs=(
  'alphalens-reloaded>=0.4.3,<0.6'
  'matplotlib>=3.7,<3.10'
  'seaborn>=0.13,<0.14'
  'statsmodels>=0.14,<0.15'
)

if python -c "import alphalens" 2>/dev/null; then
  echo "alphalens already importable"
  exit 0
fi

echo "Trying pip install into active environment..."
if pip install "${pkgs[@]}" 2>/tmp/aspaper_opt_pip.err; then
  python -c "import alphalens; print('ok', getattr(alphalens,'__version__','?'))"
  exit 0
fi

echo "venv install failed; installing into _deps/ (import via app.optional_path)..."
mkdir -p _deps
pip install --target _deps --no-deps \
  'alphalens-reloaded==0.5.1' \
  'empyrical-reloaded==0.7.3' \
  'seaborn==0.13.2' \
  'statsmodels==0.14.6' \
  'patsy==1.0.3' \
  'bottleneck==1.6.1' \
  'peewee==3.17.3'
PYTHONPATH="$ROOT/_deps:${PYTHONPATH:-}" python -c "import alphalens; print('ok_deps', getattr(alphalens,'__version__','?'))"
