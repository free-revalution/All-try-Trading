"""Qlib initialization for China A-share (REG_CN).

Official notes (must stay in sync with README):
- Official Qlib CN data pack may be temporarily unavailable due to data-security
  policy; community example: chenditc/investment_data qlib_bin.tar.gz.
  Source: https://github.com/microsoft/qlib
- REG_CN: trade_unit=100, limit_threshold=0.095 (qlib/config.py; source > docs).
- Default Exchange costs are approximate; PaperBroker (Phase 2) is the
  compliance-oriented paper ledger.
"""

from __future__ import annotations

from pathlib import Path

import qlib
from qlib.constant import REG_CN
from qlib.data import D


def init_qlib(provider_uri: str | Path, region: str = REG_CN) -> None:
    """Initialize Qlib against a local CN provider directory."""
    uri = str(Path(provider_uri).expanduser().resolve())
    qlib.init(provider_uri=uri, region=region)


def calendar_len(start: str = "2008-01-01", end: str = "2020-12-31") -> int:
    """Return number of trading days in [start, end] (smoke helper)."""
    cal = D.calendar(start_time=start, end_time=end)
    return len(cal)


def smoke_print(provider_uri: str | Path) -> None:
    init_qlib(provider_uri)
    n = calendar_len()
    print(f"qlib.init ok region=REG_CN provider={provider_uri}", flush=True)
    print(f"calendar length [2008-01-01 .. 2020-12-31] = {n}", flush=True)
    if n <= 0:
        raise SystemExit("calendar empty — check cn_data installation")
