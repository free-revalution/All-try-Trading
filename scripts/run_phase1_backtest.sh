#!/usr/bin/env bash
# Phase 1: run official-style Alpha158 LightGBM workflow via qrun.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1
export QLIB_PROVIDER_URI="${QLIB_PROVIDER_URI:-$ROOT/data/qlib/cn_data}"
export INIT_CASH="${INIT_CASH:-1000000}"
export ROOT
# macOS: LightGBM needs libomp at /opt/homebrew/opt/libomp/lib/libomp.dylib
# Prefer: brew install libomp
# Fallback (do NOT export Anaconda into DYLD_LIBRARY_PATH — breaks numpy):
if [[ ! -f /opt/homebrew/opt/libomp/lib/libomp.dylib && -f /opt/anaconda3/lib/libomp.dylib ]]; then
  mkdir -p /opt/homebrew/opt/libomp/lib
  ln -sfn /opt/anaconda3/lib/libomp.dylib /opt/homebrew/opt/libomp/lib/libomp.dylib
  echo "linked Anaconda libomp into /opt/homebrew/opt/libomp/lib for LightGBM"
fi

if [[ ! -d "$QLIB_PROVIDER_URI/calendars" ]]; then
  echo "cn_data missing at $QLIB_PROVIDER_URI — run ./scripts/bootstrap_cn_data.sh first" >&2
  exit 1
fi

python - <<'PY'
from pathlib import Path
import os
import yaml

root = Path(os.environ["ROOT"])
wf = root / "configs" / "qlib" / "workflow_lightgbm_alpha158.yaml"
provider = Path(os.environ["QLIB_PROVIDER_URI"]).resolve()
init_cash = float(os.environ.get("INIT_CASH", "1000000"))

with open(wf, encoding="utf-8") as f:
    doc = yaml.safe_load(f)
doc["qlib_init"]["provider_uri"] = str(provider)
doc["port_analysis_config"]["backtest"]["account"] = init_cash
out = root / "configs" / "qlib" / "_workflow_lightgbm_alpha158.generated.yaml"
with open(out, "w", encoding="utf-8") as f:
    yaml.safe_dump(doc, f, sort_keys=False, allow_unicode=True)
print(f"generated {out} account={init_cash} provider={provider}")
PY

GEN="$ROOT/configs/qlib/_workflow_lightgbm_alpha158.generated.yaml"
mkdir -p "$ROOT/artifacts/phase1"

echo "Running qrun (this can take a while on first LightGBM train)..."
python -m qlib.cli.run "$GEN"

python - <<'PY'
from pathlib import Path
import os
from app.research.analyze import dump_ana_json, summarize_recorder_dir

root = Path(os.environ["ROOT"])
summary = summarize_recorder_dir(root / "mlruns")
out = dump_ana_json(summary, root / "artifacts" / "phase1" / "qlib_ana.json")
print(f"summary -> {out}")
print(f"artifact_files={len(summary.get('artifact_files', []))}")
if not summary.get("artifact_files"):
    raise SystemExit("no mlruns artifacts found — qrun may have failed")
PY

echo "run_phase1_backtest.sh done — see artifacts/phase1/ and mlruns/"
