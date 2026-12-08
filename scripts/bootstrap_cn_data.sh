#!/usr/bin/env bash
# Bootstrap Qlib CN data from community pack (official pack may be unavailable).
# Reviewed LICENSE for chenditc/investment_data: Apache-2.0 (2026-12-07).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export QLIB_DATA="${QLIB_PROVIDER_URI:-$ROOT/data/qlib/cn_data}"
export META_DIR="${META_DIR:-$ROOT/data/meta}"
export COMMUNITY_PACK_URL="${COMMUNITY_PACK_URL:-https://github.com/chenditc/investment_data/releases/latest/download/qlib_bin.tar.gz}"
export FORCE_FLAG="${1:-}"

mkdir -p "$QLIB_DATA" "$META_DIR" "$ROOT/data/models" "$ROOT/data/ledger" "$ROOT/artifacts"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1

python - <<'PY'
import os
from pathlib import Path
from app.data_ingest.community_pack import bootstrap_community_pack
from app.meta.instruments import bootstrap_meta_from_qlib_instruments

provider = Path(os.environ["QLIB_DATA"])
meta = Path(os.environ["META_DIR"])
url = os.environ["COMMUNITY_PACK_URL"]
force = os.environ.get("FORCE_FLAG", "") == "--force"
bootstrap_community_pack(provider, meta, url=url, force=force)
bootstrap_meta_from_qlib_instruments(provider, meta)
print("meta instruments written")
PY

python - <<'PY'
import os
from pathlib import Path
from app.research.qlib_init import smoke_print
smoke_print(Path(os.environ["QLIB_DATA"]))
PY

echo "bootstrap_cn_data.sh done"
