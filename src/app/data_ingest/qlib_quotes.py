"""Pull daily OHLCV quotes from a local Qlib CN provider."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def quotes_from_qlib(
    provider_uri: Path | str,
    trade_date: str,
    instruments: list[str] | None = None,
    *,
    market: str = "csi300",
) -> dict[str, dict[str, Any]]:
    """Return {instrument: {close, pre_close, open, suspended}} for one session.

    Requires pyqlib installed and provider data present. Raises on hard failures.
    """
    from app.research.qlib_init import init_qlib
    from qlib.data import D

    init_qlib(provider_uri)
    td = str(trade_date)[:10]

    if not instruments:
        # CSI300 members active on the day when possible
        try:
            instruments = list(D.list_instruments(D.instruments(market), start_time=td, end_time=td, as_list=True))
        except Exception:
            instruments = list(D.list_instruments(D.instruments("all"), start_time=td, end_time=td, as_list=True))[
                :50
            ]

    fields = ["$open", "$close", "$change"]
    # pre_close ≈ close / (1+change) when change available; else shift
    df = D.features(instruments, fields, start_time=td, end_time=td, freq="day")
    if df is None or len(df) == 0:
        return {}

    if isinstance(df.index, pd.MultiIndex):
        df = df.reset_index()
    else:
        df = df.reset_index(drop=False)

    # normalize column names
    colmap = {}
    for c in df.columns:
        s = str(c)
        if s in {"instrument", "datetime"} or s.startswith("level_"):
            continue
        if "close" in s.lower() and "pre" not in s.lower():
            colmap[c] = "close"
        elif "open" in s.lower():
            colmap[c] = "open"
        elif "change" in s.lower():
            colmap[c] = "change"
    df = df.rename(columns=colmap)
    if "instrument" not in df.columns:
        # qlib often uses level names
        for c in list(df.columns):
            if str(c).lower() in {"instrument", "symbol"}:
                df = df.rename(columns={c: "instrument"})
                break
    if "datetime" not in df.columns:
        for c in list(df.columns):
            if str(c).lower() in {"datetime", "date"}:
                df = df.rename(columns={c: "datetime"})
                break

    quotes: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        inst = str(row.get("instrument", "")).upper()
        if not inst:
            continue
        close = row.get("close")
        try:
            close_f = float(close)
        except (TypeError, ValueError):
            continue
        if close_f != close_f:  # NaN
            quotes[inst] = {"close": float("nan"), "pre_close": float("nan"), "open": float("nan"), "suspended": True}
            continue
        chg = row.get("change")
        pre = None
        try:
            chg_f = float(chg)
            if chg_f == chg_f and chg_f > -0.999:
                pre = close_f / (1.0 + chg_f)
        except (TypeError, ValueError):
            pre = None
        if pre is None:
            pre = close_f
        try:
            open_f = float(row.get("open", close_f))
        except (TypeError, ValueError):
            open_f = close_f
        quotes[inst] = {
            "close": close_f,
            "pre_close": float(pre),
            "open": open_f,
            "suspended": False,
        }
    return quotes
