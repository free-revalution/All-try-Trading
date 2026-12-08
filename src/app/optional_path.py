"""Prepend repo `_deps/` to sys.path when present (sandbox-friendly optional extras)."""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_optional_deps() -> Path | None:
    """If `_deps/` exists next to the repo root, put it on sys.path.

    Used when `pip install` into `.venv` is blocked (e.g. agent sandbox) but
    `pip install --target _deps` succeeds. Safe no-op when absent.
    """
    # src/app/optional_path.py → repo root is parents[2]
    root = Path(__file__).resolve().parents[2]
    deps = root / "_deps"
    if deps.is_dir():
        p = str(deps)
        if p not in sys.path:
            sys.path.insert(0, p)
        return deps
    return None
