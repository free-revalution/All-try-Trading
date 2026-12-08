#!/usr/bin/env bash
# Pack local paper data for Cloud Agent / Grok Bot cloud checkout.
# Default: ledger + preds + light artifacts. Pass --with-qlib for full CN data (large).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
OUT="cloud-seed.tar.gz"
WITH_QLIB=0
for a in "$@"; do
  case "$a" in
    --with-qlib) WITH_QLIB=1 ;;
    *.tar.gz) OUT="$a" ;;
  esac
done

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/seed/data/ledger" "$tmp/seed/data/models" "$tmp/seed/artifacts"

[[ -f data/ledger/paper.sqlite3 ]] && cp -f data/ledger/paper.sqlite3 "$tmp/seed/data/ledger/"
[[ -f data/models/pred_latest.parquet ]] && cp -f data/models/pred_latest.parquet "$tmp/seed/data/models/"
[[ -d artifacts/latest ]] && rsync -a artifacts/latest "$tmp/seed/artifacts/" || true
[[ -d artifacts/briefs ]] && rsync -a artifacts/briefs "$tmp/seed/artifacts/" || true
[[ -d artifacts/phase4 ]] && rsync -a artifacts/phase4 "$tmp/seed/artifacts/" || true
[[ -d reports ]] && rsync -a reports "$tmp/seed/" || true

if [[ "$WITH_QLIB" == "1" && -d data/qlib ]]; then
  echo "Including data/qlib (large)..."
  mkdir -p "$tmp/seed/data/qlib"
  rsync -a data/qlib/ "$tmp/seed/data/qlib/"
fi

cat > "$tmp/seed/README_SEED.md" <<'EOF'
# Cloud seed

At the Cloud Agent / Grok Bot checkout root:

```bash
tar -xzf cloud-seed.tar.gz
rsync -a seed/ ./
rm -rf seed
python -m app.main status
```
EOF

tar -C "$tmp" -czf "$ROOT/$OUT" seed
ls -lh "$ROOT/$OUT"
echo "Upload $OUT to the cloud checkout (do not commit huge --with-qlib archives to git)."
