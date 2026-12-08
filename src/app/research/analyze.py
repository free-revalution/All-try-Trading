"""Wrap Qlib SigAna / PortAna outputs into a small JSON summary.

Field names follow whatever the installed Qlib version emits; we do not invent metrics.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def dump_ana_json(payload: dict[str, Any], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
    return out


def summarize_recorder_dir(mlruns_dir: str | Path) -> dict[str, Any]:
    """Best-effort scan of mlruns for latest artifacts (Phase 1 convenience)."""
    root = Path(mlruns_dir)
    summary: dict[str, Any] = {"mlruns_dir": str(root), "artifact_files": []}
    if not root.exists():
        summary["warning"] = "mlruns directory not found"
        return summary
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in {".pkl", ".json", ".csv", ".html", ".parquet"}:
            summary["artifact_files"].append(str(p.relative_to(root)))
    return summary
